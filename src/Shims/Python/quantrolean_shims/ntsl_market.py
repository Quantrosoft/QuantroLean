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
"""ntsl_market.py: the bars a script of NTSL runs on, their clock, and the orders of a run as Profit's backtest fills them.

Rules of the orders (the maker's public manual, chapters Backtesting and Execution Rules):
- The code runs at the close of a bar; its orders are good for the next bar alone. An order not sent again is gone.
- A market order is filled at the next bar's open. Prices walk through a bar open, low, high, close when it closes up and open, high, low,
  close when it closes down; a stop or a limit is filled where that way meets it, past it only at an opening gap. A stop with a limit that
  opens beyond the limit waits for the limit.
- [MINUTE-WAY] Not the maker's: with the minutes at hand (Market.minutes_of, run_ntsl.py --minute-way) prices walk through them, each minute in
  the order above, instead of through the whole bar. On the bar alone a breakout runs straight on to the high of a bar that closes up: a
  stop a few points behind the entry is hardly ever met and a target of a tick nearly always. 1152 trades of a script on 5-minute bars of
  NAS100, 88 % of them won, 1140 closed inside the bar of their entry, were such a case.
- [LEAVING] An order against the position only closes it, whatever its name; SellToCover... without a long position and BuyToCover...
  without a short one are nothing. Several of them are one group: the position closes once.
- [RUN-AGAIN] After an entry the code runs once more on the bar that sent it; of what it orders then, only what leaves the position counts,
  for the rest of the bar.
- Orders at market of both sides in one run cancel each other; ClosePosition, CancelPendingOrders and ReversePosition take back what the
  run ordered before them.
- [ONE-SIZE] The largest position is the largest size one entry order asked for (one lot where the script names none).

[BY-SIDE] AgressionVolBuy, AgressionVolSell, AgressionVolBalance and Trades are the contracts bought and sold at market inside the bar and
the number of its trades. Price bars do not hold them: Market.sides_of takes them minute by minute from a feed of trades (run_ntsl.py --sides).

[BRAZIL] The scripts are written for the exchange of Sao Paulo: hours are its hours (09:00 to 18:25), prices those of the index future WIN
(some 100000 points, 5 a tick, 0.20 a point) or of the dollar future WDO (some 5000 points, 0.5 a tick, 10.00 a point). A market is shown to
the script at such a level (its prices times one constant), so that a stop of 200 points is what its author meant; trades are given back in
the market's own prices."""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

from .ntsl_studies import OVER, STUDIES, ratios, shifted

ZONE = "America/Sao_Paulo"
FAR = 100       # bars before the first one of a run: a constant in brackets up to this needs no look at the beginning
LEVELS = {"win": (100000.0, 5.0, 0.2), "wdo": (5000.0, 0.5, 10.0), "own": (None, 0.0, 1.0)}      # level, tick, money a point


class Endless(Exception):
    pass


class Late(Exception):
    """the time of the run is used up"""


class NoSides(Exception):
    pass


