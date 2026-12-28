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
"""coin_names.py: three exchanges with a small client each, on the account of exchange.py: BitMEX (bitmex, bitmex_websocket), KuCoin (kucoin.client of
both packages) and Kraken (krakenex, pykrakenapi), and their addresses asked by the program itself.

[INVERSE] A contract of BitMEX's XBTUSD is one dollar of bitcoin, as are the sizes of its positions and orders; its money is counted in satoshis. The contracts on
other coins are counted the same way.
[PAIRS] Kraken's pairs and coins go by all their names: XXBTZUSD, XBTUSD, BTC/USD."""
from __future__ import annotations

import collections
import datetime
import json
import re
import time
import types
import urllib.parse

import pandas as pd

from . import binance_names, exchange as ex
from .bybit_names import number, show

UTC = datetime.timezone.utc


class Coins(binance_names.Core):
    """what the three have in common"""

    def rows_of(self, symbol, seconds, count=None, since=None, until=None) -> list:
        m = self.m(symbol)
        self.count(m, seconds)
        self.ask((symbol, seconds, str(since), count))
        return m.candles(seconds, count, since, until).tolist()

    def send(self, symbol, way, kind, size, spot=False, **more):
        if not spot:
            self.futures()
        return self.account.order(self.name(symbol), way, size, kind, **more)


# ---------------------------------------------------------------- BitMEX
def bitmex_time(value) -> float | None:
    if value in (None, ""):
        return None
    return pd.Timestamp(value).tz_localize("UTC").timestamp() if pd.Timestamp(value).tz is None else pd.Timestamp(value).timestamp()


