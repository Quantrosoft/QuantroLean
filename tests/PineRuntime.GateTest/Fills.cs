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
    /// [FILLS] Which trades the exits and closes of a strategy take, in which order and at which price. The rules are
    /// TradingView's: the default close_entries_rule "FIFO" (user manual, Strategies: "any exit order closes or reduces
    /// the position starting with the first open trade"), one exit order per filled entry, the queue of the orders that
    /// trigger together. The facts behind the cases were measured on TradingView by PyneSys (PyneCore, tests of
    /// lib/strategy, 2026); the scripts, the prices and the quantities here are our own.
    /// </summary>
    internal static class Fills
    {
        // name | extra strategy() arguments | script (one bar_index block per line: "bar: statement; statement") |
        // bars ("100" a flat bar, "100/106/99/104" open/high/low/close, "x3" repeated) |
        // expected: closed trades "entry>exit quantity@price#bar", then "| open" the open trades "entry quantity"
        private static readonly (string Name, string Settings, string Script, string Bars, string Expected)[] s_cases =
        {
            // --- the oldest trade first ---
            ("an exit of the second entry closes the first trade first", "",
                "0: E(A,2)\n1: E(B,3)\n2: X(XB,B,stop=95)", "100x4 100/100/94/96 96", "A>XB 2@95#4, B>XB 1@95#4 | B 2"),
            ("a close of the second entry closes the first trade first", "",
                "0: E(A,2)\n1: E(B,3)\n2: C(B)", "100x4", "A>B 2@100#3, B>B 1@100#3 | B 2"),
            ("close_entries_rule ANY closes the entry's own trades", ", close_entries_rule = \"ANY\"",
                "0: E(A,2)\n1: E(B,3)\n2: X(XB,B,stop=95)\n5: C(A)", "100x4 100/100/94/96 96x2", "B>XB 3@95#4, A>A 2@96#6"),
            ("the exit of an entry whose rows an older close took still closes its quantity", "",
                "0: E(A,2)\n1: E(B,3)\n2: X(XA,A,limit=110); X(XB,B,limit=106)", "100x4 100/107/100/107 107/111/107/110 110",
                "A>XB 2@106#4, B>XB 1@106#4, B>XA 2@110#5"),

            // --- one leg per filled entry ---
            ("a tick target per entry from its own fill", "",
                "0: E(E,2)\n1: E(E,3)\n2: X(X,E,profit=500)", "100x2 104x2 104/106/104/105 105/110/105/109 109", "E>X 2@105#4, E>X 3@109#5"),
            ("an add filling later gets the leg of the standing exit, from its own fill", "",
                "0: E(E,2)\n1: X(X,E,profit=500)\n2: E(E,3)", "100x3 103x2 103/106/103/105 105/109/105/107 107", "E>X 2@105#5, E>X 3@108#6"),
            ("an add filling after an entry of the id was closed gets none", "",
                "0: E(E,2)\n1: E(E,3)\n2: X(X,E,profit=500)\n4: E(E,4)", "100x2 103x2 103/106/103/104 104x2 104/112/104/110 110",
                "E>X 2@105#4, E>X 3@108#7 | E 4"),
            ("an exit without from_entry covers an entry of another id that fills later", "",
                "0: E(A,2)\n1: X(X,,profit=500)\n2: E(B,3)", "100x3 103x2 103/106/103/105 105/109/105/107 107", "A>X 2@105#5, B>X 3@108#6"),
            ("an exit without from_entry goes on after its first leg", "",
                "0: E(A,2)\n1: E(B,1); X(X,,profit=500)\n4: E(C,3)", "100x2 104x2 104/106/104/105 106x2 106/112/106/110 110",
                "A>X 2@105#4, B>X 1@109#7, C>X 3@111#7"),
            ("an exit without from_entry ends when the position is flat", "",
                "0: E(A,2)\n1: X(X,,profit=500)\n2: CA()\n3: E(B,3)", "100x5 100/112/100/110 110", "A>* 2@100#3 | B 3"),
            ("strategy.cancel ends an exit without from_entry", "",
                "0: E(A,2)\n1: X(X,,limit=105)\n2: K(X); E(B,3)", "100x4 100/112/100/110 110", "| A 2, B 3"),
            ("an exit called while nothing is open or ordered does nothing", "",
                "0: X(X,,limit=105); X(Y,A,limit=105)\n1: E(A,2)", "100x4 100/112/100/110 110", "| A 2"),
            ("an exit without from_entry leaves an entry with an exit of its own alone", "",
                "0: E(A,2); X(X,,limit=104)\n1: E(B,3); X(Y,B,limit=108)", "100x4 100/105/100/105 105/109/105/109 109", "A>X 2@104#4, B>Y 3@108#5"),
            ("two calls share a later add", "",
                "0: E(E,4)\n1: X(X,E,qty_percent=25,profit=500); X(Y,E,profit=900)\n2: E(E,8)", "100x4 100/106/100/106 106/110/106/110 110",
                "E>X 1@105#4, E>X 2@105#4, E>Y 1@109#5, E>Y 2@109#5, E>Y 6@109#5"),
            ("the leg of a pending order waits for its fill", "",
                "0: O(E,1)\n1: O(E,3,limit=90); X(X,E,profit=500)", "100x3 100/106/100/100 100/100/89/90 90/96/90/96 96", "E>X 1@105#3 | E 3"),
            ("no exit for the position a reversal opens under the id", "",
                "0: O(E,1)\n1: O(E,-3,stop=95); X(X,E,profit=500,loss=5000)", "100x3 100/100/94/94 94/94/88/92 92/99/92/99 99", "E>E 1@95#3 | E -2"),
            ("an exit without from_entry stated with a reversing entry covers the old position only", "",
                "0: E(A,1)\n1: E(S,-2)\n1: X(X,,loss=300)\n2: X(X,,loss=300)", "100x2 100/104/100/101 101/104/101/104 104", "A>S 1@100#2, S>X 2@103#3"),

            // --- what a reduction leaves ---
            ("a leg closes what a strategy.order left of its entry", "",
                "0: E(A,10)\n1: E(B,6)\n2: O(R,-4); X(XA,A,limit=108); X(XB,B,limit=150)", "100x3 100/109/100/105 105", "A>R 4@100#3, A>XA 6@108#3 | B 6"),
            ("a cut leg moves behind the other of its level", "",
                "0: O(E,5)\n1: O(E,2); O(F,9)\n2: X(X,E,stop=95)\n3: O(R,-1)", "100x5 100/100/94/94 94", "E>R 1@100#4, E>X 2@95#5, E>X 2@95#5, E>X 2@95#5 | F 9"),
            ("a partial close drops the legs of the entries it left whole", "",
                "0: O(E,2)\n1: O(E,8)\n2: X(X,E,stop=95)\n3: C(E,qty=1)", "100x5 100/100/94/94 94", "E>E 1@100#4, E>X 1@95#5 | E 8"),
            ("a partial close into the second entry keeps its leg", "",
                "0: O(E,2)\n1: O(E,8)\n2: X(X,E,stop=95)\n3: C(E,qty=5)", "100x5 100/100/94/94 94", "E>E 2@100#4, E>E 3@100#4, E>X 5@95#5"),
            ("a partial close leaves the legs of other ids", "",
                "0: O(E,2); O(F,3)\n1: O(E,8)\n2: X(X,E,stop=95); X(Y,F,stop=95)\n3: C(E,qty=1)", "100x5 100/100/94/94 94",
                "E>E 1@100#4, E>Y 1@95#5, F>Y 2@95#5, F>X 1@95#5 | E 8"),

            // --- places in the queue ---
            ("the legs of an exit without from_entry follow the hash order of the entry ids", "",
                "0: O(P,1)\n1: O(B,2)\n2: X(X,,stop=95)", "100x3 100/100/94/94 94", "P>X 1@95#3, B>X 2@95#3"),
            ("the same when the other entry is the older", "",
                "0: O(B,2)\n1: O(P,1)\n2: X(X,,stop=95)", "100x3 100/100/94/94 94", "B>X 1@95#3, B>X 1@95#3, P>X 1@95#3"),
            ("an unchanged exit keeps its place", "",
                "0: O(E,4); O(F,3)\n1: X(X,E,profit=300); X(Y,F,limit=103)\n2: X(X,E,profit=300)", "100x3 100/104/100/104 104", "E>X 4@103#3, F>Y 3@103#3"),
            ("an exit whose level moved goes behind", "",
                "0: O(E,4); O(F,3)\n1: X(X,E,limit=102); X(Y,F,limit=103)\n2: X(X,E,limit=103)", "100x3 100/104/100/104 104", "E>Y 3@103#3, E>X 1@103#3, F>X 3@103#3"),
            ("a leg an entry's fill triggers waits for the orders resting there", "",
                "0: O(T,1)\n1: O(E,2,stop=107); X(XE,E,limit=105); X(XT,T,limit=107)", "100x2 100/108/100/108 108", "T>XT 1@107#2, E>XE 2@107#2"),

            // --- several orders the open passes ---
            ("a gapped stop fills before a nearer limit", "",
                "0: O(A,1); O(B,2)\n1: X(XB,B,limit=101); X(XA,A,stop=104)", "100x2 102x2", "A>XA 1@102#2, B>XB 2@102#2"),
            ("the gapped stop nearest the open fills first", "",
                "0: E(S,1)\n2: E(L,-3,stop=98); X(XS,S,stop=99)", "100x3 95x2", "S>L 1@95#3 | L -3, XS -1"),
            ("and the exit when it is the nearer one", "",
                "0: E(S,1)\n2: E(L,-3,stop=99); X(XS,S,stop=98)", "100x3 95x2", "S>XS 1@95#3 | L -4"),
            ("the gapped limit nearest the open fills first", "",
                "0: E(A,1)\n1: E(B,1)\n2: X(XA,A,limit=101); X(XB,B,limit=102)", "100x3 104x2", "A>XB 1@104#3, B>XA 1@104#3"),
            ("gapped exits on one stop fill in the order they were placed whatever their limits", "",
                "0: E(E1,-2); E(E2,-1)\n1: X(X1,E1,stop=104,limit=90); X(X2,E2,stop=104,limit=80)", "100x3 108x2", "E1>X1 2@108#3, E2>X2 1@108#3"),
            ("a market reversal leaves a gapped exit nothing", "",
                "0: E(A,1)\n1: X(X,A,stop=98)\n2: E(S,-2)", "100x3 90x2", "A>S 1@90#3 | S -2"),
            ("a gapped trailing stop fills in turn with the fixed ones", "",
                "0: O(E,4); O(F,3)\n2: O(R,-1,stop=97); X(X,E,trail_price=99.5,trail_offset=150); X(Y,F,stop=99)", "100x3 96x2",
                "E>R 1@96#3, E>X 3@96#3, F>X 1@96#3, F>Y 2@96#3 | Y -1"),
            ("a gapped exit carries the comment of its trigger", "",
                "0: O(E,1)\n2: X(X,E,stop=99,limit=101,comment=\"c\",comment_profit=\"p\",comment_loss=\"l\")", "100x3 98x2", "E>l 1@98#3"),

            // --- exits an entry's own fill triggers ---
            ("exits beyond the fill at the open: the stop first", "",
                "1: O(E,6); X(X,E,qty=1,limit=104); X(Y,E,qty=2,stop=109)", "100x2 106x2", "E>Y 2@106#2, E>X 1@106#2 | E 3"),
            ("exits beyond a stop entry's fill: the nearer limit first", "",
                "1: O(E,6,stop=106); X(X,E,qty=1,limit=102); X(Y,E,qty=2,limit=104)", "100x2 100/107/100/107 107", "E>Y 2@106#2, E>X 1@106#2 | E 3"),

            // --- orders that trigger on one level inside the bar ---
            ("the stops of a level keep their quantity", "",
                "0: O(E,4); O(F,3)\n1: O(R,-1,stop=97); X(X,E,stop=97); X(Y,F,stop=97)", "100x2 100/100/96/96 96", "E>R 1@97#2, E>X 3@97#2, F>X 1@97#2, F>Y 2@97#2 | Y -1"),
            ("the limits of a level are cut and go behind", "",
                "0: O(E,4); O(F,3)\n1: O(R,-1,limit=103); X(X,E,limit=103); X(Y,F,limit=103)", "100x2 100/104/100/104 104", "E>R 1@103#2, E>Y 3@103#2, F>X 3@103#2"),

            // --- the fills at the close ---
            ("the close fills the stop before the limit", ", process_orders_on_close = true",
                "0: O(E,6)\n1: X(X,E,qty=1,limit=95); X(Y,E,qty=2,stop=104)", "100x4", "E>Y 2@100#1, E>X 1@100#1 | E 3"),
            ("a leg of an add filling at the close fills on that close", ", process_orders_on_close = true",
                "0: E(E,1)\n2: X(X,E,limit=106); E(E,2)", "100x2 100/107/100/107 107", "E>X 1@107#2, E>X 2@107#2"),
            ("the stops of the close keep their quantity", ", process_orders_on_close = true",
                "0: O(E,4); O(F,3)\n2: O(R,-1,stop=103); X(X,E,stop=103); X(Y,F,stop=103)", "100x4", "E>R 1@100#2, E>X 3@100#2, F>X 1@100#2, F>Y 2@100#2 | Y -1"),

            // --- exits without a level ---
            ("an exit whose levels are all na takes the resting order back", "",
                "0: E(E,1)\n1: X(X,E,limit=106)\n2: X(X,E,stop=na)", "100x3 100/110/100/110 110", "| E 1"),
            ("and keeps its slice", "",
                "0: E(E,10)\n1: X(B,E,limit=na,qty_percent=50)\n2: X(A,E,limit=106,qty_percent=80); X(B,E,limit=106,qty_percent=50)", "100x3 100/110/100/110 110",
                "E>A 5@106#3, E>B 5@106#3"),

            // --- both forms of a level ---
            ("profit and limit both live, the nearer one fills", "",
                "0: E(E,2)\n1: X(X,E,profit=500,limit=103)", "100x2 100/110/100/110 110", "E>X 2@103#2"),
            ("loss and stop both live, the nearer one fills", "",
                "0: E(E,2)\n1: X(X,E,loss=200,stop=95)", "100x2 100/100/90/90 90", "E>X 2@98#2"),

            // --- trailing stops ---
            ("a negative trail_offset trails like 0", "",
                "0: E(E,2)\n1: X(X,E,trail_points=300,trail_offset=-4)", "100x2 100/106/100/105 105", "E>X 2@103#2"),
            ("a changed trail_offset keeps the best price", "",
                "0: E(E,2)\n1: X(X,E,trail_points=300,trail_offset=400)\n2: X(X,E,trail_points=300,trail_offset=250)", "100x2 100/106/100/105 105/105.5/103/104 104", "E>X 2@103.5#3"),

            // --- closes ---
            ("two partial closes of one bar add up", "",
                "0: E(E,10)\n2: C(E,qty=2)\n2: C(E,qty=3)", "100x5", "E>E 2@100#3, E>E 3@100#3 | E 5"),
            ("a close sized from one entry closes what is open under its id at its fill", "",
                "0: E(E,3)\n2: E(R,-1); E(E,5); C(E)", "100x5", "E>R 3@100#3, E>R 1@100#3, E>E 3@100#3 | E 2"),
            ("a negative quantity closes its amount", "",
                "0: E(E,10)\n2: C(E,qty=-4)", "100x5", "E>E 4@100#3 | E 6"),
            ("a quantity of zero closes the whole entry", "",
                "0: E(E,10)\n2: C(E,qty=0)", "100x5", "E>E 10@100#3"),

            // --- two orders of one moment ---
            ("opposite entries of one moment: the long one is the entry", "",
                "0: E(S,-2); E(L,3)", "100x3", "L>S 2@100#1 | L 3"),
            ("also a strategy.order", "",
                "0: O(S,-2); O(L,5)", "100x3", "L>S 2@100#1 | L 3"),
            ("not when the second fills later at the same price", "",
                "0: E(S,-2)\n1: E(L,3,limit=100)", "100x3", "S>L 2@100#2 | L 3"),
            ("an add behind a cancelled reversal only reduces the position", "",
                "0: E(S,-10)\n2: E(L,15); E(M,5); K(L)", "100x5", "S>M 5@100#3 | S -5"),

            // --- one cancels the others ---
            ("strategy.cancel of an oca.cancel order cancels its group", "",
                "0: O(A,1,limit=95,oca_name=\"g\",oca_type=strategy.oca.cancel); O(B,1,limit=95,oca_name=\"g\",oca_type=strategy.oca.cancel)\n1: K(A)", "100x3 100/100/94/94 94", ""),
            ("an exit in the oca group of an order is reduced by its fill", "",
                "0: E(E,5)\n1: X(X,E,stop=95,oca_name=\"g\"); O(T,-2,limit=105,oca_name=\"g\",oca_type=strategy.oca.reduce)", "100x2 100/106/100/100 100/100/94/94 94",
                "E>T 2@105#2, E>X 3@95#3"),
        };

        private static string Statement(string s)
        {
            int open = s.IndexOf('(');
            string call = s.Substring(0, open).Trim(), rest = s.Substring(open + 1, s.LastIndexOf(')') - open - 1);
            var args = rest.Split(',').Select(a => a.Trim()).ToList();
            string more(int from) => string.Concat(args.Skip(from).Select(a => ", " + a.Replace("=", " = ")));
            switch (call)
            {
                case "E":
                case "O":
                    string side = args[1].StartsWith('-') ? "strategy.short" : "strategy.long";
                    return $"strategy.{(call == "E" ? "entry" : "order")}(\"{args[0]}\", {side}, {args[1].TrimStart('-')}{more(2)})";
                case "X":
                    return $"strategy.exit(\"{args[0]}\"{(args[1].Length > 0 ? $", \"{args[1]}\"" : "")}{more(2)})";
                case "C":
                    return $"strategy.close(\"{args[0]}\"{more(1)})";
                case "CA":
                    return "strategy.close_all()";
                case "K":
                    return $"strategy.cancel(\"{args[0]}\")";
                default:
                    throw new ArgumentException(s);
            }
        }

        internal static string Script(string settings, string script)
        {
            var sb = new System.Text.StringBuilder("//@version=6\n");
            sb.Append("strategy(\"cases\", pyramiding = 20").Append(settings).Append(")\n");
            foreach (string line in script.Split('\n'))
            {
                int colon = line.IndexOf(':');
                sb.Append("if bar_index == ").Append(line.AsSpan(0, colon)).Append('\n');
                foreach (string s in line.Substring(colon + 1).Split(';'))
                    sb.Append("    ").Append(Statement(s)).Append('\n');
            }
            return sb.ToString();
        }

        internal static PineBars Series(string text)
        {
            var rows = new List<double[]>();
            foreach (string part in text.Split(' ', StringSplitOptions.RemoveEmptyEntries))
            {
                int x = part.IndexOf('x');
                var prices = (x < 0 ? part : part.Substring(0, x)).Split('/').Select(v => double.Parse(v, CultureInfo.InvariantCulture)).ToArray();
                var row = prices.Length == 1 ? new[] { prices[0], prices[0], prices[0], prices[0] } : prices;
                for (int k = x < 0 ? 1 : int.Parse(part.AsSpan(x + 1), CultureInfo.InvariantCulture); k > 0; k--)
                    rows.Add(row);
            }
            var bars = PineBars.Create(rows.Count);
            long t0 = (long)(new DateTime(2025, 1, 1) - DateTime.UnixEpoch).TotalMilliseconds;
            for (int i = 0; i < rows.Count; i++)
                bars.Add(t0 + i * 3600000L, 0, rows[i][0], rows[i][1], rows[i][2], rows[i][3], 10);
            return bars;
        }

        private static string F(double v) => Math.Round(v, 6).ToString(CultureInfo.InvariantCulture);

        internal static string Outcome(StrategyEngine s)
        {
            string closed = string.Join(", ", s.ClosedTrades.Select(t => $"{t.EntryId}>{t.ExitComment ?? t.ExitId} {F(Math.Abs(t.Size))}@{F(t.ExitPrice)}#{t.ExitBar}"));
            string open = string.Join(", ", s.OpenTrades.Select(t => $"{t.EntryId} {F(t.Size)}"));
            return open.Length == 0 ? closed : (closed.Length == 0 ? "" : closed + " ") + "| " + open;
        }

        public static void Run(Action<string, bool> check)
        {
            var symbol = new PineSymbol { Ticker = "TEST", Timezone = "Etc/UTC", SessionHours = "0000-0000", MinTick = 0.01, MinContract = 0.0001 };
            foreach (var (name, settings, script, bars, expected) in s_cases)
            {
                var compiled = PineScriptCompiler.Compile(Script(", initial_capital = 1000000, margin_long = 0, margin_short = 0" + settings, script), "fills.pine");
                if (!compiled.Success)
                {
                    check($"fills: {name} (does not compile: {string.Join("; ", compiled.Diagnostics)})", false);
                    continue;
                }
                string outcome;
                try
                {
                    outcome = Outcome(PineRunner.Run(compiled.Factory!, Series(bars), symbol, PineTimeframe.Parse("60"), compiled.Version).Strategy!);
                }
                catch (Exception e)
                {
                    outcome = e.Message;
                }
                string want = expected.Replace(">*", ">Close position order");
                check(outcome == want ? $"fills: {name}" : $"fills: {name}: expected {want}, got {outcome}", outcome == want);
            }

            // strategy.order() heeds no pyramiding: 1500 open trades whose exits all fill on one bar.
            var many = PineScriptCompiler.Compile("""
                //@version=6
                strategy("many", initial_capital = 1000000, margin_long = 0, margin_short = 0)
                if bar_index < 1500
                    strategy.order("E", strategy.long, 1)
                strategy.exit("X", "E", limit = 105)
                """.Replace("\r\n", "\n") + "\n", "many.pine");
            var closed = many.Success
                ? PineRunner.Run(many.Factory!, Series("100x1505 100/106/100/106 106"), symbol, PineTimeframe.Parse("60"), many.Version).Strategy!.ClosedTrades : null;
            check("fills: 1500 trades closed on one bar", closed is { Count: 1500 } && closed.All(x => x.ExitPrice == 105 && x.ExitBar == 1505));

            // A direction as `when` in v3: strategy.short holds the order back, strategy.long lets it go.
            var held = PineScriptCompiler.Compile("""
                //@version=3
                strategy("held", initial_capital = 1000000)
                if n == 0
                    strategy.entry("A", strategy.long, when = strategy.short)
                if n == 1
                    strategy.entry("B", strategy.long, qty = 2, when = strategy.long)
                if n == 3
                    strategy.close("B", strategy.short)
                if n == 5
                    strategy.close("B", strategy.long)
                """.Replace("\r\n", "\n") + "\n", "held.pine");
            string got = held.Success
                ? Outcome(PineRunner.Run(held.Factory!, Series("100x10"), symbol, PineTimeframe.Parse("60"), held.Version).Strategy!) : string.Join("; ", held.Diagnostics);
            check("fills: a direction as `when`, v3" + (got == "B>B 2@100#6" ? "" : ": " + got), got == "B>B 2@100#6");
        }
    }
}
