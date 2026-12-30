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
using System.Globalization;
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>One range of a session string: minutes after midnight, and the days it runs on (bit d = day d, 1 = Sunday ...
    /// 7 = Saturday), each the day of the range's last minute.</summary>
    internal readonly record struct SessionRule(int Start, int End, int Days)
    {
        public bool On(int day) => (Days & (1 << day)) != 0;
    }

    /// <summary>
    /// The syntax of session strings. Evidence: the user manual, Concepts / Sessions ("HHMM-HHMM:days", days 1 = Sunday ...
    /// 7 = Saturday, "0000-0000" a 24-hour session from midnight, "1700-1700:23456" the Monday session starting Sunday at
    /// 17:00, "24x7"), and PyneSys' measurements on TradingView (PyneCore tests/t01_lib/t02_session: CAPITALCOM:AAPL, BTCUSD
    /// and GOLD 10m, BINANCE:BTCUSDT 30m and 60m, 2025 and 2026):
    /// - Sections joined by "|" (a trailing one ends the list), each "range[,range...][:days]" (a trailing comma ends the
    ///   list). A lone range (no ":", "," or "|") runs every day; otherwise a section without days is the default section,
    ///   which runs on the weekdays (2 to 6) no section names, and a later section naming a day replaces the earlier ones on
    ///   that day. Two default sections, more than one ":" in a section, a range other than "DDDD-DDDD" and a day other than 1
    ///   to 7 halt the script.
    /// - Both endpoints are minute counts (hours and minutes up to 99) taken modulo a day; a start at 24:00 or later is
    ///   accepted only when, moved back a day, it opens a run of at most a day ending at the given end (00:00 read as 24:00).
    /// - A run whose end is at or before its start (also "0000-0000") closes on the next day; its days name the day its last
    ///   minute falls on (a run ending at 00:00 is its opening day's).
    /// </summary>
    internal static class PineSessionText
    {
        private const int AllDays = 0b1111_1110, Weekdays = 0b0111_1100;

        private static readonly ConcurrentDictionary<string, SessionRule[]> s_rules = new(StringComparer.Ordinal);

        public static SessionRule[] Rules(string spec) => s_rules.GetOrAdd(spec, Parse);

        private static SessionRule[] Parse(string spec)
        {
            if (spec == "24x7")
                return new[] { new SessionRule(0, 0, AllDays) };
            if (spec.IndexOfAny(new[] { ':', ',', '|' }) < 0)
                return Ranges(spec, spec).Select(r => new SessionRule(r.Start, r.End, AllDays)).ToArray();
            var sections = new List<string>(spec.Split('|'));
            if (sections[^1].Length == 0)
                sections.RemoveAt(sections.Count - 1);
            var parsed = new List<((int Start, int End)[] Ranges, int Days)>();
            bool hasDefault = false;
            foreach (var section in sections)
            {
                var parts = section.Split(':');
                if (parts.Length > 2)
                    throw Invalid(spec);
                var ranges = Ranges(parts[0], spec);
                int days = 0;
                if (parts.Length == 1 || parts[1].Length == 0)
                {
                    if (hasDefault)
                        throw Invalid(spec);
                    hasDefault = true;
                }
                else
                {
                    foreach (char ch in parts[1])
                    {
                        if (ch < '1' || ch > '7')
                            throw Invalid(spec);
                        days |= 1 << (ch - '0');
                    }
                }
                parsed.Add((ranges, days));
            }
            var own = new int[parsed.Count];
            int claimed = 0;
            for (int i = parsed.Count - 1; i >= 0; i--)
            {
                own[i] = parsed[i].Days & ~claimed;
                claimed |= parsed[i].Days;
            }
            var rules = new List<SessionRule>();
            for (int i = 0; i < parsed.Count; i++)
            {
                if (parsed[i].Days == 0)
                    own[i] = Weekdays & ~claimed;
                if (own[i] != 0)
                    foreach (var (start, end) in parsed[i].Ranges)
                        rules.Add(new SessionRule(start, end, own[i]));
            }
            return rules.ToArray();
        }

        private static (int Start, int End)[] Ranges(string text, string spec)
        {
            if (text.Length == 0)
                return Array.Empty<(int, int)>();
            var entries = new List<string>(text.Split(','));
            if (entries[^1].Length == 0)
                entries.RemoveAt(entries.Count - 1);
            var ranges = new (int, int)[entries.Count];
            for (int i = 0; i < entries.Count; i++)
            {
                var e = entries[i];
                if (e.Length != 9 || e[4] != '-')
                    throw Invalid(spec);
                for (int k = 0; k < 9; k++)
                    if (k != 4 && !char.IsAsciiDigit(e[k]))
                        throw Invalid(spec);
                int start = (e[0] - '0') * 600 + (e[1] - '0') * 60 + (e[2] - '0') * 10 + (e[3] - '0');
                int end = (e[5] - '0') * 600 + (e[6] - '0') * 60 + (e[7] - '0') * 10 + (e[8] - '0');
                if (start >= 1440)
                {
                    int endOfRun = end == 0 ? 1440 : end;
                    if (!(start - 1440 < endOfRun && endOfRun <= start && start < 2880))
                        throw Invalid(spec);
                }
                ranges[i] = (start % 1440, end % 1440);
            }
            return ranges;
        }

        // TradingView halts the script on a malformed session (measured by PyneSys); its message is not recorded.
        private static PineRuntimeException Invalid(string spec) => new($"Invalid session specification: \"{spec}\".");
    }

    /// <summary>
    /// [SESSION-BARS] The bars a session string makes of a timeframe, behind time() and time_close(). A session does not pick
    /// bars of the timeframe, it replaces them: an intraday bar counts from the open of the session and ends with it, a day
    /// goes from the session's first open to its last close, a week or a month from its first session's open to the next one's.
    /// Measured on TradingView by PyneSys (PyneCore tests/t01_lib/t02_session: BINANCE:BTCUSDT 30, 60, 240 and D,
    /// CAPITALCOM:BTCUSD, AAPL, GOLD and EURUSD) and by the author of pine-compat-runtime
    /// (docs/evidence/strategy-library-20261010, "virtual-*-oracle-20": NASDAQ:AAPL 60 and D, BINANCE:BTCUSDT D and M).
    /// The symbol's own schedule is a session as well: one run per trading day.
    /// </summary>
    internal sealed class PineSessions
    {
        private readonly PineContext _c;
        private readonly SessionRule[]? _rules; // null: the symbol's own schedule
        private readonly TimeZoneInfo _zone;
        private readonly bool _daily;

        // The runs of the days asked for last, and the answer of the last search with the time it holds until.
        private readonly (DateTime Day, PineSpan[] Runs)[] _days = new (DateTime, PineSpan[])[4];
        private long _from = 0, _until = 0;
        private Place _place;
        private bool _inside;

        /// <summary>A run: the day of its last minute and its place among the day's runs.</summary>
        internal readonly record struct Place(DateTime Day, int Index);

        private PineSessions(PineContext c, SessionRule[]? rules, TimeZoneInfo zone, bool daily) => (_c, _rules, _zone, _daily) = (c, rules, zone, daily);

        /// <summary>The runs of a session string in a time zone, or with an empty string the symbol's own. The two readings of
        /// a clock time in the night the clock changes differ: <paramref name="daily"/> is the one of days, weeks and months.</summary>
        public static PineSessions Of(PineContext c, string spec, TimeZoneInfo zone, bool daily)
        {
            var key = (spec, zone.Id, daily);
            if (!c.Sessions.TryGetValue(key, out var sessions))
                c.Sessions[key] = sessions = new PineSessions(c, spec.Length == 0 ? null : PineSessionText.Rules(spec), zone, daily);
            return sessions;
        }

        private bool Own => _rules is null;

        public PineSpan this[Place place] => On(place.Day)[place.Index];

        private DateTime DateOf(long time) =>
            Own ? PineCalendar.TradingDate(_c, _c.Local(time)) : PineClock.ToLocal(_zone, time).Date;

        /// <summary>The runs whose last minute falls on a day, by their opens.</summary>
        private PineSpan[] On(DateTime day)
        {
            ref var kept = ref _days[(int)(day.Ticks / TimeSpan.TicksPerDay) & 3];
            if (kept.Runs is null || kept.Day != day)
                kept = (day, Own
                    ? PineCalendar.Opens(_c.Symbol, day) ? new[] { new PineSpan(PineCalendar.DayOpen(_c, day), PineCalendar.DayClose(_c, day)) } : Array.Empty<PineSpan>()
                    : _rules!.Where(r => r.On((int)day.DayOfWeek + 1)).Select(r => Run(r, day)).Where(r => r.Close > r.Open).OrderBy(r => r.Open).ToArray());
            return kept.Runs;
        }

        /// <summary>
        /// The open and the close of a run on a day. In the nights the clock changes, measured on BINANCE:BTCUSDT 30 over the New
        /// York changes of 09.03. and 02.11.2025 and the London ones of 30.03. and 26.10.2025:
        /// - Of a day, a week or a month a run ends with its last minute: "1700-0200" closes at 03:00 EDT on 09.03. and at 01:00
        ///   EST on 02.11., nine hours after its open; "1900-0400" keeps its clock times and is eight and ten hours long.
        /// - Of an intraday timeframe both ends are clock times, one that the change skips read with the offset after it, one
        ///   that comes twice its first time: "2200-0230" ends at 02:30 EDT, which is 01:30 EST. A run that closes at the very
        ///   time the clock changes keeps its length and moves as a whole: "1700-0200" runs from 16:00 to 01:00 EST on 09.03. and
        ///   from 18:00 to 03:00 EDT on 02.11.
        /// </summary>
        private PineSpan Run(SessionRule rule, DateTime day)
        {
            bool overnight = rule.End != 0 && rule.End <= rule.Start;
            var open = day.AddMinutes(rule.Start - (overnight ? 1440 : 0));
            var close = day.AddMinutes(rule.End == 0 ? 1440 : rule.End);
            var last = close.AddMinutes(-1);
            if (_daily)
                return new PineSpan(PineClock.ToUtcMs(_zone, open), PineClock.ToUtcMs(_zone, last) + 60_000);
            var offset = PineClock.Offset(_zone, close, gapAfter: true);
            bool atChange = !_zone.IsInvalidTime(DateTime.SpecifyKind(last, DateTimeKind.Unspecified)) && PineClock.Offset(_zone, last, gapAfter: true) != offset;
            return new PineSpan(atChange ? PineClock.Read(open, offset) : PineClock.ToUtcMs(_zone, open, gapAfter: true), PineClock.Read(close, offset));
        }

        /// <summary>The run that holds a time, of two the one that opened last (true), or the next one to open (false). A
        /// session that never opens has neither: null.</summary>
        public Place? At(long time, out bool inside)
        {
            if (time >= _from && time < _until)
            {
                inside = _inside;
                return _place;
            }
            var date = DateOf(time);
            Place? holds = null, next = null;
            for (int k = 0; k < 9 && (k < 2 || next is null); k++)
            {
                var day = date.AddDays(k);
                var runs = On(day);
                for (int i = 0; i < runs.Length; i++)
                {
                    if (runs[i].Holds(time) && (holds is not { } h || runs[i].Open >= this[h].Open))
                        holds = new Place(day, i);
                    if (runs[i].Open > time && (next is not { } n || runs[i].Open < this[n].Open))
                        next = new Place(day, i);
                }
            }
            inside = holds is not null;
            if ((holds ?? next) is not { } found)
                return null;
            (_place, _inside, _from) = (found, inside, time);
            _until = inside ? this[found].Close : this[found].Open;
            if (inside && next is { } after)
                _until = Math.Min(_until, this[after].Open);
            return found;
        }

        /// <summary>The run after (1) or before (-1) another one.</summary>
        private Place Step(Place from, int by)
        {
            int i = from.Index + by;
            if (i >= 0 && i < On(from.Day).Length)
                return new Place(from.Day, i);
            var day = from.Day;
            do
                day = day.AddDays(by);
            while (On(day).Length == 0);
            return new Place(day, by > 0 ? 0 : On(day).Length - 1);
        }

        /// <summary>
        /// The bar of an intraday timeframe of <paramref name="step"/> milliseconds that holds a time, or the one
        /// <paramref name="back"/> bars before it (negative: after it), and the run it lies in: null outside the session
        /// without an offset. With one, the bars count from the last one of the run that closed before the time, or from the
        /// first one of the next run on ("0930-0945" on one minute at 15:30: 1 is today's 09:43, -1 is tomorrow's 09:31).
        /// </summary>
        public (PineSpan Bar, PineSpan Run)? Bar(long time, long step, int back)
        {
            if (At(time, out bool inside) is not { } place || !inside && back == 0)
                return null;
            var from = place;
            long at = 0;
            if (inside)
                at = (time - this[place].Open) / step;
            else if (back > 0)
            {
                place = Step(place, -1);
                at = Bars(place, step) - 1;
            }
            for (at -= back; at < 0; at += Bars(place, step))
                place = Step(place, -1);
            for (; at >= Bars(place, step); place = Step(place, 1))
                at -= Bars(place, step);
            if (Own && PineCalendar.HasHolidays(_c.Symbol) && place.Day != from.Day)
                PineCalendar.CheckHolidays(_c, from.Day, place.Day);
            var run = this[place];
            long open = run.Open + at * step;
            return (new PineSpan(open, Math.Min(open + step, run.Close)), run);
        }

        private long Bars(Place place, long step)
        {
            var run = this[place];
            return (run.Close - run.Open + step - 1) / step;
        }

        /// <summary>The day of the session that holds a time, from the first open to the last close of the runs that end on it,
        /// the gaps between them included ("1100-1400,1500-1600": 11:00 to 16:00), or the one <paramref name="back"/> days with
        /// a session before it (negative: after it): null outside without an offset; with one, the days count from the next
        /// one.</summary>
        public PineSpan? Day(long time, int back)
        {
            if (DayAt(time, out bool inside) is not { } day || !inside && back == 0)
                return null;
            for (; back != 0; back += back > 0 ? -1 : 1)
                do
                    day = day.AddDays(back > 0 ? -1 : 1);
                while (On(day).Length == 0);
            return Whole(day);
        }

        private PineSpan Whole(DateTime day) => new PineSpan(On(day)[0].Open, On(day).Max(r => r.Close));

        private DateTime? DayAt(long time, out bool inside)
        {
            var date = DateOf(time);
            for (int k = 1; k >= 0; k--)
                if (On(date.AddDays(k)).Length > 0 && Whole(date.AddDays(k)).Holds(time))
                {
                    inside = true;
                    return date.AddDays(k);
                }
            inside = false;
            return At(time, out _)?.Day;
        }

        /// <summary>
        /// The week or the month a time belongs to, never null: it opens with the first run that ends in it ("1700-0200:23456":
        /// the week on Sunday at 17:00, January 2025 on 31.12. at 17:00) and lasts until the next one opens. That is its close
        /// on an intraday chart; on a chart of days, weeks or months it closes with its last run. With an offset, a time outside
        /// the session counts from the week or month of the next run (NASDAQ:AAPL 60, Friday 15:30, "0930-0945:23456": one week
        /// back is the current one).
        /// </summary>
        public PineSpan? Period(long time, PineTimeframe tf, int back, bool intraday, bool close)
        {
            if (At(time, out _) is not { } place)
                return null;
            DateTime First(DateTime day) => PineCalendar.FirstDay(_c.Symbol, day, tf);
            DateTime Move(DateTime first, int by) => tf.IsMonthly ? first.AddMonths(by) : first.AddDays(7 * by);
            var first = First(back == 0 ? DateOf(time) : DayAt(time, out _) ?? place.Day);
            if (back == 0)
            {
                while (Opening(first, search: true).Open > time)
                    first = Move(first, -1);
                while (Opening(Move(first, 1), search: true).Open <= time)
                    first = Move(first, 1);
            }
            else
                first = Move(first, -back);
            var opening = Opening(first);
            var next = Move(first, 1);
            if (intraday)
                return new PineSpan(opening.Open, Opening(next, search: !close).Open);
            var last = next.AddDays(-1);
            while (On(last).Length == 0)
                last = last.AddDays(-1);
            return new PineSpan(opening.Open, Whole(last).Close);
        }

        // The first run that ends on or after a day; a holiday there matters only to a bar that is asked for.
        private PineSpan Opening(DateTime day, bool search = false)
        {
            while (On(day).Length == 0)
                day = day.AddDays(1);
            if (!search && PineCalendar.HasHolidays(_c.Symbol))
                PineCalendar.CheckHolidays(_c, day, day);
            return On(day)[0];
        }
    }

    public static partial class P
    {
        /// <summary>
        /// time(timeframe, session, timezone, bars_back, timeframe_bars_back): the open of the timeframe's bar that holds the
        /// chart bar's open, na when that lies outside the session. Without a session the bars are those of the symbol's
        /// schedule (PineCalendar.Bar), with one the session's own (PineSessions).
        /// </summary>
        public static double time(PineContext C, CallState cs, string timeframe, string session = null!, string timezone = null!,
            double bars_back = 0, double timeframe_bars_back = 0) =>
            TimeBar(C, cs, "time", timeframe, session, timezone, bars_back, timeframe_bars_back) is { } bar ? bar.Open : double.NaN;

        /// <summary>time_close(): the close of that bar.</summary>
        public static double time_close(PineContext C, CallState cs, string timeframe, string session = null!, string timezone = null!,
            double bars_back = 0, double timeframe_bars_back = 0) =>
            TimeBar(C, cs, "time_close", timeframe, session, timezone, bars_back, timeframe_bars_back) is { } bar ? bar.Close : double.NaN;

        // The arguments of a call site's last evaluation, and the bar they gave, which answers for every chart bar in it.
        private sealed class TimeState
        {
            public string? Text;
            public PineTimeframe? Timeframe;
            public PineSpan Kept;
        }

        private static PineSpan? TimeBar(PineContext C, CallState cs, string fn, string timeframe, string session, string timezone, double bars_back, double timeframe_bars_back)
        {
            int back = Offset(fn, "bars_back", bars_back), steps = Offset(fn, "timeframe_bars_back", timeframe_bars_back);
            var state = cs.Get<TimeState>();
            timeframe ??= "";
            // Measured by PyneSys (CAPITALCOM:EURUSD 60): the script stops on time("invalid").
            if (timeframe.Length > 1 && timeframe.All(char.IsLetter))
                throw new PineRuntimeException($"Cannot parse resolution '{timeframe}'");
            if (state.Text != timeframe)
                (state.Text, state.Timeframe, state.Kept) = (timeframe, timeframe.Length == 0 ? C.Timeframe : PineTimeframe.Parse(timeframe), default);
            var tf = state.Timeframe!;
            int bar = back < 0 ? -1 : C.Bar - back;
            if (back >= 0 && bar < 0)
                return null;
            var spec = SessionOf(C, session, timezone, out var zone);
            var chart = back < 0 ? FutureBar(C, back) : bar == C.Bar ? new PineSpan((long)C.time, (long)C.time_close) : new PineSpan(C.Bars.Time[bar], C.Bars.TimeClose[bar]);
            long time = chart.Open;
            if (tf.IsTicks)
                throw new PineNotSupportedException($"{fn}(\"{timeframe}\"): tick timeframes");
            bool intraday = C.Timeframe.IsIntraday;
            if (spec.Length == 0)
            {
                if (steps == 0)
                {
                    if (PineFeeds.Same(tf, C.Timeframe))
                        return chart;
                    if (!state.Kept.Holds(time))
                        state.Kept = PineCalendar.Bar(C, tf, time, bar, 0, closing: fn == "time_close");
                    return state.Kept;
                }
                if (!tf.IsIntraday)
                    return PineCalendar.Bar(C, tf, time, bar, steps);
                var own = PineSessions.Of(C, "", C.Zone, daily: false);
                own.At(time, out bool inside);
                if (!inside)
                    throw new PineNotSupportedException($"{fn}(timeframe_bars_back=...) on a bar outside the symbol's session hours");
                var hit = own.Bar(time, (long)(tf.Seconds * 1000), steps)!.Value;
                return intraday ? hit.Bar : hit.Run;
            }
            if (tf.IsIntraday)
                return PineSessions.Of(C, spec, zone, daily: !intraday).Bar(time, (long)(tf.Seconds * 1000), steps) is { } found ? intraday ? found.Bar : found.Run : null;
            if (tf.Multiplier > 1)
                throw new PineNotSupportedException($"{fn}(\"{timeframe}\") with a session (TradingView's bars of several days, weeks or months of a session are not measured)");
            var sessions = PineSessions.Of(C, spec, zone, daily: true);
            return tf.IsDaily ? sessions.Day(time, steps) : sessions.Period(time, tf, steps, intraday, close: fn == "time_close");
        }

        /// <summary>An offset of time() and time_close(): `bars_back` chart bars before the current one, then
        /// `timeframe_bars_back` bars of the timeframe. Measured by PyneSys on TradingView (time(tf, n) is time(tf) on the bar n
        /// bars back, across weekends and missing bars) and in Tealstreet/tealscript-oracle ("time offset": 5000 back, na on the
        /// first 5000 bars; outside -500..5000 the script stops); the user manual, Concepts / Time, names the same range for
        /// both.</summary>
        private static int Offset(string fn, string name, double value)
        {
            if (value == 0)
                return 0;
            if (double.IsNaN(value))
                throw new PineNotSupportedException($"{fn}({name}=na) (TradingView's value is not measured yet)");
            double back = Math.Truncate(value);
            if (back < -500 || back > 5000)
                throw new PineRuntimeException($"Invalid value of the '{name}' argument ({back.ToString("0", CultureInfo.InvariantCulture)}) in the '{fn}' function. It must be in the range [-500..5000].");
            return (int)back;
        }

        /// <summary>A chart bar that has not come yet: the symbol's schedule gives its open and its close, also over days the
        /// feed will leave out (CAPITALCOM:EURUSD 60, Friday 16:00: the next bar is Sunday's 17:00; BINANCE:BTCUSDT, 500 bars
        /// on).</summary>
        private static PineSpan FutureBar(PineContext C, int back)
        {
            if (C.Timeframe.IsDwm)
                return PineCalendar.Bar(C, C.Timeframe, (long)C.time, C.Bar, back);
            var own = PineSessions.Of(C, "", C.Zone, daily: false);
            own.At((long)C.time, out bool inside);
            if (!inside || C.Timeframe.IsTicks)
                throw new PineNotSupportedException("time(bars_back=...) of a future bar from one outside the symbol's session hours");
            return own.Bar((long)C.time, (long)(C.Timeframe.Seconds * 1000), back)!.Value.Bar;
        }

        /// <summary>
        /// The session string a session argument stands for, "" for the bars of the symbol's own schedule, and its time zone.
        /// A string that is empty, blank or does not start with a digit ("regular", "invalid", "x", a time zone name) is the
        /// symbol's own session, its hours read in the time zone argument (CAPITALCOM:AAPL 10: "" and "UTC" are 09:30 to 16:00
        /// UTC); "regular" names the regular hours and "extended" the extended ones, which on a chart of the regular hours the
        /// bars file does not carry: refused.
        /// </summary>
        private static string SessionOf(PineContext C, string session, string timezone, out TimeZoneInfo zone)
        {
            zone = C.Zone;
            if (string.IsNullOrEmpty(session) && string.IsNullOrEmpty(timezone))
                return "";
            zone = ZoneOf(C, timezone);
            string spec = (session ?? "").Trim();
            if (spec.Length > 0 && char.IsAsciiDigit(spec[0]))
                return spec;
            bool extended = C.Symbol.Session == "extended";
            if (spec == "extended" && !extended)
                throw new PineNotSupportedException("the session \"extended\" on a chart of the regular hours (the run has no extended hours of the symbol)");
            if (spec != "regular" || !extended)
            {
                if (zone.HasSameRules(C.Zone))
                    return "";
                if (extended)
                    throw new PineNotSupportedException($"the symbol's own extended session read in the time zone \"{timezone}\" (the bars file does not carry its hours)");
            }
            string hours = C.Symbol.SessionHours;
            return hours == "24x7" || hours.IndexOfAny(new[] { ':', ',', '|' }) >= 0 ? hours
                : hours + (PineCalendar.EveryDay(C.Symbol) ? ":1234567" : ":23456");
        }
    }
}