class Bitmex(Coins):
    TEXT = True         # the addresses give times as text, the client as datetime

    def stamp(self, t):
        d = datetime.datetime.fromtimestamp(t, UTC)
        return d.strftime("%Y-%m-%dT%H:%M:%S.000Z") if self.TEXT else d

    @staticmethod
    def inverse(symbol) -> bool:
        return str(symbol).upper().endswith("USD") or bool(re.search(r"[A-Z]\d\d$", str(symbol)))

    def bucketed(self, binSize="1m", symbol="XBTUSD", count=100, reverse=False, startTime=None, endTime=None, partial=False, **k):
        seconds = {"1m": 60, "5m": 300, "1h": 3600, "1d": 86400}.get(str(binSize), 60)
        reverse, partial, n = str(reverse).lower() == "true", str(partial).lower() == "true", min(int(count or 100), 1000)
        since, until = bitmex_time(startTime), bitmex_time(endTime)
        rows = self.rows_of(symbol, seconds, None if since else n + 1, since - seconds if since else None, until)
        if not partial:
            rows = [r for r in rows if r[0] + seconds <= self.account.now]
        rows = rows[-n:] if reverse or not since else rows[:n]
        out = [{"timestamp": self.stamp(t + seconds), "symbol": symbol, "open": o, "high": h, "low": lo, "close": c, "trades": int(v), "volume": int(v * c), "vwap": (h + lo + c) / 3, "lastSize": 100, "turnover": int(v * 1e8), "homeNotional": v,
                "foreignNotional": v * c} for t, o, h, lo, c, v in rows]
        return out[::-1] if reverse else out

    def instrument(self, symbol="XBTUSD", **k):
        out = []
        for s in [symbol] if symbol else ["XBTUSD", "ETHUSD"]:
            m = self.m(s)
            self.count(m, 60)
            p, d = m.price, self.day_ticker(s)
            out.append({"symbol": s, "state": "Open", "lastPrice": p, "markPrice": p, "midPrice": p, "bidPrice": p - m.tick / 2, "askPrice": p + m.tick / 2, "indicativeSettlePrice": p, "fairPrice": p, "tickSize": 0.5 if p > 5000 else m.tick, "lotSize": 100,
                        "tickLog": 1, "fundingRate": 0.0001, "indicativeFundingRate": 0.0001, "openInterest": 1000000, "volume24h": int(float(d["quoteVolume"])), "prevPrice24h": float(d["openPrice"]), "highPrice": float(d["highPrice"]),
                        "lowPrice": float(d["lowPrice"]), "multiplier": -100000000, "isInverse": self.inverse(s), "timestamp": self.stamp(self.account.now), "impactBidPrice": p, "impactAskPrice": p, "lastTickDirection": "ZeroPlusTick"})
        self.ask(("instrument", symbol))
        return out

    def quote(self, symbol="XBTUSD", **k):
        r = self.instrument(symbol)[0]
        return [{"timestamp": r["timestamp"], "symbol": symbol, "bidSize": 100000, "bidPrice": r["bidPrice"], "askPrice": r["askPrice"], "askSize": 100000}]

    def l2(self, symbol="XBTUSD", depth=25, **k):
        d = self.depth(symbol, int(depth or 25))
        return [{"symbol": symbol, "id": i, "side": side, "size": 100000, "price": float(p)} for side, rows in (("Sell", d["asks"][::-1]), ("Buy", d["bids"])) for i, (p, _) in enumerate(rows)]

    def tape(self, symbol="XBTUSD", count=100, **k):
        return [{"timestamp": self.stamp(r["time"] / 1000), "symbol": symbol, "side": "Sell" if r["m"] else "Buy", "size": 100, "price": float(r["price"]), "trdMatchID": str(r["id"])} for r in self.recent_trades(symbol, int(count or 100))[::-1]]

    def funding_of(self, symbol="XBTUSD", count=100, **k):
        last = self.account.now // 28800 * 28800
        return [{"timestamp": self.stamp(last - 28800 * i), "symbol": symbol, "fundingInterval": "2000-01-01T08:00:00.000Z", "fundingRate": 0.0001, "fundingRateDaily": 0.0003} for i in range(int(count or 100))]

    def contracts(self, symbol, coins, price) -> int | float:
        n = coins * price if self.inverse(symbol) else coins
        return int(round(n)) if self.inverse(symbol) else round(n, 8)

    def new(self, symbol="XBTUSD", side=None, orderQty=None, price=None, stopPx=None, pegOffsetValue=None, ordType=None, execInst="", clOrdID="", simpleOrderQty=None, timeInForce=None, **k):
        """[INVERSE]"""
        qty = number(orderQty) or number(simpleOrderQty) or 0.0
        way = {"buy": 1, "sell": -1}.get(str(side or "").lower()) or (-1 if qty < 0 else 1)
        price, stop, m, inst = number(price), number(stopPx), self.m(symbol), str(execInst or "")
        kind = str(ordType or ("Limit" if price and not stop else "StopLimit" if price and stop else "Stop" if stop else "Market"))
        have = self.account.held(m)
        close = "Close" in inst
        if close and not qty:
            if not have:
                raise ex.Refused("reduce", "no position to close")
            way = -1 if have > 0 else 1
        size = None if close and not qty else abs(qty) / ((price or stop or m.price) if self.inverse(symbol) else 1.0)
        if not close and size and have * way < 0 and abs(abs(qty) - self.contracts(symbol, abs(have), self.average(m))) < 1:
            size = abs(have)        # as many contracts as were opened close all of it
        if number(pegOffsetValue):
            return self.send(symbol, way, "trail", size, trail=abs(float(pegOffsetValue)), reduce=close or "ReduceOnly" in inst, whole=close and not qty, tag=str(clOrdID or ""), note={"type": kind, "qty": abs(qty)})
        word = {"Market": "market", "Limit": "limit", "Stop": "stop", "StopLimit": "stop_limit", "MarketIfTouched": "target", "LimitIfTouched": "target_limit"}.get(kind, "limit")
        return self.send(symbol, way, word, size, price=price if "limit" in word else None, stop=stop if word not in ("market", "limit") else None, reduce=(close and bool(qty)) or "ReduceOnly" in inst, whole=close and not qty,
                         post="ParticipateDoNotInitiate" in inst, tif={"ImmediateOrCancel": "ioc", "FillOrKill": "fok"}.get(str(timeInForce), "gtc") if word == "limit" else "gtc", tag=str(clOrdID or ""), note={"type": kind, "qty": abs(qty), "inst": inst})

    def average(self, m) -> float:
        return next((p.average for p in self.account.positions.values() if p.market is m and p.quantity), m.price)

    def shown_one(self, o) -> dict:
        qty = o.note.get("qty") or self.contracts(o.name, o.quantity or o.filled, o.average or o.price or o.stop or o.market.price)
        done = qty if o.status == "filled" else 0
        return {"orderID": o.id, "clOrdID": o.tag, "symbol": o.name, "side": "Buy" if o.side > 0 else "Sell", "orderQty": qty, "price": o.price, "stopPx": o.stop, "ordType": o.note.get("type") or "Market", "execInst": o.note.get("inst") or "",
                "ordStatus": {"new": "New", "held": "New", "filled": "Filled", "canceled": "Canceled", "expired": "Canceled", "rejected": "Rejected"}[o.status], "leavesQty": qty - done if o.open else 0, "cumQty": done, "avgPx": o.average or None,
                "timestamp": self.stamp(o.updated), "transactTime": self.stamp(o.created), "timeInForce": "GoodTillCancel", "currency": "USD", "settlCurrency": "XBt", "workingIndicator": o.open, "text": "", "ordRejReason": "", "triggered": ""}

    def new_one(self, **k):
        try:
            return self.shown_one(self.new(**k))
        except ex.Refused as e:
            raise Refusal(400, {"balance": "Account has insufficient Available Balance"}.get(e.args[0], str(e.args[-1]))) from None

    def new_many(self, orders=(), **k):
        return [self.new_one(**q) for q in (json.loads(orders) if isinstance(orders, str) else orders)]

    def orders(self, symbol=None, filter=None, reverse=False, count=100, **k):      # noqa: A002
        want = json.loads(filter) if isinstance(filter, str) else filter or {}
        self.ask(("orders", symbol))
        rows = [o for o in self.account.orders.values() if (not symbol or o.name == symbol) and (not want.get("open") or o.open) and ("orderID" not in want or o.id in want["orderID"])]
        rows = [self.shown_one(o) for o in rows]
        rows = [r for r in rows if all(r[key] == v for key, v in want.items() if key in ("symbol", "ordStatus", "side", "ordType"))]
        return rows[::-1][:int(count or 100)] if str(reverse).lower() == "true" else rows[:int(count or 100)]

    def cancel_some(self, orderID=None, clOrdID=None, **k):
        ids = json.loads(orderID) if isinstance(orderID, str) and orderID.startswith("[") else [orderID] if isinstance(orderID, str) else orderID or []
        rows = [o for o in self.account.orders.values() if o.id in ids or clOrdID and o.tag == clOrdID]
        for o in rows:
            self.account.cancel(o.id)
        return [self.shown_one(o) for o in rows]

    def cancel_every(self, symbol=None, filter=None, **k):      # noqa: A002
        rows = [o for o in list(self.account.waiting.values()) if not symbol or o.name == symbol]
        for o in rows:
            self.account.cancel(o.id)
        return [self.shown_one(o) for o in rows]

    def amend(self, orderID=None, origClOrdID=None, orderQty=None, price=None, stopPx=None, **k):
        o = next((o for o in self.account.waiting.values() if o.id == orderID or origClOrdID and o.tag == origClOrdID), None)
        if o is None:
            raise Refusal(400, "Invalid ordStatus")
        o.price, o.stop = number(price) or o.price, number(stopPx) or o.stop
        if number(orderQty):
            o.quantity, o.note["qty"] = abs(float(orderQty)) / ((o.price or o.stop) if self.inverse(o.name) else 1.0), abs(float(orderQty))
        return self.shown_one(o)

    def position(self, filter=None, symbol=None, **k):      # noqa: A002
        self.futures()
        want = (json.loads(filter) if isinstance(filter, str) else filter or {}).get("symbol") or symbol
        self.ask(("position", want))
        out = []
        for p in self.account.positions.values():
            if want and p.name != want or not p.quantity and not want:
                continue
            px, gain = p.market.price, self.account.profit(p) if p.quantity else 0.0
            n = self.contracts(p.name, p.quantity, p.average)
            out.append({"symbol": p.name, "currentQty": n, "avgEntryPrice": p.average if n else None, "avgCostPrice": p.average if n else None, "isOpen": bool(n), "markPrice": px, "lastPrice": px, "leverage": self.account.leverage, "crossMargin": False,
                        "liquidationPrice": None, "unrealisedPnl": int(gain / px * 1e8), "unrealisedPnlPcnt": gain / (abs(p.quantity) * p.average) if n else 0.0, "unrealisedRoePcnt": gain / (abs(p.quantity) * p.average) * self.account.leverage if n else 0.0,
                        "realisedPnl": 0, "simpleQty": p.quantity, "account": 1, "currency": "XBt", "breakEvenPrice": p.average, "openOrderBuyQty": 0, "openOrderSellQty": 0, "maintMargin": 0, "openingQty": 0, "timestamp": self.stamp(self.account.now)})
        return out

    def lever(self, symbol="XBTUSD", leverage=None, **k):
        self.futures()
        if number(leverage):
            self.account.leverage = max(min(float(leverage), 100.0), 1.0)
        return {"symbol": symbol, "leverage": self.account.leverage}

    def margin(self, currency="XBt", **k):
        self.ask("margin")
        a, px = self.account, self.m("XBTUSD").price
        coin = lambda x: int(x / px * 1e8)      # noqa: E731
        return {"account": 1, "currency": "XBt", "amount": coin(a.cash), "walletBalance": coin(a.cash), "marginBalance": coin(a.equity()), "availableMargin": coin(max(a.free(), 0.0)), "excessMargin": coin(max(a.free(), 0.0)), "withdrawableMargin": coin(max(a.free(), 0.0)),
                "unrealisedPnl": coin(a.equity() - a.cash), "realisedPnl": coin(a.cash - a.first), "initMargin": coin(a.bound()), "maintMargin": 0, "marginLeverage": 0.0, "marginUsedPcnt": a.bound() / max(a.equity(), 1e-9)}

    def executions(self, symbol=None, count=100, **k):
        return [{"execID": o.id, "orderID": o.id, "symbol": o.name, "side": "Buy" if q > 0 else "Sell", "lastQty": abs(self.contracts(o.name, q, px)), "lastPx": px, "execType": "Trade", "ordType": o.note.get("type"), "ordStatus": "Filled", "price": px,
                 "timestamp": self.stamp(t), "transactTime": self.stamp(t), "execComm": 0} for o, t, q, px, _ in self.account.fills[-int(count or 100):] if not symbol or o.name == symbol]

    def fine(self, *a, **k):
        return []


