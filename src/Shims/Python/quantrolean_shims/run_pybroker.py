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
"""Corpus worker for one file with PyBroker strategies (pybroker_names.py), in its own process.

  python -B run_pybroker.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                            [--bars <folder>] [--max-bars 100000] [--markets US500,XAUUSD] [--trades] [--equity] [--time-limit 300]
                            [--modules <folder>] [--libs <folder>] [--data <folder>]

The file runs as __main__ under the sandbox and gets the bars of the markets it names (the folder's share of that name, else the
market the file's words suggest). Every backtest it runs is a result, at most --max-runs for one pass. Of a file that runs none, the
functions and then the methods that reach a backtest are called, callers first, until one of them runs.

[FILLED] What such a function asks for is made by name and named in the result ("filled"): bars for a frame, an object of the author's
own class for a parameter annotated with one (what a function of the file gives, if one says it gives that class), a usual length or
level for a number. A call that fails is made once more with values for the parameters whose default is None.
[PREPARED] Bars go through the file's own prepare functions first; the bars before the longest average is known are left out.
[EVERY-MARKET] A file whose backtests trade one market is run again on each of --markets.
[A-MARKET-EACH] Two tickers the folder does not have are two markets, not one.
[OWN-NUMBERS] A frame of prices the script draws itself is replaced by bars; one with columns of its own beside the prices is run as it is
and marked "own_prices".
[SHARE-PRICES] Strategies buy whole units for a share's price: a market above 500 is handed out divided by a power of ten. Trades are
given back at the market's own prices and with the units that belong to them."""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import io
import json
import os
import re
import sys
import time
import types
import typing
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
from quantrolean_shims import pybroker_names as names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.driver import driven_functions, known_value  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.plans import building_methods, choices  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles, origin  # noqa: E402
from quantrolean_shims.quiet import Quiet  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity, install_missing_finder,  # noqa: E402
                                             lay_settings, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, corpus_tf, yfinance_module  # noqa: E402

OWN_PACKAGES = ("pybroker", "talib", "quantrolean_shims", "pandas_ta", "ta", "yfinance", "ccxt")
BUILDS = {"backtest", "walkforward"}
MARKETS: dict = {}      # a ticker -> the market that stands for it
SCALE: dict = {}        # a ticker -> what its prices were divided by
OWN: set = set()        # (number of the run, ticker) with prices of the script's own
EACH = ("SPY", "IWM", "QQQ", "TLT", "GLD", "EEM", "EFA", "XLE", "XLF", "XLK", "XLU", "XLV", "XLP", "XLI", "XLB", "XLY", "AAPL", "MSFT", "JPM", "XOM", "KO", "PG", "JNJ", "WMT")
ON: list = [None]       # the market every ticker stands for in this pass
PREPARE = re.compile(r"(?i)^_?(prepare|add|attach|compute|calculate|calc)_\w*(data|indicator|feature|sma)")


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
    """a ticker's bars as the package's data sources give them"""
    def rows(name, timeframe=""):
        market = ON[0] or MARKETS.get(str(name)) or bars.symbol_of(str(name))
        if not ON[0] and any(m == market for n, m in MARKETS.items() if n != str(name)):       # [A-MARKET-EACH]
            market = next((m for m in EACH if m in bars.available and m not in MARKETS.values()), market)
        MARKETS[str(name)] = market
        try:
            f = bars.frame(market, corpus_tf(re.sub(r"(?i)(\d+)\s*(min|minute|hour|day|week)s?\b", lambda m: m[1] + m[2][0].lower(), str(timeframe or "1d")), "1d")).tail(ARGS.max_bars)
        except ValueError:
            f = bars.frame(market, "1d").tail(ARGS.max_bars)
        scale = 1.0
        while len(f) and float(f["close"].iloc[0]) / scale >= 500.0:      # [SHARE-PRICES]
            scale *= 10.0
        SCALE[str(name)] = scale
        out = pd.DataFrame({"date": pd.DatetimeIndex(f["date"]).tz_localize(None), "symbol": str(name), **{k: f[k].to_numpy(float) / scale for k in ("open", "high", "low", "close")}, "volume": f["volume"].to_numpy(float)})
        return out.assign(adj_close=out["close"], vwap=(out["high"] + out["low"] + out["close"]) / 3.0)
    return rows


