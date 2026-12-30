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
"""Corpus worker for one strategy of a Chinese platform (china.py and its dialects), in its own process.

  python -B run_china.py --file <strategy.py> --run-dir <empty folder> --daily <npz>   (writes <run-dir>/result.json)
                         [--bars <folder>] [--trades] [--equity] [--time-limit 300] [--lead 252] [--sessions 0] [--cash 1000000]
                         [--modules <folder>] [--libs <folder>] [--data <folder>]

--daily is the file of session bars that run_zipline.py --prepare-daily writes. The run begins after --lead sessions of it, which are there
for the averages, and takes --sessions of them (0: all). The file runs as __main__ under the sandbox; its text says which platform it
speaks to (DIALECTS), whose names it finds. What it then defines (initialize, handle_data ...) is run day by day.

--minutes is the file of minutes of all markets (--prepare-minutes <file> writes it); without it a market's minutes are read when asked for.

[LATER-START] A strategy that asked for more history than --lead sessions, and that failed in its first weeks before its first order, is run once more
from the day on which it has that history (at most MOST_LEAD sessions); result.json names it (lead, first_error).

[SAID-ENCODING] A file that says GBK and holds UTF-8 (or the other way round) is read as what it is.
[ASKED-ENV] A token, an account or a mode that the program asks the environment for, without a value of its own, gets one.

An error of the strategy ends its run, as on the site; what it traded until then counts (run_error, cut). A question for company figures
that prices cannot answer ends it with the status refused and the name of the figure."""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import re
import sys
import time
import types
import warnings
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import china, china_clock, clients, joinquant_names, myquant_names, ptrade_names, qmt_names, quiet, ricequant_names, sandbox, supermind_names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity, install_missing_finder,  # noqa: E402
                                             lay_settings, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec, utf8_output)
from quantrolean_shims.standins import Prices  # noqa: E402

MOST_LEAD = 760
CODING = re.compile(rb"(coding[:=][ \t]*)([-_.a-zA-Z0-9]+)")
ASKED = re.compile(r"\b(?:getenv\(|environ\.get\(|environ\[)\s*['\"]([A-Z0-9_]*(?:TOKEN|SECRET|KEY|_ID|MODE|ACCOUNT)[A-Z0-9_]*)['\"]\s*[\])]")
OWN_PACKAGES = ("jqdata", "jqdatasdk", "jqlib", "jqfactor", "kuanke", "mindgo_api", "supermind", "gm", "gmsdk", "rqalpha", "rqdatac", "ptrade", "talib", "quantrolean_shims", "pandas_ta", "ta")
DIALECTS = (("ptrade", re.compile(r"(?s)\A(?!.*(?:\bjqdata|\brqalpha\b|\bgm\.api\b|\bmindgo_api\b|\bkuanke\b|\bContextInfo\b|\bdef\s+handlebar\b))(?=.*(?<![.\w])(?:(?:is_trade|get_history|get_snapshot|set_limit_mode|get_Ashares|"
                                  r"get_research_path|filter_stock_by_status|get_stock_status|check_limit)\s*\(|run_(?:daily|interval)\s*\(\s*context\s*,))"), ptrade_names),
            ("supermind", re.compile(r"(?s)\A(?!.*\brqalpha\b)(?=.*\b(?:mindgo_api|get_datetime|get_last_datetime|set_volume_limit|PriceSlippage|PerShare|get_iwencai|stock_account)\b)"), supermind_names),
            ("myquant", re.compile(r"\bgm\.api\b|\bgmsdk\b"), myquant_names),
            ("qmt", re.compile(r"\bdef\s+handlebar\s*\(|\bContextInfo\b|\bpassorder\s*\("), qmt_names),
            ("ricequant", re.compile(r"\brqalpha\b|\brqdatac\b|\bdef\s+handle_bar\s*\(|\bscheduler\s*\.\s*run_|\bupdate_universe\s*\("), ricequant_names),
            ("joinquant", re.compile(r"\bjqdata|\bkuanke\b|\bXSH[GE]\b|\brun_(?:daily|weekly|monthly)\s*\(|\battribute_history\s*\(|\bset_order_cost\b|def\s+initialize\s*\("), joinquant_names),)


