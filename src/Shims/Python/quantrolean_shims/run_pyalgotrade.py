# MIT License
#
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
"""Corpus worker for one file with PyAlgoTrade strategies (pyalgotrade_names.py), in its own process.

  python -B run_pyalgotrade.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                               [--bars <folder>] [--max-bars 20000] [--trades] [--equity] [--charts <csv>] [--time-limit 300]
                               [--modules <folder>] [--libs <folder>]

The file runs as __main__ under the sandbox: its feeds hand out the bars of the markets they name (the folder's share of that
name, else the market the file's words suggest), and every strategy it runs is a result - at most --max-runs, a search over
parameters stops there. A file that runs none gets each of its strategy classes built and run here; what its constructor
asks for is filled by name (first_value) and named in the result ("filled").

[SHARE-PRICES] Strategies buy a fixed number of units for a share's price: a market above 500 is handed out divided by a
power of ten. Trades are given back at the market's own prices and with the units that belong to them."""
from __future__ import annotations

import argparse
import ast
import builtins
import importlib.util
import inspect
import io
import json
import os
import re
import subprocess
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

from quantrolean_shims import clients, oneprocess, python2, sandbox  # noqa: E402
from quantrolean_shims import pyalgotrade_names as names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.driver import known_value  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, chart_of, flush_equity,  # noqa: E402
                                             install_missing_finder, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, yfinance_module  # noqa: E402

OWN_PACKAGES = ("pyalgotrade", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
TF = {60: "1m", 300: "5m", 900: "15m", 1800: "30m", 3600: "1h", 14400: "4h", 86400: "1d", 604800: "1w"}


def describe_exc(e: BaseException) -> dict:
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    mine = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "?" if inner is None else (
        "strategy" if inner.filename == ARGS.file else "shim" if os.path.abspath(inner.filename).startswith(str(SHIM_ROOT)) else "library")
    return {"type": type(e).__name__, "msg": str(e)[:500], "where": place, "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": f"{mine[-1].lineno}: {(mine[-1].line or '')[:160]}" if mine else ""}


def source(bars: BarSource, tf: str | None):
    def rows(name, seconds):
        want = TF.get(int(seconds), "1d") if seconds != names.DAY or tf is None else tf
        sym = bars.symbol_of(str(name))
        MARKETS[str(name)] = sym
        f = bars.frame(sym, want).tail(ARGS.max_bars)
        scale = 1.0
        while len(f) and float(f["close"].iloc[0]) / scale >= 500.0:      # [SHARE-PRICES]
            scale *= 10.0
        at = f["date"].dt.tz_localize(None)
        return ((f["date"].astype("int64") // 10**9 if str(f["date"].dtype).startswith("datetime64[ns") else f["date"].dt.as_unit("s").astype("int64")).tolist(), at.dt.to_pydatetime().tolist()
                if hasattr(at.dt.to_pydatetime(), "tolist") else list(at.dt.to_pydatetime()), *((f[k] / scale).tolist() for k in ("open", "high", "low", "close")), f["volume"].tolist(), scale)
    return rows


MARKETS: dict = {}      # an instrument's name -> the market that stands for it


FILL = re.compile("feed|instrument|symbol|ticker|money|cash", re.I)


def first_value(name: str, main: str):
    """what a constructor's argument without a default gets, by its name"""
    low = name.lower()
    if "feed" in low:
        return None
    if any(w in low for w in ("instrument", "symbol", "ticker", "stock", "code", "asset")):
        return [main] if low.endswith(("s", "list")) else main
    for words, value in ((("entrysma",), 200), (("exitsma",), 5), (("rsiperiod",), 2), (("cash", "capital", "money"), 1000000), (("short", "fast"), 10), (("long", "slow"), 30), (("signal",), 9), (("overbought", "upper", "sell"), 70),
                         (("oversold", "lower", "buy"), 30), (("std", "dev", "mult"), 2), (("percent", "pct", "threshold", "risk", "loss", "profit"), 0.05)):
        if any(w in low for w in words):
            return value
    return 20


def build(cls, main: str) -> tuple:
    """(the strategy, what was filled in)"""
    feed, given, filled = names.Feed(), {}, {}
    for p in list(inspect.signature(cls.__init__).parameters.values())[1:]:
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) or p.default is not p.empty and not (
                p.default is None and FILL.search(p.name) or type(p.default) in (str, int) and not p.default and (FILL.search(p.name) or "period" in p.name.lower())):
            continue        # instrument="", shortPeriod=0 are no values to trade with
        given[p.name] = feed if "feed" in p.name.lower() else first_value(p.name, main)
        if given[p.name] is not feed:
            filled[p.name] = given[p.name]
    feed.addBarsFromCSV(main)
    for v in filled.values():
        for name in v if isinstance(v, list) else [v]:
            if isinstance(name, str):
                feed.addBarsFromCSV(name)
    return cls(**given), filled


def result(run, seconds: float, error=None) -> dict:
    out = {"class": type(run).__name__, "status": "ok", "deposit": round(run.first_cash, 2)}
    trades, left, scale = [], {}, getattr(run._feed, "scale", {})
    for name in dict.fromkeys(f[0] for f in run._broker.fills):
        k = scale.get(name, 1.0)
        rows, rest = round_trips(MARKETS.get(str(name), str(name)), [(e, q / k, px * k, fee) for i, e, q, px, fee in run._broker.fills if i == name])
        trades += rows
        if abs(rest) > 1e-9:
            left[str(name)] = round(rest, 8)
    trades.sort(key=lambda r: r[1])
    values = np.asarray(run.values, float)
    out.update(trades=len(trades), orders=len(run._broker.fills), net=round(sum(r[5] - r[8] for r in trades), 6), open_at_end=left, bars=len(values), markets={k: v for k, v in MARKETS.items() if k in map(str, scale)},
               price_scale={str(k): v for k, v in scale.items() if v != 1.0}, seconds=round(seconds, 2))
    if len(values):
        high = np.maximum.accumulate(np.maximum(values, run.first_cash))
        out["equity_dd"] = round(float(np.max(high - np.minimum(values, np.asarray(run.worst, float)))), 6)
    if run._broker.short_of_cash:
        out["short_of_cash"] = run._broker.short_of_cash
    if ARGS.equity:
        out["_equity"] = (pd.to_datetime(run.stamps, unit="s"), values)
    if ARGS.trades:
        out["trade_list"] = trades
    if error is not None:
        out.update(status="error", error=error)
    return out


def none_first(file: str, run_dir: str) -> str:
    """[NONE-FIRST] the file with every <, >, <=, >= in Python 2's order, where None comes before all numbers (a series has no value yet)"""
    class Order(ast.NodeTransformer):
        def visit_Compare(self, n):
            self.generic_visit(n)
            if len(n.ops) == 1 and isinstance(n.ops[0], (ast.Lt, ast.Gt, ast.LtE, ast.GtE)):
                return ast.Call(ast.Name("_ql_order", ast.Load()), [n.left, n.comparators[0], ast.Constant(type(n.ops[0]).__name__)], [])
            return n
    with open(file, encoding="utf-8-sig", errors="replace") as f:
        text = ast.unparse(Order().visit(ast.parse(f.read())))
    path = os.path.join(run_dir, "none_first", os.path.basename(file))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


def ordered(a, b, op: str):
    if a is None or b is None:
        a, b = a is not None, b is not None
    return a < b if op == "Lt" else a > b if op == "Gt" else a <= b if op == "LtE" else a >= b


def leaves(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, names.BacktestingStrategy) and c is not names.BacktestingStrategy and c.__module__ == mod.__name__]
    return [c for c in own if not any(o is not c and issubclass(o, c) for o in own)] or own


