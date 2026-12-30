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
using System.Collections.Generic;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// The bars a script and its requested contexts calculate when a declaration or a request limits them
    /// (calc_bars_count). The rules are measured on TradingView by PyneSys (PyneCore's test scripts
    /// tests/t01_lib/t40_security 092-116, December 2026; facts only):
    /// - indicator(calc_bars_count = N) runs the script on the last N chart bars, and every requested context calculates its
    ///   own last max(1, floor(N x chart timeframe / context timeframe)) bars, "15" and request.security_lower_tf() on a "30"
    ///   chart included (500 bars of 30 minutes: 1000 of "15", 250 of "60", 62 of "240", 10 of "D", 1 of "W" and "M");
    /// - a static request.security() call (RequestReach in the compiler) on the chart's own symbol and timeframe with
    ///   calc_bars_count = N limits the whole script like the declaration, a strategy too, also when the call never runs; the
    ///   largest count of all of them wins. A dynamic one limits nothing;
    /// - TradingView loads one series per feed (symbol, timeframe, chart type) and every call on the feed reads it. It covers
    ///   the widest static request: the largest count, the whole feed when one of them has no count, and never less than the
    ///   script's own window needs. Dynamic calls read it as it is; when no static call names the feed, the first dynamic call
    ///   that runs makes it with its own request;
    /// - a feed request.security_lower_tf() reads has the last min(N, 100000) intrabars up to the end of the chart's last bar
    ///   when every request of it has a count, also under a wider window of the script; its count never limits the script;
    /// - all counts are known before the first bar, wherever the calls stand.
    /// <para>
    /// The counts of a script's calls are read by running it on its first bar, and where that leaves a static call open on
    /// its last bar, before the run (<see cref="Probe"/>): every call that runs there registers its request, and the generated
    /// code registers global ones that stand under a condition (PineContext.Registers). A static call whose request is not
    /// known that way is refused, and so is what is not
    /// measured: a nested request in such a script, a call without a count beside a limiting one on the chart's own feed,
    /// and a limited feed of Heikin Ashi bars (whether they start from the first bar of the window).
    /// </para>
    /// </summary>
    internal sealed class PineRequestWindows
    {
        /// <summary>The most intrabars a counted lower-timeframe feed has (measured).</summary>
        private const int MostIntrabars = 100_000;

        private sealed class Feed
        {
            public bool Static, Open, Lower;
            public int Widest;
            public readonly HashSet<int> Sites = new HashSet<int>();

            public void Add(int site, int count)
            {
                Sites.Add(site);
                Open |= count == 0;
                Widest = Math.Max(Widest, count);
            }
        }

        private readonly Dictionary<string, Feed> _feeds = new Dictionary<string, Feed>(StringComparer.Ordinal);
        private readonly RequestPlan _plan;
        private readonly PineContext _chart;
        private readonly bool[] _registered;
        private bool _ownOpen, _nested;
        private int _inside;

        /// <summary>The script calculates the last so many chart bars; 0 = all.</summary>
        public int Script { get; private set; }

        private PineRequestWindows(PineContext chart, RequestPlan plan)
        {
            (_chart, _plan) = (chart, plan);
            _registered = new bool[plan.Sites];
        }

        /// <summary>The windows of a run whose declaration has run; null when nothing limits its requests.</summary>
        public static PineRequestWindows? Of(PineContext chart)
        {
            if (chart.Plan is not { } plan)
                return null;
            bool counted = plan.Counted && !PineAssumptions.Take("calc_bars_count of a request: every bar is calculated");
            if (!counted && chart.Declaration.CalcBarsCount == 0)
                return null;
            var windows = new PineRequestWindows(chart, plan);
            if (counted)
                windows.Probe();
            windows.Script = Math.Max(windows.Script, chart.Declaration.CalcBarsCount);
            return windows;
        }

        // ---- the requests, before the first bar ----

        /// <summary>
        /// Runs a new instance of the script on the first bar, with every request answered by its expression's value there, to
        /// learn the requests of its calls: symbol, timeframe and count are simple values, the same on every bar. When a
        /// static call has not registered there (it stands behind barstate.islast, or the bar stops with an error before it),
        /// the last bar runs alone: TradingView knows the counts before any bar runs, so an error outside the window it
        /// limits the script to is never reached (measured).
        /// </summary>
        private void Probe()
        {
            string? stopped = RunProbe(_chart.Bars);
            if (Missing() >= 0)
                stopped = RunProbe(_chart.Bars.Last(1)) ?? stopped;
            if (Missing() is int site and >= 0)
                throw new PineNotSupportedException("calc_bars_count: the request of the call site " + site + " is not known before the first bar"
                    + (stopped is null ? " (a call that does not run there and whose arguments are not global values)" : $" (the first bar stops: {stopped})"));
            if (_nested)
                throw new PineNotSupportedException("calc_bars_count of a request.*() call in a script with nested requests (which bars they have is not measured)");
            if (_ownOpen && Script > 0)
                throw new PineNotSupportedException("request.security() on the chart's own bars with calc_bars_count beside one without it (whether the script is limited is not measured)");
        }

        /// <summary>A static call that has not registered its request, or -1.</summary>
        private int Missing()
        {
            for (int s = 0; s < _registered.Length; s++)
                if (_plan.IsStatic(s) && !_registered[s])
                    return s;
            return -1;
        }

        private string? RunProbe(PineBars bars)
        {
            var c = new PineContext(_chart.Zone)
            {
                Bars = bars, Timeframe = _chart.Timeframe, Symbol = _chart.Symbol, Version = _chart.Version, Factory = _chart.Factory,
                ChartType = _chart.ChartType,
            };
            c.Feeds = _chart.Feeds;
            c.Deadline = _chart.Deadline;
            c.MaxLoopSteps = _chart.MaxLoopSteps;
            c.Probe = this;
            c.Out.RecordPlots = false;
            foreach (var kv in _chart.InputValues)
                c.InputValues[kv.Key] = kv.Value;
            CallState.Restart();
            var script = _chart.Factory!();
            script.C = c;
            c.Plan = script.Requests;
            var outer = PineContext.Current;
            PineContext.Current = c;
            try
            {
                script.Declare();
                c.StartBarSteps();
                c.Out.BeginBar();
                c.Strategy?.ProcessBar();
                script.OnBar();
                return null;
            }
            catch (PineRuntimeException e)
            {
                return e.Message;
            }
            finally
            {
                PineContext.Current = outer;
                _inside = 0;
            }
        }

        /// <summary>A request.security() call on the probed bar: registers its request and answers with the expression.</summary>
        public T Request<T>(PineContext C, int site, string symbol, string timeframe, string currency, double count, Func<T> expression)
        {
            bool other = Register(C, site, false, symbol, timeframe, currency, count);
            return Evaluate(expression, other);
        }

        /// <summary>A request.security_lower_tf() call on the probed bar.</summary>
        public PineArray<T> RequestLower<T>(PineContext C, int site, string symbol, string timeframe, string currency, double count, Func<T> expression)
        {
            bool other = Register(C, site, true, symbol, timeframe, currency, count);
            return new PineArray<T>(new[] { Evaluate(expression, other) });
        }

        private T Evaluate<T>(Func<T> expression, bool other)
        {
            _inside += other ? 1 : 0;
            T value = expression();
            _inside -= other ? 1 : 0;
            return value;
        }

        /// <summary>Notes a call's request; true when it names another feed than the chart's.</summary>
        public bool Register(PineContext C, int site, bool lower, string symbol, string timeframe, string currency, double count)
        {
            _registered[site] = true;
            // What a nested call names depends on the context it runs in (an empty symbol or timeframe, syminfo.tickerid).
            _nested |= _inside > 0;
            if (P.FeedKey(C, symbol, timeframe, currency) is not { } feed)
                return true;    // no bars of it in this run: no other call shares its series
            int bars = Count(count);
            if (feed.Own)
            {
                if (!lower && _plan.IsStatic(site))
                {
                    _ownOpen |= bars == 0;
                    Script = Math.Max(Script, bars);
                }
                return false;
            }
            Add(feed.Key, site, lower, bars);
            return true;
        }

        private void Add(string key, int site, bool lower, int bars)
        {
            bool isStatic = _plan.IsStatic(site);
            if (!_feeds.TryGetValue(key, out var f))
                _feeds[key] = f = new Feed { Static = isStatic };
            else if (isStatic && !f.Static)
            {
                // The static requests make the feed, whatever a dynamic call asked for before.
                _feeds[key] = f = new Feed { Static = true, Lower = f.Lower };
            }
            else if (!isStatic)
            {
                f.Lower |= lower;
                return;
            }
            f.Lower |= lower;
            f.Add(site, bars);
        }

        /// <summary>A count given as na is none.</summary>
        private static int Count(double count) => double.IsNaN(count) ? 0
            : count >= 1 ? (int)Math.Min(count, int.MaxValue)
            : throw new PineNotSupportedException($"calc_bars_count = {count.ToString(System.Globalization.CultureInfo.InvariantCulture)} in a request (not measured)");

        // ---- the windows, during the run ----

        /// <summary>The bars of a feed the requested contexts have.</summary>
        /// <param name="bars">The whole feed; a higher or a lower timeframe than the chart's, or another symbol.</param>
        public PineBars Cut(string key, int site, bool lower, double count, PineBars bars, PineTimeframe timeframe, bool heikinAshi)
        {
            // A request that was not known before (a series symbol) makes its feed now.
            if (!_feeds.ContainsKey(key))
                Add(key, site, lower, _plan.Counted ? Count(count) : 0);
            int keep = Keep(_feeds[key], timeframe);
            long end = _chart.WholeChart.TimeClose[_chart.WholeChart.Count - 1];
            int known = PineCalendar.LastAtOrBefore(bars.Time, bars.Count, end - 1) + 1;
            if (keep == 0 || known <= keep)
                return bars;
            if (heikinAshi)
                throw new PineNotSupportedException("calc_bars_count with a request of Heikin Ashi bars (whether they start from the first bar of the window is not measured)");
            return bars.Last(bars.Count - (known - keep));
        }

        /// <summary>Refuses a static call that asks for more bars of a feed than it got: its request was not known before.</summary>
        public void Check(string key, int site, double count)
        {
            if (!_plan.Counted || !_plan.IsStatic(site) || !_feeds.TryGetValue(key, out var f) || f.Sites.Contains(site))
                return;
            int bars = Count(count);
            if (f.Open || bars > 0 && bars <= f.Widest)
                f.Sites.Add(site);
            else
                throw new PineNotSupportedException("calc_bars_count: a request widens the feed " + key + " after its first bar was calculated (its symbol or timeframe was not known before the first bar)");
        }

        /// <summary>How many of its last bars a feed has; 0 = all of them.</summary>
        private int Keep(Feed f, PineTimeframe timeframe)
        {
            int share = 0;
            if (Script > 0)
            {
                if (timeframe.IsTicks || _chart.Timeframe.IsTicks)
                    throw new PineNotSupportedException("calc_bars_count with a request on tick bars (not measured)");
                share = (int)Math.Max(1, Math.Min(int.MaxValue, Math.Floor(Script * _chart.Timeframe.Seconds / timeframe.Seconds)));
            }
            if (f.Lower)
            {
                if (!f.Open)
                    return Math.Min(f.Widest, MostIntrabars);
                if (share > 0 && f.Widest > share)
                    throw new PineNotSupportedException("request.security_lower_tf() with a larger calc_bars_count than the script's window beside one without it (not measured)");
                return share;
            }
            return f.Open && share == 0 ? 0 : Math.Max(share, f.Widest);
        }
    }
}
