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
"""Worker: run the EasyLanguage strategies of ONE corpus file (.els as text) on QuantroLean and write a result JSON.

  python -I -B run_el.py --file <strategy.els> --run-dir <empty folder>   (writes <run-dir>/result.json)
                         [--functions <folder>] [the options of run_mc.py]

tools/EasyLanguage/el_translate.py translates the file's strategies (and the functions of the file they call) into
MultiCharts .NET studies of the shim (`strategy.cs` in the run folder); they compile and run as run_mc.py runs a
MultiCharts .NET file (--functions: <folder>/<stem of the file> holds the text files of the functions of its repository it
calls; a file `of data2` needs --streams), with its conventions (1 contract per order, no second entry in the same direction, the maximum
bars back found automatically). Each strategy of the file runs on its own. A file the translator does not handle ends
with stage "translate" and the construct it stopped on (where "translator"); a file without an order statement is
"no_strategy". The result adds `translation`: per study of the file its class, status and the functions it calls.

[SIZE-ZERO] A strategy that sizes its orders from an amount of money (investment / (range * point value)) and never gets
to one contract with it runs again with a hundred times the amount (`money_times` in the result): the inputs and variables
named after money that the file sets to a number."""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "EasyLanguage"))
import run_mc  # noqa: E402
import el_translate  # noqa: E402
from el_parse import ElError  # noqa: E402

MONEY = re.compile(r"(?im)^(\s*(?:v_)?\w*(?:invest|equity|capital|dollar|money|risk)\w* = (?:new VariableSeries<double>\(this, )?)(\d+(?:\.\d+)?)(\)?;)")
MONEY_TIMES = 100


def only_size_zero(out: dict) -> bool:
    """no strategy of the file traded, and one had entries due that came to no contract"""
    results = out.get("results") or []
    return any(r.get("entries_of_size_zero") for r in results) and not any(r.get("trades") for r in results)


def main():
    ap = run_mc.arg_parser()
    ap.add_argument("--functions", help="folder of the companion functions: <folder>/<stem>/<Name>.txt")
    args = ap.parse_args()
    rd = Path(args.run_dir).resolve()
    rd.mkdir(parents=True, exist_ok=True)
    args.run_dir = str(rd)
    file = Path(args.file).resolve()
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    if args.reparse:
        run_mc.reparse(rd, args, text)
        return
    out = {"file": str(file), "status": "error", "bars": args.bars, "period": [args.period_start, args.period_end]}
    t0 = time.time()
    try:
        cs, report = el_translate.translate(text, el_translate.folder_functions(
            Path(args.functions) / file.stem if args.functions else None))
    except ElError as e:
        cs, report = "", []
        out.update(stage="translate", error={"msg": f"[ELTR] {e}", "where": "translator"})
    out["translation"] = report
    strategies = [r for r in report if r["kind"] == "strategy"]
    if cs:
        target = rd / "strategy.cs"
        target.write_text(cs, encoding="utf-8")
        run_mc.run_file(target, rd, args, text, out)
        if only_size_zero(out):
            more, n = MONEY.subn(lambda m: m[1] + str(float(m[2]) * MONEY_TIMES) + m[3], cs)
            if n:
                target.write_text(more, encoding="utf-8")
                args.plan = None        # its line is in args already
                run_mc.run_file(target, rd, args, text, out)
                out["money_times"] = MONEY_TIMES
    elif "stage" not in out:
        if not strategies:
            out["status"] = "no_strategy"
        else:
            first = next(r for r in strategies if r["status"] != "ok")
            out.update(stage="translate", error={"msg": f"[ELTR] {first['class']}: {first['error']}",
                                                 "where": "translator"})
    out["seconds"] = round(time.time() - t0, 1)
    (rd / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
