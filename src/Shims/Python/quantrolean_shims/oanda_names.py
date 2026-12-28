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
"""oanda_names.py: OANDA's v20 interface on the account of exchange.py.

`answer(method, path, params, body)` is the interface itself: accounts, candles, prices, orders, trades, positions, transactions. Over it stand the
clients that only carry requests to it - oandapyV20 (API, its endpoints and request classes), v20 (Context), tpqoa - and `rest` for programs that
ask OANDA's addresses with requests.

[TRADES] OANDA books every opening as a trade of its own with its own stop, target and trailing stop; an order against it closes the oldest first,
or the one it names. The trades are kept here from the fills of the account, whose position is their sum.
[NEW-YORK-CANDLES] Candles of two hours and more are counted from 17:00 New York, as OANDA counts them unless asked otherwise.
[HALTED] A market order while the market is shut is cancelled, as OANDA does; other orders wait."""
from __future__ import annotations

import copy
import json
import math
import re
import time
import types
from datetime import datetime, timezone
from urllib.parse import parse_qsl, unquote

import numpy as np
import pandas as pd

from . import exchange as ex

SECONDS = {"S5": 60, "S10": 60, "S15": 60, "S30": 60, "M1": 60, "M2": 120, "M3": 180, "M4": 240, "M5": 300, "M10": 600, "M15": 900, "M30": 1800, "H1": 3600, "H2": 7200, "H3": 10800, "H4": 14400, "H6": 21600,
           "H8": 28800, "H12": 43200, "D": 86400, "W": 604800, "M": 2592000}
CONTRACTS = {"NAS100": "NAS100_USD", "US500": "SPX500_USD", "US30": "US30_USD", "US2000": "US2000_USD", "GER40": "DE30_EUR", "UK100": "UK100_GBP", "JPN225": "JP225_USD", "FRA40": "FR40_EUR", "EUSTX50": "EU50_EUR",
             "AUS200": "AU200_AUD", "SPOTCRUDE": "WTICO_USD", "SPOTBRENT": "BCO_USD", "NATGAS": "NATGAS_USD", "COPPER": "XCU_USD"}
ACCOUNT = "101-001-1234567-001"
KINDS = {"LIMIT": "limit", "STOP": "stop", "TAKE_PROFIT": "target", "STOP_LOSS": "stop", "TRAILING_STOP_LOSS": "trail"}
EXITS = (("takeProfit", "TAKE_PROFIT"), ("stopLoss", "STOP_LOSS"), ("trailingStopLoss", "TRAILING_STOP_LOSS"))


class Trade:
    """one opening: `units` signed, what is left of it; `orders`: its stop, target and trailing stop by their OANDA name"""

    def __init__(self, number, name, market, units, price, t, order):
        self.id, self.name, self.market, self.first, self.units, self.price, self.opened, self.order = number, name, market, units, units, price, t, order
        self.closed, self.pl, self.last, self.orders, self.extensions = None, 0.0, None, {}, None