def brought(prices: Prices, rows):
    """the frame to use for one the script gives to Strategy(...) itself"""
    def look(frame):
        parts, changed = [], False
        for name, d in frame.groupby("symbol", sort=False) if "symbol" in frame and "close" in frame else ():
            key = str(name)
            h = origin(prices.handed, d["close"])
            if h is not None:
                MARKETS[key], SCALE[key] = h["symbol"], h["price_scale"]
            elif key not in MARKETS or not np.isin(np.round(d["close"].to_numpy(float), 6), np.round(rows(key)["close"].to_numpy(float), 6)).mean() > 0.9:
                if set(d.columns) <= {*names.BASE, "adj_close", "date"}:        # [OWN-NUMBERS]
                    d, changed = rows(key).tail(max(len(d), 1000))[[c for c in d.columns]].assign(symbol=name), True
                else:
                    OWN.add((len(names.RUNS), key))
            parts.append(d)
        return pd.concat(parts, ignore_index=True) if changed else frame
    return look


USUAL = ((("rsi_oversold",), 30), (("rsi_overbought",), 70), (("fast", "short"), 20), (("slow", "long"), 100), (("buy_window", "entry_window"), 50), (("sell_window", "exit_window"), 200), (("periods", "windows"), (20, 50, 100, 200)), (("window", "period", "lookback", "length", "bars", "days"), 20),
         (("buy_threshold", "oversold", "lower"), 0.2), (("sell_threshold", "overbought", "upper"), 0.8), (("equity", "cash", "capital"), 100000.0), (("cost", "fee", "commission", "slippage", "bps"), 0.0),
         (("pct", "percent"), 3.0), (("mult", "std", "dev"), 2.0), (("weight", "fraction", "size"), 0.5), (("threshold", "risk", "loss", "profit"), 0.05), (("shares", "quantity"), 100))


