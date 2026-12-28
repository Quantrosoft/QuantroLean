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
"""okx_names.py: OKX's client packages (python-okx with Trade, Account, MarketData, PublicData ...; the older okx.Trade_api ...; okx.api), its version 5
addresses and its sockets on the account of exchange.py.

[CONTRACTS] The size of a swap or a future is a number of contracts (0.01 BTC, 0.1 ETH ...; 100 USD where the coin itself is the margin), as are the
sizes of positions and orders; a spot market order to buy names the money unless it says base_ccy.
[ALGO] A conditional order is a stop or a target, an oco both, a trigger order an entry beyond or before the price, move_order_stop a trailing stop.
[SOFT-ERRORS] A refused order comes back with code 1 and its sCode; nothing is raised."""
from __future__ import annotations

import asyncio
import collections
import inspect
import json
import re
import time
import types

from . import binance_names, exchange as ex
from .bybit_names import number, show, true

FRAMES = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1H": 3600, "2H": 7200, "4H": 14400, "6H": 21600, "12H": 43200, "1D": 86400, "2D": 172800, "3D": 259200, "1W": 604800, "1M": 2592000}
SIZES = {"BTC": 0.01, "ETH": 0.1, "SOL": 1.0, "XRP": 100.0, "DOGE": 1000.0, "LTC": 1.0, "BCH": 0.1, "AVAX": 1.0, "LINK": 1.0, "ADA": 100.0, "DOT": 1.0, "BNB": 0.01}
WRONG = {"balance": ("51008", "Order failed. Insufficient USDT balance in account."), "quantity": ("51000", "Parameter sz error"), "price": ("51000", "Parameter px error"), "symbol": ("51001", "Instrument ID does not exist"),
         "reduce": ("51169", "Order failed because you don't have any positions in this direction for this contract to reduce or close."), "trigger": ("51280", "The trigger price is on the wrong side of the last price")}
KINDS = {"MARGIN": "SPOT", "SPOT": "SPOT", "SWAP": "SWAP", "FUTURES": "FUTURES", "OPTION": "OPTION"}


class Said(Exception):
    """an answer that is not code 0"""

    def __init__(self, code, msg, data=()):
        self.code, self.msg, self.data = code, msg, list(data)
        super().__init__(code, msg)


