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
"""Worker: run the trading studies of ONE Sierra Chart file (ACSIL, C++) on QuantroLean and write a result JSON.

  python -I -B run_sierra.py --file <studies.cpp> --run-dir <empty folder>   (writes <run-dir>/result.json)
                          [--markets US500,NAS100:15] [--tool <SierraCorpus.exe>] [--clang <clang++>] [--lean-data <folder>]
                          [--period-start 2025-12-01] [--period-end 2026-11-30] [--warmup-days 60] [--session HH:MM-HH:MM]
                          [--volume-dir <folder>] [--plan <csv>] [--deps <folder>] [--studies scsf_A,scsf_B] [--run-timeout 480]
                          [--input N=VALUE ...] [--param NAME=VALUE ...] [--trades] [--equity] [--slim] [--keep-sandbox] [--reparse]

clang reads the file against the shim's headers (src/SierraShim/include) and writes its syntax tree, nothing else: no code of a
study is ever built or run as a program. `SierraCorpus read` names the studies in the tree; those that can send an order are run,
each as one backtest of SierraAlgorithm (src/SierraHost) per market on the minute bars of the Lean data folder. A study names no
market and mostly no bar size: --markets lists the markets, each with its bar minutes after a colon (default 5), and every study
on every market is a result of its own, class `<study>_<market>_<minutes>`. --plan <csv> (sha256;study;markets;session;settings,
separated by ';', ',' between the settings) sets them per file and, if the row names one, per study: settings are the study's inputs
`i:N=VALUE`, what stands for another study of the chart `s:N=sma:20`, and host parameters as tick=0.25 or
time-zone=America/Chicago (the clock the author's times are in; default New York). --deps <folder>:
<folder>/<stem of the file> holds the files the study includes; its *.cpp are read with it.

Result: status ok / error / no_strategy, trades, orders, net, the equity drawdown and statistics from Lean's result (the same
evaluation as run_lean.py), the closed trades with --trades, the daily equity of the period with --equity, the bars, the calls of
the study, `refused` the orders the platform's rules skipped, the notes of the shim and the first lines the study logged. An error
names its stage (read, data, initialize, runtime, timeout) and where it lies (strategy, shim, lean, data)."""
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
import run_lean  # noqa: E402  (the evaluation of a Lean run folder is the same)
import active_run  # noqa: E402  [ACTIVE-TIMEOUT] the timeouts count processor time, not time on the wall

REPO = HERE.parent.parent
DEFAULT_TOOL = REPO / "tools" / "SierraCorpus" / "bin" / "Release" / "SierraCorpus.exe"
DEFAULT_INCLUDE = REPO / "src" / "SierraShim" / "include"
IDLE = run_lean.IDLE
# [CASH] Lean ends a backtest whose equity reaches zero, and a study trades contracts whatever the account holds. So Lean gets
# cash that no study uses up, and the result states the equity from START_VALUE on
LEAN_CASH, START_VALUE = 1_000_000_000, 100_000
CLANG = ["-x", "c++", "-std=c++17", "-fsyntax-only", "-nostdinc", "-fms-extensions", "-target", "x86_64-pc-windows-msvc", "-w",
         "-Wno-non-pod-varargs", "-Xclang", "-ast-dump=json"]
ORDERS = {"qs_order"}                                               # the header's functions that open a position
FEED = re.compile(r"\[SHOST\] study (\S+); symbol (\S+); bar (\d+) minute\(s\); session (\S+) (\S+); tick (\S+); contract (\S+); data from ([\d-]+)")
NOTE = re.compile(r"\[SHOST\]\[NOTE\] ([^\r\n]*)")
SAID = re.compile(r"\[SHOST\]\[LOG\] ([^\r\n]*)")
REFUSED = re.compile(r"\[SHOST\]\[REFUSED\] (\d+) ([^\r\n]*)")
END = re.compile(r"\[SHOST\]\[END\] bars (\d+), calls (\d+), minutes (\d+), orders (\d+), fills (\d+), trades (\d+), orders routed (\d+), "
                 r"last minute ([\d-]+ [\d:]+)Z")
