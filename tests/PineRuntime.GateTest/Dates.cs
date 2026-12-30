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
using System.Text;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [CALENDAR] What the calendar functions and the texts of dates give, value by value. The values of the first two groups
    /// are those PyneSys measured on TradingView (PyneCore t01_lib/t03_time test_012, test_020 and test_148, t05_string test_001 and
    /// test_011), the third group follows the user manual and Java's date styles; the scripts are our own. The chart is one of
    /// hours in New York.
    /// </summary>
    internal static class Dates
    {
        private static readonly (string Expression, string Expected)[] s_values =
        {
            // timestamp(): any year, the Julian calendar up to 14.10.1582, na as 0
            ("str.tostring(timestamp(\"UTC\", 9999, 31, 12, 23, 59))", "253450598340000"),
            ("str.tostring(timestamp(\"UTC\", 9999, 12, 31, 23, 59, 60))", "253402300800000"),
            ("str.tostring(timestamp(\"UTC\", 275760, 9, 13, 0, 0))", "8640000000000000"),
            ("str.tostring(timestamp(\"UTC\", 1000000, 1, 1, 0, 0))", "31494784780800000"),
            ("str.tostring(timestamp(\"UTC\", 1583, 1, 1, 0, 0))", "-12212553600000"),
            ("str.tostring(timestamp(\"UTC\", 1582, 10, 15, 0, 0))", "-12219292800000"),
            ("str.tostring(timestamp(\"UTC\", 1582, 10, 14, 0, 0))", "-12218515200000"),
            ("str.tostring(timestamp(\"UTC\", 1582, 10, 5, 0, 0))", "-12219292800000"),
            ("str.tostring(timestamp(\"UTC\", 1582, 10, 4, 0, 0))", "-12219379200000"),
            ("str.tostring(timestamp(\"UTC\", 1582, 1, 1, 0, 0))", "-12243225600000"),
            ("str.tostring(timestamp(\"UTC\", 1000, 1, 1, 0, 0))", "-30609792000000"),
            ("str.tostring(timestamp(\"UTC\", 0, 1, 1, 0, 0))", "-62167392000000"),
            ("str.tostring(timestamp(\"UTC\", -500, 1, 1, 0, 0))", "-77946192000000"),
            ("str.tostring(timestamp(\"UTC\", 1900, 2, 29, 0, 0))", "-2203891200000"),
            ("str.tostring(timestamp(\"UTC\", 1600, 2, 29, 0, 0))", "-11670998400000"),
            ("str.tostring(timestamp(\"UTC\", missing, missing, missing, 0, 0))", "-62170156800000"),
            ("str.tostring(timestamp(\"UTC\", 2020, missing, 1, 0, 0))", "1575158400000"),
            ("str.tostring(timestamp(\"UTC\", 2020, missing, missing, 0, 0))", "1575072000000"),
            ("str.tostring(timestamp(\"UTC\", missing, 6, missing, 0, 0))", "-62154345600000"),
            ("str.tostring(timestamp(\"UTC\", 2020, 6, 15, missing, missing, missing))", "1592179200000"),
            ("str.tostring(timestamp(2020, missing, 1, 0, 0))", "1575176400000"),
            ("str.tostring(timestamp(2026, 6, 11, 26, 75) - timestamp(2026, 6, 12, 3, 15))", "0"),

            // a date string's milliseconds and offsets, and the manual's name of UTC+0
            ("str.tostring(timestamp(\"2026-08-01T11:00:00.250-0500\"))", "1785600000250"),
            ("str.tostring(timestamp(\"2026-08-01T11:00:00+0530\"))", "1785562200000"),
            ("str.tostring(timestamp(\"UTC0\", 2021, 1, 1, 0, 0))", "1609459200000"),

            // the day and the month name written together: the offset is ignored
            ("str.tostring(timestamp(\"16Aug 2022 14:00 +0530\"))", "1660658400000"),
            ("str.tostring(timestamp(\"16August 2022 14:00:05 -0400\"))", "1660658405000"),
            ("str.tostring(timestamp(\"16Aug 2022 14:00 GMT+0530\"))", "1660658400000"),
            ("str.tostring(timestamp(\"16aug 2022\"))", "1660608000000"),
            ("str.tostring(timestamp(\"16 Aug 2022 14:00 +0530\"))", "1660638600000"),

            // the IANA database's names without a city: 15 January 12:00 and 15 July 12:00 UTC
            ("str.format(\"{0} {1} {2} {3}\", hour(winter, \"CET\"), hour(summer, \"CET\"), hour(winter, \"EET\"), hour(summer, \"WET\"))", "13 14 14 13"),

            // the calendar fields of an na time are those of the epoch
            ("str.format(\"{0,number,#} {1} {2} {3} {4} {5} {6} {7}\", year(missing), month(missing), dayofmonth(missing), hour(missing), minute(missing), second(missing), dayofweek(missing), weekofyear(missing))", "1969 12 31 19 0 0 4 1"),
            ("str.format(\"{0,number,#} {1} {2} {3} {4} {5} {6} {7}\", year(missing, \"UTC\"), month(missing, \"UTC\"), dayofmonth(missing, \"UTC\"), hour(missing, \"UTC\"), minute(missing, \"UTC\"), second(missing, \"UTC\"), dayofweek(missing, \"UTC\"), weekofyear(missing, \"UTC\"))", "1970 1 1 0 0 0 5 1"),
            ("str.format(\"{0} {1}\", hour(missing, \"Asia/Kolkata\"), minute(missing, \"Asia/Kolkata\"))", "5 30"),
            ("str.tostring(timestamp(\"UTC\", year(missing), month(missing), dayofmonth(missing), 0, 0))", "-86400000"),

            // the letters of str.format_time(), 7 March 2025 14:05:09.042 UTC
            ("str.format_time(day, \"SSS|S|SSSS\", \"UTC\")", "042|42|0042"),
            ("str.format_time(day, \"yyyy 'at' HH 'o''clock' ''\", \"UTC\")", "2025 at 14 o'clock '"),
            ("str.format_time(day, \"E|EEE|EEEE|MMM|MMMM|M|d|y|yy|yyy\", \"UTC\")", "Fri|Fri|Friday|Mar|March|3|7|2025|25|2025"),
            ("str.format_time(day, \"a|hh|h|k|K|D|z|zzzz|Z|X\")", "AM|09|9|9|9|66|EST|Eastern Standard Time|-0500|-05"),
            ("str.format_time(day, \"w|u|F|G|%|W|L|LLL|XXX|Y\", \"UTC\")", "10|5|1|AD|%|2|3|Mar|Z|2025"),
            ("str.format_time(missing, \"yyyy-MM-dd HH:mm:ss.SSS\", \"UTC\")", "1970-01-01 00:00:00.000"),
            ("str.format_time(missing)", "1969-12-31T19:00:00-0500"),
            ("str.format_time(0, \"HH:mm z\", \"GMT+0530\")", "05:30 GMT+05:30"),
            ("str.format_time(0, \"yyyy-MM-dd HH:mm\", \"UTC-5:30\")", "1969-12-31 18:30"),

            // the names of the zones, 15 January and 15 July 2025
            ("str.format_time(winter, \"z|zzzz|Z|XX|XXX\", \"America/New_York\")", "EST|Eastern Standard Time|-0500|-0500|-05:00"),
            ("str.format_time(summer, \"z|zzzz\", \"America/New_York\")", "EDT|Eastern Daylight Time"),
            ("str.format_time(summer, \"z|zzzz\", \"America/Phoenix\")", "MST|Mountain Standard Time"),
            ("str.format_time(winter, \"z|zzzz|Z|XX|XXX\", \"Europe/London\")", "GMT|Greenwich Mean Time|+0000|Z|Z"),
            ("str.format_time(summer, \"z|zzzz\", \"Europe/London\")", "BST|British Summer Time"),
            ("str.format_time(winter, \"z|zzzz\", \"Europe/Berlin\")", "CET|Central European Standard Time"),
            ("str.format_time(summer, \"z|zzzz\", \"Europe/Berlin\")", "CEST|Central European Summer Time"),
            ("str.format_time(winter, \"z|zzzz|XXX\", \"Asia/Singapore\")", "SGT|Singapore Standard Time|+08:00"),
            ("str.format_time(winter, \"z|zzzz|Z\", \"Asia/Kolkata\")", "IST|India Standard Time|+0530"),
            ("str.format_time(winter, \"z|zzzz|Z\", \"Australia/Sydney\")", "AEDT|Australian Eastern Daylight Time|+1100"),
            ("str.format_time(summer, \"z|zzzz\", \"Australia/Sydney\")", "AEST|Australian Eastern Standard Time"),
            ("str.format_time(winter, \"z|zzzz|Z|XX\", \"UTC\")", "GMT|Greenwich Mean Time|+0000|Z"),
            ("str.format_time(winter, \"z|zzzz\", \"Etc/UTC\")", "UTC|Coordinated Universal Time"),
            ("str.format_time(winter, \"z|zzzz|Z|XX|XXX\", \"UTC+2\")", "GMT+02:00|GMT+02:00|+0200|+0200|+02:00"),

            // the parts of str.split(), empty ones too
            ("str.tostring(str.split(\"abc\", \"\"))", "[a, b, c]"),
            ("str.tostring(array.size(str.split(\"\", \",\")))", "1"),
            ("str.tostring(str.split(\",a,\", \",\"))", "[, a, ]"),
            ("str.tostring(str.split(\"a,b,,c\", \",\"))", "[a, b, , c]"),

            // str.format() writes dates in UTC (user manual, Concepts / Strings), in New York it is still the day before
            ("str.format(\"{0,date,yyyy-MM-dd}T{0,time,HH:mm:ssZ}\", late)", "2025-01-02T03:04:05+0000"),
            ("str.format(\"{0,date}|{0,date,short}|{0,date,long}|{0,date,full}\", late)", "Jan 2, 2025|1/2/25|January 2, 2025|Thursday, January 2, 2025"),
            ("str.format(\"{0,time}|{0,time,short}\", late)", "3:04:05 AM|3:04 AM"),
        };

        // A script that stops, and the words of its message.
        private static readonly (string Script, string Message)[] s_errors =
        {
            ("s = str.format_time(time, \"yyyy-MM-ddTHH:mm:ssZ\")", "Invalid `format` value"),
            ("s = str.format_time(time, \"z\", \"Africa/Cairo\")", "its text is not measured"),
            ("s = str.format_time(time, \"HH\", \"Nowhere\")", "the time zone 'Nowhere'"),
            ("s = str.tostring(timestamp(\"16Aug 2022 14:00 EST\"))", "16Aug 2022 14:00 EST"),
            ("s = str.tostring(timestamp(\"Aug16 2022 14:00 +0530\"))", "Aug16 2022 14:00 +0530"),
            ("s = str.tostring(timestamp(1500, 1, 1, 0, 0))", "before 15.10.1582"),
        };

        public static void Run(Action<string, bool> check)
        {
            var hours = PineBars.Create(3);
            long t0 = (long)(new DateTime(2024, 1, 2, 15, 0, 0) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0; i < 3; i++)
                hours.Add(t0 + i * 3600000L, 0, 100, 101, 99, 100, 10);
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "America/New_York", SessionHours = "0000-0000", MinTick = 0.01 };

            var script = new StringBuilder("//@version=6\nindicator(\"dates\")\nint missing = na\n"
                + "int day = 1741356309042\nint winter = 1736942400000\nint summer = 1752580800000\nint late = 1735787045000\nif barstate.islast\n");
            foreach (var (expression, _) in s_values)
                script.Append("    log.info(\"{0}\", ").Append(expression).Append(")\n");
            var logs = new List<string>();
            string failure = Execute(script.ToString(), hours, symbol, logs);
            check(failure.Length == 0 ? "dates: the script runs" : "dates: " + failure, failure.Length == 0);
            for (int i = 0; i < s_values.Length; i++)
            {
                string got = i < logs.Count ? logs[i].Substring(logs[i].IndexOf("] [info] ", StringComparison.Ordinal) + 9) : "nothing";
                bool ok = got == s_values[i].Expected;
                check($"dates: {s_values[i].Expression} is {s_values[i].Expected}" + (ok ? "" : ", got " + got), ok);
            }
            foreach (var (line, message) in s_errors)
            {
                string stopped = Execute($"//@version=6\nindicator(\"dates\")\n{line}\n", hours, symbol, logs);
                check($"dates: {line} stops: {message}" + (stopped.Contains(message) ? "" : ", got " + stopped), stopped.Contains(message));
            }
        }

        // Runs the script; its logs, and why it does not compile or stops ("" when it runs).
        private static string Execute(string script, PineBars bars, PineSymbol symbol, List<string> logs)
        {
            var compiled = PineScriptCompiler.Compile(script, "dates.pine");
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(3));
            try
            {
                var c = PineRunner.Run(compiled.Factory!, bars, symbol, PineTimeframe.Parse("60"), compiled.Version);
                logs.Clear();
                logs.AddRange(c.Out.Logs);
                return "";
            }
            catch (Exception e)
            {
                return e.Message;
            }
        }
    }
}
