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
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// The date string of timestamp(dateString). The reference: an RFC 2822 or ISO 8601 date ("20 Feb 2020",
    /// "2020-02-20", "Feb 01 2020 22:10:05", "2011-10-10T14:48:00", "04 Dec 1995 00:12:00 GMT+5"); without a time
    /// 00:00, without a zone UTC whatever the exchange's zone is. How TradingView reads the forms around those is
    /// taken from the measurements PyneSys recorded on TradingView (NASDAQ:AAPL) in the comments of PyneCore
    /// `src/pynecore/core/datetime.py` (read 09.12.2026; PyneCore reproduces TradingView's output bit for bit on the
    /// pynecore-strategies scripts); the rules, not the code:
    /// - a month is a word (a run of characters from 'A' up, whitespace excluded) whose first three characters spell
    ///   an English month abbreviation in any letter case, the rest ignored ("Janv", "Sept", "Septembre", also with a
    ///   trailing "." or ","); of several month words the last one counts;
    /// - leading words that carry no digit and no sign are skipped ("Sat,", "UTC", "America/New_York"), a month word
    ///   starts the date; after such a word the ISO date-time form is rejected, a bare ISO date is not;
    /// - a trailing zone name of RFC 2822 or "Z", any letter case, is its offset (UT, UTC, GMT, Z +0000, EST -0500,
    ///   EDT -0400, CST -0600, CDT -0500, MST -0700, MDT -0600, PST -0800, PDT -0700); other names are rejected;
    /// - ISO date-time: "YYYY-MM-DD", then "T", a space or a colon, then the time with an hour of one or two digits,
    ///   minutes and optional seconds, then an optional offset of four digits with an optional colon glued to it
    ///   ("2021-01-13:05:00" is 05:00 UTC; an hour-only offset, a glued "Z", a minute-less time are rejected);
    /// - year only and year-month: "2025" is 1 January, "2025-06" / "2025-6" / "2025/06" / "2025.06" the 1st;
    /// - a trailing offset after a space, with or without "UTC" / "GMT" ("+0300", "GMT+3", "UTC-05:00"): the sign as
    ///   written ("UTC-5" is five hours behind UTC); a date with a month name and no time ignores a "UTC" / "GMT"
    ///   offset (midnight UTC) and rejects a bare one; a numeric date applies it ("2022-01-01 EST" is 05:00 UTC);
    /// - the day and the month name written together: a trailing offset, bare or after "GMT", is ignored
    ///   ("15Aug 2022 14:00 +0530" is 14:00 UTC, "15 Aug 2022 14:00 +0530" is 08:30 UTC; measured on TradingView,
    ///   helenananaa/pine-compat-runtime, MIT, docs/evidence, "compact date" 22, v5 and v6). An offset other than zero after
    ///   another date written together ("Aug15 2022", "15 Aug2022") or as a zone name is refused, it is not measured;
    /// - numeric dates are month first with '-', '/', '.' or ' ' between ("03-04-2023" and "05 12 2000" are 4 March
    ///   and 12 May; a day first "13-04-2023" is rejected).
    /// Kept from the reference's forms besides: "MMM d yyyy HH:mm", "yyyy/MM/dd" and a one-digit month or day in the
    /// ISO forms (each with one reading only). An offset of three digits is read
    /// only as "000" (every split of it is zero; "01 Jan 2000 01:00 +000" in pynecore-strategies super_8_30m_btc); a
    /// string of another form and an empty one are refused, as is a fraction of a second but for the milliseconds of an ISO
    /// date-time with its offset ("2026-08-01T11:00:00.250-0500", measured by PyneSys): TradingView's reading is not
    /// measured.
    /// </summary>
    internal static class DateString
    {
        private static readonly string[] s_months = { "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec" };

        private static readonly (string Name, int Minutes)[] s_zoneNames =
        {
            ("UT", 0), ("UTC", 0), ("GMT", 0), ("Z", 0), ("EST", -300), ("EDT", -240), ("CST", -360), ("CDT", -300),
            ("MST", -420), ("MDT", -360), ("PST", -480), ("PDT", -420),
        };

        // The date (and time) forms after the zone is taken off; numbers of one or two digits, years of four.
        private static readonly string[] s_forms =
        {
            "MMM d yyyy H:m:s", "MMM d yyyy H:m", "d MMM yyyy H:m:s", "d MMM yyyy H:m", "MMM d yyyy", "d MMM yyyy", "MMM yyyy",
            "yyyy-M-d", "yyyy-M-d H:m:s", "yyyy-M-d H:m", "yyyy/M/d",
            "M d yyyy H:m:s", "M d yyyy H:m", "M d yyyy",
            "M-d-yyyy H:m:s", "M-d-yyyy H:m", "M-d-yyyy",
            "M/d/yyyy H:m:s", "M/d/yyyy H:m", "M/d/yyyy",
            "M.d.yyyy H:m:s", "M.d.yyyy H:m", "M.d.yyyy",
        };

        private static readonly Regex s_iso = new Regex(
            @"^(\d{4})-(\d{1,2})-(\d{1,2})[T\s:](\d{1,2}):(\d{2})(?::(\d{2}))?(?:([+-])(\d{2}):?(\d{2}))?$", RegexOptions.CultureInvariant);
        private static readonly Regex s_isoFraction = new Regex(@"(:\d{2}:\d{2})\.(\d{3})([+-]\d{2}:?\d{2})$", RegexOptions.CultureInvariant);

        private static readonly Regex s_partial = new Regex(@"^(\d{4})(?:[-/.](\d{1,2}))?$", RegexOptions.CultureInvariant);

        private static readonly Regex s_offset = new Regex(@"\s+(UTC|GMT)?([+-])(\d{1,2})(?:(:)?(\d{2}))?\s*$", RegexOptions.CultureInvariant);

        private const string Month = "(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*";
        private static readonly Regex s_dayMonth = new Regex(@"^\d{1,2}" + Month + @"[.,]?\s", RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);
        private static readonly Regex s_together = new Regex(@"\d" + Month + "|" + Month + @"[.,]?\d", RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);

        /// <summary>The time the string names, or null when its form is not one of the forms above.</summary>
        public static DateTimeOffset? Parse(string text)
        {
            string s = NormalizeMonths(text.Trim());
            if (s.Length == 0)
                return null;

            // leading words
            int words = 0;
            while (true)
            {
                int space = IndexOfWhiteSpace(s);
                if (space < 0)
                    break;
                string word = s.Substring(0, space);
                if (IsMonth(word) || word[0] == '+' || word[0] == '-' || word.Any(char.IsDigit))
                    break;
                s = s.Substring(space).TrimStart();
                words++;
            }

            // a trailing zone name
            int last = LastIndexOfWhiteSpace(s);
            if (last > 0 && s.Substring(last + 1).All(IsAsciiLetter))
            {
                string name = s.Substring(last + 1).ToUpperInvariant();
                foreach (var (zoneName, minutes) in s_zoneNames)
                    if (zoneName == name)
                    {
                        if (minutes != 0 && s_together.IsMatch(text))
                            return null;
                        s = s.Substring(0, last).TrimEnd() + " UTC" + (minutes < 0 ? "-" : "+") + (Math.Abs(minutes) / 60).ToString("00", CultureInfo.InvariantCulture)
                            + (Math.Abs(minutes) % 60).ToString("00", CultureInfo.InvariantCulture);
                        break;
                    }
            }

            // ISO date-time
            var fraction = s_isoFraction.Match(s);
            var iso = s_iso.Match(fraction.Success ? s.Remove(fraction.Groups[2].Index - 1, 4) : s);
            if (iso.Success && words == 0)
            {
                int offset = 0;
                if (iso.Groups[7].Success)
                {
                    int hours = Int(iso.Groups[8].Value), minutes = Int(iso.Groups[9].Value);
                    if (hours > 23 || minutes > 59)
                        return null;
                    offset = (hours * 60 + minutes) * (iso.Groups[7].Value == "-" ? -1 : 1);
                }
                return Build(Int(iso.Groups[1].Value), Int(iso.Groups[2].Value), Int(iso.Groups[3].Value), Int(iso.Groups[4].Value),
                    Int(iso.Groups[5].Value), iso.Groups[6].Success ? Int(iso.Groups[6].Value) : 0, offset)
                    ?.AddMilliseconds(fraction.Success ? Int(fraction.Groups[2].Value) : 0);
            }

            // year only, year-month
            var partial = s_partial.Match(s);
            if (partial.Success)
                return Build(Int(partial.Groups[1].Value), partial.Groups[2].Success ? Int(partial.Groups[2].Value) : 1, 1, 0, 0, 0, 0);

            // a trailing offset
            int zoneMinutes = 0;
            var zone = s_offset.Match(s);
            if (zone.Success)
            {
                string digits = zone.Groups[3].Value + zone.Groups[5].Value;
                if (!zone.Groups[4].Success && digits.Length == 3 && digits != "000")
                    return null;
                int hours = Int(zone.Groups[3].Value), minutes = zone.Groups[5].Success ? Int(zone.Groups[5].Value) : 0;
                if (hours > 23 || minutes > 59)
                    return null;
                zoneMinutes = (hours * 60 + minutes) * (zone.Groups[2].Value == "-" ? -1 : 1);
                s = s.Substring(0, zone.Index).TrimEnd();
                if (!s.Contains(':') && s.Any(IsAsciiLetter))
                {
                    // a month name without a time: a named offset is ignored, a bare one rejected
                    if (!zone.Groups[1].Success)
                        return null;
                    zoneMinutes = 0;
                }
                if (zoneMinutes != 0 && s_together.IsMatch(text))
                {
                    if (!s_dayMonth.IsMatch(text.TrimStart()) || s_together.Matches(text).Count > 1)
                        return null;
                    zoneMinutes = 0;
                }
            }

            if (!DateTime.TryParseExact(s, s_forms, CultureInfo.InvariantCulture, DateTimeStyles.None, out var local))
                return null;
            return Build(local.Year, local.Month, local.Day, local.Hour, local.Minute, local.Second, zoneMinutes);
        }

        /// <summary>Reduces every month word to its English abbreviation ("Sept" to "Sep"): the last one stays, the
        /// earlier ones are dropped, and runs of whitespace become one space.</summary>
        private static string NormalizeMonths(string s)
        {
            var spans = new System.Collections.Generic.List<(int Start, int End, string Month)>();
            int i = 0;
            while (i < s.Length)
            {
                if (!IsWordChar(s[i]))
                {
                    i++;
                    continue;
                }
                int start = i;
                while (i < s.Length && IsWordChar(s[i]))
                    i++;
                int length = i - start;
                while (i < s.Length && (s[i] == '.' || s[i] == ','))
                    i++;
                if (length >= 3)
                {
                    string head = s.Substring(start, 3).ToLowerInvariant();
                    if (s_months.Contains(head))
                        spans.Add((start, i, head));
                }
            }
            if (spans.Count == 0)
                return string.Join(" ", s.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
            var b = new StringBuilder();
            int position = 0;
            for (int k = 0; k < spans.Count; k++)
            {
                b.Append(s, position, spans[k].Start - position).Append(' ');
                if (k == spans.Count - 1)
                    b.Append(char.ToUpperInvariant(spans[k].Month[0])).Append(spans[k].Month, 1, 2).Append(' ');
                position = spans[k].End;
            }
            b.Append(s, position, s.Length - position);
            return string.Join(" ", b.ToString().Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        }

        private static DateTimeOffset? Build(int year, int month, int day, int hour, int minute, int second, int offsetMinutes)
        {
            if (year < 1 || year > 9999 || month < 1 || month > 12 || day < 1 || day > DateTime.DaysInMonth(year, month)
                || hour > 23 || minute > 59 || second > 59)
                return null;
            try
            {
                return new DateTimeOffset(year, month, day, hour, minute, second, TimeSpan.FromMinutes(offsetMinutes));
            }
            catch (ArgumentOutOfRangeException)
            {
                return null;
            }
        }

        private static bool IsWordChar(char c) => c > '@' && !char.IsWhiteSpace(c);

        private static bool IsAsciiLetter(char c) => c is >= 'A' and <= 'Z' or >= 'a' and <= 'z';

        private static bool IsMonth(string word) => word.Length == 3 && s_months.Contains(word.ToLowerInvariant());

        private static int Int(string digits) => int.Parse(digits, NumberStyles.None, CultureInfo.InvariantCulture);

        private static int IndexOfWhiteSpace(string s)
        {
            for (int i = 0; i < s.Length; i++)
                if (char.IsWhiteSpace(s[i]))
                    return i;
            return -1;
        }

        private static int LastIndexOfWhiteSpace(string s)
        {
            for (int i = s.Length - 1; i >= 0; i--)
                if (char.IsWhiteSpace(s[i]))
                    return i;
            return -1;
        }
    }
}