KIND = re.compile(r"\[SIERRA\]\[(\w+)\] ([^\r\n]*)")
WHERE = {"SYNTAX": "strategy", "RUNTIME": "strategy", "UNSUPPORTED": "shim", "DATA": "data"}


def read_file(args, deps: Path | None) -> tuple[dict, Path]:
    """The file's syntax tree and the studies in it."""
    rd = Path(args.run_dir)
    unit, tree = rd / "unit.cpp", rd / "tree.json"
    more = sorted(deps.glob("*.cpp")) if deps else []
    unit.write_text("".join(f'#include "{p.as_posix()}"\n' for p in [Path(args.file), *more]), encoding="utf-8", newline="\n")
    cmd = [args.clang, *CLANG, "-I", args.include] + (["-I", str(deps)] if deps else []) + [str(unit)]
    try:
        with open(tree, "wb") as f:
            p = active_run.run(cmd, cwd=args.run_dir, stdout=f, stderr=subprocess.PIPE, timeout=120, creationflags=IDLE)
        if p.returncode:
            text = p.stderr.decode("utf-8", "replace")
            first = next((line for line in text.splitlines() if " error: " in line), text[:300])
            return {"kind": "syntax", "message": re.sub(r"^.*?([^/\\]+:\d+:\d+: )", r"\1", first)[:300], "studies": []}, tree
        p = active_run.run([args.tool, "read", "--tree", str(tree)], cwd=args.run_dir, capture_output=True, timeout=180, creationflags=IDLE)
        return json.loads(p.stdout.decode("utf-8")), tree
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        return {"kind": "tool", "message": str(e)[:300], "studies": []}, tree


def run_study(args, tree: Path, study: str, market: str, minutes: int, session: str, settings: dict) -> dict:
    rd, cls = Path(args.run_dir), f"{study}_{market}_{minutes}"
    out_dir = rd / f"out_{cls}"
    out_dir.mkdir(exist_ok=True)
    parameters = {"tree": str(tree), "study": study, "start": args.period_start, "end": args.period_end, "cash": str(LEAN_CASH), "symbol": market,
                  "bar-minutes": str(minutes), "warmup-days": str(args.warmup_days), **settings}
    if session:
        parameters["session"] = session
    if args.volume_dir:
        parameters["volume-dir"] = args.volume_dir
    for prefix, items in (("i:", args.input), ("", args.param)):
        for item in items or []:
            name, sep, value = item.partition("=")
            if not sep or not name.strip():
                raise SystemExit(f"--input and --param need NAME=VALUE, got {item!r}")
            parameters[prefix + name.strip()] = value.strip()
    corpus = {
        "algorithm-type-name": "QuantroLean.SierraHost.SierraAlgorithm", "algorithm-id": cls, "algorithm-language": "CSharp",
        "algorithm-location": str(Path(args.tool).with_suffix(".dll")),
        "data-folder": str(Path(args.lean_data)) + os.sep, "results-destination-folder": str(out_dir),
        "object-store-root": str(rd / "storage"), "log-handler": "QuantConnect.Logging.ConsoleLogHandler",
        # no corpus-period-*: they would move the start of the data to the start of the test and cut the history off
        "corpus-redirect-log": str(out_dir / "redirects.txt"), "show-missing-data-logs": False,
        "debugging": False, "close-automatically": True, "parameters": parameters,
    }
    (rd / f"corpus_{cls}.json").write_text(json.dumps(corpus, indent=1), encoding="utf-8")
    cmd = [args.tool, "run", "--config", str(Path(args.tool).parent / "config.json"), "--corpus", str(rd / f"corpus_{cls}.json")]
    env = dict(os.environ)
    sandbox = run_lean.sandbox_env(env, out_dir)   # [SANDBOX-IO]
    t0 = time.time()
    res = {"class": cls, "study": study, "status": "error"}
    try:
        with open(out_dir / "lean.log", "w", encoding="utf-8", errors="replace") as log:
            p = active_run.run(cmd, cwd=str(rd), env=env, stdout=log, stderr=subprocess.STDOUT, timeout=args.run_timeout,
                               creationflags=IDLE)
        res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["stage"] = "timeout"
    res["seconds"] = round(time.time() - t0, 1)
    if settings:
        res["settings"] = settings
    run_lean.sandbox_done(res, sandbox, args.keep_sandbox)
    return run_lean.slim(evaluate(res, out_dir, args), cls, out_dir, args)