class Okx(binance_names.Core):
    """the exchange: each method gives the `data` of an answer"""

    @staticmethod
    def name(symbol) -> str:
        return str(symbol).upper()

    @staticmethod
    def kind(inst) -> str:
        return "SWAP" if str(inst).upper().endswith("-SWAP") else "SPOT" if str(inst).count("-") < 2 else "FUTURES" if str(inst).count("-") == 2 else "OPTION"

    def size(self, inst, m=None) -> float:
        """[CONTRACTS] the coins of one contract"""
        base, quote = (str(inst).upper().split("-") + ["USDT"])[:2]
        if self.kind(inst) == "SPOT":
            return 1.0
        return (100.0 if base == "BTC" else 10.0) / (m or self.m(inst)).price if quote == "USD" else SIZES.get(base, 1.0)

    # ---- prices
    def candles(self, instId="BTC-USDT", after="", before="", bar="1m", limit="100", **more) -> list:
        bar = re.sub("utc$", "", str(bar or "1m"))
        seconds = FRAMES.get(bar) or FRAMES.get(bar.upper()) or FRAMES.get(bar.lower())
        if seconds is None:
            raise Said("51000", "Parameter bar error")
        m = self.m(instId)
        self.count(m, seconds)
        self.ask((instId, bar, str(after), str(before), limit))
        n = min(int(limit or 100), 300)
        since = (float(before) + 1) / 1000 if before else None
        rows = m.candles(seconds, None if since else n, since, (float(after) - 1) / 1000 if after else None)[-n:]
        unit = self.size(instId, m)
        return [[str(int(t * 1000)), show(o), show(h), show(lo), show(c), show(v / unit), show(v), show(v * c), "1" if t + seconds <= self.account.now else "0"] for t, o, h, lo, c, v in rows.tolist()][::-1]

    def bare_candles(self, *a, **k) -> list:
        return [r[:5] + r[-1:] for r in self.candles(*a, **k)]

    def ticker(self, instId="BTC-USDT", **more) -> list:
        d, m = self.day_ticker(instId), self.m(instId)
        p = show(d["lastPrice"])
        return [{"instType": self.kind(instId), "instId": instId, "last": p, "lastSz": "1", "askPx": show(m.price + m.tick / 2), "askSz": "1000", "bidPx": show(m.price - m.tick / 2), "bidSz": "1000", "open24h": show(d["openPrice"]),
                 "high24h": show(d["highPrice"]), "low24h": show(d["lowPrice"]), "volCcy24h": show(d["volume"]), "vol24h": show(float(d["volume"]) / self.size(instId, m)), "sodUtc0": show(d["openPrice"]), "sodUtc8": show(d["openPrice"]),
                 "idxPx": p, "ts": str(self.ms())}]

    def every(self, kind) -> list:
        tail = {"SWAP": "-SWAP", "SPOT": ""}.get(KINDS.get(str(kind or "SPOT").upper(), "SPOT"))
        return [] if tail is None else [f"{s[:-4]}-USDT{tail}" for s in self.all()]

    def tickers(self, instType="SPOT", *a, **more) -> list:
        return [self.ticker(s)[0] for s in self.every(instType)]

    def book(self, instId="BTC-USDT", sz="1", **more) -> list:
        d = self.depth(instId, int(sz or 1))
        return [{"asks": [[show(p), show(q), "0", "3"] for p, q in d["asks"]], "bids": [[show(p), show(q), "0", "3"] for p, q in d["bids"]], "ts": str(self.ms())}]

    def trades(self, instId="BTC-USDT", limit="100", **more) -> list:
        return [{"instId": instId, "tradeId": str(r["id"]), "px": r["price"], "sz": r["qty"], "side": "sell" if r["m"] else "buy", "ts": str(r["time"])} for r in self.recent_trades(instId, int(limit or 100))[::-1]]

    def marks(self, instType="SWAP", uly="", instId="", *a, **more) -> list:
        out = []
        for s in [instId] if instId else self.every(instType):
            self.count(self.m(s), 60)
            out.append({"instId": s, "instType": self.kind(s), "markPx": show(self.m(s).price), "idxPx": show(self.m(s).price), "ts": str(self.ms())})
        self.ask(("mark", instId))
        return out

    def limits(self, instId="", **more) -> list:
        p = self.m(instId).price
        return [{"instId": instId, "instType": self.kind(instId), "buyLmt": show(p * 1.05), "sellLmt": show(p * 0.95), "ts": str(self.ms())}]

    def rates(self, instId="", *a, limit="1", **more) -> list:
        last = int(self.account.now) // 28800 * 28800000
        return [{"instId": instId, "instType": "SWAP", "fundingRate": "0.0001", "nextFundingRate": "0.0001", "realizedRate": "0.0001", "fundingTime": str(last - 28800000 * i + (28800000 if limit == "1" else 0)), "nextFundingTime": str(last + 57600000)}
                for i in range(min(int(limit or 1), 100))]

    def instruments(self, instType="SPOT", uly="", instFamily="", instId="", **more) -> list:
        out = []
        for s in [instId] if instId else self.every(instType):
            have, self.account.markets = self.account.markets, dict(self.account.markets)       # looking at a market's rules is not using it
            try:
                m = self.m(s)
                base, quote, kind = *(s.upper().split("-") + ["USDT"])[:2], self.kind(s)
                swap = kind != "SPOT"
                step, tick, unit = "0.01" if swap else show(m.step), show(m.tick), (100.0 if base == "BTC" else 10.0) if quote == "USD" else SIZES.get(base, 1.0)
            finally:
                self.account.markets = have
            out.append({"instType": kind, "instId": s, "uly": f"{base}-{quote}" if swap else "", "instFamily": f"{base}-{quote}" if swap else "", "baseCcy": "" if swap else base, "quoteCcy": "" if swap else quote, "category": "1", "alias": "",
                        "settleCcy": (base if quote == "USD" else quote) if swap else "", "ctVal": show(unit) if swap else "", "ctMult": "1" if swap else "", "ctValCcy": (quote if quote == "USD" else base) if swap else "", "lever": "100",
                        "tickSz": tick, "lotSz": step, "minSz": step, "ctType": ("inverse" if quote == "USD" else "linear") if swap else "", "state": "live", "listTime": "1573557408000", "expTime": "", "maxMktSz": "1000000", "maxLmtSz": "1000000"})
        return out

    def moment(self, **more) -> list:
        self.ask()
        return [{"ts": str(self.ms())}]

    # ---- orders
    def send(self, inst, side, kind, sz, spot, posSide="", reduceOnly="", money=False, tag="", **more):
        m, way = self.m(inst), 1 if str(side).lower() == "buy" else -1
        bucket = {"long": "LONG", "short": "SHORT"}.get(str(posSide or "").lower(), "")
        if not spot:
            self.futures()
        against = bucket and (way < 0) == (bucket == "LONG")
        whole = more.pop("whole", False)
        n = number(sz)
        coins = None if whole or n is None else n if money else n * self.size(inst, m)
        reduce = not whole and (true(reduceOnly) or bool(against))
        return self.account.order(self.name(inst), way, None if money else coins, kind, money=coins if money else None, reduce=reduce, whole=whole, bucket=bucket, tag=str(tag or ""), **more)

    def place(self, instId="", tdMode="", side="buy", ordType="market", sz="", ccy="", clOrdId="", tag="", posSide="", px="", reduceOnly="", tgtCcy="", stpMode="", attachAlgoOrds=None, **more) -> list:
        spot = self.kind(instId) == "SPOT" and str(tdMode or "cash").lower() == "cash"
        kind = str(ordType).lower()
        market = kind in ("market", "optimal_limit_ioc")
        note = {"tdMode": tdMode or "cash", "ordType": ordType}
        money = self.kind(instId) == "SPOT" and market and str(side).lower() == "buy" and str(tgtCcy or "quote_ccy") == "quote_ccy"
        try:
            o = self.send(instId, side, "market" if market else "limit", sz, spot, posSide, reduceOnly, money, clOrdId, price=None if market else number(px), post=kind == "post_only", tif=kind if kind in ("ioc", "fok") else "gtc", note=note)
            for q in attachAlgoOrds if isinstance(attachAlgoOrds, (list, tuple)) else [attachAlgoOrds] if attachAlgoOrds else [more] if more.get("tpTriggerPx") or more.get("slTriggerPx") else []:
                loss, gain = number(q.get("slTriggerPx")), number(q.get("tpTriggerPx"))
                if loss or gain:
                    beyond = number(q.get("slOrdPx"))
                    self.account.attach(o, loss, gain, beyond if beyond and beyond > 0 else None, tag="algo", note=note)
        except ex.Refused as e:
            code, said = WRONG.get(e.args[0], ("51000", str(e.args[-1])))
            raise Said("1", "All operations failed", [{"ordId": "", "clOrdId": clOrdId, "tag": tag, "sCode": code, "sMsg": said, "ts": str(self.ms())}]) from None
        self.ask()
        return [{"ordId": o.id, "clOrdId": o.tag, "tag": tag, "sCode": "0", "sMsg": "Order placed", "ts": str(self.ms())}]

    def algo(self, instId="", tdMode="", side="buy", ordType="conditional", sz="", ccy="", posSide="", reduceOnly="", tpTriggerPx="", tpOrdPx="", slTriggerPx="", slOrdPx="", triggerPx="", orderPx="", tgtCcy="", algoClOrdId="",
             callbackRatio="", callbackSpread="", activePx="", closeFraction="", **more) -> list:
        """[ALGO]"""
        spot = self.kind(instId) == "SPOT" and str(tdMode or "cash").lower() == "cash"
        m, a, way, kind, made = self.m(instId), self.account, 1 if str(side).lower() == "buy" else -1, str(ordType).lower(), []
        more = {"note": {"tdMode": tdMode or "cash", "ordType": ordType, "algo": True}, "tag": algoClOrdId or more.get("clOrdId") or ""}
        have = a.held(m, {"long": "LONG", "short": "SHORT"}.get(str(posSide or "").lower(), ""))
        closes = bool(have) and (have > 0) != (way > 0)
        whole = bool(number(closeFraction)) or closes and number(sz) is None

        def limit(px):
            return number(px) if number(px) and float(px) > 0 else None
        try:
            if kind == "trigger":
                beyond, px = (float(triggerPx) > m.price) == (way > 0), limit(orderPx)
                made.append(self.send(instId, side, ("stop" if beyond else "target") + ("_limit" if px else ""), sz, spot, posSide, reduceOnly, stop=float(triggerPx), price=px, **more))
            elif kind == "move_order_stop":
                size = {"trail_percent": 100 * float(callbackRatio)} if number(callbackRatio) else {"trail": float(callbackSpread)}
                made.append(self.send(instId, side, "trail", sz, spot, posSide, reduceOnly or closes, whole=whole, **size, **({"activation": float(activePx)} if number(activePx) else {}), **more))
            elif kind in ("conditional", "oco"):
                group = f"algo{a.number + 1}"
                for level, px, word in ((slTriggerPx, slOrdPx, "stop"), (tpTriggerPx, tpOrdPx, "target")):
                    if number(level):
                        made.append(self.send(instId, side, word + ("_limit" if limit(px) else ""), sz, spot, posSide, reduceOnly or closes and not spot, whole=whole, stop=float(level), price=limit(px), group=group, **more))
            else:
                raise Said("51000", "Parameter ordType error")
        except (ex.Refused, ValueError) as e:
            code, said = WRONG.get(e.args[0], ("51000", str(e.args[-1])))
            raise Said("1", "", [{"algoId": "", "algoClOrdId": algoClOrdId, "clOrdId": "", "sCode": code, "sMsg": said}]) from None
        if not made:
            raise Said("1", "", [{"algoId": "", "algoClOrdId": algoClOrdId, "clOrdId": "", "sCode": "51000", "sMsg": "Parameter tpTriggerPx or slTriggerPx error"}])
        return [{"algoId": made[0].id, "algoClOrdId": algoClOrdId, "clOrdId": "", "sCode": "0", "sMsg": ""}]

    def shown(self, o) -> dict:
        unit = self.size(o.name, o.market) if o.name.endswith("-SWAP") or o.name.count("-") > 1 else 1.0
        state = {"new": "live", "held": "live", "filled": "filled", "canceled": "canceled", "expired": "canceled", "rejected": "canceled"}[o.status]
        gain = sum(f[4] for f in self.account.fills[-200:] if f[0] is o)
        d = {"instType": self.kind(o.name), "instId": o.name, "ordId": o.id, "clOrdId": o.tag, "tag": "", "px": show(o.price) if o.price else "", "sz": show(round(o.quantity / unit, 8)), "side": "buy" if o.side > 0 else "sell",
             "posSide": o.bucket.lower() or "net", "ordType": o.note.get("ordType") or "market", "tdMode": o.note.get("tdMode") or "cross", "accFillSz": show(round(o.filled / unit, 8)), "fillPx": show(o.average) if o.filled else "", "tradeId": o.id if o.filled else "",
             "fillSz": show(round(o.filled / unit, 8)), "fillTime": str(int(o.updated * 1000)) if o.filled else "", "avgPx": show(o.average) if o.filled else "", "state": state, "lever": show(self.account.leverage), "pnl": show(gain), "fee": "0",
             "feeCcy": "USDT", "rebate": "0", "rebateCcy": "USDT", "category": "normal", "reduceOnly": str(bool(o.reduce or o.whole)).lower(), "cTime": str(int(o.created * 1000)), "uTime": str(int(o.updated * 1000)), "ccy": "", "tgtCcy": "", "source": ""}
        if o.stop is not None or o.kind == "trail":
            word = o.kind.split("_")[0]
            d |= {"algoId": o.id, "algoClOrdId": o.tag, "slTriggerPx": show(o.stop) if word == "stop" else "", "tpTriggerPx": show(o.stop) if word == "target" else "", "triggerPx": show(o.stop or 0), "slOrdPx": "-1", "tpOrdPx": "-1",
                  "actualPx": show(o.average) if o.filled else "", "state": "effective" if o.filled else state}
        return d

    def one(self, ordId="", clOrdId="", **more):
        o = self.account.orders.get(str(ordId)) if ordId else next((x for x in reversed(self.account.orders.values()) if clOrdId and x.tag == clOrdId), None)
        if o is None:
            raise Said("51603", "Order does not exist")
        return o

    def get_one(self, instId="", ordId="", clOrdId="", algoId="", algoClOrdId="", **more) -> list:
        self.ask(("order", ordId, clOrdId, algoId))
        return [self.shown(self.one(ordId or algoId, clOrdId or algoClOrdId))]

    def cancel_one(self, instId="", ordId="", clOrdId="", **more) -> list:
        try:
            o = self.one(ordId, clOrdId)
        except Said:
            o = None
        if o is None or not o.open:
            raise Said("1", "All operations failed", [{"ordId": ordId, "clOrdId": clOrdId, "sCode": "51400", "sMsg": "Cancellation failed as the order has been filled, canceled or does not exist."}])
        self.account.cancel(o.id)
        return [{"ordId": o.id, "clOrdId": o.tag, "sCode": "0", "sMsg": ""}]

    def many(self, rows, how) -> list:
        out, bad = [], 0
        for q in rows if isinstance(rows, (list, tuple)) else [rows]:
            try:
                out += how(**q)
            except Said as e:
                out += e.data
                bad += 1
        if bad:
            raise Said("1" if bad == len(out) else "2", "Operation failed.", out)
        return out

    def cancel_algos(self, params=(), **more) -> list:
        def one(algoId="", **q):
            o = self.account.orders.get(str(algoId))
            if o is None or not o.open:
                raise Said("1", "", [{"algoId": algoId, "sCode": "51400", "sMsg": "Cancellation failed"}])
            for x in [x for x in self.account.waiting.values() if x is o or o.group and x.group == o.group]:
                self.account.cancel(x.id)
            return [{"algoId": o.id, "sCode": "0", "sMsg": ""}]
        return self.many(params or more, one)

    def amend(self, instId="", cxlOnFail="", ordId="", clOrdId="", reqId="", newSz="", newPx="", **more) -> list:
        o = self.one(ordId, clOrdId)
        if number(newSz):
            o.quantity = float(newSz) * self.size(o.name, o.market)
        if number(newPx):
            o.price = float(newPx)
        return [{"ordId": o.id, "clOrdId": o.tag, "reqId": reqId, "sCode": "0", "sMsg": ""}]

    def amend_algo(self, instId="", algoId="", newSz="", newSlTriggerPx="", newTpTriggerPx="", **more) -> list:
        o = self.one(algoId)
        for x in [x for x in self.account.waiting.values() if x is o or o.group and x.group == o.group]:
            level = number(newSlTriggerPx if x.kind.startswith("stop") else newTpTriggerPx)
            x.stop = level or x.stop
            x.quantity = float(newSz) * self.size(x.name, x.market) if number(newSz) else x.quantity
        return [{"algoId": algoId, "algoClOrdId": "", "sCode": "0", "sMsg": ""}]

    def rows_of(self, rows, instId, limit, instType="") -> list:
        self.ask(("orders", instId))
        m = self.m(instId) if instId else None
        return [self.shown(o) for o in [o for o in rows if (m is None or o.market is m) and (not instType or self.kind(o.name) == KINDS.get(instType, instType))][::-1][:int(limit or 100)]]

    def pending(self, instType="", uly="", instId="", ordType="", state="", *a, limit="", **more) -> list:
        return self.rows_of([o for o in self.account.waiting.values() if not o.note.get("algo") and o.tag != "algo"], instId, limit, instType)

    def algos(self, ordType="", algoId="", instType="", instId="", *a, limit="", **more) -> list:
        rows = [o for o in self.account.waiting.values() if o.note.get("algo") or o.tag == "algo"]
        return self.rows_of([o for o in rows if (not algoId or o.id == str(algoId)) and (not ordType or o.tag == "algo" or str(o.note.get("ordType")) in str(ordType))], instId, limit)

    def algos_done(self, ordType="", state="", algoId="", *a, instId="", limit="", **more) -> list:
        return self.rows_of([o for o in self.account.orders.values() if not o.open and (o.note.get("algo") or o.tag == "algo")], instId, limit)

    def done(self, instType="", uly="", instId="", *a, limit="", **more) -> list:
        return self.rows_of([o for o in self.account.orders.values() if not o.open], instId, limit, instType)

    def fills(self, instType="", uly="", instId="", ordId="", *a, limit="", **more) -> list:
        self.ask(("fills", instId))
        m = self.m(instId) if instId else None
        rows = [f for f in self.account.fills if (m is None or f[0].market is m) and (not ordId or f[0].id == str(ordId))][::-1][:int(limit or 100)]
        return [{"instId": o.name, "instType": self.kind(o.name), "ordId": o.id, "clOrdId": o.tag, "tradeId": o.id, "side": "buy" if q > 0 else "sell", "posSide": o.bucket.lower() or "net", "fillPx": show(px), "fillPnl": show(gain),
                 "fillSz": show(round(abs(q) / self.size(o.name, o.market), 8)), "fee": "0", "feeCcy": "USDT", "execType": "T", "ts": str(int(t * 1000)), "fillTime": str(int(t * 1000))} for o, t, q, px, gain in rows]

    # ---- positions
    def positions(self, instType="", instId="", *a, **more) -> list:
        self.ask(("positions", instId))
        ac, out = self.account, []
        want = [self.m(x) for x in str(instId).split(",")] if instId else None
        for p in list(ac.positions.values()):
            if not p.quantity or ac.spot or want is not None and p.market not in want:
                continue
            name = p.name if self.kind(p.name) != "SPOT" else p.name + "-SWAP"
            px, unit, gain = p.market.price, self.size(name, p.market), ac.profit(p)
            n = round(abs(p.quantity) / unit, 8)
            margin = abs(p.quantity) * p.average / ac.leverage
            signed = show(n) if p.quantity > 0 or p.bucket else "-" + show(n)
            out.append({"instType": self.kind(name), "instId": name, "mgnMode": more.get("mgnMode") or "cross", "posId": str(int(p.since)), "posSide": p.bucket.lower() or "net", "pos": signed, "availPos": show(n), "avgPx": show(p.average), "markPx": show(px),
                        "last": show(px), "upl": show(gain), "uplRatio": show(gain / margin if margin else 0), "lever": show(ac.leverage), "liqPx": "", "margin": show(margin), "imr": show(margin), "mmr": show(margin / 10), "mgnRatio": "100",
                        "notionalUsd": show(abs(p.quantity) * px), "ccy": "USDT", "posCcy": "", "adl": "1", "bePx": show(p.average), "realizedPnl": "0", "pnl": "0", "fee": "0", "fundingFee": "0", "closeOrderAlgo": [], "cTime": str(int(p.since * 1000)),
                        "uTime": str(self.ms()), "tradeId": "1", "interest": "0"})
        return out

    def close(self, instId="", mgnMode="", posSide="", ccy="", autoCxl="", **more) -> list:
        m, hit = self.m(instId), False
        want = {"long": "LONG", "short": "SHORT"}.get(str(posSide or "").lower())
        for p in list(self.account.positions.values()):
            if p.market is m and p.quantity and (want is None or p.bucket == want or not p.bucket and (p.quantity > 0) == (want == "LONG")):
                self.account.order(p.name, -1 if p.quantity > 0 else 1, None, "market", whole=True, bucket=p.bucket, note={"tdMode": mgnMode, "ordType": "market"})
                hit = True
        if not hit:
            raise Said("51023", "Position does not exist")
        return [{"instId": instId, "posSide": posSide or "net", "clOrdId": "", "tag": ""}]

    def closed(self, instType="", instId="", *a, limit="", **more) -> list:
        self.ask(("closed", instId))
        m = self.m(instId) if instId else None
        rows = [f for f in self.account.fills if f[4] and (m is None or f[0].market is m)][::-1][:int(limit or 100)]
        return [{"instId": o.name, "instType": self.kind(o.name), "mgnMode": "cross", "type": "2", "openAvgPx": show(px - gain / -q), "closeAvgPx": show(px), "openMaxPos": show(round(abs(q) / self.size(o.name, o.market), 8)), "realizedPnl": show(gain),
                 "closeTotalPos": show(round(abs(q) / self.size(o.name, o.market), 8)), "pnl": show(gain), "pnlRatio": "0", "lever": show(self.account.leverage), "direction": "long" if q < 0 else "short", "posSide": o.bucket.lower() or "net",
                 "cTime": str(int(t * 1000)), "uTime": str(int(t * 1000)), "posId": o.id, "ccy": "USDT"} for o, t, q, px, gain in rows]

    def set_mode(self, posMode="net_mode", **more) -> list:
        self.account.hedge = str(posMode) == "long_short_mode"
        return [{"posMode": posMode}]

    def lever(self, lever="", mgnMode="", instId="", ccy="", posSide="", **more) -> list:
        self.futures()
        if number(lever):
            self.account.leverage = max(min(float(lever), 125.0), 1.0)
        return [{"lever": show(self.account.leverage), "mgnMode": mgnMode, "instId": instId, "posSide": posSide or "net"}]

    def levers(self, mgnMode="", instId="", **more) -> list:
        return [{"instId": s, "mgnMode": mgnMode or "cross", "posSide": b, "lever": show(self.account.leverage), "ccy": ""} for s in str(instId).split(",") for b in (("long", "short") if self.account.hedge else ("net",))]

    # ---- money
    def purses(self, ccy="", *a, **more) -> list:
        self.ask("balance")
        a_, rows = self.account, []
        free, whole = max(a_.free(), 0.0), a_.cash if a_.spot else a_.equity()
        bound = max(whole - free, 0.0)
        for coin, eq, avail, px in [("USDT", whole, free, 1.0)] + [(re.split("[-/]", p.name)[0], p.quantity, p.quantity, p.market.price) for p in a_.positions.values() if a_.spot and p.quantity]:
            rows.append({"ccy": coin, "eq": show(eq), "cashBal": show(a_.cash if coin == "USDT" else eq), "availBal": show(avail), "availEq": show(avail), "frozenBal": show(bound if coin == "USDT" else 0), "ordFrozen": "0", "eqUsd": show(eq * px), "disEq": show(eq * px),
                         "upl": show(a_.equity() - a_.cash if coin == "USDT" and not a_.spot else 0), "uplLiab": "0", "liab": "0", "crossLiab": "0", "isoLiab": "0", "isoEq": "0", "isoUpl": "0", "interest": "0", "mgnRatio": "", "notionalLever": "0", "maxLoan": "0",
                         "stgyEq": "0", "twap": "0", "uTime": str(self.ms()), "bal": show(eq)})
        if ccy:
            want = str(ccy).upper().split(",")
            rows = [r for r in rows if r["ccy"] in want]
        return [{"totalEq": show(a_.equity()), "adjEq": show(a_.equity()), "availEq": show(free), "isoEq": "0", "ordFroz": "0", "imr": show(bound), "mmr": show(bound / 10), "mgnRatio": "100", "notionalUsd": "0", "upl": show(a_.equity() - a_.cash),
                 "uTime": str(self.ms()), "details": rows}]

    def funds(self, ccy="", **more) -> list:
        return [{"ccy": r["ccy"], "bal": r["eq"], "availBal": r["availBal"], "frozenBal": r["frozenBal"]} for r in self.purses(ccy)[0]["details"]]

    def config(self, **more) -> list:
        return [{"uid": "1", "mainUid": "1", "acctLv": "2", "posMode": "long_short_mode" if self.account.hedge else "net_mode", "autoLoan": False, "greeksType": "PA", "level": "Lv1", "levelTmp": "", "ctIsoMode": "automatic", "mgnIsoMode": "automatic",
                 "perm": "read_only,trade", "label": "bot", "roleType": "0"}]

    def largest(self, instId="", tdMode="", *a, **more) -> list:
        m = self.m(instId)
        lever = 1.0 if self.kind(instId) == "SPOT" and tdMode == "cash" else self.account.leverage
        n = show(max(self.account.free(), 0.0) * lever / m.price / self.size(instId, m))
        held = show(abs(self.account.held(m)) / self.size(instId, m)) if lever == 1.0 else n
        return [{"instId": instId, "ccy": "USDT", "maxBuy": n, "maxSell": held, "availBuy": show(max(self.account.free(), 0.0)), "availSell": held}]

    def fee(self, instType="", *a, **more) -> list:
        return [{"instType": instType, "level": "Lv1", "maker": "0", "taker": "0", "makerU": "0", "takerU": "0", "ts": str(self.ms())}]

    def interest(self, instType="SWAP", uly="", instId="", *a, **more) -> list:
        return [{"instType": instType, "instId": s, "oi": "1000000", "oiCcy": "10000", "ts": str(self.ms())} for s in ([instId] if instId else self.every(instType))]

    def fine(self, *a, **more) -> list:
        return []


