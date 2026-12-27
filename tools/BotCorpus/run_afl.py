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
"""Worker: run ONE AmiBroker formula (AFL) on QuantroLean and write a result JSON.

  python -I -B run_afl.py --file <formula.afl> --run-dir <empty folder>   (writes <run-dir>/result.json)
                          [--markets US500,NAS100,XAUUSD:60] [--tool <AflCorpus.exe>] [--lean-data <folder>]
                          [--period-start 2025-12-01] [--period-end 2026-11-30] [--warmup-days 700] [--session HH:MM-HH:MM]
                          [--foreign "NAME=FEED;..."] [--volume-dir <folder>] [--plan <csv>] [--run-timeout 480]
                          [--trades] [--equity]
                          [--deps <folder>] [--keep-sandbox] [--reparse] [--param NAME=VALUE ...]

`AflCorpus read` parses the formula; `AflCorpus run` runs it as one backtest of AflAlgorithm (src/AflHost) per market on
the minute bars of the Lean data folder. A formula names no market and mostly no timeframe: the platform applies it to
whatever its user picks. So --markets lists the markets, each with its bar minutes after a colon (1440 = daily bars, the
default), and every market is a result of its own, class `Afl_<market>_<minutes>`. --plan <csv> (sha256;markets;session;foreign,
separated by ';', '|' between the pairs of foreign) sets them per file. --deps <folder>: <folder>/<stem of the file> holds the
files the formula includes.

Result: status ok / error / refused / no_strategy, trades, orders, net, the equity drawdown and statistics from Lean's
result (the same evaluation as run_lean.py), the closed trades with --trades, the daily equity of the period with
--equity, the bars and the shim's counts and notes: `look_ahead` signals at the open of a bar whose later prices they need,
`best_price` fills at a bar's low (bought) or high (sold), `late_close` bars whose end no quote told, `platform_trades` / `platform_net` what the platform's own
backtest makes of the same bars with every price of a bar known. An error names its stage (read, data, initialize,
runtime, timeout) and where it lies (strategy, shim, missing-module, lean, data)."""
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
DEFAULT_TOOL = REPO / "tools" / "AflCorpus" / "bin" / "Release" / "AflCorpus.exe"
IDLE = run_lean.IDLE
# [CASH] Lean ends a backtest whose equity reaches zero; the size of a trade comes from the shim's constant equity, not from
# Lean's cash. So Lean gets cash that no formula uses up, and the result states the equity from START_VALUE on
LEAN_CASH, START_VALUE = 1_000_000_000, 100_000
FEED = re.compile(r"\[AHOST\] symbol (\S+); bar (\d+) minute\(s\); session (.*?); foreign (.*?); data from ([\d-]+)")
NOTE = re.compile(r"\[AHOST\]\[NOTE\] ([^\r\n]*)")
PLATFORM = re.compile(r"\[AHOST\]\[PLATFORM\] trades (\d+), net (-?[\d.]+|NaN)")
END = re.compile(r"\[AHOST\]\[END\] bars (\d+), passes (\d+), minutes (\d+), trades (\d+), look-ahead (\d+), best-price (\d+), "
                 r"same-bar (\d+), late-close (\d+), orders routed (\d+), last minute ([\d-]+ [\d:]+)Z")
KIND = re.compile(r"\[AFL\]\[(\w+)\] ([^\r\n]*)")
WHERE = {"SYNTAX": "strategy", "RUNTIME": "strategy", "UNSUPPORTED": "shim", "DATA": "data", "INCLUDE": "missing-module"}


def read_formula(args, deps: Path | None) -> dict:
    cmd = [args.tool, "read", "--file", args.file] + (["--include", str(deps)] if deps else [])
    try:
        p = active_run.run(cmd, cwd=args.run_dir, capture_output=True, timeout=120, creationflags=IDLE)
        return json.loads(p.stdout.decode("utf-8"))
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        return {"kind": "tool", "message": str(e)[:300]}


def class_name(market: str, minutes: int) -> str:
    return f"Afl_{market}_{minutes}"