def describe_exc(e: BaseException) -> dict:
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    mine = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "?" if inner is None else (
        "strategy" if inner.filename == ARGS.file else "shim" if os.path.abspath(inner.filename).startswith(str(SHIM_ROOT)) else "library")
    return {"type": type(e).__name__, "msg": str(e)[:500], "where": place, "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": f"{mine[-1].lineno}: {(mine[-1].line or '')[:160]}" if mine else ""}


def result(run, name: str, seconds: float) -> dict:
    b = run.board
    trades, left = [], {}
    for (text, side), fills in b.fills.items():
        rows, rest = round_trips(b.find(text).market, fills)
        trades += rows
        if abs(rest) > 1e-6:
            left[f"{text} {side}"] = round(rest, 6)
    trades.sort(key=lambda r: r[1])
    markets = {t: c.market for t, c in b.codes.items() if any(t == k[0] for k in b.fills)}
    out = {"class": "initialize", "status": "ok", "kind": "bars", "dialect": name, "symbol": ",".join(dict.fromkeys(markets.values()))[:200], "timeframe": "1m" if run.frequency == "minute" else "1d",
           "trades": len(trades), "orders": len(b.orders), "net": round(sum(r[5] - r[8] for r in trades), 4), "deposit": b.first_cash, "open_at_end": left, "days": len(b.values), "markets": dict(list(markets.items())[:60]),
           "refused": dict(sorted(b.refused.items(), key=lambda x: -x[1])[:12]), "assumed": run.assumed, "seconds": round(seconds, 2)}
    if b.values:
        value = np.array([v for _, v in b.values])
        top = np.maximum.accumulate(np.maximum(value, b.first_cash))
        out["equity_dd"] = round(float(np.max(top - np.minimum(value, b.worst))), 4)
        out["until"] = str(b.dates[b.values[-1][0]])
        if ARGS.equity:
            out["_equity"] = (pd.to_datetime([b.stamps[s] for s, _ in b.values]), value)
    if ARGS.trades:
        out["trade_list"] = trades
    return out


def in_utf8(file: str, run_dir: str) -> str:
    """[SAID-ENCODING]"""
    raw = Path(file).read_bytes()
    said = CODING.search(b"".join(raw.splitlines(True)[:2]))
    for n, code in enumerate(([said[2].decode()] if said else []) + ["utf-8-sig", "gb18030"]):
        try:
            text = raw.decode(code)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    else:
        return file
    if code == "utf-8-sig" and not said or n == 0 and said and code.lower().replace("_", "-") in ("utf-8", "utf8"):
        return file
    os.makedirs(run_dir, exist_ok=True)
    path = Path(run_dir, Path(file).stem + ".py").resolve()
    path.write_text(CODING.sub(lambda m: m[1].replace(b"coding", b"was"), text.encode(), count=1).decode() if said else text, encoding="utf-8", newline="")
    return str(path)


