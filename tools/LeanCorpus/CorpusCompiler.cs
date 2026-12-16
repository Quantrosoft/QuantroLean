/* MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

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
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// <c>LeanCorpus compile --file &lt;algorithm.cs&gt; --out &lt;algorithm.dll&gt; --report &lt;compile.json&gt;</c>: compiles
    /// one C# file of the corpus with Roslyn against the Lean assemblies of this tool and writes a report: the errors
    /// (id, line, message), the algorithm classes (concrete, derived from QCAlgorithm, with a parameterless
    /// constructor; <c>leaf</c> = no other of them derives from it) and what the file may not use. A corpus file is
    /// untrusted and runs in this process with full rights, so a file that reaches the file system, the network,
    /// other processes, native code, the registry, assembly loading or a URL is refused before it runs
    /// (<c>refused</c> lists each use with its line). Exit code 0 = compiled and nothing refused.
    /// </summary>
    public static class CorpusCompiler
    {
        private static readonly string[] s_deniedNamespaces =
        {
            "System.Net", "System.Diagnostics.Process", "System.Runtime.InteropServices", "System.Reflection.Emit",
            "System.Runtime.Loader", "Microsoft.Win32", "System.Management", "System.ServiceProcess",
            "System.Security.AccessControl", "System.IO.Pipes", "System.IO.MemoryMappedFiles", "System.Diagnostics.Eventing",
        };
        private static readonly HashSet<string> s_deniedTypes = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.IO.File", "System.IO.FileInfo", "System.IO.Directory", "System.IO.DirectoryInfo",
            "System.IO.FileStream", "System.IO.StreamWriter", "System.IO.DriveInfo", "System.IO.FileSystemWatcher",
            "System.IO.FileSystemInfo", "System.AppDomain", "System.Diagnostics.Process", "System.Diagnostics.ProcessStartInfo",
            "QuantConnect.Data.SubscriptionTransportMedium",
        };
        private static readonly HashSet<string> s_deniedMembers = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.Environment.Exit", "System.Environment.FailFast", "System.Environment.SetEnvironmentVariable",
            "System.Reflection.Assembly.Load", "System.Reflection.Assembly.LoadFrom", "System.Reflection.Assembly.LoadFile",
            "System.Reflection.Assembly.UnsafeLoadFrom", "System.Activator.CreateInstanceFrom",
            "QuantConnect.Algorithm.QCAlgorithm.Download", "System.IO.StreamReader..ctor",
        };

        public static int Run(string[] args)
        {
            var file = Program.Arg(args, "--file");
            var output = Program.Arg(args, "--out");
            var reportPath = Program.Arg(args, "--report");
            if (file == null || output == null || reportPath == null)
            {
                Console.Error.WriteLine("usage: LeanCorpus compile --file <algorithm.cs> --out <algorithm.dll> --report <compile.json>");
                return 2;
            }
            var text = File.ReadAllText(file);
            var tree = CSharpSyntaxTree.ParseText(text, new CSharpParseOptions(LanguageVersion.Latest), path: file);
            var references = References();
            CSharpCompilation Compile(SyntaxTree t) => CSharpCompilation.Create(
                Path.GetFileNameWithoutExtension(output),
                new[] { t },
                references,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                    optimizationLevel: OptimizationLevel.Release, allowUnsafe: false, concurrentBuild: false,
                    nullableContextOptions: NullableContextOptions.Disable));
            var compilation = Compile(tree);
            var adapted = new List<string>();
            // Lean's regression tests implement IRegressionAlgorithmDefinition, whose members change between Lean
            // versions; it only describes the test's expected statistics. When the file's copy no longer matches
            // QuantroLean's Lean, the interface is taken off the class list - the algorithm itself is unchanged.
            if (compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error &&
                                                      d.GetMessage().Contains("IRegressionAlgorithmDefinition", StringComparison.Ordinal)))
            {
                tree = tree.WithRootAndOptions(new RegressionInterfaceRemover().Visit(tree.GetRoot()), tree.Options);
                compilation = Compile(tree);
                adapted.Add("IRegressionAlgorithmDefinition taken off the class list (its members differ in this Lean version)");
            }
            var model = compilation.GetSemanticModel(tree);
            var refused = Refused(tree, model);
            var errors = compilation.GetDiagnostics()
                .Where(d => d.Severity == DiagnosticSeverity.Error)
                .Select(d => new Dictionary<string, object>
                {
                    ["id"] = d.Id,
                    ["line"] = d.Location.GetLineSpan().StartLinePosition.Line + 1,
                    ["message"] = d.GetMessage(),
                })
                .ToList();
            var algorithms = Algorithms(compilation);
            var emitted = false;
            if (errors.Count == 0 && refused.Count == 0)
            {
                using (var stream = File.Create(output))
                {
                    var result = compilation.Emit(stream);
                    emitted = result.Success;
                    if (!result.Success)
                        errors.AddRange(result.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).Select(d =>
                            new Dictionary<string, object> { ["id"] = d.Id, ["line"] = 0, ["message"] = d.GetMessage() }));
                }
                if (!emitted)
                    File.Delete(output);
            }
            var report = new Dictionary<string, object>
            {
                ["file"] = file,
                ["compiled"] = emitted,
                ["errors"] = errors.Take(40).ToList(),
                ["error_count"] = errors.Count,
                ["refused"] = refused,
                ["adapted"] = adapted,
                ["algorithms"] = algorithms,
            };
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report));
            return emitted ? 0 : 1;
        }

        /// <summary>Removes IRegressionAlgorithmDefinition from every class's base list.</summary>
        private sealed class RegressionInterfaceRemover : CSharpSyntaxRewriter
        {
            public override SyntaxNode VisitClassDeclaration(ClassDeclarationSyntax node)
            {
                node = (ClassDeclarationSyntax)base.VisitClassDeclaration(node);
                if (node.BaseList == null)
                    return node;
                var kept = node.BaseList.Types.Where(t => !t.Type.ToString().EndsWith("IRegressionAlgorithmDefinition", StringComparison.Ordinal)).ToList();
                if (kept.Count == node.BaseList.Types.Count)
                    return node;
                return kept.Count == 0
                    ? node.WithBaseList(null)
                    : node.WithBaseList(node.BaseList.WithTypes(SyntaxFactory.SeparatedList(kept)));
            }
        }

        /// <summary>The managed assemblies of this process (framework and Lean), as compile references.</summary>
        internal static List<MetadataReference> References()
        {
            var paths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES") is string tpa)
                foreach (var path in tpa.Split(Path.PathSeparator))
                    if (path.Length > 0)
                        paths.Add(path);
            foreach (var path in Directory.EnumerateFiles(AppContext.BaseDirectory, "*.dll"))
                paths.Add(path);
            var references = new List<MetadataReference>();
            foreach (var path in paths.Where(File.Exists))
                if (IsManaged(path))
                    references.Add(MetadataReference.CreateFromFile(path));
            return references;
        }

        private static bool IsManaged(string path)
        {
            try
            {
                using var stream = File.OpenRead(path);
                using var pe = new PEReader(stream);
                return pe.HasMetadata && pe.GetMetadataReader().IsAssembly;
            }
            catch (BadImageFormatException)
            {
                return false;
            }
        }

        /// <summary>Every use of a denied namespace, type or member, every extern method and every URL literal.</summary>
        internal static List<string> Refused(SyntaxTree tree, SemanticModel model)
        {
            var found = new SortedSet<string>(StringComparer.Ordinal);
            var root = tree.GetRoot();
            foreach (var node in root.DescendantNodes())
            {
                var line = node.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
                switch (node)
                {
                    case LiteralExpressionSyntax literal when literal.IsKind(SyntaxKind.StringLiteralExpression):
                        var value = literal.Token.ValueText;
                        if (value.Contains("://", StringComparison.Ordinal))
                            found.Add($"{line}: URL literal");
                        continue;
                    case MethodDeclarationSyntax method when method.Modifiers.Any(m => m.IsKind(SyntaxKind.ExternKeyword)):
                        found.Add($"{line}: extern method {method.Identifier.ValueText}");
                        continue;
                    case SimpleNameSyntax _:
                    case ObjectCreationExpressionSyntax _:
                    case ImplicitObjectCreationExpressionSyntax _:
                        break;
                    default:
                        continue;
                }
                var symbol = model.GetSymbolInfo(node).Symbol ?? model.GetSymbolInfo(node).CandidateSymbols.FirstOrDefault();
                if (symbol == null)
                    continue;
                var denied = Denied(symbol);
                if (denied != null)
                    found.Add($"{line}: {denied}");
            }
            return found.Take(40).ToList();
        }

        private static string Denied(ISymbol symbol)
        {
            var type = symbol as ITypeSymbol ?? symbol.ContainingType;
            if (symbol is IMethodSymbol method && method.MethodKind == MethodKind.Constructor)
                type = method.ContainingType;
            if (type != null)
            {
                var typeName = type.OriginalDefinition.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat).Replace("global::", "");
                var cut = typeName.IndexOf('<');
                if (cut > 0)
                    typeName = typeName.Substring(0, cut);
                if (s_deniedTypes.Contains(typeName))
                    return typeName;
                var memberName = symbol is ITypeSymbol ? null : $"{typeName}.{symbol.Name}";
                if (memberName != null && s_deniedMembers.Contains(memberName))
                    return memberName;
                var space = type.ContainingNamespace?.ToDisplayString() ?? "";
                foreach (var denied in s_deniedNamespaces)
                    if (space == denied || space.StartsWith(denied + ".", StringComparison.Ordinal) || typeName.StartsWith(denied + ".", StringComparison.Ordinal))
                        return typeName;
            }
            else if (symbol is INamespaceSymbol ns)
            {
                var space = ns.ToDisplayString();
                foreach (var denied in s_deniedNamespaces)
                    if (space == denied || space.StartsWith(denied + ".", StringComparison.Ordinal))
                        return space;
            }
            return null;
        }

        /// <summary>The algorithm classes Lean's loader would take, with whether another one derives from it.</summary>
        private static List<Dictionary<string, object>> Algorithms(CSharpCompilation compilation)
        {
            var baseType = compilation.GetTypeByMetadataName("QuantConnect.Algorithm.QCAlgorithm");
            var all = new List<INamedTypeSymbol>();
            void Walk(INamespaceOrTypeSymbol container)
            {
                foreach (var member in container.GetMembers())
                {
                    if (member is INamespaceSymbol ns)
                        Walk(ns);
                    else if (member is INamedTypeSymbol type && type.Locations.Any(l => l.IsInSource))
                    {
                        all.Add(type);
                        Walk(type);
                    }
                }
            }
            Walk(compilation.Assembly.GlobalNamespace);
            bool Derives(INamedTypeSymbol type, INamedTypeSymbol of)
            {
                for (var t = type.BaseType; t != null; t = t.BaseType)
                    if (SymbolEqualityComparer.Default.Equals(t, of))
                        return true;
                return false;
            }
            var algorithms = all.Where(t => t.TypeKind == TypeKind.Class && baseType != null && Derives(t, baseType)).ToList();
            return algorithms
                .Where(t => !t.IsAbstract && !t.IsGenericType &&
                            (t.InstanceConstructors.Length == 0 || t.InstanceConstructors.Any(c => c.Parameters.Length == 0 && c.DeclaredAccessibility == Microsoft.CodeAnalysis.Accessibility.Public)))
                .Select(t => new Dictionary<string, object>
                {
                    ["name"] = t.Name,
                    ["full_name"] = t.ToDisplayString(),
                    ["leaf"] = !algorithms.Any(o => !SymbolEqualityComparer.Default.Equals(o, t) && Derives(o, t)),
                })
                .ToList();
        }
    }
}