class Refusal(Exception):
    """an answer above 299"""

    def __init__(self, code, text):
        self.status_code, self.text = code, text
        self.swagger_result = {"error": {"message": text, "name": "HTTPError"}}
        super().__init__(f"{code} {text}")


BITMEX = {"Trade_getBucketed": "bucketed", "Trade_get": "tape", "Instrument_get": "instrument", "Instrument_getActive": "instrument", "Quote_get": "quote", "OrderBook_getL2": "l2", "Funding_get": "funding_of", "Order_new": "new_one", "Order_newBulk": "new_many",
          "Order_getOrders": "orders", "Order_cancel": "cancel_some", "Order_cancelAll": "cancel_every", "Order_amend": "amend", "Position_get": "position", "Position_updateLeverage": "lever", "User_getMargin": "margin", "User_getWallet": "margin",
          "Execution_get": "executions", "Execution_getTradeHistory": "executions"}
BITMEX_PATHS = {("GET", "trade/bucketed"): "bucketed", ("GET", "trade"): "tape", ("GET", "instrument"): "instrument", ("GET", "instrument/active"): "instrument", ("GET", "quote"): "quote", ("GET", "orderBook/L2"): "l2", ("GET", "funding"): "funding_of",
                ("POST", "order"): "new_one", ("POST", "order/bulk"): "new_many", ("GET", "order"): "orders", ("DELETE", "order"): "cancel_some", ("DELETE", "order/all"): "cancel_every", ("PUT", "order"): "amend", ("GET", "position"): "position",
                ("POST", "position/leverage"): "lever", ("GET", "user/margin"): "margin", ("GET", "user/wallet"): "margin", ("GET", "execution/tradeHistory"): "executions", ("GET", "execution"): "executions"}


class BitmexClient:
    """bitmex.bitmex(...): client.Order.Order_new(...).result()"""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, group):
        if group.startswith("__"):
            raise AttributeError(group)

        def way(name):
            def call(*a, **k):
                b = Bitmex()
                b.TEXT = False
                said = getattr(b, BITMEX.get(name, "fine"))(*a, **k)
                seen = types.SimpleNamespace(status_code=200, headers={"X-RateLimit-Remaining": "60", "X-RateLimit-Limit": "60", "X-RateLimit-Reset": "0"}, text="")
                return types.SimpleNamespace(result=lambda *a, **k: (said, seen), response=lambda *a, **k: types.SimpleNamespace(result=said, incoming_response=seen))
            return call
        return type(group, (), {"__getattr__": lambda self, name: way(name)})()


class BitmexSocket:
    """bitmex_websocket.BitMEXWebsocket: a table for each question"""

    def __init__(self, endpoint="", symbol="XBTUSD", api_key=None, api_secret=None, *a, **k):
        self.symbol, self.b, self.exited, self.config = symbol, Bitmex(), False, {}
        self.ws = types.SimpleNamespace(sock=types.SimpleNamespace(connected=True), close=self.exit)

    @property
    def data(self):
        b, s = self.b, self.symbol
        return {"instrument": b.instrument(s), "quote": b.quote(s), "trade": b.tape(s, 50), "margin": [b.margin()], "position": b.position(symbol=s), "order": self.open_orders(""), "orderBookL2": b.l2(s), "orderBookL2_25": b.l2(s), "orderBook10": b.quote(s)}

    def get_instrument(self, *a):
        return self.b.instrument(self.symbol)[0]

    def get_ticker(self, *a):
        r = self.get_instrument()
        return {"last": r["lastPrice"], "buy": r["bidPrice"], "sell": r["askPrice"], "mid": r["midPrice"]}

    def funds(self):
        return self.b.margin()

    def positions(self):
        return self.b.position(symbol=self.symbol)

    def position(self, *a):
        return next(iter(self.positions()), {"avgCostPrice": 0, "avgEntryPrice": 0, "currentQty": 0, "symbol": self.symbol})

    def market_depth(self, *a):
        return self.b.l2(self.symbol)

    def recent_trades(self, *a):
        return self.b.tape(self.symbol, 50)

    def open_orders(self, clOrdIDPrefix="", *a):
        return [o for o in self.b.orders(self.symbol, {"open": True}) if o["clOrdID"].startswith(clOrdIDPrefix or "")]

    def exit(self, *a):
        self.exited = True


