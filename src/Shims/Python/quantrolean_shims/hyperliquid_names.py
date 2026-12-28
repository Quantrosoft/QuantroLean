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
"""hyperliquid_names.py: the package hyperliquid (Info, Exchange) on the account of exchange.py, the addresses /info and /exchange asked with requests, and
the exchange's socket; eth_account's keys, which open nothing.

[ONE-ACCOUNT] Every address and every sub-account is the same margin account in USDC. A coin of a builder's own market (xyz:NVDA) is its plain name.
[UNIVERSE] The coins listed are those with minutes here and those the program names itself: one that walks through all of them meets no stand-ins.
[TIF] Ioc fills at the price of the moment where its limit allows it and is refused otherwise, Alo is refused where it would fill at once."""
from __future__ import annotations

import collections
import json
import math
import re
import threading
import time
import types
import typing

import numpy as np

from . import binance_names, exchange as ex

FRAMES = binance_names.FRAMES
MAIN, TEST = "https://api.hyperliquid.xyz", "https://api.hyperliquid-testnet.xyz"
ME = "0x" + "1234567890" * 4
SIZES = {"BTC": 5, "ETH": 4, "SOL": 2, "XRP": 0, "DOGE": 0, "AVAX": 2, "BCH": 3, "LTC": 2, "LINK": 1, "ADA": 0, "DOT": 1, "BNB": 3}
LISTED = set("BTC ETH SOL XRP DOGE AVAX BCH LTC LINK ADA DOT BNB HYPE ARB OP SUI APT MATIC POL ATOM kPEPE kBONK kSHIB kFLOKI WIF TIA INJ NEAR FARTCOIN PAXG TRUMP ENA ONDO SEI TON TRX UNI AAVE CRV LDO MKR RUNE FTM JUP PENDLE WLD"
             " FIL ETC XLM HBAR ALGO GALA SAND APE BLUR GMX DYDX SNX COMP STX IMX PYTH JTO ORDI TAO RENDER FET ZRO EIGEN PURR XMR ZEC PUMP VIRTUAL S BERA IP KAITO MOODENG POPCAT PNUT GOAT AIXBT SPX XPL ASTER".split())
WRONG = {"balance": "Insufficient margin to place order.", "quantity": "Order has zero size.", "price": "Order has invalid price.", "reduce": "Reduce only order would increase position.", "symbol": "Unknown asset.",
         "trigger": "Invalid TP/SL price."}


def show(x) -> str:
    """a number as the exchange writes it: 104235.5"""
    return np.format_float_positional(float(x), precision=8, unique=False, fractional=False, trim="0") if x else "0.0"


class Mids(dict):
    """the prices of all coins; one that is asked for by its name counts as looked at"""

    def __init__(self, core, coins):
        super().__init__((c, show(core.m(c).price)) for c in coins)
        self.core = core

    def __missing__(self, coin):
        if str(coin).split(":")[-1] not in LISTED:
            raise KeyError(coin)
        self[coin] = show(self.core.m(coin).price)
        return self[coin]

    def __getitem__(self, coin):
        v = super().__getitem__(coin)
        self.core.count(self.core.m(coin), 60)
        return v

    def get(self, coin, default=None):
        try:
            return self[coin]
        except KeyError:
            return default

    def __contains__(self, coin):
        return super().__contains__(coin) or str(coin).split(":")[-1] in LISTED


