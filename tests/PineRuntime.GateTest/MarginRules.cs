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
using System.Globalization;
using System.Linq;
using QuantroLean.Pine.CodeGen;
using QuantroLean.Pine.Runtime;

namespace QuantroLean.Tests.PineRuntimeGateTest
{
    /// <summary>
    /// [MARGIN] What an entry may cost and when the broker cuts a position. The attempts with a market's name are
    /// TradingView's own, recorded by PyneSys on its 30-minute charts in 2026 (PyneCore, tests of lib/strategy): the equity,
    /// the close, the quantity and whether the order filled. The other cases are our own scripts and numbers for the rules
    /// measured there.
    /// </summary>
    internal static class MarginRules
    {
        private static readonly PineSymbol s_eurusd = Market("EURUSD", 0.00001, 0.1), s_btcusdt = Market("BTCUSDT", 0.01, 0.00001),
            s_dogeusdt = Market("DOGEUSDT", 0.00001, 0.001), s_wifusdt = Market("WIFUSDT", 0.0001, 0.1), s_test = Market("TEST", 0.01, 0.0001);

        private static PineSymbol Market(string name, double tick, double lot) =>
            new PineSymbol { Ticker = name, Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = tick, MinContract = lot };

        // The lots of a default-sized order: equity, percent of it, close, commission in percent.
        private static readonly (PineSymbol Market, double Equity, double Price, double Fee, double Lots)[] s_sizes =
        {
            (s_eurusd, 9998256.039037, 1.03153, 0.015, 96911931),
            (s_eurusd, 999361.1369678003, 1.03235, 0.015, 9678996),
            (s_eurusd, 9985980.578622, 1.03625, 0.037, 96330876),
            (s_btcusdt, 97445222.78771222, 94206.95, 0.015, 103421890),
            (s_btcusdt, 9695081.1082631, 102334.4, 0.015, 9472500),
            (s_eurusd, 10000116.007724, 1.03153, 0, 96944500),
            (s_btcusdt, 100143983.8189016, 93786.03, 0, 106779211),
            (s_btcusdt, 50339185.945264585, 80261.78, 0, 62718751),
            (s_btcusdt, 49966033.61529095, 83097.99, 0, 60129052),
            (s_btcusdt, 49869517.34895752, 66468.21, 0, 75027622),
            (s_btcusdt, 50082766.739484586, 79128.0, 0, 63293356),
            (s_btcusdt, 102996363.0495567, 84934.02, 0, 121266322),
        };

        // Market entries of an explicit quantity on a large account: equity, close, signed quantity, margin in percent,
        // slippage in ticks, ticks from the close to the next open, whether it filled.
        private static readonly (PineSymbol Market, double Equity, double Close, double Qty, double Margin, int Slippage, int Next, bool Filled)[] s_attempts =
        {
            (s_eurusd, 109097.34337, 1.17648, 92732.0, 100, 0, 0, false),
            (s_eurusd, 101801.82531, 1.04101, 97791.4, 100, 0, -20, true),
            (s_eurusd, 101988.700942, 1.02159, 99833.3, 100, 0, -20, true),
            (s_eurusd, 102097.927446, 1.08423, 94166.3, 100, 0, -20, false),
            (s_eurusd, 102008.394625, 1.12313, 90825.1, 100, 0, -20, false),
            (s_eurusd, 102003.42390600001, 1.12597, 90591.6, 100, 0, -20, true),
            (s_dogeusdt, 101678.295405, 0.09275, 1096261.945, 100, 0, -20, false),
            (s_dogeusdt, 101590.324145, 0.09442, 1075940.734, 100, 0, -20, true),
            (s_dogeusdt, 99222.34944499999, 0.08989, 1103819.662, 100, 0, -20, true),
            (s_dogeusdt, 98194.265505, 0.13767, 713258.266, 100, 0, -20, false),
            (s_dogeusdt, 102197.11004498, 0.15045, 679276.238, 100, 0, -20, true),
            (s_dogeusdt, 99667.93375499999, 0.13745, 725121.38, 100, 0, -20, true),
            (s_eurusd, 102233.660504, 1.04566, 97766.7, 100, 3, -20, true),
            (s_eurusd, 101976.49790700001, 1.02880, 99118.9, 100, 3, -20, false),
            (s_eurusd, 100280.536444, 1.13790, 88125.4, 100, 3, -20, true),
            (s_eurusd, 102039.517054, 1.04886, -97288.9, 100, 3, -20, false),
            (s_eurusd, 102143.802555, 1.03330, -98854.9, 100, 3, -20, false),
            (s_btcusdt, 10274255.330494499, 63511.81, 161.76921, 100, 0, -20, false),
            (s_btcusdt, 10288765.0044885, 86921.28, 118.36877, 100, 0, -20, true),
            (s_btcusdt, 10319892.2144989, 104765.14, 98.50502, 100, 0, -20, true),
            (s_btcusdt, 10460337.0245, 104457.85, 100.13931, 100, 0, -20, true),
            // Filled at an open equal to the close, the equity 0.1, 0.6 and 0.9 ticks under the cost.
            (s_wifusdt, 1006691.40605, 0.1983, 5076608.2, 100, 0, 0, true),
            (s_wifusdt, 1017999.98607, 0.1671, 6092160.3, 100, 0, 0, true),
            (s_wifusdt, 1034499.00105, 0.1179, 8774376.6, 100, 0, 0, true),
        };

