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

namespace QuantroLean.Tools.ZorroCorpus
{
    /// <summary>
    /// <c>compile --file &lt;strategy.cs&gt; --out &lt;algorithm.dll&gt; --report &lt;compile.json&gt;</c>: compiles one
    /// translated script (tools/LiteC/litec_translate.py: class ZorroStrategy) with Roslyn into a Lean algorithm assembly,
    /// together with the Zorro shim and the Lean host (their sources ship next to this tool, folder <c>zorro_src</c>).
    /// The report lists the errors (file, id, line, message). Exit code 0 = compiled.
    /// <c>check --folder &lt;dir&gt; --report &lt;errors.csv&gt;</c>: compiles every translated script of a folder without
    /// writing assemblies, one line per error.
    /// </summary>
    public static class ZorroCompiler
    {
        public static int Run(string[] args)
        {
            var file = LeanCorpus.Program.Arg(args, "--file");
            var output = LeanCorpus.Program.Arg(args, "--out");
            var reportPath = LeanCorpus.Program.Arg(args, "--report");
            if (file == null || output == null || reportPath == null)
            {
                Console.Error.WriteLine("usage: ZorroCorpus compile --file <strategy.cs> --out <algorithm.dll> --report <compile.json>");
                return 2;
            }
            var options = new CSharpParseOptions(LanguageVersion.Latest);
            var tree = CSharpSyntaxTree.ParseText(File.ReadAllText(file), options, path: file);
            var compilation = Compile(Path.GetFileNameWithoutExtension(output), Sources(options).Append(tree), CorpusCompiler.References());
            var refused = CorpusCompiler.Refused(tree, compilation.GetSemanticModel(tree));
            var errors = Errors(compilation.GetDiagnostics(), tree);
            var emitted = false;
            if (errors.Count == 0 && refused.Count == 0)
            {
                using (var stream = File.Create(output))
                {
                    var result = compilation.Emit(stream);
                    emitted = result.Success;
                    errors = Errors(result.Diagnostics, tree);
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
            };
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report));
            return emitted ? 0 : 1;
        }

        public static int Check(string[] args)
        {
            var folder = LeanCorpus.Program.Arg(args, "--folder");
            var reportPath = LeanCorpus.Program.Arg(args, "--report");
            if (folder == null || reportPath == null)
            {
                Console.Error.WriteLine("usage: ZorroCorpus check --folder <translated scripts> --report <errors.csv>");
                return 2;
            }
            var options = new CSharpParseOptions(LanguageVersion.Latest);
            var shim = Compile("check", Sources(options), CorpusCompiler.References());
            var lines = new List<string>();
            int good = 0, bad = 0;
            foreach (var file in Directory.EnumerateFiles(folder, "*.cs").OrderBy(p => p, StringComparer.Ordinal))
            {
                var tree = CSharpSyntaxTree.ParseText(File.ReadAllText(file), options, path: file);
                var errors = Errors(shim.AddSyntaxTrees(tree).GetDiagnostics(), tree);
                if (errors.Count == 0) good++; else bad++;
                lines.AddRange(errors.Select(e => $"{Path.GetFileNameWithoutExtension(file)};{e["file"]};{e["line"]};{e["id"]};{e["message"]}"));
            }
            File.WriteAllLines(reportPath, lines);
            Console.WriteLine($"compiled {good}, with errors {bad}, errors {lines.Count}");
            return bad == 0 ? 0 : 1;
        }

        private static List<Dictionary<string, object>> Errors(IEnumerable<Diagnostic> diagnostics, SyntaxTree tree) =>
            diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error)
                .Select(d => new Dictionary<string, object>
                {
                    ["file"] = d.Location.SourceTree == tree ? "" : Path.GetFileName(d.Location.SourceTree?.FilePath ?? ""),
                    ["id"] = d.Id,
                    ["line"] = d.Location.GetLineSpan().StartLinePosition.Line + 1,
                    ["message"] = d.GetMessage(),
                })
                .ToList();

        private static CSharpCompilation Compile(string name, IEnumerable<SyntaxTree> trees, List<MetadataReference> references) =>
            CSharpCompilation.Create(name, trees, references,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                    optimizationLevel: OptimizationLevel.Release, allowUnsafe: false, concurrentBuild: false,
                    nullableContextOptions: NullableContextOptions.Disable));

        private static List<SyntaxTree> Sources(CSharpParseOptions options)
        {
            var root = Path.Combine(AppContext.BaseDirectory, "zorro_src");
            if (!Directory.Exists(root))
                throw new DirectoryNotFoundException($"ZorroCorpus: the shim sources are missing ({root}).");
            return Directory.EnumerateFiles(root, "*.cs", SearchOption.AllDirectories)
                .OrderBy(p => p, StringComparer.Ordinal)
                .Select(p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p))
                .ToList();
        }
    }
}