class Market:
    """bars of one market and timeframe, seen with the exchange's clock"""

    def __init__(self, name, minutes, t, o, h, lo, c, v, begin, level="win", hours=None):
        at = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True)).tz_convert(ZONE).tz_localize(None)       # until 2019 a summer day began at 01:00: no midnight to go back to
        clock = np.asarray(at.hour * 100 + at.minute)
        if hours and minutes < 1440:
            keep = (clock >= hours[0]) & (clock < hours[1]) & np.asarray(at.dayofweek < 5)
            t, o, h, lo, c, v, at, clock = t[keep], o[keep], h[keep], lo[keep], c[keep], v[keep], at[keep], clock[keep]
        self.name, self.minutes, self.t = name, minutes, t
        self.begin = max(int(np.searchsorted(t, begin)), min(600 if minutes < 1440 else FAR, len(t) - 1))
        height, self.tick, self.money = LEVELS[level]
        self.scale = height / float(o[self.begin]) if height else 1.0
        self.tick = self.tick or 10.0 ** (math.floor(math.log10(float(o[self.begin]))) - 4)
        self.nO, self.nH, self.nL, self.nC = (x * self.scale for x in (o, h, lo, c))
        self.nQ, self.nV = v.astype(float), v * self.nC
        for k in "OHLCQV":
            setattr(self, k, getattr(self, "n" + k).tolist())
        date = at.normalize()
        self.day_number = np.asarray(pd.factorize(date)[0])
        monday = date - pd.to_timedelta(at.dayofweek, unit="D")
        self.week, self.month = np.asarray(pd.factorize(monday)[0]), np.asarray(at.year * 12 + at.month)
        ends = at + pd.Timedelta(minutes=minutes)
        self.TIME, self.DATE = clock.tolist(), np.asarray((at.year - 1900) * 10000 + at.month * 100 + at.day).tolist()
        self.ENDS, self.BAR = np.asarray(ends.hour * 100 + ends.minute).tolist(), list(range(len(t)))
        first = np.r_[True, np.diff(self.day_number) != 0]
        self.COUNT = (np.arange(len(t)) - np.maximum.accumulate(np.where(first, np.arange(len(t)), 0)) + 1).tolist()
        self.periods = {}
        self.fine = self.sides = None

    def minutes_of(self, t, o, h, lo, c):
        """[MINUTE-WAY] the minutes of the market (its own prices); a bar whose minutes do not reach its high and low is walked as a whole (a feed's
        day may be cut some minutes from 17:00: another open and close, the same high and low)"""
        bars = np.asarray(self.t)
        if self.minutes < 1440:
            spans = [(bars, bars + self.minutes * 60)]
        else:           # a day of the feed: from 17:00 to 17:00 in New York, stamped with its date, or the day of UTC
            day = pd.DatetimeIndex(pd.to_datetime(bars, unit="s")).normalize()
            ends = [(day + pd.Timedelta(hours=x)).tz_localize("America/New_York").tz_convert("UTC").as_unit("s").asi8 for x in (-7, 17)]
            spans = [(ends[0], ends[1]), (bars, bars + 86400)]
        first, last = np.zeros(len(bars), np.int64), np.zeros(len(bars), np.int64)
        for begins, ends in spans:
            a, z = np.searchsorted(t, begins), np.searchsorted(t, ends)
            i = np.flatnonzero((z > a) & (last == 0))
            if not len(i):
                continue
            at = np.empty(2 * len(i), np.int64)
            at[0::2], at[1::2] = a[i], np.minimum(z[i], len(t) - 1)
            top, low = np.maximum.reduceat(h, at)[0::2], np.minimum.reduceat(lo, at)[0::2]
            tail = z[i] == len(t)           # reduceat leaves the last minute of all out
            top[tail], low[tail] = np.maximum(top[tail], h[-1]), np.minimum(low[tail], lo[-1])
            made = [np.isclose(x * self.scale, y[i], rtol=1e-6, atol=0) for x, y in ((top, self.nH), (low, self.nL))]
            i = i[np.logical_and.reduce(made)]
            first[i], last[i] = a[i], z[i]
        self.fine = (first.tolist(), last.tolist(), o, h, lo, c)
        return float((last > 0).mean()) if len(bars) else 0.0

    def sides_of(self, t, **given):
        """[BY-SIDE] per minute what was bought and sold at market and the number of trades (buy, sell, trades); the share of the bars with any"""
        a = np.searchsorted(t, np.asarray(self.t))
        z = np.searchsorted(t, np.asarray(self.t) + self.minutes * 60)
        self.sides = {k: (lambda s: s[z] - s[a])(np.r_[0.0, np.cumsum(np.asarray(x, float))]) for k, x in given.items()}
        return float((z > a).mean()) if len(a) else 0.0

    def side(self, kind):
        if self.sides is None:
            raise NoSides("the trades by side are not in price bars")
        return self.sides[kind]

    def way(self, i):
        """open, high, low and close of the minutes of bar i, of the bar itself where they are not at hand"""
        if self.fine and self.fine[1][i]:
            a, z = self.fine[0][i], self.fine[1][i]
            return [x[a:z] * self.scale for x in self.fine[2:]]
        return [np.array([x[i]]) for x in (self.nO, self.nH, self.nL, self.nC)]

    def groups(self, period):
        """per day, week or month: open, high, low, close, volume; the running high, low and volume of the bar's own"""
        if period not in self.periods:
            g = {"d": self.day_number, "w": self.week, "m": self.month}[period]
            n = np.asarray(pd.factorize(g)[0])
            f = pd.DataFrame({"g": n, "O": self.nO, "H": self.nH, "L": self.nL, "C": self.nC, "V": self.nV})
            whole = f.groupby("g").agg({"O": "first", "H": "max", "L": "min", "C": "last", "V": "sum"})
            by = f.groupby("g")
            now = {"H": by["H"].cummax().to_numpy(), "L": by["L"].cummin().to_numpy(), "V": by["V"].cumsum().to_numpy(), "C": self.nC}
            self.periods[period] = (n.tolist(), {k: whole[k].tolist() for k in "OHLCV"}, {k: x.tolist() for k, x in now.items()})
        return self.periods[period]

    def of_day(self, kind, back):
        """the open, high, low or close of the day `back` days before the bar's, for all bars"""
        n = np.asarray(self.groups("d")[0])
        whole = np.asarray(self.groups("d")[1][kind])
        return np.where(n - back >= 0, whole[np.maximum(n - back, 0)], 0.0)


