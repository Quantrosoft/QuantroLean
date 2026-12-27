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
"""Corpus worker for one file with vn.py CTA strategies (vnpy_names.py), in its own process.

  python -B run_vnpy.py --file <strategy.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                        [--bars <folder>] [--markets XAUUSD,NAS100] [--max-classes 4] [--trades] [--equity]
                        [--start 2025-01-01] [--end 2026-11-30] [--time-limit 300] [--modules <folder>] [--libs <folder>]

Each leaf subclass of CtaTemplate the file defines runs on the one-minute bars of each market, as vn.py's own backtest on bars
does ([VNPY-FILLS] in vnpy_names.py), with the settings of its class or, when the file's own backtest names some, with
those [OWN-SETTINGS]. The file runs once as __main__ under the sandbox so that its classes get defined.

[SESSION-TIME] The strategies were written for exchanges with a clock of their own: bar.datetime is the local time of the market
without a zone - New York for American indices, metals, oil and currencies, Berlin, London and Tokyo for theirs, UTC for coins.

[TICKS-OF-BARS] A class that sends no order from its bars runs once more as vn.py's backtest on ticks would, with four ticks a
minute (open, low and high, close) made from the bars, bid and ask at the last price; its result says so in "mode".

Result per class and market: trades (each sale closes the oldest purchase first), net in points of the market, the equity
drawdown at the worst price of each minute. --trades: [entry UTC, exit UTC, units, entry, exit, gross, market, side, 0.0, orders]."""
from __future__ import annotations

import argparse
import builtins
import calendar
import datetime as dt
import importlib.util
import io
import json
import os
import re
import sys
import time
import warnings
import zoneinfo
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import python2, sandbox, vnpy_names  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.cputime import spent  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity,  # noqa: E402
                                             install_missing_finder, own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, source_spec, utf8_output)

OWN_PACKAGES = ("vnpy", "vnpy_ctastrategy", "talib", "quantrolean_shims", "pandas_ta", "ta", "finta")
MARKETS = "XAUUSD,NAS100,GER40,EURUSD,USDJPY,BTCUSD,SPOTCRUDE"
ZONES = {"GER40": "Europe/Berlin", "FRA40": "Europe/Berlin", "EUSTX50": "Europe/Berlin", "UK100": "Europe/London", "JPN225": "Asia/Tokyo", "AUS200": "Australia/Sydney"}
COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "LTCUSD", "BCHUSD", "DOGEUSD", "AVAXUSD", "DOTUSD")


def describe_exc(e: BaseException) -> dict:
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    mine = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "?" if inner is None else (
        "strategy" if inner.filename == ARGS.file else "shim" if os.path.abspath(inner.filename).startswith(str(SHIM_ROOT)) else "library")
    return {"type": type(e).__name__, "msg": str(e)[:500], "where": place, "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": f"{mine[-1].lineno}: {(mine[-1].line or '')[:160]}" if mine else ""}


class Market:
    def __init__(self, folder: Path, name: str):
        with np.load(folder / f"{name}_1m.npz") as z:
            t = z["time"].astype(np.int64)
            begin, end = (calendar.timegm(time.strptime(day, "%Y-%m-%d")) for day in (ARGS.start, ARGS.end))
            a, b = np.searchsorted(t, begin - 90 * 86400), np.searchsorted(t, end)
            self.name, self.t = name, t[a:b]
            self.o, self.h, self.l, self.c, self.v = (z[k][a:b].astype(float) for k in ("o", "h", "l", "c", "v"))
        zone = "UTC" if name in COINS else ZONES.get(name, "America/New_York")
        local = pd.to_datetime(self.t, unit="s", utc=True).tz_convert(zoneinfo.ZoneInfo(zone)).tz_localize(None)
        self.local = local.to_pydatetime()
        c = self.c[:2000]
        self.tick = next(s for s in (1.0, 0.1, 0.01, 0.001, 0.0001, 0.00001, 0.000001) if np.all(np.abs(c / s - np.round(c / s)) < 1e-4) or s == 0.000001)

        self.begin = int(np.searchsorted(self.t, begin))
        self.lists = [self.local.tolist()] + [x.tolist() for x in (self.o, self.h, self.l, self.c, self.v)]


def equity(market: Market, first: int, last: int, fills: list) -> tuple:
    """(minutes, equity at each close, worst drawdown at the minutes' worst prices), in points times units"""
    n = last - first
    pos, cash = np.zeros(n), np.zeros(n)
    for i, q, px in fills:
        pos[i - first] += q
        cash[i - first] -= q * px
    pos, cash = np.cumsum(pos), np.cumsum(cash)
    o, h, l, c = (x[first:last] for x in (market.o, market.h, market.l, market.c))
    close, worst = cash + pos * c, cash + np.where(pos > 0, pos * l, pos * h)
    high = np.maximum.accumulate(np.maximum(np.maximum(close, cash + np.where(pos > 0, pos * h, pos * l)), 0.0))
    return pd.to_datetime(market.t[first:last], unit="s"), close, float(np.max(np.r_[0.0, high - np.minimum(worst, close)]))


