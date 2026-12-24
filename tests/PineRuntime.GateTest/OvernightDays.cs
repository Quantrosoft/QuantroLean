/* MIT License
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
using System.Linq;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [OVERNIGHT-DAYS] The trading day of a session that runs over midnight, against what the user manual says about it
    /// (Concepts / Time, time_tradingday): the "Monday" session of EURUSD starts on Sunday at 17:00 and ends on Monday,
    /// the value changes only when a new session starts, a weekly bar's is its last trading day, and a monthly bar can
    /// open before the first calendar day of its month. Sessions within one calendar day keep the calendar day.
    /// </summary>
    internal static class OvernightDays
    {
        public static void Run(Action<string, bool> check)
        {
            // Two weeks of hourly EURUSD bars, Sunday 2026-11-22 17:00 to Friday 2026-12-04 17:00 New York (UTC-5).
            var pair = Context("America/New_York", "1700-1700", Hours(new DateTime(2026, 11, 22, 22, 0, 0), new DateTime(2026, 12, 4, 22, 0, 0),
                t => !(t.DayOfWeek == DayOfWeek.Saturday || t.DayOfWeek == DayOfWeek.Friday && t.Hour >= 22 || t.DayOfWeek == DayOfWeek.Sunday && t.Hour < 22)));
            var days = PineCalendar.Aggregate(pair, PineTimeframe.Parse("D"));
            check("EURUSD: ten daily bars in two weeks, none for Sunday", days.Count == 10);
            check("EURUSD: every daily bar opens at 17:00 and closes at 17:00 New York", Enumerable.Range(0, days.Count).All(i =>
                pair.Local(days.Time[i]).TimeOfDay.TotalHours == 17 && days.TimeClose[i] - days.Time[i] == 86400000L));
            check("EURUSD: the Monday session starts on Sunday", pair.Local(days.Time[0]).DayOfWeek == DayOfWeek.Sunday && pair.Local(days.TimeClose[0]).DayOfWeek == DayOfWeek.Monday);
            var four = PineCalendar.Aggregate(pair, PineTimeframe.Parse("240"));
            check("EURUSD: six 4-hour bars a day from 17:00", four.Count == 60 && Enumerable.Range(0, four.Count).All(i =>
                (pair.Local(four.Time[i]).Hour + 7) % 4 == 0 && four.TimeClose[i] - four.Time[i] == 14400000L));
            var weeks = PineCalendar.Aggregate(pair, PineTimeframe.Parse("W"));
            check("EURUSD: two weekly bars, each opening on Sunday", weeks.Count == 2 && Enumerable.Range(0, 2).All(i => pair.Local(weeks.Time[i]).DayOfWeek == DayOfWeek.Sunday));
            var months = PineCalendar.Aggregate(pair, PineTimeframe.Parse("M"));
            check("EURUSD: the December bar opens on November 30", months.Count == 2 && pair.Local(months.Time[1]) == new DateTime(2026, 11, 30, 17, 0, 0));
            check("EURUSD: time_tradingday changes only when a new session starts", Enumerable.Range(0, pair.Bars.Count).All(i =>
            {
                pair.Bar = i;
                var day = DateTime.UnixEpoch.AddMilliseconds(pair.time_tradingday);
                var local = pair.Local(pair.Bars.Time[i]);
                return day == (local.Hour >= 17 ? local.Date.AddDays(1) : local.Date) && pair.session_isfirstbar == (i == 0 || local.Hour == 17);
            }));

            // An index CFD with the hour from 17:00 closed: its last 4-hour bar ends with the session.
            var index = Context("America/New_York", "1800-1700", Hours(new DateTime(2026, 11, 22, 23, 0, 0), new DateTime(2026, 11, 24, 22, 0, 0), t => t.Hour != 22));
            var last = PineCalendar.Aggregate(index, PineTimeframe.Parse("240"));
            check("US500: 4-hour bars from 18:00, the last one of a day three hours long", last.Count == 12 && last.TimeClose[5] - last.Time[5] == 10800000L
                && index.Local(last.Time[6]).Hour == 18);
            check("US500: two daily bars", PineCalendar.Aggregate(index, PineTimeframe.Parse("D")).Count == 2);

            // Sessions within one calendar day are cut as before.
            var stock = Context("America/New_York", "0930-1600", Hours(new DateTime(2026, 11, 23, 14, 30, 0), new DateTime(2026, 11, 25, 21, 0, 0),
                t => t.TimeOfDay.TotalHours is >= 14.5 and < 21));
            var sd = PineCalendar.Aggregate(stock, PineTimeframe.Parse("D"));
            check("SPY: a daily bar a calendar day, 09:30 to 16:00", sd.Count == 3 && stock.Local(sd.Time[0]).TimeOfDay.TotalHours == 9.5 && stock.Local(sd.TimeClose[0]).TimeOfDay.TotalHours == 16);
            var coin = Context("Etc/UTC", "0000-0000", Hours(new DateTime(2026, 11, 21), new DateTime(2026, 11, 24), _ => true));
            var cd = PineCalendar.Aggregate(coin, PineTimeframe.Parse("D"));
            check("BTCUSDT: a daily bar a UTC day", cd.Count == 3 && cd.Time.Take(3).All(t => t % 86400000L == 0));
            coin.Bar = 23;
            check("BTCUSDT: the last hour of a day belongs to that day", DateTime.UnixEpoch.AddMilliseconds(coin.time_tradingday) == new DateTime(2026, 11, 21));
        }

        private static PineBars Hours(DateTime from, DateTime to, Func<DateTime, bool> open)
        {
            var b = PineBars.Create(512);
            for (var t = from; t < to; t = t.AddHours(1))
                if (open(t))
                    b.Add((long)(t - DateTime.UnixEpoch).TotalMilliseconds, 0, 1, 1, 1, 1, 1);
            return b;
        }

        private static PineContext Context(string zone, string hours, PineBars bars)
        {
            var c = new PineContext(PineContext.FindZone(zone))
            {
                Bars = bars, Timeframe = PineTimeframe.Parse("60"), Symbol = new PineSymbol { Ticker = "TEST", Timezone = zone, SessionHours = hours },
            };
            PineCalendar.FillTimeClose(c);
            return c;
        }
    }
}