class Order:
    """kind 0 at market, 1 limit, 2 stop, 9 turn round; leaves: it was sent to close the position; open: a stop that was reached beyond its limit"""
    __slots__ = ("side", "kind", "stop", "limit", "size", "leaves", "open")

    def __init__(self, side, kind, stop=None, limit=None, size=None, leaves=False):
        self.side, self.kind, self.stop, self.limit, self.size, self.leaves, self.open = side, kind, stop, limit, size, leaves, False


class Machine:
    """one run of one script on one market"""

    def __init__(self, unit, m: Market, late=None):
        self.m, self.late, self.minutes, self.tick = m, late or (lambda: False), m.minutes, m.tick
        self.pos, self.price, self.new, self.most, self.leaving = 0, 0.0, [], 0, False
        self.fills, self.states, self.closed, self.sent, self.now = [], {}, [], 0, 0
        self.day_closed, self.day_seen = 0.0, -1
        self.cache, self.series = {}, {}
        self.names = {"M": self, "SIZE": len(m.t), "LAST": len(m.t) - 1, "math": math, "Endless": Endless, "Array": Array, "ratio": ratio, "ratios": ratios, "shifted": shifted, "root": root, "power": power,
                      "logarithm": logarithm, "half": half, "sign": sign, "whole": whole, "past": past, "quotient": quotient, "rest": rest, "hand": hand, "to_minutes": to_minutes, "from_minutes": from_minutes, "weekday": weekday,
                      "add_days": add_days, "el_date": el_date, **{k: getattr(m, k) for k in ("O", "H", "L", "C", "V", "Q", "nO", "nH", "nL", "nC", "nV", "nQ", "TIME", "DATE", "ENDS", "BAR", "COUNT")}}
        self.names["__name__"] = "quantrolean_shims.ntsl_run"
        exec(compile(unit.source, "<ntsl>", "exec"), self.names)

    # -- the indicators ----------------------------------------------------------------------------------------------------------
    def study(self, name, line, args):
        k = (name, line, args)
        x = self.cache.get(k)
        if x is None:
            x = self.cache[k] = self.study_now(name, line, args).tolist()
            if len(self.cache) > 4000:
                raise Endless("an indicator is asked for with ever new numbers")
        return x

    def study_now(self, name, line, args):
        return np.asarray(STUDIES[name](self.m, line, *args), float)

    def over(self, name, n, site, values, series):
        k = (site, n, values)
        x = self.cache.get(k)
        if x is None:
            x = self.cache[k] = self.over_now(name, n, series(*values)).tolist()
            if len(self.cache) > 4000:
                raise Endless("an indicator is asked for with ever new numbers")
        return x

    def over_now(self, name, n, x):
        x = np.asarray(x, float)
        return OVER[name](x if x.ndim else np.full(len(self.m.t), float(x)), n)

    def carried(self, name, n, site, at, i):
        """a function of a variable of the script, whose past the machine keeps"""
        n = max(int(n), 1)
        if name in ("mediaexp", "xaverage"):
            a, box = 2.0 / (n + 1), self.series.get((site, n))
            if box is None:
                box = self.series[(site, n)] = [max(i - 5 * n, 0), []]
                box[1].append(float(at(box[0])))
            first, x = box
            del x[max(i - first, 1):]
            for j in range(first + len(x), i + 1):
                x.append(x[-1] + a * (float(at(j)) - x[-1]))
            return x[i - first] if i >= first else 0.0
        x = [float(at(j)) for j in range(i, max(i - n, -1), -1)]
        if name == "media":
            return sum(x) / n
        if name == "summation":
            return sum(x)
        if name == "highest":
            return max(x)
        if name == "lowest":
            return min(x)
        if name == "highestbar":
            return x.index(max(x))
        if name == "lowestbar":
            return x.index(min(x))
        if name == "waverage":
            return sum(v * (n - k) for k, v in enumerate(x)) / (n * (n + 1) / 2)
        mid = sum(x) / len(x)
        return (sum((v - mid) ** 2 for v in x) / len(x)) ** 0.5

    def day(self, period, kind, back, i):
        back = int(back)
        n, whole, now = self.m.groups(period)
        k = n[i] - back
        if k < 0:
            return 0.0
        return whole["O"][k] if kind == "O" else now[kind][i] if back == 0 else whole[kind][k]

    # -- what the script asks about its position ---------------------------------------------------------------------------------
    def was(self, name, i):
        pos, price = self.states.get(i, (0, 0.0))
        return {"buyposition": max(pos, 0), "sellposition": max(-pos, 0), "position": pos, "positionqty": pos, "buypositionqty": max(pos, 0), "sellpositionqty": max(-pos, 0), "hasposition": pos != 0,
                "isbought": pos > 0, "issold": pos < 0, "buyprice": price if pos > 0 else 0.0, "sellprice": price if pos < 0 else 0.0, "price": price if pos else 0.0}[name]

    def open_result(self):
        return self.pos * (self.m.C[self.now] - self.price) * self.m.money if self.pos else 0.0

    def daily_result(self, with_open=True):
        return (self.day_closed if self.day_seen == self.m.day_number[self.now] else 0.0) + (self.open_result() if with_open else 0.0)

    def total_result(self, with_open=True):
        return sum(self.closed) + (self.open_result() if with_open else 0.0)

    def last_result(self):
        return self.closed[-1] if self.closed else 0.0

    def mean_result(self):
        return sum(self.closed) / len(self.closed) if self.closed else 0.0

    # -- orders of the script ----------------------------------------------------------------------------------------------------
    def order(self, side, kind, stop, limit, size):
        if side == "sell" and self.pos <= 0 or side == "cover" and self.pos >= 0:
            return
        buys = side in ("buy", "cover")
        out = side in ("sell", "cover") or (self.pos < 0 if buys else self.pos > 0)
        if self.leaving and not out:
            return
        size = None if size is None else abs(int(size))
        if size == 0:
            return
        if not out:
            self.most = max(self.most, size or 1)
            if abs(self.pos) >= self.most:
                return
        for x in (stop, limit):
            if x is not None and not (math.isfinite(x) and x > 0):
                return
        self.new.append(Order("buy" if buys else "sell", kind, stop, limit, size, out))

    def send(self, side, kind, size, limit, stop):
        self.order("buy" if int(side) == 1 else "short", int(kind), stop if int(kind) == 2 else None, limit if int(kind) else None, size)

    def cancel(self):
        self.new.clear()

    def close_position(self):
        self.new.clear()
        if self.pos:
            self.new.append(Order("sell" if self.pos > 0 else "buy", 0, leaves=True))

    def reverse(self):
        self.new.clear()
        if self.pos and not self.leaving:
            self.new.append(Order("sell" if self.pos > 0 else "buy", 9))

    # -- the run -----------------------------------------------------------------------------------------------------------------
    def run(self):
        first, flow, n = self.names.get("first"), self.names["flow"], len(self.m.t)
        begin = self.m.begin
        if first:
            first(begin)
        for i in range(begin, n):
            if self.new:
                self.trade(i, flow)
            self.now = i
            flow(i)
            if self.pos:
                self.states[i] = (self.pos, self.price)
            if not i & 1023 and self.late():
                self.now = i
                raise Late()

    def again(self, i, flow):
        """[RUN-AGAIN] on bar i, after an entry: its orders to leave"""
        keep, self.new, self.leaving, self.now = self.new, [], True, i
        flow(i)
        out, self.new, self.leaving = self.new, keep, False
        return out

    def trade(self, i, flow):
        m = self.m
        orders, self.new = self.new, []
        o, h, lo, c = m.O[i], m.H[i], m.L[i], m.C[i]
        market = {x.side for x in orders if x.kind == 0}
        if len(market) == 2:
            orders = [x for x in orders if x.kind]
        self.sent += len(orders)
        # at the open
        for x in [x for x in orders if x.kind in (0, 9)]:
            if x in orders:
                orders = self.fill(x, o, i, [y for y in orders if y is not x], flow)
        if m.fine is None:
            if orders:
                self.walk(o, h, lo, c, i, orders, flow)
            return
        way, j = None, 0
        while orders:
            up, down = self.reach(orders)
            if h < up and lo > down:
                return
            if way is None:
                way = m.way(i)
            hit = np.flatnonzero((way[1][j:] >= up) | (way[2][j:] <= down))
            if not len(hit):
                return
            j += int(hit[0])
            orders = self.walk(*(float(x[j]) for x in way), i, orders, flow)
            j += 1

    @staticmethod
    def reach(orders):
        """the prices between which none of the orders is filled"""
        up, down = math.inf, -math.inf
        for x in orders:
            buys = x.side == "buy"
            if x.kind == 0:
                return -math.inf, math.inf
            if x.kind == 2 and not x.open:
                up, down = (min(up, x.stop), down) if buys else (up, max(down, x.stop))
            else:
                up, down = (up, max(down, x.limit)) if buys else (min(up, x.limit), down)
        return up, down

    def walk(self, o, h, lo, c, i, orders, flow) -> list:
        """the way of the prices through one bar (or one of its minutes); returns the orders that still stand after it"""
        at = o
        for to in ((lo, h, c) if c >= o else (h, lo, c)):
            for _ in range(50):
                best = None
                for x in orders:
                    p = self.meets(x, at, to)
                    if p is not None and (best is None or abs(p - at) < abs(best[0] - at)):
                        best = (p, x)
                if best is None:
                    break
                at = best[0]
                orders = self.fill(best[1], at, i, [y for y in orders if y is not best[1]], flow)
                if not orders:
                    return orders
            at = to
        return orders

    @staticmethod
    def meets(x, a, b):
        """the price at which the order is filled on the way from a to b, None if it is not"""
        buys = x.side == "buy"
        if x.kind == 0:
            return a
        if x.kind == 2 and not x.open:
            if (a >= x.stop) if buys else (a <= x.stop):
                p = a
            elif (b >= x.stop) if buys else (b <= x.stop):
                p = x.stop
            else:
                return None
            if x.limit is None or ((p <= x.limit) if buys else (p >= x.limit)):
                return p
            x.open = True       # beyond its limit: it waits for the limit from here on
            a = p
        if (a <= x.limit) if buys else (a >= x.limit):
            return a
        return x.limit if ((b <= x.limit) if buys else (b >= x.limit)) else None

    def fill(self, x, price, i, orders, flow) -> list:
        """book one order; returns the orders that stand after it"""
        way = 1 if x.side == "buy" else -1
        out = self.pos * way < 0
        size = abs(self.pos) if out else self.most - abs(self.pos)
        if x.size is not None:
            size = min(size, x.size)
        elif not out:
            size = min(size, 1)
        if x.kind == 9:
            size = 2 * abs(self.pos)
        if size <= 0:
            return orders
        self.book(way * size, price, i)
        stand = [y for y in orders if not y.leaves]
        if out and x.kind != 9:
            return orders if self.pos else stand
        more = self.again(i - 1, flow)
        self.sent += len(more)
        if any(y.kind == 0 for y in more):
            self.book(-self.pos, price, i)
            return stand
        return stand + more

    def book(self, q, price, i):
        m, was = self.m, self.pos
        if was * q < 0:
            part = min(abs(q), abs(was))
            gain = (1 if was > 0 else -1) * part * (price - self.price) * m.money
            self.closed.append(gain)
            if self.day_seen != m.day_number[i]:
                self.day_seen, self.day_closed = m.day_number[i], 0.0
            self.day_closed += gain
        self.pos += q
        if was * self.pos <= 0:
            self.price = price if self.pos else 0.0
        elif abs(self.pos) > abs(was):
            self.price = (self.price * abs(was) + price * abs(q)) / abs(self.pos)
        self.fills.append((i, q, price))