class Server:
    """OANDA's side of the wire"""
    account: ex.Account = None
    ask = staticmethod(lambda *a: None)
    trades: dict = {}
    log: list = []      # the transactions
    unix = False

    # ---- words
    @classmethod
    def stamp(cls, t) -> str:
        return f"{t:.9f}" if cls.unix else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000000Z")

    @staticmethod
    def moment(x) -> float | None:
        if x in (None, ""):
            return None
        if isinstance(x, datetime):
            return (x if x.tzinfo else x.replace(tzinfo=timezone.utc)).timestamp()
        s = unquote(str(x)).strip()
        if re.fullmatch(r"\d{9,}(\.\d+)?", s):
            return float(s)
        d = pd.Timestamp(s)
        return (d.tz_localize("UTC") if d.tzinfo is None else d).timestamp()

    @staticmethod
    def digits(m) -> int:
        return (3 if m.quote == "JPY" or m.name[:3] == "XAU" else 5) if m.pair else max(1, min(5, 4 - math.floor(math.log10(max(m.price, 1e-9)))))

    @classmethod
    def px(cls, m, price) -> str:
        return f"{price:.{cls.digits(m)}f}"

    @staticmethod
    def units(q) -> str:
        return f"{q:.6f}".rstrip("0").rstrip(".") if abs(q - round(q)) > 1e-9 else str(int(round(q)))

    @classmethod
    def number(cls) -> str:
        cls.account.number += 1
        return str(cls.account.number)

    @classmethod
    def order(cls, made, *a, **k):
        """an order of the account under the number of the transaction that made it"""
        top, cls.account.number = cls.account.number, int(made["id"]) - 1
        try:
            return cls.account.order(*a, **k)
        finally:
            cls.account.number = max(cls.account.number, top)

    @classmethod
    def note(cls, kind, **more) -> dict:
        t = {"id": cls.number(), "time": cls.stamp(cls.account.now), "userID": 1234567, "accountID": ACCOUNT, "type": kind, **more}
        t.setdefault("batchID", t["id"])
        cls.log.append(t)
        return t

    @classmethod
    def market(cls, name):
        m = cls.account.market(str(name))
        if m is None:
            raise Wrong(400, f"Invalid value specified for 'instrument': {name}")
        return m

    # ---- the trades
    @classmethod
    def heard(cls, o, fill) -> None:
        """[TRADES] a fill of the account: the trades it closes, the one it opens"""
        if fill is None:
            if not o.open and o.status != "filled" and o.note.get("oanda"):
                cls.note("ORDER_CANCEL", orderID=o.id, reason={"expired": "TIME_IN_FORCE_EXPIRED"}.get(o.status, "CLIENT_REQUEST"))
            return
        _, t, q, px, _ = fill
        a, m, left, closed, opened = cls.account, o.market, q, [], None
        mine = [x for x in cls.trades.values() if x.units and x.market is m]
        own = o.note.get("trade") or next((x.id for x in mine if o.parent and x.order == o.parent), None)
        for x in sorted(mine, key=lambda x: (x.id != own, int(x.id))):
            if left * x.units >= 0:
                continue
            part = math.copysign(min(abs(left), abs(x.units)), x.units)
            gain = (px - x.price) * part * a.rate(m)
            x.units, x.pl, x.last, left = x.units - part, x.pl + gain, px, left + part
            if abs(x.units) < 1e-9:
                x.units, x.closed = 0.0, t
            for c in x.orders.values():
                if c.open and c is not o:
                    c.quantity = abs(x.units) or c.quantity
            closed.append({"tradeID": x.id, "units": cls.units(-part), "price": cls.px(m, px), "realizedPL": f"{gain:.4f}", "financing": "0.0000", "full": not x.units})
        said = cls.note("ORDER_FILL", orderID=o.id, instrument=o.name, units=cls.units(q), requestedUnits=cls.units(q), price=cls.px(m, px), pl=f"{sum(float(c['realizedPL']) for c in closed):.4f}", financing="0.0000",
                        commission="0.0000", accountBalance=f"{a.cash:.4f}", reason=o.note.get("reason", "MARKET_ORDER"), fullVWAP=cls.px(m, px), fullPrice=cls.price(m, o.name), halfSpreadCost="0.0000")
        said["time"] = cls.stamp(t)
        kids = [c for c in a.waiting.values() if c.parent == o.id]
        if abs(left) > 1e-9:
            x = cls.trades[said["id"]] = Trade(said["id"], o.name, m, left, px, t, o.id)
            x.extensions = o.note.get("extensions")
            for c in kids:
                c.quantity = abs(left)
                x.orders[c.note["type"]] = c
            opened = said["tradeOpened"] = {"tradeID": x.id, "units": cls.units(left), "price": cls.px(m, px), "guaranteedExecutionFee": "0.0000", "initialMarginRequired": f"{abs(left) * px * a.rate(m) / a.leverage:.4f}"}
        whole, part = [c for c in closed if c.pop("full")], None
        part = next((c for c in closed if c not in whole), None)
        if whole:
            said["tradesClosed"] = whole
        if part:
            said["tradeReduced"] = part
        else:
            for c in kids:      # it only closed: nothing for them to protect
                a.end_order(c, "canceled", t)
        o.note["fill"], o.note["opened"], o.note["closed"] = said, opened and opened["tradeID"], [c["tradeID"] for c in closed]
        for c in whole:
            for x in list(cls.trades[c["tradeID"]].orders.values()):
                if x.open and x is not o:
                    a.cancel(x.id)

    @classmethod
    def price(cls, m, name) -> dict:
        d = cls.digits(m)
        bid = math.floor(m.price * 10 ** d + 1e-6) / 10 ** d
        ask = bid + (0.0 if abs(bid - m.price) < 1e-9 else 10.0 ** -d)
        rate, fine = cls.account.rate(m), bool(cls.account.trades(m))
        return {"type": "PRICE", "time": cls.stamp(cls.account.now), "instrument": name, "tradeable": fine, "status": "tradeable" if fine else "non-tradeable", "bids": [{"price": f"{bid:.{d}f}", "liquidity": 10000000}],
                "asks": [{"price": f"{ask:.{d}f}", "liquidity": 10000000}], "closeoutBid": f"{bid:.{d}f}", "closeoutAsk": f"{ask:.{d}f}",
                "quoteHomeConversionFactors": {"positiveUnits": f"{rate:.8f}", "negativeUnits": f"{rate:.8f}"}}

    @classmethod
    def shown_order(cls, o) -> dict:
        kind, d = o.note.get("type", "MARKET"), {"id": o.id, "createTime": cls.stamp(o.created), "type": o.note.get("type", "MARKET")}
        d["state"] = {"new": "PENDING", "held": "PENDING", "filled": "FILLED"}.get(o.status, "CANCELLED")
        if kind in ("TAKE_PROFIT", "STOP_LOSS", "TRAILING_STOP_LOSS"):
            d["tradeID"] = next((x.id for x in cls.trades.values() if o in x.orders.values()), "")
        else:
            d |= {"instrument": o.name, "units": cls.units(o.side * o.quantity), "positionFill": "REDUCE_ONLY" if o.reduce else "DEFAULT", "partialFill": "DEFAULT"}
        if kind == "TRAILING_STOP_LOSS":
            d |= {"distance": cls.px(o.market, o.trail or 0.0), "trailingStopValue": cls.px(o.market, (o.extreme or o.market.price) + (o.trail or 0.0) * o.side)}
        elif o.price or o.stop:
            d["price"] = cls.px(o.market, o.price or o.stop)
        for key, _ in EXITS:
            if o.note.get(key):
                d[key + "OnFill"] = o.note[key]
        d |= {"timeInForce": o.note.get("tif", "GTC"), "triggerCondition": "DEFAULT"}
        if o.note.get("orderExtensions"):
            d["clientExtensions"] = o.note["orderExtensions"]
        if o.note.get("fill"):
            f = o.note["fill"]
            d |= {"fillingTransactionID": f["id"], "filledTime": f["time"], "tradeClosedIDs": o.note["closed"]} | ({"tradeOpenedID": o.note["opened"]} if o.note["opened"] else {})
        return d

    @classmethod
    def shown_trade(cls, x) -> dict:
        a, m = cls.account, x.market
        d = {"id": x.id, "instrument": x.name, "price": cls.px(m, x.price), "openTime": cls.stamp(x.opened), "initialUnits": cls.units(x.first), "initialMarginRequired": f"{abs(x.first) * x.price * a.rate(m) / a.leverage:.4f}",
             "state": "OPEN" if x.units else "CLOSED", "currentUnits": cls.units(x.units), "realizedPL": f"{x.pl:.4f}", "financing": "0.0000", "dividendAdjustment": "0.0000"}
        if x.units:
            d |= {"unrealizedPL": f"{(m.price - x.price) * x.units * a.rate(m):.4f}", "marginUsed": f"{abs(x.units) * m.price * a.rate(m) / a.leverage:.4f}"}
        else:
            d |= {"closeTime": cls.stamp(x.closed), "averageClosePrice": cls.px(m, x.last)}
        if x.extensions:
            d["clientExtensions"] = x.extensions
        for key, kind in EXITS:
            if kind in x.orders and (x.orders[kind].open or not x.units):
                d[key + "Order"] = cls.shown_order(x.orders[kind])
        return d

    @classmethod
    def shown_position(cls, m, name) -> dict:
        a, mine = cls.account, [x for x in cls.trades.values() if x.market is m]
        name = mine[-1].name if mine else name

        def part(way):
            rows = [x for x in mine if x.first * way > 0]
            live = [x for x in rows if x.units]
            n = sum(x.units for x in live)
            d = {"units": cls.units(n), "pl": f"{sum(x.pl for x in rows):.4f}", "resettablePL": f"{sum(x.pl for x in rows):.4f}", "unrealizedPL": f"{sum((m.price - x.price) * x.units for x in live) * a.rate(m):.4f}", "financing": "0.0000"}
            return d | ({"averagePrice": cls.px(m, sum(x.units * x.price for x in live) / n), "tradeIDs": [x.id for x in live]} if live else {})
        long, short = part(1), part(-1)
        both = lambda k: f"{float(long[k]) + float(short[k]):.4f}"      # noqa: E731
        return {"instrument": name, "long": long, "short": short, "pl": both("pl"), "resettablePL": both("pl"), "unrealizedPL": both("unrealizedPL"), "financing": "0.0000", "commission": "0.0000",
                "marginUsed": f"{abs(float(long['units']) + float(short['units'])) * m.price * a.rate(m) / a.leverage:.4f}"}

    @classmethod
    def last(cls) -> str:
        return cls.log[-1]["id"] if cls.log else str(cls.account.number)

    @classmethod
    def summary(cls) -> dict:
        a = cls.account
        value, bound = a.equity(), a.bound()
        live = [x for x in cls.trades.values() if x.units]
        return {"id": ACCOUNT, "alias": "Primary", "currency": "USD", "balance": f"{a.cash:.4f}", "createdByUserID": 1234567, "createdTime": cls.stamp(a.begin), "pl": f"{a.cash - a.first:.4f}", "resettablePL": f"{a.cash - a.first:.4f}",
                "commission": "0.0000", "financing": "0.0000", "marginRate": f"{1 / a.leverage:.4g}", "openTradeCount": len(live), "openPositionCount": len({x.market for x in live}), "pendingOrderCount": len(cls.pending()),
                "hedgingEnabled": False, "unrealizedPL": f"{value - a.cash:.4f}", "NAV": f"{value:.4f}", "marginUsed": f"{bound:.4f}", "marginAvailable": f"{max(value - bound, 0.0):.4f}", "positionValue": f"{bound * a.leverage:.4f}",
                "marginCloseoutUnrealizedPL": f"{value - a.cash:.4f}", "marginCloseoutNAV": f"{value:.4f}", "marginCloseoutMarginUsed": f"{bound:.4f}", "marginCloseoutPercent": f"{bound / 2 / max(value, 1e-9):.5f}",
                "withdrawalLimit": f"{max(value - bound, 0.0):.4f}", "marginCallMarginUsed": f"{bound:.4f}", "marginCallPercent": f"{bound / max(value, 1e-9):.5f}", "guaranteedStopLossOrderMode": "DISABLED", "lastTransactionID": cls.last()}

    @classmethod
    def pending(cls) -> list:
        return [o for o in cls.account.waiting.values() if o.status == "new"]

    @classmethod
    def instruments(cls, asked=None) -> list:
        out = []
        for key in sorted(cls.account.available):
            pair = len(key) == 6 and key[3:] in ("USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD")
            name = f"{key[:3]}_{key[3:]}" if pair else CONTRACTS.get(key)
            if name and (not asked or name in asked):
                out.append(name)
        for name in asked or ():
            if name not in out:
                out.append(name)
        rows = []
        for name in out:
            pip = -2 if name.endswith("_JPY") or name[:3] in ("XAU", "WTI", "BCO", "NAT") else -4 if re.fullmatch(r"[A-Z]{3}_[A-Z]{3}", name) and name[:3] not in ex.COINS else 0
            digits = 5 if pip == -4 else 3 if pip == -2 else 1
            rows.append({"name": name, "type": "METAL" if name[:3] in ("XAU", "XAG") else "CURRENCY" if pip < 0 else "CFD", "displayName": name.replace("_", "/"), "pipLocation": pip, "displayPrecision": digits, "tradeUnitsPrecision": 0,
                         "minimumTradeSize": "1", "maximumTrailingStopDistance": f"{100.0 if pip > -4 else 1.0:.5f}", "minimumTrailingStopDistance": f"{5 * 10.0 ** pip:.5f}", "maximumPositionSize": "0", "maximumOrderUnits": "100000000",
                         "marginRate": f"{1 / cls.account.leverage:.4g}", "guaranteedStopLossOrderMode": "DISABLED", "tags": [], "financing": {"longRate": "0", "shortRate": "0", "financingDaysOfWeek": []}})
        return rows

    # ---- candles
    @staticmethod
    def rows(m, seconds, count, since, until):
        """(true stamp, open, high, low, close, volume, whole) of the candles asked for"""
        if seconds < 7200 or m.coin or m.share:
            r = m.candles(seconds, count, since, until)
            return r, r[:, 0] + seconds <= m.now
        v = m.views.get("17:00")            # [NEW-YORK-CANDLES]
        if v is None:
            v = m.views["17:00"] = copy.copy(m)
            v.t = pd.to_datetime(m.t, unit="s", utc=True).tz_convert(ex.NEW_YORK).tz_localize(None).to_numpy().astype("datetime64[s]").astype(np.int64) + 7 * 3600
            v.tables, v.views = {}, {}
        v.i, v.over, v.now = m.i, m.over, m.now

        def shift(t):
            k = min(max(int(np.searchsorted(m.t, int(t))), 0), len(m.t) - 1)
            return t + int(v.t[k] - m.t[k])
        r = v.candles(seconds, count, None if since is None else shift(since), None if until is None else shift(until))
        whole = r[:, 0] + seconds <= shift(m.now)
        k = np.minimum(np.searchsorted(v.t, r[:, 0].astype(np.int64)), len(v.t) - 1)
        r[:, 0] -= v.t[k] - m.t[k]
        return r, whole

    @classmethod
    def candles(cls, name, p) -> dict:
        m, g = cls.market(name), str(p.get("granularity") or "S5")
        if g not in SECONDS:
            raise Wrong(400, "Invalid value specified for 'granularity'")
        since, until, count = cls.moment(p.get("from")), cls.moment(p.get("to")), p.get("count")
        count = min(int(float(count)), 5000) if count else None
        cls.ask(("candles", name, g, str(p.get("from")), count))
        cls.account.asked[(m.name, SECONDS[g])] = cls.account.asked.get((m.name, SECONDS[g]), 0) + 1
        if count is None and since is None and until is None:
            count = 500
        if until is not None and since is None and count:
            r, whole = cls.rows(m, SECONDS[g], None, None, until - 1)
            r, whole = r[-count:], whole[-count:]
        else:
            r, whole = cls.rows(m, SECONDS[g], count, since, None if until is None else until - 1)
        if since is not None and str(p.get("includeFirst")).lower() == "false" and len(r) and r[0, 0] == since:
            r, whole = r[1:], whole[1:]
        d, kinds, out = cls.digits(m), [k for k, w in (("mid", "M"), ("bid", "B"), ("ask", "A")) if w in str(p.get("price") or "M").upper()], []
        r, whole = r[-5000:], whole[-5000:]
        stamps = [cls.stamp(t) for t in r[:, 0]] if cls.unix else [x + ".000000000Z" for x in np.datetime_as_string(r[:, 0].astype(np.int64).astype("datetime64[s]")).tolist()]
        for (_, o, h, lo, c, v), done, t in zip(r.tolist(), whole.tolist(), stamps):
            q = {"o": f"{o:.{d}f}", "h": f"{h:.{d}f}", "l": f"{lo:.{d}f}", "c": f"{c:.{d}f}"}
            out.append({"complete": bool(done), "volume": max(int(v), 1), "time": t, **{k: dict(q) for k in kinds}})
        return {"instrument": name, "granularity": g, "candles": out}

    # ---- orders
    @classmethod
    def place(cls, q) -> tuple:
        """a new order: (status, answer)"""
        a, kind = cls.account, str(q.get("type", "MARKET")).upper()
        q = {k: plain(v) for k, v in q.items()}
        if kind in ("TAKE_PROFIT", "STOP_LOSS", "TRAILING_STOP_LOSS"):
            x = cls.trades.get(str(q.get("tradeID")))
            if x is None or not x.units:
                raise Wrong(404, "The Trade specified does not exist", "NO_SUCH_TRADE")
            made = cls.note(kind + "_ORDER", tradeID=x.id, reason="CLIENT_ORDER", **{k: str(q[k]) for k in ("price", "distance") if q.get(k)})
            cls.exit(x, kind, q, made)
            return 201, {"orderCreateTransaction": made, "relatedTransactionIDs": [made["id"]], "lastTransactionID": cls.last()}
        m, name = cls.market(q.get("instrument")), str(q.get("instrument"))
        try:
            units = float(q.get("units"))
        except (TypeError, ValueError):
            raise Wrong(400, "Invalid value specified for 'order.units'") from None
        way, now = 1 if units > 0 else -1, m.price
        made = cls.note(kind + "_ORDER", instrument=name, units=cls.units(units), timeInForce=str(q.get("timeInForce") or "FOK"), positionFill=str(q.get("positionFill") or "DEFAULT"), reason="CLIENT_ORDER",
                        **({"price": str(q["price"])} if q.get("price") else {}), **{k: v for k, v in q.items() if k.endswith("OnFill") and v})
        said = {"orderCreateTransaction": made, "relatedTransactionIDs": [made["id"]], "lastTransactionID": made["id"]}

        def cancelled(why):
            a.refusals[why] = a.refusals.get(why, 0) + 1
            said["orderCancelTransaction"] = cls.note("ORDER_CANCEL", orderID=made["id"], reason=why)
            said["relatedTransactionIDs"] = [made["id"], cls.last()]
            said["lastTransactionID"] = cls.last()
            return 201, said
        if not units:
            raise Wrong(400, "Order units specified are invalid", "UNITS_INVALID")
        if kind == "MARKET" and not a.trades(m):            # [HALTED]
            return cancelled("MARKET_HALTED")
        price = float(q["price"]) if q.get("price") else None
        if kind != "MARKET" and price is None:
            raise Wrong(400, "The price specified is invalid", "PRICE_INVALID")
        how = KINDS.get(kind, "market")
        if kind == "MARKET_IF_TOUCHED":
            how = "stop" if (price > now) == (way > 0) else "target"
        entry, level = price or now, {}
        for key, name_ in EXITS:
            e = q.get(key + "OnFill")
            if e:
                e = e if isinstance(e, dict) else dict(vars(e))
                if name_ == "TRAILING_STOP_LOSS":
                    level[name_] = float(e["distance"])
                else:
                    level[name_] = float(e["price"]) if e.get("price") else entry + float(e["distance"]) * way * (1 if name_ == "TAKE_PROFIT" else -1)
                if not level[name_] > 0:
                    raise Wrong(400, "The price specified is invalid", name_ + "_ON_FILL_PRICE_INVALID")
        if "STOP_LOSS" in level and (level["STOP_LOSS"] - entry) * way >= 0:
            return cancelled("STOP_LOSS_ON_FILL_LOSS")
        if "TAKE_PROFIT" in level and (level["TAKE_PROFIT"] - entry) * way <= 0:
            return cancelled("LOSING_TAKE_PROFIT")
        tif, gtd = str(q.get("timeInForce") or "GTC"), cls.moment(q.get("gtdTime"))
        note = {"oanda": True, "type": kind, "tif": tif, "reason": kind + "_ORDER", "extensions": q.get("tradeClientExtensions"), "orderExtensions": q.get("clientExtensions")}
        note |= {key: q.get(key + "OnFill") for key, _ in EXITS}
        until = gtd if tif == "GTD" else (math.floor((a.now - 22 * 3600) / 86400) + 1) * 86400 + 22 * 3600 if tif == "GFD" else None
        try:
            o = cls.order(made, name, way, abs(units), how, price=price if how == "limit" else None, stop=price if how in ("stop", "target") else None, reduce=q.get("positionFill") == "REDUCE_ONLY", expires=until, note=note)
        except ex.Refused as e:
            return cancelled({"balance": "INSUFFICIENT_MARGIN", "reduce": "REDUCE_ONLY"}.get(e.args[0], "INSUFFICIENT_LIQUIDITY"))
        if o.status == "filled":
            x = cls.trades.get(o.note.get("opened") or "")
            if x is not None:
                for k, v in level.items():
                    e = {"distance" if k == "TRAILING_STOP_LOSS" else "price": v}
                    cls.exit(x, k, e, cls.note(k + "_ORDER", tradeID=x.id, reason="ON_FILL", **{n: str(w) for n, w in e.items()}))
            said["orderFillTransaction"] = o.note["fill"]
            said["relatedTransactionIDs"] = [made["id"], o.note["fill"]["id"]]
        elif level:
            for k, v in level.items():
                a.attach(o, **{{"STOP_LOSS": "loss", "TAKE_PROFIT": "gain", "TRAILING_STOP_LOSS": "trail"}[k]: v}, note={"type": k, "tif": "GTC", "reason": k + "_ORDER"})
        said["lastTransactionID"] = cls.last()
        return 201, said

    @classmethod
    def exit(cls, x, kind, q, made):
        """a stop, a target or a trailing stop for one trade; the one before goes"""
        a, m, way = cls.account, x.market, -1 if x.units > 0 else 1
        before = x.orders.pop(kind, None)
        if before is not None and before.open:
            a.cancel(before.id)
        value = q.get("distance") if kind == "TRAILING_STOP_LOSS" or not q.get("price") else q.get("price")
        if value in (None, ""):
            raise Wrong(400, "The price specified is invalid", "PRICE_INVALID")
        value = float(value)
        if kind != "TRAILING_STOP_LOSS" and not q.get("price"):
            value = m.price + value * way * (1 if kind == "STOP_LOSS" else -1)
        o = cls.order(made, x.name, way, abs(x.units), KINDS[kind], reduce=True, group="t" + x.id, note={"type": kind, "tif": "GTC", "reason": kind + "_ORDER", "trade": x.id}, **({"trail": value} if kind == "TRAILING_STOP_LOSS" else {"stop": value}))
        x.orders[kind] = o
        return o

    @classmethod
    def close(cls, x, units=None) -> dict:
        """a trade, or a part of it, at the market"""
        n = abs(x.units) if units in (None, "", "ALL") else min(abs(float(units)), abs(x.units))
        made = cls.note("MARKET_ORDER", instrument=x.name, units=cls.units(-math.copysign(n, x.units)), timeInForce="FOK", positionFill="REDUCE_ONLY", reason="TRADE_CLOSE", tradeClose={"tradeID": x.id, "units": str(units or "ALL")})
        said = {"orderCreateTransaction": made, "relatedTransactionIDs": [made["id"]]}
        if not cls.account.trades(x.market):
            said["orderCancelTransaction"] = cls.note("ORDER_CANCEL", orderID=made["id"], reason="MARKET_HALTED")
        else:
            o = cls.order(made, x.name, -1 if x.units > 0 else 1, n, reduce=True, note={"type": "MARKET", "trade": x.id, "reason": "MARKET_ORDER_TRADE_CLOSE"})
            said["orderFillTransaction"] = o.note["fill"]
        said["lastTransactionID"] = cls.last()
        return said

    @classmethod
    def find_order(cls, spec):
        spec = str(spec)
        o = cls.account.orders.get(spec) if not spec.startswith("@") else next((x for x in cls.account.orders.values() if (x.note.get("orderExtensions") or {}).get("id") == spec[1:]), None)
        if o is None:
            raise Wrong(404, "The Order ID specified does not exist", "NO_SUCH_ORDER", "ORDER_DOESNT_EXIST")
        return o

    @classmethod
    def find_trade(cls, spec):
        spec = str(spec)
        x = cls.trades.get(spec) if not spec.startswith("@") else next((x for x in cls.trades.values() if (x.extensions or {}).get("id") == spec[1:]), None)
        if x is None:
            raise Wrong(404, "The Trade ID specified does not exist", "NO_SUCH_TRADE")
        return x


