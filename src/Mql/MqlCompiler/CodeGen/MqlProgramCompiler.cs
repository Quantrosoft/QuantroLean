/* MIT License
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
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.Loader;
using System.Text;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using QuantroLean.Mql.Binding;
using QuantroLean.Mql.CodeGen;
using QuantroLean.Mql.Runtime;
using QuantroLean.Mql.Syntax;

namespace QuantroLean.Mql.CodeGen
{
    /// <summary>A compiled EA: a factory of fresh instances and what the compiler found.</summary>
    public sealed class CompiledExpert
    {
        public required string FileName { get; init; }
        public BoundProgram? Bound { get; init; }
        /// <summary>The generated C# (null when the EA did not get that far).</summary>
        public string? CSharp { get; init; }
        public required IReadOnlyList<MqlDiagnostic> Diagnostics { get; init; }
        /// <summary>Creates a fresh EA instance; null when it did not compile.</summary>
        public Func<MqlProgram>? Factory { get; init; }
        public bool Success => Factory != null;
        internal AssemblyLoadContext? Context { get; init; }

        /// <summary>Releases the generated assembly (a compile loads it into a collectible context).</summary>
        public void Unload() => Context?.Unload();
    }

    /// <summary>
    /// MQL source to a runnable EA: parse, bind, generate C#, compile it with Roslyn in memory and load it into a
    /// collectible <see cref="AssemblyLoadContext"/>. The same shape as the Pine driver. A C# error is a fault of the
    /// code generator or an unsupported built-in (a name the runtime does not provide), reported with the MQL line the
    /// generated code maps back to.
    /// </summary>
    public static class MqlProgramCompiler
    {
        private static readonly Lazy<MetadataReference[]> s_references = new Lazy<MetadataReference[]>(LoadReferences);

        public static CompiledExpert Compile(string text, string fileName)
        {
            MqlFile syntax;
            try
            {
                syntax = Parser.Parse(text, fileName);
                syntax = IncludeResolver.Resolve(syntax, fileName);
            }
            catch (MqlSyntaxException e)
            {
                return new CompiledExpert
                {
                    FileName = fileName,
                    Diagnostics = new[] { new MqlDiagnostic { File = fileName, Line = e.Line, Column = e.Column, Message = e.Detail } },
                };
            }

            var bound = Binder.Bind(syntax);
            if (bound.HasErrors)
                return new CompiledExpert { FileName = fileName, Bound = bound, Diagnostics = bound.Diagnostics };

            var emitted = CSharpEmitter.Emit(bound);
            if (!emitted.Success)
                return new CompiledExpert { FileName = fileName, Bound = bound, CSharp = emitted.Source, Diagnostics = emitted.Diagnostics };

            var tree = CSharpSyntaxTree.ParseText(emitted.Source,
                new CSharpParseOptions(LanguageVersion.Latest), path: fileName + ".cs", encoding: Encoding.UTF8);
            var compilation = CSharpCompilation.Create(
                "MqlExpert_" + Guid.NewGuid().ToString("N"),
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
                        var raw = d.Location.GetLineSpan();
                        return new MqlDiagnostic
                        {
                            File = span.HasMappedPath ? span.Path : fileName,
                            Line = span.StartLinePosition.Line + 1,
                            Column = span.StartLinePosition.Character + 1,
                            Message = $"code generator: C# {d.Id} [C#:{raw.StartLinePosition.Line + 1}]: {d.GetMessage()}",
                        };
                    })
                    .ToList();
                return new CompiledExpert { FileName = fileName, Bound = bound, CSharp = emitted.Source, Diagnostics = errors };
            }

            stream.Position = 0;
            var context = new AssemblyLoadContext("Mql:" + Path.GetFileName(fileName), isCollectible: true);
            var assembly = context.LoadFromStream(stream);
            var type = assembly.GetType(emitted.TypeName, throwOnError: true)!;
            var constructor = type.GetConstructor(Type.EmptyTypes)!;
            return new CompiledExpert
            {
                FileName = fileName,
                Bound = bound,
                CSharp = emitted.Source,
                Diagnostics = bound.Diagnostics,
                Factory = () => (MqlProgram)constructor.Invoke(null),
                Context = context,
            };
        }

        /// <summary>The framework assemblies of this process plus the MQL runtime.</summary>
        private static MetadataReference[] LoadReferences()
        {
            var paths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES") is string tpa)
                foreach (var path in tpa.Split(Path.PathSeparator))
                    if (path.Length > 0)
                        paths.Add(path);
            paths.Add(typeof(MqlProgram).Assembly.Location);
            paths.Add(typeof(object).Assembly.Location);
            return paths.Where(File.Exists).Select(p => (MetadataReference)MetadataReference.CreateFromFile(p)).ToArray();
        }
    }
}
