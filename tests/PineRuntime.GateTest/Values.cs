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
    /// [VALUES] Results of single calls on strings, arrays, slices and matrices at the edges of their arguments: na, out of
    /// range, empty, duplicates. The rules are those PyneSys measured on TradingView (PyneCore t01_lib/t05_string,
    /// t06_array, t08_matrix); the scripts are our own. A case is the body of a function whose last line is the text the
    /// function gives; the cases of the second list have to stop the script.
    /// </summary>
    internal static class Values
    {
        private const string A = "a = array.from(10, 20, 30, 40)\n";

        private static readonly (string Body, string Expected)[] s_values =
        {
            // the pattern of str.format(): quotes, braces, missing arguments, styles
            ("str.format(\"'{'0'}' '{0}'{0}'{0}' it''s '{'''}'\", 1)", "{0} {0}1{0} it's {'}"),
            ("str.format(\"{0} 'open {0}\", 1)", "1 open {0}"),
            ("str.format(\"x'\", 1)", "x"),
            ("str.format(\"{0}|{1}|a}\", \"a'b\")", "a'b|{1}|a}"),
            ("str.format(\"'{'\\\"p\\\": {0,number,#.##}, '\\\"{{t}}\\\"}'\", 1.234)", "{\"p\": 1.23, \"{{t}}\"}"),
            ("str.format(\"{0,NUMBER,#.#}|{0, number, integer}|{0, number, #.#}|{0,number,#.# }|{0,number,'#'.##}\", 1.234)", "1.2|1| 1.2|1.2 |#1.23"),
            ("str.format(\"{0, number, currency}|{1, number, percent}\", 1340000, 0.1)", "$1,340,000.00|10%"),
            ("str.format(\"{0} {1} {2} {3}\", 1, 2.5, true, \"s\")", "1 2.5 true s"),
            ("str.format(\"{0} {1} {2} {3}\", array.from(1.5, 2.5), array.from(\"a\", \"b\"), array.new<float>(0), array.new<float>(1))", "[1.5, 2.5] [a, b] [] [NaN]"),

            // positions in a string
            ("str.format(\"{0}|{1}|{2}|{3}\", str.substring(\"hello\", na), str.substring(\"hello\", 3, na), str.substring(\"hello\", na, na), str.repeat(\"a\", na))", "hello|lo|hello|"),
            ("str.replace(\"aXbXcXd\", \"X\", \"-\", 1) + \" \" + str.replace(\"aXbXcXd\", \"X\", \"-\", 3) + \" \" + str.replace(\"aXb\", \"X\", \"-\", na)", "aXb-cXd aXbXcXd a-b"),
            ("str.replace(\"aaaa\", \"aa\", \"-\", 0) + \" \" + str.replace(\"aaaa\", \"aa\", \"-\", 1) + \" \" + str.replace(\"aaaa\", \"aa\", \"-\", 2) + \" \" + str.replace(\"aaaa\", \"aa\", \"-\", 3)", "-aa a-a aa- aaaa"),
            ("str.replace(\"abc\", \"\", \"-\", 0) + \" \" + str.replace(\"abc\", \"\", \"-\", 2) + \" \" + str.replace(\"abc\", \"\", \"-\", 3) + \" \" + str.replace(\"abc\", \"\", \"-\", 4)", "-abc ab-c abc- abc-"),

            // the na string is ""
            ("string s = na\nstr.format(\"{0}|{1}|{2}|{3}|{4}\", s, \"x\" + s + \"y\", str.length(s), na(\"\"), s == \"\")", "|xy|0|true|true"),
            ("string s = na\na = array.from(\"b\", \"a\", s)\narray.sort(a)\narray.join(a, \",\") + \"|\" + array.join(array.from(\"a\", \"b\"), s)", ",a,b|ab"),
            ("string s = na\nm = map.new<string, int>()\nm.put(s, 5)\nstr.format(\"{0} {1} {2} {3}\", m.get(\"\"), m.contains(s), m.remove(s), m.size())", "5 true 5 0"),
            ("string s = na\na = array.from(\"a\", s)\nb = array.from(\"b\", s, \"a\")\narray.sort(b, order.descending)\nstr.tostring(a) + str.format(\"{0}{1}{2}\", a, b, array.sort_indices(array.from(\"b\", \"a\", s)))", "[a, ][a, ][b, a, ][2, 1, 0]"),
            ("string s = na\nstr.replace(\"abc\", s, \"-\")", "-abc"),

            // indexes of an array
            (A + "str.format(\"{0} {1} {2}\", array.get(a, -1), array.get(a, -4), array.remove(a, -1))", "40 10 40"),
            (A + "array.insert(a, 4, 77)\narray.insert(a, -1, 66)\narray.insert(a, -6, 55)\nstr.tostring(a)", "[55, 10, 20, 30, 40, 66, 77]"),
            (A + "array.fill(a, 5, 3, 1)\nstr.tostring(a)", "[10, 20, 30, 40]"),
            (A + "array.fill(a, 5, na, 2)\narray.fill(a, 6, 3, na)\nstr.tostring(a)", "[5, 5, 30, 6]"),
            (A + "str.format(\"{0} {1} {2}\", array.percentrank(a, na), array.max(a, na), array.min(a, na))", "0 40 10"),
            ("a = array.new<int>()\narray.set(a, na, 1)\nx = array.remove(a, na)\ny = array.get(a, na)\narray.insert(a, na, 7)\nstr.format(\"{0} {1} {2}\", x, y, a)", "NaN NaN [7]"),
            ("a = array.new<bool>()\nstr.format(\"{0} {1} {2}\", array.every(a), array.some(a), array.includes(a, true))", "false false false"),

            // order and search
            ("a = array.from(30.0, 20.0, 10.0, na)\nb = array.copy(a)\narray.sort(a)\narray.sort(b, order.descending)\nstr.format(\"{0} {1}\", a, b)", "[10.0, 20.0, 30.0, NaN] [NaN, 30.0, 20.0, 10.0]"),
            ("str.format(\"{0} {1} {2}\", array.sort_indices(array.from(30.0, 20.0, 10.0, na)), array.sort_indices(array.from(30.0, 20.0, 10.0, na), order.descending), array.sort_indices(array.from(na, na, 5.0, 1.0)))", "[2, 1, 0, 3] [3, 0, 1, 2] [3, 2, 0, 1]"),
            ("a = array.from(10, 20, 20, 20, 30, 40)\ns = \"\"\nfor v in array.from(5, 10, 15, 20, 25, 30, 40, 45)\n    s += str.format(\"{0},{1},{2} \", array.binary_search(a, v), array.binary_search_leftmost(a, v), array.binary_search_rightmost(a, v))\ns",
                "-1,0,0 0,0,0 -1,0,1 2,1,3 -1,3,4 4,4,4 5,5,5 -1,5,6 "),
            ("a = array.from(100.0, 101.0, 100.0, 102.0)\nstr.format(\"{0} {1} {2} {3} {4}\", array.indexof(a, 100.000000000001), array.lastindexof(a, 100.000000000001), array.lastindexof(a, 100.00000001), array.includes(a, 100.000000000001), array.binary_search(array.from(100.0, 101.0, 102.0), 100.000000000001))", "0 2 -1 true -1"),

            // statistics with na among the elements
            ("a = array.from(1.0, na, 3.0, 5.0)\nstr.format(\"{0} {1} {2} {3} {4} {5}\", array.avg(a), array.sum(a), array.min(a), array.max(a), array.range(a), array.median(a))", "3 9 1 5 4 3"),
            ("a = array.from(1.0, na, 3.0, 5.0)\nstr.tostring(array.variance(a)) + \" \" + str.tostring(array.variance(a, false)) + \" \" + str.tostring(array.stdev(a)) + \" \" + str.tostring(array.stdev(a, false))", "2.6666666667 4 1.6329931619 2"),
            ("a = array.new<float>(3)\nstr.format(\"{0} {1} {2}\", array.avg(a), array.sum(a), array.min(a))", "NaN NaN NaN"),
            ("a = array.standardize(array.from(1.0, 2.0, 3.0, na))\nstr.format(\"{0} {1} {2} {3}\", array.get(a, 0) == -1.2247448713915887, array.get(a, 1), array.get(a, 2) == 1.2247448713915887, array.get(a, 3))", "true 0 true NaN"),
            ("str.format(\"{0} {1} {2}\", array.standardize(array.from(5.0, 5.0)), array.standardize(array.new<float>(2)), array.standardize(array.new<float>(0)))", "[1.0, 1.0] [NaN, NaN] []"),
            ("a = array.standardize(array.from(1, 2, 6, 7, 8, 9, 10, 11))\nstr.tostring(array.get(a, 0) == -1.7002089231955175 and array.get(a, 7) == 1.2566761606227739)", "true"),
            ("str.tostring(array.percentrank(array.from(7.0), 0))", "NaN"),

            // a slice is a window on its array: what is written through it is written there, and its size follows its own calls
            (A + "s = array.slice(a, 0, 2)\nx = array.remove(s, 0)\nstr.format(\"{0} {1} {2}\", x, a, s)", "10 [20, 30, 40] [20]"),
            (A + "s = array.slice(a, 0, 2)\nx = array.pop(s)\nstr.format(\"{0} {1} {2}\", x, a, s)", "20 [10, 30, 40] [10]"),
            (A + "s = array.slice(a, 0, 2)\narray.clear(s)\nstr.format(\"{0} {1}\", a, array.size(s))", "[30, 40] 0"),
            (A + "s = array.slice(a, 0, 2)\narray.push(s, 99)\nstr.format(\"{0} {1}\", a, s)", "[10, 20, 99, 30, 40] [10, 20, 99]"),
            (A + "s = array.slice(a, 0, 2)\narray.remove(a, 0)\nstr.tostring(s)", "[20, 30]"),
            (A + "s = array.slice(a, 1, 3)\narray.unshift(a, 99)\nstr.tostring(s)", "[10, 20]"),
            (A + "f = array.slice(a, 0, 2)\nb = array.slice(a, 2, 4)\narray.push(f, 99)\nstr.format(\"{0} {1}\", f, b)", "[10, 20, 99] [99, 30]"),
            (A + "b = array.slice(a, 2, 4)\narray.remove(a, 0)\nn = array.size(b)\narray.push(a, 77)\nstr.format(\"{0} {1}\", n, b)", "1 [40, 77]"),
            (A + "f = array.slice(a, 0, 2)\nb = array.slice(a, 2, 4)\narray.clear(f)\nn = array.size(b)\narray.push(a, 77)\narray.push(a, 88)\nstr.format(\"{0} {1}\", n, b)", "0 [77, 88]"),
            (A + "m = array.slice(a, 0, 3)\ni = array.slice(m, 0, 2)\narray.push(i, 99)\nstr.format(\"{0} {1} {2}\", a, m, i)", "[10, 20, 99, 30, 40] [10, 20, 99, 30] [10, 20, 99]"),
            (A + "array.set(array.slice(a, 1, 3), -1, 99)\narray.fill(array.slice(a, 0, 2), 5)\nstr.tostring(a)", "[5, 5, 99, 40]"),
            ("a = array.from(40, 10, 30, 20)\narray.sort(array.slice(a, 0, 3))\nx = str.tostring(a)\narray.reverse(array.slice(a, 0, 2))\nx + \" \" + str.tostring(a)", "[10, 30, 40, 20] [30, 10, 40, 20]"),
            (A + "array.concat(array.slice(a, 0, 2), array.from(7, 8))\nstr.tostring(a)", "[10, 20, 7, 8, 30, 40]"),

            // an na index of a matrix
            ("m = matrix.new<float>(2, 2, 7)\nmatrix.set(m, na, 0, 5)\nmatrix.set(m, 0, na, 5)\nstr.format(\"{0} {1} {2} {3} {4}\", matrix.get(m, na, 0), matrix.get(m, 0, na), na(matrix.row(m, na)), na(matrix.col(m, na)), matrix.avg(m))", "NaN NaN true true 7"),
        };

        // Calls that stop the script.
        private static readonly string[] s_stops =
        {
            "str.format(\"a{\", 1)",
            "str.format(\"{{0}}\", 1)",
            "str.format(\"{0 ,number,#.#}\", 1.2)",
            A + "str.tostring(array.get(a, -5))",
            A + "str.tostring(array.get(a, 4))",
            A + "array.insert(a, 5, 1)\nstr.tostring(a)",
            A + "array.insert(a, -5, 1)\nstr.tostring(a)",
            A + "array.fill(a, 5, 0, 99)\nstr.tostring(a)",
            A + "array.fill(a, 5, na, -1)\nstr.tostring(a)",
            A + "array.fill(a, 5, -2)\nstr.tostring(a)",
            A + "array.fill(a, 5, 4, 4)\nstr.tostring(a)",
            "a = array.new<int>()\narray.fill(a, 5)\nstr.tostring(a)",
            "a = array.new<int>()\narray.insert(a, 1, 5)\nstr.tostring(a)",
            A + "str.tostring(array.percentrank(a, -1))",
            A + "str.tostring(array.percentile_nearest_rank(a, 101))",
            A + "str.tostring(array.get(array.slice(a, 1, 3), -3))",
            "m = matrix.new<float>(2, 2, 7)\nstr.tostring(matrix.get(m, 2, 0))",
            "m = matrix.new<float>(2, 2, 7)\nstr.tostring(matrix.get(m, -1, 0))",
        };

        public static void Run(Action<string, bool> check)
        {
            var hours = PineBars.Create(1);
            hours.Add((long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds, 0, 100, 101, 99, 100, 10);
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };

            var logs = new List<string>();
            string failure = Execute(s_values.Select(v => v.Body), hours, symbol, logs);
            if (failure.Length > 0)    // one stops all of them: each alone shows which
            {
                var alone = new List<string>();
                foreach (var (body, _) in s_values)
                {
                    string why = Execute(new[] { body }, hours, symbol, logs);
                    alone.Add(why.Length > 0 ? "] [info] " + why : logs[0]);
                }
                logs = alone;
            }
            check(failure.Length == 0 ? "values: the script runs" : "values: " + failure, failure.Length == 0);
            for (int i = 0; i < s_values.Length; i++)
            {
                string got = i < logs.Count ? logs[i].Substring(logs[i].IndexOf("] [info] ", StringComparison.Ordinal) + 9) : "nothing";
                bool ok = got == s_values[i].Expected;
                string name = s_values[i].Body.Replace("\n", "; ");
                check($"values: {name} is {s_values[i].Expected}" + (ok ? "" : ", got " + got), ok);
            }
            foreach (string body in s_stops)
            {
                string stopped = Execute(new[] { body }, hours, symbol, logs);
                bool ok = stopped.Length > 0 && !stopped.StartsWith("does not compile", StringComparison.Ordinal);
                check($"values: {body.Replace("\n", "; ")} stops" + (ok ? "" : ", got " + (stopped.Length > 0 ? stopped : logs[0])), ok);
            }
        }

        // Runs a script that logs the text of every function; why it does not compile or stops ("" when it runs).
        private static string Execute(IEnumerable<string> bodies, PineBars bars, PineSymbol symbol, List<string> logs)
        {
            var script = new StringBuilder("//@version=6\nindicator(\"values\")\n");
            var calls = new StringBuilder("if barstate.islast\n");
            int n = 0;
            foreach (string body in bodies)
            {
                script.Append("case").Append(n).Append("() =>\n    ").Append(body.Replace("\n", "\n    ")).Append('\n');
                calls.Append("    log.info(\"{0}\", case").Append(n++).Append("())\n");
            }
            var compiled = PineScriptCompiler.Compile(script.ToString() + calls, "values.pine");
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(5));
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