class Hyper:
    """Hyperliquid's side of the wire"""
    account: ex.Account = None
    ask = staticmethod(lambda question=None: None)
    text = ""

    @classmethod
    def m(cls, coin) -> ex.Market:
        name = str(coin).split(":")[-1].split("/")[0]
        return cls.account.market(name[1:] if re.match(r"k[A-Z]", name) else name)

    @classmethod
    def count(cls, m, seconds) -> None:
        cls.account.asked[(m.name, seconds)] = cls.account.asked.get((m.name, seconds), 0) + 1

    @classmethod
    def ms(cls) -> int:
        return int(cls.account.now * 1000)

    @classmethod
    def coins(cls) -> list:
        """[UNIVERSE]"""
        have = [c for c in SIZES if c + "USD" in cls.account.available]
        named = [c for c in dict.fromkeys(re.findall(r"""["'](\w{1,10})["']""", cls.text)) if c in LISTED and c not in have]
        return have + named + [c for c in cls.account.names if c in LISTED and c not in have and c not in named]

    @classmethod
    def index(cls, coin) -> int:
        coins = cls.coins()
        return coins.index(coin) if coin in coins else len(coins)

    # ---- what /info answers
    @classmethod
    def meta(cls, *a, **k) -> dict:
        return {"universe": [{"name": c, "szDecimals": SIZES.get(c, 1), "maxLeverage": {"BTC": 40, "ETH": 25}.get(c, 20), "marginTableId": 50} for c in cls.coins()], "marginTables": [], "collateralToken": 0}

    @classmethod
    def context(cls, coin) -> dict:
        m = cls.m(coin)
        p, a = m.price, int(np.searchsorted(m.t, math.ceil(cls.account.now - 86400)))
        volume = float((m.v[a:max(m.i, a)] * m.c[a:max(m.i, a)]).sum())
        return {"funding": "0.0000125", "openInterest": "10000.0", "prevDayPx": show(m.o[min(a, max(m.i, 0))]), "dayNtlVlm": show(volume), "premium": "0.0", "oraclePx": show(p), "markPx": show(p), "midPx": show(p),
                "impactPxs": [show(p - m.tick / 2), show(p + m.tick / 2)], "dayBaseVlm": show(volume / p)}

    @classmethod
    def spot(cls, *a, **k) -> dict:
        coins = cls.coins()
        return {"tokens": [{"name": n, "szDecimals": SIZES.get(n, 2), "weiDecimals": 8, "index": i, "tokenId": f"0x{i:032x}", "isCanonical": True} for i, n in enumerate(["USDC"] + coins)],
                "universe": [{"name": f"{n}/USDC", "tokens": [i + 1, 0], "index": i, "isCanonical": True} for i, n in enumerate(coins)]}

    @classmethod
    def candles(cls, coin, interval, start=None, end=None) -> list:
        if interval not in FRAMES:
            raise ServerError(422, "Failed to deserialize the JSON body into the target type")
        m, seconds = cls.m(coin), FRAMES[interval]
        cls.count(m, seconds)
        cls.ask(("candles", coin, interval, str(start)))
        rows = m.candles(seconds, None, float(start) / 1000 if start else None, float(end) / 1000 if end else None)[-5000:]
        return [cls.candle(coin, interval, r, seconds) for r in rows.tolist()]

    @staticmethod
    def candle(coin, interval, row, seconds) -> dict:
        t, o, h, lo, c, v = row
        return {"t": int(t * 1000), "T": int((t + seconds) * 1000) - 1, "s": coin, "i": interval, "o": show(o), "c": show(c), "h": show(h), "l": show(lo), "v": show(v), "n": int(v)}

    @classmethod
    def book(cls, coin, **k) -> dict:
        m = cls.m(coin)
        cls.count(m, 60)
        cls.ask(("book", coin))
        p, tick, q = m.price, m.tick, 1000.0 / m.price
        return {"coin": coin, "time": cls.ms(), "levels": [[{"px": show(p + way * tick * (i + 0.5)), "sz": show(q * (i + 1)), "n": 3} for i in range(20)] for way in (-1, 1)]}

    @classmethod
    def mids(cls, *a, **k) -> Mids:
        cls.ask("mids")
        return Mids(cls, cls.coins())

    @classmethod
    def state(cls, *a, **k) -> dict:
        cls.ask("state")
        a_, rows, notional = cls.account, [], 0.0
        for p in a_.positions.values():
            if p.quantity:
                px = p.market.price
                value = abs(p.quantity) * px
                notional += value
                rows.append({"type": "oneWay", "position": {"coin": p.name, "szi": show(p.quantity) if p.quantity > 0 else "-" + show(-p.quantity), "leverage": {"type": "cross", "value": int(a_.leverage)}, "entryPx": show(p.average),
                                                            "positionValue": show(value), "unrealizedPnl": f"{a_.profit(p):.6f}", "returnOnEquity": f"{a_.profit(p) / max(value / a_.leverage, 1e-9):.8f}", "liquidationPx": None,
                                                            "marginUsed": show(value / a_.leverage), "maxLeverage": 40, "cumFunding": {"allTime": "0.0", "sinceOpen": "0.0", "sinceChange": "0.0"}}})
        value = f"{a_.equity():.6f}"
        sums = {"accountValue": value, "totalNtlPos": show(notional), "totalRawUsd": value, "totalMarginUsed": show(a_.bound())}
        return {"marginSummary": sums, "crossMarginSummary": dict(sums), "crossMaintenanceMarginUsed": show(a_.bound() / 2), "withdrawable": f"{max(a_.free(), 0.0):.6f}", "assetPositions": rows, "time": cls.ms()}

    @classmethod
    def spot_state(cls, *a, **k) -> dict:
        cls.ask("spot state")
        return {"balances": [{"coin": "USDC", "token": 0, "hold": "0.0", "total": f"{cls.account.equity():.6f}", "entryNtl": "0.0"}]}

    @classmethod
    def shown(cls, o, front=False) -> dict:
        px = o.price or o.stop or o.average
        d = {"coin": o.name, "side": "B" if o.side > 0 else "A", "limitPx": show(px), "sz": "0.0" if o.status == "filled" else show(o.quantity), "oid": int(o.id), "timestamp": int(o.created * 1000), "origSz": show(o.quantity), "cloid": o.note.get("cloid"),
             "reduceOnly": bool(o.reduce)}
        if front:
            word = {"stop": "Stop Market", "stop_limit": "Stop Limit", "target": "Take Profit Market", "target_limit": "Take Profit Limit", "limit": "Limit"}.get(o.kind, "Market")
            d |= {"isTrigger": o.stop is not None, "triggerPx": show(o.stop or 0), "isPositionTpsl": bool(o.whole), "orderType": word, "tif": None if o.stop else "Gtc", "children": [],
                  "triggerCondition": f"Price {'above' if (o.side > 0) == (o.kind.startswith('stop')) else 'below'} {show(o.stop)}" if o.stop else "N/A"}
        return d

    @classmethod
    def waiting(cls, front=False) -> list:
        cls.ask("orders")
        return [cls.shown(o, front) for o in cls.account.waiting.values() if o.status == "new"]

    @classmethod
    def fill(cls, row) -> dict:
        o, t, q, px, gain = row
        before = row[0].note.get("before", 0.0)
        word = ("Open Long" if q > 0 else "Open Short") if before * q >= 0 else ("Close Short" if q > 0 else "Close Long") if abs(q) <= abs(before) * (1 + 1e-9) else ("Short > Long" if q > 0 else "Long > Short")
        return {"coin": o.name, "px": show(px), "sz": show(abs(q)), "side": "B" if q > 0 else "A", "time": int(t * 1000), "startPosition": show(before) if before >= 0 else "-" + show(-before), "dir": word, "closedPnl": f"{gain:.6f}",
                "hash": "0x" + "0" * 64, "oid": int(o.id), "crossed": o.kind != "limit", "fee": "0.0", "feeToken": "USDC", "tid": int(o.id), "cloid": o.note.get("cloid")}

    @classmethod
    def fills(cls, start=None, end=None) -> list:
        cls.ask("fills")
        return [f for f in map(cls.fill, cls.account.fills[:-2001:-1]) if (start is None or f["time"] >= start) and (end is None or f["time"] <= end)]

    @classmethod
    def find(cls, oid):
        key = oid.to_raw() if isinstance(oid, Cloid) else str(oid)
        mine = [cls.account.orders[key]] if key in cls.account.orders else [o for o in cls.account.orders.values() if o.note.get("cloid") == key]
        return next((o for o in mine if o.open), mine[-1] if mine else None)

    @classmethod
    def order_status(cls, oid) -> dict:
        cls.ask(("order", str(oid)))
        o = cls.find(oid)
        if o is None:
            return {"status": "unknownOid"}
        return {"status": "order", "order": {"order": cls.shown(o, True), "status": {"new": "open", "held": "open"}.get(o.status, o.status), "statusTimestamp": int(o.updated * 1000)}}

    @classmethod
    def funding(cls, coin="BTC", start=0, end=None) -> list:
        last = int(min(end or cls.ms(), cls.ms())) // 3600000 * 3600000
        n = min(max((last - int(start)) // 3600000 + 1, 0), 500)
        return [{"coin": coin, "fundingRate": "0.0000125", "premium": "0.0", "time": last - 3600000 * (n - 1 - i)} for i in range(n)]

    # ---- what /exchange answers
    @classmethod
    def place(cls, q, grouping="na", parent=None, sibling=None) -> tuple:
        """one order request: (what the exchange says, the order)"""
        a, coin, way, kind = cls.account, q.get("coin"), 1 if q.get("is_buy") else -1, q.get("order_type") or {"limit": {"tif": "Gtc"}}
        try:
            size, price = float(q.get("sz") or 0), float(q.get("limit_px") or 0)
            m = cls.m(coin)
            cloid = q.get("cloid")
            more = {"reduce": bool(q.get("reduce_only")), "note": {"cloid": cloid.to_raw() if isinstance(cloid, Cloid) else cloid}}
            now = m.price
            if "trigger" in kind:
                t = kind["trigger"]
                loss, market = str(t.get("tpsl", "sl")).lower() == "sl", t.get("isMarket", True)
                how = ("stop" if loss else "target") + ("" if market else "_limit")
                if grouping == "positionTpsl":
                    more |= {"whole": True, "reduce": True, "group": "position " + m.name}
                if parent is not None:
                    more |= {"group": "g" + parent.id, "reduce": True}
                    if parent.status != "filled":
                        more |= {"parent": parent.id, "held": True}
                o = a.order(coin, way, size, how, stop=float(t["triggerPx"]), price=None if market else price, **more)
                return ({"resting": {"oid": int(o.id)}} if parent is None else "waitingForTrigger" if parent.status == "filled" else "waitingForFill"), o
            tif = str((kind.get("limit") or {}).get("tif", "Gtc")).lower()
            crosses = price >= now if way > 0 else price <= now
            if tif in ("ioc", "frontendmarket"):
                if not crosses:
                    return {"error": f"Order could not immediately match against any resting orders. asset={cls.index(coin)}"}, None
                o = a.order(coin, way, size, "market", **more)
            elif tif == "alo" and crosses:
                return {"error": f"Post only order would have immediately matched, bbo was {show(now - m.tick / 2)}@{show(now + m.tick / 2)}. asset={cls.index(coin)}"}, None
            else:
                o = a.order(coin, way, size, "limit", price=price, **more)
        except ex.Refused as e:
            return {"error": f"{WRONG.get(e.args[0], str(e.args[-1]))} asset={cls.index(coin)}"}, None
        if o.status == "filled":
            return {"filled": {"totalSz": show(o.filled), "avgPx": show(o.average), "oid": int(o.id)} | ({"cloid": o.note["cloid"]} if o.note["cloid"] else {})}, o
        return {"resting": {"oid": int(o.id)} | ({"cloid": o.note["cloid"]} if o.note["cloid"] else {})}, o

    @staticmethod
    def said(kind, statuses) -> dict:
        return {"status": "ok", "response": {"type": kind, "data": {"statuses": statuses}}}

    FINE = {"status": "ok", "response": {"type": "default"}}

    @classmethod
    def orders(cls, requests, grouping="na") -> dict:
        out, parent = [], None
        for i, q in enumerate(requests):
            said, o = cls.place(q, grouping, parent if grouping == "normalTpsl" and i else None)
            out.append(said)
            if not i:
                parent = o
            if grouping == "normalTpsl" and parent is None:
                break
        return cls.said("order", out)

    @classmethod
    def cancel(cls, oids) -> dict:
        out = []
        for oid in oids:
            o = cls.find(oid)
            if o is None or not o.open:
                out.append({"error": "Order was never placed, already canceled, or filled."})
            else:
                cls.account.cancel(o.id)
                out.append("success")
        return cls.said("cancel", out)

    @classmethod
    def change(cls, oid, q) -> dict:
        o = cls.find(oid)
        if o is None or not o.open:
            return {"error": "Cannot modify canceled or filled order"}
        cls.account.cancel(o.id)
        return cls.place(q)[0]

    @classmethod
    def lever(cls, x) -> dict:
        cls.account.leverage = float(x)
        return dict(cls.FINE)

    @classmethod
    def info(cls, q):
        """POST /info"""
        kind, r = q.get("type"), q.get("req") or {}
        coin = q.get("coin") or r.get("coin")
        if kind == "candleSnapshot":
            return cls.candles(coin, r.get("interval"), r.get("startTime"), r.get("endTime"))
        answers = {"allMids": cls.mids, "meta": cls.meta, "spotMeta": cls.spot, "clearinghouseState": cls.state, "spotClearinghouseState": cls.spot_state, "openOrders": cls.waiting, "frontendOpenOrders": lambda: cls.waiting(True), "userFills": cls.fills,
                   "metaAndAssetCtxs": lambda: [cls.meta(), [cls.context(c) for c in cls.coins()]], "spotMetaAndAssetCtxs": lambda: [cls.spot(), [cls.context(c) for c in cls.coins()]], "l2Book": lambda: cls.book(coin),
                   "userFillsByTime": lambda: cls.fills(q.get("startTime"), q.get("endTime"))[::-1], "orderStatus": lambda: cls.order_status(q.get("oid")), "fundingHistory": lambda: cls.funding(coin, q.get("startTime") or 0, q.get("endTime")),
                   "historicalOrders": lambda: [{"order": cls.shown(o, True), "status": o.status, "statusTimestamp": int(o.updated * 1000)} for o in list(cls.account.orders.values())[::-1] if not o.open],
                   "userFees": lambda: {"userCrossRate": "0.00045", "userAddRate": "0.00015", "activeReferralDiscount": "0.0", "dailyUserVlm": []}, "userRateLimit": lambda: {"cumVlm": "0.0", "nRequestsUsed": 0, "nRequestsCap": 10000}, "userRole": lambda: {"role": "user"}}
        got = answers[kind]() if kind in answers else []
        return dict(got) if isinstance(got, Mids) else got

    @classmethod
    def act(cls, action) -> dict:
        """POST /exchange"""
        coins = cls.coins()

        def request(w):
            t = w.get("t") or {}
            return {"coin": coins[int(w["a"])] if int(w["a"]) < len(coins) else "HYPE", "is_buy": w["b"], "limit_px": w["p"], "sz": w["s"], "reduce_only": w.get("r"), "order_type": t, "cloid": w.get("c")}
        kind = action.get("type")
        if kind == "order":
            return cls.orders([request(w) for w in action.get("orders") or ()], action.get("grouping", "na"))
        if kind in ("cancel", "cancelByCloid"):
            return cls.cancel([w.get("o", w.get("oid", w.get("cloid"))) for w in action.get("cancels") or ()])
        if kind in ("modify", "batchModify"):
            return cls.said("order", [cls.change(w["oid"], request(w["order"])) for w in action.get("modifies") or (action,)])
        if kind == "updateLeverage":
            return cls.lever(action.get("leverage") or 20)
        return dict(cls.FINE)


class Feed:
    """[STREAMS] the exchange's socket: what the subscriptions say, minute after minute"""

    def __init__(self, url="", core=Hyper):
        self.core, self.subs, self.ready, self.last, self.seen = core, [], collections.deque(), {}, len(core.account.fills)
        self.told = 0
        self.orders: list = []
        core.account.listeners.append(self._heard)

    def _heard(self, o, fill):
        self.orders.append((o, {"new": "open", "held": "open"}.get(o.status, o.status), self.core.ms()))

    def wait(self) -> float:
        return max(60.0 - self.core.account.now % 60.0, 0.01)

    def hear(self, message) -> dict | None:
        """a program's own request on the socket"""
        try:
            q = json.loads(message) if isinstance(message, (str, bytes)) else message
        except ValueError:
            return None
        if q.get("method") == "ping":
            return {"channel": "pong"}
        if q.get("method") == "subscribe":
            self.add(q.get("subscription") or {})
            return {"channel": "subscriptionResponse", "data": q}
        return None

    def add(self, sub) -> None:
        self.subs.append(sub)
        self.last[len(self.subs) - 1] = self.core.account.now

    def step(self) -> None:
        core, a = self.core, self.core.account
        fills, self.seen = [core.fill(r) for r in a.fills[self.seen:]], len(a.fills)
        orders, self.orders = self.orders, []
        for i, sub in enumerate(list(self.subs)):
            kind, coin, first = sub.get("type"), sub.get("coin"), i >= self.told
            if kind == "allMids":
                self.put("allMids", {"mids": dict(core.mids())})
            elif kind == "candle":
                interval = sub.get("interval", "1m")
                seconds, m, before = FRAMES.get(interval, 60), core.m(coin), self.last[i]
                core.count(m, seconds)
                rows = m.candles(seconds, max(int((a.now - before) // seconds) + 2, 2))
                for r in rows[:-1].tolist():
                    if r[0] + seconds > before:
                        self.put("candle", core.candle(coin, interval, r, seconds))
                if len(rows) and m.t[m.i] >= rows[-1, 0]:
                    self.put("candle", core.candle(coin, interval, rows[-1].tolist(), seconds))
                self.last[i] = a.now
            elif kind == "l2Book":
                self.put("l2Book", core.book(coin))
            elif kind == "bbo":
                b = core.book(coin)
                self.put("bbo", {"coin": coin, "time": b["time"], "bbo": [b["levels"][0][0], b["levels"][1][0]]})
            elif kind == "trades":
                m = core.m(coin)
                core.count(m, 60)
                self.put("trades", [{"coin": coin, "side": "B" if m.price >= m.o[max(m.i - 1, 0)] else "A", "px": show(m.price), "sz": "0.01", "hash": "0x0", "time": core.ms(), "tid": core.ms(), "users": [ME, ME]}])
            elif kind == "activeAssetCtx":
                core.count(core.m(coin), 60)
                self.put("activeAssetCtx", {"coin": coin, "ctx": core.context(coin)})
            elif kind == "userFills" and (first or fills):
                self.put("userFills", {"isSnapshot": True, "user": ME, "fills": []} if first and not fills else {"user": ME, "fills": fills})
            elif kind in ("userEvents", "user") and fills:
                self.put("user", {"fills": fills})
            elif kind == "orderUpdates" and orders:
                self.put("orderUpdates", [{"order": core.shown(o), "status": word, "statusTimestamp": t} for o, word, t in orders])
            elif kind in ("webData2", "webData3"):
                self.put(kind, {"clearinghouseState": core.state(), "openOrders": core.waiting(True), "user": ME})
        self.told = len(self.subs)

    def put(self, channel, data) -> None:
        self.ready.append({"channel": channel, "data": data})


# ---- the package
class ClientError(Exception):
    def __init__(self, status_code=400, error_code=None, error_message="", header=None, error_data=None):
        self.status_code, self.error_code, self.error_message, self.header, self.error_data = status_code, error_code, error_message, header, error_data
        super().__init__(status_code, error_code, error_message)


class ServerError(Exception):
    def __init__(self, status_code=500, message=""):
        self.status_code, self.message = status_code, message
        super().__init__(status_code, message)


class Cloid:
    def __init__(self, raw_cloid):
        self._raw_cloid = str(raw_cloid)

    @staticmethod
    def from_int(cloid):
        return Cloid(f"{cloid:#034x}")

    @staticmethod
    def from_str(cloid):
        return Cloid(cloid)

    def to_raw(self):
        return self._raw_cloid

    __str__ = __repr__ = to_raw

    def __eq__(self, other):
        return str(self) == str(other)

    def __hash__(self):
        return hash(self._raw_cloid)


class API:
    def __init__(self, base_url=None, timeout=None, *a, **k):
        self.base_url, self.timeout, self.session = base_url or MAIN, timeout, types.SimpleNamespace(headers={}, close=lambda: None)

    def post(self, url_path, payload=None):
        return Hyper.info(payload or {}) if "info" in url_path else Hyper.act((payload or {}).get("action") or {})


class Info(API):
    def __init__(self, base_url=None, skip_ws=False, meta=None, spot_meta=None, perp_dexs=None, timeout=None, *a, **k):
        super().__init__(base_url, timeout)
        self.feed, self.calls, self.ws_manager = None, {}, None if skip_ws else types.SimpleNamespace(stop=self.disconnect_websocket, ws=types.SimpleNamespace(close=self.disconnect_websocket), is_alive=lambda: True, ws_ready=True, start=lambda: None,
                                                                                                         subscribe=self.subscribe)
        self.asset_to_sz_decimals = {i: SIZES.get(c, 1) for i, c in enumerate(Hyper.coins())}

    @property
    def coin_to_asset(self):
        return {c: i for i, c in enumerate(Hyper.coins())}

    @property
    def name_to_coin(self):
        return {c: c for c in Hyper.coins()}

    def name_to_asset(self, name):
        i = Hyper.index(name)
        self.asset_to_sz_decimals.setdefault(i, SIZES.get(name, 1))
        return i

    def user_state(self, address=None, dex="", **k):
        return Hyper.state()

    def spot_user_state(self, address=None, **k):
        return Hyper.spot_state()

    def open_orders(self, address=None, dex="", **k):
        return Hyper.waiting()

    def frontend_open_orders(self, address=None, dex="", **k):
        return Hyper.waiting(True)

    def all_mids(self, dex="", **k):
        return Hyper.mids()

    def user_fills(self, address=None, **k):
        return Hyper.fills()

    def user_fills_by_time(self, address=None, start_time=None, end_time=None, *a, **k):
        return Hyper.fills(k.get("startTime", start_time), k.get("endTime", end_time))[::-1]

    def meta(self, dex="", **k):
        return Hyper.meta()

    def meta_and_asset_ctxs(self, *a, **k):
        return Hyper.info({"type": "metaAndAssetCtxs"})

    def spot_meta(self):
        return Hyper.spot()

    def spot_meta_and_asset_ctxs(self):
        return Hyper.info({"type": "spotMetaAndAssetCtxs"})

    def perp_dexs(self):
        return [None]

    def funding_history(self, name="BTC", startTime=0, endTime=None, **k):
        return Hyper.funding(name, startTime, endTime)

    def user_funding_history(self, *a, **k):
        return []

    user_non_funding_ledger_updates = query_sub_accounts = query_spot_deploy_auction_status = user_twap_slice_fills = user_vault_equities = delegator_history = user_funding_history

    def l2_snapshot(self, name="BTC", **k):
        return Hyper.book(name)

    def candles_snapshot(self, name="BTC", interval="1h", startTime=None, endTime=None, **k):
        return Hyper.candles(k.get("coin", name), interval, startTime, endTime)

    def user_fees(self, address=None):
        return Hyper.info({"type": "userFees"})

    def user_role(self, address=None):
        return {"role": "user"}

    def historical_orders(self, address=None):
        return Hyper.info({"type": "historicalOrders"})

    def query_order_by_oid(self, user=None, oid=None):
        return Hyper.order_status(oid)

    def query_order_by_cloid(self, user=None, cloid=None):
        return Hyper.order_status(cloid)

    def subscribe(self, subscription, callback):
        if self.feed is None:
            self.feed = Feed()
            threading.Thread(target=self._loop, name="websocket", daemon=True).start()
        self.feed.add(dict(subscription))
        self.calls[len(self.feed.subs)] = (dict(subscription), callback)
        return len(self.feed.subs)

    def unsubscribe(self, subscription, subscription_id):
        return self.calls.pop(subscription_id, None) is not None

    def disconnect_websocket(self):
        self.calls.clear()

    def _loop(self):
        time.sleep(0.01)
        while self.calls:
            self.feed.step()
            while self.feed.ready:
                message = self.feed.ready.popleft()
                data = message["data"]
                coin = data.get("coin", data.get("s")) if isinstance(data, dict) else (data[0].get("coin") if data and message["channel"] == "trades" else None)
                for sub, f in list(self.calls.values()):
                    if {"userEvents": "user"}.get(sub["type"], sub["type"]) == message["channel"] and (coin is None or sub.get("coin") in (None, coin)) and (message["channel"] != "candle" or sub.get("interval") == data["i"]):
                        f(message)
            time.sleep(self.feed.wait())


class Exchange(API):
    DEFAULT_SLIPPAGE = 0.05

    def __init__(self, wallet=None, base_url=None, meta=None, vault_address=None, account_address=None, spot_meta=None, perp_dexs=None, timeout=None, *a, **k):
        super().__init__(base_url, timeout)
        self.wallet, self.vault_address, self.account_address, self.info, self.expires_after = wallet, vault_address, account_address, Info(base_url, True), None

    def _slippage_price(self, name, is_buy, slippage=0.05, px=None, *a):
        px = float(px or Hyper.m(name).price)
        return round(float(f"{px * (1 + slippage if is_buy else 1 - slippage):.5g}"), max(6 - SIZES.get(name, 1), 0))

    def order(self, name, is_buy, sz, limit_px, order_type=None, reduce_only=False, cloid=None, builder=None, **k):
        return Hyper.orders([{"coin": name, "is_buy": is_buy, "sz": sz, "limit_px": limit_px, "order_type": order_type, "reduce_only": reduce_only, "cloid": cloid}])

    def bulk_orders(self, order_requests, builder=None, grouping="na", **k):
        return Hyper.orders(order_requests, grouping)

    def modify_order(self, oid, name, is_buy, sz, limit_px, order_type=None, reduce_only=False, cloid=None, **k):
        return Hyper.said("order", [Hyper.change(oid, {"coin": name, "is_buy": is_buy, "sz": sz, "limit_px": limit_px, "order_type": order_type, "reduce_only": reduce_only, "cloid": cloid})])

    def bulk_modify_orders_new(self, modify_requests, **k):
        return Hyper.said("order", [Hyper.change(q["oid"], q["order"]) for q in modify_requests])

    def market_open(self, name, is_buy, sz, px=None, slippage=0.05, cloid=None, builder=None, **k):
        return self.order(name, is_buy, sz, self._slippage_price(name, is_buy, slippage, px), {"limit": {"tif": "Ioc"}}, False, cloid)

    def market_close(self, coin, sz=None, px=None, slippage=0.05, cloid=None, builder=None, **k):
        have = Hyper.account.held(Hyper.m(coin))
        if not have:
            return None
        return self.order(coin, have < 0, sz or abs(have), self._slippage_price(coin, have < 0, slippage, px), {"limit": {"tif": "Ioc"}}, True, cloid)

    def cancel(self, name, oid, **k):
        return Hyper.cancel([oid])

    def cancel_by_cloid(self, name, cloid, **k):
        return Hyper.cancel([cloid])

    def bulk_cancel(self, cancel_requests, **k):
        return Hyper.cancel([q["oid"] for q in cancel_requests])

    def bulk_cancel_by_cloid(self, cancel_requests, **k):
        return Hyper.cancel([q["cloid"] for q in cancel_requests])

    def update_leverage(self, leverage, name=None, is_cross=True, **k):
        return Hyper.lever(leverage)

    def approve_agent(self, name=None):
        return dict(Hyper.FINE), "0x" + "1" * 64

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: dict(Hyper.FINE)


class LocalAccount:
    """eth_account's key: it signs nothing"""

    def __init__(self, key="0x"):
        self.key, self.address, self._address = types.SimpleNamespace(hex=lambda: "0x" + "1" * 64), ME, ME

    def sign_message(self, *a, **k):
        return types.SimpleNamespace(signature=types.SimpleNamespace(hex=lambda: "0x" + "1" * 130), r=1, s=1, v=27, messageHash=b"")

    sign_typed_data = sign_transaction = signHash = unsafe_sign_hash = sign_message

    def __getitem__(self, name):
        return {"r": 1, "s": 1, "v": 27}.get(name)


class Account:
    from_key = create = from_mnemonic = privateKeyToAccount = staticmethod(lambda *a, **k: LocalAccount())
    enable_unaudited_hdwallet_features = staticmethod(lambda: None)
    sign_message = sign_typed_data = staticmethod(lambda *a, **k: LocalAccount().sign_message())
    recover_message = staticmethod(lambda *a, **k: ME)


ADDRESS = re.compile(r"https?://(?:api|rpc)\.hyperliquid(?:-testnet)?\.xyz/(info|exchange)\b", re.I)


def rest(method, url, params=None, data=None):
    found = ADDRESS.match(url)
    if not found:
        return None
    if isinstance(data, (str, bytes)):
        data = json.loads(data)
    try:
        return 200, Hyper.info(data or {}) if found[1] == "info" else Hyper.act((data or {}).get("action") or {})
    except ServerError as e:
        return e.status_code, e.message


def modules(account: ex.Account, ask) -> dict:
    Hyper.account, Hyper.ask, Hyper.text = account, staticmethod(ask), getattr(account, "text", "")
    binance_names.SOCKETS[re.compile(r"^wss?://(api|rpc)\.hyperliquid(-testnet)?\.xyz", re.I)] = Feed
    out = {}

    def before(o, fill):        # how much was held before a fill
        if fill is not None:
            o.note["before"] = account.held(o.market, o.bucket) - fill[2]
    account.listeners.insert(0, before)

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        return m

    def words(name):
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(typing, name, dict)

    def signs(name):
        if name.startswith("__"):
            raise AttributeError(name)
        return dict if name[:1].isupper() else lambda *a, **k: {"r": "0x1", "s": "0x1", "v": 27}
    module("hyperliquid")
    module("hyperliquid.api", API=API)
    module("hyperliquid.info", Info=Info, API=API)
    module("hyperliquid.exchange", Exchange=Exchange, API=API, Info=Info)
    module("hyperliquid.websocket_manager", WebsocketManager=lambda url=None, *a, **k: Info(url).ws_manager)
    module("hyperliquid.utils")
    module("hyperliquid.utils.constants", MAINNET_API_URL=MAIN, TESTNET_API_URL=TEST, LOCAL_API_URL="http://localhost:3001")
    module("hyperliquid.utils.error", ClientError=ClientError, ServerError=ServerError, Error=Exception)
    module("hyperliquid.utils.types", Cloid=Cloid).__getattr__ = words
    module("hyperliquid.utils.signing", get_timestamp_ms=Hyper.ms, Cloid=Cloid, float_to_wire=show, float_to_int_for_hashing=lambda x: int(round(x * 1e8)), float_to_usd_int=lambda x: int(round(x * 1e6))).__getattr__ = signs
    module("example_utils", setup=lambda base_url=None, skip_ws=False, *a, **k: (ME, Info(base_url, skip_ws), Exchange(LocalAccount(), base_url, account_address=ME)), setup_multi_sig_wallets=lambda: [LocalAccount()],
           get_secret_key=lambda *a: "0x" + "1" * 64)
    module("eth_account", Account=Account)
    module("eth_account.account", Account=Account)
    module("eth_account.signers")
    module("eth_account.signers.local", LocalAccount=LocalAccount)
    module("eth_account.messages", encode_defunct=lambda *a, **k: b"", encode_typed_data=lambda *a, **k: b"", encode_structured_data=lambda *a, **k: b"", _hash_eip191_message=lambda *a: b"")
    return out