class BitmexFeed:
    """www.bitmex.com/realtime"""

    def __init__(self, url=""):
        self.b, self.subs, self.ready, self.last = Bitmex(), [], collections.deque(), {}
        self.hear({"op": "subscribe", "args": dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)).get("subscribe", "").split(",")})

    def wait(self) -> float:
        return max(60.0 - self.b.account.now % 60.0, 0.01)

    def hear(self, message):
        try:
            q = json.loads(message) if isinstance(message, (str, bytes)) else message
        except ValueError:
            return None
        if q.get("op") == "subscribe":
            for s in [q["args"]] if isinstance(q.get("args"), str) else q.get("args") or ():
                if s and s not in self.subs:
                    self.subs.append(s)
                    self.last[s] = self.b.account.now
                    self.ready.append({"success": True, "subscribe": s, "request": q})
        return None

    def step(self) -> None:
        for s in list(self.subs):
            table, _, symbol = str(s).partition(":")
            symbol, b = symbol or "XBTUSD", self.b
            if table.startswith("tradeBin"):
                rows = [r for r in b.bucketed(table[8:], symbol, 20) if bitmex_time(r["timestamp"]) > self.last[s]]
                self.last[s] = b.account.now
            else:
                rows = {"trade": lambda: b.tape(symbol, 1), "quote": lambda: b.quote(symbol), "instrument": lambda: b.instrument(symbol), "orderBookL2_25": lambda: b.l2(symbol), "orderBookL2": lambda: b.l2(symbol), "position": b.position,
                        "margin": lambda: [b.margin()], "order": lambda: b.orders(symbol, {"open": True}),
                        "orderBook10": lambda: [{"symbol": symbol, "timestamp": b.stamp(b.account.now), **{k: [[float(p), 1000] for p, _ in v] for k, v in b.depth(symbol, 10).items() if k in ("bids", "asks")}}]}.get(table, list)()
            if rows:
                self.ready.append({"table": table, "action": "insert" if table.startswith("trade") else "partial", "data": rows})


# ---------------------------------------------------------------- KuCoin
KUCOIN_FRAMES = {"1min": 60, "3min": 180, "5min": 300, "15min": 900, "30min": 1800, "1hour": 3600, "2hour": 7200, "4hour": 14400, "6hour": 21600, "8hour": 28800, "12hour": 43200, "1day": 86400, "1week": 604800}


class Kucoin(Coins):
    """both packages' classes in one: Market, Trade, User of kucoin-python, Client of python-kucoin"""
    SIDE_BUY, SIDE_SELL, ORDER_LIMIT, ORDER_MARKET, TIMEINFORCE_GOOD_TILL_CANCELLED = "buy", "sell", "limit", "market", "GTC"

    def __init__(self, *a, **k):
        pass

    def get_kline(self, symbol, kline_type="1min", start=None, end=None, **k):
        seconds = KUCOIN_FRAMES.get(kline_type, 60)
        since, until = number(k.get("startAt", start)), number(k.get("endAt", end))
        rows = self.rows_of(symbol, seconds, None if since else 100, since, until)[-1500:]
        return [[str(int(t)), show(o), show(c), show(h), show(lo), show(v), show(v * c)] for t, o, h, lo, c, v in rows][::-1]

    get_kline_data = get_kline

    def get_ticker(self, symbol="BTC-USDT", **k):
        d = self.book_ticker(symbol)
        p = show(self.m(symbol).price)
        return {"time": self.ms(), "sequence": "1", "price": p, "size": "0.1", "bestBid": show(d["bidPrice"]), "bestBidSize": "10", "bestAsk": show(d["askPrice"]), "bestAskSize": "10"}

    def get_24h_stats(self, symbol, **k):
        d = self.day_ticker(symbol)
        return {"symbol": symbol, "buy": show(d["bidPrice"]), "sell": show(d["askPrice"]), "changeRate": show(float(d["priceChangePercent"]) / 100), "changePrice": show(d["priceChange"]), "high": show(d["highPrice"]), "low": show(d["lowPrice"]),
                "vol": show(d["volume"]), "volValue": show(d["quoteVolume"]), "last": show(d["lastPrice"]), "averagePrice": show(d["lastPrice"]), "time": self.ms()}

    get_24hr_stats = get_24h_stats

    def names(self) -> list:
        return [s[:-4] + "-USDT" for s in self.all()]

    def get_all_tickers(self, **k):
        return {"time": self.ms(), "ticker": [self.get_24h_stats(s) | {"symbolName": s} for s in self.names()]}

    get_all_ticker = get_all_tickers

    def get_symbol_list(self, *a, **k):
        return [{"symbol": s, "name": s, "baseCurrency": s[:-5], "quoteCurrency": "USDT", "baseMinSize": "0.00001", "quoteMinSize": "0.01", "baseMaxSize": "10000", "quoteMaxSize": "99999999", "baseIncrement": "0.00000001", "quoteIncrement": "0.000001",
                 "priceIncrement": "0.000001", "minFunds": "0.1", "isMarginEnabled": True, "enableTrading": True} for s in self.names()]

    get_symbols = get_symbol_list

    def get_server_timestamp(self):
        return self.ms()

    get_timestamp = get_server_timestamp

    def get_part_order(self, pieces=20, symbol="BTC-USDT", **k):
        d = self.depth(symbol, 20)
        return {"time": self.ms(), "sequence": "1", "bids": [[show(p), show(q)] for p, q in d["bids"]], "asks": [[show(p), show(q)] for p, q in d["asks"]]}

    def get_order_book(self, symbol="BTC-USDT", **k):
        return self.get_part_order(20, symbol)

    # ---- orders
    def go(self, symbol, side, kind, size, funds=None, price=None, stop=None, spot=True, **more):
        way = 1 if str(side).lower() == "buy" else -1
        try:
            o = self.send(symbol, way, kind, number(size), spot, money=number(funds), price=number(price), stop=number(stop), **more)
        except ex.Refused as e:
            raise KucoinError({"balance": "Balance insufficient!"}.get(e.args[0], str(e.args[-1]))) from None
        return {"orderId": o.id}

    def create_market_order(self, symbol, side, clientOid="", *a, size=None, funds=None, **k):
        return self.go(symbol, side, "market", size, funds, tag=str(k.get("client_oid") or clientOid or ""))

    def create_limit_order(self, symbol, side, size, price, clientOid="", *a, **k):
        if type(self).__name__ == "Client":         # python-kucoin names the price first
            size, price = k.pop("size", price), k.pop("price", size)
        return self.go(symbol, side, "limit", size, None, price, post=bool(k.get("postOnly") or k.get("post_only")), tag=str(clientOid or ""))

    def create_stop_order(self, symbol, side, size, price, stopPrice, clientOid="", *a, **k):
        way = 1 if str(side).lower() == "buy" else -1
        kind = "stop" if (float(stopPrice) > self.m(symbol).price) == (way > 0) else "target"
        return self.go(symbol, side, kind + "_limit", size, None, price, stopPrice)

    create_limit_stop_order = create_stop_order

    def details(self, o) -> dict:
        return {"id": o.id, "symbol": o.name, "opType": "DEAL", "type": "limit" if o.price else "market", "side": "buy" if o.side > 0 else "sell", "price": show(o.price or 0), "size": show(o.quantity), "funds": "0", "dealFunds": show(o.filled * o.average),
                "dealSize": show(o.filled), "fee": "0", "feeCurrency": "USDT", "stp": "", "stop": "", "stopPrice": show(o.stop or 0), "timeInForce": "GTC", "postOnly": False, "clientOid": o.tag, "isActive": o.open, "cancelExist": o.status == "canceled",
                "createdAt": int(o.created * 1000), "tradeType": "TRADE"}

    def get_order_details(self, orderId, **k):
        o = self.account.orders.get(str(orderId))
        if o is None:
            raise KucoinError("order not exist")
        return self.details(o)

    get_order = get_order_details

    def get_order_list(self, status=None, symbol=None, **k):
        self.ask(("orders", symbol))
        rows = [self.details(o) for o in self.account.orders.values() if (status is None or o.open == (status == "active")) and (not symbol or o.name == self.name(symbol))]
        return {"currentPage": 1, "pageSize": 50, "totalNum": len(rows), "totalPage": 1, "items": rows[::-1][:50]}

    get_orders = get_order_list

    def cancel_order(self, orderId, **k):
        self.account.cancel(orderId)
        return {"cancelledOrderIds": [orderId]}

    def cancel_all_orders(self, *a, **k):
        ids = list(self.account.waiting)
        for i in ids:
            self.account.cancel(i)
        return {"cancelledOrderIds": ids}

    # ---- money
    def get_account_list(self, currency=None, account_type=None, **k):
        self.ask("accounts")
        rows = [{"id": c, "currency": c, "type": account_type or "trade", "balance": show(f + held), "available": show(f), "holds": show(held)} for c, (f, held) in self.purse().items()]
        rows = [{**r, "currency": r["currency"].split("-")[0], "id": r["currency"]} for r in rows]
        if currency and all(r["currency"] != currency for r in rows):
            rows = [{"id": currency, "currency": currency, "type": account_type or "trade", "balance": "0", "available": "0", "holds": "0"}]
        return [r for r in rows if not currency or r["currency"] == currency]

    def get_accounts(self, *a, **k):
        return self.get_account_list()

    def get_account(self, accountId="USDT", **k):
        return next((r for r in self.get_account_list() if r["id"] == accountId), {"currency": accountId, "balance": "0", "available": "0", "holds": "0"})

    def __getattr__(self, name):
        if name.startswith("__") or not re.match("(get|set|create|cancel|place|transfer|inner|flex|ping)", name):
            raise AttributeError(name)
        return lambda *a, **k: {}

    @staticmethod
    def name(symbol) -> str:
        return str(symbol).upper()


