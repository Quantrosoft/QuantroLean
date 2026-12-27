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
"""Worker: run the backtrader strategies of ONE file on the corpus bars and write a result JSON.

  python -I -B run_backtrader.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                                 [--bars <folder>] [--max-classes 4] [--max-bars 20000] [--max-opt 4] [--safediv] [--trades]
                                 [--equity] [--max-driven 8] [--charts <csv>] [--rest]
                                 [--live]
                                 [--modules <folder>]

--modules <folder>: <folder>/<stem of the file> holds the modules the file imports from its own repository; they
are found after the installed packages, and what they import is answered like the file's own imports
(quantrolean_shims/runner_common.py).

The shim packages (src/Shims/Python) come first on sys.path, so `backtrader` and `talib` are QuantroLean's. The file
runs as __main__ under the sandbox (quantrolean_shims.sandbox), with an empty argv and stdin. When it calls
Cerebro.run(), that Cerebro is taken over ("captured"): its own broker, sizers, analyzers, observers, timers and
strategy parameters stay; every data source is replaced by corpus bars - name, filters and resample / replay links
kept, fromdate / todate dropped and then set to the days of the corpus bars [FEED-DATES] - and it runs once. An optimisation (optstrategy) runs its first --max-opt parameter
combinations in backtrader's order (every argument at its first value, the last keyword argument at its first
--max-opt values), in this process (maxcpus=1) and with full strategies (optreturn=False), whatever the file asked
for - the same on the shim and on the original; a captured Cerebro without any data (the script globbed a folder that
is not here) gets one. random, numpy.random and optuna's samplers are seeded with 0 ([SEEDED-DRAWS]) before the file runs and before every run, so a
strategy that draws random numbers draws the same ones on both engines and in every run. --safediv: RSI and
Stochastic divide safely (safediv=True) unless the file says otherwise [SAFE-DIVISION]. A file
whose run sits in a function nobody calls (a pytest test, a module of a larger project) is driven [FILE-RUNS]: its
functions that reach a Cerebro are called, callers first, at most --max-driven, until one runs a Cerebro
(quantrolean_shims/driver.py). A price file or download link the file names but that is not here is answered with
corpus bars of the symbol and time frame of its name [PRICE-FILES] (quantrolean_shims/pricefiles.py). A pandas feed
whose frame the file made from such bars, or from yfinance / ccxt ones, keeps it [OWN-FRAME]: the signal columns the
file computed are then there; only its fromdate / todate are dropped.
A file that never gets there (arguments it demands, a source nobody can answer), or whose driven run fails or closes
no trade, runs each leaf Strategy subclass it defines in a Cerebro of its own ("own") on one data, and again on three
when the first run fails for want of a second data; the file's global name `cerebro` (which its strategies may read,
set in its main block) is then that Cerebro. The datas get the file's own feed class - when it defines several (one
per data), a class with the lines of all of them. A run in which nothing was ever bought or sold is made again with more
feeds, a larger account, a livelier market [SILENT-RUN]; `silent_with` in the result says so.

--live: the data act like a live feed [LIVE-FEED]. A strategy written for a broker's or an exchange's feed waits for its
notice "LIVE" (notify_data) or asks the feed for its state before it trades, and a backtest feed gives neither. With --live every
data sends LIVE once, after the strategies' start(), and has the fields such feeds have (_state 0 = live, contractdetails None); a
broker class of a live library gives way to the engine's own broker. For files that wait so; others need no --live.

--rest: only the strategies a normal run of the file leaves out [LEFT-OUT] - the classes after the first --max-classes, those the
file's own run does not use, and classes another one derives from that are whole strategies themselves
(quantrolean_shims/leftout.py); the result's mode is "rest", its status "nothing_left" when there is none.

--charts <csv>: stem;symbol;timeframe - the market and the time frame a file is meant for, as its repository, its code
or its comments state them [OWN-CHART]. The symbol then leads the file's symbols, and the classes that run alone get
bars of that time frame instead of 1 hour; what the file's own feeds say stays.

Corpus bars (the bars folder, quantrolean_shims/bars.py): the symbol comes from the words of the file (crypto, forex,
gold, Nasdaq, S&P words; default US500), the next datas get the next symbols, those of the first one's family (index,
forex, crypto) first; the time frame from the feed's own timeframe / compression (backtrader's default is Days; ticks
and seconds get 1-minute bars; a resampled or replayed data gets the bars of its source's time frame on both
engines), built from the folder's base time frames, the last --max-bars bars. Datas of one time
frame keep only the time stamps they all have; in a run with datas of several time frames a bar of a longer one shows
with the last shorter bar inside it, not at its opening [CLOSED-FRAMES].
Prices above 500 are divided by a power of ten into 50 - 500 (share-price range; the factor is in the result).
A feed of the file's own Cerebro whose data source names its market or its time frame (XAUUSD_5m_5Yea.csv, BTC-USD)
gets the bars it names, and a named market its true prices: the file's thresholds, sizes and cash were written for them
[NAMED-FEED]. The time frame of the name goes before the feed's parameters - the rows are the file's, and a feed that
does not say what they are is a daily one to backtrader. The result's data says "stated".
Volumes are the folder's (tick counts of CFD quotes): they exercise the code, they are no basis for a volume signal.
yfinance and ccxt are answered with corpus bars of the time frame the file names (quantrolean_shims/standins.py): a
script that sizes its cash from a download gets the same prices on both engines and never reaches the network.

Modules the file imports that this environment does not have (other packages, helper files of the bot's own
repository, modules of backtrader forks) become placeholders, so the classes still get defined; using one raises
MissingModuleError, reported with where = "missing-module" - an environment gap, not a shim gap. Installed modules
the file imports are loaded before the sandbox (some load native libraries on import, which the sandbox refuses).

Result: status per run (ok / error), the exception with the innermost frame and where it lies (shim / strategy /
library), trades, net, equity drawdown (broker value per bar), order outcomes, the datas used. With --trades the
closed trades (trade_list, trade_row) and the trades still open after the last bar (open_list, open_row
[OPEN-AT-END]): the net holds those at their data's last close, the closed trades' pnl (closed_pnl) does not.

Differential test: with the environment variable QL_BT_REFERENCE set to the site folder of another backtrader
install (the original package), that backtrader is imported instead of the shim's (the other shim packages stay) and
the file runs the same way on the same bars (with the installed TA-Lib, not the shim's): each data keeps its class, only its loading is replaced by the corpus
bars (other lines NaN), and it is never live. The result names the engine ("engine": "reference")."""
from __future__ import annotations

