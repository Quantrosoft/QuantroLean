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
    /// [OWNERS] Which variables and fields still hold one array after the bar on which they took it (PineOwners). The rules are
    /// those measured on TradingView in October 2026 (helenananaa/pine-compat-runtime, MIT, docs/evidence, "array persistence" 42
    /// and "collection library ownership" 45); the scripts are our own. Each runs over 12 bars and says itself on the last one
    /// which of its claims is not true.
    /// </summary>
    internal static class Owners
    {
        private const string Prologue = """
            claim(string what, int got, int expected) =>
                if barstate.islast and got != expected
                    runtime.error(what + ': ' + str.tostring(got) + ' instead of ' + str.tostring(expected))
                got

            """;

        private static readonly (string Name, string Body)[] s_runs =
        {
            ("`var b = a` shares the array on the first bar only", """
                var a = array.new_int()
                var b = a
                a.push(1)
                claim('b on its bar', bar_index == 0 ? b.size() : 1, 1)
                b.push(2)
                b.push(3)
                claim('a', a.size(), 14)
                claim('b', b.size(), 25)
                """),
            ("so do `varip b = a` and `var b` of a varip array", """
                varip a = array.new_int()
                var b = a
                varip c = a
                a.push(1)
                claim('a', a.size(), 12)
                claim('b', b.size(), 1)
                claim('c', c.size(), 1)
                """),
            ("a plain variable is a name of the array", """
                var a = array.new_int()
                b = a
                b.push(1)
                claim('a', a.size(), 12)
                """),
            ("a variable that takes another's array on a later bar", """
                var a = array.new_int()
                var b = array.new_int()
                if bar_index == 5
                    b := a
                a.push(1)
                claim('a', a.size(), 12)
                claim('b', b.size(), 6)
                """),
            ("a variable that takes it on every bar", """
                var a = array.new_int()
                var b = array.new_int()
                b := a
                b.push(1)
                claim('a', a.size(), 12)
                """),
            ("a field of an object and the variable it was made from", """
                type Box
                    array<int> items
                var a = array.new_int()
                var held = Box.new(a)
                a.push(1)
                claim('a', a.size(), 12)
                claim('field', held.items.size(), 1)
                """),
            ("two fields of an object", """
                type Pair
                    array<int> left
                    array<int> right
                newPair() =>
                    a = array.new_int()
                    Pair.new(a, a)
                var pair = newPair()
                pair.left.push(1)
                claim('left', pair.left.size(), 12)
                claim('right', pair.right.size(), 1)
                """),
            ("an object itself stays shared, and with it its array", """
                type Box
                    array<int> items
                var a = Box.new(array.new_int())
                var b = a
                a.items.push(1)
                claim('b', b.items.size(), 12)
                """),
            ("a copied object shares the array on its bar only", """
                type Box
                    array<int> items
                var a = Box.new(array.new_int())
                var b = a.copy()
                a.items.push(1)
                claim('b', b.items.size(), 1)
                """),
            ("a persistent variable of a function that takes its parameter", """
                keep(array<int> given) =>
                    var held = given
                    held.size()
                var a = array.new_int()
                a.push(1)
                claim('held', keep(a), 1)
                claim('a', a.size(), 12)
                """),
            ("persistent variables inside a loop", """
                int x = 0
                int y = 0
                for i = 0 to 1
                    var a = array.new_int()
                    var b = a
                    a.push(1)
                    b.push(2)
                    x := a.size()
                    y := b.size()
                claim('a', x, 26)
                claim('b', y, 26)
                """),
            ("a slice stays with the last variable before it that kept the array", """
                var a = array.from(0)
                var early = a.slice(0, 1)
                c = a
                var b = c
                var late = c.slice(0, 1)
                a.set(0, bar_index)
                b.set(0, -bar_index)
                claim('early', early.first(), 11)
                claim('late', late.first(), -11)
                """),
            ("a map that two variables took and nothing changes any more", """
                var a = map.new<string, int>()
                if bar_index == 0
                    a.put('x', 1)
                var b = a
                claim('b', b.get('x'), 1)
                """),
        };

        private static readonly (string Name, string Body)[] s_refused =
        {
            ("a map that two variables took and that changes later", "var a = map.new<int, int>()\nvar b = a\na.put(bar_index, 1)"),
            ("a matrix that two variables took and that changes later", "var a = matrix.new<int>(1, 1, 0)\nvar b = a\na.set(0, 0, bar_index)"),
        };

        public static void Run(Action<string, bool> check)
        {
            var bars = PineBars.Create(12);
            for (int i = 0; i < 12; i++)
                bars.Add((long)(new DateTime(2024, 1, 2) - DateTime.UnixEpoch).TotalMilliseconds + i * 3600000L, 0, 100, 102, 99, 101, 10);

            foreach (int version in new[] { 5, 6 })
                foreach (var (name, body) in s_runs)
                {
                    string got = Result(body, bars, version, out _);
                    check($"owners: {name}, v{version}" + (got.Length == 0 ? "" : ": " + got), got.Length == 0);
                }
            foreach (var (name, body) in s_refused)
            {
                string got = Result(body, bars, 6, out bool refused);
                check($"owners: {name} is refused" + (refused ? "" : ": " + got), refused);
            }
        }

        /// <summary>Why a script does not compile or what it stops with, "" when it runs.</summary>
        private static string Result(string body, PineBars bars, int version, out bool refused)
        {
            refused = false;
            var compiled = PineScriptCompiler.Compile($"//@version={version}\nindicator(\"owners\")\n" + (Prologue + body).Replace("\r\n", "\n") + "\nplot(1)\n", "owners.pine");
            if (!compiled.Success)
                return "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(3));
            try
            {
                PineRunner.Run(compiled.Factory!, bars, new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000" }, PineTimeframe.Parse("60"), compiled.Version);
                return "";
            }
            catch (PineRunException e)
            {
                return e.Message;
            }
            catch (PineNotSupportedException e)
            {
                refused = true;
                return e.Message;
            }
        }
    }
}
