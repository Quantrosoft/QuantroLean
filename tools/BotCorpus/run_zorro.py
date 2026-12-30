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
"""Worker: run ONE Zorro script (lite-C .c) on QuantroLean and write a result JSON.

  python -I -B run_zorro.py --file <script.c> --run-dir <empty folder>   (writes <run-dir>/result.json)
                            [--tool <ZorroCorpus.exe>] [--lean-data <folder>] [--period-start 2025-12-01]
                            [--period-end 2026-11-30] [--default-asset EUR/USD] [--run-timeout 480] [--trades]
                            [--equity] [--deps <folder>] [--keep-sandbox] [--reparse] [--param NAME=VALUE ...]

tools/LiteC/litec_translate.py translates the script into C# (`strategy.cs` in the run folder), `ZorroCorpus compile`
builds it together with the Zorro shim (src/ZorroShim) and the Lean host (src/ZorroHost) into one assembly, and
`ZorroCorpus run` runs it as one backtest of ZorroAlgorithm on the minute quote bars of the Lean data folder. The
script chooses its assets and its bar period itself; its own StartDate and EndDate are replaced by the period, its
lookback lies before the period where the data folder reaches back that far. --deps <folder>: <folder>/<stem of the
file> holds the header files of the script's own repository it includes.

[LOOKBACK-RERUN] A script that asks for a longer lookback only while it runs (an indicator behind a condition) stops
with "[ZHOST][LOOKBACK-RERUN] lookback N"; the worker then runs it again with min-lookback N (at most 3 times).

Result: status ok / error / refused / no_strategy, trades, orders, net, the equity drawdown and statistics from Lean's
result (the same evaluation as run_lean.py), the closed trades with --trades, the daily equity of the period with
--equity (equity_ZorroStrategy.csv), the assets, those without data (assets_missing), the bar period, the lookback, the
script's trade count and the shim's notes. An error names its stage (translate, compile, data, quit, initialize, runtime,
timeout) and where it lies (translator, missing-module - a header of the script's repository -, strategy, shim, lean,
data). What a backtest without the platform cannot do (a trained model, option chains, the network, a DLL of the
script) is refused before it runs."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "LiteC"))
import run_lean  # noqa: E402  (the evaluation of a Lean run folder is the same)
import active_run  # noqa: E402  [ACTIVE-TIMEOUT] the timeouts count processor time, not time on the wall
import litec_translate  # noqa: E402

REPO = HERE.parent.parent
DEFAULT_TOOL = REPO / "tools" / "ZorroCorpus" / "bin" / "Release" / "ZorroCorpus.exe"
IDLE = run_lean.IDLE
CLS = "ZorroStrategy"
MAX_RERUNS = 3
RERUN = re.compile(r"\[ZHOST\]\[LOOKBACK-RERUN\] lookback (\d+)")
# [CASH] Lean ends a backtest whose equity reaches zero, whatever the margin model says; the platform goes on (Capital 0 is
# its default) and the volumes come from the script's own Capital, not from Lean's cash. So Lean gets cash that no script
# uses up, and the result states the equity from START_VALUE on
LEAN_CASH, START_VALUE = 1_000_000_000, 100_000
ASSETS = re.compile(r"\[ZHOST\] assets (.*?); bar (\d+) minute\(s\), lookback (\d+) bars, data from ([\d-]+)")
MISSING = re.compile(r"\[ZHOST\]\[NO-DATA\] (?!no asset)([^\r\n]*)")
NOTE = re.compile(r"\[ZHOST\]\[NOTE\] ([^\r\n]*)")
QUIT = re.compile(r"\[ZHOST\]\[QUIT\] ([^\r\n]*)")
END = re.compile(r"\[ZHOST\]\[END\] bars (\d+), bar (\d+) min, lookback (\d+), minutes (\d+), trades (\d+), skipped (\d+), "
                 r"orders routed (\d+), trading from ([\d-]+), last minute ([\d-]+ [\d:]+)Z")


def compile_script(source: Path, rd: Path, args) -> dict:
    dll, report = rd / "strategy.dll", rd / "compile.json"
    proc = None
    try:
        proc = active_run.run([args.tool, "compile", "--file", str(source), "--out", str(dll), "--report", str(report)],
                              cwd=str(rd), capture_output=True, timeout=300, creationflags=IDLE)
        return json.loads(report.read_text(encoding="utf-8"))
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        msg = str(e)
        if proc is not None:   # the tool ended without a report: its exit code and the end of its output
            msg += f" (tool exit {proc.returncode}: {(proc.stderr or proc.stdout or b'').decode('utf-8', 'replace').strip()[-300:]})"
        return {"compiled": False, "error_count": 1, "errors": [{"id": "tool", "line": 0, "message": msg}]}


def run_script(args) -> dict:
    rd = Path(args.run_dir)
    lookback = 0
    for _ in range(MAX_RERUNS + 1):
        res = run_once(args, lookback)
        m = RERUN.findall(read_log(rd / f"out_{CLS}"))
        if res.get("status") == "ok" or not m or int(m[-1]) <= lookback:
            break
        lookback = int(m[-1])
    if lookback:
        res["min_lookback"] = lookback
    return res


def run_once(args, lookback: int) -> dict:
    rd = Path(args.run_dir)
    out_dir = rd / f"out_{CLS}"
    if out_dir.is_dir():
        for f in out_dir.iterdir():   # a rerun starts with an empty result folder
            if f.is_file():
                f.unlink()
    out_dir.mkdir(exist_ok=True)
    parameters = {"start": args.period_start, "end": args.period_end, "cash": str(LEAN_CASH),
                  "default-asset": args.default_asset, "min-lookback": str(lookback)}
    if args.asset_lists:
        with open(args.asset_lists, encoding="utf-8", newline="") as f:
            parameters["asset-lists"] = ";".join(f"{r['list']}={r['assets']}" for r in csv.DictReader(f, delimiter=";"))
    for item in args.param or []:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise SystemExit(f"--param needs NAME=VALUE, got {item!r}")
        parameters[name.strip()] = value.strip()
    corpus = {
        "algorithm-type-name": "QuantroLean.ZorroHost.ZorroAlgorithm", "algorithm-id": CLS,
        "algorithm-language": "CSharp", "algorithm-location": str(rd / "strategy.dll"),
        "data-folder": str(Path(args.lean_data)) + os.sep, "results-destination-folder": str(out_dir),
        "object-store-root": str(rd / "storage"), "log-handler": "QuantConnect.Logging.ConsoleLogHandler",
        # no corpus-period-*: they would move the start of the data to the start of the test and cut the lookback off
        "corpus-redirect-log": str(out_dir / "redirects.txt"), "show-missing-data-logs": False,
        "debugging": False, "close-automatically": True, "parameters": parameters,
    }
    (rd / f"corpus_{CLS}.json").write_text(json.dumps(corpus, indent=1), encoding="utf-8")
    tool = Path(args.tool)
    cmd = [str(tool), "run", "--config", str(tool.parent / "config.json"), "--corpus", str(rd / f"corpus_{CLS}.json")]
    env = dict(os.environ)
    sandbox = run_lean.sandbox_env(env, out_dir)   # [SANDBOX-IO]
    t0 = time.time()
    res = {"class": CLS, "status": "error"}
    try:
        with open(out_dir / "lean.log", "w", encoding="utf-8", errors="replace") as log:
            p = active_run.run(cmd, cwd=str(rd), env=env, stdout=log, stderr=subprocess.STDOUT,
                               timeout=args.run_timeout, creationflags=IDLE)
        res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["stage"] = "timeout"
    res["seconds"] = round(time.time() - t0, 1)
    run_lean.sandbox_done(res, sandbox, args.keep_sandbox)
    return run_lean.slim(evaluate(res, out_dir, args), CLS, out_dir, args)


def read_log(out_dir: Path) -> str:
    path = out_dir / "lean.log"
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def evaluate(res: dict, out_dir: Path, args) -> dict:
    res = run_lean.evaluate(res, CLS, out_dir, args, "")
    if res.get("start_value"):
        # [CASH] back to the start value the result states
        shift = res["start_value"] - START_VALUE
        res["start_value"] = float(START_VALUE)
        res["equity_dd_pct_start"] = round(res["equity_dd"] / START_VALUE * 100, 2)
        for k in ("Net Profit", "Drawdown", "Sharpe Ratio", "Sortino Ratio", "Compounding Annual Return"):
            res["stats"].pop(k, None)
        path = out_dir.parent / res.get("equity_file", "-")
        if path.exists():
            head, *rows = path.read_text(encoding="utf-8").splitlines()
            # [EQUITY-FROM-START] without the days of the lookback, on which nothing can trade
            rows = [(d, float(v) - shift) for d, v in (r.split(",") for r in rows) if d >= args.period_start]
            path.write_text("\n".join([head] + [f"{d},{v:.2f}" for d, v in rows]) + "\n", encoding="utf-8", newline="\n")
    log = read_log(out_dir)
    m = ASSETS.search(log)
    if m:
        res.update(symbol=m[1], assets=m[1].split(", "), bar_minutes=int(m[2]), lookback=int(m[3]), data_from=m[4])
    m = MISSING.search(log)
    if m:
        res["assets_missing"] = m[1].split(", ")
    end = END.search(log)
    if end:
        res.update(bars_processed=int(end[1]), bar_minutes=int(end[2]), lookback=int(end[3]), minutes=int(end[4]),
                   strategy_trades=int(end[5]), skipped_trades=int(end[6]), orders_routed=int(end[7]), last_minute_utc=end[9])
    notes = list(dict.fromkeys(NOTE.findall(log)))
    if notes:
        res["notes"] = notes[:40]
    quits = QUIT.findall(log)
    if quits:
        res["quit"] = quits[0][:300]
    err = res.get("error")
    if err and err["type"] != "Timeout":
        # what stopped the run lies where the message says: the host and the shim mark their own
        msg = err["msg"] + " " + err.get("tb", "")
        if "[NO-DATA] no asset" in msg:
            res["stage"], err["where"] = "data", "data"
        elif "[ZHOST][QUIT]" in msg:
            res["stage"], err["where"] = "quit", "strategy"
        elif re.search(r"\[(ZSHIM|ZHOST|MIRROR-FILLS)\]", msg):
            err["where"] = "shim"
    return res


def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data_pairs"))
    ap.add_argument("--deps", default=None)  # folder of repository header folders, one per corpus file stem
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--default-asset", default="EUR/USD", help="the asset of a script that selects none")
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--asset-lists", help="table list;assets (names with commas): the asset lists the scripts' authors made")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE", help="a parameter of the host (repeatable)")
    ap.add_argument("--keep-sandbox", action="store_true",
                    help="keep the files a script wrote (out_ZorroStrategy/sandbox_fs); by default only count and size")
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (log and Lean result files) without running anything")
    return ap


def main():
    args = arg_parser().parse_args()
    rd = Path(args.run_dir).resolve()
    rd.mkdir(parents=True, exist_ok=True)
    args.run_dir = str(rd)
    path = rd / "result.json"
    if args.reparse:
        if path.exists():
            out = json.loads(path.read_text(encoding="utf-8"))
            args.period_start, args.period_end = out["period"]
            old = (out.get("results") or [None])[0]
            if old and not old.get("slim") and (rd / f"out_{CLS}").is_dir():   # [SLIM] its files are gone
                res = {"class": CLS, "status": "error", "exit": old.get("exit"), "seconds": old.get("seconds")}
                if old.get("stage") == "timeout" or (old.get("error") or {}).get("type") == "Timeout":
                    res["stage"] = "timeout"
                if old.get("min_lookback"):
                    res["min_lookback"] = old["min_lookback"]
                out["results"] = [evaluate(res, rd / f"out_{CLS}", args)]
                out["status"] = out["results"][0]["status"]
            out["reparsed"] = True
            path.write_text(json.dumps(out, default=str), encoding="utf-8")
        return
    file = Path(args.file).resolve()
    out = {"file": str(file), "status": "error", "period": [args.period_start, args.period_end]}
    t0 = time.time()
    deps = Path(args.deps) / file.stem if args.deps else None
    try:
        cs, report = litec_translate.translate(file.read_text(encoding="utf-8-sig", errors="replace"),
                                               deps if deps is not None and deps.is_dir() else None)
    except litec_translate.LiteCError as e:
        cs = ""
        if e.kind == "no_strategy":
            out.update(status="no_strategy", stage="translate", error={"msg": f"[LITEC] {e}", "where": "strategy"})
        elif e.kind == "not_runnable":
            out.update(status="refused", stage="refused", error={"msg": f"[LITEC] {e}", "where": "refused"})
        else:
            header = "file not found" in str(e)
            out.update(stage="translate", error={"msg": f"[LITEC] {e}", "where": "missing-module" if header else "translator"})
    if cs:
        source = rd / "strategy.cs"
        source.write_text(cs, encoding="utf-8", newline="\n")
        out["translation"] = report
        comp = compile_script(source, rd, args)
        out["compile"] = {k: comp.get(k) for k in ("compiled", "error_count", "errors")}
        out["classes_found"] = [CLS]
        if not comp.get("compiled"):
            first = (comp.get("errors") or [{"message": "no compile report"}])[0]
            out.update(stage="compile", error={"msg": f"{first.get('id', '')} line {first.get('line', 0)}: "
                                                      f"{first.get('message', '')}"[:500], "where": "translator"})
        else:
            res = run_script(args)
            out.update(results=[res], status=res["status"])
    out["seconds"] = round(time.time() - t0, 1)
    path.write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
