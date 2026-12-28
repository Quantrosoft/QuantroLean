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
"""venue_names.py: exchanges a program asks at their own addresses, with requests and a signature of its own, on the account of exchange.py: Bitget
(api.bitget.com, versions 1 and 2), BingX (open-api.bingx.com), MEXC (contract.mexc.com, api.mexc.com), Gate (api.gateio.ws), KuCoin's futures
(api-futures.kucoin.com) and Delta (api.delta.exchange, api.india.delta.exchange).

One class for each exchange turns its words into an order, a list or a balance of the account and the answer into its shape: the same fields, numbers as
text where it writes text, the order of its candles. What an address of theirs asks that is not known here gets an empty answer.

[CONTRACTS] MEXC, Gate, KuCoin's futures and Delta count a position in contracts; how much of the coin one is (`SIZES`) stands in their public lists
of markets, read on 28.12.2026. Gate's list was out of reach: its size for BTC is the one its documentation names, those of the other coins are assumed.
[TWO-WAY] An order that says which side of the position it opens or closes (tradeSide, positionSide, side 1 to 4) works on a long and a short position
of their own, any other on the one net position.
[CANDLES] BingX gives the newest candle first in version 3 and for spot, the oldest first in version 2; Delta the newest first; the others the oldest."""
from __future__ import annotations

import datetime
import json
import math
import re
import urllib.parse
import uuid

from . import binance_names, exchange as ex
from .bybit_names import Bybit, number, show, true

UTC = datetime.timezone.utc
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000}


class Refusal(Exception):
    """(reason, words): what an exchange does not take"""


def span(text, otherwise: int = 60) -> int:
    """the seconds of a time frame: 1m, 15min, 1H, 4h, 1day, 1Dutc, 1W, 1M, Min15, Hour4, 900"""
    text = str(text or "")
    if text.isdigit():
        return int(text) or otherwise
    n = re.search(r"\d+", text)
    unit = re.search(r"[A-Za-z]+", text)
    if not unit:
        return otherwise
    unit = re.sub("utc$", "", unit[0], flags=re.I)
    unit = "M" if unit == "M" or unit.lower().startswith("mon") else unit[:1].lower()
    return int(n[0] if n else 1) * UNITS.get(unit, otherwise)


def at(value) -> float | None:
    """a moment in seconds, from seconds, thousandths, millionths or a written time"""
    if value in (None, "", 0, "0"):
        return None
    try:
        x = float(value)
    except ValueError:
        t = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=UTC)).timestamp()
    return x / (1e9 if x > 1e17 else 1e6 if x > 1e14 else 1e3 if x > 1e11 else 1)


def json_of(value):
    """a part of a request that is JSON in a text"""
    if isinstance(value, str) and value[:1] in "[{":
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


