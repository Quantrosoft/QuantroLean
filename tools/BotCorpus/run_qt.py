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
"""Worker: run the Quantower strategies of ONE corpus file (C#, Quantower Algo) on QuantroLean and write a result JSON.

  python -I -B run_qt.py --file <strategy.cs> --run-dir <empty folder>   (writes <run-dir>/result.json)
                         [--tool <QuantowerCorpus.exe>] [--lean-data <folder>] [--period-start 2025-12-01]
                         [--period-end 2026-11-30] [--history-days 20] [--plan <plan.csv>] [--root mes]
                         [--bars-period MIN5] [--time-zone America/New_York] [--real-ticks] [--offset-in-price]
                         [--default-tif Day|GTC] [--restart-daily]
                         [--max-classes 2] [--run-timeout 900] [--trades] [--equity] [--slim] [--deps <folder>]
                         [--keep-sandbox] [--reparse] [--param NAME=VALUE ...]

`QuantowerCorpus compile` builds the file together with the Quantower shim (src/QuantowerShim) and the Lean host
(src/QuantowerHost) into one assembly. The file's clock, timers, delays and threads follow the run's time, its file
access goes to the run's sandbox folder, its network requests fail as on a computer without a network; a file that starts
other processes or calls native code is refused. --deps <folder>: <folder>/<stem of the file> holds .cs files of the file's own repository it uses types of;
they compile into the same assembly, one that does not compile is left out; when the file does not compile with them but
does alone, it runs alone (`compile.deps_ignored`). Each strategy class (leaf classes first) then runs as one backtest
of QuantowerAlgorithm over the period, on the dated futures contract of a root as tools/BotCorpus/lean_ticks.py
--futures wrote its ticks (the paths of 1-minute bars; --real-ticks: recorded trades and quotes).

[RUN-PLAN] --plan <csv with stem;root;period;zone;symbols;params>, one line per corpus file (stem = its name without .cs): the
futures root the file runs on, the bar period its Period inputs get (empty: what the strategy sets), the time zone of the
author's platform, which of its Symbol inputs get another root (`SymbolES=es,SymbolNQ=nq`; `QqqSymbol=`: none; every other one gets `root`),
and inputs the author leaves to the user, without which it cannot trade (`Quantity=1,...`). A file without a line stops the run. Without a plan --root, --bars-period and --time-zone say it.

The first --history-days days are only stored: GetHistory finds them, the strategy starts after them. A strategy trades
its own default quantity; Lean checks no buying power.

Result: per class status (ok / error), trades, orders, net, the equity drawdown and statistics from Lean's result (the
same evaluation as run_lean.py), the closed trades with --trades, the daily equity with --equity (equity_<class>.csv),
the host's end line with what the strategy asked for that the run does not have (order book, longer history), and the
exceptions its handlers raised. An error names its stage (compile, refused, initialize, runtime, timeout) and where it
lies (strategy, missing-module - a type of the file's repository the corpus does not hold, shim, lean, data)."""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lean_ticks  # noqa: E402  [RUN-PLAN] the futures contracts it writes
import run_lean  # noqa: E402  (the evaluation of a Lean run folder is the same)
import active_run  # noqa: E402  [ACTIVE-TIMEOUT] the timeouts count processor time, not time on the wall
from run_mc import compile_file  # noqa: E402  (the same call of the corpus tool)
from run_nt8 import compile_error  # noqa: E402  (the same classification of a failed compilation)

REPO = HERE.parent.parent
DEFAULT_TOOL = REPO / "tools" / "QuantowerCorpus" / "bin" / "Release" / "QuantowerCorpus.exe"
IDLE = run_lean.IDLE
END_LINE = re.compile(r"\[QTHOST\]\[END\] (.*)")
CLOSED = re.compile(r"positions closed (\d+)")
SHIM_EXCEPTIONS = re.compile(r"\[SHIM\] EXCEPTIONS (\d+) x (.*)")
FIRST_EXCEPTION = re.compile(r"\[SHIM\] EXCEPTION (.*)")
COUNTS = re.compile(r"\[QTHOST\]\[COUNT\] (\d+) x (.*)")


def contract_of(root: str, args) -> dict:
    if root not in lean_ticks.FUTURES:
        raise SystemExit(f"no futures ticks for root {root!r}")
    market, corpus_symbol = lean_ticks.FUTURES[root]
    return {"root": root, "market": market, "corpus": corpus_symbol,
            "expiry": lean_ticks.contract_expiry(datetime.date.fromisoformat(args.period_end)).isoformat(),
            "multiplier": lean_ticks.contract_spec(Path(args.lean_data), root)[1], "time_zone": args.time_zone}


