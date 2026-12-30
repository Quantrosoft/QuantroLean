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
"""Alpaca for programs in Python on the simulated account of exchange.py, after the public descriptions of its API and of its two packages:
alpaca_trade_api (REST, Stream, StreamConn) and alpaca-py (alpaca.trading, alpaca.data), and the REST paths of its addresses asked with requests.

[LAST-BARS] Bars asked for with a limit and no start are the last ones; the real service begins with the current day there and gives almost none.
[HELD-SHARES] Shares that a waiting order would sell cannot be sold by a second one, and no order turns a position round, as with the broker.
[SMALL-LIST] The list of all shares is short: the largest ones and the coins."""
from __future__ import annotations

import asyncio
import datetime as dt
import enum
import json
import re
import sys
import types
import urllib.parse
import uuid

import numpy as np
import pandas as pd

from . import exchange as ex
from .quiet import Quiet

HOSTS = re.compile(r"^https?://([\w-]+\.)*alpaca\.markets(/|$)", re.I)
SHARES = ("SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "JPM", "XOM", "KO", "IWM", "GLD", "TLT", "NFLX", "ORCL", "WMT", "INTC")
LONG = {"open": "o", "high": "h", "low": "l", "close": "c", "volume": "v", "trade_count": "n", "vwap": "vw", "timestamp": "t", "time": "t", "symbol": "S", "price": "p", "size": "s", "ask_price": "ap", "ask_size": "as", "bid_price": "bp", "bid_size": "bs", "askprice": "ap", "bidprice": "bp", "asksize": "as", "bidsize": "bs",
        "exchange": "x", "conditions": "cond", "start": "t", "totalvolume": "v", "latest_trade": "latestTrade", "latest_quote": "latestQuote", "minute_bar": "minuteBar", "daily_bar": "dailyBar", "previous_daily_bar": "prevDailyBar", "prev_daily_bar": "prevDailyBar"}
MOMENTS = re.compile(r"(_at|^timestamp|^t|next_open|next_close)$")


class APIError(Exception):
    def __init__(self, error=None, http_error=None):
        self._error = error if isinstance(error, dict) else {"code": 0, "message": str(error)}
        self._http_error = self.http_error = http_error
        super().__init__(json.dumps(self._error) if not isinstance(error, dict) else self._error["message"])

    code = property(lambda self: self._error["code"])
    message = property(lambda self: self._error["message"])
    status_code = property(lambda self: {404: 404, 403: 403, 422: 422}.get(self.code // 100000, 422))
    request = response = property(lambda self: None)


def refusal(reason: str, said: str) -> APIError:
    return APIError({"code": {"balance": 40310000, "symbol": 42210000}.get(reason, 42210000), "message": "insufficient buying power" if reason == "balance" and "sell" not in said else said})


def when(value, end=False):
    """epoch seconds of a moment a program gives"""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float, np.number)):
        return float(value) / (1e9 if value > 1e17 else 1000 if value > 1e11 else 1)
    t = pd.Timestamp(value)
    day = end and (isinstance(value, dt.date) and not isinstance(value, dt.datetime) or isinstance(value, str) and len(value) == 10)
    return (t.tz_localize("UTC") if t.tzinfo is None else t).timestamp() + (86399 if day else 0)


def seconds_of(frame) -> int:
    said = str(getattr(frame, "value", frame) or "1Day")
    m = re.fullmatch(r"\s*(\d*)\s*([A-Za-z]+)\s*", said)
    if not m:
        raise APIError({"code": 40010001, "message": f"invalid timeframe: {said}"})
    unit = 2592000 if m[2] == "M" or m[2].lower().startswith("mo") else {"m": 60, "t": 60, "h": 3600, "d": 86400, "w": 604800}.get(m[2][0].lower())
    if unit is None:
        raise APIError({"code": 40010001, "message": f"invalid timeframe: {said}"})
    return int(m[1] or 1) * unit


def names_of(symbols) -> list:
    if isinstance(symbols, str):
        return [s.strip() for s in symbols.split(",") if s.strip()]
    return [str(s) for s in symbols]


def text(x) -> str | None:
    return None if x is None else f"{x:.9f}".rstrip("0").rstrip(".")


def iso(t) -> str | None:
    return None if t is None else dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Core:
    account, ask = None, staticmethod(lambda question=None: 0.0)
    closes: dict = {}
    machine = None        # the zone of the program's own clock, None for UTC
    COLUMNS = ["open", "high", "low", "close", "volume", "trade_count", "vwap"]

    def m(self, symbol) -> ex.Market:
        if not isinstance(symbol, str) or not symbol:
            raise APIError({"code": 42210000, "message": "symbol is required"})
        return self.account.market(symbol)

    def count(self, m, seconds) -> None:
        key = (m.name, seconds)
        self.account.asked[key] = self.account.asked.get(key, 0) + 1

    # ---- prices
    def meant(self, start, end) -> tuple:
        """[MEANT-NOW] (first, last) in epoch seconds. Alpaca reads a moment without a zone, or one with a Z set behind it, as UTC. A program that asks for
        the prices up to datetime.now() on a machine in New York means this minute; read as UTC that was hours ago, before the exchange opened"""
        first, last, now = when(start), when(end, True), self.account.now
        behind = -self.machine.utcoffset(dt.datetime.fromtimestamp(now, dt.timezone.utc).replace(tzinfo=None)).total_seconds() if self.machine else 0
        bare = isinstance(start, dt.datetime) and start.tzinfo is None and start.time() != dt.time()
        if behind <= 0 or not (first is not None and bare and first + behind <= now if last is None else now - behind - 1260 <= last <= now - behind + 90):
            return first, last
        whole_day = isinstance(start, dt.date) and not isinstance(start, dt.datetime) or isinstance(start, str) and len(start) == 10
        return first if first is None or whole_day else first + behind, None if last is None else last + behind

    def bars(self, symbol, frame, start=None, end=None, limit=None, newest=False) -> pd.DataFrame:
        m, seconds = self.m(symbol), seconds_of(frame)
        self.count(m, seconds)
        self.ask((symbol, seconds, str(start), limit))
        first, last = self.meant(start, end)
        first = None if first is None else first - (seconds - 1 if seconds >= 86400 and not isinstance(start, dt.date) and first % 86400 else 0) * 0
        rows = m.candles(seconds, None if first is not None and newest else min(int(limit), 10000) if limit else None if first is not None else 1000, first, last)
        if first is not None and newest and limit:
            rows = rows[-int(limit):]
        t = pd.to_datetime(rows[:, 0].astype("int64"), unit="s", utc=True)
        if seconds >= 86400 and not m.coin:       # a day begins at midnight in New York
            t = t.tz_localize(None).tz_localize("America/New_York").tz_convert("UTC")
        out = pd.DataFrame({"open": rows[:, 1], "high": rows[:, 2], "low": rows[:, 3], "close": rows[:, 4], "volume": rows[:, 5], "trade_count": rows[:, 5], "vwap": rows[:, 1:5].mean(axis=1) if len(rows) else rows[:, 4]}, index=pd.DatetimeIndex(t, name="timestamp"))
        return out[::-1] if newest else out

    def raw_bars(self, frame: pd.DataFrame, symbol=None) -> list:
        return [{"t": t.isoformat().replace("+00:00", "Z"), "o": o, "h": h, "l": lo, "c": c, "v": v, "n": int(n), "vw": w} | ({"S": symbol} if symbol else {}) for t, o, h, lo, c, v, n, w in zip(frame.index, *(frame[k].tolist() for k in self.COLUMNS))]

    def trade(self, symbol) -> dict:
        m = self.m(symbol)
        self.count(m, 60)
        self.ask(("trade", symbol))
        return {"t": iso(float(m.t[max(m.i, 0)]) if not self.account.trades(m) else self.account.now), "x": "V", "p": m.price, "s": 100, "cond": ["@"], "i": 1, "z": "C", "S": symbol}

    def quote(self, symbol) -> dict:
        m, q = self.m(symbol), self.trade(symbol)
        return {"t": q["t"], "ax": "V", "ap": round(m.price + m.tick / 2, 6), "as": 5, "bx": "V", "bp": round(m.price - m.tick / 2, 6), "bs": 5, "cond": ["R"], "S": symbol}

    def snapshot(self, symbol) -> dict:
        minute, day = self.raw_bars(self.bars(symbol, "1Min", limit=1), symbol), self.raw_bars(self.bars(symbol, "1Day", limit=2), symbol)
        return {"latestTrade": self.trade(symbol), "latestQuote": self.quote(symbol), "minuteBar": minute[-1] if minute else None, "dailyBar": day[-1] if day else None, "prevDailyBar": day[-2] if len(day) > 1 else None, "symbol": symbol}

    def clock(self) -> dict:
        now = self.ask("clock")
        s, after = ex.sessions(now, 2)
        is_open = s[1] <= now
        return {"timestamp": iso(now), "is_open": is_open, "next_open": iso(after[1] if is_open else s[1]), "next_close": iso(s[2])}

    def calendar(self, start=None, end=None) -> list:
        day = pd.Timestamp(start).date() if start else dt.date(2016, 1, 4)
        last = pd.Timestamp(end).date() if end else dt.date(2029, 12, 31)
        out = []
        while day <= last:
            s = ex.session(day)
            if s:
                shut = dt.datetime.fromtimestamp(s[1], ex.NEW_YORK)
                out.append({"date": day.isoformat(), "open": "09:30", "close": shut.strftime("%H:%M"), "session_open": "0400", "session_close": "2000"})
            day += dt.timedelta(1)
        return out

    def asset(self, symbol) -> dict:
        coin = "/" in symbol or re.sub(r"USDT?$", "", symbol) in ex.COINS
        return {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, symbol)), "class": "crypto" if coin else "us_equity", "asset_class": "crypto" if coin else "us_equity", "exchange": "CRYPTO" if coin else "NASDAQ", "symbol": symbol, "name": symbol, "status": "active", "tradable": True, "marginable": not coin, "shortable": not coin,
                "easy_to_borrow": not coin, "fractionable": True, "maintenance_margin_requirement": 30, "min_order_size": "0.0001", "min_trade_increment": "0.0001", "price_increment": "0.01", "attributes": []}

    def assets(self, kind=None) -> list:
        kind = str(getattr(kind, "value", kind) or "us_equity")
        return [self.asset(s) for s in ([c + "/USD" for c in ex.COINS if c + "USD" in self.account.available] if kind == "crypto" else [s for s in SHARES if s in self.account.available])]

    # ---- money
    def money(self) -> dict:
        self.ask("account")
        a = self.account
        day, now = dt.datetime.fromtimestamp(a.now, ex.NEW_YORK).date(), a.equity()
        earlier = [d for d in self.closes if d < day]
        last = self.closes[max(earlier)] if earlier else a.first
        self.closes[day] = now
        held = [(p, p.quantity * p.market.price * a.rate(p.market)) for p in a.positions.values() if p.quantity]
        up, down = sum(v for _, v in held if v > 0), sum(v for _, v in held if v < 0)
        power = max(a.free(), 0.0) * a.leverage
        return {"id": "00000000-0000-4000-8000-000000000001", "account_number": "PA0000000001", "status": "ACTIVE", "crypto_status": "ACTIVE", "currency": "USD", "cash": text(now - up - down), "portfolio_value": text(now), "equity": text(now), "last_equity": text(last), "buying_power": text(power), "daytrading_buying_power": text(power),
                "regt_buying_power": text(power / 2), "non_marginable_buying_power": text(power / a.leverage), "options_buying_power": text(power / a.leverage), "multiplier": str(int(a.leverage)), "long_market_value": text(up), "short_market_value": text(down), "initial_margin": text((up - down) / 2), "maintenance_margin": text((up - down) * 0.3),
                "last_maintenance_margin": "0", "pattern_day_trader": False, "trading_blocked": False, "transfers_blocked": False, "account_blocked": False, "trade_suspended_by_user": False, "shorting_enabled": True, "daytrade_count": 0, "sma": "0", "accrued_fees": "0", "created_at": "2020-01-02T15:00:00Z"}

    def position(self, p: ex.Position) -> dict:
        a, m, q = self.account, p.market, p.quantity
        gain, cost = a.profit(p), q * p.average
        day = m.candles(86400, 2)
        before = float(day[0, 4]) if len(day) > 1 else p.average
        return {"asset_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, p.name)), "symbol": p.name.replace("/", ""), "exchange": "CRYPTO" if m.coin else "NASDAQ", "asset_class": "crypto" if m.coin else "us_equity", "qty": text(q), "qty_available": text(max(abs(q) - self.promised(m), 0.0)), "avg_entry_price": text(p.average), "side": "long" if q > 0 else "short",
                "market_value": text(q * m.price), "cost_basis": text(cost), "unrealized_pl": text(gain), "unrealized_plpc": text(gain / abs(cost) if cost else 0.0), "unrealized_intraday_pl": text(gain), "unrealized_intraday_plpc": text(gain / abs(cost) if cost else 0.0), "current_price": text(m.price), "lastday_price": text(before),
                "change_today": text(m.price / before - 1), "asset_marginable": not m.coin}

    def positions(self) -> list:
        self.ask("positions")
        return [self.position(p) for p in self.account.positions.values() if p.quantity]

    def open_position(self, symbol) -> dict:
        self.ask(("position", symbol))
        p = self.account.positions.get((self.m(str(symbol)).name, ""))
        if not p or not p.quantity:
            raise APIError({"code": 40410000, "message": "position does not exist"})
        return self.position(p)

    def promised(self, m) -> float:
        """[HELD-SHARES] what waiting orders would close, one of each group"""
        have, out = self.account.held(m), {}
        for o in self.account.waiting.values():
            if o.market is m and o.status == "new" and o.side * have < 0:
                out[o.group or o.id] = max(out.get(o.group or o.id, 0.0), o.quantity)
        return min(sum(out.values()), abs(have))

    # ---- orders
    @staticmethod
    def number(o) -> str:
        return f"00000000-0000-4000-8000-{int(o.id):012d}"

    def shown(self, o: ex.Order, legs=True) -> dict:
        kind = {"target": "limit", "target_limit": "limit", "trail": "trailing_stop"}.get(o.kind, o.kind)
        status = o.status if o.status != "new" or self.account.trades(o.market) else "accepted"
        at = lambda *states: iso(o.updated) if o.status in states else None      # noqa: E731
        children = [c for c in self.account.orders.values() if c.parent == o.id] if legs else []
        return {"id": self.number(o), "client_order_id": o.tag or self.number(o), "created_at": iso(o.created), "updated_at": iso(o.updated), "submitted_at": iso(o.created), "filled_at": at("filled"), "expired_at": at("expired"), "canceled_at": at("canceled"), "failed_at": at("rejected"), "replaced_at": None, "replaced_by": None, "replaces": None,
                "asset_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, o.name)), "symbol": o.name, "asset_class": "crypto" if o.market.coin else "us_equity", "notional": None, "qty": text(o.quantity), "filled_qty": text(o.filled), "filled_avg_price": text(o.average) if o.filled else None, "order_class": o.note.get("class", ""), "order_type": kind, "type": kind,
                "side": "buy" if o.side > 0 else "sell", "time_in_force": o.tif, "limit_price": text(o.price if o.price is not None else o.stop if kind == "limit" else None), "stop_price": text(o.stop) if kind != "limit" else None, "status": status, "extended_hours": False, "legs": [self.shown(c, False) for c in children] or None,
                "trail_percent": text(o.trail_percent), "trail_price": text(o.trail), "hwm": text(o.extreme)}

    def submit(self, symbol=None, qty=None, side=None, type=None, time_in_force=None, limit_price=None, stop_price=None, client_order_id=None, extended_hours=None, order_class=None, take_profit=None, stop_loss=None, trail_price=None, trail_percent=None, notional=None, **more) -> dict:     # noqa: A002
        plain = lambda x: str(getattr(x, "value", x) or "").lower()      # noqa: E731
        number = lambda x: None if x in (None, "") else float(x)     # noqa: E731
        field = lambda x, k: number(x.get(k) if isinstance(x, dict) else getattr(x, k, None)) if x else None      # noqa: E731
        a, m = self.account, self.m(symbol)
        way = {"buy": 1, "sell": -1, "sell_short": -1, "buy_to_cover": 1}.get(plain(side))
        kind = {"market": "market", "": "market", "limit": "limit", "stop": "stop", "stop_limit": "stop_limit", "trailing_stop": "trail"}.get(plain(type))
        if way is None or kind is None:
            raise APIError({"code": 40010001, "message": f"invalid side or type: {plain(side)} {plain(type)}"})
        tif, group = plain(time_in_force) or "day", plain(order_class)
        limit, stop, quantity = number(limit_price), number(stop_price), number(qty)
        gain, loss, loss_limit = field(take_profit, "limit_price"), field(stop_loss, "stop_price"), field(stop_loss, "limit_price")
        have, price = a.held(m), limit or m.price
        if have * way < 0 and quantity is not None:       # [HELD-SHARES]
            left = abs(have) - self.promised(m)
            if quantity > left * (1 + 1e-9):
                raise APIError({"code": 40310000, "message": f"insufficient qty available for order (requested: {text(quantity)}, available: {text(max(left, 0.0))})", "available": text(max(left, 0.0)), "existing_qty": text(abs(have)), "held_for_orders": text(abs(have) - left), "symbol": symbol})
        if m.coin and way < 0 and have <= 0:
            raise APIError({"code": 40310000, "message": f"insufficient balance for {symbol} (requested: {text(quantity)}, available: 0)"})
        if group == "bracket" or gain or loss:
            for level, right, what in ((gain, way, "take_profit.limit_price"), (loss, -way, "stop_loss.stop_price")):
                if level is not None and (level - price) * right <= 0 and group != "oco":
                    raise APIError({"code": 42210000, "message": f"{what} must be {'>' if right > 0 else '<'} base_price {text(price)}"})
        extra = {}
        if tif == "day" and not m.coin:
            extra["expires"] = ex.sessions(a.now)[0][2]
        if tif in ("cls", "opg"):
            s = next(s for s in ex.sessions(a.now, 2) if tif == "cls" or s[1] > a.now)
            extra |= {"at_open": True, "due": s[2] - 60 if tif == "cls" else s[1]}
        if kind == "trail":
            extra |= {"trail": number(trail_price)} if trail_price not in (None, "") else {"trail_percent": number(trail_percent)}
        try:
            if group == "oco":
                key = "oco" + str(a.number)
                o = a.order(symbol, way, quantity, "limit", price=gain or limit, group=key, tif=tif, tag=str(client_order_id or ""), note={"class": "oco"}, reduce=True)
                a.order(symbol, way, quantity, "stop_limit" if loss_limit else "stop", stop=loss, price=loss_limit, group=key, tif=tif, parent=o.id, note={"class": "oco"}, reduce=True)
            else:
                o = a.order(symbol, way, quantity, kind, money=number(notional) if quantity is None else None, price=limit if kind in ("limit", "stop_limit") else None, stop=stop if kind in ("stop", "stop_limit") else None, tif=tif, tag=str(client_order_id or ""), note={"class": group}, **extra)
                trail = field(stop_loss, "trail_percent")
                a.attach(o, loss, gain, loss_limit, gain_kind="limit", trail_percent=trail, tif="gtc", note={"class": group})
        except ex.Refused as e:
            raise refusal(*e.args) from None
        self.ask()
        return self.shown(o)

    def find(self, key) -> ex.Order:
        key = str(key)
        o = self.account.orders.get(str(int(key[-12:]))) if re.fullmatch(r"[0-9a-f-]{23,24}\d{12}", key) else None
        o = o or next((x for x in self.account.orders.values() if x.tag == key), None)
        if o is None:
            raise APIError({"code": 40410000, "message": f"order not found for {key}"})
        return o

    def order(self, key) -> dict:
        self.ask(("order", key))
        return self.shown(self.find(key))

    def orders(self, status="open", limit=50, after=None, until=None, direction="desc", nested=False, symbols=None, side=None, **more) -> list:
        self.ask("orders")
        status, direction, side = (str(getattr(x, "value", x) or "").lower() for x in (status, direction, side))
        wanted = {self.m(s).name for s in names_of(symbols)} if symbols else None
        out = [o for o in self.account.orders.values() if (status == "all" or o.open == (status in ("open", ""))) and (wanted is None or o.market.name in wanted) and (not nested or not o.parent) and (not side or (o.side > 0) == (side == "buy"))
               and (after is None or o.created > when(after)) and (until is None or o.created < when(until))]
        out = out[-int(limit or 50):] if direction != "asc" else out[:int(limit or 50)]
        return [self.shown(o, bool(nested)) for o in (out if direction == "asc" else out[::-1])]

    def cancel(self, key) -> None:
        o = self.find(key)
        if not o.open:
            raise APIError({"code": 42210000, "message": f"order is already in \"{o.status}\" state"})
        self.account.cancel(o.id)
        for c in [c for c in self.account.waiting.values() if o.group and c.group == o.group]:
            self.account.cancel(c.id)

    def cancel_all(self) -> list:
        found = list(self.account.waiting.values())
        for o in found:
            self.account.cancel(o.id)
        return [{"id": self.number(o), "status": 200, "body": self.shown(o)} for o in found]

    def replace(self, key, qty=None, limit_price=None, stop_price=None, trail=None, time_in_force=None, **more) -> dict:
        o = self.find(key)
        if not o.open:
            raise APIError({"code": 42210000, "message": f"order is already in \"{o.status}\" state"})
        for name, x in (("quantity", qty), ("price", limit_price), ("stop", stop_price), ("trail" if o.trail is not None else "trail_percent", trail)):
            if x not in (None, ""):
                setattr(o, name, float(x))
        return self.shown(o)

    def close(self, symbol, qty=None, percentage=None) -> dict:
        p = self.account.positions.get((self.m(str(symbol)).name, ""))
        if not p or not p.quantity:
            raise APIError({"code": 40410000, "message": f"position not found: {symbol}"})
        q = float(qty) if qty else abs(p.quantity) * float(percentage or 100) / 100
        return self.submit(p.name, q, "sell" if p.quantity > 0 else "buy", "market", "gtc" if p.market.coin else "day")

    def close_all(self, cancel_orders=False) -> list:
        if cancel_orders:
            self.cancel_all()
        out = []
        for p in [p for p in self.account.positions.values() if p.quantity]:
            try:
                out.append({"symbol": p.name, "status": 200, "body": self.close(p.name)})
            except APIError as e:
                out.append({"symbol": p.name, "status": 403, "body": e._error})
        return out

    def activities(self, *a, **more) -> list:
        return [{"id": str(i), "activity_type": "FILL", "transaction_time": iso(t), "type": "fill", "price": text(px), "qty": text(abs(q)), "side": "buy" if q > 0 else "sell", "symbol": o.name, "leaves_qty": "0", "order_id": self.number(o), "cum_qty": text(abs(q)), "order_status": "filled"} for i, (o, t, q, px, _) in enumerate(self.account.fills)][::-1]

    def history(self, **more) -> dict:
        t, e, _ = ex.equity_curve(self.account)
        t, e = t or [int(self.account.now)], e or [self.account.equity()]
        return {"timestamp": t, "equity": e, "profit_loss": [x - self.account.first for x in e], "profit_loss_pct": [x / self.account.first - 1 for x in e], "base_value": self.account.first, "timeframe": "1D"}


