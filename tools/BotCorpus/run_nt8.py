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
"""Worker: run the NinjaTrader 8 strategies of ONE corpus file (NinjaScript .cs) on QuantroLean and write a result JSON.

  python -I -B run_nt8.py --file <strategy.cs> --run-dir <empty folder>   (writes <run-dir>/result.json)
                          [--tool <NinjaCorpus.exe>] [--lean-data <folder>] [--nt8-custom <NinjaTrader 8 bin/Custom>]
                          [--stock-cache <stock.json>] [--period-start 2025-12-01] [--period-end 2026-11-30]
                          [--bars Minute,1] [--max-classes 2] [--run-timeout 480] [--trades] [--equity] [--reparse]
                          [--deps <folder>] [--keep-sandbox] [--market-replay [--replay-history-days 7]]
                          [--param NAME=VALUE ...] [--time-zone <id>] [--plan <plan.csv>]

`NinjaCorpus compile` builds the file together with QuantroLean.NinjaShim, QuantroLean.NinjaHost and the stock
indicators of the local NinjaTrader 8 installation into one assembly (a NinjaScript strategy is a partial class of
NinjaTrader's Strategy: the shim and the strategy have to be one assembly). --deps <folder>: <folder>/<stem of the file>
holds .cs files of the file's own repository it uses types of (its indicators, enums, helpers); they compile into the
same assembly, a file of them that does not compile is left out. The file's file access (System.IO File, Directory,
FileInfo, DirectoryInfo, StreamWriter, StreamReader, FileStream, FileSystemWatcher) is rewritten to the sandbox types of
tools/LeanCorpus/SandboxIO.cs: every path lands below out_<class>/sandbox_fs of the run, which starts empty, as on a
machine the strategy never ran on (--keep-sandbox keeps it, else the result has only the count and size of the files).
It refuses a file that reaches the network, other processes, native code or a URL. Each strategy class (leaf classes
first) then runs as one
backtest of NinjaScriptAlgorithm (src/NinjaHost) on ticks over the corpus test period: the ticks are the corpus
minute bars of SPY, or of QQQ when the file speaks of the Nasdaq (nq, mnq, nasdaq, ndx, qqq), that
tools/BotCorpus/lean_ticks.py writes (four ticks per minute bar). The strategy runs with its own default parameters on
the --bars series, its Time[] in this PC's time zone as NinjaTrader shows it, or in --time-zone [PLATFORM-TIME-ZONE].

[RUN-PLAN] --plan <csv with stem;root;bars;zone;hours>, one line per corpus file (stem = its name without .cs): the file
runs on the dated futures contract of `root` (lean_ticks.py --futures wrote its ticks: the contract's prices, tick size
and point value, with the night session), on `bars` as primary series and on a platform set to the time zone `zone`;
`hours` = empty for the whole trading day or the chart's own window HH:mm-HH:mm in exchange time. A file without a line
stops the run. The result then names the contract: root, the corpus symbol behind it and the point value.

Result: per class status (ok / error), trades, orders, net, the equity drawdown and statistics from Lean's result (the
same evaluation as run_lean.py), the closed trades with --trades, the daily equity with --equity (equity_<class>.csv),
the strategy's own trade count from the NinjaHost end line and the exceptions the strategy raised in its event
handlers (the host logs them and carries on, as NinjaTrader does not: count and the first messages). An error names
its stage (compile, refused, initialize, runtime, timeout) and where it lies (strategy, missing-module - a type of the
file's repository that the corpus does not hold, shim, lean, data)."""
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

REPO = HERE.parent.parent
DEFAULT_TOOL = REPO / "tools" / "NinjaCorpus" / "bin" / "Debug" / "NinjaCorpus.exe"
IDLE = run_lean.IDLE
NASDAQ = re.compile(r"\b(nq|mnq|nasdaq\w*|ndx|qqq)\b", re.IGNORECASE)
# The instruments each run's data stands for (the corpus bars of SPY and QQQ are the S&P 500 and Nasdaq 100 CFD bars
# scaled): a strategy's AddDataSeries of one of these names gets the run's series, any other instrument stops the run
# with a named error instead of running on a copy of its own series [OTHER-INSTRUMENT-SERIES].
STAND_IN = {"SPY": "ES,MES,SPX,US500", "QQQ": "NQ,MNQ,NDX,NAS100"}
STAND_IN_FUTURE = {"NAS100": "NQ,MNQ,NDX,NAS100,QQQ", "US500": "ES,MES,SPX,US500,SPY", "XAUUSD": "GC,MGC,XAUUSD",
                   "EURUSD": "6E,M6E,EURUSD", "GBPUSD": "6B,M6B,GBPUSD", "BTCUSD": "BTC,MBT,BTCUSD",
                   "ETHUSD": "ETH,MET,ETHUSD"}