class Wrong(Exception):
    """a request OANDA refuses: (status, words, code)"""

    def __init__(self, status, words, code=None, reason=None):
        super().__init__(words)
        self.status, self.said = status, {"errorMessage": words} | ({"errorCode": code} if code else {}) | ({"rejectReason": reason} if reason else {})


def answer(method: str, path: str, params=None, body=None) -> tuple:
    """(status, answer) of one request; path as after the host: v3/accounts/..."""
    try:
        return _answer(method.upper(), [unquote(x) for x in path.strip("/").split("/")][1:], dict(params or {}), body or {})
    except ex.Refused as e:
        return 400, Wrong(400, str(e.args[-1]), str(e.args[0]).upper()).said
    except Wrong as e:
        return e.status, e.said | {"lastTransactionID": Server.last()}


def _answer(method, parts, p, body) -> tuple:
    s, a = Server, Server.account
    if parts[0] == "instruments":
        if parts[2] == "candles":
            return 200, s.candles(parts[1], p)
        m = s.market(parts[1])
        return 200, {parts[2]: {"instrument": parts[1], "time": s.stamp(a.now), "price": s.px(m, m.price), "bucketWidth": "0.00050", "buckets": []}}
    if parts[0] != "accounts":
        raise Wrong(404, "Not found")
    if len(parts) == 1:
        s.ask()
        return 200, {"accounts": [{"id": ACCOUNT, "tags": []}]}
    what, rest = parts[2] if len(parts) > 2 else "", parts[3:]
    last = {"lastTransactionID": s.last()}
    if what in ("", "summary"):
        s.ask("account")
        d = s.summary()
        if not what:
            d |= {"trades": [s.shown_trade(x) for x in s.trades.values() if x.units], "orders": [s.shown_order(o) for o in s.pending()], "positions": [s.shown_position(m, m.name) for m in {x.market for x in s.trades.values()}]}
        return 200, {"account": d} | last
    if what == "configuration":
        q = body or p
        if q.get("marginRate"):
            a.leverage = 1 / float(q["marginRate"])
        return 200, {"clientConfigureTransaction": s.note("CLIENT_CONFIGURE", **{k: str(v) for k, v in q.items()}), "lastTransactionID": s.last()}
    if what == "changes":
        s.ask("changes")
        return 200, {"changes": {"ordersCreated": [], "ordersCancelled": [], "ordersFilled": [], "ordersTriggered": [], "tradesOpened": [], "tradesReduced": [], "tradesClosed": [], "positions": [], "transactions": []}, "state": s.summary()} | last
    if what == "instruments":
        if len(rest) == 2 and rest[1] == "candles":
            return 200, s.candles(rest[0], p)
        asked = p.get("instruments")
        return 200, {"instruments": s.instruments([x for x in (asked if isinstance(asked, str) else ",".join(asked)).split(",") if x] if asked else None)} | last
    if what == "candles":
        return 200, {"latestCandles": [s.candles(x.split(":")[0], {"granularity": x.split(":")[1], "price": x.split(":")[2] if x.count(":") > 1 else "M", "count": 2}) for x in str(p.get("candleSpecifications", "")).split(",") if ":" in x]}
    if what == "pricing":
        asked = p.get("instruments") or ""
        names = [x for x in (asked if isinstance(asked, str) else ",".join(asked)).replace("%2C", ",").split(",") if x]
        s.ask(("pricing", tuple(names)))
        return 200, {"time": s.stamp(a.now), "prices": [s.price(s.market(n), n) for n in names]}
    if what == "orders":
        if method == "POST":
            return s.place(dict((body.get("order") if isinstance(body.get("order"), dict) else None) or body))
        s.ask(("orders", str(p)))
        if not rest:
            state, m = str(p.get("state") or "PENDING"), a.market(p["instrument"]) if p.get("instrument") else None
            rows = [o for o in a.orders.values() if (state == "ALL" or s.shown_order(o)["state"] in (state, {"TRIGGERED": "FILLED"}.get(state))) and (m is None or o.market is m)]
            return 200, {"orders": [s.shown_order(o) for o in rows[::-1][:int(p.get("count") or 50)]]} | last
        o = s.find_order(rest[0])
        if len(rest) > 1 and rest[1] == "cancel":
            if not o.open:
                raise Wrong(404, "The Order ID specified does not exist", "NO_SUCH_ORDER", "ORDER_DOESNT_EXIST")
            a.cancel(o.id)
            if not o.note.get("oanda"):
                s.note("ORDER_CANCEL", orderID=o.id, reason="CLIENT_REQUEST")
            return 200, {"orderCancelTransaction": s.log[-1], "relatedTransactionIDs": [s.last()], "lastTransactionID": s.last()}
        if len(rest) > 1:
            o.note["orderExtensions"] = body.get("clientExtensions")
            return 200, {"orderClientExtensionsModifyTransaction": s.note("ORDER_CLIENT_EXTENSIONS_MODIFY", orderID=o.id)} | last
        if method == "PUT":
            q = dict(body.get("order") or body)
            a.cancel(o.id)
            status, said = s.place({"type": o.note.get("type"), "instrument": o.name, "tradeID": next((x.id for x in s.trades.values() if o in x.orders.values()), None)} | q)
            return status, {"orderCancelTransaction": {"type": "ORDER_CANCEL", "orderID": o.id, "reason": "CLIENT_REQUEST_REPLACED"}} | said
        return 200, {"order": s.shown_order(o)} | last
    if what == "pendingOrders":
        s.ask("pending")
        return 200, {"orders": [s.shown_order(o) for o in s.pending()][::-1]} | last
    if what in ("openTrades", "trades") and not rest:
        s.ask(("trades", str(p)))
        state, m = str(p.get("state") or "OPEN"), a.market(p["instrument"]) if p.get("instrument") else None
        ids = str(p["ids"]).split(",") if p.get("ids") else None
        rows = [x for x in s.trades.values() if (state == "ALL" or bool(x.units) == (state == "OPEN")) and (m is None or x.market is m) and (ids is None or x.id in ids)]
        return 200, {"trades": [s.shown_trade(x) for x in rows[::-1][:int(p.get("count") or 50)]]} | last
    if what == "trades":
        x = s.find_trade(rest[0])
        if len(rest) == 1:
            s.ask(("trade", x.id))
            return 200, {"trade": s.shown_trade(x)} | last
        if rest[1] == "clientExtensions":
            x.extensions = body.get("clientExtensions")
            return 200, {"tradeClientExtensionsModifyTransaction": s.note("TRADE_CLIENT_EXTENSIONS_MODIFY", tradeID=x.id)} | last
        if not x.units:
            raise Wrong(404, "The Trade specified does not exist", "TRADE_DOESNT_EXIST", "TRADE_DOESNT_EXIST")
        if rest[1] == "close":
            return 200, s.close(x, body.get("units"))
        said = {}
        for key, kind in EXITS:
            if key in body:
                q = body[key]
                if not q:
                    before = x.orders.pop(kind, None)
                    if before is not None and before.open:
                        a.cancel(before.id)
                        said[key + "OrderCancelTransaction"] = s.note("ORDER_CANCEL", orderID=before.id, reason="CLIENT_REQUEST")
                else:
                    said[key + "OrderTransaction"] = s.note(kind + "_ORDER", tradeID=x.id, reason="REPLACEMENT", **{k: str(v) for k, v in q.items() if k in ("price", "distance")})
                    s.exit(x, kind, q, said[key + "OrderTransaction"])
        return 200, said | {"relatedTransactionIDs": [s.last()], "lastTransactionID": s.last()}
    if what in ("positions", "openPositions"):
        if not rest:
            s.ask(what)
            rows = [s.shown_position(m, m.name) for m in dict.fromkeys(x.market for x in s.trades.values() if x.units or what == "positions")]
            return 200, {"positions": rows} | last
        m = s.market(rest[0])
        if len(rest) == 1:
            s.ask(("position", m.name))
            return 200, {"position": s.shown_position(m, rest[0])} | last
        said = {}
        for key, way in (("long", 1), ("short", -1)):
            n = body.get(key + "Units")
            rows = [x for x in s.trades.values() if x.market is m and x.units * way > 0]
            if n in (None, "NONE") or not rows and body.get(("short" if way > 0 else "long") + "Units") not in (None, "NONE"):
                continue
            if not rows:
                raise Wrong(400, "The Position requested to be closed out does not exist", "CLOSEOUT_POSITION_DOESNT_EXIST", "CLOSEOUT_POSITION_DOESNT_EXIST")
            left, closed = math.inf if n == "ALL" else abs(float(n)), []
            for x in rows:
                if left > 0:
                    part = min(left, abs(x.units))
                    left -= part
                    closed.append(s.close(x, part))
            fill = dict(closed[-1].get("orderFillTransaction") or {})
            if fill:
                parts_ = [c["orderFillTransaction"] for c in closed if c.get("orderFillTransaction")]
                fill |= {"units": s.units(sum(float(f["units"]) for f in parts_)), "pl": f"{sum(float(f['pl']) for f in parts_):.4f}", "tradesClosed": [t for f in parts_ for t in f.get("tradesClosed", ())]}
                said[key + "OrderFillTransaction"] = fill
            said[key + "OrderCreateTransaction"] = closed[-1]["orderCreateTransaction"]
            if closed[-1].get("orderCancelTransaction"):
                said[key + "OrderCancelTransaction"] = closed[-1]["orderCancelTransaction"]
        if not said:
            raise Wrong(400, "The Position requested to be closed out does not exist", "CLOSEOUT_POSITION_DOESNT_EXIST", "CLOSEOUT_POSITION_DOESNT_EXIST")
        return 200, said | {"relatedTransactionIDs": [s.last()], "lastTransactionID": s.last()}
    if what == "transactions":
        s.ask("transactions")
        if not rest:
            return 200, {"from": s.stamp(a.begin), "to": s.stamp(a.now), "pageSize": 100, "count": len(s.log), "pages": [f"https://api-fxpractice.oanda.com/v3/accounts/{ACCOUNT}/transactions/idrange?from=1&to={s.last()}"]} | last
        if rest[0] == "sinceid":
            return 200, {"transactions": [t for t in s.log if int(t["id"]) > int(p.get("id") or 0)][-1000:]} | last
        if rest[0] == "idrange":
            return 200, {"transactions": [t for t in s.log if int(p.get("from") or 0) <= int(t["id"]) <= int(p.get("to") or 1e18)][-1000:]} | last
        t = next((t for t in s.log if t["id"] == rest[0]), None)
        if t is None:
            raise Wrong(404, "The transaction ID specified does not exist")
        return 200, {"transaction": t} | last
    raise Wrong(404, "Not found")