class Venue(Bybit):
    """an order, the orders and the positions in the terms all of them share"""
    SIZES: dict = {}
    WORDS = {"balance": (400, "insufficient balance"), "quantity": (400, "invalid size"), "price": (400, "invalid price"), "symbol": (400, "invalid symbol"), "reduce": (400, "no position to close"),
             "trigger": (400, "the order would trigger at once"), "order": (400, "order not found")}

    def fail(self, reason, said=""):
        raise Refusal(reason, str(said or reason))

    @staticmethod
    def name(symbol) -> str:
        return re.sub(r"[-_/]", "", re.sub(r"_[A-Z]*CBL$", "", str(symbol or "").upper()))

    def m(self, symbol) -> ex.Market:
        if not symbol or not isinstance(symbol, str):
            self.fail("symbol")
        return self.account.market(self.name(symbol))

    def coin(self, symbol) -> str:
        return re.sub(r"(USDT|USDC|USD|EUR)$", "", self.name(symbol))

    def lot(self, symbol) -> float:
        return self.SIZES.get({"XBT": "BTC"}.get(self.coin(symbol), self.coin(symbol)), 1.0) if self.SIZES else 1.0

    def pair(self, symbol, mark: str) -> str:
        return re.sub(r"(USDT|USDC|USD|EUR)$", mark + r"\1", self.name(symbol))

    def bars(self, symbol, seconds, count=None, since=None, until=None) -> list:
        m = self.m(symbol)
        self.count(m, seconds)
        self.ask((symbol, seconds, str(since), count))
        return m.candles(seconds, count, since, until).tolist()

    def put(self, symbol, way, size=None, price=None, level=None, rising=None, bucket="", reduce=False, whole=False, loss=None, gain=None, spot=False, money=None, tif="gtc", post=False, tag="", **note) -> ex.Order:
        """an order: `price` makes it a limit order, `level` one that waits for a price; `size` in the exchange's own count"""
        if not spot:
            self.futures()
        m, price, level = self.m(symbol), number(price), number(level)
        kind = "limit" if price is not None else "market"
        if level is not None:
            up = level > m.price if rising is None else rising
            kind = ("stop" if up == (way > 0) else "target") + ("_limit" if price is not None else "")
        size = None if whole or number(size) is None else float(size) * self.lot(symbol)
        try:
            o = self.account.order(self.name(symbol), way, size, kind, money=number(money), price=price, stop=level, reduce=reduce and not whole, whole=whole, bucket=bucket, post=post, tif=tif if kind == "limit" else "gtc",
                                   tag=str(tag or ""), note={"asked": symbol, "spot": spot, **note})
            loss, gain = number(loss), number(gain)
            if (loss is not None or gain is not None) and (o.open or o.status == "filled"):
                self.account.attach(o, loss, gain, None, tag="tpsl", note={"asked": symbol, "guard": True})
        except ex.Refused as e:
            self.fail(e.args[0], e.args[-1])
        self.ask()
        return o

    def guard(self, symbol, bucket, way, level, gain: bool, size=None, price=None, tag="") -> ex.Order:
        """a stop or a target of a position that is there: `way` closes it"""
        m, a = self.m(symbol), self.account
        have = a.held(m, bucket)
        if have * way >= 0:
            self.fail("reduce")
        size = number(size)
        try:
            o = a.order(self.name(symbol), way, None if size is None else size * self.lot(symbol), ("target" if gain else "stop") + ("_limit" if number(price) else ""), stop=number(level), price=number(price), whole=size is None,
                        reduce=size is not None, bucket=bucket, group=f"tpsl{m.name}{bucket}", tag=str(tag or "tpsl"), note={"asked": symbol, "guard": True})
        except ex.Refused as e:
            self.fail(e.args[0], e.args[-1])
        self.ask()
        return o

    def flat(self, symbol=None, bucket=None) -> list:
        """close the positions at the market"""
        self.futures()
        out = []
        for p in self.mine(symbol):
            if bucket in (None, p.bucket):
                out.append(self.put(p.name, -1 if p.quantity > 0 else 1, whole=True, bucket=p.bucket))
        return out

    def mine(self, symbol=None) -> list:
        self.futures()
        self.ask(("positions", symbol))
        m = self.m(symbol) if symbol else None
        return [p for p in self.account.positions.values() if p.quantity and (m is None or p.market is m)]

    def told(self, o) -> str:
        """the market of an order or a position as the program wrote it"""
        asked = o.note.get("asked") if isinstance(o, ex.Order) else next((x.note["asked"] for x in reversed(self.account.orders.values()) if x.market is o.market and "asked" in x.note), None)
        return asked or o.name

    def rows(self, open_ones=True, symbol=None, guards=None, spot=None, since=None) -> list:
        """orders, the newest first; `guards`: only those that wait for a price (True) or none of them (False)"""
        self.ask(("orders", symbol))
        m = self.m(symbol) if symbol else None
        found = list(self.account.waiting.values()) if open_ones else [o for o in self.account.orders.values() if open_ones is None or not o.open]
        return [o for o in found if o.status != "held" and (m is None or o.market is m) and (guards is None or guards == (o.stop is not None or o.kind == "trail"))
                and (spot is None or bool(o.note.get("spot")) == spot) and (since is None or o.created >= since)][::-1]

    def find(self, number_=None, tag=None) -> ex.Order:
        self.ask(("order", number_ or tag))
        o = self.account.orders.get(str(number_)) if number_ else next((x for x in reversed(self.account.orders.values()) if tag and x.tag == str(tag)), None)
        if o is None:
            self.fail("order")
        return o

    def stop(self, number_=None, tag=None) -> ex.Order:
        o = self.find(number_, tag)
        if not o.open:
            self.fail("order")
        self.account.cancel(o.id)
        return o

    def stop_all(self, symbol=None, guards=None) -> list:
        found = self.rows(True, symbol, guards)
        for o in found:
            self.account.cancel(o.id)
        return found

    def change(self, o, size=None, price=None, level=None) -> None:
        if not o.open:
            self.fail("order")
        o.quantity = o.quantity if number(size) is None else float(size) * self.lot(o.name)
        o.price = o.price if number(price) is None else float(price)
        o.stop = o.stop if number(level) is None else float(level)

    def n(self, o, quantity=None):
        """a quantity in the exchange's own count"""
        x = abs(o.quantity if quantity is None else quantity) / self.lot(o.name)
        return round(x) if self.SIZES else x

    def fills_of(self, symbol=None, order=None, limit=100) -> list:
        self.ask(("fills", symbol))
        m = self.m(symbol) if symbol else None
        return [f for f in self.account.fills if (m is None or f[0].market is m) and (not order or f[0].id == str(order))][::-1][:int(limit or 100)]

    def day(self, symbol) -> dict:
        d = self.day_ticker(symbol)
        m = self.m(symbol)
        out = {k: float(d[k]) for k in ("lastPrice", "openPrice", "highPrice", "lowPrice", "volume", "quoteVolume")}
        return out | {"bid": m.price - m.tick / 2, "ask": m.price + m.tick / 2, "change": out["lastPrice"] / out["openPrice"] - 1, "tick": m.tick, "step": m.step}

    def book(self, symbol, n=20) -> tuple:
        d = self.depth(symbol, int(number(n) or 20))
        lot = self.lot(symbol)
        side = lambda rows: [(float(p), max(1, round(float(q) / lot)) if self.SIZES else float(q)) for p, q in rows]      # noqa: E731
        return side(d["bids"]), side(d["asks"])

    def worth(self) -> dict:
        a = self.account
        free = max(a.free(), 0.0)
        return {"equity": a.equity(), "cash": a.cash, "free": free, "bound": a.bound(), "gain": a.equity() - a.cash if not a.spot else 0.0, "held": max(a.cash - (a.bound() if a.spot else 0.0) - free, 0.0)}

    def next_funding(self) -> int:
        return (int(self.account.now) // 28800 + 1) * 28800000

    def moment_text(self, t) -> str:
        return datetime.datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def digits(x: float) -> int:
    return max(0, -math.floor(math.log10(x) + 1e-9))


# ---------------------------------------------------------------- Bitget
class Bitget(Venue):
    WORDS = {"balance": ("40762", "The order amount exceeds the balance"), "quantity": ("40808", "Parameter verification exception size"), "price": ("40808", "Parameter verification exception price"),
             "symbol": ("40034", "Parameter symbol does not exist"), "reduce": ("22002", "No position to close"), "trigger": ("43035", "The trigger price is on the wrong side"), "order": ("43001", "The order does not exist")}

    def side(self, q) -> tuple:
        """(direction, the position it works on, closing)"""
        side, trade = str(q.get("side") or "").lower(), str(q.get("tradeSide") or "").lower()
        old = re.fullmatch(r"(open|close)_(long|short)", side)
        if old:
            trade, side = old[1], "buy" if old[2] == "long" else "sell"
        buy = side.startswith("buy")
        if trade in ("open", "close") and getattr(self.account, "one_way", None) is not True:       # [TWO-WAY] closing a long is said "buy", "close"
            self.account.hedge = True
            return (1 if buy == (trade == "open") else -1), "LONG" if buy else "SHORT", trade == "close"
        return (1 if buy else -1), "", str(q.get("reduceOnly") or "").upper() in ("YES", "TRUE")

    def held_side(self, q) -> tuple:
        """(bucket, the way that closes) of holdSide: long and short, or buy and sell of the one net position"""
        side = str(q.get("holdSide") or q.get("posSide") or "").lower()
        a, m = self.account, self.m(q.get("symbol"))
        if side in ("long", "short") and a.held(m, side.upper()):
            return side.upper(), -1 if side == "long" else 1
        return "", -1 if a.held(m, "") > 0 else 1

    # ---- prices
    def mix_candles(self, q):
        rows = self.bars(q.get("symbol"), span(q.get("granularity")), min(int(q.get("limit") or 100), 1000), at(q.get("startTime")), at(q.get("endTime")))
        return [[str(int(t * 1000)), show(o), show(h), show(lo), show(c), show(v), show(v * c)] for t, o, h, lo, c, v in rows]

    def spot_candles(self, q):
        if q.get("period"):       # version 1
            return [{"ts": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4], "baseVol": r[5], "quoteVol": r[6], "usdtVol": r[6]} for r in self.mix_candles({**q, "granularity": q["period"], "startTime": q.get("after"), "endTime": q.get("before")})]
        return [r + r[-1:] for r in self.mix_candles(q)]

    def one_ticker(self, symbol) -> dict:
        d, now = self.day(symbol), str(self.ms())
        last, bid, ask, change = show(d["lastPrice"]), show(d["bid"]), show(d["ask"]), show(round(d["change"], 5))
        return {"symbol": symbol, "lastPr": last, "askPr": ask, "bidPr": bid, "bidSz": "10", "askSz": "10", "high24h": show(d["highPrice"]), "low24h": show(d["lowPrice"]), "ts": now, "change24h": change, "baseVolume": show(d["volume"]),
                "quoteVolume": show(d["quoteVolume"]), "usdtVolume": show(d["quoteVolume"]), "openUtc": show(d["openPrice"]), "changeUtc24h": change, "indexPrice": last, "fundingRate": "0", "holdingAmount": "100000", "open24h": show(d["openPrice"]),
                "open": show(d["openPrice"]), "markPrice": last, "last": last, "close": last, "bestAsk": ask, "bestBid": bid, "buyOne": bid, "sellOne": ask, "timestamp": now, "priceChangePercent": change, "chgUtc": change, "quoteVol": show(d["quoteVolume"]),
                "baseVol": show(d["volume"]), "usdtVol": show(d["quoteVolume"])}

    def ticker(self, q):
        got = self.one_ticker(q.get("symbol"))
        return got if q.get("_old") else [got]

    def tickers(self, q):
        return [self.one_ticker(s) for s in ([q["symbol"]] if q.get("symbol") else self.all())]

    def contracts(self, q):
        out = []
        for s in [q["symbol"]] if q.get("symbol") else self.all():
            m, coin = self.account.look(self.name(s)), self.coin(s)
            places = str(digits(m.tick))
            out.append({"symbol": s, "symbolName": self.name(s), "baseCoin": coin, "quoteCoin": self.name(s)[len(coin):], "buyLimitPriceRatio": "0.05", "sellLimitPriceRatio": "0.05", "feeRateUpRatio": "0.005", "makerFeeRate": "0.0002",
                        "takerFeeRate": "0.0006", "openCostUpRatio": "0.01", "supportMarginCoins": ["USDT"], "minTradeNum": show(m.step), "priceEndStep": show(round(m.tick * 10 ** int(places))), "volumePlace": str(digits(m.step)), "pricePlace": places,
                        "sizeMultiplier": show(m.step), "symbolType": "perpetual", "minTradeUSDT": "5", "symbolStatus": "normal", "fundInterval": "8", "minLever": "1", "maxLever": "125", "maxMarketOrderQty": "1000", "maxOrderQty": "10000"})
        return out

    def symbols(self, q):
        out = []
        for s in [q["symbol"]] if q.get("symbol") else self.all():
            m, coin = self.account.look(self.name(s)), self.coin(s)
            out.append({"symbol": s, "symbolName": self.name(s), "baseCoin": coin, "quoteCoin": self.name(s)[len(coin):], "minTradeAmount": "0", "maxTradeAmount": "9000000000", "takerFeeRate": "0.002", "makerFeeRate": "0.002",
                        "pricePrecision": str(digits(m.tick)), "quantityPrecision": str(digits(m.step)), "priceScale": str(digits(m.tick)), "quantityScale": str(digits(m.step)), "quotePrecision": "8", "status": "online", "minTradeUSDT": "1",
                        "buyLimitPriceRatio": "0.05", "sellLimitPriceRatio": "0.05"})
        return out

    def merged(self, q):
        bids, asks = self.book(q.get("symbol"), min(int(number(q.get("limit")) or 20), 100) if str(q.get("limit") or "").isdigit() else 20)
        text = not q.get("_mix")
        rows = lambda side: [[show(p), show(n)] if text else [p, n] for p, n in side]     # noqa: E731
        return {"asks": rows(asks), "bids": rows(bids), "ts": str(self.ms()), "timestamp": str(self.ms()), "scale": "0.1", "precision": "scale0", "isMaxPrecision": "NO"}

    def funding(self, q):
        self.ask()
        got = {"symbol": q.get("symbol"), "fundingRate": "0", "fundingRateInterval": "8", "nextUpdate": str(self.next_funding()), "nextFundingTime": str(self.next_funding()), "ratePeriod": "8", "fundingTime": str(self.next_funding())}
        return got if q.get("_old") else [got]

    def interest(self, q):
        self.ask()
        return {"openInterestList": [{"symbol": q.get("symbol"), "size": "100000"}], "symbol": q.get("symbol"), "amount": "100000", "ts": str(self.ms())}

    def price_of(self, q):
        self.ask()
        p = show(self.m(q.get("symbol")).price)
        return [{"symbol": q.get("symbol"), "price": p, "indexPrice": p, "markPrice": p, "ts": str(self.ms())}]

    def tape(self, q):
        return [{"tradeId": str(t.get("id", 1)), "price": t["price"], "size": t["qty"], "side": "Sell" if t.get("isBuyerMaker") else "Buy", "ts": str(t["time"]), "symbol": q.get("symbol")} for t in self.recent_trades(q.get("symbol"), min(int(q.get("limit") or 100), 500))]

    # ---- orders
    def place(self, q):       # noqa: A003
        way, bucket, closing = self.side(q)
        force = str(q.get("force") or q.get("timeInForceValue") or q.get("timeInForce") or "gtc").lower()
        o = self.put(q.get("symbol"), way, q.get("size"), q.get("price") if str(q.get("orderType")).lower() == "limit" else None, bucket=bucket, reduce=closing, loss=q.get("presetStopLossPrice"),
                     gain=q.get("presetStopSurplusPrice") or q.get("presetTakeProfitPrice"), tif=force if force in ("ioc", "fok") else "gtc", post="post" in force, tag=q.get("clientOid"), side=str(q.get("side")).lower(), trade=str(q.get("tradeSide") or ""))
        return {"orderId": o.id, "clientOid": o.tag or o.id}

    def spot_place(self, q):
        way, limit = 1 if str(q.get("side")).lower() == "buy" else -1, str(q.get("orderType")).lower() == "limit"
        size, force = q.get("size") or q.get("quantity"), str(q.get("force") or "gtc").lower()
        in_money = way > 0 and not limit
        o = self.put(q.get("symbol"), way, None if in_money else size, q.get("price") if limit else None, spot=True, money=size if in_money else None, tif=force if force in ("ioc", "fok") else "gtc", post="post" in force,
                     tag=q.get("clientOid") or q.get("clientOrderId"), side=str(q.get("side")).lower())
        return {"orderId": o.id, "clientOid": o.tag or o.id, "clientOrderId": o.tag or o.id}

    def many(self, q):
        done, not_done = [], []
        for one in q.get("orderList") or q.get("orderDataList") or q.get("dataList") or []:
            try:
                done.append((self.place if q.get("_mix") else self.spot_place)({**q, **one}))
            except Refusal as e:
                not_done.append({"orderId": "", "clientOid": one.get("clientOid", ""), "errorMsg": self.WORDS[e.args[0]][1], "errorCode": self.WORDS[e.args[0]][0]})
        return {"successList": done, "failureList": not_done}

    def protect(self, q):       # noqa: D102 - a stop or a target of a position
        plan = str(q.get("planType") or "")
        bucket, way = self.held_side(q)
        if plan == "moving_plan":
            o = self.put(q.get("symbol"), way, q.get("size"), None, q.get("triggerPrice"), bucket=bucket, reduce=True, tag=q.get("clientOid"))
        else:
            price = q.get("executePrice")
            o = self.guard(q.get("symbol"), bucket, way, q.get("triggerPrice"), "profit" in plan, None if plan.startswith("pos") else q.get("size"), price, q.get("clientOid"))
        return {"orderId": o.id, "clientOid": o.tag}

    def protect_both(self, q):
        bucket, way = self.held_side(q)
        out = []
        for level, gain in ((q.get("stopSurplusTriggerPrice"), True), (q.get("stopLossTriggerPrice"), False)):
            if number(level):
                out.append(self.guard(q.get("symbol"), bucket, way, level, gain))
        return [{"orderId": o.id, "clientOid": o.tag} for o in out]

    def plan(self, q):
        way, bucket, closing = self.side(q)
        o = self.put(q.get("symbol"), way, q.get("size"), (q.get("price") or q.get("executePrice")) if str(q.get("orderType")).lower() == "limit" else None, q.get("triggerPrice"), bucket=bucket, reduce=closing,
                     loss=q.get("stopLossTriggerPrice") or q.get("presetStopLossPrice"), gain=q.get("stopSurplusTriggerPrice") or q.get("presetTakeProfitPrice"), tag=q.get("clientOid"), side=str(q.get("side")).lower())
        return {"orderId": o.id, "clientOid": o.tag or o.id}

    def drop(self, q):
        ids = [x.get("orderId") if isinstance(x, dict) else x for x in q.get("orderIdList") or q.get("orderIds") or []] or ([q["orderId"]] if q.get("orderId") else [])
        if not ids and not q.get("clientOid"):
            return self.drop_all(q)
        done = [self.stop(i) for i in ids] or [self.stop(None, q.get("clientOid"))]
        rows = [{"orderId": o.id, "clientOid": o.tag or o.id} for o in done]
        return {**rows[0], "successList": rows, "failureList": []}

    def drop_all(self, q):
        return {"successList": [{"orderId": o.id, "clientOid": o.tag or o.id} for o in self.stop_all(q.get("symbol"), False)], "failureList": [], "result": True}

    def drop_plans(self, q):
        if q.get("orderId") or q.get("orderIdList") or q.get("clientOid"):
            return self.drop(q)
        return {"successList": [{"orderId": o.id, "clientOid": o.tag or o.id} for o in self.stop_all(q.get("symbol"), True)], "failureList": []}

    def leave(self, q):
        bucket = str(q.get("holdSide") or "").upper()
        done = self.flat(q.get("symbol"), bucket if bucket in ("LONG", "SHORT") and self.account.hedge else None)
        return {"successList": [{"orderId": o.id, "clientOid": o.id, "symbol": self.told(o)} for o in done], "failureList": []}

    def modify(self, q):
        o = self.find(q.get("orderId"), q.get("clientOid"))
        self.change(o, q.get("newSize") or q.get("size"), q.get("newPrice") or q.get("executePrice"), q.get("newTriggerPrice") or q.get("triggerPrice"))
        return {"orderId": o.id, "clientOid": o.tag or o.id}

    def row(self, o) -> dict:
        state, late = "live" if o.open else "filled" if o.status == "filled" else "canceled", str(int(o.updated * 1000))
        gain = sum(f[4] for f in self.account.fills if f[0] is o)
        return {"symbol": self.told(o), "size": show(o.quantity), "orderId": o.id, "clientOid": o.tag or o.id, "clientOrderId": o.tag or o.id, "baseVolume": show(o.filled), "fillQuantity": show(o.filled), "filledQty": show(o.filled), "priceAvg": show(o.average) if o.filled else "",
                "fillPrice": show(o.average), "fee": "0", "price": show(o.price or 0), "quantity": show(o.quantity), "state": state, "status": state, "side": o.note.get("side") or ("buy" if o.side > 0 else "sell"),
                "force": o.tif, "timeInForce": o.tif, "totalProfits": show(gain), "posSide": o.bucket.lower() or "net", "marginCoin": "USDT", "quoteVolume": show(o.filled * o.average), "filledAmount": show(o.filled * o.average), "orderType": "limit" if o.price else "market",
                "leverage": show(self.account.leverage), "marginMode": "crossed", "reduceOnly": "YES" if o.reduce or o.whole else "NO", "tradeSide": o.note.get("trade") or ("close" if o.reduce or o.whole else "open"), "posMode": self.mode(), "orderSource": "api",
                "cTime": str(int(o.created * 1000)), "uTime": late}

    def plan_row(self, o) -> dict:
        kind = {"target": "profit", "stop": "loss"}.get(o.kind.split("_")[0], "moving")
        return self.row(o) | {"planType": f"{'pos_' if o.whole else ''}{kind}{'' if o.whole else '_plan'}" if o.reduce or o.whole else "normal_plan", "triggerPrice": show(o.stop or 0), "triggerType": "mark_price", "executePrice": show(o.price or 0),
                              "planStatus": "live" if o.open else "executed", "status": "live" if o.open else "not_trigger"}

    def mode(self) -> str:
        return "hedge_mode" if self.account.hedge else "one_way_mode"

    def listed(self, rows, q):
        if q.get("_old") or not q.get("_mix"):
            return rows
        return {"entrustedList": rows, "endId": rows[-1]["orderId"] if rows else ""}

    def pending(self, q):
        rows = [self.row(o) for o in self.rows(True, q.get("symbol"), False) if not q.get("orderId") or o.id == str(q["orderId"])]
        return self.listed(rows, q)

    def plans(self, q):
        return self.listed([self.plan_row(o) for o in self.rows(True, q.get("symbol"), True)], q)

    def history(self, q):
        some = [o for o in self.rows(False, q.get("symbol"), None, None, at(q.get("startTime"))) if not q.get("orderId") or o.id == str(q["orderId"])][:int(q.get("limit") or 100)]
        rows = [self.row(o) for o in some]
        return {"orderList": rows, "endId": ""} if q.get("_old") and q.get("_mix") else self.listed(rows, q)

    def detail(self, q):
        return self.row(self.find(q.get("orderId"), q.get("clientOid")))

    def spot_detail(self, q):
        return [self.detail(q)]

    def fills(self, q):
        rows = [{"tradeId": str(uuid.uuid5(uuid.NAMESPACE_OID, o.id).int % 10 ** 18), "symbol": self.told(o), "orderId": o.id, "price": show(px), "priceAvg": show(px), "baseVolume": show(abs(x)), "sizeQty": show(abs(x)), "size": show(abs(x)),
                 "amount": show(abs(x) * px), "quoteVolume": show(abs(x) * px), "side": "buy" if x > 0 else "sell", "profit": show(gain), "tradeSide": o.note.get("trade") or ("close" if gain else "open"), "feeDetail": [{"feeCoin": "USDT", "totalFee": "0"}],
                 "cTime": str(int(t * 1000)), "uTime": str(int(t * 1000))} for o, t, x, px, gain in self.fills_of(q.get("symbol"), q.get("orderId"), q.get("limit"))]
        return {"fillList": rows, "endId": ""} if q.get("_mix") and not q.get("_old") else rows

    # ---- positions and money
    def places(self, q):
        out = []
        for p in self.mine(q.get("symbol") or None):
            size, gain, own = abs(p.quantity), self.account.profit(p), self.closing(p.market, p.bucket)
            margin, at_ = size * p.average / self.account.leverage, str(int(p.since * 1000))
            out.append({"marginCoin": "USDT", "symbol": self.told(p), "holdSide": "long" if p.quantity > 0 else "short", "openDelegateSize": "0", "marginSize": show(margin), "margin": show(margin), "available": show(size), "locked": "0", "total": show(size),
                        "leverage": show(self.account.leverage), "achievedProfits": "0", "openPriceAvg": show(p.average), "averageOpenPrice": show(p.average), "marginMode": "crossed", "posMode": self.mode(), "holdMode": self.mode(), "unrealizedPL": show(gain),
                        "liquidationPrice": "0", "keepMarginRate": "0.004", "maintenanceMarginRate": "0.004", "markPrice": show(p.market.price), "marketPrice": show(p.market.price), "marginRatio": "0.01", "breakEvenPrice": show(p.average), "totalFee": "0",
                        "deductedFee": "0", "takeProfit": show(own["target"].stop) if "target" in own else "", "stopLoss": show(own["stop"].stop) if "stop" in own else "", "takeProfitId": own["target"].id if "target" in own else "",
                        "stopLossId": own["stop"].id if "stop" in own else "", "autoMargin": "off", "cTime": at_, "uTime": at_})
        return out

    def past_places(self, q):
        rows = [{"positionId": o.id, "marginCoin": "USDT", "symbol": self.told(o), "holdSide": "short" if x > 0 else "long", "openAvgPrice": show(px - gain / -x), "closeAvgPrice": show(px), "marginMode": "crossed", "openTotalPos": show(abs(x)),
                 "closeTotalPos": show(abs(x)), "pnl": show(gain), "netProfit": show(gain), "totalFunding": "0", "openFee": "0", "closeFee": "0", "ctime": str(int(t * 1000)), "cTime": str(int(t * 1000)), "uTime": str(int(t * 1000)), "utime": str(int(t * 1000))}
                for o, t, x, px, gain in self.fills_of(q.get("symbol"), None, 1000) if gain][:int(q.get("limit") or 20)]
        return {"list": rows, "endId": ""}

    def money_row(self) -> dict:
        w, lever = self.worth(), show(self.account.leverage)
        free, equity = show(w["free"]), show(w["equity"])
        return {"marginCoin": "USDT", "locked": "0", "available": free, "crossedMaxAvailable": free, "crossMaxAvailable": free, "isolatedMaxAvailable": free, "fixedMaxAvailable": free, "maxTransferOut": free, "accountEquity": equity, "equity": equity,
                "usdtEquity": equity, "btcEquity": "0", "crossedRiskRate": "0", "crossedMarginLeverage": lever, "crossMarginLeverage": lever, "isolatedLongLever": lever, "isolatedShortLever": lever, "fixedLongLeverage": lever, "fixedShortLeverage": lever,
                "marginMode": "crossed", "posMode": self.mode(), "holdMode": self.mode(), "unrealizedPL": show(w["gain"]), "crossedUnrealizedPL": show(w["gain"]), "coupon": "0"}

    def money_one(self, q):
        self.futures()
        self.ask("account")
        return self.money_row()

    def money_all(self, q):
        return [self.money_one(q)]

    def assets(self, q):
        self.ask("assets")
        rows = [{"coin": c, "coinName": c, "available": show(free), "frozen": show(held), "locked": "0", "lock": "0", "limitAvailable": "0", "uTime": str(self.ms())} for c, (free, held) in self.purse().items()]
        want = str(q.get("coin") or "").upper()
        return [r for r in rows if r["coin"] == want] or [{**rows[0], "coin": want, "coinName": want, "available": "0", "frozen": "0"}] if want else rows

    def lever(self, q):
        self.futures()
        x = number(q.get("leverage") or q.get("longLeverage") or q.get("shortLeverage"))
        if x:
            self.account.leverage = max(min(x, 125.0), 1.0)
        said = show(self.account.leverage)
        return {"symbol": q.get("symbol"), "marginCoin": "USDT", "longLeverage": said, "shortLeverage": said, "crossMarginLeverage": said, "marginMode": q.get("marginMode") or "crossed"}

    def set_mode(self, q):
        self.futures()
        said = str(q.get("posMode") or q.get("holdMode") or "")
        self.account.one_way = said in ("one_way_mode", "single_hold")
        self.account.hedge = not self.account.one_way
        return {"posMode": self.mode()}

    def clock(self, q):
        self.ask()
        return self.ms() if q.get("_old") else {"serverTime": str(self.ms())}

    def nothing(self, q):
        self.ask()
        return {}

    MIX = {"market/candles": "mix_candles", "market/historycandles": "mix_candles", "market/historymarkcandles": "mix_candles", "market/historyindexcandles": "mix_candles", "market/ticker": "ticker", "market/tickers": "tickers", "market/contracts": "contracts",
           "market/mergedepth": "merged", "market/orderbook": "merged", "market/depth": "merged", "market/currentfundrate": "funding", "market/historyfundrate": "funding", "market/fundingtime": "funding", "market/openinterest": "interest", "market/symbolprice": "price_of",
           "market/markprice": "price_of", "market/fills": "tape", "market/fillshistory": "tape", "account/account": "money_one", "account/accounts": "money_all", "account/setleverage": "lever", "account/setmarginmode": "lever", "account/setpositionmode": "set_mode",
           "position/singleposition": "places", "position/allposition": "places", "position/historyposition": "past_places", "order/placeorder": "place", "order/batchplaceorder": "many", "order/batchorders": "many", "order/cancelorder": "drop",
           "order/batchcancelorders": "drop", "order/cancelbatchorders": "drop", "order/cancelallorders": "drop_all", "order/cancelsymbolorders": "drop_all", "order/closepositions": "leave", "order/closeallpositions": "leave", "order/modifyorder": "modify",
           "order/detail": "detail", "order/orderspending": "pending", "order/current": "pending", "order/margincoincurrent": "pending", "order/ordershistory": "history", "order/history": "history", "order/historyproducttype": "history", "order/fills": "fills",
           "order/fillhistory": "fills", "order/allfills": "fills", "order/placetpslorder": "protect", "order/placepostpslorder": "protect_both", "plan/placetpsl": "protect", "plan/placepositionstpsl": "protect", "order/placeplanorder": "plan", "plan/placeplan": "plan",
           "order/cancelplanorder": "drop_plans", "plan/cancelplan": "drop_plans", "plan/cancelallplan": "drop_plans", "plan/cancelsymbolplan": "drop_plans", "order/modifytpslorder": "modify", "order/modifyplanorder": "modify", "plan/modifytpslplan": "modify",
           "order/ordersplanpending": "plans", "plan/currentplan": "plans"}
    SPOT = {"market/candles": "spot_candles", "market/historycandles": "spot_candles", "market/ticker": "ticker", "market/tickers": "tickers", "market/orderbook": "merged", "market/mergedepth": "merged", "market/depth": "merged", "market/fills": "tape",
            "public/symbols": "symbols", "public/products": "symbols", "public/product": "symbols", "account/assets": "assets", "account/assetslite": "assets", "trade/placeorder": "spot_place", "trade/orders": "spot_place", "trade/batchorders": "many",
            "trade/cancelorder": "drop", "trade/batchcancelorder": "drop", "trade/cancelsymbolorder": "drop_all", "trade/orderinfo": "spot_detail", "trade/unfilledorders": "pending", "trade/openorders": "pending", "trade/historyorders": "history", "trade/history": "history",
            "trade/fills": "fills", "public/time": "clock"}

    def answer(self, method, path, q):
        found = re.match(r"(?:v2/)?(mix|spot|public)/(?:v1/)?(.*)", path)
        old = not path.startswith("v2/")
        if not found:
            return 200, {"code": "00000", "msg": "success", "requestTime": self.ms(), "data": {}}
        area, key = found[1], re.sub("(-?v2)$", "", found[2].strip("/").lower().replace("_", "-")).replace("-", "")
        how = "clock" if area == "public" else (self.MIX if area == "mix" else self.SPOT).get(key, "nothing")
        q = {**q, "_old": old, "_mix": area == "mix"}
        try:
            said = getattr(self, how)(q)
        except Refusal as e:
            code, words = self.WORDS[e.args[0]]
            return 400, {"code": code, "msg": words, "requestTime": self.ms(), "data": None}
        if old and how == "mix_candles":
            return 200, said
        return 200, {"code": "00000", "msg": "success", "requestTime": self.ms(), "data": said}


