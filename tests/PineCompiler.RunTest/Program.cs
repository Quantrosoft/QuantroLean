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
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineCompilerRunTest
{
    /// <summary>
    /// Compiles every .pine file under the given files and directories to C# with Roslyn and runs it on the given
    /// bars (a CSV with time, open, high, low, close, volume; tools/TradingViewBarDump writes one). Each script lands
    /// in one class: <c>ok</c> (ran over every bar), <c>unverified</c> (ran over every bar, but with a library source
    /// whose version is not known to be the imported one), <c>parse</c> / <c>bind</c> (the front end rejects it),
    /// <c>unsupported</c> (a v1-v4 construct the upgrade cannot carry over, a library that was not found, a built-in the runtime does not implement, a
    /// construct the generator does not translate), <c>codegen</c> (the generated C# does not compile: a fault of the generator),
    /// <c>runtime</c> (a Pine runtime error: runtime.error(), an index out of range, ...), <c>refused</c> (the
    /// runtime refused a built-in it cannot execute as TradingView does), <c>timeout</c> (the run's thread used more CPU
    /// time than --time-limit, or the script did not finish within four times that on the clock, at least two minutes,
    /// compile included: then it is left
    /// running in the background, a line <c>[RUNTEST] hang: ...</c> names it and the phase, and the run test goes on),
    /// <c>crash</c> (any other exception: a fault of the generator or the runtime). The report groups the first
    /// finding of every script by its message, most frequent first, with examples. The last line is
    /// <c>[RUNTEST][END] files=N ok=N unverified=N parse=N bind=N unsupported=N codegen=N runtime=N refused=N timeout=N
    /// crash=N strategies=N trades=N ms=N</c> (strategies and trades of the ok scripts); exit code 0 when no script is in codegen, crash and there was a script.
    /// Options: <c>--bars &lt;csv&gt;</c> (required), <c>--ticker</c> (default SPY), <c>--quiet</c>, <c>--limit N</c>
    /// first N files, <c>--skip &lt;file name&gt;</c>, <c>--examples N</c> (default 3), <c>--threads N</c> (default 1),
    /// <c>--time-limit S</c> seconds of CPU time per run (default 30),<c>--dump &lt;dir&gt;</c> writes the generated C# of
    /// every script that is not ok, <c>--only &lt;class&gt;</c> lists the files of one class, <c>--version N</c> (repeatable)
    /// takes only the scripts whose <c>//@version=</c> annotation is N, <c>--libraries &lt;dir&gt;</c> (repeatable) the
    /// folders of imported libraries (<c>&lt;user&gt;/&lt;library&gt;/&lt;version&gt;.pine</c>), and
    /// <c>--any-library-version</c> also takes <c>&lt;user&gt;/&lt;library&gt;.pine</c> of unknown version (such runs are
    /// <c>unverified</c>). <c>--fingerprints &lt;file&gt;</c> writes one line per script, its file, class and the
    /// SHA-256 of everything the run produced (plots, trades, drawings, table cells, logs, alerts; empty unless the
    /// class is ok or unverified), so that two runs can be compared; <c>--trades &lt;dir&gt;</c> writes the trade list of
    /// every strategy that ran over every bar (<c>Strategy.TradeListCsv</c>, UTC times) as
    /// <c>&lt;parent folder&gt;__&lt;name&gt;.csv</c> (its Pine logs, if any, as <c>.log</c> beside it), to compare them with TradingView's; <c>--evaluate-all-requests</c> gives every
    /// request.security() call site a requested context of its own that runs every global statement up to its call and
    /// evaluates every request in it, also what its expression does not depend on, which the runtime otherwise skips (a
    /// run with and one without it must have the same fingerprints). <c>--bar-magnifier-bars N</c> lets the bar
    /// magnifier walk up to N lower-timeframe bars instead of the measured <see cref="PineBarMagnifier.MeasuredBars"/>:
    /// a measurement aid for a comparison with a TradingView list, which then shows whether TradingView magnified the
    /// run's earlier bars too.
    /// <c>--feed &lt;csv&gt;</c> (repeatable) adds bars of another timeframe or symbol for request.security() and
    /// request.security_lower_tf(), in the CSV form of <c>--bars</c>, with the symbol in <c>&lt;csv&gt;.json</c>
    /// (<c>prefix</c>, <c>ticker</c>, <c>aliases</c>, <c>type</c>, <c>currency</c>, <c>basecurrency</c>,
    /// <c>timezone</c>, <c>session</c>, <c>session_hours</c>, <c>early_closes</c>, <c>holidays</c>, <c>mintick</c>, <c>pointvalue</c>, <c>timeframe</c>,
    /// <c>source</c>); a run that read a feed whose source is not TradingView is <c>unverified</c>. A
    /// <c>&lt;csv&gt;.json</c> next to the <c>--bars</c> file names the chart's symbol the same way (it replaces
    /// <c>--ticker</c>); when its source is not TradingView every run is <c>unverified</c>.
    /// <c>--compare &lt;csv&gt;</c> (lines <c>script,chart export</c>; instead of <c>--bars</c>) runs each script on the bars
    /// of its own chart export of TradingView and compares every plot with the export's column of that title
    /// (<see cref="ValueComparison"/>): a script with a difference is <c>differs</c>. The symbol comes from
    /// <c>&lt;csv&gt;.json</c>, as beside <c>--bars</c>. <c>--differences &lt;csv&gt;</c> writes one line per differing column:
    /// how many bars differ, the first and the last of them (0-based) and both values on the first.
    /// <c>--tolerance X</c> is the relative difference that counts as equal (1e-9; 0 counts every last digit).
    /// <c>--last-bar-open</c>: the last bar of every export was still open (a market that never closes).
    /// Test inputs that are not ours are passed by path and never copied into the repository.
    /// </summary>
    internal static class Program
    {
        private static readonly string[] Classes = { "ok", "unverified", "parse", "bind", "unsupported", "codegen", "runtime", "refused", "timeout", "crash" };
        private static ConcurrentDictionary<string, ValueComparison>? s_compare;

        private sealed record Finding(string File, string Class, string Message, int Line, int Trades, bool IsStrategy, string Fingerprint = "");

        private static int Main(string[] args)
        {
            bool quiet = false;
            int limit = int.MaxValue, examples = 3, threads = 1;
            double timeLimit = 30;
            string? barsPath = null, dump = null, only = null, ticker = "SPY", fingerprints = null, tradesDir = null, comparePath = null, differencesPath = null;
            bool evaluateAllRequests = false, lastBarOpen = false;
            var skip = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var versions = new HashSet<int>();
            var libraryRoots = new List<string>();
            bool anyLibraryVersion = false;
            var inputs = new List<string>();
            var feedPaths = new List<string>();
            for (int i = 0; i < args.Length; i++)
            {
                switch (args[i])
                {
                    case "--quiet": quiet = true; break;
                    case "--bars": barsPath = args[++i]; break;
                    case "--ticker": ticker = args[++i]; break;
                    case "--limit": limit = int.Parse(args[++i]); break;
                    case "--examples": examples = int.Parse(args[++i]); break;
                    case "--threads": threads = int.Parse(args[++i]); break;
                    case "--time-limit": timeLimit = double.Parse(args[++i], System.Globalization.CultureInfo.InvariantCulture); break;
                    case "--skip": skip.Add(args[++i]); break;
                    case "--dump": dump = args[++i]; break;
                    case "--only": only = args[++i]; break;
                    case "--version": versions.Add(int.Parse(args[++i], System.Globalization.CultureInfo.InvariantCulture)); break;
                    case "--libraries": libraryRoots.Add(args[++i]); break;
                    case "--any-library-version": anyLibraryVersion = true; break;
                    case "--fingerprints": fingerprints = args[++i]; break;
                    case "--trades": tradesDir = args[++i]; break;
                    case "--evaluate-all-requests": evaluateAllRequests = true; break;
                    case "--bar-magnifier-bars": PineBarMagnifier.MaxBars = int.Parse(args[++i], System.Globalization.CultureInfo.InvariantCulture); break;
                    case "--feed": feedPaths.Add(args[++i]); break;
                    case "--compare": comparePath = args[++i]; break;
                    case "--differences": differencesPath = args[++i]; break;
                    case "--last-bar-open": lastBarOpen = true; break;
                    case "--tolerance": ValueComparison.Tolerance = double.Parse(args[++i], System.Globalization.CultureInfo.InvariantCulture); break;
                    default: inputs.Add(args[i]); break;
                }
            }
            var exports = new Dictionary<string, string>(StringComparer.Ordinal);
            if (comparePath is not null)
            {
                foreach (var line in File.ReadLines(comparePath, Encoding.UTF8).Where(l => l.Length > 0))
                    exports[line.Substring(0, line.IndexOf(','))] = line.Substring(line.IndexOf(',') + 1);
                inputs.AddRange(exports.Keys);
                barsPath = comparePath;
                s_compare = new ConcurrentDictionary<string, ValueComparison>(StringComparer.Ordinal);
            }
            if (barsPath is null || inputs.Count == 0)
            {
                Console.Error.WriteLine("usage: PineCompiler.RunTest --bars <csv> [--ticker T] [--quiet] [--limit N] [--threads N] [--time-limit S] [--examples N] [--dump <dir>] [--only <class>] [--version N]... [--libraries <dir>]... [--any-library-version] [--fingerprints <file>] [--trades <dir>] [--evaluate-all-requests] [--bar-magnifier-bars N] [--feed <csv>]... [--skip <file name>]... <file-or-directory>...");
                return 2;
            }

            var bars = comparePath is null ? PineBars.LoadCsv(barsPath) : new PineBars();
            var libraries = libraryRoots.Count > 0 ? new PineLibraryFolder(libraryRoots, anyLibraryVersion) : null;
            var symbol = new PineSymbol { Prefix = "AMEX", Ticker = ticker!, Type = "fund", Description = ticker! };
            string chartSource = "";
            if (PineBarsFile.TryLoadSidecar(barsPath) is { } chart)
                (symbol, chartSource) = (chart.Symbol, chart.Source);
            ticker = symbol.TickerId;
            PineFeeds? feeds = null;
            foreach (var path in feedPaths)
            {
                feeds ??= new PineFeeds();
                var feed = PineBarsFile.AddFeed(feeds, path);
                Console.WriteLine($"[RUNTEST] feed {feed.Symbol.TickerId} {feed.Timeframe.Period(6)}: {feed.Bars.Count} bars from {path} ({(feed.Source.Length > 0 ? feed.Source : "source not named")})");
            }
            var files = inputs.SelectMany(p => Directory.Exists(p) ? Directory.EnumerateFiles(p, "*.pine", SearchOption.AllDirectories) : new[] { p })
                .Where(f => !skip.Contains(Path.GetFileName(f)))
                .Where(f => versions.Count == 0 || versions.Contains(AnnotatedVersion(f)))
                .OrderBy(f => f, StringComparer.Ordinal)
                .Take(limit)
                .ToList();
            Console.WriteLine(comparePath is null ? $"[RUNTEST] {files.Count} files, {bars.Count} bars of {ticker} from {barsPath}"
                : $"[RUNTEST] {files.Count} files, each on the bars of its export of {ticker} from {comparePath}");
            if (dump is not null)
                Directory.CreateDirectory(dump);
            if (tradesDir is not null)
                Directory.CreateDirectory(tradesDir);

            var findings = new ConcurrentBag<Finding>();
            var watch = Stopwatch.StartNew();
            int done = 0;
            Parallel.ForEach(files, new ParallelOptions { MaxDegreeOfParallelism = Math.Max(1, threads) }, file =>
            {
                var own = exports.TryGetValue(file, out var export) ? PineBars.LoadCsv(export) : bars;
                if (export is not null)
                {
                    s_compare![file] = new ValueComparison(export);
                    own.LastIsOpen = lastBarOpen;
                }
                var finding = RunGuarded(file, own, symbol, feeds, TimeSpan.FromSeconds(timeLimit), dump, libraries, !evaluateAllRequests, tradesDir);
                if (finding.Class == "ok" && chartSource.Length > 0 && chartSource != "TradingView")
                    finding = finding with { Class = "unverified", Message = "chart bars from outside TradingView" };
                findings.Add(finding);
                int n = Interlocked.Increment(ref done);
                if (!quiet && finding.Class is not "ok" and not "unverified")
                    Console.WriteLine($"{finding.Class,-11} {finding.File}({finding.Line}): {finding.Message}");
                if (n % 200 == 0)
                    Console.WriteLine($"[RUNTEST] {n}/{files.Count} after {watch.Elapsed.TotalSeconds:F0} s");
            });

            var all = findings.ToList();
            Console.WriteLine();
            var classes = comparePath is null ? Classes : Classes.Append("differs").ToArray();
            foreach (var cls in classes.Where(c => c != "ok"))
            {
                var group = all.Where(f => f.Class == cls).ToList();
                if (group.Count == 0)
                    continue;
                Console.WriteLine($"== {cls}: {group.Count} script(s)");
                foreach (var byMessage in group.GroupBy(f => Mask(f.Message)).OrderByDescending(g => g.Count()).ThenBy(g => g.Key, StringComparer.Ordinal))
                {
                    Console.WriteLine($"  {byMessage.Count(),5}  {byMessage.Key}");
                    foreach (var example in byMessage.OrderBy(f => f.File, StringComparer.Ordinal).Take(examples))
                        Console.WriteLine($"         {example.File}({example.Line}): {example.Message}");
                }
            }
            if (only is not null)
                foreach (var f in all.Where(f => f.Class == only).OrderBy(f => f.File, StringComparer.Ordinal))
                    Console.WriteLine($"[{only}] {f.File}");

            if (fingerprints is not null)
                File.WriteAllLines(fingerprints, all.OrderBy(f => f.File, StringComparer.Ordinal).Select(f => $"{f.File}\t{f.Class}\t{f.Fingerprint}"));

            var counts = classes.ToDictionary(c => c, c => all.Count(f => f.Class == c));
            int strategies = all.Count(f => f.Class == "ok" && f.IsStrategy);
            int trades = all.Where(f => f.Class == "ok").Sum(f => f.Trades);
            Console.WriteLine($"[RUNTEST][END] files={all.Count} " + string.Join(" ", classes.Select(c => $"{c}={counts[c]}"))
                + $" strategies={strategies} trades={trades} ms={watch.ElapsedMilliseconds}");
            if (s_compare is not null && differencesPath is not null)
                File.WriteAllLines(differencesPath, new[] { ValueComparison.DetailHeader }.Concat(
                    s_compare.OrderBy(v => v.Key, StringComparer.Ordinal).SelectMany(v => v.Value.Details.Select(d => $"\"{v.Key}\",{d}"))));
            if (s_compare is not null)
                Console.WriteLine(string.Format(System.Globalization.CultureInfo.InvariantCulture, "[RUNTEST][COMPARE] columns={0} values={1} largest_relative_difference_counted_equal={2:G3}",
                    s_compare.Values.Sum(v => v.Columns), s_compare.Values.Sum(v => v.Values), s_compare.Values.Select(v => v.Worst).DefaultIfEmpty().Max()));
            return all.Count > 0 && counts.GetValueOrDefault("differs") == 0 && counts["codegen"] == 0 && counts["crash"] == 0 ? 0 : 1;
        }

        /// <summary>The N of the file's first <c>//@version=N</c> line, 0 when there is none.</summary>
        private static int AnnotatedVersion(string file)
        {
            foreach (var line in File.ReadLines(file, Encoding.UTF8))
            {
                var t = line.Replace(" ", "");
                if (t.StartsWith("//@version=", StringComparison.Ordinal)
                    && int.TryParse(t.AsSpan("//@version=".Length), System.Globalization.NumberStyles.None, System.Globalization.CultureInfo.InvariantCulture, out int v))
                    return v;
            }
            return 0;
        }

        /// <summary>What a script's run is doing, for the report of one that does not finish.</summary>
        private sealed class Phase
        {
            public volatile string Name = "reading";
        }

        /// <summary>
        /// <see cref="RunOne"/> on a thread of its own, waited for at most four times the time limit on the clock, at least
        /// two minutes (the limit counts the run's CPU time, which a busy machine stretches on the clock). The time limit
        /// stops a run between bars and loop iterations only; code that does not come back (the compiler, one long call)
        /// would otherwise stop the whole run test (r25 of 09.12.2026 waited for one script for hours).
        /// Such a script is left running on its background thread, which ends with the process.
        /// </summary>
        private static Finding RunGuarded(string file, PineBars bars, PineSymbol symbol, PineFeeds? feeds, TimeSpan timeLimit, string? dump,
            IPineLibraryResolver? libraries, bool skipUnneededRequests, string? tradesDir)
        {
            var phase = new Phase();
            var task = Task.Factory.StartNew(() => RunOne(file, bars, symbol, feeds, timeLimit, dump, libraries, skipUnneededRequests, tradesDir, phase),
                CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
            var wait = TimeSpan.FromTicks(Math.Max(4 * timeLimit.Ticks, TimeSpan.FromMinutes(2).Ticks));
            if (task.Wait(wait))
                return task.GetAwaiter().GetResult();
            string message = $"did not finish within {wait.TotalSeconds:F0} s (in {phase.Name}); left running, not waited for";
            Console.WriteLine($"[RUNTEST] hang: {file}: {message}");
            return new Finding(file, "timeout", message, 0, 0, false);
        }

        private static Finding RunOne(string file, PineBars bars, PineSymbol symbol, PineFeeds? feeds, TimeSpan timeLimit, string? dump,
            IPineLibraryResolver? libraries, bool skipUnneededRequests, string? tradesDir, Phase phase)
        {
            string text = File.ReadAllText(file, Encoding.UTF8);
            phase.Name = "compile";
            CompiledScript compiled;
            try
            {
                compiled = PineScriptCompiler.Compile(text, file, libraries: libraries);
            }
            catch (Exception e)
            {
                return new Finding(file, "crash", "compiler: " + e.GetType().Name + ": " + FirstLine(e.Message) + At(e), 0, 0, false);
            }
            try
            {
                if (!compiled.Success)
                {
                    var first = compiled.Diagnostics.FirstOrDefault(d => d.Severity == DiagnosticSeverity.Error)
                        ?? compiled.Diagnostics.FirstOrDefault(d => d.Severity != DiagnosticSeverity.Warning) ?? compiled.Diagnostics.First();
                    string cls = compiled.Bound is null ? "parse"
                        : first.Severity == DiagnosticSeverity.Error ? "bind"
                        : first.Message.StartsWith("code generator: C#", StringComparison.Ordinal) ? "codegen"
                        : "unsupported";
                    if (dump is not null && compiled.CSharp is not null && cls == "codegen")
                        File.WriteAllText(DumpPath(dump, file), compiled.CSharp);
                    return new Finding(file, cls, first.Message, first.Line, 0, false);
                }
                try
                {
                    phase.Name = "run";
                    var c = PineRunner.Run(compiled.Factory!, bars, symbol, version: compiled.Version, recordPlots: true, timeLimit: timeLimit,
                        skipUnneededRequests: skipUnneededRequests, feeds: feeds);
                    phase.Name = "output";
                    bool isStrategy = c.Strategy is not null;
                    int trades = isStrategy ? c.Strategy!.ClosedTrades.Count + c.Strategy.OpenTrades.Count : 0;
                    var warning = compiled.Diagnostics.FirstOrDefault(d => d.Severity == DiagnosticSeverity.Warning);
                    string fingerprint = Fingerprint(c);
                    if (s_compare is not null && s_compare.TryGetValue(file, out var comparison) && comparison.Compare(c) is { } difference)
                        return new Finding(file, "differs", difference, 0, trades, isStrategy, fingerprint);
                    if (tradesDir is not null && c.Strategy is { } strategy)
                    {
                        File.WriteAllText(Path.ChangeExtension(DumpPath(tradesDir, file), ".csv"), strategy.TradeListCsv());
                        if (c.Out.Logs.Count > 0)
                            File.WriteAllLines(Path.ChangeExtension(DumpPath(tradesDir, file), ".log"), c.Out.Logs);
                    }
                    if (warning is not null)
                        return new Finding(file, "unverified", warning.Message, warning.Line, trades, isStrategy, fingerprint);
                    var foreign = c.FeedsRead.Where(f => f.Source != "TradingView").Select(f => f.Symbol.TickerId + " " + f.Timeframe.Period(6))
                        .OrderBy(x => x, StringComparer.Ordinal).ToList();
                    if (foreign.Count > 0)
                        return new Finding(file, "unverified", "read bars from outside TradingView: " + string.Join(", ", foreign), 0, trades, isStrategy, fingerprint);
                    return c.Unverified.Count == 0
                        ? new Finding(file, "ok", "", 0, trades, isStrategy, fingerprint)
                        : new Finding(file, "unverified", string.Join("; ", c.Unverified), 0, trades, isStrategy, fingerprint);
                }
                catch (Exception e)
                {
                    if (dump is not null && compiled.CSharp is not null)
                        File.WriteAllText(DumpPath(dump, file), compiled.CSharp);
                    var inner = e is PineRunException r ? r.InnerException ?? e : e;
                    string bar = e is PineRunException run ? $" (bar {run.Bar})" : "";
                    return inner switch
                    {
                        PineRuntimeException => new Finding(file, "runtime", FirstLine(inner.Message) + bar, PineLine(inner), 0, false),
                        PineNotSupportedException => new Finding(file, "refused", FirstLine(inner.Message), PineLine(inner), 0, false),
                        PineTimeLimitException => new Finding(file, "timeout", FirstLine(inner.Message), 0, 0, false),
                        _ => new Finding(file, "crash", inner.GetType().Name + ": " + FirstLine(inner.Message) + At(inner), PineLine(inner), 0, false),
                    };
                }
            }
            finally
            {
                compiled.Unload();
            }
        }

        /// <summary>The SHA-256 of what a run produced: every plot value, every trade, the drawings that are still on
        /// the chart, the table cells, the logs and the alerts. A number counts by its bits, except that every NaN counts
        /// as <see cref="double.NaN"/>: Pine cannot tell NaNs apart (each is na), and the sign bit of a NaN depends on how
        /// the machine code made it (a run of the PyneSys indicator auto_fib_retracement_alerts gave a plot's first
        /// values as 0x7FF8000000000000 or 0xFFF8000000000000 from run to run).</summary>
        private static string Fingerprint(PineContext c)
        {
            var inv = System.Globalization.CultureInfo.InvariantCulture;
            var sb = new StringBuilder();
            void N(double v) => sb.Append(BitConverter.DoubleToInt64Bits(double.IsNaN(v) ? double.NaN : v).ToString(inv)).Append(',');
            void S(object? v) => sb.Append(Convert.ToString(v, inv)).Append('|');
            foreach (var plot in c.Out.Plots)
            {
                S(plot.Title);
                S(plot.Kind);
                S(plot.Offset);
                foreach (var v in plot.Values)
                    N(v);
                sb.Append('\n');
            }
            if (c.Strategy is { } strategy)
                foreach (var t in strategy.ClosedTrades.Concat(strategy.OpenTrades))
                {
                    S(t.EntryBar);
                    S(t.ExitBar);
                    foreach (var v in new[] { t.EntryTime, t.EntryPrice, t.Size, t.ExitTime, t.ExitPrice, t.Profit })
                        N(v);
                    sb.Append('\n');
                }
            foreach (var l in c.Out.Labels)
            {
                N(l.X);
                N(l.Y);
                S(l.Text);
            }
            foreach (var l in c.Out.Lines)
                foreach (var v in new[] { l.X1, l.Y1, l.X2, l.Y2 })
                    N(v);
            foreach (var b in c.Out.Boxes)
                foreach (var v in new[] { b.Left, b.Top, b.Right, b.Bottom })
                    N(v);
            foreach (var table in c.Out.Tables)
                foreach (var cell in table.Cells.OrderBy(kv => kv.Key))
                {
                    S(cell.Key);
                    foreach (var prop in cell.Value.OrderBy(kv => kv.Key, StringComparer.Ordinal))
                        S(prop.Key + "=" + Convert.ToString(prop.Value, inv));
                }
            foreach (var line in c.Out.Logs.Concat(c.Out.Alerts))
                S(line);
            return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(Encoding.UTF8.GetBytes(sb.ToString())));
        }

        /// <summary>The dump file of a script: its parent folder and name, since corpora name many files alike.</summary>
        private static string DumpPath(string dump, string file)
        {
            string parent = Path.GetFileName(Path.GetDirectoryName(Path.GetFullPath(file))) ?? "";
            return Path.Combine(dump, parent + "__" + Path.GetFileNameWithoutExtension(file) + ".cs");
        }

        private static string FirstLine(string s)
        {
            int n = s.IndexOfAny(new[] { '\r', '\n' });
            return n < 0 ? s : s.Substring(0, n);
        }

        /// <summary>The innermost frame of the runtime or the compiler a crash came from.</summary>
        private static string At(Exception e)
        {
            var frame = new StackTrace(e, false).GetFrames()?.FirstOrDefault(f => f.GetMethod()?.DeclaringType?.Namespace?.StartsWith("QuantroLean", StringComparison.Ordinal) == true);
            var method = frame?.GetMethod();
            return method is null ? "" : $" at {method.DeclaringType?.Name}.{method.Name}";
        }

        /// <summary>The Pine line of the generated frame (the generated code carries #line directives); 0 without a
        /// PDB, which an in-memory compile does not have.</summary>
        private static int PineLine(Exception e) => 0;

        /// <summary>A message with quoted names, numbers and bar positions masked, so that one gap counts once.</summary>
        private static string Mask(string message)
        {
            string m = Regex.Replace(message, @"\(bar \d+\)", "(bar N)");
            m = Regex.Replace(m, @"\b\d+(\.\d+)?\b", "N");
            return m;
        }
    }
}
