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
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using QuantroLean.Tools.LeanCorpus;

namespace QuantroLean.Tools.MultiChartsCorpus
{
    /// <summary>
    /// <c>MultiChartsCorpus compile --file &lt;strategy.cs&gt; --out &lt;algorithm.dll&gt; --report &lt;compile.json&gt;
    /// [--deps &lt;folder&gt;]</c>: compiles one MultiCharts .NET file of the corpus with Roslyn into a Lean algorithm
    /// assembly, together with the PowerLanguage shim and the Lean host (their sources ship next to this tool, folder
    /// <c>mc_src</c>). The report lists the errors (file, id, line, message), the strategy classes of the file
    /// (concrete, derived from PowerLanguage.SignalObject, with a constructor taking one object) and what the file may
    /// not use (the refusals of <see cref="CorpusCompiler"/>); its file access goes to the run's sandbox folder
    /// (<see cref="CorpusCompiler.SandboxIO"/>). <c>--deps</c>: .cs files of the file's repository (its functions and
    /// helper classes) that compile into the same assembly; one that does not compile or declares a type again is left
    /// out (<c>deps_dropped</c>). Exit code 0 = compiled and nothing refused.
    /// </summary>
    public static class McCompiler
    {
        private static readonly HashSet<string> s_duplicateIds = new HashSet<string>(StringComparer.Ordinal)
        {
            "CS0101", "CS0102", "CS0111", "CS0121", "CS0229", "CS0436",
        };

