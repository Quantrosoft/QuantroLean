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
"""tqsdk: the names of TqSdk's interface for programs on Chinese futures, on corpus markets instead of a server

Written from TqSdk's public documentation. A program holds objects that change by themselves (a quote, a table of candles, a
position) and calls api.wait_update() again and again; here each call moves the market on.

[TQ-STEPS] As in TqSdk's own backtest from candles, prices exist at the opening and at the close of every minute; an order that can
be filled is filled before the market moves on. With a coarser grain (the program is too slow for its time limit) the same holds for
every 2, 5, ... minutes, never more than the shortest candles it asked for, and at last for the opening of each such candle alone;
"grain" in the result, seconds.
[TQ-FILLS] Bid, ask and last are one price. An order at the market or at a price as good fills at that price, a resting one when a
later price goes beyond its own.
[QUIET-STEPS] A program that after an update asked only whether a candle is new, and got no, is not woken before the next candle.
[AUTHOR-SCALE] The market carries the author's contract: its prices are multiplied so that the run begins at the usual price of that
product (rebar about 3800, copper 60000), with its tick and its size: a stop of 30 points means what it meant to the author.
The result's prices are the market's own.
[OTHER-CONTRACTS] The first contract of a program is the market of the run; another product, or a second month of one, is the next
market of the list. The main contract (KQ.m@...) and the month behind it are one.
[SESSION-TIME] The time is the market's own as if it were Beijing's: New York for American indices, metals, oil and currencies, Berlin
and London for theirs, UTC for coins. A trading day begins at 17:00 New York."""
from __future__ import annotations

import asyncio
import collections
import collections.abc
import datetime as dt
import math
import re
import types
import uuid
import zoneinfo
from pathlib import Path

import numpy as np
import pandas as pd

ZONES = {"GER40": "Europe/Berlin", "FRA40": "Europe/Berlin", "EUSTX50": "Europe/Berlin", "UK100": "Europe/London", "JPN225": "Asia/Tokyo", "AUS200": "Australia/Sydney"}
COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "LTCUSD", "BCHUSD", "DOGEUSD", "AVAXUSD", "DOTUSD")
BEIJING = 8 * 3600
GRAINS = (60, 120, 180, 300, 600, 900, 1800, 3600)
# product: usual price, tick, size of a contract
PRODUCTS = {q.split()[0]: (q.split()[1], *map(float, q.split()[2:])) for q in """rb SHFE 3800 1 10;hc SHFE 3900 1 10;wr SHFE 4200 1 10;ss SHFE 14000 5 5;cu SHFE 60000 10 5;al SHFE 18000 5 5
zn SHFE 22000 5 5;pb SHFE 15500 5 5;ni SHFE 130000 10 1;sn SHFE 200000 10 1;au SHFE 400 0.02 1000;ag SHFE 5000 1 15;ru SHFE 14000 5 10;br SHFE 12000 5 5;fu SHFE 2900 1 10;bu SHFE 3300 1 10
sp SHFE 5500 2 10;ao SHFE 3000 1 20;sc INE 500 0.1 1000;lu INE 3800 1 10;nr INE 11000 5 10;bc INE 55000 10 5;ec INE 1500 0.1 50;i DCE 800 0.5 100;j DCE 2200 0.5 100;jm DCE 1500 0.5 60
m DCE 3200 1 10;y DCE 7500 2 10;p DCE 7500 2 10;a DCE 4800 1 10;b DCE 3800 1 10;c DCE 2400 1 10;cs DCE 2800 1 10;jd DCE 4000 1 10;l DCE 8000 1 5;v DCE 6500 1 5;pp DCE 7800 1 5;eg DCE 4700 1 10
eb DCE 8200 1 5;pg DCE 4600 1 20;lh DCE 16000 5 16;rr DCE 3400 1 10;fb DCE 1300 0.5 10;bb DCE 150 0.05 500;TA CZCE 5500 2 5;MA CZCE 2500 1 10;SR CZCE 5800 1 10;CF CZCE 15000 5 5;CY CZCE 22000 5 5
RM CZCE 2700 1 10;OI CZCE 9000 1 10;FG CZCE 1600 1 20;SA CZCE 1900 1 20;SF CZCE 7000 2 5;SM CZCE 7000 2 5;ZC CZCE 700 0.2 100;AP CZCE 8500 1 10;CJ CZCE 11000 5 5;UR CZCE 2100 1 20;PF CZCE 7200 2 5
PK CZCE 9500 2 5;SH CZCE 2700 1 30;PX CZCE 8500 2 5;PM CZCE 2500 1 50;WH CZCE 2700 1 20;RI CZCE 2700 1 20;RS CZCE 5500 1 10;JR CZCE 2900 1 20;LR CZCE 2800 1 20;IF CFFEX 4000 0.2 300;IC CFFEX 5800 0.2 200
IH CFFEX 2800 0.2 300;IM CFFEX 6200 0.2 200;T CFFEX 101 0.005 10000;TF CFFEX 102 0.005 10000;TS CFFEX 101 0.002 20000;TL CFFEX 100 0.01 10000;si GFEX 14000 5 5;lc GFEX 100000 50 1;ps GFEX 40000 5 3"""
            .replace("\n", ";").split(";")}
FIELDS = ["id", "datetime", "open", "high", "low", "close", "volume", "open_oi", "close_oi"]
TICKS = ["id", "datetime", "last_price", "average", "highest", "lowest", "ask_price1", "ask_volume1", "bid_price1", "bid_volume1", "volume", "amount", "open_interest"]
S = None                    # the Session of this run


class BacktestFinished(Exception):
    def __init__(self, api=None, *more):
        super().__init__("\u56de\u6d4b\u7ed3\u675f")
        self.api = api


class TqTimeoutError(Exception):
    pass


class TqRiskRuleError(Exception):
    pass


class TqContextManagerError(Exception):
    pass


class Seen:
    """what the program looked at since the last update"""
    __slots__ = ("reads", "rows", "asked", "keys", "yes")

    def __init__(self):
        self.clear()

    def clear(self):
        self.reads = self.rows = self.asked = 0
        self.keys, self.yes = [], False


SEEN = Seen()


class Market:
    """the minutes of one corpus market"""

    def __init__(self, folders, name: str, begin: float, end: float, lead: int = 500):
        parts, last = [], -1
        for folder in folders:
            p = Path(folder) / f"{name}_1m.npz"
            if p.exists():
                with np.load(p) as z:
                    t = z["time"].astype(np.int64)
                    a, b = max(np.searchsorted(t, begin - lead * 86400), np.searchsorted(t, last, "right")), np.searchsorted(t, end)
                    if b > a:
                        parts.append([t[a:b]] + [z[k][a:b].astype(float) for k in ("o", "h", "l", "c", "v")])
                        last = t[b - 1]
        if not parts:
            raise FileNotFoundError(f"no minutes of {name}")
        self.name = name
        self.t, self.o, self.h, self.l, self.c, self.v = (np.concatenate(q) for q in zip(*parts))
        zone = "UTC" if name in COINS else ZONES.get(name, "America/New_York")
        wall = pd.to_datetime(self.t, unit="s", utc=True).tz_convert(zoneinfo.ZoneInfo(zone)).tz_localize(None).to_numpy().astype("datetime64[s]").astype(np.int64)
        wall = np.maximum.accumulate(wall)
        self.f = wall - BEIJING                 # [SESSION-TIME] the stamps the program sees
        self.day = (wall + (7 * 3600 if zone == "America/New_York" else 0)) // 86400
        self.begin = int(np.searchsorted(self.t, begin))


