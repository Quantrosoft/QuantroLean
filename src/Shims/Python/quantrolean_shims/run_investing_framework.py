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
"""Corpus worker for one file with strategies of the investing algorithm framework (investing_names.py), in its own process.

  python -B run_investing_framework.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                            [--bars <folder>] [--max-bars 100000] [--markets US500,XAUUSD] [--trades] [--equity] [--time-limit 300]
                            [--modules <folder>] [--libs <folder>] [--data <folder>]

The file runs as __main__ under the sandbox; a backtest it runs, or a start of its application, is a result, at most --max-runs for one pass.
Of a file that runs none, the application's strategies are run, else the strategy classes it writes, built with arguments by name
("called", "filled"; run_pybroker.py [FILLED]).

[EVERY-MARKET] A file whose strategies trade one market is run again on each of --markets.
[A-MARKET-EACH] Two symbols the folder does not have are two markets, not one."""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import io
import json
import os
import sys
import time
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

from quantrolean_shims import clients, indicator_packages, oneprocess, run_pybroker, sandbox  # noqa: E402
from quantrolean_shims import investing_names as names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.driver import known_value  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, add_libs, add_repo_modules, flush_equity, install_missing_finder,  # noqa: E402
                                             lay_settings, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, corpus_tf, yfinance_module  # noqa: E402

OWN_PACKAGES = ("investing_algorithm_framework", "pyindicators", "tulipy", "talib", "quantrolean_shims", "pandas_ta", "ta", "yfinance", "ccxt")
MARKETS: dict = {}      # a ticker -> the market that stands for it
EACH = ("LTCUSD", "DOTUSD", "XRPUSD", "SOLUSD", "ETHUSD", "LINKUSD", "BCHUSD", "AVAXUSD", "BNBUSD", "DOGEUSD", "XAUUSD", "XAGUSD", "US500", "NAS100", "GER40", "EURUSD", "USDJPY", "SPY", "IWM", "QQQ", "TLT", "GLD", "EEM", "EFA", "XLE", "XLF", "XLK", "XLU", "XLV", "XLP", "XLI", "XLB", "XLY", "AAPL", "MSFT", "JPM", "XOM", "KO", "PG", "JNJ", "WMT")
ON: list = [None]       # the market every ticker stands for in this pass


describe_exc = run_pybroker.describe_exc


def source(bars: BarSource):
    """a symbol's bars at the wanted time frame"""
    def rows(name, timeframe="1d"):
        key = names.base(name)
        market = ON[0] or MARKETS.get(key) or bars.symbol_of(str(name))
        if not ON[0] and key not in MARKETS and (str(name) in bars.substituted and market == bars.main or market in MARKETS.values()):       # [A-MARKET-EACH]
            market = next((m for m in EACH if m in bars.available and m not in MARKETS.values()), market)
        MARKETS[key] = market
        return bars.frame(market, corpus_tf(str(timeframe).replace("H", "h").replace("D", "d"), "1d")).tail(ARGS.max_bars)
    return rows


def result(run, seconds: float) -> dict:
    out = {"class": type(run.strategy).__name__, "status": "ok", "kind": "bars", "deposit": round(run.first_cash, 2)}
    trades, left = [], {}
    for name in dict.fromkeys(f[0] for f in run.fills):
        rows, rest = round_trips(MARKETS.get(str(name), str(name)), [(e, q, px, 0.0) for n, e, q, px in run.fills if n == name])
        trades += rows
        if abs(rest) > 1e-9:
            left[str(name)] = round(rest, 8)
    trades.sort(key=lambda r: r[1])
    values, stamps = np.asarray(run.values_, float), np.asarray(run.stamps, np.int64)
    out.update(symbol=ON[0] or ",".join(dict.fromkeys(MARKETS.get(str(n), str(n)) for n in dict.fromkeys(f[0] for f in run.fills)))[:200], timeframe=run.time_frame,
               trades=len(trades), orders=len(run.fills), net=round(sum(r[5] for r in trades), 6), open_at_end=left, bars=len(values), markets={str(k): MARKETS.get(str(k), str(k)) for k in run.series}, fill_by=run.asked,
               seconds=round(seconds, 2))
    if run.saw_ahead:
        out["saw_ahead"] = sorted(set(run.saw_ahead))
    if len(values):
        high = np.maximum.accumulate(np.maximum(values, run.first_cash))
        out["equity_dd"] = round(float(np.max(high - np.minimum(values, np.asarray(run.worst, float)))), 6)
    if not run.finished:
        out["cut"] = True
    if ARGS.equity:
        out["_equity"] = (pd.to_datetime(stamps, unit="s"), values)
    if ARGS.trades:
        out["trade_list"] = trades
    return out


