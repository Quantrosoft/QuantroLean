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
"""Interactive Brokers for programs in Python on the simulated account of exchange.py, after the public descriptions of its API: ib_insync and its
successor ib_async (IB, contracts, orders, trades, events, util) and ibapi (EClient, EWrapper).

[MULTIPLIER] A futures contract is its multiplier's worth of the market behind it; the program sees contracts.
[ONE-ROUND] Events and callbacks come when the program lets its connection work: in ib.sleep, waitOnUpdate, run and in asyncio waits, or in the thread
that runs EClient.run - after the call that caused them, as in the real thing.
[NO-OPTIONS] There are no options here: their contracts are not found.
[WAITS-FOR-TRANSMIT] An order with transmit=False waits for the one that completes its bracket."""
from __future__ import annotations

import asyncio
import collections
import dataclasses
import datetime as dt
import decimal
import logging
import math
import re
import sys
import time
import types

import numpy as np
import pandas as pd

from . import exchange as ex
from .quiet import Quiet

POINTS = {"ES": 50, "MES": 5, "NQ": 20, "MNQ": 2, "YM": 5, "MYM": 0.5, "RTY": 50, "M2K": 5, "CL": 1000, "MCL": 100, "QM": 500, "GC": 100, "MGC": 10, "SI": 5000, "SIL": 1000, "NG": 10000, "HG": 25000, "PL": 50, "ZB": 1000, "ZN": 1000, "ZF": 1000, "ZT": 2000, "DAX": 25, "FDAX": 25, "FDXM": 5, "FDXS": 1, "ESTX50": 10, "Z": 10,
          "NKD": 5, "HSI": 50, "MHI": 10, "EUR": 125000, "6E": 125000, "GBP": 62500, "6B": 62500, "JPY": 12500000, "6J": 12500000, "AUD": 100000, "6A": 100000, "CAD": 100000, "6C": 100000, "CHF": 125000, "BRR": 5, "MBT": 0.1, "BTC": 5}
KINDS = {"MKT": "market", "MARKET": "market", "LMT": "limit", "STP": "stop", "STP LMT": "stop_limit", "STPLMT": "stop_limit", "TRAIL": "trail", "TRAIL LIMIT": "trail", "MIT": "target", "LIT": "target_limit", "MOC": "market", "MOO": "market", "LOC": "limit", "LOO": "limit", "MKT PRT": "market", "MTL": "market", "MIDPRICE": "market", "REL": "market", "PEG MKT": "market",
         "PEG MID": "market", "SNAP MKT": "market", "SNAP MID": "market", "ADAPTIVE": "market"}
SPANS = {"S": 1, "D": 86400, "W": 604800, "M": 2592000, "Y": 31536000}
UNSET, UNSET_INT = sys.float_info.max, 2 ** 31 - 1


class Unknown(Exception):
    pass


def number(x):
    return None if x in (None, "", UNSET, UNSET_INT) or isinstance(x, float) and x != x else float(x)


MONEY = {"EUR", "GBP", "AUD", "NZD", "USD", "CAD", "CHF", "JPY", "SEK", "NOK", "DKK", "MXN", "ZAR", "TRY", "PLN", "HUF", "CZK", "SGD", "HKD", "CNH"}
CFD_NAMES = {"IBUS500": "US500", "IBUS30": "US30", "IBUST100": "NAS100", "IBDE40": "GER40", "IBDE30": "GER40", "IBGB100": "UK100", "IBJP225": "JPN225", "IBAU200": "AUS200", "IBEU50": "EUSTX50", "IBFR40": "FRA40",
             "IBUS2000": "US2000", "IBXAUUSD": "XAUUSD", "IBXAGUSD": "XAGUSD"}


