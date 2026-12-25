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
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [CLOSED-TRAIL] One long (or, mirrored, short) with trail_points 100 and trail_offset 20 at a tick of 0.01, on
    /// hour bars whose minutes are known. A minute that marks 102 and closes at 101.9 leaves the stop at 101.8 for the
    /// next one either way. A minute that marks 104 and falls to 99.5 is the difference: on the assumed path the stop
    /// follows the minute's own best price and fills at 103.8, with the switch the fall is over when the stop stands
    /// at 103.8, and the next minute's open 99.6 fills it.
    /// </summary>
    internal static class ClosedTrail
    {
        public static void Run(Action<string, bool> check)
        {
            foreach (int side in new[] { 1, -1 })
            {
                string who = side > 0 ? "long" : "short";
                // The minutes of the hour after the entry: open, high, low, close, for a long; the rest of the hour rests at the last close.
                var wide = new[] { (100.0, 100.5, 99.9, 100.4), (100.4, 102.0, 100.4, 101.9), (101.9, 101.9, 101.5, 101.6), (101.6, 103.0, 101.6, 102.9), (102.9, 102.9, 99.0, 99.2) };
                check($"trailing stop, {who}: a mark of the minute before, on the assumed path 20 ticks behind it", Near(Exit(wide, side, false, false), 101.8, side));
                check($"trailing stop, {who}: a mark of the minute before, on closed bars at the same price", Near(Exit(wide, side, true, false), 101.8, side));
                // One minute makes the mark and falls through it: the assumed path fills near the top, closed bars know no trail yet.
                var spike = new[] { (100.0, 100.2, 99.9, 100.1), (100.1, 104.0, 99.5, 99.6), (99.6, 100.0, 99.6, 99.9) };
                check($"trailing stop, {who}: the assumed path sells a spike 20 ticks off its extreme", Near(Exit(spike, side, false, false), 103.8, side));
                check($"trailing stop, {who}: on closed bars the spike's fall is behind the stop, which fills at the next minute's open", Near(Exit(spike, side, true, false), 99.6, side));
                check($"trailing stop, {who}: without a magnifier the mark is taken over at the end of the hour", Near(Exit(spike, side, true, true), 99.9, side));
            }
        }

        private static bool Near(double price, double expected, int side) => Math.Abs(price - (side > 0 ? expected : 200 - expected)) < 1e-9;

        /// <summary>The price the position leaves at; minutes and prices are mirrored about 100 for a short.</summary>
        private static double Exit((double O, double H, double L, double C)[] minutes, int side, bool closed, bool hoursOnly)
        {
            var hours = PineBars.Create(16);
            var fine = PineBars.Create(512);
            long t0 = (long)(new DateTime(2026, 11, 24) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int h = 0; h < 6; h++)
            {
                double o = 0, hi = double.NegativeInfinity, lo = double.PositiveInfinity, c = h > 2 ? minutes[^1].C : 100;
                for (int m = 0; m < 60; m++)
                {
                    var b = h == 2 && m < minutes.Length ? minutes[m] : h == 2 ? (minutes[^1].C, minutes[^1].C, minutes[^1].C, minutes[^1].C) : (c, c, c, c);
                    var (po, ph, pl, pc) = side > 0 ? b : (200 - b.Item1, 200 - b.Item3, 200 - b.Item2, 200 - b.Item4);
                    long t = t0 + (h * 60 + m) * 60000L;
                    fine.Add(t, 0, po, ph, pl, pc, 1);
                    if (m == 0)
                        o = po;
                    hi = Math.Max(hi, ph);
                    lo = Math.Min(lo, pl);
                    if (m == 59)
                        hours.Add(t0 + h * 3600000L, 0, o, hi, lo, pc, 60);
                }
            }
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
            var feeds = new PineFeeds();
            feeds.Add(symbol, fine, PineTimeframe.Parse("1"));
            PineBarMagnifier? magnifier = null;
            if (!hoursOnly)
            {
                var chart = new PineContext(PineContext.FindZone(symbol.Timezone)) { Bars = hours, Timeframe = PineTimeframe.Parse("60"), Symbol = symbol, Feeds = feeds };
                PineCalendar.FillTimeClose(chart);
                magnifier = PineBarMagnifier.Build(chart, coarse: true, finest: true);
            }
            var run = PineRunner.Run(() => new Trailer(side), hours, symbol, PineTimeframe.Parse("60"), declared: c =>
            {
                c.Strategy!.Magnifier = magnifier;
                c.Strategy.Settings.TrailOnClosedBars = closed;
            });
            var trades = run.Strategy!.ClosedTrades;
            return trades.Count == 1 ? trades[0].ExitPrice : double.NaN;
        }

        /// <summary>strategy.entry on the second bar, strategy.exit(trail_points=100, trail_offset=20) with it.</summary>
        private sealed class Trailer : PineScript
        {
            private readonly int _side;
            public Trailer(int side) => _side = side;
            public override void Declare() => P.strategy(C, "trail");
            public override void OnBar()
            {
                if (C.Bar != 1)
                    return;
                C.Strategy!.Entry("E", _side > 0 ? "long" : "short", 1, double.NaN, double.NaN, null, null, null);
                C.Strategy.Exit("X", "E", double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN, 100, 20, null, null, null, null);
            }
        }
    }
}
