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
"""Corpus worker for one file with algorithms of Catalyst (catalyst_names.py), in its own process.

  python -B run_catalyst.py --file <algorithm.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                            [--bars <folder>[,<folder>]] [--start 2025-01-01] [--end 2026-12-01] [--time-limit 300] [--max-runs 4]
                            [--trades] [--equity] [--modules <folder>] [--libs <folder>]

The file runs as __main__ under the sandbox. Every run_algorithm(...) and TradingAlgorithm(...).run(...) of it is run on the corpus instead of
the exchange and the days it names: in daily mode over all bars of the folders (several are put one behind the other), in minute mode, and
where it would trade live, from --start to --end. A file that runs none but has an initialize is run with its handle_data [OWN-RUN].
Its analyze is left out.

Result per run: trades (each sale closes the oldest purchase first), net and equity drawdown in the account's money at the daily closes.
--trades: [entry UTC, exit UTC, units, entry, exit, gross, market, side, 0.0, number]."""
from __future__ import annotations

import argparse
import calendar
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
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import catalyst_names as cn  # noqa: E402
from quantrolean_shims import oneprocess, python2, sandbox  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity,  # noqa: E402
                                             install_missing_finder, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, source_spec, utf8_output)

OWN_PACKAGES = ("catalyst", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta")
COINS = "BTC ETH LTC XRP BCH SOL DOGE AVAX DOT ADA BNB LINK XLM".split()
ALIAS = {"xbt": "BTC", "bcc": "BCH", "bchabc": "BCH", "xdg": "DOGE", "str": "XLM", "miota": "XRP"}
OLD_PAIR = re.compile(r"\b(?:usdt?|btc)_([a-z]{2,5})\b", re.I)
PAIR = re.compile(r"\b([a-z]{2,6})[_/](usdt?|usdc|busd|eur|btc|eth|xbt|bnb)\b", re.I)


def describe_exc(e: BaseException) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    mine = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "?" if inner is None else (
        "strategy" if inner.filename == ARGS.file else "shim" if os.path.abspath(inner.filename).startswith(str(SHIM_ROOT)) else "library")
    return {"type": type(e).__name__, "msg": str(e)[:500], "where": place, "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": f"{mine[-1].lineno}: {(mine[-1].line or '')[:160]}" if mine else ""}


class Market:
    """the one-minute bars of a coin out of all folders"""

    def __init__(self, folders: list, coin: str):
        self.name, parts, after = f"{coin}USD", [], -1
        for folder in folders:
            path = Path(folder) / f"{self.name}_1m.npz"
            if path.exists():
                with np.load(path) as z:
                    t = z["time"].astype(np.int64)
                    k = t > after
                    parts.append([t[k]] + [z[x][k].astype(float) for x in ("o", "h", "l", "c", "v")])
                after = max(after, int(t[-1]))
        self.t, self.o, self.h, self.l, self.c, self.v = (np.concatenate(x) for x in zip(*parts))


class World:
    """the markets of a file: those of the coins it names, loaded before the sandbox closes"""

    def __init__(self, folders: list, text: str):
        have = [c for c in COINS if any((Path(f) / f"{c}USD_1m.npz").exists() for f in folders)]
        named = [self.coin(m[1]) for m in PAIR.finditer(text)] + [self.coin(m[1]) for m in OLD_PAIR.finditer(text)]
        unknown = len({n for n in named if n not in have and n.lower() not in cn.DOLLARS})
        first = list(dict.fromkeys(n for n in named if n in have)) or ["BTC"]
        self.markets = {c: Market(folders, c) for c in first + [c for c in have if c not in first][:min(unknown, 4)]}
        self.pairs, self.substituted = {}, {}
        self.start, self.end = (calendar.timegm(time.strptime(day, "%Y-%m-%d")) for day in (ARGS.start, ARGS.end))

    @staticmethod
    def coin(name: str) -> str:
        return ALIAS.get(name.lower(), name.upper())

    def market(self, pair: str) -> Market:
        """[DOLLAR-PAIR]"""
        if pair not in self.pairs:
            first, _, second = pair.partition("_")
            coin = self.coin(first)
            if coin not in self.markets:
                taken = {m.name[:-3] for m in self.pairs.values()}
                coin = next((c for c in self.markets if c not in taken), next(iter(self.markets)))
            self.pairs[pair] = self.markets[coin]
            if coin != self.coin(first) or second not in cn.DOLLARS and second:
                self.substituted[pair] = f"{coin}USD"
        return self.pairs[pair]

    def first(self, daily: bool) -> int:
        return int(self.steps(next(iter(self.markets.values())), daily)[0]) if daily else self.start

    def steps(self, m: Market, daily: bool) -> np.ndarray:
        if daily:
            days = m.t // cn.DAY
            t = m.t[np.r_[days[1:] != days[:-1], True]]
            return t[min(200, len(t) // 4):]                  # [DAYS-BEFORE]
        return m.t[np.searchsorted(m.t, self.start):np.searchsorted(m.t, self.end)]


class Runs:
    """what the file runs"""

    def __init__(self, world: World):
        self.world, self.results, self.left, self.names = world, [], 0, {}

    def run_algorithm(self, capital_base=None, initialize=None, handle_data=None, before_trading_start=None, analyze=None, data_frequency="minute", exchange_name=None,
                      quote_currency=None, base_currency=None, live=False, **_):
        return self.go(initialize, handle_data, before_trading_start, capital_base, str(data_frequency) == "daily" and not live, exchange_name, quote_currency or base_currency)

    def algorithm(self):
        runs = self

        class TradingAlgorithm:
            def __init__(self, *args, initialize=None, handle_data=None, before_trading_start=None, analyze=None, capital_base=None, data_frequency="daily", **kwargs):
                own = type(self)
                self._parts = (initialize or getattr(self, "initialize", None), handle_data or getattr(own, "handle_data", None) and self.handle_data, before_trading_start, capital_base,
                               data_frequency == "daily")

            def run(self, data=None, *args, **kwargs):
                return runs.go(*self._parts, None, None)
        return TradingAlgorithm

    def go(self, initialize, handle_data, before, capital, daily, exchange, quote):
        if len(self.results) >= ARGS.max_runs:
            self.left += 1
            return cn.Engine(self.world, None).table()
        t0, begin = time.time(), spent()
        out = {"class": getattr(handle_data or initialize, "__name__", "run") if handle_data or initialize else "run", "status": "error", "period": "1d" if daily else "1m"}
        out["class"] = f"{Path(ARGS.file).stem[:12]}_{len(self.results) + 1}" if out["class"] in ("handle_data", "initialize") else out["class"]
        self.results.append(out)
        engine, failed = cn.Engine(self.world, initialize or (lambda context: None), handle_data, before, capital, daily, exchange, quote), None
        try:
            seed_draws()    # [SEEDED-DRAWS]
            perf = engine.run(lambda: spent() - begin > ARGS.time_limit)
            out["status"] = "ok"
        except Exception as e:  # noqa: BLE001 - its trades up to there are no result
            failed, perf = e, None
            out["error"] = describe_exc(e)
        out["seconds"] = round(time.time() - t0, 2)
        if failed is not None:
            out["fills"] = len(engine.fills)
            raise failed
        trades, held = [], 0
        for a in engine.assets.values():
            done, rest = round_trips(a._m.name, [(t, q, px) for t, b, q, px in engine.fills if b == a])
            trades += done
            held += abs(rest) > 1e-9
        trades.sort(key=lambda x: (x[1], x[0]))
        for i, x in enumerate(trades):
            x[9] = i + 1
        v = perf["portfolio_value"].to_numpy()
        out.update(symbol=next(iter(engine.assets.values()))._m.name, markets=sorted({a._m.name for a in engine.assets.values()}), pairs=list(engine.assets), trades=len(trades), orders=len(engine.orders),
                   net=round(float(v[-1]) - engine.capital, 4), deposit=engine.capital, equity_dd=round(float((np.maximum.accumulate(np.r_[engine.capital, v]) - np.r_[engine.capital, v]).max()), 4),
                   open_at_end=int(held), first=str(perf.index[0])[:10], last=str(perf.index[-1])[:10])
        if engine.stopped:
            out["time_limit"] = True
        if ARGS.trades:
            out["trade_list"] = trades
        if ARGS.equity:
            out["_equity"] = (perf.index.tz_localize(None), v)
        return perf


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
    os.chdir(run_dir)
    import talib  # noqa: F401 - before the sandbox
    from quantrolean_shims import compat
    compat.install(text)
    modules = repo_modules(ARGS.modules, ARGS.file)
    package = own_package(modules, relative_levels(text)) if relative_levels(text) else ""      # [RELATIVE-IMPORTS]
    sources = repo_sources(modules)
    world = World(ARGS.bars.split(","), "\n".join([text, *sources]))
    runs = Runs(world)
    cn.install(runs.run_algorithm, runs.algorithm())
    add_libs(ARGS.libs)
    for source in [text] + sources:
        preload(source, OWN_PACKAGES)
    oneprocess.install()
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 1_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    if package:
        mod.__package__ = package
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv, sys.modules["__main__"] = [ARGS.file], mod
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            python2.execute(spec, mod, text, "python2" in (steps or ()))      # [PAGE-PYTHON2]
        except (Exception, SystemExit) as e:  # noqa: BLE001 - what follows the runs may fail
            out["main_error"] = describe_exc(e)
        if not runs.results and callable(getattr(mod, "initialize", None)):      # [OWN-RUN]
            out["mode"] = "own"
            try:
                runs.go(mod.initialize, getattr(mod, "handle_data", None), getattr(mod, "before_trading_start", None), None, bool(re.search(r"data_frequency\s*=\s*.daily", text)), None, None)
            except Exception as e:  # noqa: BLE001
                out["own_error"] = describe_exc(e)
    sys.argv, sys.modules["__main__"] = argv, worker_main
    out["results"], out["placeholder_modules"], out["quiet_modules"] = runs.results, finder.used, finder.quiet
    if runs.left:
        out["runs_left_out"] = runs.left
    if world.substituted:
        out["substituted"] = world.substituted
    if any(r["status"] == "ok" for r in runs.results):
        out["status"] = "ok"
    elif runs.results:
        out["error"] = runs.results[0]["error"]
    elif "main_error" in out:
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    out["sandbox"] = sandbox.events()
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    sandbox.suspend()
    flush_equity(run_dir, out["results"])
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--max-runs", type=int, default=4)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ARGS = ap.parse_args()
    main()
