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
"""[OLD-LEAN] LeanCorpus compile: algorithms of older Lean versions and of projects with their own usual using directives. Compiles
only, no backtest: every case says which source must compile, which notes the report must hold and which text must not be touched.

    python tests/LeanCompile/test_old_lean.py [LeanCorpus.exe]"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tools/LeanCorpus/bin/Release/LeanCorpus.exe"
HEAD = "using System; using QuantConnect; using QuantConnect.Algorithm; using QuantConnect.Data; using QuantConnect.Data.Market; using QuantConnect.Indicators;\n"
BOT = "public class Bot : QCAlgorithm { public override void Initialize() { AddEquity(\"SPY\"); } public override void OnData(Slice data) { %s } }\n"

# name: (source, repository files, compiles, notes the report holds)
CASES = {
    "today": (HEAD + BOT % "SetHoldings(\"SPY\", 1);", {}, True, []),
    "no using at all": (BOT % "var l = new List<decimal> { 1m }; Debug(l.Sum().ToString() + Math.Max(1, 2));", {}, True,
                        ["usual using directives: QuantConnect.Algorithm", "System.Collections.Generic", "System.Linq"]),
    "whole quantities": (HEAD + BOT % "int held = Portfolio[\"SPY\"].Quantity; held += Portfolio[\"SPY\"].Quantity;", {}, True, ["decimal to int"]),
    "tag before asynchronous": (HEAD + BOT % "Symbol s = \"SPY\"; StopMarketOrder(s, 1, 100m, string.Format(\"{0}\", 1)); SetHoldings(s, 0.5m, false, \"in\");", {}, True,
                                ["StopMarketOrder: argument tag by its name", "SetHoldings: argument tag by its name"]),
    "selector before resolution": (HEAD + BOT % "var v = SMA(\"SPY\", 20, Field.Volume);", {}, True, ["SMA: argument selector by its name"]),
    "renko of 2020": (HEAD.replace("Market;", "Market; using QuantConnect.Data.Consolidators;") +
                      BOT % "RenkoConsolidator<TradeBar> r = new RenkoConsolidator<TradeBar>(2m, x => x.Close, x => x.Volume);", {}, True, ["RenkoConsolidator is ClassicRenkoConsolidator"]),
    "generic composite": (HEAD + BOT % "CompositeIndicator<IndicatorDataPoint> c = null; Debug(\"\" + c);", {}, True, ["CompositeIndicator is not generic"]),
    "symbol of a text": (HEAD + BOT % "var s = new Symbol(\"AAPL\"); Debug(s.Value);", {}, True, ["Symbol.Create of a US share"]),
    "fee model of 2015": (HEAD + "using QuantConnect.Securities;\n" + BOT % "Securities[\"SPY\"].TransactionModel = new ConstantFeeTransactionModel(1.0m);", {}, True,
                          ["TransactionModel is FeeModel", "ConstantFeeTransactionModel is ConstantFeeModel"]),
    "log handler of a fork": (HEAD + "using QuantConnect.Logging; using QuantConnect.Util;\n" + BOT %
                              "int n = Portfolio[\"SPY\"].Quantity; ILogHandler l = Composer.Instance.GetExportedValueByTypeName<ILogHandler>(\"CustomFileLogHandler\"); l.Debug(\"x\");", {}, True,
                              ["log handler \"CustomFileLogHandler\""]),
    "a fork's own copy and a broken member": (HEAD + "using QuantConnect.Orders;\n" + BOT % "OrderStatus s = Helper.Of(); int n = Portfolio[\"SPY\"].Quantity; Debug(\"\" + s + n);", {
        "Common/Orders/OrderTypes.cs": "namespace QuantConnect.Orders { public enum OrderStatus { New, Filled } public enum OrderSignal { None } }",
        "Algorithm.CSharp/Helper.cs": "using QuantConnect.Orders; public static class Helper { public static OrderStatus Of() { return OrderStatus.New; } "
                                      "public static int Lost() { return NoSuchThing.Value; } }",
        "Tests/HelperTests.cs": "using NUnit.Framework; public class HelperTests { }"}, True,
        ["OrderTypes.cs: Lean's own OrderStatus", "Helper.cs: Lost throws when called"]),
    "a mistake stays one": (HEAD + BOT % "int held = \"three\"; NoSuchCall();", {}, False, []),
}


def main():
    wrong = 0
    with tempfile.TemporaryDirectory() as folder:
        for i, (name, (source, files, compiles, notes)) in enumerate(CASES.items()):
            here = Path(folder) / str(i)
            here.mkdir()
            (here / "bot.cs").write_text(source, encoding="utf-8")
            args = [str(TOOL), "compile", "--file", str(here / "bot.cs"), "--out", str(here / "bot.dll"), "--report", str(here / "report.json")]
            for path, text in files.items():
                p = here / "deps" / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
            if files:
                args += ["--deps", str(here / "deps")]
            subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True)
            report = json.loads((here / "report.json").read_text(encoding="utf-8"))
            said = [x[11:] for x in report["adapted"] if x.startswith("[OLD-LEAN] ")]
            missing = [n for n in notes if not any(n in x for x in said)]
            good = report["compiled"] == compiles and not missing and (bool(said) == bool(notes))
            wrong += not good
            print("ok  " if good else "FAIL", name, "" if good else (report["compiled"], said, missing, report["errors"][:3]))
    print("all passed" if not wrong else f"{wrong} failed")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
