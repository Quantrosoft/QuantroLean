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
"""Corpus worker: one bot of Trality, a program on blankly or a strategy for QuantDinger, whose functions are called at the close of every candle.

    python run_handlers.py --file <bot.py> --run-dir <folder> [--bars <folder>] [--markets BTCUSD,ETHUSD,...] [--start 2018-02-01] [--end 2024-12-01]
                           [--time-limit 300] [--money 10000] [--trades [--gaining]] [--equity] [--modules <folder>] [--libs <folder>]

minutebook.py fills the orders, trality_names.py, blankly_names.py and quantdinger_names.py hold the words; which of them a file needs is read off its text.
- [OWN-THEN-ALONE] The first run gives the bot its own symbols as far as there are bars of them ("mode": "own"; names without bars are left out
  of a list, or stand for the markets of --markets in their order where none has any). A bot that treats every symbol by itself then runs
  on each market of --markets alone ("alone").
- [NOBODY-CALLS] A file that only defines init() and price_event() for another one, or ends before it hands them over, is run with them on one
  market at a time, every hour.
- [IN-ITS-ORDER] QuantDinger: at the close of a candle handle_data, then after_trading_end, before_trading_start and the planned functions of the next
  one, or on_rebalance where nothing else is there; every order is filled at the open that follows, and its account may be short.
- [STUMBLES] An error in a handler ends that call, not the bot, as on the platforms; after 200 in a row, or when none went well, it is over.

result.json: status ok | error | no_strategy; results: one entry per run: trades, orders, net and equity_dd for units of the size the bot
gives an account of --money; trade_list as in fills.py. "until" where --time-limit ended a run. Costs are not part of the result."""
from __future__ import annotations

import argparse
import builtins
import importlib.util
import inspect
import io
import json
import os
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

ap = argparse.ArgumentParser()
ap.add_argument("--file", required=True)
ap.add_argument("--run-dir", required=True)
ap.add_argument("--bars", default=None)
ap.add_argument("--markets", default="BTCUSD,ETHUSD,SOLUSD,XRPUSD,LTCUSD,XAUUSD,NAS100,US500,GER40,EURUSD,GBPUSD,USDJPY")
ap.add_argument("--start", default="2018-02-01")
ap.add_argument("--end", default="2024-12-01")
ap.add_argument("--time-limit", type=float, default=300.0)
ap.add_argument("--money", type=float, default=10000.0)
ap.add_argument("--trades", action="store_true")
ap.add_argument("--gaining", action="store_true", help="the trades only of runs that gain")
ap.add_argument("--equity", action="store_true")
ap.add_argument("--modules", default=None, help="folder with <sha256 of the file>/ = the modules of its repository")
ap.add_argument("--libs", default=None)
ARGS = ap.parse_args()
ARGS.file = str(Path(ARGS.file).resolve())
RUN_DIR = str(Path(ARGS.run_dir).resolve())
os.makedirs(RUN_DIR, exist_ok=True)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import blankly_names, lean, minutebook, oneprocess, quantdinger_names, run_fmz, sandbox, simclock, trality_names  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder, market_name  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (add_libs, add_repo_modules, flush_equity, install_missing_finder, preload, repo_modules, repo_sources, seed_draws, source_spec,  # noqa: E402
                                             utf8_output)

TRALITY = re.compile(r"^\s*@schedule\s*\(", re.M)
BLANKLY = re.compile(r"^\s*(?:import|from)\s+blankly\b", re.M)
QUANTDINGER = re.compile(r"^\s+context\.set_universe\s*\(", re.M)
LEAD = 250          # candles before the first call
WALL = time.time


class Over(Exception):
    """the time is up"""


class Names:
    """which market a name of the bot stands for"""
    def __init__(self, source: BarSource, markets: list, alone=None):
        self.source, self.markets, self.alone, self.to = source, markets, alone, {}

    def known(self, name):
        up = str(name).upper()
        if self.alone:
            return None
        if up in self.source.available:
            return up
        found = market_name(up, self.source.available)
        base = blankly_names.halves(up)[0]
        return found or (base + "USD" if base + "USD" in self.source.available else base if base in self.source.available and "-" in up else None)

    def give(self, names: list) -> list:
        """those of a list that get a market"""
        if self.alone:
            if not self.to:
                self.to[names[0]] = self.alone
            return [n for n in names if n in self.to]
        for n in names:
            if self.known(n):
                self.to[n] = self.known(n)
        if not any(n in self.to for n in names):
            free = [m for m in self.markets if m not in self.to.values()] or self.markets
            self.to |= dict(zip(names, free[:3]))
        return [n for n in names if n in self.to]

    def of(self, name):
        if name in self.to:
            return self.to[name]
        base = blankly_names.halves(str(name))[0]
        return next((m for n, m in self.to.items() if blankly_names.halves(n)[0] == base), None) or self.known(name)