class KucoinFutures(Kucoin):
    """kucoin_futures.client: sizes in contracts"""
    LOT = {"XBT": 0.001, "BTC": 0.001, "ETH": 0.01, "SOL": 0.1, "LTC": 0.1, "LINK": 0.1, "AVAX": 0.1, "BNB": 0.01, "BCH": 0.01, "DOT": 1.0, "XRP": 10.0, "ADA": 10.0, "DOGE": 100.0}

    @staticmethod
    def name(symbol) -> str:
        return re.sub("M$", "", str(symbol).upper().replace("-", ""))

    def lot(self, symbol) -> float:
        return 1.0 / self.m(symbol).price if str(symbol).upper().endswith("USDM") else next((v for k, v in self.LOT.items() if str(symbol).upper().startswith(k)), 1.0)

    def get_kline_data(self, symbol, granularity=1, begin_t=None, end_t=None, **k):
        at = [x / 1000 if x and x > 1e11 else x for x in (number(begin_t), number(end_t))]
        return [[int(t * 1000), o, h, lo, c, v] for t, o, h, lo, c, v in self.rows_of(symbol, int(granularity) * 60, None if at[0] else 200, *at)[:500]]

    def put(self, symbol, side, kind, size, price=None, level=None, clientOid="", reduceOnly=False, closeOrder=False, **k):
        if number(level):
            up = float(level) > self.m(symbol).price
            kind = ("stop" if up == (str(side).lower() == "buy") else "target") + ("_limit" if kind == "limit" else "")
        n = None if closeOrder else float(size or 0) * self.lot(symbol)
        return self.go(symbol, side, kind, n, None, price if "limit" in kind else None, level, False, reduce=str(reduceOnly).lower() == "true", whole=bool(closeOrder), tag=str(clientOid or ""), note={"asked": symbol, "size": number(size)})

    def create_market_order(self, symbol, side, lever=None, clientOid="", postOnly=False, **k):
        return self.put(symbol, side, "market", k.pop("size", None), None, k.pop("stopPrice", None), clientOid, **k)

    def create_limit_order(self, symbol, side, lever=None, size=None, price=None, clientOid="", postOnly=False, **k):
        return self.put(symbol, side, "limit", size, price, k.pop("stopPrice", None), clientOid, **k)

    def create_stop_order(self, symbol, side, leverage=None, size=None, stopPrice=None, price=None, **k):
        return self.put(symbol, side, "limit" if number(price) else "market", size, price, stopPrice, **k)

    def details(self, o) -> dict:
        out = super().details(o)
        n = o.note.get("size") or 0
        return out | {"symbol": o.note.get("asked", o.name), "size": n, "dealSize": n if o.status == "filled" else 0, "filledSize": n if o.status == "filled" else 0, "status": "open" if o.open else "done", "reduceOnly": o.reduce}

    get_order_details = Kucoin.get_order_details

    def get_all_position(self, *a, **k):
        self.futures()
        self.ask("positions")
        return [self.get_position_details(next((o.note["asked"] for o in self.account.orders.values() if o.market is p.market and "asked" in o.note), p.name)) for p in self.account.positions.values() if p.quantity]

    def get_position_details(self, symbol, **k):
        self.futures()
        m = self.m(symbol)
        self.ask(("position", symbol))
        p = next((p for p in self.account.positions.values() if p.market is m and p.quantity), None)
        gain = self.account.profit(p) if p else 0.0
        return {"symbol": symbol, "isOpen": p is not None, "currentQty": round(p.quantity / self.lot(symbol)) if p else 0, "avgEntryPrice": p.average if p else 0, "markPrice": m.price, "unrealisedPnl": gain, "realLeverage": self.account.leverage,
                "unrealisedPnlPcnt": gain / (abs(p.quantity) * p.average) if p else 0, "currentCost": p.quantity * p.average if p else 0, "liquidationPrice": 0, "openingTimestamp": int(p.since * 1000) if p else 0, "settleCurrency": "USDT"}

    def get_account_overview(self, currency="USDT", **k):
        self.futures()
        self.ask("overview")
        a = self.account
        return {"accountEquity": a.equity(), "unrealisedPNL": a.equity() - a.cash, "marginBalance": a.cash, "positionMargin": a.bound(), "orderMargin": 0, "frozenFunds": 0, "availableBalance": max(a.free(), 0.0), "currency": currency}

    def get_contracts_list(self, *a, **k):
        coins = {("XBT" if s.startswith("BTC") else s[:-4]): s for s in self.all()}
        return [{"symbol": c + "USDTM", "baseCurrency": c, "quoteCurrency": "USDT", "multiplier": self.LOT[c], "lotSize": 1, "tickSize": self.m(s).tick, "status": "Open", "maxLeverage": 100, "markPrice": self.m(s).price} for c, s in coins.items() if c in self.LOT]

    def get_open_order_details(self, symbol, **k):
        rows = [o for o in self.account.waiting.values() if o.name == self.name(symbol)]
        return {"openOrderBuySize": sum(o.side > 0 for o in rows), "openOrderSellSize": sum(o.side < 0 for o in rows)}


