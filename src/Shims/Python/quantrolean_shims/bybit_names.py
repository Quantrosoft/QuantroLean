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
"""bybit_names.py: what programs around pybit ask Bybit for, on the account of exchange.py.

`pybit.unified_trading` (version 5 of the interface: HTTP and WebSocket) and the older `pybit.usdt_perpetual`, `inverse_perpetual` and `spot`; a program
that calls api.bybit.com with requests is answered by `rest`. Every answer has the exchange's shape: numbers are text, candles come newest first.

[ONE-ACCOUNT] Spot and contracts share one account; an order in a contract category, a leverage or a question for positions makes it a margin account.
[SOFT-SWITCH] What only changes a setting (leverage, margin mode, position mode) succeeds each time, also where the exchange says "not modified"."""
from __future__ import annotations

import json
import re
import threading
import time
import types
import uuid

from . import exchange as ex
from .binance_names import Core

FRAMES = {"1": 60, "3": 180, "5": 300, "15": 900, "30": 1800, "60": 3600, "120": 7200, "240": 14400, "360": 21600, "720": 43200, "D": 86400, "W": 604800, "M": 2592000}
CODES = {"balance": (110007, "ab not enough for new order"), "quantity": (10001, "Qty invalid"), "price": (10001, "Price invalid"), "symbol": (10001, "params error: symbol invalid"),
         "reduce": (110017, "current position is zero, cannot fix reduce-only order qty"), "trigger": (110092, "expect Rising, but trigger_price <= current"), "order": (110001, "order not exists or too late to cancel")}


class InvalidRequestError(Exception):
    def __init__(self, request="", message="", status_code=0, time="", resp_headers=None):  # noqa: A002
        self.request, self.message, self.status_code, self.time, self.resp_headers = request, message, status_code, time, resp_headers
        super().__init__(f"{message} (ErrCode: {status_code}) (ErrTime: {time}).\nRequest \u2192 {request}.")


class FailedRequestError(InvalidRequestError):
    pass


class UnauthorizedExceptionError(Exception):
    pass


def number(x):
    return None if x in (None, "", 0, "0") else float(x)


def true(x) -> bool:
    return str(x).lower() == "true"


def show(x) -> str:
    """a number as Bybit writes it: no zeros at its end"""
    s = f"{float(x):.10f}".rstrip("0").rstrip(".")
    return s or "0"