class Candles:
    """all candles of one contract and length"""

    def __init__(self, c, seconds: int):
        m, x = c.market, c.scale
        self.c, self.seconds = c, seconds
        if seconds >= 86400:
            key = m.day // (seconds // 86400)
            step = seconds // 86400 * 86400
        else:
            step = max(seconds, 60)
            key = m.f // step
        self.first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
        last = np.r_[self.first[1:], len(key)] - 1
        self.table = np.empty((len(self.first), 9))
        self.table[:, 0] = np.arange(len(self.first))
        self.table[:, 1] = (key[self.first] * step - (BEIJING if seconds >= 86400 else 0)) * 1e9
        self.table[:, 2], self.table[:, 5] = m.o[self.first] * x, m.c[last] * x
        self.table[:, 3], self.table[:, 4] = np.maximum.reduceat(m.h, self.first) * x, np.minimum.reduceat(m.l, self.first) * x
        self.table[:, 6] = np.add.reduceat(m.v, self.first)
        self.table[:, 7] = self.table[:, 8] = 100000.0
        self.j, self.upto, self.high, self.low, self.volume = -1, -1, 0.0, 0.0, 0.0

    def now(self) -> tuple:
        """(number of the candle under way, its high, low, volume)"""
        c, m, x = self.c, self.c.market, self.c.scale
        k = c.k
        j = self.j
        if j < 0 or j + 1 < len(self.first) and self.first[j + 1] <= k:
            j = j + 1 if 0 <= j and j + 2 < len(self.first) and self.first[j + 2] > k else int(np.searchsorted(self.first, k, "right")) - 1
            self.j, self.upto = j, int(self.first[j]) - 1
            self.high = self.low = self.table[j, 2]
            self.volume = 0.0
        full = k - 1 if c.opening else k           # the last minute that is over
        if full > self.upto:
            a = self.upto + 1
            if full == a:
                self.high, self.low, self.volume = max(self.high, m.h[a] * x), min(self.low, m.l[a] * x), self.volume + m.v[a]
            else:
                self.high = max(self.high, m.h[a:full + 1].max() * x)
                self.low = min(self.low, m.l[a:full + 1].min() * x)
                self.volume += m.v[a:full + 1].sum()
            self.upto = full
        if c.opening:
            self.high, self.low = max(self.high, c.price), min(self.low, c.price)
        return j, self.high, self.low, self.volume


class Contract:
    """a market under the name and in the scale of the author's contract"""

    def __init__(self, session, name: str, market: Market):
        self.name, self.market, self.s = name, market, session
        self.exchange, self.product = split(name)
        q = PRODUCTS.get(self.product) or PRODUCTS.get(self.product.lower()) or PRODUCTS.get(self.product.upper())
        first = market.o[min(market.begin, len(market.o) - 1)]
        if self.exchange in ("SSE", "SZSE"):
            q = (self.exchange, 10.0, 0.01, 1.0)
        elif q is None:
            size = 10.0 ** round(math.log10(30000 / first))
            q = (self.exchange or "SHFE", first, 10.0 ** round(math.log10(first / 4000)), max(size, 1.0))
        self.exchange = self.exchange or q[0]
        self.usual, self.tick, self.size = q[1], q[2], int(q[3])
        self.scale = self.usual / first
        self.candles: dict = {}
        self.k, self.opening, self.price, self.before = -1, True, float("nan"), float("nan")
        self.k0 = -1
        self.fills = {"long": [], "short": []}
        self.held: list = []        # (minute of the run's market from which on, units, price): for the equity
        self.place()

    def table(self, seconds: int) -> Candles:
        if seconds not in self.candles:
            self.candles[seconds] = Candles(self, seconds)
        return self.candles[seconds]

    def place(self) -> None:
        """to the moment of the session"""
        s, m = self.s, self.market
        self.k0, self.before = self.k, self.price
        if m is s.market:
            self.k, self.opening = (s.a, True) if s.phase == 0 else (s.b, False)
        else:
            at = s.market.t[s.a] if s.phase == 0 else s.market.t[s.b]
            k = int(np.searchsorted(m.t, at, "right")) - 1
            self.k, self.opening = max(k, 0), bool(s.phase == 0 and k >= 0 and m.t[k] == at)
        self.price = (m.o[self.k] if self.opening else m.c[self.k]) * self.scale

    def swept(self) -> tuple:
        """(low, high) since the last moment"""
        if self.opening and self.s.half and 0 <= self.k0 < self.k:
            return min(self.market.l[self.k0:self.k].min() * self.scale, self.price), max(self.market.h[self.k0:self.k].max() * self.scale, self.price)
        if self.opening or self.k <= self.k0 and self.s.phase == 0:
            return self.price, self.price
        a = min(self.k0 if self.s.phase == 1 else self.k0 + 1, self.k)
        return self.market.l[a:self.k + 1].min() * self.scale, self.market.h[a:self.k + 1].max() * self.scale


def split(name: str) -> tuple:
    """("SHFE", "rb") of SHFE.rb2005, KQ.m@SHFE.rb, KQ.i@SHFE.rb"""
    name = str(name or "").split("@")[-1]
    exchange, _, rest = name.rpartition(".")
    m = re.match(r"[A-Za-z]+", rest)
    return exchange, m[0] if m else rest


def month_name(exchange: str, product: str) -> str:
    """the month that trades when a program asks which one does"""
    return f"{exchange}.{product}" + {"CZCE": "710", "CFFEX": "2712"}.get(exchange, "2710")


class Entity(collections.abc.MutableMapping):
    """values by attribute and by name"""

    def __init__(self, **values):
        self.__dict__.update(values)

    def __getitem__(self, k):
        try:
            return getattr(self, k)
        except AttributeError:
            raise KeyError(k) from None

    def __setitem__(self, k, v):
        self.__dict__[k] = v

    def __delitem__(self, k):
        del self.__dict__[k]

    def __iter__(self):
        return (k for k in self.__dict__ if not k.startswith("_"))

    def __len__(self):
        return sum(not k.startswith("_") for k in self.__dict__)

    def __hash__(self):
        return id(self)

    def __eq__(self, other):
        return self is other

    def __repr__(self):
        return repr({k: self[k] for k in self})

    def copy(self):
        return {k: self[k] for k in self}


class Quote(Entity):
    FIXED = ("price_tick", "price_decs", "volume_multiple", "instrument_id", "instrument_name", "exchange_id", "product_id", "ins_class", "underlying_symbol", "expired", "expire_datetime",
             "max_limit_order_volume", "max_market_order_volume", "min_limit_order_volume", "min_market_order_volume", "trading_time", "margin", "commission", "delivery_year", "delivery_month",
             "strike_price", "option_class", "exercise_year", "exercise_month", "underlying_quote", "open_max_market_order_volume", "open_max_limit_order_volume", "expire_rest_days", "listed_date", "position_limit")
    MOVING = ("datetime", "last_price", "ask_price1", "ask_volume1", "bid_price1", "bid_volume1", "highest", "lowest", "open", "close", "average", "volume", "amount", "open_interest",
              "settlement", "upper_limit", "lower_limit", "pre_open_interest", "pre_settlement", "pre_close", "iopv")

    def __init__(self, contract):
        self.__dict__["_c"] = contract

    def __iter__(self):
        return iter(self.MOVING + self.FIXED)

    def __len__(self):
        return len(self.MOVING) + len(self.FIXED)

    def __getattr__(self, k):
        c = self.__dict__.get("_c")
        if c is None or k.startswith("__"):
            raise AttributeError(k)
        if k in Quote.FIXED:
            end = S.market.f[-1] + 400 * 86400
            return {"price_tick": c.tick, "price_decs": max(0, -math.floor(math.log10(c.tick) + 1e-9)), "volume_multiple": c.size, "instrument_id": c.name, "instrument_name": c.name.split(".")[-1],
                    "exchange_id": c.exchange, "product_id": c.product, "ins_class": "CONT" if "KQ.m@" in c.name else "INDEX" if "KQ.i@" in c.name else "STOCK" if c.exchange in ("SSE", "SZSE") else "FUTURE",
                    "underlying_symbol": S.month(c) if "@" in c.name else "", "expired": False, "expire_datetime": float(end), "delivery_year": 2027, "delivery_month": 10,
                    "trading_time": Entity(day=[["09:00:00", "10:15:00"], ["10:30:00", "11:30:00"], ["13:30:00", "15:00:00"]], night=[["21:00:00", "26:30:00"]]), "margin": c.price * c.size * 0.1, "commission": 0.0,
                    "strike_price": float("nan"), "option_class": "", "underlying_quote": S.quote(S.month(c)) if "@" in c.name else None, "expire_rest_days": 400, "listed_date": "", "exercise_year": 0, "exercise_month": 0,
                    }.get(k, 500)
        SEEN.reads += 1
        if k in ("last_price", "ask_price1", "bid_price1", "iopv") or re.fullmatch(r"(ask|bid)_price[2-5]", k):
            return c.price
        if k == "datetime":
            return S.wall().strftime("%Y-%m-%d %H:%M:%S.%f")
        if re.fullmatch(r"(ask|bid)_volume[1-5]", k):
            return 100
        if k in Quote.MOVING:
            d = c.table(86400)
            j, high, low, volume = d.now()
            pre = d.table[j - 1, 5] if j else d.table[j, 2]
            return {"highest": high, "lowest": low, "open": d.table[j, 2], "volume": int(volume), "amount": volume * c.price * c.size, "average": (high + low + c.price) / 3, "close": float("nan"),
                    "settlement": float("nan"), "open_interest": 100000, "pre_open_interest": 100000, "pre_close": pre, "pre_settlement": pre, "upper_limit": pre * 1.1, "lower_limit": pre * 0.9}[k]
        raise AttributeError(k)