class Thing:
    """a record with its fields as attributes, under their short and their long names"""
    kinds: dict = {}

    def __init__(self, raw=None, **words):
        object.__setattr__(self, "_raw", {**(raw or {}), **words})

    def __getattr__(self, key):
        if key.startswith("__"):
            raise AttributeError(key)
        raw = object.__getattribute__(self, "_raw")
        key = key[:-1] if key.endswith("_") and key[:-1] in raw else key
        if key not in raw:
            if LONG.get(key) not in raw:
                raise AttributeError(f"'{type(self).__name__}' object has no attribute '{key}'")
            key = LONG[key]
        return self._value(key, raw[key])

    def __setattr__(self, key, value):
        self._raw[key] = value

    def _value(self, key, value):
        if isinstance(value, str) and MOMENTS.search(key) and re.match(r"\d{4}-\d\d-\d\dT", value):
            t = pd.Timestamp(value)
            return t.tz_convert("America/New_York") if key.startswith("next_") or key == "timestamp" and "is_open" in self._raw else t
        if isinstance(value, dict) and key in ("latestTrade", "latestQuote", "minuteBar", "dailyBar", "prevDailyBar"):
            return type(self)(value)
        if key == "legs" and value:
            return [type(self)(x) for x in value]
        return value

    def __repr__(self):
        return f"{type(self).__name__}({self._raw})"

    def __eq__(self, other):
        return isinstance(other, Thing) and self._raw == other._raw

    def __hash__(self):
        return hash(self._raw.get("id") or id(self))

    def model_dump(self, *a, **k):
        return {**self._raw}

    dict = _asdict = model_dump     # noqa: A003

    def json(self, *a, **k):
        return json.dumps(self._raw, default=str)

    model_dump_json = json