def stream(kind: str, names) -> object:
    """the messages of a stream: prices once a minute and a heartbeat, or the transactions as they come"""
    s, seen = Server, len(Server.log)
    if kind == "pricing":
        for n in names:
            yield s.price(s.market(n), n)
    while True:
        time.sleep(max(60.0 - s.account.now % 60.0, 0.01))
        if kind == "pricing":
            for n in names:
                m = s.market(n)
                if s.account.trades(m):
                    yield s.price(m, n)
        else:
            new, seen = s.log[seen:], len(s.log)
            yield from new
        yield {"type": "HEARTBEAT", "time": s.stamp(s.account.now), "lastTransactionID": s.last()}


ADDRESS = re.compile(r"https?://(api|stream)-fx(?:trade|practice)\.oanda\.com/(v3/[^?]*)(?:\?(.*))?$")


def rest(method, url, params=None, data=None):
    """an address of OANDA: (status, answer), a generator of lines for a stream, or None where it is another's"""
    found = ADDRESS.match(url)
    if not found:
        return None
    p = dict(parse_qsl(found[3] or "")) | dict(parse_qsl(params) if isinstance(params, str) else params or {})
    if isinstance(data, (str, bytes)):
        try:
            data = json.loads(data)
        except ValueError:
            data = dict(parse_qsl(data if isinstance(data, str) else data.decode()))
    if found[1] == "stream":
        names = [x for x in str(p.get("instruments") or "").split(",") if x]
        return 200, (json.dumps(x).encode() for x in stream("pricing" if "/pricing" in found[2] else "transactions", names))
    return answer(method, found[2], p, data)