class KucoinError(Exception):
    def __init__(self, message=""):
        self.code, self.message = "200004", message
        super().__init__(message)


KUCOIN_PATHS = {"market/candles": lambda k, q: k.get_kline(q.get("symbol"), q.get("type", "1min"), q.get("startAt"), q.get("endAt")), "market/orderbook/level1": lambda k, q: k.get_ticker(q.get("symbol")), "market/stats": lambda k, q: k.get_24h_stats(q.get("symbol")),
                "market/allTickers": lambda k, q: k.get_all_tickers(), "symbols": lambda k, q: k.get_symbol_list(), "timestamp": lambda k, q: k.ms(), "accounts": lambda k, q: k.get_account_list(q.get("currency"), q.get("type"))}


# ---------------------------------------------------------------- Kraken
KRAKEN_COINS = {"XXBT": "BTC", "XBT": "BTC", "XETH": "ETH", "XXRP": "XRP", "XLTC": "LTC", "XXDG": "DOGE", "XDG": "DOGE", "XBT.F": "BTC"}


class Kraken(Coins):
    TAKEN = {"BTC": "XXBTZUSD", "ETH": "XETHZUSD", "XRP": "XXRPZUSD", "LTC": "XLTCZUSD"}

    @staticmethod
    def name(symbol) -> str:
        """[PAIRS]"""
        s = str(symbol).upper().replace("/", "").replace("-", "")
        s = re.sub(r"^(X[A-Z]{3})Z([A-Z]{3})$", r"\1\2", s)
        found = re.match(r"(.+?)(USDT|USDC|USD|EUR|GBP|CAD|JPY|AUD|CHF|XBT|ETH)$", s)
        base, quote = (found[1], found[2]) if found else (s, "USD")
        base = KRAKEN_COINS.get(base, base[1:] if re.fullmatch(r"X[A-Z]{3}", base) else base)
        return f"{base}-{'USD' if quote in ('EUR', 'GBP', 'CAD', 'JPY', 'AUD', 'CHF') and base + 'USD' in ex.COINS else quote}"

    def named(self, pair) -> str:
        """the name an answer goes by"""
        coin = self.name(pair).split("-")[0]
        return self.TAKEN.get(coin, str(pair).replace("/", "")) if str(pair).upper().replace("/", "").endswith("USD") else str(pair)

    def public(self, method, data=None) -> dict:
        q = dict(data or {})
        pairs = [p for p in str(q.get("pair") or "").split(",") if p]
        if method == "OHLC":
            seconds, since = int(q.get("interval") or 1) * 60, number(q.get("since"))
            rows = self.rows_of(pairs[0], seconds, 720, since if since and since < 1e11 else None)
            return {self.named(pairs[0]): [[int(t), show(o), show(h), show(lo), show(c), show((h + lo + c) / 3), show(v), int(v)] for t, o, h, lo, c, v in rows], "last": int(rows[-2][0]) if len(rows) > 1 else 0}
        if method == "Ticker":
            out = {}
            for p in pairs or [c + "USD" for c in ("XBT", "ETH", "SOL", "XRP", "LTC")]:
                d = self.day_ticker(p)
                last, v = show(d["lastPrice"]), show(d["volume"])
                out[self.named(p)] = {"a": [show(d["askPrice"]), "1", "1.000"], "b": [show(d["bidPrice"]), "1", "1.000"], "c": [last, "0.1"], "v": [v, v], "p": [last, last], "t": [100, 1000], "l": [show(d["lowPrice"])] * 2, "h": [show(d["highPrice"])] * 2,
                                      "o": show(d["openPrice"])}
            return out
        if method == "Depth":
            d, now = self.depth(pairs[0], int(q.get("count") or 100)), int(self.account.now)
            return {self.named(pairs[0]): {k: [[show(p), show(v), now] for p, v in d[k]] for k in ("asks", "bids")}}
        if method == "Trades":
            return {self.named(pairs[0]): [[r["price"], r["qty"], r["time"] / 1000, "s" if r["m"] else "b", "m", "", r["id"]] for r in self.recent_trades(pairs[0], 1000)], "last": str(int(self.account.now * 1e9))}
        if method == "Time":
            self.ask()
            return {"unixtime": int(self.account.now), "rfc1123": time.strftime("%a, %d %b %y %H:%M:%S +0000", time.gmtime(self.account.now))}
        if method == "SystemStatus":
            return {"status": "online", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.account.now))}
        if method == "AssetPairs":
            coins = {"BTC": ("XXBT", "XBT"), "ETH": ("XETH", "ETH"), "SOL": ("SOL", "SOL"), "XRP": ("XXRP", "XRP"), "LTC": ("XLTC", "LTC"), "ADA": ("ADA", "ADA"), "DOT": ("DOT", "DOT"), "LINK": ("LINK", "LINK"), "DOGE": ("XXDG", "XDG"), "AVAX": ("AVAX", "AVAX")}
            rows = {self.named(alt + "USD"): {"altname": alt + "USD", "wsname": f"{alt}/USD", "base": base, "quote": "ZUSD", "pair_decimals": 5 if c in ("XRP", "ADA", "DOGE") else 2, "lot_decimals": 8, "lot_multiplier": 1, "ordermin": "0.0001", "costmin": "0.5",
                                              "tick_size": "0.01", "status": "online", "leverage_buy": [2, 3, 4, 5], "leverage_sell": [2, 3, 4, 5], "fees": [[0, 0.0]], "fees_maker": [[0, 0.0]]} for c, (base, alt) in coins.items() if c + "USD" in self.account.available}
            return {k: v for k, v in rows.items() if not pairs or k in map(self.named, pairs)}
        if method == "Assets":
            return {a: {"aclass": "currency", "altname": b, "decimals": 10, "display_decimals": 5} for a, b in (("XXBT", "XBT"), ("XETH", "ETH"), ("ZUSD", "USD"), ("ZEUR", "EUR"), ("SOL", "SOL"), ("XXRP", "XRP"))}
        return {}

    def one(self, o) -> dict:
        kind = {"market": "market", "limit": "limit", "stop": "stop-loss", "stop_limit": "stop-loss-limit", "target": "take-profit", "target_limit": "take-profit-limit", "trail": "trailing-stop"}[o.kind]
        side, px = "buy" if o.side > 0 else "sell", show(o.stop or o.price or 0)
        return {"refid": None, "userref": o.note.get("userref"), "status": {"new": "open", "held": "pending", "filled": "closed"}.get(o.status, "canceled"), "opentm": o.created, "closetm": o.updated, "starttm": 0, "expiretm": 0, "vol": show(o.quantity or o.filled),
                "vol_exec": show(o.filled), "cost": show(o.filled * o.average), "fee": "0.00000", "price": show(o.average or 0), "stopprice": px, "limitprice": show(o.price or 0), "misc": "", "oflags": "fciq", "reason": None,
                "descr": {"pair": o.note.get("pair", o.name), "type": side, "ordertype": kind, "price": px, "price2": "0", "leverage": "none", "order": f"{side} {show(o.quantity)} {o.note.get('pair', o.name)} @ {kind} {px}", "close": ""}}

    def add(self, q) -> dict:
        pair, way, kind = q.get("pair") or q.get("asset_pair"), 1 if str(q.get("type")).lower() == "buy" else -1, str(q.get("ordertype") or "market")
        px, px2, m, note = q.get("price"), q.get("price2"), self.m(pair), {"pair": pair, "userref": q.get("userref")}
        if str(q.get("validate") or "").lower() in ("true", "1"):
            return {"descr": {"order": f"{q.get('type')} {q.get('volume')} {pair} @ {kind}"}}
        spot = str(q.get("leverage") or "none") in ("none", "0", "1", "None") and self.account.spot

        def level(x):
            """a price of its own or away from the last one: +5%, -100"""
            found = re.fullmatch(r"([+#-])([\d.]+)(%?)", str(x or ""))
            if not found:
                return number(x)
            away = float(found[2]) / (100 / m.price if found[3] else 1)
            sign = {"+": 1, "-": -1}.get(found[1]) or (way if kind.startswith("stop") else -way)
            return m.price + sign * away
        try:
            word = {"market": "market", "limit": "limit", "stop-loss": "stop", "take-profit": "target", "stop-loss-limit": "stop_limit", "take-profit-limit": "target_limit", "trailing-stop": "trail", "settle-position": "market"}[kind]
            if word == "trail":
                found = re.search(r"([\d.]+)(%?)", str(px))
                more = {"trail_percent" if found[2] else "trail": float(found[1])}
            else:
                more = {"price": level(px)} if word == "limit" else {"stop": level(px), "price": level(px2) if word.endswith("limit") else None} if word != "market" else {}
            o = self.send(pair, way, word, number(q.get("volume")), spot, post="post" in str(q.get("oflags") or ""), reduce=str(q.get("reduce_only") or "").lower() == "true", note=note, **more)
            close = {k[6:-1]: v for k, v in q.items() if str(k).startswith("close[")} | (q.get("close") if isinstance(q.get("close"), dict) else {})
            if close.get("ordertype"):
                stop = str(close["ordertype"]).startswith("stop")
                kind, way = str(close["ordertype"]), -way
                self.account.attach(o, level(close.get("price")) if stop else None, None if stop else level(close.get("price")), note=note)
        except KeyError:
            raise Refusal(200, "EGeneral:Invalid arguments:ordertype") from None
        except ex.Refused as e:
            raise Refusal(200, {"balance": "EOrder:Insufficient funds", "symbol": "EQuery:Unknown asset pair"}.get(e.args[0], "EGeneral:Invalid arguments:" + str(e.args[0]))) from None
        return {"descr": {"order": self.one(o)["descr"]["order"]}, "txid": [o.id]}

    def private(self, method, data=None) -> dict:
        q, a = dict(data or {}), self.account
        if method == "AddOrder":
            return self.add(q)
        self.ask(("private", method))
        if method in ("Balance", "BalanceEx"):
            out = {}
            for c, (free, held) in self.purse().items():
                coin = c.split("-")[0]
                if coin == "USDT":
                    out |= {k: show(free + held) for k in ("ZUSD", "USDT", "ZEUR") if k != "ZEUR" or "EUR" in a.text}
                else:
                    out[{"BTC": "XXBT", "ETH": "XETH", "XRP": "XXRP", "LTC": "XLTC"}.get(coin, coin)] = show(free + held)
            return out
        if method == "TradeBalance":
            free, eq = show(max(a.free(), 0.0)), show(a.equity())
            return {"eb": eq, "tb": show(a.cash), "m": show(a.bound()), "n": show(a.equity() - a.cash), "c": "0", "v": "0", "e": eq, "mf": free, "ml": "0"}
        if method == "OpenOrders":
            return {"open": {o.id: self.one(o) for o in a.waiting.values()}}
        if method == "ClosedOrders":
            rows = {o.id: self.one(o) for o in list(a.orders.values())[::-1] if not o.open}
            return {"closed": dict(list(rows.items())[:50]), "count": len(rows)}
        if method == "QueryOrders":
            return {i: self.one(a.orders[i]) for i in str(q.get("txid")).split(",") if i in a.orders}
        if method in ("CancelOrder", "CancelAll"):
            ids = [i for i in ([str(q.get("txid"))] if method == "CancelOrder" else list(a.waiting)) if i in a.waiting]
            if method == "CancelOrder" and not ids:
                raise Refusal(200, "EOrder:Unknown order")
            for i in ids:
                a.cancel(i)
            return {"count": len(ids)}
        if method == "OpenPositions":
            return {f"T{int(p.since)}": {"ordertxid": "", "pair": self.TAKEN.get(p.name.split("-")[0], p.name), "time": p.since, "type": "buy" if p.quantity > 0 else "sell", "ordertype": "market", "cost": show(abs(p.quantity) * p.average), "fee": "0",
                                         "vol": show(abs(p.quantity)), "vol_closed": "0", "margin": show(abs(p.quantity) * p.average / a.leverage), "value": show(abs(p.quantity) * p.market.price), "net": f"{a.profit(p):+.4f}", "posstatus": "open"}
                    for p in a.positions.values() if p.quantity and not a.spot}
        if method == "TradesHistory":
            rows = [(o, t, n, px, gain) for o, t, n, px, gain in a.fills[::-1][:50]]
            return {"trades": {f"{o.id}-{int(t)}": {"ordertxid": o.id, "pair": o.note.get("pair", o.name), "time": t, "type": "buy" if n > 0 else "sell", "ordertype": o.kind, "price": show(px), "cost": show(abs(n) * px), "fee": "0", "vol": show(abs(n)),
                                                    "margin": "0", "misc": "", "net": show(gain)} for o, t, n, px, gain in rows}, "count": len(a.fills)}
        return {}


