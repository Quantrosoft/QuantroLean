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
"""The functions a Python strategy of the FMZ platform (formerly BotVS) finds, after the platform's public API documentation; js/fmz.js is
the same for JavaScript, with the same fills. A program is one endless loop with Sleep() in it: what passes there is the time of the
minute bars (simclock.py).

[SLEEP-A-BAR] a Sleep() lasts at least one step (the clock's grain, a minute): between two bars nothing changes.
[RESTING-ORDERS] an order at or through the last price, or with the price -1, trades at once at the last price. Another one rests until a
later minute trades beyond its price. No costs, no spread: Buy and Sell of a ticker are one tick apart.
[CONTRACTS] on a futures exchange SetDirection() decides what Buy and Sell mean; the amount is coins on Futures_Binance and contracts of
100 USD (BTC) or 10 USD elsewhere.
[BY-SYMBOL] a function given a pair ("ETH_USDT", "ETH_USDT.swap") answers for that market and leaves the exchange on its own; None for a
pair that is not here. A program that orders by pair or reads GetMarkets() has contracts margined in USDT there: CtVal coins each, a power
of ten (0.01 BTC, 0.1 ETH), and the names of its futures end in the contract. GetMarkets() lists a pair once, under the contract set; asked
for the same pair's other contract ("BTC_USDT.quarter") it answers with that market: the data here know one contract a pair.
[WITH-STOCK] a spot account starts with money only; a program that trades nothing gets half of it in the coin and a second run."""
from __future__ import annotations

import ast
import builtins
import collections
import copy
import datetime
import functools
import json
import math
import random
import re
import time
import types

import numpy as np