# ---------------------------------------------------------------- BingX
class Bingx(Venue):
    WORDS = {"balance": (101204, "Insufficient margin"), "quantity": (109400, "Invalid parameters, quantity"), "price": (109400, "Invalid parameters, price"), "symbol": (109425, "This pair does not exist"), "reduce": (101205, "No position to close"),
             "trigger": (110411, "Invalid trigger price"), "order": (109421, "The order does not exist")}

    def bucket(self, q) -> str:
        side = str(q.get("positionSide") or "BOTH").upper()
        if side in ("LONG", "SHORT"):
            self.account.hedge = True
            return side
        return ""

    def place(self, q):
        way, bucket, kind = 1 if str(q.get("side")).upper() == "BUY" else -1, self.bucket(q), str(q.get("type") or "MARKET").upper()
        closing = true(q.get("reduceOnly")) or bucket and (way < 0) == (bucket == "LONG")
        limit = kind in ("LIMIT", "STOP", "TAKE_PROFIT", "TRIGGER_LIMIT")
        whole = true(q.get("closePosition"))
        level = q.get("stopPrice") if "STOP" in kind or "PROFIT" in kind or "TRIGGER" in kind else None
        guard = {k: json_of(q.get(k)) for k in ("stopLoss", "takeProfit")}
        guard = {k: v.get("stopPrice") if isinstance(v, dict) else v for k, v in guard.items()}
        force = str(q.get("timeInForce") or "GTC").upper()
        if kind.startswith("TRAILING"):
            return self.trailing(q, way, bucket)
        size, money = q.get("quantity"), q.get("quoteOrderQty")
        if number(size) is None and number(money):
            size = float(money) / self.m(q.get("symbol")).price
        rising = None if level is None or "TRIGGER" in kind else (way > 0) == ("STOP" in kind)
        o = self.put(q.get("symbol"), way, size, q.get("price") if limit else None, level, rising, bucket, bool(closing), whole, guard["stopLoss"], guard["takeProfit"], tif={"IOC": "ioc", "FOK": "fok"}.get(force, "gtc"), post=force == "POSTONLY",
                     tag=q.get("clientOrderID") or q.get("clientOrderId"), type=kind)
        return {"order": self.row(o)}

    def trailing(self, q, way, bucket):
        a, share = self.account, number(q.get("priceRate"))
        try:
            o = a.order(self.name(q.get("symbol")), way, number(q.get("quantity")), "trail", trail_percent=share * (100 if share <= 1 else 1) if share else None, trail=None if share else number(q.get("price")), reduce=True, bucket=bucket,
                        tag=str(q.get("clientOrderID") or ""), note={"asked": q.get("symbol"), "type": "TRAILING_STOP_MARKET"}, **({"activation": number(q["activationPrice"])} if number(q.get("activationPrice")) else {}))
        except ex.Refused as e:
            self.fail(e.args[0], e.args[-1])
        self.ask()
        return {"order": self.row(o)}

    def row(self, o) -> dict:
        kind = o.note.get("type") or {"stop": "STOP_MARKET", "target": "TAKE_PROFIT_MARKET", "limit": "LIMIT", "trail": "TRAILING_STOP_MARKET"}.get(o.kind, "MARKET")
        gain = sum(f[4] for f in self.account.fills if f[0] is o)
        number_ = int(o.id) if o.id.isdigit() else o.id
        return {"symbol": self.told(o), "orderId": number_, "orderID": o.id, "side": "BUY" if o.side > 0 else "SELL", "positionSide": o.bucket or "BOTH", "type": kind, "origQty": show(o.quantity), "quantity": show(o.quantity), "price": show(o.price or 0),
                "executedQty": show(o.filled), "avgPrice": show(o.average), "cumQuote": show(o.filled * o.average), "cummulativeQuoteQty": show(o.filled * o.average), "stopPrice": show(o.stop or 0), "profit": show(gain), "commission": "0",
                "status": "NEW" if o.open else {"filled": "FILLED", "rejected": "REJECTED"}.get(o.status, "CANCELLED"), "time": int(o.created * 1000), "updateTime": int(o.updated * 1000), "transactTime": int(o.updated * 1000), "clientOrderId": o.tag,
                "clientOrderID": o.tag, "leverage": f"{self.account.leverage:g}X", "reduceOnly": o.reduce or o.whole, "closePosition": o.whole, "workingType": "MARK_PRICE", "timeInForce": o.tif.upper()}

    def order(self, method, q):
        number_, tag = q.get("orderId") or q.get("orderID"), q.get("clientOrderId") or q.get("clientOrderID")
        if method == "POST":
            return self.place(q)
        return {"order": self.row(self.stop(number_, tag) if method == "DELETE" else self.find(number_, tag))}

    def places(self, q):
        out = []
        for p in self.mine(q.get("symbol") or None):
            size, gain = abs(p.quantity), self.account.profit(p)
            margin = size * p.average / self.account.leverage
            out.append({"symbol": self.told(p), "positionId": str(int(p.since * 1000)), "positionSide": "LONG" if p.quantity > 0 else "SHORT", "isolated": False, "positionAmt": show(size), "availableAmt": show(size), "unrealizedProfit": show(gain),
                        "realisedProfit": "0", "initialMargin": show(margin), "margin": show(margin + gain), "avgPrice": show(p.average), "liquidationPrice": 0.0, "leverage": round(self.account.leverage), "positionValue": show(size * p.market.price),
                        "markPrice": show(p.market.price), "riskRate": "0.01", "maxMarginReduction": "0", "pnlRatio": show(gain / margin), "updateTime": int(p.since * 1000), "onlyOnePosition": not self.account.hedge, "currency": "USDT"})
        return out

    def money(self, version):
        self.futures()
        self.ask("balance")
        w = self.worth()
        row = {"userId": "1", "asset": "USDT", "balance": show(w["cash"]), "equity": show(w["equity"]), "unrealizedProfit": show(w["gain"]), "realisedProfit": show(w["cash"] - self.account.first), "availableMargin": show(w["free"]),
               "usedMargin": show(w["bound"]), "freezedMargin": "0", "shortUid": "1"}
        return [row] if version == "v3" else {"balance": row}

    def one_ticker(self, symbol) -> dict:
        d = self.day(symbol)
        return {"symbol": symbol, "priceChange": show(d["lastPrice"] - d["openPrice"]), "priceChangePercent": f"{d['change'] * 100:.2f}", "lastPrice": show(d["lastPrice"]), "lastQty": "1", "highPrice": show(d["highPrice"]), "lowPrice": show(d["lowPrice"]),
                "volume": show(d["volume"]), "quoteVolume": show(d["quoteVolume"]), "openPrice": show(d["openPrice"]), "openTime": self.ms() - 86400000, "closeTime": self.ms(), "askPrice": show(d["ask"]), "askQty": "10", "bidPrice": show(d["bid"]), "bidQty": "10"}

    def names(self) -> list:
        return [self.pair(s, "-") for s in self.all()]

    def rules(self, s) -> dict:
        m = self.account.look(self.name(s))
        return {"contractId": "1", "symbol": s, "size": show(m.step), "quantityPrecision": digits(m.step), "pricePrecision": digits(m.tick), "feeRate": 0.0005, "makerFeeRate": 0.0002, "takerFeeRate": 0.0005, "tradeMinLimit": 0, "tradeMinQuantity": m.step,
                "tradeMinUSDT": 2, "currency": "USDT", "asset": self.coin(s), "status": 1, "apiStateOpen": "true", "apiStateClose": "true", "maxLongLeverage": 125, "maxShortLeverage": 125, "displayName": s}

    def candles(self, q):
        return self.bars(q.get("symbol"), span(q.get("interval")), min(int(q.get("limit") or 500), 1440), at(q.get("startTime")), at(q.get("endTime")))

    def swap(self, method, version, path, q):
        s = q.get("symbol")
        if path == "trade/order":
            return self.order(method, q)
        if path == "trade/batchOrders":
            if method == "DELETE":
                return {"success": [self.row(self.stop(i)) for i in json_of(q.get("orderIdList")) or []], "failed": []}
            return {"orders": [self.place(one)["order"] for one in json_of(q.get("batchOrders")) or []]}
        if path == "trade/allOpenOrders":
            return {"success": [self.row(o) for o in self.stop_all(s)], "failed": None}
        if path == "trade/openOrders":
            return {"orders": [self.row(o) for o in self.rows(True, s)]}
        if path in ("trade/allOrders", "trade/fullOrder"):
            return {"orders": [self.row(o) for o in self.rows(None, s)][:int(q.get("limit") or 500)]}
        if path in ("trade/allFillOrders", "trade/fillHistory"):
            rows = [{"symbol": self.told(o), "orderId": o.id, "price": show(px), "volume": show(abs(x)), "amount": show(abs(x) * px), "side": "BUY" if x > 0 else "SELL", "positionSide": o.bucket or "BOTH", "realisedPNL": show(gain), "commission": "0",
                     "currency": "USDT", "filledTm": self.moment_text(t), "filledTime": self.moment_text(t)} for o, t, x, px, gain in self.fills_of(s, q.get("orderId"))]
            return {"fill_orders": rows, "fill_history_orders": rows}
        if path == "trade/closeAllPositions":
            return {"success": [int(o.id) if o.id.isdigit() else o.id for o in self.flat(s)], "failed": None}
        if path == "trade/closePosition":
            done = [self.put(p.name, -1 if p.quantity > 0 else 1, whole=True, bucket=p.bucket) for p in self.mine() if str(int(p.since * 1000)) == str(q.get("positionId"))]
            return {"orderId": done[0].id if done else "", "positionId": q.get("positionId")}
        if path == "trade/leverage":
            self.futures()
            if number(q.get("leverage")):
                self.account.leverage = max(min(float(q["leverage"]), 125.0), 1.0)
            x = round(self.account.leverage)
            return {"leverage": x, "symbol": s, "longLeverage": x, "shortLeverage": x, "maxLongLeverage": 125, "maxShortLeverage": 125}
        if path == "positionSide/dual":
            if method == "POST":
                self.account.hedge = true(q.get("dualSidePosition"))
            return {"dualSidePosition": str(self.account.hedge).lower()}
        if path == "user/positions":
            return self.places(q)
        if path == "user/balance":
            return self.money(version)
        if path == "user/income":
            return [{"symbol": self.told(o), "incomeType": "REALIZED_PNL", "income": show(gain), "asset": "USDT", "info": "", "time": int(t * 1000), "tranId": o.id, "tradeId": o.id} for o, t, x, px, gain in self.fills_of(s, None, 1000) if gain]
        if path in ("quote/klines", "market/markPriceKlines"):
            rows = [{"open": show(o), "close": show(c), "high": show(h), "low": show(lo), "volume": show(v), "time": int(t * 1000)} for t, o, h, lo, c, v in self.candles(q)]
            return rows[::-1] if version == "v3" else rows       # [CANDLES]
        if path in ("quote/ticker", "ticker/24hr"):
            return self.one_ticker(s) if s else [self.one_ticker(x) for x in self.names()]
        if path in ("quote/price", "ticker/price"):
            rows = [{"symbol": x, "price": show(self.m(x).price), "time": self.ms()} for x in ([s] if s else self.names())]
            return rows[0] if s else rows
        if path == "quote/contracts":
            return [self.rules(x) for x in ([s] if s else self.names())]
        if path == "quote/depth":
            bids, asks = self.book(s, q.get("limit"))
            bids, asks = ([[show(p), show(n)] for p, n in side] for side in (bids, asks))
            return {"T": self.ms(), "bids": bids, "asks": asks, "bidsCoin": bids, "asksCoin": asks}
        if path == "quote/bookTicker":
            d = self.day(s)
            return {"book_ticker": {"symbol": s, "bid_price": d["bid"], "bid_qty": 10, "ask_price": d["ask"], "ask_qty": 10}}
        if path == "quote/premiumIndex":
            rows = [{"symbol": x, "markPrice": show(self.m(x).price), "indexPrice": show(self.m(x).price), "lastFundingRate": "0", "nextFundingTime": self.next_funding()} for x in ([s] if s else self.names())]
            self.ask()
            return rows[0] if s else rows
        if path == "quote/fundingRate":
            self.ask()
            return [{"symbol": s, "fundingRate": "0", "fundingTime": self.next_funding() - 28800000 * k} for k in range(1, 4)]
        if path == "quote/openInterest":
            return {"symbol": s, "openInterest": "100000", "time": self.ms()}
        if path == "quote/trades":
            return [{"time": t["time"], "isBuyerMaker": bool(t.get("isBuyerMaker")), "price": t["price"], "qty": t["qty"], "quoteQty": show(float(t["price"]) * float(t["qty"]))} for t in self.recent_trades(s, min(int(q.get("limit") or 100), 500))]
        if path == "server/time":
            self.ask()
            return {"serverTime": self.ms()}
        self.ask()
        return {}

    def spot(self, method, path, q):
        s = q.get("symbol")
        if path in ("trade/order", "order/place"):
            way, limit = 1 if str(q.get("side")).upper() == "BUY" else -1, str(q.get("type")).upper() == "LIMIT"
            money = q.get("quoteOrderQty") if number(q.get("quantity")) is None else None
            return self.row(self.put(s, way, q.get("quantity"), q.get("price") if limit else None, spot=True, money=money, tag=q.get("newClientOrderId"), type=str(q.get("type")).upper()))
        if path in ("trade/cancel", "order/cancel"):
            return self.row(self.stop(q.get("orderId"), q.get("clientOrderID")))
        if path in ("trade/cancelOpenOrders", "trade/cancelOrders"):
            return {"orders": [self.row(o) for o in self.stop_all(s)]}
        if path == "trade/query":
            return self.row(self.find(q.get("orderId"), q.get("clientOrderID")))
        if path in ("trade/openOrders", "trade/historyOrders", "order/openOrders", "order/history"):
            return {"orders": [self.row(o) for o in self.rows(True if "pen" in path else False, s)]}
        if path == "trade/myTrades":
            return {"fills": [{"symbol": self.told(o), "id": o.id, "orderId": o.id, "price": show(px), "qty": show(abs(x)), "quoteQty": show(abs(x) * px), "commission": 0, "time": int(t * 1000), "isBuyer": x > 0} for o, t, x, px, gain in self.fills_of(s)]}
        if path == "account/balance":
            self.ask("balance")
            return {"balances": [{"asset": c, "disPlayName": c, "free": show(free), "locked": show(held)} for c, (free, held) in self.purse().items()]}
        if path == "market/kline":
            sec = span(q.get("interval"))
            return [[int(t * 1000), o, h, lo, c, v, int((t + sec) * 1000) - 1, v * c] for t, o, h, lo, c, v in self.candles(q)][::-1]
        if path == "ticker/24hr":
            return [{**self.one_ticker(x), "priceChangePercent": f"{self.one_ticker(x)['priceChangePercent']}%"} for x in ([s] if s else self.names())]
        if path == "ticker/price":
            self.ask()
            return [{"symbol": x.replace("-", "_"), "trades": [{"timestamp": self.ms(), "tradeId": "1", "price": show(self.m(x).price), "amount": "", "type": 1, "volume": "1"}]} for x in ([s] if s else self.names())]
        if path == "market/depth":
            bids, asks = self.book(s, q.get("limit"))
            return {"bids": [[show(p), show(n)] for p, n in bids], "asks": [[show(p), show(n)] for p, n in asks][::-1], "ts": self.ms()}
        if path == "common/symbols":
            looks = [(x, self.account.look(self.name(x))) for x in ([s] if s else self.names())]
            return {"symbols": [{"symbol": x, "minQty": m.step, "maxQty": 1e6, "minNotional": 1, "maxNotional": 1e6, "status": 1, "tickSize": m.tick, "stepSize": m.step, "apiStateSell": True, "apiStateBuy": True} for x, m in looks]}
        self.ask()
        return {}

    def answer(self, method, path, q):
        found = re.match(r"(swap|spot|cswap)/(v\d)/(.*)", path)
        try:
            said = {} if not found else self.spot(method, found[3].strip("/"), q) if found[1] == "spot" else self.swap(method, found[2], found[3].strip("/"), q)
        except Refusal as e:
            code, words = self.WORDS[e.args[0]]
            return 200, {"code": code, "msg": words, "data": {}}
        return 200, {"code": 0, "msg": "", "timestamp": self.ms(), "data": said}