class Core:
    account, ask = None, staticmethod(lambda question=None: 0.0)
    orders: dict = {}       # IB's number -> (contract, order, the account's order)
    pending: dict = {}      # [WAITS-FOR-TRANSMIT]
    next_id = 1

    def resolve(self, contract) -> tuple:
        """(the account's name for a contract, its multiplier)"""
        kind, symbol = str(contract.secType or "STK").upper(), str(contract.symbol or contract.localSymbol or "").upper()
        if kind in ("OPT", "FOP", "BAG", "WAR", "IOPT") or not symbol:
            raise Unknown(f"No security definition has been found for the request ({kind} {symbol})")
        if kind == "CASH":
            name = symbol.replace(".", "") if "." in symbol or len(symbol) == 6 else symbol + str(contract.currency or "USD").upper()
            return name, 1.0
        if kind == "CRYPTO":
            return symbol + "/USD", 1.0
        if kind in ("FUT", "CONTFUT"):
            if symbol not in POINTS:
                symbol = re.sub(r"[FGHJKMNQUVXZ]\d{1,2}$", "", symbol) or symbol
            given = number(contract.multiplier) if contract.multiplier not in ("", None) else None
            name = {"6E": "EURUSD", "EUR": "EURUSD", "6B": "GBPUSD", "GBP": "GBPUSD", "6J": "USDJPY", "JPY": "USDJPY", "6A": "AUDUSD", "AUD": "AUDUSD", "6C": "USDCAD", "CAD": "USDCAD", "BRR": "BTC/USD", "MBT": "BTC/USD", "BTC": "BTC/USD"}.get(symbol, symbol)
            return name, given or float(POINTS.get(symbol, 1.0))
        if kind == "CFD" and symbol in CFD_NAMES:
            return CFD_NAMES[symbol], 1.0
        if kind == "CFD" and symbol in MONEY and str(contract.currency or "USD").upper() in MONEY:       # CFD("EUR", currency="USD") is the pair
            return symbol + str(contract.currency or "USD").upper(), 1.0
        return symbol, 1.0

    def market(self, contract) -> ex.Market:
        return self.account.market(self.resolve(contract)[0])

    def view(self, m, rth) -> ex.Market:
        return m.hours() if rth and not m.pair else m

    def history(self, contract, end, duration, size, rth) -> tuple:
        """(rows, seconds of a bar)"""
        m = self.view(self.market(contract), rth)
        got = re.fullmatch(r"\s*(\d+)\s*(sec|min|hour|day|week|month|s|m|h|d|w)\w*\s*", str(size).lower())
        if not got:
            raise Unknown(f"Historical bar size setting is invalid: {size}")
        seconds = max(int(got[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[got[2][0]] * (43200 if got[2] == "month" else 1), 60)
        span = re.fullmatch(r"\s*(\d+)\s*([A-Za-z]?)\w*\s*", str(duration))
        if not span:
            raise Unknown(f"Invalid duration: {duration}")
        count, unit = int(span[1]), (span[2] or "S").upper()
        key = (m.name, seconds)
        self.account.asked[key] = self.account.asked.get(key, 0) + 1
        self.ask((m.name, seconds, str(duration), str(end)))
        until = min(self.moment(end) or self.account.now, self.account.now)
        i = min(int(np.searchsorted(m.t, math.floor(until), side="right")) - 1, m.i)
        if i < 0:
            return np.empty((0, 6)), seconds
        if unit == "D":       # so many days of trading, the one under way among them
            first = m.table(86400)[0]
            k = int(np.searchsorted(first, i, side="right")) - 1
            since = float(m.t[first[max(k - count + 1, 0)]])
        else:
            since = until - count * SPANS.get(unit, 1)
            if unit == "S":
                since = min(since, float(m.t[max(i - count // 60, 0)]))
        first, stamp = m.table(seconds)[:2]
        a = int(np.searchsorted(m.t[first], math.ceil(since), side="left"))
        rows = m.candles(seconds, None, float(stamp[min(a, len(stamp) - 1)]), until if until < self.account.now else None)
        if m.share and 1800 < seconds < 86400 and len(rows):      # the first bar of a session is stamped with the open
            wall = (rows[:, 0] + self.east()) % 86400
            rows[(wall < 34200) & (wall + seconds > 34200), 0] += (34200 - wall)[(wall < 34200) & (wall + seconds > 34200)]
        return rows, seconds

    def moment(self, value):
        if value in (None, ""):
            return None
        if isinstance(value, dt.datetime):
            return (value if value.tzinfo else value.replace(tzinfo=ex.NEW_YORK)).timestamp()
        if isinstance(value, dt.date):
            return dt.datetime.combine(value, dt.time(23, 59, 59), ex.NEW_YORK).timestamp()
        m = re.match(r"\s*(\d{4})-?(\d\d)-?(\d\d)[ -]*(?:(\d\d):(\d\d):?(\d\d)?)?\s*(\S+)?", str(value))
        if not m:
            return None
        parts = [int(x) if x else 0 for x in m.groups()[:6]]
        if m[4] is None:
            parts[3:] = [23, 59, 59]
        zone = dt.timezone.utc if m[7] and re.match(r"UTC|GMT|Z", m[7]) else ex.NEW_YORK
        return dt.datetime(*parts, tzinfo=zone).timestamp()

    # ---- money
    def values(self) -> dict:
        self.ask("account")
        a = self.account
        equity, held = a.equity(), sum(p.quantity * p.market.price * a.rate(p.market) for p in a.positions.values())
        gross, free = sum(abs(p.quantity) * p.market.price * a.rate(p.market) for p in a.positions.values()), max(a.free(), 0.0)
        out = {"NetLiquidation": equity, "TotalCashValue": equity - held, "CashBalance": equity - held, "TotalCashBalance": equity - held, "SettledCash": equity - held, "AvailableFunds": free, "FullAvailableFunds": free, "ExcessLiquidity": free, "BuyingPower": free * 4, "EquityWithLoanValue": equity, "GrossPositionValue": gross, "UnrealizedPnL": equity - a.cash,
               "RealizedPnL": a.cash - a.first, "InitMarginReq": a.bound(), "MaintMarginReq": a.bound(), "FullInitMarginReq": a.bound(), "FullMaintMarginReq": a.bound(), "NetLiquidationByCurrency": equity, "StockMarketValue": held, "Cushion": free / equity if equity else 0.0}
        return {k: f"{v:.2f}" for k, v in out.items()}

    def holdings(self) -> list:
        """[(contract, position, average cost, price, value, gain)] in the program's contracts"""
        self.ask("positions")
        out = []
        for p in self.account.positions.values():
            if p.quantity:
                contract, many = self.known.get(p.market.name) or (Contract(symbol=p.name, secType="STK", exchange="SMART", currency="USD"), 1.0)
                q = p.quantity / many
                out.append((contract, round(q, 8), p.average * many, p.market.price, p.quantity * p.market.price, self.account.profit(p)))
        return out

    known: dict = {}        # market -> (contract, multiplier) as last traded

    # ---- orders
    def place(self, contract, order) -> tuple:
        """(the account's order or None, why not)"""
        n = int(order.orderId)
        old = self.orders.get(n)
        if old and old[2] is not None:      # another price for an order that waits
            o = old[2]
            if o.open:
                many = self.resolve(contract)[1]
                kind = KINDS.get(str(order.orderType).upper(), o.kind)
                o.quantity = float(order.totalQuantity) * many
                for name, x in (("price", order.lmtPrice), ("stop", order.auxPrice if kind != "trail" else None)):
                    if number(x) and getattr(o, name) is not None:
                        setattr(o, name, number(x))
                if kind != o.kind and kind == "market":
                    self.account.cancel(o.id)
                    self.orders.pop(n)
                    return self._place(contract, order)
            self.orders[n] = (contract, order, o)
            return o, None
        if order.transmit is False:
            self.pending[n] = (contract, order)
            return None, None
        if order.parentId and int(order.parentId) in self.pending:
            for k in [int(order.parentId)] + [k for k, (_, x) in self.pending.items() if int(x.parentId or 0) == int(order.parentId)]:
                first = self.pending.pop(k, None)
                if first:
                    o, why = self._place(*first)
                    if why:
                        self.failed.append((k, why))
        return self._place(contract, order)

    failed: list = []

    def _place(self, contract, order) -> tuple:
        n, a = int(order.orderId), self.account
        try:
            name, many = self.resolve(contract)
        except Unknown as e:
            return None, (200, str(e))
        kind, side = KINDS.get(str(order.orderType).upper().strip()), {"BUY": 1, "SELL": -1, "SSHORT": -1}.get(str(order.action).upper())
        if kind is None or side is None:
            return None, (387, f"Unsupported order type for this exchange and security type: {order.action} {order.orderType}")
        m = a.market(name)
        quantity, cash = (number(order.totalQuantity) or 0.0) * many, number(order.cashQty)
        limit, aux, tif = number(order.lmtPrice), number(order.auxPrice), str(order.tif or "DAY").upper()
        extra: dict = {}
        if kind == "trail":
            percent = number(order.trailingPercent)
            extra = {"trail_percent": percent} if percent else {"trail": aux or 0}
        kind_word = str(order.orderType).upper().strip()
        if kind_word in ("MOC", "LOC", "MOO", "LOO") or tif == "OPG":
            s = next(s for s in ex.sessions(a.now, 2) if kind_word in ("MOC", "LOC") or s[1] > a.now)
            extra |= {"at_open": True, "due": s[2] - 60 if kind_word in ("MOC", "LOC") else s[1]}
        if tif == "DAY" and kind != "market":
            extra["expires"] = ex.sessions(a.now)[0][2] if m.share else (math.floor((a.now + self.east() + 25200) / 86400) + 1) * 86400 - 25200 - self.east()
        elif tif == "GTD":
            extra["expires"] = self.moment(order.goodTillDate)
        if order.goodAfterTime:
            extra |= {"at_open": True, "due": self.moment(order.goodAfterTime)}
        parent = self.orders.get(int(order.parentId or 0))
        above = parent[2] if parent else None
        if above is not None:
            extra |= {"parent": above.id, "group": f"p{order.parentId}"}
        if order.ocaGroup:
            extra["group"] = "oca" + str(order.ocaGroup)
        try:
            o = a.order(name, side, quantity or None, kind, money=cash if not quantity else None, price=limit if kind in ("limit", "stop_limit", "target_limit") else None, stop=aux if kind in ("stop", "stop_limit", "target", "target_limit") else None, tif=tif.lower(), tag=str(n), held=above is not None and above.open, note={"many": many}, **extra)
        except ex.Refused as e:
            return None, (201, "Order rejected - reason:" + str(e.args[1]))
        self.orders[n] = (contract, order, o)
        self.known[m.name] = (contract, many)
        return o, None

    def east(self) -> float:
        """seconds New York's clock is ahead of UTC"""
        return ex.NEW_YORK.utcoffset(dt.datetime.fromtimestamp(self.account.now, dt.timezone.utc).replace(tzinfo=None)).total_seconds()

    def cancel(self, n) -> None:
        self.pending.pop(int(n), None)
        got = self.orders.get(int(n))
        if got and got[2] is not None:
            self.account.cancel(got[2].id)

    @staticmethod
    def status(o) -> str:
        return {"new": "Submitted" if o.kind in ("limit", "market") else "PreSubmitted", "held": "PreSubmitted", "filled": "Filled", "canceled": "Cancelled", "expired": "Cancelled", "rejected": "Inactive"}[o.status]


# ---- records
class Record:
    """fields with their defaults, given by place or by name; a dataclass to those who ask, so that DataFrame(bars) has a column for each field"""
    FIELDS: tuple = ()

    def __init_subclass__(cls, **k):
        super().__init_subclass__(**k)
        cls.__dataclass_fields__ = dataclasses.make_dataclass(cls.__name__, [(n, object, None) for n, _ in cls.FIELDS]).__dataclass_fields__

    def __init__(self, *a, **words):
        for k, v in self.FIELDS:
            setattr(self, k, [] if v == [] else v)
        for (k, _), v in zip(self.FIELDS, a):
            setattr(self, k, v)
        for k, v in words.items():
            setattr(self, k, v)

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(f'{k}={getattr(self, k)!r}' for k, v in self.FIELDS if getattr(self, k, v) != v)})"

    def dict(self):     # noqa: A003
        return {k: getattr(self, k) for k, _ in self.FIELDS}

    def nonDefaults(self):
        return {k: getattr(self, k) for k, v in self.FIELDS if getattr(self, k) != v}

    def tuple(self):        # noqa: A003
        return tuple(self.dict().values())

    def update(self, *a, **words):
        for x in a:
            self.__dict__.update(x.__dict__)
        self.__dict__.update(words)
        return self


class Contract(Record):
    FIELDS = (("secType", ""), ("conId", 0), ("symbol", ""), ("lastTradeDateOrContractMonth", ""), ("strike", 0.0), ("right", ""), ("multiplier", ""), ("exchange", ""), ("primaryExchange", ""), ("currency", ""), ("localSymbol", ""), ("tradingClass", ""), ("includeExpired", False), ("secIdType", ""), ("secId", ""), ("comboLegsDescrip", ""),
              ("comboLegs", []), ("deltaNeutralContract", None))

    @staticmethod
    def create(**k):
        return Contract(**k)

    def __eq__(self, other):
        return isinstance(other, Contract) and (self.secType, self.symbol, self.lastTradeDateOrContractMonth, self.strike, self.right, self.currency) == (other.secType, other.symbol, other.lastTradeDateOrContractMonth, other.strike, other.right, other.currency)

    def __hash__(self):
        return hash((self.secType, self.symbol, self.lastTradeDateOrContractMonth, self.strike, self.right))

    def isHashable(self):
        return True

    primaryExch = property(lambda self: self.primaryExchange, lambda self, v: setattr(self, "primaryExchange", v))


def contract_of(kind, *names):
    """a class like Stock(symbol, exchange, currency)"""
    def __init__(self, *a, **words):
        Contract.__init__(self, secType=kind, **{**dict(zip(names, a)), **words})
    return __init__


Stock = type("Stock", (Contract,), {"__init__": contract_of("STK", "symbol", "exchange", "currency")})
Future = type("Future", (Contract,), {"__init__": contract_of("FUT", "symbol", "lastTradeDateOrContractMonth", "exchange", "localSymbol", "multiplier", "currency")})
ContFuture = type("ContFuture", (Contract,), {"__init__": contract_of("CONTFUT", "symbol", "exchange", "localSymbol", "multiplier", "currency")})
Index = type("Index", (Contract,), {"__init__": contract_of("IND", "symbol", "exchange", "currency")})
CFD = type("CFD", (Contract,), {"__init__": contract_of("CFD", "symbol", "exchange", "currency")})
Crypto = type("Crypto", (Contract,), {"__init__": contract_of("CRYPTO", "symbol", "exchange", "currency")})
Commodity = type("Commodity", (Contract,), {"__init__": contract_of("CMDTY", "symbol", "exchange", "currency")})
Option = type("Option", (Contract,), {"__init__": contract_of("OPT", "symbol", "lastTradeDateOrContractMonth", "strike", "right", "exchange", "multiplier", "currency")})
FuturesOption = type("FuturesOption", (Contract,), {"__init__": contract_of("FOP", "symbol", "lastTradeDateOrContractMonth", "strike", "right", "exchange", "multiplier", "currency")})
Bag = type("Bag", (Contract,), {"__init__": contract_of("BAG")})


class Forex(Contract):
    def __init__(self, pair="", exchange="IDEALPRO", symbol="", currency="", **words):
        super().__init__(secType="CASH", symbol=symbol or pair[:3], currency=currency or pair[3:], exchange=exchange, **words)

    def pair(self):
        return self.symbol + self.currency


class ComboLeg(Record):
    FIELDS = (("conId", 0), ("ratio", 0), ("action", ""), ("exchange", ""), ("openClose", 0), ("shortSaleSlot", 0), ("designatedLocation", ""), ("exemptCode", -1))


class TagValue(Record):
    FIELDS = (("tag", ""), ("value", ""))


class Order(Record):
    FIELDS = (("orderId", 0), ("clientId", 0), ("permId", 0), ("action", ""), ("totalQuantity", 0.0), ("orderType", ""), ("lmtPrice", UNSET), ("auxPrice", UNSET), ("tif", ""), ("activeStartTime", ""), ("activeStopTime", ""), ("ocaGroup", ""), ("ocaType", 0), ("orderRef", ""), ("transmit", True), ("parentId", 0), ("blockOrder", False), ("sweepToFill", False),
              ("displaySize", 0), ("triggerMethod", 0), ("outsideRth", False), ("hidden", False), ("goodAfterTime", ""), ("goodTillDate", ""), ("rule80A", ""), ("allOrNone", False), ("minQty", UNSET_INT), ("percentOffset", UNSET), ("overridePercentageConstraints", False), ("trailStopPrice", UNSET), ("trailingPercent", UNSET), ("faGroup", ""), ("account", ""),
              ("algoStrategy", ""), ("algoParams", []), ("whatIf", False), ("conditions", []), ("cashQty", UNSET), ("usePriceMgmtAlgo", None), ("eTradeOnly", False), ("firmQuoteOnly", False), ("lmtPriceOffset", UNSET), ("adjustedOrderType", ""), ("triggerPrice", UNSET), ("adjustedStopPrice", UNSET), ("orderComboLegs", []))

    def __hash__(self):
        return id(self)

    def __eq__(self, other):
        return self is other


def order_of(kind, *names):
    def __init__(self, *a, **words):
        Order.__init__(self, orderType=kind, **{**dict(zip(names, a)), **words})
    return __init__


MarketOrder = type("MarketOrder", (Order,), {"__init__": order_of("MKT", "action", "totalQuantity")})
LimitOrder = type("LimitOrder", (Order,), {"__init__": order_of("LMT", "action", "totalQuantity", "lmtPrice")})
StopOrder = type("StopOrder", (Order,), {"__init__": order_of("STP", "action", "totalQuantity", "auxPrice")})
StopLimitOrder = type("StopLimitOrder", (Order,), {"__init__": order_of("STP LMT", "action", "totalQuantity", "lmtPrice", "auxPrice")})
BracketOrder = collections.namedtuple("BracketOrder", "parent takeProfit stopLoss")
Position = collections.namedtuple("Position", "account contract position avgCost")
PortfolioItem = collections.namedtuple("PortfolioItem", "contract position marketPrice marketValue averageCost unrealizedPNL realizedPNL account")
AccountValue = collections.namedtuple("AccountValue", "account tag value currency modelCode")
Fill = collections.namedtuple("Fill", "contract execution commissionReport time")
TradeLogEntry = collections.namedtuple("TradeLogEntry", "time status message errorCode")


class Execution(Record):
    FIELDS = (("execId", ""), ("time", None), ("acctNumber", "DU000001"), ("exchange", "SMART"), ("side", ""), ("shares", 0.0), ("price", 0.0), ("permId", 0), ("clientId", 0), ("orderId", 0), ("liquidation", 0), ("cumQty", 0.0), ("avgPrice", 0.0), ("orderRef", ""), ("evRule", ""), ("evMultiplier", 0.0), ("modelCode", ""), ("lastLiquidity", 0))


class CommissionReport(Record):
    FIELDS = (("execId", ""), ("commission", 0.0), ("currency", "USD"), ("realizedPNL", 0.0), ("yield_", 0.0), ("yieldRedemptionDate", 0))


class BarData(Record):
    FIELDS = (("date", None), ("open", 0.0), ("high", 0.0), ("low", 0.0), ("close", 0.0), ("volume", 0.0), ("average", 0.0), ("barCount", 0))
    wap = property(lambda self: self.average)

    def __init__(self, date=None, open=0.0, high=0.0, low=0.0, close=0.0, volume=0.0, average=0.0, barCount=0, **more):     # noqa: A002 - as Record's, without its loops: a program makes millions
        self.date, self.open, self.high, self.low, self.close, self.volume, self.average, self.barCount = date, open, high, low, close, volume, average, barCount
        for k, v in more.items():
            setattr(self, k, v)


class Event:
    """ib_insync's events: += a function, emit calls it; a function that fails is told in its log ("caused exception for event") and the program goes on"""

    failed = staticmethod(lambda e: None)       # the runner notes it

    def __init__(self, name="", *a):
        self.name_, self.slots = name, []

    def __iadd__(self, f):
        self.slots.append(f)
        return self

    def __isub__(self, f):
        if f in self.slots:
            self.slots.remove(f)
        return self

    def connect(self, f, *a, **k):
        return self.__iadd__(f)

    def disconnect(self, f, *a, **k):
        return self.__isub__(f)

    def clear(self):
        self.slots.clear()

    def emit(self, *a):
        for f in list(self.slots):
            try:
                out = f(*a)
                if asyncio.iscoroutine(out):
                    try:
                        asyncio.get_running_loop().create_task(out)
                    except RuntimeError:
                        asyncio.get_event_loop_policy().get_event_loop().run_until_complete(out)
            except Exception as e:  # noqa: BLE001 - whatever a listener dies of
                Event.failed(e)

    __call__ = emit

    def __len__(self):
        return len(self.slots)

    def __bool__(self):
        return True

    def __contains__(self, f):
        return f in self.slots


# ---- ib_insync
class OrderStatus:
    PendingSubmit, PendingCancel, PreSubmitted, Submitted, ApiPending, ApiCancelled, Cancelled, Filled, Inactive = "PendingSubmit", "PendingCancel", "PreSubmitted", "Submitted", "ApiPending", "ApiCancelled", "Cancelled", "Filled", "Inactive"
    DoneStates, ActiveStates = {"Filled", "Cancelled", "ApiCancelled", "Inactive"}, {"PendingSubmit", "ApiPending", "PreSubmitted", "Submitted"}

    def __init__(self, trade=None, **k):
        self._trade, self.permId, self.parentId, self.clientId, self.whyHeld, self.mktCapPrice = trade, 0, 0, 0, "", 0.0
        self.__dict__.update(k)

    def _of(self, name):
        o = self._trade.made if self._trade else None
        return getattr(o, name) if o is not None else 0.0

    @property
    def status(self):
        t = self._trade
        return "Inactive" if t.why else "PendingSubmit" if t.made is None else Core.status(t.made)

    orderId = property(lambda self: self._trade.order.orderId)
    filled = property(lambda self: self._of("filled") / self._trade.many)
    remaining = property(lambda self: (self._trade.order.totalQuantity or 0.0) - self.filled)
    avgFillPrice = lastFillPrice = property(lambda self: self._of("average"))

    def __repr__(self):
        return f"OrderStatus(orderId={self.orderId}, status='{self.status}', filled={self.filled}, remaining={self.remaining}, avgFillPrice={self.avgFillPrice})"


class Trade:
    events = ("statusEvent", "modifyEvent", "fillEvent", "filledEvent", "commissionReportEvent", "cancelEvent", "cancelledEvent")

    def __init__(self, contract=None, order=None, orderStatus=None, fills=None, log=None):
        self.contract, self.order, self.fills, self.log, self.advancedError = contract, order, fills or [], log or [], ""
        self.why, self.many, self._orderStatus = None, 1.0, orderStatus
        self.orderStatus = orderStatus or OrderStatus(self)
        for e in self.events:
            setattr(self, e, Event(e))

    @property
    def made(self):
        got = Core.orders.get(int(self.order.orderId))
        return got[2] if got else None

    def isActive(self):
        return self.orderStatus.status in OrderStatus.ActiveStates

    def isDone(self):
        return self.orderStatus.status in OrderStatus.DoneStates

    def isWorking(self):
        return self.orderStatus.status in ("PreSubmitted", "Submitted")

    def filled(self):
        return self.orderStatus.filled

    def remaining(self):
        return self.orderStatus.remaining

    def __repr__(self):
        return f"Trade(contract={self.contract!r}, order={self.order!r}, orderStatus={self.orderStatus!r}, fills={self.fills!r})"


class BarDataList(list):
    """[LAZY-BARS] the bars of a request. Those of the history are numbers until somebody looks at one: util.df(bars), what most programs do with them, makes its
    table of the numbers (1754 bars: 3 ms instead of 45)"""
    _rows = None

    def __init__(self, *a, **k):
        super().__init__(*a)
        self.updateEvent = Event("updateEvent")
        self.__dict__.update(k)

    def _give(self, rows, seconds, form):
        self._rows, self._how = rows, (seconds, form)

    def _fill(self):
        rows, self._rows = self._rows, None
        if rows is not None:
            seconds, form = self._how
            list.extend(self, bars_of(rows, seconds, lambda t, s: bar_date(t, s, form)))

    def _table(self):
        """the DataFrame of the bars, as one of their fields would be"""
        rows, (seconds, form) = self._rows, self._how
        if seconds >= 86400:
            date = pd.Series([bar_date(x, seconds) for x in rows[:, 0].tolist()], dtype=object)
        else:
            date = pd.DatetimeIndex((rows[:, 0] * 1e9).astype("int64"), tz="UTC").tz_convert(dt.timezone.utc if form == 2 else ex.NEW_YORK)
        o, h, lo, c, v = (rows[:, k].copy() for k in range(1, 6))
        return pd.DataFrame({"date": date, "open": o, "high": h, "low": lo, "close": c, "volume": v, "average": [round(x, 6) for x in ((o + h + lo + c) / 4).tolist()], "barCount": v.astype("int64")})

    def __len__(self):
        return list.__len__(self) if self._rows is None else len(self._rows)


def _looks(name):
    plain = getattr(list, name)

    def call(self, *a, **k):
        if self._rows is not None:
            self._fill()
        return plain(self, *a, **k)
    call.__name__ = name
    return call


for _n in ("__getitem__ __setitem__ __delitem__ __iter__ __reversed__ __contains__ __add__ __iadd__ __mul__ __rmul__ __imul__ __eq__ __ne__ __lt__ __le__ __gt__ __ge__ __repr__ append clear copy count extend index "
           "insert pop remove reverse sort").split():
    setattr(BarDataList, _n, _looks(_n))
BarDataList.__radd__ = lambda self, other: other + self[:]      # list + bars reads the list's own memory otherwise


class Ticker:
    """a contract's prices as they are when somebody looks"""

    def __init__(self, contract=None, core=None):
        self.contract, self._core, self.updateEvent, self.ticks, self.domBids, self.domAsks, self.modelGreeks, self.bidGreeks, self.askGreeks, self.lastGreeks, self.halted = contract, core, Event("updateEvent"), [], [], [], None, None, None, None, 0.0
        try:
            self._m = core.market(contract)
        except Unknown:
            self._m = None

    def _p(self, half=0.0):
        if self._m is None:
            return math.nan
        key = (self._m.name, 60)
        self._core.account.asked[key] = self._core.account.asked.get(key, 0) + 1
        self._core.ask(("ticker", self._m.name))
        return round(self._m.price + half * self._m.tick, 8)

    def _day(self, k, before=False):
        rows = self._m.candles(86400, 2) if self._m else []
        return float(rows[0 if before else -1][k]) if len(rows) > before else math.nan

    last = markPrice = property(lambda self: self._p())
    bid, ask = property(lambda self: self._p(-0.5)), property(lambda self: self._p(0.5))
    bidSize = askSize = lastSize = property(lambda self: 100.0 if self._m else math.nan)
    close = property(lambda self: self._day(4, True))
    open, high, low, volume = (property(lambda self, k=k: self._day(k)) for k in (1, 2, 3, 5))
    time = rtTime = property(lambda self: dt.datetime.fromtimestamp(self._core.account.now, dt.timezone.utc))

    def marketPrice(self):
        return self._p()

    def midpoint(self):
        return self._p()

    def hasBidAsk(self):
        return self._m is not None

    def __repr__(self):
        return f"Ticker(contract={self.contract!r}, last={self.last})"


DATES: dict = {}


def bar_date(stamp, seconds, form=1):
    key = (stamp, seconds >= 86400, form == 2)
    d = DATES.get(key)
    if d is None:
        if len(DATES) > 400000:
            DATES.clear()
        d = dt.datetime.fromtimestamp(stamp, dt.timezone.utc if key[1] or key[2] else ex.NEW_YORK)
        d = DATES[key] = d.date() if key[1] else d
    return d


def bars_of(rows, seconds, date) -> list:
    return [BarData(date(r[0], seconds), r[1], r[2], r[3], r[4], r[5], round((r[1] + r[2] + r[3] + r[4]) / 4, 6), int(r[5])) for r in rows.tolist()]


class IBClient:
    def __init__(self, ib):
        self.ib, self.clientId, self.host, self.port = ib, 1, "127.0.0.1", 7497

    def getReqId(self):
        Core.next_id += 1
        return Core.next_id

    def updateReqId(self, n):
        Core.next_id = max(Core.next_id, n)

    def isConnected(self):
        return self.ib.connected

    def isReady(self):
        return self.ib.connected

    def serverVersion(self):
        return 176

    def getAccounts(self):
        return ["DU000001"]

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(name)


class EitherWay:
    """IB.run() and ib.run()"""

    def __init__(self, own, plain):
        self.own, self.plain = getattr(own, "own", own), plain

    def __get__(self, it, kind=None):
        return self.plain if it is None else self.own.__get__(it, kind)


class IB:
    core = Core()
    events = ("connectedEvent", "disconnectedEvent", "updateEvent", "pendingTickersEvent", "barUpdateEvent", "newOrderEvent", "orderModifyEvent", "cancelOrderEvent", "openOrderEvent", "orderStatusEvent", "execDetailsEvent", "commissionReportEvent", "updatePortfolioEvent", "positionEvent", "accountValueEvent", "accountSummaryEvent", "pnlEvent", "pnlSingleEvent",
              "scannerDataEvent", "tickNewsEvent", "newsBulletinEvent", "errorEvent", "timeoutEvent")
    RequestTimeout, RaiseRequestErrors, MaxSyncedSubAccounts, TimezoneTWS = 0, False, 50, None

    def __init__(self, *a, **k):
        self.connected, self.client, self.wrapper, self._trades, self._tickers, self._live, self._news, self._last, self._pump = False, IBClient(self), Quiet("wrapper"), {}, {}, [], [], None, None
        for e in self.events:
            setattr(self, e, Event(e))
        self.core.account.listeners.append(self._changed)

    # ---- the connection
    def connect(self, host="127.0.0.1", port=7497, clientId=1, timeout=4, readonly=False, account="", *a, **k):
        self.connected, self.client.clientId, self.client.host, self.client.port = True, clientId, host, port
        self.connectedEvent.emit()
        return self

    async def connectAsync(self, *a, **k):
        self.connect(*a, **k)
        self._work()
        return self

    def _work(self):
        """[ONE-ROUND] in a program of coroutines the rounds are a task of their own"""
        async def work():
            while self.connected:
                await asyncio.sleep(max(60.0 - self.core.account.now % 60.0, 0.01))
                self._round()
        if self._pump is None or self._pump.done():
            self._pump = asyncio.get_running_loop().create_task(work())

    def disconnect(self):
        self.connected = False
        self.disconnectedEvent.emit()

    def isConnected(self):
        return self.connected

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.disconnect()

    # ---- [ONE-ROUND]
    def _changed(self, o, fill):
        for t in self._trades.values():
            if t.made is o:
                self._news.append((t, o, fill))
                return
        self._news.append((o, None, fill))      # its trade is not known yet: placed just now

    def _round(self):
        news, self._news = self._news, []
        for t, o, fill in news:
            if o is None:
                o = t
                t = next((x for x in self._trades.values() if x.made is o), None)
                if t is None:
                    continue
            if fill:
                when = dt.datetime.fromtimestamp(fill[1], dt.timezone.utc)
                q = abs(fill[2]) / t.many
                e = Execution(execId=f"e{o.id}", time=when, side="BOT" if fill[2] > 0 else "SLD", shares=q, price=fill[3], orderId=t.order.orderId, cumQty=q, avgPrice=fill[3], permId=int(o.id))
                f = Fill(t.contract, e, CommissionReport(execId=e.execId, realizedPNL=fill[4]), when)
                t.fills.append(f)
                self.execDetailsEvent.emit(t, f)
                t.fillEvent.emit(t, f)
                self.commissionReportEvent.emit(t, f, f.commissionReport)
                t.commissionReportEvent.emit(t, f, f.commissionReport)
            t.log.append(TradeLogEntry(dt.datetime.fromtimestamp(o.updated, dt.timezone.utc), Core.status(o), "", 0))
            self.orderStatusEvent.emit(t)
            t.statusEvent.emit(t)
            if fill:
                t.filledEvent.emit(t)
                for p in self.positions():
                    self.positionEvent.emit(p)
            elif Core.status(o) == "Cancelled":
                t.cancelledEvent.emit(t)
        now = self.core.account.now
        if self._last is not None and now // 60 == self._last // 60:
            return
        self._last = now
        ready = [t for t in self._tickers.values() if t._m is not None and self.core.account.trades(t._m)]
        for t in ready:
            t.updateEvent.emit(t)
        if ready:
            self.pendingTickersEvent.emit(set(ready))
        for bars in list(self._live):
            self._grow(bars)
        self.updateEvent.emit()

    def _grow(self, bars):
        """new bars at the end of a list that is kept up to date"""
        rows, seconds = self.core.history(bars.contract, "", f"{max(int(self.core.account.now - bars._seen) + 2 * bars._seconds, 120)} S" if bars._seconds < 86400 else "3 D", bars.barSizeSetting, bars.useRTH)
        fresh = bars_of(rows, seconds, bars._date)
        if bars._closed:        # real-time bars: the ones that are over
            fresh = [b for b, r in zip(fresh, rows.tolist()) if r[0] + seconds <= self.core.account.now]
        bars._seen, new = self.core.account.now, False
        key = "time" if bars._closed else "date"
        for b in fresh:
            if bars._closed:
                b.time, b.open_, b.endTime, b.wap_, b.count = b.date, b.open, -1, b.average, b.barCount
            if bars and getattr(b, key) == getattr(bars[-1], key):
                if not bars._closed:
                    bars[-1].__dict__.update(b.__dict__)
            elif not bars or getattr(b, key) > getattr(bars[-1], key):
                bars.append(b)
                new = True
        if new or fresh and not bars._closed:
            bars.updateEvent.emit(bars, new)
            self.barUpdateEvent.emit(bars, new)

    def sleep(self, secs=0.02):
        time.sleep(secs)
        self._round()
        return True

    def waitOnUpdate(self, timeout=0):
        time.sleep(max(60.0 - self.core.account.now % 60.0, 0.01) if not self._news else 0.01)
        self._round()
        return True

    def loopUntil(self, condition=None, timeout=0):
        end = time.time() + timeout if timeout else None
        while end is None or time.time() < end:
            if condition and (out := condition()):
                yield out
                return
            self.waitOnUpdate()
            yield False

    def run(self, *things, timeout=None):
        if things:
            return asyncio.get_event_loop_policy().get_event_loop().run_until_complete(things[0] if len(things) == 1 else asyncio.gather(*things))
        while self.connected:
            self.waitOnUpdate()

    def waitUntil(self, t):
        end = self.core.moment(t) if not isinstance(t, dt.time) else self._at(t)
        while time.time() < end:
            self.sleep(min(end - time.time(), 60))
        return True

    def _at(self, t):
        here = dt.datetime.now()
        return dt.datetime.combine(here.date(), t).timestamp()

    def timeRange(self, start, end, step):
        t = self._at(start) if isinstance(start, dt.time) else start.timestamp()
        last = self._at(end) if isinstance(end, dt.time) else end.timestamp()
        while t <= last:
            if t >= time.time():
                while time.time() < t:
                    self.sleep(min(t - time.time(), 60))
                yield dt.datetime.fromtimestamp(t)
            t += step

    def schedule(self, t, callback, *args):
        self._pend = getattr(self, "_pend", [])
        end = self._at(t) if isinstance(t, dt.time) else self.core.moment(t)

        def due(*_):
            if self.core.account.now >= end:
                self.updateEvent.disconnect(due)
                callback(*args)
        self.updateEvent.connect(due)
        return Quiet("handle")

    def setTimeout(self, timeout=60):
        pass

    # ---- prices
    def qualifyContracts(self, *contracts):
        out = []
        for c in contracts:
            try:
                name, many = self.core.resolve(c)
                self.core.account.market(name)
            except Unknown as e:
                self.errorEvent.emit(-1, 200, str(e), c)
                continue
            c.conId, c.localSymbol, c.exchange, c.currency = c.conId or abs(hash(name)) % 10 ** 8 + 1, c.localSymbol or c.symbol, c.exchange or "SMART", c.currency or "USD"
            if c.secType in ("FUT", "CONTFUT"):
                c.multiplier = c.multiplier or f"{many:g}"
                c.lastTradeDateOrContractMonth = c.lastTradeDateOrContractMonth or self._expiry()
            out.append(c)
        return out

    def _expiry(self, ahead=0):
        d = dt.datetime.fromtimestamp(self.core.account.now, ex.NEW_YORK).date() + dt.timedelta(8 + 91 * ahead)
        while True:
            third = next(x for x in range(15, 22) if dt.date(d.year, d.month, x).weekday() == 4)
            if d.month % 3 == 0 and d.day <= third + 8:
                return f"{d.year}{d.month:02d}{third:02d}"
            d = (d.replace(day=1) + dt.timedelta(32)).replace(day=1)

    def reqContractDetails(self, contract):
        out = []
        for k in range(4 if contract.secType == "FUT" and not contract.lastTradeDateOrContractMonth else 1):
            c = Contract(**contract.dict())
            if contract.secType == "FUT" and not contract.lastTradeDateOrContractMonth:
                c.lastTradeDateOrContractMonth = self._expiry(k)
            if self.qualifyContracts(c):
                m = self.core.market(c)
                out.append(Record(contract=c, marketName=c.symbol, minTick=m.tick, orderTypes="LMT,MKT,STP", validExchanges="SMART", priceMagnifier=1, longName=c.symbol, contractMonth=c.lastTradeDateOrContractMonth[:6], industry="", category="", subcategory="", timeZoneId="US/Eastern", tradingHours=self._hours(), liquidHours=self._hours(), underSymbol=c.symbol, underConId=0,
                                  stockType="COMMON", realExpirationDate=c.lastTradeDateOrContractMonth, minSize=1.0, sizeIncrement=1.0, suggestedSizeIncrement=100.0,
                                  evRule="", evMultiplier=0.0, mdSizeMultiplier=1, aggGroup=1, underSecType="", marketRuleIds="26", secIdList=[], lastTradeTime="", cusip="", ratings="",
                                  descAppend="", bondType="", couponType="", callable=False, putable=False, coupon=0.0, convertible=False, maturity="", issueDate="",
                                  nextOptionDate="", nextOptionType="", nextOptionPartial=False, notes=""))
        return out

    def _hours(self):
        out, day = [], dt.datetime.fromtimestamp(self.core.account.now, ex.NEW_YORK).date()
        for k in range(6):
            d = day + dt.timedelta(k)
            s = ex.session(d)
            out.append(f"{d:%Y%m%d}:CLOSED" if s is None else f"{d:%Y%m%d}:0930-{d:%Y%m%d}:{dt.datetime.fromtimestamp(s[1], ex.NEW_YORK):%H%M}")
        return ";".join(out)

    def reqMatchingSymbols(self, pattern):
        return []

    def reqHistoricalData(self, contract, endDateTime="", durationStr="1 D", barSizeSetting="1 day", whatToShow="TRADES", useRTH=True, formatDate=1, keepUpToDate=False, chartOptions=(), timeout=60):
        date = lambda t, s: bar_date(t, s, formatDate)      # noqa: E731
        out = BarDataList(contract=contract, endDateTime=endDateTime, durationStr=durationStr, barSizeSetting=barSizeSetting, whatToShow=whatToShow, useRTH=useRTH, formatDate=formatDate, keepUpToDate=keepUpToDate, reqId=self.client.getReqId())
        try:
            rows, seconds = self.core.history(contract, endDateTime, durationStr, barSizeSetting, useRTH)
        except Unknown as e:
            self.errorEvent.emit(out.reqId, 200, str(e), contract)
            return out
        out._give(rows, seconds, formatDate)
        out._seconds, out._date, out._seen, out._closed = seconds, date, self.core.account.now, False
        if keepUpToDate:
            self._live.append(out)
        return out

    def reqRealTimeBars(self, contract, barSize=5, whatToShow="TRADES", useRTH=False, realTimeBarsOptions=()):
        out = BarDataList(contract=contract, barSizeSetting="1 min", whatToShow=whatToShow, useRTH=useRTH, reqId=self.client.getReqId(), _seconds=60, _date=lambda t, s: bar_date(t, s, 2), _seen=self.core.account.now, _closed=True)
        self._live.append(out)
        return out

    def cancelHistoricalData(self, bars):
        if any(b is bars for b in self._live):
            self._live = [b for b in self._live if b is not bars]

    cancelRealTimeBars = cancelHistoricalData

    def reqHeadTimeStamp(self, contract, *a, **k):
        return dt.datetime(2005, 1, 3, 9, 30)

    def reqMktData(self, contract, genericTickList="", snapshot=False, regulatorySnapshot=False, mktDataOptions=()):
        key = (contract.secType, contract.symbol, contract.currency, contract.lastTradeDateOrContractMonth, contract.strike, contract.right)
        if key not in self._tickers:
            self._tickers[key] = Ticker(contract, self.core)
        return self._tickers[key]

    def cancelMktData(self, contract):
        self._tickers = {k: t for k, t in self._tickers.items() if t.contract != contract}

    def reqTickByTickData(self, contract, *a, **k):
        return self.reqMktData(contract)

    cancelTickByTickData = cancelMktDepth = lambda self, contract, *a, **k: self.cancelMktData(contract)

    def reqMktDepth(self, contract, *a, **k):
        t = self.reqMktData(contract)
        if t._m:
            t.domBids, t.domAsks = ([types.SimpleNamespace(price=round(t._m.price + s * (i + 0.5) * t._m.tick, 8), size=100.0, marketMaker="") for i in range(5)] for s in (-1, 1))
        return t

    def reqTickers(self, *contracts, regulatorySnapshot=False):
        return [Ticker(c, self.core) for c in contracts]

    def ticker(self, contract):
        return next((t for t in self._tickers.values() if t.contract == contract), None)

    def tickers(self):
        return list(self._tickers.values())

    def pendingTickers(self):
        return self.tickers()

    def reqMarketDataType(self, marketDataType=1):
        pass

    def reqCurrentTime(self):
        return dt.datetime.fromtimestamp(self.core.ask("time"), dt.timezone.utc)

    def realtimeBars(self):
        return list(self._live)

    def reqSecDefOptParams(self, *a, **k):
        return []

    def reqScannerData(self, *a, **k):
        return []

    reqNewsProviders = reqHistoricalNews = reqHistoricalTicks = reqScannerSubscription = newsTicks = reqSecDefOptParams

    # ---- the account
    def managedAccounts(self):
        return ["DU000001"]

    def accountValues(self, account=""):
        return [AccountValue("DU000001", k, v, "USD", "") for k, v in self.core.values().items()] + [AccountValue("DU000001", k, v, "BASE", "") for k, v in self.core.values().items() if k in ("CashBalance", "UnrealizedPnL", "RealizedPnL", "TotalCashBalance", "NetLiquidationByCurrency")]

    def accountSummary(self, account=""):
        return [AccountValue("DU000001", k, v, "USD", "") for k, v in self.core.values().items()]

    def positions(self, account=""):
        return [Position("DU000001", c, q, cost) for c, q, cost, *_ in self.core.holdings()]

    def portfolio(self, account=""):
        return [PortfolioItem(c, q, price, value, cost, gain, 0.0, "DU000001") for c, q, cost, price, value, gain in self.core.holdings()]

    reqPositions = positions

    def reqAccountUpdates(self, *a, **k):
        pass

    reqAccountSummary = reqAccountUpdates

    def reqPnL(self, account="", modelCode=""):
        a = self.core.account
        return types.SimpleNamespace(account=account, modelCode="", dailyPnL=a.equity() - a.first, unrealizedPnL=a.equity() - a.cash, realizedPnL=a.cash - a.first)

    def pnl(self, *a):
        return [self.reqPnL()]

    def reqPnLSingle(self, account="", modelCode="", conId=0):
        return types.SimpleNamespace(account=account, conId=conId, dailyPnL=0.0, unrealizedPnL=0.0, realizedPnL=0.0, position=0, value=0.0)

    cancelPnL = cancelPnLSingle = reqAccountUpdates

    # ---- orders
    def placeOrder(self, contract, order):
        n = order.orderId = int(order.orderId or self.client.getReqId())
        t = self._trades.get(n)
        fresh = t is None
        if fresh:
            t = self._trades[n] = Trade(contract, order)
            try:
                t.many = self.core.resolve(contract)[1]
            except Unknown:
                pass
        t.order = order
        _, t.why = self.core.place(contract, order)
        if t.why:
            t.log.append(TradeLogEntry(self.reqCurrentTime(), "Inactive", t.why[1], t.why[0]))
            self.errorEvent.emit(n, *t.why, contract)
            self.orderStatusEvent.emit(t)
        for k, why in Core.failed:
            if k in self._trades:
                self._trades[k].why = why
                self.errorEvent.emit(k, *why, contract)
        Core.failed.clear()
        (self.newOrderEvent if fresh else self.orderModifyEvent).emit(t)
        return t

    def bracketOrder(self, action, quantity, limitPrice, takeProfitPrice, stopLossPrice, **words):
        back = "SELL" if action == "BUY" else "BUY"
        a = LimitOrder(action, quantity, limitPrice, orderId=self.client.getReqId(), transmit=False, **words)
        b = LimitOrder(back, quantity, takeProfitPrice, orderId=self.client.getReqId(), transmit=False, parentId=a.orderId, **words)
        c = StopOrder(back, quantity, stopLossPrice, orderId=self.client.getReqId(), transmit=True, parentId=a.orderId, **words)
        return BracketOrder(a, b, c)

    def oneCancelsAll(self, orders, ocaGroup, ocaType=1):
        for o in orders:
            o.ocaGroup, o.ocaType = ocaGroup, ocaType
        return orders

    def whatIfOrder(self, contract, order):
        p = self.core.market(contract).price * float(order.totalQuantity or 0)
        return Record(initMarginChange=f"{p / 4:.2f}", maintMarginChange=f"{p / 4:.2f}", equityWithLoanChange="0", commission=0.0, minCommission=0.0, maxCommission=0.0, status="PreSubmitted")

    def cancelOrder(self, order, *a):
        self.core.cancel(order.orderId)
        t = self._trades.get(int(order.orderId))
        if t:
            self.cancelOrderEvent.emit(t)
        return t

    def reqGlobalCancel(self):
        for o in list(self.core.account.waiting.values()):
            self.core.account.cancel(o.id)

    def trades(self):
        return list(self._trades.values())

    def openTrades(self):
        self.core.ask("orders")
        return [t for t in self._trades.values() if not t.isDone()]

    reqOpenOrders = reqAllOpenOrders = openTrades

    def orders(self):
        return [t.order for t in self._trades.values()]

    def openOrders(self):
        return [t.order for t in self.openTrades()]

    def reqCompletedOrders(self, apiOnly=False):
        return [t for t in self._trades.values() if t.isDone()]

    def reqAutoOpenOrders(self, *a):
        pass

    def fills(self):
        self._round()
        return [f for t in self._trades.values() for f in t.fills]

    def reqExecutions(self, execFilter=None):
        return self.fills()

    def executions(self):
        return [f.execution for f in self.fills()]

    def __getattr__(self, name):
        if name.endswith("Async") and not name.startswith("_"):
            plain = getattr(self, name[:-5])

            async def later(*a, **k):
                await asyncio.sleep(0)
                return plain(*a, **k)
            return later
        raise AttributeError(f"'IB' object has no attribute '{name}'")

    async def accountSummaryAsync(self, *a):
        return self.accountSummary()


def make_util() -> dict:
    def df(objs, labels=None):
        if not objs:
            return None
        if type(objs) is BarDataList and objs._rows is not None:
            out = objs._table()
            return out[labels] if labels else out
        rows = [o.dict() if isinstance(o, Record) else o._asdict() if hasattr(o, "_asdict") else dict(vars(o)) if hasattr(o, "__dict__") else o for o in objs]
        out = pd.DataFrame(rows)
        return out[labels] if labels else out

    def run(*things, timeout=None):
        loop = asyncio.get_event_loop_policy().get_event_loop()
        return loop.run_until_complete(things[0] if len(things) == 1 else asyncio.gather(*things)) if things else loop.run_forever()

    quiet = lambda *a, **k: None        # noqa: E731
    return {"df": df, "run": run, "startLoop": quiet, "patchAsyncio": quiet, "logToConsole": quiet, "logToFile": quiet, "allowCtrlC": quiet, "useQt": quiet, "sleep": lambda secs=0.02: time.sleep(secs), "isNan": lambda x: x != x, "tree": lambda x: x, "formatSI": str, "barplot": Quiet("barplot"), "UNSET_DOUBLE": UNSET, "UNSET_INTEGER": UNSET_INT,
            "getLoop": lambda: asyncio.get_event_loop_policy().get_event_loop(), "parseIBDatetime": lambda s: dt.datetime.fromtimestamp(Core().moment(s), ex.NEW_YORK), "formatIBDatetime": lambda t: "" if not t else t if isinstance(t, str) else t.strftime("%Y%m%d %H:%M:%S"), "timeRange": Quiet("timeRange")}


# ---- ibapi
class EWrapper:
    """every callback a program does not write itself does nothing"""

    def __init__(self, *a, **k):
        pass

    def error(self, reqId=-1, errorCode=0, errorString="", advancedOrderRejectJson="", *a):
        pass

    def nextValidId(self, orderId):
        pass


CALLS = set(("accountDownloadEnd accountSummary accountSummaryEnd accountUpdateMulti accountUpdateMultiEnd bondContractDetails commissionReport commissionAndFeesReport completedOrder completedOrdersEnd connectAck connectionClosed contractDetails contractDetailsEnd currentTime deltaNeutralValidation execDetails execDetailsEnd familyCodes fundamentalData headTimestamp "
             "histogramData historicalData historicalDataEnd historicalDataUpdate historicalNews historicalNewsEnd historicalTicks historicalTicksBidAsk historicalTicksLast managedAccounts marketDataType marketRule mktDepthExchanges newsArticle newsProviders openOrder openOrderEnd orderBound orderStatus pnl pnlSingle position positionEnd positionMulti "
             "positionMultiEnd realtimeBar receiveFA scannerData scannerDataEnd scannerParameters securityDefinitionOptionParameter securityDefinitionOptionParameterEnd smartComponents softDollarTiers symbolSamples tickByTickAllLast tickByTickBidAsk tickByTickMidPoint tickEFP tickGeneric tickNews tickOptionComputation tickPrice tickReqParams tickSize tickSnapshotEnd "
             "tickString updateAccountTime updateAccountValue updateMktDepth updateMktDepthL2 updateNewsBulletin updatePortfolio winError").split())

for _name in CALLS:       # methods of the class: super().position(...) finds nothing that __getattr__ would give
    setattr(EWrapper, _name, lambda self, *a, **k: None)


class EClient:
    core, asynchronous, connState = Core(), False, 0

    def __init__(self, wrapper=None, *a):
        self.wrapper, self._queue, self._up, self._subs, self._minute = wrapper, collections.deque(), False, {}, None
        self.host, self.port, self.clientId, self.conn = "", 0, 0, None
        self.core.account.listeners.append(self._changed)

    def _tell(self, name, *a):
        self._queue.append((name, a))

    def _deliver(self):
        while self._queue:
            name, a = self._queue.popleft()
            f = getattr(self.wrapper if self.wrapper is not None else self, name)
            try:
                f(*a)
            except TypeError as e:      # an older or newer edition of the callback
                if "positional argument" not in str(e) or e.__traceback__.tb_next is not None:
                    raise
                want = getattr(f, "__code__", None)
                f(*a[:want.co_argcount - 1] if want else ())

    def connect(self, host="127.0.0.1", port=7497, clientId=0, *a):
        self.host, self.port, self.clientId, self._up, self.conn = host, port, clientId, True, Quiet("conn")
        self._tell("connectAck")
        self._tell("managedAccounts", "DU000001")
        Core.next_id += 1
        self._tell("nextValidId", Core.next_id)

    def isConnected(self):
        return self._up

    def disconnect(self):
        self._up, self.conn = False, None

    @property
    def msg_queue(self):       # a program with a loop of its own: while not self.msg_queue.empty(): ...
        return types.SimpleNamespace(empty=lambda: (self._deliver(), self._round(), True)[-1], qsize=lambda: 0)

    def startApi(self):
        pass

    def serverVersion(self):
        return 176

    def twsConnectionTime(self):
        return "20250101 09:30:00 EST"

    def run(self):
        while self._up:
            self._deliver()
            if not self._up:
                break
            time.sleep(0.02)
            self._round()

    def _round(self):
        a = self.core.account
        if self._minute == a.now // 60:
            return
        self._minute = a.now // 60
        for n, (kind, contract, more) in list(self._subs.items()):
            try:
                m = self.core.market(contract)
            except Unknown:
                continue
            if not a.trades(m):
                continue
            key = (m.name, 60)
            a.asked[key] = a.asked.get(key, 0) + 1
            p, half, now = m.price, m.tick / 2, int(a.now)
            if kind == "ticks":
                for tick, x in ((1, p - half), (2, p + half), (4, p)):
                    self._tell("tickPrice", n, tick, round(x, 8), Quiet("attrib"))
                    self._tell("tickSize", n, {1: 0, 2: 3, 4: 5}[tick], 100)
                self._tell("tickString", n, 45, str(now))
            elif kind == "each":
                if "BidAsk" in more:
                    self._tell("tickByTickBidAsk", n, now, round(p - half, 8), round(p + half, 8), 100, 100, Quiet("attrib"))
                elif "Mid" in more:
                    self._tell("tickByTickMidPoint", n, now, p)
                else:
                    self._tell("tickByTickAllLast", n, 1, now, p, 100, Quiet("attrib"), "SMART", "")
            elif kind == "real":
                rows = m.candles(60, 2)
                r = rows[0] if len(rows) > 1 else rows[-1]
                self._tell("realtimeBar", n, int(r[0]), *(float(x) for x in r[1:6]), float(r[4]), int(r[5]))
            elif kind == "live":
                rows, seconds = self.core.history(contract, "", "1 D", more[0], more[1])
                for b in self._bars(rows[-2:], seconds, more[2])[-1 if len(rows) and a.now - rows[-1][0] > 60 else -2:]:
                    self._tell("historicalDataUpdate", n, b)
            elif kind == "money":
                self._account()

    # ---- requests
    def reqIds(self, numIds=-1):
        Core.next_id += 1
        self._tell("nextValidId", Core.next_id)

    def _bars(self, rows, seconds, form):
        def date(t, s):
            if form == 2 and s < 86400:
                return str(int(t))
            d = dt.datetime.fromtimestamp(t, dt.timezone.utc)
            return d.strftime("%Y%m%d") if s >= 86400 else d.astimezone(ex.NEW_YORK).strftime("%Y%m%d  %H:%M:%S")
        return bars_of(rows, seconds, date)

    def reqHistoricalData(self, reqId, contract, endDateTime="", durationStr="1 D", barSizeSetting="1 day", whatToShow="TRADES", useRTH=1, formatDate=1, keepUpToDate=False, chartOptions=()):
        try:
            rows, seconds = self.core.history(contract, endDateTime, durationStr, barSizeSetting, bool(useRTH))
        except Unknown as e:
            self._tell("error", reqId, 200, str(e))
            return
        bars = self._bars(rows, seconds, formatDate)
        if not bars:
            self._tell("error", reqId, 162, "Historical Market Data Service error message:HMDS query returned no data")
            return
        for b in bars:
            self._tell("historicalData", reqId, b)
        self._tell("historicalDataEnd", reqId, bars[0].date, bars[-1].date)
        if keepUpToDate:
            self._subs[reqId] = ("live", contract, (barSizeSetting, bool(useRTH), formatDate))

    def _drop(self, reqId, *a):
        self._subs.pop(reqId, None)

    cancelHistoricalData = cancelMktData = cancelRealTimeBars = cancelTickByTickData = cancelMktDepth = _drop

    def _want(self, reqId, kind, contract, more=()):
        try:
            self.core.market(contract)
        except Unknown as e:
            self._tell("error", reqId, 200, str(e))
            return
        self._subs[reqId], self._minute = (kind, contract, more), None

    def reqMktData(self, reqId, contract, genericTickList="", snapshot=False, *a, **k):
        self._want(reqId, "ticks", contract)

    def reqTickByTickData(self, reqId, contract, tickType="Last", *a, **k):
        self._want(reqId, "each", contract, tickType)

    def reqRealTimeBars(self, reqId, contract, *a, **k):
        self._want(reqId, "real", contract)

    def reqMarketDataType(self, kind):
        pass

    def reqContractDetails(self, reqId, contract):
        for d in IB.reqContractDetails(HELPER, contract):
            self._tell("contractDetails", reqId, d)
        self._tell("contractDetailsEnd", reqId)

    def reqCurrentTime(self):
        self._tell("currentTime", int(self.core.ask("time")))

    def reqHeadTimeStamp(self, reqId, *a):
        self._tell("headTimestamp", reqId, "20050103  09:30:00")

    def reqMatchingSymbols(self, reqId, pattern):
        self._tell("symbolSamples", reqId, [])

    def reqManagedAccts(self):
        self._tell("managedAccounts", "DU000001")

    def reqPositions(self):
        for c, q, cost, *_ in self.core.holdings():
            self._tell("position", "DU000001", c, q, cost)
        self._tell("positionEnd")

    def reqPositionsMulti(self, reqId, *a):
        for c, q, cost, *_ in self.core.holdings():
            self._tell("positionMulti", reqId, "DU000001", "", c, q, cost)
        self._tell("positionMultiEnd", reqId)

    def reqAccountSummary(self, reqId, groupName="All", tags=""):
        values = self.core.values()
        for k in [t.strip() for t in str(tags).split(",")]:
            for name in ([k] if k in values else values if k.startswith("$LEDGER") or not k else ()):
                self._tell("accountSummary", reqId, "DU000001", name, values[name], "USD")
        self._tell("accountSummaryEnd", reqId)

    def _account(self):
        for k, v in self.core.values().items():
            self._tell("updateAccountValue", k, v, "USD", "DU000001")
        for c, q, cost, price, value, gain in self.core.holdings():
            self._tell("updatePortfolio", c, q, price, value, cost, gain, 0.0, "DU000001")
        self._tell("accountDownloadEnd", "DU000001")

    def reqAccountUpdates(self, subscribe=True, acctCode=""):
        if subscribe:
            self._account()

    def reqPnL(self, reqId, *a, **k):
        x = self.core.account
        self._tell("pnl", reqId, x.equity() - x.first, x.equity() - x.cash, x.cash - x.first)

    def placeOrder(self, orderId, contract, order):
        order.orderId = int(orderId)
        Core.next_id = max(Core.next_id, order.orderId)
        o, why = self.core.place(contract, order)
        for k, reason in Core.failed + ([(orderId, why)] if why else []):
            self._tell("error", k, *reason)
        Core.failed.clear()
        for n, (c, x, made) in self.core.orders.items():
            if made is not None and (n == order.orderId or n == int(order.parentId or 0) or x.parentId and x.parentId == order.parentId):
                self._tell("openOrder", n, c, x, Record(status=Core.status(made), commission=0.0, initMarginChange="", maintMarginChange="", warningText=""))
                self._status(n, x, made)

    def _status(self, n, order, o):
        many = o.note.get("many", 1.0)
        self._tell("orderStatus", n, Core.status(o), o.filled / many, 0.0 if o.filled else o.quantity / many, o.average, int(o.id), int(order.parentId or 0), o.average, self.clientId, "", 0.0)

    def _changed(self, o, fill):
        n = int(o.tag) if o.tag.isdigit() else 0
        got = self.core.orders.get(n)
        if got is None and not fill:
            return
        contract, order = got[:2] if got else (Contract(symbol=o.name, secType="STK", currency="USD"), Order(orderId=n))
        if got:
            self._status(n, order, o)
        if fill:
            many = o.note.get("many", 1.0)
            t = dt.datetime.fromtimestamp(fill[1], ex.NEW_YORK).strftime("%Y%m%d  %H:%M:%S")
            e = Execution(execId=f"e{o.id}", time=t, side="BOT" if fill[2] > 0 else "SLD", shares=abs(fill[2]) / many, price=fill[3], orderId=n, cumQty=abs(fill[2]) / many, avgPrice=fill[3], permId=int(o.id))
            self._tell("orderStatus", n, "Filled", abs(fill[2]) / many, 0.0, fill[3], int(o.id), 0, fill[3], self.clientId, "", 0.0)
            self._tell("execDetails", -1, contract, e)
            self._tell("commissionReport", CommissionReport(execId=e.execId, realizedPNL=fill[4]))

    def cancelOrder(self, orderId, *a):
        self.core.cancel(orderId)

    def reqGlobalCancel(self, *a):
        for o in list(self.core.account.waiting.values()):
            self.core.account.cancel(o.id)

    def reqOpenOrders(self):
        for n, (c, x, o) in list(self.core.orders.items()):
            if o is not None and o.open:
                self._tell("openOrder", n, c, x, Record(status=Core.status(o), commission=0.0))
                self._status(n, x, o)
        self._tell("openOrderEnd")

    reqAllOpenOrders = reqOpenOrders

    def reqAutoOpenOrders(self, *a):
        pass

    def reqExecutions(self, reqId, *a):
        for o, t, q, px, gain in self.core.account.fills:
            n = int(o.tag) if o.tag.isdigit() else 0
            c = self.core.orders[n][0] if n in self.core.orders else Contract(symbol=o.name)
            many = o.note.get("many", 1.0)
            self._tell("execDetails", reqId, c, Execution(execId=f"e{o.id}", time=dt.datetime.fromtimestamp(t, ex.NEW_YORK).strftime("%Y%m%d  %H:%M:%S"), side="BOT" if q > 0 else "SLD", shares=abs(q) / many, price=px, orderId=n, cumQty=abs(q) / many, avgPrice=px))
        self._tell("execDetailsEnd", reqId)

    def __getattr__(self, name):
        if name.startswith("_") or not re.match(r"(req|cancel|subscribe|unsubscribe|query|set)[A-Z]", name):
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")
        return lambda *a, **k: None


HELPER = None       # an IB object whose lookups EClient shares


def modules(account: ex.Account, ask) -> dict:
    global HELPER
    Core.account, Core.ask, Core.orders, Core.pending, Core.known, Core.failed, Core.next_id = account, staticmethod(ask), {}, {}, {}, [], 1
    IB.errorEvent = Event("errorEvent")
    HELPER = IB()
    account.listeners.clear()
    out = {}

    def module(path, more=None, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        if more:
            def __getattr__(name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return more(name)
            m.__getattr__ = __getattr__
        return m

    contracts = {k: v for k, v in globals().items() if k in ("Contract", "Stock", "Future", "ContFuture", "Index", "CFD", "Crypto", "Commodity", "Option", "FuturesOption", "Bag", "Forex", "ComboLeg", "TagValue")}
    orders = {k: v for k, v in globals().items() if k in ("Order", "MarketOrder", "LimitOrder", "StopOrder", "StopLimitOrder", "BracketOrder", "Trade", "OrderStatus")}
    things = {k: v for k, v in globals().items() if k in ("Position", "PortfolioItem", "AccountValue", "Fill", "TradeLogEntry", "Execution", "CommissionReport", "BarData", "BarDataList", "Ticker", "Event", "IB")} | {"RealTimeBar": BarData, "RealTimeBarList": BarDataList, "ScannerSubscription": Record, "ExecutionFilter": Record, "ContractDetails": Record,
                                                                                                                                                                                                                                   "PriceCondition": Record, "TimeCondition": Record, "TickAttrib": Record, "PnL": Record, "StartupFetch": Quiet("StartupFetch"), "StartupFetchALL": None}
    for top in ("ib_insync", "ib_async"):
        util = module(top + "_util_", **make_util())
        IB.run = EitherWay(IB.__dict__["run"], util.run)
        out.pop(top + "_util_")
        util.__name__ = top + ".util"
        module(top, more=Quiet, **contracts, **orders, **things, util=util, IBC=Quiet("IBC"), Watchdog=Quiet("Watchdog"), __version__="0.9.86",
               __all__=[*contracts, *orders, *(k for k in things if k != "StartupFetchALL"), "util", "IBC", "Watchdog"])
        out[top + ".util"] = util
        for part in ("contract", "order", "ib", "objects", "ticker", "event", "wrapper", "client"):
            module(f"{top}.{part}", more=Quiet, **contracts, **orders, **things)
    module("eventkit", more=Quiet, Event=Event)
    module("nest_asyncio", apply=lambda *a: None)

    ticks = {"BID_SIZE": 0, "BID": 1, "ASK": 2, "ASK_SIZE": 3, "LAST": 4, "LAST_SIZE": 5, "HIGH": 6, "LOW": 7, "VOLUME": 8, "CLOSE": 9, "OPEN": 14, "DELAYED_BID": 66, "DELAYED_ASK": 67, "DELAYED_LAST": 68}
    kinds = type("TickTypeEnum", (), {**ticks, "to_str": staticmethod(lambda n: next((k for k, v in ticks.items() if v == n), "NOT_SET")), "toStr": staticmethod(lambda n: next((k for k, v in ticks.items() if v == n), "NOT_SET")), "idx2name": {v: k for k, v in ticks.items()}})
    common = {"Decimal": decimal.Decimal, "Object": object, "logging": logging, "BarData": BarData, "TickerId": int, "OrderId": int, "TickAttrib": Record, "TickAttribLast": Record, "TickAttribBidAsk": Record, "ListOfTickByTickLast": list, "SetOfString": set, "SetOfFloat": set, "ListOfHistoricalTick": list, "UNSET_DOUBLE": UNSET, "UNSET_INTEGER": UNSET_INT, "NO_VALID_ID": -1, "HistoricalTick": Record, "RealTimeBar": BarData,
              "HistoricalTickLast": Record, "HistoricalTickBidAsk": Record, "ListOfPriceIncrements": list, "FaDataType": int, "TagValueList": list, "ListOfOrder": list, "ListOfContractDescription": list, "ListOfFamilyCode": list, "ListOfNewsProviders": list, "ListOfDepthExchanges": list}
    order = {"Order": type("Order", (Order,), {"FIELDS": tuple((k, 0.0 if k in ("lmtPrice", "auxPrice") and False else v) for k, v in Order.FIELDS)}), "OrderComboLeg": Record, "COMPETE_AGAINST_BEST_OFFSET_UP_TO_MID": math.inf}
    module("ibapi", __version__="10.19.1")
    conditions = {n: type(n, (Record,), {}) for n in ("OrderCondition", "TimeCondition", "PriceCondition", "MarginCondition", "ExecutionCondition", "VolumeCondition", "PercentChangeCondition")}
    stars = {**common, "Contract": Contract, "ContractDetails": Record, "ComboLeg": ComboLeg, "OrderState": Record, "Execution": Execution, "ExecutionFilter": Record, "CommissionReport": CommissionReport,
             "ScannerSubscription": Record, "TagValue": TagValue, **{k: v for k, v in order.items() if k == "Order"}}       # from ibapi.client import *
    module("ibapi.client", EClient=EClient, **stars)
    module("ibapi.wrapper", EWrapper=EWrapper, iswrapper=lambda f: f, **stars)
    module("ibapi.softdollartier", SoftDollarTier=Record)
    shown = dict(floatMaxString=str, decimalMaxString=str, intMaxString=str, longMaxString=str)       # `from ibapi.order import *` brings them too
    module("ibapi.contract", more=lambda name: Record, **shown, Contract=Contract, ComboLeg=ComboLeg, ContractDetails=Record, DeltaNeutralContract=Record)
    module("ibapi.order", **shown, **order)
    module("ibapi.order_state", OrderState=Record)
    module("ibapi.order_cancel", OrderCancel=Record)
    module("ibapi.order_condition", more=lambda name: Record, Create=Quiet("Create"), **conditions)
    module("ibapi.execution", Execution=Execution, ExecutionFilter=Record)
    module("ibapi.commission_report", CommissionReport=CommissionReport)
    module("ibapi.scanner", ScannerSubscription=Record, ScanData=Record)
    module("ibapi.tag_value", TagValue=TagValue)
    module("ibapi.ticktype", TickTypeEnum=kinds, TickType=int, **ticks)
    module("ibapi.common", more=lambda name: Record, **common)
    module("ibapi.utils", iswrapper=lambda f: f, **shown, current_fn_name=lambda *a: "", setattr_log=object.__setattr__, Decimal=decimal.Decimal)
    module("ibapi.errors", more=Quiet)
    module("ibapi.object_implem", Object=object)
    module("ibapi.account_summary_tags", AccountSummaryTags=type("AccountSummaryTags", (), {"AllTags": "NetLiquidation,TotalCashValue,AvailableFunds,BuyingPower,ExcessLiquidity,GrossPositionValue"}))
    return out


def install(account, ask) -> dict:
    made = modules(account, ask)
    sys.modules.update(made)
    return made

