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
"""A simulated exchange or broker for programs that trade through its Python client (exchange_clients.py): prices, orders, positions, money.

Prices are the minutes of the corpus markets (<MARKET>_1m.npz: time, o, h, l, c, v). What a program sees at a moment is the opening price of the
minute the moment lies in; candles are built from whole minutes before it, the candle of the moment holds the minutes since its start and that
opening price, never a later one. Between two moments the account walks the minutes [WALKED].

[SHUT-MARKET] A minute that is over counts whole: after the last one of a session the price is its close, and an order placed then never meets it.
A market whose minutes all lie in the session of the New York exchange trades only then, one that is no coin from Sunday to Friday 17:00 New York;
a market order placed outside waits for the open.
[ONE-NET-POSITION] A market has one position, or one a side where a program asks for it (hedge mode). A spot account sells only what it holds.
[FILLS] A market order fills at the price of its moment, or at the first price of the next session where the market is shut. A limit order fills
at its price or at an opening beyond it, a stop likewise; where one minute reaches a stop and a target of the same position, the stop counts. A target
whose entry filled within a minute does not count in that minute.
[BIG-ACCOUNT] An account that has not traded yet and is too small for what a program orders becomes a hundred times as large, as often as it takes
(`first`): the author's own account was larger, and the volume is his choice.
Not in the results: fees, funding, interest and the spread; the prices have one side."""
from __future__ import annotations

import copy
import datetime as dt
import math
import re
import zoneinfo
from pathlib import Path

import numpy as np
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr, USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday,
                                    sunday_to_monday)

from .bars import market_name

COINS = ("BTC", "ETH", "SOL", "XRP", "LTC", "BCH", "AVAX", "DOGE", "DOT", "ADA", "LINK", "BNB")
MONEY = ("USDT", "USDC", "BUSD", "FDUSD", "TUSD", "USD", "DAI", "EUR", "GBP", "KRW", "INR", "JPY", "BTC", "ETH", "BNB", "TRY", "BRL", "AUD", "CAD", "CHF")
LISTED_SHARES = ("AAPL", "AMD", "AMZN", "COIN", "CRCL", "GOOGL", "HOOD", "INTC", "META", "MSFT", "MSTR", "NFLX", "NVDA", "PLTR", "QQQ", "SPY", "TSLA")       # that coin exchanges list too
OTHER_COINS = {"XBT": "BTC", "XXBT": "BTC", "XETH": "ETH", "WBTC": "BTC", "WETH": "ETH", "XDG": "DOGE"}
SHUT = 600      # a market without a price for so many seconds is shut
WEEK, MONTH = 604800, 2592000
NEW_YORK = zoneinfo.ZoneInfo("America/New_York")


def _turns() -> tuple:
    """(the hours at which New York's clock changes, its seconds from UTC since each)"""
    hours = np.arange(1_104_537_600, 1_956_528_000, 3600)       # 2005 to 2031
    days = np.array([dt.datetime.fromtimestamp(int(t), NEW_YORK).utcoffset().total_seconds() for t in hours[::24]], dtype=np.int64)
    at, east = [0], [int(days[0])]
    for k in np.flatnonzero(np.diff(days)):
        for t in hours[24 * k:24 * k + 25]:
            now = int(dt.datetime.fromtimestamp(int(t), NEW_YORK).utcoffset().total_seconds())
            if now != east[-1]:
                at.append(int(t))
                east.append(now)
    return np.array(at), np.array(east)


def new_york(t) -> np.ndarray:
    """New York's wall clock for moments in UTC, both in epoch seconds"""
    if not TURNS:
        TURNS.extend(_turns())
    return t + TURNS[1][np.searchsorted(TURNS[0], t, side="right") - 1]


TURNS: list = []


