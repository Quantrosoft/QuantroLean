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
"""minutebook.py: an account whose orders are filled on bars of one minute, for programs that are called at the close of a candle

Feed holds a market's bars, Book the money, the units and the orders. A handler is called at the moment its candle closes; a market order it
sends is filled at the open of the next minute [NEXT-OPEN], and an order that waits is looked for in the minutes between two calls:
- "touch" (stop, take profit): the price it waits for is on one side of the market when it is sent; filled there, or at the open beyond it;
- "limit": filled at its price or at a better open; - "trail": a touch whose price follows the best minute before by a share of it.
- [WAKES-UP] A trail with a price to wake up at (awake) waits until the best price has reached it, and may follow by points instead of a share.
- [AND-THEN] What an order wants to have done after its fill (then) is done before the next one is looked for.
- [WORSE-FIRST] Two that could be filled in the same minute: the one that gets less comes first, and one of a group cancels the others.
Nothing here costs anything: spreads, commissions and swaps are added by who reads the trades. Without short=True nothing is sold that is not
there, and without credit nothing is bought that the money does not pay for (one per cent more is let through: the price moves until the fill)."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from quantrolean_shims.bars import BASE_TF_S, BarSource, tf_seconds

FAR = float("inf")


def name_of(seconds: int) -> str:
    """the timeframe of so many seconds, at least one minute"""
    s = max(int(seconds), 60)
    return f"{s // 86400}d" if s % 86400 == 0 else f"{s // 3600}h" if s % 3600 == 0 else f"{s // 60}m"


class Candles:
    def __init__(self, frame: pd.DataFrame, seconds: int):
        self.t = pd.DatetimeIndex(frame["date"]).tz_localize(None).as_unit("s").asi8
        self.end = self.t + seconds
        self.o, self.h, self.l, self.c, self.v = (frame[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))

    def closed(self, moment) -> int:
        """how many of them are over"""
        return int(np.searchsorted(self.end, int(moment), "right"))


class Feed:
    """the bars of one market"""
    def __init__(self, source: BarSource, market: str):
        self.source, self.market, self.kept = source, market, {}
        self.fine = self.candles(next(s for tf, s in BASE_TF_S.items() if (source.folder / f"{market}_{tf}.npz").exists()))     # the finest there is

    def candles(self, seconds: int) -> Candles:
        if seconds not in self.kept:
            tf = name_of(seconds)
            self.kept[seconds] = Candles(self.source.frame(self.market, tf), tf_seconds(tf))
        return self.kept[seconds]


class Order:
    def __init__(self, number, name, market, units, kind, price=None, trail=None, group=None, made=0.0):
        self.number, self.name, self.market, self.units, self.kind, self.price = number, name, market, units, kind, price
        self.trail, self.group, self.made, self.up = trail, group, made, True
        self.best = None                # of a trail: the best price so far
        self.awake = self.points = self.then = None             # [WAKES-UP], [AND-THEN]
        self.begins = 0                 # a trail sees no minute before this one
        self.status, self.filled_at, self.filled, self.why = "waiting", None, None, ""


class Book:
    def __init__(self, feeds, money: float, short=False, credit=False):
        self.feeds, self.start, self.cash, self.short, self.credit = feeds, money, money, short, credit      # feeds: market -> Feed
        self.units: dict = {}
        self.names: dict = {}
        self.orders: dict = {}
        self.waiting: list = []
        self.fills: list = []           # [epoch, market, signed units, price, number of the order]
        self.now, self.count = 0.0, itertools.count(1)

    def last(self, market) -> float:
        """the price at this moment: the last close"""
        f = self.feeds(market).fine
        k = f.closed(self.now)
        return float(f.c[k - 1]) if k else float(f.o[0])

    def value(self) -> float:
        return self.cash + sum(u * self.last(m) for m, u in self.units.items() if u)

    def send(self, name, market, units, kind="market", price=None, trail=None, group=None) -> Order:
        o = Order(next(self.count), name, market, float(units), kind, None if price is None else float(price), trail, group, self.now)
        self.orders[o.number] = o
        if not np.isfinite(o.units) or not o.units or o.price is not None and not (np.isfinite(o.price) and o.price > 0):
            o.status, o.why = "refused", "no size or no price"
        elif kind == "market":
            f = self.feeds(market).fine
            k = int(np.searchsorted(f.t, int(self.now), "left"))
            if k >= len(f.t):
                o.status, o.why = "refused", "no more bars"
            else:
                self._fill(o, int(f.t[k]), float(f.o[k]))
        else:
            o.up = o.price >= self.last(market) if kind == "touch" else o.units < 0 if kind == "limit" else o.units > 0
            self.waiting.append(o)
        return o

    def cancel(self, o: Order) -> None:
        if o.status == "waiting":
            o.status = "cancelled"
            self.waiting.remove(o)

    def _fill(self, o: Order, at: int, px: float) -> None:
        have = self.units.get(o.market, 0.0)
        if not self.short and o.units < 0:
            if have <= 0:
                o.status, o.why = "refused", "nothing to sell"
                return
            o.units = -min(-o.units, have)
        if not self.credit and o.units > 0 and have >= 0 and o.units * px > self.cash * 1.01 + 1e-9:
            o.status, o.why = "refused", "not enough money"
            return
        have += o.units
        self.units[o.market] = have if abs(have) > 1e-10 else 0.0
        self.names[o.market] = o.name
        self.cash -= o.units * px
        self.fills.append([at, o.market, o.units, px, o.number])
        o.status, o.filled_at, o.filled = "filled", at, px

    def _hit(self, o: Order, f: Candles, first: int, a: int, z: int) -> tuple:
        """(minute, price) of the first fill of an order in the minutes a to z; those from first on are new since the last call"""
        if o.kind == "trail" and o.awake is not None:
            best = self._best(o, f, first, z)[a - first:-1]
            if o.units < 0:
                line = np.where(best >= o.awake, best - (o.points or best * o.trail), -FAR)
            else:
                line = np.where(best <= o.awake, best + (o.points or best * o.trail), FAR)
        elif o.kind == "trail":
            best = self._best(o, f, first, z)[a - first:-1]
            line = np.maximum(best * (1 - o.trail), o.price) if o.units < 0 else np.minimum(best * (1 + o.trail), o.price)
        else:
            line = np.full(z - a, o.price)
        x = f.h[a:z] >= line if o.up else f.l[a:z] <= line
        i = int(x.argmax()) if len(x) else 0
        if not len(x) or not x[i]:
            return FAR, 0.0
        px, opened = float(line[i]), float(f.o[a + i])
        return a + i, max(px, opened) if o.up else min(px, opened)

    @staticmethod
    def _best(o: Order, f: Candles, a: int, z: int) -> np.ndarray:
        """the best price before each of the minutes a to z, and after the last"""
        if o.units < 0:
            return np.maximum.accumulate(np.r_[o.best or 0.0, np.where(f.t[a:z] >= o.begins, f.h[a:z], 0.0)])
        return np.minimum.accumulate(np.r_[o.best or FAR, np.where(f.t[a:z] >= o.begins, f.l[a:z], FAR)])

    def reach(self, moment: float) -> None:
        """the orders that wait, up to this moment"""
        for market in {o.market for o in self.waiting}:
            f = self.feeds(market).fine
            first, z = int(np.searchsorted(f.t, int(self.now), "left")), int(np.searchsorted(f.end, int(moment), "right"))
            a = first
            while a < z:
                found = [(*self._hit(o, f, first, a, z), o) for o in self.waiting if o.market == market]
                if not found:
                    break
                k, px, o = min(found, key=lambda q: (q[0], q[1] if q[2].units < 0 else -q[1], q[2].number))        # [WORSE-FIRST]
                if k == FAR:
                    break
                self.waiting.remove(o)
                self._fill(o, int(f.t[k]), px)
                if o.group is not None and o.status == "filled":
                    for other in [x for x in self.waiting if x.group == o.group]:
                        self.cancel(other)
                if o.then is not None and o.status == "filled":
                    o.then(o)
                a = k
            for o in self.waiting:
                if o.market == market and o.kind == "trail" and first < z:
                    o.best = float(self._best(o, f, first, z)[-1])
        self.now = moment