class Column(pd.Series):
    """a column of candles; the first versions of TqSdk let [-1] mean the last row"""
    @property
    def _constructor(self):
        return pd.Series

    def __getitem__(self, k):
        if isinstance(k, (int, np.integer)) and k < 0 and isinstance(self.index, pd.RangeIndex):
            return self.iloc[k]
        return super().__getitem__(k)


class Klines(pd.DataFrame):
    @property
    def _constructor(self):
        return pd.DataFrame

    @property
    def _constructor_sliced(self):
        return Column

    @property
    def iloc(self):
        SEEN.rows += 1
        return super().iloc

    def __getitem__(self, k):
        if isinstance(k, (int, np.integer)):
            return self.iloc[k]
        SEEN.reads += 1
        return super().__getitem__(k)

    def to_dataframe(self):
        return pd.DataFrame(self)

    __hash__ = object.__hash__


def _counted(name):
    real = getattr(pd.DataFrame, name)
    if isinstance(real, property):
        return property(lambda self: (SEEN.__setattr__("reads", SEEN.reads + 1), real.fget(self))[1])

    def read(self, *a, **k):
        SEEN.reads += 1
        return real(self, *a, **k)
    return read


for _name in ("loc", "at", "iat", "values", "to_numpy", "tail", "head", "copy", "iterrows", "itertuples", "apply", "rolling", "ewm", "mean", "max", "min", "to_dict", "query", "dropna", "to_csv"):
    setattr(Klines, _name, _counted(_name))


class Serial:
    """a table of candles (or ticks) that the program holds, kept at the present"""

    def __init__(self, contracts, seconds: int, length: int, names):
        self.contracts, self.seconds, self.length, self.names = contracts, seconds, length, names
        self.tables = [c.table(seconds or 60) for c in contracts]
        self.columns = list(FIELDS) if seconds else list(TICKS)
        for i in range(1, len(contracts)):
            self.columns += [f"{k}{i}" for k in FIELDS[2:]]
        self.mat = np.full((length, len(self.columns)), np.nan)
        self.mat[:, 0] = -1
        self.changed: set = set()
        self.last = (None, None, None, None)
        if not seconds:
            self.count = 0
            self.fill_ticks()
        else:
            self.fill()
        self.frame = Klines(self.mat, columns=self.columns, copy=False)
        self.mgr = self.dress(self.frame)
        self.changed = {"*"}

    def dress(self, frame):
        for i, name in enumerate(self.names):
            frame["symbol" + (str(i) if i else "")] = name
        frame["duration"] = self.seconds
        return frame._mgr

    def fill(self) -> int:
        """the candles into the table; the number of new ones"""
        base = self.tables[0]
        j, high, low, volume = base.now()
        price = self.contracts[0].price
        was, self.last = self.last, (j, high, low, price)
        if was[0] == j and len(self.contracts) == 1:
            row = self.mat[-1]
            row[3], row[4], row[5], row[6] = high, low, price, volume
            self.changed = {k for k, a, b in zip(("high", "low", "close"), was[1:], (high, low, price)) if a != b} | {"volume"}
            return 0
        a = max(0, j + 1 - self.length)
        n = j + 1 - a
        self.mat[-n:, :9] = base.table[a:j + 1]
        self.mat[-1, 3:7] = high, low, price, volume
        for i, (c, other) in enumerate(zip(self.contracts[1:], self.tables[1:])):
            q, high, low, volume = other.now()
            stamps = other.table[:, 1]
            take = np.clip(np.searchsorted(stamps[:q + 1], base.table[a:j + 1, 1], "right") - 1, 0, None)
            col = 9 + 7 * i
            self.mat[-n:, col:col + 7] = other.table[take, 2:]
            self.mat[-1, col:col + 7] = other.table[q, 2], high, low, c.price, volume, 1e5, 1e5
        self.changed = {"*"}
        return j - was[0] if was[0] is not None else 0

    def fill_ticks(self) -> int:
        c = self.contracts[0]
        if not self.count:
            m, k = c.market, c.k
            a = max(0, k - self.length)
            n = k - a
            if n:
                self.mat[-n:, 0] = np.arange(n)
                self.mat[-n:, 1] = (m.f[a:k] + 60) * 1e9 - 1000
                for q in (2, 3, 4, 5, 6, 8):
                    self.mat[-n:, q] = m.c[a:k] * c.scale
                self.mat[-n:, 7] = self.mat[-n:, 9] = 100
                self.mat[-n:, 10] = np.cumsum(m.v[a:k])
                self.mat[-n:, 11], self.mat[-n:, 12] = 0, 1e5
            self.count = n
        else:
            self.mat[:-1] = self.mat[1:]
        d = c.table(86400)
        _, high, low, volume = d.now()
        self.mat[-1] = self.count, S.stamp(), c.price, (high + low + c.price) / 3, high, low, c.price, 100, c.price, 100, volume, volume * c.price * c.size, 1e5
        self.count += 1
        self.changed = {"*"}
        return 1

    def refresh(self) -> None:
        shift = self.fill() if self.seconds else self.fill_ticks()
        f = self.frame
        if f._mgr is self.mgr and len(f._mgr.blocks) == 2 + len(self.names) and len(f.columns) == len(self.columns) + 1 + len(self.names):
            return
        own = [k for k in f.columns if k not in self.columns and k != "duration" and k not in {"symbol" + (str(i) if i else "") for i in range(len(self.names))}]
        kept = {k: pd.DataFrame.__getitem__(f, k).to_numpy(copy=True) for k in own if isinstance(k, str) and list(f.columns).count(k) == 1}
        new = pd.DataFrame(self.mat, columns=self.columns, copy=False)
        self.dress(new)
        for k, v in kept.items():               # columns of the program: they move with their candles
            if shift:
                blank = v[-1] if v.dtype == object else np.nan
                v = np.r_[v[shift:].astype(v.dtype if v.dtype == object else float), np.full(min(shift, len(v)), blank, dtype=object if v.dtype == object else float)]
            new[k] = v
        f._mgr = self.mgr = new._mgr
        f._clear_item_cache()


class Position(Entity):
    def __init__(self, contract):
        super().__init__(exchange_id=contract.exchange, instrument_id=contract.name.split(".")[-1], pos_long_his=0, pos_long_today=0, pos_short_his=0, pos_short_today=0, volume_long_today=0, volume_long_his=0,
                         volume_long=0, volume_short_today=0, volume_short_his=0, volume_short=0, volume_long_frozen=0, volume_short_frozen=0, open_price_long=float("nan"), open_price_short=float("nan"),
                         position_price_long=float("nan"), position_price_short=float("nan"), open_cost_long=0.0, open_cost_short=0.0, position_cost_long=0.0, position_cost_short=0.0, pos_long=0, pos_short=0, pos=0,
                         orders={}, volume_long_frozen_today=0, volume_long_frozen_his=0, volume_short_frozen_today=0, volume_short_frozen_his=0)
        self._c = contract

    def _set(self, way: str, today: int, his: int, cost: float) -> None:
        d, n, c = self.__dict__, today + his, self._c
        for word in ("pos", "volume"):
            d[f"{word}_{way}_today"], d[f"{word}_{way}_his"], d[f"{word}_{way}"] = today, his, n
        d["pos"] = d["pos_long"] - d["pos_short"]
        price = cost / n if n else float("nan")
        d[f"open_price_{way}"] = d[f"position_price_{way}"] = price
        d[f"open_cost_{way}"] = d[f"position_cost_{way}"] = cost * c.size

    def _gain(self, way: str) -> float:
        SEEN.reads += 1
        n, d, c = self.__dict__[f"pos_{way}"], self.__dict__, self._c
        return (c.price - d[f"open_price_{way}"]) * n * c.size * (1 if way == "long" else -1) if n else 0.0

    float_profit_long = position_profit_long = property(lambda self: self._gain("long"))
    float_profit_short = position_profit_short = property(lambda self: self._gain("short"))
    float_profit = position_profit = property(lambda self: self._gain("long") + self._gain("short"))
    margin_long = property(lambda self: self._c.price * self._c.size * self.pos_long * 0.1)
    margin_short = property(lambda self: self._c.price * self._c.size * self.pos_short * 0.1)
    margin = property(lambda self: self.margin_long + self.margin_short)
    market_value_long = property(lambda self: self._c.price * self._c.size * self.pos_long)
    market_value_short = property(lambda self: self._c.price * self._c.size * self.pos_short)
    market_value = property(lambda self: self.market_value_long + self.market_value_short)
    volume = property(lambda self: self.pos_long)
    cost = property(lambda self: self.open_cost_long)
    last_price = property(lambda self: self._c.price)