def main():
    out = {"file": ARGS.file, "status": "error"}
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
    bars = BarSource(Path(ARGS.bars), symbols_for(text)[0])
    named = bars.symbol_of
    bars.symbol_of = lambda ticker: ON[0] or named(ticker)      # prices a script fetches or reads itself are the pass's market as well
    os.chdir(run_dir)
    import polars, talib  # noqa: E401, F401 - before the sandbox
    from quantrolean_shims import compat
    compat.install(text)
    names.install()
    indicator_packages.install()
    run_pybroker.ARGS = ARGS
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for repo in repo_sources(modules):
        preload(repo, OWN_PACKAGES)
    prices = Prices(bars, "1d", ARGS.max_bars, share_prices=True)
    sys.modules["yfinance"], sys.modules["ccxt"] = yfinance_module(prices), ccxt_module(prices)
    files = PriceFiles(prices, symbols_for(text), run_dir, chr(10).join([text, *repo_sources(modules)]))
    files.install()  # [PRICE-FILES]
    settings = settings_files(ARGS.data, ARGS.file, modules)
    names.SOURCE[0], names.MAX_RUNS[0] = source(bars), ARGS.max_runs
    sandbox.install(run_dir)
    if settings:
        lay_settings(settings, out)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.install()
    oneprocess.fill_argparse(known_value(prices, "BTCUSD", "1h"), "BTCUSD", "1h")
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 1_000_000)
    sys.stdin = io.StringIO("")
    t0, begin, argv, worker_main, results = time.time(), spent(), sys.argv, sys.modules["__main__"], []
    names.STOP_AT[0] = lambda: spent() - begin > ARGS.time_limit

    def one_pass(on):
        """the results of the file with every ticker on one market, or on its own"""
        ON[0] = on
        MARKETS.clear()
        del names.RUNS[:], names.APPS[:]
        t1 = time.time()
        spec = source_spec("__main__", ARGS.file)
        mod = importlib.util.module_from_spec(spec)
        if relative_levels(text):   # [RELATIVE-IMPORTS]
            mod.__package__ = own_package(modules, relative_levels(text))
        sys.argv, sys.modules["__main__"] = [ARGS.file], mod
        seed_draws()    # [SEEDED-DRAWS]

        def tried(call, key, **more):
            """does it run a backtest; its failure is a note"""
            try:
                call()
            except BaseException as e:  # noqa: BLE001 - every failure is a result
                if isinstance(e, KeyboardInterrupt):
                    raise
                if not isinstance(e, SystemExit) or e.code not in (0, None):
                    if key == "main_error":
                        out.setdefault(key, describe_exc(e))
                    else:
                        out.setdefault(key, []).append({**more, **describe_exc(e)})
            return any(r.fills for r in names.RUNS)
        ran = tried(lambda: spec.loader.exec_module(mod), "main_error")
        if not ran and not names.STOP_AT[0]():
            apps = [x for a in names.APPS for x in a.strategies]
            targets = [(getattr(x, "__name__", type(x).__name__), x) for x in apps] or [(k, c) for k, c in vars(mod).items() if inspect.isclass(c) and issubclass(c, names.TradingStrategy) and c.__module__ == mod.__name__]
            for name, x in targets[:ARGS.max_calls]:
                fill = run_pybroker.Fill(mod, names.SOURCE[0]("BTC/USD", "1d"), ["BTC"], text)
                fill.time_frame = "2h"
                MARKETS.clear()

                def call():
                    made = x(**fill.arguments(x)) if isinstance(x, type) else x
                    names.APPS[0].run_backtest(strategy=made) if names.APPS else names.App().run_backtest(strategy=made)
                n = len(names.RUNS)
                tried(call, "call_errors", function=name)
                if len(names.RUNS) > n:
                    out.setdefault("called", []).append({"function": name, "filled": fill.named})
                if names.STOP_AT[0]():
                    break
        return [result(r, time.time() - t1) for r in names.RUNS]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        results = one_pass(None)
        own = {m for r in results for m in r.get("symbol", "").split(",") if r.get("trades")}
        if len(own) == 1:       # [EVERY-MARKET]
            for m in [m for m in ARGS.markets.split(",") if m and m not in own and m in bars.available]:
                if names.STOP_AT[0]():
                    out["markets_left_out"] = True
                    break
                results += one_pass(m)
    sys.argv, sys.modules["__main__"] = argv, worker_main
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if files.answered:
        out["price_files"] = files.answered[:20]
    if out.get("call_errors"):
        out["call_errors"] = out["call_errors"][:6]
    if results:
        out["results"] = results
        out["status"] = "ok"
    elif "main_error" in out:
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    sandbox.suspend()
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--markets", default="")
    ap.add_argument("--max-bars", type=int, default=100000)
    ap.add_argument("--max-runs", type=int, default=4)
    ap.add_argument("--max-calls", type=int, default=8)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--data", default=None)
    ARGS = ap.parse_args()
    main()