def kraken_answer(private, method, data=None) -> dict:
    k = Kraken()
    try:
        return {"error": [], "result": (k.private if private else k.public)(method, data)}
    except Refusal as e:
        return {"error": [e.text]}
    except (IndexError, KeyError, ex.Refused):
        return {"error": ["EGeneral:Invalid arguments"]}


class KrakenAPI:
    """krakenex.API"""

    def __init__(self, key="", secret="", *a, **k):
        self.key, self.secret, self.session, self.uri, self.apiversion = key, secret, types.SimpleNamespace(close=lambda: None, headers={}), "https://api.kraken.com", "0"

    def load_key(self, path=""):
        pass

    def query_public(self, method, data=None, *a, **k):
        return kraken_answer(False, method, data)

    def query_private(self, method, data=None, *a, **k):
        return kraken_answer(True, method, data)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


class KrakenFrames:
    """pykrakenapi.KrakenAPI: the same answers as frames"""

    def __init__(self, api=None, *a, **k):
        self.k = Kraken()

    def get_ohlc_data(self, pair, interval=1, since=None, ascending=False):
        got = self.k.public("OHLC", {"pair": pair, "interval": interval, "since": since})
        d = pd.DataFrame(next(iter(got.values())), columns=["time", "open", "high", "low", "close", "vwap", "volume", "count"]).astype({c: float for c in ("open", "high", "low", "close", "vwap", "volume")})
        d.index = pd.to_datetime(d["time"], unit="s")
        d.index.name = "dtime"
        return d if ascending else d[::-1], got["last"]

    def get_ticker_information(self, pair):
        return pd.DataFrame(self.k.public("Ticker", {"pair": pair})).T

    def get_account_balance(self, *a):
        d = pd.DataFrame.from_dict({k: float(v) for k, v in self.k.private("Balance").items()}, orient="index", columns=["vol"])
        return d

    def get_tradable_asset_pairs(self, *a, **k):
        return pd.DataFrame(self.k.public("AssetPairs")).T

    def get_server_time(self):
        return pd.Timestamp(self.k.account.now, unit="s"), int(self.k.account.now)

    def add_standard_order(self, pair, type, ordertype, volume, price=None, price2=None, leverage=None, validate=True, **k):      # noqa: A002
        return self.k.add({"pair": pair, "type": type, "ordertype": ordertype, "volume": volume, "price": price, "price2": price2, "leverage": leverage, "validate": validate})

    def get_open_orders(self, *a, **k):
        return pd.DataFrame(self.k.private("OpenOrders")["open"]).T

    def cancel_open_order(self, txid):
        return self.k.private("CancelOrder", {"txid": txid})