class Account(Entity):
    def __init__(self, first: float):
        super().__init__(currency="CNY", pre_balance=first, static_balance=first, close_profit=0.0, commission=0.0, premium=0.0, deposit=0.0, withdraw=0.0, frozen_margin=0.0, frozen_commission=0.0, frozen_premium=0.0,
                         market_value=0.0, user_id="demo", user_name="demo")

    def _float(self) -> float:
        SEEN.reads += 1
        return sum(p._gain("long") + p._gain("short") for p in S.positions.values())

    float_profit = position_profit = property(_float)
    balance = property(lambda self: self.static_balance + self.close_profit + self._float())
    margin = property(lambda self: sum(p.margin for p in S.positions.values()))
    available = property(lambda self: self.balance - self.margin)
    risk_ratio = property(lambda self: self.margin / self.balance if self.balance else float("nan"))
    ctp_balance = balance
    ctp_available = available
    asset = balance
    MORE = ("balance", "available", "float_profit", "position_profit", "margin", "risk_ratio")

    def __iter__(self):
        yield from super().__iter__()
        yield from self.MORE

    def __len__(self):
        return super().__len__() + len(self.MORE)


class Order(Entity):
    is_dead = property(lambda self: self.status == "FINISHED")
    is_online = property(lambda self: self.status == "ALIVE")
    is_error = property(lambda self: self._error)
    trade_price = property(lambda self: self._paid / (self.volume_orign - self.volume_left) if self.volume_orign > self.volume_left else float("nan"))
    trade_records = property(lambda self: self._trades)


class TqChan(asyncio.Queue):
    def __init__(self, api=None, last_only=False, logger=None, chan_name=""):
        super().__init__()
        self._last_only, self._shut = last_only, False

    async def send(self, item):
        self.send_nowait(item)

    def send_nowait(self, item):
        if self._shut:
            return
        if self._last_only:
            while not self.empty():
                super().get_nowait()
        super().put_nowait(item)

    async def recv(self):
        return None if self._shut and self.empty() else await super().get()

    def recv_nowait(self):
        return None if self._shut and self.empty() else super().get_nowait()

    def recv_latest(self, latest):
        while not self.empty():
            latest = super().get_nowait()
        return latest

    async def close(self):
        if not self._shut:
            super().put_nowait(None)
            self._shut = True

    def __aiter__(self):
        return self

    async def __anext__(self):
        value = await super().get()
        if self._shut and self.empty() and value is None:
            raise StopAsyncIteration
        return value

    async def __aenter__(self):
        return self

    async def __aexit__(self, *more):
        await self.close()