# a method of a client -> the address behind it, the exchange's method; the words given without a name are those of the exchange's method
CALLS = {"candles": ("market/candles", "get_candlesticks get_candles"), "ticker": ("market/ticker", "get_ticker"), "tickers": ("market/tickers", "get_tickers"), "book": ("market/books", "get_orderbook get_order_book get_books"),
         "trades": ("market/trades", "get_trades"), "marks": ("public/mark-price", "get_mark_price"), "limits": ("public/price-limit", "get_price_limit"), "rates": ("public/funding-rate", "get_funding_rate"),
         "instruments": ("public/instruments", "get_instruments"), "moment": ("public/time", "get_system_time get_time"), "interest": ("public/open-interest", "get_open_interest"),
         "place": ("trade/order", "place_order set_order"), "algo": ("trade/order-algo", "place_algo_order set_order_algo"), "get_one": ("trade/order", "get_order get_order_details get_orders"), "cancel_one": ("trade/cancel-order", "cancel_order set_cancel_order"),
         "amend": ("trade/amend-order", "amend_order set_amend_order"), "amend_algo": ("trade/amend-algos", "amend_algo_order"), "cancel_algos": ("trade/cancel-algos", "cancel_algo_order cancel_advance_algos set_cancel_algos"),
         "pending": ("trade/orders-pending", "get_order_list get_orders_pending"), "algos": ("trade/orders-algo-pending", "order_algos_list get_orders_algo_pending"), "algos_done": ("trade/orders-algo-history", "order_algos_history get_orders_algo_history"),
         "done": ("trade/orders-history", "get_orders_history get_orders_history_archive orders_history_archive"), "fills": ("trade/fills", "get_fills get_fills_history"), "close": ("trade/close-position", "close_positions set_close_position"),
         "positions": ("account/positions", "get_positions"), "closed": ("account/positions-history", "get_positions_history"), "set_mode": ("account/set-position-mode", "set_position_mode get_position_mode"),
         "lever": ("account/set-leverage", "set_leverage"), "levers": ("account/leverage-info", "get_leverage get_leverage_info"), "purses": ("account/balance", "get_account_balance get_account get_balance"), "config": ("account/config", "get_account_config get_config"),
         "largest": ("account/max-size", "get_max_order_size get_maximum_trade_size get_max_avail_size get_max_size"), "fee": ("account/trade-fee", "get_fee_rates get_trade_fee"), "funds": ("asset/balances", "get_balances get_asset_balances")}
