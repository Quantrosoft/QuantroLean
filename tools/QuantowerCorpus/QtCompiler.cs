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
using Microsoft.CodeAnalysis.CSharp.Syntax;
using QuantroLean.Tools.LeanCorpus;

namespace QuantroLean.Tools.QuantowerCorpus
{
    /// <summary>
    /// <c>QuantowerCorpus compile --file &lt;strategy.cs&gt; --out &lt;algorithm.dll&gt; --report &lt;compile.json&gt;
    /// [--deps &lt;folder&gt;]</c>: compiles one Quantower strategy of the corpus with Roslyn into a Lean algorithm
    /// assembly, together with the Quantower shim and the Lean host (their sources ship next to this tool, folder
    /// <c>qt_src</c>). The clock, timers, delays and threads of the file follow the run's time
    /// (<see cref="SimulatedTime"/>), its file access goes to the run's sandbox folder
    /// and its requests to a network that is not there (<see cref="CorpusCompiler.SandboxIO"/>). The report lists the errors (file, id, line, message), the strategy
    /// classes of the file (concrete, derived from TradingPlatform.BusinessLayer.Strategy, with a parameterless
    /// constructor) and what the file may not use. <c>--deps</c>: .cs files of the file's repository that compile into
    /// the same assembly; one that does not compile or declares a type again is left out (<c>deps_dropped</c>). Exit
    /// code 0 = compiled and nothing refused.
    /// </summary>
    public static class QtCompiler
    {
        private const string ShimNamespace = "QuantroLean.QuantowerShim";

        private static readonly HashSet<string> s_duplicateIds = new HashSet<string>(StringComparer.Ordinal)
        {
            "CS0101", "CS0102", "CS0111", "CS0121", "CS0229", "CS0436",
        };

        // [SIM-CLOCK] types written as the shim's type of the run's time
        private static readonly Dictionary<string, string> s_timeTypes = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["System.Threading.Timer"] = "SimThreadingTimer",
            ["System.Timers.Timer"] = "SimTimersTimer",
            ["System.Diagnostics.Stopwatch"] = "SimStopwatch",
            ["System.Threading.Thread"] = "SimThread",
        };

