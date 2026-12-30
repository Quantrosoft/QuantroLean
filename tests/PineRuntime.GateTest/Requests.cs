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
using System.Linq;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [REQUESTS] Which bars a requested context has and which of them a chart bar reads. The rules are those PyneSys measured
    /// on TradingView (PyneCore t01_lib/t40_security); the scripts are our own. The chart has 25 days of 30 minutes from
    /// Wednesday 3 January 2024 on, around the clock; the run also holds the symbol on 5 and 60 minutes from 1 January and
    /// its days from 1 December, and another symbol. A script says itself which of its claims is not true.
    /// </summary>
    internal static class Requests
    {
        private const string Prologue = """
            claim(string what, bool ok) =>
                if not ok
                    runtime.error(what)
                ok

            """;

        private static readonly (string Name, string Body)[] s_cases =
        {
            // Measured in October 2026: helenananaa/pine-compat-runtime (MIT), docs/evidence, "request" 43 and "window" 44.
            ("an array the expression changes is changed in the chart's script too", """
                values = array.from(10.0)
                f(array<float> v) =>
                    v.set(0, v.get(0) + 5)
                    v.get(0)
                a = request.security(syminfo.tickerid, 'D', f(values))
                claim('the chart has ' + str.tostring(values.get(0)), values.get(0) == 15)
                claim('the request has ' + str.tostring(a), nz(a, 15) == 15)
                """),
            ("two requests change one object one after the other", """
                type Box
                    float x
                b = Box.new(10)
                g() =>
                    b.x += 5
                    b.x
                r = request.security(syminfo.tickerid, timeframe.period, g())
                s = request.security(syminfo.tickerid, timeframe.period, g())
                claim('the first', r == 15)
                claim('the second', s == 20)
                claim('the object', b.x == 20)
                """),
            ("a request changes a var object on every bar", """
                type Box
                    float x
                var b = Box.new(10)
                g() =>
                    b.x += 5
                    b.x
                before = b.x
                r = request.security(syminfo.tickerid, timeframe.period, g())
                claim('before', before == 10 + 5 * bar_index)
                claim('the request', r == 15 + 5 * bar_index)
                claim('the object', b.x == 15 + 5 * bar_index)
                """),
            ("a multiple of the chart's timeframe starts with the chart, whatever feeds there are", """
                n = request.security(syminfo.tickerid, '60', bar_index, lookahead = barmerge.lookahead_on)
                m = request.security(syminfo.tickerid, '240', bar_index, lookahead = barmerge.lookahead_on)
                claim('60 has ' + str.tostring(n), n == math.floor(bar_index / 2))
                claim('240 has ' + str.tostring(m), m == math.floor(bar_index / 8))
                """),
            ("a day has the symbol's history", """
                n = request.security(syminfo.tickerid, 'D', bar_index, lookahead = barmerge.lookahead_on)
                claim('D has ' + str.tostring(n), n == 33 + math.floor(bar_index / 48))
                """),
            ("the closed period arrives with its last chart bar", """
                c = request.security(syminfo.tickerid, '240', close)
                if bar_index % 8 == 7
                    claim('last bar', c == close)
                if bar_index % 8 == 0 and bar_index > 0
                    claim('next bar', c == close[1])
                """),
            ("lookahead_on reads the final close of the period", """
                c = request.security(syminfo.tickerid, 'D', close, lookahead = barmerge.lookahead_on)
                p = request.security(syminfo.tickerid, 'D', close[1], lookahead = barmerge.lookahead_on)
                if timeframe.change('D') and bar_index > 0
                    claim('the day before', c[1] == close[1] and c[48] == close[1])
                    claim('close[1]', p == close[1])
                """),
            ("a call that first runs late reads its context's own bars", """
                tf = input.timeframe('240')
                float x = na
                if bar_index > 1000
                    x := request.security(syminfo.tickerid, tf, bar_index)
                if bar_index == 1001
                    claim(str.tostring(x), x == 124)
                """),
            ("a week that requests the day reads its last day", """
                f() =>
                    request.security(syminfo.tickerid, 'D', time)
                w = request.security(syminfo.tickerid, 'W', f())
                t = request.security(syminfo.tickerid, 'W', time)
                claim(str.tostring((w - t) / 86400000), na(w) or w - t == 6 * 86400000 or barstate.islast)
                """),
            ("a day that requests the week reads the last one closed", """
                f() =>
                    request.security(syminfo.tickerid, 'W', time)
                d = request.security(syminfo.tickerid, 'D', f())
                t = request.security(syminfo.tickerid, 'D', time)
                week = 7 * 86400000
                monday = 1704067200000
                want = monday + math.floor((t + 86400000 - monday) / week) * week - week
                claim(str.tostring(d), na(t) or d == want or barstate.islast)
                """),
            ("a tuple read into fewer names takes the first values", """
                f(x) => [close, open + x, high]
                g() =>
                    request.security('OTHER', '60', f(1))
                [a, b] = request.security('OTHER', '60', f(1))
                [c, d] = g()
                e = request.security('OTHER', '60', close)
                h = request.security('OTHER', '60', open + 1)
                claim('call', a == e and b == h)
                claim('return', c == e and d == h)
                [la, lb] = request.security_lower_tf(syminfo.tickerid, '5', f(1))
                l = request.security_lower_tf(syminfo.tickerid, '5', open + 1)
                claim('arrays', array.size(la) == 6 and array.size(lb) == 6 and array.last(lb) == array.last(l))
                """),
            ("request.security_lower_tf on the chart's own timeframe is an array of one value", """
                a = request.security_lower_tf(syminfo.tickerid, timeframe.period, close)
                claim('one', array.size(a) == 1 and array.get(a, 0) == close)
                """),
            ("a symbol type without corporate actions answers na", """
                claim('earnings', na(request.earnings(syminfo.tickerid)))
                claim('dividends', na(request.dividends(syminfo.tickerid)))
                claim('splits', na(request.splits(syminfo.tickerid, splits.numerator)))
                """),
        };

        private static readonly (string Name, string Body, string Reason)[] s_refused =
        {
            ("request.security_lower_tf() with an expression that changes an array", """
                values = array.from(10.0)
                f(array<float> v) =>
                    v.set(0, v.get(0) + 5)
                    v.get(0)
                a = request.security_lower_tf(syminfo.tickerid, '5', f(values))
                """, "not measured"),
            ("intrabars that reach over the end of a chart bar", "a = request.security_lower_tf(syminfo.tickerid, '20', close)", "reaches over the end"),
            ("a lower timeframe whose bars reach over the end of a chart bar", "a = request.security(syminfo.tickerid, '20', close)", "reaches over the end"),
            ("the dividends of a stock", "a = request.dividends('OTHER')", "request.dividends"),
        };

        public static void Run(Action<string, bool> check)
        {
            foreach (var (name, body) in s_cases)
            {
                string got = Result(body);
                check($"requests: {name}" + (got.Length == 0 ? "" : ": " + got), got.Length == 0);
            }
            foreach (var (name, body, reason) in s_refused)
            {
                string got = Result(body);
                check($"requests: {name} is refused" + (got.Contains(reason, StringComparison.Ordinal) ? "" : ": " + got), got.Contains(reason, StringComparison.Ordinal));
            }
        }

        private static string Result(string body)
        {
            var compiled = PineScriptCompiler.Compile("//@version=6\nindicator('requests')\n" + (Prologue + body).Replace("\r\n", "\n") + "\nplot(1)\n", "requests.pine");
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(3));
            var symbol = new PineSymbol { Ticker = "TEST", Type = "crypto", Timezone = "Etc/UTC", SessionHours = "24x7", MinTick = 0.01 };
            var other = new PineSymbol { Ticker = "OTHER", Timezone = "Etc/UTC", SessionHours = "24x7", MinTick = 0.01 };
            var end = new DateTime(2024, 1, 28);
            var feeds = new PineFeeds();
            feeds.Add(symbol, Bars(new DateTime(2024, 1, 1), end, 5), PineTimeframe.Parse("5"));
            feeds.Add(symbol, Bars(new DateTime(2024, 1, 1), end, 60), PineTimeframe.Parse("60"));
            feeds.Add(symbol, Bars(new DateTime(2023, 12, 1), end, 1440), PineTimeframe.Parse("1D"));
            feeds.Add(other, Bars(new DateTime(2024, 1, 1), end, 30), PineTimeframe.Parse("30"));
            try
            {
                PineRunner.Run(compiled.Factory!, Bars(new DateTime(2024, 1, 3), end, 30), symbol, PineTimeframe.Parse("30"), compiled.Version, feeds: feeds);
                return "";
            }
            catch (Exception e) when (e is PineRunException or PineNotSupportedException)
            {
                return e.Message;
            }
        }

        /// <summary>Bars of one price path, whatever their length.</summary>
        private static PineBars Bars(DateTime from, DateTime to, int minutes)
        {
            static double Price(long minute) => Math.Round(100 + 5 * Math.Sin(minute % 1_000_000 / 700.0) + Math.Sin(minute % 1_000_000 / 47.0), 2);
            var bars = PineBars.Create(16);
            for (var t = from; t < to; t = t.AddMinutes(minutes))
            {
                long minute = (long)(t - DateTime.UnixEpoch).TotalMinutes;
                double open = Price(minute), high = open, low = open;
                for (int m = 1; m <= minutes; m++)
                    (high, low) = (Math.Max(high, Price(minute + m)), Math.Min(low, Price(minute + m)));
                bars.Add(minute * 60000, 0, open, high, low, Price(minute + minutes), minutes);
            }
            return bars;
        }
    }
}
