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
"""Worker: run the MultiCharts .NET strategies of ONE corpus file (PowerLanguage .NET .cs) on QuantroLean and write a
result JSON.

  python -I -B run_mc.py --file <strategy.cs> --run-dir <empty folder>   (writes <run-dir>/result.json)
                         [--tool <MultiChartsCorpus.exe>] [--lean-data <folder>] [--period-start 2025-12-01]
                         [--period-end 2026-11-30] [--bars Minute,1] [--max-classes 2] [--run-timeout 480] [--trades]
                         [--equity] [--deps <folder>] [--keep-sandbox] [--reparse] [--param NAME=VALUE ...]

`MultiChartsCorpus compile` builds the file together with the PowerLanguage shim (src/MultiChartsShim) and the Lean
host (src/MultiChartsHost) into one assembly. --deps <folder>: <folder>/<stem of the file> holds .cs files of the
file's own repository it uses types of (its functions, helpers); they compile into the same assembly, a file of them
that does not compile is left out; when the file does not compile with them but does alone, it runs alone
(`compile.deps_ignored`). The file's file access is rewritten to the sandbox types of
tools/LeanCorpus/SandboxIO.cs (every path lands below out_<class>/sandbox_fs of the run, which starts empty); a file
that reaches the network, other processes, native code or a URL is refused. Each strategy class (leaf classes first)
then runs as one backtest of MultiChartsAlgorithm on ticks over the corpus test period: the corpus minute bars of SPY,
or of QQQ when the file speaks of the Nasdaq (nq, mnq, nasdaq, ndx, qqq), as tools/BotCorpus/lean_ticks.py writes them
(four ticks per minute bar). The strategy runs with its own default inputs on the --bars series.

[DAY-BARS] --bars Minute,N, Day,1 (a bar per session; a future's runs from 18:00 to 17:00 New York) or Week,1.

[STREAMS] --streams "2=Minute,5;3=Day,1" gives the chart further data series (BarsOfData(2) ...), the same symbol in
other resolutions. At a bar of data 1 their current bar is the last one that has ended by then.

[FUTURE] --future es (or nq, mes, mnq, gc ...: lean_ticks.FUTURES) runs it on a dated futures contract instead, with the
night session, the contract's tick size and point value and the bars' times in Chicago's zone; `auto` takes nq for a
file that speaks of the Nasdaq and es for another. The contract is the first quarterly one after --contract-end
(default: --period-end), the one lean_ticks.py wrote the folder's ticks for.

[RUN-PLAN] --plan <csv with stem;market;bars;streams;params>, one line per corpus file (stem = its name without .cs): the
futures root (empty: SPY or QQQ), --bars, --streams and --param values of that file, `|` between streams and between
values. A file without a line stops the run.

The conventions of a run where MultiCharts leaves a choice to the user's settings: 1 contract per order without a
size of its own, no second entry in the direction of a held position, special orders per position, the bars' times
in the exchange's time zone, the maximum bars back found automatically. [MBB-RERUN] A strategy that references more
bars back than the run allows restarts from the first bar with the larger number, as MultiCharts does; the host does
that itself while no order has been filled, and stops with "[MCHOST][MBB-RERUN] max bars back N" once one was - the
worker then runs the class again with max-bars-back N (at most 3 times).

Result: per class status (ok / error), trades, orders, net, the equity drawdown and statistics from Lean's result (the
same evaluation as run_lean.py), the closed trades with --trades, the daily equity with --equity (equity_<class>.csv),
the strategy's own trade count, bars, maximum bars back and restarts from the host's end line. An error names its stage
(compile, refused, initialize, runtime, timeout) and where it lies (strategy, missing-module - a type of the file's
repository the corpus does not hold, shim, lean, data)."""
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
import run_lean  # noqa: E402  (the evaluation of a Lean run folder is the same)
import active_run  # noqa: E402  [ACTIVE-TIMEOUT] the timeouts count processor time, not time on the wall
import lean_ticks  # noqa: E402  [FUTURE] the futures contracts it writes
from run_nt8 import compile_error, NASDAQ  # noqa: E402  (the same classification of a failed compilation)

REPO = HERE.parent.parent
DEFAULT_TOOL = REPO / "tools" / "MultiChartsCorpus" / "bin" / "Debug" / "MultiChartsCorpus.exe"
IDLE = run_lean.IDLE
END_LINE = re.compile(r"\[MCHOST\]\[END\] bars (\d+), max bars back (\d+), restarts (\d+), orders routed (\d+), "
                      r".*?strategy trades (\d+)(?:, entries of size zero (\d+))?")
