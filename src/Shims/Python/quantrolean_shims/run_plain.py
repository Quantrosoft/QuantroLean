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
"""Worker: a Python program that tests its strategy by itself - prices in a table, signals and positions as columns, or a loop over the
rows with a list of trades - without any engine.

  python -I -B run_plain.py --file <script.py> --run-dir <empty folder>      (writes <run-dir>/result.json)
         [--bars <folder>] [--markets NAS100,XAUUSD] [--timeframes own,4h,1h] [--start 2018-02-01 --end 2024-12-01]
         [--trades] [--gaining] [--time-limit 300] [--modules <folder>] [--libs <folder>]

The program runs as __main__ in the sandbox; yfinance, ccxt, the price clients and price files are answered with corpus bars, its dates move
into the time these bars cover ([AUTHOR-DATES], dates.py). What it held is read off its tables and lists by plain_tables.py: those of the
module, those its functions had when they returned [ON-RETURN], and the attributes of its objects.

- [ONE-MARKET] The program runs once for each market and time frame: the ticker its position belongs to is that market (of several tickers the
  one whose closes stand in the table with the position), the others stay what they are. "own" is the time frame it asks for itself.
- [FUNCTIONS] A file of functions and classes that nobody calls is driven: driver.py calls those that reach the test, with bars for their
  arguments; the table one of them returns with more columns goes on to the next.
- [NEXT-OPEN] A position is filled at the open of the bar it is held from. An entry buys 10000 worth of the market, whatever was gained.
- [ENDLESS] time.sleep() returns at once; a program that goes on sleeping, or runs for longer than a quarter of --time-limit, is ended and what it
  has by then is read.
- [CUT-TEST] Of a result that gains, three of its changes are looked at again: the program runs on prices that are the same up to the open of
  that bar and others afterwards (BarSource.other_future). Where the change is another one, the program knew the bar it traded: the
  position is held one bar later ("late": 1) and tested again. Where an earlier part of the position differs, it read ahead: "refused".

result: class (function, column), how (checked, named, listed), symbol, timeframe, trades, orders, net, equity_dd, trade_list."""
from __future__ import annotations

import _thread
import argparse
import collections
import importlib.util
import io
import json
import os
import re
import sys
import threading
import time
import traceback
import types
import warnings
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ["TQDM_DISABLE"] = "1"

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--run-dir", required=True)
ap.add_argument("--bars", default=None)
ap.add_argument("--markets", default="NAS100,US500,GER40,US30,UK100,JPN225,XAUUSD,XAGUSD,EURUSD,GBPUSD,USDJPY,BTCUSD,ETHUSD")
ap.add_argument("--timeframes", default="own")
ap.add_argument("--start", default="2018-02-01")
ap.add_argument("--end", default="2024-12-01")
ap.add_argument("--max-bars", type=int, default=20000)
ap.add_argument("--time-limit", type=float, default=300.0)
ap.add_argument("--money", type=float, default=10000.0)
ap.add_argument("--trades", action="store_true")
ap.add_argument("--gaining", action="store_true")
ap.add_argument("--modules", default=None)
ap.add_argument("--libs", default=None)
ARGS = ap.parse_args()
RUN_DIR, ARGS.file = os.path.abspath(ARGS.run_dir), os.path.abspath(ARGS.file)
os.makedirs(RUN_DIR, exist_ok=True)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import clients, hidden_states, indicator_packages, oneprocess, plain_tables, sandbox, standins  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.dates import Mover  # noqa: E402
from quantrolean_shims.driver import _code_names, arguments, driven_functions, known_value  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, install_missing_finder,  # noqa: E402
                                             own_package, preload, relative_levels, repo_modules, repo_sources, seed_draws, source_spec, utf8_output)

OWN_PACKAGES = ("talib", "quantrolean_shims", "pandas_ta", "ta", "finta", "yfinance", "ccxt")
ENGINES = re.compile(r"(?m)^\s*(?:import|from)\s+(backtrader|backtesting|vectorbt|vectorbtpro|zipline|bt|freqtrade|jesse|AlgorithmImports|QuantConnect|pyalgotrade|lumibot|nautilus_trader|qstrader|pybroker|hummingbot|catalyst|"
                     r"quantiacsToolbox|jqdata|rqalpha|vnpy)\b")
TWO_LEVELS = re.compile(r"droplevel\(|\(\s*['\"](?:Adj )?Close['\"]\s*,\s*(?:\w+|['\"][\w.^=-]+['\"])\s*\)|level\s*=\s*['\"]Ticker['\"]")      # columns (field, ticker), as later versions of yfinance have them
SHORT = re.compile(r"(?i)(?:go|sell|open|enter|is|exit|close|cover)[ _]?short|short[ _]?(?:entry|entries|signal|position|trade|sell|side|exit)|shorting|['\"]short['\"]|\bshorts\b")