class Bybit(Core):
    """the exchange behind every version of the client; each method gives the `result` of version 5"""

    def fail(self, reason, said=""):
        code, words = CODES.get(reason, (10001, str(said)))
        raise InvalidRequestError(said, words, code, time.strftime("%H:%M:%S"))

    def rowsof(self, symbol, interval, start=None, end=None, limit=None) -> tuple:
        seconds = FRAMES.get(str(interval).upper().replace("MIN", "").replace("1D", "D"))
        if seconds is None:
            self.fail("interval", "Invalid period!")
        m = self.m(symbol)
        self.count(m, seconds)
        self.ask((symbol, interval, str(start), limit))
        part = lambda x: None if x in (None, "") else float(x) / (1000 if float(x) > 1e11 else 1)      # noqa: E731
        return m.candles(seconds, min(int(limit or 200), 1000), part(start), part(end)), seconds

    def kline(self, category="linear", symbol="BTCUSDT", interval="60", start=None, end=None, limit=None, **more):
        rows, _ = self.rowsof(symbol, interval, start, end, limit)
        return {"category": category, "symbol": self.name(symbol), "list": [[str(int(t * 1000)), show(o), show(h), show(lo), show(c), show(v), show(v * c)] for t, o, h, lo, c, v in rows.tolist()][::-1]}

    def mark_kline(self, category="linear", symbol="BTCUSDT", interval="60", start=None, end=None, limit=None, **more):
        got = self.kline(category, symbol, interval, start, end, limit)
        return got | {"list": [r[:5] for r in got["list"]]}

    def tickers(self, category="linear", symbol=None, **more):
        rows = []
        for s in [symbol] if symbol else self.all():
            d = self.day_ticker(s)
            p, m = d["lastPrice"], self.m(s)
            rows.append({"symbol": self.name(s), "lastPrice": show(p), "indexPrice": show(p), "markPrice": show(p), "prevPrice24h": show(d["openPrice"]), "price24hPcnt": show(float(p) / float(d["openPrice"]) - 1),
                         "highPrice24h": show(d["highPrice"]), "lowPrice24h": show(d["lowPrice"]), "prevPrice1h": show(p), "openInterest": "100000", "openInterestValue": show(100000 * float(p)), "turnover24h": show(d["quoteVolume"]),
                         "volume24h": show(d["volume"]), "fundingRate": "0", "nextFundingTime": str((int(self.account.now) // 28800 + 1) * 28800000), "bid1Price": show(m.price - m.tick / 2), "bid1Size": "1000",
                         "ask1Price": show(m.price + m.tick / 2), "ask1Size": "1000", "usdIndexPrice": show(p)})
        return {"category": category, "list": rows}

    def orderbook(self, category="linear", symbol="BTCUSDT", limit=25, **more):
        d = self.depth(symbol, limit or 25)
        return {"s": self.name(symbol), "b": [[show(p), show(q)] for p, q in d["bids"]], "a": [[show(p), show(q)] for p, q in d["asks"]], "ts": self.ms(), "u": 1, "seq": 1}

    def instruments(self, category="linear", symbol=None, **more):
        rows = []
        for s in [symbol] if symbol else self.all():
            m, name = self.m(s), self.name(s)
            coin = re.sub(r"(USDT|USDC|USD|PERP)$", "", name)
            rows.append({"symbol": name, "contractType": "LinearPerpetual", "status": "Trading", "baseCoin": coin, "quoteCoin": name[len(coin):] or "USDT", "settleCoin": "USDT", "launchTime": "1585526400000", "priceScale": "2",
                         "innovation": "0", "marginTrading": "both", "leverageFilter": {"minLeverage": "1", "maxLeverage": "100.00", "leverageStep": "0.01"},
                         "priceFilter": {"minPrice": show(m.tick), "maxPrice": "199999.98", "tickSize": show(m.tick)}, "fundingInterval": 480,
                         "lotSizeFilter": {"maxOrderQty": "1000000", "maxMktOrderQty": "1000000", "minOrderQty": show(m.step), "qtyStep": show(m.step), "basePrecision": show(m.step), "quotePrecision": "0.0000001",
                                           "minNotionalValue": "5", "minOrderAmt": "1", "maxOrderAmt": "4000000", "postOnlyMaxOrderQty": "1000000"}})
        return {"category": category, "list": rows, "nextPageCursor": ""}

    def moment(self, **more):
        self.ask()
        return {"timeSecond": str(int(self.account.now)), "timeNano": str(int(self.account.now * 1e9))}

    # ---- orders
    KEEP = ("takeProfit", "stopLoss", "tpslMode")

    def place(self, category="linear", symbol=None, side="Buy", orderType="Market", qty=None, price=None, timeInForce="GTC", positionIdx=0, reduceOnly=False, closeOnTrigger=False, takeProfit=None, stopLoss=None,
              triggerPrice=None, triggerDirection=None, orderLinkId="", marketUnit=None, isLeverage=0, orderFilter=None, slLimitPrice=None, trailingStop=None, **more):
        spot = str(category).lower() == "spot" and not int(isLeverage or 0)
        if not spot:
            self.futures()
        way = 1 if str(side).lower() == "buy" else -1
        kind = str(orderType).lower()
        price, trigger = number(price) if kind == "limit" else None, number(triggerPrice)
        m = self.m(symbol)
        if trigger is not None:
            rising = int(triggerDirection) == 1 if triggerDirection else trigger > m.price
            kind = ("stop" if rising == (way > 0) else "target") + ("_limit" if price is not None else "")
        if kind not in ORDER_KINDS:
            self.fail("quantity", "OrderType invalid")
        bucket = {1: "LONG", 2: "SHORT"}.get(int(positionIdx or 0), "")
        reduce = true(reduceOnly) or true(closeOnTrigger) and trigger is not None
        whole = reduce and number(qty) is None
        by_money = spot and way > 0 and kind == "market" and str(marketUnit or "quoteCoin") == "quoteCoin"
        try:
            o = self.account.order(self.name(symbol), way, None if by_money else number(qty), kind, money=number(qty) if by_money else None, price=price, stop=trigger, reduce=reduce and not whole, whole=whole, bucket=bucket,
                                   post=str(timeInForce) == "PostOnly", tif={"IOC": "ioc", "FOK": "fok"}.get(str(timeInForce), "gtc") if kind == "limit" else "gtc", tag=str(orderLinkId or ""), note={"type": orderType, "category": category})
            if number(takeProfit) is not None or number(stopLoss) is not None:
                self.account.attach(o, number(stopLoss), number(takeProfit), number(slLimitPrice), tag="tpsl", note={"category": category})
        except ex.Refused as e:
            self.fail(e.args[0], e.args[1])
        self.ask()
        return {"orderId": o.id, "orderLinkId": o.tag}

    def shown_order(self, o) -> dict:
        status = {"new": "Untriggered" if o.stop is not None else "New", "held": "Untriggered", "filled": "Filled", "canceled": "Cancelled", "expired": "Deactivated", "rejected": "Rejected"}[o.status]
        return {"orderId": o.id, "orderLinkId": o.tag, "symbol": o.name, "side": "Buy" if o.side > 0 else "Sell", "orderType": o.note.get("type") or ("Limit" if o.price else "Market"), "price": show(o.price or 0), "qty": show(o.quantity),
                "orderStatus": status, "avgPrice": show(o.average) if o.filled else "", "leavesQty": show(o.quantity - o.filled if o.open else 0), "cumExecQty": show(o.filled), "cumExecValue": show(o.filled * o.average), "cumExecFee": "0",
                "timeInForce": {"gtc": "GTC", "ioc": "IOC", "fok": "FOK"}.get(o.tif, "GTC"), "stopOrderType": {"stop": "StopLoss", "target": "TakeProfit"}.get(o.kind, "") if o.stop else "", "triggerPrice": show(o.stop) if o.stop else "",
                "takeProfit": "", "stopLoss": "", "reduceOnly": o.reduce or o.whole, "closeOnTrigger": o.whole, "positionIdx": {"LONG": 1, "SHORT": 2}.get(o.bucket, 0), "createdTime": str(int(o.created * 1000)),
                "updatedTime": str(int(o.updated * 1000)), "category": o.note.get("category", "linear"), "cancelType": "UNKNOWN", "rejectReason": "EC_NoError"}

    def one(self, orderId=None, orderLinkId=None):
        o = self.account.orders.get(str(orderId)) if orderId else next((x for x in self.account.orders.values() if orderLinkId and x.tag == orderLinkId), None)
        if o is None:
            self.fail("order")
        return o

    def cancel_one(self, category="linear", symbol=None, orderId=None, orderLinkId=None, **more):
        o = self.one(orderId, orderLinkId)
        if not o.open:
            self.fail("order")
        self.account.cancel(o.id)
        return {"orderId": o.id, "orderLinkId": o.tag}

    def cancel_every(self, category="linear", symbol=None, **more):
        found = [o for o in list(self.account.waiting.values()) if (symbol is None or o.market is self.m(symbol)) and o.tag != "tpsl"]
        for o in found:
            self.account.cancel(o.id)
        return {"list": [{"orderId": o.id, "orderLinkId": o.tag} for o in found], "success": "1"}

    def amend(self, category="linear", symbol=None, orderId=None, orderLinkId=None, qty=None, price=None, triggerPrice=None, takeProfit=None, stopLoss=None, **more):
        o = self.one(orderId, orderLinkId)
        if not o.open:
            self.fail("order")
        if number(qty):
            o.quantity = float(qty)
        if number(price):
            o.price = float(price)
        if number(triggerPrice):
            o.stop = float(triggerPrice)
        return {"orderId": o.id, "orderLinkId": o.tag}

    def _orders(self, rows, symbol, orderId, orderLinkId, limit, category):
        self.ask(("orders", symbol, orderId))
        m = self.m(symbol) if symbol else None
        rows = [o for o in rows if (m is None or o.market is m) and (not orderId or o.id == str(orderId)) and (not orderLinkId or o.tag == orderLinkId)]
        return {"category": category, "list": [self.shown_order(o) for o in reversed(rows[-int(limit or 20):])], "nextPageCursor": ""}

    def open_ones(self, category="linear", symbol=None, orderId=None, orderLinkId=None, limit=50, **more):
        rows = list(self.account.orders.values()) if orderId or orderLinkId else list(self.account.waiting.values())
        return self._orders(rows, symbol, orderId, orderLinkId, limit, category)

    def history_of(self, category="linear", symbol=None, orderId=None, orderLinkId=None, limit=20, **more):
        return self._orders([o for o in self.account.orders.values() if not o.open], symbol, orderId, orderLinkId, limit, category)

    def executions(self, category="linear", symbol=None, limit=50, orderId=None, **more):
        self.ask(("executions", symbol))
        m = self.m(symbol) if symbol else None
        rows = [f for f in self.account.fills if (m is None or f[0].market is m) and (not orderId or f[0].id == str(orderId))][-int(limit or 50):]
        return {"category": category, "list": [{"symbol": o.name, "orderId": o.id, "orderLinkId": o.tag, "side": "Buy" if q > 0 else "Sell", "execPrice": show(px), "execQty": show(abs(q)), "execValue": show(abs(q) * px), "execFee": "0",
                                                "execTime": str(int(t * 1000)), "execType": "Trade", "execId": str(uuid.uuid5(uuid.NAMESPACE_OID, o.id)), "closedSize": show(abs(q) if gain else 0), "isMaker": False}
                                               for o, t, q, px, gain in reversed(rows)], "nextPageCursor": ""}

    # ---- positions
    def closing(self, m, bucket) -> dict:
        """the stop and the target of a position"""
        out = {}
        for o in self.account.waiting.values():
            if o.market is m and o.bucket == bucket and (o.reduce or o.whole) and o.tag == "tpsl" and o.kind in ("stop", "stop_limit", "target", "trail"):
                out[o.kind.split("_")[0]] = o
        return out

    def position_rows(self, category="linear", symbol=None, settleCoin=None, **more):
        self.futures()
        self.ask(("positions", symbol))
        a, out = self.account, []
        names = [self.name(symbol)] if symbol else list(dict.fromkeys(p.name for p in a.positions.values() if p.quantity))
        for name in names:
            m = a.market(name)
            mine = [p for p in a.positions.values() if p.market is m and p.quantity] or [ex.Position(m, "", name)]
            if a.hedge and symbol:
                mine = [next((p for p in mine if p.bucket == b), ex.Position(m, b, name)) for b in ("LONG", "SHORT")]
            for p in mine:
                q, gain, own = abs(p.quantity), a.profit(p) if p.quantity else 0.0, self.closing(m, p.bucket)
                out.append({"symbol": name, "side": "Buy" if p.quantity > 0 else "Sell" if p.quantity < 0 else "", "size": show(q), "avgPrice": show(p.average if q else 0), "entryPrice": show(p.average if q else 0), "positionValue": show(q * p.average),
                            "leverage": show(a.leverage), "markPrice": show(m.price), "liqPrice": "", "bustPrice": "", "unrealisedPnl": show(gain), "curRealisedPnl": "0", "cumRealisedPnl": show(a.cash - a.first), "positionIM": show(q * p.average / a.leverage),
                            "positionMM": "0", "positionBalance": show(q * p.average / a.leverage), "takeProfit": show(own["target"].stop) if "target" in own else "", "stopLoss": show(own["stop"].stop) if "stop" in own else "",
                            "trailingStop": show(own["trail"].trail or 0) if "trail" in own else "0", "positionIdx": {"LONG": 1, "SHORT": 2}.get(p.bucket, 0), "tradeMode": 0, "riskId": 1, "positionStatus": "Normal", "autoAddMargin": 0,
                            "tpslMode": "Full", "createdTime": str(int(p.since * 1000)), "updatedTime": str(int(p.since * 1000)), "seq": 1})
        return {"category": category, "list": out, "nextPageCursor": ""}

    def protect(self, category="linear", symbol=None, takeProfit=None, stopLoss=None, trailingStop=None, activePrice=None, positionIdx=0, slSize=None, tpSize=None, **more):
        """a position's stop, target and trailing stop: each replaces the one before, "0" takes it away"""
        self.futures()
        m, a = self.m(symbol), self.account
        bucket = {1: "LONG", 2: "SHORT"}.get(int(positionIdx or 0), "")
        p = a.positions.get((m.name, bucket))
        if p is None or not p.quantity:
            raise InvalidRequestError("", "can not set tp/sl/ts for zero position", 10001, time.strftime("%H:%M:%S"))
        way, own = (-1 if p.quantity > 0 else 1), self.closing(m, bucket)
        for level, kind in ((stopLoss, "stop"), (takeProfit, "target"), (trailingStop, "trail")):
            if level in (None, ""):
                continue
            if kind in own:
                a.cancel(own[kind].id)
            if number(level) is None:
                continue
            extra = {"trail": float(level)} | ({"activation": float(activePrice)} if number(activePrice) else {}) if kind == "trail" else {"stop": float(level)}
            try:
                a.order(p.name, way, None, kind, whole=True, bucket=bucket, group=f"tpsl{m.name}{bucket}", tag="tpsl", strict=kind != "trail", note={"category": category}, **extra)
            except ex.Refused as e:
                self.fail(e.args[0], e.args[1])
        return {}

    def closed(self, category="linear", symbol=None, limit=50, **more):
        self.ask(("closed", symbol))
        m = self.m(symbol) if symbol else None
        rows = [f for f in self.account.fills if f[4] and (m is None or f[0].market is m)][-int(limit or 50):]
        return {"category": category, "list": [{"symbol": o.name, "orderId": o.id, "side": "Buy" if q > 0 else "Sell", "qty": show(abs(q)), "orderPrice": show(px), "orderType": "Market", "execType": "Trade", "closedSize": show(abs(q)),
                                                "cumEntryValue": show(abs(q) * px - gain * (1 if q < 0 else -1)), "avgEntryPrice": show(px - gain / -q), "cumExitValue": show(abs(q) * px), "avgExitPrice": show(px), "closedPnl": show(gain),
                                                "fillCount": "1", "leverage": show(self.account.leverage), "createdTime": str(int(t * 1000)), "updatedTime": str(int(t * 1000))} for o, t, q, px, gain in reversed(rows)], "nextPageCursor": ""}

    def set_leverage_to(self, category="linear", symbol=None, buyLeverage=None, sellLeverage=None, leverage=None, **more):
        self.futures()
        x = number(buyLeverage or sellLeverage or leverage)
        if x:
            self.account.leverage = max(min(x, 125.0), 1.0)
        return {}

    def switch_mode(self, category="linear", symbol=None, mode=None, **more):
        self.futures()
        if mode is not None and str(mode) in ("0", "3"):
            self.account.hedge = str(mode) == "3"
        return {}

    # ---- money
    def purses(self) -> list:
        a = self.account
        free = max(a.free(), 0.0)
        whole = a.cash - a.bound() if a.spot else a.equity()
        rows = [("USDT", whole, a.cash - (a.bound() if a.spot else 0.0), free, 1.0)]
        if a.spot:
            for p in a.positions.values():
                if p.quantity:
                    rows.append((re.sub(r"(USDT|USDC|USD)$", "", p.name), p.quantity, p.quantity, p.quantity, p.market.price))
        return [{"coin": c, "equity": show(eq), "walletBalance": show(w), "usdValue": show(eq * px), "free": show(f), "locked": show(max(w - f, 0)), "availableToWithdraw": show(f), "availableToBorrow": "", "availableBalance": show(f), "transferBalance": show(f),
                 "unrealisedPnl": show(a.equity() - a.cash if c == "USDT" and not a.spot else 0), "cumRealisedPnl": show(a.cash - a.first), "totalPositionIM": show(a.bound() if not a.spot else 0), "totalOrderIM": "0", "borrowAmount": "0",
                 "accruedInterest": "0", "bonus": "0", "marginCollateral": True, "collateralSwitch": True} for c, eq, w, f, px in rows]

    def wallet(self, accountType="UNIFIED", coin=None, **more):
        self.ask("wallet")
        a, rows = self.account, self.purses()
        if coin:
            want = [c.strip().upper() for c in str(coin).split(",")]
            rows = [r for r in rows if r["coin"] in want] + [{**rows[0], **{k: "0" for k in ("equity", "walletBalance", "usdValue", "free", "availableToWithdraw", "availableBalance", "transferBalance", "unrealisedPnl")}, "coin": c}
                                                             for c in want if c not in [r["coin"] for r in rows]]
        free = show(max(a.free(), 0.0))
        return {"list": [{"accountType": accountType, "totalEquity": show(a.equity()), "totalWalletBalance": show(a.cash), "totalMarginBalance": show(a.equity()), "totalAvailableBalance": free, "totalPerpUPL": show(a.equity() - a.cash),
                          "totalInitialMargin": show(a.bound()), "totalMaintenanceMargin": "0", "accountIMRate": "0", "accountMMRate": "0", "accountLTV": "0", "coin": rows}]}

    def coin_balance(self, accountType="UNIFIED", coin="USDT", **more):
        r = self.wallet(accountType, coin)["list"][0]["coin"][0]
        return {"accountType": accountType, "balance": {"coin": coin, "walletBalance": r["walletBalance"], "transferBalance": r["free"], "bonus": ""}}

    def coins_balance(self, accountType="UNIFIED", coin=None, **more):
        return {"accountType": accountType, "balance": [{"coin": r["coin"], "walletBalance": r["walletBalance"], "transferBalance": r["free"], "bonus": ""} for r in self.wallet(accountType, coin)["list"][0]["coin"]]}

    def empty(self, *a, **more):
        self.ask()
        return {"list": [], "category": more.get("category", "linear"), "nextPageCursor": ""}

    def fee(self, category="linear", symbol=None, **more):
        return {"list": [{"symbol": symbol or "BTCUSDT", "takerFeeRate": "0.00055", "makerFeeRate": "0.0002"}]}

    def interest(self, category="linear", symbol=None, limit=50, **more):
        self.ask()
        return {"symbol": symbol, "category": category, "list": [{"openInterest": "100000", "timestamp": str(self.ms() - k * 3600000)} for k in range(int(limit or 50))], "nextPageCursor": ""}

    def funding_rows(self, category="linear", symbol=None, limit=50, **more):
        self.ask()
        last = int(self.account.now) // 28800 * 28800000
        return {"category": category, "list": [{"symbol": symbol, "fundingRate": "0", "fundingRateTimestamp": str(last - k * 28800000)} for k in range(int(limit or 50))]}

    def info_of_account(self, **more):
        return {"unifiedMarginStatus": 3, "marginMode": "REGULAR_MARGIN", "dcpStatus": "OFF", "timeWindow": 10, "smpGroup": 0, "isMasterTrader": False, "spotHedgingStatus": "OFF", "updatedTime": str(self.ms())}

    def batch(self, category="linear", request=(), **more):
        out = []
        for q in request or ():
            try:
                out.append(self.place(category=category, **q))
            except InvalidRequestError:
                out.append({"orderId": "", "orderLinkId": q.get("orderLinkId", "")})
        return {"list": out}


ORDER_KINDS = ("market", "limit", "stop", "stop_limit", "target", "target_limit")
# version 5: the client's name -> (the path, what answers)
V5 = {"get_kline": ("market/kline", "kline"), "get_mark_price_kline": ("market/mark-price-kline", "mark_kline"), "get_index_price_kline": ("market/index-price-kline", "mark_kline"), "get_tickers": ("market/tickers", "tickers"),
      "get_orderbook": ("market/orderbook", "orderbook"), "get_instruments_info": ("market/instruments-info", "instruments"), "get_server_time": ("market/time", "moment"), "get_open_interest": ("market/open-interest", "interest"),
      "get_funding_rate_history": ("market/funding/history", "funding_rows"), "get_public_trade_history": ("market/recent-trade", "empty"), "get_risk_limit": ("market/risk-limit", "empty"),
      "place_order": ("order/create", "place"), "amend_order": ("order/amend", "amend"), "cancel_order": ("order/cancel", "cancel_one"), "cancel_all_orders": ("order/cancel-all", "cancel_every"),
      "get_open_orders": ("order/realtime", "open_ones"), "get_order_history": ("order/history", "history_of"), "get_executions": ("execution/list", "executions"), "place_batch_order": ("order/create-batch", "batch"),
      "get_positions": ("position/list", "position_rows"), "set_leverage": ("position/set-leverage", "set_leverage_to"), "switch_margin_mode": ("position/switch-isolated", "set_leverage_to"),
      "switch_position_mode": ("position/switch-mode", "switch_mode"), "set_trading_stop": ("position/trading-stop", "protect"), "get_closed_pnl": ("position/closed-pnl", "closed"), "set_auto_add_margin": ("position/set-auto-add-margin", "empty"),
      "get_wallet_balance": ("account/wallet-balance", "wallet"), "get_account_info": ("account/info", "info_of_account"), "get_fee_rates": ("account/fee-rate", "fee"), "get_transaction_log": ("account/transaction-log", "empty"),
      "set_margin_mode": ("account/set-margin-mode", "empty"), "get_coin_balance": ("asset/transfer/query-account-coin-balance", "coin_balance"), "get_coins_balance": ("asset/transfer/query-account-coins-balance", "coins_balance")}


class HTTP(Bybit):
    """pybit.unified_trading.HTTP"""

    def __init__(self, *a, **k):
        self.testnet, self.demo, self.api_key = k.get("testnet", False), k.get("demo", False), k.get("api_key")
        self.endpoint = "https://api.bybit.com"

    def __getattribute__(self, name):
        found = V5.get(name)
        if found is None:
            return super().__getattribute__(name)
        core = super().__getattribute__(found[1])

        def call(*a, **k):
            return {"retCode": 0, "retMsg": "OK", "result": core(*a, **k), "retExtInfo": {}, "time": int(self.account.now * 1000)}
        call.__name__ = name
        return call

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: {"retCode": 0, "retMsg": "OK", "result": self.empty(), "retExtInfo": {}, "time": self.ms()}


class WebSocket(Bybit):
    """pybit.unified_trading.WebSocket: callbacks once a minute, in a thread of its own"""

    def __init__(self, *a, **k):
        self.kind, self.asked_for, self.on, self.closed_at = k.get("channel_type") or (a[1] if len(a) > 1 else "linear"), [], False, {}
        self.account.listeners.append(self._heard)
        self.news = []

    def _heard(self, o, fill):
        self.news.append((o, fill))

    def _add(self, *what):
        self.asked_for.append(what)
        if not self.on:
            self.on = True
            threading.Thread(target=self._loop, daemon=True).start()

    def is_connected(self):
        return True

    def exit(self):
        self.on = False

    def _loop(self):
        while self.on:
            for what in list(self.asked_for):
                self._say(*what)
            self.news = []
            time.sleep(max(60.0 - self.account.now % 60.0, 0.01))

    def _say(self, kind, symbol, callback, extra=None):
        now = self.ms()
        if kind == "kline":
            seconds, m = FRAMES.get(str(extra), 60), self.m(symbol)
            before = self.closed_at.get((symbol, extra), self.account.now)
            self.count(m, seconds)
            rows = m.candles(seconds, max(int((self.account.now - before) // seconds) + 2, 2)).tolist()
            for k, (t, o, h, lo, c, v) in enumerate(rows):
                last = k == len(rows) - 1 and t + seconds > self.account.now
                if last or before < t + seconds <= self.account.now:
                    callback({"topic": f"kline.{extra}.{symbol}", "type": "snapshot", "ts": now, "data": [{"start": int(t * 1000), "end": int((t + seconds) * 1000) - 1, "interval": str(extra), "open": show(o), "close": show(c), "high": show(h),
                                                                                                            "low": show(lo), "volume": show(v), "turnover": show(v * c), "confirm": not last, "timestamp": now}]})
            self.closed_at[(symbol, extra)] = self.account.now
        elif kind == "ticker":
            callback({"topic": f"tickers.{symbol}", "type": "snapshot", "ts": now, "data": self.tickers(symbol=symbol)["list"][0]})
        elif kind == "orderbook":
            callback({"topic": f"orderbook.{extra}.{symbol}", "type": "snapshot", "ts": now, "data": self.orderbook(symbol=symbol, limit=extra)})
        elif kind == "trade":
            p = self.m(symbol).price
            callback({"topic": f"publicTrade.{symbol}", "type": "snapshot", "ts": now, "data": [{"T": now, "s": symbol, "S": "Buy", "v": "1", "p": show(p), "L": "PlusTick", "i": str(now), "BT": False}]})
        elif self.news:
            if kind == "order":
                callback({"topic": "order", "id": str(now), "creationTime": now, "data": [self.shown_order(o) for o, _ in self.news]})
            elif kind == "position" and any(f for _, f in self.news):
                callback({"topic": "position", "id": str(now), "creationTime": now, "data": [r for s in dict.fromkeys(o.name for o, f in self.news if f) for r in self.position_rows(symbol=s)["list"]]})
            elif kind == "execution" and any(f for _, f in self.news):
                callback({"topic": "execution", "id": str(now), "creationTime": now, "data": self.executions(limit=sum(1 for _, f in self.news if f))["list"]})
            elif kind == "wallet" and any(f for _, f in self.news):
                callback({"topic": "wallet", "id": str(now), "creationTime": now, "data": self.wallet()["list"]})

    def _public(self, kind, symbol, callback, extra=None):
        for s in symbol if isinstance(symbol, (list, tuple)) else [symbol]:
            self._add(kind, s, callback, extra)

    def kline_stream(self, interval=1, symbol="BTCUSDT", callback=None, **k):
        self._public("kline", symbol, callback, interval)

    def ticker_stream(self, symbol="BTCUSDT", callback=None, **k):
        self._public("ticker", symbol, callback)

    def orderbook_stream(self, depth=50, symbol="BTCUSDT", callback=None, **k):
        self._public("orderbook", symbol, callback, depth)

    def trade_stream(self, symbol="BTCUSDT", callback=None, **k):
        self._public("trade", symbol, callback)

    def order_stream(self, callback=None, **k):
        self._add("order", "", callback)

    def position_stream(self, callback=None, **k):
        self._add("position", "", callback)

    def execution_stream(self, callback=None, **k):
        self._add("execution", "", callback)

    def wallet_stream(self, callback=None, **k):
        self._add("wallet", "", callback)


class Older(Bybit):
    """pybit.usdt_perpetual.HTTP and its like: the names, the words and the shapes before version 5"""

    def __init__(self, endpoint="https://api.bybit.com", api_key=None, api_secret=None, *a, **k):
        self.endpoint = endpoint

    @staticmethod
    def said(result):
        return {"ret_code": 0, "ret_msg": "OK", "ext_code": "", "ext_info": "", "result": result, "time_now": f"{Core.account.now:.6f}"}

    def query_kline(self, symbol="BTCUSDT", interval="60", from_time=None, limit=200, **k):
        rows, seconds = self.rowsof(symbol, interval, k.get("from", from_time), None, limit)
        return self.said([{"symbol": symbol, "interval": str(interval), "period": str(interval), "id": i, "start_at": int(t), "open_time": int(t), "volume": show(v), "open": show(o), "high": show(h), "low": show(lo), "close": show(c), "turnover": show(v * c)}
                          for i, (t, o, h, lo, c, v) in enumerate(rows.tolist())])

    def latest_information_for_symbol(self, symbol=None, **k):
        return self.said([{"symbol": r["symbol"], "last_price": r["lastPrice"], "bid_price": r["bid1Price"], "ask_price": r["ask1Price"], "mark_price": r["markPrice"], "index_price": r["indexPrice"], "prev_price_24h": r["prevPrice24h"],
                           "price_24h_pcnt": r["price24hPcnt"], "high_price_24h": r["highPrice24h"], "low_price_24h": r["lowPrice24h"], "volume_24h": r["volume24h"], "turnover_24h": r["turnover24h"], "funding_rate": "0"} for r in self.tickers(symbol=symbol)["list"]])

    def orderbook(self, symbol="BTCUSDT", *a, **k):
        d = Bybit.orderbook(self, symbol=symbol)
        return self.said([{"symbol": symbol, "price": p, "size": float(q), "side": "Buy"} for p, q in d["b"]] + [{"symbol": symbol, "price": p, "size": float(q), "side": "Sell"} for p, q in d["a"]])

    def query_symbol(self, **k):
        return self.said([{"name": r["symbol"], "alias": r["symbol"], "status": "Trading", "base_currency": r["baseCoin"], "quote_currency": r["quoteCoin"], "price_scale": 2, "taker_fee": "0.00075", "maker_fee": "-0.00025",
                           "leverage_filter": {"min_leverage": 1, "max_leverage": 100, "leverage_step": "0.01"}, "price_filter": {"min_price": r["priceFilter"]["minPrice"], "max_price": "199999", "tick_size": r["priceFilter"]["tickSize"]},
                           "lot_size_filter": {"max_trading_qty": 1000000, "min_trading_qty": float(r["lotSizeFilter"]["minOrderQty"]), "qty_step": float(r["lotSizeFilter"]["qtyStep"])}} for r in self.instruments()["list"]])

    @staticmethod
    def old_order(r):
        return {"order_id": r["orderId"], "order_link_id": r["orderLinkId"], "symbol": r["symbol"], "side": r["side"], "order_type": r["orderType"], "price": float(r["price"]), "qty": float(r["qty"]), "order_status": r["orderStatus"],
                "last_exec_price": float(r["avgPrice"] or 0), "cum_exec_qty": float(r["cumExecQty"]), "cum_exec_value": float(r["cumExecValue"]), "cum_exec_fee": 0, "reduce_only": r["reduceOnly"], "created_time": r["createdTime"], "updated_time": r["updatedTime"],
                "trigger_price": r["triggerPrice"], "stop_order_id": r["orderId"], "position_idx": r["positionIdx"]}

    def place_active_order(self, symbol=None, side="Buy", order_type="Market", qty=None, price=None, time_in_force="GoodTillCancel", reduce_only=False, close_on_trigger=False, take_profit=None, stop_loss=None, position_idx=0, order_link_id="",
                           stop_px=None, trigger_price=None, base_price=None, spot=False, **k):
        tif = {"ImmediateOrCancel": "IOC", "FillOrKill": "FOK", "PostOnly": "PostOnly"}.get(time_in_force, "GTC")
        trigger = number(stop_px or trigger_price)
        way = None if trigger is None or not number(base_price) else 1 if trigger > float(base_price) else 2
        got = self.place("spot" if spot else "linear", symbol, side, order_type, qty, price, tif, position_idx, reduce_only, close_on_trigger, take_profit, stop_loss, trigger, way, order_link_id)
        return self.said(self.old_order(self.shown_order(self.account.orders[got["orderId"]])))

    place_conditional_order = place_active_order

    def get_active_order(self, symbol=None, order_id=None, **k):
        rows = [self.old_order(r) for r in self._orders(list(self.account.orders.values()), symbol, order_id, None, k.get("limit"), "linear")["list"]]
        return self.said({"current_page": 1, "last_page": 1, "data": rows})

    get_conditional_order = get_active_order

    def query_active_order(self, symbol=None, order_id=None, **k):
        if order_id:
            return self.said(self.old_order(self.shown_order(self.one(order_id))))
        return self.said([self.old_order(r) for r in self.open_ones(symbol=symbol)["list"]])

    query_conditional_order = query_active_order

    def cancel_active_order(self, symbol=None, order_id=None, order_link_id=None, stop_order_id=None, **k):
        return self.said({"order_id": self.cancel_one(symbol=symbol, orderId=order_id or stop_order_id, orderLinkId=order_link_id)["orderId"]})

    cancel_conditional_order = cancel_active_order

    def cancel_all_active_orders(self, symbol=None, **k):
        return self.said([r["orderId"] for r in self.cancel_every(symbol=symbol)["list"]])

    cancel_all_conditional_orders = cancel_all_active_orders

    def replace_active_order(self, symbol=None, order_id=None, p_r_qty=None, p_r_price=None, p_r_trigger_price=None, **k):
        return self.said({"order_id": self.amend(symbol=symbol, orderId=order_id, qty=p_r_qty, price=p_r_price, triggerPrice=p_r_trigger_price)["orderId"]})

    replace_conditional_order = replace_active_order

    def my_position(self, symbol=None, **k):
        def old(r):
            return {"user_id": 1, "symbol": r["symbol"], "side": r["side"] or "None", "size": float(r["size"]), "position_value": float(r["positionValue"]), "entry_price": float(r["avgPrice"]), "liq_price": 0, "leverage": float(r["leverage"]),
                    "unrealised_pnl": float(r["unrealisedPnl"]), "cum_realised_pnl": float(r["cumRealisedPnl"]), "take_profit": float(r["takeProfit"] or 0), "stop_loss": float(r["stopLoss"] or 0), "trailing_stop": float(r["trailingStop"] or 0),
                    "position_idx": r["positionIdx"], "mode": "BothSide" if r["positionIdx"] else "MergedSingle", "free_qty": float(r["size"]), "is_isolated": False}
        rows = [old(r) for r in self.position_rows(symbol=symbol)["list"]]
        if symbol and len(rows) == 1 and not rows[0]["position_idx"]:        # the buy side, then the sell side
            none = {**rows[0], "size": 0.0, "entry_price": 0.0, "position_value": 0.0, "unrealised_pnl": 0.0}
            rows = [{**none, "side": "Buy"}, {**rows[0], "side": "Sell"}] if rows[0]["side"] == "Sell" else [{**rows[0], "side": "Buy"}, {**none, "side": "Sell"}]
        return self.said(rows if symbol else [{"data": r, "is_valid": True} for r in rows])

    def set_leverage(self, symbol=None, buy_leverage=None, sell_leverage=None, leverage=None, **k):
        return self.said(self.set_leverage_to(symbol=symbol, buyLeverage=buy_leverage, sellLeverage=sell_leverage, leverage=leverage))

    def set_trading_stop(self, symbol=None, side=None, take_profit=None, stop_loss=None, trailing_stop=None, new_trailing_active=None, position_idx=0, **k):
        return self.said(self.protect(symbol=symbol, takeProfit=take_profit, stopLoss=stop_loss, trailingStop=trailing_stop, activePrice=new_trailing_active, positionIdx=position_idx))

    def position_mode_switch(self, symbol=None, coin=None, mode=None, **k):
        return self.said(self.switch_mode(mode={"BothSide": 3, "MergedSingle": 0}.get(mode, mode)))

    def cross_isolated_margin_switch(self, symbol=None, is_isolated=None, buy_leverage=None, sell_leverage=None, **k):
        return self.set_leverage(symbol, buy_leverage, sell_leverage)

    full_partial_position_tp_sl_switch = position_mode_switch

    def closed_profit_and_loss(self, symbol=None, limit=50, **k):
        return self.said({"current_page": 1, "data": [{"id": i, "symbol": r["symbol"], "side": r["side"], "qty": float(r["qty"]), "avg_entry_price": float(r["avgEntryPrice"]), "avg_exit_price": float(r["avgExitPrice"]), "closed_pnl": float(r["closedPnl"]),
                                                       "created_at": int(r["createdTime"]) // 1000} for i, r in enumerate(self.closed(symbol=symbol, limit=limit)["list"])]})

    def user_trade_records(self, symbol=None, **k):
        return self.said({"data": [{"order_id": r["orderId"], "symbol": r["symbol"], "side": r["side"], "exec_price": float(r["execPrice"]), "exec_qty": float(r["execQty"]), "exec_fee": 0, "trade_time_ms": int(r["execTime"])} for r in self.executions(symbol=symbol)["list"]]})

    def get_wallet_balance(self, coin=None, **k):
        rows = self.wallet(coin=coin)["list"][0]["coin"]
        if self.account.spot:
            return self.said({"balances": [{"coin": r["coin"], "coinId": r["coin"], "total": r["walletBalance"], "free": r["free"], "locked": r["locked"]} for r in rows]})
        return self.said({r["coin"]: {"equity": float(r["equity"]), "available_balance": float(r["free"]), "used_margin": float(r["totalPositionIM"]), "wallet_balance": float(r["walletBalance"]), "unrealised_pnl": float(r["unrealisedPnl"]),
                                      "realised_pnl": 0, "cum_realised_pnl": float(r["cumRealisedPnl"]), "order_margin": 0, "position_margin": float(r["totalPositionIM"])} for r in rows})

    def server_time(self, **k):
        self.ask()
        return self.said({}) | {"serverTime": self.ms()}

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: self.said({})


class Spot(Older):
    def place_active_order(self, symbol=None, side="Buy", type="MARKET", qty=None, price=None, timeInForce="GTC", **k):  # noqa: A002
        got = self.place("spot", symbol, side, "Limit" if "LIMIT" in str(type).upper() else "Market", qty, price, timeInForce, marketUnit=None)
        r = self.shown_order(self.account.orders[got["orderId"]])
        return self.said({"orderId": r["orderId"], "symbol": symbol, "status": r["orderStatus"].upper(), "executedQty": r["cumExecQty"], "origQty": r["qty"], "price": r["price"], "avgPrice": r["avgPrice"], "side": side.upper(), "type": type})

    def query_kline(self, symbol="BTCUSDT", interval="1h", limit=200, startTime=None, endTime=None, **k):
        minutes = {"m": 1, "h": 60, "d": "D", "w": "W"}.get(str(interval)[-1], 1)
        rows, seconds = self.rowsof(symbol, minutes if isinstance(minutes, str) else int(str(interval)[:-1]) * minutes, startTime, endTime, limit)
        return self.said([[int(t * 1000), show(o), show(h), show(lo), show(c), show(v), 0, show(v * c), 1, "0", "0"] for t, o, h, lo, c, v in rows.tolist()])

    def latest_information_for_symbol(self, symbol=None, **k):
        d = self.tickers(symbol=symbol)["list"][0]
        return self.said({"time": self.ms(), "symbol": symbol, "lastPrice": d["lastPrice"], "bestBidPrice": d["bid1Price"], "bestAskPrice": d["ask1Price"], "volume": d["volume24h"], "highPrice": d["highPrice24h"], "lowPrice": d["lowPrice24h"], "openPrice": d["prevPrice24h"]})

    def last_traded_price(self, symbol=None, **k):
        return self.said({"symbol": symbol, "price": show(self.m(symbol).price)})


PATHS = {path: name for path, name in V5.values()}


def rest(method, url, params=None, data=None):
    """an address of api.bybit.com: (status, answer), or None where it is another's"""
    found = re.match(r"https?://api(?:-testnet|-demo)?\.by(?:bit|tick)\.com/v5/([\w/-]+)/?(?:\?(.*))?$", url)
    if not found:
        return None
    asked = dict(q.split("=", 1) for q in (found[2] or "").split("&") if "=" in q)
    for more in (params, data):
        if isinstance(more, (str, bytes)):
            more = more.decode() if isinstance(more, bytes) else more
            try:
                more = json.loads(more)
            except ValueError:
                more = dict(q.split("=", 1) for q in more.split("&") if "=" in q)
        asked |= dict(more or {})
    b, name = Bybit(), PATHS.get(found[1].strip("/"), "empty")
    try:
        return 200, {"retCode": 0, "retMsg": "OK", "result": getattr(b, name)(**asked), "retExtInfo": {}, "time": b.ms()}
    except InvalidRequestError as e:
        return 200, {"retCode": e.status_code, "retMsg": e.message, "result": {}, "retExtInfo": {}, "time": b.ms()}


def modules(account: ex.Account, ask) -> dict:
    Core.account, Core.ask = account, staticmethod(ask)
    out = {}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)

    errors = {**{n: type(n, (Exception,), {}) for n in ("InvalidChannelTypeError", "TopicMismatchError")}, "InvalidRequestError": InvalidRequestError, "FailedRequestError": FailedRequestError, "UnauthorizedExceptionError": UnauthorizedExceptionError}
    module("pybit", HTTP=Older, WebSocket=WebSocket, VERSION="5.8.0", **errors)
    module("pybit.exceptions", **errors)
    module("pybit.unified_trading", HTTP=HTTP, WebSocket=WebSocket, WebSocketTrading=WebSocket)
    for name in ("usdt_perpetual", "inverse_perpetual", "inverse_futures", "usdc_perpetual", "usdc_options", "contract", "unified_margin"):
        module("pybit." + name, HTTP=Older, WebSocket=WebSocket)
    module("pybit.spot", HTTP=Spot, WebSocket=WebSocket)
    return out