import argparse
import ast
import datetime
import functools
import importlib.util
import io
import itertools
import json
import os
import re
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_BT_REFERENCE") or ""
if REFERENCE:          # the original backtrader with the installed TA-Lib (it reads TA-Lib internals on import)
    sys.path.remove(str(SHIM_ROOT))
    import talib  # noqa: E402,F401
    sys.path.insert(0, str(SHIM_ROOT))
    sys.path.insert(0, REFERENCE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"

import numpy as np  # noqa: E402

import backtrader as bt  # noqa: E402
import backtrader.talib  # noqa: E402,F401
from backtrader.feed import AbstractDataBase, DataClone  # noqa: E402
import pandas as pd  # noqa: E402

if REFERENCE:
    class _ResampledData:        # the original has no such class (its resampled datas are DataClones)
        pass

    def dates_to_num(dates) -> np.ndarray:
        return np.array([bt.date2num(pd.Timestamp(x).to_pydatetime()) for x in dates], dtype=float)

else:
    from backtrader.feed import _ResampledData, dates_to_num  # noqa: E402
    from backtrader import _core as bt_core  # noqa: E402 - the shim's read count [FUTURE-READ]

# the frame every feed the runner adds is built on, on both engines (a strategy may read data.p.dataname); its bars
# come from the Feeder
_EMPTY = pd.DataFrame({n: [] for n in ("open", "high", "low", "close", "volume", "openinterest")},
                      index=pd.DatetimeIndex([], name="datetime"))
_EMPTY_CSV = "_feed_empty.csv"   # the dataname of the file's CSV feed classes in own_runs (_empty_csv), in the run folder
from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder, tf_seconds  # noqa: E402
from quantrolean_shims.dates import Mover  # noqa: E402
from quantrolean_shims.driver import arguments, driven_functions, known_value, share_frame  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles, origin, stated  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.leftout import left_out  # noqa: E402
from quantrolean_shims.runner_common import (FAMILY, Captured, MissingModuleError, add_libs, add_repo_modules,  # noqa: E402
                                             chart_of, flush_equity, install_missing_finder, lay_settings, load_on, own_package, preload,
                                             relative_levels, repo_modules, repo_sources, seed_draws, settings_files, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, timeframe_for, yfinance_module  # noqa: E402
from quantrolean_shims import clients, oneprocess, surroundings  # noqa: E402 - [PRICE-CLIENTS] [ONE-PROCESS] [ASKED-ARGS]

FIELDS = ("open", "high", "low", "close", "volume")
OWN_PACKAGES = ("backtrader", "talib", "quantrolean_shims", "yfinance", "ccxt")
ADD_FILLS_LISTED = 50   # adding fills listed per trade row [ADD-FILLS], as run_freqtrade's entry fills


class _Captured(BaseException):
    """raised by the patched Cerebro.run to end the file's own run before it starts"""


class _Bars(BarSource):
    def symbol_of(self, pair: str) -> str:
        return pair if pair in self.available else super().symbol_of(pair)


class _Stats(bt.Analyzer):
    """broker value per step, closed trades and order outcomes of one strategy"""

    def start(self):
        self.start_value = float(self.strategy.broker.getvalue())
        self.values, self.stamps, self.closed = [], [], []
        # [TRADE-FILLS] A trade is reported only when it opens and when it closes (backtrader's strategy, and the
        # shim's strategy.py _ql_addfills), so a fill that adds to it or reduces it never reaches notify_trade, and
        # its opening size is not its largest. The fills come with the orders: per data and tradeid the open trade's
        # signed size, its largest absolute size and the units and value of its adding and of its reducing fills,
        # updated by the same bits in the same order as the strategy's trade book (closed part first, then opened).
        # [REOPENED-TRADE] backtrader takes the LAST trade of a data and tradeid for the next fills even when it is
        # closed (strategy.py _addnotification: datatrades[-1]; a new Trade only for an opening part), so a fill
        # that closes part of the broker's position - two strategies on one data share it - reopens the closed
        # trade with its ref, and Trade.update goes on adding to its pnl and commission. Its next close reports
        # the pnl of every pass. Each closed pass is therefore kept with its own net pnl and commission: the
        # trade's totals less those it had at its previous close (self.closed_info, one entry per self.closed).
        # [ADD-FILLS] with the adding fills themselves (time, units, price; the first ADD_FILLS_LISTED) and their
        # count, so a reader sees a position that grows against the price - one row per trade with its largest size
        # does not show whether it was opened at once or added to bar after bar
        self.open_fills = {}     # (data id, tradeid) -> [size, largest size, units in, value in, units out, value out,
        #                          adding fills, number of adding fills]
        self.closed_fills = {}   # (data id, tradeid) -> [(largest size, entry, exit, units in, adding fills, n)]
        self.closed_info = []    # per closed pass: (net pnl, commission, largest size, entry, exit, units in,
        #                          adding fills, number of adding fills)
        self.reported = {}       # trade ref -> (pnlcomm, commission) at its last close
        self.crossed_zero = 0    # updates that took a trade through 0 without closing it [CROSSED-ZERO]
        self.orders = Counter()
        self.seen = {}           # id -> order / trade notification already counted [NOTIFIED-ONCE]
        self.data_of = {}        # (data id, tradeid) -> the data its fills came from [OPEN-AT-END]
        self.open_end = []       # per trade open after the last bar: (data, its open_fills entry, last close)

    def stop(self):
        """[OPEN-AT-END] the trades still open after the last bar, each with the close its data ended on: the run's
        value - its net - holds them at that close, the trade list does not (notify_trade reports a trade when it
        closes), so a reader that charges holding costs per listed trade missed them. Measured 20.12.2026 on
        7a5767728853 CandlePatternStrategy (US500 1h): a long of 04.07.2025 whose state the strategy dropped at a
        date change stayed open to the end, 1121.10 of the run's net 1506.70 and in no trade row."""
        for key, st in self.open_fills.items():
            d = self.data_of[key]
            self.open_end.append((d, list(st), float(d.close[0])))

    def next(self):
        self.values.append(float(self.strategy.broker.getvalue()))
        self.stamps.append(float(self.strategy.datetime[0]))

    def _fill(self, key, size, price, dt):
        """one fill of the trade on key at data time dt, as Trade.update counts it: a larger absolute size adds, any
        other change reduces at this price; back to 0 closes the trade.
        [EXACT-SIZES] Sizes are added in their own type, as Trade.update adds them: an int stake stays an int. As
        floats, sizes past 2**53 lose their last digits and the sum misses the 0 at which backtrader's trade
        closes (7a22e8fef553: a stake that grows with the account value reaches -4.0e16 units by order 118)."""
        st = self.open_fills.setdefault(key, [0, 0, 0, 0.0, 0, 0.0, [], 0])
        old = st[0]
        st[0] = old + size
        if old and st[0] and (old > 0) != (st[0] > 0):
            # [CROSSED-ZERO] the broker splits a fill into closed / opened by ITS position, which two strategies on
            # one data share: the trade then goes from long to short (or back) in one update, which Trade.update
            # books as an addition at a blended price with pnl 0 - the trade's pnl no longer follows its prices
            self.crossed_zero += 1
        if abs(st[0]) > abs(old):
            st[1] = max(st[1], abs(st[0]))
            st[2] += abs(size)
            st[3] += abs(size) * price
            st[7] += 1
            if len(st[6]) < ADD_FILLS_LISTED:   # [ADD-FILLS]
                st[6].append([str(bt.num2date(dt)), round(float(abs(size)), 8), round(price, 8)])
        else:
            st[4] += abs(size)
            st[5] += abs(size) * price
        if old and not st[0]:
            self.closed_fills.setdefault(key, []).append((float(st[1]), st[3] / st[2], st[5] / st[4],
                                                          float(st[2]), st[6], st[7]))
            del self.open_fills[key]

    def _first_time(self, note) -> bool:
        """[NOTIFIED-ONCE] True the first time this notification object arrives. A strategy that defines its own
        clear() replaces Strategy.clear, which empties the notification queues after each step (strategy.py _next),
        so every later step hands the same order and trade notifications out again - measured on the original
        backtrader 1.9.78.123 (93d89cb8ae1e: order 1 Submitted / Accepted / Completed again on the next bar, the
        trade's open notice again before its close). The queue keeps them alive, so their ids stay unique."""
        if id(note) in self.seen:
            return False
        self.seen[id(note)] = note
        return True

    def notify_order(self, order):
        if not self._first_time(order):
            return
        if order.status not in (order.Submitted, order.Accepted):
            self.orders[order.getstatusname()] += 1
        if not order.executed.size:
            return
        tdata = order.data._compensate if order.data._compensate is not None else order.data
        key = (id(tdata), order.tradeid)
        self.data_of[key] = tdata
        for bit in order.executed.iterpending():
            if bit is None:
                break
            if bit.closed:
                self._fill(key, bit.closed, float(bit.price), bit.dt)
            if bit.opened:
                self._fill(key, bit.opened, float(bit.price), bit.dt)

    def notify_trade(self, trade):  # a copy of the trade, when it opens and when it closes
        if self._first_time(trade) and trade.isclosed:
            queue = self.closed_fills.get((id(trade.data), trade.tradeid))
            if not queue:
                raise RuntimeError(f"[TRADE-FILLS] trade {trade.ref} closed without the fills that closed it")
            pnl0, comm0 = self.reported.get(trade.ref, (0.0, 0.0))
            pnlcomm, comm = float(trade.pnlcomm), float(trade.commission)
            self.reported[trade.ref] = (pnlcomm, comm)
            self.closed_info.append((pnlcomm - pnl0, comm - comm0, *queue.pop(0)))
            self.closed.append(trade)

    def get_analysis(self):
        return {}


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
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    strat = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(ARGS.file)]
    own_syntax = isinstance(e, SyntaxError) and e.filename and os.path.abspath(e.filename) == os.path.abspath(ARGS.file)
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(
        e, sandbox.SandboxViolation) else ("strategy" if own_syntax or getattr(e, "ql_caller_error", False) else (
            where(inner.filename) if inner else "?"))
    return {"type": type(e).__name__, "msg": str(e)[:500],
            "module": getattr(e, "name", None) if isinstance(e, ImportError) else None,
            "where": place,
            "inner": f"{os.path.basename(inner.filename)}:{inner.lineno} {inner.name}" if inner else "",
            "strategy_line": (f"{strat[-1].lineno}: {(strat[-1].line or '')[:160]}" if strat else ""),
            "tb": "".join(traceback.format_exception(type(e), e, e.__traceback__, limit=-6))[-2500:]}


def bars_tf(timeframe, compression) -> tuple:
    """(bars folder time frame, feed timeframe, feed compression) for a feed's own timeframe / compression"""
    tf, c = timeframe, max(int(compression or 1), 1)
    TF = bt.TimeFrame
    if tf in (TF.Ticks, TF.MicroSeconds, TF.Seconds):
        return "1m", TF.Minutes, 1
    if tf == TF.Minutes:
        if c % 1440 == 0:
            return f"{c // 1440}d", tf, c
        return (f"{c // 60}h" if c % 60 == 0 else f"{c}m"), tf, c
    if tf == TF.Weeks:
        return f"{c}w", tf, c
    if tf == TF.Months:
        return f"{c}M", tf, c
    if tf == TF.Years:
        return "1d", TF.Days, 1
    return f"{c}d", TF.Days, c


def feed_tf(tf: str) -> tuple:
    """(feed timeframe, feed compression) of a bars folder time frame"""
    n, unit = int(tf[:-1]), tf[-1]
    TF = bt.TimeFrame
    return {"m": (TF.Minutes, n), "h": (TF.Minutes, 60 * n), "d": (TF.Days, n), "w": (TF.Weeks, n)}[unit]


def source_key(src):
    """[SAME-SOURCE] what a data source was built from, as a key: datas of one key are one market. A path or ticker
    (normalised), a frame or another object by identity; None for nothing and for the runner's own placeholders
    (_EMPTY, the empty CSV of _empty_csv), which every feed of own_runs shares"""
    if src is None or src is _EMPTY:
        return None
    if isinstance(src, (str, os.PathLike)):
        s = os.fspath(src)
        if os.path.abspath(s) == os.path.abspath(_EMPTY_CSV):
            return None
        return ("name", os.path.normcase(os.path.normpath(s)))
    return ("object", id(src))


def feed_dates(d, first, last):
    """[FEED-DATES] the first day of the data's bars and the day after the last one as its fromdate / todate (UTC days without
    a zone; they cut nothing off); None, None: no dates"""
    d.p.fromdate = d.p.todate = None
    if first is not None:
        d.p.fromdate = datetime.datetime(first.year, first.month, first.day)
        d.p.todate = datetime.datetime(last.year, last.month, last.day) + datetime.timedelta(days=1)


def own_frame(d, handed: list) -> dict | None:
    """[OWN-FRAME] symbol, time frame, bars and price divisor of a pandas feed whose frame the file made from bars the
    stand-ins handed out, None for any other data"""
    src = getattr(d.p, "dataname", None)
    if not handed or not isinstance(src, pd.DataFrame) or not len(src):
        return None
    spec = getattr(d.p, "close", -1)
    if isinstance(spec, int) and not isinstance(spec, bool) and 0 <= spec < src.shape[1]:
        closes = src.iloc[:, spec]
    else:
        want = spec.lower() if isinstance(spec, str) else "close"
        closes = next((src.iloc[:, i] for i, c in enumerate(src.columns) if str(c).lower() == want), None)
    found = origin(handed, closes) if closes is not None else None
    if found is None:
        return None
    tf = found["tf"]
    if isinstance(src.index, pd.DatetimeIndex) and len(src) > 2:
        s = int(pd.Series(src.index).diff().median().total_seconds())
        unit = next(((n, u) for n, u in ((86400, "d"), (3600, "h"), (60, "m")) if s >= n and s % n == 0), None)
        tf = f"{s // unit[0]}{unit[1]}" if unit else tf
    return {"symbol": found["symbol"], "tf": tf, "bars": int(len(src)), "price_scale": found["price_scale"]}


class Feeder:
    """puts corpus bars into the data sources of a Cerebro. Each data gets the next corpus symbol, except [SAME-SOURCE]:
    a data built from the same source as an earlier one (source_key) gets that one's symbol and names it in
    "same_source_as" - a file that loads one file twice (a second time frame, a filtered copy) means one market, and
    giving the copy another symbol mixed two markets (19.12.2026: a plotting sample buys data0 and sells data1 with
    data1.compensate(data0), both read from the same file; data0 US500, data1 NAS100 sold every US500 position at the
    NAS100 price, 51 of 51 trades won, Calmar 501.95)"""

    def __init__(self, bars: _Bars, symbols: list, max_bars: int, handed: list | None = None):
        self.bars, self.symbols, self.max_bars = bars, symbols, max_bars
        self.handed = handed or []    # the bars the stand-ins gave out [OWN-FRAME]
        self.used = []
        self._done = set()
        self._pending = []
        self._fresh = 0          # datas that got a symbol of their own
        self._named = set()      # symbols that data sources named [NAMED-FEED]
        self._by_source = {}     # source_key -> (symbol, name of the first data built from it)

    def _arrays(self, sym: str, tf: str, true_prices: bool = False) -> tuple:
        """the bars and the factor their prices were divided by: a power of ten that brings a first close above
        500 into 50 - 500, the range of the share prices the scripts are written for (a fixed order size of a few
        units is otherwise refused for margin on index or crypto prices); never scaled up; true_prices: 1 [NAMED-FEED]"""
        df = self.bars.frame(sym, tf).tail(self.max_bars)
        first = float(df["close"].iloc[0]) if len(df) else 0.0
        scale = 1.0
        while first / scale >= 500.0 and not true_prices:
            scale *= 10.0
        out = {"datetime": dates_to_num(df["date"])}
        for n in FIELDS:
            v = df[n].to_numpy(dtype=float)
            out[n] = v if n == "volume" else v / scale
        out["openinterest"] = np.zeros(len(df))
        return out, scale

    def fill(self, d):
        if id(d) in self._done:
            return
        self._done.add(id(d))
        if isinstance(d, (_ResampledData, DataClone)):
            if isinstance(getattr(d, "data", None), AbstractDataBase):
                self.fill(d.data)
            return
        own = own_frame(d, self.handed)
        if own is not None:
            days = d.p.dataname.index
            days = days[days.notna()] if isinstance(days, pd.DatetimeIndex) else ()
            if len(days) and days.tz is not None:       # the feed reads them in UTC
                days = days.tz_convert("UTC")
            feed_dates(d, days.min(), days.max()) if len(days) else feed_dates(d, None, None)
            self.used.append({"name": d._name, "feed": type(d).__name__, "nan_lines": [], "own_frame": True, **own})
            return
        key = source_key(getattr(d.p, "dataname", None))
        market, frame = stated(d.p.dataname, self.bars.available) if key is not None and key[0] == "name" else (None, None)
        sym, first = self._by_source.get(key, (None, None)) if key is not None else (None, None)
        if sym is None:
            sym = market
            if market is not None:
                self._named.add(market)
            for _ in self.symbols if sym is None else ():
                sym = self.symbols[self._fresh % len(self.symbols)]
                self._fresh += 1
                if sym not in self._named:
                    break
            if key is not None:
                self._by_source[key] = (sym, d._name)
        # the original resamples / replays inside the data itself: its filter has already set the data's time frame
        # to the target; the bars are those of the data's own time frame (its parameters), as the shim's source gets
        own = REFERENCE and (getattr(d, "resampling", 0) or getattr(d, "replaying", 0))
        if own:
            tf, tfe, comp = bars_tf(d.p.timeframe, d.p.compression)
        else:
            tf, tfe, comp = bars_tf(d._timeframe, d._compression)
        if frame is not None:        # [NAMED-FEED]
            tf, (tfe, comp) = frame, feed_tf(frame)
        if not own:
            d._timeframe, d._compression = tfe, comp
        d.p.timeframe, d.p.compression = tfe, comp
        d.p.fromdate = d.p.todate = None
        d._started = False
        arrays, scale = self._arrays(sym, tf, market is not None)
        names = list(d.lines.getlinealiases()) if REFERENCE else list(getattr(d, "_ql_lines", ()))
        extra = [n for n in names if n not in FIELDS and n not in ("datetime", "openinterest")]
        entry = {"name": d._name, "feed": type(d).__name__, "symbol": sym, "tf": tf,
                 "bars": int(len(arrays["datetime"])), "price_scale": scale, "nan_lines": extra}
        if market or frame:
            entry["stated"] = " ".join(x for x in (market, frame) if x)
        if first is not None:
            entry["same_source_as"] = first
        self.used.append(entry)
        self._pending.append((d, arrays, entry))

    def apply(self):
        """datas of one time frame get the bars of the time stamps they all have (as datas of one market would;
        the original backtrader cannot combine lines of datas of different lengths), then their bars. [FEED-DATES] Their first
        day and the day after their last one become the data's fromdate and todate: strategies compute a year's return from
        self.data.p.todate - self.data.p.fromdate"""
        by_tf = {}
        for d, arrays, entry in self._pending:
            by_tf.setdefault(entry["tf"], []).append((d, arrays, entry))
        if len(by_tf) > 1:
            low = min(by_tf, key=tf_seconds)
            for tf, group in by_tf.items():
                if tf != low:
                    for _, arrays, entry in group:
                        arrays["datetime"] = closed_stamps(arrays["datetime"], by_tf[low][0][1]["datetime"], tf, low)
                        entry["closed_frames"] = low
        for group in by_tf.values():
            if len(group) > 1:
                common = group[0][1]["datetime"]
                for _, arrays, _ in group[1:]:
                    common = np.intersect1d(common, arrays["datetime"])
                for i, (d, arrays, entry) in enumerate(group):
                    keep = np.isin(arrays["datetime"], common)
                    group[i] = (d, {k: v[keep] for k, v in arrays.items()}, entry)
                    entry["bars"] = int(keep.sum())
            for d, arrays, _ in group:
                if REFERENCE:
                    _load_from(d, arrays)
                else:
                    d._ql_arrays = arrays
                if len(arrays["datetime"]):
                    feed_dates(d, *(datetime.datetime.fromordinal(int(arrays["datetime"][i])) for i in (0, -1)))
        self._pending = []


def closed_stamps(high: np.ndarray, low: np.ndarray, tf: str, low_tf: str) -> np.ndarray:
    """[CLOSED-FRAMES] corpus bars are stamped with their opening. In a run that also has a data of a shorter time frame a
    bar of the longer one gets the stamp of the last shorter bar inside it: with its opening stamp the strategy would read
    the close of a day at its first minute (backtrader's CSV feeds stamp a day with its session end for the same reason)"""
    span, step = tf_seconds(tf) / 86400.0, tf_seconds(low_tf) / 86400.0
    out = high + span - step
    i = np.searchsorted(low, high + span - 1e-9) - 1
    inside = (i >= 0) & (low[np.maximum(i, 0)] >= high - 1e-9) if len(low) else np.zeros(len(high), bool)
    out[inside] = low[i[inside]]
    return out


def _load_from(d, arrays: dict):
    """reference engine: the data keeps its class (its lines, params, methods) but loads the given bars, one per
    _load(), and is never live"""
    names = list(d.lines.getlinealiases())
    cols = [np.asarray(arrays[n], dtype=float) if n in arrays else None for n in names]
    n_bars = len(arrays["datetime"])
    base = type(d)

    def start(self):
        AbstractDataBase.start(self)
        self._ql_i = 0

    def stop(self):
        pass

    def preload(self):
        AbstractDataBase.preload(self)

    def _load(self):
        i = self._ql_i
        if i >= n_bars:
            return False
        for k, col in enumerate(cols):
            self.lines[k][0] = col[i] if col is not None else float("nan")
        self._ql_i = i + 1
        return True

    d.__class__ = type(base)(base.__name__, (base,), {
        "start": start, "stop": stop, "preload": preload, "_load": _load, "islive": lambda self: False, "haslivedata": lambda self: False,
        "__module__": base.__module__})


def strategy_result(s, want_trades: bool) -> dict:
    st = next((a for a in s.analyzers if isinstance(a, _Stats)), None)
    res = {"class": type(s).__name__, "status": "ok"}
    if st is None:
        return res
    vals = np.asarray(st.values, dtype=float)
    end = float(vals[-1]) if len(vals) else st.start_value
    peak = np.maximum.accumulate(vals) if len(vals) else vals
    dd = peak - vals
    i = int(np.argmax(dd)) if len(dd) else 0
    pnl = [info[0] for info in st.closed_info]   # each closed pass on its own [REOPENED-TRADE]
    span = (st.stamps[-1] - st.stamps[0]) if len(st.stamps) > 1 else 0.0
    res.update({"trades": len(pnl), "wins": sum(1 for p in pnl if p > 0), "net": round(end - st.start_value, 2),
                "closed_pnl": round(float(sum(pnl)), 2), "start_value": round(st.start_value, 2),
                "equity_dd": round(float(dd[i]) if len(dd) else 0.0, 2),
                "equity_dd_pct_start": round(float(dd[i]) / st.start_value * 100, 2) if len(dd) and st.start_value
                else 0.0,
                "dd_at": str(bt.num2date(st.stamps[i])) if len(dd) else "", "steps": len(vals),
                "days": round(span, 1), "orders": dict(st.orders)})
    if st.crossed_zero:
        res["crossed_zero"] = st.crossed_zero   # [CROSSED-ZERO]: its trade pnl does not follow the trades' prices
    if ARGS.equity:
        res["_equity"] = ([bt.num2date(x) for x in st.stamps], list(st.values))
    if want_trades:
        res["trade_list"] = [trade_row(t, info) for t, info in zip(st.closed, st.closed_info)]
        res["open_list"] = [open_row(d, f, mark, st.stamps) for d, f, mark in st.open_end]   # [OPEN-AT-END]
    return res


def open_row(d, f, mark, stamps) -> list:
    """[OPEN-AT-END] one trade still open after the last bar, in trade_row's columns where they apply: its first
    adding fill, the last step, data name, average price of its adding fills, its open pnl at the data's last close
    (units x price change, no multiplier, no commission), bars (None), direction, largest size, the last close,
    commission (None), units in, the number of its adding fills and the first ADD_FILLS_LISTED of them; then its
    signed open size. f = the trade's open_fills entry: [size, largest size, units in, value in, units out, value
    out, adding fills, number of adding fills]."""
    size, largest, units_in, value_in, units_out, value_out, adds, n_adds = f
    entry_px = value_in / units_in
    pnl = float(size) * (mark - entry_px)
    return [adds[0][0], str(bt.num2date(stamps[-1])), getattr(d, "_name", ""), round(entry_px, 8), round(pnl, 4),
            None, "long" if size > 0 else "short", round(float(largest), 8), round(mark, 8), None,
            round(float(units_in), 8), n_adds, adds, round(float(size), 8)]


def trade_row(t, info) -> list:
    """one closed trade (one closed pass of it [REOPENED-TRADE]): open, close, data name, average entry price, net
    pnl, bars, then direction, largest size, average exit price, commission and units in, then the number of its
    adding fills and the first ADD_FILLS_LISTED of them as [time, units, price] [ADD-FILLS]. Net pnl and commission
    are the pass's own; size, prices and units come from its fills [TRADE-FILLS]: entry and exit are the average
    prices of its adding and of its reducing fills, weighted by their units, and units in is the sum of its adding
    fills (= the sum of its reducing fills, the pass is closed). Backtrader's trade.price is the same entry for a
    trade that does not add after a partial exit; one that does has more units in and out than its largest size."""
    pnl, comm, size, entry_px, exit_px, units, adds, n_adds = info
    long = bool(t.long) if t.long is not None else True
    return [str(bt.num2date(t.dtopen)), str(bt.num2date(t.dtclose)), getattr(t.data, "_name", ""),
            round(entry_px, 8), round(pnl, 4), t.barlen, "long" if long else "short", round(size, 8),
            round(exit_px, 8), round(comm, 6), round(units, 8), n_adds, adds]


def run_cerebro(cerebro, feeder: Feeder, label: str, run_kwargs: dict, want_trades: bool) -> list:
    """run one Cerebro on corpus bars; one result per strategy (or one error result for the run)"""
    t0 = time.time()
    stage = "data"
    try:
        for d in list(cerebro.datas):
            feeder.fill(d)
        feeder.apply()
        again = any(a[0] is _Stats for a in cerebro.analyzers)       # [SILENT-RUN] the same Cerebro a second time
        if not again:
            cerebro.addanalyzer(_Stats, _name="_ql_stats")
        if ARGS.live:
            if not again:
                cerebro.addanalyzer(_LiveNotice, _name="_ql_live")
            if not isinstance(cerebro.broker, bt.brokers.BackBroker):
                cerebro.broker = bt.brokers.BackBroker()
        stage = "run"
        seed_draws()  # strategies that draw random numbers run the same draws on every engine and in every run [SEEDED-DRAWS]
        if not REFERENCE:
            bt_core.future_reads_reset()
        out = cerebro.run(**dict(run_kwargs, maxcpus=1, optreturn=False))
        strats = [x for r in (out or []) for x in (r if isinstance(r, (list, tuple)) else [r])]
        results = [strategy_result(s, want_trades) for s in strats if isinstance(s, bt.Strategy)]
        future = {} if REFERENCE else bt_core.future_reads()
        opening = {} if REFERENCE else bt_core.opening_reads()
        for r in results:
            if future:   # reads of bars behind the one read at (the run's, every strategy of it) [FUTURE-READ]
                r["future_reads"] = future
            if opening:  # lines of a bar read while it was only opening (the run's) [OPEN-READ]
                r["opening_reads"] = opening
        if not results:
            results = [{"class": label, "status": "error", "stage": "run",
                        "error": {"type": "NoStrategy", "msg": "the run returned no strategy", "where": "?"}}]
    except BaseException as e:  # noqa: BLE001 - every failure is a result
        if isinstance(e, KeyboardInterrupt):
            raise
        results = [{"class": label, "status": "error", "stage": stage, "error": describe_exc(e)}]
    for r in results:
        r["datas"] = feeder.used
        r["seconds"] = round(time.time() - t0, 2)
    return results


# [LEFT-OUT] the calls by which a strategy enters the market
ENTERS = frozenset(("buy", "sell", "buy_bracket", "sell_bracket", "order_target_size", "order_target_value", "order_target_percent",
                    "signal_add"))


class _LiveStore:
    """what strategies ask the store of a live broker: the name of a time frame, what the account holds of a market (they print it), a
    price and a size in the exchange's steps, its smallest order in units and in the quote currency"""
    _min_order = defaultdict(lambda: 0.0001)
    _min_order_in_target = defaultdict(lambda: 10.0)

    @staticmethod
    def get_symbol_balance(ticker):
        return 0.0, ticker

    @staticmethod
    def format_price(ticker, price):
        return price

    @staticmethod
    def format_quantity(ticker, quantity):
        return quantity

    @staticmethod
    def get_interval(timeframe, compression=1):
        unit = {bt.TimeFrame.Minutes: "m", bt.TimeFrame.Days: "d", bt.TimeFrame.Weeks: "w", bt.TimeFrame.Months: "M"}.get(timeframe)
        return (f"{compression // 60}h" if unit == "m" and compression % 60 == 0 else f"{compression}{unit}") if unit else None


class _LiveNotice(bt.Analyzer):
    """[LIVE-FEED] every data of the strategy says LIVE once, after the strategy's own start()"""

    def start(self):
        strat = self.strategy
        own = strat.start

        def start():
            own()
            for d in strat.datas:
                d._laststatus = d.LIVE
                strat.notify_data(d, d.LIVE)

        strat.start = start


def live_feeds():
    """[LIVE-FEED] the fields a live feed, its broker and that broker's orders have"""
    AbstractDataBase._state = 0
    AbstractDataBase.contractdetails = AbstractDataBase.contract = AbstractDataBase.tradecontract = None
    bt.brokers.BackBroker._store = _LiveStore
    bt.Order.binance_order = bt.Order.bybit_order = property(lambda self: {"orderId": self.ref})     # what the exchange answered to the order


def leaf_classes(mod) -> list:
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, bt.Strategy)
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    return leaves or own


