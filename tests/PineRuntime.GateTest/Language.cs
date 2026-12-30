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
    /// [LANGUAGE] What an expression is and which overload a call takes, what na does in objects, maps, text and history
    /// offsets, loops with fractions, the tolerance of the comparisons, and what TradingView does not compile or stops on. The
    /// rules are those PyneSys measured on TradingView (PyneCore t00_pynecore, t01_lib/t05_string, t11_na_semantics,
    /// t12_dispatch and t30_lowering), for the `if` with a constant condition helenananaa/pine-compat-runtime (MIT, docs/evidence,
    /// "constant bool" 32, 34 and 35); the scripts are our own. A script says itself which of its claims is not true.
    /// </summary>
    internal static class Language
    {
        // d is 1.75: a division of two ints that are not constants is an int to the compiler and keeps its fraction.
        private const string Prologue = """
            claim(string what, bool ok) =>
                if not ok
                    runtime.error(what)
                ok
            R = input.int(14)
            z = bar_index >= 0 ? 0 : 1
            d = (R + z) / 8
            string noText = na

            """;

        private const string FloatFirst = "f(float x) => 'float'\nf(int x) => 'int'\n";
        private const string IntFirst = "f(int x) => 'int'\nf(float x) => 'float'\n";

        private static readonly (string Expression, string Type)[] s_types =
        {
            ("5", "int"), ("bar_index", "int"), ("close", "float"), ("int(na)", "int"), ("float(na)", "float"), ("d", "int"),
            ("d * 100", "int"), ("d + 1", "int"), ("d / 2", "int"), ("d % 2", "int"), ("-d", "int"), ("d * 1.0", "float"), ("d + 0.5", "float"),
            ("math.max(d, 1)", "int"), ("math.max(d, 1.0)", "float"), ("math.abs(d)", "int"), ("math.floor(d)", "int"), ("math.sqrt(d)", "float"),
            ("math.round(d)", "int"), ("math.round(d, 2)", "float"), ("math.sign(bar_index)", "float"), ("d > 1 ? d : R", "int"),
            ("d > 1 ? d : 1.0", "float"), ("nz(d)", "int"), ("nz(R)", "int"), ("nz(R, 2)", "int"), ("d[1]", "int"),
            ("ta.change(bar_index)", "int"), ("array.avg(array.from(1, 2))", "int"), ("array.sum(array.from(1, 2))", "int"),
            ("array.median(array.from(1, 2))", "int"), ("array.percentile_linear_interpolation(array.from(1, 2), 50)", "int"),
            ("array.covariance(array.from(1, 2), array.from(1, 2))", "float"),
        };

        private static readonly (string Name, string Body)[] s_runs =
        {
            ("f(na) takes the first overload declared, the float one", FloatFirst + "claim('f(na)', f(na) == 'float')"),
            ("f(na) takes the first overload declared, the int one", IntFirst + "claim('f(na)', f(na) == 'int')"),
            ("an overload of arrays goes by the elements' type, also of an na array", """
                f(array<float> x) => 'float'
                f(array<int> x) => 'int'
                array<int> noInts = na
                array<float> noFloats = na
                claim('int', f(array.from(1, 2)) == 'int')
                claim('float', f(array.from(1.5, 2)) == 'float')
                claim('na int', f(noInts) == 'int')
                claim('na float', f(noFloats) == 'float')
                """),
            ("an overload of matrices goes by the elements' type", """
                f(matrix<float> x) => 'float'
                f(matrix<int> x) => 'int'
                matrix<int> none = na
                claim('int', f(matrix.new<int>(1, 1, 1)) == 'int')
                claim('float', f(matrix.new<float>(1, 1, 1)) == 'float')
                claim('na int', f(none) == 'int')
                """),
            ("an int and an array of ints go where a float and an array of floats are expected", """
                f(float x) => 'float'
                g(array<float> x) => 'float'
                array<int> none = na
                claim('f(int)', f(5) == 'float')
                claim('g(array<int>)', g(array.from(1, 2)) == 'float')
                claim('g(na array<int>)', g(none) == 'float')
                """),
            ("floats or ints by ?: are a collection of floats", """
                a = close > open ? array.from(1.5, 2.5) : array.from(1, 2)
                claim('float', str.format('{0}', array.from(a.get(0))) == (close > open ? '[1.5]' : '[1.0]'))
                """),
            ("int = -na, and input() by its default value", """
                int e = -na
                claim('na', na(e))
                int g = input(14)
                float h = input(1.5)
                bool i = input(true)
                string j = input("x")
                claim("input", g == 14 and h == 1.5 and i and j == "x")
                int a = ta.change(bar_index)
                bool c = ta.change(close > open)
                """),
            ("na is a key of a map", """
                m = map.new<string, float>()
                m.put(noText, 5)
                claim("text", m.get(noText) == 5 and m.contains(noText) and m.size() == 1)
                mi = map.new<int, float>()
                int none = na
                mi.put(none, 7)
                claim("int", mi.get(none) == 7 and mi.size() == 1)
                """),
            ("high[na] is high", "int none = na\nclaim('high[na]', high[none] == high)"),
            ("a method of an na object runs, an na drawing answers na", """
                type T
                    float v = 3
                method alone(T this) => na(this) ? 1 : 0
                T t = na
                claim("method", t.alone() == 1)
                line l = na
                claim("drawing", na(l.get_x1()) and na(line.get_price(l, bar_index)))
                """),
            ("objects and chart points are equal only to themselves", """
                type P
                    float x
                    int y = 1
                c = P.new(1.0, 1)
                e = P.new(1.0, 1)
                a = array.from(c)
                claim("same", a.includes(c) and a.indexof(c) == 0)
                claim("other", not a.includes(e) and a.indexof(e) == -1 and a.lastindexof(e) == -1 and not a.includes(c.copy()))
                p = chart.point.from_index(5, 1.0)
                q = chart.point.from_index(5, 1.0)
                b = array.from(p)
                claim("point", b.includes(p) and not b.includes(q) and not b.includes(chart.point.copy(p)) and b.indexof(q) == -1)
                """),
            ("loops over fractions, and one instance of a function in a loop", """
                s = ''
                for i = 1.0 + z to 0.1 by 0.3
                    s += str.tostring(i, '#.###') + ' '
                claim('float loop ' + s, s == '1 0.7 0.4 0.1 ')
                s := ''
                for i = R / 8 to R / 4
                    s += str.tostring(i) + ' '
                claim('fraction loop ' + s, s == '1.75 2.75 ')
                count() =>
                    var int n = 0
                    n += 1
                    n
                k = 0
                for i = 1 to 3
                    k := count()
                claim('one instance', k == 3 * (bar_index + 1))
                """),
            ("the history of an expression in a branch not taken goes on", """
                bool gate = bar_index % 2 == 0
                x = gate ? (bar_index * 1.0)[1] : 0.0
                claim('?:', bar_index == 0 or not gate or x == bar_index - 1)
                bool y = gate and (bar_index * 1.0)[1] == bar_index - 1
                claim('and', bar_index == 0 or not gate or y)
                r = 0
                if bar_index % 3 == 0
                    r := 1
                else if (bar_index * 1.0)[1] == bar_index - 1
                    r := 2
                claim('else if', bar_index % 3 == 0 or r == 2)
                r := 0
                if bar_index % 3 == 0
                    r := 1
                else
                    if (bar_index * 1.0)[1] == bar_index - 1
                        r := 2
                claim('if in else', bar_index % 3 == 0 or bar_index < 3 or r == (bar_index % 3 == 2 ? 2 : 0))
                """),
            ("an infinity is na and has an order", """
                inf = 1 / (z + 0.0)
                claim('order', inf > 40 and -inf < 40)
                claim('na', na(inf) and nz(inf, -5) == -5)
                claim('equal', not (inf == inf) and not (inf != inf))
                claim('negative zero', -1 / inf * 1.0 == 0 and 1 / ((z - 6.0) % 3) < 0)
                """),
            ("numbers are equal up to 1e-10, and so is a series for bool()", """
                a = z + 0.0
                claim('5e-11', not (a < a + 5e-11) and a <= a + 5e-11 and a >= a + 5e-11 and a == a + 5e-11)
                claim('2e-10', a < a + 2e-10 and not (a >= a + 2e-10) and a != a + 2e-10)
                claim('1e-10', a == a + 1e-10 and not (a < a + 1e-10))
                claim('bool', not bool(a + 1e-10) and bool(a + 2e-10) and bool(1e-10) and bool(1 / a) and not bool(a / a))
                """),
            ("the remainder has the sign of the dividend", """
                claim('int', (z - 7) % 3 == -1 and (z + 7) % -3 == 1 and (z + 1e17) % 3 == 1)
                claim('float', (z - 7.5) % 2 == -1.5 and (z + 7) % 3.5 == 0 and (z - 5.25) % 0.5 == -0.25 and 14 / 8 % 1 == 0.75 and na((z + 5) % 0))
                """),
            ("the parts of a symbol's name", """
                claim('full', syminfo.ticker("BINANCE:ETHUSDT") == 'ETHUSDT' and syminfo.prefix("BINANCE:ETHUSDT") == 'BINANCE')
                claim('no exchange', syminfo.ticker("ETHUSDT") == '' and syminfo.prefix("ETHUSDT") == '')
                h = ticker.heikinashi("BINANCE:ETHUSDT")
                claim('chart type', syminfo.ticker(h) == 'ETHUSDT' and syminfo.prefix(h) == 'BINANCE')
                s = "BINANCE:ETHUSDT/BINANCE:BTCUSDT"
                claim('spread', syminfo.ticker(s) == 'ETHUSDT/BINANCE:BTCUSDT' and syminfo.prefix(s) == 'BINANCE')
                """),
            ("an na text is empty text", """
                claim('ticker', ticker.new(noText, noText) == ':' and ticker.standard(noText) == '' and ticker.modify(noText) == '' and ticker.inherit(noText, noText) == '')
                l = label.new(bar_index, close, na, tooltip = na)
                claim('label', label.get_text(l) == '')
                label.set_text(l, na)
                claim('set_text', label.get_text(l) == '')
                claim('join', array.join(array.from('a', 'b'), na) == 'ab')
                claim('text', str.tostring(noText) == '' and str.format('{0}', noText) == '' and 'x' + noText + 'y' == 'xy' and str.length(noText) == 0)
                claim('arrays', str.tostring(array.from('a', noText)) == '[a, ]' and str.tostring(matrix.new<string>(1, 1)) == '[]')
                claim('na', na(noText) and na('') and na(noText + noText) and na(str.lower(noText)) and na(str.substring('abc', 1, 1)))
                claim('compare', noText == '' and noText != 'a' and str.contains('abc', noText) and not str.contains(noText, 'a'))
                claim('substring', str.substring('hello', na) == 'hello' and str.substring('hello', 3, na) == 'lo')
                claim('fraction', str.substring('abcdef', d, d + 2) == 'bc' and str.replace('aXbXcX', 'X', '-', d) == 'aXb-cX')
                """),
            ("display.* and text.format_* are sets", """
                b = text.format_bold
                i = text.format_italic
                claim('styles', b + b == b and b - i == b and b + i - i == b and b - b == text.format_none and text.format_none + i == i)
                p = display.pane
                s = display.status_line
                claim('places', p + p == p and p - s == p and p + s - s == p and p - p == display.none and display.all + s == display.all)
                """),
            ("math.round() of constants rounds twice, that of a series once", """
                o = z * 1.0
                claim('integers', math.round(3.4999999999999996) == 4 and math.round(-0.49999999999999994) == -1 and math.round(0.4999999999999994) == 0)
                claim('integers of a series', math.round(3.4999999999999996 + o) == 3 and math.round(0.49999999999999994 + o) == 0)
                claim('decimals', math.round(1.245, 1) == 1.3 and math.round(1.24499, 1) == 1.2 and math.round(0.145, 1) == 0.1 and math.round(-1.23495, 2) == -1.24)
                claim('decimals of a series', math.round(1.245 + o, 1) == 1.2 and math.round(1.23495 + o, 2) == 1.23)
                claim('more than 15', math.round(0.12345678901234568, 17) * 1e10 == 0.123456789012346 * 1e10)
                """),
            ("math.avg() of three numbers keeps the rest of its additions", """
                a = 1e16 + z
                claim('three', math.avg(a, 1, 1) - 3333333333333333.0 == 1 and math.avg(a, 1, 1, 1) - 2500000000000000.0 == 1)
                claim('added by hand', (a + 1 + 1) / 3 - 3333333333333333.0 < 1)
                claim('na', na(math.avg(a, na, 1)))
                """),
            ("a division by a zero with a sign", "x = (z - 6.0) % 3\nclaim('sign', 1 / x < -40 and na(1 / x) and nz(1 / x, -5) == -5)"),
            ("a variable is not a namespace", "i = array.from(1)\nx = ta.valuewhen(true, close, 0)\nclaim('ta', x == close)"),
        };

        // Published v4 scripts find a pivot this way: `dev(h, 60) ? na : h`, whose deviation of equal highs is a rest of the sum.
        private const string NumbersAsConditions = """
            none = float(na)
            t = 1e-10 * (z + 1.0)
            u = 1.000001e-10 * (z + 1.0)
            claim('?:', (t ? 0 : 1) + (-t ? 0 : 1) + (u ? 1 : 0) + (-u ? 1 : 0) + (none ? 0 : 1) == 5)
            claim('and, not', not (t and true) and (u and true) and not t and not (not u) and not none)
            n = 0
            if t
                n := 1
            if u
                n := n + 2
            claim('if', n == 2)
            """;

        private static readonly (string Name, string Body)[] s_errors =
        {
            ("ints or floats by ?:", "a = close > open ? array.from(1, 2) : array.from(1.5, 2.5)"),
            ("a float na for an int parameter", "f(int x) => 'int'\nfloat none = na\ns = f(none)"),
            ("int = math.sign()", "int a = math.sign(bar_index)"),
            ("int = nz(int, float)", "int a = nz(R, 1.0)"),
            ("int = the direction of ta.supertrend()", "[s, dir] = ta.supertrend(3, 10)\nint a = dir"),
            ("str.format() of a map", "s = str.format('{0}', map.new<string, float>())"),
            ("str.format() of a color", "s = str.format('{0}', color.red)"),
        };

        // A bool from an `if` with a constant condition: what TradingView treats as the bool it is ...
        private static readonly (string Name, int Version, string Body)[] s_constantIfs =
        {
            ("with an else", 6, "a = if false\n    true\nelse\n    false\nclaim('false', not a and a == false)"),
            ("true chosen", 6, "a = if true\n    true\nclaim('true', a and a == true)"),
            ("declared as bool", 5, "bool a = if true\n    false\nclaim('false', not a and a == false)"),
            ("of a value that is no constant", 5, "a = if true\n    bar_index < 0\nclaim('false', not a and a == false)"),
            ("returned through a second function", 6, "f(c) =>\n    if c\n        true\ng() => f(false)\nclaim('false', not g())"),
        };

        // ... and what it does not: neither true nor false.
        private static readonly (string Name, int Version, string Body)[] s_constantIfsRefused =
        {
            ("without an else", 6, "a = if false\n    true\nx = a ? 1 : 0"),
            ("of a constant", 5, "a = if true\n    false\nx = a ? 1 : 0"),
            ("of a constant kept by var", 5, "var a = if true\n    false\nx = a ? 1 : 0"),
            ("returned by a function called with a constant", 5, "f(c) =>\n    if c\n        true\nx = f(false) ? 1 : 0"),
            ("returned by a function called with a constant", 6, "f(c) =>\n    if c\n        true\nx = f(false) ? 1 : 0"),
        };

        private const string Object = "type T\n    float v = 3\nT t = na\n";

        private static readonly (string Name, string Body)[] s_stops =
        {
            ("a field of an na object", Object + "x = t.v"),
            ("na() of a field of an na object", Object + "x = na(t.v)"),
            ("a write to an na object", Object + "t.v := 1"),
            ("a copy of an na object", Object + "u = t.copy()"),
            ("a field of an array's na element", Object + "x = array.new<T>(1).get(0).v"),
            ("a field of the object before the first bar", Object + "T u = T.new()\nx = u[1].v"),
            ("a field of a field that is na", "type T\n    float v = 3\ntype O\n    T inner\no = O.new()\nx = o.inner.v"),
            ("a field of an na chart point", "chart.point p = na\nx = p.price"),
            ("for ... by 0", "for i = 1 to 3 by z\n    x = i"),
            ("for ... by -1", "for i = 3 to 1 by z - 1\n    x = i"),
        };

        public static void Run(Action<string, bool> check)
        {
            var bars = PineBars.Create(12);
            for (int i = 0; i < 12; i++)
                bars.Add((long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds + i * 3600000L, 0, 100, 102, 99, i % 2 == 0 ? 101 : 99.5, 10);

            string types = string.Concat(s_types.Select(t => $"claim('{t.Expression.Replace("'", "")} is not {t.Type}', f({t.Expression}) == '{t.Type}')\n"));
            foreach (var (name, body) in s_runs.Prepend(("the types of expressions, the int overload first", IntFirst + types))
                .Prepend(("the types of expressions", FloatFirst + types)))
            {
                string got = Result(body, bars);
                check($"language: {name}" + (got.Length == 0 ? "" : ": " + got), got.Length == 0);
            }
            string v5 = Result(NumbersAsConditions, bars, 5);
            check("language: v5 takes a number up to 1e-10 from zero as false" + (v5.Length == 0 ? "" : ": " + v5), v5.Length == 0);
            foreach (var (name, version, body) in s_constantIfs)
            {
                string got = Result(body, bars, version);
                check($"language: a constant if {name}, v{version}" + (got.Length == 0 ? "" : ": " + got), got.Length == 0);
            }
            foreach (var (name, version, body) in s_constantIfsRefused)
            {
                string got = Result(body, bars, version);
                bool ok = got.StartsWith(Error, StringComparison.Ordinal) && got.Contains("neither true nor false", StringComparison.Ordinal);
                check($"language: a constant if {name} is refused, v{version}" + (ok ? "" : ": " + got), ok);
            }
            foreach (var (name, body) in s_errors)
                check($"language: {name} does not compile", Result(body, bars).StartsWith(Error, StringComparison.Ordinal));
            foreach (var (name, body) in s_stops)
            {
                string got = Result(body, bars);
                check($"language: {name} stops" + (got.StartsWith(Error, StringComparison.Ordinal) ? ": " + got : ""),
                    got.Length > 0 && !got.StartsWith(Error, StringComparison.Ordinal));
            }
        }

        private const string Error = "does not compile: ";

        /// <summary>Why a script does not compile or what it stops with, "" when it runs.</summary>
        private static string Result(string body, PineBars bars, int version = 6)
        {
            var compiled = PineScriptCompiler.Compile($"//@version={version}\nindicator(\"language\")\n" + (Prologue + body).Replace("\r\n", "\n") + "\nplot(1)\n", "language.pine");
            if (!compiled.Success)
                return Error + string.Join("; ", compiled.Diagnostics.Take(3));
            try
            {
                PineRunner.Run(compiled.Factory!, bars, new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000" }, PineTimeframe.Parse("60"), compiled.Version);
                return "";
            }
            catch (PineRunException e)
            {
                return e.Message;
            }
        }
    }
}