        public static int Run(string[] args)
        {
            var file = LeanCorpus.Program.Arg(args, "--file");
            var output = LeanCorpus.Program.Arg(args, "--out");
            var reportPath = LeanCorpus.Program.Arg(args, "--report");
            if (file == null || output == null || reportPath == null)
            {
                Console.Error.WriteLine("usage: MultiChartsCorpus compile --file <strategy.cs> --out <algorithm.dll> --report <compile.json> [--deps <folder>]");
                return 2;
            }
            var options = new CSharpParseOptions(LanguageVersion.Latest);
            var shim = ShimTrees(options);
            var references = CorpusCompiler.References();
            var tree = CSharpSyntaxTree.ParseText(File.ReadAllText(file), options, path: file);
            var depsRoot = LeanCorpus.Program.Arg(args, "--deps");
            var deps = depsRoot != null && Directory.Exists(depsRoot)
                ? Directory.EnumerateFiles(depsRoot, "*.cs", SearchOption.AllDirectories)
                    .OrderBy(p => p, StringComparer.Ordinal)
                    .ToDictionary(p => p, p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p),
                        StringComparer.OrdinalIgnoreCase)
                : new Dictionary<string, SyntaxTree>(StringComparer.OrdinalIgnoreCase);
            string DepName(string p) => Path.GetRelativePath(depsRoot ?? "", p).Replace('\\', '/');
            var depsDropped = new List<string>();
            var depsErrors = new List<string>();
            CSharpCompilation Build() => Compile(output, shim.Concat(deps.Values).Append(tree), references);
            var compilation = Build();
            // a repository file that declares a type again (the shim's, the file's or another's) or does not compile
            // goes, one round at a time
            for (var round = 0; round < 20 && deps.Count > 0; round++)
            {
                var bad = compilation.GetDiagnostics()
                    .Where(d => d.Severity == DiagnosticSeverity.Error)
                    .SelectMany(d => new[] { d.Location }.Concat(s_duplicateIds.Contains(d.Id) ? d.AdditionalLocations : Enumerable.Empty<Location>())
                        .Select(l => (Path: l.SourceTree?.FilePath, Diagnostic: d)))
                    .Where(x => x.Path != null && deps.ContainsKey(x.Path))
                    .GroupBy(x => x.Path, StringComparer.OrdinalIgnoreCase)
                    .ToList();
                if (bad.Count == 0)
                    break;
                if (round == 0)      // what the shim or the repository lacks, before one file takes the next along
                    depsErrors.AddRange(bad.SelectMany(g => g).Select(x => $"{DepName(x.Path)}:{x.Diagnostic.Location.GetLineSpan().StartLinePosition.Line + 1} {x.Diagnostic.Id} {x.Diagnostic.GetMessage()}").Distinct().Take(200));
                foreach (var group in bad)
                {
                    deps.Remove(group.Key);
                    var first = group.First().Diagnostic;
                    depsDropped.Add($"{DepName(group.Key)} ({first.Id} {first.GetMessage()})");
                }
                compilation = Build();
            }
            // [SANDBOX-IO] file access of the corpus file and its repository files goes to the run's sandbox folder
            var sandboxed = new List<string>();
            foreach (var path in new[] { file }.Concat(deps.Keys.ToList()))
            {
                var current = compilation.SyntaxTrees.First(t => t.FilePath == path);
                var rewritten = CorpusCompiler.SandboxIO(current, compilation.GetSemanticModel(current));
                if (rewritten == current)
                    continue;
                compilation = compilation.ReplaceSyntaxTree(current, rewritten);
                if (deps.ContainsKey(path))
                    deps[path] = rewritten;
                sandboxed.Add(path == file ? "(file)" : DepName(path));
            }
            tree = compilation.SyntaxTrees.First(t => t.FilePath == file);
            var refused = CorpusCompiler.Refused(tree, compilation.GetSemanticModel(tree));
            foreach (var path in deps.Keys)
            {
                var depTree = compilation.SyntaxTrees.First(t => t.FilePath == path);
                refused.AddRange(CorpusCompiler.Refused(depTree, compilation.GetSemanticModel(depTree)).Select(r => $"{DepName(path)}: {r}"));
            }
            var errors = compilation.GetDiagnostics()
                .Where(d => d.Severity == DiagnosticSeverity.Error)
                .Select(d => new Dictionary<string, object>
                {
                    ["file"] = d.Location.SourceTree == tree ? "" : Path.GetFileName(d.Location.SourceTree?.FilePath ?? ""),
                    ["id"] = d.Id,
                    ["line"] = d.Location.GetLineSpan().StartLinePosition.Line + 1,
                    ["message"] = d.GetMessage(),
                })
                .ToList();
            var strategies = Strategies(compilation, tree);
            // [FRAMEWORK-CASTS] a floating-point value outside an integer's range becomes what the platform's cast makes of it
            var casts = new Dictionary<string, object>();
            if (LeanCorpus.Program.Arg(args, "--framework-casts") == "true" && errors.Count == 0 && refused.Count == 0)
            {
                var trees = new List<(SyntaxTree Old, SyntaxTree New)>();
                foreach (var path in new[] { file }.Concat(deps.Keys))
                {
                    var current = compilation.SyntaxTrees.First(t => t.FilePath == path);
                    var rewritten = FrameworkCasts.Rewrite(current, compilation.GetSemanticModel(current), out var count);
                    if (count == 0)
                        continue;
                    trees.Add((current, rewritten));
                    casts[path == file ? "(file)" : DepName(path)] = count;
                }
                foreach (var (old, made) in trees)
                    compilation = compilation.ReplaceSyntaxTree(old, made);
            }
            var emitted = false;
            if (errors.Count == 0 && refused.Count == 0)
            {
                using (var stream = File.Create(output))
                {
                    var result = compilation.Emit(stream);
                    emitted = result.Success;
                    if (!result.Success)
                        errors.AddRange(result.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).Select(d =>
                            new Dictionary<string, object> { ["file"] = "", ["id"] = d.Id, ["line"] = 0, ["message"] = d.GetMessage() }));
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
                ["deps"] = deps.Keys.Select(DepName).ToList(),
                ["deps_dropped"] = depsDropped,
                ["deps_errors"] = depsErrors,
                ["sandbox_io"] = sandboxed,
                ["framework_casts"] = casts,
                ["strategies"] = strategies,
            };
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report));
            return emitted ? 0 : 1;
        }

        private static CSharpCompilation Compile(string output, IEnumerable<SyntaxTree> trees, List<MetadataReference> references) =>
            CSharpCompilation.Create(
                Path.GetFileNameWithoutExtension(output),
                trees,
                references,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                    optimizationLevel: OptimizationLevel.Release, allowUnsafe: false, concurrentBuild: false,
                    nullableContextOptions: NullableContextOptions.Disable));

        private static List<SyntaxTree> ShimTrees(CSharpParseOptions options)
        {
            var root = Path.Combine(AppContext.BaseDirectory, "mc_src");
            if (!Directory.Exists(root))
                throw new DirectoryNotFoundException($"MultiChartsCorpus: the shim sources are missing ({root}).");
            return Directory.EnumerateFiles(root, "*.cs", SearchOption.AllDirectories)
                .OrderBy(p => p, StringComparer.Ordinal)
                .Select(p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p))
                .ToList();
        }

        /// <summary>The strategy classes of the corpus file the host can make, with whether another derives from it.</summary>
        private static List<Dictionary<string, object>> Strategies(CSharpCompilation compilation, SyntaxTree tree)
        {
            var baseType = compilation.GetTypeByMetadataName("PowerLanguage.SignalObject");
            if (baseType == null)
                return new List<Dictionary<string, object>>();
            var all = new List<INamedTypeSymbol>();
            void Walk(INamespaceOrTypeSymbol container)
            {
                foreach (var member in container.GetMembers())
                {
                    if (member is INamespaceSymbol ns)
                        Walk(ns);
                    else if (member is INamedTypeSymbol type && type.Locations.Any(l => l.SourceTree == tree))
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
            var strategies = all.Where(t => t.TypeKind == TypeKind.Class && Derives(t, baseType)).ToList();
            return strategies
                .Where(t => !t.IsAbstract && !t.IsGenericType &&
                            t.InstanceConstructors.Any(c => c.Parameters.Length == 1 && c.Parameters[0].Type.SpecialType == SpecialType.System_Object
                                                            && c.DeclaredAccessibility == Microsoft.CodeAnalysis.Accessibility.Public))
                .Select(t => new Dictionary<string, object>
                {
                    ["name"] = t.Name,
                    ["full_name"] = t.ToDisplayString(),
                    ["leaf"] = !strategies.Any(o => !SymbolEqualityComparer.Default.Equals(o, t) && Derives(o, t)),
                    ["iog"] = t.GetAttributes().Any(a => a.AttributeClass?.Name == "IOGModeAttribute"
                                                         && a.ConstructorArguments.Length == 1
                                                         && a.ConstructorArguments[0].Value is int v && v == 2),
                })
                .ToList();
        }
    }
}