class Calendar(Thing):
    def _value(self, key, value):
        return pd.Timestamp(value) if key == "date" else dt.time(*(int(x) for x in value.split(":"))) if key in ("open", "close") else value

    def __getattr__(self, key):
        return self._value(key, self._raw[key]) if key in ("date", "open", "close") else super().__getattr__(key)


# ---- the package alpaca_trade_api
class Bars(list):
    def __init__(self, frame, rows):
        super().__init__(rows)
        self.df = frame
        self._raw = [r._raw for r in rows]


class OldBarset(dict):
    """get_barset(...)[symbol] -> bars with .t in New York's time"""

    @property
    def df(self):
        return pd.concat({s: b.df for s, b in self.items()}, axis=1)


class Polygon:
    def __init__(self, core):
        self.core = core

    def historic_agg_v2(self, symbol, multiplier, timespan, _from, to, unadjusted=False, limit=None):
        return self._made(self.core.bars(symbol, f"{multiplier}{timespan}", _from, to, limit), symbol)

    def historic_agg(self, size, symbol, _from=None, to=None, limit=None):
        return self._made(self.core.bars(symbol, size, _from, to, limit), symbol)

    def _made(self, frame, symbol):
        shown = frame[["open", "high", "low", "close", "volume"]].tz_convert("America/New_York")
        return Bars(shown, [Thing(r) for r in self.core.raw_bars(frame, symbol)])

    def last_trade(self, symbol):
        return Thing(self.core.trade(symbol))

    def last_quote(self, symbol):
        return Thing(self.core.quote(symbol))

    def snapshot(self, symbol):
        m = self.core.m(symbol)
        return Thing(ticker={"ticker": symbol, "lastTrade": {"p": m.price}, "day": {}, "prevDay": {}})

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(name)