def main():
    out = {"file": ARGS.file, "status": "error"}
    market, chart_tf = chart_of(ARGS.charts, ARGS.file)  # [OWN-CHART]
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
    symbols = symbols_for(text)
    main_symbol = market or symbols[0]
    bars = BarSource(Path(ARGS.bars), main_symbol)
    os.chdir(run_dir)
    import talib  # noqa: F401 - before the sandbox
    from quantrolean_shims import compat
    compat.install(text)
    sys.modules.update(names.modules())
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for repo in repo_sources(modules):
        preload(repo, OWN_PACKAGES)
    prices = Prices(bars, chart_tf or "1d", ARGS.max_bars, share_prices=True)
    sys.modules["yfinance"], sys.modules["ccxt"] = yfinance_module(prices), ccxt_module(prices)
    names.SOURCE[0], names.MAX_RUNS[0] = source(bars, chart_tf), ARGS.max_runs
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.install()
    oneprocess.fill_argparse(known_value(prices, main_symbol, "1d"), main_symbol, "1d")
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 1_000_000)
    sys.stdin = io.StringIO("")
    t0, begin = time.time(), spent()
    names.STOP_AT[0] = lambda: spent() - begin > ARGS.time_limit
    if ARGS.none_first:
        builtins._ql_order = ordered
        ARGS.file = none_first(ARGS.file, run_dir)
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):   # [RELATIVE-IMPORTS]
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv, sys.modules["__main__"] = [ARGS.file], mod
    seed_draws()    # [SEEDED-DRAWS]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            python2.execute(spec, mod, Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace"), "python2" in (steps or ()))      # [PAGE-PYTHON2]
            if not names.RUNS and callable(getattr(mod, "main", None)):
                mod.main()
        except BaseException as e:  # noqa: BLE001 - every failure is a result
            if isinstance(e, KeyboardInterrupt):
                raise
            out["main_error"] = describe_exc(e)
        classes = leaves(mod)
        results = [result(r, time.time() - t0, out.get("main_error") if r is names.RUNS[-1] and r._going and not getattr(r, "finished", False) else None) for r in names.RUNS]
        if not any(r["trades"] for r in results):
            for cls in classes[:ARGS.max_classes]:
                del names.RUNS[:]
                t1, run, filled = time.time(), None, {}
                try:
                    run, filled = build(cls, main_symbol)
                    run.run()
                    r = result(run, time.time() - t1)
                except BaseException as e:  # noqa: BLE001
                    if isinstance(e, KeyboardInterrupt):
                        raise
                    r = {"class": cls.__name__, "status": "error", "error": describe_exc(e), "seconds": round(time.time() - t1, 2)}
                    if run is not None and hasattr(run, "values"):
                        r = result(run, time.time() - t1, r["error"])
                if filled:
                    r["filled"] = filled
                results.append(r)
    sys.argv, sys.modules["__main__"] = argv, worker_main
    out["classes_found"], out["placeholder_modules"], out["quiet_modules"] = [c.__name__ for c in classes], finder.used, finder.quiet
    if results:
        out["results"] = results
        out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "error"
    elif "main_error" in out:
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    sandbox.suspend()
    flush_equity(run_dir, out.get("results"))
    text = json.dumps(out, default=str)
    if "not supported between instances of" in text and "NoneType" in text and not ARGS.none_first:
        subprocess.run([sys.executable, "-B", *argv, "--none-first"], stdin=subprocess.DEVNULL, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return
    if ARGS.none_first:
        text = text[:-1] + ', "none_first": true}'
    Path(run_dir, "result.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-bars", type=int, default=20000)
    ap.add_argument("--max-runs", type=int, default=4)
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--charts", default=None)
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--none-first", action="store_true")
    ARGS = ap.parse_args()
    main()
