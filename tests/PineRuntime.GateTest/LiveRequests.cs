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
using System.Linq;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [LIVE-REQUESTS] A chart of hours that asks for the day. The bars go on without a gap, so every number of the unfinished day
    /// can be counted from the hours before: with lookahead_on history shows the finished day from its first hour on, the
    /// switch shows the day as far as it has come. What the finished days left behind (averages, var counters) has to be
    /// untouched by the executions on the unfinished one.
    /// </summary>
    internal static class LiveRequests
    {
        private const string Source = """
            //@version=5
            strategy("live")
            days() =>
                var int n = 0
                n += 1
                n
            hour() => request.security(syminfo.tickerid, "240", close)
            on = barmerge.lookahead_on
            plot(request.security(syminfo.tickerid, "D", close, lookahead=on), "close")
            plot(request.security(syminfo.tickerid, "D", high, lookahead=on), "high")
            plot(request.security(syminfo.tickerid, "D", low, lookahead=on), "low")
            plot(request.security(syminfo.tickerid, "D", open, lookahead=on), "open")
            plot(request.security(syminfo.tickerid, "D", volume, lookahead=on), "volume")
            plot(request.security(syminfo.tickerid, "D", close[1], lookahead=on), "before")
            plot(request.security(syminfo.tickerid, "D", ta.sma(close, 2), lookahead=on), "sma")
            plot(request.security(syminfo.tickerid, "D", ta.ema(close, 3), lookahead=on), "ema")
            plot(request.security(syminfo.tickerid, "D", days(), lookahead=on), "days")
            plot(request.security(syminfo.tickerid, "D", close, lookahead=on, gaps=barmerge.gaps_on), "gaps")
            plot(request.security(syminfo.tickerid, "D", ta.sma(close, 2)), "closed")
            plot(request.security(syminfo.tickerid, "60", close, lookahead=on), "same")
            plot(request.security(syminfo.tickerid, "D", hour(), lookahead=on), "nested")
            """;

        public static void Run(Action<string, bool> check)
        {
            const int days = 6;
            var hours = PineBars.Create(days * 24);
            long t0 = (long)(new DateTime(2026, 11, 23) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0; i < days * 24; i++)
            {
                double open = Price(i), close = Price(i + 1);
                hours.Add(t0 + i * 3600000L, 0, open, Math.Max(open, close) + 1, Math.Min(open, close) - 1, close, 10 + i % 7);
            }
            var compiled = PineScriptCompiler.Compile(Source, "live.pine");
            check("requests read live: the script compiles", compiled.Success);
            if (!compiled.Success)
                return;
            var history = Plots(compiled, hours, live: false);
            var live = Plots(compiled, hours, live: true);

            // By hand: the day so far of hour i, and the finished days before it.
            double DayClose(int d) => hours.Close[d * 24 + 23];
            IEnumerable<int> Day(int i) => Enumerable.Range(i / 24 * 24, i % 24 + 1);
            check("lookahead_on on history: the finished day's close from its first hour on", Same(history["close"], i => DayClose(i / 24)));
            check("read live: the day's close is the hour's own", Same(live["close"], i => hours.Close[i]));
            check("read live: the day's high so far", Same(live["high"], i => Day(i).Max(k => hours.High[k])));
            check("read live: the day's low so far", Same(live["low"], i => Day(i).Min(k => hours.Low[k])));
            check("read live: the day's open", Same(live["open"], i => hours.Open[i / 24 * 24]));
            check("read live: the day's volume so far", Same(live["volume"], i => Day(i).Sum(k => hours.Volume[k])));
            check("read live: close[1] is the day before, as on history", Same(live["before"], i => i < 24 ? double.NaN : DayClose(i / 24 - 1)) && live["before"].SequenceEqual(history["before"]));
            check("read live: an average takes the day so far and the finished day before", Same(live["sma"], i => i < 24 ? double.NaN : (DayClose(i / 24 - 1) + hours.Close[i]) / 2));
            check("read live: an average that remembers goes on from the finished days alone", Same(live["ema"].Skip(72).ToList(), i => EmaLike(history["ema"], hours, i + 72)));
            check("read live: a var counter counts days, not hours", Same(live["days"], i => i / 24 + 1) && live["days"].SequenceEqual(history["days"]));
            check("read live: gaps_on answers on the day's first hour only", Same(live["gaps"], i => i % 24 == 0 ? hours.Close[i] : double.NaN));
            check("read live: lookahead_off is not touched", live["closed"].SequenceEqual(history["closed"]));
            check("read live: a request inside the request reads the last four hours that have closed", Same(live["nested"], i => i < 3 ? double.NaN : hours.Close[(i + 1) / 4 * 4 - 1])
                && Same(history["nested"], i => DayClose(i / 24)));
            check("read live: the chart's own timeframe is not touched", live["same"].SequenceEqual(history["same"]));
        }

        /// <summary>The average of length 3 on the unfinished day: half its price, half the finished average of the day before.</summary>
        private static double EmaLike(List<double> finished, PineBars hours, int i) => (hours.Close[i] + finished[i / 24 * 24 - 1]) / 2;

        /// <summary>A path without a repeat within the test: a drift and two swings.</summary>
        private static double Price(int i) => 100 + 0.03 * i + 4 * Math.Sin(i / 5.0) + 3 * Math.Cos(i / 17.0);

        private static bool Same(List<double> values, Func<int, double> expected) =>
            values.Count > 0 && values.Select((v, i) => (v, e: expected(i))).All(x => double.IsNaN(x.e) ? double.IsNaN(x.v) : Math.Abs(x.v - x.e) < 1e-9);

        private static Dictionary<string, List<double>> Plots(CompiledScript compiled, PineBars hours, bool live)
        {
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
            var run = PineRunner.Run(compiled.Factory!, hours, symbol, PineTimeframe.Parse("60"), compiled.Version, declared: c => c.LiveRequests = live);
            return run.Out.Plots.ToDictionary(p => p.Title, p => p.Values);
        }
    }
}
