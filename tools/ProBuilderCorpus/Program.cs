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
using System.IO;
using System.Linq;
using System.Text.Json;
using QuantroLean.ProBuilderShim;

namespace QuantroLean.Tools.ProBuilderCorpus
{
    /// <summary>
    /// <c>ProBuilderCorpus read --file &lt;program&gt;</c>: reads a file and prints its trading programs as JSON.
    /// <c>ProBuilderCorpus run --config &lt;lean config&gt; [--corpus &lt;run settings.json&gt;]</c>: LeanCorpus's backtest (same
    /// job queue and corpus data provider) of QuantroLean.ProBuilderHost.ProBuilderAlgorithm in this very assembly: a program
    /// is interpreted, nothing is compiled per file. <c>ProBuilderCorpus chart --file &lt;program&gt; --minutes &lt;csv&gt;</c>:
    /// runs a program on the minutes of a file ("yyyy-MM-ddTHH:mm,open,high,low,close[,volume[,spread]]", the chart's time
    /// zone, which is New York's too) without Lean and prints its bars and fills: what the tests of the shim read.
    /// </summary>
    public static class Program
    {
        public static int Main(string[] args)
        {
            if (args.Length > 0 && args[0] == "read") return Read(args.Skip(1).ToArray());
            if (args.Length > 0 && args[0] == "run") return LeanCorpus.Program.RunBacktest(args.Skip(1).ToArray());
            if (args.Length > 0 && args[0] == "chart") return Chart(args.Skip(1).ToArray());
            Console.Error.WriteLine("usage: ProBuilderCorpus read --file <program>");
            Console.Error.WriteLine("       ProBuilderCorpus run --config <lean config.json> [--corpus <run settings.json>] [--<key> <value> ...]");
            Console.Error.WriteLine("       ProBuilderCorpus chart --file <program> --minutes <csv> [--bar 60] [--from yyyy-MM-ddTHH:mm] [--session HH:mm-HH:mm]");
            Console.Error.WriteLine("                              [--point 1] [--contract 1] [--include <folder>] [--set NAME=VALUE,...] [--show NAME,...]");
            return 2;
        }

        private static Dictionary<string, string> Options(string[] args) =>
            Enumerable.Range(0, args.Length / 2).ToDictionary(i => args[2 * i].TrimStart('-'), i => args[2 * i + 1]);

        private static int Read(string[] args)
        {
            object result;
            try
            {
                var programs = PrtProgram.Find(PrtProgram.ReadText(Options(args)["file"]));
                result = new
                {
                    kind = programs.Count > 0 ? "ok" : "no_strategy", message = programs.Count > 0 ? "" : "no program with an order",
                    programs = programs.Select(p => new { line = p.FirstLine, orders = p.Orders, calls = p.Calls, unset = p.Unset, other_sizes = p.OtherSizes }).ToArray(),
                };
            }
            catch (PrtException e)
            {
                result = new { kind = e.Kind, message = e.Message };
            }
            Console.Out.WriteLine(JsonSerializer.Serialize(result));
            return 0;
        }

        private sealed class Fills : IPrtHost
        {
            public readonly List<object[]> All = new List<object[]>();
            public string Now;
            public void Trade(double signedUnits, double price, string tag) => All.Add(new object[] { Now, signedUnits, price, tag });
        }

        private static int Chart(string[] args)
        {
            var o = Options(args);
            string Get(string key, string value) => o.TryGetValue(key, out var v) ? v : value;
            double Number(string text) => double.Parse(text, CultureInfo.InvariantCulture);
            const string Stamp = "yyyy-MM-dd'T'HH:mm";
            var fills = new Fills();
            object result;
            try
            {
                var session = Get("session", null);
                var config = new PrtConfig
                {
                    Interval = int.Parse(Get("bar", "60"), CultureInfo.InvariantCulture) * 60, PointSize = Number(Get("point", "1")),
                    ContractUnits = Number(Get("contract", "1")), AroundTheClock = session == null,
                    Equity = Number(Get("cash", "1000000000")), AccountPerQuote = () => Number(Get("rate", "1")),
                    TradeFrom = DateTime.ParseExact(Get("from", "2000-01-01T00:00"), Stamp, CultureInfo.InvariantCulture),
                    Indicator = name =>
                    {
                        var path = Path.Combine(Get("include", "."), name + ".txt");
                        return File.Exists(path) ? PrtProgram.Parse(PrtProgram.ReadText(path)) : null;
                    },
                };
                if (session != null)
                {
                    var hours = session.Split('-').Select(h => TimeSpan.ParseExact(h, "hh\\:mm", CultureInfo.InvariantCulture)).ToArray();
                    (config.SessionStart, config.SessionEnd) = (hours[0], hours[1]);
                }
                foreach (var pair in Get("set", "").Split(',', StringSplitOptions.RemoveEmptyEntries))
                    config.Variables[pair.Split('=')[0]] = Number(pair.Split('=')[1]);
                var show = Get("show", "").Split(',', StringSplitOptions.RemoveEmptyEntries);
                var bars = new List<object>();
                // a text without a program: reading it as one says what is wrong with it
                var text = PrtProgram.ReadText(o["file"]);
                var engine = new PrtEngine(PrtProgram.Find(text).FirstOrDefault() ?? PrtProgram.Parse(text), config, fills);
                engine.BarDone += (start, close) => bars.Add(new
                {
                    start = start.ToString(Stamp, CultureInfo.InvariantCulture), close,
                    // JSON has no word for a value that is none
                    values = show.Select(n => engine.ValueOf(n)).Select(v => double.IsNaN(v) || double.IsInfinity(v) ? (double?)null : v).ToArray(),
                });
                foreach (var line in File.ReadLines(o["minutes"]))
                {
                    var c = line.Split(',');
                    if (c.Length < 5) continue;
                    var time = DateTime.ParseExact(c[0], Stamp, CultureInfo.InvariantCulture);
                    var spread = c.Length > 6 ? Number(c[6]) : 0;
                    var q = new PrtQuote { BidO = Number(c[1]), BidH = Number(c[2]), BidL = Number(c[3]), BidC = Number(c[4]), Volume = c.Length > 5 ? Number(c[5]) : 0 };
                    (q.AskO, q.AskH, q.AskL, q.AskC) = (q.BidO + spread, q.BidH + spread, q.BidL + spread, q.BidC + spread);
                    fills.Now = c[0];
                    engine.Minute(time, time, q);
                }
                engine.Finish();
                result = new { kind = "ok", bars, fills = fills.All, notes = engine.Notes, trades = engine.Trades };
            }
            catch (PrtException e)
            {
                result = new { kind = e.Kind, message = e.Message };
            }
            Console.Out.WriteLine(JsonSerializer.Serialize(result));
            return 0;
        }
    }
}
