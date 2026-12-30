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
    /// [CLOSED-COLLECTIONS] What `x[1]` gives when x is an array, a matrix, a map or an object. The first group are the facts
    /// PyneSys measured on TradingView (CAPITALCOM:EURUSD 1D, one push per bar; PyneCore test_182_collection_series_history):
    /// a collection as it was when the bar closed, its elements shared; an object itself. The scripts are our own.
    /// </summary>
    internal static class History
    {
        private const int Bars = 8;

        // name, the lines that run on every bar (p = the earlier state), what is read of p, the value read on bars 1 to 7
        private static readonly (string Name, string Script, string Read, Func<int, double> Expected)[] s_cases =
        {
            ("an array", "var a = array.new<float>()\na.push(close)\np = a[1]", "p.size()", i => i),
            ("an array read before the bar's push", "var a = array.new<float>()\np = a[1]\na.push(close)", "p.size()", i => i),
            ("a map", "var m = map.new<int, float>()\nm.put(bar_index, close)\np = m[1]", "p.size()", i => i),
            ("a matrix", "var x = matrix.new<float>(0, 1)\nx.add_row(x.rows(), array.from(close))\np = x[1]", "p.rows()", i => i),
            ("an alias taken before the push", "var a = array.new<float>()\nb = a\na.push(close)\np = b[1]", "p.size()", i => i),
            ("the array of an object in an array", "type H\n    array<float> arr\nvar inner = H.new(array.new<float>())\nvar h = array.from(inner)\ninner.arr.push(close)\np = h[1]", "p.get(0).arr.size()", i => i + 1),
            ("the field of an object", "type T\n    float v = 0\nvar t = T.new()\nt.v += 1\np = t[1]", "p.v", i => i + 1),
            ("the array a call returns", "f() =>\n    var kept = array.new<float>()\n    kept.push(close)\n    kept\np = f()[1]", "p.size()", i => i),
            ("a parameter of a function", "hist(x) => x[1]\nvar a = array.new<float>()\na.push(close)\np = hist(a)", "p.size()", i => i),

            ("the values of that bar", "var a = array.from(0.0)\na.set(0, bar_index)\np = a[1]", "p.get(0)", i => i - 1),
            ("a bar further back", "var a = array.new<int>()\na.push(bar_index)\np = a[3]", "p.last()", i => i < 3 ? -1 : i - 3),
            ("an array that is new on every bar", "a = array.from(bar_index)\np = a[1]", "p.get(0)", i => i - 1),
            ("an array changed on every second bar", "var a = array.new<int>()\nif bar_index % 2 == 0\n    a.push(bar_index)\np = a[1]", "p.size()", i => (i - 1) / 2 + 1),
            ("a matrix whose element changes", "var x = matrix.new<int>(2, 2, 0)\nx.set(1, 1, bar_index)\np = x[1]", "p.get(1, 1)", i => i - 1),
            ("a map whose value changes", "var m = map.new<string, int>()\nm.put(\"k\", bar_index)\np = m[2]", "p.get(\"k\")", i => i < 2 ? -1 : i - 2),
            ("the array itself after its history was read", "var a = array.new<int>()\np = a[1]\na.push(bar_index)", "a.size() * 10 + p.size()", i => (i + 1) * 10 + i),
        };

        public static void Run(Action<string, bool> check)
        {
            var hours = PineBars.Create(Bars);
            long t0 = (long)(new DateTime(2024, 1, 1) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0; i < Bars; i++)
                hours.Add(t0 + i * 3600000L, 0, 100 + i % 7, 109, 99, 100 + (i + 1) % 7, 10);
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
            foreach (var (name, script, read, expected) in s_cases)
            {
                var compiled = PineScriptCompiler.Compile($"//@version=6\nindicator(\"history\")\n{script}\nfloat r = na(p) ? -1 : {read}\nplot(r)\n", "history.pine");
                string outcome;
                if (!compiled.Success)
                    outcome = "does not compile";
                else
                    try
                    {
                        var c = PineRunner.Run(compiled.Factory!, hours, symbol, PineTimeframe.Parse("60"), compiled.Version);
                        outcome = string.Join(" ", c.Out.Plots[0].Values.Skip(1));
                    }
                    catch (Exception e)
                    {
                        outcome = e.Message;
                    }
                string wanted = string.Join(" ", Enumerable.Range(1, Bars - 1).Select(expected));
                check(outcome == wanted ? $"history: {name}" : $"history: {name}: expected {wanted}, got {outcome}", outcome == wanted);
            }
        }
    }
}