class Market(BarSource):
    """[ONE-MARKET] the ticker of the position is the market of this run, in its time frame"""
    market = span = main = None

    def begin(self, market=None, span=None):
        self.market, self.span, self.asked = market, span, []

    def frame(self, pair, tf):
        sym = self.symbol_of(pair)
        self.asked.append((sym, tf))
        return super().frame(self.market if self.market and sym == self.main else sym, self.span or tf)


class Enough(BaseException):
    """[ENDLESS] the program waits for the next bar of a live market, or takes too long"""


class Watch:
    """[ON-RETURN] what the program's own functions held when they returned: the last two of each"""
    TOOL = 3

    def __init__(self, roots):
        self.roots, self.kept, self.seen = [os.path.normcase(os.path.abspath(r)) for r in roots], {}, collections.Counter()
        self.m = sys.monitoring
        self.m.use_tool_id(self.TOOL, "plain")
        self.m.register_callback(self.TOOL, self.m.events.PY_RETURN, self.back)
        self.own = {}

    def on(self, yes):
        self.m.set_events(self.TOOL, self.m.events.PY_RETURN if yes else 0)

    def end(self):
        """[ENDLESS] every further line of the program raises: a bare except inside of its loop holds the first ones only"""
        self.m.register_callback(self.TOOL, self.m.events.LINE, self.line)
        self.m.set_events(self.TOOL, self.m.events.LINE)

    def line(self, code, _number):
        if os.path.normcase(os.path.abspath(code.co_filename)).startswith(tuple(self.roots)):
            raise Enough

    def back(self, code, _offset, value):
        own = self.own.get(code)
        if own is None:
            own = self.own[code] = os.path.normcase(os.path.abspath(code.co_filename)).startswith(tuple(self.roots)) and code.co_name != "<module>"
        if not own:
            return self.m.DISABLE
        self.seen[code] += 1
        if self.seen[code] > 400:
            return self.m.DISABLE
        names = dict(sys._getframe(1).f_locals)
        names["return"] = value
        found = [(code.co_qualname + "." + k, v) for k, v in [*spread(names), *(("loose", d) for d in plain_tables.loose(names))]]
        if found:
            self.kept.setdefault(code, collections.deque(maxlen=2)).append(found)
        return None


def spread(names: dict) -> list:
    """the tables and lists among these names, also those inside of objects, tuples and dicts"""
    out = []
    for k, v in names.items():
        if k.startswith("__"):
            continue
        if _worth(v):
            out.append((k, v))
        elif isinstance(v, (tuple, dict)) and 0 < len(v) <= 40:
            for i, x in (v.items() if isinstance(v, dict) else enumerate(v)):
                if _worth(x):
                    out.append((f"{k}[{i}]", x))
        elif hasattr(v, "__dict__") and not isinstance(v, type) and type(v).__module__ == "__main__":
            for i, x in list(vars(v).items()):
                if _worth(x):
                    out.append((f"{k}.{i}", x))
    return out


def _worth(v) -> bool:
    return isinstance(v, pd.DataFrame) and len(v) >= 8 or isinstance(v, list) and len(v) >= 8 or isinstance(v, pd.Series) and len(v) >= plain_tables.LEAST