        // Longs filled at the close whose cost lies a fraction of a grid unit under the equity: the bars after the fill
        // and the price at which TradingView cuts one contract.
        private static readonly (double Equity, double Qty, double Entry, string Bars, int Bar, double Price)[] s_calls =
        {
            (10000000.0, 9660062.4, 1.03519, "1.0352/1.03537/1.03437/1.03507 1.03508/1.03606/1.03487/1.03576 1.03577/1.03634/1.03575/1.03631", 3, 1.03631),
            (1000000.0, 970035.6, 1.03089, "1.03088/1.03164/1.03087/1.03125", 1, 1.03125),
            (100407.41875, 88056.6, 1.14026, "1.14027/1.14099/1.14008/1.14075", 1, 1.14075),
        };

        // name | strategy() arguments | script, bars and expected trades as in Fills
        private static readonly (string Name, string Settings, string Script, string Bars, string Expected)[] s_cases =
        {
            ("an entry the equity does not cover is refused", ", initial_capital = 1000",
                "0: E(A,10.1)", "100x4", ""),
            ("also a resting buy limit whose fill would fit", ", initial_capital = 1000",
                "0: E(A,10.1,limit=90)", "100x2 100/100/85/88 88", ""),
            ("a refused market reversal closes the position", ", initial_capital = 1000",
                "0: E(L,5)\n2: E(S,-20)", "100x5", "L>S 5@100#3"),
            ("an add is judged with the position held", ", initial_capital = 1000",
                "0: E(A,6)\n2: E(B,5)\n3: E(C,4)", "100x6", "| A 6, C 4"),
            ("an add placed within the margin fills on the account of its placement", ", initial_capital = 1000",
                "0: E(A,-4)\n2: E(B,-5.95)", "100x3 100.5x2", "A>Margin call 0.0784@100.5#3 | A -3.9216, B -5.95"),
            ("market entries of one bar both ways need the margin of both", ", initial_capital = 1000",
                "0: E(A,6); E(B,-6)", "100x3", "| A 6"),
            ("and reverse within it", ", initial_capital = 1000",
                "0: E(A,4); E(B,-4)", "100x3", "A>B 4@100#1 | B -4"),
            ("a reversal of an older position frees its margin first", ", initial_capital = 1000",
                "0: E(A,6)\n1: E(B,-6)", "100x4", "A>B 6@100#2 | B -6"),

            ("a resting entry the equity no longer covers at a later close stays", ", initial_capital = 1000",
                "0: E(A,9.5,limit=100)", "99 103x3 103/103/99/99 99", "| A 9.5"),

            // --- a reversal refused at its fill ---
            ("a reversal refused at its fill withdraws the exits of the position", ", initial_capital = 2000",
                "0: E(L,2)\n1: X(X,L,stop=90,limit=110)\n2: E(S,-19.9)\n5: CA()", "100x3 101 100/112/85/100 100x2", "L>* 2@100#6"),
            ("until the script calls them again", ", initial_capital = 2000",
                "0: E(L,2)\n1: X(X,L,stop=90,limit=110)\n2: E(S,-19.9)\n4: X(X,L,stop=90,limit=110)", "100x3 101 100/112/85/100 100/101/85/95 95", "L>X 2@90#5"),
            ("a close placed beside it does not fill", ", initial_capital = 2000",
                "0: E(L,2)\n2: E(S,-19.9); C(L)", "100x3 101x3", "| L 2"),
            ("a margin call brings withdrawn exits back, a passed stop at its price", ", initial_capital = 1000",
                "0: E(S,-9)\n1: X(X,S,stop=104)\n2: E(L,9.9)", "100x3 102 102/105/101/102 102/107/101/102 102", "S>Margin call 0.9716@107#5, S>X 8.0284@107#5"),

            ("an add placed behind it nets into the position", ", initial_capital = 2000",
                "0: E(S,-2)\n2: E(L,19.9); E(M,3)", "100x3 101x3", "S>M 2@101#3 | M 1"),

            // --- margin calls ---
            ("a margin call takes the oldest trade", ", initial_capital = 1000, margin_long = 50",
                "0: E(A,10)\n1: E(B,9.8)", "100x3 97.5x4", "A>Margin call 1.21@97.5#3 | A 8.79, B 9.8"),
            ("a margin call at the bar's first extreme comes before a trailing exit on the way back", ", initial_capital = 1000",
                "0: E(S,-9.99); X(X,S,trail_points=100,trail_offset=50)", "100 100/100.5/97/98 98", "S>Margin call 0.3576@100.5#1, S>X 9.6324@97.5#1"),
            ("under close_entries_rule ANY it takes its quantity off every trade, later ones included",
                ", initial_capital = 1000, margin_long = 50, close_entries_rule = \"ANY\"",
                "0: E(A,10)\n1: E(B,9.8)\n4: E(C,2)", "100x3 97.5x4",
                "A>Margin call 1.21@97.5#3, B>Margin call 1.21@97.5#3, C>Margin call 1.21@97.5#5 | A 8.79, B 8.59, C 0.79"),
        };

