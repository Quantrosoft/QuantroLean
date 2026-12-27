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
"""Corpus worker for one file with QSTrader strategies (qstrader_names.py), in its own process.

  python -B run_qstrader.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                            [--bars <folder>] [--max-bars 100000] [--markets US500,XAUUSD] [--trades] [--equity] [--time-limit 300]
                            [--modules <folder>] [--libs <folder>] [--data <folder>]

The file runs as __main__ under the sandbox and gets the bars of the markets it names (the folder's share of that name, else the
market the file's words suggest). Every backtest it runs is a result, at most --max-runs for one pass. Of a file that runs none its
functions run, main, backtest ... are called, or its classes with a method run() are, then each of its event strategies is built
and run here; what a function or a
constructor asks for is filled by name and named in the result ("filled").

[EVERY-MARKET] A file whose backtests trade one market is run again on each of --markets.
[PAIR-NAMED] A script whose --tickers names one ticker while its text names a pair (TLT/IEI) gets the pair.
[A-MARKET-EACH] Two tickers the folder does not have are two markets, not one.
[SHARE-PRICES] Strategies buy a fixed number of units for a share's price: a market above 500 is handed out divided by a
power of ten. Trades are given back at the market's own prices and with the units that belong to them."""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import io
import json
import os
import queue
import re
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

from quantrolean_shims import clients, oneprocess, sandbox  # noqa: E402
from quantrolean_shims import qstrader_names as names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.driver import known_value  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity, install_missing_finder,  # noqa: E402
                                             lay_settings, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, yfinance_module  # noqa: E402

OWN_PACKAGES = ("qstrader", "talib", "quantrolean_shims", "pandas_ta", "ta", "yfinance", "ccxt")
RUN_NAME = re.compile(r"(?i)^(run|main|backtest)$|^(run|backtest|test)_|_backtest$")
PAIR = re.compile(r"\b([A-Z]{2,5})/([A-Z]{2,5})\b")
MARKETS: dict = {}      # a ticker -> the market that stands for it
EACH = ("SPY", "IWM", "QQQ", "TLT", "GLD", "EEM", "EFA", "XLE", "XLF", "XLK", "XLU", "XLV", "XLP", "XLI", "XLB", "XLY", "AAPL", "MSFT", "JPM", "XOM", "KO", "PG", "JNJ", "WMT")
ON: list = [None]       # the market every ticker stands for in this pass


def describe_exc(e: BaseException) -> dict:
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    mine = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "?" if inner is None else (
        "strategy" if inner.filename == ARGS.file else "shim" if os.path.abspath(inner.filename).startswith(str(SHIM_ROOT)) else "library")
    return {"type": type(e).__name__, "msg": str(e)[:500], "where": place, "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": f"{mine[-1].lineno}: {(mine[-1].line or '')[:160]}" if mine else ""}


def source(bars: BarSource):
    kept = {}

    def rows(name, seconds):
        market = ON[0] or MARKETS.get(str(name)) or bars.symbol_of(str(name))
        if not ON[0] and any(m == market for n, m in MARKETS.items() if n != str(name)):       # [A-MARKET-EACH]
            market = next((m for m in EACH if m in bars.available and m not in MARKETS.values()), market)
        MARKETS[str(name)] = market
        if (market, seconds) not in kept:
            f = bars.frame(market, "1m" if seconds == 60 else "1d").tail(ARGS.max_bars)
            scale = 1.0
            while len(f) and float(f["close"].iloc[0]) / scale >= 500.0:      # [SHARE-PRICES]
                scale *= 10.0
            at = pd.DatetimeIndex(f["date"]).tz_localize(None)
            kept[market, seconds] = (at.as_unit("s").asi8.tolist(), at.to_pydatetime().tolist(), *((f[k] / scale).tolist() for k in ("open", "high", "low", "close")), f["volume"].tolist(), scale)
        return kept[market, seconds]
    return rows