OWN_POS, TEXT = re.compile(r"self~.pos~s*[+-]=".replace("~", chr(92))), [""]


def leaves(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, vnpy_names.CtaTemplate) and c not in vnpy_names.OWN and c.__module__ == mod.__name__]
    return [c for c in own if not any(o is not c and issubclass(o, c) for o in own)] or own


def on_ticks(cls) -> bool:
    """the class has a tick handler of its own"""
    return any(n in vars(k) for k in cls.__mro__ if k not in vnpy_names.OWN and k is not object for n in ("on_tick", "onTick"))


def run_both(cls, market: Market) -> dict:
    """[TICKS-OF-BARS] a class that sends no order from its bars gets its ticks"""
    out = run_class(cls, market)
    if out["status"] == "ok" and not out["orders"] and on_ticks(cls):
        again = run_class(cls, market, ticks=True)
        if again["status"] == "ok" and again["orders"]:
            return dict(again, mode="four ticks a minute")
        out["on_ticks"] = again.get("error") or "no order"
    return out


def run_class(cls, market: Market, ticks=False) -> dict:
    t0, begin = time.time(), spent()
    setting = vnpy_names.ASKED.get(cls.__name__, {})
    out = {"class": cls.__name__, "symbol": market.name, "period": "1m", "setting": setting}
    engine = vnpy_names.Engine(f"{market.name}.LOCAL", market.tick, *market.lists, market.begin)
    engine.keeps_pos, engine.ticks = not OWN_POS.search(TEXT[0]), ticks
    try:
        seed_draws()    # [SEEDED-DRAWS]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            engine.run(cls, setting, lambda: spent() - begin > ARGS.time_limit)
        trades, left = round_trips(market.name, [(int(market.t[i]), q, px) for i, q, px in engine.fills])
        stamps, close, dd = equity(market, engine.begin, engine.seen, engine.fills)
        out.update(status="ok", trades=len(trades), orders=len(engine.fills), net=round(sum(t[5] for t in trades), 6), equity_dd=round(dd, 6), open_at_end=round(left, 8),
                   first=str(engine.t[engine.begin]) if engine.begin < len(engine.t) else None, last=str(engine.t[engine.seen - 1]))
        if engine.seen < len(engine.t):
            out["time_limit"] = True
        if ARGS.equity:
            out["_equity"] = (stamps, close)
        if ARGS.trades:
            out["trade_list"] = trades
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        out.update(status="error", error=describe_exc(e), fills=len(engine.fills))
    out["seconds"] = round(time.time() - t0, 2)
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
    builtins.reload = lambda module: module      # Python 2: reload(sys); sys.setdefaultencoding("utf-8")
    sys.setdefaultencoding = lambda name: None
    TEXT[0] = text
    os.chdir(run_dir)
    import talib  # noqa: F401 - before the sandbox
    from quantrolean_shims import compat, oneprocess
    compat.install(text)
    oneprocess.plain_values()       # a repository's own locks; its processes are its live programs and stay refused
    modules = repo_modules(ARGS.modules, ARGS.file)
    package = own_package(modules, relative_levels(text)) if relative_levels(text) else ""      # [RELATIVE-IMPORTS]
    sources = repo_sources(modules)
    more = vnpy_names.forks([text], modules, package) + vnpy_names.forks(sources, modules)      # [FORKS]
    sys.modules.update(vnpy_names.modules(more, modules))
    add_libs(ARGS.libs)
    own = OWN_PACKAGES + tuple({m.split(".")[0] for m in more})
    for source in [text] + sources:
        preload(source, own)
    markets = [Market(Path(ARGS.bars), m) for m in ARGS.markets.split(",") if os.path.exists(Path(ARGS.bars) / f"{m}_1m.npz")]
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
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            python2.execute(spec, mod, Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace"), "python2" in (steps or ()))      # [PAGE-PYTHON2]
    except BaseException as e:  # noqa: BLE001 - what follows the classes may fail
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        sys.argv, sys.modules["__main__"] = argv, worker_main
    classes = leaves(mod)
    lent = vnpy_names.lend_methods(classes)     # [KEPT-NAMES]
    if lent:
        out["lent_methods"] = lent
    words = vnpy_names.one_vocabulary(modules, mod)     # [OWN-WORDS]
    if words:
        out["own_words"] = sorted(set(words))[:20]
    if vnpy_names.KEPT_ERRORS:
        out["copies_that_fail"] = vnpy_names.KEPT_ERRORS
    if vnpy_names.KEPT_WITHOUT:
        out["copies_without"] = vnpy_names.KEPT_WITHOUT
    out["classes_found"], out["placeholder_modules"] = [c.__name__ for c in classes], finder.used
    if classes:
        out["results"] = [run_both(c, m) for c in classes[:ARGS.max_classes] for m in markets]
        out["status"] = "ok" if any(r["status"] == "ok" for r in out["results"]) else "error"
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
    ap.add_argument("--markets", default=MARKETS)
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--max-classes", type=int, default=4)
    ap.add_argument("--time-limit", type=float, default=300.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ARGS = ap.parse_args()
    main()