class Array:
    """array[a..b] of the language: an index outside it reads zero"""

    def __init__(self, a, b, zero):
        self.a, self.x, self.zero = int(a), [zero] * max(int(b) - int(a) + 1, 1), zero

    def __getitem__(self, k):
        k = int(k) - self.a
        return self.x[k] if 0 <= k < len(self.x) else self.zero

    def __setitem__(self, k, v):
        k = int(k) - self.a
        if 0 <= k < len(self.x):
            self.x[k] = v


def ratio(a, b):
    return a / b if b else 0.0


def root(x):
    return math.sqrt(x) if x > 0 else 0.0


def power(a, b):
    try:
        x = float(a) ** float(b)
        return x if isinstance(x, float) else 0.0
    except (OverflowError, ZeroDivisionError):
        return 0.0


def logarithm(x):
    return math.log(x) if x > 0 else 0.0


def half(x):
    return math.floor(abs(x) + 0.5) * (1 if x >= 0 else -1)


def sign(x):
    return (x > 0) - (x < 0)


def whole(x):
    return int(x) if x == x and abs(x) != math.inf else 0


def past(k, i):
    """an offset of brackets: never before the first bar nor after the bar itself"""
    return min(max(int(k), 0), i)


def quotient(a, b):
    return int(a / b) if b else 0