# ---------------------------------------------------------------- MEXC
class Mexc(Venue):
    SIZES = {"BTC": 0.0001, "ETH": 0.01, "SOL": 0.1, "XRP": 1.0, "LTC": 0.01, "BCH": 0.01, "AVAX": 0.1, "DOGE": 100.0, "DOT": 0.1, "ADA": 1.0, "LINK": 0.1, "BNB": 0.01}
    WORDS = {"balance": (2005, "Balance insufficient"), "quantity": (2011, "Order quantity error"), "price": (2007, "Order price error"), "symbol": (1001, "Contract does not exist!"), "reduce": (2009, "Position is nonexistent or closed!"),
             "trigger": (5003, "The trigger price is wrong"), "order": (2040, "Order not exist")}

    def place(self, q, level=None, rising=None):
        """side: 1 open long, 2 close short, 3 open short, 4 close long; type: 1 limit, 2 post only, 3 and 4 at once or not, 5 market"""
        side, kind = int(q.get("side") or 1), int(q.get("type") or q.get("orderType") or 1)
        two_way = int(number(q.get("positionMode")) or 1) == 1
        if two_way:
            self.account.hedge = True
        bucket = ("LONG" if side in (1, 4) else "SHORT") if two_way else ""
        o = self.put(q.get("symbol"), 1 if side in (1, 2) else -1, q.get("vol"), q.get("price") if kind in (1, 2, 3, 4) else None, level, rising, bucket, side in (2, 4), loss=q.get("stopLossPrice"), gain=q.get("takeProfitPrice"),
                     tif={3: "ioc", 4: "fok"}.get(kind, "gtc"), post=kind == 2, tag=q.get("externalOid"), side=side, type=kind)
        if number(q.get("leverage")):
            self.account.leverage = max(min(float(q["leverage"]), 200.0), 1.0)
        return o.id

    def row(self, o) -> dict:
        side = o.note.get("side") or ((1 if o.side > 0 else 4) if o.bucket != "SHORT" else (2 if o.side > 0 else 3))
        gain = sum(f[4] for f in self.account.fills if f[0] is o)
        return {"orderId": o.id, "id": o.id, "symbol": self.told(o), "positionId": 1, "price": o.price or o.average, "vol": self.n(o), "leverage": round(self.account.leverage), "side": side, "category": 1, "orderType": o.note.get("type", 5), "dealAvgPrice": o.average,
                "dealVol": self.n(o, o.filled), "orderMargin": 0, "takerFee": 0, "makerFee": 0, "profit": gain, "feeCurrency": "USDT", "openType": 2, "state": 2 if o.open else 3 if o.status == "filled" else 4, "externalOid": o.tag, "errorCode": 0,
                "usedMargin": 0, "createTime": int(o.created * 1000), "updateTime": int(o.updated * 1000), "stopLossPrice": o.stop if o.kind.startswith("stop") else None, "takeProfitPrice": o.stop if o.kind.startswith("target") else None, "triggerPrice": o.stop}

    def places(self, q):
        return [{"positionId": int(p.since * 1000) % 10 ** 12, "symbol": self.told(p), "positionType": 1 if p.quantity > 0 else 2, "openType": 2, "state": 1, "holdVol": self.n(p, p.quantity), "frozenVol": 0, "closeVol": 0, "holdAvgPrice": p.average,
                 "openAvgPrice": p.average, "closeAvgPrice": 0, "liquidatePrice": 0, "oim": abs(p.quantity) * p.average / self.account.leverage, "im": abs(p.quantity) * p.average / self.account.leverage, "holdFee": 0, "realised": 0,
                 "leverage": round(self.account.leverage), "unrealised": self.account.profit(p), "createTime": int(p.since * 1000), "updateTime": int(p.since * 1000), "autoAddIm": False} for p in self.mine(q.get("symbol") or None)]

    def money(self):
        self.futures()
        self.ask("assets")
        w = self.worth()
        return {"currency": "USDT", "positionMargin": w["bound"], "availableBalance": w["free"], "cashBalance": w["cash"], "frozenBalance": 0, "equity": w["equity"], "unrealized": w["gain"], "bonus": 0, "availableCash": w["free"], "availableOpen": w["free"]}

    def detail(self, s) -> dict:
        m, coin = self.account.look(self.name(s)), self.coin(s)
        return {"symbol": s, "displayName": s, "displayNameEn": s.replace("_", " ") + " PERPETUAL", "positionOpenType": 3, "baseCoin": coin, "quoteCoin": "USDT", "settleCoin": "USDT", "contractSize": self.lot(s), "minLeverage": 1, "maxLeverage": 200,
                "priceScale": digits(m.tick), "volScale": 0, "amountScale": 4, "priceUnit": m.tick, "volUnit": 1, "minVol": 1, "maxVol": 1400000, "takerFeeRate": 0.0002, "makerFeeRate": 0, "maintenanceMarginRate": 0.004, "initialMarginRate": 0.005, "state": 0,
                "apiAllowed": True, "isNew": False, "isHidden": False}

    def ticker(self, s) -> dict:
        d = self.day(s)
        return {"contractId": 1, "symbol": s, "lastPrice": d["lastPrice"], "bid1": d["bid"], "ask1": d["ask"], "volume24": round(d["volume"] / self.lot(s)), "amount24": d["quoteVolume"], "holdVol": 1000000, "lower24Price": d["lowPrice"], "high24Price": d["highPrice"],
                "riseFallRate": round(d["change"], 4), "riseFallValue": d["lastPrice"] - d["openPrice"], "indexPrice": d["lastPrice"], "fairPrice": d["lastPrice"], "fundingRate": 0, "timestamp": self.ms()}

    def names(self) -> list:
        return [self.pair(s, "_") for s in self.all()]

    def futures_answer(self, method, path, q):
        part, _, last = path.partition("/")
        s = q.get("symbol")
        if part == "contract":
            word, _, name = last.partition("/")
            s = name or s
            if word in ("ping", "time"):
                self.ask()
                return self.ms()
            if word == "detail":
                return self.detail(s) if s else [self.detail(x) for x in self.names()]
            if word == "ticker":
                return self.ticker(s) if s else [self.ticker(x) for x in self.names()]
            if word == "kline":
                s = name.split("/")[-1] or q.get("symbol")
                rows = self.bars(s, span(q.get("interval") or "Min1"), None if q.get("start") else 2000, at(q.get("start")), at(q.get("end")))[-2000:]
                cols = {k: [r[i] for r in rows] for k, i in (("open", 1), ("close", 4), ("high", 2), ("low", 3))}
                return {"time": [int(r[0]) for r in rows], **cols, "vol": [round(r[5] / self.lot(s)) for r in rows], "amount": [r[5] * r[4] for r in rows], **{"real" + k.capitalize(): v for k, v in cols.items()}}
            if word in ("depth", "depth_commits"):
                bids, asks = self.book(name.split("/")[0] or s, q.get("limit"))
                return {"asks": [[p, n, 1] for p, n in asks], "bids": [[p, n, 1] for p, n in bids], "version": self.ms(), "timestamp": self.ms()}
            if word in ("fair_price", "index_price"):
                self.ask()
                return {"symbol": s, word.split("_")[0] + "Price": self.m(s).price, "timestamp": self.ms()}
            if word == "funding_rate":
                self.ask()
                return {"symbol": s, "fundingRate": 0, "maxFundingRate": 0.0018, "minFundingRate": -0.0018, "collectCycle": 8, "nextSettleTime": self.next_funding(), "timestamp": self.ms()}
            if word == "deals":
                return [{"p": float(t["price"]), "v": max(1, round(float(t["qty"]) / self.lot(s))), "T": 2 if t.get("isBuyerMaker") else 1, "O": 1, "M": 1, "t": t["time"]} for t in self.recent_trades(s, min(int(q.get("limit") or 100), 100))]
            return {}
        if last in ("order/submit", "order/create"):
            number_ = self.place(q)
            return {"orderId": number_, "ts": self.ms()} if last.endswith("create") else number_
        if last == "order/submit_batch":
            return [{"externalOid": one.get("externalOid"), "orderId": self.place(one), "errorCode": 0} for one in q.get("_list") or []]
        if last == "planorder/place":
            return self.place(q, q.get("triggerPrice"), None if not q.get("triggerType") else int(q["triggerType"]) == 1)
        if last in ("order/cancel", "planorder/cancel", "stoporder/cancel"):
            out = []
            for one in q.get("_list") or [q.get("orderId")]:
                number_ = one.get("orderId") or one.get("stopPlanOrderId") if isinstance(one, dict) else one
                o = self.account.orders.get(str(number_))
                if o is not None and o.open:
                    self.account.cancel(o.id)
                out.append({"orderId": number_, "errorCode": 0 if o is not None else 2040, "errorMsg": "success" if o is not None else "order not exist"})
            self.ask()
            return out
        if last in ("order/cancel_all", "planorder/cancel_all", "stoporder/cancel_all"):
            self.stop_all(s, not last.startswith("order"))
            return None
        if last == "order/cancel_with_external":
            return {"symbol": s, "externalOid": self.stop(None, q.get("externalOid")).tag}
        found = re.match(r"order/(?:get/(\w+)|external/\w+/(.+))$", last)
        if found:
            return self.row(self.find(found[1], found[2]))
        found = re.match(r"(order|planorder|stoporder)/(?:list/)?(open_orders|orders|history_orders|close_orders|batch_query)(?:/(\w+))?$", last)
        if found:
            guards = None if found[1] == "order" and found[2] != "open_orders" else found[1] != "order"
            rows = [self.row(o) for o in self.rows(found[2] == "open_orders" or found[1] != "order" and str(q.get("states") or "1") == "1", found[3] or s, guards)]
            return rows[:int(q.get("page_size") or 100)]
        if last == "order/list/order_deals":
            return [{"id": o.id, "symbol": self.told(o), "side": o.note.get("side", 1), "vol": self.n(o, x), "price": px, "fee": 0, "feeCurrency": "USDT", "profit": gain, "orderId": o.id, "timestamp": int(t * 1000)} for o, t, x, px, gain in self.fills_of(s)]
        if last == "position/open_positions":
            return self.places(q)
        if last == "position/list/history_positions":
            return [{"positionId": 1, "symbol": self.told(o), "positionType": 2 if x > 0 else 1, "state": 3, "holdVol": 0, "closeVol": self.n(o, x), "closeAvgPrice": px, "openAvgPrice": px - gain / -x, "realised": gain, "leverage": round(self.account.leverage),
                     "createTime": int(t * 1000), "updateTime": int(t * 1000)} for o, t, x, px, gain in self.fills_of(s, None, 1000) if gain][:int(q.get("page_size") or 20)]
        if last in ("position/close_all",):
            return [o.id for o in self.flat()]
        if last in ("position/leverage", "position/change_leverage"):
            self.futures()
            if number(q.get("leverage")):
                self.account.leverage = max(min(float(q["leverage"]), 200.0), 1.0)
            return [{"positionType": k, "level": 1, "leverage": round(self.account.leverage), "openType": 2, "imr": 0.005, "mmr": 0.004} for k in (1, 2)] if last.endswith("n/leverage") else None
        if last in ("position/position_mode", "position/change_position_mode"):
            if number(q.get("positionMode")):
                self.account.hedge = int(q["positionMode"]) == 1
            return 1 if self.account.hedge else 2
        if last.startswith("account/asset"):
            return self.money() if last.startswith("account/asset/") else [self.money()]
        if last == "account/tiered_fee_rate":
            return {"level": 0, "makerFee": 0, "takerFee": 0.0002}
        self.ask()
        return {}

    def spot_answer(self, method, path, q):
        """api.mexc.com/api/v3 speaks Binance's words"""
        q = dict(q)
        if q.get("interval"):
            q["interval"] = {"60m": "1h", "1W": "1w"}.get(q["interval"], q["interval"])
        got = binance_names.rest(method, "https://api.binance.com/api/v3/" + path, {k: v for k, v in q.items() if k != "_list"})
        if got is None or got[0] != 200:
            return got
        status, said = got
        if path == "klines":
            said = [r[:8] for r in said]
        elif path == "exchangeInfo":
            for s in said.get("symbols", ()):
                m = self.account.look(s["symbol"])
                s |= {"status": "1", "isSpotTradingAllowed": True, "baseSizePrecision": show(m.step), "quoteAmountPrecision": "1", "quotePrecision": digits(m.tick), "baseAssetPrecision": digits(m.step), "permissions": ["SPOT"], "makerCommission": "0", "takerCommission": "0.0005"}
        elif path == "ticker/24hr":
            for r in said if isinstance(said, list) else [said]:
                r["priceChangePercent"] = show(float(r["priceChangePercent"]) / 100)
        return status, said

    def answer(self, method, path, q):
        found = re.match(r"v3/(.*)", path)
        if found:
            return self.spot_answer(method, found[1].strip("/"), q)
        try:
            said = self.futures_answer(method, re.sub(r"^v\d/", "", path).strip("/"), q)
        except Refusal as e:
            code, words = self.WORDS[e.args[0]]
            return 200, {"success": False, "code": code, "message": words, "msg": words}
        return 200, {"success": True, "code": 0, "data": said}


