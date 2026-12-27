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
"""Corpus worker for one file with Lumibot strategies (lumibot_names.py), in its own process.

  python -B run_lumibot.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                           [--bars <folder>] [--start 2025-02-01] [--end 2026-12-01] [--trades] [--equity] [--charts <csv>]
                           [--time-limit 300] [--modules <folder>] [--libs <folder>]

The file runs as __main__ under the sandbox: a backtest or a trader's run_all it starts, for whatever broker or data source,
runs its strategy on the bars of the folder ([AT-THE-OPEN] in lumibot_names.py), at most --max-runs. A file that starts none
gets each of its strategy classes run here with its own parameters."""
from __future__ import annotations

import argparse
import ast
import builtins
import calendar
import importlib.util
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

from quantrolean_shims import clients, oneprocess, sandbox  # noqa: E402
from quantrolean_shims import lumibot_names as names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.driver import known_value  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.readable import SETTINGS, use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, chart_of, flush_equity,  # noqa: E402
                                             install_missing_finder, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, yfinance_module  # noqa: E402

OWN_PACKAGES = ("lumibot", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
TF = {60: "1m", 300: "5m", 900: "15m", 1800: "30m", 3600: "1h", 14400: "4h", 86400: "1d", 604800: "1w"}


ENV = re.compile(r"""(?:getenv|environ~.get)~(~s*["'](~w+)["']~s*~)|environ~[["'](~w+)["']~](?!~s*=[^=])""".replace("~", chr(92)))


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
    """name, seconds -> times, o, h, l, c, v, 1.0"""
    kept = {}

    def rows(name, seconds):
        key = name, seconds
        if key not in kept:
            f = bars.frame(name, TF.get(seconds) or (f"{seconds // 86400}d" if seconds % 86400 == 0 else f"{max(seconds // 60, 1)}m"))
            t = f["date"].dt.tz_localize(None).dt.as_unit("s").astype("int64").to_numpy()
            kept[key] = (t, *(f[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume")), 1.0)
        return kept[key]
    return rows


def result(run, seconds: float, error=None) -> dict:
    out = {"class": type(run).__name__, "status": "ok", "deposit": round(run.budget, 2), "every": str(run.sleeptime)}
    trades, left = [], {}
    for name in dict.fromkeys(f[0] for f in run._fills):
        rows, rest = round_trips(name, [(e, q, px, fee) for i, e, q, px, fee in run._fills if i == name])
        trades += rows
        if abs(rest) > 1e-9:
            left[name] = round(rest, 8)
    trades.sort(key=lambda r: r[1])
    values = np.asarray(run.values, float)
    out.update(trades=len(trades), orders=len(run._fills), net=round(sum(r[5] - r[8] for r in trades), 6), open_at_end=left, markets={m: m for m in dict.fromkeys(k[0] for k in run._series)},
               steps=len(values), seconds=round(seconds, 2))
    if len(values):
        high = np.maximum.accumulate(np.maximum(values, run.budget))
        out["equity_dd"] = round(float(np.max(high - np.minimum(values, np.asarray(run.worst, float)))), 6)
    if getattr(run, "limited", False):
        out["time_limit"] = True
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
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, names.Strategy) and c is not names.Strategy and c.__module__ == mod.__name__]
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
    if ".ta." in text:      # Lumibot brings the accessor along
        import pandas_ta  # noqa: F401
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for repo in repo_sources(modules):
        preload(repo, OWN_PACKAGES)
    for name in filter(None, (n for pair in ENV.findall(text) for n in pair)):      # [ASKED-ENV] a key the author keeps outside of the file
        os.environ.setdefault(name, "True" if any(w in name.upper() for w in ("PAPER", "BACKTEST")) else "demo")
    prices = Prices(bars, chart_tf or "1d", ARGS.max_bars)
    sys.modules["yfinance"], sys.modules["ccxt"] = yfinance_module(prices), ccxt_module(prices)
    first, last = (calendar.timegm(time.strptime(day, "%Y-%m-%d")) for day in (ARGS.start, ARGS.end))
    vars(names.MARKET).update(main=main_symbol, start=first, end=last, market_of=bars.symbol_of, bars=source(bars),
                              is_share=not (main_symbol[-3:] in ("USD", "JPY", "GBP", "EUR", "CHF", "CAD") or any(c.isdigit() for c in main_symbol)))
    names.MAX_RUNS[0] = ARGS.max_runs
    import webbrowser  # noqa: F401
    SETTINGS.update(("credentials", "creds", "secrets", "keys"))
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
    names.MARKET.stop = lambda: spent() - begin > ARGS.time_limit * max(len(names.RUNS), 1)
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
            spec.loader.exec_module(mod)
            if not names.RUNS and callable(getattr(mod, "main", None)):
                mod.main()
        except BaseException as e:  # noqa: BLE001 - every failure is a result
            if isinstance(e, KeyboardInterrupt):
                raise
            out["main_error"] = describe_exc(e)
        classes = leaves(mod)
        results = [result(r, time.time() - t0, out.get("main_error") if not r.finished else None) for r in names.RUNS]
        if not any(r["trades"] for r in results):
            for cls in classes[:ARGS.max_classes]:
                del names.RUNS[:]
                t1, run = time.time(), None
                names.MARKET.stop = lambda begin=spent(): spent() - begin > ARGS.time_limit
                try:
                    run = cls()
                    run._start()
                    r = result(run, time.time() - t1)
                except BaseException as e:  # noqa: BLE001
                    if isinstance(e, KeyboardInterrupt):
                        raise
                    r = {"class": cls.__name__, "status": "error", "error": describe_exc(e), "seconds": round(time.time() - t1, 2)}
                    if run is not None:
                        r = result(run, time.time() - t1, r["error"])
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
    ap.add_argument("--start", default="2025-02-01")
    ap.add_argument("--end", default="2026-12-01")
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
