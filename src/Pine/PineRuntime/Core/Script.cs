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

        /// <summary>Hands the `var` and `varip` variables that can reach an array, a matrix or a map to
        /// <paramref name="owners"/>, in the order they are declared.</summary>
        public virtual void Keep(PineOwners owners) { }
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
        private readonly int[] _siteReach, _siteCounted, _siteOwn;
        private readonly bool[][] _allRuns, _allMembers;

        /// <param name="statements">The number of global statements.</param>
        /// <param name="groupStatements">Per group: the global statements its requested context runs.</param>
        /// <param name="groupSites">Per group: its call sites.</param>
        /// <param name="groupFeeding">Per group: the request call sites whose values reach its members' expressions.</param>
        /// <param name="siteGroup">Per call site: its group.</param>
        /// <param name="siteLimit">Per call site: the last global statement before (or holding) the call that its own
        /// context runs when every request is evaluated.</param>
        /// <param name="siteRefusal">Per call site: why it is refused, or null.</param>
        /// <param name="siteReach">Per call site: how its request gets known (RequestReach in the compiler): 2 before the first
        /// bar, 3 when it runs (its symbol or timeframe is a series value), 1 when it only reads what others made, 0 when
        /// nothing reaches it or reads its result, 4 when only variables read it that nothing reads.</param>
        /// <param name="siteCounted">Per call site: 1 when it passes calc_bars_count.</param>
        /// <param name="siteOwn">Per call site: 1 when it names the symbol and the timeframe of the context it runs in.</param>
        /// <param name="asTheyRun">True when no request is known before it runs (v5 with dynamic_requests = true).</param>
        public RequestPlan(int statements, int[][] groupStatements, int[][] groupSites, int[][] groupFeeding, int[] siteGroup,
            int[] siteLimit, string?[] siteRefusal, int[] siteReach, int[] siteCounted, int[] siteOwn, bool asTheyRun)
        {
            (_siteReach, _siteCounted, _siteOwn, AsTheyRun) = (siteReach, siteCounted, siteOwn, asTheyRun);
            Counted = siteCounted.Where((counted, s) => counted != 0 && siteReach[s] != 0).Any();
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

        /// <summary>True when a call the script reaches passes calc_bars_count.</summary>
        internal bool Counted { get; }

        /// <summary>True when TradingView registers the request of the call site before the first bar.</summary>
        internal bool IsStatic(int site) => _siteReach[site] == 2;

        /// <summary>True when the request of the call site gets known when it runs: its symbol or timeframe is a series value.</summary>
        internal bool IsLate(int site) => _siteReach[site] == 3;

        /// <summary>True when only variables read the result that nothing reads.</summary>
        internal bool IsUnclear(int site) => _siteReach[site] == 4;

        /// <summary>True when nothing reaches the call site or reads its result.</summary>
        internal bool IsIdle(int site) => _siteReach[site] == 0;

        internal bool IsCounted(int site) => _siteCounted[site] != 0;

        /// <summary>True when the call names the symbol and the timeframe of the context it runs in.</summary>
        internal bool NamesItsContext(int site) => _siteOwn[site] != 0;

        /// <summary>True when no request is known before it runs (v5 with dynamic_requests = true).</summary>
        internal bool AsTheyRun { get; }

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
                if (c.Plan is { Counted: true } && !PineAssumptions.Take("calc_bars_count of a request: every bar is calculated"))
                    throw new PineNotSupportedException("indicator(timeframe=...) with a request that passes calc_bars_count (which bars it counts is not measured)");
                P.RunScriptTimeframe(c);
                return;
            }
            // indicator(calc_bars_count = n): the last n bars are the whole history of the script. Measured on TradingView in
            // v6 (Tealstreet/tealscript-oracle, "time offset", "vwap source actual volume hole state"): it runs from the
            // n-th bar from the end on, bar_index is 0 there, history before it is na and a plot begins with it. A request on
            // the chart's own bars can limit the script the same way, and both limit the requested contexts
            // (PineRequestWindows).
            var chart = c.Bars;
            int skipped = 0;
            if (ReferenceEquals(c.Chart, c))
            {
                c.Windows = PineRequestWindows.Of(c);
                int calculated = c.Windows?.Script ?? c.Declaration.CalcBarsCount;
                skipped = calculated > 0 ? Math.Max(0, chart.Count - calculated) : 0;
            }
            if (skipped > 0)
            {
                c.UseBars(chart.Last(chart.Count - skipped), chart);
                c.Strategy?.Magnifier?.Skip(skipped);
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
                    c.SeparateCollections(script);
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
                c.UseBars(chart, null);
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
}
