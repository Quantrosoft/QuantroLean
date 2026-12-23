/* MIT License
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
using System.IO;
using System.Linq;
using System.Text.Json;
using QuantroLean.SierraShim;

namespace QuantroLean.Tools.SierraCorpus
{
    /// <summary>
    /// <c>SierraCorpus read --tree &lt;ast.json&gt;</c>: reads a study file's syntax tree, asks every study in it for its
    /// defaults and prints what they are as JSON. <c>SierraCorpus test --tree &lt;ast.json&gt;</c>: runs the functions
    /// <c>int test_...()</c> of a file and prints what each returned (tests/SierraShim). <c>SierraCorpus chart --tree
    /// &lt;ast.json&gt; --study &lt;name&gt; --minutes &lt;csv&gt;</c>: one study on the minutes of a file, without Lean (the
    /// same tests): what it filled, what was refused and its subgraphs as JSON. <c>SierraCorpus run --config
    /// &lt;lean config&gt; [--corpus &lt;run settings.json&gt;]</c>: LeanCorpus's backtest of
    /// QuantroLean.SierraHost.SierraAlgorithm in this very assembly: a study is interpreted, nothing is compiled per file.
    /// </summary>
    public static class Program
    {
        public static int Main(string[] args)
        {
            var tree = args.Length > 2 && args[1] == "--tree" ? args[2] : null;
            if (args.Length > 0 && args[0] == "read" && tree != null)
                return Read(tree);
            if (args.Length > 0 && args[0] == "test" && tree != null)
                return Test(tree);
            if (args.Length > 0 && args[0] == "chart" && tree != null)
                return Chart(tree, args);
            if (args.Length > 0 && args[0] == "run")
                return LeanCorpus.Program.RunBacktest(args.Skip(1).ToArray());
            Console.Error.WriteLine("usage: SierraCorpus read --tree <ast.json>");
            Console.Error.WriteLine("       SierraCorpus test --tree <ast.json>");
            Console.Error.WriteLine("       SierraCorpus chart --tree <ast.json> --study <name> --minutes <csv> [--bar 5] [--tick 0.25] [--contract 50]");
            Console.Error.WriteLine("                         [--from yyyy-MM-ddTHH:mm] [--session HH:mm-HH:mm] [--zone <tz name>] [--input <index>=<value>] [--buttons 1+2] [--attach <target ticks>/<stop ticks>] [--other <id>=<study>]");
            Console.Error.WriteLine("       SierraCorpus run --config <lean config.json> [--corpus <run settings.json>] [--<key> <value> ...]");
            return 2;
        }

        private static int Read(string tree)
        {
            var studies = new List<object>();
            object result;
            try
            {
                var unit = new Unit(tree);
                foreach (var id in unit.Studies)
                    studies.Add(Defaults(unit, id));
                result = new { kind = studies.Count > 0 ? "ok" : "no_strategy", message = studies.Count > 0 ? "" : "the file exports no study", studies };
            }
            catch (SierraException e)
            {
                result = new { kind = e.Kind, message = e.Message, studies };
            }
            Console.Out.WriteLine(JsonSerializer.Serialize(result));
            return 0;
        }

        private static object Defaults(Unit unit, string id)
        {
            var name = Unit.Str(unit.Functions[id], "name");
            var orders = Calls(unit, id).OrderBy(c => c).ToArray();
            try
            {
                var engine = new SierraEngine(unit, id, new SierraConfig { Symbol = "ES", TradeFrom = new DateTime(2026, 1, 2) }, (units, price, tag) => { });
                return new { name, kind = "ok", message = "", title = engine.Title, auto_loop = engine.AutoLoop, inputs = engine.Inputs, natives = orders };
            }
            catch (SierraException e)
            {
                return new { name, kind = e.Kind, message = e.Message, title = "", auto_loop = false, inputs = Array.Empty<object>(), natives = orders };
            }
        }

        /// <summary>The functions of the shim a study can reach, by the names in the header.</summary>
        private static HashSet<string> Calls(Unit unit, string id)
        {
            var natives = new HashSet<string>();
            var seen = new HashSet<string>();
            var todo = new Stack<string>();
            todo.Push(id);
            while (todo.Count > 0)
            {
                var at = todo.Pop();
                if (!unit.Functions.ContainsKey(at)) continue;
                var body = unit.Body(at);
                if (!seen.Add(Unit.Str(body, "id"))) continue;
                if (!Unit.Inner(body).Any(i => Unit.Kind(i) == "CompoundStmt"))
                {
                    if (Natives.All.ContainsKey(Unit.Str(body, "name") ?? "")) natives.Add(Unit.Str(body, "name"));
                    continue;
                }
                Walk(body, todo);
            }
            return natives;
        }

        private static void Walk(JsonElement e, Stack<string> found)
        {
            if (e.ValueKind != JsonValueKind.Object) return;
            if (Unit.Str(e, "referencedMemberDecl") is string member) found.Push(member);
            if (e.TryGetProperty("referencedDecl", out var d) && Unit.Str(d, "id") is string id) found.Push(id);
            foreach (var i in Unit.Inner(e)) Walk(i, found);
        }

        /// <summary>The csv: start of the minute in New York time;open;high;low;close;volume;spread.</summary>
        private static int Chart(string tree, string[] args)
        {
            var inv = CultureInfo.InvariantCulture;
            string Option(string name, string value)
            {
                var i = Array.IndexOf(args, "--" + name);
                return i > 0 && i + 1 < args.Length ? args[i + 1] : value;
            }
            IEnumerable<string[]> Pairs(string name) => args.Select((a, i) => (a, i)).Where(x => x.a == "--" + name).Select(x => args[x.i + 1].Split('=', 2));
            var session = Option("session", "18:00-17:00").Split('-').Select(t => TimeSpan.ParseExact(t, "hh\\:mm", inv)).ToArray();
            var config = new SierraConfig
            {
                Symbol = "ES", Zone = Option("zone", "America/New_York"), Minutes = int.Parse(Option("bar", "5"), inv), TickSize = double.Parse(Option("tick", "0.25"), inv),
                Contract = double.Parse(Option("contract", "50"), inv), SessionStart = session[0], SessionEnd = session[1],
                TradeFrom = DateTime.Parse(Option("from", "2000-01-01"), inv), MinuteEnds = Option("calls", "path") == "ends",
            };
            foreach (var p in Pairs("input")) config.Inputs[int.Parse(p[0], inv)] = p[1];
            var attach = Option("attach", "0/0").Split('/').Select(v => double.Parse(v, inv)).ToArray();
            (config.WindowTarget, config.WindowStop) = (attach[0], attach[1]);
            foreach (var b in Option("buttons", "").Split('+', StringSplitOptions.RemoveEmptyEntries)) config.Buttons.Add(int.Parse(b, inv));
            foreach (var p in Pairs("other")) config.Studies[int.Parse(p[0], inv) * 100] = p[1];
            var unit = new Unit(tree);
            var id = unit.Studies.First(s => Unit.Str(unit.Functions[s], "name") == Option("study", null));
            var fills = new List<object>();
            SierraEngine engine = null;
            engine = new SierraEngine(unit, id, config, (units, price, tag) => fills.Add(new { time = engine.Now.ToString("s", inv), units, price, tag }));
            foreach (var line in File.ReadLines(Option("minutes", null)))
            {
                var c = line.Split(';');
                var v = c.Skip(1).Select(x => double.Parse(x, inv)).ToArray();
                var half = v.Length > 5 ? v[5] / 2 : 0;
                var start = DateTime.Parse(c[0], inv);
                engine.Minute(start, start.AddMinutes(1), new SierraQuote
                {
                    BidO = v[0] - half, BidH = v[1] - half, BidL = v[2] - half, BidC = v[3] - half,
                    AskO = v[0] + half, AskH = v[1] + half, AskL = v[2] + half, AskC = v[3] + half, Volume = v[4],
                });
            }
            Console.Out.WriteLine(JsonSerializer.Serialize(new
            {
                fills, refused = engine.Refused, notes = engine.Notes, said = engine.Said, bars = engine.BarsSeen, calls = engine.Calls,
                values = Enumerable.Range(0, 12).Select(engine.Values).ToArray(),
            }));
            return 0;
        }

        private static int Test(string tree)
        {
            var unit = new Unit(tree);
            var machine = new Machine(unit);
            var bad = 0;
            foreach (var (id, e) in unit.Functions)
            {
                var name = Unit.Str(e, "name") ?? "";
                if (!name.StartsWith("test_", StringComparison.Ordinal) || !Unit.Inner(e).Any(i => Unit.Kind(i) == "CompoundStmt")) continue;
                string said;
                try { said = machine.Number(id) is var r && r == 0 ? "ok" : "check " + r + " failed"; }
                catch (Exception x) { said = x is SierraException ? x.Message : x.ToString(); }
                if (said != "ok") bad++;
                Console.Out.WriteLine($"{name}: {said}");
            }
            return bad == 0 ? 0 : 1;
        }
    }
}