# ---- oandapyV20: a request object, an API that sends it
class V20Error(Exception):
    def __init__(self, code=400, msg=""):
        self.code, self.msg = code, msg
        super().__init__(msg)


class StreamTerminated(Exception):
    pass


class Endpoint:
    """one request: METHOD, PATH with its places, HAS names what follows them"""
    METHOD, PATH, HAS, STATUS = "GET", "", (), 200

    def __init__(self, *a, **k):
        names = re.findall(r"{(\w+)}", self.PATH) + list(self.HAS)
        given = dict(zip(names, a)) | k
        self.data, self.params = plain(given.get("data")), given.get("params")
        self._path = self.PATH.format(**{n: given.get(n, "") for n in re.findall(r"{(\w+)}", self.PATH)})
        self.response, self.status_code, self.expected_status = None, None, self.STATUS

    @property
    def method(self):
        return self.METHOD

    def __str__(self):
        return self._path

    def terminate(self, message=""):
        self._over = True


def endpoint(name, path, has=(), method="GET", status=200, stream_of=None):
    return type(name, (Endpoint,), {"PATH": path, "HAS": has, "METHOD": method, "STATUS": status, "STREAM": stream_of})


ONE = "v3/accounts/{accountID}"
ENDPOINTS = {
    "accounts": {"AccountList": ("v3/accounts",), "AccountDetails": (ONE,), "AccountSummary": (ONE + "/summary",), "AccountInstruments": (ONE + "/instruments", ("params",)), "AccountChanges": (ONE + "/changes", ("params",)),
                 "AccountConfiguration": (ONE + "/configuration", ("data",), "PATCH")},
    "instruments": {"InstrumentsCandles": ("v3/instruments/{instrument}/candles", ("params",)), "InstrumentsOrderBook": ("v3/instruments/{instrument}/orderBook", ("params",)),
                    "InstrumentsPositionBook": ("v3/instruments/{instrument}/positionBook", ("params",))},
    "orders": {"OrderCreate": (ONE + "/orders", ("data",), "POST", 201), "OrderList": (ONE + "/orders", ("params",)), "OrdersPending": (ONE + "/pendingOrders",), "OrderDetails": (ONE + "/orders/{orderID}",),
               "OrderReplace": (ONE + "/orders/{orderID}", ("data",), "PUT", 201), "OrderCancel": (ONE + "/orders/{orderID}/cancel", (), "PUT"), "OrderClientExtensions": (ONE + "/orders/{orderID}/clientExtensions", ("data",), "PUT")},
    "positions": {"PositionList": (ONE + "/positions",), "OpenPositions": (ONE + "/openPositions",), "PositionDetails": (ONE + "/positions/{instrument}",), "PositionClose": (ONE + "/positions/{instrument}/close", ("data",), "PUT")},
    "pricing": {"PricingInfo": (ONE + "/pricing", ("params",)), "PricingStream": (ONE + "/pricing/stream", ("params",), "GET", 200, "pricing")},
    "trades": {"TradesList": (ONE + "/trades", ("params",)), "OpenTrades": (ONE + "/openTrades",), "TradeDetails": (ONE + "/trades/{tradeID}",), "TradeClose": (ONE + "/trades/{tradeID}/close", ("data",), "PUT"),
               "TradeCRCDO": (ONE + "/trades/{tradeID}/orders", ("data",), "PUT"), "TradeClientExtensions": (ONE + "/trades/{tradeID}/clientExtensions", ("data",), "PUT")},
    "forexlabs": {n: ("labs/v1/" + n.lower(), ("params",)) for n in ("Calendar", "HistoricalPositionRatios", "Spreads", "CommitmentsOfTraders", "OrderbookData", "Autochartist")},
    "transactions": {"TransactionList": (ONE + "/transactions", ("params",)), "TransactionDetails": (ONE + "/transactions/{transactionID}",), "TransactionIDRange": (ONE + "/transactions/idrange", ("params",)),
                     "TransactionsSinceID": (ONE + "/transactions/sinceid", ("params",)), "TransactionsStream": (ONE + "/transactions/stream", ("params",), "GET", 200, "transactions")},
}