def main():
    out = {"file": ARGS.file, "status": "error"}
    ARGS.file = in_utf8(ARGS.file, ARGS.run_dir)
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
    os.chdir(run_dir)
    import talib  # noqa: F401 - before the sandbox
    from quantrolean_shims import compat
    compat.install(text)
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    for asked in ASKED.findall(text):       # [ASKED-ENV]
        os.environ.setdefault(asked, "backtest" if "MODE" in asked else "1")
    modules = repo_modules(ARGS.modules, ARGS.file)
    for repo in repo_sources(modules):
        preload(repo, OWN_PACKAGES)
    board = china.Board(Path(ARGS.bars), Path(ARGS.daily), ARGS.cash, ARGS.lead)
    if ARGS.minutes:
        board.map_minutes(ARGS.minutes)
    if ARGS.sessions:
        board.last = min(board.last, board.lead + ARGS.sessions)
    name, dialect = next(((n, m) for n, rx, m in DIALECTS if rx.search(text)), (DIALECTS[0][0], DIALECTS[0][2]))
    run = dialect.install(text, board)
    prices = Prices(BarSource(Path(ARGS.bars), "US500"), "1d", 5000, share_prices=True)
    settings = settings_files(ARGS.data, ARGS.file, modules)
    sandbox.install(run_dir)
    if settings:
        lay_settings(settings, out)
    quiet.MODULES = quiet.MODULES | {"prettytable"}      # tables for the log
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    real_stdout, sys.stdout, sys.stdin = sys.stdout, Captured(Path(run_dir) / "stdout.txt", 300_000), io.StringIO("")
    clock = time.time       # the real one
    t0, begin, argv, worker_main = clock(), spent(), sys.argv, sys.modules["__main__"]
    board.stop_at = lambda: spent() - begin > ARGS.time_limit
    china_clock.install(board, text, *repo_sources(modules))     # [COMPUTER-CLOCK]
    spec, package = source_spec("__main__", ARGS.file), own_package(modules, relative_levels(text)) if relative_levels(text) else None  # [RELATIVE-IMPORTS]
    sys.argv = [ARGS.file]

    def play():
        mod = importlib.util.module_from_spec(spec)
        if package is not None:
            mod.__package__ = package
        sys.modules["__main__"] = mod
        seed_draws()    # [SEEDED-DRAWS]
        for k in ("main_error", "run_error"):
            out.pop(k, None)
        try:
            spec.loader.exec_module(mod)
        except china.Halt:
            out["cut"] = True
        except (Exception, SystemExit) as e:    # noqa: BLE001 - every failure is a result
            out["main_error"] = describe_exc(e)
        own = {k: v for k, v in vars(mod).items() if isinstance(v, (types.FunctionType, types.MethodType))}
        ready = dialect.ready(own, mod) if hasattr(dialect, "ready") else own if any(k in own for k in ("initialize", "handle_data")) else None
        if ready:
            try:
                run.go(ready)
            except china.Halt:
                out["cut"] = True
            except (Exception, SystemExit) as e:    # noqa: BLE001
                out["run_error"] = describe_exc(e)
                return ready, e
        return ready, None

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ready, failed = play()
        if failed is not None and board.lacking > 0 and not board.orders and board.s < board.lead + 60 and board.lead < MOST_LEAD:   # [LATER-START]
            out["first_error"], out["lead"] = out["run_error"], min(board.lead + board.lacking + 30, MOST_LEAD)
            board.begin(out["lead"])
            run = dialect.install(text, board)
            ready, failed = play()
    sys.argv, sys.modules["__main__"] = argv, worker_main
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if not ready:
        out["status"] = "error" if "main_error" in out else "no_strategy"
        if "main_error" in out:
            out["error"] = out["main_error"]
    else:
        r = result(run, name, clock() - t0)
        out["results"] = [r]
        out["status"] = "ok" if failed is None or r["trades"] else "refused" if isinstance(failed, china.NoFigures) else "error"
        if failed is not None:
            r["cut"] = True
            out["error"] = out["run_error"]
        elif out.get("cut"):
            r["cut"] = True
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(clock() - t0, 2)
    sandbox.suspend()
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--run-dir")
    ap.add_argument("--prepare-minutes")
    ap.add_argument("--minutes")
    ap.add_argument("--daily", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--lead", type=int, default=252)
    ap.add_argument("--sessions", type=int, default=0)
    ap.add_argument("--cash", type=float, default=1_000_000.0)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules")
    ap.add_argument("--libs")
    ap.add_argument("--data")
    ARGS = ap.parse_args()
    if ARGS.prepare_minutes:
        print(china.prepare_minutes(ARGS.bars, ARGS.daily, ARGS.prepare_minutes), "markets")
    else:
        main()
