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
    /// <c>ok</c> (bound without findings), <c>error</c> (the binder rejects it), <c>unsupported</c> (a v1-v4 construct the upgrade cannot carry over, a missing
    /// library), <c>unverified</c> (bound, with a library source of unknown version), <c>parse-failed</c>, <c>internal</c> (the binder threw). Scripts published on TradingView
    /// compiled there, so every error on one of them is a gap of this compiler (catalog or binder), not of the script.
    /// The report groups the first error of every script by its message with the names masked, most frequent first.
    /// <c>--libraries &lt;dir&gt;</c> (repeatable) names the folders of imported libraries
    /// (<c>&lt;user&gt;/&lt;library&gt;/&lt;version&gt;.pine</c>), <c>--any-library-version</c> also takes
    /// <c>&lt;user&gt;/&lt;library&gt;.pine</c> of unknown version; a script bound that way without another finding is
    /// <c>unverified</c>, not <c>ok</c> (as in the run test).
    /// The last line is <c>[BINDTEST][END] files=N ok=N unverified=N error=N expected_error=N missed_expected=N unsupported=N
    /// parse_failed=N internal=N skipped=N expressions=N any_pct=X inputs=N inputs_unfolded=N state_slots=N
    /// stateful_instances=N ms=N</c>; exit code 0 when no script has an
    /// unexpected error or an internal failure, every expected error occurred, and there was a script.
    /// Options: <c>--quiet</c> prints the summary only, <c>--all</c> prints every diagnostic of every script,
    /// <c>--skip &lt;file name&gt;</c> leaves a file out, <c>--expect-error &lt;file name&gt;</c> names a script that
    /// must be rejected (TradingView's documentation shows some examples as compilation errors), <c>--examples N</c>
    /// examples per message (default 3), <c>--state</c> prints every script's state layouts (global code and
    /// each function instance) and inputs manifest. Inputs whose default the constant folder cannot reduce are
    /// listed by function with examples (`inputs_unfolded`; colors and `input.time` are left out: their defaults are
    /// calls such as `color.new()` and `timestamp()` the generated code evaluates, and an optimizer does not vary
    /// them).
    /// Test inputs that are not ours are passed by path and never copied into the repository.
    /// </summary>
    internal static class Program
    {
        private static int Main(string[] args)
        {
            bool quiet = false;
            bool all = false;
            bool state = false;
            int examples = 3;
            var paths = new List<string>();
            var skipNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var expectErrorNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var libraryRoots = new List<string>();
            bool anyLibraryVersion = false;
            for (int i = 0; i < args.Length; i++)
            {
                string arg = args[i];
                if (arg == "--quiet")
                    quiet = true;
                else if (arg == "--all")
                    all = true;
                else if (arg == "--state")
                    state = true;
                else if (arg == "--skip" && i + 1 < args.Length)
                    skipNames.Add(args[++i]);
                else if (arg == "--expect-error" && i + 1 < args.Length)
                    expectErrorNames.Add(args[++i]);
                else if (arg == "--examples" && i + 1 < args.Length)
                    examples = int.Parse(args[++i]);
                else if (arg == "--libraries" && i + 1 < args.Length)
                    libraryRoots.Add(args[++i]);
                else if (arg == "--any-library-version")
                    anyLibraryVersion = true;
                else
                    paths.Add(arg);
            }
            if (paths.Count == 0)
            {
                Console.Error.WriteLine("usage: PineCompiler.BindTest [--quiet] [--all] [--state] [--examples N] [--libraries <dir>]... [--any-library-version] [--skip <file name>]... [--expect-error <file name>]... <file-or-directory>...");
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
            IPineLibraryResolver? libraries = libraryRoots.Count > 0 ? new PineLibraryFolder(libraryRoots, anyLibraryVersion) : null;
            Console.WriteLine($"[BINDTEST] catalog: {catalog.FunctionCount} functions, {catalog.OverloadCount} overloads, {catalog.VariableCount} variables and constants");
            int ok = 0, unverified = 0, errors = 0, expectedErrors = 0, unsupported = 0, parseFailed = 0, internalFailures = 0;
            var missedExpected = files.Where(f => expectErrorNames.Contains(Path.GetFileName(f))).ToHashSet(StringComparer.Ordinal);
            long expressions = 0, anyExpressions = 0, inputCount = 0, stateSlots = 0, statefulInstances = 0;
            var unfolded = new Dictionary<string, List<string>>(StringComparer.Ordinal);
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
                    bound = Binder.Bind(script, catalog, libraries);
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
                inputCount += bound.Inputs.Count;
                stateSlots += bound.StateSlotCount;
                statefulInstances += bound.Instances.Count(i => i.HoldsState);
                foreach (var input in bound.Inputs)
                    if (input.Default is null && input.DefaultText != "na" && input.Type.Kind != TypeKind.Color && input.Function != "input.time")
                    {
                        if (!unfolded.TryGetValue(input.Function, out var list))
                            unfolded[input.Function] = list = new List<string>();
                        list.Add($"{file}({input.Call.Line},{input.Call.Column}): {input.Key} = {input.DefaultText}");
                    }
                if (state)
                    PrintState(file, bound);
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
                else if (bound.Diagnostics.Any(d => d.Severity == DiagnosticSeverity.Warning))
                {
                    unverified++;
                    if (!quiet && !all)
                        Console.WriteLine($"unverified {file} (v{bound.Version}, {bound.ExpressionCount} expressions)");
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
            if (unfolded.Count > 0)
            {
                Console.WriteLine("inputs whose default is not folded, by function:");
                foreach (var pair in unfolded.OrderByDescending(p => p.Value.Count).ThenBy(p => p.Key, StringComparer.Ordinal))
                {
                    Console.WriteLine($"  {pair.Value.Count,6}  {pair.Key}");
                    foreach (var example in pair.Value.Take(examples))
                        Console.WriteLine($"            {example}");
                }
            }
            foreach (var file in missedExpected.OrderBy(f => f, StringComparer.Ordinal))
                Console.WriteLine($"{file}: MISSED EXPECTED ERROR (the binder accepts a script that must be rejected)");
            double anyPercent = expressions == 0 ? 0 : 100.0 * anyExpressions / expressions;
            Console.WriteLine($"[BINDTEST][END] files={files.Count} ok={ok} unverified={unverified} error={errors} expected_error={expectedErrors} " +
                $"missed_expected={missedExpected.Count} unsupported={unsupported} parse_failed={parseFailed} internal={internalFailures} " +
                $"skipped={skipped} expressions={expressions} any_pct={anyPercent:F2} inputs={inputCount} " +
                $"inputs_unfolded={unfolded.Values.Sum(l => l.Count)} state_slots={stateSlots} stateful_instances={statefulInstances} " +
                $"ms={stopwatch.ElapsedMilliseconds}");
            return errors == 0 && internalFailures == 0 && missedExpected.Count == 0 && files.Count > 0 ? 0 : 1;
        }

        /// <summary>Prints the state layouts and the inputs manifest of one script.</summary>
        private static void PrintState(string file, BoundScript bound)
        {
            Console.WriteLine($"state {file}");
            PrintLayout("  global", bound.GlobalState, "    ");
            foreach (var instance in bound.Instances.Where(i => i.HoldsState))
                PrintLayout($"  {instance.Function.Name}({string.Join(", ", instance.Parameters)})", instance.State, "    ");
            foreach (var input in bound.Inputs)
                Console.WriteLine($"  input {input}");
        }

        private static void PrintLayout(string title, StateLayout layout, string indent)
        {
            Console.WriteLine($"{title}: {layout.Slots.Count} slot(s)");
            foreach (var slot in layout.Slots)
            {
                Console.WriteLine(indent + slot);
                if (slot.Nested is not null)
                    PrintLayout(indent + "  requested", slot.Nested, indent + "    ");
            }
        }

        private static readonly Regex s_quoted = new Regex("'[^']*'", RegexOptions.Compiled);

        /// <summary>Groups messages that differ only in names: quoted names become '_', a Pine version vN stays.</summary>
        private static string Mask(string message) => s_quoted.Replace(message, "'_'");
    }
}