def describe(e: BaseException) -> dict:
    frames, tb = [], e.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == ARGS.file:
            frames.append(tb.tb_lineno)
        tb = tb.tb_next
    line = ""
    if frames:
        lines = Path(ARGS.file).read_text(encoding="utf-8", errors="replace").splitlines()
        line = f"{frames[-1]}: {lines[frames[-1] - 1].strip()[:160]}" if frames[-1] <= len(lines) else str(frames[-1])
    return {"type": type(e).__name__, "msg": str(e)[:300], "where": "strategy" if frames else "worker", "strategy_line": line}


class Run:
    def __init__(self, text, clock, source, names, until):
        self.text, self.clock, self.names, self.until, self.kept = text, clock, names, until, {}
        self.source, self.stumbles, self.calls, self.first_error = source, 0, 0, None
        self.trality = bool(TRALITY.search(text))
        self.dinger = not self.trality and not BLANKLY.search(text)
        self.book = minutebook.Book(self.feed, ARGS.money, short=self.dinger, credit=self.dinger)
        self.platform = (trality_names.Platform(self.book, names.of) if self.trality
                         else quantdinger_names.Platform(self.book, self.feed, lambda s: names.of(quantdinger_names.market_words(s)), text) if self.dinger
                         else blankly_names.Platform(self.book, self.feed, names.of))
        self.asks_alone = self.together = False

    def feed(self, market) -> minutebook.Feed:
        if market not in FEEDS:
            FEEDS[market] = minutebook.Feed(self.source, market)
        return FEEDS[market]

    ended = None                # what ended the file itself

    def load(self):
        seed_draws()
        if self.trality or self.dinger:
            for k, v in self.platform.names().items():
                setattr(builtins, k, v)
        else:
            sys.modules.update(self.platform.modules())
        spec = source_spec("__main__", ARGS.file)
        mod = importlib.util.module_from_spec(spec)
        argv, main_module = sys.argv, sys.modules["__main__"]
        sys.argv, sys.modules["__main__"] = [ARGS.file], mod
        try:
            spec.loader.exec_module(mod)
        except (Exception, SystemExit) as e:  # noqa: BLE001 - what it has handed over by then counts
            if self.dinger or self.trality and not self.platform.plans:
                raise
            self.first_error, self.ended = describe(e), e
        finally:
            sys.argv, sys.modules["__main__"] = argv, main_module
        return mod

    def steps(self, mod) -> list:
        """[(seconds, markets, what to call with the moment)]"""
        out = []
        if self.dinger:
            return self.candle_by_candle(mod)
        if self.trality:
            state = trality_names.State()
            if callable(getattr(mod, "initialize", None)):
                mod.initialize(state)
            plans = [p for p in self.platform.plans if not isinstance(p[2], str) or p[2] != "BNBUSDT"] or self.platform.plans       # its small stock for the fees
            for fn, s, symbol, window in plans:
                several = not isinstance(symbol, str)
                given = self.names.give(list(symbol) if several else [symbol])
                self.asks_alone = True
                if given:
                    out.append((s, [self.names.to[n] for n in given], self.handler(fn, state, given, several, s, window)))
            return out
        plans = self.platform.plans or self.alone_in_file(mod)
        for kind, fn, symbol, s, init, state in plans:
            given = self.names.give(symbol if kind == "arbitrage" else [symbol])
            if kind == "arbitrage" and len(given) < len(symbol):
                for n, m in zip([n for n in symbol if n not in given], [m for m in self.names.markets if m not in self.names.to.values()]):
                    self.names.to[n] = m
                given = [n for n in symbol if n in self.names.to]
            self.asks_alone |= kind != "arbitrage"
            self.together |= kind == "arbitrage"
            if given:
                out.append((s, [self.names.to[n] for n in given], self.event(kind, fn, given if kind == "arbitrage" else given[0], s, init, state)))
        return out

    def candle_by_candle(self, mod) -> list:
        """[IN-ITS-ORDER]"""
        p, words = self.platform, {}
        for name in ("initialize", "handle_data", "after_trading_end", "before_trading_start", "on_rebalance"):
            fn = getattr(mod, name, None)
            if callable(fn):
                words[name] = fn
        if "initialize" not in words:
            return []
        words["initialize"](p.context)
        if p.schedule or "handle_data" in words:
            words.pop("on_rebalance", None)
        if not p.schedule and not words.keys() - {"initialize"}:
            return []
        p.universe = p.universe or ["BTC/USDT"]
        p.driving = min(p.frequencies or [86400])
        given = self.names.give([quantdinger_names.market_words(s) for s in p.universe])
        p.universe = [s for s in p.universe if quantdinger_names.market_words(s) in given]
        self.asks_alone = len(p.universe) == 1
        several = {fn: len(inspect.signature(fn).parameters) > 1 for fn in [*words.values(), *(x[3] for x in p.schedule)]}

        def call(moment):
            p.over_time()
            for fn in [*(words[n] for n in words if n != "initialize"), *p.due()]:
                fn(p.context, p.context.data) if several[fn] else fn(p.context)
        return [(p.driving, [self.names.to[n] for n in given], call)] if given else []

    def alone_in_file(self, mod) -> list:
        """[NOBODY-CALLS]"""
        strategy = self.platform.strategy("Strategy")()
        spaces = [mod, *(c for c in vars(mod).values() if isinstance(c, type) and c.__module__ == "__main__")]
        for space in spaces:
            fn, init = getattr(space, "price_event", None), getattr(space, "init", None)
            if callable(fn) and len(inspect.signature(fn).parameters) == 3:
                init = init if callable(init) and len(inspect.signature(init).parameters) == 2 else None
                strategy.add_price_event(fn, "BTC-USD", "1h", init)
                break
        if self.ended and not self.platform.plans:
            raise self.ended
        return self.platform.plans

    def handler(self, fn, state, given, several, s, window):
        candles = {n: self.feed(self.names.to[n]).candles(s) for n in given}

        def call(moment):
            seen = {}
            for n, x in candles.items():
                z = x.closed(moment)
                if z >= min(window, LEAD) and moment - x.end[z - 1] < max(4 * 86400, 3 * s):
                    seen[n] = trality_names.Data(n, x, max(z - window, 0), z)
            if seen:
                fn(state, seen if several else seen[given[0]])
        return call

    def event(self, kind, fn, given, s, init, state):
        started = []
        x = None if kind == "arbitrage" else self.feed(self.names.to[given]).candles(s)

        def call(moment):
            state.time = moment
            if not started:
                started.append(1)
                if init is not None:
                    init(given, state)
            if kind == "arbitrage":
                fn({n: self.book.last(self.names.to[n]) for n in given}, given, state)
            elif kind == "bar":
                k = x.closed(moment) - 1
                fn(blankly_names.Named(time=int(x.t[k]), open=x.o[k], high=x.h[k], low=x.l[k], close=x.c[k], volume=x.v[k]), given, state)
            else:
                fn(self.book.last(self.names.to[given]), given, state)
        return call

    def go(self) -> None:
        moments, which = [], []
        steps = self.steps(self.load())
        if not steps:
            return
        first = max if self.together else min       # a handler of a list is content with those that have begun
        for i, (s, markets, _) in enumerate(steps):
            ends = np.unique(np.concatenate([self.feed(m).candles(s).end for m in markets]))
            ends = ends[ends >= first(self.feed(m).candles(s).t[0] for m in markets) + LEAD * min(s, 86400)]
            moments.append(ends)
            which.append(np.full(len(ends), i))
        moments, which = np.concatenate(moments), np.concatenate(which)
        order = np.lexsort((which, moments))
        running = 0
        for n, k in enumerate(order):
            t = float(moments[k])
            if t != self.book.now:
                self.book.reach(t)
                self.clock.now, self.clock.asks = t, 0
            try:
                self.calls += 1
                steps[which[k]][2](t)
                running = 0
            except (Exception, SystemExit) as e:  # noqa: BLE001 - [STUMBLES]
                running += 1
                self.stumbles += 1
                self.first_error = self.first_error or describe(e)
                if running >= 200:
                    break
            if n % 32 == 0 and WALL() > self.until:
                raise Over

    def entry(self, name, mode) -> dict:
        closes = {}
        for m in {m for m in self.names.to.values()} | {f[1] for f in self.book.fills}:
            hours = self.source.frame(m, "1h")
            ends = run_fmz.epoch_ms(hours) + 3_600_000
            k = max(int(np.searchsorted(ends, int(self.book.now) * 1000, "right")), 1)          # a run that was cut ends where it was
            closes[m] = ends[:k], hours["close"].to_numpy(dtype=float)[:k]
        main = next(iter(self.names.to.values()), "")
        q = run_fmz.entry(name, main, mode, [[t * 1000, m, u, px] for t, m, u, px, _ in self.book.fills], closes, ARGS.trades, ARGS.equity)
        q |= {"deposit": ARGS.money, "symbols": dict(self.names.to), "calls": self.calls, "asked": dict(self.platform.asked)}
        if self.stumbles:
            q |= {"stumbles": self.stumbles, "first_error": self.first_error}
        if ARGS.gaining and q["net"] <= 0:
            q.pop("trade_list", None)
        return q


