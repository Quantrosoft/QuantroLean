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
    /// [STOPS] Scripts TradingView stops with a runtime error: the bar and the text must be TradingView's, and a value right
    /// inside the limit must run. The limits, the bars and the texts are facts read off Tealstreet/tealscript-oracle (scripts run on
    /// TradingView in October 2026, with the error each one ended in); the scripts here are our own.
    /// </summary>
    internal static class Stops
    {
        private const string Back = "The script attempts to reference historical data that is too far from the current bar (", BackEnd = " bars back). The history-referencing length for the expression must be a value between 0 and 10000.";
        private const string Future = "Objects positioned using xloc.bar_index cannot be drawn further than 500 bars into the future.";
        private const string Historical = "Cannot modify the elements of a historical array or any slices of that array. Instead of modifying an array referenced by an ID retrieved with the `[]` operator, create a shallow copy of the array with `array.copy()`, then modify the copy or a slice of that copy.";

        /// <summary>The number of bars of a run; the last one is Bars - 1.</summary>
        private const int Bars = 10010;

        private static string Range(string name, string value, string function, string range) => $"Invalid value of the '{name}' argument ({value}) in the '{function}' function. It must be {range}.";

        // version, script, bar, text; no text = the script runs to the end
        private static readonly (int Version, string Script, int Bar, string? Text)[] s_cases =
        {
            (6, "plot(close[bar_index == 3 ? -1 : 0])", 3, Back + "-1" + BackEnd),
            (5, "plot(ta.sma(close, 2)[bar_index == 3 ? -1 : 0])", 3, Back + "-1" + BackEnd),
            (6, "x = close * 2\nplot(x[int(bar_index == 2 ? -1.1 : 0)])", 2, Back + "-1" + BackEnd),
            (6, "plot(close[int(1e20)])", 0, Back + "2147483647" + BackEnd),
            (6, "plot(close[10001])", 0, Back + "10001" + BackEnd),
            (6, "plot(close[10000])", 0, null),
            (6, "plot(close[int(na)])", 0, null),
            (6, "line.new(bar_index, 1, bar_index + 501, 2)", Bars - 1, Future),
            (6, "line.new(bar_index, 1, bar_index + 500, 2)", 0, null),
            (6, "label.new(last_bar_index + 501, 1)", 0, Future),
            (6, "var b = box.new(0, 2, 1, 1)\nif bar_index == 7\n    b.set_right(last_bar_index + 501)", 7, Future),
            (6, "box.new(0, 5, 1, 1)", 10001, "Bar index value of the `left` argument (0) in `box.new()` is too far from the current bar index. Try using `time` instead."),
            (6, "label.new(int(na), 1)\nline.new(time + 1000 * 3600000, 1, time, 2, xloc.bar_time)", 0, null),
            (6, "plot(ta.percentile_nearest_rank(close, 5, 101))", 0, Range("percentage", "101", "percentile_nearest_rank", "in the range [0..100]")),
            (6, "plot(ta.percentile_linear_interpolation(close, 5, -1))", 0, Range("percentage", "-1", "percentile_linear_interpolation", "in the range [0..100]")),
            (6, "plot(array.percentile_nearest_rank(array.from(1.0, 2.0), bar_index == 4 ? -1 : 100))", 4, Range("percentage", "-1", "array.percentile_nearest_rank", "in the range [0..100]")),
            (6, "plot(array.percentile_linear_interpolation(array.from(1.0, 2.0), bar_index == 3 ? 101 : 0))", 3, Range("percentage", "101", "array.percentile_linear_interpolation", "in the range [0..100]")),
            (6, "if bar_index == 2\n    table.new(position.top_right, -1, 1)", 2, Range("columns", "-1", "table.new", ">= 0")),
            (6, "var t = table.new(position.top_right, 0, 1)\nt.cell(0, 0, \"\")", 0, "Column 0 is out of table bounds, number of columns is 0."),
            (6, "var t = table.new(position.top_right, 2, 2)\nif bar_index == 5\n    t.merge_cells(1, 1, 0, 0)", 5, "Start cell in [1, 1] cannot be below or to the right of the end cell [0, 0]."),
            (6, "l = label.new(bar_index, 1)\nl.set_size(-1)", 0, Range("size", "-1", "label.set_size", ">= 0")),
            (6, "s = str.repeat(\"a\", bar_index == 1 ? -1 : 1)", 1, "Invalid value of the 'repeat' parameter '-1' in the 'str.repeat' function. It must be >= 0."),
            (6, "s = str.format(bar_index == 2 ? \"{0\" : \"{0}\", 1)", 2, "Unmatched braces in the pattern."),
            (6, "s = str.format(\"{0,number,#}\", array.from(1, 2))", 0, "Cannot format given Object as a Number"),
            (5, "plot(array.get(array.from(1, 2), bar_index == 1 ? -1 : 0))", 1, "In 'array.get()' function. Index -1 is out of bounds, array size is 2."),
            (6, "plot(array.get(array.from(1, 2), -1))", 0, null),
            (6, "plot(array.covariance(array.from(1.0, 2.0), array.from(1.0)))", 0, "The sizes of the `id1` and `id2` arrays must be equal."),
            (6, "p = ta.pivot_point_levels(\"X\", true)", 0, "Invalid argument 'X' for 'type' in the 'ta.pivot_point_levels' function. Possible values: ['Camarilla', 'Traditional', 'DM', 'Classic', 'Fibonacci', 'Woodie']"),
            (6, "a = array.from(bar_index, 2, 3)\nb = a[1]\nif bar_index == 1\n    c = b.slice(0, 2)\n    c.set(0, 9)", 1, Historical),
            (6, "a = array.from(bar_index, 2, 3)\nb = a[1]\nif bar_index > 0\n    c = b.copy().slice(0, 2)\n    c.set(0, 9)", 0, null),
            (6, "plot(time(\"\", bar_index == 3 ? -501 : 0))", 3, Range("bars_back", "-501", "time", "in the range [-500..5000]")),
            (6, "plot(time(\"\", bar_index))", 5001, Range("bars_back", "5001", "time", "in the range [-500..5000]")),
            (6, "if time(\"\", 3) != time[3] or time(\"\", -2) != time + 2 * 3600000 or time(\"D\", 30) != time(\"D\")[30] or time_close(\"\", 1) != time_close[1] or na(time(\"\", 40)) != (bar_index < 40)\n    runtime.error(\"FAILED\")", 0, null),
        };

        public static void Run(Action<string, bool> check)
        {
            var hours = PineBars.Create(Bars);
            long t0 = (long)(new DateTime(2024, 1, 1) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0; i < Bars; i++)
                hours.Add(t0 + i * 3600000L, 0, 100 + i % 7, 109, 99, 100 + (i + 1) % 7, 10);
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
            foreach (var (version, script, bar, text) in s_cases)
            {
                string name = $"v{version} {script.Replace("\n", " / ")}: " + (text is null ? "runs" : $"stops on bar {bar}");
                var compiled = PineScriptCompiler.Compile($"//@version={version}\nindicator(\"stop\")\n{script}\nplot(1)\n", "stop.pine");
                if (!compiled.Success)
                {
                    check(name + " (does not compile)", false);
                    continue;
                }
                string outcome = "";
                try
                {
                    PineRunner.Run(compiled.Factory!, hours, symbol, PineTimeframe.Parse("60"), compiled.Version);
                }
                catch (Exception e)
                {
                    outcome = e.Message;
                }
                bool ok = outcome == (text is null ? "" : $"Error on bar {bar}: {text}");
                check(ok ? name : $"{name}, but got: {outcome}", ok);
            }
        }
    }
}
