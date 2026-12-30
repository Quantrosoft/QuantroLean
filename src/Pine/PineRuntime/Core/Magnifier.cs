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

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// TradingView's bar magnifier (strategy(use_bar_magnifier=true)): the broker emulator walks the bars of a lower
    /// timeframe inside each chart bar instead of the chart bar's assumed path.
    /// <para>The lower timeframe follows the chart's (TradingView Help Center, "What is bar magnifier backtesting
    /// mode": 15 minutes and up to 29 use 2 minutes, 60 uses 10, 1D uses 60, ...). Its bars are built from the run's
    /// feed of the chart's symbol like a requested timeframe (from the session start), and each belongs to the chart
    /// bar its last instant falls into: TradingView's list of the pineforge probe barstate-isconfirmed-magnifier-on-01a
    /// (BINANCE:ETHUSDT.P 15m) differs from its twin without the magnifier only in the trades' excursions, and those
    /// are the extremes of the 2-minute bars assigned that way for 867 of its 876 trades (the other 9 one cent wider,
    /// the feed's own data), against 717 when a bar is assigned by its first minute: the window of 02:15 UTC starts
    /// with the bar of 02:14. The same assignment as PyneCore core/bar_magnifier.py gives a lower-timeframe bar of a
    /// daily chart.</para>
    /// <para>The help center names a cap of 200,000 lower-timeframe bars, before which the first trades are not
    /// magnified; that probe proves the magnifier on 84 trades from the chart bar of 2025-04-01 02:15 UTC to the end
    /// of its list (2026-05-04 00:00 UTC), 286,500 two-minute bars. A run with more lower-timeframe bars is refused:
    /// where TradingView stops magnifying is not measured.</para>
    /// <para>[COARSE] A coarse magnifier (<see cref="Build"/>, for PineMatrix <c>--magnify</c> and, noted, under
    /// <see cref="PineAssumptions"/>) is for sorting, not for TradingView's list: without bars of the table's timeframe
    /// it walks the finest ones below the chart's (1 minute on a 5-minute chart), and a chart bar without any (only
    /// its last minute traded, and that minute's 2-minute bar ends in the next one) keeps its assumed path. Until
    /// 24.12.2026 one such bar in eight years took the magnifier from the whole run: 2,288 of 2,336 runs of one
    /// collection on five of seven 15-minute charts.</para>
    /// <para>With <c>finest</c> (PineMatrix <c>--magnify-finest</c>) the coarse magnifier walks the finest bars of the
    /// feed on every chart, not those of the table: for orders closer than one of the table's bars is wide.</para>
    /// </summary>
    public sealed class PineBarMagnifier
    {
        /// <summary>The lower-timeframe bars TradingView is measured to magnify back from a chart's end (see above).</summary>
        public const int MeasuredBars = 286_500;

        /// <summary>The lower-timeframe bars a run may magnify before it is refused: <see cref="MeasuredBars"/>; a
        /// comparison with a TradingView list may raise it to learn from the list whether TradingView magnified more
        /// (the run test's <c>--bar-magnifier-bars</c>).</summary>
        public static int MaxBars { get; set; } = MeasuredBars;

        /// <summary>The help center's table: from this chart timeframe (seconds) up to the next row, this lower one.</summary>
        private static readonly (double ChartSeconds, string Intrabar)[] Table =
        {
            (1, "1S"), (30, "5S"), (60, "10S"), (300, "30S"), (600, "1"), (900, "2"), (1800, "5"), (3600, "10"),
            (14400, "30"), (86400, "60"), (259200, "240"), (604800, "1D"),
        };

        /// <summary>The lower-timeframe bars.</summary>
        public PineBars Bars { get; }
        /// <summary>Their timeframe.</summary>
        public PineTimeframe Timeframe { get; }
        private readonly int[] _first, _count;
        private readonly bool _coarse;
        private int _skipped;

        private PineBarMagnifier(PineBars bars, PineTimeframe timeframe, int[] first, int[] count, bool coarse)
        {
            _coarse = coarse;
            Bars = bars;
            Timeframe = timeframe;
            _first = first;
            _count = count;
        }

        /// <summary>The lower timeframe TradingView magnifies a chart timeframe with.</summary>
        public static PineTimeframe IntrabarTimeframe(PineTimeframe chart)
        {
            if (chart.IsTicks)
                throw new PineNotSupportedException("the bar magnifier on a tick chart (its lower timeframe is in ticks)");
            string intrabar = Table[0].Intrabar;
            foreach (var (seconds, tf) in Table)
                if (chart.Seconds >= seconds)
                    intrabar = tf;
            return PineTimeframe.Parse(intrabar);
        }

        /// <summary>The magnifier of the chart's bars (the script's own context; a requested context runs its strategy
        /// without one), built from the run's feed of the chart's symbol; refused when no feed builds the lower
        /// timeframe. <paramref name="coarse"/> and <paramref name="finest"/> (with coarse only): see the class,
        /// [COARSE]; refused when no feed is finer than the chart.</summary>
        public static PineBarMagnifier Build(PineContext C, bool coarse = false, bool finest = false)
        {
            var chart = C;
            var tf = IntrabarTimeframe(chart.Timeframe);
            PineFeeds.Feed? best = null;
            if (!(coarse && finest) && C.Feeds is { } feeds)
                foreach (var f in feeds.All)
                    if (f.Symbol.TickerId == chart.Symbol.TickerId
                        && (PineFeeds.Same(f.Timeframe, tf) || PineFeeds.Builds(f.Timeframe, tf))
                        && (best is null || f.Timeframe.Seconds > best.Timeframe.Seconds))
                        best = f;
            if (best is null && coarse && C.Feeds is { } any)
            {
                foreach (var f in any.All)
                    if (f.Symbol.TickerId == chart.Symbol.TickerId && !f.Timeframe.IsTicks && f.Timeframe.Seconds < chart.Timeframe.Seconds
                        && (best is null || f.Timeframe.Seconds < best.Timeframe.Seconds))
                        best = f;
                if (best is not null)
                    tf = best.Timeframe;
            }
            if (best is null)
                throw new PineNotSupportedException($"strategy(use_bar_magnifier=true) on {chart.Timeframe.Period(C.Version)}: no bars of {chart.Symbol.TickerId} in this run build its lower timeframe {tf.Period(C.Version)}");
            lock (C.Chart.FeedsRead)
                C.Chart.FeedsRead.Add(best);
            var source = new PineContext(PineContext.FindZone(best.Symbol.Timezone)) { Bars = best.Bars, Timeframe = best.Timeframe, Symbol = best.Symbol };
            var sub = PineFeeds.Same(best.Timeframe, tf) ? best.Bars : PineCalendar.Aggregate(source, tf);
            var bars = chart.Bars;
            var first = new int[bars.Count];
            var count = new int[bars.Count];
            Array.Fill(first, -1);
            int assigned = 0;
            for (int j = 0; j < sub.Count; j++)
            {
                long last = sub.TimeClose[j] - 1;
                int i = PineCalendar.LastAtOrBefore(bars.Time, bars.Count, last);
                if (i < 0 || last >= bars.TimeClose[i])
                    continue;
                if (first[i] < 0)
                    first[i] = j;
                else if (first[i] + count[i] != j)
                    throw new PineRuntimeException($"bar magnifier: the lower-timeframe bars of the chart bar {i} are not consecutive");
                count[i]++;
                assigned++;
            }
            if (assigned > MaxBars)
                throw new PineNotSupportedException($"the bar magnifier over {assigned} lower-timeframe bars (TradingView is measured to magnify {MeasuredBars}; where it stops is not measured)");
            return new PineBarMagnifier(sub, tf, first, count, coarse);
        }

        /// <summary>The script calculates only the chart's bars after the first <paramref name="bars"/> (calc_bars_count).</summary>
        internal void Skip(int bars) => _skipped = bars;

        /// <summary>The lower-timeframe bars of a bar of the script: the index of the first and their number; when it has none
        /// refused, or 0 of a coarse magnifier.</summary>
        public (int First, int Count) Of(int bar, PineContext C)
        {
            int chartBar = bar + _skipped;
            if (_coarse && chartBar < _first.Length && _first[chartBar] < 0)
                return (0, 0);
            if (chartBar >= _first.Length || _first[chartBar] < 0)
                throw new PineNotSupportedException($"the bar magnifier on the chart bar at {C.Local(C.Bars.Time[bar]):yyyy-MM-dd HH:mm} (no lower-timeframe bars of it in this run)");
            return (_first[chartBar], _count[chartBar]);
        }
    }
}