FEEDS: dict = {}


def main():
    t0, out = time.time(), {"file": ARGS.file, "status": "error", "engine": "handlers"}
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = RUN_DIR
    text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
    if not any(x.search(text) for x in (TRALITY, BLANKLY, QUANTDINGER)):
        return finish(out | {"status": "no_strategy"})
    ARGS.file, steps = use_readable(ARGS.file, RUN_DIR)
    if steps:
        out["source_steps"] = steps
    second = lambda d: int(pd.Timestamp(d).timestamp())  # noqa: E731
    source = BarSource(Path(ARGS.bars or default_folder()), "BTCUSD", second(ARGS.start), second(ARGS.end))
    markets = [m for m in ARGS.markets.split(",") if m in source.available]
    os.chdir(RUN_DIR)
    lean.indicators()
    from quantrolean_shims import compat
    compat.install(text)
    add_libs(ARGS.libs)
    preload(text, OWN)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for more in repo_sources(modules):
        preload(more, OWN)
    oneprocess.install()
    sandbox.install(RUN_DIR)
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    sys.modules.update(trality_names.modules())
    clock = simclock.Clock(second(ARGS.start), 4e9, lambda t: t, lambda t: None, lambda: None)
    simclock.install(clock)
    real_stdout, sys.stdin = sys.stdout, io.StringIO("")
    np.seterr(all="ignore")
    warnings.simplefilter("ignore")
    results, jobs, k = [], [None], 0
    while k < len(jobs):
        left = ARGS.time_limit - (WALL() - t0)
        if left < 5:
            out["cut"] = True
            break
        run = Run(text, clock, source, Names(source, markets, jobs[k]), WALL() + (left / 2 if k == 0 else left / min(len(jobs) - k, 3)))
        sys.stdout, until = io.StringIO(), None
        sys.stdout.write = lambda s: len(s)
        try:
            run.go()
        except Over:
            until = simclock.REAL_DATETIME.fromtimestamp(run.book.now, simclock.UTC).strftime("%Y-%m-%d %H:%M")
        except (Exception, SystemExit) as e:  # noqa: BLE001
            run.first_error = describe(e)
        finally:
            sys.stdout = real_stdout
        if run.calls and (run.book.fills or run.stumbles < run.calls):
            q = run.entry(Path(ARGS.file).stem[:12], "own" if jobs[k] is None else "alone")
            results.append(q | ({"until": until} if until else {}))
            if k == 0 and run.asks_alone and q["orders"]:
                used = list(run.names.to.values())
                jobs += [m for m in markets if used != [m]]
        elif run.first_error:
            out["error"] = run.first_error
        k += 1
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if results:
        out["status"] = "ok"
        out["results"] = results
        flush_equity(RUN_DIR, results)
    elif "error" not in out:
        out["status"] = "no_strategy"
    out["seconds"] = round(WALL() - t0, 2)
    finish(out)


OWN = ("blankly", "trality")


def finish(out):
    Path(RUN_DIR, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
