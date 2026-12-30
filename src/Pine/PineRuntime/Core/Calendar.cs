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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>A stretch of time in UNIX milliseconds: the open and the close of a bar or of a session.</summary>
    internal readonly record struct PineSpan(long Open, long Close)
    {
        public bool Holds(long time) => time >= Open && time < Close;
    }

    /// <summary>Clock times of a time zone in UNIX milliseconds.</summary>
    internal static class PineClock
    {
        /// <summary>The time a clock shows <paramref name="local"/>. A clock time that comes twice in the night the clock is set
        /// back is the first of the two; one that the change to daylight saving time skips is read with the offset before the
        /// change, or with the one after it (<paramref name="gapAfter"/>).</summary>
        public static long ToUtcMs(TimeZoneInfo zone, DateTime local, bool gapAfter = false) => Read(local, Offset(zone, local, gapAfter));

        /// <summary>The time a clock with the given offset from UTC shows <paramref name="local"/>.</summary>
        public static long Read(DateTime local, TimeSpan offset) => (local.Ticks - DateTime.UnixEpoch.Ticks - offset.Ticks) / TimeSpan.TicksPerMillisecond;

        public static TimeSpan Offset(TimeZoneInfo zone, DateTime local, bool gapAfter)
        {
            local = DateTime.SpecifyKind(local, DateTimeKind.Unspecified);
            if (zone.IsInvalidTime(local))
                return zone.GetUtcOffset(local.AddHours(gapAfter ? 3 : -3));
            return zone.IsAmbiguousTime(local) ? zone.GetAmbiguousTimeOffsets(local).Max() : zone.GetUtcOffset(local);
        }

        public static DateTime ToLocal(TimeZoneInfo zone, long time) => TimeZoneInfo.ConvertTimeFromUtc(DateTime.UnixEpoch.AddMilliseconds(time), zone);
    }

    /// <summary>
    /// [TRADING-CALENDAR] The bars of every timeframe on the symbol's trading days: which bars of the run belong to one bar of
    /// a higher timeframe, and where a bar opens and closes. A trading day opens and closes with the symbol's session; the
    /// market opens on every day (crypto, "24x7") or from Monday to Friday, on holidays too: the schedule knows none.
    /// Measured on TradingView by PyneSys (PyneCore tests/t01_lib/t03_time and t01_timeframe: CAPITALCOM:EURUSD, BTCUSD, GOLD,
    /// AAPL and US500, NASDAQ:AAPL, AMEX:SPY) and by the author of pine-compat-runtime (docs/evidence/strategy-library-20261010:
    /// BINANCE:BTCUSDT, NASDAQ:AAPL).
    /// </summary>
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

        /// <summary>Whether the market opens on every day of the week: a cryptocurrency, and hours that name no days and no
        /// pause ("24x7", "0000-0000") unless they are a currency pair's or a CFD's.</summary>
        internal static bool EveryDay(PineSymbol symbol) => symbol.Type is "crypto" or "spot" or "swap" || symbol.SessionHours == "24x7"
            || symbol.SessionHours == "0000-0000" && symbol.Type is not ("forex" or "cfd");

        /// <summary>Whether the symbol is an exchange's own: a week or a month whose first days are holidays opens there on the
        /// first day with a bar (AMEX:SPY 5m, NASDAQ:AAPL 60m, 2015-2026, every bar), on a currency pair or a CFD on its first
        /// scheduled day. The feed decides, not the type: CAPITALCOM's shares, indices and metals know no holidays
        /// either. Of another broker's the bars file can say it (<see cref="PineSymbol.Holidays"/>).</summary>
        internal static bool HasHolidays(PineSymbol symbol) =>
            symbol.Holidays ?? (!EveryDay(symbol) && symbol.Type is not ("forex" or "cfd") && symbol.Prefix != "CAPITALCOM");

        internal static bool Opens(PineSymbol symbol, DateTime date) => EveryDay(symbol) || date.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday);

        /// <summary>The first day from <paramref name="date"/> on that the market opens on.</summary>
        private static DateTime NextOpenDay(PineSymbol symbol, DateTime date)
        {
            while (!Opens(symbol, date))
                date = date.AddDays(1);
            return date;
        }

        /// <summary>
        /// The period of timeframe <paramref name="tf"/> the bar opening at <paramref name="timeMs"/> belongs to.
        /// Days are trading days (<see cref="TradingDate"/>; the session of an equity lies within one calendar day);
        /// intraday periods are counted from the session start of the day, as an equity's 60-minute bars start at 09:30 and a
        /// currency pair's 4-hour bars at 17:00, by the time that passed since: on the day the clocks change, the 4-hour bars of
        /// a session from 17:00 open at 06:00, 10:00 and 14:00 (CAPITALCOM:BTCUSD, 08.03.2026).
        /// </summary>
        public static long PeriodKey(PineContext c, long timeMs, PineTimeframe tf)
        {
            var date = TradingDate(c, c.Local(timeMs));
            if (tf.IsDwm)
                return DateKey(c.Symbol, date, tf);
            if (tf.IsTicks)
                throw new PineNotSupportedException("tick timeframes");
            return DayNumber(date) * 1_000_000 + (long)Math.Floor((timeMs - DayOpen(c, date)) / 1000.0 / tf.Seconds);
        }

        private static long DayNumber(DateTime date) => (date.Ticks - DateTime.UnixEpoch.Ticks) / TimeSpan.TicksPerDay;

        /// <summary>
        /// The period of a timeframe of days, weeks or months a trading day belongs to. Weeks start on Monday; months are
        /// calendar months. Several days, weeks or months count from the start of each year: days as the number of the day the
        /// market opens on (<see cref="DayOfYear"/>), weeks from the year's first Monday (a week belongs to the year of its
        /// Monday), months from January (3M = quarters). Measured on TradingView: CAPITALCOM:EURUSD, 32036 bars of
        /// timeframe.change() on 2D, 3D, 7D, 3W, 5W, 7W and 3M (PyneCore tests/t01_lib/t01_timeframe).
        /// </summary>
        private static long DateKey(PineSymbol symbol, DateTime date, PineTimeframe tf)
        {
            int m = Math.Max(tf.Multiplier, 1);
            if (tf.IsDaily)
                return m == 1 ? DayNumber(date) : date.Year * 1000L + DayOfYear(symbol, date, tf) / m;
            if (tf.IsMonthly)
                return date.Year * 1000L + (date.Month - 1) / m;
            var monday = Monday(date);
            return monday.Year * 1000L + (monday.DayOfYear - 1) / 7 / m;
        }

        private static DateTime Monday(DateTime date) => date.AddDays(-(((int)date.DayOfWeek + 6) % 7));

        private static DateTime FirstMonday(int year) => Monday(new DateTime(year, 1, 7));

        /// <summary>
        /// The number of a trading day in its year, from 0, as multi-day bars count it (measured on TradingView by
        /// PyneSys, PyneCore core/resampler.py): every day where the market never closes (BINANCE:BTCUSDT), every
        /// Monday to Friday on currency pairs and CFDs, whose holidays count too (OANDA and CAPITALCOM). An exchange's
        /// own symbols leave out its holidays, and a run has no holiday calendar: refused.
        /// </summary>
        private static int DayOfYear(PineSymbol symbol, DateTime date, PineTimeframe tf)
        {
            int before = date.DayOfYear - 1;
            if (EveryDay(symbol))
                return before;
            if (HasHolidays(symbol))
                throw new PineNotSupportedException($"the {tf} timeframe of a {symbol.Type} symbol (its bars follow the exchange's holidays)");
            int weekdays = 0, first = (int)new DateTime(date.Year, 1, 1).DayOfWeek;
            for (int i = 0; i < before; i++)
                weekdays += (first + i) % 7 is not (0 or 6) ? 1 : 0;
            return weekdays;
        }

        /// <summary>The first calendar day of the period a day belongs to.</summary>
        internal static DateTime FirstDay(PineSymbol symbol, DateTime date, PineTimeframe tf)
        {
            int m = Math.Max(tf.Multiplier, 1);
            if (tf.IsMonthly)
                return new DateTime(date.Year, (date.Month - 1) / m * m + 1, 1);
            if (tf.IsWeekly)
            {
                var monday = Monday(date);
                return monday.AddDays(-7 * ((monday.DayOfYear - 1) / 7 % m));
            }
            if (m > 1)
                for (long key = DateKey(symbol, date, tf); date.DayOfYear > 1 && DateKey(symbol, date.AddDays(-1), tf) == key;)
                    date = date.AddDays(-1);
            return date;
        }

        /// <summary>The first calendar day of the period after the one that starts on <paramref name="first"/>: a year's last
        /// period of several days, weeks or months ends with the year.</summary>
        internal static DateTime NextFirstDay(PineSymbol symbol, DateTime first, PineTimeframe tf)
        {
            int m = Math.Max(tf.Multiplier, 1);
            if (tf.IsMonthly || tf.IsWeekly)
            {
                var next = tf.IsMonthly ? first.AddMonths(m) : first.AddDays(7 * m);
                var year = tf.IsMonthly ? new DateTime(first.Year + 1, 1, 1) : FirstMonday(first.Year + 1);
                return next < year ? next : year;
            }
            var day = first.AddDays(1);
            if (m > 1)
                for (long key = DateKey(symbol, first, tf); DateKey(symbol, day, tf) == key;)
                    day = day.AddDays(1);
            return day;
        }

        /// <summary>The time the session of a trading day opens.</summary>
        internal static long DayOpen(PineContext c, DateTime tradingDate)
        {
            if (c.OpenDay.Date != tradingDate)
            {
                var (start, end) = c.SessionMinutes;
                c.OpenDay = (tradingDate, ToUtcMs(c, tradingDate.AddMinutes(end > 1440 ? start - 1440 : start)));
            }
            return c.OpenDay.Time;
        }

        /// <summary>The time the session of a trading day closes, on a shortened day the one the bars file names: the end of
        /// its last minute.</summary>
        internal static long DayClose(PineContext c, DateTime tradingDate)
        {
            if (c.CloseDay.Date != tradingDate)
            {
                int end = c.SessionMinutes.End;
                if (end > 1440)
                    end -= 1440;
                if (c.Symbol.EarlyCloses.TryGetValue(tradingDate, out int early))
                    end = early;
                c.CloseDay = (tradingDate, ToUtcMs(c, tradingDate.AddMinutes(end - 1)) + 60_000);
            }
            return c.CloseDay.Time;
        }

        /// <summary>The close of the last trading day before <paramref name="next"/>, the first day of the next period.</summary>
        private static long LastClose(PineContext c, DateTime day, DateTime next)
        {
            var last = next.AddDays(-1);
            while (last > day && !Opens(c.Symbol, last))
                last = last.AddDays(-1);
            return DayClose(c, last);
        }

        /// <summary>
        /// Fills the close time of bars that do not carry one. Intraday: the bar's length after its open, at most the
        /// session's end. A daily, weekly or monthly bar closes with the session of its last trading day: a currency pair's
        /// week on Friday at 17:00 (CAPITALCOM:EURUSD W, D and 2D), a week of a market that never closes on Sunday
        /// (BINANCE:BTCUSDT M: time_close("W")). A bar of several days of an exchange's symbol, whose holidays the run does
        /// not know, closes with its first day's session.
        /// </summary>
        public static void FillTimeClose(PineContext c)
        {
            var b = c.Bars;
            var tf = c.Timeframe;
            for (int i = 0; i < b.Count; i++)
            {
                if (b.TimeClose[i] != 0)
                    continue;
                long time = b.Time[i];
                var date = TradingDate(c, c.Local(time));
                if (tf.IsIntraday)
                {
                    long close = time + (long)(tf.Seconds * 1000), end = DayClose(c, date);
                    b.TimeClose[i] = time < end && close > end ? end : close;
                }
                else if (tf.IsDaily && (tf.Multiplier <= 1 || HasHolidays(c.Symbol)))
                    b.TimeClose[i] = DayClose(c, date);
                else
                    b.TimeClose[i] = LastClose(c, date, NextFirstDay(c.Symbol, FirstDay(c.Symbol, date, tf), tf));
            }
        }

        public static long ToUtcMs(PineContext c, DateTime local) => PineClock.ToUtcMs(c.Zone, local);

        /// <summary>The first bar of the run in the period bar <paramref name="bar"/> belongs to.</summary>
        internal static int FirstBar(PineContext c, PineTimeframe tf, int bar)
        {
            long key = PeriodKey(c, c.Bars.Time[bar], tf);
            int from = 0, to = bar;
            while (from < to)
            {
                int mid = (from + to) / 2;
                if (PeriodKey(c, c.Bars.Time[mid], tf) < key)
                    from = mid + 1;
                else
                    to = mid;
            }
            return from;
        }

        /// <summary>
        /// The bar of timeframe <paramref name="tf"/> that holds the chart time <paramref name="time"/>, or of a timeframe of
        /// days, weeks or months the one <paramref name="back"/> bars before it (negative: after it).
        /// <paramref name="bar"/> is the chart bar opening at that time, -1 for one that has not come; <paramref name="closing"/>
        /// tells that the close is asked for.
        /// - It opens with the session of its first trading day, whether or not the run has a bar there: the time() of a day, a
        ///   week or a month is the same on all of its bars. An exchange's symbol opens it on the first day with a bar
        ///   (<see cref="HasHolidays"/>), the run's first period on its first scheduled day, as TradingView's longer history has it.
        /// - A day closes with its session. A longer period closes on an intraday chart when the next one opens (EURUSD 60:
        ///   the week on Sunday at 17:00), on a chart of days, weeks or months with the session of its last day (EURUSD D:
        ///   Friday at 17:00).
        /// - An intraday bar counts from the day's open and ends with the day's session, also when it is shorter than the
        ///   chart's (BINANCE:BTCUSDT 5: time_close("30S") is 30 seconds after the open). On a chart of days, weeks or months an
        ///   intraday timeframe answers for the first trading day of the chart bar (EURUSD D, W and M; BINANCE:BTCUSDT M).
        /// </summary>
        internal static PineSpan Bar(PineContext c, PineTimeframe tf, long time, int bar, int back, bool closing = false)
        {
            bool intraday = c.Timeframe.IsIntraday;
            var date = TradingDate(c, c.Local(time));
            if (tf.IsTicks)
                throw new PineNotSupportedException("tick timeframes");
            if (tf.IsIntraday && intraday)
            {
                long open = DayOpen(c, date), close = DayClose(c, date), step = (long)(tf.Seconds * 1000);
                if (time < open || time >= close || bar >= 0 && FirstBarOfDay(c, date, bar) < open)
                {
                    // The bars do not keep to the symbol's session hours: the period opens with its first bar.
                    long first = bar >= 0 ? c.Bars.Time[FirstBar(c, tf, bar)] : time;
                    return new PineSpan(first, first + step);
                }
                long at = open + (time - open) / step * step;
                return new PineSpan(at, Math.Min(at + step, close));
            }
            if (tf.IsIntraday)
                tf = OneDay;
            bool one = tf.IsDaily && tf.Multiplier <= 1;
            var start = FirstDay(c.Symbol, date, tf);
            if (back != 0)
                start = Step(c, date, start, tf, back);
            var day = one ? start : NextOpenDay(c.Symbol, start);
            long opens = DayOpen(c, day);
            if (back == 0 && bar >= 0)
            {
                int first = FirstBar(c, tf, bar);
                if (first > 0 && !one && HasHolidays(c.Symbol))
                    opens = DayOpen(c, TradingDate(c, c.Local(c.Bars.Time[first])));
                opens = Math.Min(opens, c.Bars.Time[first]);
            }
            if (back != 0 && HasHolidays(c.Symbol))
                CheckHolidays(c, one ? date : day, day);
            if (one)
                return new PineSpan(opens, DayClose(c, day));
            var next = NextFirstDay(c.Symbol, start, tf);
            if (!intraday)
                return new PineSpan(opens, LastClose(c, day, next));
            next = NextOpenDay(c.Symbol, next);
            if (closing && HasHolidays(c.Symbol) && HasBar(c, next) == false)
                c.Chart.Unverified.Add("time_close() of a week or a month before one that begins with a holiday of the exchange (taken as its first weekday)");
            return new PineSpan(opens, DayOpen(c, next));
        }

        private static readonly PineTimeframe OneDay = new PineTimeframe { Unit = "D" };

        // The open of the first bar the run has on the trading day of a bar.
        private static long FirstBarOfDay(PineContext c, DateTime date, int bar)
        {
            if (c.FirstOfDay.Date != date)
                c.FirstOfDay = (date, c.Bars.Time[FirstBar(c, OneDay, bar)]);
            return c.FirstOfDay.Time;
        }

        /// <summary>Whether the run has a bar on a trading day; null for a day its bars do not reach.</summary>
        private static bool? HasBar(PineContext c, DateTime day)
        {
            var b = c.Bars;
            long open = DayOpen(c, day), close = DayClose(c, day);
            if (b.Count == 0 || close <= b.Time[0] || open > b.Time[b.Count - 1])
                return null;
            int k = LastAtOrBefore(b.Time, b.Count, close - 1);
            return b.Time[k] >= open || b.TimeClose[k] > open;
        }

        /// <summary>A count of trading days of an exchange's symbol meets its holidays, which the schedule does not know: a day
        /// without a bar between the two is refused, days the run's bars do not reach are noted.</summary>
        internal static void CheckHolidays(PineContext c, DateTime from, DateTime to)
        {
            if (from > to)
                (from, to) = (to, from);
            for (var day = from; day <= to; day = day.AddDays(1))
            {
                if (!Opens(c.Symbol, day))
                    continue;
                bool? bar = HasBar(c, day);
                if (bar is null)
                    c.Chart.Unverified.Add("time() or time_close() of a day beyond the run's bars (the exchange's holidays are not known)");
                if (bar == false && !PineAssumptions.Take("an exchange's days without a bar are trading days"))
                    throw new PineNotSupportedException(FormattableString.Invariant($"time() counting trading days of a {c.Symbol.Type} symbol over {day:yyyy-MM-dd}, where the run has no bar (TradingView's answer over a holiday is not measured)"));
            }
        }

        /// <summary>
        /// The first day of the period <paramref name="back"/> periods before the one that starts on <paramref name="start"/>
        /// and holds <paramref name="date"/>. Within a year that is a count of periods. TradingView moves the chart bar's time
        /// by whole bar lengths and takes the bar it lands in, which at the turn of the year is not always the next one
        /// (CAPITALCOM:US500, EURUSD, BTCUSD, AAPL and GOLD on daily charts, 1999-2026).
        /// </summary>
        private static DateTime Step(PineContext c, DateTime date, DateTime start, PineTimeframe tf, int back)
        {
            int m = Math.Max(tf.Multiplier, 1);
            if (tf.IsMonthly)
                return FirstDay(c.Symbol, new DateTime(date.Year, date.Month, 1).AddMonths(-back * m), tf);
            if (tf.IsWeekly)
                return StepWeeks(c.Symbol, date, date.Year, tf, back);
            if (back < 0)
            {
                for (int i = back * m; i < 0; i++)
                    date = DayAfter(c.Symbol, date);
                return FirstDay(c.Symbol, NextOpenDay(c.Symbol, date), tf);
            }
            if (m == 1)
                return DaysBefore(c.Symbol, date, back);
            int period = DayOfYear(c.Symbol, NextOpenDay(c.Symbol, start), tf) / m;
            if (back > period)
                throw new PineNotSupportedException($"timeframe_bars_back={back} of the {tf} timeframe across the turn of the year");
            for (int i = back * m; i > 0; i--)
                do
                    start = start.AddDays(-1);
                while (!Opens(c.Symbol, start));
            return FirstDay(c.Symbol, start, tf);
        }

        /// <summary>The Monday of the bar of weeks <paramref name="back"/> bars before the one that holds a day. A step that
        /// falls before the year's first Monday by w weeks lands on the last of the pieces of w weeks that the previous year is
        /// cut into from its first Monday on; forward, on the bar of the week that many weeks on.</summary>
        internal static DateTime StepWeeks(PineSymbol symbol, DateTime date, int year, PineTimeframe tf, int back)
        {
            int m = Math.Max(tf.Multiplier, 1);
            var day = Monday(date);
            if (back < 0)
                return FirstDay(symbol, day.AddDays(-7 * m * back), tf);
            for (; back > 0; back--)
            {
                day = day.AddDays(-7 * m);
                var first = FirstMonday(year);
                if (day >= first)
                    continue;
                int weeks = (first - day).Days / 7, before = (first - FirstMonday(--year)).Days / 7;
                day = first.AddDays(-7 * ((before - 1) % weeks + 1));
            }
            return FirstDay(symbol, day, tf);
        }

        /// <summary>The trading day after a day; from the year's last one it is 31 December, open or not.</summary>
        private static DateTime DayAfter(PineSymbol symbol, DateTime date)
        {
            var next = NextOpenDay(symbol, date.AddDays(1));
            return next.Year > date.Year && date is not { Month: 12, Day: 31 } ? new DateTime(date.Year, 12, 31) : next;
        }

        /// <summary>The trading day a number of trading days before a day. The day before the year's first trading day lies as
        /// many days before the end of the previous year as that one after 1 January, or on the next trading day after that.</summary>
        private static DateTime DaysBefore(PineSymbol symbol, DateTime date, int back)
        {
            bool turned = false;
            for (; back > 0; back--)
            {
                var day = date.AddDays(-1);
                while (!Opens(symbol, day))
                    day = day.AddDays(-1);
                if (day.Year == date.Year || turned)
                {
                    (date, turned) = (day, false);
                    continue;
                }
                day = NextOpenDay(symbol, new DateTime(date.Year - 1, 12, 31).AddDays(1 - date.DayOfYear));
                turned = day.Year == date.Year;
                date = day;
            }
            return date;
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
