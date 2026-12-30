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
using System.Globalization;
using System.Text;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// [CALENDAR] The calendar behind timestamp(), year(time) and its relatives, and str.format_time(): Java's, as PyneSys
    /// measured it on TradingView (PyneCore t01_lib/t03_time test_012 and test_020, t05_string test_011).
    /// <para>timestamp() puts no bound on the year. Up to 14 October 1582 a date is one of the Julian calendar, the ten days
    /// the switch skipped included (5 October 1582 is the same day as the 15th); a value out of its range rolls over, and na
    /// is 0. An na time has the calendar fields of 0, the epoch: year(na) is 1970 in UTC and 1969 in New York.</para>
    /// <para>Not measured, so refused: the zone offset of a date before the switch anywhere but in UTC and the fixed offsets,
    /// and the calendar fields of a time before it.</para>
    /// </summary>
    internal static class PineDates
    {
        private const long DayMs = 86400000;
        /// <summary>15 October 1582 in days since 1970, the first day of the Gregorian calendar.</summary>
        private const long Switch = -141427;
        /// <summary>400 Gregorian years: the same dates, weekdays and daylight saving rules again.</summary>
        private const long CycleDays = 146097;
        private const int CycleYears = 400;
        private const long EpochToYear1 = 719162;

        /// <summary>The UTC milliseconds of a local date and time.</summary>
        public static double ToUtc(TimeZoneInfo zone, double year, double month, double day, double hour, double minute, double second)
        {
            long y = Whole(year), mo = Whole(month), d = Whole(day);
            long clock = (Whole(hour) * 3600 + Whole(minute) * 60 + Whole(second)) * 1000;
            long months = y * 12 + mo - 1;
            long date = GregorianDay(FloorDiv(months, 12), (int)(months - FloorDiv(months, 12) * 12) + 1) + d - 1 + FloorDiv(clock, DayMs);
            if (date < Switch)
                date += JulianDay(FloorDiv(months, 12), (int)(months - FloorDiv(months, 12) * 12) + 1)
                    - GregorianDay(FloorDiv(months, 12), (int)(months - FloorDiv(months, 12) * 12) + 1);
            clock -= FloorDiv(clock, DayMs) * DayMs;
            if (date < Switch || IsFixed(zone))
            {
                if (!IsFixed(zone) && !PineAssumptions.Take("a date before 15.10.1582 has the zone's standard offset"))
                    throw new PineNotSupportedException($"timestamp() of a date before 15.10.1582 in the zone {zone.Id} (TradingView's zone offset there is not measured)");
                return date * DayMs + clock - (long)zone.BaseUtcOffset.TotalMilliseconds;
            }
            var (local, cycles) = Near(date * DayMs + clock);
            // A local time the change to daylight saving time skips is read with the standard offset.
            var utc = TimeZoneInfo.ConvertTimeToUtc(zone.IsInvalidTime(local) ? local.AddHours(1) : local, zone);
            return (utc - DateTime.UnixEpoch).Ticks / TimeSpan.TicksPerMillisecond + cycles * CycleDays * DayMs;
        }

        /// <summary>The local date and time of a UNIX time (na is 0) and the years to add to its year: a time after the year
        /// 9999 is given 400 years or a multiple of them earlier.</summary>
        public static (DateTime Local, int Years) FieldsOf(double time, TimeZoneInfo zone)
        {
            if (double.IsNaN(time))
                time = 0;
            if (!(Math.Abs(time) < 9e15))
                throw new PineNotSupportedException($"the calendar of the time {time.ToString(CultureInfo.InvariantCulture)} ms");
            long ms = (long)time;
            if (ms < Switch * DayMs + DayMs)
                throw new PineNotSupportedException($"the calendar fields of the time {ms} ms, before 15.10.1582 (not measured on TradingView)");
            var (utc, cycles) = Near(ms);
            return (TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(utc, DateTimeKind.Utc), zone), (int)cycles * CycleYears);
        }

        /// <summary>A DateTime of milliseconds since 1970, moved back by whole cycles of 400 years when it is later than the
        /// year 9998, and the number of the cycles.</summary>
        private static (DateTime Time, long Cycles) Near(long ms)
        {
            const long last = (3652058 - 366 - EpochToYear1) * DayMs;
            long cycles = ms <= last ? 0 : FloorDiv(ms - last, CycleDays * DayMs) + 1;
            return (new DateTime(DateTime.UnixEpoch.Ticks + (ms - cycles * CycleDays * DayMs) * TimeSpan.TicksPerMillisecond, DateTimeKind.Unspecified), cycles);
        }

        private static long GregorianDay(long year, int month)
        {
            long y = month > 2 ? year : year - 1;
            int m = month > 2 ? month - 3 : month + 9;
            return y * 365 + FloorDiv(y, 4) - FloorDiv(y, 100) + FloorDiv(y, 400) + (153 * m + 2) / 5 - 719468;
        }

        private static long JulianDay(long year, int month)
        {
            long y = month > 2 ? year : year - 1;
            int m = month > 2 ? month - 3 : month + 9;
            return y * 365 + FloorDiv(y, 4) + (153 * m + 2) / 5 - 719470;
        }

        private static long FloorDiv(long a, long b) => a >= 0 ? a / b : -((-a + b - 1) / b);

        private static long Whole(double value)
        {
            if (double.IsNaN(value))
                return 0;
            if (!(Math.Abs(value) <= int.MaxValue))
                throw new PineNotSupportedException($"timestamp() with the value {value.ToString(CultureInfo.InvariantCulture)} (not measured on TradingView)");
            return (long)value;
        }

        /// <summary>UTC, or a zone made of a fixed offset ("UTC-5", "Etc/GMT+5").</summary>
        private static bool IsFixed(TimeZoneInfo zone) =>
            !zone.SupportsDaylightSavingTime && (zone.BaseUtcOffset == TimeSpan.Zero || IsOffsetName(zone.Id));

        /// <summary>A zone name that is an offset from UTC.</summary>
        internal static bool IsOffsetName(string id) =>
            id.StartsWith("UTC", StringComparison.Ordinal) || id.StartsWith("GMT", StringComparison.Ordinal)
            || id.StartsWith("Etc/GMT", StringComparison.Ordinal) || id.StartsWith('+') || id.StartsWith('-');
    }

    /// <summary>
    /// The text of a date and time: Java's SimpleDateFormat in the US locale, as PyneSys measured it on TradingView for
    /// str.format_time() (PyneCore t05_string test_011): every letter of its pattern language with its width, text in single
    /// quotes literal, '' a quote. An unquoted letter that is none of them stops the script ("Invalid `format` value",
    /// measured with "yyyy-MM-ddTHH:mm:ssZ").
    /// </summary>
    internal static class PineTimeText
    {
        private const string Letters = "GyYMLwWDdFEuaHkKhmsSzZX";
        private static readonly CultureInfo s_us = CultureInfo.InvariantCulture;

        // Java's short and long names of a zone in winter and in summer, measured on TradingView: the zone it spells "UTC" is
        // Java's GMT, "Etc/UTC" stays UTC. The names of any other zone are not measured.
        private static readonly Dictionary<string, (string Short, string Long, string SummerShort, string SummerLong)> s_zones = new(StringComparer.Ordinal)
        {
            ["UTC"] = ("GMT", "Greenwich Mean Time", "GMT", "Greenwich Mean Time"),
            ["Etc/UTC"] = ("UTC", "Coordinated Universal Time", "UTC", "Coordinated Universal Time"),
            ["America/New_York"] = ("EST", "Eastern Standard Time", "EDT", "Eastern Daylight Time"),
            ["America/Chicago"] = ("CST", "Central Standard Time", "CDT", "Central Daylight Time"),
            ["America/Denver"] = ("MST", "Mountain Standard Time", "MDT", "Mountain Daylight Time"),
            ["America/Phoenix"] = ("MST", "Mountain Standard Time", "MST", "Mountain Standard Time"),
            ["America/Los_Angeles"] = ("PST", "Pacific Standard Time", "PDT", "Pacific Daylight Time"),
            ["Europe/London"] = ("GMT", "Greenwich Mean Time", "BST", "British Summer Time"),
            ["Europe/Berlin"] = ("CET", "Central European Standard Time", "CEST", "Central European Summer Time"),
            ["Europe/Moscow"] = ("MSK", "Moscow Standard Time", "MSK", "Moscow Standard Time"),
            ["Asia/Kolkata"] = ("IST", "India Standard Time", "IST", "India Standard Time"),
            ["Asia/Shanghai"] = ("CST", "China Standard Time", "CST", "China Standard Time"),
            ["Asia/Hong_Kong"] = ("HKT", "Hong Kong Standard Time", "HKT", "Hong Kong Standard Time"),
            ["Asia/Singapore"] = ("SGT", "Singapore Standard Time", "SGT", "Singapore Standard Time"),
            ["Asia/Tokyo"] = ("JST", "Japan Standard Time", "JST", "Japan Standard Time"),
            ["Australia/Sydney"] = ("AEST", "Australian Eastern Standard Time", "AEDT", "Australian Eastern Daylight Time"),
        };

        /// <param name="time">Milliseconds since 1970; na is 0.</param>
        /// <param name="pattern">The pattern.</param>
        /// <param name="zone">The zone the text is in.</param>
        /// <param name="zoneName">The zone as the script or the symbol spells it, for its names.</param>
        public static string Format(double time, string pattern, TimeZoneInfo zone, string zoneName)
        {
            var (local, years) = PineDates.FieldsOf(time, zone);
            var offset = Offset(time, zone);
            var sb = new StringBuilder();
            for (int i = 0; i < pattern.Length;)
            {
                char ch = pattern[i];
                if (ch == '\'')
                {
                    i = Quoted(pattern, i, sb);
                    continue;
                }
                if (ch is not (>= 'A' and <= 'Z' or >= 'a' and <= 'z'))
                {
                    sb.Append(ch);
                    i++;
                    continue;
                }
                if (!Letters.Contains(ch))
                    throw new PineRuntimeException($"Invalid `format` value: '{pattern}' (the letter '{ch}' has to be in single quotes)");
                int end = i;
                while (end < pattern.Length && pattern[end] == ch)
                    end++;
                sb.Append(Field(ch, end - i, local, local.Year + years, offset, zone, zoneName));
                i = end;
            }
            return sb.ToString();
        }

        // A quoted section from its opening quote on: '' is a quote, inside the section too. Returns the place behind it.
        private static int Quoted(string pattern, int i, StringBuilder sb)
        {
            i++;
            if (i < pattern.Length && pattern[i] == '\'')
            {
                sb.Append('\'');
                return i + 1;
            }
            while (i < pattern.Length)
            {
                if (pattern[i] == '\'')
                {
                    if (i + 1 >= pattern.Length || pattern[i + 1] != '\'')
                        return i + 1;
                    i++;
                }
                sb.Append(pattern[i++]);
            }
            throw new PineNotSupportedException($"str.format_time() with the pattern '{pattern}' (a quote that is not closed is not measured)");
        }

        private static TimeSpan Offset(double time, TimeZoneInfo zone)
        {
            var (utc, _) = PineDates.FieldsOf(time, TimeZoneInfo.Utc);
            return zone.GetUtcOffset(DateTime.SpecifyKind(utc, DateTimeKind.Utc));
        }

        private static string Field(char letter, int count, DateTime local, int year, TimeSpan offset, TimeZoneInfo zone, string zoneName)
        {
            string Number(int value) => value.ToString(new string('0', count), s_us);
            int sunday = (int)local.DayOfWeek;    // Sunday 0: the US week starts there
            switch (letter)
            {
                case 'G':
                    return "AD";
                case 'y':
                case 'Y':
                    // The week of 1 January is week 1, of that year already in late December.
                    int shown = letter == 'Y' && local.Month == 12 && local.Day + 6 - sunday > 31 ? year + 1 : year;
                    return count == 2 ? (shown % 100).ToString("00", s_us) : Number(shown);
                case 'M':
                case 'L':
                    return count >= 4 ? local.ToString("MMMM", s_us) : count == 3 ? local.ToString("MMM", s_us) : Number(local.Month);
                case 'w':
                    return Number(local.Month == 12 && local.Day + 6 - sunday > 31 ? 1
                        : (local.DayOfYear - 1 + (int)local.AddDays(1 - local.DayOfYear).DayOfWeek) / 7 + 1);
                case 'W':
                    return Number((local.Day - 1 + (int)local.AddDays(1 - local.Day).DayOfWeek) / 7 + 1);
                case 'D':
                    return Number(local.DayOfYear);
                case 'd':
                    return Number(local.Day);
                case 'F':
                    return Number((local.Day - 1) / 7 + 1);
                case 'E':
                    return local.ToString(count >= 4 ? "dddd" : "ddd", s_us);
                case 'u':
                    return Number(sunday == 0 ? 7 : sunday);
                case 'a':
                    return local.Hour < 12 ? "AM" : "PM";
                case 'H':
                    return Number(local.Hour);
                case 'k':
                    return Number(local.Hour == 0 ? 24 : local.Hour);
                case 'K':
                    return Number(local.Hour % 12);
                case 'h':
                    return Number(local.Hour % 12 == 0 ? 12 : local.Hour % 12);
                case 'm':
                    return Number(local.Minute);
                case 's':
                    return Number(local.Second);
                case 'S':
                    return Number(local.Millisecond);
                case 'Z':
                    return Signed(offset, "hhmm");
                case 'X':
                    if (count > 3)
                        throw new PineNotSupportedException("str.format_time() with more than three 'X' (not measured)");
                    return offset == TimeSpan.Zero ? "Z" : Signed(offset, count == 1 ? "hh" : count == 2 ? "hhmm" : "hh\\:mm");
                default:
                    return ZoneName(count >= 4, offset, zone, zoneName);
            }
        }

        private static string Signed(TimeSpan offset, string format) => (offset < TimeSpan.Zero ? "-" : "+") + offset.ToString(format, s_us);

        private static string ZoneName(bool full, TimeSpan offset, TimeZoneInfo zone, string zoneName)
        {
            if (!s_zones.TryGetValue(zoneName == "GMT" ? "UTC" : zoneName, out var names))
            {
                // an offset is named the way Java names it, "GMT-04:00", short and long
                if (PineDates.IsOffsetName(zoneName))
                    return offset == TimeSpan.Zero ? (full ? "Greenwich Mean Time" : "GMT") : "GMT" + Signed(offset, "hh\\:mm");
                if (PineAssumptions.Take($"the zone {zoneName} is named by its id"))
                    return zoneName;
                throw new PineNotSupportedException($"str.format_time() with the name of the zone {zoneName} ('z': its text is not measured)");
            }
            bool summer = offset != zone.BaseUtcOffset;
            return full ? summer ? names.SummerLong : names.Long : summer ? names.SummerShort : names.Short;
        }
    }
}
