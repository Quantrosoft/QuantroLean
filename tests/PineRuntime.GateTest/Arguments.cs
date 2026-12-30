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
    /// [ARGUMENTS] What built-ins do with the values they are given: the texts behind the constants extend.* and alert.freq_* and
    /// other texts in their place, undefined points, matrices without rows, prices and equities below zero for a default size,
    /// the order in which arguments are evaluated and arguments in the wrong place. The rules are those measured on
    /// TradingView in October 2026 (helenananaa/pine-compat-runtime, MIT, docs/evidence, "extend" 40, "alert frequency" 39,
    /// "point" 41, "matrix" 46, "fill price" and "equity" 30, "close all" 29, "legacy direction" 28); the scripts are our own.
    /// Each runs over 12 bars and says itself on the last one which of its claims is not true. The limit of a text is the one
    /// of the user manual (Concepts / Strings).
    /// </summary>
    internal static class Arguments
    {
        private const string Percent = "default_qty_type=strategy.percent_of_equity, default_qty_value=";

        // The versions, the declaration, the script and what stops it: "" when it runs to the end.
        private static readonly (string Name, int From, int To, string Declaration, string Body, string Stop)[] s_cases =
        {
            ("the texts of extend.*", 4, 6, "", """
                claim('none', extend.none == 'n' ? 1 : 0, 1)
                claim('right', extend.right == 'r' ? 1 : 0, 1)
                claim('left', extend.left == 'l' ? 1 : 0, 1)
                claim('both', extend.both == 'b' ? 1 : 0, 1)
                """, ""),
            ("the texts of alert.freq_*", 5, 6, "", """
                claim('all', alert.freq_all == 'all' ? 1 : 0, 1)
                claim('once', alert.freq_once_per_bar == 'once_per_bar' ? 1 : 0, 1)
                claim('close', alert.freq_once_per_bar_close == 'once_per_bar_close' ? 1 : 0, 1)
                alert('a', 'once_per_bar')
                """, ""),
            ("a line extended by a text of the chart's bars", 5, 6, "", """
                l = line.new(0, 1, 1, 1, extend=bar_index % 2 == 0 ? 'r' : extend.both)
                l.set_extend('n')
                """, ""),
            ("line.new() with another extend", 5, 6, "", "line.new(0, 1, 1, 1, extend='right')",
                "Invalid value of the 'extend' argument ('right') in the 'line.new' function."),
            ("box.new() with an na extend", 5, 6, "", "string e = na\nbox.new(0, 2, 1, 1, extend=e)",
                "Invalid value of the 'extend' argument ('') in the 'box.new' function."),
            ("line.set_extend() with another text", 5, 6, "", "l = line.new(0, 1, 1, 1)\nl.set_extend('x')",
                "Invalid value of the 'extend' argument ('x') in the 'line.set_extend' function."),
            ("set_extend() of an na box", 5, 6, "", "box b = na\nb.set_extend('x')", ""),
            ("alert() with another frequency", 5, 6, "", "alert('a', 'every')",
                "Invalid value of the 'freq' argument ('every') in the 'alert' function."),
            ("a line from an undefined point", 5, 6, "", "chart.point p = na\nline.new(p, chart.point.now(1), extend='x')",
                "Cannot access the 'index' field of an undefined object. The object is 'na'."),
            ("a label at an undefined point in time", 5, 6, "", "chart.point p = na\nlabel.new(p, 'a', xloc=xloc.bar_time)",
                "Cannot access the 'time' field of an undefined object. The object is 'na'."),
            ("an undefined point set to an na box", 5, 6, "", "chart.point p = na\nbox b = na\nb.set_top_left_point(p)",
                "Cannot access the 'index' field of an undefined object. The object is 'na'."),
            ("a point set to an na box", 5, 6, "", "box b = na\nb.set_top_left_point(chart.point.now(1))", ""),
            ("the copy of an undefined point", 5, 6, "", "chart.point p = na\nq = p.copy()",
                "Cannot access the 'index' field of an undefined object. The object is 'na'."),
            ("the price of an undefined point", 5, 6, "", "chart.point p = na\nplot(p.price)",
                "Cannot access the 'price' field of an undefined object. The object is 'na'."),
            ("a price written to an undefined point", 5, 6, "", """
                chart.point p = na
                p.price := 10
                claim('the point', na(p) ? 1 : 0, 1)
                """, ""),
            ("the columns of a matrix without rows", 5, 6, "", """
                m = matrix.new<float>(0, 3)
                claim('columns', m.columns(), 3)
                claim('rows', m.rows(), 0)
                claim('elements', m.elements_count(), 0)
                """, ""),
            ("constructors given an initial value only", 5, 6, "", """
                claim('array', array.size(array.new<float>(initial_value=1.5)), 0)
                claim('matrix', matrix.rows(matrix.new<float>(initial_value=1.5)), 0)
                """, ""),
            ("the longest text", 5, 6, "", "claim('length', str.length(str.repeat('ab', 20480)), 40960)", ""),
            ("a text that doubles", 5, 6, "", "var t = 'ab'\nfor i = 0 to 40\n    t := t + t",
                "A text put together with '+' would have 65536 characters; a string can have at most 40960."),

            ("a default size in cash", 5, 6, "default_qty_type=strategy.cash, default_qty_value=25", DefaultSizes, ""),
            ("a default size in percent", 5, 6, "initial_capital=100, " + Percent + "25", DefaultSizes, ""),
            ("a default size of a negative equity", 5, 6, Percent + "100, initial_capital=1, margin_long=0, margin_short=0", """
                if bar_index == 0
                    strategy.entry('S', strategy.short, qty=1)
                claim('no price', bar_index == 11 and strategy.equity < 0 and strategy.default_entry_qty(na) == 0 ? 1 : 0, 1)
                """, ""),
            ("strategy.default_entry_qty() with a negative equity", 5, 6, Percent + "100, initial_capital=1, margin_long=0, margin_short=0", """
                if bar_index == 0
                    strategy.entry('S', strategy.short, qty=1)
                plot(bar_index == 5 ? strategy.default_entry_qty(100) : 0)
                """, "equity is less than 0"),
            ("an entry sized by a negative equity", 4, 6, Percent + "100, initial_capital=1, margin_long=0, margin_short=0", """
                if bar_index == 0
                    strategy.entry('S', strategy.short, qty=1)
                if bar_index == 5
                    strategy.entry('L', strategy.long)
                """, "equity is less than 0"),
            ("an entry of its own size with a negative equity", 4, 6, Percent + "100, initial_capital=1, margin_long=0, margin_short=0", """
                if bar_index == 0
                    strategy.entry('S', strategy.short, qty=1)
                if bar_index == 5
                    strategy.entry('L', strategy.long, qty=1)
                claim('closed', strategy.closedtrades, 1)
                """, ""),

            ("the arguments of strategy.close_all() by name", 4, 4, "pyramiding=0", Trace + """
                if bar_index == 0
                    strategy.close_all(alert_message=s(1), comment=s(2), when=b(3))
                claim('order', array.get(a, 0), 321)
                """, ""),
            ("the arguments of strategy.close_all() by position", 4, 4, "pyramiding=0", Trace + """
                if bar_index == 0
                    strategy.close_all(b(1), s(2), s(3))
                claim('order', array.get(a, 0), 123)
                """, ""),
        };

        private const string DefaultSizes = """
            claim('no price', strategy.default_entry_qty(na) == 0 ? 1 : 0, 1)
            claim('price 0', strategy.default_entry_qty(0) == 0 ? 1 : 0, 1)
            claim('price -100', strategy.default_entry_qty(-100) == -0.25 ? 1 : 0, 1)
            claim('price 100', strategy.default_entry_qty(100) == 0.25 ? 1 : 0, 1)
            """;

        private const string Trace = """
            var a = array.new_int(1, 0)
            b(x) =>
                array.set(a, 0, array.get(a, 0) * 10 + x)
                false
            s(x) =>
                array.set(a, 0, array.get(a, 0) * 10 + x)
                tostring(x)

            """;

        // Scripts TradingView does not compile.
        private static readonly (string Name, int From, int To, string Body)[] s_errors =
        {
            ("an argument by position after one by name", 1, 6, "plot(title='a', close)"),
            ("array.from() of nothing", 5, 6, "a = array.from()"),
        };

        public static void Run(Action<string, bool> check)
        {
            // The price doubles on the second bar, so that a short position of that size eats the capital.
            var bars = PineBars.Create(12);
            for (int i = 0; i < 12; i++)
                bars.Add((long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds + i * 3600000L, 0, i < 2 ? 100 : 200, i < 1 ? 100 : 200, 100, i < 1 ? 100 : 200, 10);

            foreach (var (name, from, to, declaration, body, stop) in s_cases)
                for (int version = from; version <= to; version++)
                {
                    string got = Result(declaration, body, bars, version, out _);
                    bool ok = stop.Length == 0 ? got.Length == 0 : got == stop;
                    check($"arguments: {name}, v{version}" + (ok ? "" : ": " + (got.Length == 0 ? "runs" : got)), ok);
                }
            foreach (var (name, from, to, body) in s_errors)
                for (int version = from; version <= to; version++)
                {
                    string got = Result("", body, bars, version, out bool compiles);
                    check($"arguments: {name} does not compile, v{version}" + (compiles ? ": " + got : ""), !compiles);
                }
            // Up to v3 the directions are no bools: other than as the direction of an order they are refused.
            for (int version = 1; version <= 3; version++)
            {
                Result("pyramiding=0", "x = strategy.long == true ? 1 : 0", bars, version, out bool compiles);
                check($"arguments: strategy.long compared with true is refused, v{version}", !compiles);
                string got = Result("pyramiding=0", "d = close > open\nstrategy.entry(\"L\", d ? strategy.long : strategy.short, qty=1)", bars, version, out _);
                check($"arguments: a direction chosen by a condition, v{version}" + (got.Length == 0 ? "" : ": " + got), got.Length == 0);
            }
        }

        /// <summary>Why a script does not compile or what it stops with, "" when it runs.</summary>
        private static string Result(string declaration, string body, PineBars bars, int version, out bool compiles)
        {
            string kind = declaration.Length > 0 ? "strategy" : version >= 5 ? "indicator" : "study";
            string prologue = version < 4 ? "" : """
                claim(string what, int got, int expected) =>
                    if barstate.islast and got != expected
                        runtime.error(what + ': ' + str.tostring(got) + ' instead of ' + str.tostring(expected))
                    got

                """;
            if (version == 4)
                prologue = """
                    claim(what, got, expected) =>
                        x = array.new_int(1, 0)
                        if barstate.islast and got != expected
                            array.get(x, 1)
                        got

                    """;
            var compiled = PineScriptCompiler.Compile($"//@version={version}\n{kind}(\"arguments\"{(declaration.Length > 0 ? ", " + declaration : "")})\n"
                + (prologue + body).Replace("\r\n", "\n") + "\nplot(1)\n", "arguments.pine");
            compiles = compiled.Success;
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(3));
            try
            {
                PineRunner.Run(compiled.Factory!, bars, new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01, MinContract = 0.01 },
                    PineTimeframe.Parse("60"), compiled.Version);
                return "";
            }
            catch (PineRunException e)
            {
                return e.InnerException!.Message;
            }
            catch (PineNotSupportedException e)
            {
                return "refused: " + e.Message;
            }
        }
    }
}