class REST:
    core = Core()

    def __init__(self, key_id=None, secret_key=None, base_url=None, api_version=None, oauth=None, raw_data=False, *a, **k):
        self._key_id, self._secret_key, self._base_url, self._raw_data, self.polygon, self.alpha_vantage = key_id, secret_key, base_url, raw_data, Polygon(self.core), Quiet("alpha_vantage")

    def _t(self, raw, cls=Thing):
        return raw if self._raw_data else [cls(x) for x in raw] if isinstance(raw, list) else cls(raw)

    # prices
    def get_bars(self, symbol, timeframe, start=None, end=None, adjustment="raw", limit=None, feed=None, asof=None, sort=None, **k):
        many = not isinstance(symbol, str) or "," in symbol
        newest = str(getattr(sort, "value", sort) or "").lower() == "desc"
        parts = {s: self.core.bars(s, timeframe, start, end, limit, newest) for s in names_of(symbol)}
        rows = [r for s, f in parts.items() for r in self.core.raw_bars(f, s if many else None)]
        frame = pd.concat([f.assign(symbol=s) if many else f for s, f in parts.items()]) if parts else pd.DataFrame()
        if len(frame.columns):
            frame = frame[["close", "high", "low", "trade_count", "open", "volume", "vwap"] + (["symbol"] if many else [])]
        return rows if self._raw_data else Bars(frame, [Thing(r) for r in rows])

    get_crypto_bars = get_bars

    def get_bars_iter(self, *a, **k):
        yield from self.get_bars(*a, **k)

    def get_barset(self, symbols, timeframe, limit=None, start=None, end=None, after=None, until=None):
        out = OldBarset()
        for s in names_of(symbols):
            f = self.core.bars(s, timeframe, start or after, end or until, limit or 100, bool(start or after) and False)
            shown = f[["open", "high", "low", "close", "volume"]].tz_convert("America/New_York").rename_axis("time")
            out[s] = Bars(shown, [Thing({**r, "t": t}) for r, t in zip(self.core.raw_bars(f), shown.index)])
        return out

    def get_aggs(self, symbol, multiplier, timespan, _from, to):
        return self.polygon.historic_agg_v2(symbol, multiplier, timespan, _from, to)

    def get_latest_trade(self, symbol, *a, **k):
        return self._t(self.core.trade(symbol))

    def get_latest_quote(self, symbol, *a, **k):
        return self._t(self.core.quote(symbol))

    get_last_trade, get_last_quote = get_latest_trade, get_latest_quote

    def get_latest_bar(self, symbol, *a, **k):
        return self._t(self.core.raw_bars(self.core.bars(symbol, "1Min", limit=1), symbol)[-1])

    def get_snapshot(self, symbol, *a, **k):
        return self._t(self.core.snapshot(symbol))

    def _each(self, f, symbols):
        return f(symbols) if isinstance(symbols, str) and "," not in symbols else {s: f(s) for s in names_of(symbols)}

    def get_latest_trades(self, symbols, *a, **k):
        return {s: self.get_latest_trade(s) for s in names_of(symbols)}

    def get_latest_quotes(self, symbols, *a, **k):
        return {s: self.get_latest_quote(s) for s in names_of(symbols)}

    def get_latest_bars(self, symbols, *a, **k):
        return {s: self.get_latest_bar(s) for s in names_of(symbols)}

    def get_snapshots(self, symbols, *a, **k):
        return {s: self.get_snapshot(s) for s in names_of(symbols)}

    def get_latest_crypto_trade(self, symbol, *a, **k):
        return self.get_latest_trade(symbol)

    def get_latest_crypto_quote(self, symbol, *a, **k):
        return self.get_latest_quote(symbol)

    def get_latest_crypto_bar(self, symbol, *a, **k):
        return self.get_latest_bar(symbol)

    get_latest_crypto_trades, get_latest_crypto_quotes, get_latest_crypto_bars = get_latest_trades, get_latest_quotes, get_latest_bars
    get_latest_crypto_orderbook = get_latest_crypto_quote
    get_crypto_snapshot, get_crypto_snapshots = get_snapshot, get_snapshots

    def get_trades(self, symbol, start=None, end=None, limit=None, *a, **k):
        f = self.core.bars(symbol, "1Min", start, end, limit)
        rows = [{"t": r["t"], "p": r["c"], "s": 100, "x": "V", "cond": [], "S": symbol} for r in self.core.raw_bars(f)]
        return Bars(pd.DataFrame({"price": f["close"], "size": 100}), [Thing(r) for r in rows])

    def get_quotes(self, symbol, start=None, end=None, limit=None, *a, **k):
        f, half = self.core.bars(symbol, "1Min", start, end, limit), self.core.m(symbol).tick / 2
        rows = [{"t": r["t"], "ap": r["c"] + half, "as": 5, "bp": r["c"] - half, "bs": 5, "S": symbol} for r in self.core.raw_bars(f)]
        return Bars(pd.DataFrame({"ask_price": f["close"] + half, "ask_size": 5, "bid_price": f["close"] - half, "bid_size": 5}), [Thing(r) for r in rows])

    get_crypto_trades, get_crypto_quotes = get_trades, get_quotes

    # the account
    def get_account(self):
        return self._t(self.core.money())

    def get_clock(self):
        return self._t(self.core.clock())

    def get_calendar(self, start=None, end=None):
        return self._t(self.core.calendar(start, end), Calendar)

    def get_asset(self, symbol):
        return self._t(self.core.asset(symbol))

    def list_assets(self, status=None, asset_class=None):
        return self._t(self.core.assets(asset_class))

    def list_positions(self):
        return self._t(self.core.positions())

    def get_position(self, symbol):
        return self._t(self.core.open_position(symbol))

    def submit_order(self, symbol, qty=None, side="buy", type="market", time_in_force="day", limit_price=None, stop_price=None, client_order_id=None, extended_hours=None, order_class=None, take_profit=None, stop_loss=None, trail_price=None, trail_percent=None, notional=None):       # noqa: A002
        return self._t(self.core.submit(symbol, qty, side, type, time_in_force, limit_price, stop_price, client_order_id, extended_hours, order_class, take_profit, stop_loss, trail_price, trail_percent, notional))

    def list_orders(self, status=None, limit=None, after=None, until=None, direction=None, params=None, nested=None, symbols=None, side=None):
        return self._t(self.core.orders(status or "open", limit or 50, after, until, direction or "desc", nested, symbols, side))

    def get_order(self, order_id, nested=None):
        return self._t(self.core.order(order_id))

    get_order_by_client_order_id = get_order

    def cancel_order(self, order_id):
        self.core.cancel(order_id)

    def cancel_all_orders(self):
        return self._t(self.core.cancel_all())

    def replace_order(self, order_id, qty=None, limit_price=None, stop_price=None, trail=None, time_in_force=None, client_order_id=None):
        return self._t(self.core.replace(order_id, qty, limit_price, stop_price, trail))

    def close_position(self, symbol, *a, qty=None, percentage=None, **k):
        return self._t(self.core.close(symbol, qty, percentage))

    def close_all_positions(self, cancel_orders=False):
        return self._t(self.core.close_all(cancel_orders))

    def get_activities(self, *a, **k):
        return self._t(self.core.activities())

    def get_portfolio_history(self, *a, **k):
        h = self.core.history()
        t = Thing(h)
        t._raw["df"] = pd.DataFrame({"equity": h["equity"], "profit_loss": h["profit_loss"], "profit_loss_pct": h["profit_loss_pct"]}, index=pd.to_datetime(h["timestamp"], unit="s", utc=True).tz_convert("America/New_York"))
        return t

    def get_account_configurations(self):
        return self._t({"dtbp_check": "entry", "no_shorting": False, "suspend_trade": False, "trade_confirm_email": "none"})

    def get_news(self, *a, **k):
        return []

    def list_watchlists(self):
        return []

    def __getattr__(self, name):
        if name.startswith("__") or not re.match(r"(get|list|update|add|create|delete)_", name):
            raise AttributeError(f"'REST' object has no attribute '{name}'")
        return lambda *a, **k: Quiet(name)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def close(self):
        pass