class API:
    def __init__(self, access_token=None, environment="practice", headers=None, request_params=None, *a, **k):
        self.access_token, self.environment, self.headers, self._request_params = access_token, environment, headers or {}, request_params or {}
        self.client = types.SimpleNamespace(headers=dict(self.headers), close=lambda: None)

    @property
    def request_params(self):
        return self._request_params

    def close(self):
        pass

    def request(self, r):
        params = dict(r.params or {})
        if getattr(r, "STREAM", None):
            return self._stream(r, [x for x in str(params.get("instruments") or "").split(",") if x])
        r.status_code, said = answer(r.method, str(r), params, plain(r.data))
        if r.status_code >= 400:
            raise V20Error(r.status_code, json.dumps(said))
        r.response = said
        return said

    @staticmethod
    def _stream(r, names):
        r.status_code = 200
        for message in stream(r.STREAM, names):
            if getattr(r, "_over", False):
                raise StreamTerminated("stream terminated")
            yield message


def plain(x):
    """a request body as OANDA reads it"""
    if isinstance(getattr(type(x), "data", None), property):
        x = x.data
    if isinstance(x, np.generic):
        x = x.item()
    if hasattr(x, "value") and not isinstance(x, (dict, str)):
        x = x.value
    if isinstance(x, str) and x[:1] == "{":
        x = json.loads(x)
    if isinstance(x, dict):
        return {k: plain(v) for k, v in x.items() if v is not None}
    return x


class Body:
    """what a request class of oandapyV20.contrib builds: `data`"""
    NAMES, FIXED, ORDER = (), {}, False

    def __init__(self, *a, **k):
        given = dict(self.FIXED) | dict(zip(self.NAMES, a)) | k
        self._data = {n: v if isinstance(v, (dict, bool)) else str(v) for n, v in ((n, plain(v)) for n, v in given.items()) if v is not None}

    @property
    def data(self):
        return {"order": dict(self._data)} if self.ORDER else dict(self._data)

    def __repr__(self):
        return json.dumps(self.data)


def body(name, names, order=False, **fixed):
    return type(name, (Body,), {"NAMES": names, "FIXED": fixed, "ORDER": order})


REQUESTS = [
    body("MarketOrderRequest", ("instrument", "units", "priceBound", "positionFill", "clientExtensions", "takeProfitOnFill", "timeInForce", "stopLossOnFill", "trailingStopLossOnFill", "tradeClientExtensions"), True, type="MARKET", timeInForce="FOK",
         positionFill="DEFAULT"),
    body("LimitOrderRequest", ("instrument", "units", "price", "positionFill", "clientExtensions", "takeProfitOnFill", "timeInForce", "gtdTime", "stopLossOnFill", "trailingStopLossOnFill", "tradeClientExtensions", "triggerCondition"), True, type="LIMIT",
         timeInForce="GTC", positionFill="DEFAULT"),
    body("StopOrderRequest", ("instrument", "units", "price", "priceBound", "positionFill", "timeInForce", "gtdTime", "triggerCondition"), True, type="STOP", timeInForce="GTC", positionFill="DEFAULT"),
    body("MITOrderRequest", ("instrument", "units", "price", "priceBound", "positionFill", "timeInForce", "gtdTime", "triggerCondition"), True, type="MARKET_IF_TOUCHED", timeInForce="GTC", positionFill="DEFAULT"),
    body("TakeProfitOrderRequest", ("tradeID", "price", "clientTradeID", "timeInForce"), True, type="TAKE_PROFIT", timeInForce="GTC"),
    body("StopLossOrderRequest", ("tradeID", "distance", "price", "clientTradeID", "timeInForce"), True, type="STOP_LOSS", timeInForce="GTC"),
    body("TrailingStopLossOrderRequest", ("tradeID", "distance", "clientTradeID", "timeInForce"), True, type="TRAILING_STOP_LOSS", timeInForce="GTC"),
    body("TakeProfitDetails", ("price", "timeInForce", "gtdTime", "clientExtensions"), timeInForce="GTC"), body("StopLossDetails", ("price", "distance", "timeInForce", "gtdTime", "clientExtensions"), timeInForce="GTC"),
    body("TrailingStopLossDetails", ("distance", "timeInForce", "gtdTime", "clientExtensions"), timeInForce="GTC"), body("ClientExtensions", ("clientID", "clientTag", "clientComment")),
    body("TradeCloseRequest", ("units",), units="ALL"), body("PositionCloseRequest", ("longUnits", "longClientExtensions", "shortUnits", "shortClientExtensions")),
]


def candle_requests(instrument, params=None):
    """InstrumentsCandlesFactory: a span too long for one answer in several requests"""
    p = dict(params or {})
    seconds, since = SECONDS.get(p.get("granularity", "S5"), 60), Server.moment(p.get("from"))
    if since is None:
        yield INSTRUMENTS["InstrumentsCandles"](instrument=instrument, params=p)
        return
    until, count = min(Server.moment(p.get("to")) or Server.account.now, Server.account.now), int(p.pop("count", 500) or 500)
    while since < until:
        end = min(since + seconds * count, until)
        yield INSTRUMENTS["InstrumentsCandles"](instrument=instrument, params=p | {"from": Server.stamp(since), "to": Server.stamp(end)})
        since = end


# ---- v20: OANDA's own library, whose answers are objects
NUMBERS = re.compile(r"^-?\d+\.\d+$|^-?\d+$")
WORDS = {"id", "tradeID", "orderID", "time", "lastTransactionID", "accountID", "tradeIDs", "batchID", "openTime", "closeTime", "createTime"}


class Thing:
    """an answer of v20 as an object: numbers are numbers, what is not there is None"""

    def __init__(self, d=None, **k):
        for key, v in {**(d or {}), **k}.items():
            setattr(self, key, thing(v, key))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return None

    def dict(self):
        return {k: v.dict() if isinstance(v, Thing) else [x.dict() if isinstance(x, Thing) else x for x in v] if isinstance(v, list) else v for k, v in vars(self).items() if v is not None}

    json = lambda self: json.dumps(self.dict(), default=str)        # noqa: E731
    yaml = title = summary = __str__ = json
    data = property(dict)


