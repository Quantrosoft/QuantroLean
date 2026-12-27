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
"""Worker: run ONE ProRealTime file (ProBuilder / ProOrder) on QuantroLean and write a result JSON.

  python -I -B run_prt.py --file <program> --run-dir <empty folder>   (writes <run-dir>/result.json)
                          [--markets US500,GER40:15,XAUUSD:10080] [--tool <ProBuilderCorpus.exe>] [--lean-data <folder>]
                          [--period-start 2025-12-01] [--period-end 2026-11-30] [--warmup-days 700] [--session HH:MM-HH:MM]
                          [--volume-dir <folder>] [--plan <csv>] [--deps <folder>] [--run-timeout 480]
                          [--set NAME=VALUE ...] [--param NAME=VALUE ...] [--trades] [--equity] [--slim] [--keep-sandbox] [--reparse]

`ProBuilderCorpus read` finds the trading programs of a file - the file itself, or the programs inside a description -;
`ProBuilderCorpus run` runs each as one backtest of ProBuilderAlgorithm (src/ProBuilderHost) per market on the minute bars of
the Lean data folder. A program names no market and no timeframe: the platform runs it on the chart its user starts it on. So
--markets lists the markets, each with its bar minutes after a colon (1440 = daily bars, the default, 10080 = weekly ones), and
every market is a result of its own, class `Prt_<market>_<minutes>` (a second program of a file: `Prt2_...`). --plan <csv>
(sha256;markets;session;settings, separated by ';', ',' between the settings) sets them per file: settings are `v:NAME=VALUE`, a
variable the program leaves to its user (--set does the same for one file), and host parameters as time-zone=America/New_York.
--deps <folder>: <folder>/<stem of the file> holds the indicators the program calls, each in a file of its name.

Result: status ok / error / no_strategy, trades, orders, net, the equity drawdown and statistics from Lean's result (the same
evaluation as run_lean.py), the closed trades with --trades, the daily equity of the period with --equity, the bars and the
shim's notes; a result with status config_required names the variables in `missing` that neither the program nor the plan sets.
An error names its stage (read, data, initialize, runtime, timeout) and where it lies (strategy, shim, missing-module, lean,
data)."""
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
DEFAULT_TOOL = REPO / "tools" / "ProBuilderCorpus" / "bin" / "Release" / "ProBuilderCorpus.exe"
IDLE = run_lean.IDLE
# [CASH] Lean ends a backtest whose equity reaches zero, and a program trades contracts whatever the account holds. So Lean gets
# cash that no program uses up, and the result states the equity from START_VALUE on
LEAN_CASH, START_VALUE = 1_000_000_000, 100_000
FEED = re.compile(r"\[PHOST\] symbol (\S+); bar (\d+) minute\(s\); session (.*?); point (\S+); contract (\S+); data from ([\d-]+)")
NOTE = re.compile(r"\[PHOST\]\[NOTE\] ([^\r\n]*)")
END = re.compile(r"\[PHOST\]\[END\] bars (\d+), minutes (\d+), orders (\d+), trades (\d+), in one minute (\d+), orders routed (\d+), "
                 r"last minute ([\d-]+ [\d:]+)Z")
KIND = re.compile(r"\[PRT\]\[(\w+)\] ([^\r\n]*)")
WHERE = {"SYNTAX": "strategy", "RUNTIME": "strategy", "UNSUPPORTED": "shim", "DATA": "data", "MISSING_MODULE": "missing-module"}

OTHER = {".cs", ".html", ".js", ".ts", ".py"}   # files that only mention the platform's language


def read_file(args) -> dict:
    """The trading programs of the file."""
    if Path(args.file).suffix.lower() in OTHER:
        return {"kind": "no_strategy", "message": f"a {Path(args.file).suffix} file: source code of another language"}
    try:
        p = active_run.run([args.tool, "read", "--file", args.file], cwd=args.run_dir, capture_output=True, timeout=120, creationflags=IDLE)
        return json.loads(p.stdout.decode("utf-8"))
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        return {"kind": "tool", "message": str(e)[:300]}


def class_name(number: int, market: str, minutes: int) -> str:
    return f"Prt{number + 1 if number else ''}_{market}_{minutes}"


