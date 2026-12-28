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
"""metaapi_names.py: MetaApi - a MetaTrader account behind an address - on the account of exchange.py.

`rest` answers its addresses: the terminal's (positions, orders, prices, trade), the candles' and the accounts'. Over it stands the Python package
metaapi_cloud_sdk below; the JavaScript one is in js/live_clients.js and asks the same addresses.

[TICKETS] The account hedges, as MetaTrader keeps it: each entry is a position of its own under the number of its order, with its own stop, target and
trailing stop, and it is closed under that number.
[LOTS] A volume is in lots of the contract: 100000 units of a currency, 100 ounces of gold, one of an index or a coin; hundredths of a lot, not less.
[BROKER-NAMES] XAUUSDm, EURUSD.pro, US30.cash, GOLD are the markets without a broker's ending.
[SHUT] Nothing is bought or closed at the market while it is shut: TRADE_RETCODE_MARKET_CLOSED, as a server says it."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import math
import re
import types
from urllib.parse import parse_qsl, unquote

import numpy as np

from . import exchange as ex
from .oanda_names import Server
from .terminal5 import ALIAS, KINDS

ID = "3f2a7c1e-5b84-4d09-9e61-7a0c5d2b8f14"
MINUTE = 60
FRAMES = {"1m": 60, "2m": 120, "3m": 180, "4m": 240, "5m": 300, "6m": 360, "10m": 600, "12m": 720, "15m": 900, "20m": 1200, "30m": 1800, "1h": 3600, "2h": 7200, "3h": 10800, "4h": 14400, "6h": 21600,
          "8h": 28800, "12h": 43200, "1d": 86400, "1w": 604800, "1mn": 2592000}
OTHERS = "US2000 JPN225 FRA40 EUSTX50 AUS200 SPOTCRUDE SPOTBRENT NATGAS COPPER".split()
CODES = {10009: ("TRADE_RETCODE_DONE", "Request completed"), 10013: ("TRADE_RETCODE_INVALID", "Invalid request"), 10014: ("TRADE_RETCODE_INVALID_VOLUME", "Invalid volume in the request"),
         10015: ("TRADE_RETCODE_INVALID_PRICE", "Invalid price in the request"), 10016: ("TRADE_RETCODE_INVALID_STOPS", "Invalid stops in the request"), 10018: ("TRADE_RETCODE_MARKET_CLOSED", "Market is closed"),
         10019: ("TRADE_RETCODE_NO_MONEY", "There is not enough money to complete the request"), 4753: ("ERR_TRADE_POSITION_NOT_FOUND", "Position not found"), 4754: ("ERR_TRADE_ORDER_NOT_FOUND", "Order not found")}
WRONG = {"balance": 10019, "quantity": 10014, "price": 10015, "trigger": 10015, "reduce": 4753}
KIND = {"LIMIT": "limit", "STOP": "stop", "STOP_LIMIT": "stop_limit"}
ADDRESS = re.compile(r"https?://mt-[\w-]*(?:client|provisioning|market-data)[\w-]*\.[\w.-]*agiliumtrade\.ai(?::\d+)?/users/current/([^?]*)(?:\?(.*))?$", re.I)


class Wrong(Exception):
    """a trade the server does not do: its number"""


class Unknown(Exception):
    """an address or a value that is none: (status, kind, words)"""


class Cloud:
    """MetaApi's side of the wire"""
    account: ex.Account = None
    ask = staticmethod(lambda *a: None)
    clock = (None, {})      # the moment said last, and its words

    # ---- words
    @classmethod
    def times(cls, t) -> dict:
        """a moment in the world and on the clock of a broker: New York and seven hours"""
        if cls.clock[0] == t:
            return cls.clock[1]
        utc, wall = dt.datetime.fromtimestamp(t, dt.timezone.utc), dt.datetime.fromtimestamp(t, ex.NEW_YORK) + dt.timedelta(hours=7)
        cls.clock = t, {"time": utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z", "brokerTime": wall.strftime("%Y-%m-%d %H:%M:%S.") + f"{wall.microsecond // 1000:03d}"}
        return cls.clock[1]

    @classmethod
    def alias(cls, name) -> str:
        """[BROKER-NAMES]"""
        a, name = cls.account, str(name or "")
        if not name:
            raise Unknown(400, "ValidationError", "symbol is required")
        if name not in a.names and name.upper() not in a.aliases:
            flat = re.sub(r"[^A-Z0-9]", "", name.upper())
            known = ALIAS.get(flat) or (flat if flat in a.available else next((ALIAS.get(n, n) for n in sorted(set(cls.symbols()) | set(ALIAS), key=len, reverse=True) if flat.startswith(n) and len(flat) - len(n) <= 5), None))
            if known in a.available:
                a.aliases[name.upper()] = known
        return name

    @classmethod
    def market(cls, name):
        return cls.account.market(cls.alias(name))

    @classmethod
    def symbols(cls) -> list:
        have, coins = cls.account.available, {c + "USD" for c in ex.COINS}
        return sorted(n for n in have if n in KINDS or n in coins or n in OTHERS or re.fullmatch(r"(?:EUR|GBP|AUD|NZD|USD|CAD|CHF|XAU|XAG|XPT|XPD)(?:USD|EUR|GBP|JPY|CHF|AUD|CAD|NZD|SGD|NOK|SEK|ZAR|MXN|TRY|PLN|HUF|CZK|CNH|HKD)", n))

    @staticmethod
    def lot(m) -> tuple:
        """[LOTS] (units in a lot, digits of the price)"""
        return KINDS.get(m.name) or ((100, 2) if m.name[:3] in ("XPT", "XPD") else (100_000, 3 if m.quote == "JPY" else 5) if m.pair else (1, 2))

    @classmethod
    def units(cls, m, volume) -> float:
        try:
            v = float(volume)
        except (TypeError, ValueError):
            raise Unknown(400, "ValidationError", "volume must be a number") from None
        if not v >= 0.01 - 1e-9 or abs(v * 100 - round(v * 100)) > 1e-6 or v > 1e6:
            raise Wrong(10014)
        return round(v * 100) / 100 * cls.lot(m)[0]

    @classmethod
    def level(cls, q, key, m, way, units, now):
        """the price of a stop or a target, however it is said"""
        v, how = q.get(key), q.get(key + "Units")
        if isinstance(v, dict):
            v, how = v.get("value"), v.get("units") or how
        v = float(v or 0)
        if not v or v != v:
            return None
        far = {None: None, "ABSOLUTE_PRICE": None, "RELATIVE_PRICE": v, "RELATIVE_POINTS": v * 10.0 ** -cls.lot(m)[1], "RELATIVE_PIPS": v * 10.0 ** (1 - cls.lot(m)[1]), "RELATIVE_CURRENCY": v / (units * cls.account.rate(m)),
               "RELATIVE_BALANCE_PERCENTAGE": v / 100 * cls.account.cash / (units * cls.account.rate(m))}[how]
        off = -way if key == "stopLoss" else way
        px = v if far is None else now + off * far
        if (px - now) * off <= 0 or px <= 0:
            raise Wrong(10016)
        return px

    @classmethod
    def trail(cls, q, m):
        t = q.get("trailingStopLoss")
        if not t:
            return None
        d = t.get("distance")
        if not d:
            raise Unknown(400, "ValidationError", "a trailing stop by thresholds is not supported yet")
        return float(d["distance"]) * {"RELATIVE_POINTS": 10.0 ** -cls.lot(m)[1], "RELATIVE_PIPS": 10.0 ** (1 - cls.lot(m)[1])}.get(d.get("units"), 1.0)

    # ---- what there is
    @classmethod
    def price(cls, name) -> dict:
        m, a = cls.market(name), cls.account
        cls.ask(("price", m.name))
        lot, d = cls.lot(m)
        px, value = round(m.price, d), lot * 10.0 ** -d * a.rate(m)
        return {"symbol": name, "bid": px, "ask": px, **cls.times(a.now if a.trades(m) else float(m.t[max(m.i, 0)])), "profitTickValue": value, "lossTickValue": value, "accountCurrencyExchangeRate": 1}

    @classmethod
    def specification(cls, name) -> dict:
        m = cls.account.look(cls.alias(name))
        lot, d = cls.lot(m)
        base = name[:3].upper() if m.pair else "USD"
        return {"symbol": name, "tickSize": 10.0 ** -d, "minVolume": 0.01, "maxVolume": 100, "volumeStep": 0.01, "contractSize": lot, "digits": d, "point": 10.0 ** -d, "pipSize": 10.0 ** (1 - d), "stopsLevel": 0, "freezeLevel": 0,
                "executionMode": "SYMBOL_TRADE_EXECUTION_MARKET", "tradeMode": "SYMBOL_TRADE_MODE_FULL", "fillingModes": ["SYMBOL_FILLING_IOC", "SYMBOL_FILLING_FOK"], "description": name, "baseCurrency": base, "profitCurrency": m.quote,
                "marginCurrency": base, "swapMode": "SYMBOL_SWAP_MODE_POINTS", "swapLong": 0, "swapShort": 0, "swapRollover3Days": "WEDNESDAY", "hedgedMargin": 0, "initialMargin": 0, "maintenanceMargin": 0, "allowedOrderTypes": ["SYMBOL_ORDER_MARKET", "SYMBOL_ORDER_LIMIT", "SYMBOL_ORDER_STOP"],
                "quoteSessions": {}, "tradeSessions": {}, "path": name}

    @classmethod
    def candles(cls, name, frame, start=None, limit=None) -> list:
        """up to `limit` candles that begin not after `start`, the oldest first, the one under way the last"""
        if frame not in FRAMES:
            raise Unknown(400, "ValidationError", f"timeframe {frame} is not one of {', '.join(FRAMES)}")
        m, a, seconds = cls.market(name), cls.account, FRAMES[frame]
        cls.ask(("candles", name, frame, str(start), limit))
        a.asked[(m.name, seconds)] = a.asked.get((m.name, seconds), 0) + 1
        r, _ = Server.rows(m, seconds, max(min(int(float(limit or 1000)), 1000), 1), None, Server.moment(start))
        if not len(r):
            return []
        d, t = cls.lot(m)[1], r[:, 0].astype(np.int64)
        utc, wall = (np.datetime_as_string(np.asarray(x, np.int64).astype("datetime64[s]")).tolist() for x in (t, ex.new_york(t) + 7 * 3600))
        return [{"symbol": name, "timeframe": frame, "time": u + ".000Z", "brokerTime": w.replace("T", " ") + ".000", "open": round(o, d), "high": round(h, d), "low": round(lo, d), "close": round(c, d), "tickVolume": max(int(v), 1), "spread": 0, "volume": 0}
                for u, w, (_, o, h, lo, c, v) in zip(utc, wall, r.tolist())]

    @classmethod
    def state(cls) -> dict:
        a = cls.account
        cls.ask(("account",))
        equity, margin = a.equity(), a.bound()
        return {"platform": "mt5", "broker": "Demo Broker Ltd", "currency": "USD", "server": "Demo-Server", "balance": round(a.cash, 2), "equity": round(equity, 2), "margin": round(margin, 2), "freeMargin": round(equity - margin, 2),
                "leverage": int(a.leverage), "marginLevel": round(equity / margin * 100, 2) if margin else 0, "type": "ACCOUNT_TRADE_MODE_DEMO", "name": "Demo", "login": 1234567, "credit": 0, "tradeAllowed": True, "investorMode": False,
                "marginMode": "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING", "accountCurrencyExchangeRate": 1}

    @classmethod
    def guards(cls, ticket) -> list:
        """what waits to close a position"""
        return [o for o in cls.account.waiting.values() if o.whole and o.bucket == ticket]

    @classmethod
    def levels(cls, ticket, d) -> dict:
        out = {}
        for o in cls.guards(ticket):
            if o.kind == "target":
                out["takeProfit"] = round(o.stop, d)
            else:
                px = o.stop if o.kind == "stop" else (o.extreme or o.market.price) + o.side * o.trail
                was = out.get("stopLoss")
                out["stopLoss"] = round(px if was is None else max(px, was) if o.side < 0 else min(px, was), d)
        return out

    @staticmethod
    def said(o) -> dict:
        """what the program said of an order"""
        return {"magic": int(o.note.get("magic") or 0), **{k: str(o.note[k]) for k in ("comment", "clientId") if o.note.get(k)}}

    @classmethod
    def open_ones(cls) -> list:
        a = cls.account
        return [p for p in a.positions.values() if p.quantity and p.bucket in a.orders and "ticket" in a.orders[p.bucket].note]

    @classmethod
    def position(cls, p) -> dict:
        a, m, o = cls.account, p.market, cls.account.orders[p.bucket]
        lot, d = cls.lot(m)
        gain, had = a.profit(p), sum(f[4] for f in a.fills if f[0].bucket == p.bucket) if o.note.get("cut") else 0.0
        return {"id": p.bucket, "type": "POSITION_TYPE_BUY" if p.quantity > 0 else "POSITION_TYPE_SELL", "symbol": o.name, **cls.times(p.since), "updateTime": cls.times(p.since)["time"], "openPrice": round(p.average, d), "currentPrice": round(m.price, d),
                "currentTickValue": lot * 10.0 ** -d * a.rate(m), "volume": round(abs(p.quantity) / lot, 2), "swap": 0, "commission": 0, "profit": round(gain, 2), "unrealizedProfit": round(gain, 2), "realizedProfit": round(had, 2), "unrealizedSwap": 0,
                "realizedSwap": 0, "reason": "POSITION_REASON_EXPERT", "accountCurrencyExchangeRate": 1, **cls.said(o), **cls.levels(p.bucket, d)}

    @classmethod
    def positions(cls) -> list:
        cls.ask(("positions",))
        return [cls.position(p) for p in cls.open_ones()]

    @classmethod
    def order(cls, o) -> dict:
        lot, d = cls.lot(o.market)
        way = "BUY" if o.side > 0 else "SELL"
        out = {"id": o.id, "type": o.note.get("type") or "ORDER_TYPE_" + way, "state": "ORDER_STATE_PLACED" if o.open else "ORDER_STATE_FILLED" if o.status == "filled" else "ORDER_STATE_EXPIRED" if o.status == "expired" else "ORDER_STATE_CANCELED",
               "symbol": o.name, **cls.times(o.created), "openPrice": round(o.stop or o.price or o.average or 0, d), "currentPrice": round(o.market.price, d), "volume": round(o.quantity / lot, 2), "currentVolume": round(o.quantity / lot, 2) if o.open else 0,
               "platform": "mt5", "reason": "ORDER_REASON_EXPERT", "fillingMode": "ORDER_FILLING_IOC", "expirationType": "ORDER_TIME_SPECIFIED" if o.expires else "ORDER_TIME_GTC", "accountCurrencyExchangeRate": 1, **cls.said(o)}
        if o.open:
            out |= cls.levels(o.id, d)
        else:
            out |= {"doneTime": cls.times(o.updated)["time"], "doneBrokerTime": cls.times(o.updated)["brokerTime"]} | ({"positionId": o.bucket} if o.status == "filled" else {})
        return out | ({"stopLimitPrice": round(o.price, d)} if o.kind == "stop_limit" else {})

    @classmethod
    def orders(cls) -> list:
        cls.ask(("orders",))
        return [cls.order(o) for o in cls.account.waiting.values() if "ticket" in o.note]

    @classmethod
    def deals(cls, since=None) -> list:
        out, rows = [], cls.account.fills
        first_one = 0 if since is None else next((i + 1 for i in range(len(rows) - 1, -1, -1) if rows[i][1] < since), 0)
        for i, (o, t, q, px, gain) in enumerate(rows[first_one:], first_one):
            lot, d = cls.lot(o.market)
            first = cls.account.orders.get(o.bucket)
            out.append({"id": str(9_000_000 + i), "type": "DEAL_TYPE_BUY" if q > 0 else "DEAL_TYPE_SELL", "entryType": "DEAL_ENTRY_IN" if o.id == o.bucket else "DEAL_ENTRY_OUT", "symbol": o.name, **cls.times(t), "orderId": o.id, "positionId": o.bucket,
                        "price": round(px, d), "volume": round(abs(q) / lot, 2), "profit": round(gain, 2), "commission": 0, "swap": 0, "platform": "mt5",
                        "reason": {"stop": "DEAL_REASON_SL", "trail": "DEAL_REASON_SL", "target": "DEAL_REASON_TP"}.get(o.kind if o.whole else "", "DEAL_REASON_EXPERT"), "accountCurrencyExchangeRate": 1, **cls.said(first or o)})
        return out

    @classmethod
    def past(cls, kind, how, *a) -> list:
        """deals or orders that are over: by ticket, by position, by time"""
        cls.ask(("past", kind))
        begin = Server.moment(a[0]) if how == "time" else None
        rows = cls.deals(begin) if kind == "deals" else [cls.order(o) for o in cls.account.orders.values() if not o.open and (begin is None or o.updated >= begin)]
        if how == "ticket":
            return [r for r in rows if a[0] in (r["id"], r.get("orderId"))]
        if how == "position":
            return [r for r in rows if r.get("positionId") == a[0]]
        end = Server.moment(a[1])
        return [r for r in rows if Server.moment(r.get("doneTime") or r["time"]) < (math.inf if end is None else end)]

    # ---- trades
    @classmethod
    def place(cls, q, kind) -> dict:
        a, m, name = cls.account, cls.market(q.get("symbol")), str(q.get("symbol"))
        way, how = 1 if kind.startswith("BUY") else -1, KIND.get(kind.partition("_")[2], "market")
        units, now, note = cls.units(m, q.get("volume")), m.price, {"ticket": True, "type": "ORDER_TYPE_" + kind, **{k: q.get(k) for k in ("magic", "comment", "clientId")}}
        more, ticket = {}, str(a.number + 1)
        if how == "market":
            if not a.trades(m):         # [SHUT]
                raise Wrong(10018)
        else:
            at = float(q.get("openPrice") or 0)
            if not at > 0 or (at - now) * way * (1 if how == "limit" else -1) >= 0:
                raise Wrong(10015)
            until = q.get("expiration") or {}
            more = {"price": at} if how == "limit" else {"stop": at} if how == "stop" else {"stop": at, "price": q.get("stopLimitPrice")}
            more["expires"], now = Server.moment(until.get("time")) if until.get("type") in ("ORDER_TIME_SPECIFIED", "ORDER_TIME_SPECIFIED_DAY") else None, at
        loss, gain, trail = cls.level(q, "stopLoss", m, way, units, now), cls.level(q, "takeProfit", m, way, units, now), cls.trail(q, m)
        o = a.order(name, way, units, how, bucket=ticket, note=note, tag=str(q.get("clientId") or ""), **more)
        if loss or gain:
            a.attach(o, loss=loss, gain=gain, whole=True)
        if trail:
            a.attach(o, trail=trail, whole=True)
        return {"orderId": o.id, **({"positionId": o.id} if how == "market" else {})}

    @classmethod
    def found(cls, ticket):
        p = next((p for p in cls.open_ones() if p.bucket == str(ticket)), None)
        if p is None:
            raise Wrong(4753)
        return p

    @classmethod
    def close(cls, p, units=None) -> dict:
        """a position [TICKETS], or a part of it, at the market"""
        a, whole = cls.account, units is None or units >= abs(p.quantity) - 1e-9
        if not a.trades(p.market):      # [SHUT]
            raise Wrong(10018)
        entry = a.orders[p.bucket]
        entry.note["cut"] = not whole or entry.note.get("cut")
        o = a.order(entry.name, -1 if p.quantity > 0 else 1, abs(p.quantity) if whole else units, reduce=True, bucket=p.bucket, group="g" + p.bucket if whole else None, note={"type": "ORDER_TYPE_" + ("SELL" if p.quantity > 0 else "BUY")})
        return {"orderId": o.id, "positionId": p.bucket}

    @classmethod
    def modify(cls, q) -> dict:
        a, p = cls.account, cls.found(q.get("positionId"))
        m, way, units = p.market, 1 if p.quantity > 0 else -1, abs(p.quantity)
        loss, gain, trail = cls.level(q, "stopLoss", m, way, units, m.price), cls.level(q, "takeProfit", m, way, units, m.price), cls.trail(q, m)
        for o in cls.guards(p.bucket):
            a.cancel(o.id)
        entry = a.orders[p.bucket]
        if loss or gain:
            a.attach(entry, loss=loss, gain=gain, whole=True)
        if trail:
            a.attach(entry, trail=trail, whole=True)
        return {"positionId": p.bucket}

    @classmethod
    def change(cls, q) -> dict:
        """a waiting order: a new price, new stops"""
        a, o = cls.account, cls.waits(q.get("orderId"))
        way, at = o.side, float(q.get("openPrice") or 0) or (o.price if o.kind == "limit" else o.stop)
        if (at - o.market.price) * way * (1 if o.kind == "limit" else -1) >= 0:
            raise Wrong(10015)
        loss, gain = (cls.level(q, k, o.market, way, o.quantity, at) for k in ("stopLoss", "takeProfit"))
        setattr(o, "price" if o.kind == "limit" else "stop", at)
        for c in cls.guards(o.id):
            a.cancel(c.id)
        if loss or gain:
            a.attach(o, loss=loss, gain=gain, whole=True)
        return {"orderId": o.id}

    @classmethod
    def waits(cls, ticket):
        o = cls.account.waiting.get(str(ticket))
        if o is None or "ticket" not in o.note:
            raise Wrong(4754)
        return o

    @classmethod
    def trade(cls, q) -> dict:
        """(what was asked) -> MetaTrader's answer, its number always with it"""
        kind, a = str(q.get("actionType") or ""), cls.account
        cls.ask(("trade", kind))
        try:
            if re.fullmatch(r"ORDER_TYPE_(?:BUY|SELL)(?:_LIMIT|_STOP|_STOP_LIMIT)?", kind):
                more = cls.place(q, kind[11:])
            elif kind == "POSITION_MODIFY":
                more = cls.modify(q)
            elif kind == "POSITION_PARTIAL":
                p = cls.found(q.get("positionId"))
                more = cls.close(p, cls.units(p.market, q.get("volume")))
            elif kind == "POSITION_CLOSE_ID":
                more = cls.close(cls.found(q.get("positionId")))
            elif kind == "POSITION_CLOSE_SYMBOL":
                m = cls.market(q.get("symbol"))
                done = [cls.close(p) for p in cls.open_ones() if p.market is m]
                if not done:
                    raise Wrong(4753)
                more = done[0]
            elif kind == "POSITION_CLOSE_BY":
                p, other = cls.found(q.get("positionId")), cls.found(q.get("closeByPositionId"))
                if p.market is not other.market or p.quantity * other.quantity >= 0:
                    raise Wrong(10013)
                units = min(abs(p.quantity), abs(other.quantity))
                more = cls.close(p, units)
                cls.close(other, units)
            elif kind == "ORDER_MODIFY":
                more = cls.change(q)
            elif kind == "ORDER_CANCEL":
                more = {"orderId": cls.waits(q.get("orderId")).id}
                a.cancel(more["orderId"])
            else:
                raise Unknown(400, "ValidationError", f"actionType {kind} is none")
            code = 10009
        except Wrong as e:
            code, more = e.args[0], {}
            a.refusals[CODES[code][0]] = a.refusals.get(CODES[code][0], 0) + 1
        except ex.Refused as e:
            code, more = WRONG.get(e.args[0], 10013), {}
        return {"numericCode": code, "stringCode": CODES[code][0], "message": CODES[code][1], **more}

    @classmethod
    def margin(cls, q) -> dict:
        m = cls.market(q.get("symbol"))
        return {"margin": round(cls.units(m, q.get("volume")) * float(q.get("openPrice") or m.price) * cls.account.rate(m) / cls.account.leverage, 2)}

    # ---- the addresses
    @staticmethod
    def about(number=ID) -> dict:
        """the account in the cloud"""
        return {"_id": number, "id": number, "name": "Demo", "type": "cloud-g2", "login": "1234567", "server": "Demo-Server", "state": "DEPLOYED", "connectionStatus": "CONNECTED", "platform": "mt5", "version": 5, "magic": 0, "region": "new-york",
                "application": "MetaApi", "reliability": "high", "quoteStreamingIntervalInSeconds": 2.5, "tags": [], "accessRights": "FULL_ACCESS", "connections": [], "primaryReplica": True, "userId": "demo", "baseCurrency": "USD"}

    @classmethod
    def answer(cls, method, path, q, body):
        """(status, answer) of an address behind /users/current/"""
        way = [unquote(p) for p in path.strip("/").split("/")]
        if way[0] != "accounts":
            return (200, []) if method == "GET" else (204, None)
        if len(way) == 1:
            return (201, {"id": ID, "state": "DEPLOYED"}) if method == "POST" else (200, [cls.about()])
        what, rest = way[2] if len(way) > 2 else "", way[3:]
        if not what:
            return (200, cls.about(way[1])) if method == "GET" else (204, None)
        if what in ("deploy", "undeploy", "redeploy", "increase-reliability", "enable-risk-management-api", "enable-metastats-api"):
            return 204, None
        if what == "trade":
            return 200, cls.trade(body or {})
        if what == "calculate-margin":
            return 200, cls.margin(body or {})
        if what == "account-information":
            return 200, cls.state()
        if what == "server-time":
            t = cls.times(cls.account.now)
            return 200, t | {"brokerTimestamp": t["brokerTime"]}
        if what == "positions":
            if not rest:
                return 200, cls.positions()
            try:
                return 200, cls.position(cls.found(rest[0]))
            except Wrong:
                raise Unknown(404, "NotFoundError", f"Position {rest[0]} not found") from None
        if what == "orders":
            if not rest:
                return 200, cls.orders()
            try:
                return 200, cls.order(cls.waits(rest[0]))
            except Wrong:
                raise Unknown(404, "NotFoundError", f"Order {rest[0]} not found") from None
        if what in ("history-deals", "history-orders") and len(rest) > 1:
            return 200, cls.past(what[8:], *rest)
        if what == "historical-market-data" and rest[-1] == "candles":
            return 200, cls.candles(rest[1], rest[3], q.get("startTime"), q.get("limit"))
        if what == "symbols":
            if not rest:
                return 200, cls.symbols()
            part = rest[1] if len(rest) > 1 else "specification"
            if part == "specification":
                return 200, cls.specification(rest[0])
            if part in ("current-price", "current-tick"):
                p = cls.price(rest[0])
                return 200, p | ({"last": p["bid"], "volume": 1, "side": "buy"} if part == "current-tick" else {})
            if part == "current-candles":
                return 200, cls.candles(rest[0], rest[2], None, 1)[-1]
            if part == "current-book":
                p = cls.price(rest[0])
                return 200, {k: p[k] for k in ("symbol", "time", "brokerTime")} | {"book": [{"type": "BOOK_TYPE_SELL", "price": p["ask"], "volume": 10}, {"type": "BOOK_TYPE_BUY", "price": p["bid"], "volume": 10}]}
        raise Unknown(404, "NotFoundError", f"{method} {path} is not supported yet")


def rest(method, url, params=None, data=None):
    """an address of MetaApi: (status, answer), or None where it is another's"""
    found = ADDRESS.match(url)
    if not found:
        return None
    q = dict(parse_qsl(found[2] or "")) | {k: v for k, v in dict(params or {}).items() if v is not None}
    if isinstance(data, (str, bytes)):
        try:
            data = json.loads(data)
        except ValueError:
            data = {}
    try:
        return Cloud.answer(method.upper(), found[1], q, data if isinstance(data, dict) else {})
    except Unknown as e:
        return e.args[0], {"id": 1, "error": e.args[1], "message": e.args[2]}


# ---- the package metaapi_cloud_sdk
class MetaApiError(Exception):
    def __init__(self, message="", status_code=None):
        super().__init__(message)
        self.message, self.status_code = message, status_code


class ApiException(MetaApiError):
    pass


class ValidationException(ApiException):
    pass


class NotFoundException(ApiException):
    pass


class TimeoutException(MetaApiError):
    pass


class TradeException(MetaApiError):
    def __init__(self, message="", numericCode=10013, stringCode="TRADE_RETCODE_INVALID"):
        super().__init__(message)
        self.numericCode, self.stringCode = numericCode, stringCode


READS = {"get_account_information": "account-information", "get_positions": "positions", "get_position": "positions/{}", "get_orders": "orders", "get_order": "orders/{}", "get_symbols": "symbols", "get_symbol_specification": "symbols/{}/specification",
         "get_symbol_price": "symbols/{}/current-price", "get_candle": "symbols/{}/current-candles/{}", "get_tick": "symbols/{}/current-tick", "get_book": "symbols/{}/current-book", "get_server_time": "server-time",
         **{f"get_{k}_by_{h}": f"history-{k.split('_')[-1]}/{p}" for k in ("history_orders", "deals") for h, p in (("ticket", "ticket/{}"), ("position", "position/{}"), ("time_range", "time/{}/{}"))}}
TRADES = {f"create_{kind}{'_' if kind else ''}{way}_order": (f"ORDER_TYPE_{way}{'_' if name else ''}{name}".upper(), "symbol volume " + more + "stopLoss takeProfit") for way in ("buy", "sell")
          for kind, name, more in (("market", "", ""), ("limit", "limit", "openPrice "), ("stop", "stop", "openPrice "), ("stop_limit", "stop_limit", "openPrice stopLimitPrice "))} | {
    "modify_position": ("POSITION_MODIFY", "positionId stopLoss takeProfit trailingStopLoss"), "close_position_partially": ("POSITION_PARTIAL", "positionId volume"), "close_position": ("POSITION_CLOSE_ID", "positionId"),
    "close_by": ("POSITION_CLOSE_BY", "positionId closeByPositionId"), "close_positions_by_symbol": ("POSITION_CLOSE_SYMBOL", "symbol"), "modify_order": ("ORDER_MODIFY", "orderId openPrice stopLoss takeProfit"), "cancel_order": ("ORDER_CANCEL", "orderId")}
MOMENTS = ("time", "updateTime", "doneTime", "expirationTime")


def dated(x):
    """an answer with its moments as datetime"""
    if isinstance(x, list):
        return [dated(v) for v in x]
    if isinstance(x, dict):
        return {k: dt.datetime.fromisoformat(v) if k in MOMENTS and isinstance(v, str) else dated(v) if isinstance(v, (list, dict)) else v for k, v in x.items()}
    return x


def go(method, path, body=None, **q):
    status, x = rest(method, "https://mt-client-api-v1.new-york.agiliumtrade.ai/users/current/accounts/" + path, q, body)
    if status >= 400:
        raise {404: NotFoundException, 400: ValidationException}.get(status, ApiException)(x["message"], status)
    if method == "POST" and path.endswith("/trade") and x["numericCode"] != 10009:
        raise TradeException(x["message"], x["numericCode"], x["stringCode"])
    return dated(x)


def told(v) -> str:
    return v.isoformat() if isinstance(v, (dt.datetime, dt.date)) else str(v)


class History:
    def __init__(self, number):
        self.number = number

    deals = property(lambda self: go("GET", self.number + "/history-deals/time/1970-01-02T00:00:00Z/2100-01-01T00:00:00Z"))
    history_orders = property(lambda self: go("GET", self.number + "/history-orders/time/1970-01-02T00:00:00Z/2100-01-01T00:00:00Z"))

    def __getattr__(self, name):
        if name not in READS or name.startswith("get_p"):
            raise AttributeError(name)
        return lambda *a: go("GET", self.number + "/" + READS[name].format(*map(told, a)))


class State:
    """what a connection that streams knows of the terminal"""
    connected = connected_to_broker = True

    def __init__(self, number):
        self.number = number

    account_information = property(lambda self: go("GET", self.number + "/account-information"))
    positions = property(lambda self: go("GET", self.number + "/positions"))
    orders = property(lambda self: go("GET", self.number + "/orders"))
    specifications = property(lambda self: [self.specification(n) for n in Cloud.symbols()])

    def specification(self, symbol):
        return go("GET", f"{self.number}/symbols/{symbol}/specification")

    def price(self, symbol):
        return go("GET", f"{self.number}/symbols/{symbol}/current-price")

    async def wait_for_price(self, symbol, timeout_in_seconds=30):
        return self.price(symbol)


class SynchronizationListener:
    """what a program overrides; the rest of its names hear nothing"""

    def __getattr__(self, name):
        if not name.startswith("on_"):
            raise AttributeError(name)

        async def nothing(*a, **k):
            return None
        return nothing


class Connection:
    """to the terminal, streaming or not: the same calls"""

    def __init__(self, account):
        self.account, self.number, self.listeners, self.topics, self.task, self.seen = account, account.id, [], {}, None, None
        self.terminal_state, self.history_storage, self.health_monitor = State(account.id), History(account.id), types.SimpleNamespace(health_status={"connected": True, "synchronized": True}, uptime={"1h": 100})
        self.synchronized = self.connected = True

    def __getattr__(self, name):
        if name in READS:
            async def read(*a, **k):
                a = [*a, *k.values()]
                x = go("GET", self.number + "/" + READS[name].format(*map(told, a[:READS[name].count("{}")])))
                return {name.split("_")[1] if "deals" in name else "historyOrders": x, "synchronizing": False} if "history-" in READS[name] else x
            return read
        if name in TRADES:
            kind, words = TRADES[name]

            async def trade(*a, **k):
                q, a, names = {"actionType": kind}, list(a), words.split()
                more = a.pop() if a and isinstance(a[-1], dict) and not {"value", "distance", "threshold"} & set(a[-1]) else k.pop("options", None)
                q |= dict(zip(names, a)) | {re.sub("_(.)", lambda m: m[1].upper(), n): v for n, v in k.items()} | dict(more or {})
                return go("POST", self.number + "/trade", q)
            return trade
        raise AttributeError(name)

    async def calculate_margin(self, order):
        return go("POST", self.number + "/calculate-margin", dict(order))

    async def connect(self, *a, **k):
        self.on()

    async def wait_synchronized(self, *a, **k):
        self.on()

    async def close(self, *a, **k):
        if self.task:
            self.task.cancel()
            self.task = None

    async def subscribe_to_market_data(self, symbol, subscriptions=None, *a, **k):
        self.topics[symbol] = [t.get("timeframe", "1m") for t in subscriptions or () if t.get("type") == "candles"]
        self.on()

    async def unsubscribe_from_market_data(self, symbol, *a, **k):
        self.topics.pop(symbol, None)

    def add_synchronization_listener(self, listener):
        self.listeners.append(listener)
        self.on()

    def remove_synchronization_listener(self, listener):
        self.listeners = [x for x in self.listeners if x is not listener]

    def on(self):
        if self.listeners and self.task is None:
            self.task = asyncio.ensure_future(self.beat())

    async def tell(self, name, *a):
        for x in list(self.listeners):
            f = getattr(x, name, None)
            if f is not None:
                await f("vint-hill:0:ps-mpa-0", *a)

    async def beat(self):
        """once a minute: the prices of what was subscribed, and what changed in the account"""
        await self.tell("on_connected", 1)
        while True:
            now, s = Cloud.account.now, self.terminal_state
            info, open_ones = s.account_information, {p["id"]: p for p in s.positions}
            if self.seen is not None:
                for p in open_ones.values():
                    if p["id"] not in self.seen[0]:
                        await self.tell("on_position_updated", p)
                for i in self.seen[0]:
                    if i not in open_ones:
                        await self.tell("on_position_removed", i)
                for d in dated(Cloud.deals()[self.seen[1]:] if len(Cloud.account.fills) > self.seen[1] else []):
                    await self.tell("on_deal_added", d)
            self.seen = set(open_ones), len(Cloud.account.fills)
            await self.tell("on_account_information_updated", info)
            for symbol, frames in list(self.topics.items()):
                price = s.price(symbol)
                await self.tell("on_symbol_price_updated", price)
                await self.tell("on_symbol_prices_updated", [price], info["equity"], info["margin"], info["freeMargin"], info["marginLevel"], 1)
                for f in frames:
                    await self.tell("on_candles_updated", dated(Cloud.candles(symbol, f, None, 2)), info["equity"], info["margin"], info["freeMargin"], info["marginLevel"], 1)
            now = Cloud.account.now
            await asyncio.sleep(MINUTE - now % MINUTE)


class Terminal:
    """one MetaTrader account of the service"""

    def __init__(self, number=ID):
        self.id = str(number or ID)
        about = Cloud.about(self.id)
        for k, v in about.items():
            setattr(self, re.sub("([A-Z])", lambda m: "_" + m[1].lower(), k), v)
        self.connection_status = "CONNECTED"

    def get_streaming_connection(self, *a, **k):
        return Connection(self)

    get_rpc_connection = get_streaming_connection

    async def connect(self, *a, **k):
        return Connection(self)

    async def get_historical_candles(self, symbol, timeframe, start_time=None, limit=None):
        return go("GET", f"{self.id}/historical-market-data/symbols/{symbol}/timeframes/{timeframe}/candles", startTime=None if start_time is None else told(start_time), limit=limit)

    def __getattr__(self, name):
        if not re.match("deploy|undeploy|redeploy|reload|remove|update|wait_|increase_reliability|enable_", name):
            raise AttributeError(name)

        async def done(*a, **k):
            return None
        return done


class Accounts:
    async def get_account(self, account_id=None, *a, **k):
        return Terminal(account_id)

    async def get_accounts(self, *a, **k):
        return [Terminal()]

    get_accounts_with_infinite_scroll_pagination = get_accounts

    async def get_accounts_with_classic_pagination(self, *a, **k):
        return {"count": 1, "items": [Terminal()]}

    async def create_account(self, account=None, *a, **k):
        return Terminal()

    async def get_account_by_token(self):
        return Terminal()


class Profiles:
    async def get_provisioning_profiles(self, *a, **k):
        return []


class MetaApi:
    def __init__(self, token=None, opts=None, *a, **k):
        self.metatrader_account_api, self.provisioning_profile_api = Accounts(), Profiles()

    def close(self):
        pass

    @staticmethod
    def format_error(err):
        return f"{type(err).__name__}: {err}"

    @staticmethod
    def enable_logging():
        pass

    enable_log4js_logging = enable_logging


def modules(account: ex.Account, ask) -> dict:
    Cloud.account, Cloud.ask = account, staticmethod(ask)
    out, errors = {}, {c.__name__: c for c in (ApiException, ValidationException, NotFoundException, TimeoutException, TradeException)}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
    module("metaapi_cloud_sdk", MetaApi=MetaApi, SynchronizationListener=SynchronizationListener, MetatraderAccount=Terminal, **errors)
    module("metaapi_cloud_sdk.metaapi", metaapi=None)
    module("metaapi_cloud_sdk.metaapi.models", **{"date": lambda x: dt.datetime.fromisoformat(x) if isinstance(x, str) else dt.datetime.fromtimestamp(x, dt.timezone.utc), "format_error": MetaApi.format_error})
    module("metaapi_cloud_sdk.clients")
    module("metaapi_cloud_sdk.clients.timeout_exception", TimeoutException=TimeoutException)
    module("metaapi_cloud_sdk.clients.error_handler", **errors)
    module("metaapi_cloud_sdk.clients.metaapi")
    module("metaapi_cloud_sdk.clients.metaapi.trade_exception", TradeException=TradeException)
    module("metaapi_cloud_sdk.clients.metaapi.synchronization_listener", SynchronizationListener=SynchronizationListener)
    return out