        private static StrategyEngine Trade(string settings, string script, string bars, PineSymbol market)
        {
            var compiled = PineScriptCompiler.Compile(Fills.Script(settings, script), "margin.pine");
            if (!compiled.Success)
                throw new InvalidOperationException(string.Join("; ", compiled.Diagnostics));
            return PineRunner.Run(compiled.Factory!, Fills.Series(bars), market, PineTimeframe.Parse("30"), compiled.Version).Strategy!;
        }

        private static string N(double v) => ((decimal)v).ToString(CultureInfo.InvariantCulture);
        private static string Exact(double v) => v.ToString("0.0################", CultureInfo.InvariantCulture);

        public static void Run(Action<string, bool> check)
        {
            void Case(string what, string expected, Func<string> run)
            {
                string got;
                try
                {
                    got = run();
                }
                catch (Exception e)
                {
                    got = e.Message;
                }
                check(got == expected ? "margin: " + what : $"margin: {what}: expected {expected}, got {got}", got == expected);
            }

            foreach (var (market, equity, price, fee, lots) in s_sizes)
                Case($"{market.Ticker}, equity {Exact(equity)} at {N(price)}{(fee > 0 ? $", commission {N(fee)} %" : "")}: {lots} lots", N(lots), () =>
                {
                    var s = Trade($", initial_capital = {Exact(equity)}, margin_long = 0, default_qty_type = strategy.percent_of_equity, default_qty_value = 100, commission_value = {N(fee)}",
                        "0: E(A,na)", $"{N(price)}x2", market);
                    return N(Math.Round(s.OpenTrades.Single().Size / market.MinContract));
                });

            foreach (var (market, equity, close, qty, margin, slippage, next, filled) in s_attempts)
                Case($"{market.Ticker}, equity {Exact(equity)}: {N(qty)} at {N(close)}{(slippage > 0 ? $", slippage {slippage}" : "")} {(filled ? "fills" : "is refused")}",
                    filled ? "filled" : "refused", () =>
                {
                    double open = Math.Round(close + next * market.MinTick, 8);
                    var s = Trade($", initial_capital = {Exact(equity)}, margin_long = {N(margin)}, margin_short = {N(margin)}, slippage = {slippage}",
                        $"0: E(A,{N(qty)})", $"{N(close)} {N(open)}", market);
                    return s.OpenTrades.Count + s.ClosedTrades.Count > 0 ? "filled" : "refused";
                });

            foreach (var (equity, qty, entry, bars, bar, price) in s_calls)
                Case($"EURUSD, equity {Exact(equity)}: {N(qty)} at {N(entry)} lose one contract at {N(price)}", $"A>Margin call 1@{N(price)}#{bar} | A {N(qty - 1)}", () =>
                    Fills.Outcome(Trade($", initial_capital = {Exact(equity)}, process_orders_on_close = true", $"0: E(A,{N(qty)})", $"{N(entry)} {bars}", s_eurusd)));

            foreach (var (name, settings, script, bars, expected) in s_cases)
                Case(name, expected.Replace(">*", ">Close position order"), () => Fills.Outcome(Trade(settings, script, bars, s_test)));
        }
    }
}
