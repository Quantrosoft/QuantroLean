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
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Tests.PineCompilerBindTest
{
    /// <summary>
    /// Parses and binds every .pine file under the given files and directories and sorts each into one class:
    /// <c>ok</c> (bound without findings), <c>error</c> (the binder rejects it), <c>unsupported</c> (Pine v1-v4 or a
    /// library import), <c>parse-failed</c>, <c>internal</c> (the binder threw). Scripts published on TradingView
    /// compiled there, so every error on one of them is a gap of this compiler (catalog or binder), not of the script.
    /// The report groups the first error of every script by its message with the names masked, most frequent first.
    /// The last line is <c>[BINDTEST][END] files=N ok=N error=N expected_error=N missed_expected=N unsupported=N
    /// parse_failed=N internal=N skipped=N expressions=N any_pct=X ms=N</c>; exit code 0 when no script has an
    /// unexpected error or an internal failure, every expected error occurred, and there was a script.
    /// Options: <c>--quiet</c> prints the summary only, <c>--all</c> prints every diagnostic of every script,
    /// <c>--skip &lt;file name&gt;</c> leaves a file out, <c>--expect-error &lt;file name&gt;</c> names a script that
    /// must be rejected (TradingView's documentation shows some examples as compilation errors), <c>--examples N</c>
    /// examples per message (default 3).
    /// Test inputs that are not ours are passed by path and never copied into the repository.
    /// </summary>
    internal static class Program
    {
        private static int Main(string[] args)
        {
            bool quiet = false;
            bool all = false;
            int examples = 3;
            var paths = new List<string>();
            var skipNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var expectErrorNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < args.Length; i++)
            {
                string arg = args[i];
                if (arg == "--quiet")
                    quiet = true;
                else if (arg == "--all")
                    all = true;
                else if (arg == "--skip" && i + 1 < args.Length)
                    skipNames.Add(args[++i]);
                else if (arg == "--expect-error" && i + 1 < args.Length)
                    expectErrorNames.Add(args[++i]);
                else if (arg == "--examples" && i + 1 < args.Length)
                    examples = int.Parse(args[++i]);
                else
                    paths.Add(arg);
            }
            if (paths.Count == 0)
            {
                Console.Error.WriteLine("usage: PineCompiler.BindTest [--quiet] [--all] [--examples N] [--skip <file name>]... [--expect-error <file name>]... <file-or-directory>...");
                return 2;
            }

            var files = new List<string>();
            foreach (var path in paths)
            {
                if (Directory.Exists(path))
                    files.AddRange(Directory.EnumerateFiles(path, "*.pine", SearchOption.AllDirectories));
                else if (File.Exists(path))
                    files.Add(path);
                else
                {
                    Console.Error.WriteLine($"not found: {path}");
                    return 2;
                }
            }
            int skipped = files.RemoveAll(f => skipNames.Contains(Path.GetFileName(f)));
            files.Sort(StringComparer.Ordinal);

            var catalog = BuiltinCatalog.Default;
            Console.WriteLine($"[BINDTEST] catalog: {catalog.FunctionCount} functions, {catalog.OverloadCount} overloads, {catalog.VariableCount} variables and constants");
            int ok = 0, errors = 0, expectedErrors = 0, unsupported = 0, parseFailed = 0, internalFailures = 0;
            var missedExpected = files.Where(f => expectErrorNames.Contains(Path.GetFileName(f))).ToHashSet(StringComparer.Ordinal);
            long expressions = 0, anyExpressions = 0;
            var byPattern = new Dictionary<string, List<string>>(StringComparer.Ordinal);
            var unsupportedBy = new Dictionary<string, int>(StringComparer.Ordinal);
            var stopwatch = Stopwatch.StartNew();
            foreach (var file in files)
            {
                ScriptNode script;
                try
                {
                    script = Parser.Parse(File.ReadAllText(file, Encoding.UTF8), file);
                }
                catch (PineSyntaxException)
                {
                    parseFailed++;
                    continue;
                }
                BoundScript bound;
                try
                {
                    bound = Binder.Bind(script, catalog);
                }
                catch (Exception e)
                {
                    internalFailures++;
                    Console.WriteLine($"{file}: INTERNAL {e.GetType().Name}: {e.Message}");
                    Console.WriteLine(e.StackTrace);
                    continue;
                }
                expressions += bound.ExpressionCount;
                anyExpressions += bound.AnyCount;
                var firstError = bound.Diagnostics.FirstOrDefault(d => d.Severity == DiagnosticSeverity.Error);
                var firstUnsupported = bound.Diagnostics.FirstOrDefault(d => d.Severity == DiagnosticSeverity.Unsupported);
                bool versionUnsupported = firstUnsupported is not null && firstUnsupported.Message.StartsWith("Pine v", StringComparison.Ordinal);
                if (versionUnsupported || firstError is null && firstUnsupported is not null)
                {
                    unsupported++;
                    string key = Mask(firstUnsupported!.Message.Split(" (")[0]);
                    unsupportedBy[key] = unsupportedBy.GetValueOrDefault(key) + 1;
                }
                else if (firstError is not null && missedExpected.Remove(file))
                {
                    expectedErrors++;
                    if (!quiet && !all)
                        Console.WriteLine($"expected {firstError}");
                }
                else if (firstError is not null)
                {
                    errors++;
                    string key = Mask(firstError.Message);
                    if (!byPattern.TryGetValue(key, out var list))
                        byPattern[key] = list = new List<string>();
                    list.Add(firstError.ToString());
                    if (!quiet && !all)
                        Console.WriteLine(firstError);
                }
                else
                {
                    ok++;
                    if (!quiet && !all)
                        Console.WriteLine($"ok   {file} (v{bound.Version}, {bound.ExpressionCount} expressions)");
                }
                if (all)
                    foreach (var d in bound.Diagnostics)
                        Console.WriteLine(d);
            }

            if (unsupportedBy.Count > 0)
            {
                Console.WriteLine("unsupported:");
                foreach (var pair in unsupportedBy.OrderByDescending(p => p.Value).ThenBy(p => p.Key, StringComparer.Ordinal))
                    Console.WriteLine($"  {pair.Value,6}  {pair.Key}");
            }
            if (byPattern.Count > 0)
            {
                Console.WriteLine("first error of each script, by message (names masked):");
                foreach (var pair in byPattern.OrderByDescending(p => p.Value.Count).ThenBy(p => p.Key, StringComparer.Ordinal))
                {
                    Console.WriteLine($"  {pair.Value.Count,6}  {pair.Key}");
                    foreach (var example in pair.Value.Take(examples))
                        Console.WriteLine($"            {example}");
                }
            }
            foreach (var file in missedExpected.OrderBy(f => f, StringComparer.Ordinal))
                Console.WriteLine($"{file}: MISSED EXPECTED ERROR (the binder accepts a script that must be rejected)");
            double anyPercent = expressions == 0 ? 0 : 100.0 * anyExpressions / expressions;
            Console.WriteLine($"[BINDTEST][END] files={files.Count} ok={ok} error={errors} expected_error={expectedErrors} " +
                $"missed_expected={missedExpected.Count} unsupported={unsupported} parse_failed={parseFailed} internal={internalFailures} " +
                $"skipped={skipped} expressions={expressions} any_pct={anyPercent:F2} ms={stopwatch.ElapsedMilliseconds}");
            return errors == 0 && internalFailures == 0 && missedExpected.Count == 0 && files.Count > 0 ? 0 : 1;
        }

        private static readonly Regex s_quoted = new Regex("'[^']*'", RegexOptions.Compiled);

        /// <summary>Groups messages that differ only in names: quoted names become '_', a Pine version vN stays.</summary>
        private static string Mask(string message) => s_quoted.Replace(message, "'_'");
    }
}