def thing(v, key=""):
    if isinstance(v, dict):
        return Thing(v)
    if isinstance(v, list):
        return [thing(x, key) for x in v]
    return float(v) if isinstance(v, str) and key not in WORDS and NUMBERS.match(v) else v


class Response:
    def __init__(self, status, said, parts=None):
        self.status, self.reason, self.raw_body, self._parts = status, "OK" if status < 300 else "Bad Request", said, parts
        self.body = {k: thing(v, k) for k, v in said.items()}
        self.path, self.method = "", ""

    def get(self, name, expected=None):
        if expected is not None and str(self.status) != str(expected):
            raise ValueError(f"response had status {self.status}, {expected} expected: {self.raw_body.get('errorMessage')}")
        if name not in self.body:
            raise KeyError(f"Response has no field {name}")
        return self.body[name]

    def parts(self):
        for m in self._parts or ():
            yield ("pricing.PricingHeartbeat" if m["type"] == "HEARTBEAT" else "pricing.ClientPrice" if "bids" in m else "transaction.Transaction"), thing(m)

    def __str__(self):
        return json.dumps(self.raw_body)


def send(method, path, params=None, data=None):
    return Response(*answer(method, path, params, plain(data)))


class Part:
    """ctx.order, ctx.trade ...: each call is one request; keywords are its parameters or its body"""

    def __init__(self, **calls):
        self.__dict__.update(calls)


def names_of(k) -> dict:
    """the parameters of the interface: fromTime is `from` there"""
    return {{"fromTime": "from", "toTime": "to", "fromTransactionID": "from", "toTransactionID": "to"}.get(n, n): ",".join(map(str, v)) if isinstance(v, (list, tuple)) else v for n, v in k.items() if v is not None}


class Context:
    def __init__(self, hostname="api-fxpractice.oanda.com", port=443, ssl=True, application="", token="", decimal_number_as_float=True, stream_chunk_size=512, stream_timeout=10, datetime_format="RFC3339", poll_timeout=2, **k):
        self.hostname, self.port, self.token, self.datetime_format = hostname, port, token, datetime_format
        if str(datetime_format).upper() == "UNIX":
            Server.unix = True
        one = lambda a: f"v3/accounts/{a}"          # noqa: E731

        def get(path):
            return lambda account="", *a, **k: send("GET", f"{one(account)}/{path}".rstrip("/") + "".join(f"/{x}" for x in a), names_of(k))

        def order(kind):
            return lambda account, **k: send("POST", one(account) + "/orders", None, {"order": ({"type": kind} if kind else {}) | k})

        def create(account, order=None, **k):
            return send("POST", one(account) + "/orders", None, {"order": order if order is not None else k})
        self.account = Part(list=lambda **k: send("GET", "v3/accounts"), get=get(""), summary=get("summary"), instruments=get("instruments"), changes=get("changes"),
                            configure=lambda a, **k: send("PATCH", one(a) + "/configuration", None, k))
        self.instrument = Part(candles=lambda instrument, **k: send("GET", f"v3/instruments/{instrument}/candles", names_of(k)), order_book=lambda instrument, **k: send("GET", f"v3/instruments/{instrument}/orderBook"),
                               position_book=lambda instrument, **k: send("GET", f"v3/instruments/{instrument}/positionBook"))
        self.order = Part(create=create, market=order("MARKET"), limit=order("LIMIT"), stop=order("STOP"), market_if_touched=order("MARKET_IF_TOUCHED"), take_profit=order("TAKE_PROFIT"), stop_loss=order("STOP_LOSS"),
                          trailing_stop_loss=order("TRAILING_STOP_LOSS"), list=get("orders"), list_pending=get("pendingOrders"), get=get("orders"), cancel=lambda a, o, **k: send("PUT", f"{one(a)}/orders/{o}/cancel"),
                          replace=lambda a, o, order=None, **k: send("PUT", f"{one(a)}/orders/{o}", None, {"order": order if order is not None else k}))
        self.trade = Part(list=get("trades"), list_open=get("openTrades"), get=get("trades"), close=lambda a, t, **k: send("PUT", f"{one(a)}/trades/{t}/close", None, k),
                          set_dependent_orders=lambda a, t, **k: send("PUT", f"{one(a)}/trades/{t}/orders", None, k))
        self.position = Part(list=get("positions"), list_open=get("openPositions"), get=get("positions"), close=lambda a, i, **k: send("PUT", f"{one(a)}/positions/{i}/close", None, k))
        self.pricing = Part(get=get("pricing"), candles=lambda a, instrument, **k: send("GET", f"v3/instruments/{instrument}/candles", names_of(k)),
                            stream=lambda a, instruments="", **k: Response(200, {}, stream("pricing", str(names_of({"i": instruments})["i"]).split(","))))
        self.transaction = Part(list=get("transactions"), get=get("transactions"), range=get("transactions/idrange"), since=get("transactions/sinceid"), stream=lambda a, **k: Response(200, {}, stream("transactions", ())))

    def set_token(self, token):
        self.token = token

    def set_header(self, *a):
        pass

    set_convert_decimal_number_to_native = set_header

    def datetime_to_str(self, t):
        return Server.stamp(Server.moment(t))

    @staticmethod
    def convert_decimal_number(x):
        return float(x)


# ---- oanda_candles: Pair.EUR_USD, Gran.M15, a collector that hands out the last candles
class Name(str):
    """a name out of a list: Pair.EUR_USD, OrderType.MARKET; it is its own word"""
    value = name = property(lambda self: str(self))