MORE = {"get_history_candlesticks": "candles", "get_history_candles": "candles", "get_mark_price_candlesticks": "bare_candles", "get_index_candlesticks": "bare_candles", "get_markprice_candlesticks": "bare_candles", "get_index_ticker": "ticker", "funding_rate_history": "rates", "get_funding_rate_history": "rates"}
METHODS = {name: how for how, (_, names) in CALLS.items() for name in names.split()} | MORE
PATHS = {path: how for how, (path, _) in CALLS.items()} | {"market/history-candles": "candles", "market/mark-price-candles": "bare_candles", "market/index-candles": "bare_candles", "market/history-mark-price-candles": "bare_candles",
                                                           "public/funding-rate-history": "rates", "trade/orders-history-archive": "done", "trade/fills-history": "fills", "account/max-avail-size": "largest", "account/instruments": "instruments",
                                                           "trade/cancel-advance-algos": "cancel_algos", "market/books-lite": "book", "market/books-full": "book"}


def answer(how, *a, **k) -> dict:
    """an answer in the exchange's words"""
    ok = Okx()
    try:
        if how.startswith("many "):
            data = ok.many(a[0] if a else next(iter(k.values()), []), getattr(ok, how[5:]))
        elif how == "cancel_algos" and k:
            data = ok.cancel_algos(k.get("params") or k.get("orders_data") or [k])
        else:
            data = getattr(ok, how)(*a, **{x: v for x, v in k.items() if v is not None})
    except Said as e:
        return {"code": e.code, "msg": e.msg, "data": e.data}
    except ex.Refused as e:
        code, said = WRONG.get(e.args[0], ("51000", str(e.args[-1])))
        return {"code": code, "msg": said, "data": []}
    return {"code": "0", "msg": "", "data": data}


