# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""NinjaCorpus compile: NinjaScript files with companion files of their repository. Compiles only, no backtest: every case says which source must
compile, which companions stay out and which using directives go. Needs NinjaTrader 8's stock sources on this PC, as the tool does.

    python tests/NinjaCompile/test_ninja_compile.py [NinjaCorpus.exe]"""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tools/NinjaCorpus/bin/Release/NinjaCorpus.exe"
HEAD = ("using System; using NinjaTrader.Cbi; using NinjaTrader.Data; using NinjaTrader.Gui; using NinjaTrader.NinjaScript; "
        "using NinjaTrader.NinjaScript.Indicators;\n")
BOT = "namespace NinjaTrader.NinjaScript.Strategies { public class Bot : Strategy { %s protected override void OnBarUpdate() { %s } } }\n"
MARK = (HEAD + "namespace NinjaTrader.NinjaScript.Indicators.%s { public class Mark : Indicator { public double Level(int bar) { return Close.GetValueAt(bar); } "
        "protected override void OnBarUpdate() { %s } } }\n")
XML = ("using System.Xml; public static class News { const string Address = \"http://example.org/calendar.xml\"; public static int Of(string text) "
       "{ var d = new XmlDocument(); d.%s; return d.ChildNodes.Count; } }\n")

# NinjaTrader 7: a strategy, an indicator with the region the platform writes behind it, and a copy of the platform's own base file as some repositories have
HEAD7 = "using System; using NinjaTrader.Cbi; using NinjaTrader.Data; using NinjaTrader.Gui.Chart; using NinjaTrader.Indicator; using NinjaTrader.Strategy;\n"
BOT7 = "namespace NinjaTrader.Strategy { public class Bot : Strategy { protected override void Initialize() { %s } protected override void OnBarUpdate() { %s } } }\n"
MARK7 = (HEAD7 + """namespace NinjaTrader.Indicator { public class Mark : Indicator { protected override void Initialize() { Add(new Plot(System.Drawing.Color.Red, "Mark")); }
protected override void OnBarUpdate() { Values[0].Set(High[0]); } public int Period { get; set; } } }
namespace NinjaTrader.Indicator { public partial class Indicator : IndicatorBase { public Mark Mark(int period) { return Mark(Input, period); }
public Mark Mark(Data.IDataSeries input, int period) { Mark made = new Mark(); made.Input = input; made.Period = period; Indicators.Add(made); made.SetUp(); return made; } } }
namespace NinjaTrader.Strategy { public partial class Strategy : StrategyBase { public Indicator.Mark Mark(int period) { return _indicator.Mark(Input, period); } } }
""")
OWN7 = (HEAD7 + "namespace NinjaTrader.Strategy { public partial class Strategy : StrategyBase { private NinjaTrader.Indicator.ADX _indicator = new NinjaTrader.Indicator.ADX(); "
        "public override int BarsRequired { get { return base.BarsRequired; } set { base.BarsRequired = value; } } } }\n")

# name: (source, companions, compiles, companions left out, words of the using directives dropped)
CASES = {
    "today": (HEAD + BOT % ("", "if (Close[0] > SMA(20)[0]) EnterLong();"), {}, True, [], []),
    "members of the platform": (HEAD + BOT % (
        "", "var c = Instrument.GetMarketDataConnection(); if (c.PriceStatus == ConnectionStatus.Connected) Print(c.Now); CandleOutlineBrush = null; "
            "BackBrushes = null; var v = OrderFlowVWAP(VWAPResolution.Standard, Bars.TradingHours, VWAPStandardDeviations.Two, 1, 2, 3); "
            "if (Close[0] > v.StdDev1Upper[0]) EnterShort(); NinjaScript.Log(Instrument.MasterInstrument.FormatPrice(Close[0], true), LogLevel.Information);"),
        {}, True, [], []),
    "what the platform's AI Generate writes, and its Correlation": (HEAD + BOT % (
        "protected override void OnStateChange() { if (State == State.SetDefaults) SupportsOptimizationGraph = false; "
        "else if (State == State.Configure) AddDataSeries(Instrument.FullName); }", "if (Correlation(Close, 10, Instrument.FullName)[0] > 0.5 && CrossAbove(GetCurrentBid(0), SMA(20), 1)) EnterLong();"),
        {}, True, [], []),
    "a connection kept in a variable, a file's attributes": (HEAD + BOT % (
        "Connection live; bool There(string path) { try { System.IO.File.GetAttributes(path); return true; } catch (System.Exception) { return false; } } "
        "protected override void OnStateChange() { if (State == State.Realtime) live = Account.Connection; }",
        "var playback = Connection.PlaybackConnection; bool replay = playback != null && object.ReferenceEquals(playback, live) && playback.Now > Time[0]; "
        "if (!There(\"stop.txt\") && (live == null || live.Options != null && live.Options.Name != \"Simulation\" && live.PriceStatus == ConnectionStatus.Connected || replay)) EnterLong();"),
        {}, True, [], []),
    "a using of a package nobody has": (HEAD + "using NinjaTrader.NinjaScript.Indicators.SomeVendor;\n" + BOT % ("", "EnterLong();"), {}, True, [], ["SomeVendor"]),
    "what the package has stays missing": (HEAD + "using NinjaTrader.NinjaScript.Indicators.SomeVendor;\n" + BOT % ("VendorTrend t;", "EnterLong();"), {}, False, [],
                                           ["SomeVendor"]),
    "a type that has moved": (HEAD + BOT % ("NinjaTrader.NinjaScript.Indicators.Old.Mark m;", "if (m != null && m.Level(0) > 0) EnterLong();"),
                              {"Mark.cs": MARK % ("New", "")}, True, [], []),
    "a companion that opens an address, not needed": (HEAD + BOT % ("", "EnterLong();"), {"News.cs": XML % "Load(Address)"}, True, ["News.cs"], []),
    "a companion that opens an address, needed": (HEAD + BOT % ("", "if (News.Of(\"\") > 0) EnterLong();"), {"News.cs": XML % "Load(Address)"}, False, [], []),
    "a companion that reads a text": (HEAD + BOT % ("", "if (News.Of(\"<a/>\") > 0) EnterLong();"), {"News.cs": XML % "LoadXml(text)"}, True, [], []),
    "a broken companion, not needed": (HEAD + BOT % ("", "EnterLong();"), {"Broken.cs": MARK % ("X", "NoSuchCall();")}, True, ["Broken.cs"], []),
    "NinjaTrader 7": (HEAD7 + BOT7 % ("CalculateOnBarClose = true;", "if (Close[0] > SMA(20)[0]) EnterLong();"), {}, True, [], []),
    "NinjaTrader 7: the platform's own base file among the companions": (
        HEAD7 + BOT7 % ("VendorLicense(\"Vendor\", \"Bot\", \"example.org\", \"me@example.org\"); int width = ChartControl.BarWidth;", "if (Close[0] > Mark(5)[0]) EnterLong();"),
        {"Mark.cs": MARK7, "@Strategy.cs": OWN7}, True, ["@Strategy.cs"], []),
}


def compiled(name, folder):
    source, companions, _, _, _ = CASES[name]
    folder.mkdir()
    (folder / "bot.cs").write_text(source, encoding="utf-8")
    for path, text in companions.items():
        (folder / "deps" / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / "deps" / path).write_text(text, encoding="utf-8")
    old = name.startswith("NinjaTrader 7")
    run = subprocess.run([TOOL, "compile", "--file", folder / "bot.cs", "--out", folder / "bot.dll", "--report", folder / "report.json", "--platform", "nt7" if old else "nt8",
                          "--stock-cache", folder.parent / ("stock7.json" if old else "stock.json"), "--deps", folder / "deps"], capture_output=True, timeout=600)
    report = folder / "report.json"
    return json.loads(report.read_text(encoding="utf-8")) if report.exists() else {"crash": run.stderr.decode("utf-8", "replace")[-400:]}


def main():
    bad = 0
    with tempfile.TemporaryDirectory(prefix="ninja_compile_") as temp:
        names = list(CASES)
        first = [names[0], "NinjaTrader 7"]            # each writes the stock cache the others of its platform read
        with ThreadPoolExecutor(4) as pool:
            reports = {n: r for part in (first, [n for n in names if n not in first]) for n, r in zip(part, pool.map(lambda n: compiled(n, Path(temp) / str(names.index(n))), part))}
    for name, r in reports.items():
        _, _, compiles, out, usings = CASES[name]
        left = [d.split(" (")[0] for d in r.get("deps_dropped", [])]
        ok = "crash" not in r and r["compiled"] == compiles and left == out and all(any(w in u for u in r["usings_dropped"]) for w in usings) \
            and len(r["usings_dropped"]) == len(usings)
        bad += not ok
        print("PASS" if ok else "FAIL", name, "" if ok else r.get("crash") or [r["compiled"], left, r["usings_dropped"], r["refused"][:2], [e["message"] for e in r["errors"][:3]]])
    print("SUMMARY:", "all cases passed" if not bad else f"{bad} case(s) FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