class Fill:
    """[FILLED] arguments for a function of the file"""
    time_frame = "1d"

    def __init__(self, mod, frame, tickers: list, text: str):
        self.mod, self.frame, self.tickers, self.text, self.made, self.named = mod, frame, tickers, text, {}, {}

    def note(self, fn, prm):
        """the annotation as an object, None without one"""
        if not isinstance(prm.annotation, str):
            return None if prm.annotation is prm.empty else prm.annotation
        try:
            return eval(prm.annotation, {**vars(typing), **vars(sys.modules.get(getattr(fn, "__module__", ""), self.mod))})      # noqa: S307 - the file's own annotation
        except Exception:       # noqa: BLE001 - an annotation that names nothing says nothing
            return None

    def value(self, fn, prm, depth=0):
        low, kind = prm.name.lower(), self.note(fn, prm)
        if typing.get_origin(kind) in (typing.Union, types.UnionType):
            kind = next((k for k in typing.get_args(kind) if k is not type(None)), None)
        if typing.get_origin(kind) is typing.Literal:
            return typing.get_args(kind)[0]
        if isinstance(kind, type) and kind.__module__ not in ("builtins", "typing", names.__name__) and not kind.__module__.startswith(("pandas", "numpy", "datetime", "pathlib", "collections", "decimal")) and depth < 3:
            if kind not in self.made:
                maker = next((g for g in vars(self.mod).values() if inspect.isfunction(g) and g.__module__ == self.mod.__name__ and g is not fn and
                              str(g.__annotations__.get("return", "")).strip("'") in (kind.__name__, str(kind))), None)
                self.made[kind] = (maker or kind)(**self.arguments(maker or kind, depth + 1))
            return self.made[kind]
        if kind is pd.DataFrame or kind is None and low in ("df", "data", "bars", "prices", "prepared", "frame", "ohlcv", "history", "price_data"):
            return self.frame.copy()
        if kind is pd.DatetimeIndex or low == "calendar":
            return pd.DatetimeIndex(self.frame["date"])
        if "date" in low or low.endswith(("_start", "_end")) or low in ("start", "end"):
            day = self.frame["date"].iloc[-1 if "end" in low else 300 if len(self.frame) > 1000 else 1]      # a program's own cut wants bars before it
            return day if kind in (pd.Timestamp, None) else str(day.date()) if kind is str else day
        if low.replace("_", "").endswith("timeframe"):
            return next(iter(choices(self.mod, self.text, prm.name)), self.time_frame)
        if low == "trading_symbol":
            return "USD"
        if any(w in low for w in ("tickers", "symbols", "assets", "stocks", "universe")):
            return list(self.tickers)
        if any(w in low for w in ("ticker", "symbol", "instrument", "stock", "asset", "code")):
            return self.tickers[0]
        if kind is bool:
            return True
        if kind is str or kind is None and low.startswith("strategy"):
            word = low.split("_")[0][:5]
            lists = [v for n, v in vars(self.mod).items() if n.isupper() and word in n.lower() and isinstance(v, (tuple, list, dict)) and v and all(isinstance(x, str) for x in v)]
            return next(iter(choices(self.mod, self.text, prm.name)), next(iter(lists[0]), low) if lists else low)
        value = next((v for words, v in USUAL if any(w in low for w in words)), None)
        if value is None:
            return Quiet(low) if kind is None else kind() if kind in (dict, list, tuple, int, float) else None
        return int(value) if kind is int and not isinstance(value, tuple) else value

    def arguments(self, fn, depth=0, more=False) -> dict:
        given = {}
        for p in inspect.signature(fn).parameters.values():
            if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) or p.default is not p.empty and not (more and p.default is None) or p.name in ("self", "cls"):
                continue
            v = given[p.name] = self.value(fn, p, depth)
            if isinstance(v, (int, float, str, tuple, list, bool)):
                self.named[p.name] = v
        return given

    def prepare(self):
        """[PREPARED]"""
        own = [f for n, f in vars(self.mod).items() if inspect.isfunction(f) and f.__module__ == self.mod.__name__ and PREPARE.search(n)]
        used = []
        for fn in own:
            first = next(iter(inspect.signature(fn).parameters.values()), None)
            if first is None or not (self.note(fn, first) is pd.DataFrame or first.name.lower() in ("df", "data", "frame", "bars", "raw")):
                continue
            try:
                made = fn(**self.arguments(fn))
            except Exception:       # noqa: BLE001 - one that wants something else leaves the bars as they are
                continue
            if isinstance(made, pd.DataFrame) and {"date", "close"} <= set(made.columns) and len(made) > 100:
                self.frame, _ = made.reset_index(drop=True), used.append(fn.__name__)
        whole = self.frame[[c for c in self.frame.columns if self.frame[c].notna().any()]].isna().any(axis=1).to_numpy()
        lead = int(np.argmin(whole)) if whole.any() else 0
        for c in self.frame.columns:        # a column that says from where on everything is known
            if re.search("(?i)ready|warm|valid", c) and self.frame[c].iloc[-1] in (True, 1):
                lead = max(lead, int(np.flatnonzero(~self.frame[c].astype(bool).to_numpy()).max(initial=-1)) + 1)
        if 0 < lead < len(self.frame) // 2:
            self.frame = self.frame.iloc[lead:].reset_index(drop=True)
        return used


def market_of(name) -> str:
    """[ITS-MARKET] the market behind a ticker of the script: in a pass over one market that market, also for a frame the script brought itself (its ticker keeps
    the market of the pass before)"""
    return ON[0] or MARKETS.get(str(name), str(name))