RERUN = re.compile(r"\[MCHOST\]\[MBB-RERUN\] max bars back (\d+)(?: data (\d+))?")
MAX_RERUNS = 3


def compile_file(file: Path, rd: Path, args) -> dict:
    deps = Path(args.deps) / file.stem if args.deps else None
    if deps is None or not deps.is_dir():
        return compile_once(file, rd, args, None)
    comp = compile_once(file, rd, args, deps)
    if comp.get("compiled") and not comp.get("refused"):
        return comp
    # [DEPS-FALLBACK] the repository files the compiler kept can break a file that compiles on its own (a helper of
    # the repository using a file API the sandbox does not offer) or have it refused (a helper reaching native
    # code): then the file alone, when it compiles and is not refused on its own
    alone = compile_once(file, rd, args, None)
    if alone.get("compiled") and not alone.get("refused"):
        alone["deps_ignored"] = {"errors": comp.get("error_count"), "deps": comp.get("deps")}
        return alone
    return compile_once(file, rd, args, deps)


def compile_once(file: Path, rd: Path, args, deps: Path | None) -> dict:
    dll, report = rd / "strategy.dll", rd / "compile.json"
    cmd = [args.tool, "compile", "--file", str(file), "--out", str(dll), "--report", str(report)]
    # [FRAMEWORK-CASTS] MultiCharts .NET runs on the .NET Framework, whose cast of a value outside an integer's range (a size divided by
    # a stop distance of 0) gives int.MinValue, not int.MaxValue
    cmd += ["--framework-casts", "true"]
    if deps is not None:
        cmd += ["--deps", str(deps)]
    proc = None
    try:
        proc = active_run.run(cmd, cwd=str(rd), capture_output=True, timeout=300, creationflags=IDLE)
        return json.loads(report.read_text(encoding="utf-8"))
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        msg = str(e)
        if proc is not None:
            # [COMPILE-NO-REPORT] the tool ended without a report: keep its exit code and the end of its output
            raw = proc.stderr or proc.stdout or b""
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("oem" if os.name == "nt" else "latin-1", "replace")
            msg += f" (tool exit {proc.returncode}: {text.strip()[-300:]})"
        return {"compiled": False, "errors": [{"id": "tool", "file": "", "line": 0, "message": msg}],
                "refused": [], "strategies": []}


def run_class(cls: str, location: str, symbol: str, args, text: str) -> dict:
    rd = Path(args.run_dir)
    mbb, back = 0, {}
    for attempt in range(MAX_RERUNS + 1):
        res = run_once(cls, location, symbol, args, text, mbb, back)
        log_path = rd / f"out_{cls}" / "lean.log"
        log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        m = RERUN.search(log)
        if res.get("status") == "ok" or not m:
            break
        if m.group(2):
            back[int(m.group(2))] = int(m.group(1))
        else:
            mbb = int(m.group(1))
        res["mbb_rerun"] = int(m.group(1))
    if mbb:
        res["max_bars_back_start"] = mbb
    if back:
        res["stream_bars_back_start"] = back
    return res