class Session:
    """one run of the program: the market's moment, the contracts it asked for, orders and positions"""

    def __init__(self, folders, markets, begin: float, end: float, clock=None):
        self.folders, self.names, self.span = folders, list(markets), (begin, end)
        self.loaded: dict = {}
        self.market = self.load(self.names[0])
        self.clock = clock
        self.limit = lambda: False
        self.pace = None            # called now and then with the share of the run that is done
        self.runs: list = []
        self.markets = 0            # connections the program opened (run_mt5_python.Run asks for it)
        self.asked: dict = {}
        self.reset()

    def reset(self) -> None:
        m = self.market
        self.a = self.b = m.begin
        self.phase, self.grain, self.moves, self.over, self.rings = 0, 60, 0, False, 0
        self.half = False               # only the openings
        self.contracts: dict = {}
        self.pairs: dict = {}
        self.serials: list = []
        self.watch: list = []
        self.orders: dict = {}
        self.trades: dict = {}
        self.resting: list = []
        self.new: list = []
        self.positions: dict = {}
        self.targets: dict = {}
        self.changed: dict = {}         # id of an order, a position ... -> the names that changed
        self.fresh: set = set()         # objects whose first update this is
        self.born: set = set()
        self.moved = False
        self.deposit = 10_000_000.0
        self.account = Account(self.deposit)
        self.loop = None
        self.jobs: list = []
        self.skipped = 0
        self.kept = False
        self.ticks = False
        self.refused: collections.Counter = collections.Counter()
        SEEN.clear()

    def load(self, name: str) -> Market:
        if name not in self.loaded:
            self.loaded[name] = Market(self.folders, name, *self.span)
        return self.loaded[name]

    # ---- time
    def stamp(self) -> float:
        """nanoseconds"""
        f = self.market.f
        return float(f[self.a]) * 1e9 if self.phase == 0 else (float(f[self.b]) + 60) * 1e9 - 1000

    def wall(self) -> dt.datetime:
        s = self.stamp() / 1e9 + BEIJING
        return real_datetime.fromtimestamp(round(s, 6), dt.timezone.utc).replace(tzinfo=None)

    def real(self) -> int:
        return int(self.market.t[self.a]) if self.phase == 0 else int(self.market.t[self.b]) + 60

    def following(self) -> tuple | None:
        """(first minute, last minute, phase) of the next moment"""
        m = self.market
        if self.phase == 0 and not self.half:
            return self.a, self.b, 1
        return self.group(self.b + 1)

    def group(self, a: int) -> tuple | None:
        f, n = self.market.f, len(self.market.f)
        if a >= n:
            return None
        b = a
        if self.grain > 60:
            key, day = f[a] // self.grain, self.market.day[a]
            while b + 1 < n and f[b + 1] // self.grain == key and self.market.day[b + 1] == day:
                b += 1
        return a, b, 0

    def quiet(self) -> tuple | None:
        """[QUIET-STEPS] the next moment that can matter to the program"""
        if not SEEN.asked or SEEN.yes or SEEN.reads or SEEN.rows > SEEN.asked or self.resting or self.clock is not None and self.clock.asks:
            return None
        if self.loop is not None and getattr(self.loop, "_scheduled", None):
            return None
        at = len(self.market.f)
        for q, key in SEEN.keys:
            if q is None or key not in ("datetime", "id"):
                return None
            t = q.tables[0]
            j = t.now()[0]
            if j + 1 >= len(t.first):
                continue
            k = int(t.first[j + 1])
            if q.contracts[0].market is not self.market:
                k = int(np.searchsorted(self.market.t, q.contracts[0].market.t[k]))
            at = min(at, k)
        if at <= self.b:
            return None
        self.skipped += 1
        return self.group(at) or (len(self.market.f), 0, 0)

    def go(self, to: tuple) -> None:
        """the market moves on"""
        day = self.market.day[self.a]
        self.a, self.b, self.phase = to
        self.moves += 1
        for c in self.contracts.values():
            c.place()
        if self.market.day[self.a] != day:
            for p in self.positions.values():
                for way in ("long", "short"):
                    if p[f"pos_{way}_today"]:
                        p._set(way, 0, p[f"pos_{way}"], p[f"open_cost_{way}"] / p._c.size)
            a = self.account
            a.pre_balance = a.static_balance = a.static_balance + a.close_profit
            a.close_profit = 0.0
        if self.clock is not None:
            c = self.clock
            c.now = min(self.stamp() / 1e9, c.end)
            c.steps, c.asks = c.steps + 1, 0
            c.asked.clear()
            c.moved_at = REAL_PERF()
        for o in list(self.resting):
            low, high = o._c.swept()
            up = o.direction == "BUY"
            if (low < o.limit_price if up else high > o.limit_price):
                gap = o._c.opening and self.phase == 0
                self.trade(o, min(o.limit_price, o._c.price) if up and gap else max(o.limit_price, o._c.price) if gap else o.limit_price)
        for q in self.serials:
            q.refresh()
        self.moved = True
        if self.pace is not None and self.moves % 16 == 0:
            self.pace((self.b - self.market.begin) / max(len(self.market.f) - self.market.begin, 1))

    # ---- contracts
    def contract(self, name) -> Contract:
        name = str(name) if name else "KQ.m@SHFE.rb"
        if name not in self.contracts:
            ex, product = split(name)
            key = (product, "" if "@" in name else name)
            if not self.pairs:
                self.pairs[key] = self.names[0]
            elif key not in self.pairs:
                kin = [k for k in self.pairs if k[0] == product]
                if kin and (not key[1] or all(not k[1] for k in kin) or month_name(ex, product) == name):      # the main contract and one month of it
                    self.pairs[key] = self.pairs[kin[0]]
                else:
                    used = list(dict.fromkeys(self.pairs.values()))
                    free = [q for q in self.names if q not in used]
                    self.pairs[key] = free[0] if free else self.names[len(self.pairs) % len(self.names)]
            self.contracts[name] = Contract(self, name, self.load(self.pairs[key]))
            self.born.add(id(self.contracts[name]))
        return self.contracts[name]

    def month(self, c: Contract) -> str:
        """the month behind a main contract"""
        return next((k for k in self.contracts if "@" not in k and split(k) == (c.exchange, c.product) and self.contracts[k].market is c.market), month_name(c.exchange, c.product))

    def quote(self, name) -> Quote:
        c = self.contract(name)
        if not hasattr(c, "quote"):
            c.quote = Quote(c)
        return c.quote

    def position(self, name) -> Position:
        c = self.contract(name)
        if "@" in c.name:                   # an order for the main contract goes to its month
            c = self.contract(self.month(c))
        if c.name not in self.positions:
            self.positions[c.name] = Position(c)
        return self.positions[c.name]

    # ---- orders
    def order(self, name, direction, offset, volume, limit, advanced=None, number=None) -> Order:
        p = self.position(name)
        c, volume = p._c, int(volume)
        direction, offset = str(direction).upper(), str(offset or "").upper()
        if direction not in ("BUY", "SELL"):
            raise Exception(f"\u4e0b\u5355\u65b9\u5411(direction) {direction} \u9519\u8bef, \u8bf7\u68c0\u67e5 direction \u53c2\u6570\u662f\u5426\u586b\u5199\u6b63\u786e")
        if volume <= 0:
            raise Exception(f"\u4e0b\u5355\u624b\u6570(volume) {volume} \u9519\u8bef, \u8bf7\u68c0\u67e5 volume \u662f\u5426\u586b\u5199\u6b63\u786e")
        if not offset:
            offset = "CLOSE" if p["pos_short" if direction == "BUY" else "pos_long"] >= volume else "OPEN"
        number = str(number or f"PYSDK_insert_{uuid.UUID(int=len(self.orders) + 1).hex}")
        market = limit is None or isinstance(limit, str) or limit != limit
        o = Order(order_id=number, exchange_order_id=number[-8:], exchange_id=c.exchange, instrument_id=c.name.split(".")[-1], direction=direction, offset=offset, volume_orign=volume, volume_left=volume,
                  limit_price=float("nan") if market else float(limit), price_type="ANY" if market else "LIMIT", volume_condition="ANY", time_condition="IOC" if market else "GFD", insert_date_time=int(self.stamp()),
                  last_msg="\u62a5\u5355\u6210\u529f", status="ALIVE", frozen_margin=0.0, seqno=len(self.orders))
        o.__dict__.update(_c=c, _p=p, _error=False, _paid=0.0, _trades={}, _advanced=str(advanced or ""), user_id="demo")
        self.orders[number] = p.orders[number] = o
        self.new.append(o)
        return o

    def note(self, obj, *names) -> None:
        self.changed.setdefault(id(obj), set()).update(names)

    def end(self, o: Order, text: str, error=False) -> None:
        o.status, o.last_msg = "FINISHED", text
        o.__dict__["_error"] = error
        if o in self.resting:
            self.resting.remove(o)
        o._p.orders.pop(o.order_id, None)
        self.note(o, "status", "last_msg", "volume_left", "is_dead", "is_online", "is_error")

    def match(self) -> None:
        """the new orders"""
        for o in self.new:
            if o.status != "ALIVE":
                continue
            p, price = o._p, o._c.price
            way = "long" if (o.direction == "BUY") == (o.offset == "OPEN") else "short"
            if o.offset != "OPEN" and p[f"pos_{way}"] < o.volume_left:
                self.refused["position"] += 1
                self.end(o, "\u5e73\u4ed3\u5931\u8d25, \u5e73\u4ed3\u624b\u6570\u8d85\u8fc7\u6301\u4ed3\u624b\u6570", True)
            elif o.offset == "OPEN" and o.volume_left * price * o._c.size * 0.1 > self.account.available:
                self.refused["money"] += 1
                self.end(o, "\u5f00\u4ed3\u8d44\u91d1\u4e0d\u8db3", True)
            elif o.price_type == "ANY" or (price <= o.limit_price if o.direction == "BUY" else price >= o.limit_price):
                self.trade(o, price)
            elif o._advanced.upper() in ("FAK", "FOK"):
                self.end(o, "\u5df2\u64a4\u5355")
            else:
                self.resting.append(o)
                self.note(o, "status")
        self.new.clear()

    def trade(self, o: Order, price: float) -> None:
        p, c, n = o._p, o._c, o.volume_left
        opens = o.offset == "OPEN"
        way = "long" if (o.direction == "BUY") == opens else "short"
        today, his = p[f"pos_{way}_today"], p[f"pos_{way}_his"]
        cost = p[f"open_cost_{way}"] / c.size
        if opens:
            p._set(way, today + n, his, cost + n * price)
        else:
            if today + his < n:
                return self.end(o, "\u5e73\u4ed3\u5931\u8d25, \u5e73\u4ed3\u624b\u6570\u8d85\u8fc7\u6301\u4ed3\u624b\u6570", True)
            each = cost / (today + his)
            old = min(his, n) if o.offset != "CLOSETODAY" else n - min(today, n)
            p._set(way, today - (n - old), his - old, each * (today + his - n))
            self.account.close_profit += (price - each) * n * c.size * (1 if way == "long" else -1)
        units = n * c.size * c.scale * (1 if o.direction == "BUY" else -1)
        c.fills[way].append((self.real(), units, price / c.scale, 0.0))
        c.held.append((self.a if self.phase == 0 else self.b + 1, units, price / c.scale))
        o.__dict__["_paid"] += n * price
        o.volume_left = 0
        number = f"{o.order_id}|{len(self.trades)}"
        t = Entity(order_id=o.order_id, trade_id=number, exchange_trade_id=number[-6:], exchange_id=o.exchange_id, instrument_id=o.instrument_id, direction=o.direction, offset=o.offset, price=price, volume=n,
                   trade_date_time=int(self.stamp()), user_id="demo", commission=0.0)
        self.trades[number] = o._trades[number] = t
        self.note(p, "pos", *(f"{a}_{way}{b}" for a in ("pos", "volume") for b in ("", "_today", "_his")), f"open_price_{way}")
        self.note(self.account, "balance", "available", "margin", "close_profit", "float_profit")
        self.end(o, "\u5168\u90e8\u6210\u4ea4")

    def hold(self) -> None:
        """what the TargetPosTasks want, at the present price"""
        for t in list(self.targets.values()):
            if t._target is None or t._dead:
                continue
            p = self.position(t._symbol)
            gap = t._target - p.pos
            if not gap:
                continue
            buy = gap > 0
            closes = min(p["pos_short" if buy else "pos_long"], abs(gap)) if t._closes else 0
            for n, offset in ((closes, "CLOSE"), (abs(gap) - closes, "OPEN")):
                if n:
                    self.order(t._symbol, "BUY" if buy else "SELL", offset, n, None)
            self.match()
            if p.pos != t._target:
                t._target = p.pos           # refused: the task does not ask for ever
                self.refused["target"] += 1

    # ---- what changed
    def changing(self, obj, key=None) -> bool:
        keys = [key] if isinstance(key, str) else list(key) if key else None
        if isinstance(obj, (list, tuple, set)) or type(obj) is dict:
            return any([self.changing(o, key) for o in (obj.values() if type(obj) is dict else obj)])
        if obj is None:
            return False
        if isinstance(obj, (Klines, Column, pd.Series, pd.DataFrame)):
            SEEN.asked += 1
            if isinstance(obj, pd.DataFrame):
                q = next((q for q in self.serials if q.frame is obj), None)
                new = q is not None and (id(q) in self.fresh or self.moved)
                yes = new and (keys is None or "*" in q.changed or any(k in q.changed for k in keys))
                SEEN.keys.append((q, "*" if keys is None else keys[0] if len(keys) == 1 else "*"))
            elif "duration" in obj.index and "id" in obj.index:
                span, name = int(obj["duration"]), obj["symbol"]
                q = next((q for q in self.serials if q.seconds == span and q.names[0] == name and q.mat[-1, 0] >= obj["id"]), None)
                last = q is not None and q.mat[-1, 0] == obj["id"]
                yes = last and (id(q) in self.fresh or self.moved and (keys is None or "*" in q.changed or any(k in q.changed for k in keys)))
                SEEN.keys.append((q, "*" if keys is None else keys[0] if len(keys) == 1 else "*"))
            else:           # a column: does it change
                q = next((q for q in self.serials if obj.name in q.columns), None)
                yes = q is not None and self.moved and ("*" in q.changed or obj.name in q.changed)
                SEEN.keys.append((None, "*"))
        elif isinstance(obj, Quote):
            c = obj._c
            SEEN.asked += 1
            SEEN.keys.append((None, "*"))
            yes = id(c) in self.fresh or self.moved and (keys is None or any(k == "datetime" or k not in ("last_price", "ask_price1", "bid_price1") and k in Quote.MOVING or c.price != c.before for k in keys))
        else:
            got = self.changed.get(id(obj), ())
            floats = self.moved and isinstance(obj, (Position, Account)) and any(p.pos_long or p.pos_short for p in self.positions.values())
            yes = bool(got) and (keys is None or any(k in got for k in keys)) or floats and (keys is None or any("profit" in k or k in ("balance", "available", "margin", "risk_ratio") for k in keys))
        SEEN.yes |= bool(yes)
        return bool(yes)

    # ---- the program waits
    def spin(self) -> None:
        """the coroutines, until none of them can go on"""
        if self.loop is None:
            return
        for _ in range(10000):
            self.loop.call_soon(self.loop.stop)
            self.loop.run_forever()
            if not self.loop._ready:
                break
        for j in [j for j in self.jobs if j.done()]:
            self.jobs.remove(j)
            if not j.cancelled() and j.exception() is not None:
                raise j.exception()

    def tell(self) -> None:
        for obj, chan in self.watch:
            if chan._shut:
                continue
            keys, asked, rows, yes = SEEN.keys[:], SEEN.asked, SEEN.rows, SEEN.yes
            new = obj is None or self.changing(obj)
            SEEN.keys, SEEN.asked, SEEN.rows, SEEN.yes = keys, asked, rows, yes
            if new:
                chan.send_nowait(True)

    def finish(self, api) -> None:
        self.over = True
        self.rings += 1
        if self.rings > 3:
            raise SystemExit(0)
        raise BacktestFinished(api)

    def wait(self, api, deadline=None) -> bool:
        if self.over:
            self.finish(api)
        if self.limit():
            self.over = True
            raise SystemExit(0)
        self.spin()
        self.changed.clear()
        self.fresh, self.born, self.moved = self.born, set(), False
        self.match()
        self.hold()
        if self.changed:                    # orders answered: the market has not moved
            SEEN.clear()
            for q in self.serials:
                q.changed = {"*"} if id(q) in self.fresh else set()
            self.tell()
            self.spin()
            return True
        to = self.quiet() or self.following()
        if to is None or to[0] >= len(self.market.f):
            self.finish(api)
        if deadline is not None and self.clock is not None:
            at = float(self.market.f[to[0]]) if to[2] == 0 else float(self.market.f[to[1]]) + 60
            if at > float(deadline):
                self.clock.now = max(self.clock.now, float(deadline))
                self.clock.asks = 0
                SEEN.clear()
                return False
        self.go(to)
        SEEN.clear()
        self.tell()
        self.spin()
        return True

    def coarser(self, times: float) -> None:
        """[TQ-STEPS] steps longer by that factor, as far as all candles of the program allow"""
        spans = [q.seconds for q in self.serials if q.seconds < 86400]
        fit = [g for g in GRAINS if g > self.grain and all(s and s % g == 0 for s in spans)]
        if fit:
            self.grain = next((g for g in fit if g >= self.grain * times), fit[-1])
        elif spans or self.grain == GRAINS[-1]:
            self.half = True

    def reach(self, moment: float) -> None:
        """the program slept"""
        while not self.over:
            to = self.following()
            if to is None:
                self.over = True
                break
            at = float(self.market.f[to[0]]) if to[2] == 0 else float(self.market.f[to[1]]) + 60
            if at > moment:
                break
            now = self.clock.now
            self.go(to)
            self.clock.now = max(now, self.clock.now)