class Names(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Name(name)

    def __getitem__(cls, name):
        return Name(name)

    def __call__(cls, *a):
        return Name(a[0]) if a else super().__call__()

    def __iter__(cls):
        return iter([Name(x) for x in cls.definitions])


def names(title, known=()):
    known = {k: k for k in known}
    return Names(title, (), {"definitions": known, "__getitem__": lambda self, k: known.get(k, k)})


LISTS = {"CandlestickGranularity": tuple(SECONDS), "OrderType": ("MARKET", "LIMIT", "STOP", "MARKET_IF_TOUCHED", "TAKE_PROFIT", "STOP_LOSS", "TRAILING_STOP_LOSS", "FIXED_PRICE"), "TimeInForce": ("GTC", "GTD", "GFD", "FOK", "IOC"),
         "OrderPositionFill": ("OPEN_ONLY", "REDUCE_FIRST", "REDUCE_ONLY", "DEFAULT"), "OrderState": ("PENDING", "FILLED", "TRIGGERED", "CANCELLED"), "TradeState": ("OPEN", "CLOSED", "CLOSE_WHEN_TRADEABLE"),
         "TradeStateFilter": ("OPEN", "CLOSED", "CLOSE_WHEN_TRADEABLE", "ALL"), "PriceStatus": ("tradeable", "non-tradeable", "invalid"), "OrderTriggerCondition": ("DEFAULT", "INVERSE", "BID", "ASK", "MID")}


class CandleClient:
    def __init__(self, token="", real=False, *a, **k):
        pass

    def get_collector(self, pair, gran):
        return CandleCollector(self, pair, gran)

    def grab(self, pair, gran, count=200):
        return self.get_collector(pair, gran).grab(count)


class CandleCollector:
    def __init__(self, client, pair, gran):
        self.pair, self.gran = str(pair), str(gran)

    def grab(self, count):
        out = []
        for c in Server.candles(self.pair, {"granularity": self.gran, "count": count, "price": "MBA"})["candles"]:
            sides = {k: types.SimpleNamespace(**{n: float(v) for n, v in c[k].items()}) for k in ("bid", "ask", "mid")}
            out.append(types.SimpleNamespace(time=datetime.fromtimestamp(Server.moment(c["time"]), timezone.utc), volume=c["volume"], complete=c["complete"], **sides))
        return out


# ---- tpqoa
class Tpqoa:
    def __init__(self, conf_file="", *a, **k):
        self.account_id, self.account_type, self.access_token, self.hostname, self.stream_hostname = ACCOUNT, "practice", "demo", "api-fxpractice.oanda.com", "stream-fxpractice.oanda.com"
        self.ctx = self.ctx_stream = Context()
        self.suffix, self.stop_stream, self.ticks = ".000000000Z", False, 0

    def get_instruments(self):
        return sorted((x["displayName"], x["name"]) for x in answer("GET", f"v3/accounts/{ACCOUNT}/instruments")[1]["instruments"])

    def get_history(self, instrument, start, end, granularity, price="M", localize=True, **k):
        s, since, until, out = Server, Server.moment(start), min(Server.moment(end), Server.account.now), []
        while since < until:
            stop = min(since + 4000 * SECONDS[granularity], until)
            out += s.candles(instrument, {"granularity": granularity, "from": s.stamp(since), "to": s.stamp(stop), "price": price})["candles"]
            since = stop
        side = {"B": "bid", "A": "ask"}.get(price, "mid")
        d = pd.DataFrame([{"time": c["time"], **{n: float(v) for n, v in c[side].items()}, "volume": c["volume"], "complete": c["complete"]} for c in out], columns=["time", "o", "h", "l", "c", "volume", "complete"])
        d["time"] = pd.to_datetime(d["time"], utc=True)
        d = d.drop_duplicates("time").set_index("time")
        return d.tz_localize(None) if localize else d

    def get_prices(self, instrument):
        p = Server.price(Server.market(instrument), instrument)
        return p["time"], float(p["bids"][0]["price"]), float(p["asks"][0]["price"])

    def create_order(self, instrument, units, price=None, sl_distance=None, tsl_distance=None, tp_price=None, comment=None, touch=False, suppress=False, ret=False, **k):
        q = {"instrument": instrument, "units": str(units), "type": "MARKET" if price is None else "MARKET_IF_TOUCHED" if touch else "LIMIT", "price": price}
        for key, value in (("stopLossOnFill", sl_distance and {"distance": sl_distance}), ("trailingStopLossOnFill", tsl_distance and {"distance": tsl_distance}), ("takeProfitOnFill", tp_price and {"price": tp_price})):
            if value:
                q[key] = value
        said = answer("POST", f"v3/accounts/{ACCOUNT}/orders", None, {"order": {k: v for k, v in q.items() if v is not None}})[1]
        order = said.get("orderFillTransaction") or said.get("orderCancelTransaction") or said.get("orderCreateTransaction") or said
        if not suppress and not ret:
            print(json.dumps(order))
        return order if ret else None

    def on_success(self, time, bid, ask):  # noqa: A002
        print(time, bid, ask)

    def stream_data(self, instrument, stop=None, ret=False, callback=None):
        self.stream_instrument, self.ticks, said = instrument, 0, []
        for m in stream("pricing", [instrument]):
            if m["type"] == "PRICE":
                self.ticks += 1
                got = m["time"], float(m["bids"][0]["price"]), float(m["asks"][0]["price"])
                (callback or self.on_success)(*((instrument,) + got if callback else got))
                said.append(m)
                if stop is not None and self.ticks >= stop:
                    break
            if self.stop_stream:
                break
        return said if ret else None

    def get_account_summary(self, detailed=False):
        return answer("GET", f"v3/accounts/{ACCOUNT}" + ("" if detailed else "/summary"))[1]["account"]

    def get_positions(self):
        return answer("GET", f"v3/accounts/{ACCOUNT}/openPositions")[1]["positions"]

    def get_transactions(self, tid=0):
        return answer("GET", f"v3/accounts/{ACCOUNT}/transactions/sinceid", {"id": tid})[1]["transactions"]

    def print_transactions(self, tid=0):
        for t in self.get_transactions(tid):
            print(t["id"], t["time"], t["type"], t.get("instrument"), t.get("units"), t.get("pl"))

    def cancel_order(self, order_id):
        return answer("PUT", f"v3/accounts/{ACCOUNT}/orders/{order_id}/cancel")[1]

    def get_tradeable(self, instrument):
        return Server.account.trades(Server.market(instrument))


INSTRUMENTS = {}


def no_name(name):
    raise AttributeError(name)


def modules(account: ex.Account, ask) -> dict:
    Server.account, Server.ask, Server.trades, Server.log, Server.unix = account, staticmethod(ask), {}, [], False
    account.aliases.update({contract: name for name, contract in CONTRACTS.items()} | {"DE40_EUR": "GER40", "NATGAS_USD": "NATGAS"})
    if not account.text or re.search(r"oanda|\bv20\b|tpqoa", account.text, re.I):       # the orders of another client are none of its trades
        account.listeners.append(Server.heard)
    out = {}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out and not hasattr(out[above], last):
            setattr(out[above], last, m)

    errors = {"V20Error": V20Error, "StreamTerminated": StreamTerminated}
    module("oandapyV20", API=API, V20Error=V20Error, __version__="0.7.2")
    module("oandapyV20.oandapyV20", API=API, V20Error=V20Error)
    module("oandapyV20.exceptions", **errors)
    module("oandapyV20.endpoints")
    for name, classes in ENDPOINTS.items():
        made = {n: endpoint(n, *spec) for n, spec in classes.items()}
        if name == "instruments":
            INSTRUMENTS.update(made)
        module("oandapyV20.endpoints." + name, **made)
    module("oandapyV20.endpoints.apirequest", APIRequest=Endpoint)
    given = {c.__name__: c for c in REQUESTS}
    module("oandapyV20.contrib")
    module("oandapyV20.contrib.requests", **given)
    for name in given:
        module("oandapyV20.contrib.requests." + name.lower(), **{name: given[name]})
    module("oandapyV20.contrib.factories", InstrumentsCandlesFactory=candle_requests)
    kinds = {n: type(n, (), {"__init__": lambda self, x=None, *a, **k: setattr(self, "value", str(x))}) for n in ("AccountID", "AccountUnits", "DateTime", "OrderID", "OrderIdentifier", "OrderSpecifier", "PriceValue", "TradeID", "Units")}
    module("oandapyV20.types", **kinds)
    module("oandapyV20.definitions")
    for part, given in (("instruments", ("CandlestickGranularity",)), ("orders", ("OrderType", "TimeInForce", "OrderPositionFill", "OrderState", "OrderTriggerCondition")), ("trades", ("TradeState", "TradeStateFilter")), ("pricing", ("PriceStatus",)),
                        ("accounts", ()), ("positions", ()), ("primitives", ()), ("transactions", ())):
        module("oandapyV20.definitions." + part, definitions={n: names(n, LISTS[n]).definitions for n in given}, **{n: names(n, LISTS[n]) for n in given})
        out["oandapyV20.definitions." + part].__getattr__ = lambda n: names(n) if n[:1].isupper() else no_name(n)
    module("oandapyV20.contrib.generic", granularity_to_time=lambda g: SECONDS[g], secs2time=lambda t: datetime.fromtimestamp(t, timezone.utc).replace(tzinfo=None))
    module("exampleauth", exampleAuth=lambda: (ACCOUNT, "demo"))
    module("exampleauth.exampleauth", exampleAuth=lambda: (ACCOUNT, "demo"))
    module("oanda_candles", Pair=names("Pair"), Gran=names("Gran", SECONDS), CandleClient=CandleClient, CandleCollector=CandleCollector)
    module("v20", Context=Context, __version__="3.0.25")
    module("v20.context", Context=Context)
    module("v20.response", Response=Response)
    module("v20.errors", V20ConnectionError=type("V20ConnectionError", (Exception,), {}), V20Timeout=type("V20Timeout", (Exception,), {}), ResponseNoField=KeyError, ResponseUnexpectedStatus=ValueError)
    fixed = {"MarketOrderRequest": "MARKET", "LimitOrderRequest": "LIMIT", "StopOrderRequest": "STOP", "MarketIfTouchedOrderRequest": "MARKET_IF_TOUCHED", "TakeProfitOrderRequest": "TAKE_PROFIT", "StopLossOrderRequest": "STOP_LOSS",
             "TrailingStopLossOrderRequest": "TRAILING_STOP_LOSS"}
    things = {n: (lambda kind: lambda **k: Thing({"type": kind} | {a: v.dict() if isinstance(v, Thing) else v for a, v in k.items()}))(kind) for n, kind in fixed.items()}
    details = {n: (lambda **k: Thing(k)) for n in ("TakeProfitDetails", "StopLossDetails", "TrailingStopLossDetails", "ClientExtensions")}
    for name in ("account", "instrument", "order", "position", "pricing", "trade", "transaction", "primitives", "user", "common"):
        module("v20." + name, **things, **details)
    module("tpqoa", tpqoa=Tpqoa, __version__="0.0.70")
    module("tpqoa.tpqoa", tpqoa=Tpqoa)
    return out