def place(message: str, args) -> str:
    """[ERROR-PLACE] `[function @offset]` as file name and line."""
    m = re.search(r" \[(\w+) @(\d+)\]", message)
    if not m:
        return message
    deps = Path(args.deps) / Path(args.file).stem if args.deps else None
    for path in [Path(args.file), *(sorted(p for p in deps.iterdir() if p.is_file()) if deps and deps.is_dir() else [])]:
        code = path.read_bytes()
        if int(m[2]) < len(code) and re.search(rb"\b" + m[1].encode() + rb"\s*\(", code):
            return message.replace(m[0], f" [{m[1]}, {path.name[:12]}:{code.count(bytes([10]), 0, int(m[2])) + 1}]")
    return message


def evaluate(res: dict, out_dir: Path, args) -> dict:
    res = run_lean.evaluate(res, res["class"], out_dir, args, "")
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
            # [EQUITY-FROM-START] without the days of the history, on which nothing trades
            rows = [(d, float(v) - shift) for d, v in (r.split(",") for r in rows) if d >= args.period_start]
            path.write_text("\n".join([head] + [f"{d},{v:.2f}" for d, v in rows]) + "\n", encoding="utf-8", newline="\n")
    path = out_dir / "lean.log"
    log = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    m = FEED.search(log)
    if m:
        res.update(study=m[1], symbol=m[2], bar_minutes=int(m[3]), session=m[4], time_zone=m[5], tick=float(m[6]), contract=float(m[7]), data_from=m[8])
    end = END.search(log)
    if end:
        res.update(bars_processed=int(end[1]), calls=int(end[2]), minutes=int(end[3]), orders_accepted=int(end[4]), fills=int(end[5]),
                   strategy_trades=int(end[6]), orders_routed=int(end[7]), last_minute_utc=end[8])
    notes, said = list(dict.fromkeys(NOTE.findall(log))), list(dict.fromkeys(SAID.findall(log)))
    if notes:
        res["notes"] = notes[:40]
    if said:
        res["said"] = [s[:200] for s in said[:25]]
    refused = {why: int(n) for n, why in REFUSED.findall(log)}
    if refused:
        res["refused"] = refused
    err = res.get("error")
    if err and err["type"] != "Timeout":
        # what stopped the run lies where the message says: the host and the shim mark their own
        msg = err["msg"] + " " + err.get("tb", "")
        kind = KIND.search(msg)
        if kind and kind[1] in WHERE:
            err["where"] = WHERE[kind[1]]
            err["msg"] = place(err["msg"], args)
            if kind[1] == "DATA":
                res["stage"] = "data"
        elif re.search(r"\[(SHOST|SIERRA|MIRROR-FILLS)\]", msg):
            err["where"] = "shim"
    return res


def plan_of(args, study: str) -> tuple[list[tuple[str, int]], str, dict]:
    """The markets, the session and the settings of a study: its own row of the plan, else the file's, else the command line's."""
    markets, session, settings = args.markets, args.session, {}
    if args.plan:
        with open(args.plan, encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f, delimiter=";") if r["sha256"] == Path(args.file).stem and (r.get("study") or study) == study]
        for row in sorted(rows, key=lambda r: bool(r.get("study"))):
            markets, session = row["markets"] or markets, row.get("session") or session
            settings.update(s.strip().split("=", 1) for s in (row.get("settings") or "").split(",") if s.strip())
    items = [m.strip().partition(":") for m in markets.split(",") if m.strip()]
    return [(name, int(minutes or 5)) for name, _, minutes in items], session, settings