        // static members read from the run's clock
        private static readonly Dictionary<string, string> s_timeMembers = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["System.DateTime.UtcNow"] = "SimClock.UtcNow",
            ["System.DateTime.Now"] = "SimClock.Now",
            ["System.DateTime.Today"] = "SimClock.Today",
            ["System.DateTimeOffset.UtcNow"] = "SimClock.OffsetUtcNow",
            ["System.DateTimeOffset.Now"] = "SimClock.OffsetNow",
            ["System.Environment.TickCount"] = "SimClock.TickCount",
            ["System.Environment.TickCount64"] = "SimClock.TickCount64",
        };

        public static int Run(string[] args)
        {
            var file = LeanCorpus.Program.Arg(args, "--file");
            var output = LeanCorpus.Program.Arg(args, "--out");
            var reportPath = LeanCorpus.Program.Arg(args, "--report");
            if (file == null || output == null || reportPath == null)
            {
                Console.Error.WriteLine("usage: QuantowerCorpus compile --file <strategy.cs> --out <algorithm.dll> --report <compile.json> [--deps <folder>]");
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
            CSharpCompilation Build() => Compile(output, shim.Concat(deps.Values).Append(tree), references);
            var compilation = Build();
            // [IMPLICIT-USINGS] a project of the .NET SDK gives its files the common usings: a file that does not compile and
            // does not even name System gets them
            var broken = compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error)
                .Select(d => d.Location.SourceTree).Where(t => t != null).ToHashSet();
            var implicitUsings = new List<string>();
            foreach (var path in new[] { file }.Concat(deps.Keys.ToList()))
            {
                var current = path == file ? tree : deps[path];
                if (!broken.Contains(current) || !(current.GetRoot() is CompilationUnitSyntax unit)
                    || unit.DescendantNodes().OfType<UsingDirectiveSyntax>().Any(u => u.Alias == null && u.Name?.ToString() == "System"))
                    continue;
                var given = SyntaxFactory.ParseCompilationUnit("using System; using System.Collections.Generic; using System.IO; using System.Linq; "
                    + "using System.Net.Http; using System.Threading; using System.Threading.Tasks; ", options: options).Usings;
                var changed = current.WithRootAndOptions(unit.AddUsings(given.ToArray()), options);
                if (path == file)
                    tree = changed;
                else
                    deps[path] = changed;
                implicitUsings.Add(path == file ? "(file)" : DepName(path));
            }
            if (implicitUsings.Count > 0)
                compilation = Build();
            var usings = MissingUsings(compilation, deps.Values.Append(tree), options);  // [MISSING-USING]
            if (usings != null)
            {
                shim = shim.Append(usings).ToList();
                compilation = Build();
            }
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
                foreach (var group in bad)
                {
                    deps.Remove(group.Key);
                    var first = group.First().Diagnostic;
                    depsDropped.Add($"{DepName(group.Key)} ({first.Id} {first.GetMessage()})");
                }
                compilation = Build();
            }
            var sandboxed = new List<string>();
            var simulated = new List<string>();
            foreach (var path in new[] { file }.Concat(deps.Keys.ToList()))
            {
                var name = path == file ? "(file)" : DepName(path);
                void Replace(Func<SyntaxTree, SemanticModel, SyntaxTree> rewrite, List<string> changed)
                {
                    var current = compilation.SyntaxTrees.First(t => t.FilePath == path);
                    var rewritten = rewrite(current, compilation.GetSemanticModel(current));
                    if (rewritten == current)
                        return;
                    compilation = compilation.ReplaceSyntaxTree(current, rewritten);
                    if (deps.ContainsKey(path))
                        deps[path] = rewritten;
                    changed.Add(name);
                }
                Replace(SimulatedTime, simulated);             // [SIM-CLOCK]
                Replace(CorpusCompiler.SandboxIO, sandboxed);  // [SANDBOX-IO]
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
                ["implicit_usings"] = implicitUsings,
                ["sandbox_io"] = sandboxed,
                ["sim_clock"] = simulated,
                ["strategies"] = strategies,
            };
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report));
            return emitted ? 0 : 1;
        }

        /// <summary>[MISSING-USING] A using of a namespace no file at hand declares stops the whole file even when nothing of
        /// it is used (a repository file that was not collected): the namespace is declared empty, so only a type that is
        /// really missing is an error. A strategy that overrides OnInitializeMetrics(Meter) without the using of Meter gets
        /// it. Null = nothing to add.</summary>
        private static SyntaxTree MissingUsings(CSharpCompilation compilation, IEnumerable<SyntaxTree> trees, CSharpParseOptions options)
        {
            var add = new SortedSet<string>(StringComparer.Ordinal);
            foreach (var tree in trees)
            {
                var model = compilation.GetSemanticModel(tree);
                foreach (var directive in tree.GetRoot().DescendantNodes().OfType<UsingDirectiveSyntax>())
                    if (directive.Alias == null && directive.StaticKeyword.IsKind(SyntaxKind.None) && directive.Name != null
                        && model.GetSymbolInfo(directive.Name).Symbol == null)
                        add.Add($"namespace {directive.Name} {{ }}");
                if (tree.GetRoot().DescendantNodes().OfType<MethodDeclarationSyntax>().Any(m => m.Identifier.ValueText == "OnInitializeMetrics"
                        && m.ParameterList.Parameters.Any(p => p.Type != null && p.Type.ToString() == "Meter" && model.GetTypeInfo(p.Type).Type is null or IErrorTypeSymbol)))
                    add.Add("global using Meter = System.Diagnostics.Metrics.Meter;");
            }
            return add.Count == 0 ? null : CSharpSyntaxTree.ParseText(string.Join('\n', add), options, path: "MissingUsings.cs");
        }

        /// <summary>[SIM-CLOCK] The tree with the computer's clock, timers, stopwatches, threads, Task.Run and Task.Delay
        /// written as the shim's types that follow the run's time - the same tree when it has none.</summary>
        private static SyntaxTree SimulatedTime(SyntaxTree tree, SemanticModel model)
        {
            var root = tree.GetRoot();
            var targets = new Dictionary<SyntaxNode, string>();
            static string FullName(ISymbol symbol) => symbol.OriginalDefinition.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat).Replace("global::", "");
            foreach (var name in root.DescendantNodes().OfType<SimpleNameSyntax>())
            {
                var symbol = model.GetSymbolInfo(name).Symbol ?? model.GetSymbolInfo(name).CandidateSymbols.FirstOrDefault();
                if (symbol is INamedTypeSymbol type)
                {
                    if (s_timeTypes.TryGetValue(FullName(type), out var shimType))
                        targets[Qualified(name)] = shimType;
                }
                else if (symbol != null && symbol.IsStatic && symbol.ContainingType != null && name.Parent is MemberAccessExpressionSyntax access && access.Name == name)
                {
                    var owner = FullName(symbol.ContainingType);
                    if (s_timeMembers.TryGetValue(owner + "." + symbol.Name, out var member))
                        targets[access] = member;
                    else if (owner == "System.Threading.Tasks.Task" && symbol.Name is "Run" or "Delay")
                        targets[access.Expression] = "SimTask";
                }
            }
            // the folder and name of the program the strategy runs in
            foreach (var access in root.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
                if (access.Name.Identifier.ValueText is "BaseDirectory" or "FriendlyName"
                    && model.GetSymbolInfo(access).Symbol?.ContainingType is { } owner && FullName(owner) == "System.AppDomain")
                    targets[access] = "SimProgram." + access.Name.Identifier.ValueText;
            if (targets.Count == 0)
                return tree;
            var rewritten = root.ReplaceNodes(targets.Keys, (original, _) =>
            {
                var full = "global::" + ShimNamespace + "." + targets[original];
                return (original is TypeSyntax && !(original.Parent is MemberAccessExpressionSyntax) ? SyntaxFactory.ParseTypeName(full) : SyntaxFactory.ParseExpression(full))
                    .WithTriviaFrom(original);
            });
            return tree.WithRootAndOptions(rewritten, tree.Options);
        }

        /// <summary>The whole qualified mention of a type (System.Threading.Timer), not only its last part.</summary>
        private static SyntaxNode Qualified(SimpleNameSyntax name)
        {
            SyntaxNode node = name;
            if (name.Parent is QualifiedNameSyntax q && q.Right == name)
                node = q;
            else if (name.Parent is MemberAccessExpressionSyntax m && m.Name == name)
                node = m;
            else if (name.Parent is AliasQualifiedNameSyntax a && a.Name == name)
                node = a;
            while (node.Parent is QualifiedNameSyntax q2 && q2.Right == node)
                node = q2;
            return node;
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
            var root = Path.Combine(AppContext.BaseDirectory, "qt_src");
            if (!Directory.Exists(root))
                throw new DirectoryNotFoundException($"QuantowerCorpus: the shim sources are missing ({root}).");
            return Directory.EnumerateFiles(root, "*.cs", SearchOption.AllDirectories)
                .OrderBy(p => p, StringComparer.Ordinal)
                .Select(p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p))
                .ToList();
        }

        /// <summary>The strategy classes of the corpus file the host can make, with whether another derives from it.</summary>
        private static List<Dictionary<string, object>> Strategies(CSharpCompilation compilation, SyntaxTree tree)
        {
            var baseType = compilation.GetTypeByMetadataName("TradingPlatform.BusinessLayer.Strategy");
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
                .Where(t => !t.IsAbstract && !t.IsGenericType && t.InstanceConstructors.Any(c => c.Parameters.Length == 0))
                .Select(t => new Dictionary<string, object>
                {
                    ["name"] = t.Name,
                    ["full_name"] = t.ToDisplayString(),
                    ["leaf"] = !strategies.Any(o => !SymbolEqualityComparer.Default.Equals(o, t) && Derives(o, t)),
                    ["symbols"] = Members(t, "Symbol"),
                    ["periods"] = Members(t, "Period"),
                })
                .ToList();
        }

        /// <summary>The inputs of a type of the platform (Symbol, Period), for the plan of the runs.</summary>
        private static List<string> Members(INamedTypeSymbol type, string kind)
        {
            var found = new List<string>();
            for (var t = type; t != null; t = t.BaseType)
                found.AddRange(t.GetMembers()
                    .Where(m => m.GetAttributes().Any(a => a.AttributeClass?.Name == "InputParameterAttribute"))
                    .Where(m => ((m as IFieldSymbol)?.Type ?? (m as IPropertySymbol)?.Type)?.Name == kind)
                    .Select(m => m.Name));
            return found;
        }
    }
}