def wants_more_datas(res: dict, n: int = 1) -> bool:
    e = res.get("error") or {}
    if n > 1:       # self.datas[3]: the class says how many it wants
        return e.get("type") == "IndexError" and any(int(k) >= n for k in re.findall(r"datas\[(\d+)\]", e.get("strategy_line") or ""))
    line = (e.get("strategy_line") or "").lower()
    msg = (e.get("msg") or "").lower()
    return e.get("type") in ("IndexError", "KeyError", "AttributeError", "TypeError") and (
        "data" in line or "datas" in msg or "nonetype" in msg)


def feed_class(mod):
    """the data feed class the file defines (its extra lines are what the strategy reads), else PandasData. With
    several (one per data, e.g. execution bars and a signal feed) every data gets a class with the lines of all."""
    own = [c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, AbstractDataBase)
           and c.__module__ == mod.__name__]
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)]
    if len(leaves) > 1:
        try:
            return type("_AllLinesFeed", tuple(leaves), {})
        except TypeError:       # bases that cannot be combined: the first one
            pass
    return leaves[0] if leaves else bt.feeds.PandasData


def _empty_csv() -> str:
    """an empty CSV file in the run folder: the dataname of a CSV feed class of the file (the original's CSV feeds
    take a path when built, not a frame); the bars come from the Feeder"""
    path = os.path.abspath(_EMPTY_CSV)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("datetime,open,high,low,close,volume,openinterest\n")
    return path