# ---------------------------------------------------------------- Gate
class Gate(Venue):
    SIZES = {"BTC": 0.0001, "ETH": 0.01, "SOL": 1.0, "XRP": 10.0, "LTC": 0.1, "BCH": 0.01, "AVAX": 1.0, "DOGE": 10.0, "DOT": 1.0, "ADA": 10.0, "LINK": 1.0, "BNB": 0.001}
    WORDS = {"balance": ("BALANCE_NOT_ENOUGH", "Not enough balance"), "quantity": ("INVALID_PARAM_VALUE", "Invalid size"), "price": ("INVALID_PRICE", "Invalid price"), "symbol": ("INVALID_CURRENCY_PAIR", "Invalid currency pair"),
             "reduce": ("INCREASE_POSITION", "Reduce-only order without a position"), "trigger": ("AUTO_TRIGGER_PRICE_GREATE_LAST", "The trigger price is on the wrong side"), "order": ("ORDER_NOT_FOUND", "Order not found")}

    def lot(self, symbol) -> float:
        return super().lot(symbol) if not self.account.spot else 1.0

    def place(self, q, level=None, rising=None):
        """`size`: contracts, below zero to sell; price "0": at the market"""
        size, price, tif = float(q.get("size") or 0), number(q.get("price")), str(q.get("tif") or "gtc")
        self.futures()
        s, side = q.get("contract"), str(q.get("auto_size") or "")
        if true(q.get("close")) or side:
            bucket = {"close_long": "LONG", "close_short": "SHORT"}.get(side, "")
            have = self.account.held(self.m(s), bucket)
            way, whole = (-1 if have > 0 else 1) if have else (1 if side == "close_short" else -1), True
        else:
            way, whole, bucket = 1 if size > 0 else -1, False, ""
            if self.account.hedge:
                bucket = "LONG" if (way > 0) != true(q.get("reduce_only")) else "SHORT"
        return self.put(s, way, abs(size) or None, price, level, rising, bucket, true(q.get("reduce_only")), whole, tif=tif if tif in ("ioc", "fok") else "gtc", post=tif == "poc", tag=q.get("text"), tif_said=tif)

    def row(self, o) -> dict:
        gain = sum(f[4] for f in self.account.fills if f[0] is o)
        n = self.n(o) * o.side
        out = {"id": int(o.id) if o.id.isdigit() else o.id, "user": 1, "contract": self.told(o), "create_time": o.created, "size": n, "iceberg": 0, "left": 0 if o.status == "filled" else n, "price": show(o.price or 0), "fill_price": show(o.average), "mkfr": "0", "tkfr": "0",
               "tif": o.note.get("tif_said", o.tif), "is_reduce_only": o.reduce, "is_close": o.whole, "is_liq": False, "text": o.tag or "api", "status": "open" if o.open else "finished", "refu": 0, "pnl": show(gain)}
        return out if o.open else {**out, "finish_time": o.updated, "finish_as": "filled" if o.status == "filled" else "cancelled"}

    def spot_row(self, o) -> dict:
        return {"id": o.id, "text": o.tag or "apiv4", "create_time": str(int(o.created)), "update_time": str(int(o.updated)), "create_time_ms": int(o.created * 1000), "update_time_ms": int(o.updated * 1000), "currency_pair": self.told(o),
                "status": "open" if o.open else "closed" if o.status == "filled" else "cancelled", "type": "limit" if o.price else "market", "account": "spot", "side": "buy" if o.side > 0 else "sell", "amount": show(o.quantity), "price": show(o.price or 0),
                "time_in_force": o.tif, "iceberg": "0", "left": show(o.quantity - o.filled), "filled_amount": show(o.filled), "fill_price": show(o.filled * o.average), "filled_total": show(o.filled * o.average), "avg_deal_price": show(o.average), "fee": "0",
                "fee_currency": self.coin(o.name), "finish_as": "open" if o.open else "filled" if o.status == "filled" else "cancelled"}

    def place_row(self, s, p=None) -> dict:
        a, m = self.account, self.m(s)
        n = 0 if p is None else self.n(p, p.quantity) * (1 if p.quantity > 0 else -1)
        value = abs(p.quantity) * m.price if p else 0.0
        return {"user": 1, "contract": s, "size": n, "leverage": show(a.leverage), "risk_limit": "1000000", "leverage_max": "125", "maintenance_rate": "0.004", "value": show(value), "margin": show(value / a.leverage), "entry_price": show(p.average if p else 0),
                "liq_price": "0", "mark_price": show(m.price), "initial_margin": show(value / a.leverage), "unrealised_pnl": show(a.profit(p) if p else 0), "realised_pnl": "0", "pnl_pnl": "0", "history_pnl": "0", "last_close_pnl": "0", "pending_orders": 0,
                "mode": "single" if p is None or not p.bucket else "dual_long" if p.bucket == "LONG" else "dual_short", "cross_leverage_limit": "0", "update_time": int(p.since if p else a.now), "open_time": int(p.since if p else 0)}

    def names(self) -> list:
        return [self.pair(s, "_") for s in self.all()]

    def contract(self, s) -> dict:
        self.futures()
        m = self.account.look(self.name(s))
        p = show(m.price)
        return {"name": s, "type": "direct", "quanto_multiplier": show(self.lot(s)), "ref_discount_rate": "0", "order_price_deviate": "0.5", "maintenance_rate": "0.004", "mark_type": "index", "last_price": p, "mark_price": p, "index_price": p, "funding_rate_indicative": "0",
                "mark_price_round": show(m.tick), "funding_offset": 0, "in_delisting": False, "risk_limit_base": "1000000", "interest_rate": "0", "order_price_round": show(m.tick), "order_size_min": 1, "order_size_max": 1000000, "ref_rebate_rate": "0",
                "funding_interval": 28800, "risk_limit_step": "1000000", "leverage_min": "1", "leverage_max": "125", "risk_limit_max": "10000000", "maker_fee_rate": "-0.0001", "taker_fee_rate": "0.0005", "funding_rate": "0", "funding_next_apply": self.next_funding() // 1000,
                "short_users": 1, "long_users": 1, "trade_size": 1000000, "position_size": 1000000, "orders_limit": 100, "enable_bonus": True, "enable_credit": True}

    def plan_row(self, o) -> dict:
        return {"id": int(o.id) if o.id.isdigit() else o.id, "user": 1, "create_time": o.created, "status": "open" if o.open else "finished", "finish_as": "" if o.open else "succeeded" if o.status == "filled" else "cancelled",
                "initial": {"contract": self.told(o), "size": 0 if o.whole else self.n(o) * o.side, "price": show(o.price or 0), "tif": "ioc", "close": o.whole, "reduce_only": o.reduce},
                "trigger": {"strategy_type": 0, "price_type": 0, "price": show(o.stop or 0), "rule": 1 if (o.side > 0) == o.kind.startswith("stop") else 2, "expiration": 86400}}

    def futures_answer(self, method, path, q):
        self.futures()
        s = q.get("contract")
        head, _, last = path.partition("/")
        if head == "contracts":
            return self.contract(last) if last else [self.contract(x) for x in self.names()]
        if head == "tickers":
            out = []
            for x in [s] if s else self.names():
                d = self.day(x)
                p, n = show(d["lastPrice"]), show(round(d["volume"] / self.lot(x)))
                out.append({"contract": x, "last": p, "change_percentage": f"{d['change'] * 100:.2f}", "total_size": "1000000", "low_24h": show(d["lowPrice"]), "high_24h": show(d["highPrice"]), "volume_24h": n, "volume_24h_base": show(d["volume"]),
                            "volume_24h_quote": show(d["quoteVolume"]), "volume_24h_settle": show(d["quoteVolume"]), "mark_price": p, "funding_rate": "0", "funding_rate_indicative": "0", "index_price": p, "quanto_base_rate": "", "highest_bid": show(d["bid"]),
                            "lowest_ask": show(d["ask"])})
            return out
        if head == "candlesticks":
            rows = self.bars(s, span(q.get("interval") or "5m"), None if q.get("from") else min(int(q.get("limit") or 100), 2000), at(q.get("from")), at(q.get("to")))[-2000:]
            return [{"t": int(t), "o": show(o), "h": show(h), "l": show(lo), "c": show(c), "v": round(v / self.lot(s)), "sum": show(v * c)} for t, o, h, lo, c, v in rows]
        if head == "order_book":
            bids, asks = self.book(s, q.get("limit") or 10)
            return {"current": self.account.now, "update": self.account.now, "asks": [{"p": show(p), "s": n} for p, n in asks], "bids": [{"p": show(p), "s": n} for p, n in bids]}
        if head == "trades":
            return [{"id": i, "create_time": t["time"] / 1000, "create_time_ms": t["time"] / 1000, "contract": s, "size": max(1, round(float(t["qty"]) / self.lot(s))) * (-1 if t.get("isBuyerMaker") else 1), "price": t["price"]}
                    for i, t in enumerate(self.recent_trades(s, min(int(q.get("limit") or 100), 500)))]
        if head == "funding_rate":
            self.ask()
            return [{"t": self.next_funding() // 1000 - 28800 * k, "r": "0"} for k in range(1, 1 + min(int(q.get("limit") or 3), 100))]
        if head == "accounts":
            self.ask("account")
            w = self.worth()
            return {"user": 1, "currency": "USDT", "total": show(w["cash"]), "unrealised_pnl": show(w["gain"]), "position_margin": show(w["bound"]), "order_margin": "0", "available": show(w["free"]), "point": "0", "bonus": "0", "in_dual_mode": bool(self.account.hedge),
                    "enable_credit": False, "position_initial_margin": show(w["bound"]), "maintenance_margin": "0", "cross_available": show(w["free"]), "margin_mode": 0}
        if head == "dual_mode":
            self.account.hedge = true(q.get("dual_mode"))
            return self.futures_answer("GET", "accounts", {})
        if head in ("positions", "dual_comp"):
            name, _, word = (last if head == "positions" else last.partition("/")[2]).partition("/")
            if word == "leverage":
                x = number(q.get("leverage")) or number(q.get("cross_leverage_limit"))
                self.account.leverage = max(min(x, 125.0), 1.0) if x else self.account.leverage
            have = self.mine(name or None)
            if not name:
                return [self.place_row(self.told(p), p) for p in have]
            rows = [self.place_row(name, p) for p in have]
            if head == "dual_comp" or self.account.hedge:
                return rows or [self.place_row(name)]
            return rows[0] if rows else self.place_row(name)
        if head == "price_orders":
            if method == "POST":
                first, when = q.get("initial") or {}, q.get("trigger") or {}
                o = self.place(first, when.get("price"), int(when.get("rule") or 1) == 1)
                return {"id": int(o.id) if o.id.isdigit() else o.id}
            if method == "DELETE":
                return self.plan_row(self.stop(last)) if last else [self.plan_row(o) for o in self.stop_all(s, True)]
            return self.plan_row(self.find(last)) if last else [self.plan_row(o) for o in self.rows(str(q.get("status") or "open") == "open", s, True)]
        if head in ("orders", "batch_orders"):
            if method == "POST":
                return [{**self.row(self.place(one)), "succeeded": True} for one in q.get("_list") or []] if head == "batch_orders" or q.get("_list") else self.row(self.place(q))
            if method == "DELETE":
                return self.row(self.stop(last)) if last else [self.row(o) for o in self.stop_all(s, False)]
            if method == "PUT":
                o = self.find(last)
                self.change(o, abs(float(q["size"])) if q.get("size") else None, q.get("price"))
                return self.row(o)
            if last:
                return self.row(self.find(last if last.isdigit() or not last.startswith("t-") else None, last if last.startswith("t-") else None))
            return [self.row(o) for o in self.rows(str(q.get("status") or "open") == "open", s, False)][:int(q.get("limit") or 100)]
        if head == "my_trades":
            return [{"id": i, "create_time": t, "contract": self.told(o), "order_id": o.id, "size": self.n(o, x) * (1 if x > 0 else -1), "price": show(px), "role": "taker", "text": o.tag, "fee": 0, "point_fee": 0, "close_size": self.n(o, x) if gain else 0}
                    for i, (o, t, x, px, gain) in enumerate(self.fills_of(s, q.get("order"), q.get("limit")))]
        if head == "position_close":
            return [{"time": t, "contract": self.told(o), "side": "short" if x > 0 else "long", "pnl": show(gain), "text": o.tag, "max_size": str(self.n(o, x)), "accum_size": str(self.n(o, x)), "long_price": show(px - gain / -x), "short_price": show(px)}
                    for o, t, x, px, gain in self.fills_of(s, None, 1000) if gain][:int(q.get("limit") or 100)]
        self.ask()
        return []

    def spot_answer(self, method, path, q):
        s = q.get("currency_pair")
        head, _, last = path.partition("/")
        if head == "time":
            self.ask()
            return {"server_time": self.ms()}
        if head == "currency_pairs":
            rows = [(x, self.account.look(self.name(x))) for x in ([last] if last else self.names())]
            out = [{"id": x, "base": self.coin(x), "quote": x.split("_")[-1], "fee": "0.2", "min_base_amount": show(m.step), "min_quote_amount": "3", "amount_precision": digits(m.step), "precision": digits(m.tick), "trade_status": "tradable", "sell_start": 0, "buy_start": 0}
                   for x, m in rows]
            return out[0] if last else out
        if head == "tickers":
            out = []
            for x in [s] if s else self.names():
                d = self.day(x)
                out.append({"currency_pair": x, "last": show(d["lastPrice"]), "lowest_ask": show(d["ask"]), "highest_bid": show(d["bid"]), "change_percentage": f"{d['change'] * 100:.2f}", "base_volume": show(d["volume"]), "quote_volume": show(d["quoteVolume"]),
                            "high_24h": show(d["highPrice"]), "low_24h": show(d["lowPrice"])})
            return out
        if head == "candlesticks":
            sec = span(q.get("interval") or "30m")
            rows = self.bars(s, sec, None if q.get("from") else min(int(q.get("limit") or 100), 1000), at(q.get("from")), at(q.get("to")))[-1000:]
            return [[str(int(t)), show(v * c), show(c), show(h), show(lo), show(o), show(v), "true" if t + sec <= self.account.now else "false"] for t, o, h, lo, c, v in rows]
        if head == "order_book":
            bids, asks = self.book(s, q.get("limit") or 10)
            return {"current": self.ms(), "update": self.ms(), "asks": [[show(p), show(n)] for p, n in asks], "bids": [[show(p), show(n)] for p, n in bids]}
        if head == "trades":
            return [{"id": str(i), "create_time": str(t["time"] // 1000), "create_time_ms": str(t["time"]), "side": "sell" if t.get("isBuyerMaker") else "buy", "amount": t["qty"], "price": t["price"], "currency_pair": s} for i, t in enumerate(self.recent_trades(s, min(int(q.get("limit") or 100), 500)))]
        if head == "accounts":
            self.ask("accounts")
            rows = [{"currency": c, "available": show(free), "locked": show(held), "update_id": 1} for c, (free, held) in self.purse().items()]
            want = str(q.get("currency") or "").upper()
            return [r for r in rows if r["currency"] == want] or [{"currency": want, "available": "0", "locked": "0", "update_id": 1}] if want else rows
        if head in ("orders", "batch_orders", "open_orders", "price_orders"):
            if method == "POST":
                if head == "price_orders":
                    first, when = q.get("put") or {}, q.get("trigger") or {}
                    way = 1 if str(first.get("side")) == "buy" else -1
                    o = self.put(q.get("market"), way, first.get("amount"), first.get("price") if str(first.get("type") or "limit") == "limit" else None, when.get("price"), str(when.get("rule") or ">=").startswith(">"), spot=True, tag=first.get("text"))
                    return {"id": int(o.id) if o.id.isdigit() else o.id}
                out = []
                for one in q.get("_list") or [q]:
                    way, limit, tif = 1 if str(one.get("side")).lower() == "buy" else -1, str(one.get("type") or "limit").lower() == "limit", str(one.get("time_in_force") or "gtc")
                    in_money = way > 0 and not limit
                    out.append(self.spot_row(self.put(one.get("currency_pair"), way, None if in_money else one.get("amount"), one.get("price") if limit else None, spot=True, money=one.get("amount") if in_money else None,
                                                      tif=tif if tif in ("ioc", "fok") and limit else "gtc", post=tif == "poc", tag=one.get("text"))))
                return out if q.get("_list") else out[0]
            if method == "DELETE":
                return self.spot_row(self.stop(last)) if last else [self.spot_row(o) for o in self.stop_all(s)]
            if last:
                return self.spot_row(self.find(last if not last.startswith("t-") else None, last if last.startswith("t-") else None))
            if head == "open_orders":
                rows = self.rows(True)
                return [{"currency_pair": x, "total": len(got), "orders": [self.spot_row(o) for o in got]} for x in dict.fromkeys(self.told(o) for o in rows) for got in [[o for o in rows if self.told(o) == x]]]
            return [self.spot_row(o) for o in self.rows(str(q.get("status") or "open") == "open", s)][:int(q.get("limit") or 100)]
        if head == "my_trades":
            return [{"id": str(i), "create_time": str(int(t)), "create_time_ms": str(t * 1000), "currency_pair": self.told(o), "side": "buy" if x > 0 else "sell", "role": "taker", "amount": show(abs(x)), "price": show(px), "order_id": o.id, "fee": "0",
                     "fee_currency": self.coin(o.name), "text": o.tag} for i, (o, t, x, px, gain) in enumerate(self.fills_of(s, q.get("order_id"), q.get("limit")))]
        self.ask()
        return {"maker_fee": "0.002", "taker_fee": "0.002"} if head == "fee" else []

    def answer(self, method, path, q):
        found = re.match(r"v4/(futures/(?:usdt|btc|usd)|spot|wallet|\w+)/?(.*)", path)
        try:
            if found and found[1].startswith("futures"):
                return 200 if method != "POST" else 201, self.futures_answer(method, found[2].strip("/"), q)
            if found and found[1] == "spot":
                return 200 if method != "POST" else 201, self.spot_answer(method, found[2].strip("/"), q)
            if found and found[1] == "wallet" and found[2].startswith("total_balance"):
                self.ask("balance")
                return 200, {"total": {"currency": "USDT", "amount": show(self.account.equity())}, "details": {}}
        except Refusal as e:
            code, words = self.WORDS[e.args[0]]
            return 400, {"label": code, "message": words, "detail": words}
        return 200, {}


# ---------------------------------------------------------------- KuCoin's futures
class KucoinWire(Venue):
    """api-futures.kucoin.com in the words of coin_names.KucoinFutures"""

    def answer(self, method, path, q):
        from .coin_names import KucoinError, KucoinFutures
        k, path = KucoinFutures(), re.sub(r"^v\d/", "", path).strip("/")
        head, _, last = path.partition("/")
        s = q.get("symbol")
        try:
            if path == "orders" and method == "POST" or path in ("orders/test", "st-orders"):
                level, side = q.get("stopPrice"), str(q.get("side") or "buy").lower()
                kind = str(q.get("type") or "limit").lower()
                if number(q.get("leverage")):
                    k.futures()
                    k.account.leverage = max(min(float(q["leverage"]), 125.0), 1.0)
                size = q.get("size") or (float(q["qty"]) / k.lot(s) if q.get("qty") else float(q["valueQty"]) / k.m(s).price / k.lot(s) if q.get("valueQty") else None)
                said = k.put(s, side, kind, size, q.get("price"), level, q.get("clientOid"), q.get("reduceOnly", False), true(q.get("closeOrder")))
                o = k.account.orders[said["orderId"]]
                up, down = number(q.get("triggerStopUpPrice")), number(q.get("triggerStopDownPrice"))
                if (up or down) and (o.open or o.status == "filled"):
                    loss, gain = (down, up) if o.side > 0 else (up, down)
                    if o.reduce or o.whole:       # the order itself closes: the levels are the stop and the target of the position
                        raise KucoinError("the levels need an opening order")
                    k.account.attach(o, loss, gain, None, tag="tpsl", note={"asked": s, "size": o.note.get("size")})
            elif path == "orders/multi":
                said = [k.put(one.get("symbol"), one.get("side"), str(one.get("type") or "limit"), one.get("size"), one.get("price"), one.get("stopPrice"), one.get("clientOid"), one.get("reduceOnly", False)) for one in q.get("_list") or []]
            elif head in ("orders", "stopOrders") and method == "DELETE":
                said = k.cancel_order(last) if last else k.cancel_all_orders()
            elif path == "orders/byClientOid":
                o = next((o for o in k.account.orders.values() if o.tag and o.tag == str(q.get("clientOid"))), None)
                said = k.get_order_details(o.id if o else "")
            elif head == "orders" and last:
                said = k.get_order_details(last)
            elif path in ("orders", "stopOrders", "recentDoneOrders"):
                rows = k.get_order_list("done" if path.startswith("recent") else "active" if path == "stopOrders" else q.get("status"), s)
                said = rows["items"] if path.startswith("recent") else rows
            elif path == "position":
                said = k.get_position_details(s)
            elif path == "positions":
                said = [p for p in k.get_all_position() if p["isOpen"]]
            elif path == "account-overview":
                said = k.get_account_overview()
            elif path in ("contracts/active", "allTickers"):
                said = k.get_contracts_list() if head == "contracts" else [{"symbol": c["symbol"], "price": show(c["markPrice"])} for c in k.get_contracts_list()]
            elif head == "contracts":
                said = next((c for c in k.get_contracts_list() if c["symbol"] == last), None) or {"symbol": last, "multiplier": k.lot(last), "lotSize": 1, "tickSize": k.m(last).tick, "markPrice": k.m(last).price, "maxLeverage": 100, "status": "Open"}
                said = {"lastTradePrice": k.m(last).price, "indexPrice": k.m(last).price, "fundingFeeRate": 0.0, "isInverse": last.endswith("USDM"), **said}
            elif path == "ticker":
                d = k.get_ticker(s)
                said = {**d, "symbol": s, "side": "buy", "size": 1, "bestBidPrice": d["bestBid"], "bestAskPrice": d["bestAsk"], "bestBidSize": 100, "bestAskSize": 100, "ts": self.ms() * 1000000}
            elif path == "kline/query":
                said = k.get_kline_data(s, q.get("granularity") or 1, q.get("from"), q.get("to"))
                said = [[r[0], r[1], r[2], r[3], r[4], round(r[5] / k.lot(s)), r[5] * r[4]] for r in said]
            elif head == "level2":
                d = k.depth(s, 20)
                said = {"symbol": s, "sequence": self.ms(), "ts": self.ms() * 1000000, **{w: [[float(p), max(1, round(float(n) / k.lot(s)))] for p, n in d[w]] for w in ("bids", "asks")}}
            elif head == "timestamp":
                self.ask()
                said = self.ms()
            elif head in ("funding-rate", "mark-price"):
                name = last.split("/")[0]
                self.ask()
                said = {"symbol": name, "granularity": 28800000, "timePoint": self.next_funding() - 28800000, "value": 0.0 if head[0] == "f" else k.m(name).price, "predictedValue": 0.0, "indexPrice": k.m(name).price}
            elif path in ("fills", "recentFills"):
                rows = [{"symbol": o.note.get("asked", o.name), "tradeId": o.id, "orderId": o.id, "side": "buy" if x > 0 else "sell", "liquidity": "taker", "price": show(px), "size": round(abs(x) / k.lot(o.note.get("asked", o.name))), "value": show(abs(x) * px), "fee": "0",
                         "tradeTime": int(t * 1e9), "createdAt": int(t * 1000)} for o, t, x, px, gain in self.fills_of(None, q.get("orderId"))]
                said = rows if path.startswith("recent") else {"currentPage": 1, "pageSize": 50, "totalNum": len(rows), "totalPage": 1, "items": rows[:50]}
            else:
                if number(q.get("leverage")):
                    k.futures()
                    k.account.leverage = max(min(float(q["leverage"]), 125.0), 1.0)
                self.ask()
                said = {}
        except KucoinError as e:
            return 200, {"code": "300003" if "alance" in e.message else "200004" if "exist" not in e.message else "100001", "msg": e.message}
        return 200, {"code": "200000", "data": said}


# ---------------------------------------------------------------- Delta
class Delta(Venue):
    SIZES = {"BTC": 0.001, "ETH": 0.01, "SOL": 1.0, "XRP": 1.0, "LTC": 0.1, "BCH": 0.01, "AVAX": 1.0, "DOGE": 100.0, "DOT": 1.0, "ADA": 1.0, "LINK": 1.0, "BNB": 0.1}
    IDS = {"BTC": 27, "ETH": 3136, "SOL": 14823, "XRP": 14969, "LTC": 15040, "BCH": 15001, "AVAX": 14830, "DOGE": 14745, "DOT": 15304, "ADA": 16614, "LINK": 15041, "BNB": 15042}       # of api.india.delta.exchange
    OLD_IDS = {139: "BTCUSDT", 1699: "ETHUSDT"}
    WORDS = {"balance": "insufficient_margin", "quantity": "invalid_order_size", "price": "invalid_price", "symbol": "invalid_product", "reduce": "no_position_for_reduce_only", "trigger": "immediate_execution_stop_order", "order": "open_order_not_found"}

    def product(self, q) -> str:
        """the symbol of a product_id or a product_symbol"""
        s = q.get("product_symbol") or q.get("symbol")
        if s:
            return str(s)
        number_ = int(number(q.get("product_id")) or 0)
        return next((c + "USD" for c, i in self.IDS.items() if i == number_), None) or self.OLD_IDS.get(number_) or (f"PRODUCT{number_}" if number_ else "")

    def number_of(self, s) -> int:
        return next((i for i, name in self.OLD_IDS.items() if name == self.name(s)), None) or self.IDS.get(self.coin(s), 1)

    def place(self, q):
        s, way, stop = self.product(q), 1 if str(q.get("side")).lower() == "buy" else -1, str(q.get("stop_order_type") or "")
        limit = str(q.get("order_type") or "limit_order").startswith("limit")
        rising = None if not stop else (way > 0) == stop.startswith("stop")
        tif = str(q.get("time_in_force") or "gtc")
        trail = number(q.get("trail_amount"))
        if trail:
            o = self.trail(s, way, q.get("size"), abs(trail), q.get("client_order_id"))
        else:
            o = self.put(s, way, q.get("size"), q.get("limit_price") if limit else None, q.get("stop_price"), rising, reduce=true(q.get("reduce_only")), loss=q.get("bracket_stop_loss_price"), gain=q.get("bracket_take_profit_price"),
                         tif=tif if tif in ("ioc", "fok") else "gtc", post=true(q.get("post_only")), tag=q.get("client_order_id"), stop_type=stop or None)
        return self.row(o)

    def trail(self, s, way, size, distance, tag):
        self.futures()
        try:
            return self.account.order(self.name(s), way, float(size) * self.lot(s), "trail", trail=distance, reduce=True, tag=str(tag or ""), note={"asked": s, "stop_type": "stop_loss_order"})
        except ex.Refused as e:
            self.fail(e.args[0], e.args[-1])

    def bracket(self, q):
        """a stop and a target of the position"""
        s = self.product(q)
        self.futures()
        have, out = self.account.held(self.m(s), ""), []
        for part, gain in ((q.get("stop_loss_order"), False), (q.get("take_profit_order"), True)):
            part = json_of(part) or {}
            if number(part.get("stop_price")):
                out.append(self.guard(s, "", -1 if have > 0 else 1, part["stop_price"], gain, None, part.get("limit_price") if str(part.get("order_type")).startswith("limit") else None))
        return {"success": bool(out)}

    def row(self, o) -> dict:
        s, n = self.told(o), self.n(o)
        return {"id": int(o.id) if o.id.isdigit() else o.id, "user_id": 1, "size": n, "unfilled_size": 0 if o.status == "filled" else n, "side": "buy" if o.side > 0 else "sell", "order_type": "limit_order" if o.price else "market_order", "limit_price": show(o.price or 0),
                "stop_order_type": o.note.get("stop_type") or ({"stop": "stop_loss_order", "target": "take_profit_order"}.get(o.kind.split("_")[0]) if o.stop else None), "stop_price": show(o.stop) if o.stop else None, "paid_commission": "0", "commission": "0",
                "reduce_only": o.reduce or o.whole, "client_order_id": o.tag, "state": ("pending" if o.stop else "open") if o.open else "closed" if o.status == "filled" else "cancelled", "average_fill_price": show(o.average) if o.filled else None,
                "created_at": self.moment_text(o.created), "updated_at": self.moment_text(o.updated), "product_id": self.number_of(s), "product_symbol": s, "product": {"id": self.number_of(s), "symbol": s}, "time_in_force": o.tif,
                "meta_data": {"avg_exit_price": show(o.average), "pnl": show(sum(f[4] for f in self.account.fills if f[0] is o))}}

    def place_row(self, s, p) -> dict:
        size = self.n(p, p.quantity) * (1 if p.quantity > 0 else -1) if p else 0
        margin = abs(p.quantity) * p.average / self.account.leverage if p else 0.0
        gain = show(self.account.profit(p) if p else 0)
        return {"user_id": 1, "size": size, "entry_price": show(p.average) if p else None, "margin": show(margin), "liquidation_price": None, "bankruptcy_price": None, "adl_level": 0, "product_id": self.number_of(s), "product_symbol": s, "product": self.rules(s),
                "commission": "0", "realized_pnl": "0", "realized_funding": "0", "unrealized_pnl": gain, "mark_price": show(self.m(s).price), "created_at": self.moment_text(p.since if p else self.account.now)}

    def rules(self, s) -> dict:
        m, coin = self.account.look(self.name(s)), self.coin(s)
        return {"id": self.number_of(s), "symbol": s, "description": f"{coin} Perpetual", "contract_type": "perpetual_futures", "state": "live", "trading_status": "operational", "contract_value": show(self.lot(s)), "contract_unit_currency": coin, "tick_size": show(m.tick),
                "notional_type": "vanilla", "initial_margin": "0.5", "maintenance_margin": "0.25", "default_leverage": "200", "taker_commission_rate": "0.0005", "maker_commission_rate": "0.0002", "position_size_limit": 229167, "is_quanto": False,
                "underlying_asset": {"id": 1, "symbol": coin}, "quoting_asset": {"id": 14, "symbol": "USD"}, "settling_asset": {"id": 14, "symbol": "USD", "precision": 8}, "product_specs": {}, "launch_time": "2023-12-18T13:10:39Z", "settlement_time": None}

    def ticker(self, s) -> dict:
        d = self.day(s)
        p = show(d["lastPrice"])
        return {"symbol": s, "product_id": self.number_of(s), "close": d["lastPrice"], "open": d["openPrice"], "high": d["highPrice"], "low": d["lowPrice"], "mark_price": p, "spot_price": p, "volume": d["volume"], "size": round(d["volume"] / self.lot(s)),
                "turnover": d["quoteVolume"], "turnover_usd": d["quoteVolume"], "turnover_symbol": "USD", "oi": "1000", "oi_value": "1000", "oi_contracts": "1000000", "oi_value_usd": "10000000", "contract_type": "perpetual_futures", "funding_rate": "0", "greeks": None,
                "mark_change_24h": f"{d['change'] * 100:.4f}", "ltp_change_24h": f"{d['change'] * 100:.4f}", "price_band": {"lower_limit": show(d["lastPrice"] * 0.95), "upper_limit": show(d["lastPrice"] * 1.05)}, "tick_size": show(d["tick"]), "contract_value": show(self.lot(s)),
                "quotes": {"best_ask": show(d["ask"]), "best_bid": show(d["bid"]), "ask_size": "1000", "bid_size": "1000", "ask_iv": None, "bid_iv": None}, "underlying_asset_symbol": self.coin(s), "description": f"{self.coin(s)} Perpetual", "timestamp": self.ms() * 1000,
                "time": self.moment_text(self.account.now)}

    def names(self) -> list:
        return [s[:-1] for s in self.all()]

    def result(self, method, path, q):
        head, _, last = path.partition("/")
        s = self.product(q)
        if head == "orders":
            if last == "bracket":
                return self.bracket(q)
            if last == "batch":
                rows = [{"product_id": q.get("product_id"), "product_symbol": q.get("product_symbol"), **one} for one in q.get("orders") or []]
                return [self.place(one) if method == "POST" else self.row(self.stop(one.get("id"), one.get("client_order_id"))) for one in rows]
            if last == "all" and method == "DELETE":
                self.stop_all(s or None)
                return {}
            if last == "leverage":
                return self.lever(q)
            if last == "history":
                return [self.row(o) for o in self.rows(False, s or None)][:int(q.get("page_size") or 50)]
            if last:
                tag = last.partition("client_order_id/")[2]
                return self.row(self.find(None if tag else last, tag or None))
            if method == "POST":
                return self.place(q)
            if method == "DELETE":
                return self.row(self.stop(q.get("id"), q.get("client_order_id")))
            if method == "PUT":
                o = self.find(q.get("id"), q.get("client_order_id"))
                self.change(o, q.get("size"), q.get("limit_price"), q.get("stop_price"))
                return self.row(o)
            want = str(q.get("states") or q.get("state") or "open,pending").split(",")
            names = {self.name(self.product({"product_id": i})) for i in str(q.get("product_ids") or "").split(",") if i}
            return [r for o in self.rows(None if "closed" in want or "cancelled" in want else True, s or None) for r in [self.row(o)] if r["state"] in want and (not names or self.name(r["product_symbol"]) in names)]
        if head == "products" and last.endswith("orders/leverage"):
            return self.lever(q)
        if head == "products":
            return self.rules(self.product({"product_id": last}) if last.isdigit() else last) if last else [self.rules(x) for x in self.names()]
        if head == "tickers":
            return self.ticker(last) if last else [self.ticker(x) for x in self.names()]
        if head == "l2orderbook":
            name = self.product({"product_id": last}) if last.isdigit() else last
            bids, asks = self.book(name, q.get("depth") or 20)
            return {"symbol": name, "buy": [{"size": n, "depth": str(n), "price": show(p)} for p, n in bids], "sell": [{"size": n, "depth": str(n), "price": show(p)} for p, n in asks], "last_updated_at": self.ms() * 1000}
        if path in ("history/candles", "chart/history"):
            rows = self.bars(re.sub("^(MARK|OI|FUNDING):", "", str(q.get("symbol") or "")), span(q.get("resolution") or "1m") * (60 if str(q.get("resolution") or "").isdigit() else 1), None if at(q.get("start") or q.get("from")) else 2000,
                             at(q.get("start") or q.get("from")), at(q.get("end") or q.get("to")))[-2000:]
            if head == "chart":
                return {"s": "ok", "t": [int(r[0]) for r in rows], "o": [r[1] for r in rows], "h": [r[2] for r in rows], "l": [r[3] for r in rows], "c": [r[4] for r in rows], "v": [r[5] for r in rows]}
            return [{"time": int(t), "open": o, "high": h, "low": lo, "close": c, "volume": v} for t, o, h, lo, c, v in reversed(rows)]       # [CANDLES]
        if head == "positions":
            if last == "close_all":
                self.flat()
                return {}
            have = self.mine(s or None)
            if last == "margined" or not s:
                return [self.place_row(self.told(p), p) for p in have]
            return self.place_row(s, have[0] if have else None)
        if path == "wallet/balances":
            self.futures()
            self.ask("balances")
            w = self.worth()
            return [{"asset_id": 14, "asset_symbol": c, "balance": show(w["cash"]), "available_balance": show(w["free"]), "blocked_margin": show(w["bound"]), "position_margin": show(w["bound"]), "order_margin": "0", "commission": "0", "unvested_amount": "0",
                     "balance_inr": show(w["cash"] * 85), "available_balance_inr": show(w["free"] * 85)} for c in ("USD",)]
        if head == "fills":
            return [{"id": o.id, "size": self.n(o, x), "fill_type": "normal", "side": "buy" if x > 0 else "sell", "price": show(px), "role": "taker", "commission": "0", "created_at": self.moment_text(t), "product_id": self.number_of(self.told(o)),
                     "product_symbol": self.told(o), "order_id": o.id, "meta_data": {"new_position": {"realized_pnl": show(gain)}}} for o, t, x, px, gain in self.fills_of(s or None)]
        if head == "trades":
            return {"trades": [{"side": "sell" if t.get("isBuyerMaker") else "buy", "size": max(1, round(float(t["qty"]) / self.lot(last))), "price": t["price"], "timestamp": t["time"] * 1000} for t in self.recent_trades(last, 50)]}
        if head == "assets":
            return [{"id": 14, "symbol": "USD", "name": "US Dollar", "precision": 8}]
        if head == "profile":
            return {"id": 1, "email": "demo@example.com", "margin_mode": "isolated", "is_sub_account": False}
        self.ask()
        return {}

    def lever(self, q):
        self.futures()
        if number(q.get("leverage")):
            self.account.leverage = max(min(float(q["leverage"]), 200.0), 1.0)
        return {"leverage": show(self.account.leverage), "order_margin": "0", "product_id": q.get("product_id")}

    def answer(self, method, path, q):
        try:
            said = self.result(method, re.sub(r"^v2/", "", path).strip("/"), q)
        except Refusal as e:
            return 400, {"success": False, "error": {"code": self.WORDS[e.args[0]], "context": {}}}
        out = {"success": True, "result": said}
        if path.endswith("wallet/balances"):
            out["meta"] = {"net_equity": show(self.account.equity()), "robo_trading_equity": "0"}
        elif isinstance(said, list):
            out["meta"] = {"after": None, "before": None, "total_count": len(said)}
        return 200, out


HOSTS = ((re.compile(r"https?://(?:api|capi|papi)\.bitget\.com/api/([^?]*)"), Bitget), (re.compile(r"https?://open-api(?:-vst)?\.bingx\.(?:com|pro)/openApi/([^?]*)"), Bingx),
         (re.compile(r"https?://(?:contract|api|www|futures)\.mexc\.com/api/([^?]*)"), Mexc), (re.compile(r"https?://(?:api|fx-api|fx-api-testnet|api-testnet)\.gate(?:io\.ws|api\.io|io\.live|\.io)/api/([^?]*)"), Gate),
         (re.compile(r"https?://api(?:-sandbox)?-futures\.kucoin\.com/api/([^?]*)"), KucoinWire), (re.compile(r"https?://(?:cdn\.india\.deltaex\.org|(?:cdn-ind|testnet-api|api|cdn)\.(?:\w+\.)*(?:delta\.exchange|deltaex\.org))/(v2/[^?]*)"), Delta))
SIGNED = {"signature", "sign", "timestamp", "recvWindow", "recv_window"}


def rest(method, url, params=None, data=None):
    """an address of one of the six: (status, answer), or None where it is another's"""
    for host, kind in HOSTS:
        found = host.match(url)
        if found:
            break
    else:
        return None
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    for more in (params, data):
        if isinstance(more, (str, bytes)):
            more = json_of(more.decode() if isinstance(more, bytes) else more) or {}
        if isinstance(more, (list, tuple)):
            q["_list"] = list(more)
        elif more:
            q.update(more)
    return kind().answer(str(method).upper(), urllib.parse.unquote(found[1]).strip("/"), {k: v for k, v in q.items() if k not in SIGNED and v is not None})