def rest(a, b):
    return math.fmod(a, b) if b else 0


def hand(script, function, to):
    """the values a function hands back to variables of the script"""
    for x, where, at in to:
        if at is None:
            script[where] = function[x]
        else:
            script[where][at] = function[x]


def to_minutes(t):
    return int(t) // 100 * 60 + int(t) % 100


def from_minutes(x):
    x = int(x) % 1440
    return x // 60 * 100 + x % 60


def as_date(d):
    d = int(d)
    return dt.date(1900 + d // 10000, d // 100 % 100, d % 100)


def weekday(d):
    return as_date(d).isoweekday() % 7


def add_days(d, n):
    x = as_date(d) + dt.timedelta(days=int(n))
    return (x.year - 1900) * 10000 + x.month * 100 + x.day


def el_date(m, d, y):
    y = int(y)
    return ((y - 1900 if y > 1900 else y + 100 if y < 100 else y)) * 10000 + int(m) * 100 + int(d)


def fall(m: Market, fills) -> float:
    """[EQUITY-DD] the largest fall of the run's equity at the bars' worst prices, in the market's own points"""
    n = len(m.t)
    pos, cash = np.zeros(n), np.zeros(n)
    for i, q, p in fills:
        pos[i] += q
        cash[i] -= q * p
    pos, cash = np.cumsum(pos), np.cumsum(cash)
    worst, best = cash + np.where(pos > 0, pos * m.nL, pos * m.nH), cash + np.where(pos > 0, pos * m.nH, pos * m.nL)
    top = np.maximum.accumulate(np.maximum(best, 0.0))
    return float(np.max(top - np.minimum(worst, cash + pos * m.nC))) / m.scale
