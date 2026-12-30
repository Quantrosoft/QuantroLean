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
"""Worker: run the backtesting.py strategies of ONE file on the corpus bars and write a result JSON.

  python -I -B run_backtestingpy.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                                    [--bars <folder>] [--max-classes 4] [--max-bars 5000] [--trades] [--equity]
                                    [--modules <folder>] [--max-driven 8] [--rest]

--charts <csv>: stem;symbol;timeframe - the market and the time frame the file is meant for: the first of its symbols, and
the bars of a class that runs alone and of a price file whose name states none; a download without an interval stays daily, as at its source
[OWN-CHART].

--rest: only the strategies a normal run of the file leaves out [LEFT-OUT] - the classes after the first --max-classes, those the
file's own run does not use, and classes another one derives from that are whole strategies themselves
(quantrolean_shims/leftout.py); the result's mode is "rest", its status "nothing_left" when there is none.

--modules <folder>: <folder>/<stem of the file> holds the modules the file imports from its own repository; they
are found after the installed packages, and what they import is answered like the file's own imports
(quantrolean_shims/runner_common.py).

The shim packages (src/Shims/Python) come first on sys.path, so `backtesting` and `talib` are QuantroLean's. The file
runs as __main__ under the sandbox (quantrolean_shims.sandbox), with an empty argv and stdin. When it calls
Backtest.run() or Backtest.optimize(), that Backtest is taken over ("captured"): its strategy and its settings (cash,
commission, spread, margin, trade_on_close, hedging, exclusive_orders, finalize_trades; a FractionalBacktest its
unit) stay, its data is replaced by corpus bars (columns the file added to its frame are kept as NaN) and it runs
once - an optimisation with the first value of each parameter. A frame the file made from bars the stand-ins gave it
(yfinance, ccxt, a price file) stays [OWN-FRAME], with the columns the file added; so does a sample of the library the file
worked on (GOOG, EURUSD or BTCUSD of backtesting.test with its signals in new columns, or resampled): the samples are bars of
the same folder [SAMPLE-PRICES]. An untouched sample is no choice of a market and gives way to the bars of the file's words. A price file or download link that
is not here is answered with corpus bars of the symbol and time frame of its name [PRICE-FILES]
(quantrolean_shims/pricefiles.py). A file whose run sits in a function nobody calls is driven [FILE-RUNS]: its
functions that reach a Backtest are called, callers first, at most --max-driven, until one runs it
(quantrolean_shims/driver.py). A file that never gets there, or whose driven run fails or closes no trade, runs each
leaf Strategy subclass it defines in a Backtest of
its own (cash 10000, no commission). Each run calls the Backtest's own run() (a FractionalBacktest scales its prices
there) after seeding random, numpy.random and optuna's samplers with 0 ([SEEDED-DRAWS]), so a strategy that draws random numbers draws the same ones on
every engine and in every run.

Corpus bars (the bars folder, quantrolean_shims/bars.py): the symbol comes from the words of the file (crypto, forex,
gold, Nasdaq, S&P words; default US500), the time frame from an interval / timeframe the file names (default daily),
the last --max-bars bars. Prices above 500 are divided by a power of ten into 50 - 500 (backtesting.py trades whole
units; the factor is in the result).

Differential test: with the environment variable QL_BTPY_REFERENCE set to the site folder of the original
backtesting.py package, that package is imported instead of the shim's and the file runs the same way on the same
bars. The result names the engine ("engine": "reference").

Result: status per run (ok / error), the exception with the innermost frame and where it lies (shim / reference /
strategy / library / missing-module / data - a column the file's own data had), trades, net, equity drawdown, the
statistics backtesting.py reports."""
from __future__ import annotations