MONEY = 1e6
PERIODS = {"M1": 60, "M3": 180, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H2": 7200, "H4": 14400, "H6": 21600, "H12": 43200, "D1": 86400, "D3": 259200, "W1": 604800}
FIELDS = ("Open", "High", "Low", "Close", "Volume")
NUMBERS = {"ORDER_STATE_PENDING": 0, "ORDER_STATE_CLOSED": 1, "ORDER_STATE_CANCELED": 2, "ORDER_STATE_UNKNOWN": 3, "ORDER_TYPE_BUY": 0, "ORDER_TYPE_SELL": 1, "ORDER_OFFSET_OPEN": 0, "ORDER_OFFSET_CLOSE": 1,
           "PD_LONG": 0, "PD_SHORT": 1, "PD_LONG_YD": 2, "PD_SHORT_YD": 3, "LOG_TYPE_BUY": 0, "LOG_TYPE_SELL": 1, "LOG_TYPE_CANCEL": 2}


class Row(dict):
    """a structure of the platform: row.Last and row["Last"]"""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        self[name] = value

    def __deepcopy__(self, memo):
        return Row({k: copy.deepcopy(v, memo) for k, v in self.items()})


class Markets(Row):
    """what GetMarkets() gives: a pair's other contracts are found under their names, but not listed"""

    def __missing__(self, name):
        pair, dot, _ = str(name).partition(".")
        for k, v in self.items():
            if dot and k.partition(".")[0] == pair:
                return v
        raise KeyError(name)


class Records(list):
    """candles; .Close and the like are arrays for talib"""

    def __getattr__(self, name):
        if name in FIELDS or name == "Time":
            return np.array([r[name] for r in self], dtype=float)
        raise AttributeError(name)


class Period:
    """the bars of a period: finished ones as rows, the running one from its minutes"""

    def __init__(self, m, seconds: int):
        ids = m.t // seconds
        self.first = np.r_[0, np.flatnonzero(np.diff(ids)) + 1]
        self.last = np.r_[self.first[1:], len(ids)] - 1
        part = np.repeat(np.arange(len(self.first)), self.last - self.first + 1)
        self.part, self.time = part, ids[self.first] * seconds * 1000
        import pandas as pd
        self.high = pd.Series(m.h).groupby(part).cummax().to_numpy()
        self.low = pd.Series(m.l).groupby(part).cummin().to_numpy()
        total = np.cumsum(m.v)
        self.volume = total - np.r_[0.0, total][self.first][part]
        self.m, self.rows, self.built, self.kept = m, [None] * len(self.first), 0, 0

    def row(self, j: int, k: int) -> Row:
        m = self.m
        return Row(Time=int(self.time[j]), Open=float(m.o[self.first[j]]), High=float(self.high[k]), Low=float(self.low[k]), Close=float(m.c[k]), Volume=float(self.volume[k]), OpenInterest=0)

    def upto(self, k: int, limit: int) -> Records:
        j = int(self.part[k])
        low, rows = max(j - limit + 1, 0), self.rows
        for i in range(max(self.built, low), j):
            rows[i] = self.row(i, int(self.last[i]))
        if low < self.built and rows[low] is None:      # a longer look back than before
            for i in range(low, j):
                if rows[i] is None:
                    rows[i] = self.row(i, int(self.last[i]))
        self.built = max(self.built, j)
        if low - self.kept > 50000:
            rows[self.kept:low - 5000] = [None] * (low - 5000 - self.kept)
            self.kept = low - 5000
        out = Records(rows[low:j])
        out.append(self.row(j, k))
        return out


class Market:
    def __init__(self, name: str, f):
        self.name = name
        self.t = (f["date"].to_numpy(dtype="datetime64[s]").astype(np.int64) if "date" in f else f.index.to_numpy(dtype="datetime64[s]").astype(np.int64))
        self.o, self.h, self.l, self.c, self.v = (f[x].to_numpy(dtype=float) for x in ("open", "high", "low", "close", "volume"))
        self.k, self.sets = 0, {}
        self.pair = next((name[:-len(q)] for q in ("USDT", "USD", "EUR", "JPY", "GBP") if name.endswith(q) and len(name) > len(q)), name) + "_USDT"
        self.tick = max(10.0 ** (math.floor(math.log10(self.c[0])) - 5), 1e-8)
        self.contract = 10.0 ** (2 - math.floor(math.log10(self.c[0])))

    def last(self) -> float:
        return float(self.c[self.k])

    def records(self, seconds: int, limit: int) -> Records:
        if seconds not in self.sets:
            self.sets[seconds] = Period(self, seconds)
        return self.sets[seconds].upto(self.k, limit)

    def follow(self, moment: float) -> None:
        """the last minute that has ended"""
        self.k = max(int(np.searchsorted(self.t, moment - 60, "right")) - 1, 0)


class Order:
    __slots__ = ("id", "price", "amount", "dealt", "average", "status", "type", "offset", "time", "units", "ex", "m", "book")


class Exchange:
    """what a program calls `exchange`"""

    def __init__(self, sim, name: str, index: int, stock: float):
        self._sim, self._name, self._index, self._futures = sim, name, index, name.startswith("Futures_")
        self._coins = name in ("Futures_Binance", "Futures_CTP")
        self._period, self._direction, self._contract = sim.period, "buy", "swap" if self._futures else ""
        self._margin, self._limit, self._orders, self._books = 10.0, 500, collections.OrderedDict(), {}
        self._cash, self._start, self._linear, self._meant = MONEY, stock, False, ''
        self._use(index)

    def __getattribute__(self, name):
        if name[0].isupper():
            object.__getattribute__(self, "_sim").ask(name)
        return object.__getattribute__(self, name)

    def __getattr__(self, name):
        if name[:1].isupper():      # a function that has no effect here
            return lambda *a, **k: None
        raise AttributeError(name)

    def _use(self, i: int) -> None:
        self._m = m = self._sim.market(i)
        if m.name not in self._books:
            stock = 0.0
            if self._start and not self._futures and not self._books:
                stock = self._start / m.last()
                self._cash -= self._start
            self._books[m.name] = {"long": [0.0, 0.0], "short": [0.0, 0.0], "stock": stock}
        self._b = self._books[m.name]

    def _value(self, price: float, m=None) -> float:        # units of one contract
        m = m or self._m
        return 1.0 if self._coins else m.contract if self._linear else (100.0 if m.name.startswith("BTC") else 10.0) / price

    def _code(self, m=None) -> str:
        return (m or self._m).pair + (f".{self._contract or 'swap'}" if self._futures else "")

    def _at(self, symbol, f):       # [BY-SYMBOL]
        if not isinstance(symbol, str) or "_" not in symbol:
            return f()
        i, before = self._sim.find(symbol.split("_")[0]), (self._m, self._b)
        if i is None:
            self._sim.foreign.add(symbol)
            return f() if symbol.split('_')[0] == self._meant else None
        self._use(i)
        try:
            return f()
        finally:
            self._m, self._b = before

    # -- the market
    def GetName(self):
        return self._name

    def GetLabel(self):
        return self._name + (str(self._index + 1) if self._index else "")

    def GetCurrency(self):
        return self._m.pair

    def GetBaseCurrency(self):
        return self.GetCurrency().split("_")[0]

    def GetQuoteCurrency(self):
        return "USDT"

    def GetTicker(self, symbol=None, *a):
        return self._at(symbol, self._ticker)

    def _ticker(self):
        m, k = self._m, self._m.k
        p = m.last()
        return Row(Info=Row(), High=float(m.h[k]), Low=float(m.l[k]), Sell=p + m.tick, Buy=p - m.tick, Last=p, Open=float(m.o[k]), Volume=float(m.v[k]), OpenInterest=0, Time=self._sim.ms(), Symbol=self._code())

    def GetTickers(self, *a):
        return [self.GetTicker(self._sim.market(i).pair) for i in range(len(self._sim.symbols))]

    def GetDepth(self, symbol=None, *a):
        return self._at(symbol, self._depth)

    def _depth(self):
        p, d = self._m.last(), self._m.tick
        side = lambda s: [Row(Price=p + s * d * (i + 1), Amount=float(5 + (i * 7) % 11)) for i in range(20)]        # noqa: E731
        return Row(Info=Row(), Asks=side(1), Bids=side(-1), Time=self._sim.ms())

    def GetTrades(self, symbol=None, *a):
        return self._at(symbol, self._trades)

    def _trades(self):
        m, k = self._m, self._m.k
        up = m.c[k] >= m.o[k]
        way = [float(x) for x in (m.o[k], m.l[k] if up else m.h[k], m.h[k] if up else m.l[k], m.c[k])]
        return [Row(Id=k * 4 + i, Time=int(m.t[k]) * 1000 + i * 15000, Price=p, Amount=float(m.v[k]) / 4 or 1.0, Type=1 if i and p < way[i - 1] else 0) for i, p in enumerate(way)]

    def GetRecords(self, *a):
        if a and isinstance(a[0], str):
            return self._at(a[0], lambda: self.GetRecords(*a[1:]))
        p = int(a[0]) if a and a[0] and a[0] > 0 else self._period
        return self._m.records(max(p, 60), int(a[1]) if len(a) > 1 and a[1] else self._limit)

    # -- the account
    def _frozen(self, side: int) -> float:
        return 0.0 if self._futures else sum((o.price * o.units if side == 0 else o.units) for o in self._sim.resting if o.ex is self and o.type == side)

    def _upnl(self) -> float:
        s = 0.0
        if self._futures:
            for name, b in self._books.items():
                p = self._sim.price(name)
                s += b["long"][0] * (p - b["long"][1]) - b["short"][0] * (p - b["short"][1])
        return s

    def _used(self) -> float:
        return sum((b["long"][0] + b["short"][0]) * self._sim.price(name) / self._margin for name, b in self._books.items())

    def GetAccount(self, *a):
        p = self._m.last()
        if self._futures:
            u, used = self._upnl(), self._used()
            free = self._cash - used
            return Row(Info=Row(totalWalletBalance=self._cash, totalMarginBalance=self._cash + u, availableBalance=free, totalUnrealizedProfit=u), Balance=free, FrozenBalance=used, Stocks=free / p, FrozenStocks=used / p,
                       Equity=self._cash + u, UPnL=u)
        fb, fs = self._frozen(0), self._frozen(1)
        return Row(Info=Row(), Balance=self._cash - fb, FrozenBalance=fb, Stocks=self._b["stock"] - fs, FrozenStocks=fs, Equity=self._cash + self._b["stock"] * p, UPnL=0.0)

    def GetAssets(self, *a):
        q = self.GetAccount()
        return [Row(Currency="USDT", Amount=q.Balance, FrozenAmount=q.FrozenBalance), Row(Currency=self.GetBaseCurrency(), Amount=q.Stocks, FrozenAmount=q.FrozenStocks)]

    def GetPosition(self, symbol=None, *a):
        return self._at(symbol, lambda: self._position(self._m, self._b)) if self._futures else None

    def _position(self, m, book) -> list:
        out, p = [], m.last()
        for kind, number, s in (("long", 0, 1), ("short", 1, -1)):
            u, px = book[kind]
            if u > 1e-12:
                n = u if self._coins else round(u / self._value(px, m), 6)
                out.append(Row(Info=Row(), MarginLevel=self._margin, Amount=n, FrozenAmount=0, CanCover=n, Price=px, Profit=s * u * (p - px), Type=number, ContractType=self._contract, Margin=u * px / self._margin, Symbol=self._code(m)))
        return out

    def GetPositions(self, symbol=None, *a):       # without a pair: those of every market
        if not self._futures:
            return []
        if symbol:
            return self.GetPosition(symbol) or []
        by = {m.name: m for m in self._sim.markets if m}
        return [p for name, book in self._books.items() for p in self._position(by[name], book)]

    # -- the orders
    def _view(self, o):
        return o and Row(Info=Row(), Id=o.id, Price=o.price, Amount=o.amount, DealAmount=o.dealt, AvgPrice=o.average, Status=o.status, Type=o.type, Offset=o.offset, ContractType=self._contract, Time=o.time, Symbol=self._code(o.m))

    def _order(self, x):
        if isinstance(x, dict):
            x = x.get("Id")
        try:
            return self._orders.get(int(x))
        except (TypeError, ValueError):
            return None

    def GetOrder(self, number=None, *a):
        return self._view(self._order(number))

    def GetOrders(self, symbol=None, *a):
        return self._at(symbol, lambda: [self._view(o) for o in self._sim.resting if o.ex is self and (not symbol or o.m is self._m)]) or []

    def GetHistoryOrders(self, *a):
        return [self._view(o) for o in list(self._orders.values())[-50:]]

    def CancelOrder(self, number=None, *a):
        o = self._order(number)
        if o is None or o.status != 0:
            return False
        o.status = 2
        self._sim.rests(o, False)
        return True

    def SetDirection(self, d, *a):
        self._direction = str(d)
        return True

    def SetContractType(self, c, *a):
        self._contract = str(c)
        return Row(InstrumentID=self._contract, InstrumentName=self._contract, VolumeMultiple=1, PriceTick=self._m.tick, MaxLimitOrderVolume=1e6, LongMarginRatio=0.1, IsTrading=1, ExpireDate="20991231")

    def GetContractType(self):
        return self._contract

    def SetMarginLevel(self, *a):       # (n) or (pair, n)
        self._margin = float(a and a[-1] or 10)
        return True

    def SetPrecision(self, *a):
        return True

    def SetRate(self, *a):
        return 1

    def GetRate(self):
        return 1

    def GetUSDCNY(self):
        return 7.0

    def SetBase(self, *a):
        return ""

    def GetBase(self):
        return ""

    def SetMaxBarLen(self, n=500):
        self._limit = min(int(n or 500), 5000)
        return True

    def GetMinStock(self):
        return 0.0001

    def GetMinPrice(self):
        return self._m.tick

    def GetFee(self):
        return Row(Buy=0.0, Sell=0.0)

    def GetFundings(self, *a):
        return []

    def GetMarkets(self):
        self._linear, out = self._futures, Markets()
        for i in range(len(self._sim.symbols)):
            m = self._sim.market(i)
            size = 0.01 if self._futures and not self._coins else 10.0 ** -max(math.floor(math.log10(m.c[0])) - 1, 0)
            base = m.pair.split("_")[0]
            out[self._code(m)] = Row(Symbol=m.pair.replace("_", ""), BaseAsset=base, QuoteAsset="USDT", TickSize=m.tick, AmountSize=size, PricePrecision=max(-round(math.log10(m.tick)), 0),
                                     AmountPrecision=max(-round(math.log10(size)), 0), MinQty=size, MaxQty=1e6, MinNotional=5.0, MaxNotional=1e9,
                                     CtVal=self._value(1.0, m) if self._futures else 1.0, CtValCcy=base, Info=Row())
        return out

    def GetPeriod(self):
        return self._period

    def GetRawJSON(self):
        return "{}"

    def Log(self, *a):
        return 1

    def SetCurrency(self, c, *a):
        i = self._sim.find(re.split(r"[_/.-]", str(c))[0])
        if i is None:
            self._sim.foreign.add(str(c))
            self._meant = re.split('[_/.-]', str(c))[0]      # the pair that is not here and for which this market stands
        else:
            self._use(i)
        return True

    def IO(self, what=None, x=None, *a):
        if what == "currency":
            return self.GetCurrency() if x is None else self.SetCurrency(x)
        return Row() if what == "api" else True

    def Go(self, name, *a):
        v = getattr(self, name)(*a)
        return Row(wait=lambda *t: (v, True), Wait=lambda *t: (v, True))

    def Buy(self, price=-1, amount=None, *a):
        return self._place(0, price, amount)

    def Sell(self, price=-1, amount=None, *a):
        return self._place(1, price, amount)

    def CreateOrder(self, symbol, side, price=-1, amount=None, *a):
        before = self._direction
        if self._futures:
            self._direction, self._linear = side, True
        try:
            return self._at(symbol, lambda: self._place(0 if re.match("buy|closesell", side) else 1, price, amount))
        finally:
            self._direction = before

    def _place(self, kind: int, price, amount):
        if amount is None:
            price, amount = -1, price
        price, amount = float(price), float(amount)
        last, sim = self._m.last(), self._sim
        market = not price > 0
        if not amount > 0 or math.isinf(amount):
            return sim.refuse("amount")
        offset = 0
        if self._futures:
            d = re.sub("_today|_yesterday", "", self._direction)
            if d not in (("buy", "closesell") if kind == 0 else ("sell", "closebuy")):
                return sim.refuse("direction")
            offset = int(d.startswith("close"))
        at = last if market else price
        units = amount * self._value(at) if self._futures else amount / last if market and kind == 0 else amount
        if self._futures:
            if offset and units > self._b["short" if kind == 0 else "long"][0] * (1 + 1e-6):
                return sim.refuse("more than the position")
            if not offset and units * at / self._margin > self._cash - self._used():
                return sim.refuse("margin")
        elif units * at > self._cash - self._frozen(0) + 1e-9 if kind == 0 else units > self._b["stock"] - self._frozen(1) + 1e-9:
            return sim.refuse("stock" if kind else "money")
        o = Order()
        sim.ids += 1
        o.id, o.price, o.amount, o.dealt, o.average, o.status, o.type, o.offset = sim.ids, 0 if market else price, amount, 0, 0, 0, kind, offset
        o.time, o.units, o.ex, o.m, o.book = sim.ms(), units, self, self._m, self._b
        self._orders[o.id] = o
        if len(self._orders) > 5000:
            for q in [q.id for q in list(self._orders.values())[:1000] if q.status != 0]:
                del self._orders[q]
        if market or (price >= last if kind == 0 else price <= last):
            self._fill(o, last, sim.clock.now)
        else:
            sim.rests(o, True)
        return o.id

    def _fill(self, o, price: float, moment: float) -> None:
        side, b, u = 1 if o.type == 0 else -1, o.book, o.units
        if not self._futures:
            self._cash -= side * u * price
            b["stock"] += side * u
        elif o.offset:
            p = b["short" if o.type == 0 else "long"]
            u = min(u, p[0])
            self._cash += -side * u * (price - p[1])
            p[0] -= u
            if p[0] < 1e-9:
                p[0] = 0.0
        else:
            p = b["long" if o.type == 0 else "short"]
            p[1] = (p[0] * p[1] + u * price) / (p[0] + u)
            p[0] += u
        o.status, o.dealt, o.average = 1, o.amount, price
        if u > 0:
            self._sim.fills.append((int(moment), o.m.name, side * u, price))


class Simulation:
    """the markets of one run and its exchanges; `reach` is what the clock calls for every step"""

    def __init__(self, frames, names, symbols, period: int, stock: float, start: float):
        self.frames, self.symbols, self.period, self.stock = frames, symbols, period, stock
        self.markets: list = [None] * len(symbols)
        self.resting: list = []
        self.edge: dict = {}        # market -> (dearest resting buy, cheapest resting sell)
        self.fills: list = []
        self.ids, self.at, self.clock = 0, start, None
        self.refused, self.foreign, self.asked_for = collections.Counter(), set(), collections.Counter()
        self.lines, self.store, self.asked = [], {}, {}
        self.names, self.exchanges = names, []

    def open(self, clock) -> None:
        self.clock = clock
        self.exchanges = [Exchange(self, n, min(i, len(self.symbols) - 1), self.stock) for i, n in enumerate(self.names)]

    def market(self, i: int) -> Market:
        if self.markets[i] is None:
            self.markets[i] = Market(self.symbols[i], self.frames(self.symbols[i]))
            self.markets[i].follow(self.at)
        return self.markets[i]

    def find(self, coin: str):
        coin = {'PAXG': 'XAU', 'XAUT': 'XAU', 'XBT': 'BTC'}.get(coin.upper(), coin.upper())      # the coins that stand for an ounce of gold
        return next((i for i, s in enumerate(self.symbols) if s.startswith(coin)), None)

    def price(self, name: str) -> float:
        return next(m for m in self.markets if m is not None and m.name == name).last()

    def ms(self) -> int:
        return int(self.clock.now * 1000)

    def ask(self, what: str) -> None:
        self.asked_for[what] += 1
        self.clock.ask(what)

    def refuse(self, why: str):
        self.refused[why] += 1

    def rests(self, o, on: bool) -> None:
        if on:
            self.resting.append(o)
        else:
            self.resting.remove(o)
        buys, sells = [q.price for q in self.resting if q.m is o.m and q.type == 0], [q.price for q in self.resting if q.m is o.m and q.type == 1]
        self.edge[o.m.name] = (max(buys, default=-math.inf), min(sells, default=math.inf))

    def forward(self, wake: float) -> float:
        """over the hours in which the first market is shut"""
        t = self.market(0).t
        i = int(np.searchsorted(t, self.at - 60, "right"))
        return max(wake, float(t[i]) + 65) if i < len(t) else wake

    def reach(self, moment: float) -> None:
        for m in self.markets:
            if m is None:
                continue
            old = m.k
            m.follow(moment)
            dear, cheap = self.edge.get(m.name, (-math.inf, math.inf))
            if m.k > old and (m.l[old + 1:m.k + 1].min() < dear or m.h[old + 1:m.k + 1].max() > cheap):      # [RESTING-ORDERS]
                for k in range(old + 1, m.k + 1):
                    for o in [o for o in self.resting if o.m is m and (m.l[k] < o.price if o.type == 0 else m.h[k] > o.price)]:
                        self.rests(o, False)
                        o.ex._fill(o, min(o.price, float(m.o[k])) if o.type == 0 else max(o.price, float(m.o[k])), int(m.t[k]) + 60)
        self.at = moment


# -- TA: lists with None where there is no value yet
def _columns(x):
    if len(x) and isinstance(x[0], dict):
        return tuple(np.array([r[k] for r in x], dtype=float) for k in FIELDS)
    c = np.array([math.nan if v is None else v for v in x], dtype=float)
    return c, c, c, c, c


def _flat(x):
    return [None if v != v else float(v) for v in x]


def _extreme(better):
    def f(x, n=0, field="Close"):       # of the n bars before the running one
        v = [r[field or "Close"] if isinstance(r, dict) else r for r in (x[max(len(x) - 1 - n, 0):-1] if n else x[:-1])]
        return better(v) if v else math.nan
    return f


class Indicators:
    Highest, Lowest = staticmethod(_extreme(max)), staticmethod(_extreme(min))

    def __init__(self, talib):
        self._t = talib

    def _of(self, name, values, *a, **k):
        """talib on what has a value"""
        q = [np.asarray(v, dtype=float) for v in values]
        if not len(q[0]):
            return np.array([])
        return getattr(self._t, name)(*q, *a, **k)

    def MA(self, x, n=9):
        return _flat(self._of("SMA", [_columns(x)[3]], int(n)))

    def EMA(self, x, n=9):
        return _flat(self._of("EMA", [_columns(x)[3]], int(n)))

    def RSI(self, x, n=14):
        return _flat(self._of("RSI", [_columns(x)[3]], int(n)))

    def ATR(self, x, n=14):
        return _flat(self._of("ATR", _columns(x)[1:4], int(n)))

    def OBV(self, x, *a):
        c = _columns(x)
        return _flat(self._of("OBV", [c[3], c[4]]))

    def MACD(self, x, fast=12, slow=26, signal=9):
        return [_flat(v) for v in self._of("MACD", [_columns(x)[3]], int(fast), int(slow), int(signal))]

    def BOLL(self, x, n=20, k=2):
        return [_flat(v) for v in self._of("BBANDS", [_columns(x)[3]], int(n), float(k), float(k), 0)]

    def KDJ(self, x, n=9, k=3, d=3):
        _, h, low, c, _ = _columns(x)
        out, p, q = ([], [], []), 50.0, 50.0
        for i in range(len(c)):
            if i < n - 1:
                for o in out:
                    o.append(None)
                continue
            a, b = h[i - n + 1:i + 1].max(), low[i - n + 1:i + 1].min()
            r = 50.0 if a == b else 100 * (c[i] - b) / (a - b)
            p = (p * (k - 1) + r) / k
            q = (q * (d - 1) + p) / d
            for o, v in zip(out, (p, q, 3 * p - 2 * q)):
                o.append(float(v))
        return list(out)

    def CMF(self, x, n=20):
        _, h, low, c, v = _columns(x)
        f = np.where(h == low, 0.0, (2 * c - h - low) / np.where(h == low, 1.0, h - low) * v)
        return _flat(self._of("SMA", [f], int(n)) / self._of("SMA", [v], int(n)))


def cross(a, b) -> int:
    """bars since a crossed b: positive when it went above, negative below, 0 when never"""
    k = 0
    for x, y in zip(reversed(list(a)), reversed(list(b))):
        if x is None or y is None or x != x or y != y:
            break
        if x < y:
            if k > 0:
                break
            k -= 1
        elif x > y:
            if k < 0:
                break
            k += 1
        else:
            break
    return k


class Picture:
    """a chart: takes everything, shows nothing"""

    def __call__(self, *a, **k):
        return self

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self


def platform(sim: Simulation, talib) -> dict:
    """the names a program finds"""
    e, clock, ta = sim.exchanges, sim.clock, Indicators(talib)
    nothing = lambda *a, **k: None      # noqa: E731

    def sleep(ms=0):
        clock.sleep(float(ms or 0) / 1000)

    def keep(*a):
        if len(sim.lines) < 40:
            sim.lines.append(" ".join(str(x) for x in a)[:200])

    def again(f, *a, **k):
        for _ in range(12):
            r = f(*a, **k)
            if r is not None and r is not False:
                return r
            clock.sleep(3)
        raise RuntimeError("_C: no answer")

    def cut(x, n=4):
        x, n = float(x), int(n)
        p = 10 ** abs(n)
        if n < 0:
            return float(int(x / p) * p)
        v = int(x * p + (1e-9 if x >= 0 else -1e-9)) / p
        return v

    def date(t=None, form="%Y-%m-%d %H:%M:%S"):
        sim.clock.ask("_D")
        if isinstance(t, str):
            t, form = None, t
        t = clock.now if t is None else float(t)
        return time.strftime(form if "%" in form else "%Y-%m-%d %H:%M:%S", time.gmtime(t / 1000 if t > 1e11 else t))

    def store(*a):
        if not a:
            return 1
        if a[0] is None:
            return sim.store.clear()
        if len(a) == 1:
            return json.loads(sim.store[a[0]], object_hook=Row) if a[0] in sim.store else None
        if a[1] is None:
            sim.store.pop(a[0], None)
        else:
            sim.store[a[0]] = json.dumps(a[1], default=float)
        return a[1]

    def order(kind):
        def f(*a):
            a = list(a)
            ex = a.pop(0) if a and isinstance(a[0], Exchange) else e[0]
            if not a:
                return None
            p = ex._m.last()
            if ex._futures:
                ex._direction = "sell" if kind else "buy"
            number = ex._place(kind, p if kind == 0 and not ex._futures else -1, a[0])
            return None if number is None else Row(price=p, amount=float(a[0]), Id=number)
        return f

    def contract(direction, kind):
        def f(ex, c=None, n=None, *a):
            if not isinstance(ex, Exchange):
                ex, c, n = e[0], ex, c
            ex._contract, ex._direction = str(c), direction
            number = ex._place(kind, -1, n)
            return None if number is None else Row(price=ex._m.last(), amount=float(n))
        return f

    def cover(direction, kind, side):
        def f(ex=None, c=None, *a):
            ex = ex if isinstance(ex, Exchange) else e[0]
            u = ex._b[side][0]
            if not u:
                return None
            ex._direction = direction
            ex._place(kind, -1, u if ex._coins else u / ex._value(ex._m.last()) * 0.999999)
            return Row(price=ex._m.last(), amount=u)
        return f

    def lines(a, b=None):
        if not hasattr(a, "__len__"):
            r = e[0].GetRecords()
            a, b = ta.EMA(r, a), ta.EMA(r, b)
        return cross(a, b)

    def withdraw(ex=None, *a):
        ex = ex if isinstance(ex, Exchange) else e[0]
        for q in ex.GetOrders():
            ex.CancelOrder(q.Id)
        return True

    picture = Picture()
    library = Row(Buy=order(0), Sell=order(1), GetAccount=lambda ex=None, *a: (ex if isinstance(ex, Exchange) else e[0]).GetAccount(), CancelPendingOrders=withdraw, Cross=lines, OpenLong=contract("buy", 0), OpenShort=contract("sell", 1),
                  CoverLong=cover("closebuy", 1, "long"), CoverShort=cover("closesell", 0, "short"), PlotLine=nothing, PlotRecords=nothing, PlotFlag=nothing, PlotHLine=nothing, PlotTitle=nothing, GetCfg=picture)
    names = {"exchange": e[0], "exchanges": e, "TA": ta, "talib": talib, "ext": library, "Sleep": sleep, "_C": again, "_N": cut, "_D": date, "_G": store, "_Cross": cross, "_T": lambda x, *a: x, "_CDelay": nothing,
             "Log": keep, "LogError": keep, "Chart": picture, "KLineChart": picture, "GetCommand": lambda: sim.ask("GetCommand"), "Exchange": lambda *a: e[0], "GetMeta": nothing, "GetLastError": lambda: "", "HttpQuery": nothing, "HttpQuery_Go": lambda *a: Row(wait=lambda *t: (None, True)),
             "Mail": nothing, "Mail_Go": lambda *a: Row(wait=nothing), "Dial": nothing, "DBExec": lambda *a: Row(columns=[], values=[]), "Unix": lambda: int(clock.now), "UnixNano": lambda: int(clock.now * 1e9), "IsVirtual": lambda: True, "Version": lambda: "3.6",
             "GetOS": lambda: "linux", "GetPid": lambda: "1", "UUID": lambda: "00000000-0000-4000-8000-000000000001", "MD5": lambda *a: "", "Encode": lambda *a: "", "HMAC": lambda *a: "", "null": None, "true": True, "false": False}
    names |= {"time": time, "json": json, "math": math, "random": random, "datetime": datetime, "re": re, "types": types, "np": np}       # what programs use without an import of their own
    names |= {"xrange": range, "unicode": str, "basestring": str, "long": int, "raw_input": lambda *a: "", "reduce": functools.reduce, "unichr": chr}
    for n, k in (("ListType", list), ("DictType", dict), ("TupleType", tuple), ("StringType", str), ("UnicodeType", str), ("IntType", int), ("LongType", int), ("FloatType", float), ("BooleanType", bool)):
        setattr(types, n, k)        # Python 2
    for n in ("LogProfit", "LogProfitReset", "LogStatus", "LogReset", "LogVacuum", "EnableLog", "EnableLogLocal", "SetFailover", "SetErrorFilter", "Hash"):
        names[n] = nothing
    return names | NUMBERS | {"PERIOD_" + k: v for k, v in PERIODS.items()}


def guess(name: str):
    """[ASKED-ARGS] an argument the page does not list, by its name"""
    k = name.lower()
    for rx, v in ((r"interval|sleep|delay|tick|wait", 1000), (r"lever|margin", 10), (r"amount|lot|qty|size|vol", 0.1), (r"ratio|rate|percent|pct|slip|fee", 0.01), (r"fast|short", 7), (r"slow|long", 21), (r"period|len|num|count|max", 14),
                  (r"^is|^use|enable|debug|reset|open", False)):
        if re.search(rx, k):
            return v
    return 1


def unknown(text: str, known) -> list:
    """names the program reads as plain values and nobody sets"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    made, read, parts = set(known) | set(dir(builtins)), [], set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            if isinstance(n.ctx, ast.Load):
                read.append(n.id)
            else:
                made.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            made.add(n.name)
        elif isinstance(n, ast.arg):
            made.add(n.arg)
        elif isinstance(n, ast.alias):
            made.add((n.asname or n.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            made.add(n.name)
        for sub in (getattr(n, "func", None), getattr(n, "value", None) if isinstance(n, (ast.Attribute, ast.Subscript)) else None):
            if isinstance(sub, ast.Name):
                parts.add(sub.id)       # called, or a thing with parts: no number
    return [x for x in dict.fromkeys(read) if x not in made and x not in parts and x != "__name__"]