def new_feed(cls, tf: str | None = None):
    # the original's PandasData reads its frame's columns when built; the bars come from the Feeder
    src = _empty_csv() if issubclass(cls, bt.feed.CSVDataBase) else _EMPTY
    timeframe, compression = feed_tf(tf or "1h")       # [OWN-CHART]
    try:
        return cls(dataname=src, timeframe=timeframe, compression=compression)
    except Exception:  # noqa: BLE001 - a feed class of the file that will not build: the engine's own PandasData,
        # which takes a frame (the empty CSV path is only for the file's CSV feed classes)
        return bt.feeds.PandasData(dataname=_EMPTY, timeframe=timeframe, compression=compression)


def drive(mod, prices: Prices, symbol: str, classes: list, captured: list) -> list:
    """[FILE-RUNS] call the file's functions that reach a Cerebro, callers first, until one runs it"""
    report = []
    frame, bars_given = share_frame(prices, symbol)
    for name, fn in driven_functions(mod, ARGS.file, {"Cerebro"})[:ARGS.max_driven]:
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


def class_text(cls) -> str:
    """the class as its file states it (inspect.getsource fails for a file whose lines another encoding or a moved date changed)"""
    try:
        path = ARGS.file if cls.__module__ == "__main__" else sys.modules[cls.__module__].__file__      # the script is no longer __main__ here
        tree = ast.parse(Path(path).read_text(encoding="utf-8-sig", errors="replace"))
    except (KeyError, AttributeError, OSError, TypeError, SyntaxError, ValueError):
        return ""
    return next((ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == cls.__name__), "")