def run_market(args, market: str, minutes: int, session: str, foreign: str, deps: Path | None) -> dict:
    rd, cls = Path(args.run_dir), class_name(market, minutes)
    out_dir = rd / f"out_{cls}"
    out_dir.mkdir(exist_ok=True)
    parameters = {"formula": args.file, "start": args.period_start, "end": args.period_end, "cash": str(LEAN_CASH), "symbol": market,
                  "bar-minutes": str(minutes), "warmup-days": str(args.warmup_days)}
    if minutes < 1440:
        # [INTRADAY-WINDOW] the formula runs over the whole window at every bar: hundreds of bars a day need a shorter one
        parameters["max-bars"] = str(args.intraday_bars)
    if session:
        parameters["session"] = session
    foreign = foreign.replace("=*", "=" + market)   # the market itself stands for the symbol
    if foreign:
        parameters["foreign"] = foreign
    if deps:
        parameters["include-dirs"] = str(deps)
    if args.volume_dir:
        parameters["volume-dir"] = args.volume_dir
    for item in args.param or []:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise SystemExit(f"--param needs NAME=VALUE, got {item!r}")
        parameters[name.strip()] = value.strip()
    corpus = {
        "algorithm-type-name": "QuantroLean.AflHost.AflAlgorithm", "algorithm-id": cls, "algorithm-language": "CSharp",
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
        res.update(symbol=m[1], bar_minutes=int(m[2]), session=m[3], foreign=m[4], data_from=m[5])
    end = END.search(log)
    if end:
        res.update(bars_processed=int(end[1]), passes=int(end[2]), minutes=int(end[3]), strategy_trades=int(end[4]), look_ahead=int(end[5]),
                   best_price=int(end[6]), same_bar=int(end[7]), late_close=int(end[8]), orders_routed=int(end[9]), last_minute_utc=end[10])
    m = PLATFORM.search(log)
    if m:
        res.update(platform_trades=int(m[1]), platform_net=None if m[2] == "NaN" else float(m[2]))
    notes = list(dict.fromkeys(NOTE.findall(log)))
    if notes:
        res["notes"] = notes[:40]
    err = res.get("error")
    if err and err["type"] != "Timeout":
        # what stopped the run lies where the message says: the host and the shim mark their own
        msg = err["msg"] + " " + err.get("tb", "")
        kind = KIND.search(msg)
        if kind and kind[1] == "REFUSED":
            res["status"], res["stage"], err["where"] = "refused", "refused", "refused"
        elif kind and kind[1] in WHERE:
            err["where"] = WHERE[kind[1]]
            if kind[1] == "DATA":
                res["stage"] = "data"
        elif re.search(r"\[(AHOST|MIRROR-FILLS)\]", msg):
            err["where"] = "shim"
    return res


def plan_of(args) -> tuple[list[tuple[str, int]], str, str]:
    markets, session, foreign = args.markets, args.session, args.foreign
    if args.plan:
        with open(args.plan, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                if row["sha256"] == Path(args.file).stem:
                    markets = row["markets"] or markets
                    session = row.get("session") or session
                    foreign = (row.get("foreign") or "").replace("|", ";") or foreign
    items = [m.strip().partition(":") for m in markets.split(",") if m.strip()]
    return [(name, int(minutes or 1440)) for name, _, minutes in items], session, foreign


def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data_pairs"))
    ap.add_argument("--deps", default=None)  # folder of folders with included files, one per corpus file stem
    ap.add_argument("--markets", default="US500,NAS100,XAUUSD,EURUSD,BTCUSD,SPY,QQQ")
    ap.add_argument("--session", default="", help="only these hours of New York exist for the formula")
    ap.add_argument("--foreign", default="", help="NAME=FEED;...: the markets that stand for the symbols a formula reads")
    ap.add_argument("--plan", default=None, help="csv with the markets, the session and the foreign symbols per file")
    ap.add_argument("--volume-dir", default=None, help="folder with <market>.csv (unix seconds of the minute,volume) for the markets "
                                                       "whose own data have no volume [VOLUME-FEED]")
    ap.add_argument("--intraday-bars", type=int, default=1000, help="bars a formula sees at most on bars shorter than a day")
    ap.add_argument("--warmup-days", type=int, default=700)
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE", help="a parameter of the host (repeatable)")
    ap.add_argument("--keep-sandbox", action="store_true", help="keep the files a formula wrote; by default only count and size")
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (log and Lean result files) without running anything")
    return ap


def status_of(results: list[dict]) -> str:
    kinds = [r["status"] for r in results]
    return next((k for k in ("ok", "refused") if k in kinds), "error")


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
                res = {"class": old["class"], "status": "error", "exit": old.get("exit"), "seconds": old.get("seconds")}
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
    formula = read_formula(args, deps)
    if formula["kind"] == "ok":
        out["entries"], out["functions"] = formula["entries"], formula["calls"]
        if formula["unknown"]:
            out["unknown_functions"] = formula["unknown"]
        markets, session, foreign = plan_of(args)
        out["classes_found"] = [class_name(*m) for m in markets]
        out["results"] = [run_market(args, name, minutes, session, foreign, deps) for name, minutes in markets]
        out["status"] = status_of(out["results"])
    elif formula["kind"] in ("no_strategy", "refused"):
        out.update(status=formula["kind"], stage="read", error={"msg": formula["message"], "where": "strategy" if formula["kind"] == "no_strategy"
                                                               else "refused"})
    else:
        out.update(stage="read", error={"msg": formula["message"], "where": WHERE.get(formula["kind"].upper(), "shim")})
    out["seconds"] = round(time.time() - t0, 1)
    path.write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