def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--include", default=str(DEFAULT_INCLUDE), help="the shim's headers")
    ap.add_argument("--clang", default="C:/Program Files/LLVM/bin/clang++.exe" if sys.platform == "win32" else "clang++")
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data_pairs"))
    ap.add_argument("--deps", default=None)  # folder of folders with included files, one per corpus file stem
    ap.add_argument("--studies", default="", help="only these studies of the file")
    ap.add_argument("--markets", default="US500,NAS100")
    ap.add_argument("--session", default="", help="the chart's session, in its time zone")
    ap.add_argument("--plan", default=None, help="csv with the markets, the session and the settings per file or study")
    ap.add_argument("--volume-dir", default=None, help="folder with <market>.csv (unix seconds of the minute,volume[,at bid,at ask]) for the "
                                                       "markets whose own data have no volume [VOLUME-FEED]")
    ap.add_argument("--warmup-days", type=int, default=60)
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--input", action="append", metavar="N=VALUE", help="a setting of the study by its index (repeatable)")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE", help="a parameter of the host (repeatable)")
    ap.add_argument("--keep-sandbox", action="store_true", help="keep the files a run wrote; by default only count and size")
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (log and Lean result files) without running anything")
    return ap


def status_of(results: list[dict]) -> str:
    return "ok" if any(r["status"] == "ok" for r in results) else "error"


def main():
    args = arg_parser().parse_args()
    rd = Path(args.run_dir).resolve()
    rd.mkdir(parents=True, exist_ok=True)
    args.run_dir, args.file, args.tool = str(rd), str(Path(args.file).resolve()), str(Path(args.tool).resolve())
    path = rd / "result.json"
    if args.reparse:
        if path.exists():
            out = json.loads(path.read_text(encoding="utf-8"))
            args.period_start, args.period_end = out["period"]
            again = []
            for old in out.get("results") or []:
                folder = rd / f"out_{old['class']}"
                if old.get("slim") or not folder.is_dir():   # [SLIM] its files are gone
                    again.append(old)
                    continue
                res = {k: old[k] for k in ("class", "study", "exit", "seconds", "settings") if k in old} | {"status": "error"}
                if old.get("stage") == "timeout" or (old.get("error") or {}).get("type") == "Timeout":
                    res["stage"] = "timeout"
                again.append(evaluate(res, folder, args))
            if again:
                out["results"], out["status"] = again, status_of(again)
            out["reparsed"] = True
            path.write_text(json.dumps(out, default=str), encoding="utf-8")
        return
    out = {"file": args.file, "status": "error", "period": [args.period_start, args.period_end]}
    t0 = time.time()
    deps = Path(args.deps).resolve() / Path(args.file).stem if args.deps else None
    deps = deps if deps is not None and deps.is_dir() else None
    found, tree = read_file(args, deps)
    if found["kind"] == "ok":
        out["studies"] = [{k: s[k] for k in ("name", "kind", "message", "title", "auto_loop", "inputs")} | {"trades": bool(ORDERS & set(s["natives"]))}
                          for s in found["studies"]]
        only = set(filter(None, args.studies.split(",")))
        trading = [s for s in out["studies"] if s["trades"] and (not only or s["name"] in only)]
        if not trading:
            out.update(status="no_strategy", stage="read", error={"msg": "no study of the file sends an order", "where": "strategy"})
        else:
            out["results"] = [run_study(args, tree, s["name"], name, minutes, session, settings)
                              for s in trading for markets, session, settings in [plan_of(args, s["name"])] for name, minutes in markets]
            out["classes_found"] = [r["class"] for r in out["results"]]
            out["status"] = status_of(out["results"])
    elif found["kind"] == "no_strategy":
        out.update(status="no_strategy", stage="read", error={"msg": found["message"], "where": "strategy"})
    else:
        out.update(stage="read", error={"msg": found["message"], "where": WHERE.get(found["kind"].upper(), "shim")})
    if args.slim and tree.exists():
        tree.unlink()                                                # 20 to 60 MB, made anew from the file in a second
    out["seconds"] = round(time.time() - t0, 1)
    path.write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