def market_list(cls, names: dict) -> tuple | None:
    """[OWN-LIST] (owner, name) of the list with the names of the author's markets, where the class asks it for a feed's place or walks along it: an
    attribute of the class (self.stocks.index(name)) or a name of the script (stocks.index(name)). The main block names the feeds after it"""
    for name in ("stocks", "symbols", "tickers", "securities", "etfs"):
        for owner, value, word in ((cls, getattr(cls, name, None), rf"self\.{name}"), (names, names.get(name), rf"(?<![\w.]){name}")):
            if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
                continue
            for base in cls.__mro__:
                if base.__module__.split(".")[0] in ("backtrader", "builtins"):
                    continue
                if re.search(rf"{word}\.index\(|\blen\({word}\)", class_text(base)):
                    return owner, name, len(value)
    return None


def own_runs(classes: list, feedcls, bars: _Bars, symbols: list, want_trades: bool, mod=None, tf=None) -> list:
    results = []
    script_globals = vars(mod) if mod is not None else {}
    keep_global = isinstance(script_globals.get("cerebro"), bt.Cerebro)
    for cls in classes:
        listed = market_list(cls, script_globals)

        def alone(n: int, cash: float | None = None, symbols: list = symbols) -> list:
            if listed:
                ours = list(dict.fromkeys(symbols[k % len(symbols)] for k in range(n)))
                (listed[0].__setitem__ if listed[0] is script_globals else functools.partial(setattr, cls))(listed[1], ours)
            cerebro = bt.Cerebro()
            if cash:
                cerebro.broker.setcash(cash)
            if not keep_global:       # strategies that read the script's global `cerebro` (set in its main block)
                script_globals["cerebro"] = cerebro
            for k in range(n):
                cerebro.adddata(new_feed(feedcls, tf), name=symbols[k % len(symbols)])
            cerebro.addstrategy(cls)
            return run_cerebro(cerebro, Feeder(bars, symbols, ARGS.max_bars), cls.__name__, {}, want_trades)

        for n in (1, 3, 6) if not listed or listed[2] == 1 else (3,):
            res = alone(n)
            if n < 6 and len(res) == 1 and res[0]["status"] == "error" and wants_more_datas(res[0], n):
                continue
            if silent(res):     # [SILENT-RUN]
                wide = 6 if n < 6 and chooses(cls) else n
                for more, cash, names in dict.fromkeys(((wide, None, tuple(symbols)), (n, BIG_CASH, tuple(symbols)), (wide, BIG_CASH, tuple(symbols)),
                                                        (wide, BIG_CASH, tuple(livelier(symbols))))):
                    if (more, cash) == (n, None):
                        continue
                    again = alone(more, cash, list(names))
                    if not silent(again) and all(r["status"] == "ok" for r in again):
                        for r in again:
                            r["silent_with"] = {"feeds": n, "cash": res[0].get("start_value"), "market": symbols[0]}
                        res = again
                        break
            for r in res if listed else ():
                r["own_list"] = listed[1]
            results.extend(res)
            break
    return results