class TargetPosTask:
    def __new__(cls, api=None, symbol=None, *a, account=None, **k):
        s = S
        key = s.position(symbol)._c.name
        old = s.targets.get(key)
        if old is not None and not old._dead:
            return old
        me = super().__new__(cls)
        s.targets[key] = me
        me._symbol, me._target, me._dead, me._closes = key, None, False, True
        return me

    def __init__(self, api=None, symbol=None, price="ACTIVE", offset_priority="\u4eca\u6628,\u5f00", min_volume=None, max_volume=None, *a, **k):
        self._closes = any(w in str(offset_priority) for w in "\u4eca\u6628")

    def set_target_volume(self, volume) -> None:
        if self._dead:
            raise Exception("\u5df2\u7ecf\u7ed3\u675f\u7684 TargetPosTask \u5b9e\u4f8b\u4e0d\u53ef\u4ee5\u518d\u8bbe\u7f6e\u624b\u6570\u3002")
        self._target = int(volume)

    def cancel(self):
        self._dead = True

    def is_finished(self) -> bool:
        return self._dead


class TargetPosScheduler:
    def __init__(self, api, symbol, time_table, *a, **k):
        self._task, self._table, self._at, self._until = TargetPosTask(api, symbol), pd.DataFrame(time_table), 0, None
        api.create_task(self._run(api))

    async def _run(self, api):
        for _, r in self._table.iterrows():
            self._task.set_target_volume(r["target_pos"])
            until = S.stamp() + float(r["interval"]) * 1e9
            async with api.register_update_notify() as chan:
                async for _ in chan:
                    if S.stamp() >= until:
                        break
        self._at = -1

    def is_finished(self):
        return self._at < 0

    def cancel(self):
        self._task.cancel()


class InsertOrderUntilAllTradedTask:
    def __init__(self, api, symbol, direction, offset, volume, *a, **k):
        self._order = api.insert_order(symbol, direction, offset, volume)


class InsertOrderTask(InsertOrderUntilAllTradedTask):
    pass


class Twap(InsertOrderUntilAllTradedTask):
    """the whole volume at once: one lot more or less moves no price here"""

    def __init__(self, api, symbol, direction, offset, volume, duration=0, min_volume_each_order=1, max_volume_each_order=1, account=None):
        super().__init__(api, symbol, direction, offset, volume)

    def is_finished(self) -> bool:
        return self._order.is_dead

    def cancel(self) -> None:
        if self._order.status == "ALIVE":
            S.end(self._order, "\u5df2\u64a4\u5355")

    average_trade_price = property(lambda self: self._order.trade_price)
    trades = property(lambda self: list(self._order.trade_records.values()))


class TqAuth:
    def __init__(self, *a, **k):
        pass


class Trader:
    """an account of any kind"""

    def __init__(self, *a, **k):
        first = k.get("init_balance", a[0] if a and type(self).__name__.startswith("TqSim") and isinstance(a[0], (int, float)) else None)
        self._first = float(first) if isinstance(first, (int, float)) else None
        self.tqsdk_stat = collections.defaultdict(float, init_balance=self._first or 1e7, winning_rate=0.0, ror=0.0, sharpe_ratio=0.0, max_drawdown=0.0, profit_loss_ratio=0.0, annual_yield=0.0)
        self.trade_log: dict = {}
        self._account_id, self._account_key, self._account_name = "demo", str(id(self)), "demo"

    def get_account(self):
        return S.account

    def get_position(self, symbol=None):
        return S.position(symbol) if symbol else S.positions

    def get_order(self, order_id=None):
        return S.orders if order_id is None else S.orders.get(order_id)

    def get_trade(self, trade_id=None):
        return S.trades if trade_id is None else S.trades.get(trade_id)

    def set_commission(self, symbol, commission):
        return commission

    def set_margin(self, symbol, margin):
        return margin

    def get_commission(self, symbol):
        return 0.0

    def get_margin(self, symbol):
        c = S.contract(symbol)
        return c.price * c.size * 0.1


def _trader(name):
    return type(name, (Trader,), {})


class TqBacktest:
    def __init__(self, start_dt=None, end_dt=None):
        self.start_dt, self.end_dt = start_dt, end_dt


