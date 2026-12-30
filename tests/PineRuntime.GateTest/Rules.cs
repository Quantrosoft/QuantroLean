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
    /// What TradingView refuses to compile although each part of it can be read, and its neighbours that it compiles and that have
    /// to run. Every case was seen there in October 2026, in another wording: Tealstreet/tealscript-oracle and
    /// helenananaa/pine-compat-runtime (MIT, docs/evidence); the calls barred from local blocks are the User Manual's list
    /// ("Conditional structures").
    /// </summary>
    internal static class Rules
    {
        private const string Holder = "type Holder\n    int value = 3\nmethod read(Holder self) => self.value\n";
        private const string Twice = "method twice(float x) => x * 2\n";

        // the version, the script below its first two lines, a piece of the message
        private static readonly (string Name, int Version, string Body, string Message)[] s_refused =
        {
            ("a variable with a reserved name", 6, "range = 1", "reserved word"),
            ("a parameter with a reserved name", 5, "f(text) => 1\nx = f(1)", "reserved word"),
            ("a field with a reserved name", 6, "type T\n    int class", "reserved word"),
            ("a tuple name `in`", 6, "f() => [1, 2]\n[a, in] = f()", "reserved word"),
            ("a parameter that is assigned", 6, "f(int x) =>\n    x := 2\n    x\ny = f(1)", "cannot be assigned"),
            ("a parameter that is added to", 5, "f(x) =>\n    x += 2\n    x\ny = f(1)", "cannot be assigned"),
            ("a called method that does not use its object", 6, Twice.Replace("x * 2", "2.0") + "y = close.twice()", "does not use its first parameter"),
            ("a comparison with na", 6, "a = close == na", "compared with na"),
            ("na for a bool parameter", 6, "f(bool x) => x ? 1 : 2\na = f(na)", "expects bool"),
            ("na() of a bool", 6, "a = na(close > open)", "never na"),
            ("a const na", 6, "const string s = na", "cannot be na"),
            ("a field of a const object that is assigned", 6, "const chart.point p = chart.point.from_index(1, close)\np.price := 2", "declared const"),
            ("arrays compared", 6, "a = array.from(1)\nb = a == a", "cannot be compared"),
            ("points compared", 5, "p = chart.point.from_index(1, close)\nb = p != p", "cannot be compared"),
            ("boxes compared", 6, "p = box.new(0, 2, 1, 1)\nb = p == p", "cannot be compared"),
            ("a tuple of values", 4, "[a, b] = [1, 2]", "tuple declaration"),
            ("a tuple of values", 5, "[a, b] = [1, 2]", "tuple declaration"),
            ("a tuple of values", 6, "[a, b] = [close, open]", "tuple declaration"),
            ("a tuple by ?:", 6, "f() => [1, 2]\n[a, b] = close > open ? f() : [3, 4]", "cannot give a tuple"),
            ("a tuple kept by var", 6, "f() => [1, 2]\nvar [a, b] = f()", "var or varip"),
            ("a calculated default", 6, "f(float x = volume * 2) => x\na = f()", "default value"),
            ("a default with a call", 5, "g() => 1\nf(x = g()) => x\na = f()", "default value"),
            ("close_all() with a condition and flags", 5, "strategy.close_all(false, \"a\", \"b\", true)", "no overload"),
            ("close_all() with a comment and a condition", 5, "strategy.close_all(\"a\", when = false)", "no overload"),
            ("close_all() with flags", 4, "strategy.close_all(immediately = true)", "no parameter 'immediately'"),
            ("close_all() with a comment", 3, "strategy.close_all(true, \"a\")", "no parameter 'comment'"),
            ("a type `hline`", 6, "hline h = hline(1)", "unknown type"),
            ("a type `plot`", 6, "plot p = plot(1)", "unknown type"),
            ("a type `footprint`", 5, "footprint f = na", "unknown type"),
            ("an object named like a namespace", 5, Holder + "Holder label = Holder.new()", "namespace of built-ins"),
            ("an object named like a namespace, in a function", 6, Holder + "f() =>\n    size = Holder.new()\n    size.value\nx = f()", "namespace of built-ins"),
            ("a method on a parameter named like a drawing", 6, Holder + "f(Holder line) => line.read()\nx = f(Holder.new())", "also names a namespace"),
            ("an array of ints for one of floats", 6, "a = array.new<float>()\na := array.from(1)", "cannot assign"),
            ("a matrix of ints for one of floats", 6, "matrix<float> m = matrix.new<int>(1, 1, 1)", "cannot assign"),
            ("two functions with the same parameters", 6, "f(int x) => x\nf(int x) => x + 1\na = f(1)", "declared twice"),
            ("two functions that differ in what may be left out", 5, "f(int x) => x\nf(int x, int y = 1) => x + y\na = f(1, 2)", "declared twice"),
            ("a division by the constant zero", 5, "a = close / 0.0", "division by zero"),
            ("str.tostring() of a color", 6, "s = str.tostring(color.red)", "does not take"),
            ("time() with 501 bars ahead", 6, "t = time(\"\", bars_back = -501)", "out of its range"),
            ("max_bars_back() with 5001", 6, "max_bars_back(close, 5001)", "out of its range"),
            ("a transparency of 101", 6, "c = color.new(color.red, 101)", "out of its range"),
            ("an argument given by its place and its name", 6, "plot(close, \"a\", color.red, color = color.blue)", "given twice"),
            ("input() with a step", 5, "x = input(1.0, step = 0.5)", "input() takes"),
            ("input() with a calculated default", 6, "x = input(close * 2, \"x\")", "default of input()"),
            ("plot() in a block", 6, "if close > open\n    plot(close)", "local block"),
            ("alertcondition() in a block", 5, "if close > open\n    alertcondition(true, \"a\", \"b\")", "local block"),
            ("strategy.risk.max_position_size() in a function", 6, "f() =>\n    strategy.risk.max_position_size(1)\n    1\nx = f()", "local block"),
            ("an array of an enum kept by varip", 6, "enum E\n    a\nvarip array<E> v = array.new<E>()", "cannot be varip"),
            ("a series in an overloaded method nobody calls", 6, "s = close * 2\nmethod m(int self) => s\nmethod m(float self) => self\nx = close.m()", "cannot use the global variable 's'"),
            ("an input in an overloaded function", 5, "n = input.int(2)\nf(int a) => a + n\nf(string a) => 1\nx = f(1)", "cannot use the global variable 'n'"),
            ("bar_index", 3, "x = bar_index", "undeclared identifier 'bar_index'"),
            ("a method", 4, "method f(x) => x\ny = f(1)", "not a keyword"),
        };

        private static readonly (string Name, int Version, string Body)[] s_accepted =
        {
            ("a reserved name in a loop and a tuple", 6, "f() => [1, 2]\n[range, b] = f()\nfor text in array.from(1)\n    b\nx = range + b"),
            ("a reserved name", 4, "range = 1\nx = range"),
            ("a name of the body like a parameter's", 6, "f(int x) =>\n    int y = x\n    y := 2\n    y\nz = f(1)"),
            ("an uncalled method that does not use its object", 6, "method two(float x) => 2.0\n" + Twice + "y = close.twice()"),
            ("a const label", 6, "f(const label l) => label.get_y(l)\nconst label l = label.new(bar_index, close)\ny = f(l)"),
            ("lines compared", 6, "l = line.new(0, 1, 1, 1)\nb = l == l"),
            ("a tuple from an if", 6, "[a, b] = if close > open\n    [1, 2]\nelse\n    [3, 4]\nx = a + b"),
            ("plain defaults", 6, "f(float x = close, int y = -1, color c = color.red, string s = \"\") => x + y\na = f()"),
            ("a type `footprint`", 6, "footprint f = na\nx = na(f)"),
            ("names like namespaces that hold no object", 6, "scale = 2.0\nint size = 1\narray<float> array = array.from(1.5)\nx = scale + size + array.size(array)"),
            ("a constant in an overloaded function", 6, "N = 2\nvar string S = 'a'\nf(int a) => a + N\nf(string a) => a + S\nplot(f(1))\nx = f('b')"),
            ("an object named v4", 6, Holder + "Holder v4 = Holder.new()\nx = v4.value"),
            ("a parameter named like a namespace", 5, Holder + "f(Holder label) => label.value\nx = f(Holder.new())"),
            ("an array of ints for one of floats", 5, "a = array.new<float>()\na := array.from(1)\nx = array.size(a)"),
            ("functions that differ in a type", 5, "f(int x) => x\nf(string x) => 2\na = f(1) + f(\"a\")"),
            ("time() with 500 bars ahead", 6, "t = time(\"\", bars_back = -500)"),
            ("a transparency of 101 that is no constant", 6, "c = color.new(color.red, bar_index + 101)"),
            ("input() of a source by its place", 6, "x = input(close, \"Source\", \"a\", \"b\", \"c\", display.none, true)"),
        };

        public static void Run(Action<string, bool> check)
        {
            foreach (var (name, version, body, message) in s_refused)
            {
                var compiled = Compile(version, body);
                string got = compiled.Success ? "it compiles" : string.Join("; ", compiled.Diagnostics.Take(3));
                bool ok = !compiled.Success && got.Contains(message, StringComparison.Ordinal);
                check($"rules: {name} does not compile, v{version}" + (ok ? "" : ": " + got), ok);
            }
            var bars = PineBars.Create(12);
            for (int i = 0; i < 12; i++)
                bars.Add((long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds + i * 3600000L, 0, 100, 102, 99, i % 2 == 0 ? 101 : 99.5, 10);
            foreach (var (name, version, body) in s_accepted)
            {
                var compiled = Compile(version, body);
                string got = compiled.Success ? "" : string.Join("; ", compiled.Diagnostics.Take(3));
                if (compiled.Success)
                    try
                    {
                        PineRunner.Run(compiled.Factory!, bars, new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000" }, PineTimeframe.Parse("60"), compiled.Version);
                    }
                    catch (PineRunException e)
                    {
                        got = e.Message;
                    }
                check($"rules: {name} runs, v{version}" + (got.Length == 0 ? "" : ": " + got), got.Length == 0);
            }
        }

        private static CompiledScript Compile(int version, string body) => PineScriptCompiler.Compile(
            $"//@version={version}\n{(body.Contains("strategy.", StringComparison.Ordinal) ? "strategy" : version >= 5 ? "indicator" : "study")}(\"rules\")\n{body}\nplot(1)\n", "rules.pine");
    }
}
