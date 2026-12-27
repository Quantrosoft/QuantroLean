/*
MIT License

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
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tools.PineMatrix
{
    /// <summary>
    /// Runs many Pine strategies over many charts (see README.md): every script is compiled once and run over every
    /// <c>--bars</c> chart, one JSON line per script and chart in <c>&lt;out&gt;/&lt;part&gt;.jsonl</c>, its trades as a compressed
    /// block of <c>&lt;out&gt;/&lt;part&gt;.trades</c>. Exit code 0 = every script has its lines, 3 = the process ended itself because
    /// scripts hang (start it again, it continues), 2 = usage.
    /// </summary>
    internal static class Program
    {
        private const int TradeBytes = 36;
        private const int HangsUntilRestart = 4;

        private sealed record Chart(string Name, PineBars Bars, PineSymbol Symbol, PineBarMagnifier? Magnifier);

        private sealed class Options
        {
            public readonly List<string> Bars = new List<string>(), Feeds = new List<string>(), Libraries = new List<string>(), Scripts = new List<string>();
            public string Out = "", Part = "part";
            public int Threads = 1, Cuts, Limit = int.MaxValue;
            public double TimeLimit = 60;
            public bool AnyLibraryVersion, Magnify, Finest, TrailClosed, NeutralAccount, OncePerBar, LiveRequests, Assume;
            public readonly List<string> OwnSymbols = new List<string>();
        }

        private static int Main(string[] args)
        {
            var o = new Options();
            for (int i = 0; i < args.Length; i++)
            {
                switch (args[i])
                {
                    case "--bars": o.Bars.Add(args[++i]); break;
                    case "--feed": o.Feeds.Add(args[++i]); break;
                    case "--libraries": o.Libraries.Add(args[++i]); break;
                    case "--any-library-version": o.AnyLibraryVersion = true; break;
                    case "--out": o.Out = args[++i]; break;
                    case "--part": o.Part = args[++i]; break;
                    case "--threads": o.Threads = int.Parse(args[++i], CultureInfo.InvariantCulture); break;
                    case "--limit": o.Limit = int.Parse(args[++i], CultureInfo.InvariantCulture); break;
                    case "--time-limit": o.TimeLimit = double.Parse(args[++i], CultureInfo.InvariantCulture); break;
                    case "--cuts": o.Cuts = int.Parse(args[++i], CultureInfo.InvariantCulture); break;
                    case "--magnify": o.Magnify = true; break;
                    case "--magnify-finest": o.Magnify = o.Finest = true; break;
                    case "--trail-closed": o.TrailClosed = true; break;
                    case "--neutral-account": o.NeutralAccount = true; break;
                    case "--once-per-bar": o.OncePerBar = true; break;
                    case "--live-requests": o.LiveRequests = true; break;
                    case "--assume": o.Assume = true; break;
                    case "--own-symbol": o.OwnSymbols.Add(args[++i]); break;
                    case "--bar-magnifier-bars": PineBarMagnifier.MaxBars = int.Parse(args[++i], CultureInfo.InvariantCulture); break;
                    default: o.Scripts.Add(args[i]); break;
                }
            }
            if (o.Bars.Count == 0 || o.Scripts.Count == 0 || o.Out.Length == 0)
            {
                Console.Error.WriteLine("usage: PineMatrix --bars <csv>... --out <dir> [--part <name>] [--feed <csv>]... [--libraries <dir>]... [--any-library-version] [--threads N] [--time-limit S] [--magnify | --magnify-finest] [--trail-closed] [--neutral-account] [--once-per-bar] [--live-requests] [--assume] [--own-symbol EXCHANGE:TICKER]... [--cuts N] [--bar-magnifier-bars N] [--limit N] <file.pine | folder | list.txt>...");
                return 2;
            }
            Directory.CreateDirectory(o.Out);
            PineFeeds? feeds = null;
            foreach (var path in o.Feeds.SelectMany(f => Directory.Exists(f) ? Directory.EnumerateFiles(f, "*.csv").OrderBy(x => x, StringComparer.Ordinal) : Enumerable.Repeat(f, 1)))
                PineBarsFile.AddFeed(feeds ??= new PineFeeds(), path);
            var charts = o.Bars.Select(b => LoadChart(b, feeds, o.Magnify, o.Finest)).OrderBy(c => c.Bars.Count).ToList();
            var libraries = o.Libraries.Count > 0 ? new PineLibraryFolder(o.Libraries, o.AnyLibraryVersion) : null;
            var files = o.Scripts.SelectMany(Files).Distinct(StringComparer.OrdinalIgnoreCase).OrderBy(f => f, StringComparer.Ordinal).Take(o.Limit).ToList();

            using var output = new Output(o.Out, o.Part);
            var todo = files.Where(f => !output.Done.Contains(Id(f))).ToList();
            foreach (var f in todo.Where(f => output.Begun.TryGetValue(Id(f), out int n) && n >= 2).ToList())
            {
                output.Write(new Line { File = Id(f), Chart = "*", Class = "crash", Message = "the process ended twice while this script ran" }, null, last: true);
                todo.Remove(f);
            }
            Console.WriteLine($"[MATRIX] {files.Count} scripts, {files.Count - todo.Count} have their lines, {charts.Count} charts, {feeds?.All.Count ?? 0} feeds, {o.Threads} threads");
            var watch = Stopwatch.StartNew();
            int done = 0, hangs = 0;
            Parallel.ForEach(Partitioner.Create(todo, EnumerablePartitionerOptions.NoBuffering), new ParallelOptions { MaxDegreeOfParallelism = Math.Max(1, o.Threads) }, (file, loop) =>
            {
                if (loop.IsStopped)
                    return;
                output.Begin(Id(file));
                if (!RunScript(file, charts, feeds, libraries, o, output) && Interlocked.Increment(ref hangs) >= HangsUntilRestart)
                    loop.Stop();
                int n = Interlocked.Increment(ref done);
                if (n % 100 == 0)
                    Console.WriteLine($"[MATRIX] {n}/{todo.Count} after {watch.Elapsed.TotalSeconds:F0} s, {output.Lines} lines, {output.Trades} trades");
            });
            bool complete = done == todo.Count;
            Console.WriteLine($"[MATRIX][END] scripts={done}/{todo.Count} lines={output.Lines} trades={output.Trades} hangs={hangs} s={watch.Elapsed.TotalSeconds:F0} peak_gb={Process.GetCurrentProcess().PeakWorkingSet64 / 1e9:F1} " + (complete ? "complete" : "start again to continue"));
            Console.Out.Flush();
            output.Dispose();
            Environment.Exit(complete ? 0 : 3);   // a script that hangs still holds its background thread
            return 0;
        }

        private static string Id(string file) => Path.GetFileNameWithoutExtension(file);

        private static IEnumerable<string> Files(string path)
        {
            if (Directory.Exists(path))
                return Directory.EnumerateFiles(path, "*.pine", SearchOption.AllDirectories);
            return path.EndsWith(".pine", StringComparison.OrdinalIgnoreCase) ? new[] { path } : File.ReadAllLines(path).Where(l => l.Length > 0);
        }

        private static Chart LoadChart(string csv, PineFeeds? feeds, bool magnify, bool finest)
        {
            var meta = PineBarsFile.TryLoadSidecar(csv) ?? throw new FileNotFoundException($"{csv}: a chart needs its symbol in {csv}.json");
            var bars = PineBars.LoadCsv(csv);
            string name = Path.GetFileNameWithoutExtension(csv);
            try
            {
                return new Chart(name, bars, meta.Symbol, magnify ? Magnifier(bars, meta.Symbol, feeds, finest) : null);
            }
            catch (PineNotSupportedException e)
            {
                Console.WriteLine($"[MATRIX] {name} runs without the bar magnifier: {FirstLine(e.Message)}");
                return new Chart(name, bars, meta.Symbol, null);
            }
        }

        /// <summary>The lower-timeframe bars inside each bar of the chart, built once and shared by every script's run.</summary>
        private static PineBarMagnifier Magnifier(PineBars bars, PineSymbol symbol, PineFeeds? feeds, bool finest)
        {
            var c = new PineContext(PineContext.FindZone(symbol.Timezone)) { Bars = bars, Timeframe = PineTimeframe.Infer(bars), Symbol = symbol, Feeds = feeds };
            PineCalendar.FillTimeClose(c);
            return PineBarMagnifier.Build(c, coarse: true, finest: finest);
        }

        /// <summary>What <c>--magnify</c> and <c>--neutral-account</c> change on a strategy right after its declaration: fills
        /// walk the lower-timeframe bars also where the script does not ask for it; no commission, no slippage, no margin
        /// limit, and a percent-of-equity size becomes the same share of the initial capital on every trade. The money of
        /// a size is moved off its round number by 1.2e-5 of itself: 10,000 at a price of 1.25000 buys exactly 8,000
        /// units, and what TradingView does on such a boundary is not measured on every tick size (the engine refuses).
        /// <c>--once-per-bar</c> switches calc_on_order_fills off: on history the script runs again inside a bar with that
        /// bar's final high, low and close, prices nobody has at the time of the fill. <c>--live-requests</c> does the same for
        /// requests with lookahead_on ([LIVE-REQUESTS]).</summary>
        private static Action<PineContext> Attach(Options o, PineBarMagnifier? magnifier) => c =>
        {
            c.LiveRequests = o.LiveRequests;
            if (c.Strategy is not { } s)
                return;
            if (magnifier is not null)
                s.Magnifier = magnifier;
            if (o.OncePerBar)
                s.Settings.CalcOnOrderFills = false;
            s.Settings.TrailOnClosedBars = o.TrailClosed;
            if (!o.NeutralAccount)
                return;
            var set = s.Settings;
            set.CommissionValue = set.SlippageTicks = set.MarginLong = set.MarginShort = 0;
            if (set.DefaultQtyType is "percent_of_equity" or "cash")
                (set.DefaultQtyType, set.DefaultQtyValue) = ("cash", (set.DefaultQtyType == "cash" ? 1 : set.InitialCapital * 0.01) * set.DefaultQtyValue * 1.0000123457);
        };

        /// <summary>Compiles the script and runs it over every chart; false when a run did not come back.</summary>
        private static bool RunScript(string file, List<Chart> charts, PineFeeds? feeds, IPineLibraryResolver? libraries, Options o, Output output)
        {
            string id = Id(file);
            CompiledScript? compiled = null;
            Line? failed = null;
            if (!Guarded(TimeSpan.FromMinutes(3), () =>
                {
                    try
                    {
                        compiled = PineScriptCompiler.Compile(File.ReadAllText(file, Encoding.UTF8), file, libraries: libraries);
                        if (!compiled.Success)
                            failed = CompileFailure(id, compiled);
                    }
                    catch (Exception e)
                    {
                        failed = new Line { File = id, Chart = "*", Class = "crash", Message = "compiler: " + e.GetType().Name + ": " + FirstLine(e.Message) };
                    }
                }))
            {
                output.Write(new Line { File = id, Chart = "*", Class = "timeout", Message = "the compiler did not come back within 180 s" }, null, last: true);
                return false;
            }
            if (failed is not null)
            {
                output.Write(failed, null, last: true);
                compiled?.Unload();
                return true;
            }
            string stopped = "";
            for (int k = 0; k < charts.Count; k++)
            {
                var chart = charts[k];
                bool last = k == charts.Count - 1;
                var line = new Line { File = id, Chart = chart.Name, Class = "timeout", Message = stopped };
                if (stopped.Length > 0)
                {
                    output.Write(line, null, last);
                    continue;
                }
                byte[]? trades = null;
                var limit = TimeSpan.FromSeconds(o.TimeLimit * Math.Max(1.0, chart.Bars.Count / 50_000.0));
                var clock = TimeSpan.FromTicks(Math.Max(4 * limit.Ticks, TimeSpan.FromMinutes(3).Ticks)) * (1 + o.Cuts);
                if (!Guarded(clock, () => trades = RunChart(line, compiled!, chart, feeds, limit, o)))
                {
                    for (int m = k; m < charts.Count; m++)
                        output.Write(new Line { File = id, Chart = charts[m].Name, Class = "timeout", Message = $"did not come back within {clock.TotalSeconds:F0} s on {chart.Name}" }, null, m == charts.Count - 1);
                    return false;
                }
                if (line.Class == "timeout")
                    stopped = "not run: a chart with fewer bars passed the time limit";
                output.Write(line, trades, last);
                if (!line.Strategy && line.Class == "ok")
                {
                    for (int m = k + 1; m < charts.Count; m++)
                        output.Write(new Line { File = id, Chart = charts[m].Name, Class = "ok", Message = "not a strategy" }, null, m == charts.Count - 1);
                    break;
                }
            }
            compiled!.Unload();
            return true;
        }

        private static bool Guarded(TimeSpan clock, Action action) =>
            Task.Factory.StartNew(action, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default).Wait(clock);

        private static Line CompileFailure(string id, CompiledScript compiled)
        {
            var first = compiled.Diagnostics.FirstOrDefault(d => d.Severity == DiagnosticSeverity.Error)
                ?? compiled.Diagnostics.FirstOrDefault(d => d.Severity != DiagnosticSeverity.Warning) ?? compiled.Diagnostics.First();
            string cls = compiled.Bound is null ? "parse"
                : first.Severity == DiagnosticSeverity.Error ? "bind"
                : first.Message.StartsWith("code generator: C#", StringComparison.Ordinal) ? "codegen" : "unsupported";
            return new Line { File = id, Chart = "*", Class = cls, Message = $"line {first.Line}: {first.Message}" };
        }

        /// <summary>One run; fills <paramref name="line"/> and returns the trades as a compressed block.</summary>
        private static byte[]? RunChart(Line line, CompiledScript compiled, Chart chart, PineFeeds? feeds, TimeSpan limit, Options o)
        {
            var watch = Stopwatch.StartNew();
            line.Message = "";
            if (o.Assume)
                PineAssumptions.Begin(o.OwnSymbols);   // of this thread, and so of this run
            try
            {
                PineContext Run(PineBarMagnifier? magnifier) => PineRunner.Run(compiled.Factory!, chart.Bars, chart.Symbol, version: compiled.Version, recordPlots: false,
                    timeLimit: limit, feeds: feeds, declared: x =>
                    {
                        line.Settings = x.Strategy is { } d ? Described(d) : "";
                        Attach(o, magnifier)(x);
                    });
                PineContext c;
                line.Magnified = chart.Magnifier is not null;
                try
                {
                    c = Run(chart.Magnifier);
                }
                catch (Exception e) when (chart.Magnifier is not null && Inner(e) is PineNotSupportedException)
                {
                    line.Message = "not magnified: " + FirstLine(Inner(e).Message);   // on the chart bar's assumed path instead
                    line.Magnified = false;
                    c = Run(null);
                }
                line.Class = "ok";
                line.Unverified = c.Unverified.ToList();
                line.FeedsRead = c.FeedsRead.Select(f => f.Symbol.Ticker + " " + f.Timeframe.Period(6)).OrderBy(x => x, StringComparer.Ordinal).ToList();
                if (c.Strategy is not { } s)
                    return null;
                line.Strategy = true;
                line.Closed = s.ClosedTrades.Count;
                line.Open = s.OpenTrades.Count;
                var all = s.ClosedTrades.Concat(s.OpenTrades).ToList();
                if (o.Cuts > 0 && all.Count > 0)
                    Cut(line, compiled, chart, feeds, limit, o, all);
                return all.Count == 0 ? null : Pack(all);
            }
            catch (Exception e)
            {
                var inner = Inner(e);
                string bar = e is PineRunException run ? $" (bar {run.Bar})" : "";
                line.Magnified = false;
                (line.Class, line.Message) = inner switch
                {
                    PineRuntimeException => ("runtime", FirstLine(inner.Message) + bar),
                    PineNotSupportedException => ("refused", FirstLine(inner.Message)),
                    PineTimeLimitException => ("timeout", FirstLine(inner.Message)),
                    _ => ("crash", inner.GetType().Name + ": " + FirstLine(inner.Message)),
                };
                return null;
            }
            finally
            {
                if (o.Assume)
                    line.Unverified.AddRange(PineAssumptions.End().Select(a => "assumed: " + a));
                line.Seconds = Math.Round(watch.Elapsed.TotalSeconds, 2);
            }
        }

        private static Exception Inner(Exception e) => e is PineRunException r ? r.InnerException ?? e : e;

        private static string Described(StrategyEngine s)
        {
            var set = s.Settings;
            return string.Create(CultureInfo.InvariantCulture, $"capital {set.InitialCapital} qty {set.DefaultQtyType} {set.DefaultQtyValue} pyramiding {set.Pyramiding} commission {set.CommissionType} {set.CommissionValue} slippage {set.SlippageTicks} on_close {(set.ProcessOrdersOnClose ? 1 : 0)} on_fills {(set.CalcOnOrderFills ? 1 : 0)} margin {set.MarginLong} {set.MarginShort}");
        }

        /// <summary>
        /// The look-ahead check: the script runs again over the chart up to the bar one of its entries fills on, followed by
        /// 35 days whose prices are moved, by turns to 70 % and to 140 %. Every entry and exit up to that bar has to be the
        /// whole run's: a difference means the script read a bar that did not exist yet (a daily close read during the day).
        /// <c>cuts_differ</c> counts the runs with a difference, <c>cuts_run</c> the runs that came through.
        /// </summary>
        private static void Cut(Line line, CompiledScript compiled, Chart chart, PineFeeds? feeds, TimeSpan limit, Options o, List<StrategyTrade> all)
        {
            var entries = all.Select(t => t.EntryBar).Distinct().OrderBy(b => b).ToList();
            var at = Enumerable.Range(1, o.Cuts).Select(k => entries[(int)((long)k * (entries.Count - 1) / o.Cuts)] + 1).Where(n => n < chart.Bars.Count).Distinct().ToList();
            bool movesFeeds = line.FeedsRead.Count > 0 || line.Magnified;
            int run = 0, differ = 0;
            for (int k = 0; k < at.Count; k++)
            {
                int n = at[k];
                long from = chart.Bars.Time[n];
                double factor = k % 2 == 0 ? 0.7 : 1.4;
                try
                {
                    var bars = Moved(chart.Bars, from, factor);
                    var around = movesFeeds ? Moved(feeds!, from, factor) : feeds;
                    var c = PineRunner.Run(compiled.Factory!, bars, chart.Symbol, version: compiled.Version, recordPlots: false, timeLimit: limit, feeds: around,
                        declared: Attach(o, line.Magnified ? Magnifier(bars, chart.Symbol, around, o.Finest) : null));
                    var part = c.Strategy!.ClosedTrades.Concat(c.Strategy.OpenTrades).ToList();
                    run++;
                    if (!Entries(all, n - 1).SetEquals(Entries(part, n - 1)) || !Exits(all, n - 1).SetEquals(Exits(part, n - 1)))
                        differ++;
                }
                catch (Exception e) when (e is PineRunException or PineNotSupportedException or PineTimeLimitException)
                {
                    line.Message = $"look-ahead run from bar {n}: {FirstLine(e.Message)}";   // not judged
                }
            }
            line.CutsRun = run;
            line.CutsDiffer = differ;
        }

        private static HashSet<(int, double, int)> Entries(List<StrategyTrade> trades, int lastBar) =>
            trades.Where(t => t.EntryBar <= lastBar).Select(t => (t.EntryBar, t.EntryPrice, Math.Sign(t.Size))).ToHashSet();

        private static HashSet<(int, int, double)> Exits(List<StrategyTrade> trades, int lastBar) =>
            trades.Where(t => t.ExitBar >= 0 && t.ExitBar <= lastBar).Select(t => (t.EntryBar, t.ExitBar, t.ExitPrice)).ToHashSet();

        /// <summary>The bars up to 35 days behind <paramref name="from"/>, the prices of those that open from then on times
        /// <paramref name="factor"/>; close times are filled in again by the run.</summary>
        private static PineBars Moved(PineBars b, long from, double factor)
        {
            int At(long time)
            {
                int i = Array.BinarySearch(b.Time, 0, b.Count, time);
                return i < 0 ? ~i : i;
            }
            int first = At(from), n = At(from + 35L * 86_400_000);
            double[] Prices(double[] v)
            {
                var r = v[..n];
                for (int i = first; i < n; i++)
                    r[i] *= factor;
                return r;
            }
            return new PineBars
            {
                Time = b.Time[..n], TimeClose = new long[n], Open = Prices(b.Open), High = Prices(b.High), Low = Prices(b.Low), Close = Prices(b.Close), Volume = b.Volume[..n], Count = n,
            };
        }

        /// <summary>The feeds moved the same way. A feed's bars have to be shorter than the chart's: a longer bar that opens
        /// before the cut would carry prices from behind it.</summary>
        private static PineFeeds Moved(PineFeeds feeds, long from, double factor)
        {
            var moved = new PineFeeds();
            foreach (var f in feeds.All)
                moved.Add(f.Symbol, Moved(f.Bars, from, factor), f.Timeframe, f.Source, f.Aliases.ToArray());
            return moved;
        }

        /// <summary>36 bytes a trade, little-endian: entry bar and exit bar (int32, -1 = open at the end), entry price, exit
        /// price, signed size (float64), commission (float32); the whole block zlib-compressed.</summary>
        private static byte[] Pack(List<StrategyTrade> trades)
        {
            var raw = new byte[trades.Count * TradeBytes];
            for (int i = 0; i < trades.Count; i++)
            {
                var t = trades[i];
                var at = raw.AsSpan(i * TradeBytes);
                BitConverter.TryWriteBytes(at, t.EntryBar);
                BitConverter.TryWriteBytes(at[4..], t.ExitBar);
                BitConverter.TryWriteBytes(at[8..], t.EntryPrice);
                BitConverter.TryWriteBytes(at[16..], t.ExitPrice);
                BitConverter.TryWriteBytes(at[24..], t.Size);
                BitConverter.TryWriteBytes(at[32..], (float)t.Commission);
            }
            using var packed = new MemoryStream();
            using (var z = new ZLibStream(packed, CompressionLevel.Optimal, leaveOpen: true))
                z.Write(raw);
            return packed.ToArray();
        }

        private static string FirstLine(string s)
        {
            int n = s.IndexOfAny(new[] { '\r', '\n' });
            return n < 0 ? s : s.Substring(0, n);
        }

        /// <summary>One script on one chart.</summary>
        private sealed class Line
        {
            public string File = "", Chart = "", Class = "", Message = "", Settings = "";
            public bool Strategy, Magnified;
            public int Closed, Open, CutsRun, CutsDiffer;
            public double Seconds;
            public List<string> FeedsRead = new List<string>(), Unverified = new List<string>();
        }

        /// <summary>The part's files. A script's lines are written together with its last chart, so a process that ends in the
        /// middle of a script leaves none of them and the next start runs it again; <c>.begun</c> counts the attempts.</summary>
        private sealed class Output : IDisposable
        {
            private readonly StreamWriter _lines, _begun;
            private readonly FileStream _trades;
            private readonly Dictionary<string, List<(Line Line, byte[]? Trades)>> _open = new Dictionary<string, List<(Line, byte[]?)>>();
            private bool _disposed;

            public HashSet<string> Done { get; } = new HashSet<string>(StringComparer.Ordinal);
            public Dictionary<string, int> Begun { get; } = new Dictionary<string, int>(StringComparer.Ordinal);
            public long Lines { get; private set; }
            public long Trades { get; private set; }

            public Output(string folder, string part)
            {
                string at = Path.Combine(folder, part);
                if (File.Exists(at + ".jsonl"))
                    foreach (var text in File.ReadLines(at + ".jsonl"))
                        using (var doc = JsonDocument.Parse(text))
                            Done.Add(doc.RootElement.GetProperty("file").GetString()!);
                if (File.Exists(at + ".begun"))
                    foreach (var id in File.ReadLines(at + ".begun"))
                        Begun[id] = Begun.TryGetValue(id, out int n) ? n + 1 : 1;
                _lines = new StreamWriter(at + ".jsonl", append: true, new UTF8Encoding(false)) { NewLine = "\n" };
                _begun = new StreamWriter(at + ".begun", append: true, new UTF8Encoding(false)) { NewLine = "\n", AutoFlush = true };
                _trades = new FileStream(at + ".trades", FileMode.Append, FileAccess.Write, FileShare.Read);
            }

            public void Begin(string id)
            {
                lock (_begun)
                    _begun.WriteLine(id);
            }

            public void Write(Line line, byte[]? trades, bool last)
            {
                lock (_begun)
                {
                    if (_disposed)
                        return;
                    if (!_open.TryGetValue(line.File, out var list))
                        _open[line.File] = list = new List<(Line, byte[]?)>();
                    list.Add((line, trades));
                    if (!last)
                        return;
                    _open.Remove(line.File);
                    var text = new StringBuilder();
                    foreach (var (l, block) in list)
                    {
                        long offset = _trades.Position;
                        if (block is not null)
                            _trades.Write(block);
                        text.Append(JsonSerializer.Serialize(new
                        {
                            file = l.File, chart = l.Chart, @class = l.Class, message = l.Message, strategy = l.Strategy, closed = l.Closed, open = l.Open, settings = l.Settings,
                            magnified = l.Magnified, feeds = l.FeedsRead, unverified = l.Unverified, cuts_run = l.CutsRun, cuts_differ = l.CutsDiffer, s = l.Seconds, offset, bytes = block?.Length ?? 0,
                        })).Append('\n');
                        Lines++;
                        Trades += l.Closed + l.Open;
                    }
                    _trades.Flush();
                    _lines.Write(text);
                    _lines.Flush();
                }
            }

            public void Dispose()
            {
                lock (_begun)
                {
                    if (_disposed)
                        return;
                    _disposed = true;
                    _lines.Dispose();
                    _begun.Dispose();
                    _trades.Dispose();
                }
            }
        }
    }
}