class TqReplay(TqBacktest):
    def __init__(self, replay_dt=None):
        super().__init__(replay_dt, replay_dt)

    def set_replay_speed(self, speed=10.0):
        pass


class TqMultiAccount:
    def __init__(self, accounts=None):
        self._account_list = accounts or []


class TqNotify:
    def __init__(self, api=None, *a, **k):
        pass

    def get_notifies(self):
        return []


class TqApi:
    def __init__(self, account=None, auth=None, *a, backtest=None, **k):
        s = S
        s.open()
        self._s, self._account, self._backtest, self._shut = s, account, backtest, False
        first = getattr(account, "_first", None)
        if first:
            s.deposit = first
            s.account.__dict__.update(pre_balance=first, static_balance=first)

    def __enter__(self):
        return self

    def __exit__(self, *more):
        self.close()

    # market data
    def get_quote(self, symbol):
        return S.quote(symbol)

    def get_quote_list(self, symbols):
        return [S.quote(x) for x in symbols]

    def _serial(self, symbol, seconds, length):
        names = [symbol] if isinstance(symbol, str) or symbol is None else list(symbol)
        seconds, length = int(seconds), min(max(int(length), 1), 10000)
        if seconds and seconds % 86400 and seconds > 86400:
            raise Exception(f"K\u7ebf\u6570\u636e\u5468\u671f\u65f6\u957f(duration) {seconds} \u9519\u8bef, \u8bf7\u68c0\u67e5K\u7ebf\u6570\u636e\u5468\u671f\u65f6\u957f\u503c\u662f\u5426\u586b\u5199\u6b63\u786e")
        s = S
        for q in s.serials:
            if q.seconds == seconds and q.names == names and q.length == length:
                return q.frame
        q = Serial([s.contract(x) for x in names], seconds, length, names)
        s.serials.append(q)
        s.born.add(id(q))
        s.ticks |= not seconds
        return q.frame

    def get_kline_serial(self, symbol, duration_seconds=60, data_length=200, chart_id=None, adj_type=None, **k):
        return self._serial(symbol, duration_seconds, data_length)

    def get_tick_serial(self, symbol, data_length=200, chart_id=None, adj_type=None, **k):
        return self._serial(symbol, 0, data_length)

    def get_kline_data_series(self, symbol, duration_seconds, start_dt, end_dt, adj_type=None):
        q = Serial([S.contract(symbol)], int(duration_seconds), 10000, [symbol])
        d = pd.DataFrame(q.frame).copy()
        return d[d["id"] >= 0].reset_index(drop=True)

    def is_serial_ready(self, obj):
        return True

    def is_changing(self, obj, key=None):
        return S.changing(obj, key)

    def wait_update(self, deadline=None, **k):
        if self._shut:
            raise SystemExit(0)
        return S.wait(self, deadline)

    # orders
    def insert_order(self, symbol=None, direction=None, offset="", volume=0, limit_price=None, advanced=None, order_id=None, account=None, **k):
        return S.order(symbol, direction, offset, volume, limit_price, advanced, order_id)

    def cancel_order(self, order_or_order_id, account=None):
        o = order_or_order_id if isinstance(order_or_order_id, Order) else S.orders.get(str(order_or_order_id))
        if o is not None and o.status == "ALIVE":
            if o in S.new:
                S.new.remove(o)
            S.end(o, "\u5df2\u64a4\u5355")

    def cancel_all_orders(self, *a, **k):
        for o in S.resting + S.new:
            self.cancel_order(o)

    def get_account(self, account=None):
        return S.account

    def get_position(self, symbol=None, account=None):
        return S.position(symbol) if symbol else S.positions

    get_positions = get_position

    def get_order(self, order_id=None, account=None):
        return S.orders if order_id is None else S.orders.get(order_id) or Order(order_id=order_id, status="FINISHED", volume_left=0, volume_orign=0)

    def get_trade(self, trade_id=None, account=None):
        return S.trades if trade_id is None else S.trades.get(trade_id)

    # coroutines
    def create_task(self, coro, *a, **k):
        s = S
        if s.loop is None:
            class Loop(asyncio.SelectorEventLoop):
                def time(self):
                    return s.clock.now if s.clock is not None else s.stamp() / 1e9
            s.loop = Loop()
        t = s.loop.create_task(coro)
        s.jobs.append(t)
        return t

    def register_update_notify(self, obj=None, chan=None):
        chan = chan if chan is not None else TqChan(self, last_only=True)
        S.watch.append((obj, chan))
        return chan

    # what is there
    def query_quotes(self, ins_class=None, exchange_id=None, product_id=None, expired=None, has_night=None, **k):
        ids = lambda v: [v] if isinstance(v, str) else list(v or [])        # noqa: E731
        ex, product, sort = ids(exchange_id), ids(product_id), ids(ins_class)
        if sort and not {"FUTURE", "CONT", "INDEX"} & set(sort):
            return []
        got = [(p, v[0]) for p, v in PRODUCTS.items() if (not ex or v[0] in ex) and (not product or p in product)][:len(S.names)]
        form = "KQ.m@{1}.{0}" if sort == ["CONT"] else "KQ.i@{1}.{0}" if sort == ["INDEX"] else ""
        return [form.format(*q) if "@" in form else month_name(q[1], q[0]) for q in got]

    def query_cont_quotes(self, exchange_id=None, product_id=None, has_night=None):
        return self.query_quotes("FUTURE", exchange_id, product_id)

    def query_options(self, *a, **k):
        return []

    query_atm_options = query_all_level_options = query_options

    def query_symbol_info(self, symbol):
        return pd.DataFrame([dict(S.quote(x).copy(), instrument_id=x) for x in ([symbol] if isinstance(symbol, str) else symbol)])

    def get_trading_calendar(self, start_dt, end_dt):
        d = pd.date_range(start_dt, end_dt)
        return pd.DataFrame({"date": d, "trading": d.dayofweek < 5})

    def get_trading_status(self, symbol):
        return Entity(symbol=symbol, trade_status="CONTINOUS")

    def is_closed(self):
        return self._shut

    def close(self):
        self._shut = True
        S.shut = True

    def __getattr__(self, k):
        if k.startswith("draw") or k in ("set_risk_management_rule",):
            return lambda *a, **q: None
        if k == "_loop":
            return S.loop
        raise AttributeError(f"'TqApi' object has no attribute '{k}'")


# ---- tqsdk.tafunc, tqsdk.ta
def _series(x):
    return x if isinstance(x, pd.Series) else pd.Series(np.asarray(x, dtype=float))


def _ns(t):
    """nanoseconds of a time in any of the forms TqSdk takes"""
    if isinstance(t, str):
        t = pd.Timestamp(t)
    if isinstance(t, dt.date):
        t = pd.Timestamp(t)
        t = t.tz_localize("Asia/Shanghai") if t.tzinfo is None else t
        return int(t.value)
    t = float(t)
    return int(t) if t > 1e15 else int(round(t * 1e9))


def time_to_datetime(t):
    return pd.Timestamp(_ns(t) + BEIJING * 10 ** 9).to_pydatetime()


def _sma(x, n, m):
    return _series(x).ewm(alpha=m / n, adjust=False).mean()


def _ema2(x, n):
    w = np.arange(1, n + 1) / (n * (n + 1) / 2)
    return _series(x).rolling(n).apply(lambda v: float((v * w).sum()), raw=True)


def _barlast(cond):
    c = np.asarray(cond, dtype=bool)
    at = np.where(c, np.arange(len(c)), -1)
    at = np.maximum.accumulate(at)
    return pd.Series(np.where(at < 0, -1, np.arange(len(c)) - at))


def _cross(a, b):
    a, b = (_series(v) if not np.isscalar(v) else v for v in (a, b))
    now = a > b
    before = (a.shift(1) if isinstance(a, pd.Series) else a) <= (b.shift(1) if isinstance(b, pd.Series) else b)
    return (now & before).astype(int)


def _both(f):
    def g(a, b):
        out = f(a, b)
        return pd.Series(out, index=a.index if isinstance(a, pd.Series) else b.index if isinstance(b, pd.Series) else None)
    return g


