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
"""Binance for programs in Python on the simulated account of exchange.py, after the public descriptions of its API and of its clients:
python-binance (binance.client, AsyncClient, ThreadedWebsocketManager, BinanceSocketManager), binance-connector (binance.spot, binance.um_futures),
the REST paths of api.binance.com and fapi.binance.com asked with requests, and the streams of stream.binance.com read with websocket or websockets.

[ONE-ACCOUNT] Spot, margin and futures are one account; it sells short once the program uses the futures or the margin side of it.
[STREAMS] A stream gives a message for each candle that closed since the last one and one for the candle under way, at every new price of the market."""
from __future__ import annotations

import asyncio
import collections
import json
import math
import re
import sys
import threading
import time
import types
import urllib.parse

import numpy as np
import pandas as pd

from . import exchange as ex
from .quiet import Quiet

FRAMES = {"1m": 60, "3m": 180, "5m": 300, "10m": 600, "15m": 900, "30m": 1800, "45m": 2700, "1h": 3600, "2h": 7200, "3h": 10800, "4h": 14400, "6h": 21600, "8h": 28800, "12h": 43200,
          "1d": 86400, "3d": 259200, "1w": 604800, "1M": 2592000}
HOSTS = re.compile(r"^(https?|wss?)://[^/]*(binance\.(com|us|vision|info|je)|binancefuture\.com)(:\d+)?(/|$)", re.I)
KINDS = {"MARKET": "market", "LIMIT": "limit", "LIMIT_MAKER": "limit", "STOP": "stop_limit", "STOP_MARKET": "stop", "STOP_LOSS": "stop", "STOP_LOSS_LIMIT": "stop_limit", "TAKE_PROFIT_MARKET": "target", "TAKE_PROFIT_LIMIT": "target_limit",
         "TRAILING_STOP_MARKET": "trail"}
CODES = {"balance": (-2019, "Margin is insufficient."), "symbol": (-1121, "Invalid symbol."), "trigger": (-2021, "Order would immediately trigger."), "reduce": (-2022, "ReduceOnly Order is rejected."), "quantity": (-4003, "Quantity less than or equal to zero.")}


class BinanceAPIException(Exception):
    def __init__(self, response=None, status_code=400, text="{}"):
        try:
            said = json.loads(text)
        except (TypeError, ValueError):
            said = {}
        self.code, self.message = said.get("code", 0), said.get("msg", str(text))
        self.response, self.status_code, self.request = response, status_code, None
        super().__init__(self.message)

    def __str__(self):
        return f"APIError(code={self.code}): {self.message}"


class BinanceRequestException(Exception):
    def __init__(self, message=""):
        self.message = message
        super().__init__(message)


class BinanceOrderException(Exception):
    def __init__(self, code=0, message=""):
        self.code, self.message = code, message
        super().__init__(message)


class ClientError(Exception):
    """binance-connector's"""

    def __init__(self, status_code=400, error_code=0, error_message="", header=None, error_data=None):
        self.status_code, self.error_code, self.error_message, self.header, self.error_data = status_code, error_code, error_message, header, error_data
        super().__init__(status_code, error_code, error_message)


def refusal(reason: str, said: str):
    code, message = CODES.get(reason, (-1013, said))
    return BinanceAPIException(None, 400, json.dumps({"code": code, "msg": message}))


def moment(value):
    """epoch seconds of what a program gives as a time: milliseconds, '2 days ago UTC', '1 Jan, 2024'"""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float, np.integer, np.floating)) or isinstance(value, str) and re.fullmatch(r"\d{9,14}(\.\d+)?", value):
        value = float(value)
        return value / 1000 if value > 1e11 else value
    if isinstance(value, str):
        now = Core.account.now
        if m := re.search(r"([\d.]+)\s*(sec|min|hour|hr|day|week|month|year|[smhdwMy])\w*(\s*ago)?", value) if "ago" in value or re.fullmatch(r"\s*[\d.]+\s*[a-zA-Z]+\s*(UTC.*)?", value) else None:       # "200 minutes UTC" is as long ago
            unit = m[2] if len(m[2]) == 1 else m[2][:3]
            return now - float(m[1]) * {"sec": 1, "s": 1, "min": 60, "m": 60, "hou": 3600, "hr": 3600, "h": 3600, "day": 86400, "d": 86400, "wee": 604800, "w": 604800, "mon": 2592000, "M": 2592000, "yea": 31536000, "y": 31536000}[unit]
        if value.strip().lower() in ("now", "now utc"):
            return now
        if re.match(r"\s*(yesterday|today)", value, re.I):
            return now // 86400 * 86400 - (86400 if "yes" in value.lower() else 0)
        value = re.sub(r"\s*UTC\s*$", "", value)
    t = pd.Timestamp(value)
    return (t.tz_localize("UTC") if t.tzinfo is None else t).timestamp()


def text(x) -> str:
    return f"{x:.8f}"