def run_class(cls: str, location: str, args, text: str) -> dict:
    rd = Path(args.run_dir)
    out_dir = rd / f"out_{cls}"
    out_dir.mkdir(exist_ok=True)
    contract = contract_of(args.root, args)
    inputs = [p.split("=") for p in args.symbols.split(",") if p.strip()]
    others = [contract_of(r, args) for r in sorted({r.strip().lower() for _, r in inputs} - {args.root, ""})]
    parameters = {"strategy": cls, "symbol": args.root.upper(), "security-type": "Future", "market": contract["market"],
                  "contract-expiry": contract["expiry"], "extended-market-hours": "true",
                  "start": args.period_start, "end": args.period_end, "cash": "100000",
                  "history-days": str(args.history_days), "platform-time-zone": args.time_zone,
                  "bar-path-ticks": "false" if args.real_ticks else "true",
                  "offset-in-ticks": "false" if args.offset_in_price else "true", "no-buying-power-check": "true",
                  "default-time-in-force": args.default_tif, "restart-daily": "true" if args.restart_daily else "false"}
    if args.bars_period:
        parameters["period"] = args.bars_period
    if others:
        parameters["more-symbols"] = ";".join(f"{c['root'].upper()},Future,{c['market']},{c['expiry']}" for c in others)
        contract["others"] = others
    if inputs:
        parameters["symbol-inputs"] = ";".join(f"{n.strip()}={r.strip().upper()}" for n, r in inputs)
    for item in args.param or []:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise SystemExit(f"--param needs NAME=VALUE, got {item!r}")
        parameters["p_" + name.strip()] = value.strip()
    corpus = {
        "algorithm-type-name": "QuantroLean.QuantowerHost.QuantowerAlgorithm", "algorithm-id": cls,
        "algorithm-language": "CSharp", "algorithm-location": location,
        "data-folder": str(Path(args.lean_data)) + os.sep, "results-destination-folder": str(out_dir),
        "object-store-root": str(rd / "storage"), "log-handler": "QuantConnect.Logging.ConsoleLogHandler",
        "corpus-period-start": args.period_start, "corpus-period-end": args.period_end,
        "corpus-redirect-log": str(out_dir / "redirects.txt"), "show-missing-data-logs": False,
        "debugging": False, "close-automatically": True,
        "parameters": parameters,
    }
    (rd / f"corpus_{cls}.json").write_text(json.dumps(corpus, indent=1), encoding="utf-8")
    tool = Path(args.tool)
    cmd = [str(tool), "run", "--config", str(tool.parent / "config.json"), "--corpus", str(rd / f"corpus_{cls}.json")]
    t0 = time.time()
    res = {"class": cls, "status": "error", "symbol": args.root.upper(), "contract": contract}
    env = dict(os.environ)
    sandbox = run_lean.sandbox_env(env, out_dir)   # [SANDBOX-IO]
    try:
        with open(out_dir / "lean.log", "w", encoding="utf-8", errors="replace") as log:
            p = active_run.run(cmd, cwd=str(rd), env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=args.run_timeout, creationflags=IDLE)
        res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["stage"] = "timeout"
    res["seconds"] = round(time.time() - t0, 1)
    run_lean.sandbox_done(res, sandbox, args.keep_sandbox)
    return run_lean.slim(evaluate(res, cls, out_dir, args, text), cls, out_dir, args)


def evaluate(res: dict, cls: str, out_dir: Path, args, text: str) -> dict:
    res = run_lean.evaluate(res, cls, out_dir, args, text)
    log_path = out_dir / "lean.log"
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    end = END_LINE.search(log)
    if end:
        res["host_end"] = end.group(1).strip()
        res["strategy_trades"] = int(CLOSED.search(res["host_end"]).group(1))
    counts = {what.strip(): int(n) for n, what in COUNTS.findall(log)}
    if counts:
        res["host_counts"] = counts
    raised = [(int(n), what.strip()) for n, what in SHIM_EXCEPTIONS.findall(log)]
    first = [m.strip()[:300] for m in FIRST_EXCEPTION.findall(log)]
    if raised or first:
        res["strategy_exceptions"] = sum(n for n, _ in raised) or len(first)
        res["exception_samples"] = first[:5]
    return res