def result(run, seconds: float, number: int) -> dict:
    own = next((x["fn"] for x in run.executions if x["fn"] is not None), None)
    out = {"class": getattr(own, "__qualname__", type(own).__name__).replace("<locals>.", ""), "status": "ok", "kind": "bars", "deposit": round(run.first_cash, 2)}
    trades, left = [], {}
    for name in dict.fromkeys(f[0] for f in run.fills):
        k = SCALE.get(str(name), 1.0)
        rows, rest = round_trips(market_of(name), [(e, q / k, px * k, 0.0) for n, e, q, px in run.fills if n == name])
        trades += rows
        if abs(rest) > 1e-9:
            left[str(name)] = round(rest, 8)
    trades.sort(key=lambda r: r[1])
    values, stamps = np.asarray(run.values_, float), np.array(run.stamps, "datetime64[ns]").astype("datetime64[s]").astype("int64")
    step = int(np.median(np.diff(stamps))) if len(stamps) > 1 else 0
    out.update(symbol=",".join(dict.fromkeys(market_of(n) for n in dict.fromkeys(f[0] for f in run.fills)))[:200] or ON[0] or "", timeframe="1d" if step >= 86400 else f"{step // 3600}h" if step >= 3600 else f"{step // 60}m",
               trades=len(trades), orders=len(run.fills), net=round(sum(r[5] for r in trades), 6), open_at_end=left, bars=len(values), markets={str(k): market_of(k) for k in run.series}, fill_by=run.asked,
               price_scale={str(k): SCALE[str(k)] for k in run.series if SCALE.get(str(k), 1.0) != 1.0}, seconds=round(seconds, 2))
    if run.saw_ahead:
        out["saw_ahead"] = sorted(set(run.saw_ahead))
    own = sorted(str(k) for k in run.series if (number, str(k)) in OWN)
    if own:
        out["own_prices"] = own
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
    names.FRAME[0] = brought(prices, names.SOURCE[0])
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

    def one_pass(on):
        """the results of the file with every ticker on one market, or on its own"""
        ON[0] = on
        for d in (MARKETS, SCALE, OWN, names.PARAMS, names.CUSTOM, names.INDICATORS, names.MODELS, names.HYPER):
            d.clear()
        del names.RUNS[:]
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
                if not isinstance(e, (SystemExit, names.Stopped)) or isinstance(e, SystemExit) and e.code not in (0, None):
                    if key == "main_error":
                        out.setdefault(key, describe_exc(e))
                    else:
                        out.setdefault(key, []).append({**more, **describe_exc(e)})
            return any(r.fills for r in names.RUNS)
        ran = tried(lambda: spec.loader.exec_module(mod), "main_error")
        if not ran and not names.STOP_AT[0]():
            fill = Fill(mod, names.SOURCE[0](on or "SPY"), [on or "SPY"], text)
            targets = [(n, f, None) for n, f in driven_functions(mod, ARGS.file, BUILDS)] + [(f"{c.__name__}.{m}", m, c) for c, ms in building_methods(mod, ARGS.file, BUILDS) for m in ms if not m.startswith("__")]
            prepared = fill.prepare() if targets else []
            named = dict(fill.named)
            for name, fn, cls in targets[:ARGS.max_calls]:
                fill.named = dict(named)

                def call(more=False):
                    if cls is None:
                        return fn(**fill.arguments(fn, more=more))
                    try:
                        obj = cls(**fill.arguments(cls))
                    except Exception:       # noqa: BLE001 - an object of a larger program is run without its setup
                        obj = cls.__new__(cls)
                        obj.__dict__.update(logger=Quiet("logger"))
                    return getattr(obj, fn)(**fill.arguments(getattr(obj, fn), more=more))
                if tried(call, "call_errors", function=name) or tried(lambda: call(True), "call_errors", function=name):
                    out["called"] = {"function": name, "filled": fill.named, "prepared": prepared}
                    break
                if names.STOP_AT[0]():
                    break
        return [result(r, time.time() - t1, i) for i, r in enumerate(names.RUNS)]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        results = one_pass(None)
        own = {m for r in results for m in r.get("symbol", "").split(",") if r.get("trades")}
        if len(own) == 1 and not any(r.get("own_prices") for r in results):       # [EVERY-MARKET]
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