class Core:
    account, ask = None, staticmethod(lambda question=None: 0.0)

    @staticmethod
    def name(symbol) -> str:
        return str(symbol).upper().replace("/", "").replace("-", "")

    def m(self, symbol) -> ex.Market:
        if not isinstance(symbol, str) or not symbol:
            raise refusal("symbol", "")
        return self.account.market(self.name(symbol))

    def futures(self) -> None:
        self.account.spot = False

    def count(self, m, seconds) -> None:
        key = (m.name, seconds)
        self.account.asked[key] = self.account.asked.get(key, 0) + 1

    def ms(self) -> int:
        return int(self.account.now * 1000)

    # ---- prices
    def klines(self, symbol, interval="1m", startTime=None, endTime=None, limit=None, **more):
        interval = getattr(interval, "value", interval)
        if interval not in FRAMES:
            raise BinanceAPIException(None, 400, '{"code": -1120, "msg": "Invalid interval."}')
        m, seconds = self.m(symbol), FRAMES[interval]
        self.count(m, seconds)
        self.ask((symbol, interval, str(startTime), limit))
        rows = m.candles(seconds, min(int(limit or 500), 1500), moment(startTime), moment(endTime))
        return self.rows(m, rows, seconds)

    def rows(self, m, rows, seconds) -> list:
        """a closed candle is written once; a program may change what it gets"""
        done, now, out = m.__dict__.setdefault("written", {}).setdefault(seconds, {}), self.account.now, []
        for row in rows.tolist():
            said = done.get(row[0])
            if said is None:
                said = self.written(row, seconds)
                if row[0] + seconds <= now:
                    done[row[0]] = said
            out.append(list(said))
        return out

    @staticmethod
    def written(row, seconds) -> list:
        t, o, h, lo, c, v = row
        return [int(t * 1000), text(o), text(h), text(lo), text(c), text(v), int((t + seconds) * 1000) - 1, text(v * c), int(v), text(v / 2), text(v * c / 2), "0"]

    def history(self, symbol, interval, start_str=None, end_str=None, limit=None, **more) -> list:
        interval = getattr(interval, "value", interval)
        m, seconds = self.m(symbol), FRAMES[interval]
        self.count(m, seconds)
        self.ask((symbol, interval, "history"))
        rows = m.candles(seconds, None if start_str or not limit else int(limit), moment(start_str), moment(end_str))
        return self.rows(m, rows[:int(limit)] if limit and start_str and limit != 1000 else rows, seconds)

    def ticker_price(self, symbol=None, **more):
        if symbol is None:
            return [self.ticker_price(s) for s in self.all()]
        m = self.m(symbol)
        self.count(m, 60)
        self.ask(("price", symbol))
        return {"symbol": self.name(symbol), "price": text(m.price), "time": self.ms()}

    def book_ticker(self, symbol=None, **more):
        if symbol is None:
            return [self.book_ticker(s) for s in self.all()]
        m = self.m(symbol)
        self.count(m, 60)
        self.ask(("book", symbol))
        return {"symbol": self.name(symbol), "bidPrice": text(m.price - m.tick / 2), "bidQty": "100.0", "askPrice": text(m.price + m.tick / 2), "askQty": "100.0", "time": self.ms()}

    def day_ticker(self, symbol=None, **more):
        if symbol is None:
            return [self.day_ticker(s) for s in self.all()]
        m = self.m(symbol)
        self.count(m, 60)
        now, p = self.ask(("24h", symbol)), m.price
        a = int(np.searchsorted(m.t, math.ceil(now - 86400)))
        first, high, low, volume = float(m.o[min(a, max(m.i, 0))]), float(m.h[a:m.i].max(initial=p)), float(m.l[a:m.i].min(initial=p)), float(m.v[a:m.i].sum())
        return {"symbol": self.name(symbol), "priceChange": text(p - first), "priceChangePercent": f"{(p / first - 1) * 100:.3f}", "weightedAvgPrice": text(p), "prevClosePrice": text(first), "lastPrice": text(p), "lastQty": "1.0", "bidPrice": text(p - m.tick / 2), "bidQty": "100.0", "askPrice": text(p + m.tick / 2),
                "askQty": "100.0", "openPrice": text(first), "highPrice": text(high), "lowPrice": text(low), "volume": text(volume), "quoteVolume": text(volume * p), "openTime": self.ms() - 86400000, "closeTime": self.ms(), "firstId": 1, "lastId": 2, "count": int(volume)}

    def depth(self, symbol, limit=100, **more):
        m = self.m(symbol)
        self.count(m, 60)
        self.ask(("depth", symbol))
        p, k, n = m.price, m.tick, min(int(limit or 100), 100)
        q = 1000.0 / p
        return {"lastUpdateId": self.ms(), "E": self.ms(), "T": self.ms(), "bids": [[text(p - k * (i + 0.5)), text(q * (i + 1))] for i in range(n)], "asks": [[text(p + k * (i + 0.5)), text(q * (i + 1))] for i in range(n)]}

    def recent_trades(self, symbol, limit=500, **more):
        m = self.m(symbol)
        self.ask(("trades", symbol))
        return [{"id": int(t), "a": int(t), "price": text(c), "p": text(c), "qty": text(v), "q": text(v), "quoteQty": text(v * c), "time": int(t * 1000), "T": int(t * 1000), "isBuyerMaker": c < o, "m": c < o, "isBestMatch": True} for t, o, h, lo, c, v in m.candles(60, min(int(limit or 500), 1000)).tolist()]

    def mark(self, symbol=None, **more):
        if symbol is None:
            return [self.mark(s) for s in self.all()]
        p = self.m(symbol).price
        self.count(self.m(symbol), 60)
        self.ask(("mark", symbol))
        return {"symbol": self.name(symbol), "markPrice": text(p), "indexPrice": text(p), "estimatedSettlePrice": text(p), "lastFundingRate": "0.00010000", "interestRate": "0.00010000", "nextFundingTime": (self.ms() // 28800000 + 1) * 28800000, "time": self.ms()}

    def funding(self, symbol=None, limit=100, **more):
        now = self.ms() // 28800000 * 28800000
        return [{"symbol": self.name(symbol or "BTCUSDT"), "fundingTime": now - 28800000 * i, "fundingRate": "0.00010000", "markPrice": ""} for i in range(int(limit or 100) - 1, -1, -1)]

    def all(self) -> list:
        return [c + "USDT" for c in ex.COINS if c + "USD" in self.account.available]

    def named(self) -> set:
        """the pairs the program's text names: they are listed, whatever coin stands for them"""
        have = getattr(self.account, "named_pairs", None)        # (length of the text, its names): a text of megabytes is read once
        if have is None or have[0] != len(self.account.text):
            have = self.account.named_pairs = (len(self.account.text), set(list(dict.fromkeys(re.findall(r"\b[A-Z][A-Z0-9]{1,9}(?:USDT|USDC|BUSD)\b", self.account.text)))[:60]))
        return have[1]

    def info(self, symbol) -> dict:
        name = self.name(symbol)
        base = re.sub(r"(USDT|USDC|BUSD|FDUSD|TUSD|USD|EUR|BTC|ETH|BNB)$", "", name) or name
        m = self.account.look(name)
        tick, step = m.tick, m.step
        digits = lambda x: max(-int(np.floor(np.log10(x) + 1e-9)), 0)        # noqa: E731
        return {"symbol": name, "pair": name, "contractType": "PERPETUAL", "status": "TRADING", "baseAsset": base, "baseAssetPrecision": 8, "quoteAsset": name[len(base):] or "USDT", "marginAsset": "USDT", "quotePrecision": 8, "quoteAssetPrecision": 8, "pricePrecision": digits(tick), "quantityPrecision": digits(step),
                "orderTypes": list(KINDS), "isSpotTradingAllowed": True, "isMarginTradingAllowed": True, "permissions": ["SPOT", "MARGIN"], "permissionSets": [["SPOT", "MARGIN"]], "ocoAllowed": True, "maintMarginPercent": "2.5", "requiredMarginPercent": "5.0",
                "filters": [{"filterType": "PRICE_FILTER", "minPrice": text(tick), "maxPrice": "1000000.00000000", "tickSize": text(tick)}, {"filterType": "LOT_SIZE", "minQty": text(step), "maxQty": "9000000.00000000", "stepSize": text(step)},
                            {"filterType": "MARKET_LOT_SIZE", "minQty": text(step), "maxQty": "9000000.00000000", "stepSize": text(step)}, {"filterType": "MIN_NOTIONAL", "minNotional": "5.00000000", "notional": "5", "applyToMarket": True, "avgPriceMins": 5},
                            {"filterType": "NOTIONAL", "minNotional": "5.00000000", "applyMinToMarket": True}, {"filterType": "PERCENT_PRICE", "multiplierUp": "5", "multiplierDown": "0.2", "avgPriceMins": 5}, {"filterType": "MAX_NUM_ORDERS", "maxNumOrders": 200, "limit": 200}]}

    def exchange_info(self, symbol=None, symbols=None, **more):
        names = [symbol] if symbol else json.loads(symbols) if isinstance(symbols, str) else symbols or sorted(set(self.all()) | {n for n in self.account.names if n.isalnum()} | self.named())
        return {"timezone": "UTC", "serverTime": self.ms(), "rateLimits": [], "exchangeFilters": [], "assets": [], "symbols": [self.info(s) for s in names]}

    # ---- money
    def purse(self) -> dict:
        """asset -> (free, locked)"""
        a = self.account
        money = max(a.free(), 0.0)
        out = {"USDT": (money, max((a.cash - a.bound() if a.spot else a.equity()) - money, 0.0))}
        if a.spot:
            for p in a.positions.values():
                bound = min(sum(o.quantity for o in a.waiting.values() if o.market is p.market and o.side < 0 and o.status == "new" and not (o.group and o.kind != "limit")), p.quantity)
                out[re.sub(r"(USDT|USDC|BUSD|FDUSD|TUSD|USD|EUR)$", "", p.name)] = (p.quantity - bound, bound)
        return out

    def balance(self, asset, **more):
        self.ask("balance")
        asset = str(asset).upper()
        free, locked = self.purse().get("USDT" if asset in ex.MONEY[:7] else asset, (0.0, 0.0))
        return {"asset": asset, "free": text(free), "locked": text(locked), "borrowed": "0.0", "interest": "0.0", "netAsset": text(free + locked)}

    def spot_account(self, **more):
        self.ask("account")
        rows = self.purse()
        return {"makerCommission": 10, "takerCommission": 10, "canTrade": True, "canWithdraw": True, "canDeposit": True, "updateTime": self.ms(), "accountType": "SPOT", "permissions": ["SPOT"],
                "balances": [{"asset": k, "free": text(rows.get(k, (0, 0))[0]), "locked": text(rows.get(k, (0, 0))[1])} for k in dict.fromkeys(["BTC", "LTC", "ETH", "BNB", "USDT", *rows])]}

    def margin_account(self, **more):
        self.futures()
        p = self.purse()
        return {"borrowEnabled": True, "marginLevel": "999", "tradeEnabled": True, "totalAssetOfBtc": "1", "userAssets": [self.balance(k) for k in dict.fromkeys(["USDT", "BTC", *p])]}

    def futures_balance(self, **more):
        self.futures()
        self.ask("balance")
        a = self.account
        return [{"accountAlias": "x", "asset": k, "balance": text(v * a.cash), "crossWalletBalance": text(v * a.cash), "crossUnPnl": text(v * (a.equity() - a.cash)), "availableBalance": text(v * max(a.free(), 0.0)), "withdrawAvailable": text(v * max(a.free(), 0.0)), "maxWithdrawAmount": text(v * max(a.free(), 0.0)),
                 "marginAvailable": True, "updateTime": self.ms()} for k, v in (("BNB", 0.0), ("USDT", 1.0), ("BUSD", 0.0), ("USDC", 0.0))]

    def told(self) -> list:
        """the contracts a program names: a list of positions has a row for each, held or not"""
        names = sorted(self.named())
        return [n for n in names if len(names) < 9 or re.sub('USD[TC]$|BUSD$', 'USD', n) in self.account.available] or self.all()[:3]

    def positions(self, symbol=None, all_known=True, **more) -> list:
        self.futures()
        self.ask(("positions", symbol))
        a, out = self.account, []
        held = {(p.name, p.bucket): p for p in a.positions.values()}
        names = [self.name(symbol)] if symbol else list(dict.fromkeys([n for n, _ in held] + ([n for n in a.names if n.isalnum() and n not in a.listed] + self.told() if all_known else [])))
        for name in names:
            m = a.market(name)
            mine = [p for p in a.positions.values() if p.market is m]
            for p in mine or [ex.Position(m, "", name)]:
                gain, q = a.profit(p) if p.quantity else 0.0, abs(p.quantity)
                bound = q * p.average / a.leverage
                out.append({"symbol": name, "positionAmt": text(p.quantity), "entryPrice": text(p.average if q else 0.0), "breakEvenPrice": text(p.average if q else 0.0), "markPrice": text(m.price), "unRealizedProfit": text(gain), "unrealizedProfit": text(gain), "liquidationPrice": "0", "leverage": str(int(a.leverage)),
                            "maxNotionalValue": "100000000", "marginType": "cross", "isolatedMargin": "0.0", "isAutoAddMargin": "false", "positionSide": p.bucket or "BOTH", "notional": text(p.quantity * m.price), "isolated": False, "initialMargin": text(bound), "maintMargin": text(bound / 2), "positionInitialMargin": text(bound),
                            "updateTime": int(p.since * 1000)})
        if all_known and not symbol:        # a row for each contract of the list, held or not
            for name in [n for n in a.names if n in a.listed and n.isalnum() and n not in names]:
                out.append(self.empty(name, a.look(name)))
        return out

    def empty(self, name, m) -> dict:
        zero = "0.00000000"
        return {"symbol": name, "positionAmt": zero, "entryPrice": zero, "breakEvenPrice": zero, "markPrice": text(m.price), "unRealizedProfit": zero, "unrealizedProfit": zero, "liquidationPrice": "0", "leverage": str(int(self.account.leverage)),
                "maxNotionalValue": "100000000", "marginType": "cross", "isolatedMargin": "0.0", "isAutoAddMargin": "false", "positionSide": "BOTH", "notional": zero, "isolated": False, "initialMargin": zero, "maintMargin": zero, "positionInitialMargin": zero, "updateTime": 0}

    def futures_account(self, **more):
        rows = self.positions()
        a = self.account
        free = max(a.free(), 0.0)
        return {"feeTier": 0, "canTrade": True, "canDeposit": True, "canWithdraw": True, "updateTime": 0, "totalInitialMargin": text(a.bound()), "totalMaintMargin": text(a.bound() / 2), "totalWalletBalance": text(a.cash), "totalUnrealizedProfit": text(a.equity() - a.cash), "totalMarginBalance": text(a.equity()),
                "totalPositionInitialMargin": text(a.bound()), "totalOpenOrderInitialMargin": "0.0", "totalCrossWalletBalance": text(a.cash), "totalCrossUnPnl": text(a.equity() - a.cash), "availableBalance": text(free), "maxWithdrawAmount": text(free),
                "assets": ex.ByNumber([{"asset": "USDT", "walletBalance": text(a.cash), "unrealizedProfit": text(a.equity() - a.cash), "marginBalance": text(a.equity()), "availableBalance": text(free), "maxWithdrawAmount": text(free), "crossWalletBalance": text(a.cash)}]), "positions": rows}

    def leverage(self, symbol=None, leverage=20, **more):
        self.futures()
        self.account.leverage = min(max(float(leverage), 1.0), 125.0)
        return {"leverage": int(self.account.leverage), "maxNotionalValue": "1000000", "symbol": symbol}

    def switch(self, *a, **more):
        """margin type, position mode"""
        self.futures()
        if "dualSidePosition" in more:
            self.account.hedge = str(more["dualSidePosition"]).lower() == "true"
        return {"code": 200, "msg": "success", "dualSidePosition": self.account.hedge, "multiAssetsMargin": False}

    # ---- orders
    def shown(self, o: ex.Order) -> dict:
        status = {"new": "NEW", "held": "NEW", "filled": "FILLED", "canceled": "CANCELED", "expired": "EXPIRED", "rejected": "REJECTED"}[o.status]
        kind = o.note.get("type", o.kind.upper())
        out = {"symbol": o.name, "orderId": int(o.id), "orderListId": -1, "clientOrderId": o.tag or "x-" + o.id, "origClientOrderId": o.tag or "x-" + o.id, "transactTime": int(o.updated * 1000), "price": text(o.price or 0.0), "origQty": text(o.quantity), "executedQty": text(o.filled), "cummulativeQuoteQty": text(o.filled * o.average), "status": status,
               "timeInForce": o.tif.upper(), "type": kind, "side": "BUY" if o.side > 0 else "SELL", "stopPrice": text(o.stop or 0.0), "icebergQty": "0.0", "time": int(o.created * 1000), "updateTime": int(o.updated * 1000), "isWorking": True, "origQuoteOrderQty": "0.0", "workingTime": int(o.created * 1000),
               "fills": [{"price": text(o.average), "qty": text(o.filled), "commission": "0.00000000", "commissionAsset": "BNB", "tradeId": int(o.id)}] if o.filled else []}
        if not self.account.spot:
            out |= {"avgPrice": text(o.average), "cumQty": text(o.filled), "cumQuote": text(o.filled * o.average), "reduceOnly": o.reduce, "closePosition": o.whole, "positionSide": o.bucket or "BOTH", "workingType": "CONTRACT_PRICE", "priceProtect": False, "origType": kind}
        return out

    def new_order(self, symbol=None, side=None, type=None, quantity=None, price=None, stopPrice=None, quoteOrderQty=None, timeInForce=None, reduceOnly=None, closePosition=None, positionSide=None, newClientOrderId=None, callbackRate=None, activationPrice=None, trailingDelta=None, futures=False, **more):
        if futures:
            self.futures()
        side, kind_name = str(getattr(side, "value", side)).upper(), str(getattr(type, "value", type)).upper()
        kind = KINDS.get(kind_name)
        number = lambda x: None if x in (None, "", 0, "0") else float(x)      # noqa: E731
        price, stop = number(price), number(stopPrice)
        if kind_name == "TAKE_PROFIT":
            kind = "target_limit" if price is not None else "target"
        if kind is None or side not in ("BUY", "SELL"):
            raise BinanceAPIException(None, 400, '{"code": -1116, "msg": "Invalid orderType."}')
        way = 1 if side == "BUY" else -1
        bucket = str(getattr(positionSide, "value", positionSide) or "").upper().replace("BOTH", "")
        true = lambda x: str(x).lower() == "true"        # noqa: E731
        reduce = true(reduceOnly) or bool(bucket) and (way < 0) == (bucket == "LONG")
        extra = {}
        if kind == "trail":
            extra = {"trail_percent": float(callbackRate or 1.0)} | ({"activation": activationPrice} if number(activationPrice) else {})
        elif kind == "stop" and stop is None and trailingDelta:
            kind, extra = "trail", {"trail_percent": float(trailingDelta) / 100.0}
        try:
            o = self.account.order(self.name(symbol), way, number(quantity), kind, money=number(quoteOrderQty) if number(quantity) is None else None, post=kind_name == "LIMIT_MAKER" or str(timeInForce).upper() == "GTX", price=price if kind in ("limit", "stop_limit", "target_limit") else None,
                                   stop=stop if kind not in ("market", "limit", "trail") else None, reduce=reduce and not true(closePosition), whole=true(closePosition), bucket=bucket, tif=str(getattr(timeInForce, "value", timeInForce) or "GTC").lower(), tag=str(newClientOrderId or ""), note={"type": kind_name}, strict=not self.account.spot, **extra)
        except ex.Refused as e:
            raise refusal(*e.args) from None
        self.ask()
        return self.shown(o)

    def oco(self, symbol=None, side=None, quantity=None, price=None, stopPrice=None, stopLimitPrice=None, abovePrice=None, belowStopPrice=None, belowPrice=None, aboveStopPrice=None, **more):
        way = 1 if str(side).upper() == "BUY" else -1
        goal, stop = price or (abovePrice if way < 0 else belowPrice), stopPrice or (belowStopPrice if way < 0 else aboveStopPrice)
        limit = stopLimitPrice or (belowPrice if way < 0 else abovePrice)
        group = "oco" + str(self.account.number)
        try:
            a = self.account.order(self.name(symbol), way, quantity, "limit", price=goal, group=group, note={"type": "LIMIT_MAKER"})
            b = self.account.order(self.name(symbol), way, quantity, "stop_limit" if limit else "stop", price=limit, stop=stop, group=group, note={"type": "STOP_LOSS_LIMIT" if limit else "STOP_LOSS"})
        except ex.Refused as e:
            raise refusal(*e.args) from None
        return {"orderListId": int(a.id), "contingencyType": "OCO", "listStatusType": "EXEC_STARTED", "listOrderStatus": "EXECUTING", "listClientOrderId": group, "transactionTime": self.ms(), "symbol": self.name(symbol), "orders": [{"symbol": o.name, "orderId": int(o.id), "clientOrderId": "x-" + o.id} for o in (b, a)],
                "orderReports": [self.shown(b), self.shown(a)]}

    def find(self, orderId=None, origClientOrderId=None) -> ex.Order:
        o = self.account.orders.get(str(orderId)) if orderId is not None else next((x for x in self.account.orders.values() if origClientOrderId in (x.tag, "x-" + x.id)), None)
        if o is None:
            raise BinanceAPIException(None, 400, '{"code": -2013, "msg": "Order does not exist."}')
        return o

    def get_one(self, symbol=None, orderId=None, origClientOrderId=None, **more):
        self.ask(("order", orderId or origClientOrderId))
        return self.shown(self.find(orderId, origClientOrderId))

    def cancel(self, symbol=None, orderId=None, origClientOrderId=None, **more):
        o = self.find(orderId, origClientOrderId)
        if not o.open:
            raise BinanceAPIException(None, 400, '{"code": -2011, "msg": "Unknown order sent."}')
        self.account.cancel(o.id)
        for c in [c for c in self.account.waiting.values() if o.group and c.group == o.group]:
            self.account.cancel(c.id)
        return self.shown(o)

    def cancel_all(self, symbol=None, **more):
        found = [o for o in self.account.waiting.values() if symbol is None or o.market is self.m(symbol)]
        for o in found:
            self.account.cancel(o.id)
        return [self.shown(o) for o in found] if self.account.spot else {"code": 200, "msg": "The operation of cancel all open order is done."}

    def open_orders(self, symbol=None, **more):
        self.ask(("open", symbol))
        return [self.shown(o) for o in self.account.waiting.values() if o.status == "new" and (symbol is None or o.market is self.m(symbol))]

    def all_orders(self, symbol=None, limit=500, **more):
        self.ask(("all", symbol))
        return [self.shown(o) for o in self.account.orders.values() if symbol is None or o.market is self.m(symbol)][-int(limit or 500):]

    def my_trades(self, symbol=None, limit=500, **more):
        self.ask(("mine", symbol))
        return [{"symbol": o.name, "id": i + 1, "orderId": int(o.id), "orderListId": -1, "price": text(px), "qty": text(abs(q)), "quoteQty": text(abs(q) * px), "realizedPnl": text(gain), "commission": "0.0", "commissionAsset": "USDT", "time": int(t * 1000), "isBuyer": q > 0, "buyer": q > 0, "isMaker": False, "maker": False, "isBestMatch": True,
                 "side": "BUY" if q > 0 else "SELL", "positionSide": o.bucket or "BOTH"} for i, (o, t, q, px, gain) in enumerate(self.account.fills) if symbol is None or o.market is self.m(symbol)][-int(limit or 500):]

    def income(self, symbol=None, **more):
        return [{"symbol": o.name, "incomeType": "REALIZED_PNL", "income": text(gain), "asset": "USDT", "time": int(t * 1000), "info": "", "tranId": i, "tradeId": str(i)} for i, (o, t, q, px, gain) in enumerate(self.account.fills) if gain and (symbol is None or o.market is self.m(symbol))]

    def server_time(self, **more):
        self.ask("time")
        return {"serverTime": self.ms()}

    def nothing(self, *a, **more):
        return {}


# python-binance's names -> Core's; futures_ and margin ones share them
PLAIN = {"get_klines": "klines", "get_ui_klines": "klines", "get_historical_klines": "history", "get_symbol_ticker": "ticker_price", "get_all_tickers": "ticker_price", "get_orderbook_tickers": "book_ticker", "get_orderbook_ticker": "book_ticker", "get_ticker": "day_ticker", "get_order_book": "depth",
         "get_recent_trades": "recent_trades", "get_historical_trades": "recent_trades", "get_aggregate_trades": "recent_trades", "get_avg_price": "ticker_price", "get_symbol_info": "info", "get_exchange_info": "exchange_info", "get_account": "spot_account", "get_asset_balance": "balance", "get_margin_account": "margin_account",
         "create_order": "new_order", "create_oco_order": "oco", "get_order": "get_one", "cancel_order": "cancel", "get_open_orders": "open_orders", "get_all_orders": "all_orders", "get_my_trades": "my_trades", "get_server_time": "server_time", "ping": "nothing", "get_open_margin_orders": "open_orders", "get_margin_order": "get_one",
         "cancel_margin_order": "cancel", "get_all_margin_orders": "all_orders", "get_margin_trades": "my_trades", "get_margin_price_index": "ticker_price",
         "futures_klines": "klines", "futures_continous_klines": "klines", "futures_mark_price_klines": "klines", "futures_historical_klines": "history", "futures_symbol_ticker": "ticker_price", "futures_ticker": "day_ticker", "futures_orderbook_ticker": "book_ticker", "futures_order_book": "depth", "futures_mark_price": "mark", "futures_funding_rate": "funding",
         "futures_recent_trades": "recent_trades", "futures_aggregate_trades": "recent_trades", "futures_exchange_info": "exchange_info", "futures_account": "futures_account", "futures_account_balance": "futures_balance", "futures_position_information": "positions", "futures_change_leverage": "leverage", "futures_change_margin_type": "switch",
         "futures_change_position_mode": "switch", "futures_get_position_mode": "switch", "futures_change_multi_assets_mode": "switch", "futures_get_order": "get_one", "futures_cancel_order": "cancel", "futures_cancel_all_open_orders": "cancel_all", "futures_get_open_orders": "open_orders", "futures_get_all_orders": "all_orders",
         "futures_account_trades": "my_trades", "futures_income_history": "income", "futures_time": "server_time", "futures_ping": "nothing", "close_connection": "nothing"}
CONSTANTS = {**{f"KLINE_INTERVAL_{n}": v for n, v in (("1MINUTE", "1m"), ("3MINUTE", "3m"), ("5MINUTE", "5m"), ("15MINUTE", "15m"), ("30MINUTE", "30m"), ("1HOUR", "1h"), ("2HOUR", "2h"), ("4HOUR", "4h"), ("6HOUR", "6h"), ("8HOUR", "8h"), ("12HOUR", "12h"), ("1DAY", "1d"), ("3DAY", "3d"), ("1WEEK", "1w"), ("1MONTH", "1M"))},
             "SIDE_BUY": "BUY", "SIDE_SELL": "SELL", **{f"ORDER_TYPE_{n}": n for n in ("LIMIT", "MARKET", "STOP_LOSS", "STOP_LOSS_LIMIT", "TAKE_PROFIT", "TAKE_PROFIT_LIMIT", "LIMIT_MAKER")}, **{f"FUTURE_ORDER_TYPE_{n}": n for n in ("LIMIT", "MARKET", "STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET", "LIMIT_MAKER", "TRAILING_STOP_MARKET")},
             **{f"TIME_IN_FORCE_{n}": n for n in ("GTC", "IOC", "FOK", "GTX")}, **{f"ORDER_STATUS_{n}": n for n in ("NEW", "PARTIALLY_FILLED", "FILLED", "CANCELED", "PENDING_CANCEL", "REJECTED", "EXPIRED")}, **{f"ORDER_RESP_TYPE_{n}": n for n in ("ACK", "RESULT", "FULL")}, "WEBSOCKET_DEPTH_5": "5", "WEBSOCKET_DEPTH_10": "10", "WEBSOCKET_DEPTH_20": "20",
             "BASE_ENDPOINT_DEFAULT": "", **{f"BASE_ENDPOINT_{n}": str(n) for n in range(1, 5)},
             "SYMBOL_TYPE_SPOT": "SPOT", "AGG_ID": "a", "AGG_PRICE": "p", "AGG_QUANTITY": "q", "AGG_TIME": "T", "API_URL": "https://api.binance.com/api", "FUTURES_URL": "https://fapi.binance.com/fapi", "API_TESTNET_URL": "https://testnet.binance.vision/api"}


class BaseClient:
    core = Core()

    def __init__(self, api_key=None, api_secret=None, requests_params=None, tld="com", *more, testnet=False, **words):
        self.API_KEY, self.API_SECRET, self.testnet, self.tld, self.timestamp_offset, self.response, self.session = api_key, api_secret, testnet, tld, 0, Quiet("response"), Quiet("session")


for _k, _v in CONSTANTS.items():
    setattr(BaseClient, _k, _v)


def order_call(way=None, kind=None, futures=False, test=False):
    def call(self, **words):
        if way:
            words["side"] = way
        if kind:
            words["type"] = kind
        words.pop("newOrderRespType", None)
        if test:
            return {}
        words.pop("isIsolated", None)
        return self.core.new_order(futures=futures, **words)
    return call


ORDERS = {"create_order": order_call(), "order_market": order_call(kind="MARKET"), "order_limit": order_call(kind="LIMIT"), "create_test_order": order_call(test=True), "futures_create_order": order_call(futures=True), "futures_create_test_order": order_call(test=True), "create_margin_order": order_call(futures=True),
          "futures_coin_create_order": order_call(futures=True), **{f"order_{k}_{w}": order_call(w.upper(), k.upper()) for k in ("market", "limit") for w in ("buy", "sell")}}


def plain_call(target):
    def call(self, *a, **words):
        return getattr(self.core, target)(*a, **words)
    return call


def none_call(name):
    """a call nobody has written here: a quiet empty thing"""
    def call(*a, **k):
        return Quiet(name)
    return call


class Client(BaseClient):
    def __getattr__(self, name):
        if name.startswith("__") or not re.match(r"(get|futures|margin|create|cancel|transfer|stream|new|universal|enable|order|make|repay|toggle|withdraw|options|aggregate|change)_", name):
            raise AttributeError(f"'Client' object has no attribute '{name}'")
        return none_call(name)

    def _get_earliest_valid_timestamp(self, symbol, interval="1d", *a, **k):       # a name of the package's own that a well-known recipe calls
        return int(self.core.klines(symbol, interval, startTime=0, limit=1)[0][0])

    def get_historical_klines_generator(self, *a, **k):
        yield from self.get_historical_klines(*a, **k)

    futures_historical_klines_generator = get_historical_klines_generator

    def order_oco_sell(self, **words):
        return self.core.oco(side="SELL", **words)

    def order_oco_buy(self, **words):
        return self.core.oco(side="BUY", **words)

    def futures_place_batch_order(self, batchOrders=(), **words):
        return [self.core.new_order(futures=True, **o) for o in batchOrders]

    def get_system_status(self):
        return {"status": 0, "msg": "normal"}

    def get_account_api_permissions(self, **words):
        return {"ipRestrict": False, "createTime": 1577836800000, "enableReading": True, "enableSpotAndMarginTrading": True, "enableFutures": True, "enableMargin": True, "enableWithdrawals": False,
                "enableInternalTransfer": False, "permitsUniversalTransfer": True, "enableVanillaOptions": False}

    def get_account_status(self, **words):
        return {"data": "Normal"}

    def get_account_api_trading_status(self, **words):
        return {"data": {"isLocked": False}}

    def get_trade_fee(self, symbol=None, **words):
        return [{"symbol": symbol, "makerCommission": "0.001", "takerCommission": "0.001"}]

    def get_isolated_margin_account(self, **words):
        return {"assets": []}

    def get_products(self):
        return {"data": []}

    def futures_leverage_bracket(self, symbol=None, **words):
        return [{"symbol": symbol, "brackets": [{"bracket": 1, "initialLeverage": 125, "notionalCap": 1e9, "notionalFloor": 0, "maintMarginRatio": 0.004}]}]

    def stream_get_listen_key(self, **words):
        return "listen"

    futures_stream_get_listen_key = stream_keepalive = futures_stream_keepalive = stream_get_listen_key


for _k, _v in PLAIN.items():
    setattr(Client, _k, plain_call(_v))
for _k, _v in ORDERS.items():
    setattr(Client, _k, _v)
for _k in [k for k in PLAIN if k.startswith("futures_")]:
    setattr(Client, _k.replace("futures_", "futures_coin_"), plain_call(PLAIN[_k]))


def later(name):
    async def call(self, *a, **k):
        await asyncio.sleep(0)
        return getattr(Client, name)(self, *a, **k)
    return call


class AsyncClient(BaseClient):
    @classmethod
    async def create(cls, *a, **k):
        return cls(*a, **k)

    def __getattr__(self, name):
        found = Client.__getattr__(self, name)

        async def call(*a, **k):
            return found(*a, **k)
        return call

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def get_historical_klines_generator(self, *a, **k):
        for row in self.core.history(*a, **k):
            yield row

    async def _get_earliest_valid_timestamp(self, *a, **k):
        return Client._get_earliest_valid_timestamp(self, *a, **k)

    futures_historical_klines_generator = get_historical_klines_generator


for _k in [k for k, v in vars(Client).items() if callable(v) and not k.startswith("_") and "generator" not in k]:
    setattr(AsyncClient, _k, later(_k))


# ---- streams
class Stream:
    """[STREAMS] the messages of names like btcusdt@kline_1m, one after the other"""

    def __init__(self, core: Core, names=(), combined=False):
        self.core, self.names, self.combined, self.ready, self.last, self.fills = core, [], combined, collections.deque(), {}, len(core.account.fills)
        self.add(names)

    def add(self, names) -> None:
        for n in names:
            symbol, _, kind = str(n).partition("@")
            if symbol and (kind or symbol.startswith("!")) and n not in self.names:
                self.names.append(n)
                if kind.startswith(("kline", "continuousKline")) or "_perpetual@" in n:
                    self.last[n] = self.core.account.now

    @staticmethod
    def candle(symbol, interval, row, seconds, closed) -> dict:
        t, o, h, lo, c, v = row
        return {"t": int(t * 1000), "T": int((t + seconds) * 1000) - 1, "s": symbol, "i": interval, "f": 1, "L": 2, "o": text(o), "c": text(c), "h": text(h), "l": text(lo), "v": text(v), "n": int(v), "x": closed, "q": text(v * c), "V": text(v / 2), "Q": text(v * c / 2), "B": "0"}

    def step(self) -> None:
        """what the streams say at the moment"""
        core, a = self.core, self.core.account
        now = int(a.now * 1000)
        for n in list(self.names):
            first, _, kind = n.partition("@")
            symbol = first.split("_")[0].upper()
            if first.startswith("!"):
                rows = [{"e": "24hrMiniTicker", "E": now, "s": s, "c": text(core.m(s).price), "p": text(core.m(s).price)} | {k: core.day_ticker(s)[v] for k, v in (("P", "priceChangePercent"), ("v", "volume"), ("q", "quoteVolume"), ("h", "highPrice"), ("l", "lowPrice"), ("o", "openPrice"))} for s in core.all()]
                self.put(n, rows)
                continue
            if first == "listen" or not symbol:
                continue
            m = core.m(symbol)
            if "kline" in kind.lower():
                interval = kind.split("_")[-1]
                seconds = FRAMES.get(interval, 60)
                core.count(m, seconds)
                rows, before = m.candles(seconds, max(int((a.now - self.last[n]) // seconds) + 2, 2)), self.last[n]
                for r in rows[:-1].tolist():
                    if r[0] + seconds > before:
                        self.put(n, {"e": "kline", "E": now, "s": symbol, "ps": symbol, "ct": "PERPETUAL", "k": self.candle(symbol, interval, r, seconds, True)})
                if len(rows) and m.t[m.i] >= rows[-1, 0]:
                    self.put(n, {"e": "kline", "E": now, "s": symbol, "ps": symbol, "ct": "PERPETUAL", "k": self.candle(symbol, interval, rows[-1].tolist(), seconds, False)})
                self.last[n] = a.now
                continue
            core.count(m, 60)
            p = m.price
            if kind.startswith("markPrice"):
                self.put(n, {"e": "markPriceUpdate", "E": now, "s": symbol, "p": text(p), "i": text(p), "P": text(p), "r": "0.0001", "T": now})
            elif kind.startswith(("trade", "aggTrade")):
                self.put(n, {"e": "trade" if kind == "trade" else "aggTrade", "E": now, "s": symbol, "t": now, "a": now, "p": text(p), "q": "0.01000000", "b": 1, "f": 1, "l": 1, "T": now, "m": bool(p < m.o[max(m.i - 1, 0)]), "M": True})
            elif kind.startswith("bookTicker"):
                self.put(n, {"u": now, "e": "bookTicker", "E": now, "T": now, "s": symbol, "b": text(p - m.tick / 2), "B": "100.0", "a": text(p + m.tick / 2), "A": "100.0"})
            elif kind.startswith("depth"):
                d = core.depth(symbol, 20)
                self.put(n, {**d, "e": "depthUpdate", "s": symbol, "b": d["bids"], "a": d["asks"]})
            else:
                d = core.day_ticker(symbol)
                self.put(n, {"e": "24hrMiniTicker" if "mini" in kind else "24hrTicker", "E": now, "s": symbol, "p": d["priceChange"], "P": d["priceChangePercent"], "w": text(p), "c": text(p), "Q": "1", "b": d["bidPrice"], "a": d["askPrice"], "o": d["openPrice"], "h": d["highPrice"], "l": d["lowPrice"], "v": d["volume"], "q": d["quoteVolume"]})
        if any(n.startswith("listen") for n in self.names):
            for o, t, q, px, gain in a.fills[self.fills:]:
                self.put("listen", self.report(o, t, q, px, gain))
            self.fills = len(a.fills)

    def report(self, o, t, q, px, gain) -> dict:
        d = self.core.shown(o)
        if self.core.account.spot:
            return {"e": "executionReport", "E": int(t * 1000), "s": o.name, "c": d["clientOrderId"], "S": d["side"], "o": d["type"], "f": "GTC", "q": d["origQty"], "p": d["price"], "P": d["stopPrice"], "x": "TRADE", "X": "FILLED", "i": int(o.id), "l": text(abs(q)), "z": text(abs(q)), "L": text(px), "n": "0", "N": None, "T": int(t * 1000), "Z": text(abs(q) * px), "Y": text(abs(q) * px)}
        return {"e": "ORDER_TRADE_UPDATE", "E": int(t * 1000), "T": int(t * 1000), "o": {"s": o.name, "c": d["clientOrderId"], "S": d["side"], "o": d["type"], "f": "GTC", "q": d["origQty"], "p": d["price"], "ap": text(px), "sp": d["stopPrice"], "x": "TRADE", "X": "FILLED", "i": int(o.id), "l": text(abs(q)), "z": text(abs(q)), "L": text(px), "T": int(t * 1000), "R": o.reduce,
                                                                                         "ps": o.bucket or "BOTH", "rp": text(gain), "ot": d["type"], "cp": o.whole}}

    def put(self, name, message) -> None:
        self.ready.append({"stream": name, "data": message} if self.combined else message)

    def hear(self, message) -> dict | None:
        return asked_in(message, self)

    def wait(self) -> float:
        """seconds to the next minute"""
        return max(60.0 - self.core.account.now % 60.0, 0.01)


def names_in(url: str) -> tuple:
    """(names, combined) of a stream's address"""
    u = urllib.parse.urlparse(url)
    if "streams=" in url:
        return url.split("streams=", 1)[1].split("&")[0].split("/"), True
    return [x for x in re.sub(r"^/(public/|market/|private/)?(ws|stream|ws-api/v3)?/?", "", u.path).split("/") if x], "/stream" in u.path


def asked_in(message, stream: Stream) -> dict | None:
    """a program's own request on a stream: SUBSCRIBE"""
    try:
        q = json.loads(message) if isinstance(message, (str, bytes)) else message
    except ValueError:
        return None
    if isinstance(q, dict) and str(q.get("method", "")).upper() == "SUBSCRIBE":
        stream.add(q.get("params") or [])
        return {"result": None, "id": q.get("id")}
    return {"result": None, "id": q.get("id")} if isinstance(q, dict) else None


SOCKETS: dict = {}      # the addresses of other exchanges' sockets -> what makes their stream


def socket_of(url):
    """the stream behind an address, None where nobody here answers"""
    if HOSTS.match(url):
        return Stream(Core(), *names_in(url))
    return next((make(url) for rx, make in SOCKETS.items() if rx.match(url)), None)


class ThreadedWebsocketManager:
    core = Core()

    def __init__(self, api_key=None, api_secret=None, *more, **words):
        self.sockets, self.thread, self.on, self.daemon = {}, None, False, True

    def start(self):
        self.on = True
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def _loop(self):
        while self.on:
            for key, (stream, callback) in list(self.sockets.items()):
                stream.step()
                while stream.ready:
                    callback(stream.ready.popleft())
            time.sleep(max(60.0 - self.core.account.now % 60.0, 0.01))

    def _socket(self, callback, names, combined=False):
        key = "/".join(names) + f"#{len(self.sockets)}"
        self.sockets[key] = (Stream(self.core, names, combined), callback)
        if not self.on:
            self.start()
        return key

    def start_kline_socket(self, callback, symbol, interval="1m", **k):
        return self._socket(callback, [f"{symbol.lower()}@kline_{interval}"])

    start_kline_futures_socket = start_kline_socket

    def start_symbol_ticker_socket(self, callback, symbol, **k):
        return self._socket(callback, [symbol.lower() + "@ticker"])

    start_symbol_ticker_futures_socket = start_symbol_ticker_socket

    def start_symbol_miniticker_socket(self, callback, symbol, **k):
        return self._socket(callback, [symbol.lower() + "@miniTicker"])

    def start_symbol_mark_price_socket(self, callback, symbol, **k):
        return self._socket(callback, [symbol.lower() + "@markPrice"])

    def start_symbol_book_ticker_socket(self, callback, symbol, **k):
        return self._socket(callback, [symbol.lower() + "@bookTicker"])

    def start_trade_socket(self, callback, symbol, **k):
        return self._socket(callback, [symbol.lower() + "@trade"])

    start_aggtrade_socket = start_aggtrade_futures_socket = start_trade_socket

    def start_depth_socket(self, callback, symbol, **k):
        return self._socket(callback, [symbol.lower() + "@depth"])

    def start_miniticker_socket(self, callback, *a, **k):
        return self._socket(callback, ["!miniTicker@arr"])

    start_ticker_socket = start_all_ticker_futures_socket = start_all_mark_price_socket = start_miniticker_socket

    def start_multiplex_socket(self, callback, streams, **k):
        return self._socket(callback, list(streams), True)

    start_futures_multiplex_socket = start_multiplex_socket

    def start_user_socket(self, callback, *a, **k):
        return self._socket(callback, ["listen"])

    start_futures_user_socket = start_margin_socket = start_futures_socket = start_user_socket

    def stop_socket(self, key):
        self.sockets.pop(key, None)

    def stop(self):
        self.on = False

    close = stop

    def join(self, timeout=None):
        if self.thread:
            self.thread.join(timeout)

    def is_alive(self):
        return self.on


class AsyncStream:
    """one socket of BinanceSocketManager, or of the package websockets"""

    def __init__(self, stream: Stream, raw=False):
        self.stream, self.raw, self.said = stream, raw, False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    def __await__(self):
        async def me():
            return self
        return me().__await__()

    async def recv(self):
        while not self.stream.ready:
            await asyncio.sleep(self.stream.wait() if self.said else 0)
            self.said = True
            self.stream.step()
        message = self.stream.ready.popleft()
        return json.dumps(message) if self.raw else message

    async def send(self, message):
        said = self.stream.hear(message)
        if said:
            self.stream.ready.append(said)

    async def ping(self, *a):
        return asyncio.sleep(0)

    pong = ping

    async def close(self, *a, **k):
        pass

    connect = __aenter__
    open, closed = True, False

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.recv()


class BinanceSocketManager:
    core = Core()

    def __init__(self, client=None, *more, **words):
        self.old = ThreadedWebsocketManager()

    def _one(self, *names, combined=False):
        return AsyncStream(Stream(self.core, names, combined))

    def kline_socket(self, symbol, interval="1m", **k):
        return self._one(f"{symbol.lower()}@kline_{interval}")

    kline_futures_socket = kline_socket

    def trade_socket(self, symbol, **k):
        return self._one(symbol.lower() + "@trade")

    aggtrade_socket = aggtrade_futures_socket = trade_socket

    def symbol_ticker_socket(self, symbol, **k):
        return self._one(symbol.lower() + "@ticker")

    symbol_ticker_futures_socket = symbol_ticker_socket

    def symbol_mark_price_socket(self, symbol, **k):
        return self._one(symbol.lower() + "@markPrice")

    def symbol_book_ticker_socket(self, symbol, **k):
        return self._one(symbol.lower() + "@bookTicker")

    def symbol_miniticker_socket(self, symbol, **k):
        return self._one(symbol.lower() + "@miniTicker")

    def depth_socket(self, symbol, **k):
        return self._one(symbol.lower() + "@depth")

    def multiplex_socket(self, streams, **k):
        return self._one(*streams, combined=True)

    futures_multiplex_socket = multiplex_socket

    def user_socket(self, *a, **k):
        return self._one("listen")

    futures_user_socket = futures_socket = margin_socket = user_socket

    def __getattr__(self, name):        # the older package: start_kline_socket(symbol, callback, interval), then start()
        if not name.startswith("start_"):
            raise AttributeError(name)

        def start(*a, **k):
            back = next((x for x in a if callable(x)), k.pop("callback", None))
            return getattr(self.old, name)(back, *[x for x in a if x is not back], **k)
        return start

    def start(self):
        self.old.start()

    def run(self):
        self.old.start()

    def close(self):
        self.old.stop()

    def join(self, timeout=None):
        self.old.join(timeout)

    stop_socket = lambda self, key: self.old.stop_socket(key)       # noqa: E731
    daemon = True


class WebSocketApp:
    """the package websocket-client's, on Binance's streams"""

    def __init__(self, url, header=None, on_open=None, on_message=None, on_error=None, on_close=None, *more, **words):
        self.url, self.on_open, self.on_message, self.on_error, self.on_close, self.keep_running, self.sock = url, on_open, on_message, on_error, on_close, False, None
        self.on_data, self.stream = words.get("on_data"), None

    def _call(self, f, *a):
        if f:
            try:
                f(self, *a)
            except TypeError as e:
                if "positional argument" not in str(e) or e.__traceback__.tb_next is not None:
                    raise
                f(*a)       # a callback of the older package, without the socket

    def send(self, data, *a):
        said = self.stream.hear(data)
        if said:
            self.stream.ready.append(said)

    def run_forever(self, *a, **k):
        stream = socket_of(self.url)
        if stream is None:
            e = ConnectionError(f"no net here: {self.url}")
            self._call(self.on_error, e)
            self._call(self.on_close, None, None)
            time.sleep(60)
            return True
        self.stream, self.keep_running, self.sock = stream, True, Quiet("sock")
        self._call(self.on_open)
        while self.keep_running:
            self.stream.step()
            while self.stream.ready and self.keep_running:
                message = json.dumps(self.stream.ready.popleft())
                try:
                    self._call(self.on_message, message)
                except Exception as e:  # noqa: BLE001 - the package hands a callback's error to on_error and goes on
                    if not self.on_error:
                        raise
                    self._call(self.on_error, e)
            if self.keep_running:
                time.sleep(self.stream.wait())
        self._call(self.on_close, 1000, "")
        return False

    def close(self, *a, **k):
        self.keep_running = False


class WebSocket:
    """websocket.create_connection(...)"""

    def __init__(self, url):
        self.stream, self.said, self.connected = socket_of(url), False, True
        if self.stream is None:
            raise ConnectionError(f"no net here: {url}")

    def recv(self):
        while not self.stream.ready:
            if self.said:
                time.sleep(self.stream.wait())
            self.said = True
            self.stream.step()
        return json.dumps(self.stream.ready.popleft())

    def send(self, message, *a):
        said = self.stream.hear(message)
        if said:
            self.stream.ready.append(said)

    def close(self, *a, **k):
        self.connected = False

    def ping(self, *a):
        pass

    pong = settimeout = ping


# ---- REST
PATHS = {"klines": "klines", "uiKlines": "klines", "continuousKlines": "klines", "markPriceKlines": "klines", "ticker/price": "ticker_price", "avgPrice": "ticker_price", "ticker/24hr": "day_ticker", "ticker/bookTicker": "book_ticker", "depth": "depth", "trades": "recent_trades", "aggTrades": "recent_trades", "historicalTrades": "recent_trades",
         "premiumIndex": "mark", "fundingRate": "funding", "exchangeInfo": "exchange_info", "time": "server_time", "ping": "nothing", "openOrders": "open_orders", "allOrders": "all_orders", "myTrades": "my_trades", "userTrades": "my_trades", "income": "income", "balance": "futures_balance", "positionRisk": "positions", "leverage": "leverage",
         "marginType": "switch", "positionSide/dual": "switch", "allOpenOrders": "cancel_all"}


def rest(method: str, url: str, params=None, data=None):
    """the answer of one of Binance's own addresses: (status, thing), None for any other address"""
    if not HOSTS.match(url):
        return None
    u = urllib.parse.urlparse(url)
    q = dict(urllib.parse.parse_qsl(u.query))
    for more in (params, data):
        if isinstance(more, str):
            more = dict(urllib.parse.parse_qsl(more))
        if isinstance(more, (list, tuple)):
            more = dict(more)
        q.update(more or {})
    q = {k: v for k, v in q.items() if k not in ("signature", "timestamp", "recvWindow", "newOrderRespType") and v is not None}
    path = re.sub(r"^/+(api|fapi|dapi|sapi|papi|futures)/(v\d/)?(um/)?", "", u.path).strip("/")
    core, futures = Core(), bool(re.match(r"/+(fapi|dapi|papi)", u.path))
    try:
        if path == "order":
            return 200, core.new_order(futures=futures, **q) if method == "POST" else core.cancel(**q) if method == "DELETE" else core.get_one(**q)
        if path == "openOrders" and method == "DELETE":
            return 200, core.cancel_all(**q)
        if path == "order/test":
            return 200, {}
        if path in ("order/oco", "orderList/oco"):
            return 200, core.oco(**q)
        if path == "account":
            return 200, core.futures_account() if futures else core.spot_account()
        if path in PATHS:
            return 200, getattr(core, PATHS[path])(**q)
    except BinanceAPIException as e:
        return 400, {"code": e.code, "msg": e.message}
    except (TypeError, KeyError) as e:
        return 400, {"code": -1102, "msg": f"Mandatory parameter was not sent: {e}"}
    return 404, {"code": -5000, "msg": f"Path {u.path} is not available here"}


# ---- binance-connector
CONNECTOR = {"klines": "klines", "ui_klines": "klines", "continuous_klines": "klines", "ticker_price": "ticker_price", "ticker_24hr": "day_ticker", "ticker_24hr_price_change": "day_ticker", "book_ticker": "book_ticker", "depth": "depth", "trades": "recent_trades", "agg_trades": "recent_trades", "mark_price": "mark", "funding_rate": "funding",
             "exchange_info": "exchange_info", "time": "server_time", "ping": "nothing", "avg_price": "ticker_price", "cancel_order": "cancel", "cancel_open_orders": "cancel_all", "get_order": "get_one", "query_order": "get_one", "get_open_orders": "open_orders", "get_orders": "open_orders", "get_all_orders": "all_orders", "my_trades": "my_trades",
             "get_account_trades": "my_trades", "get_income_history": "income", "balance": "futures_balance", "get_position_risk": "positions", "change_leverage": "leverage", "change_margin_type": "switch", "change_position_mode": "switch", "get_position_mode": "switch", "new_oco_order": "oco"}


class Connector:
    core, side = Core(), "spot"

    def __init__(self, *a, **k):
        self.base_url = k.get("base_url", "")

    def account(self, **k):
        return self.core.spot_account() if self.side == "spot" else self.core.futures_account()

    def new_order(self, symbol, side, type, **k):       # noqa: A002
        k.pop("newOrderRespType", None)
        k.pop("recvWindow", None)
        return self._do("new_order", symbol=symbol, side=side, type=type, futures=self.side != "spot", **k)

    def new_order_test(self, *a, **k):
        return {}

    def new_listen_key(self, *a, **k):
        return {"listenKey": "listen"}

    renew_listen_key = new_listen_key

    def _do(self, name, *a, **k):
        try:
            return getattr(self.core, name)(*a, **k)
        except BinanceAPIException as e:
            raise ClientError(400, e.code, e.message, {}) from None

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in CONNECTOR:
            return lambda *a, **k: self._do(CONNECTOR[name], *a, **{x: y for x, y in k.items() if x != "recvWindow"})
        return none_call(name)


class Spot(Connector):
    pass


class UMFutures(Connector):
    side = "futures"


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
        return m

    enums = {**CONSTANTS, **{n: Quiet(n) for n in ("HistoricalKlinesType", "FuturesType", "ContractType", "BinanceSocketType")}}
    errors = {**{n: type(n, (Exception,), {}) for n in ("BinanceWithdrawException", "UnknownDateFormat")}, "BinanceAPIException": BinanceAPIException, "BinanceRequestException": BinanceRequestException, "BinanceOrderException": BinanceOrderException, "BinanceWebsocketUnableToConnect": type("BinanceWebsocketUnableToConnect", (Exception,), {}), "NotImplementedException": type("NotImplementedException", (Exception,), {}),
              **{n: type(n, (BinanceOrderException,), {}) for n in ("BinanceOrderMinAmountException", "BinanceOrderMinPriceException", "BinanceOrderMinTotalException", "BinanceOrderUnknownSymbolException", "BinanceOrderInactiveSymbolException")}}

    def round_step_size(quantity, step_size):
        from decimal import Decimal
        q = Decimal(str(quantity))
        return float(q - q % Decimal(str(step_size)))

    helpers = {"round_step_size": round_step_size, "interval_to_milliseconds": lambda i: FRAMES[i] * 1000 if i in FRAMES else None, "date_to_milliseconds": lambda s: int(moment(s) * 1000), "convert_ts_str": lambda s: None if s is None else int(moment(s) * 1000)}
    sockets = {"ThreadedWebsocketManager": ThreadedWebsocketManager, "BinanceSocketManager": BinanceSocketManager, "ReconnectingWebsocket": AsyncStream}
    top = module("binance", Client=Client, AsyncClient=AsyncClient, **enums, **errors, **helpers, **sockets, DepthCacheManager=Quiet("DepthCacheManager"), __version__="1.0.19")
    module("binance.client", Client=Client, AsyncClient=AsyncClient, BaseClient=BaseClient, **enums, **errors)
    module("binance.async_client", AsyncClient=AsyncClient)
    module("binance.enums", **enums)
    module("binance.exceptions", **errors)
    module("binance.helpers", **helpers)
    module("binance.streams", **sockets)
    out["binance.streams"].__dict__.update({n: enums[n] for n in ("FuturesType", "BinanceSocketType")})
    for p in ("binance.websockets", "binance.threaded_stream", "binance.ws", "binance.ws.streams", "binance.ws.threaded_stream"):
        module(p, **sockets)
    module("binance.depthcache", DepthCacheManager=Quiet("DepthCacheManager"), ThreadedDepthCacheManager=Quiet("ThreadedDepthCacheManager"))
    module("binance.error", ClientError=ClientError, ServerError=type("ServerError", (Exception,), {}), 
           **{n: type(n, (Exception,), {}) for n in ("Error", "ParameterRequiredError", "ParameterValueError", "ParameterTypeError", "ParameterArgumentError", "WebsocketClientError")})
    module("binance.lib")
    module("binance.lib.utils", config_logging=lambda *a, **k: None)
    module("binance.spot", Spot=Spot)
    module("binance.um_futures", UMFutures=UMFutures)
    module("binance.cm_futures", CMFutures=UMFutures)
    module("binance.futures", Futures=UMFutures)
    top.spot, top.Spot = out["binance.spot"], Spot
    module("websocket", WebSocketApp=WebSocketApp, WebSocket=WebSocket, create_connection=lambda url, *a, **k: WebSocket(url), enableTrace=lambda *a, **k: None, setdefaulttimeout=lambda *a: None, WebSocketException=type("WebSocketException", (Exception,), {}),
           WebSocketConnectionClosedException=type("WebSocketConnectionClosedException", (Exception,), {}), WebSocketTimeoutException=type("WebSocketTimeoutException", (Exception,), {}))

    def connect(url, *a, **k):
        stream = socket_of(str(url))
        if stream is None:
            raise ConnectionError(f"no net here: {url}")
        return AsyncStream(stream, raw=True)

    class Server:
        """websockets.serve: a server nobody calls"""

        def __init__(self, *a, **k):
            self.ended = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def __await__(self):
            return self.__aenter__().__await__()

        def close(self, *a, **k):
            self.ended = True

        async def wait_closed(self):
            while not self.ended:
                await asyncio.sleep(3600)

        serve_forever = wait_closed

    broken = type("WebSocketException", (Exception,), {})
    closed, refused = type("ConnectionClosed", (broken,), {"code": 1000, "reason": ""}), type("InvalidHandshake", (broken,), {})
    names = {"connect": connect, "serve": Server, "ConnectionClosed": closed, "ConnectionClosedError": type("ConnectionClosedError", (closed,), {}), "ConnectionClosedOK": type("ConnectionClosedOK", (closed,), {}), "WebSocketException": broken, "WebSocketClientProtocol": AsyncStream,
             "InvalidHandshake": refused, **{n: type(n, (refused,), {}) for n in ("InvalidStatusCode", "InvalidStatus", "InvalidMessage")}, "InvalidURI": type("InvalidURI", (broken,), {})}
    module("websockets", **names)
    module("websockets.exceptions", **names)
    module("websockets.client", **names)
    for name in ("websockets.server", "websockets.asyncio", "websockets.asyncio.client", "websockets.asyncio.server", "websockets.legacy", "websockets.legacy.client", "websockets.legacy.server"):
        module(name, **names)
    return out


def install(account, ask) -> dict:
    made = modules(account, ask)
    sys.modules.update(made)
    return made