class Streams:
    """what both packages' streams share: handlers by kind, and a round at every new minute"""
    core = Core()
    wrap = staticmethod(lambda kind, raw: Thing(raw))

    def __init__(self, *a, **k):
        self.handlers, self.last, self.live, self.fills, self.news = {}, None, True, 0, []
        self._loop = self._running = None

    def _add(self, kind, handler, symbols):
        for s in symbols or ("",):
            for one in [s] if isinstance(s, str) else s:
                self.handlers.setdefault(kind, {})[one] = handler
        if kind == "trade_updates" and self._changed not in self.core.account.listeners:
            self.core.account.listeners.append(self._changed)

    def _changed(self, o, fill):
        event = "fill" if fill else {"canceled": "canceled", "expired": "expired", "rejected": "rejected"}.get(o.status, "new")
        raw = {"event": event, "timestamp": iso(o.updated), "order": self.core.shown(o), "execution_id": "1"}
        if fill:
            raw |= {"price": text(fill[3]), "qty": text(abs(fill[2])), "position_qty": text(self.core.account.held(o.market, o.bucket))}
        self.news.append(raw)

    async def _tell(self, handler, kind, raw):
        out = handler(self.wrap(kind, raw))
        if asyncio.iscoroutine(out):
            await out

    async def _round(self):
        core, a = self.core, self.core.account
        before, self.last = self.last if self.last is not None else a.now, a.now
        for kind, seconds in (("bars", 60), ("updated_bars", 60), ("daily_bars", 86400)):
            for s, handler in list(self.handlers.get(kind, {}).items()):
                for one in ([s] if s not in ("*", "") else [x for x in SHARES if x in a.available][:5]):
                    m = core.m(one)
                    core.count(m, seconds)
                    f = core.bars(one, "1Min" if seconds == 60 else "1Day", limit=max(int((a.now - before) // seconds) + 2, 2))
                    for raw, t in zip(core.raw_bars(f, one), f.index):
                        if before - seconds < t.timestamp() - 1e-6 <= a.now - seconds:
                            await self._tell(handler, "bar", raw)
        for kind, one_of in (("trades", core.trade), ("quotes", core.quote)):
            for s, handler in list(self.handlers.get(kind, {}).items()):
                if s not in ("*", "") and a.trades(core.m(s)):
                    await self._tell(handler, kind[:-1], one_of(s))
        while self.news and "trade_updates" in self.handlers:
            await self._tell(self.handlers["trade_updates"][""], "update", self.news.pop(0))

    async def _run_forever(self, *a):
        self.live = True
        while self.live:
            await self._round()
            await asyncio.sleep(max(60.0 - self.core.account.now % 60.0, 0.01))

    def run(self, *a):
        try:
            asyncio.run(self._run_forever())
        except RuntimeError as e:
            if "running event loop" not in str(e):
                raise
            asyncio.ensure_future(self._run_forever())

    def stop(self, *a):
        self.live = False

    async def stop_ws(self, *a):
        self.live = False

    async def close(self, *a):
        self.live = False

    def is_open(self):
        return self.live

    def subscribe_bars(self, handler, *symbols, **k):
        self._add("bars", handler, symbols)

    def subscribe_updated_bars(self, handler, *symbols, **k):
        self._add("updated_bars", handler, symbols)

    def subscribe_daily_bars(self, handler, *symbols, **k):
        self._add("daily_bars", handler, symbols)

    def subscribe_trades(self, handler, *symbols, **k):
        self._add("trades", handler, symbols)

    def subscribe_quotes(self, handler, *symbols, **k):
        self._add("quotes", handler, symbols)

    def subscribe_trade_updates(self, handler, *a, **k):
        self._add("trade_updates", handler, ())

    subscribe_crypto_bars, subscribe_crypto_trades, subscribe_crypto_quotes, subscribe_crypto_updated_bars, subscribe_crypto_daily_bars = subscribe_bars, subscribe_trades, subscribe_quotes, subscribe_updated_bars, subscribe_daily_bars

    def _drop(self, kind, symbols):
        for s in symbols:
            self.handlers.get(kind, {}).pop(s, None)

    def unsubscribe_bars(self, *symbols):
        self._drop("bars", symbols)

    def unsubscribe_trades(self, *symbols):
        self._drop("trades", symbols)

    def unsubscribe_quotes(self, *symbols):
        self._drop("quotes", symbols)

    def _on(self, kind, symbols):
        def keep(f):
            self._add(kind, f, symbols)
            return f
        return keep

    def on_bar(self, *symbols, **k):
        return self._on("bars", symbols)

    def on_trade(self, *symbols, **k):
        return self._on("trades", symbols)

    def on_quote(self, *symbols, **k):
        return self._on("quotes", symbols)

    def on_trade_update(self, f):
        self._add("trade_updates", f, ())
        return f

    on_crypto_bar, on_crypto_trade, on_crypto_quote = on_bar, on_trade, on_quote

    def on_status(self, *a, **k):
        return lambda f: f

    subscribe_statuses = subscribe_lulds = subscribe_news = subscribe_trading_statuses = subscribe_corrections = subscribe_trade_corrections = subscribe_register_trade_updates = lambda self, *a, **k: None


class StreamConn(Streams):
    """the older stream: handlers by a pattern of the channel, called with (conn, channel, data)"""

    def __init__(self, *a, **k):
        super().__init__()
        self.patterns, self.channels, self.told, self.task = [], [], None, None

    @property
    def loop(self):
        if self.told is None or self.told.is_closed():
            self.told = asyncio.new_event_loop()
            asyncio.set_event_loop(self.told)
        return self.told

    @loop.setter
    def loop(self, value):
        self.told = value

    def on(self, pattern, symbols=None):        # noqa: F811 - the package's own name
        def keep(f):
            self.patterns.append((re.compile(pattern), f))
            return f
        return keep

    def register(self, pattern, f, symbols=None):
        self.patterns.append((re.compile(pattern), f))

    async def subscribe(self, channels, *a):
        self._take([channels] if isinstance(channels, str) else channels)
        if self.task is None:       # from here on the messages come, in the program's own loop
            self.task = asyncio.ensure_future(self._run_forever())

    async def connect(self):
        pass

    async def unsubscribe(self, channels):
        for c in channels:
            if c in self.channels:
                self.channels.remove(c)

    def _take(self, channels):
        self.channels += [c for c in channels if c not in self.channels]
        for c in channels:
            kind, _, symbol = c.partition(".")
            kind = {"AM": "bars", "A": "bars", "T": "trades", "Q": "quotes", "alpacadatav1/AM": "bars", "alpacadatav1/T": "trades", "alpacadatav1/Q": "quotes"}.get(kind, kind)
            if kind in ("bars", "trades", "quotes") and symbol:
                self._add(kind, self._hand(c), (symbol,))
            elif kind == "trade_updates":
                self._add(kind, self._hand(kind), ())

    def _hand(self, channel):
        async def give(data):
            for rx, f in self.patterns:
                if rx.match(channel):
                    await f(self, channel, data)
        return give

    async def _run_forever(self, *a):
        self.going = True
        while self.going:
            await self._round()
            await asyncio.sleep(max(60.0 - self.core.account.now % 60.0, 0.01))

    async def consume(self, *a):
        if self.task is None:
            self.task = asyncio.ensure_future(self._run_forever())
        await self.task

    def run(self, channels=(), *a):
        self._take(channels)
        super().run()

    async def close(self, *a, **k):
        self.going = False


# ---- the package alpaca-py
def enum_of(name, values):
    return enum.Enum(name, {re.sub(r"\W", "_", k).upper(): v for k, v in (x if isinstance(x, tuple) else (x, x) for x in values)}, type=str)


ENUMS = {"OrderSide": ("buy", "sell"), "OrderType": ("market", "limit", "stop", "stop_limit", "trailing_stop"), "TimeInForce": ("day", "gtc", "opg", "cls", "ioc", "fok"), "OrderClass": ("simple", "bracket", "oco", "oto", "mleg"), "PositionSide": ("long", "short"), "QueryOrderStatus": ("open", "closed", "all"),
         "AssetClass": ("us_equity", "us_option", "crypto"), "AssetStatus": ("active", "inactive"), "AssetExchange": ("AMEX", "ARCA", "BATS", "NYSE", "NASDAQ", "NYSEARCA", "OTC", "CRYPTO"), "AccountStatus": ("ACTIVE",), "PositionIntent": ("buy_to_open", "buy_to_close", "sell_to_open", "sell_to_close"),
         "OrderStatus": ("new", "partially_filled", "filled", "done_for_day", "canceled", "expired", "replaced", "pending_cancel", "pending_replace", "pending_review", "accepted", "pending_new", "accepted_for_bidding", "stopped", "rejected", "suspended", "calculated", "held"),
         "TradeEvent": ("new", "fill", "partial_fill", "canceled", "expired", "rejected", "accepted", "pending_new", "replaced"), "ContractType": ("call", "put"), "ExerciseStyle": ("american", "european")}
ENUMS = {k: enum_of(k, v) for k, v in ENUMS.items()}
DATA_ENUMS = {"DataFeed": enum_of("DataFeed", ("iex", "sip", "delayed_sip", "otc", "boats", "overnight")), "Adjustment": enum_of("Adjustment", ("raw", "split", "dividend", "all")), "CryptoFeed": enum_of("CryptoFeed", ("us",)), "Exchange": Quiet("Exchange"), "MostActivesBy": enum_of("MostActivesBy", ("volume", "trades")),
              "MarketType": enum_of("MarketType", ("stocks", "crypto")), "OptionsFeed": enum_of("OptionsFeed", ("opra", "indicative"))}
Sort = enum_of("Sort", ("asc", "desc"))
FIELDS = {"type": "OrderType", "order_type": "OrderType", "time_in_force": "TimeInForce", "order_class": "OrderClass", "asset_class": "AssetClass", "exchange": "AssetExchange", "event": "TradeEvent"}


class Model(Thing):
    """alpaca-py's: enums, datetimes and ids of their types"""

    def _value(self, key, value):
        if isinstance(value, str):
            raw = self._raw
            name = FIELDS.get(key) or ("PositionSide" if "avg_entry_price" in raw else "OrderSide") * (key == "side") or ("OrderStatus" if "client_order_id" in raw else "AssetStatus" if "tradable" in raw else "AccountStatus" if "account_number" in raw else "") * (key == "status")
            if name:
                return next((x for x in ENUMS[name] if x.value == value), value or None)
            if key in ("id", "asset_id") and len(value) == 36:
                return uuid.UUID(value)
            if MOMENTS.search(key) and re.match(r"\d{4}-\d\d-\d\dT", value):
                t = pd.Timestamp(value).to_pydatetime(warn=False)
                return t.astimezone(ex.NEW_YORK) if "is_open" in raw else t
            if key == "date":
                return dt.date.fromisoformat(value)
            if key in ("open", "close") and "date" in raw:
                return dt.datetime.combine(dt.date.fromisoformat(raw["date"]), dt.time(*(int(x) for x in value.split(":"))))
        if isinstance(value, dict) and key in ("order", "body"):
            return Model(value) if "client_order_id" in value else value
        if key in ("price", "qty", "position_qty") and "event" in self._raw and value is not None:
            return float(value)
        return super()._value(key, value)

    def __iter__(self):
        return iter((k, getattr(self, k)) for k in self._raw)


class Request:
    """a request: what the program filled in; the rest is None"""
    side = None

    def __init__(self, *a, **words):
        self.__dict__.update(words)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return None

    def model_dump(self, *a, **k):
        return dict(self.__dict__)

    dict = to_request_fields = model_dump       # noqa: A003

    def __repr__(self):
        return f"{type(self).__name__}({self.__dict__})"


ORDER_REQUESTS = {n: type(n, (Request,), {"type": ENUMS["OrderType"](k)} if k else {}) for n, k in (("OrderRequest", None), ("MarketOrderRequest", "market"), ("LimitOrderRequest", "limit"), ("StopOrderRequest", "stop"), ("StopLimitOrderRequest", "stop_limit"), ("TrailingStopOrderRequest", "trailing_stop"))}
TRADE_REQUESTS = ORDER_REQUESTS | {n: type(n, (Request,), {}) for n in ("TakeProfitRequest", "StopLossRequest", "GetOrdersRequest", "GetAssetsRequest", "ClosePositionRequest", "GetCalendarRequest", "ReplaceOrderRequest", "GetPortfolioHistoryRequest", "GetOrderByIdRequest", "GetOptionContractsRequest", "OptionLegRequest", "CancelOrderResponse", "CreateWatchlistRequest", "UpdateWatchlistRequest", "GetCorporateAnnouncementsRequest")}
DATA_REQUESTS = {n: type(n, (Request,), {}) for n in ("StockBarsRequest", "CryptoBarsRequest", "StockQuotesRequest", "StockTradesRequest", "CryptoTradesRequest", "CryptoQuoteRequest", "StockLatestQuoteRequest", "StockLatestTradeRequest", "StockLatestBarRequest", "CryptoLatestQuoteRequest", "CryptoLatestTradeRequest", "CryptoLatestBarRequest", "StockSnapshotRequest",
                 "CryptoSnapshotRequest", "CryptoLatestOrderbookRequest", "NewsRequest", "MostActivesRequest", "MarketMoversRequest", "OptionChainRequest", "OptionBarsRequest", "OptionLatestQuoteRequest", "OptionSnapshotRequest", "BaseTimeseriesDataRequest", "BaseBarsRequest")}


class TradingClient:
    core, _session = Core(), Quiet("session")

    def __init__(self, api_key=None, secret_key=None, oauth_token=None, paper=True, raw_data=False, url_override=None, *a, **k):
        self._raw, self._paper, self.paper = raw_data, paper, paper

    def _t(self, raw):
        return raw if self._raw else [Model(x) for x in raw] if isinstance(raw, list) else Model(raw)

    def get_account(self):
        return self._t(self.core.money())

    def get_clock(self):
        return self._t(self.core.clock())

    def get_calendar(self, filters=None):
        return self._t(self.core.calendar(getattr(filters, "start", None), getattr(filters, "end", None)))

    def get_asset(self, symbol_or_asset_id):
        return self._t(self.core.asset(str(symbol_or_asset_id)))

    def get_all_assets(self, filter=None):      # noqa: A002
        return self._t(self.core.assets(getattr(filter, "asset_class", None)))

    def get_all_positions(self):
        return self._t(self.core.positions())

    def get_open_position(self, symbol_or_asset_id):
        return self._t(self.core.open_position(symbol_or_asset_id))

    def submit_order(self, order_data=None, **k):
        q = {**{x: getattr(order_data, x) for x in ("type",)}, **order_data.__dict__} if isinstance(order_data, Request) else dict(order_data or {}, **k)
        return self._t(self.core.submit(**q))

    def get_orders(self, filter=None):       # noqa: A002
        q = dict(getattr(filter, "__dict__", None) or {})
        return self._t(self.core.orders(**{"status": "open", **{k: v for k, v in q.items() if v is not None}}))

    def get_order_by_id(self, order_id, filter=None):       # noqa: A002
        return self._t(self.core.order(order_id))

    def get_order_by_client_id(self, client_id):
        return self._t(self.core.order(client_id))

    def replace_order_by_id(self, order_id, order_data=None):
        return self._t(self.core.replace(order_id, **getattr(order_data, "__dict__", {})))

    def cancel_order_by_id(self, order_id):
        self.core.cancel(order_id)

    def cancel_orders(self):
        return self._t(self.core.cancel_all())

    def close_position(self, symbol_or_asset_id, close_options=None):
        return self._t(self.core.close(symbol_or_asset_id, getattr(close_options, "qty", None), getattr(close_options, "percentage", None)))

    def close_all_positions(self, cancel_orders=None):
        return self._t(self.core.close_all(cancel_orders))

    def get_portfolio_history(self, *a, **k):
        return self._t(self.core.history())

    def get_account_configurations(self):
        return self._t({"dtbp_check": "entry", "no_shorting": False, "suspend_trade": False})

    def get_option_contracts(self, *a, **k):
        raise APIError({"code": 40310000, "message": "account not eligible to trade options"})

    def get(self, path, data=None, **k):
        if "activities" in path:
            return self.core.activities()
        said = rest("GET", "https://api.alpaca.markets/v2" + path, data)
        return said[1]


class BarSet:
    def __init__(self, parts, core):
        self.parts = parts
        self.data = {s: [Model(r) for r in core.raw_bars(f, s)] for s, f in parts.items() if len(f)}

    @property
    def df(self):
        parts = {s: f for s, f in self.parts.items() if len(f)}
        return pd.concat(parts, names=["symbol", "timestamp"]) if parts else pd.DataFrame()

    def __getitem__(self, symbol):
        if symbol not in self.data:
            raise KeyError(f"No key {symbol} was found.")
        return self.data[symbol]

    def model_dump(self):
        return {"data": self.data}

    dict = model_dump       # noqa: A003


class DataClient:
    core, _session = Core(), Quiet("session")

    def __init__(self, *a, **k):
        self._raw = bool(k.get("raw_data"))

    def _symbols(self, q):
        q = q.symbol_or_symbols if isinstance(q, Request) else q
        return names_of(q)

    def _bars(self, q, *a, **k):
        newest = str(getattr(q.sort, "value", q.sort) or "").lower() == "desc"
        return BarSet({s: self.core.bars(s, q.timeframe, q.start, q.end, q.limit, newest) for s in self._symbols(q)}, self.core)

    def _each(self, f, q):
        return {s: Model(f(s)) for s in self._symbols(q)}

    def _trade(self, q, *a, **k):
        return self._each(self.core.trade, q)

    def _quote(self, q, *a, **k):
        return self._each(self.core.quote, q)

    def _bar(self, q, *a, **k):
        return self._each(lambda s: self.core.raw_bars(self.core.bars(s, "1Min", limit=1), s)[-1], q)

    def _snapshot(self, q, *a, **k):
        return self._each(self.core.snapshot, q)

    def _book(self, q, *a, **k):
        out = {}
        for s in self._symbols(q):
            x = self.core.quote(s)
            out[s] = types.SimpleNamespace(bids=[types.SimpleNamespace(price=x["bp"], size=5.0)], asks=[types.SimpleNamespace(price=x["ap"], size=5.0)], timestamp=pd.Timestamp(x["t"]), symbol=s)
        return out

    def _ticks(self, q, quotes=False):
        old = REST()
        return types.SimpleNamespace(df=pd.concat({s: (old.get_quotes if quotes else old.get_trades)(s, q.start, q.end, q.limit).df for s in self._symbols(q)}, names=["symbol", "timestamp"]))

    get_stock_bars = get_crypto_bars = _bars
    get_stock_latest_trade = get_crypto_latest_trade = _trade
    get_stock_latest_quote = get_crypto_latest_quote = _quote
    get_stock_latest_bar = get_crypto_latest_bar = _bar
    get_stock_snapshot = get_crypto_snapshot = _snapshot
    get_crypto_latest_orderbook = _book
    get_stock_trades = get_crypto_trades = _ticks
    get_stock_quotes = get_crypto_quotes = lambda self, q: self._ticks(q, True)

    def get_news(self, *a, **k):
        return types.SimpleNamespace(data={"news": []}, news=[], df=pd.DataFrame())

    def _none(self, *a, **k):
        raise APIError({"code": 40310000, "message": "subscription does not permit querying options data"})

    get_option_chain = get_option_bars = get_option_latest_quote = get_option_snapshot = get_option_latest_trade = _none

    def get_most_actives(self, *a, **k):
        return types.SimpleNamespace(most_actives=[types.SimpleNamespace(symbol=s, volume=1e6, trade_count=1e4) for s in SHARES])

    def get_market_movers(self, *a, **k):
        rows = [types.SimpleNamespace(symbol=s, price=self.core.m(s).price, percent_change=0.0, change=0.0) for s in SHARES[:10]]
        return types.SimpleNamespace(gainers=rows, losers=rows)


class NewStream(Streams):
    wrap = staticmethod(lambda kind, raw: Model(raw))


# ---- REST
def rest(method: str, url: str, params=None, data=None):
    """the answer of one of Alpaca's own addresses: (status, thing), None for any other address"""
    if not HOSTS.match(url):
        return None
    u, core = urllib.parse.urlparse(url), Core()
    q = dict(urllib.parse.parse_qsl(u.query))
    for more in (params, data):
        if isinstance(more, (str, bytes)):
            try:
                more = json.loads(more)
            except ValueError:
                more = dict(urllib.parse.parse_qsl(str(more)))
        q.update(more or {})
    path = [urllib.parse.unquote(x) for x in re.sub(r"^/(v\d(beta\d)?)/", "", u.path).strip("/").split("/")]
    try:
        if "data." in u.netloc:
            return 200, prices(core, path, q)
        head, key = path[0], path[1] if len(path) > 1 else None
        if head == "account":
            return 200, core.money() if not key else core.history() if key == "portfolio" else core.activities() if key == "activities" else {}
        if head == "clock":
            return 200, core.clock()
        if head == "calendar":
            return 200, core.calendar(q.get("start"), q.get("end"))
        if head == "assets":
            return 200, core.asset("/".join(path[1:])) if key else core.assets(q.get("asset_class"))
        if head == "positions":
            symbol = "/".join(path[1:])
            if method == "DELETE":
                return 200, core.close(symbol, q.get("qty"), q.get("percentage")) if key else core.close_all(str(q.get("cancel_orders")).lower() == "true")
            return 200, core.open_position(symbol) if key else core.positions()
        if head.startswith("orders"):
            if method == "POST":
                return 200, core.submit(**q)
            if method == "DELETE":
                return (204, None) if key and core.cancel(key) is None else (207, core.cancel_all())
            if method == "PATCH":
                return 200, core.replace(key, **q)
            return 200, core.order(q.get("client_order_id") or key) if key or "client_order_id" in q else core.orders(**q)
    except APIError as e:
        return e.status_code, e._error
    except (TypeError, ValueError, KeyError) as e:
        return 422, {"code": 42210000, "message": f"invalid request: {e}"}
    return 404, {"code": 40410000, "message": "endpoint not found"}


def prices(core, path, q):
    """data.alpaca.markets/v2/stocks/AAPL/bars, /v2/stocks/bars?symbols=, /v1beta3/crypto/us/latest/quotes"""
    crypto = path[0] == "crypto"
    path = path[2:] if crypto else path[1:]
    known = {"bars", "trades", "quotes", "snapshots", "snapshot", "latest", "orderbooks", "auctions"}
    symbol = path[0] if path and path[0] not in known else None
    path = path[1:] if symbol else path
    wanted, latest, what = [symbol] if symbol else names_of(q.get("symbols", "")), "latest" in path or path[0].startswith("snapshot"), next(x for x in path if x != "latest")
    if what == "bars" and not latest:
        rows = {s: core.raw_bars(core.bars(s, q.get("timeframe", "1Day"), q.get("start"), q.get("end"), q.get("limit"), q.get("sort") == "desc")) for s in wanted}
        return {"bars": rows[symbol] if symbol else rows, "next_page_token": None} | ({"symbol": symbol} if symbol else {})
    one = {"bars": lambda s: core.raw_bars(core.bars(s, "1Min", limit=1))[-1], "trades": core.trade, "quotes": core.quote, "snapshot": core.snapshot, "snapshots": core.snapshot}[what]
    if symbol:
        return one(symbol) if what == "snapshot" else {"symbol": symbol, what[:-1]: one(symbol)}
    return {s: one(s) for s in wanted} if what == "snapshots" and not crypto else {what: {s: one(s) for s in wanted}}


def modules(account: ex.Account, ask) -> dict:
    Core.account, Core.ask, Core.closes = account, staticmethod(ask), {}
    out = {}

    def module(path, more=None, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        if more:        # a name nobody has written here
            def __getattr__(name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return more(name)
            m.__getattr__ = __getattr__
        return m

    from .clients import _time_frame
    frame, unit = _time_frame("alpaca")
    again = type("RetryException", (Exception,), {})
    old = {"RetryException": again, "REST": REST, "Stream": Streams, "StreamConn": StreamConn, "TimeFrame": frame, "TimeFrameUnit": unit, "APIError": APIError}

    class URL(str):
        pass

    module("alpaca_trade_api", **old, __version__="3.2.0")
    module("alpaca_trade_api.rest", **old, Sort=Sort, URL=URL)
    module("alpaca_trade_api.stream", **old)
    module("alpaca_trade_api.stream2", **old)
    module("alpaca_trade_api.common", URL=URL)
    for p in ("entity", "entity_v2"):
        module("alpaca_trade_api." + p, more=lambda name: Thing, Bar=Thing, Order=Thing, Position=Thing, Account=Thing)

    class AsyncRest(REST):
        async def get_bars_async(self, symbol, start, end, timeframe, limit=1000, adjustment="raw"):
            return symbol, self.get_bars(symbol, timeframe, start, end).df

        async def get_latest_trade_async(self, symbol):
            return symbol, self.get_latest_trade(symbol)

        async def get_latest_quote_async(self, symbol):
            return symbol, self.get_latest_quote(symbol)

    async def together(n, *tasks):
        return await asyncio.gather(*tasks)

    module("alpaca_trade_api.rest_async", AsyncRest=AsyncRest, gather_with_concurrency=together)

    one = lambda name: type(name, (Request,), {})        # noqa: E731
    data = {n: DataClient for n in ("StockHistoricalDataClient", "CryptoHistoricalDataClient", "OptionHistoricalDataClient", "NewsClient", "ScreenerClient", "CorporateActionsClient")}
    live = {n: NewStream for n in ("StockDataStream", "CryptoDataStream", "NewsDataStream", "OptionDataStream")}
    frames = {"TimeFrame": frame, "TimeFrameUnit": unit}
    models = {n: Model for n in ("Bar", "Quote", "Trade", "Snapshot", "Orderbook", "News", "Order", "Position", "TradeAccount", "Asset", "Clock", "Calendar", "TradeUpdate", "ClosePositionResponse")} | {"BarSet": BarSet}
    module("alpaca")
    module("alpaca.common", APIError=APIError)
    module("alpaca.common.exceptions", APIError=APIError, RetryException=again)
    module("alpaca.common.enums", Sort=Sort, SupportedCurrencies=enum_of("SupportedCurrencies", ("USD", "EUR")), BaseURL=Quiet("BaseURL"))
    module("alpaca.common.types", RawData=dict)
    module("alpaca.common.rest", RESTClient=TradingClient)
    module("alpaca.trading", more=one, TradingClient=TradingClient, TradingStream=NewStream, **ENUMS, **TRADE_REQUESTS, **{k: v for k, v in models.items() if k in ("Order", "Position", "TradeAccount", "Asset", "Clock", "Calendar")})
    module("alpaca.trading.client", more=one, TradingClient=TradingClient, **ENUMS, **TRADE_REQUESTS)
    module("alpaca.trading.stream", TradingStream=NewStream)
    module("alpaca.trading.requests", more=one, **{**ENUMS, **TRADE_REQUESTS})
    module("alpaca.trading.enums", more=Quiet, **ENUMS)
    module("alpaca.trading.models", more=lambda name: Model, **{**ENUMS, **models})
    module("alpaca.data", more=one, **frames, **data, **live, **DATA_ENUMS, **DATA_REQUESTS, BarSet=BarSet, Bar=Model, Quote=Model, Trade=Model)
    module("alpaca.data.timeframe", **frames)
    module("alpaca.data.enums", more=Quiet, **DATA_ENUMS)
    module("alpaca.data.requests", more=one, **DATA_REQUESTS, **frames)
    for p in ("historical", "historical.stock", "historical.crypto", "historical.option", "historical.news", "historical.screener", "historical.corporate_actions"):
        module("alpaca.data." + p, **data, **DATA_REQUESTS)
    for p in ("live", "live.stock", "live.crypto", "live.news", "live.option", "live.websocket"):
        module("alpaca.data." + p, **live, DataStream=NewStream, CryptoFeed=enum_of("CryptoFeed", ("us",)), DataFeed=DATA_ENUMS["DataFeed"])
    for p in ("models", "models.bars", "models.quotes", "models.trades", "models.base", "models.snapshots"):
        module("alpaca.data." + p, more=lambda name: Model, **models)
    module("alpaca.broker", more=Quiet)
    return out


def install(account, ask) -> dict:
    made = modules(account, ask)
    sys.modules.update(made)
    return made