class Client:
    """any of the packages' classes: TradeAPI, AccountAPI, MarketAPI, PublicAPI, FundingAPI ..."""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        how = METHODS.get(name) or {"place_multiple_orders": "many place", "cancel_multiple_orders": "many cancel_one", "amend_multiple_orders": "many amend", "set_batch_orders": "many place", "set_cancel_batch_orders": "many cancel_one"}.get(name, "fine")
        if how == "rates" and "history" in name:
            return lambda *a, **k: answer(how, *a, **{"limit": "100"} | k)
        return lambda *a, **k: answer(how, *a, **k)


ADDRESS = re.compile(r"https?://(?:www|aws|my|eea|us)?\.?okx\.com/(?:api/v5|priapi/v5)/([\w/-]+)(?:\?(.*))?$", re.I)


def rest(method, url, params=None, data=None):
    """an address of www.okx.com: (status, answer), or None where it is another's"""
    found = ADDRESS.match(url)
    if not found:
        return None
    asked = dict(q.split("=", 1) for q in (found[2] or "").replace("%2C", ",").split("&") if "=" in q) | dict(params or {})
    path = found[1].strip("/")
    if path in ("trade/batch-orders", "trade/cancel-batch-orders"):
        return 200, answer("many " + ("place" if path == "trade/batch-orders" else "cancel_one"), data or [])
    if path == "trade/cancel-algos":
        return 200, answer("cancel_algos", data or [])
    how = "get_one" if path == "trade/order" and method == "GET" else "place" if path == "trade/order" else PATHS.get(path, "fine")
    if how == "rates" and "history" in path:
        asked = {"limit": "100"} | asked
    return 200, answer(how, **asked, **(data if isinstance(data, dict) else {}))


