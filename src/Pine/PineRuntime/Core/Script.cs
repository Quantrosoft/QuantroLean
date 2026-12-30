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
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// The base of every compiled script. The code generator emits a subclass: the declaration statement goes into
    /// <see cref="Declare"/>, the global scope into <see cref="OnBar"/>, the recording of built-in variables whose
    /// history the script reads into <see cref="EndBar"/>. Every call site's state is allocated when the instance is
    /// created, so a new instance is a fresh run (a request.security() context runs its own instance).
    /// </summary>
    public abstract class PineScript
    {
        public PineContext C = null!;

        /// <summary>The compiler's plan of the requested contexts; null for a script without request.security() or
        /// request.security_lower_tf() calls.</summary>
        public virtual RequestPlan? Requests => null;

        public virtual void Declare() { }

        public abstract void OnBar();

        public virtual void EndBar() { }
    }

    /// <summary>
    /// The compiler's plan of the requested contexts (RequestFlow in the compiler). TradingView evaluates the
    /// expression of every request.security() call site on every bar of the requested context, with only the code
    /// before the call that it depends on (user manual, Other timeframes and data: "Declared variables", "Dynamic
    /// requests"). Call sites whose slices do not disturb each other form a group that shares one requested context
    /// per target; that context runs the global statements of the group's slices, and every member records its
    /// expression there.
    /// </summary>
    public sealed class RequestPlan
    {
        private readonly bool[][] _groupRuns, _groupMembers, _groupFeeds;
        private readonly int[] _siteGroup, _siteLimit;
        private readonly string?[] _siteRefusal;
        private readonly bool[][] _allRuns, _allMembers;

        /// <param name="statements">The number of global statements.</param>
        /// <param name="groupStatements">Per group: the global statements its requested context runs.</param>
        /// <param name="groupSites">Per group: its call sites.</param>
        /// <param name="groupFeeding">Per group: the request call sites whose values reach its members' expressions.</param>
        /// <param name="siteGroup">Per call site: its group.</param>
        /// <param name="siteLimit">Per call site: the last global statement before (or holding) the call that its own
        /// context runs when every request is evaluated.</param>
        /// <param name="siteRefusal">Per call site: why it is refused, or null.</param>
        public RequestPlan(int statements, int[][] groupStatements, int[][] groupSites, int[][] groupFeeding, int[] siteGroup,
            int[] siteLimit, string?[] siteRefusal)
        {
            _siteGroup = siteGroup;
            _siteLimit = siteLimit;
            _siteRefusal = siteRefusal;
            int sites = siteGroup.Length;
            _groupRuns = groupStatements.Select(g => Flags(statements, g)).ToArray();
            _groupMembers = groupSites.Select(g => Flags(sites, g)).ToArray();
            _groupFeeds = groupFeeding.Select(g => Flags(sites, g)).ToArray();
            _allRuns = siteLimit.Select(limit => Flags(statements, Enumerable.Range(0, Math.Max(0, Math.Min(limit + 1, statements))))).ToArray();
            _allMembers = Enumerable.Range(0, sites).Select(s => Flags(sites, new[] { s })).ToArray();
        }

        private static bool[] Flags(int count, IEnumerable<int> set)
        {
            var flags = new bool[count];
            foreach (int i in set)
                flags[i] = true;
            return flags;
        }

        internal int Sites => _siteGroup.Length;

        internal string? Refusal(int site) => _siteRefusal[site];

        /// <summary>The requested context of a call site: its key among the requesting context's requested contexts
        /// (with the target), the statements it runs, the call sites it records and the request call sites that reach
        /// them (null: all; every request is evaluated).</summary>
        internal (string Key, bool[] Runs, bool[] Members, bool[]? Feeds) For(int site, bool all) => all
            ? ("a" + site, _allRuns[site], _allMembers[site], null)
            : ("g" + _siteGroup[site], _groupRuns[_siteGroup[site]], _groupMembers[_siteGroup[site]], _groupFeeds[_siteGroup[site]]);
    }

    /// <summary>A runtime error with the bar it happened on, as TradingView reports "Error on bar N".</summary>
    public sealed class PineRunException : Exception
    {
        public int Bar { get; }

        public PineRunException(int bar, Exception inner) : base($"Error on bar {bar}: {inner.Message}", inner) => Bar = bar;
    }

    public sealed partial class PineContext
    {
        /// <summary>Makes a new instance of the script (for request.security() contexts).</summary>
        public Func<PineScript>? Factory { get; init; }

        /// <summary>The chart type of the bars: "" (candles) or "heikinashi".</summary>
        public string ChartType { get; init; } = "";

        /// <summary>The most loop iterations one bar may run. TradingView stops a loop that runs longer than its time
        /// limit ("Loop takes too long to execute"); this engine counts iterations instead, so the limit is a safety
        /// net against endless loops, not TradingView's rule (not measured yet).</summary>
        public long MaxLoopSteps { get; set; } = 10_000_000;

        /// <summary>When set, a run whose thread has used that much CPU time (<see cref="ThreadCpu"/>) stops with
        /// <see cref="PineTimeLimitException"/>. CPU time rather than the clock, so that waiting for a processor does not
        /// count (the CPU time itself still grows on a busy machine, see <see cref="ThreadCpu"/>); a requested context
        /// runs on the same thread and shares it.</summary>
        public TimeSpan? Deadline { get; set; }

        private long _loopSteps;

        /// <summary>The start of a `for` loop. An na `to` prevents iteration (user manual v5 and v6, Language / Loops:
        /// "the header's final counter value is na, which prevents iteration", read 09.12.2026; the generated code
        /// compares the counter with it, which is false for na); an na `by` runs the body once (measured by PyneSys,
        /// see the code generator's EmitForTo). How many iterations a loop with an na `from` runs is not documented and
        /// not measured on TradingView yet: such a loop is refused, not run zero times.</summary>
        public double LoopBound(double value) => double.IsNaN(value) && !PineAssumptions.Take("a for loop with an na start runs zero times")
            ? throw new PineNotSupportedException("a for loop with an na start (TradingView's iteration count is not measured yet)")
            : value;

        /// <summary>Called by the generated code at the start of every loop iteration.</summary>
        public void LoopStep()
        {
            if (++_loopSteps > MaxLoopSteps)
                throw new PineRuntimeException($"A loop ran more than {MaxLoopSteps} iterations on one bar.");
            if ((_loopSteps & 0xFFFF) == 0)
                CheckDeadline();
        }

        internal void StartBarSteps()
        {
            _loopSteps = 0;
            CheckDeadline();
        }

        private long _deadlineCheckAt;

        // The thread's CPU time is a system call, which cost more than the bars themselves in the requested contexts
        // of a published script (nested requests on 1-minute bars): it is read at most every 10 ms of the clock. A
        // thread's CPU time grows no faster than the clock, so the limit is passed by at most that much.
        private void CheckDeadline()
        {
            if (Deadline is not TimeSpan d)
                return;
            long now = System.Diagnostics.Stopwatch.GetTimestamp();
            if (now < _deadlineCheckAt)
                return;
            _deadlineCheckAt = now + System.Diagnostics.Stopwatch.Frequency / 100;
            if (ThreadCpu.Now() > d)
                throw new PineTimeLimitException($"The run passed its time limit (CPU time of its thread) on bar {Bar}.");
        }

        // Exchange-session bounds in minutes after local midnight, from syminfo.session hours ("0930-1600").
        internal (int Start, int End) SessionMinutes
        {
            get
            {
                var h = Symbol.SessionHours;
                if (h.Length >= 9 && h[4] == '-'
                    && int.TryParse(h.AsSpan(0, 4), NumberStyles.None, CultureInfo.InvariantCulture, out int a)
                    && int.TryParse(h.AsSpan(5, 4), NumberStyles.None, CultureInfo.InvariantCulture, out int b))
                {
                    int start = a / 100 * 60 + a % 100, end = b / 100 * 60 + b % 100;
                    return (start, end <= start ? end + 1440 : end);
                }
                return (0, 1440);
            }
        }
    }

    /// <summary>Runs a compiled script over bars.</summary>
    public static class PineRunner
    {
        /// <summary>Runs the script from the first to the last bar and returns the context with the outputs and the
        /// strategy's trades. A runtime error stops the run with <see cref="PineRunException"/>.</summary>
        public static PineContext Run(Func<PineScript> factory, PineBars bars, PineSymbol symbol, PineTimeframe? timeframe = null,
            int version = 6, IReadOnlyDictionary<string, object?>? inputs = null, bool recordPlots = true, TimeSpan? timeLimit = null,
            bool skipUnneededRequests = true, PineFeeds? feeds = null, Action<PineContext>? declared = null)
        {
            var tf = timeframe ?? PineTimeframe.Infer(bars);
            var zone = PineContext.FindZone(symbol.Timezone);
            var c = new PineContext(zone) { Bars = bars, Timeframe = tf, Symbol = symbol, Version = version, Factory = factory };
            c.SkipUnneededRequests = skipUnneededRequests;
            c.Feeds = feeds;
            PineCalendar.FillTimeClose(c);
            c.Out.RecordPlots = recordPlots;
            if (timeLimit is TimeSpan limit)
                c.Deadline = ThreadCpu.Now() + limit;
            if (inputs is not null)
                foreach (var kv in inputs)
                    c.InputValues[kv.Key] = kv.Value;
            CallState.Restart();
            var script = factory();
            Execute(c, script, s => s.OnBar(), declared);
            return c;
        }

        /// <summary>Declares the script, calls <paramref name="declared"/> (a host attaching itself to the strategy
        /// the declaration made), then runs <paramref name="perBar"/> on every bar with the strategy's fills before and
        /// its bookkeeping after.</summary>
        /// <param name="developing">Called on each bar before the script's execution on it ([LIVE-REQUESTS]: the executions on
        /// the bar while it is not finished).</param>
        internal static void Execute(PineContext c, PineScript script, Action<PineScript> perBar, Action<PineContext>? declared = null,
            Action<int>? developing = null)
        {
            script.C = c;
            c.Plan = script.Requests;
            script.Declare();
            declared?.Invoke(c);
            if (c.ScriptTimeframe is not null && ReferenceEquals(c.Chart, c))
            {
                // indicator(timeframe=...): the script runs on the bars of its timeframe and its plots are mapped back.
                P.RunScriptTimeframe(c);
                return;
            }
            // indicator(calc_bars_count = n): the last n bars are the whole history of the script. Measured on TradingView in
            // v6 (Tealstreet/tealscript-oracle, "time offset", "vwap source actual volume hole state"): it runs from the
            // n-th bar from the end on, bar_index is 0 there, history before it is na and a plot begins with it.
            var chart = c.Bars;
            int skipped = c.Declaration.CalcBarsCount > 0 && ReferenceEquals(c.Chart, c) ? Math.Max(0, chart.Count - c.Declaration.CalcBarsCount) : 0;
            if (skipped > 0)
            {
                if (c.Plan is not null)
                    throw new PineNotSupportedException("indicator(calc_bars_count=...) with a request.*() call (which bars the requested context has is not measured yet)");
                c.UseBars(chart.Last(chart.Count - skipped));
            }
            int i = 0;
            var outer = PineContext.Current;
            PineContext.Current = c;
            try
            {
                for (i = 0; i < c.Bars.Count; i++)
                {
                    c.Bar = i;
                    developing?.Invoke(i);
                    c.StartBarSteps();
                    c.Out.BeginBar();
                    if (c.Strategy is { Settings.CalcOnOrderFills: true } strategy)
                        ProcessOrderFills(c, script, perBar, strategy);
                    else
                        c.Strategy?.ProcessBar();
                    perBar(script);
                    script.EndBar();
                    c.CloseHistories();
                    c.Strategy?.EndBar();
                }
            }
            catch (PineRuntimeException e)
            {
                throw new PineRunException(i, e);
            }
            finally
            {
                PineContext.Current = outer;
            }
            if (skipped > 0)
            {
                foreach (var plot in c.Out.Plots)
                    plot.Values.InsertRange(0, System.Linq.Enumerable.Repeat(double.NaN, skipped));
                c.UseBars(chart);
            }
        }

        /// <summary>
        /// The fills of a bar before its definitive execution with strategy(calc_on_order_fills=true) (PyneCore
        /// core/script_runner _coof_loop, from PyneSys' measurements on TradingView). When the walk from the open fills
        /// something, the script runs at the point of the bar's path it stopped at, from its state at the bar's start,
        /// and its orders are processed from there (StrategyEngine.MarkPass, ProcessPass); each further execution
        /// stands at least one point further on, and a fill on the leg to the close runs nothing more, so a bar runs at
        /// most four times (measured). The script's state goes back to the bar's start before the definitive execution;
        /// the strategy keeps what the repeated executions did.
        /// </summary>
        private static void ProcessOrderFills(PineContext c, PineScript script, Action<PineScript> perBar, StrategyEngine strategy)
        {
            int before = strategy.FillCount;
            strategy.ProcessBar();
            int fills = strategy.FillCount;
            if (fills == before)
                return;
            if (c.Capturing is not null)
                throw new PineNotSupportedException("strategy(calc_on_order_fills=true) with fills in a requested context");
            var snapshot = PineStateSnapshot.Save(script, c.Out);
            // Drawings are recorded on their first change (PineStateSnapshot.Record).
            var outer = PineDrawing.Journal;
            PineDrawing.Journal = snapshot;
            try
            {
                bool fresh = true;
                for (int cursor = strategy.PathNode; fills > before && cursor <= 2; cursor = Math.Max(cursor + 1, strategy.PathNode))
                {
                    if (!fresh)
                        snapshot.Restore();
                    fresh = false;
                    strategy.MarkPass(cursor);
                    c.StartBarSteps();
                    c.Out.BeginBar();
                    c.InOrderFillPass = true;
                    try
                    {
                        perBar(script);
                    }
                    finally
                    {
                        c.InOrderFillPass = false;
                    }
                    before = fills;
                    strategy.ProcessPass(cursor);
                    fills = strategy.FillCount;
                }
                snapshot.Restore();
            }
            finally
            {
                PineDrawing.Journal = outer;
            }
            c.StartBarSteps();
            c.Out.BeginBar();
        }
    }

    /// <summary>Periods of a timeframe in the exchange's time zone: which bars belong to one higher-timeframe bar,
    /// and the close time of each bar.</summary>
    public static class PineCalendar
    {
        /// <summary>
        /// [OVERNIGHT-DAYS] The trading day an exchange-local time belongs to: the day its session ends on. A session
        /// that runs over midnight ("1700-1700" of a currency pair) opens on the previous calendar day. Evidence: the
        /// user manual, Concepts / Time, time_tradingday: "the 'Monday' session for 'EURUSD' starts on Sunday at 17:00
        /// and ends on Monday"; its value "changes only when a new session starts".
        /// </summary>
        public static DateTime TradingDate(PineContext c, DateTime local)
        {
            var (start, end) = c.SessionMinutes;
            return end > 1440 && local.TimeOfDay.TotalMinutes >= start ? local.Date.AddDays(1) : local.Date;
        }

        /// <summary>
        /// The period of timeframe <paramref name="tf"/> the bar opening at <paramref name="timeMs"/> belongs to.
        /// Days are trading days (<see cref="TradingDate"/>; the session of an equity lies within one calendar day);
        /// weeks start on Monday; months are calendar months; intraday periods are counted from the session start of the
        /// day, as an equity's 60-minute bars start at 09:30 and a currency pair's 4-hour bars at 17:00.
        /// Several days, weeks or months count from the start of each year: days as the number of the day the market
        /// opens on (<see cref="DayOfYear"/>), weeks from the year's first Monday (a week belongs to the year of its
        /// Monday), months from January (3M = quarters). Measured on TradingView: CAPITALCOM:EURUSD, 32036 bars of
        /// timeframe.change() on 2D, 3D, 7D, 3W, 5W, 7W and 3M (PyneCore tests/t01_lib/t01_timeframe).
        /// </summary>
        public static long PeriodKey(PineContext c, long timeMs, PineTimeframe tf)
        {
            var local = c.Local(timeMs);
            var date = TradingDate(c, local);
            long day = (long)(date - DateTime.UnixEpoch.Date).TotalDays;
            int m = Math.Max(tf.Multiplier, 1);
            switch (tf.Unit)
            {
                case "D":
                    return m == 1 ? day : date.Year * 1000L + DayOfYear(c.Symbol, date, tf) / m;
                case "W":
                    var monday = date.AddDays(-(((int)date.DayOfWeek + 6) % 7));
                    return monday.Year * 1000L + (monday.DayOfYear - 1) / 7 / m;
                case "M":
                    return date.Year * 1000L + (date.Month - 1) / m;
                case "T":
                    throw new PineNotSupportedException("tick timeframes");
                default:
                    double sinceSession = (local - SessionStart(c, date)).TotalSeconds;
                    return day * 1_000_000 + (long)Math.Floor(sinceSession / tf.Seconds);
            }
        }

        /// <summary>
        /// The number of a trading day in its year, from 0, as multi-day bars count it (measured on TradingView by
        /// PyneSys, PyneCore core/resampler.py): every day where the market never closes (BINANCE:BTCUSDT), every
        /// Monday to Friday on currency pairs and CFDs, whose holidays count too (OANDA and CAPITALCOM). An exchange's
        /// own symbols leave out its holidays, and a run has no holiday calendar: refused.
        /// </summary>
        private static int DayOfYear(PineSymbol symbol, DateTime date, PineTimeframe tf)
        {
            int before = date.DayOfYear - 1;
            if (symbol.Type == "crypto" || symbol.SessionHours == "24x7")
                return before;
            if (symbol.Type is not ("forex" or "cfd"))
                throw new PineNotSupportedException($"the {tf} timeframe of a {symbol.Type} symbol (its bars follow the exchange's holidays)");
            int weekdays = 0, first = (int)new DateTime(date.Year, 1, 1).DayOfWeek;
            for (int i = 0; i < before; i++)
                weekdays += (first + i) % 7 is not (0 or 6) ? 1 : 0;
            return weekdays;
        }

        /// <summary>The exchange-local start and end of the session of a trading day.</summary>
        private static DateTime SessionStart(PineContext c, DateTime tradingDate)
        {
            var (start, end) = c.SessionMinutes;
            return tradingDate.AddMinutes(end > 1440 ? start - 1440 : start);
        }

        private static DateTime SessionEnd(PineContext c, DateTime tradingDate)
        {
            int end = c.SessionMinutes.End;
            return tradingDate.AddMinutes(end > 1440 ? end - 1440 : end);
        }

        /// <summary>
        /// Fills the close time of bars that do not carry one. Intraday: the next period's start, capped at the
        /// session end. Daily: the session end of the trading day. Weekly and monthly: the session end of the last weekday of
        /// the period. The close time of a daily bar on TradingView is not measured yet (open point in
        /// src/Pine/README.md).
        /// </summary>
        public static void FillTimeClose(PineContext c)
        {
            var b = c.Bars;
            var tf = c.Timeframe;
            for (int i = 0; i < b.Count; i++)
            {
                if (b.TimeClose[i] != 0)
                    continue;
                var local = c.Local(b.Time[i]);
                var date = TradingDate(c, local);
                DateTime closeLocal;
                if (tf.IsIntraday)
                {
                    var next = local.AddSeconds(tf.Seconds);
                    var sessionEnd = SessionEnd(c, date);
                    closeLocal = local < sessionEnd && next > sessionEnd ? sessionEnd : next;
                }
                else
                {
                    var last = date;
                    if (tf.IsWeekly)
                    {
                        int toFriday = ((int)DayOfWeek.Friday - (int)last.DayOfWeek + 7) % 7;
                        last = last.AddDays(toFriday + 7 * (Math.Max(tf.Multiplier, 1) - 1));
                    }
                    else if (tf.IsMonthly)
                    {
                        last = new DateTime(last.Year, last.Month, 1).AddMonths(Math.Max(tf.Multiplier, 1)).AddDays(-1);
                        while (last.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday)
                            last = last.AddDays(-1);
                    }
                    closeLocal = SessionEnd(c, last);
                }
                b.TimeClose[i] = ToUtcMs(c, closeLocal);
            }
        }

        public static long ToUtcMs(PineContext c, DateTime local)
        {
            var utc = TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(local, DateTimeKind.Unspecified), c.Zone);
            return (long)(utc - DateTime.UnixEpoch).TotalMilliseconds;
        }

        /// <summary>Bars of a higher timeframe built from the context's bars: open of the first, highest high, lowest
        /// low, close of the last, summed volume; time of the first bar, close time of the last.</summary>
        public static PineBars Aggregate(PineContext c, PineTimeframe tf)
        {
            var src = c.Bars;
            var dst = PineBars.Create(Math.Max(1, src.Count / 4));
            long key = long.MinValue;
            for (int i = 0; i < src.Count; i++)
            {
                long k = PeriodKey(c, src.Time[i], tf);
                if (k != key || dst.Count == 0)
                {
                    dst.Add(src.Time[i], src.TimeClose[i], src.Open[i], src.High[i], src.Low[i], src.Close[i], src.Volume[i]);
                    key = k;
                    continue;
                }
                int j = dst.Count - 1;
                dst.High[j] = Math.Max(dst.High[j], src.High[i]);
                dst.Low[j] = Math.Min(dst.Low[j], src.Low[i]);
                dst.Close[j] = src.Close[i];
                dst.Volume[j] += src.Volume[i];
                dst.TimeClose[j] = src.TimeClose[i];
            }
            return dst;
        }

        /// <summary>Heikin Ashi bars of <paramref name="src"/> by the textbook definition: close = ohlc4, open = the
        /// mean of the previous Heikin Ashi open and close (the first: the mean of open and close), high and low
        /// widened to include them. TradingView's seed of the first bar is not measured yet.</summary>
        public static PineBars HeikinAshi(PineBars src)
        {
            var dst = PineBars.Create(src.Count);
            double prevOpen = double.NaN, prevClose = double.NaN;
            for (int i = 0; i < src.Count; i++)
            {
                double c = (src.Open[i] + src.High[i] + src.Low[i] + src.Close[i]) / 4;
                double o = i == 0 ? (src.Open[i] + src.Close[i]) / 2 : (prevOpen + prevClose) / 2;
                dst.Add(src.Time[i], src.TimeClose[i], o, Math.Max(src.High[i], Math.Max(o, c)), Math.Min(src.Low[i], Math.Min(o, c)), c, src.Volume[i]);
                prevOpen = o;
                prevClose = c;
            }
            return dst;
        }

        /// <summary>The last index j with a[j] &lt;= value, or -1.</summary>
        public static int LastAtOrBefore(long[] a, int count, long value)
        {
            int lo = 0, hi = count - 1, found = -1;
            while (lo <= hi)
            {
                int mid = (lo + hi) >> 1;
                if (a[mid] <= value)
                {
                    found = mid;
                    lo = mid + 1;
                }
                else
                    hi = mid - 1;
            }
            return found;
        }
    }
}