# [SILENT-RUN] a program that ends well without ever being in the market is run again with what may have been missing: more feeds (a class that
# walks along them), an account that pays the author's fixed size, a livelier market (a fall of 5 % within nine bars is an event of a share or a
# coin, not of an index). The first run with a trade counts; its "silent_with" says with what the program had stayed out
BIG_CASH = 1_000_000.0


def livelier(symbols: list) -> list:
    """the same names, a coin first"""
    return sorted(symbols, key=lambda s: FAMILY.get(s) != "crypto")


def silent(results: list) -> bool:
    """every strategy of the run ended well and none was ever in the market"""
    return bool(results) and all(r["status"] == "ok" and not r.get("trades") and not r.get("open_list") for r in results)


def chooses(cls) -> bool:
    """does the class walk along its feeds or ask for a second one"""
    return any(re.search(r"self\.datas\b(?!\[0\])|self\.data[1-9]|self\.getdata(byname|names)|self\.dnames", class_text(base)) for base in cls.__mro__
               if base.__module__.split(".")[0] not in ("backtrader", "builtins"))


def safe_division():
    """[SAFE-DIVISION] --safediv: RSI and Stochastic take backtrader's own parameter safediv=True unless the file sets it.
    Without it a bar on which the average down move or the range is exactly zero (fourteen higher closes in a row with
    RSI_SMA) ends the run with ZeroDivisionError, in backtrader as here: such a file never gets a result on long bars"""
    for cls in {id(c): c for c in vars(bt.indicators).values() if isinstance(c, type)}.values():
        p = getattr(cls, "params", None)
        if any(n == "safediv" for n, _ in getattr(p, "_items", ())):
            p._items = tuple((n, True if n == "safediv" else v) for n, v in p._items)
            p.safediv = True


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    if ARGS.safediv:
        if REFERENCE:
            raise SystemExit("--safediv is for the shim's indicators")
        safe_division()
        out["safediv"] = True
    if ARGS.live:
        live_feeds()
        out["live"] = True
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
    BarSource.other_future = ARGS.other_future
    bars = _Bars(Path(ARGS.bars), symbols[0])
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
    prices = Prices(bars, timeframe_for(text), ARGS.max_bars, share_prices=True)
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)
    files = PriceFiles(prices, symbols, run_dir, text)
    files.install()  # [PRICE-FILES]
    settings = settings_files(ARGS.data, given_file, modules)
    sandbox.install(run_dir)
    lay_settings(settings, out)     # [SETTINGS-FILES]
    finder = install_missing_finder(ARGS.file)
    out["repo_modules"] = add_repo_modules(modules, finder)
    out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
    oneprocess.install()
    oneprocess.fill_argparse(known_value(prices, symbols[0], chart_tf or prices.tf), symbols[0], chart_tf or prices.tf)
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    captured = []
    real_run = bt.Cerebro.run

    def capture(self, *args, **kwargs):
        captured.append((self, kwargs))
        raise _Captured()

    bt.Cerebro.run = capture
    real_opt = bt.Cerebro.optstrategy

    def first_combos(self, strategy, *args, **kwargs):
        def first(v):
            if isinstance(v, (str, bytes)) or not hasattr(v, "__iter__"):
                return v
            return tuple(itertools.islice(iter(v), 1))

        keys = list(kwargs)
        cut = {k: first(v) for k, v in kwargs.items()}
        if keys:
            last = kwargs[keys[-1]]
            if not isinstance(last, (str, bytes)) and hasattr(last, "__iter__"):
                cut[keys[-1]] = tuple(itertools.islice(iter(last), ARGS.max_opt))
        return real_opt(self, strategy, *[first(a) for a in args], **cut)

    bt.Cerebro.optstrategy = first_combos
    mover = Mover(text, *prices.window(symbols[0]))  # [AUTHOR-DATES]
    if mover.report:
        out["dates_moved"] = mover.report
    spec = source_spec("__main__", ARGS.file, mover)
    mod = importlib.util.module_from_spec(spec)
    if relative_levels(text):   # [RELATIVE-IMPORTS]
        mod.__package__ = own_package(modules, relative_levels(text))
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod  # pickle, dataclasses and `import __main__` see the file, not the worker
    try:
        seed_draws()  # [SEEDED-DRAWS]
        surroundings.prepare(mod, "backtrader", finder, out, text, *repo_sources(modules))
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
        bt.Cerebro.run = real_run
        bt.Cerebro.optstrategy = real_opt
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    out["classes_found"] = [c.__name__ for c in classes]
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    out["symbols"] = symbols[:3]
    if ARGS.rest:   # [LEFT-OUT]
        used = [entry[0] for combo in captured[0][0].strats for entry in combo] if captured else None
        left = left_out(mod, bt.Strategy, ARGS.max_classes, calls=ENTERS, used=used)
        out["mode"] = "rest"
        out["results"] = own_runs(left, feed_class(mod), bars, symbols, ARGS.trades, mod, chart_tf)
    elif captured:
        cerebro, kwargs = captured[0]
        out["mode"] = "captured"
        if not cerebro.datas:   # the script found none of its data files (a folder it globs is not here)
            cerebro.adddata(new_feed(feed_class(mod), chart_tf), name=symbols[0])
            out["datas_added"] = 1
        out["results"] = run_cerebro(cerebro, Feeder(bars, symbols, ARGS.max_bars, prices.handed), "captured", kwargs,
                                     ARGS.trades)
        start = out["results"][0].get("start_value") if silent(out["results"]) else None
        if start and isinstance(cerebro.broker, bt.brokers.BackBroker):     # [SILENT-RUN]
            cerebro.broker.setcash(max(start, BIG_CASH))
            for names in (symbols, livelier(symbols)):
                again = run_cerebro(cerebro, Feeder(bars, names, ARGS.max_bars, prices.handed), "captured", kwargs, ARGS.trades)
                if not silent(again) and all(r["status"] == "ok" for r in again):
                    for r in again:
                        r["silent_with"] = {"feeds": len(cerebro.datas), "cash": start, "market": symbols[0]}
                    out["results"] = again
                    break
    failed = "driven" in out and not any(r.get("trades") for r in out.get("results") or [])
    if classes and (not captured or failed) and not ARGS.rest:
        alone = own_runs(classes[:ARGS.max_classes], feed_class(mod), bars, symbols, ARGS.trades, mod, chart_tf)
        if not captured or any(r.get("trades") for r in alone):   # a driven run without a trade gives way to one with
            if captured:
                out["driven_results"] = [{k: v for k, v in r.items() if not k.startswith("_") and k not in (
                    "trade_list", "open_list")} for r in out["results"]]
            out["mode"] = "own"
            out["results"] = alone
    if files.answered:
        out["price_files"] = files.answered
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
    ap.add_argument("--live", action="store_true")  # [LIVE-FEED] the data say they are live
    ap.add_argument("--rest", action="store_true")  # [LEFT-OUT] only what a normal run leaves out
    ap.add_argument("--max-bars", type=int, default=20000)
    ap.add_argument("--max-opt", type=int, default=4)
    ap.add_argument("--max-driven", type=int, default=8)
    ap.add_argument("--safediv", action="store_true")       # [SAFE-DIVISION]
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)  # folder of repository module folders, one per corpus file stem
    ap.add_argument("--data", default=None)  # [SETTINGS-FILES] the repositories' settings files (runner_common.settings_files)
    ap.add_argument("--charts", default=None)   # [OWN-CHART] csv stem;symbol;timeframe
    ap.add_argument("--libs", default=None)  # folder of extra library packages (runner_common.add_libs)
    ap.add_argument("--other-future", type=int, default=None)  # [OTHER-FUTURE] epoch seconds (bars.py)
    ARGS = ap.parse_args()
    main()