def describe_exc(e: BaseException) -> dict:
    frames = traceback.extract_tb(e.__traceback__)
    own = [f for f in frames if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    d = {"type": type(e).__name__, "msg": str(e)[:400], "where": "missing-module" if isinstance(e, (MissingModuleError, ImportError)) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "strategy"}
    if own:
        d["strategy_line"] = f"{own[-1].lineno}: {(own[-1].line or '').strip()[:200]}"
    return d


class Program:
    def __init__(self, bars: Market, prices, files, watch, modules, text, out):
        self.bars, self.prices, self.files, self.watch, self.modules, self.text, self.out = bars, prices, files, watch, modules, text, out
        self.mover, self.short = None, bool(SHORT.search(text))
        self.error, self.limit = None, min(60.0, ARGS.time_limit / 4)
        time.sleep = self.nap

    def stop(self):
        if not self.over:
            self.watch.end()
            _thread.interrupt_main()

    def nap(self, seconds=0):
        """time.sleep(): nothing to wait for in a backtest; a program that sleeps on and on is live [ENDLESS]"""
        self.naps += 1
        if self.naps > 400:
            self.watch.end()
            raise Enough

    def run(self, market=None, span=None, cut=None) -> list:
        """[(where, table or list)] after one run of the program"""
        import matplotlib.pyplot as plt
        self.bars._cache.clear()
        self.bars.other_future = cut
        self.bars.begin(market, span)
        self.prices.used.clear()
        self.prices.handed.clear()
        self.files.answered.clear()
        self.files._by_name.clear()
        self.files._scale.clear()
        self.files._calendar.clear()
        self.watch.kept.clear()
        self.watch.seen.clear()
        seed_draws()
        spec = source_spec("__main__", ARGS.file, self.mover)
        mod = importlib.util.module_from_spec(spec)
        if relative_levels(self.text):
            mod.__package__ = own_package(self.modules, relative_levels(self.text))
        argv, main_module = sys.argv, sys.modules["__main__"]
        sys.argv, sys.modules["__main__"] = [ARGS.file], mod
        self.error, self.naps, self.over = None, 0, False
        clock = threading.Timer(self.limit, self.stop)
        clock.daemon = True
        clock.start()
        self.watch.on(True)
        sys.monitoring.restart_events()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                spec.loader.exec_module(mod)
                if not self.watch.kept and not any(isinstance(v, (pd.DataFrame, pd.Series)) for v in vars(mod).values()):
                    self.drive(mod, market, span)
        except (Enough, KeyboardInterrupt):
            self.error = {"type": "Endless", "msg": "stopped after its time, or waiting for the next bar", "where": "strategy"}
        except BaseException as e:  # noqa: BLE001 - it may stop after its backtest (a report it cannot send ...)
            if not isinstance(e, SystemExit):
                self.error = describe_exc(e)
        finally:
            self.over = True
            clock.cancel()
            self.watch.on(False)
            sys.argv, sys.modules["__main__"] = argv, main_module
            plt.close("all")
        found = [*spread(vars(mod)), *(("loose", d) for d in plain_tables.loose(vars(mod)))]
        for kept in list(self.watch.kept.values()):
            for names in kept:
                found += names
        return found

    def drive(self, mod, market, span):
        """[FUNCTIONS] calls what the file only defines"""
        symbol, tf = self.bars.main or "US500", span or self.prices.tf
        frame, did, words = self.prices.frame(symbol, span).tz_localize(None), self.out.setdefault("driven", {}), {"cumprod", "cumsum", "shift", "append", "rolling", "ewm", "diff", "pct_change"}
        calls = [(n, f) for n, f in driven_functions(mod, ARGS.file, words)]
        for name, cls in list(vars(mod).items()):
            if isinstance(cls, type) and cls.__module__ == "__main__" and not issubclass(cls, BaseException) and len(calls) < 60:
                try:
                    kwargs, missing = arguments(cls, frame, symbol, tf) if "__init__" in vars(cls) else ({}, [])
                    one = cls(**kwargs) if not missing else None
                except (Enough, KeyboardInterrupt):
                    raise
                except BaseException:  # noqa: BLE001 - it wants something else
                    continue
                if one is not None:
                    calls += [(f"{name}.{n}", getattr(one, n)) for n, f in vars(cls).items() if isinstance(f, types.FunctionType) and not n.startswith("__") and words & _code_names(f.__code__)]
        for name, fn in calls[:40]:
            try:
                kwargs, missing = arguments(fn, frame, symbol, tf)
                if missing:
                    continue
                got = fn(**kwargs)
                did[name] = "called"
                if isinstance(got, pd.DataFrame) and len(got) > len(frame) * 0.8 and {str(c).lower() for c in frame.columns} < {str(c).lower() for c in got.columns}:
                    frame = got
            except (Enough, KeyboardInterrupt):
                raise
            except BaseException as e:  # noqa: BLE001 - the next one may fit
                did[name] = f"{type(e).__name__}: {str(e)[:120]}"

    def market_bars(self, symbol=None) -> plain_tables.Bars | None:
        """the bars the ticker of the position got"""
        handed = [x for x in self.prices.handed if x["symbol"] == (symbol or self.bars.main)]
        if not handed:
            return None
        x = max(handed, key=lambda q: len(q["close"]))
        tf = self.bars.span or x["tf"]
        f = BarSource.frame(self.bars, self.bars.market or x["symbol"], tf).tail(len(x["close"]))
        t = pd.DatetimeIndex(f["date"]).tz_localize(None).as_unit("s").asi8
        return plain_tables.Bars(t, *(f[k].to_numpy(float) for k in ("open", "high", "low", "close")), scale=float(x.get("price_scale") or 1.0))

    def positions(self, found, b, sure=False) -> dict:
        """{where: Found} of all tables and lists; the same position counts once"""
        out, seen = {}, set()
        for where, v in found:
            try:
                f = plain_tables.held(v, b, self.short, sure) if isinstance(v, pd.DataFrame) and len(v) >= plain_tables.LEAST else None
                if f is None and (isinstance(v, list) or isinstance(v, pd.DataFrame)):
                    f = plain_tables.listed(v, b, sure)
            except Exception as e:  # noqa: BLE001 - a table of another kind
                self.out.setdefault("unread", {}).setdefault(f"{type(e).__name__}: {str(e)[:100]}", where)
                continue
            if f is None or not np.any(f.hold) and not f.fills:
                continue
            key = np.round(f.hold, 6).tobytes()
            if key not in seen:
                seen.add(key)
                out[f"{where}:{f.name}"] = f
        return out


def result(f, where, b, sym, tf) -> dict:
    orders = plain_tables.orders_of(f, b, ARGS.money)
    trades, left = round_trips(sym, orders)
    return {"class": where[-90:], "how": f.how, "status": "ok", "symbol": sym, "timeframe": tf, "trades": len(trades), "orders": len(orders), "net": round(sum(x[5] for x in trades), 4), "deposit": ARGS.money,
            "equity_dd": round(plain_tables.fall(orders, b), 4), "open_at_end": abs(left), **({"late": f.late} if getattr(f, "late", 0) else {}), "trade_list": trades}


def look_again(p: Program, where, f, b, market, span) -> str:
    """[CUT-TEST] "" , "late" (it knew the bar it traded) or "ahead" """
    h, late = f.hold, getattr(f, "late", 0)
    k = np.flatnonzero(np.diff(np.r_[0.0, h]))
    k = k[(k > len(h) * .35) & (k < len(h) - 2)]
    if not len(k):
        return ""
    said = ""
    for i in k[np.linspace(0, len(k) - 1, min(3, len(k))).astype(int)]:
        if time.time() > p.until:
            return said or "untested"
        found = p.run(market, span, cut=int(b.t[i]) + 1)
        c = p.market_bars()
        if c is None or len(c.t) != len(b.t):
            continue
        again = p.positions(found, c, p.sure)
        g = again.get(where) or next((x for w, x in again.items() if w.split(":")[0] == where.split(":")[0]), None)
        if g is None:
            continue
        s = np.r_[np.zeros(late), g.hold[:len(g.hold) - late]]
        if np.mean(np.abs(s[:i] - h[:i]) > 1e-9) > 0.002:
            return "ahead"
        if abs(s[i] - h[i]) > 1e-9:
            said = "late"
            p.out.setdefault("looked", []).append([where, g.name, str(pd.Timestamp(int(b.t[i]), unit="s")), g.lag, f.lag, h[i - 2:i + 2].tolist(), s[i - 2:i + 2].tolist()])
    return said


def later(f):
    """the same position, held one bar later"""
    g = plain_tables.Found(f.name, np.r_[0.0, f.hold[:-1]], f.how, f.lag + 1, f.first, f.last, [(k + 1, q, np.nan) for k, q, _ in f.fills if k + 1 < len(f.hold)])
    g.late = getattr(f, "late", 0) + 1
    return g


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "own"}
    ARGS.file, steps = use_readable(ARGS.file, RUN_DIR)
    if steps:
        out["source_steps"] = steps
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = RUN_DIR
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    engine = ENGINES.search(text)
    if engine:
        return finish(out | {"status": "refused", "error": {"type": "Engine", "msg": "runs on " + engine[1], "where": "strategy"}})
    second = lambda d: int(pd.Timestamp(d).timestamp())  # noqa: E731
    bars = Market(Path(ARGS.bars or default_folder()), "US500", second(ARGS.start), second(ARGS.end))
    bars.begin()
    prices = standins.Prices(bars, standins.timeframe_for(text), ARGS.max_bars)
    os.chdir(RUN_DIR)
    from quantrolean_shims import compat, lean
    lean.indicators()
    compat.install(text)
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    import scipy.optimize  # noqa: F401
    import scipy.stats  # noqa: F401
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
        compat.thread_counts(source)
    sys.modules["yfinance"] = standins.yfinance_module(prices, bool(TWO_LEVELS.search(text)) and "MultiIndex)" not in text)
    sys.modules["ccxt"] = standins.ccxt_module(prices)
    if any(w in s for s in [text, *repo_sources(modules)] for w in ("tulipy", "pyindicators", "stocktrends", "hmmlearn")):     # [LESSER-PACKAGES]
        indicator_packages.install()
        hidden_states.install()
    files = PriceFiles(prices, ["US500"], RUN_DIR, chr(10).join([text, *repo_sources(modules)]))
    files.install()
    import matplotlib.figure
    import matplotlib.pyplot as plt
    for name in ("show", "savefig", "tight_layout", "draw", "pause"):
        setattr(plt, name, lambda *a, **k: None)
    plt.style.use = lambda *a, **k: None
    matplotlib.figure.Figure.savefig = matplotlib.figure.Figure.tight_layout = lambda *a, **k: None
    watch = Watch([ARGS.file, *([modules] if modules else [])])
    oneprocess.install()
    sandbox.install(RUN_DIR)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.fill_argparse(known_value(prices, "SPY", prices.tf), "SPY", prices.tf)
    real_stdout, sys.stdin = sys.stdout, io.StringIO("")
    sys.stdout = Captured(Path(RUN_DIR) / "stdout.txt", 500_000)
    t0 = time.time()
    p = Program(bars, prices, files, watch, modules, text, out)
    p.mover = Mover(text, *prices.window("US500"))
    if p.mover.report:
        out["dates_moved"] = p.mover.report
    found = p.run()
    if p.error and p.error["type"] != "Endless" and "yfinance" in p.text:       # [TWO-LEVELS] the other kind of columns, where the text did not tell
        found = other_columns(p, found)
    spent = time.time() - t0
    if p.error:
        out["main_error"] = p.error
    asked = list(dict.fromkeys(s for s, _ in bars.asked))
    out["asked"] = [f"{s} {tf}" for s, tf in dict.fromkeys(bars.asked)][:20]
    out["symbols"] = {str(k): v for k, v in list(prices.used.items())[:20]}
    results, first = [], {}
    for symbol in asked[:12]:
        b = p.market_bars(symbol)
        got = p.positions(found, b, len(asked) > 1) if b is not None else {}
        if [sum(f.how != "named" for f in got.values()), len(got)] > [sum(f.how != "named" for f in first.values()), len(first)]:
            first, bars.main = got, symbol
    p.sure, p.until = len(asked) > 1, t0 + ARGS.time_limit
    own = next((tf for s, tf in bars.asked if s == bars.main), None)
    spans = dict.fromkeys(None if tf in ("own", own) else tf for tf in ARGS.timeframes.split(","))
    if len({tf for _, tf in bars.asked}) > 1:       # a program that looks at several time frames keeps them
        spans = {None: None}
    jobs = [(m, tf) for tf in spans for m in ARGS.markets.split(",") if m in bars.available] if first else []
    out["found"] = [f"{w} ({f.how})" for w, f in first.items()][:12]
    del found
    for market, span in jobs:
        if time.time() - t0 + spent > ARGS.time_limit:
            out["cut"] = True
            break
        t1 = time.time()
        got = p.run(market, span)
        b = p.market_bars()
        if b is None or len(b.t) < 200:
            continue
        sym, tf = market, span or own
        for where, f in list(p.positions(got, b, p.sure).items())[:6]:
            r = result(f, where, b, sym, tf)
            if r["net"] > 0 and r["trades"] >= 20:
                for _ in range(2):
                    said = look_again(p, where, f, b, market, span)
                    if said != "late":
                        break
                    f = later(f)
                    r = result(f, where, b, sym, tf)
                    if r["net"] <= 0:
                        break
                    if f.late > 1:
                        said = "ahead"
                if said == "untested":
                    r["untested"] = True
                if said == "ahead":
                    r |= {"status": "refused", "refused": "reads ahead"}
            if not ARGS.trades or ARGS.gaining and r["net"] <= 0 or r["status"] != "ok":
                r.pop("trade_list")
            results.append(r)
        spent = max(spent * .5, time.time() - t1)
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["results"] = results
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if results:
        out["status"] = "ok" if any(r["status"] == "ok" for r in results) else "refused"
    elif "main_error" in out:
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    out["seconds"] = round(time.time() - t0, 2)
    return finish(out)


def other_columns(p, found):
    """the program once more with the other columns of yfinance - one level or two, by its version; what it found first where it stops again (out of time is no stop)"""
    yf, error = sys.modules["yfinance"], p.error
    yf.two_levels = not yf.two_levels
    again = p.run()
    if p.error and p.error["type"] != "Endless":
        yf.two_levels, p.error = not yf.two_levels, error
        return found
    return again


def finish(out):
    Path(RUN_DIR, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