class Market:
    """the minutes of one corpus market"""
    anchor = 0      # where in the UTC day its candles begin to be counted from, in seconds
    paused = np.zeros(1, np.int64)      # seconds of a pause at noon its candles are not counted over, for each minute

    def __init__(self, folders, name: str, begin: float, end: float, lead: int = 500, unit: float = 1.0):
        parts, last = [], -1
        for folder in folders:      # the older first
            p = Path(folder) / f"{name}_1m.npz"
            if p.exists():
                with np.load(p) as z:
                    t = z["time"].astype(np.int64)
                    a, b = max(np.searchsorted(t, begin - lead * 86400), np.searchsorted(t, last, "right")), np.searchsorted(t, end)
                    if b > a:
                        parts.append([t[a:b]] + [z[k][a:b].astype(float) for k in ("o", "h", "l", "c", "v")])
                        last = t[b - 1]
        if not parts or last < begin:       # one whose last price came before the run trades no more
            raise FileNotFoundError(f"no minutes of {name}")
        self.name, self.unit, self.coin = name, unit, any(name == c + "USD" for c in COINS)
        self.t, self.o, self.h, self.l, self.c, self.v = (np.concatenate(q) for q in zip(*parts))
        if unit != 1.0:
            self.o, self.h, self.l, self.c = (q * unit for q in (self.o, self.h, self.l, self.c))
        if self.coin:
            self.day = self.t // 86400
        else:       # a day of trading ends at 17:00 New York
            self.day = np.maximum.accumulate((new_york(self.t) + 7 * 3600) // 86400)
        self.pair = len(name) == 6 and name[3:] in ("USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD") and not self.coin
        self.quote = name[3:] if self.pair else "USD"
        self.tables: dict = {}
        self.views: dict = {}
        self.i = self.done = -1
        self.over, self.now = False, float(begin)
        wall = self._wall(slice(None, None, max(len(self.t) // 4000, 1)))
        self.share = not self.coin and bool(((wall >= 34200) & (wall < 57600)).all())

    def _wall(self, some=slice(None)) -> np.ndarray:
        """seconds since midnight in New York"""
        return new_york(self.t[some]) % 86400

    def hours(self, begin: int = 34200, end: int = 57600) -> Market:
        """the same market with the minutes of some hours of New York's day only"""
        if self.share or self.coin:
            return self
        if (begin, end) not in self.views:
            v = self.views[(begin, end)] = copy.copy(self)
            wall = self._wall()
            keep = (wall >= begin) & (wall < end)
            for k in ("t", "o", "h", "l", "c", "v", "day"):
                setattr(v, k, getattr(self, k)[keep])
            v.tables, v.views = {}, {}
        v = self.views[(begin, end)]
        v.to(self.now)
        return v

    def to(self, moment: float) -> None:
        self.now = moment
        self.i = int(np.searchsorted(self.t, int(moment), side="right")) - 1
        self.over = self.i >= 0 and moment >= self.t[self.i] + 60

    def trading(self, now: float) -> bool:
        """whether an order meets a price now"""
        if self.i < 0:
            return False
        if self.share:
            s = session(dt.datetime.fromtimestamp(now, NEW_YORK).date())
            return s is not None and s[0] <= now < s[1] and now - self.t[self.i] <= 6 * SHUT
        if not self.coin:
            wall = dt.datetime.fromtimestamp(now, NEW_YORK) + dt.timedelta(hours=7)
            if wall.weekday() > 4:      # from Friday 17:00 to Sunday 17:00
                return False
        return now - self.t[self.i] <= SHUT

    @staticmethod
    def real(t: float) -> float:
        """the moment in the world, for a market whose session a layer has moved"""
        return t

    @property
    def price(self) -> float:
        return float((self.c if self.over else self.o)[max(self.i, 0)])

    @property
    def tick(self) -> float:
        """a step of the price: five digits of it"""
        return 10.0 ** min(math.floor(math.log10(max(self.price, 1e-9))) - 4, -2)

    @property
    def step(self) -> float:
        """a step of the quantity: about a cent's worth"""
        return 10.0 ** min(-math.floor(math.log10(max(self.price, 1e-9))) - 2, 0)

    def table(self, seconds: int) -> tuple:
        """(first minute of each candle, its stamp, open, high, low, close, volume) of whole candles"""
        if seconds not in self.tables:
            if seconds >= MONTH:
                key = self.day.astype("datetime64[D]").astype("datetime64[M]").astype("int64")
            elif seconds >= WEEK:
                key = (self.day + 3) // 7       # from Monday on
            elif seconds >= 86400:
                key = self.day // (seconds // 86400)
            else:
                key = (self.t - self.anchor - self.paused) // max(seconds, 60)
            first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
            last = np.r_[first[1:], len(key)] - 1
            if seconds >= MONTH:
                stamp = key[first].astype("datetime64[M]").astype("datetime64[s]").astype("int64")
            elif seconds >= WEEK:
                stamp = (key[first] * 7 - 3) * 86400
            elif seconds >= 86400:
                stamp = key[first] * (seconds // 86400) * 86400
            else:
                stamp = key[first] * max(seconds, 60) + self.anchor + (self.paused[first] if len(self.paused) > 1 else 0)
            self.tables[seconds] = (first, stamp, self.o[first], np.maximum.reduceat(self.h, first), np.minimum.reduceat(self.l, first), self.c[last], np.add.reduceat(self.v, first))
        return self.tables[seconds]

    def candles(self, seconds: int, count: int | None = None, since: float | None = None, until: float | None = None, whole: bool = False) -> np.ndarray:
        """rows (stamp, open, high, low, close, volume) as they stand at the moment, the candle under way the last unless `whole`"""
        first, stamp, *columns = self.table(seconds)
        now = int(np.searchsorted(first, self.i, side="right")) - 1
        hi = now if whole else now + 1
        if until is not None:
            hi = min(hi, int(np.searchsorted(stamp, math.floor(until), side="right")))
        lo = 0
        if since is not None:
            lo = int(np.searchsorted(stamp, math.ceil(since), side="left"))
            if count:
                hi = min(hi, lo + count)
        elif count:
            lo = hi - count
        lo = max(lo, 0)
        if hi <= lo:
            return np.empty((0, 6))
        out = np.column_stack([stamp[lo:hi].astype(float)] + [c[lo:hi] for c in columns])
        if hi == now + 1:
            a, i, price = int(first[now]), self.i + self.over, self.price
            out[-1, 2] = max(self.h[a:i].max(initial=price), price)
            out[-1, 3] = min(self.l[a:i].min(initial=price), price)
            out[-1, 4], out[-1, 5] = price, self.v[a:i].sum()
        return out


class Refused(Exception):
    """an order the exchange does not take: (reason, words)"""


class Order:
    """one order; `kind`: market, limit, stop, stop_limit, target (a take-profit that fills at the market), target_limit, trail"""

    def __init__(self, number, name, market, side, quantity, kind, now, **more):
        self.id, self.name, self.market, self.side, self.quantity, self.kind, self.created = number, name, market, side, float(quantity), kind, now
        self.price = self.stop = self.trail = self.trail_percent = self.activation = self.extreme = None
        self.reduce = self.whole = False
        self.bucket, self.group, self.parent, self.tag, self.tif, self.expires, self.note = "", None, None, "", "gtc", None, {}
        self.status, self.filled, self.average, self.updated, self.fresh, self.entry = "new", 0.0, 0.0, now, None, None
        self.due = now + 1e-6       # a market order that has to wait fills in the first minute from then on
        self.__dict__.update(more)

    @property
    def open(self) -> bool:
        return self.status in ("new", "held")


class Position:
    def __init__(self, market, bucket, name):
        self.market, self.bucket, self.name, self.quantity, self.average, self.since = market, bucket, name, 0.0, 0.0, 0.0


class ByNumber(list):
    """[BY-NUMBER] the assets of a futures account: the exchange lists a dozen coins, this account holds one kind of money, and
    account["assets"][6] is the author's number of it"""

    def __getitem__(self, i):
        return super().__getitem__(-1 if isinstance(i, int) and i >= len(self) else i)


class Account:
    """the markets, the money, the orders; `cash`: what it starts with, `spot`: it sells only what it holds, `leverage`: otherwise; `unit`: what
    a dollar is in the program's money; `make`: the class of its markets; `zone`: where its days are counted"""
    make, zone = Market, "America/New_York"

    def __init__(self, folders, begin: float, end: float, cash: float = 10_000.0, spot: bool = True, leverage: float = 20.0, others=(), unit: float = 1.0):
        self.folders, self.begin, self.end, self.unit = list(folders), begin, end, unit
        self.available = {p.name[:-7] for f in self.folders for p in Path(f).glob("*_1m.npz")}
        self.cash = self.first = float(cash)
        self.spot, self.leverage = spot, leverage
        self.others = [m for m in others if m in self.available]        # stand in for markets nobody has, one after the other
        self.names: dict = {}
        self.text = ""             # the program
        self.aliases: dict = {}     # what a client calls the markets that go by another name here
        self.markets: dict = {}
        self.shelf: dict = {}       # markets only looked at: their rules, no part of the run
        self.listed: set = set()    # the names they were looked at under
        self.substituted: dict = {}
        self.positions: dict = {}
        self.orders: dict = {}
        self.waiting: dict = {}
        self.fills: list = []       # (order, moment, signed quantity, price, profit)
        self.listeners: list = []   # called with (order, fill or None) whenever an order changes
        self.refusals: dict = {}
        self.asked: dict = {}
        self.now, self.number, self.stopped = float(begin), 1000, False
        self.named, self.shift = frozenset(), 0     # [LAST-SECONDS] (minute of the hour or None, second); the part of an hour its zone is ahead
        self.hedge = False      # whether a market has a position a side, as a program that asks is told

    # ---- markets
    def market(self, name) -> Market | None:
        """the market behind a program's name: BTC/USDT, BTCUSDT, BTC-USD-SWAP, XBTUSD, AAPL, EUR_USD, US.AAPL, NSE:INFY"""
        name = str(name or "")
        if not name:
            return None
        if name not in self.names:
            self.names[name] = self._find(name)
        self.listed.discard(name)
        key = self.names[name]
        if key not in self.markets:
            try:
                m = self.markets[key] = self.make(self.folders, key, self.begin, self.end, unit=self.unit)
            except FileNotFoundError:       # it trades at another time: a market nobody has
                if len(self.available) < 2:
                    raise
                self.available, self.others = self.available - {key}, [o for o in self.others if o != key]
                self.names = {n: k for n, k in self.names.items() if k != key}
                return self.market(name)
            m.to(self.now)
            m.done = m.i + m.over
        return self.markets[key]

    def look(self, name) -> Market:
        """the market behind a name for its rules and its price: a list of all markets uses none of them"""
        name = str(name)
        new = name not in self.names or name in self.listed
        have, self.markets = self.markets, {**self.shelf, **self.markets}
        try:
            m = self.market(name)
        finally:
            self.markets = have
        if new:
            self.listed.add(name)
        key = self.names[name]
        if key not in have:
            self.shelf[key] = m
            m.to(self.now)
        return m

    def _find(self, name: str) -> str:
        if self.aliases.get(name.upper()) in self.available:
            return self.aliases[name.upper()]
        up = re.sub(r"^(NSE|BSE|NFO|NASDAQ|NYSE|KRW|US|SPOT)[:.-]", "", name.upper().split(":")[0] if "/" in name else name.upper())
        up = re.sub(r"[-_ ]?(PERP(ETUAL)?|SWAP|UMCBL|SPBL|P)$", "", up) if re.search(r"[-_ ](PERP|SWAP|UMCBL|SPBL)", up) else up
        base = re.split(r"[/_-]", up)[0] if re.search(r"[/_-]", up) else up
        if base == up:
            bases = [up[:-len(q)] for q in MONEY if up.endswith(q) and len(up) > len(q) + 1]
            base = next((b for b in bases if OTHER_COINS.get(b, b) in COINS), (bases or [up])[0])        # XBTUSD is no price in TUSD
            found = re.fullmatch(r"X?([A-Z]{3,4})(?:Z(?:USD|EUR|GBP|JPY|CAD)|(?:USD[TC]?)M|(?:USDT?)?[FGHJKMNQUVXZ]\d\d)", up)       # Kraken's pairs, KuCoin's and dated contracts
            if found and OTHER_COINS.get(base, base) not in COINS and OTHER_COINS.get(found[1], found[1]) in COINS:
                base = found[1]
        base = OTHER_COINS.get(base, base)
        flat = re.sub(r"[^A-Z0-9]", "", up)
        for n in ((base + "USD",) if base in COINS else ()) + (flat, base):
            if n in self.available:
                if n == base and n.isalpha() and len(n) < 6 and n not in LISTED_SHARES and flat[len(base):] in ("USDT", "USDC", "BUSD", "FDUSD", "TUSD"):       # [SHARE-OR-COIN] ON/USDT is a coin, not the share ON
                    continue
                if base in COINS and re.search(r"(BTC|ETH|BNB|SOL)$", flat[len(base):]):       # a coin priced in a coin: only its price in dollars is here
                    self.substituted[name] = n
                return n
        known = market_name(name, self.available)
        if known in self.available:
            return known
        taken = set(self.names.values())
        self.substituted[name] = next((m for m in self.others if m not in taken), self.others[0] if self.others else sorted(self.available)[0])
        return self.substituted[name]

    def rate(self, m: Market) -> float:
        """dollars for one unit of the money the market is quoted in"""
        if m.quote == "USD":
            return 1.0
        for pair, turn in ((m.quote + "USD", False), ("USD" + m.quote, True)):
            if pair in self.available:
                q = m if pair == m.name else self.market(pair)
                return 1.0 / q.price if turn else q.price
        return 1.0

    def rate_at(self, m: Market, t: float) -> float:
        """the same at a moment that is over"""
        for pair, turn in ((m.quote + "USD", False), ("USD" + m.quote, True)) if m.quote != "USD" else ():
            if pair in self.markets:
                q = self.markets[pair]
                px = float(q.o[max(int(np.searchsorted(q.t, int(t), side="right")) - 1, 0)])
                return 1.0 / px if turn else px
        return 1.0

    # ---- time
    def forward(self, wake: float) -> float:
        """the first moment from `wake` on at which one of the markets in use has a new price"""
        best = None
        for m in self.markets.values():
            k = max(int(np.searchsorted(m.t, math.ceil(wake), side="left")), m.i + 1)
            if k < len(m.t):
                best = float(m.t[k]) if best is None else min(best, float(m.t[k]))
        return math.ceil(wake / 60) * 60.0 if best is None else max(best, wake)

    def last_seconds(self, wake: float) -> float:
        """[LAST-SECONDS] ten seconds and one second before the end of every five minutes with a price: a program that acts at 08:59:50 finds it"""
        t = math.floor(wake / 300) * 300
        t = next(e for e in (t + 290, t + 299, t + 590) if e >= wake)
        if self.named:       # and the seconds the program names, in the minutes it names
            whole = math.floor(wake / 60) * 60
            for start in range(whole, min(math.ceil(t), whole + 3660), 60):
                minute = (start + self.shift) // 60 % 60
                named = [start + s for m, s in self.named if m in (None, minute) and start + s >= wake]
                if named:
                    t = min(t, *named)
                    break
        if not self.markets:        # it waits before it asks for a price
            return float(t)
        for m in self.markets.values():
            k = int(np.searchsorted(m.t, t, side="right")) - 1
            if k >= 0 and t - m.t[k] <= SHUT:
                return float(t)
        return math.inf

    def advance(self, moment: float) -> None:
        self.now = float(moment)
        for m in list(self.markets.values()):
            m.to(moment)
            if m.i + m.over > m.done:
                self._walk(m, max(m.done, 0), m.i + m.over)
                m.done = m.i + m.over
        for o in [o for o in self.waiting.values() if o.kind == "market" and o.status == "new" and o.market.i >= 0 and o.market.t[o.market.i] >= o.due]:
            self._fill(o, float(o.market.t[o.market.i]), o.market.price)
        if any(p.quantity for p in self.positions.values()) and not self.spot and self.equity() <= 0:      # nothing is left
            self.stopped = True
            for p in [p for p in self.positions.values() if p.quantity]:
                o = self._new(p.name, p.market, -1 if p.quantity > 0 else 1, abs(p.quantity), "market", bucket=p.bucket, reduce=True, note={"liquidation": True})
                self._fill(o, self.now, p.market.price)

    def trades(self, m: Market) -> bool:
        return m.trading(self.now)

    def _walk(self, m: Market, a: int, b: int) -> None:
        """[WALKED] what the prices of the minutes a to b - 1 reach"""
        mine = [o for o in self.waiting.values() if o.market is m]
        if not mine:
            return
        high, low = float(m.h[a:b].max()), float(m.l[a:b].min())
        if not any(o.kind in ("trail", "market") or o.expires or self._reached(o, low, high) for o in mine):
            return
        for k in range(a, b):
            self._minute(m, float(m.t[k]), float(m.o[k]), float(m.h[k]), float(m.l[k]))
            if not any(o.market is m for o in self.waiting.values()):
                return

    @staticmethod
    def _reached(o: Order, low: float, high: float) -> bool:
        if o.kind in ("limit", "target", "target_limit"):
            at = o.price if o.kind == "limit" else o.stop
            return low <= at if o.side > 0 else high >= at
        return high >= o.stop if o.side > 0 else low <= o.stop

    def _minute(self, m: Market, t: float, o: float, h: float, lo: float) -> None:
        for x in [x for x in self.waiting.values() if x.market is m and x.status == "new" and x.kind == "market" and t >= x.due]:
            self._fill(x, t, o)
        mine = [x for x in self.waiting.values() if x.market is m and x.status == "new" and x.kind != "market"]
        for x in sorted(mine, key=lambda x: x.kind not in ("stop", "stop_limit", "trail")):       # stops first
            if x.status != "new":
                continue
            if x.expires and t >= x.expires:
                self.end_order(x, "expired", t)
                continue
            first = x.fresh == t        # its entry filled in this very minute: only a stop counts
            if x.kind == "trail":
                self._trail(x, t, o, h, lo)
                continue
            if not self._reached(x, lo, h) or first and x.kind not in ("stop", "stop_limit"):
                continue
            at = x.price if x.kind == "limit" else x.stop
            if x.kind in ("stop", "stop_limit"):
                px = max(at, o) if x.side > 0 else min(at, o)
                px = (max(at, x.entry) if x.side > 0 else min(at, x.entry)) if first else px       # one that lies beyond the entry's price already closes at the market
            else:
                px = min(at, o) if x.side > 0 else max(at, o)
            if x.kind in ("stop_limit", "target_limit") and x.price is not None and (px > x.price if x.side > 0 else px < x.price):
                x.kind, x.note["triggered"] = "limit", t        # from the next minute on it waits at its limit
                continue
            self._fill(x, t, px)

    def _trail(self, x: Order, t, o, h, lo) -> None:
        if x.activation is not None:
            if (lo > x.activation) if x.side > 0 else (h < x.activation):
                return
            x.activation = None
            x.extreme = lo if x.side > 0 else h
            return
        way = x.trail if x.trail is not None else x.extreme * x.trail_percent / 100.0
        x.stop = x.extreme + way if x.side > 0 else x.extreme - way
        if (h >= x.stop) if x.side > 0 else (lo <= x.stop):
            self._fill(x, t, max(x.stop, o) if x.side > 0 else min(x.stop, o))
        else:
            x.extreme = min(x.extreme, lo) if x.side > 0 else max(x.extreme, h)

    # ---- money
    def held(self, m: Market, bucket: str = "") -> float:
        p = self.positions.get((m.name, bucket))
        return p.quantity if p else 0.0

    def profit(self, p: Position) -> float:
        return (p.market.price - p.average) * p.quantity * self.rate(p.market)

    def equity(self) -> float:
        return self.cash + sum(self.profit(p) for p in self.positions.values() if p.quantity)

    def bound(self) -> float:
        """the money that open positions hold: all of what was paid, or the margin"""
        return sum(abs(p.quantity) * p.average * self.rate(p.market) for p in self.positions.values() if p.quantity) / (1.0 if self.spot else self.leverage)

    def reserved(self) -> float:
        """what waiting purchases hold"""
        return sum(o.quantity * (o.price or o.stop or o.market.price) * self.rate(o.market) for o in self.waiting.values()
                   if o.side > 0 and o.status == "new" and not o.reduce) if self.spot else 0.0

    def free(self) -> float:
        return (self.cash if self.spot else self.equity()) - self.bound() - self.reserved()

    # ---- orders
    def _new(self, name, m, side, quantity, kind, **more) -> Order:
        self.number += 1
        return Order(str(self.number), name, m, side, quantity, kind, self.now, **more)

    def refuse(self, reason: str, words: str):
        self.refusals[reason] = self.refusals.get(reason, 0) + 1
        raise Refused(reason, words)

    def order(self, name, side: int, quantity=None, kind: str = "market", money=None, held: bool = False, post: bool = False, **more) -> Order:
        """one order of a program: side 1 or -1; `money` instead of a quantity; `held`: it waits for its parent"""
        m = self.market(name)
        if m is None or m.i < 0:
            self.refuse("symbol", f"unknown symbol {name}")
        whole = bool(more.get("whole"))
        if money is not None:
            money = float(money)
            if self.spot and side > 0 and kind == "market" and 0.99 * self.free() < money < self.free():       # [NO-CRUMBS]
                money = self.free()
            quantity = money / self.rate(m) / (more.get("price") or m.price)
        quantity = 0.0 if whole else float(quantity or 0.0)
        if not whole and not quantity > 0 or quantity != quantity or quantity == math.inf:
            self.refuse("quantity", f"invalid quantity {quantity}")
        for k in ("price", "stop", "trail", "trail_percent", "activation"):
            if more.get(k) is not None:
                more[k] = float(more[k])
                if not more[k] > 0:
                    self.refuse("price", f"invalid {k} {more[k]}")
        if kind in ("limit", "stop_limit", "target_limit") and more.get("price") is None or kind in ("stop", "stop_limit", "target", "target_limit") and more.get("stop") is None:
            self.refuse("price", f"a {kind} order without its price")
        o = self._new(str(name), m, side, quantity, kind, **more)
        now = m.price
        if kind == "trail":
            o.extreme = now
        bucket = o.bucket
        have = self.held(m, bucket)
        if o.reduce and not held and not whole and have * side >= 0:
            self.refuse("reduce", "reduce-only order without a position to reduce")
        if not held and not o.reduce and not whole:
            self._afford(o, m, side, quantity, o.price or o.stop or now, have)
        self.orders[o.id] = o
        if held:
            o.status = "held"
            self.waiting[o.id] = o
            return o
        if kind == "market":
            if self.trades(m) and not more.get("at_open"):
                self._fill(o, self.now, now)
            else:
                self.waiting[o.id] = o
            return o
        crosses = now <= o.price if side > 0 and kind == "limit" else now >= o.price if kind == "limit" else False
        if crosses and post:
            self.end_order(o, "rejected")
            return o
        if crosses and self.trades(m):
            self._fill(o, self.now, now)
            return o
        if o.tif in ("ioc", "fok") and kind == "limit":
            self.end_order(o, "canceled")
            return o
        if kind in ("stop", "stop_limit") and (now >= o.stop if side > 0 else now <= o.stop):
            if more.get("strict"):
                self.number -= 0
                self.orders.pop(o.id)
                self.refuse("trigger", "order would immediately trigger")
            if kind == "stop":
                self._fill(o, self.now, now)
                return o
            o.kind = "limit"
        if kind in ("target", "target_limit") and (now <= o.stop if side > 0 else now >= o.stop):
            if more.get("strict"):
                self.orders.pop(o.id)
                self.refuse("trigger", "order would immediately trigger")
            if kind == "target":
                self._fill(o, self.now, now)
                return o
            o.kind = "limit"
        self.waiting[o.id] = o
        m.done = max(m.done, m.i)
        self._tell(o)
        return o

    def _afford(self, o, m, side, quantity, price, have) -> None:
        if self.spot and side < 0:
            if quantity > have * (1 + 1e-6) + 1e-12:
                self.refuse("balance", f"insufficient balance: {quantity} of {o.name} to sell, {max(have, 0.0)} held")
            o.quantity = have if quantity > 0.99 * have else quantity       # [NO-CRUMBS] what was meant to pay the fee is not left over
            return
        adds = quantity if have * side >= 0 else max(quantity - abs(have), 0.0)
        need = adds * price * self.rate(m) / (1.0 if self.spot else self.leverage)
        if need > self.free() * (1 + 1e-9) and need > 0:
            if self.fills:
                self.refuse("balance", f"insufficient balance: {need:.2f} needed, {max(self.free(), 0.0):.2f} free")
            while need > self.free():       # [BIG-ACCOUNT]
                self.cash = self.first = self.first * 100.0

    def attach(self, o: Order, loss=None, gain=None, loss_limit=None, gain_kind: str = "target", trail_percent=None, trail=None, **more) -> list:
        """a stop and a target that wait for the entry `o`; one ends the other"""
        out, rest = [], {"reduce": True, "bucket": o.bucket, "held": True, "group": "g" + o.id, "parent": o.id, **more}
        if loss is not None:
            out.append(self.order(o.name, -o.side, o.quantity, "stop" if loss_limit is None else "stop_limit", stop=loss, price=loss_limit, **rest))
        elif trail_percent is not None or trail is not None:
            out.append(self.order(o.name, -o.side, o.quantity, "trail", trail_percent=trail_percent, trail=trail, **rest))
        if gain is not None:
            out.append(self.order(o.name, -o.side, o.quantity, gain_kind, **{"price" if gain_kind == "limit" else "stop": gain}, **rest))
        for c in out:
            if o.status == "filled":
                c.status = "new"
        return out

    def cancel(self, number) -> Order | None:
        o = self.orders.get(str(number))
        if o is not None and o.open:
            self.end_order(o, "canceled")
        return o

    def end_order(self, o: Order, status: str, t: float | None = None) -> None:
        o.status, o.updated = status, self.now if t is None else t
        self.waiting.pop(o.id, None)
        self._tell(o)
        for c in [c for c in self.waiting.values() if c.parent == o.id and c.status == "held"]:       # children of an entry that never came
            self.end_order(c, "canceled", t)

    def _tell(self, o, fill=None) -> None:
        for f in list(self.listeners):
            f(o, fill)

    def _fill(self, o: Order, t: float, px: float) -> None:
        m, key = o.market, (o.market.name, o.bucket)
        have = self.held(m, o.bucket)
        q = o.quantity
        if o.whole:
            q = abs(have)
        elif o.reduce or self.spot and o.side < 0:
            q = min(q, abs(have))
        if (o.whole or o.reduce) and have * o.side >= 0 or q <= 0:       # nothing left to close
            self.end_order(o, "expired", t)
            return
        p = self.positions.get(key)
        if p is None:
            p = self.positions[key] = Position(m, o.bucket, o.name)
        signed, gain = o.side * q, 0.0
        if have * signed >= 0:
            p.average = (abs(have) * p.average + q * px) / (abs(have) + q)
            p.since = p.since if have else t
        else:
            closed = min(q, abs(have))
            gain = (px - p.average) * math.copysign(closed, have) * self.rate(m)
            self.cash += gain
            if q > abs(have) + 1e-15:
                p.average, p.since = px, t
        p.quantity = have + signed
        if abs(p.quantity) < 1e-12 * max(1.0, q):
            p.quantity = 0.0
        p.name = o.name
        o.filled, o.average, o.quantity = q, px, q
        self.fills.append((o, t, signed, px, gain))
        o.status, o.updated = "filled", t
        self.waiting.pop(o.id, None)
        self._tell(o, self.fills[-1])
        for c in [c for c in self.waiting.values() if c.parent == o.id and c.status == "held"]:
            c.entry = px
            c.status, c.updated, c.fresh = "new", t, float(m.t[max(int(np.searchsorted(m.t, math.floor(t), "right")) - 1, 0)]) if t < self.now else None
            if c.kind == "trail":
                c.extreme = px
            self._tell(c)
        if o.group is not None:
            for c in [c for c in self.waiting.values() if c.group == o.group and c is not o]:
                self.end_order(c, "canceled", t)


# ---- the days of the New York exchange
class Holidays(AbstractHolidayCalendar):
    rules = [Holiday("New Year", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay, Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("Independence", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay, Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


ONCE_SHUT = {dt.date(2018, 12, 5), dt.date(2025, 1, 9)}      # days of mourning
SHUT_DAYS = {d.date() for d in Holidays().holidays("2010-01-01", "2031-12-31")} | ONCE_SHUT


def session(day: dt.date) -> tuple | None:
    """(open, close) of the shares' session of a day in epoch seconds, None on a day without one"""
    if day.weekday() > 4 or day in SHUT_DAYS:
        return None
    next_day = day + dt.timedelta(1)
    short = day.month == 11 and day.weekday() == 4 and (day - dt.timedelta(1)) in SHUT_DAYS or day.month == 12 and day.day == 24 or day.month == 7 and day.day == 3 and next_day.weekday() < 5
    return tuple(dt.datetime.combine(day, dt.time(h, m), NEW_YORK).timestamp() for h, m in ((9, 30), (13 if short else 16, 0)))


def at_work(moment: float, shares: bool) -> bool:
    """whether the shares, or the currencies, trade at a moment"""
    wall = dt.datetime.fromtimestamp(moment, NEW_YORK)
    if shares:
        s = session(wall.date())
        return s is not None and s[0] <= moment < s[1]
    day = wall + dt.timedelta(hours=7)
    return day.weekday() < 5 and (day.month, day.day) not in ((1, 1), (12, 25))


def sessions(moment: float, count: int = 1, back: bool = False) -> list:
    """[(day, open, close)] of the sessions that end after the moment (or began before it, latest first)"""
    day, out = dt.datetime.fromtimestamp(moment, NEW_YORK).date(), []
    while len(out) < count:
        s = session(day)
        if s and (s[0] <= moment if back else s[1] > moment):
            out.append((day, *s))
        day += dt.timedelta(-1 if back else 1)
    return out


def equity_curve(account: Account) -> tuple:
    """(the last moment of each day, the equity then, the largest fall from a high at the minutes' worst prices)"""
    days: dict = {}
    grid = np.unique(np.concatenate([m.t[(m.t >= account.begin) & (m.t <= account.now)] for m in account.markets.values()])) if account.markets else np.empty(0, np.int64)
    if not len(grid) or not account.fills:
        return [], [], 0.0
    close, worst, best = (np.full(len(grid), account.first) for _ in range(3))
    for o, t, q, px, _ in account.fills:
        days.setdefault((o.market.name, o.bucket), []).append((t, q, px))
    for (name, _), rows in days.items():
        m = account.markets[name]
        at = np.minimum(np.searchsorted(grid, [r[0] for r in rows], "left"), len(grid) - 1)
        pos, cash = np.zeros(len(grid)), np.zeros(len(grid))
        np.add.at(pos, at, [r[1] for r in rows])
        np.add.at(cash, at, [-r[1] * r[2] for r in rows])
        pos, cash = np.cumsum(pos), np.cumsum(cash)
        k = np.clip(np.searchsorted(m.t, grid, "right") - 1, 0, None)
        r = 1.0
        if m.quote != "USD":
            r = account.rate(m)
        close += (cash + pos * m.c[k]) * r
        worst += (cash + np.where(pos > 0, pos * m.l[k], pos * m.h[k])) * r
        best += (cash + np.where(pos > 0, pos * m.h[k], pos * m.l[k])) * r
    top = np.maximum.accumulate(np.maximum(np.maximum(close, best), account.first))
    last = np.flatnonzero(np.r_[grid[1:] // 86400 != grid[:-1] // 86400, True])
    return grid[last].tolist(), close[last].tolist(), float(np.max(np.r_[0.0, top - np.minimum(worst, close)]))