OUT_OF_RANGE = re.compile(r"\[FRAMEWORK-CASTS\] (line \d+: \S+)")
SHIM_EXCEPTION = re.compile(r"\[SHIM\]\[[^\]]+\]\[([^\]]+)\] (\w+): (.*)")
END_LINE = re.compile(r"\[NINJAHOST\]\[END\].*?strategy trades (\d+)")
MISSING_IDS = {"CS0246", "CS0234", "CS0103", "CS0117", "CS1061", "CS0012"}


def compile_file(file: Path, rd: Path, args) -> dict:
    dll, report = rd / "strategy.dll", rd / "compile.json"
    cmd = [args.tool, "compile", "--file", str(file), "--out", str(dll), "--report", str(report)]
    # [FRAMEWORK-CASTS] the platform runs on the .NET Framework, whose cast of a value outside an integer's range (a size divided by
    # a stop distance of 0) gives int.MinValue, not int.MaxValue
    cmd += ["--framework-casts", "true"]
    if args.nt8_custom:
        cmd += ["--nt8-custom", args.nt8_custom]
    if args.stock_cache:
        cmd += ["--stock-cache", args.stock_cache]
    if args.platform != "nt8":
        cmd += ["--platform", args.platform]
    deps = Path(args.deps) / file.stem if args.deps else None
    if deps is not None and deps.is_dir():
        cmd += ["--deps", str(deps)]
    proc = None
    try:
        proc = active_run.run(cmd, cwd=str(rd), capture_output=True, timeout=300, creationflags=IDLE)
        return json.loads(report.read_text(encoding="utf-8"))
    except (subprocess.TimeoutExpired, OSError, ValueError) as e:
        msg = str(e)
        if proc is not None:
            # [COMPILE-NO-REPORT] the tool ended without a report: keep its exit code and the end of its output, so a
            # failure that does not repeat on a rerun still names its cause
            raw = proc.stderr or proc.stdout or b""
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("oem" if os.name == "nt" else "latin-1", "replace")  # console code page
            msg += f" (tool exit {proc.returncode}: {text.strip()[-300:]})"
        return {"compiled": False, "errors": [{"id": "tool", "file": "", "line": 0, "message": msg}],
                "refused": [], "strategies": []}


def compile_error(comp: dict) -> dict:
    """stage/where of a failed compilation: errors in the corpus file itself (file "") are the strategy's or, for an
    unknown name, a type of its repository the corpus does not hold; errors only inside shim / stock files are shim"""
    errs = comp.get("errors") or []
    own = [e for e in errs if not e.get("file")]
    first = (own or errs or [{"message": "no compile report"}])[0]
    ids = {e.get("id") for e in own}
    if not own and errs:
        where = "shim"
    elif any(str(i).startswith("CS1") and len(str(i)) == 6 and str(i) < "CS1100" for i in ids):
        where = "strategy"  # CS1001..CS1099: syntax errors of the file
    elif ids & MISSING_IDS:
        where = "missing-module"
    else:
        where = "strategy"
    msg = f"{first.get('id', '')} line {first.get('line', 0)}: {first.get('message', '')}"[:500]
    return {"msg": msg, "where": where}