class Feed:
    """[STREAMS] a socket: what its channels say, minute after minute"""

    def __init__(self, url="", core=None):
        self.core, self.subs, self.ready, self.last, self.orders = core or Okx(), [], collections.deque(), {}, []
        self.core.account.listeners.append(lambda o, fill: self.orders.append(o))

    def wait(self) -> float:
        return max(60.0 - self.core.account.now % 60.0, 0.01)

    def hear(self, message):
        if message == "ping":
            return None
        try:
            q = json.loads(message) if isinstance(message, (str, bytes)) else message
        except ValueError:
            return None
        op = q.get("op")
        if op == "login":
            return {"event": "login", "code": "0", "msg": ""}
        if op == "subscribe":
            for arg in q.get("args") or ():
                self.add(arg)
                self.ready.append({"event": "subscribe", "arg": arg, "connId": "1"})
        elif op in ("order", "cancel-order", "batch-orders"):
            how = {"order": "many place", "batch-orders": "many place", "cancel-order": "many cancel_one"}[op]
            return {"id": q.get("id"), "op": op, **answer(how, q.get("args") or [])}
        return None

    def add(self, arg) -> None:
        if arg not in self.subs:
            self.subs.append(arg)
            self.last[len(self.subs) - 1] = self.core.account.now

    def step(self) -> None:
        core, a = self.core, self.core.account
        orders, self.orders = self.orders, []
        for i, arg in enumerate(list(self.subs)):
            kind, inst = str(arg.get("channel")), arg.get("instId")
            if kind.startswith(("candle", "mark-price-candle", "index-candle")):
                bar = kind.split("candle", 1)[1]
                seconds, before = FRAMES.get(re.sub("utc$", "", bar), 60), self.last[i]
                for row in core.candles(inst, bar=bar, limit=str(max(int((a.now - before) // seconds) + 2, 2)))[::-1]:
                    if float(row[0]) / 1000 + seconds > before:
                        self.put(arg, [row if kind.startswith("candle") else row[:5] + row[-1:]])
                self.last[i] = a.now
            elif kind == "tickers":
                self.put(arg, core.ticker(inst))
            elif kind.startswith(("books", "bbo")):
                self.put(arg, core.book(inst, 1 if kind.startswith("bbo") else 5))
            elif kind.startswith("trades"):
                self.put(arg, core.trades(inst, "1"))
            elif kind == "mark-price":
                self.put(arg, core.marks(instId=inst))
            elif kind == "funding-rate":
                self.put(arg, core.rates(inst))
            elif kind == "account":
                self.put(arg, core.purses())
            elif kind == "positions":
                self.put(arg, core.positions())
            elif kind.startswith("orders") and orders:
                self.put(arg, [core.shown(o) for o in orders])

    def put(self, arg, data) -> None:
        self.ready.append({"arg": arg, "data": data})


class WsAsync:
    """okx.websocket's clients: start, subscribe(args, callback)"""

    def __init__(self, *a, **k):
        self.feed, self.callback, self.task = Feed(), None, None

    async def start(self):
        self.task = asyncio.ensure_future(self.consume())

    connect = start

    async def consume(self):
        while True:
            self.feed.step()
            while self.feed.ready:
                message = self.feed.ready.popleft()
                if self.callback:
                    said = self.callback(json.dumps(message))
                    if inspect.isawaitable(said):
                        await said
            await asyncio.sleep(self.feed.wait())

    async def subscribe(self, params, callback=None, *a, **k):
        self.callback = callback or self.callback
        self.feed.hear({"op": "subscribe", "args": params})

    async def unsubscribe(self, params, callback=None, *a, **k):
        self.feed.subs = [s for s in self.feed.subs if s not in params]

    async def login(self):
        return True

    async def stop(self):
        if self.task:
            self.task.cancel()

    stop_sync = close = stop


def modules(account: ex.Account, ask) -> dict:
    Okx.account, Okx.ask = account, staticmethod(ask)
    binance_names.SOCKETS[re.compile(r"^wss?://ws(aws|pap|eea|us)?\.okx\.com", re.I)] = Feed
    out = {}

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        return m

    def any_client(name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Client
    module("okx")
    for new, old in (("Trade", "Trade"), ("Account", "Account"), ("MarketData", "Market"), ("PublicData", "Public"), ("Funding", "Funding"), ("TradingData", "TradingData"), ("SubAccount", "subAccount"), ("Convert", "Convert"), ("Grid", "Grid"),
                     ("SpreadTrading", "SpreadTrading"), ("CopyTrading", "CopyTrading"), ("Status", "status"), ("Earning", "Earning"), ("BlockTrading", "BlockTrading"), ("FDBroker", "Broker")):
        name = {"MarketData": "Market", "PublicData": "Public", "Status": "Status"}.get(new, new)
        module("okx." + new, **{name + "API": Client, new + "API": Client})
        module(f"okx.{old}_api", **{name + "API": Client, new + "API": Client})
        for word in (name + "API", new + "API"):
            setattr(out["okx"], word, Client)
    for path in ("FDBroker_api", "Broker_api", "Rfq_api", "TradingBot_api", "SprdApi_api", "Finance_api", "NDBroker_api", "Grid_api", "Finance", "Finance.Savings", "Finance.StakingDefi", "Finance.EthStaking", "Finance.FlexibleLoan", "AlgoTrade", "exceptions"):       # their class by any name
        module("okx." + path).__getattr__ = any_client
    names = ("Account", "Market", "Public", "Trade", "Asset", "Funding", "Status", "SubAccount", "Convert", "Finance", "Grid", "CopyTrading")
    module("okx.api", **{n: Client for n in names})
    for n in names + ("AlgoTrade",):
        module("okx.api." + n.lower(), **{n: Client})
    module("okx.api.AlgoTrade", AlgoTrade=Client)
    module("okx.websocket")
    for n in ("WsPublicAsync", "WsPrivateAsync"):
        module("okx.websocket." + n, **{n: WsAsync})
    module("okx.websocket.WsUtils", getServerTime=lambda *a: int(account.now), getLocalTime=lambda *a: int(account.now), initLoginParams=lambda *a, **k: json.dumps({"op": "login", "args": []}), isNotBlankStr=lambda x: bool(str(x or "").strip()))
    module("okx.consts", GET="GET", POST="POST", API_URL="https://www.okx.com")
    module("okx.okxclient", OkxClient=Client)
    module("okx.utils", get_timestamp=lambda: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), sign=lambda *a: b"", pre_hash=lambda *a: "")
    module("okx.exceptions", **{n: type(n, (Exception,), {}) for n in ("OkxAPIException", "OkxRequestException", "OkxParamsException")})
    out["okx"].exceptions = out["okx.exceptions"]
    for path in [p for p in out if p == "okx" or p.startswith("okx.") and p not in ("okx.websocket", "okx.websocket.WsPublicAsync", "okx.websocket.WsPrivateAsync")]:       # the package under its older name
        out["okex" + path[3:]] = out[path]
    return out