# ---------------------------------------------------------------- addresses
def rest(method, url, params=None, data=None):
    """an address of one of the three: (status, answer), or None where it is another's"""
    found = re.match(r"https?://(?:(?:www|testnet)\.(bitmex)\.com/api/v1|(?:openapi-v2|api|openapi-sandbox)\.(kucoin)\.com/api/v\d|api\.(kraken)\.com/0)/([^?]+)", url)
    if not found:
        return None
    path, q = found[4].strip("/"), dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)) | dict(params or {}) | (data if isinstance(data, dict) else {})
    if found[1]:
        try:
            how = BITMEX_PATHS.get((method, path))
            return (200, getattr(Bitmex(), how)(**q)) if how else (200, [])
        except (Refusal, ex.Refused) as e:
            return 400, {"error": {"message": str(e.args[-1]), "name": "HTTPError"}}
    if found[2]:
        k = Kucoin()
        try:
            if path == "orders" and method == "POST":
                said = k.go(q.get("symbol"), q.get("side"), q.get("type") or "limit", q.get("size"), q.get("funds"), q.get("price") if q.get("type") != "market" else None)
            elif path.startswith("orders/") and method == "GET":
                said = k.get_order_details(path.split("/")[1])
            elif path.startswith("orders") and method == "DELETE":
                said = k.cancel_order(path.split("/")[1]) if "/" in path else k.cancel_all_orders()
            else:
                said = KUCOIN_PATHS.get(path, lambda k, q: {})(k, q)
        except KucoinError as e:
            return 200, {"code": e.code, "msg": e.message}
        return 200, {"code": "200000", "data": said}
    part, _, name = path.partition("/")
    return 200, kraken_answer(part == "private", name, q)


def modules(account: ex.Account, ask) -> dict:
    Coins.account, Coins.ask = account, staticmethod(ask)
    binance_names.SOCKETS[re.compile(r"^wss?://(www|ws|testnet|ws\.testnet)\.bitmex\.com/realtime", re.I)] = BitmexFeed
    out = {}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        return m
    module("bitmex", bitmex=BitmexClient)
    module("bitmex_websocket", BitMEXWebsocket=BitmexSocket)
    module("bravado")
    module("bravado.exception", HTTPError=Refusal, HTTPBadRequest=Refusal, HTTPServiceUnavailable=Refusal, HTTPTooManyRequests=Refusal)
    module("bravado.client", SwaggerClient=BitmexClient)
    client = type("Client", (Kucoin,), {})
    module("kucoin")
    module("kucoin.client", Client=client, Market=Kucoin, Trade=Kucoin, User=Kucoin, Margin=Kucoin)
    module("kucoin.exceptions", KucoinAPIException=KucoinError, KucoinRequestException=KucoinError, KucoinOrderException=KucoinError)
    module("kucoin_futures")
    module("kucoin_futures.client", Market=KucoinFutures, Trade=KucoinFutures, User=KucoinFutures)
    module("krakenex", API=KrakenAPI)
    module("krakenex.api", API=KrakenAPI)
    module("pykrakenapi", KrakenAPI=KrakenFrames)
    module("pykrakenapi.pykrakenapi", KrakenAPI=KrakenFrames, KrakenAPIError=Refusal, CallRateLimitError=Refusal)
    return out
