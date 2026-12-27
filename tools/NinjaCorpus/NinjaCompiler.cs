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
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using QuantroLean.Tools.LeanCorpus;

namespace QuantroLean.Tools.NinjaCorpus
{
    /// <summary>
    /// <c>NinjaCorpus compile --file &lt;strategy.cs&gt; --out &lt;algorithm.dll&gt; --report &lt;compile.json&gt;
    /// [--nt8-custom &lt;NinjaTrader 8\bin\Custom&gt;] [--stock-cache &lt;stock.json&gt;] [--deps &lt;folder&gt;]</c>: compiles one NinjaScript file
    /// of the corpus with Roslyn into a Lean algorithm assembly, together with the NinjaShim and the Lean host (their
    /// sources ship next to this tool, folder <c>ninja_src</c>) and NinjaTrader's stock indicators and bars types of the
    /// local installation - one assembly, as NinjaScript's partial classes only merge within one. The report lists the
    /// errors (file, id, line, message), the strategy classes of the file (concrete, derived from
    /// NinjaTrader.NinjaScript.Strategies.Strategy, with a parameterless constructor) and what the file may not use
    /// (the same refusals as <see cref="CorpusCompiler"/>); its file access goes to the run's sandbox folder
    /// (<see cref="CorpusCompiler.SandboxIO"/>, listed in <c>sandbox_io</c>). Exit code 0 = compiled and nothing refused.
    ///
    /// NinjaTrader's stock files that do not compile against the shim (members it does not have) are left out; which
    /// ones is worked out once per shim and installation and kept in the stock cache. A corpus file that declares a
    /// type of a stock file again (its own copy of a stock indicator) compiles with that stock file left out.
    ///
    /// <c>--deps</c>: a folder of .cs files from the corpus file's own repository (its indicators, enums, helper classes)
    /// that compile into the same assembly; one that does not compile, or declares a type twice, is left out (listed in
    /// <c>deps_dropped</c>), and they pass the same file sandbox and refusal rules as the corpus file: a refused one is left out
    /// too when everything else compiles without it, else the corpus file is refused with it. <c>deps_errors</c> lists the errors of the
    /// files before the first of them is left out: what the later ones follow from. The Draw methods of NinjaTrader's
    /// stock drawing tools come in as generated stubs (see <c>DrawStubs</c>).
    ///
    /// [LOST-USING] A using directive of a namespace no file declares (an indicator package its author has installed) goes
    /// (<c>usings_dropped</c>). What the file really uses of the package stays an error.
    ///
    /// [MOVED-TYPE] A type named with a namespace it is not in is read as the one type of that name the files declare: a
    /// strategy older than its author's indicators, or an indicator whose region "NinjaScript generated code" is older than the
    /// file (NinjaTrader writes it anew at every compile).
    ///
    /// <c>--framework-casts true</c>: casts of floating-point values to integers give the .NET Framework's result, on
    /// which NinjaTrader runs (<see cref="FrameworkCasts"/>, listed with their number per file in <c>framework_casts</c>).
    ///
    /// <c>--platform nt7</c>: the corpus file is a NinjaTrader 7 script. The NinjaTrader 7 layer on the shim
    /// (<c>src/Ninja7Shim</c>, shipped as <c>ninja7_src</c>) compiles in, and the corpus file and its repository files are
    /// rewritten to its names (<see cref="Nt7Source"/>); the stock indicators are NinjaTrader 8's.
    /// </summary>
    public static class NinjaCompiler
    {
        private const string Define = "NINJASHIM_NT8_BARSTYPES";
        private static readonly string[] s_barsTypes = { "@RenkoBarsType.cs", "@TickBarsType.cs", "@RangeBarsType.cs" };
        private static readonly HashSet<string> s_platformOwn = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "@Strategy.cs", "@Indicator.cs", "@MarketAnalyzerColumn.cs", "@Column.cs",
        };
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
                Console.Error.WriteLine("usage: NinjaCorpus compile --file <strategy.cs> --out <algorithm.dll> --report <compile.json> " +
                                        "[--nt8-custom <NinjaTrader 8 bin\\Custom>] [--stock-cache <stock.json>] [--deps <folder>] " +
                                        "[--platform nt8|nt7] [--framework-casts true]");
                return 2;
            }
            var platform = LeanCorpus.Program.Arg(args, "--platform") ?? "nt8";
            if (platform != "nt8" && platform != "nt7")
            {
                Console.Error.WriteLine($"NinjaCorpus: unknown --platform {platform} (nt8 or nt7).");
                return 2;
            }
            var nt7 = platform == "nt7";
            var nt8Custom = LeanCorpus.Program.Arg(args, "--nt8-custom") ?? Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "NinjaTrader 8", "bin", "Custom");
            // NT7: the symbol NinjaTrader 7 itself defines, read by the generated region of its indicators
            var options = new CSharpParseOptions(LanguageVersion.Latest,
                preprocessorSymbols: nt7 ? new[] { Define, "NT7" } : new[] { Define });
            var shim = ShimTrees(options, "ninja_src");
            if (nt7)
                shim.AddRange(ShimTrees(options, "ninja7_src"));
            var stockFiles = StockFiles(nt8Custom);
            var drawFiles = DrawFiles(nt8Custom);
            var references = CorpusCompiler.References();
            var stock = Stock(shim, stockFiles, drawFiles, references, options, LeanCorpus.Program.Arg(args, "--stock-cache"));

            var text = File.ReadAllText(file);
            var tree = CSharpSyntaxTree.ParseText(text, options, path: file);
            // [CS-DEPS] the .cs files of the corpus file's repository it uses types of (indicators, enums, helpers)
            var depsRoot = LeanCorpus.Program.Arg(args, "--deps");
            var deps = depsRoot != null && Directory.Exists(depsRoot)
                ? Directory.EnumerateFiles(depsRoot, "*.cs", SearchOption.AllDirectories)
                    .OrderBy(p => p, StringComparer.Ordinal)
                    .ToDictionary(p => p, p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p),
                        StringComparer.OrdinalIgnoreCase)
                : new Dictionary<string, SyntaxTree>(StringComparer.OrdinalIgnoreCase);
            string DepName(string p) => Path.GetRelativePath(depsRoot ?? "", p).Replace('\\', '/');
            var dropped = new List<string>();
            var depsDropped = new List<string>();
            if (nt7)
            {
                // [PLATFORM-OWN] a repository's copy of the platform's own base files, for which the layer stands: with it
                // an indicator's generated region met the wrong _indicator and the author's indicators went as broken
                foreach (var path in deps.Keys.Where(p => s_platformOwn.Contains(Path.GetFileName(p))).ToList())
                {
                    deps.Remove(path);
                    depsDropped.Add(DepName(path) + " (the platform's own file)");
                }
                var stockTypes = Nt7Source.StockTypes(stock.Values);
                var declared = Nt7Source.Declared(deps.Values.Append(tree));
                tree = Nt7Source.Rewrite(tree, declared, stockTypes);
                foreach (var path in deps.Keys.ToList())
                    deps[path] = Nt7Source.Rewrite(deps[path], declared, stockTypes);
            }
            var depsErrors = new List<string>();
            CSharpCompilation Build() =>
                ResourceLiterals(Compile(output, shim.Concat(stock.Values).Concat(deps.Values).Append(tree), references));
            var compilation = Build();
            var clashLog = new List<string>();
            // [STOCK-BEFORE-DEPS] a repository file with a type or member that is already there (in the shim, a stock
            // file, another repository file or the corpus file) goes first, one per round, the last in order: on
            // the platform the stock files always sit beside the repository's files, so a repository copy of a stock
            // type (a stub of the platform's types for building outside it) never compiled there. Only when no
            // repository file clashes any more does a clashing stock file go: then the corpus file has its own copy.
            // Until 17.12.2026 a clash that named a stock file took the stock file out first; a repository stub of
            // the platform's types took 103 stock indicators with it, and the corpus file then missed SMA.
            for (var round = 0; round < 10; round++)
            {
                var duplicates = compilation.GetDiagnostics()
                    .Where(d => d.Severity == DiagnosticSeverity.Error && s_duplicateIds.Contains(d.Id))
                    .ToList();
                foreach (var d in duplicates.Take(5))
                    clashLog.Add($"round {round}: {d.Id} " + string.Join(" + ", new[] { d.Location }
                        .Concat(d.AdditionalLocations)
                        .Select(l => l.SourceTree?.FilePath == null ? "?" : l.SourceTree.FilePath == file ? "(file)"
                            : stock.ContainsKey(l.SourceTree.FilePath) ? "stock " + Path.GetFileName(l.SourceTree.FilePath)
                            : deps.ContainsKey(l.SourceTree.FilePath) ? "dep " + DepName(l.SourceTree.FilePath)
                            : "shim " + Path.GetFileName(l.SourceTree.FilePath))) + ": " + d.GetMessage());
                var clash = duplicates
                    .SelectMany(d => new[] { d.Location }.Concat(d.AdditionalLocations))
                    .Select(l => l.SourceTree?.FilePath)
                    .Where(p => p != null && (stock.ContainsKey(p) || deps.ContainsKey(p)))
                    .Distinct()
                    .ToList();
                if (clash.Count == 0)
                    break;
                var depClash = clash.Where(deps.ContainsKey).OrderBy(p => p, StringComparer.Ordinal).ToList();
                if (depClash.Count > 0)
                {
                    // one repository file per round, the last in order: another copy among them stays
                    var last = depClash.Last();
                    deps.Remove(last);
                    depsDropped.Add(DepName(last) + " (duplicate type)");
                }
                else
                    foreach (var path in clash.Where(stock.ContainsKey))
                    {
                        stock.Remove(path);
                        dropped.Add(Path.GetFileName(path));
                    }
                compilation = Build();
            }
            // a repository file that does not compile against the shim goes (the corpus file then shows what it misses)
            var usingsDropped = new List<string>();
            void LeaveOutBroken()
            {
                for (var round = 0; round < 10; round++)
                {
                    if (Repaired(compilation, path => path == file || deps.ContainsKey(path), usingsDropped) is { Count: > 0 } lost)
                    {
                        foreach (var made in lost)
                            if (made.FilePath == file)
                                tree = made;
                            else
                                deps[made.FilePath] = made;
                        compilation = Build();
                    }
                    var bad = compilation.GetDiagnostics()
                        .Where(d => d.Severity == DiagnosticSeverity.Error && d.Location.SourceTree?.FilePath != null &&
                                    deps.ContainsKey(d.Location.SourceTree.FilePath))
                        .GroupBy(d => d.Location.SourceTree.FilePath, StringComparer.OrdinalIgnoreCase)
                        .ToList();
                    if (bad.Count == 0)
                        break;
                    if (round == 0 && depsErrors.Count == 0)
                        depsErrors = bad.SelectMany(group => group.DistinctBy(d => d.Id + d.GetMessage()).Take(12).Select(d =>
                            $"{DepName(group.Key)}:{d.Location.GetLineSpan().StartLinePosition.Line + 1} {d.Id} {d.GetMessage()}")).ToList();
                    foreach (var group in bad)
                    {
                        deps.Remove(group.Key);
                        var first = group.First();
                        depsDropped.Add($"{DepName(group.Key)} ({first.Id} {first.GetMessage()})");
                    }
                    compilation = Build();
                }
            }
            LeaveOutBroken();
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
            var model = compilation.GetSemanticModel(tree);
            var refused = CorpusCompiler.Refused(tree, model);
            // the repository files run in the same algorithm: the same refusal rules
            var denied = new Dictionary<string, List<string>>(StringComparer.OrdinalIgnoreCase);
            foreach (var path in deps.Keys)
            {
                var depTree = compilation.SyntaxTrees.First(t => t.FilePath == path);
                var why = CorpusCompiler.Refused(depTree, compilation.GetSemanticModel(depTree));
                if (why.Count > 0)
                    denied[path] = why.Select(r => $"{DepName(path)}: {r}").ToList();
            }
            if (denied.Count > 0)
            {
                // without them, when the rest does not need them
                var (full, all, listed) = (compilation, new Dictionary<string, SyntaxTree>(deps, deps.Comparer), depsDropped.Count);
                foreach (var path in denied.Keys)
                {
                    deps.Remove(path);
                    depsDropped.Add($"{DepName(path)} (refused: {denied[path][0]})");
                }
                compilation = Build();
                LeaveOutBroken();
                if (compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
                {
                    (compilation, deps) = (full, all);
                    depsDropped.RemoveRange(listed, depsDropped.Count - listed);
                    refused.AddRange(denied.Values.SelectMany(r => r));
                }
                tree = compilation.SyntaxTrees.First(t => t.FilePath == file);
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
            var strategies = Strategies(compilation, tree, shim);
            // [FRAMEWORK-CASTS] a floating-point value outside an integer's range becomes what the platform's cast makes of it
            var casts = new Dictionary<string, object>();
            if (LeanCorpus.Program.Arg(args, "--framework-casts") == "true" && errors.Count == 0 && refused.Count == 0)
            {
                var trees = new List<(SyntaxTree Old, SyntaxTree New)>();
                foreach (var path in new[] { file }.Concat(deps.Keys).Concat(stock.Keys))
                {
                    var current = compilation.SyntaxTrees.First(t => t.FilePath == path);
                    var rewritten = FrameworkCasts.Rewrite(current, compilation.GetSemanticModel(current), out var count);
                    if (count == 0)
                        continue;
                    trees.Add((current, rewritten));
                    casts[path == file ? "(file)" : deps.ContainsKey(path) ? DepName(path) : "stock " + Path.GetFileName(path)] = count;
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
                ["stock_dropped"] = dropped,
                ["stock_files"] = stock.Count,
                ["deps"] = deps.Keys.Select(DepName).ToList(),
                ["deps_dropped"] = depsDropped,
                ["deps_errors"] = depsErrors,
                ["usings_dropped"] = usingsDropped,
                ["clashes"] = clashLog,
                ["sandbox_io"] = sandboxed,
                ["framework_casts"] = casts,
                ["strategies"] = strategies,
            };
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report));
            return emitted ? 0 : 1;
        }

        /// <summary>[LOST-USING] [MOVED-TYPE] The trees of <paramref name="ours"/> without the using directives whose namespace or
        /// type does not exist, then with the types named where they are; only those that change.</summary>
        private static List<SyntaxTree> Repaired(CSharpCompilation compilation, Func<string, bool> ours, List<string> dropped)
        {
            var made = new List<SyntaxTree>();
            foreach (var group in compilation.GetDiagnostics()
                .Where(d => d.Severity == DiagnosticSeverity.Error && (d.Id == "CS0234" || d.Id == "CS0246")
                            && d.Location.SourceTree?.FilePath != null && ours(d.Location.SourceTree.FilePath))
                .GroupBy(d => d.Location.SourceTree))
            {
                var root = group.Key.GetRoot();
                var lost = group.Select(d => root.FindNode(d.Location.SourceSpan).FirstAncestorOrSelf<UsingDirectiveSyntax>())
                    .Where(u => u != null).Distinct().ToList();
                if (lost.Count == 0)
                {
                    // the whole name around the part that is missing: Indicators.Old.Name with Old gone
                    var names = group.Select(d => root.FindNode(d.Location.SourceSpan).AncestorsAndSelf().TakeWhile(n => n is NameSyntax)
                            .OfType<QualifiedNameSyntax>().LastOrDefault())
                        .Where(q => q != null).Distinct()
                        .Select(q => (Old: q, New: Declared(compilation, q.Right.Identifier.ValueText, ours)))
                        .Where(q => q.New != null).ToDictionary(q => (SyntaxNode)q.Old, q => q.New);
                    if (names.Count > 0)
                        made.Add(group.Key.WithRootAndOptions(root.ReplaceNodes(names.Keys, (old, _) => SyntaxFactory.ParseTypeName(names[old])
                            .WithTriviaFrom(old)), group.Key.Options));
                    continue;
                }
                dropped.AddRange(lost.Select(u => Path.GetFileName(group.Key.FilePath) + ": " + u.WithoutTrivia()));
                made.Add(group.Key.WithRootAndOptions(root.RemoveNodes(lost, SyntaxRemoveOptions.KeepExteriorTrivia
                    | SyntaxRemoveOptions.KeepDirectives | SyntaxRemoveOptions.KeepEndOfLine), group.Key.Options));
            }
            return made;
        }

        /// <summary>The full name of the one type of this name the trees of <paramref name="ours"/> declare; null when there is none
        /// or more than one.</summary>
        private static string Declared(CSharpCompilation compilation, string name, Func<string, bool> ours)
        {
            var types = compilation.GetSymbolsWithName(name, SymbolFilter.Type).OfType<INamedTypeSymbol>()
                .Where(t => t.DeclaringSyntaxReferences.Any(r => ours(r.SyntaxTree.FilePath))).ToList();
            return types.Count == 1 ? types[0].ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat) : null;
        }

        private static CSharpCompilation Compile(string output, IEnumerable<SyntaxTree> trees, List<MetadataReference> references) =>
            CSharpCompilation.Create(
                Path.GetFileNameWithoutExtension(output),
                trees,
                references,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                    optimizationLevel: OptimizationLevel.Release, allowUnsafe: false, concurrentBuild: false,
                    nullableContextOptions: NullableContextOptions.Disable));

        /// <summary>NinjaTrader's localized display texts (<c>Custom.Resource.X</c>, used for names, descriptions and
        /// categories) are a resource class of its own installation that the shim has only a few entries of: a name the
        /// shim's Resource class does not have becomes the string "X" - a display text, no value a strategy trades on.</summary>
        private static CSharpCompilation ResourceLiterals(CSharpCompilation compilation)
        {
            var groups = compilation.GetDiagnostics()
                .Where(d => d.Id == "CS0117" && d.Location.SourceTree != null)
                .GroupBy(d => d.Location.SourceTree)
                .ToList();
            foreach (var group in groups)
            {
                var tree = group.Key;
                var model = compilation.GetSemanticModel(tree);
                var root = tree.GetRoot();
                var accesses = new List<MemberAccessExpressionSyntax>();
                foreach (var diagnostic in group)
                {
                    var node = root.FindNode(diagnostic.Location.SourceSpan, getInnermostNodeForTie: true);
                    var access = node as MemberAccessExpressionSyntax ?? node.Parent as MemberAccessExpressionSyntax;
                    if (access == null || accesses.Contains(access))
                        continue;
                    if (model.GetSymbolInfo(access.Expression).Symbol is INamedTypeSymbol type && type.Name == "Resource")
                        accesses.Add(access);
                }
                if (accesses.Count == 0)
                    continue;
                var rewritten = root.ReplaceNodes(accesses, (original, _) =>
                    SyntaxFactory.LiteralExpression(SyntaxKind.StringLiteralExpression,
                        SyntaxFactory.Literal(original.Name.Identifier.ValueText)).WithTriviaFrom(original));
                compilation = compilation.ReplaceSyntaxTree(tree, tree.WithRootAndOptions(rewritten, tree.Options));
            }
            return compilation;
        }

        /// <summary>The sources shipped next to this tool in a folder: <c>ninja_src</c> = the NinjaShim and the Lean host,
        /// <c>ninja7_src</c> = the NinjaTrader 7 layer.</summary>
        private static List<SyntaxTree> ShimTrees(CSharpParseOptions options, string folder)
        {
            var root = Path.Combine(AppContext.BaseDirectory, folder);
            if (!Directory.Exists(root))
                throw new DirectoryNotFoundException($"NinjaCorpus: the shim sources are missing ({root}).");
            return Directory.EnumerateFiles(root, "*.cs", SearchOption.AllDirectories)
                .OrderBy(p => p, StringComparer.Ordinal)
                .Select(p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p))
                .ToList();
        }

        /// <summary>NinjaTrader's stock indicators (every Indicators\@*.cs) and the hosted bars types.</summary>
        private static List<string> StockFiles(string nt8Custom)
        {
            var indicators = Path.Combine(nt8Custom, "Indicators");
            if (!File.Exists(Path.Combine(indicators, "@SMA.cs")))
                throw new FileNotFoundException(
                    $"NinjaCorpus: NinjaTrader 8 not found ({indicators}\\@SMA.cs). Pass --nt8-custom <NinjaTrader 8 bin\\Custom>.");
            var files = Directory.EnumerateFiles(indicators, "@*.cs").ToList();
            files.AddRange(s_barsTypes.Select(b => Path.Combine(nt8Custom, "BarsTypes", b)).Where(File.Exists));
            files.Sort(StringComparer.Ordinal);
            return files;
        }

        /// <summary>NinjaTrader's stock drawing tools (DrawingTools\@*.cs): only their <c>Draw</c> methods are used.</summary>
        private static List<string> DrawFiles(string nt8Custom)
        {
            var folder = Path.Combine(nt8Custom, "DrawingTools");
            var files = Directory.Exists(folder) ? Directory.EnumerateFiles(folder, "@*.cs").ToList() : new List<string>();
            files.Sort(StringComparer.Ordinal);
            return files;
        }

        /// <summary>The stock files that compile together with the shim: every stock file, less those with an error, until
        /// none is left with one; beside them the Draw stubs (<see cref="DrawStubs"/>), less the members with an error.
        /// The cache holds the result for the same shim sources and stock files.</summary>
        private static Dictionary<string, SyntaxTree> Stock(List<SyntaxTree> shim, List<string> files, List<string> drawFiles,
            List<MetadataReference> references, CSharpParseOptions options, string cachePath)
        {
            var key = Key(shim, files.Concat(drawFiles).ToList());
            HashSet<string> keep = null;
            var drawDrop = new SortedSet<string>(StringComparer.Ordinal);
            if (cachePath != null && File.Exists(cachePath))
            {
                try
                {
                    using var doc = JsonDocument.Parse(File.ReadAllText(cachePath));
                    if (doc.RootElement.GetProperty("key").GetString() == key)
                    {
                        keep = new HashSet<string>(doc.RootElement.GetProperty("keep").EnumerateArray().Select(e => e.GetString()),
                            StringComparer.OrdinalIgnoreCase);
                        foreach (var e in doc.RootElement.GetProperty("draw_dropped").EnumerateArray())
                            drawDrop.Add(e.GetString());
                    }
                }
                // [STOCK-CACHE-RACE] parallel compiles of one corpus run share the cache: a file another process is
                // replacing reads as no cache, the stock files are then checked here as on the first run
                catch (Exception e) when (e is JsonException || e is KeyNotFoundException || e is InvalidOperationException
                                          || e is IOException || e is UnauthorizedAccessException)
                {
                    keep = null;
                    drawDrop.Clear();
                }
            }
            var drawPath = Path.Combine(Path.GetDirectoryName(files[0]) ?? "", "..", "DrawingTools", "@Draw.stubs.cs");
            var draw = DrawStubs(shim, drawFiles, options, drawPath, drawDrop);
            var trees = files.Where(f => keep == null || keep.Contains(Path.GetFileName(f)))
                .ToDictionary(f => f, f => CSharpSyntaxTree.ParseText(File.ReadAllText(f), options, path: f), StringComparer.OrdinalIgnoreCase);
            if (keep != null)
            {
                trees[drawPath] = draw;
                return trees;
            }
            // the Draw stubs first, against the shim alone: a member with an error goes
            for (var round = 0; round < 10; round++)
            {
                var compilation = Compile("draw", shim.Append(draw), references);
                var bad = compilation.GetDiagnostics()
                    .Where(d => d.Severity == DiagnosticSeverity.Error && d.Location.SourceTree == draw)
                    .Select(d => MemberKey(draw.GetRoot().FindNode(d.Location.SourceSpan, getInnermostNodeForTie: true)))
                    .Where(k => k != null)
                    .ToList();
                if (bad.Count == 0)
                    break;
                foreach (var k in bad)
                    drawDrop.Add(k);
                draw = DrawStubs(shim, drawFiles, options, drawPath, drawDrop);
            }
            var left = new SortedDictionary<string, string>(StringComparer.Ordinal);
            // [STOCK-LEFT-OUT-ERRORS] every distinct error of a stock file left out, so the shim gap behind it shows whole
            var leftErrors = new SortedDictionary<string, List<string>>(StringComparer.Ordinal);
            for (var round = 0; round < 40; round++)
            {
                var compilation = ResourceLiterals(Compile("stock", shim.Append(draw).Concat(trees.Values), references));
                var bad = compilation.GetDiagnostics()
                    .Where(d => d.Severity == DiagnosticSeverity.Error)
                    .Where(d => d.Location.SourceTree?.FilePath != null && trees.ContainsKey(d.Location.SourceTree.FilePath))
                    .GroupBy(d => d.Location.SourceTree.FilePath, StringComparer.OrdinalIgnoreCase)
                    .ToList();
                if (bad.Count == 0)
                    break;
                foreach (var group in bad)
                {
                    trees.Remove(group.Key);
                    var first = group.First();
                    left[Path.GetFileName(group.Key)] = $"{first.Id} {first.GetMessage()}";
                    leftErrors[Path.GetFileName(group.Key)] = group
                        .Select(d => $"{d.Location.GetLineSpan().StartLinePosition.Line + 1} {d.Id} {d.GetMessage()}")
                        .Distinct().Take(60).ToList();
                }
            }
            if (cachePath != null)
            {
                var json = JsonSerializer.Serialize(new Dictionary<string, object>
                {
                    ["key"] = key,
                    ["keep"] = trees.Keys.Select(Path.GetFileName).OrderBy(n => n, StringComparer.Ordinal).ToList(),
                    ["left_out"] = left,
                    ["left_out_errors"] = leftErrors,
                    ["draw_dropped"] = drawDrop.ToList(),
                });
                var temp = cachePath + "." + Environment.ProcessId + ".tmp";
                File.WriteAllText(temp, json);
                // [STOCK-CACHE-RACE] another compile may hold the cache open for reading: retry, and if it stays
                // locked leave the cache to the process that wrote it (same key, same content) and drop our copy
                for (var attempt = 1; ; attempt++)
                {
                    try
                    {
                        File.Move(temp, cachePath, overwrite: true);
                        break;
                    }
                    catch (Exception e) when (e is IOException || e is UnauthorizedAccessException)
                    {
                        if (attempt >= 20)
                        {
                            File.Delete(temp);
                            break;
                        }
                        System.Threading.Thread.Sleep(50 * attempt);
                    }
                }
            }
            trees[drawPath] = draw;
            return trees;
        }

        /// <summary>The <c>Draw</c> methods of NinjaTrader's stock drawing tools as stubs, one generated file: the same
        /// signatures, each returns a new drawing object of its return type with the tag and its anchors set from the
        /// call through the shim's Draw.Place ([DRAW-ANCHORS]; a backtest draws nothing).
        /// Overloads the shim's Draw class has are left to it; a return type the shim does not have becomes an empty class
        /// derived from the shim's DrawingTool. <paramref name="drop"/> lists members to leave out (see
        /// <see cref="MemberKey"/>).</summary>
        private static SyntaxTree DrawStubs(List<SyntaxTree> shim, List<string> drawFiles, CSharpParseOptions options,
            string path, ISet<string> drop)
        {
            const string ns = "NinjaTrader.NinjaScript.DrawingTools";
            var shimTypes = new HashSet<string>(StringComparer.Ordinal);
            var have = new HashSet<string>(StringComparer.Ordinal);
            foreach (var tree in shim)
                foreach (var type in tree.GetRoot().DescendantNodes().OfType<BaseTypeDeclarationSyntax>())
                {
                    if (Namespace(type) != ns)
                        continue;
                    shimTypes.Add(type.Identifier.ValueText);
                    if (type is ClassDeclarationSyntax c && c.Identifier.ValueText == "Draw")
                        foreach (var m in c.Members.OfType<MethodDeclarationSyntax>())
                            have.Add(MethodKey(m));
                }
            var usings = new SortedSet<string>(StringComparer.Ordinal);
            var methods = new List<string>();
            var returnTypes = new SortedSet<string>(StringComparer.Ordinal);
            var enums = new SortedDictionary<string, string>(StringComparer.Ordinal);
            foreach (var file in drawFiles)
            {
                var root = CSharpSyntaxTree.ParseText(File.ReadAllText(file), options, path: file).GetRoot();
                foreach (var u in root.DescendantNodes().OfType<UsingDirectiveSyntax>())
                    if (u.Alias == null && u.StaticKeyword.IsKind(SyntaxKind.None) && !drop.Contains("U:" + u.Name))
                        usings.Add(u.Name.ToString());
                // public enums of the drawing tools namespace (parameter types such as TextPositionFine): names only
                foreach (var e in root.DescendantNodes().OfType<EnumDeclarationSyntax>())
                {
                    var name = e.Identifier.ValueText;
                    if (e.Modifiers.Any(SyntaxKind.PublicKeyword) && e.Parent is BaseNamespaceDeclarationSyntax &&
                        Namespace(e) == ns && !shimTypes.Contains(name) && !drop.Contains("E:" + name))
                        enums[name] = $"   public enum {name} {{ {string.Join(", ", e.Members.Select(m => m.Identifier.ValueText))} }}";
                }
                foreach (var c in root.DescendantNodes().OfType<ClassDeclarationSyntax>().Where(c => c.Identifier.ValueText == "Draw"))
                    foreach (var m in c.Members.OfType<MethodDeclarationSyntax>())
                    {
                        if (!m.Modifiers.Any(SyntaxKind.PublicKeyword) || !m.Modifiers.Any(SyntaxKind.StaticKeyword) ||
                            m.TypeParameterList != null)
                            continue;
                        var k = MethodKey(m);
                        if (have.Contains(k) || drop.Contains(k))
                            continue;
                        have.Add(k);
                        var returnType = Simple(m.ReturnType.ToString());
                        var hasTag = m.ParameterList.Parameters.Any(p => p.Identifier.ValueText == "tag");
                        var body = returnType == "void" ? "{ }"
                            : $"=> Place(new {returnType}(){(hasTag ? " { Tag = tag }" : "")}, {PlaceArguments(m)});";
                        methods.Add($"      public static {returnType} {m.Identifier.ValueText}{m.ParameterList.ToFullString().Trim()} {body}");
                        if (returnType != "void" && !shimTypes.Contains(returnType))
                            returnTypes.Add(returnType);
                    }
            }
            var text = new StringBuilder();
            text.AppendLine("// generated by NinjaCorpus from the Draw methods of the local NinjaTrader 8 drawing tools");
            foreach (var u in usings)
                text.AppendLine($"using {u};");
            text.AppendLine($"namespace {ns}");
            text.AppendLine("{");
            foreach (var e in enums.Values)
                text.AppendLine(e);
            foreach (var t in returnTypes.Where(t => !drop.Contains("T:" + t)))
                text.AppendLine($"   public class {t} : DrawingTool {{ }}");
            text.AppendLine("   public static partial class Draw");
            text.AppendLine("   {");
            foreach (var m in methods)
                text.AppendLine(m);
            text.AppendLine("   }");
            text.AppendLine("}");
            return CSharpSyntaxTree.ParseText(text.ToString(), options, path: path, encoding: Encoding.UTF8);
        }

        /// <summary>[DRAW-ANCHORS] The arguments of the shim's Draw.Place for a generated Draw stub: its owner, start and
        /// end price, bars ago and time, taken from the stub's parameters by the names the platform's Draw methods use
        /// (NaN, int.MinValue and default where the method has none).</summary>
        private static string PlaceArguments(MethodDeclarationSyntax m)
        {
            var types = m.ParameterList.Parameters.ToDictionary(p => p.Identifier.ValueText,
                p => Simple(p.Type?.ToString() ?? ""), StringComparer.Ordinal);
            string Pick(string type, string fallback, params string[] names)
                => names.FirstOrDefault(n => types.TryGetValue(n, out var t) && t == type) ?? fallback;
            return string.Join(", ",
                types.ContainsKey("owner") ? "owner" : "null",
                Pick("double", "double.NaN", "startY", "y"), Pick("double", "double.NaN", "endY", "y"),
                Pick("int", "int.MinValue", "startBarsAgo", "barsAgo"), Pick("int", "int.MinValue", "endBarsAgo", "barsAgo"),
                Pick("DateTime", "default(System.DateTime)", "startTime", "time"),
                Pick("DateTime", "default(System.DateTime)", "endTime", "time"));
        }

        /// <summary>The key of the generated member a node lies in: "M:" + method signature, "T:" + class, "U:" + using.</summary>
        private static string MemberKey(SyntaxNode node)
        {
            foreach (var n in node.AncestorsAndSelf())
            {
                if (n is MethodDeclarationSyntax m)
                    return MethodKey(m);
                if (n is ClassDeclarationSyntax c && c.Identifier.ValueText != "Draw")
                    return "T:" + c.Identifier.ValueText;
                if (n is EnumDeclarationSyntax e)
                    return "E:" + e.Identifier.ValueText;
                if (n is UsingDirectiveSyntax u)
                    return "U:" + u.Name;
            }
            return null;
        }

        /// <summary>Name and parameter types of a method, the types without namespaces.</summary>
        private static string MethodKey(MethodDeclarationSyntax m) =>
            "M:" + m.Identifier.ValueText + "(" + string.Join(",", m.ParameterList.Parameters.Select(p => Simple(p.Type?.ToString() ?? ""))) + ")";

        private static string Simple(string type) =>
            System.Text.RegularExpressions.Regex.Replace(type.Replace(" ", ""), @"\b[A-Za-z_][A-Za-z0-9_]*\.", "");

        private static string Namespace(SyntaxNode node) =>
            string.Join(".", node.Ancestors().OfType<BaseNamespaceDeclarationSyntax>().Reverse().Select(n => n.Name.ToString()));

        /// <summary>SHA-256 over the shim sources and the stock files, names and contents.</summary>
        private static string Key(List<SyntaxTree> shim, List<string> files)
        {
            using var sha = SHA256.Create();
            var parts = shim.Select(t => Path.GetFileName(t.FilePath) + "\n" + t.GetText())
                .Concat(files.Select(f => Path.GetFileName(f) + "\n" + File.ReadAllText(f)));
            var bytes = Encoding.UTF8.GetBytes(string.Join("\u0001", parts));
            return Convert.ToHexString(sha.ComputeHash(bytes));
        }

        /// <summary>The strategy classes of the corpus file that the host can make, with whether another derives from it. A
        /// class of the shim that the file only adds members to (NinjaTrader 7's partial Strategy) is none of them.</summary>
        private static List<Dictionary<string, object>> Strategies(CSharpCompilation compilation, SyntaxTree tree, List<SyntaxTree> shim)
        {
            var shimTrees = new HashSet<SyntaxTree>(shim);
            var baseType = compilation.GetTypeByMetadataName("NinjaTrader.NinjaScript.Strategies.Strategy");
            if (baseType == null)
                return new List<Dictionary<string, object>>();
            var all = new List<INamedTypeSymbol>();
            void Walk(INamespaceOrTypeSymbol container)
            {
                foreach (var member in container.GetMembers())
                {
                    if (member is INamespaceSymbol ns)
                        Walk(ns);
                    else if (member is INamedTypeSymbol type && type.Locations.Any(l => l.SourceTree == tree)
                             && !type.Locations.Any(l => shimTrees.Contains(l.SourceTree)))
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
                            (t.InstanceConstructors.Length == 0 || t.InstanceConstructors.Any(c => c.Parameters.Length == 0 && c.DeclaredAccessibility == Microsoft.CodeAnalysis.Accessibility.Public)))
                .Select(t => new Dictionary<string, object>
                {
                    ["name"] = t.Name,
                    ["full_name"] = t.ToDisplayString(),
                    ["leaf"] = !strategies.Any(o => !SymbolEqualityComparer.Default.Equals(o, t) && Derives(o, t)),
                })
                .ToList();
        }
    }
}
