/*
MIT License

Copyright (c) 2025 Quantrosoft Pte. Ltd.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using DiagnosticSeverity = QuantroLean.Pine.Binding.DiagnosticSeverity;
using System.Runtime.Loader;
using System.Security.Cryptography;
using System.Text;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Runtime;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.CodeGen
{
    /// <summary>A compiled script: a factory of fresh instances (each a new run) and what the compiler found.</summary>
    public sealed class CompiledScript
    {
        public required string FileName { get; init; }
        public BoundScript? Bound { get; init; }
        /// <summary>The generated C# (null when the script did not get that far).</summary>
        public string? CSharp { get; init; }
        public required IReadOnlyList<PineDiagnostic> Diagnostics { get; init; }
        /// <summary>Creates a fresh script instance; null when the script did not compile.</summary>
        public Func<PineScript>? Factory { get; init; }
        public int Version => Bound?.Version ?? 6;
        public bool Success => Factory is not null;
        internal AssemblyLoadContext? Context { get; init; }

        /// <summary>Releases the generated assembly (a compile loads it into a collectible context).</summary>
        public void Unload() => Context?.Unload();
    }

    /// <summary>
    /// Pine source to a runnable script: parse, bind, generate C#, compile it with Roslyn in memory and load it into a
    /// collectible <see cref="AssemblyLoadContext"/>. A C# error is a fault of the code generator, never of the
    /// script: it is reported with the Pine line the generated code maps back to (`#line`).
    /// </summary>
    public static class PineScriptCompiler
    {
        private static readonly Lazy<MetadataReference[]> s_references = new Lazy<MetadataReference[]>(LoadReferences);
        private static readonly ConcurrentDictionary<string, CompiledScript> s_cache = new ConcurrentDictionary<string, CompiledScript>(StringComparer.Ordinal);

        /// <summary>The version of the code generator; part of the cache key.</summary>
        public const string GeneratorVersion = "1";

        /// <summary>Compiles a script, or returns the earlier compile of the same source (by SHA-256) when
        /// <paramref name="cache"/> is set; the libraries it imports come from <paramref name="libraries"/>. A script
        /// with libraries is not cached: the same text may link other library sources.</summary>
        public static CompiledScript Compile(string text, string fileName, bool cache = false, IPineLibraryResolver? libraries = null)
        {
            cache &= libraries is null;
            string key = Sha256(GeneratorVersion + "\n" + text);
            if (cache && s_cache.TryGetValue(key, out var cached))
                return cached;
            var result = CompileCore(text, fileName, libraries);
            if (cache && result.Success)
                s_cache[key] = result;
            return result;
        }

        private static CompiledScript CompileCore(string text, string fileName, IPineLibraryResolver? libraries)
        {
            ScriptNode syntax;
            try
            {
                syntax = Parser.Parse(text, fileName);
            }
            catch (PineSyntaxException e)
            {
                return new CompiledScript
                {
                    FileName = fileName,
                    Diagnostics = new[] { new PineDiagnostic { File = fileName, Line = e.Line, Column = e.Column, Severity = DiagnosticSeverity.Error, Message = e.Detail } },
                };
            }
            var bound = Binder.Bind(syntax, BuiltinCatalog.Default, libraries);
            // a warning (a library of unverified version) does not stop the compile; it stays with the result
            if (bound.Diagnostics.Any(d => d.Severity != DiagnosticSeverity.Warning))
                return new CompiledScript { FileName = fileName, Bound = bound, Diagnostics = bound.Diagnostics };

            var emitted = CSharpEmitter.Emit(bound);
            if (!emitted.Success)
                return new CompiledScript { FileName = fileName, Bound = bound, CSharp = emitted.Source, Diagnostics = emitted.Diagnostics };

            var tree = CSharpSyntaxTree.ParseText(emitted.Source, new CSharpParseOptions(LanguageVersion.Latest), path: fileName + ".cs", encoding: Encoding.UTF8);
            var compilation = CSharpCompilation.Create(
                "PineScript_" + Guid.NewGuid().ToString("N"),
                new[] { tree },
                s_references.Value,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                    optimizationLevel: OptimizationLevel.Release,
                    nullableContextOptions: NullableContextOptions.Disable,
                    concurrentBuild: false));
            using var stream = new MemoryStream();
            var emit = compilation.Emit(stream);
            if (!emit.Success)
            {
                var errors = emit.Diagnostics
                    .Where(d => d.Severity == Microsoft.CodeAnalysis.DiagnosticSeverity.Error)
                    .Select(d =>
                    {
                        var span = d.Location.GetMappedLineSpan();
                        return new PineDiagnostic
                        {
                            File = span.HasMappedPath ? span.Path : fileName,
                            Line = span.StartLinePosition.Line + 1,
                            Column = span.StartLinePosition.Character + 1,
                            Severity = DiagnosticSeverity.Unsupported,
                            Message = $"code generator: C# {d.Id}: {d.GetMessage()}",
                        };
                    })
                    .ToList();
                return new CompiledScript { FileName = fileName, Bound = bound, CSharp = emitted.Source, Diagnostics = errors };
            }
            stream.Position = 0;
            var context = new AssemblyLoadContext("Pine:" + Path.GetFileName(fileName), isCollectible: true);
            var assembly = context.LoadFromStream(stream);
            var type = assembly.GetType(emitted.TypeName, throwOnError: true)!;
            var constructor = type.GetConstructor(Type.EmptyTypes)!;
            return new CompiledScript
            {
                FileName = fileName,
                Bound = bound,
                CSharp = emitted.Source,
                Diagnostics = bound.Diagnostics,
                Factory = () => (PineScript)constructor.Invoke(null),
                Context = context,
            };
        }

        /// <summary>The framework assemblies of this process plus the Pine runtime.</summary>
        private static MetadataReference[] LoadReferences()
        {
            var paths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES") is string tpa)
                foreach (var path in tpa.Split(Path.PathSeparator))
                    if (path.Length > 0)
                        paths.Add(path);
            paths.Add(typeof(PineScript).Assembly.Location);
            paths.Add(typeof(object).Assembly.Location);
            return paths.Where(File.Exists).Select(p => (MetadataReference)MetadataReference.CreateFromFile(p)).ToArray();
        }

        private static string Sha256(string text) =>
            Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));
    }
}
