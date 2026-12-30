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
using System.Globalization;
using System.Linq;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [CALC-BARS] How many bars a script and its requested contexts calculate with calc_bars_count. The rules are those PyneSys
    /// measured on TradingView (PyneCore t01_lib/t40_security 092-116, see PineRequestWindows); the scripts are our own. The
    /// chart has 1200 bars of 30 minutes around the clock, the runs hold the same symbol on 5 minutes and another one on 30.
    /// Every script plots how many bars its contexts hold on the last chart bar (bar_index + 1 there) or what it names.
    /// </summary>
    internal static class CalcBars
    {
        private const int Chart = 1200;
        private const string Own = "request.security(syminfo.tickerid, timeframe.period, close";
        private const string Hours4 = "request.security(syminfo.tickerid, '240', bar_index + 1";
        private const string Other = "request.security('OTHER', timeframe.period, bar_index + 1";
        private const string Lower = "request.security_lower_tf(syminfo.tickerid, '5', bar_index + 1";
        private const string Last = "size(array<int> a) => array.size(a)\nlast(array<int> a) => array.size(a) > 0 ? array.last(a) : na\n";

        /// <summary>The declaration's arguments, the body and the values its plots have on the last bar.</summary>
        private static readonly (string Name, string Declaration, string Body, double[] Last)[] s_runs =
        {
            ("the declaration cuts every context to its share", "calc_bars_count = 500", Last + $"""
                plot(bar_index + 1)
                plot(request.security(syminfo.tickerid, '60', bar_index + 1))
                plot({Hours4}))
                plot(request.security(syminfo.tickerid, 'D', bar_index + 1, lookahead = barmerge.lookahead_on))
                plot(request.security(syminfo.tickerid, 'W', bar_index + 1, lookahead = barmerge.lookahead_on))
                plot({Other}))
                a = {Lower})
                plot(last(a))
                """, new double[] { 500, 250, 62, 10, 1, 500, 3000 }),
            ("a declared count above the chart's bars", "calc_bars_count = 1201", $"plot(bar_index + 1)\nplot({Other}))", new double[] { Chart, Chart }),
            ("a call on the chart's bars limits the script", "", $"var n = 0\nn += 1\nx = {Own}, calc_bars_count = 42)\nplot(n)\nplot(bar_index + 1)", new double[] { 42, 42 }),
            ("in a function, with an input", "", $"""
                len = input.int(42)
                f() =>
                    {Own}, calc_bars_count = len)
                x = f()
                plot(bar_index + 1)
                """, new double[] { 42 }),
            ("the largest count wins", "", $"x = {Own}, calc_bars_count = 42)\ny = {Own}, calc_bars_count = 100)\nplot(bar_index + 1)", new double[] { 100 }),
            ("the declaration above the call", "calc_bars_count = 100", $"x = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { 100 }),
            ("the declaration below the call", "calc_bars_count = 42", $"x = {Own}, calc_bars_count = 100)\nplot(bar_index + 1)", new double[] { 100 }),
            ("behind a series condition, never run", "", $"if close < 0\n    x = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { 42 }),
            ("behind an input and a series condition", "", $"on = input.bool(true)\nif on\n    if barstate.islast\n        x = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { 42 }),
            ("behind an input alone it limits nothing", "", $"on = input.bool(true)\nif on\n    x = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { Chart }),
            ("behind timeframe.isintraday it limits nothing", "", $"if timeframe.isintraday\n    x = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { Chart }),
            ("behind `var bool s = on`", "", $"on = input.bool(true)\nvar bool s = on\nif s\n    x = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { Chart }),
            ("in a function nothing calls", "", $"f() =>\n    {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { Chart }),
            ("in a function called behind a series condition with global arguments", "", $"n = input.int(42)\nf() =>\n    {Own}, calc_bars_count = n)\nif bar_index == 0\n    f()\nplot(bar_index + 1)", new double[] { 42 }),
            ("a call on another feed cuts that feed alone", "", $"plot(bar_index + 1)\nplot({Other}, calc_bars_count = 42))\nplot({Hours4}, calc_bars_count = 30))", new double[] { Chart, 42, 30 }),
            ("a feed read without a count stays whole", "", $"plot({Hours4}, calc_bars_count = 42))\nplot({Hours4}))\nplot({Other}, calc_bars_count = 42))", new double[] { 150, 150, 42 }),
            ("a larger count widens its feed under a declaration", "calc_bars_count = 50", $"""
                plot({Hours4}))
                plot({Hours4}, calc_bars_count = 60))
                plot({Other}))
                plot(bar_index + 1)
                """, new double[] { 60, 60, 50, 50 }),
            ("a smaller one changes nothing", "calc_bars_count = 50", $"plot({Hours4}, calc_bars_count = 3))\nplot(bar_index + 1)", new double[] { 6, 50 }),
            ("static calls on a feed share the widest window, run or not", "", $"""
                tf = input.timeframe('240')
                float a = na
                if close > 0
                    a := {Hours4}, calc_bars_count = 42)
                if close < 0
                    b = request.security(syminfo.tickerid, tf, bar_index, calc_bars_count = 70)
                plot(a)
                """, new double[] { 70 }),
            ("the first dynamic call makes its feed", "", $"""
                on = input.bool(true)
                float a = na
                float b = na
                if on
                    a := {Hours4}, calc_bars_count = 42)
                if on
                    b := {Hours4}, calc_bars_count = 70)
                plot(a)
                plot(b)
                """, new double[] { 42, 42 }),
            ("a dynamic call reads what the static ones made", "", $"""
                on = input.bool(true)
                float a = na
                if on
                    a := {Hours4}, calc_bars_count = 42)
                b = {Hours4}, calc_bars_count = 70)
                plot(a)
                plot(b)
                """, new double[] { 70, 70 }),
            ("the lower timeframe keeps its last intrabars and never limits the script", "", Last + $"""
                a = {Lower}, calc_bars_count = 9)
                plot(bar_index + 1)
                plot(last(a))
                plot(size(a))
                plot(size(a[1]))
                plot(size(a[2]))
                """, new double[] { Chart, 9, 6, 3, 0 }),
            ("an uncounted lower call keeps the feed whole", "", Last + $"a = {Lower}, calc_bars_count = 9)\nb = {Lower})\nplot(last(a))", new double[] { 7200 }),
            ("a lower count under a wider declaration", "calc_bars_count = 50", Last + $"a = {Lower}, calc_bars_count = 9)\nplot(last(a))", new double[] { 9 }),
            ("a lower count above the declaration's window", "calc_bars_count = 50", Last + $"a = {Lower}, calc_bars_count = 400)\nplot(last(a))", new double[] { 400 }),
            ("an average warms up inside its context's window", "", """
                w = request.security('OTHER', timeframe.period, ta.sma(close, 5), calc_bars_count = 42)
                var first = -1
                if first < 0 and not na(w)
                    first := bar_index
                plot(first)
                """, new double[] { Chart - 42 + 4 }),
            ("an error outside the window is never reached", "", $"if last_bar_time - time > 43 * 1800000\n    runtime.error('early')\nx = {Own}, calc_bars_count = 42)\nplot(bar_index + 1)", new double[] { 42 }),
        };

        private static readonly (string Name, string Declaration, string Body, string Reason)[] s_refused =
        {
            ("a counted call beside one without a count on the chart's bars", "", $"x = {Own}, calc_bars_count = 42)\ny = {Own})\nplot(x)", "is not measured"),
            ("a request that is not known before the first bar", "", $"f(string tf) =>\n    request.security(syminfo.tickerid, tf, bar_index, calc_bars_count = 42)\nif bar_index == 7\n    f('240')\nplot(1)", "not known before the first bar"),
            ("a limited feed of Heikin Ashi bars", "", "plot(request.security(ticker.heikinashi('OTHER'), timeframe.period, close, calc_bars_count = 42))", "Heikin Ashi"),
        };

        public static void Run(Action<string, bool> check)
        {
            foreach (var (name, declaration, body, last) in s_runs)
            {
                var run = Compiled(declaration, body, out string error);
                double[] got = run is null ? Array.Empty<double>() : run.Out.Plots.Select(p => p.Values[^1]).ToArray();
                bool ok = got.SequenceEqual(last) && run!.Out.Plots.All(p => p.Values.Count == Chart);
                check($"calc_bars_count: {name}" + (ok ? "" : $": {error}{string.Join(" ", got.Select(v => v.ToString(CultureInfo.InvariantCulture)))}"), ok);
            }
            foreach (var (name, declaration, body, reason) in s_refused)
            {
                Compiled(declaration, body, out string error);
                check($"calc_bars_count: {name} is refused" + (error.Contains(reason, StringComparison.Ordinal) ? "" : $": {error}"), error.Contains(reason, StringComparison.Ordinal));
            }

            // A strategy trades inside the window only: an entry on every tenth bar of it, closed two bars later.
            foreach (string way in new[] { "declaration", "request" })
            {
                var run = Compiled(way == "declaration" ? "calc_bars_count = 42" : "", $"""
                    x = {Own}{(way == "declaration" ? "" : ", calc_bars_count = 42")})
                    if bar_index % 10 == 0
                        strategy.entry('L', strategy.long)
                    if bar_index % 10 == 2
                        strategy.close('L')
                    """, out string error, strategy: true);
                var trades = run?.Strategy!.ClosedTrades;
                check($"calc_bars_count: a strategy trades inside the window of its {way}" + error,
                    trades is { Count: 4 } && trades[0].EntryTime == run!.Bars.Time[Chart - 42 + 1] && trades[0].EntryBar == 1 && run.Bars.Count == Chart);
            }
        }

        private static PineContext? Compiled(string declaration, string body, out string error, bool strategy = false)
        {
            string head = (strategy ? "strategy" : "indicator") + "('calc bars'" + (declaration.Length > 0 ? ", " + declaration : "") + ")\n";
            var compiled = PineScriptCompiler.Compile("//@version=6\n" + head + body.Replace("\r\n", "\n") + "\n", "calcbars.pine");
            error = "";
            if (!compiled.Success)
            {
                error = "does not compile: " + string.Join("; ", compiled.Diagnostics.Take(3)) + " ";
                return null;
            }
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
            var other = new PineSymbol { Ticker = "OTHER", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01 };
            var feeds = new PineFeeds();
            feeds.Add(symbol, Bars(Chart * 6, 5), PineTimeframe.Parse("5"));
            feeds.Add(other, Bars(Chart, 30), PineTimeframe.Parse("30"));
            try
            {
                return PineRunner.Run(compiled.Factory!, Bars(Chart, 30), symbol, PineTimeframe.Parse("30"), compiled.Version, feeds: feeds);
            }
            catch (Exception e) when (e is PineRunException or PineNotSupportedException)
            {
                error = e.Message + " ";
                return null;
            }
        }

        /// <summary>Bars from Monday 1 January 2024 00:00 UTC on, around the clock.</summary>
        private static PineBars Bars(int count, int minutes)
        {
            var bars = PineBars.Create(count);
            long start = (long)(new DateTime(2024, 1, 1) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0; i < count; i++)
            {
                double price = 100 + Math.Sin(i / 7.0);
                bars.Add(start + i * minutes * 60000L, 0, price, price + 1, price - 1, price + 0.5, 10);
            }
            return bars;
        }
    }
}