TAFUNC = dict(
    ref=lambda x, n: _series(x).shift(n), std=lambda x, n: _series(x).rolling(n).std(), ma=lambda x, n: _series(x).rolling(n).mean(), sma=_sma, ema=lambda x, n: _series(x).ewm(span=n, adjust=False).mean(),
    ema2=_ema2, crossup=_cross, crossdown=lambda a, b: _cross(b, a), count=lambda c, n: _series(c).astype(bool).astype(int).rolling(n).sum() if n else _series(c).astype(bool).cumsum(),
    trma=lambda x, n: _series(x).rolling(n // 2 if n % 2 == 0 else (n + 1) // 2).mean().rolling(n // 2 + 1 if n % 2 == 0 else (n + 1) // 2).mean(), hhv=lambda x, n: _series(x).rolling(n).max(), llv=lambda x, n: _series(x).rolling(n).min(),
    median=lambda x, n: _series(x).rolling(n).median(), exist=lambda c, n: _series(c).astype(int).rolling(n).max() > 0, every=lambda c, n: _series(c).astype(int).rolling(n).min() > 0,
    avedev=lambda x, n: _series(x).rolling(n).apply(lambda v: float(np.abs(v - v.mean()).mean()), raw=True), barlast=_barlast, time_to_datetime=time_to_datetime, time_to_s_timestamp=lambda t: _ns(t) // 10 ** 9,
    time_to_ns_timestamp=_ns, time_to_str=lambda t: time_to_datetime(t).strftime("%Y-%m-%d %H:%M:%S.%f"), abs=lambda x: _series(x).abs(), max=_both(np.maximum), min=_both(np.minimum), get_ticks_info=lambda f: None)
TAFUNC["harmean"] = lambda x, n: n / (1 / _series(x)).rolling(n).sum()
TAFUNC["numpow"] = lambda x, n, m: sum((n - i) ** m * _series(x).shift(i) for i in range(n))


def _ta(**columns):
    return pd.DataFrame(columns)


def _tr(d):
    p = d["close"].shift(1)
    return pd.concat([d["high"] - d["low"], (p - d["high"]).abs(), (p - d["low"]).abs()], axis=1).max(axis=1, skipna=False)


def _macd(d, short, long, m):
    e = TAFUNC["ema"]
    diff = e(d["close"], short) - e(d["close"], long)
    dea = e(diff, m)
    return _ta(diff=diff, dea=dea, bar=2 * (diff - dea))


def _boll(d, n, p):
    mid, s = d["close"].rolling(n).mean(), d["close"].rolling(n).std()
    return _ta(mid=mid, top=mid + p * s, bottom=mid - p * s)


def _kdj(d, n, m1, m2):
    h, low = d["high"].rolling(n).max(), d["low"].rolling(n).min()
    k = _sma(((d["close"] - low) / (h - low) * 100).fillna(0), m1, 1)
    j = _sma(k, m2, 1)
    return _ta(k=k, d=j, j=3 * k - 2 * j)


def _rsi(d, n):
    up = d["close"].diff()
    return _ta(rsi=_sma(up.clip(lower=0), n, 1) / _sma(up.abs(), n, 1) * 100)


def _cci(d, n):
    x = (d["high"] + d["low"] + d["close"]) / 3
    return _ta(cci=(x - x.rolling(n).mean()) / (0.015 * TAFUNC["avedev"](x, n)))


def _dmi(d, n, m):
    up, down = d["high"].diff(), -d["low"].diff()
    atr = _tr(d).rolling(n).mean()
    pdi = up.where((up > 0) & (up > down), 0.0).rolling(n).mean() / atr * 100
    mdi = down.where((down > 0) & (down > up), 0.0).rolling(n).mean() / atr * 100
    adx = ((mdi - pdi).abs() / (mdi + pdi) * 100).rolling(m).mean()
    return _ta(atr=atr, pdi=pdi, mdi=mdi, adx=adx, adxr=(adx + adx.shift(m)) / 2)


def _sar(d, n, step, most):
    import talib
    return _ta(sar=pd.Series(talib.SAR(d["high"].to_numpy(float), d["low"].to_numpy(float), step, most)))


TA = dict(ATR=lambda d, n: _ta(tr=_tr(d), atr=_tr(d).rolling(n).mean()), MA=lambda d, n: _ta(ma=d["close"].rolling(n).mean()), EMA=lambda d, n: _ta(ema=TAFUNC["ema"](d["close"], n)), SMA=lambda d, n, m: _ta(sma=_sma(d["close"], n, m)),
          EMA2=lambda d, n: _ta(ema2=_ema2(d["close"], n)), MACD=_macd, BOLL=_boll, KDJ=_kdj, RSI=_rsi, CCI=_cci, DMI=_dmi, SAR=_sar, BIAS=lambda d, n: _ta(bias=(d["close"] / d["close"].rolling(n).mean() - 1) * 100),
          OBV=lambda d: _ta(obv=(np.sign(d["close"].diff()).fillna(0) * d["volume"]).cumsum()), MTM=lambda d, n, n1: _ta(mtm=d["close"].diff(n), mtmma=d["close"].diff(n).rolling(n1).mean()),
          ROC=lambda d, n, m: _ta(roc=(d["close"] / d["close"].shift(n) - 1) * 100, rocma=((d["close"] / d["close"].shift(n) - 1) * 100).rolling(m).mean()))

real_datetime = dt.datetime
REAL_PERF = __import__("time").perf_counter


def _open(self) -> None:
    """a TqApi begins: the first one the run of the program, a later one another run of it"""
    self.markets += 1
    if self.markets > 1:
        self.keep()
        if len(self.runs) >= self.most:
            raise SystemExit(0)
        self.reset()
    self.shut = False
    if self.clock is not None:
        self.clock.now = self.stamp() / 1e9
        self.clock.asks = 0


def _keep(self) -> None:
    """the figures of the run that is over"""
    self.runs.append({k: getattr(self, k) for k in ("contracts", "orders", "deposit", "grain", "half", "moves", "skipped", "refused", "ticks", "serials", "a", "b", "over")})
    self.kept = True


Session.open, Session.keep, Session.most, Session.shut = _open, _keep, 4, False


def modules() -> dict:
    """the import paths of TqSdk"""
    made = {}

    def module(name, **what):
        m = types.ModuleType(name)
        m.__dict__.update(what)
        m.__path__ = []
        made[name] = m
        return m

    traders = {n: _trader(n) for n in ("TqSim", "TqSimStock", "TqKq", "TqKqStock", "TqAccount", "TqCtp", "TqRohon", "TqJees", "TqYida", "TqZq", "TqTradingUnit", "TqUFTAccount")}
    objs = {"Quote": Quote, "Position": Position, "Account": Account, "Order": Order, "Trade": Entity, "Entity": Entity, "Kline": Entity, "Tick": Entity, "SecurityAccount": Account, "SecurityPosition": Position,
            "SecurityOrder": Order, "SecurityTrade": Entity, "TradingStatus": Entity}
    errors = {e.__name__: e for e in (BacktestFinished, TqTimeoutError, TqRiskRuleError, TqContextManagerError)}
    lib = {c.__name__: c for c in (TargetPosTask, TargetPosScheduler, InsertOrderUntilAllTradedTask, InsertOrderTask)}
    ta, tafunc = module("tqsdk.ta", **TA), module("tqsdk.tafunc", **TAFUNC)
    top = module("tqsdk", TqApi=TqApi, TqAuth=TqAuth, TqBacktest=TqBacktest, TqReplay=TqReplay, TqMultiAccount=TqMultiAccount, TqNotify=TqNotify, TqChan=TqChan, ta=ta, tafunc=tafunc, __version__="3.8.0", **traders, **errors, **lib)
    top.api = module("tqsdk.api", TqApi=TqApi)
    top.lib = module("tqsdk.lib", **lib)
    top.objs = module("tqsdk.objs", **objs)
    top.entity = module("tqsdk.entity", Entity=Entity)
    top.exceptions = module("tqsdk.exceptions", **errors)
    top.channel = module("tqsdk.channel", TqChan=TqChan)
    top.backtest = module("tqsdk.backtest", TqBacktest=TqBacktest, TqReplay=TqReplay, BacktestFinished=BacktestFinished)
    top.sim = module("tqsdk.sim", TqSim=traders["TqSim"])
    top.account = module("tqsdk.account", TqAccount=traders["TqAccount"])
    top.auth = module("tqsdk.auth", TqAuth=TqAuth)
    top.multiaccount = module("tqsdk.multiaccount", TqMultiAccount=TqMultiAccount)
    top.tradeable = module("tqsdk.tradeable", **traders)
    top.algorithm = module("tqsdk.algorithm", Twap=Twap)
    top.algorithm.twap = module("tqsdk.algorithm.twap", Twap=Twap)
    return made