import argparse
import functools
import importlib.util
import io
import json
import os
import re
import sys
import time
import traceback
import warnings
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_BTPY_REFERENCE") or ""
if REFERENCE:
    sys.path.insert(0, REFERENCE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import backtesting  # noqa: E402
import backtesting.lib  # noqa: E402,F401
import backtesting.test  # noqa: E402,F401
from backtesting import Backtest, Strategy  # noqa: E402
from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.dates import Mover  # noqa: E402
from quantrolean_shims.driver import arguments, driven_functions, known_value, share_frame  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles, origin  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.leftout import left_out  # noqa: E402
from quantrolean_shims.renamed import RenamedEngine, renamed_engine  # noqa: E402
from quantrolean_shims.runner_common import (FAMILY, Captured, MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             chart_of, flush_equity, install_missing_finder, lay_settings, load_on, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, yfinance_module  # noqa: E402
from quantrolean_shims import clients, oneprocess, slips, surroundings  # noqa: E402 - [PRICE-CLIENTS] [ONE-PROCESS] [ASKED-ARGS] [AUTHOR-SLIPS]

OWN_PACKAGES = ("backtesting", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
OPTIMIZE_ARGS = ("maximize", "method", "max_tries", "constraint", "return_heatmap", "return_optimization",
                 "random_state")
SETTINGS = ("cash", "spread", "commission", "margin", "trade_on_close", "hedging", "exclusive_orders",
            "finalize_trades")
STATS = ("Return [%]", "Buy & Hold Return [%]", "Max. Drawdown [%]", "Sharpe Ratio", "Win Rate [%]",
         "Exposure Time [%]", "Profit Factor", "SQN")


class _Captured(BaseException):
    """raised by the patched Backtest.run / optimize to end the file's own run before it starts"""


def where(path: str) -> str:
    p = os.path.abspath(path)
    if REFERENCE and p.startswith(os.path.abspath(REFERENCE)):
        return "reference"
    if p.startswith(str(SHIM_ROOT)):
        return "shim"
    if p == os.path.abspath(ARGS.file):
        return "strategy"
    return "library"


def describe_exc(e: BaseException) -> dict:
    cause = e.__cause__
    if isinstance(e, RuntimeError) and cause is not None and str(e).startswith('Indicator "'):
        # Strategy.I wraps the indicator function's own error; that error says where the problem lies
        d = describe_exc(cause)
        d["msg"] = f"{e} {d['type']}: {d['msg']}"[:500]
        d["type"] = f"Indicator/{d['type']}"
        return d
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    strat = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    own_syntax = isinstance(e, SyntaxError) and e.filename and os.path.abspath(e.filename) == os.path.abspath(ARGS.file)
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(
        e, sandbox.SandboxViolation) else ("strategy" if own_syntax or getattr(e, "ql_caller_error", False) else (
            where(inner.filename) if inner else "?"))
    if isinstance(e, AttributeError) and str(e).startswith("Column '") and str(e).endswith("' not in data"):
        place = "data"  # the strategy reads a column its own data had (signals, features) that plain bars lack
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": place,
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


TF_WORDS = ((r"""(?:interval|timeframe|tf|freq|period|granularity)\s*[=:]\s*['"](\d+)\s*(m|min|h|d|wk|w)['"]""", None),
            (r"""['"](1|5|15|30)m['"]""", "m"), (r"""['"](1|4)h['"]""", "h"))


def timeframe_for(text: str) -> str:
    """the corpus time frame closest to an interval the file names (yfinance / ccxt style), else daily"""
    low = text.lower()
    for rx, unit in TF_WORDS:
        m = re.search(rx, low)
        if not m:
            continue
        n, u = int(m.group(1)), unit or m.group(2)
        if u in ("m", "min"):
            return "1m" if n < 5 else "5m" if n < 15 else "15m" if n < 30 else "30m" if n < 60 else "1h"
        if u == "h":
            return "1h" if n < 4 else "4h"
        if u in ("wk", "w"):
            return "1w"
        return "1d"
    return "1d"


def corpus_frame(bars: BarSource, sym: str, tf: str, max_bars: int) -> tuple:
    df = bars.frame(sym, tf).tail(max_bars)
    first = float(df["close"].iloc[0]) if len(df) else 0.0
    scale = 1.0
    while first / scale >= 500.0:
        scale *= 10.0
    out = pd.DataFrame({"Open": df["open"].values / scale, "High": df["high"].values / scale,
                        "Low": df["low"].values / scale, "Close": df["close"].values / scale,
                        "Volume": df["volume"].values.astype(float)},
                       index=pd.DatetimeIndex(pd.to_datetime(df["date"]).dt.tz_localize(None).values))
    return out, scale


def sample_prices(bars: BarSource, prices: Prices, max_bars: int) -> None:
    """[SAMPLE-PRICES] GOOG, EURUSD and BTCUSD of backtesting.test: bars of the run's folder, known as handed out"""
    def frame(symbol, tf):
        if symbol not in bars.available:
            return None
        out, scale = corpus_frame(bars, symbol, tf, max_bars)
        prices.handed.append({"symbol": symbol, "tf": tf, "price_scale": scale, "close": out["Close"].to_numpy(dtype=float), "sample": True})
        return out
    sys.modules["backtesting.test"].SOURCE = frame


def run_result(label: str, stats, cash: float, want_trades: bool) -> dict:
    eq = np.asarray(stats["_equity_curve"]["Equity"], dtype=float)
    peak = np.maximum.accumulate(eq) if len(eq) else eq
    dd = peak - eq
    trades = stats["_trades"]
    res = {"class": label, "status": "ok", "trades": int(stats["# Trades"]),
           "net": round(float(stats["Equity Final [$]"]) - cash, 2), "start_value": cash,
           "equity_dd": round(float(dd.max()) if len(dd) else 0.0, 2),
           "equity_dd_pct_start": round(float(dd.max()) / cash * 100, 2) if len(dd) and cash else 0.0,
           "steps": len(eq), "open_at_end": 0,
           "stats": {k: (None if not isinstance(stats.get(k), (int, float, np.floating, np.integer))
                         or not np.isfinite(stats.get(k)) else round(float(stats.get(k)), 6)) for k in STATS}}
    strat = stats["_strategy"]
    res["open_at_end"] = len(getattr(strat, "trades", ()) or ())
    unpaid = getattr(getattr(strat, "_broker", None), "ql_unpaid", 0)
    if unpaid:
        res["unpaid_orders"] = unpaid
    if ARGS.equity:
        res["_equity"] = (stats["_equity_curve"].index, eq)
    if want_trades:
        res["trade_list"] = [[str(r.EntryTime), str(r.ExitTime), float(r.Size), round(float(r.EntryPrice), 8),
                              round(float(r.ExitPrice), 8), round(float(r.PnL), 4)] for r in trades.itertuples()]
    return res


def run_backtest(make, label: str, kwargs: dict, cash: float, want_trades: bool, info: dict) -> dict:
    t0 = time.time()
    stage = "data"
    try:
        bt = make()
        stage = "run"
        seed_draws()  # strategies that draw random numbers run the same draws on every engine and every run [SEEDED-DRAWS]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            stats = bt.run(**kwargs)  # the class's own run (FractionalBacktest scales there)
        res = run_result(label, stats, cash, want_trades)
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        res = {"class": label, "status": "error", "stage": stage, "error": describe_exc(e)}
    res.update(info)
    res["seconds"] = round(time.time() - t0, 2)
    return res


def run_paid(make, label: str, kwargs: dict, settings: dict, info: dict) -> dict:
    """[ENOUGH-MARGIN] make(settings) run; when the flat account could not pay more orders than it traded (one bitcoin at
    10000, 1 % risk with a stop 0.2 % away) the rule runs on 100 times the money and margin, and the result keeps the
    figures of the author's own account"""
    cash = float(settings.get("cash", 10_000))
    own = run_backtest(lambda: make(settings), label, kwargs, cash, ARGS.trades, info)
    if own.get("unpaid_orders", 0) <= own.get("trades", 0):
        return own
    rich = {**settings, "cash": cash * 100, "margin": settings.get("margin", 1.) / 100}
    more = run_backtest(lambda: make(rich), label, kwargs, cash * 100, ARGS.trades, info)
    if more.get("trades", 0) <= own["trades"]:
        return own
    more["enough_margin"] = 100
    more["own_account"] = {k: own.get(k) for k in ("trades", "net", "start_value", "equity_dd", "unpaid_orders")}
    return more


def run_awake(make, label: str, kwargs: dict, settings: dict, info: dict, coin=None) -> dict:
    """[SILENT-RUN] run_paid; a rule that ends well with no or hardly a closed trade runs again with what may have been missing:
    - it turns by buy() and sell() and holds a position to the end: exclusive_orders=True, the switch its author sets where he builds the
      Backtest (the file has only the class). Without it an order against an all-in position has no money and is dropped, or sells the odd
      unit its cash still pays;
    - it was never in the market: a livelier one, coin() = (make, info) on the bars of a coin. A fall of 5 % within nine bars is an event of a
      share or a coin, not of an index.
    The run that trades counts, its "silent_with" says with what and how often the rule had traded before"""
    own = run_paid(make, label, kwargs, settings, info)
    if own["status"] != "ok" or own.get("trades", 0) >= 10:
        return own
    tries = []
    if own.get("open_at_end") and not settings.get("exclusive_orders"):
        tries.append((make, {**settings, "exclusive_orders": True}, info))
    if coin is not None and not own.get("trades"):
        made, about = coin()
        tries.append((made, settings, about))
    for made, changed, about in tries:
        again = run_paid(made, label, kwargs, changed, about)
        if again["status"] == "ok" and again.get("trades", 0) > 2 * own.get("trades", 0):
            again["silent_with"] = {"exclusive_orders": bool(settings.get("exclusive_orders")), "market": info["datas"][0]["symbol"],
                                    "trades": own.get("trades", 0)}
            return again
    return own


def drive(mod, prices: Prices, symbol: str, classes: list, captured: list) -> list:
    """[FILE-RUNS] call the file's functions that reach a Backtest, callers first, until one runs it"""
    report = []
    frame, bars_given = share_frame(prices, symbol)
    for name, fn in driven_functions(mod, ARGS.file, {"Backtest", "FractionalBacktest"})[:ARGS.max_driven]:
        try:
            kwargs, missing = arguments(fn, frame, symbol, prices.tf, classes)
        except (TypeError, ValueError):
            continue
        if missing:
            report.append({"function": name, "status": "skipped", "missing": missing})
            continue
        if kwargs:
            prices.handed.append(bars_given)
        try:
            seed_draws()  # [SEEDED-DRAWS]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fn(**kwargs)
            report.append({"function": name, "status": "no run"})
        except _Captured:
            report.append({"function": name, "status": "captured"})
        except BaseException as e:  # noqa: BLE001 - a failing function is reported, the next one is tried
            if isinstance(e, KeyboardInterrupt):
                raise
            report.append({"function": name, "status": "error", "error": describe_exc(e)})
        if captured:
            break
    return report


def leaf_classes(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, Strategy)
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    return leaves or own


def first_values(kwargs: dict) -> dict:
    out = {}
    for k, v in kwargs.items():
        if k in OPTIMIZE_ARGS:
            continue
        if isinstance(v, str) or not hasattr(v, "__iter__"):
            out[k] = v
        else:
            seq = list(v)
            if seq:
                out[k] = seq[0]
    return out


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    market, chart_tf = chart_of(ARGS.charts, ARGS.file)  # [OWN-CHART]
    given_file = ARGS.file
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    symbols = symbols_for(text)
    if market:
        symbols = [market] + [s for s in symbols if s != market]
    if market or chart_tf:
        out["chart"] = [market, chart_tf]
    tf = chart_tf or timeframe_for(text)
    BarSource.other_future = ARGS.other_future
    bars = BarSource(Path(ARGS.bars), symbols[0])
    frame, scale = corpus_frame(bars, symbols[0], tf, ARGS.max_bars)
    info = {"datas": [{"symbol": symbols[0], "tf": tf, "bars": len(frame), "price_scale": scale}]}
    os.chdir(run_dir)
    from quantrolean_shims import lean
    lean.indicators()  # load the .NET runtime and Lean before the sandbox: it blocks loading native libraries
    from quantrolean_shims import compat
    compat.install(text)  # numpy 1 / pandas 1 names the strategy may still use
    add_libs(ARGS.libs)  # --libs: extra library packages, before preload
    preload(text, OWN_PACKAGES)  # libraries may load native parts (DLL calls) on import: before the sandbox
    modules = repo_modules(ARGS.modules, ARGS.file)  # --modules: the file's own repository modules; their
    for source in repo_sources(modules):  # installed imports load before the sandbox as well
        preload(source, OWN_PACKAGES)
    # yfinance / ccxt answered with corpus bars, the same on both engines (the real yfinance reaches the network
    # through a native library the sandbox cannot see)
    prices = Prices(bars, tf, ARGS.max_bars, share_prices=True)
    if not REFERENCE:
        sample_prices(bars, prices, ARGS.max_bars)
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)
    files = PriceFiles(prices, symbols, run_dir, text)
    files.install()  # [PRICE-FILES]
    settings = settings_files(ARGS.data, given_file, modules)
    sandbox.install(run_dir)
    lay_settings(settings, out)     # [SETTINGS-FILES]
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    names = renamed_engine(text, modules)
    if names:                       # [RENAMED-BACKTESTING]
        sys.meta_path.insert(0, RenamedEngine(names, modules, lambda: share_frame(prices, symbols[0])[0], SETTINGS))
        out["renamed_platform"] = sorted(names)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.install()
    if not REFERENCE:
        slips.use(ARGS.file, modules)
    oneprocess.fill_argparse(known_value(prices, symbols[0], tf), symbols[0], tf)
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    captured = []
    real_init, real_run, real_opt = Backtest.__init__, Backtest.run, Backtest.optimize

    def init(self, *args, **kwargs):
        if not hasattr(self, "_ql_init"):
            self._ql_init = (args, dict(kwargs))
        real_init(self, *args, **kwargs)

    def capture_run(self, **kwargs):
        captured.append((self, kwargs))
        raise _Captured()

    def capture_opt(self, **kwargs):
        captured.append((self, first_values(kwargs)))
        raise _Captured()

    Backtest.__init__, Backtest.run, Backtest.optimize = init, capture_run, capture_opt
    mover = Mover(text, *prices.window(symbols[0]))  # [AUTHOR-DATES]
    if mover.report:
        out["dates_moved"] = mover.report
    spec = source_spec("__main__", ARGS.file, mover)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):   # [RELATIVE-IMPORTS]
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            surroundings.prepare(mod, "backtesting", finder, out, text, *repo_sources(modules))
            load_on(spec, mod, finder, out)     # [LEFT-BY-EXIT]
    except _Captured:
        pass
    except BaseException as e:  # noqa: BLE001 - the file's own setup may fail; its classes may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    compat.numpy1_view(mod)
    classes = leaf_classes(mod)
    try:
        if not captured:
            driven = drive(mod, prices, symbols[0], classes, captured)
            if driven:
                out["driven"] = driven
    finally:
        Backtest.__init__, Backtest.run, Backtest.optimize = real_init, real_run, real_opt
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    out["classes_found"] = [c.__name__ for c in classes]
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    out["symbols"] = symbols[:1]

    coin = next((c for c in ("BTCUSD", "ETHUSD") if c in bars.available and FAMILY.get(symbols[0]) != "crypto"), None)

    def coin_bars():
        there, factor = corpus_frame(bars, coin, tf, ARGS.max_bars)
        return there, {"datas": [{"symbol": coin, "tf": tf, "bars": len(there), "price_scale": factor}]}

    def alone_runs(chosen):
        def livelier(c):
            there, about = coin_bars()
            return (lambda s: Backtest(there, c, **s)), about

        return [run_awake(lambda s, c=c: Backtest(frame, c, **s), c.__name__, {}, {"cash": 10_000}, info,
                          functools.partial(livelier, c) if coin else None) for c in chosen]

    if ARGS.rest:   # [LEFT-OUT]
        out["mode"] = "rest"
        out["results"] = alone_runs(left_out(mod, Strategy, ARGS.max_classes, calls=frozenset(("buy", "sell", "set_signal")),
                                             used=[captured[0][0]._strategy] if captured else None))
    elif captured:
        bt, kwargs = captured[0]
        args, init_kwargs = getattr(bt, "_ql_init", ((), {}))
        own = args[0] if args else init_kwargs.get("data")
        data = frame.copy()
        found = origin(prices.handed, own["Close"]) if isinstance(own, pd.DataFrame) and "Close" in own.columns else None
        if found is not None and found.get("sample") and len(own) == len(found["close"]) and set(own.columns) <= set(frame.columns):
            found = None        # [SAMPLE-PRICES] untouched
        if found is not None:   # [OWN-FRAME]
            data = own
            info = {"datas": [{"symbol": found["symbol"], "tf": found["tf"], "bars": len(own),
                               "price_scale": found["price_scale"], "own_frame": True}]}
        elif isinstance(own, pd.DataFrame):
            for col in own.columns:
                if col not in data.columns:
                    data[col] = np.nan
        settings = {k: v for k, v in init_kwargs.items() if k in SETTINGS}
        strategy = bt._strategy
        if hasattr(bt, "_fractional_unit"):
            settings["fractional_unit"] = bt._fractional_unit

        def make(s):
            return type(bt)(data, strategy, **s)

        def livelier():
            there, about = coin_bars()
            for col in data.columns:
                if col not in there.columns:
                    there[col] = np.nan
            return (lambda s: type(bt)(there, strategy, **s)), about

        out["mode"] = "captured"
        out["results"] = [run_awake(make, strategy.__name__, kwargs, settings, info, livelier if coin and found is None else None)]
    failed = "driven" in out and not any(r.get("trades") for r in out.get("results") or [])
    if classes and (not captured or failed) and not ARGS.rest:
        info = {"datas": [{"symbol": symbols[0], "tf": tf, "bars": len(frame), "price_scale": scale}]}
        alone = alone_runs(classes[:ARGS.max_classes])
        if not captured or any(r.get("trades") for r in alone):   # a driven run without a trade gives way to one with
            if captured:
                out["driven_results"] = [{k: v for k, v in r.items() if not k.startswith("_") and k != "trade_list"}
                                         for r in out["results"]]
            out["mode"] = "own"
            out["results"] = alone
    if files.answered:
        out["price_files"] = files.answered
    if slips.used():
        out["author_slips"] = slips.used()
    if out.get("results"):
        out["status"] = "ok" if any(r["status"] == "ok" for r in out["results"]) else "error"
    elif ARGS.rest and classes:
        out["status"] = "nothing_left"
    elif "main_error" in out:
        out["stage"] = "import"
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    out["sandbox"] = sandbox.events()
    out["stdout_dropped"] = getattr(sys.stdout, "dropped", 0)
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--max-driven", type=int, default=8)
    ap.add_argument("--rest", action="store_true")  # [LEFT-OUT] only what a normal run leaves out
    ap.add_argument("--max-bars", type=int, default=5000)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
    ap.add_argument("--data", default=None)  # [SETTINGS-FILES] the repositories' settings files (runner_common.settings_files)
    ap.add_argument("--charts", default=None)   # [OWN-CHART] csv stem;symbol;timeframe
    ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
    ap.add_argument("--other-future", type=int, default=None)  # [OTHER-FUTURE] epoch seconds (bars.py)
    ARGS = ap.parse_args()
    main()