def run_class(cls: str, location: str, symbol: str, args, text: str) -> dict:
    rd = Path(args.run_dir)
    out_dir = rd / f"out_{cls}"
    out_dir.mkdir(exist_ok=True)
    corpus = {
        "algorithm-type-name": "QuantroLean.NinjaHost.NinjaScriptAlgorithm", "algorithm-id": cls,
        "algorithm-language": "CSharp", "algorithm-location": location,
        "data-folder": str(Path(args.lean_data)) + os.sep, "results-destination-folder": str(out_dir),
        "object-store-root": str(rd / "storage"), "log-handler": "QuantConnect.Logging.ConsoleLogHandler",
        "corpus-period-start": args.period_start, "corpus-period-end": args.period_end,
        "corpus-redirect-log": str(out_dir / "redirects.txt"), "show-missing-data-logs": False,
        "debugging": False, "close-automatically": True,
        "parameters": {"strategy": cls, "symbol": symbol, "security-type": "Equity", "market": "usa",
                       "start": args.period_start, "end": args.period_end, "cash": "100000", "bars": args.bars,
                       # as the platform runs every strategy: SystemPerformance holds its trades, a strategy
                       # with IsExitOnSessionCloseStrategy closes before the session end, and no order is refused
                       # for lack of money (a replay run has no buying-power check)
                       "book-managed-trades": "true", "exit-on-session-close": "true",
                       "no-buying-power-check": "true", "instrument-stand-in": STAND_IN.get(symbol, ""),
                       "round-order-prices": "true", "duplicate-series": "true",
                       # [MIRROR-FILLS] Lean books every order at the strategy's fill price (the platform's rules: a
                       # limit at its limit, a stop at its stop); Lean's own fill took the tick after it
                       "mirror-strategy-fills": "true",
                       # [MANAGED-ORDER-RULES] the platform's Internal Order Handling Rules (measured on its market
                       # replay, 16 cases run twice): a priced entry against a position with a working stop / target
                       # is ignored, not a reversal
                       "managed-order-rules": "true",
                       # [SESSION-BARS] minute and second bars from the session begin, the last one cut at the session
                       # end, a day series by trading days (the platform's own bars types)
                       "session-bars": "true",
                       # [PROTECTION-AT-FILL] SetStopLoss after EnterLong in one OnBarUpdate protects that entry
                       "protection-at-fill": "true",
                       # [BAR-OPEN-FILL] the ticks are lean_ticks.py's paths of the corpus minute bars: an order a
                       # bar's open jumps across fills at the open, not at its level
                       "bar-path-ticks": "true"},
    }
    if args.volumetric:
        # [ORDER-FLOW] a strategy (or a file it uses) that reads the bars type of the chart as volumetric is written for such a
        # chart; one that adds a volumetric series of its own is not
        corpus["parameters"]["volumetric-bars"] = "true"
    if args.real_ticks or args.all_quotes:
        # the ticks are recorded ones (real_lean_ticks.py), not bar paths: a tick at a whole minute is no bar open
        corpus["parameters"]["bar-path-ticks"] = "false"
    if args.time_zone:
        corpus["parameters"]["platform-time-zone"] = args.time_zone
    contract = None
    if args.contract:   # [RUN-PLAN]
        root = args.contract
        market, corpus_symbol = lean_ticks.FUTURES[root]
        expiry = lean_ticks.contract_expiry(datetime.date.fromisoformat(args.period_end))
        contract = {"root": root, "market": market, "corpus": corpus_symbol, "expiry": expiry.isoformat(),
                    "multiplier": lean_ticks.contract_spec(Path(args.lean_data), root)[1], "time_zone": args.time_zone,
                    "hours": args.hours}
        corpus["parameters"].update({"symbol": root.upper(), "security-type": "Future", "market": market,
                                     "trading-hours": args.hours,
                                     "contract-expiry": expiry.isoformat(), "extended-market-hours": "true",
                                     "instrument-stand-in": STAND_IN_FUTURE[corpus_symbol]})
    if args.platform == "nt7":
        # [UNMANAGED-NET] one position per strategy and instrument in every mode: without it an unmanaged strategy's
        # resting entry that fills against its position opened a second one (2 of 32 trading files)
        corpus["parameters"]["unmanaged-net"] = "true"
    if args.market_replay:
        # the platform's market replay: the strategy reaches State.Realtime, so one that trades only in real
        # time (State != State.Realtime -> return) trades
        corpus["parameters"]["market-replay"] = "true"
        corpus["parameters"]["fill-entries-in-call"] = "true"   # [FILL-IN-CALL] as the platform does in real time
        # [REPLAY-FORMING-BAR] in real time the platform hands a Calculate.OnEachTick strategy the bar that is forming
        # as [0], from the first tick of the run on: measured on a market replay of the platform (version 8.1.9.3, a
        # probe strategy, MNQ 1 min, Tick Replay on), the first OnBarUpdate saw CurrentBar 0, Count 1 and Close[0] = the
        # first trade, and the OnMarketData of that trade came after it with the same reads. Without the switch such a
        # strategy saw only closed bars, and one that reads Close[0] in OnMarketData threw at the start of the run.
        corpus["parameters"]["forming-bar"] = "true"
        # [TICK-REPLAY-ORDER] the platform's market replay runs with Tick Replay: per trade OnBarUpdate first, then
        # OnMarketData Last and DailyVolume (the same probe); without it OnMarketData read the bar of the trade before
        corpus["parameters"]["tick-replay-order"] = "true"
        # [UNMANAGED-NET] an unmanaged strategy's orders net into one position (measured on the platform's market
        # replay: a Sell while flat opened a short, a Buy of 2 at a short of 1 left a long of 1, nothing was rejected)
        corpus["parameters"]["unmanaged-net"] = "true"
        if args.all_quotes:
            # [LIMIT-QUEUE] [QUOTE-ROW-EVENTS] data with every L1 event of the recording and its sizes: a resting limit
            # fills by its place in the queue, and every quote row raises the platform's Bid / Ask event (measured on
            # the platform's market replay: 6.05 million Bid and 6.04 million Ask events against 0.90 million trades
            # on one MNQ day, for managed and unmanaged strategies alike). The ticks are real (see --real-ticks).
            corpus["parameters"]["limit-queue"] = "true"
            corpus["parameters"]["quote-row-events"] = "true"
            if args.pause_quotes:
                # [PAUSE-QUOTES] the rows of the daily pause (exchange closed) reach OnMarketData only; a market
                # call made there fills at the first trade after the reopen (measured on the platform's market
                # replay: the strategy saw 11 Bid and 4 Ask events in the pause, nothing filled before 18:00 New York)
                if contract is None:
                    raise SystemExit("--pause-quotes is built for futures runs (--plan with a futures root)")
                corpus["parameters"]["pause-quotes"] = "true"
        if args.replay_history_days > 0:
            # the history the platform processes before it plays back: the first days of the period run as
            # State.Historical, the replay (State.Realtime) starts after them; 0 = Realtime from the first tick
            start = datetime.date.fromisoformat(args.period_start) + datetime.timedelta(days=args.replay_history_days)
            corpus["parameters"]["market-replay-start"] = start.isoformat()
    for item in args.param or []:
        # a strategy property set before the run (the host applies p_<name> after State.SetDefaults), e.g. the
        # automatic mode of a strategy that starts in its manual mode
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise SystemExit(f"--param needs NAME=VALUE, got {item!r}")
        corpus["parameters"]["p_" + name.strip()] = value.strip()
    (rd / f"corpus_{cls}.json").write_text(json.dumps(corpus, indent=1), encoding="utf-8")
    tool = Path(args.tool)
    cmd = [str(tool), "run", "--config", str(tool.parent / "config.json"), "--corpus", str(rd / f"corpus_{cls}.json")]
    t0 = time.time()
    res = {"class": cls, "status": "error", "symbol": symbol}
    if contract:
        res["contract"] = contract
    # [SANDBOX-IO] the strategy's file access lands in a folder of its own run, as on a machine it never ran on
    env = dict(os.environ)
    sandbox = run_lean.sandbox_env(env, out_dir)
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
    casts = OUT_OF_RANGE.findall(log)
    if casts:
        res["casts_out_of_range"] = casts[:20]
    exceptions = [m.groups() for m in SHIM_EXCEPTION.finditer(log)]
    if exceptions:
        res["strategy_exceptions"] = len(exceptions)
        res["exception_samples"] = sorted({f"{h} {t}: {m[:200]}" for h, t, m in exceptions})[:5]
    end = END_LINE.search(log)
    if end:
        res["strategy_trades"] = int(end.group(1))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--tool", default=str(DEFAULT_TOOL))
    ap.add_argument("--lean-data", default=str(Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus"
                                               / "lean_data"))
    ap.add_argument("--nt8-custom", default=None)
    ap.add_argument("--stock-cache", default=None)
    ap.add_argument("--platform", choices=("nt8", "nt7"), default="nt8",
                    help="the NinjaTrader the file is written for; nt7 needs a --stock-cache of its own")
    ap.add_argument("--deps", default=None)  # folder of repository file folders, one per corpus file stem
    ap.add_argument("--period-start", default="2025-12-01")
    ap.add_argument("--period-end", default="2026-11-30")
    ap.add_argument("--bars", default="Minute,1")
    ap.add_argument("--max-classes", type=int, default=2)
    ap.add_argument("--run-timeout", type=int, default=480)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--market-replay", action="store_true")
    ap.add_argument("--real-ticks", action="store_true",
                    help="the Lean data holds recorded ticks (real_lean_ticks.py), not the bar paths of lean_ticks.py: "
                         "no bar-path fills at whole minutes [BAR-OPEN-FILL]")
    ap.add_argument("--all-quotes", action="store_true",
                    help="the Lean data holds every L1 event with its sizes (needs --market-replay; implies "
                         "--real-ticks): queue rule for resting limits and a Bid / Ask event per quote row "
                         "[LIMIT-QUEUE] [QUOTE-ROW-EVENTS]")
    ap.add_argument("--pause-quotes", action="store_true",
                    help="with --all-quotes, futures only: the rows of the daily pause reach the strategy's OnMarketData "
                         "and nothing else; market calls made there fill at the first trade of the session [PAUSE-QUOTES]")
    ap.add_argument("--replay-history-days", type=int, default=7,
                    help="with --market-replay: days of the period that run as history before the replay (0 = none)")
    ap.add_argument("--param", action="append", metavar="NAME=VALUE",
                    help="set a strategy property before the run (repeatable)")
    ap.add_argument("--time-zone", default="", help="time zone the platform is set to (default: this PC's)")
    ap.add_argument("--plan", default=None, help="csv stem;root;bars;zone;hours: futures contract, bars, zone, hours per file")
    ap.add_argument("--keep-sandbox", action="store_true",
                    help="keep the files a strategy wrote (out_<class>/sandbox_fs); by default only their count and size")
    ap.add_argument("--slim", action="store_true",
                    help="after the evaluation keep only the figures of a run: Lean's result files and its second log go, "
                         "a long lean.log keeps its two ends [SLIM]")
    ap.add_argument("--reparse", action="store_true",
                    help="re-evaluate an existing run folder (logs and Lean result files) without running anything")
    args = ap.parse_args()
    if args.pause_quotes and not args.all_quotes:
        raise SystemExit("--pause-quotes needs --all-quotes (the pause rows reach the strategy as quote row events)")
    if args.all_quotes and not args.market_replay:
        raise SystemExit("--all-quotes needs --market-replay (the queue rule and the quote events are real-time only)")
    rd = Path(args.run_dir).resolve()
    rd.mkdir(parents=True, exist_ok=True)
    args.run_dir = str(rd)
    file = Path(args.file).resolve()
    text = file.read_text(encoding="utf-8-sig", errors="replace")
    used = [text] + [p.read_text(encoding="utf-8-sig", errors="replace") for p in (sorted((Path(args.deps) / file.stem).rglob("*.cs")) if args.deps else [])]
    args.volumetric = any("VolumetricBarsType" in x for x in used) and not any("AddVolumetric(" in x for x in used)
    symbol = "QQQ" if NASDAQ.search(text) else "SPY"
    args.contract = None
    if args.plan:   # [RUN-PLAN]
        with open(args.plan, encoding="utf-8-sig", newline="") as f:
            line = [r for r in csv.DictReader(f, delimiter=";") if r["stem"] == file.stem]
        if len(line) != 1:
            raise SystemExit(f"{args.plan}: {len(line)} lines for {file.stem}, expected one")
        args.contract, args.bars = line[0]["root"].lower(), line[0]["bars"]
        args.time_zone, args.hours = line[0]["zone"], line[0]["hours"]
        if args.contract not in lean_ticks.FUTURES:
            raise SystemExit(f"{args.plan}: no futures ticks for root {args.contract!r}")
        symbol = args.contract.upper()
    if args.reparse:
        reparse(rd, args, text)
        return
    out = {"file": str(file), "status": "error", "symbol": symbol, "bars": args.bars,
           "period": [args.period_start, args.period_end]}
    t0 = time.time()
    comp = compile_file(file, rd, args)
    out["compile"] = {k: comp.get(k) for k in ("compiled", "error_count", "errors", "refused", "stock_dropped", "deps",
                                                "deps_dropped", "sandbox_io", "framework_casts")}
    classes = [s["name"] for s in sorted(comp.get("strategies") or [], key=lambda s: not s.get("leaf"))]
    out["classes_found"] = classes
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