def run_market(args, number: int, unset: list[str], market: str, minutes: int, session: str, settings: dict, deps: Path | None) -> dict:
    rd, cls = Path(args.run_dir), class_name(number, market, minutes)
    parameters = {"program": args.file, "number": str(number), "start": args.period_start, "end": args.period_end, "cash": str(LEAN_CASH),
                  "symbol": market, "bar-minutes": str(minutes), "warmup-days": str(args.warmup_days), **settings}
    for prefix, items in (("v:", args.set), ("", args.param)):
        for item in items or []:
            name, sep, value = item.partition("=")
            if not sep or not name.strip():
                raise SystemExit(f"--set and --param need NAME=VALUE, got {item!r}")
            parameters[prefix + name.strip()] = value.strip()
    given = {k[2:].lower() for k in parameters if k.startswith("v:")}
    missing = [n for n in unset if n not in given]
    if missing:
        return {"class": cls, "status": "config_required", "missing": missing}
    if session:
        parameters["session"] = session
    if deps:
        parameters["include-dir"] = str(deps)
    if args.volume_dir:
        parameters["volume-dir"] = args.volume_dir
    out_dir = rd / f"out_{cls}"
    out_dir.mkdir(exist_ok=True)
    corpus = {
        "algorithm-type-name": "QuantroLean.ProBuilderHost.ProBuilderAlgorithm", "algorithm-id": cls, "algorithm-language": "CSharp",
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
    res = {"class": cls, "status": "error"}
    if settings:
        res["settings"] = settings
    try:
        with open(out_dir / "lean.log", "w", encoding="utf-8", errors="replace") as log:
            p = active_run.run(cmd, cwd=str(rd), env=env, stdout=log, stderr=subprocess.STDOUT, timeout=args.run_timeout,
                               creationflags=IDLE)
        res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["stage"] = "timeout"
    res["seconds"] = round(time.time() - t0, 1)
    run_lean.sandbox_done(res, sandbox, args.keep_sandbox)
    return run_lean.slim(evaluate(res, out_dir, args), cls, out_dir, args)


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
        res.update(symbol=m[1], bar_minutes=int(m[2]), session=m[3], point=float(m[4]), contract_units=float(m[5]), data_from=m[6])
    end = END.search(log)
    if end:
        res.update(bars_processed=int(end[1]), minutes=int(end[2]), orders_placed=int(end[3]), strategy_trades=int(end[4]),
                   in_one_minute=int(end[5]), orders_routed=int(end[6]), last_minute_utc=end[7])
    notes = list(dict.fromkeys(NOTE.findall(log)))
    if notes:
        res["notes"] = notes[:40]
    err = res.get("error")
    if err and err["type"] != "Timeout":
        # what stopped the run lies where the message says: the host and the shim mark their own
        msg = err["msg"] + " " + err.get("tb", "")
        kind = KIND.search(msg)
        if kind and kind[1] in WHERE:
            err["where"] = WHERE[kind[1]]
            if kind[1] == "DATA":
                res["stage"] = "data"
        elif re.search(r"\[(PHOST|PRT|MIRROR-FILLS)\]", msg):
            err["where"] = "shim"
    return res


def plan_of(args) -> tuple[list[tuple[str, int]], str, dict]:
    """The markets, the session and the settings of the file: its row of the plan, else the command line's."""
    markets, session, settings = args.markets, args.session, {}
    if args.plan:
        with open(args.plan, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                if row["sha256"] == Path(args.file).stem:
                    markets, session = row["markets"] or markets, row.get("session") or session
                    settings.update(x.strip().split("=", 1) for x in (row.get("settings") or "").split(",") if x.strip())
    items = [m.strip().partition(":") for m in markets.split(",") if m.strip()]
    return [(name, int(minutes or 1440)) for name, _, minutes in items], session, settings


def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data_pairs"))
    ap.add_argument("--deps", default=None)  # folder of folders with called indicators, one per corpus file stem
    ap.add_argument("--markets", default="US500,GER40,XAUUSD,EURUSD,BTCUSD")
    ap.add_argument("--session", default="", help="only these hours of the chart's time zone exist for the program")
    ap.add_argument("--plan", default=None, help="csv with the markets, the session and the settings per file")
    ap.add_argument("--volume-dir", default=None, help="folder with <market>.csv (unix seconds of the minute,volume) for the markets "
                                                       "whose own data have no volume [VOLUME-FEED]")
    ap.add_argument("--warmup-days", type=int, default=700)
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--set", action="append", metavar="NAME=VALUE", help="a variable the program leaves to its user (repeatable)")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE", help="a parameter of the host (repeatable)")
    ap.add_argument("--keep-sandbox", action="store_true", help="keep the files a run wrote; by default only count and size")
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (log and Lean result files) without running anything")
    return ap


def status_of(results: list[dict]) -> str:
    kinds = [r["status"] for r in results]
    return next((k for k in ("ok", "config_required") if k in kinds), "error")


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
                if old.get("slim") or old["status"] == "config_required" or not folder.is_dir():   # [SLIM] its files are gone
                    again.append(old)
                    continue
                res = {k: old[k] for k in ("class", "exit", "seconds", "settings") if k in old} | {"status": "error"}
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
    found = read_file(args)
    if found["kind"] == "ok":
        out["programs"] = found["programs"]
        markets, session, settings = plan_of(args)
        out["results"] = [run_market(args, number, program["unset"], name, minutes, session, settings, deps)
                          for number, program in enumerate(found["programs"]) for name, minutes in markets]
        out["classes_found"] = [r["class"] for r in out["results"]]
        out["status"] = status_of(out["results"])
    elif found["kind"] == "no_strategy":
        out.update(status="no_strategy", stage="read", error={"msg": found["message"], "where": "strategy"})
    else:
        out.update(stage="read", error={"msg": found["message"], "where": WHERE.get(found["kind"].upper(), "shim")})
    out["seconds"] = round(time.time() - t0, 1)
    path.write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