def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data"))
    ap.add_argument("--deps", default=None)  # folder of repository file folders, one per corpus file stem
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--history-days", type=int, default=20, help="days at the start whose data is only stored")
    ap.add_argument("--plan", default=None, help="csv stem;root;period;zone;symbols;params [RUN-PLAN]")
    ap.add_argument("--root", default="mes", help="futures root without a plan")
    ap.add_argument("--bars-period", default="", help="a Period (MIN5) for the strategy's Period inputs")
    ap.add_argument("--time-zone", default="America/New_York", help="the zone the platform is set to")
    ap.add_argument("--real-ticks", action="store_true",
                    help="the Lean data holds recorded trades and quotes, not the bar paths of lean_ticks.py")
    ap.add_argument("--offset-in-price", action="store_true",
                    help="a stop loss / take profit given as an offset is a price distance, not ticks")
    ap.add_argument("--default-tif", choices=("Day", "GTC"), default="Day",
                    help="what an order without a time in force is: a day order or one that stays until cancelled")
    ap.add_argument("--restart-daily", action="store_true",
                    help="start the strategy again at each new trading day it begins without a position (authors whose "
                         "daily counters are never reset start theirs every day)")
    ap.add_argument("--max-classes", type=int, default=2)
    ap.add_argument("--run-timeout", type=int, default=900)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE",
                    help="set an [InputParameter] of the strategy before the run (repeatable)")
    ap.add_argument("--keep-sandbox", action="store_true",
                    help="keep the files a strategy wrote (out_<class>/sandbox_fs); by default only their count and size")
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (logs and Lean result files) without running anything")
    return ap


def main():
    args = arg_parser().parse_args()
    rd = Path(args.run_dir).resolve()
    rd.mkdir(parents=True, exist_ok=True)
    args.run_dir = str(rd)
    args.symbols = ""
    file = Path(args.file).resolve()
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    if args.plan:   # [RUN-PLAN]
        with open(args.plan, encoding="utf-8-sig", newline="") as f:
            line = [r for r in csv.DictReader(f, delimiter=";") if r["stem"] == file.stem]
        if len(line) != 1:
            raise SystemExit(f"{args.plan}: {len(line)} lines for {file.stem}, expected one")
        line = line[0]
        args.root, args.bars_period, args.symbols = line["root"].lower(), line["period"], line["symbols"]
        args.time_zone = line["zone"] or args.time_zone
        args.param = [p for p in (line.get("params") or "").split(",") if p.strip()] + (args.param or [])
    if args.reparse:
        reparse(rd, args, text)
        return
    out = {"file": str(file), "status": "error", "symbol": args.root.upper(), "bars": args.bars_period or "own",
           "period": [args.period_start, args.period_end]}
    t0 = time.time()
    comp = compile_file(file, rd, args)
    out["compile"] = {k: comp.get(k) for k in ("compiled", "error_count", "errors", "refused", "deps", "deps_dropped",
                                                "deps_ignored", "sandbox_io", "sim_clock", "implicit_usings")}
    classes = [s["name"] for s in sorted(comp.get("strategies") or [], key=lambda s: not s.get("leaf"))]
    out["classes_found"] = classes
    if comp.get("refused"):
        out.update(status="refused", stage="refused", error={"msg": "; ".join(comp["refused"][:5]), "where": "refused"})
    elif not comp.get("compiled"):
        out.update(stage="compile", error=compile_error(comp))
    elif not classes:
        out["status"] = "no_strategy"
    else:
        results = [run_class(cls, str(rd / "strategy.dll"), args, text) for cls in classes[:args.max_classes]]
        out["results"] = results
        out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "error"
    out["seconds"] = round(time.time() - t0, 1)
    (rd / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def reparse(rd: Path, args, text: str) -> None:
    path = rd / "result.json"
    if not path.exists():
        return
    out = json.loads(path.read_text(encoding="utf-8"))
    results = []
    for old in out.get("results") or []:
        cls = old.get("class")
        out_dir = rd / f"out_{cls}"
        if not cls or not out_dir.is_dir() or old.get("slim"):   # [SLIM] its files are gone, its figures stay
            results.append(old)
            continue
        res = {k: old.get(k) for k in ("class", "symbol", "contract", "exit", "seconds")}
        res["status"] = "error"
        if old.get("stage") == "timeout" or (old.get("error") or {}).get("type") == "Timeout":
            res["stage"] = "timeout"
        results.append(evaluate(res, cls, out_dir, args, text))
    if results:
        out["results"] = results
        out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "error"
    out["reparsed"] = True
    path.write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