def first_value(name: str, tickers: list):
    """what an argument without a default gets, by its name"""
    low = name.lower()
    if low == "config":
        return names.modules()["qstrader.settings"].TEST
    if low in ("testing", "filename", "title", "title_str", "benchmark", "model"):
        return {"testing": True, "filename": "", "benchmark": tickers[0]}.get(low, "title")
    if "date" in low or low.endswith("_dt") or low in ("start", "end"):
        return pd.Timestamp("2026-12-31" if "end" in low else "2018-01-01", tz="UTC" if low.endswith("_dt") else None)
    if "alpha" in low:
        return "001"
    if "weights" in low:
        return dict.fromkeys(tickers, 1.0 / len(tickers))
    if "queue" in low or "events" in low:
        return queue.Queue()
    if "tickers" in low or "symbols" in low or "assets" in low:
        return list(tickers)
    if any(w in low for w in ("ticker", "symbol", "instrument", "stock", "asset")):
        return tickers[0]
    for words, value in ((("quantity", "shares", "size"), 100), (("equity", "cash", "capital", "invest"), 100000.0), (("short", "fast"), 10), (("long", "slow"), 30), (("entry", "upper"), 1.5), (("exit", "lower"), 0.5),
                         (("std", "dev", "mult"), 2.0), (("percent", "pct", "threshold", "risk", "loss", "profit"), 0.05)):
        if any(w in low for w in words):
            return value
    return 20


def arguments(fn, tickers: list) -> tuple:
    """(what to call it with, what of it was filled in, the queue in it)"""
    given, filled, q = {}, {}, queue.Queue()
    for p in inspect.signature(fn).parameters.values():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) or p.default is not p.empty:
            continue
        v = given[p.name] = first_value(p.name, tickers)
        if isinstance(v, queue.Queue):
            given[p.name] = q
        else:
            filled[p.name] = v
    return given, filled, q


def build(cls, text: str, tickers: list) -> tuple:
    """(a session with the strategy, what was filled in)"""
    given, filled, q = arguments(cls, tickers)
    exits = re.search(r"""["']EXIT["']""", text) is not None
    sizer = names.LiquidateRebalancePositionSizer(dict.fromkeys(tickers, 0.95 / len(tickers))) if exits else names.NaivePositionSizer()
    return names.TradingSession(None, cls(**given), tickers, 100000.0, events_queue=q, position_sizer=sizer), filled


def result(run, seconds: float) -> dict:
    out = {"class": run.strategy, "status": "ok", "kind": run.kind, "deposit": round(run.first_cash, 2)}
    trades, left = [], {}
    for name in dict.fromkeys(f[0] for f in run.fills):
        k = run.scale.get(name, 1.0)
        rows, rest = round_trips(MARKETS.get(str(name), str(name)), [(e, q / k, px * k, 0.0) for n, e, q, px in run.fills if n == name])
        trades += rows
        if abs(rest) > 1e-9:
            left[str(name)] = round(rest, 8)
    trades.sort(key=lambda r: r[1])
    values = np.asarray(run.values, float)
    out.update(symbol=ON[0] or ",".join(dict.fromkeys(MARKETS.get(str(n), str(n)) for n in dict.fromkeys(f[0] for f in run.fills)))[:200], timeframe=run.timeframe, trades=len(trades), orders=len(run.fills),
               net=round(sum(r[5] for r in trades), 6), open_at_end=left, bars=len(values), markets={k: MARKETS.get(k, k) for k in map(str, run.scale)},
               price_scale={str(k): v for k, v in run.scale.items() if v != 1.0}, seconds=round(seconds, 2))
    if len(values):
        high = np.maximum.accumulate(np.maximum(values, run.first_cash))
        out["equity_dd"] = round(float(np.max(high - np.minimum(values, np.asarray(run.worst, float)))), 6)
    if not run.finished:
        out["cut"] = True
    if ARGS.equity:
        out["_equity"] = (pd.to_datetime(run.stamps, unit="s"), values)
    if ARGS.trades:
        out["trade_list"] = trades
    return out


def leaves(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, names.AbstractStrategy) and c.__module__ == mod.__name__]
    return [c for c in own if not any(o is not c and issubclass(o, c) for o in own)] or own