def run_once(cls: str, location: str, symbol: str, args, text: str, mbb: int, back: dict) -> dict:
    rd = Path(args.run_dir)
    out_dir = rd / f"out_{cls}"
    if out_dir.is_dir():
        for f in out_dir.iterdir():   # a rerun starts with an empty result folder
            if f.is_file():
                f.unlink()
    out_dir.mkdir(exist_ok=True)
    parameters = {"strategy": cls, "symbol": symbol, "security-type": "Equity", "market": "usa",
                  "start": args.period_start, "end": args.period_end, "cash": "100000", "bars": args.bars,
                  "default-lots": "1", "max-entries": "1", "max-bars-back": str(mbb),
                  "no-buying-power-check": "true"}
    if args.streams:   # [STREAMS]
        parameters["streams"] = args.streams
        parameters["stream-bars-back"] = ";".join(f"{k}={v}" for k, v in back.items())
    contract = None
    if args.future:   # [FUTURE]
        root = args.future
        market, corpus_symbol = lean_ticks.FUTURES[root]
        expiry = lean_ticks.contract_expiry(datetime.date.fromisoformat(args.contract_end or args.period_end)).isoformat()
        parameters |= {"symbol": root.upper(), "security-type": "Future", "market": market, "contract-expiry": expiry, "bar-time-zone": "America/Chicago"}
        contract = {"root": root, "market": market, "corpus": corpus_symbol, "expiry": expiry,
                    "multiplier": lean_ticks.contract_spec(Path(args.lean_data), root)[1]}
    for item in args.param or []:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise SystemExit(f"--param needs NAME=VALUE, got {item!r}")
        parameters["p_" + name.strip()] = value.strip()
    corpus = {
        "algorithm-type-name": "QuantroLean.MultiChartsHost.MultiChartsAlgorithm", "algorithm-id": cls,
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
    res = {"class": cls, "status": "error", "symbol": symbol}
    if contract:
        res["contract"] = contract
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
        bars, mbb, restarts, routed, trades, empty = (int(g or 0) for g in end.groups())
        res.update(strategy_trades=trades, bars_processed=bars, max_bars_back=mbb, mbb_restarts=restarts,
                   orders_routed=routed, entries_of_size_zero=empty)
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
    ap.add_argument("--bars", default="Minute,1")
    ap.add_argument("--plan", help="csv stem;market;bars;streams;params: the chart and the inputs per file")
    ap.add_argument("--streams", help="the chart's further data series, the symbol in other resolutions: 2=Minute,5;3=Day,1")
    ap.add_argument("--future", choices=["auto", *lean_ticks.FUTURES], help="run on this futures root (auto: nq or es, by the file's words)")
    ap.add_argument("--contract-end", help="the day whose next quarterly expiry names the contract of the tick files (default: --period-end)")
    ap.add_argument("--max-classes", type=int, default=2)
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE",
                    help="set an [Input] of the strategy before the run (repeatable)")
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
    file = Path(args.file).resolve()
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    if args.reparse:
        reparse(rd, args, text)
        return
    out = {"file": str(file), "status": "error"}
    run_file(file, rd, args, text, out)
    (rd / "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


def run_file(file: Path, rd: Path, args, text: str, out: dict) -> None:
    """compile `file` and run its strategy classes; `text` (the source the symbol is chosen by) and the results go
    into `out`"""
    symbol = "QQQ" if NASDAQ.search(text) else "SPY"
    if args.plan:   # [RUN-PLAN]
        stem = Path(args.file).stem     # the corpus file; `file` may be its translation
        with open(args.plan, encoding="utf-8-sig", newline="") as f:
            line = [r for r in csv.DictReader(f, delimiter=";") if r["stem"] == stem]
        if len(line) != 1:
            raise SystemExit(f"{args.plan}: {len(line)} lines for {stem}, expected one")
        args.future, args.bars, args.streams = line[0]["market"], line[0]["bars"], line[0]["streams"].replace("|", ";")
        args.param = (args.param or []) + [p for p in line[0]["params"].split("|") if p]
    if args.future == "auto":
        args.future = {"QQQ": "nq", "SPY": "es"}[symbol]
    if args.future:
        symbol = args.future.upper()
    out.update(symbol=symbol, bars=args.bars, streams=args.streams or "", period=[args.period_start, args.period_end])
    t0 = time.time()
    comp = compile_file(file, rd, args)
    out["compile"] = {k: comp.get(k) for k in ("compiled", "error_count", "errors", "refused", "deps", "deps_dropped",
                                                "deps_ignored", "sandbox_io", "framework_casts")}
    strategies = sorted(comp.get("strategies") or [], key=lambda s: not s.get("leaf"))
    classes = [s["name"] for s in strategies]
    out["classes_found"] = classes
    iog = [s["name"] for s in strategies if s.get("iog")]
    if iog:
        # [IOG] intra-bar order generation: the run calculates these strategies once per bar, at its close
        out["iog_as_bar_close"] = iog
    if comp.get("refused"):
        out.update(status="refused", stage="refused", error={"msg": "; ".join(comp["refused"][:5]), "where": "refused"})
    elif not comp.get("compiled"):
        out.update(stage="compile", error=compile_error(comp))
    elif not classes:
        out["status"] = "no_strategy"
    else:
        results = [run_class(cls, str(rd / "strategy.dll"), symbol, args, text) for cls in classes[:args.max_classes]]
        out["results"] = results
        out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "error"
    out["seconds"] = round(time.time() - t0, 1)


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
        res = {"class": cls, "status": "error", "symbol": old.get("symbol"), "exit": old.get("exit"),
               "seconds": old.get("seconds")}
        if old.get("contract"):
            res["contract"] = old["contract"]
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