def words(text: str) -> list:
    """[PAIR-NAMED] the words a script with one ticker is started with"""
    m = re.search(r"""--tickers["']\s*,\s*default\s*=\s*["']([^"',]*)["']""", text)
    pair = next((p for p in PAIR.findall(text) if p not in (("BOT", "SLD"), ("LONG", "SHORT"), ("BUY", "SELL"))), None)
    return [f"--tickers={','.join(pair)}"] if m and pair else []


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
    import talib  # noqa: F401 - before the sandbox
    from quantrolean_shims import compat
    compat.install(text)
    names.install()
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
    oneprocess.fill_argparse(known_value(prices, "SPY", "1d"), "SPY", "1d")
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 1_000_000)
    sys.stdin = io.StringIO("")
    t0, begin, argv, worker_main, results = time.time(), spent(), sys.argv, sys.modules["__main__"], []
    names.STOP_AT[0] = lambda: spent() - begin > ARGS.time_limit
    pair = next(iter(PAIR.findall(text)), None)
    several = re.search(r"tickers\s*\[\s*1\s*\]|num_pairs|pairs?\b", text) is not None
    tickers = [p for p in pair or () if p in bars.available] if several else []
    tickers = tickers if len(tickers) == 2 else (["SPY", "IWM"] if several else ["SPY"])

    def one_pass(on):
        """the results of the file with every ticker on one market, or on its own"""
        ON[0] = on
        MARKETS.clear()
        del names.RUNS[:]
        got, t1 = [], time.time()
        spec = source_spec("__main__", ARGS.file)
        mod = importlib.util.module_from_spec(spec)
        if relative_levels(text):   # [RELATIVE-IMPORTS]
            mod.__package__ = own_package(modules, relative_levels(text))
        sys.argv, sys.modules["__main__"] = [ARGS.file, *words(text)], mod
        seed_draws()    # [SEEDED-DRAWS]
        try:
            spec.loader.exec_module(mod)
        except BaseException as e:  # noqa: BLE001 - every failure is a result
            if isinstance(e, KeyboardInterrupt):
                raise
            if not isinstance(e, (SystemExit, names.Stopped)) or isinstance(e, SystemExit) and e.code not in (0, None):
                out.setdefault("main_error", describe_exc(e))
        if not names.RUNS and "main_error" not in out:
            own = [f for f in vars(mod).values() if getattr(f, "__module__", None) == mod.__name__]
            for fn in ([f for f in own if inspect.isfunction(f) and RUN_NAME.match(f.__name__)] + [c for c in own if isinstance(c, type) and inspect.isfunction(getattr(c, "run", None))])[:3]:
                given, filled, _ = arguments(fn, [on] if on and len(tickers) == 1 else tickers)
                try:
                    made = fn(**given)
                    if isinstance(fn, type):
                        made.run(**arguments(made.run, tickers)[0])
                except BaseException as e:  # noqa: BLE001
                    if isinstance(e, KeyboardInterrupt):
                        raise
                    out.setdefault("call_error", {"function": fn.__name__, **describe_exc(e)})
                if names.RUNS:
                    out["called"] = {"function": fn.__name__, "filled": filled}
                    break
        got += [result(r, time.time() - t1) for r in names.RUNS]
        if not any(r["trades"] for r in got):
            for cls in leaves(mod)[:ARGS.max_classes]:
                del names.RUNS[:]
                t1, filled, error = time.time(), {}, None
                try:
                    session, filled = build(cls, text, [on] if on and len(tickers) == 1 else tickers)
                    session.start_trading()
                except BaseException as e:  # noqa: BLE001
                    if isinstance(e, KeyboardInterrupt):
                        raise
                    error = describe_exc(e)
                r = result(names.RUNS[-1], time.time() - t1) if names.RUNS else {"class": cls.__name__, "symbol": "", "trades": 0}
                r.update({"filled": filled} if filled else {}, **({"status": "error", "error": error} if error else {}))
                got.append(r)
        return got, [c.__name__ for c in leaves(mod)]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        results, out["classes_found"] = one_pass(None)
        own = {m for r in results for m in r.get("symbol", "").split(",") if r.get("trades")}
        if len(own) == 1:       # [EVERY-MARKET]
            for m in [m for m in ARGS.markets.split(",") if m and m not in own and m in bars.available]:
                if names.STOP_AT[0]():
                    out["markets_left_out"] = True
                    break
                results += one_pass(m)[0]
    sys.argv, sys.modules["__main__"] = argv, worker_main
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if files.answered:
        out["price_files"] = files.answered[:20]
    if results:
        out["results"] = results
        out["status"] = "ok" if any(r.get("status") == "ok" for r in results) else "error"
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
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--data", default=None)
    ARGS = ap.parse_args()
    main()
