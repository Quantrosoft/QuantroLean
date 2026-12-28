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
"""upbit_names.py: what programs around pyupbit and pybithumb ask their exchanges for, on the account of exchange.py.

A program for Korea's exchanges counts in won and lives in Seoul's time: the worker gives the markets a price in won (one dollar is 1400 of them) and
the clock of Seoul; the results are in dollars. The candles carry Seoul's time as the packages give it, a day begins at 9:00 (0:00 UTC).

[SOFT-ERRORS] Where the exchange refuses, pyupbit hands back None and pybithumb the exchange's words - neither raises."""
from __future__ import annotations

import collections
import json
import re
import time
import types
import urllib.parse

import numpy as np
import pandas as pd

from . import exchange as ex

EAST, WON = 32400, 1400.0
FRAMES = {"day": 86400, "days": 86400, "week": 604800, "weeks": 604800, "month": 2592000, "months": 2592000, "24h": 86400, "12h": 43200, "6h": 21600, "hour": 3600, "1h": 3600, "hours": 3600}
FRAMES |= {f"{word}{n}": 60 * n for word in ("minute", "minutes") for n in (1, 3, 5, 10, 15, 30, 60, 240)} | {"minute": 60, "minutes": 60} | {f"{n}m": 60 * n for n in (1, 3, 5, 10, 30)}
FRAMES |= {f"hour{n}": 3600 * n for n in (1, 4, 6, 12)}


class Core:
    account, ask = None, staticmethod(lambda question=None: 0.0)

    @staticmethod
    def coin(name) -> str:
        """BTC of KRW-BTC, BTC or BTC_KRW"""
        name = str(name).upper()
        return name.split("-")[1] if "-" in name else name.split("_")[0]

    def m(self, name) -> ex.Market | None:
        coin = self.coin(name)
        return None if not coin or coin == "KRW" else self.account.market("KRW-" + coin)

    def count(self, m, seconds) -> None:
        key = (m.name, seconds)
        self.account.asked[key] = self.account.asked.get(key, 0) + 1

    def coins(self) -> list:
        return [c for c in ex.COINS if c + "USD" in self.account.available]

    def stamp(self, moment=None) -> pd.Timestamp:
        """Seoul's time"""
        return pd.Timestamp((self.account.now if moment is None else moment) + EAST, unit="s")

    @staticmethod
    def moment(value) -> float | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        t = pd.Timestamp(value)
        return t.timestamp() if t.tzinfo else t.timestamp() - EAST

    def frame(self, name, interval, count=None, until=None, since=None) -> pd.DataFrame | None:
        m, seconds = self.m(name), FRAMES.get(str(interval).lower(), 86400)
        self.count(m, seconds)
        self.ask((name, interval, count, str(until)))
        end = self.moment(until)
        rows = m.candles(seconds, count, self.moment(since), None if end is None else end - 1)
        if not len(rows):
            return None
        at = pd.DatetimeIndex(((rows[:, 0] + EAST) * 1e9).astype("datetime64[ns]"))
        return pd.DataFrame({"open": rows[:, 1], "high": rows[:, 2], "low": rows[:, 3], "close": rows[:, 4], "volume": rows[:, 5], "value": rows[:, 5] * rows[:, 4]}, index=at)

    def price(self, name) -> float | None:
        m = self.m(name)
        if m is None:
            return None
        self.count(m, 60)
        self.ask(("price", name))
        return m.price

    def held(self, coin) -> tuple:
        """(free, bound in orders, average) of a coin"""
        m = self.m(coin)
        p = self.account.positions.get((m.name, "")) if m else None
        if p is None or not p.quantity:
            return 0.0, 0.0, 0.0
        bound = min(sum(o.quantity for o in self.account.waiting.values() if o.market is m and o.side < 0 and o.status == "new"), p.quantity)
        return p.quantity - bound, bound, p.average

    def order(self, name, side, **more):
        try:
            return self.account.order("KRW-" + self.coin(name), side, more.pop("quantity", None), more.pop("kind", "market"), **more)
        except ex.Refused as e:
            return e


def book(m, now, side="ask", other="bid") -> list:
    p, tick = m.price, m.tick
    return [{f"{side}_price": round(p + tick * (i + 0.5), 8), f"{other}_price": round(p - tick * (i + 0.5), 8), f"{side}_size": 100.0 * (i + 1), f"{other}_size": 100.0 * (i + 1)} for i in range(15)]


class Book(dict):
    """an order book; older versions gave a list with one"""

    def __getitem__(self, key):
        return self if key == 0 else super().__getitem__(key)


def tick_size(price, method="floor", *a, **k):
    step = next((s for limit, s in ((0.1, 0.0001), (1, 0.001), (10, 0.01), (100, 0.1), (1000, 1), (10_000, 5), (100_000, 10), (500_000, 50), (1_000_000, 100), (2_000_000, 500)) if price < limit), 1000)
    n = price / step
    return round((np.floor(n) if method == "floor" else np.ceil(n) if method == "ceil" else np.round(n)) * step, 4)


class Upbit(Core):
    def __init__(self, access="", secret="", *a, **k):
        self.access, self.secret = access, secret

    def _row(self, o) -> dict:
        state = {"new": "wait", "held": "wait", "filled": "done"}.get(o.status, "cancel")
        done = o.filled
        funds = done * (o.average or 0.0)
        return {"uuid": o.id, "side": "bid" if o.side > 0 else "ask", "ord_type": "limit" if o.kind == "limit" else "price" if o.side > 0 else "market", "price": str(o.price or o.average or ""), "state": state,
                "market": o.name, "created_at": self.stamp(o.created).strftime("%Y-%m-%dT%H:%M:%S+09:00"), "volume": str(o.quantity), "remaining_volume": str(o.quantity - done), "reserved_fee": "0", "remaining_fee": "0",
                "paid_fee": "0", "locked": "0", "executed_volume": str(done), "trades_count": int(done > 0), "avg_price": str(o.average or 0.0),
                "trades": [{"market": o.name, "uuid": o.id, "price": str(o.average), "volume": str(done), "funds": str(funds), "side": "bid" if o.side > 0 else "ask"}] if done else []}

    def _said(self, o):
        return None if isinstance(o, ex.Refused) else self._row(o)

    def get_balances(self, contain_req=False, *a, **k):
        self.ask("balances")
        a = self.account
        out = [{"currency": "KRW", "balance": str(max(a.free(), 0.0)), "locked": str(a.reserved()), "avg_buy_price": "0", "avg_buy_price_modified": True, "unit_currency": "KRW"}]
        for p in a.positions.values():
            if p.quantity > 0:
                coin = self.coin(p.name)
                free, bound, average = self.held(coin)
                out.append({"currency": coin, "balance": str(free), "locked": str(bound), "avg_buy_price": str(average), "avg_buy_price_modified": False, "unit_currency": "KRW"})
        return (out, {}) if contain_req else out

    def get_balance(self, ticker="KRW", verbose=False, contain_req=False, *a, **k):
        self.ask(("balance", ticker))
        coin = self.coin(ticker)
        if verbose:
            got = next((b for b in self.get_balances() if b["currency"] == coin), None)
        else:
            got = max(self.account.free(), 0.0) if coin == "KRW" else self.held(coin)[0]
        return (got, {}) if contain_req else got

    def get_balance_t(self, ticker="KRW", contain_req=False):
        coin = self.coin(ticker)
        return max(self.account.free(), 0.0) + self.account.reserved() if coin == "KRW" else sum(self.held(coin)[:2])

    def get_avg_buy_price(self, ticker="KRW", contain_req=False):
        return self.held(self.coin(ticker))[2]

    def get_amount(self, ticker="ALL", contain_req=False):
        coins = [self.coin(p.name) for p in self.account.positions.values() if p.quantity] if ticker == "ALL" else [self.coin(ticker)]
        return sum(sum(self.held(c)[:2]) * self.held(c)[2] for c in coins)

    def get_chance(self, ticker, contain_req=False):
        coin = self.coin(ticker)
        rows = {b["currency"]: b for b in self.get_balances()}
        none = {"currency": coin, "balance": "0.0", "locked": "0.0", "avg_buy_price": "0"}
        return {"bid_fee": "0.0005", "ask_fee": "0.0005", "market": {"id": "KRW-" + coin, "state": "active", "bid": {"currency": "KRW", "min_total": "5000"}, "ask": {"currency": coin, "min_total": "5000"}},
                "bid_account": rows["KRW"], "ask_account": rows.get(coin, none)}

    def buy_market_order(self, ticker, price, contain_req=False, *a, **k):
        return self._said(self.order(ticker, 1, money=float(price or 0) or -1.0))

    def sell_market_order(self, ticker, volume, contain_req=False, *a, **k):
        return self._said(self.order(ticker, -1, quantity=float(volume or 0)))

    def buy_limit_order(self, ticker, price, volume, contain_req=False, *a, **k):
        return self._said(self.order(ticker, 1, quantity=float(volume or 0), kind="limit", price=price))

    def sell_limit_order(self, ticker, price, volume, contain_req=False, *a, **k):
        return self._said(self.order(ticker, -1, quantity=float(volume or 0), kind="limit", price=price))

    def cancel_order(self, uuid, contain_req=False, *a, **k):
        o = self.account.orders.get(str(uuid))
        if o is None or not o.open:
            return {"error": {"message": "\uc8fc\ubb38\uc744 \ucc3e\uc9c0 \ubabb\ud588\uc2b5\ub2c8\ub2e4.", "name": "order_not_found"}}
        self.account.cancel(o.id)
        return self._row(o)

    def get_order(self, ticker_or_uuid=None, state="wait", page=1, limit=100, contain_req=False, *a, **k):
        self.ask(("order", ticker_or_uuid, state))
        text = str(ticker_or_uuid or "")
        if text in self.account.orders:
            return self._row(self.account.orders[text])
        m = self.m(text) if "-" in text else None
        rows = [self._row(o) for o in reversed(list(self.account.orders.values())) if m is None or o.market is m]
        return [r for r in rows if r["state"] == state][:int(limit)]

    def get_individual_order(self, uuid, contain_req=False, *a, **k):
        o = self.account.orders.get(str(uuid))
        return self._row(o) if o else None

    def get_api_key_list(self, *a, **k):
        return [{"access_key": "demo", "expire_at": "2099-01-01T00:00:00+09:00"}]

    def get_deposit_withdraw_status(self, *a, **k):
        return []


class PyUpbit(Core):
    """the functions of the module pyupbit"""

    def tickers(self, fiat="", is_details=False, limit_info=False, verbose=False, *a, **k):
        names = ["KRW-" + c for c in self.coins()] if str(fiat or "KRW").upper() in ("KRW", "ALL") else []
        return [{"market": n, "korean_name": n[4:], "english_name": n[4:], "market_warning": "NONE"} for n in names] if is_details or verbose else names

    def current(self, ticker="KRW-BTC", limit_info=False, verbose=False, *a, **k):
        if isinstance(ticker, (list, tuple, set)):
            return [self.day(t) for t in ticker] if verbose else {t: self.price(t) for t in ticker}
        return self.day(ticker) if verbose else self.price(ticker)

    def day(self, ticker) -> dict:
        m = self.m(ticker)
        p, d, y = self.price(ticker), m.candles(86400, 2)[-1], m.candles(86400, 2)[0]
        a = self.stamp()
        return {"type": "ticker", "market": ticker, "code": ticker, "trade_date": a.strftime("%Y%m%d"), "trade_time": a.strftime("%H%M%S"), "trade_date_kst": a.strftime("%Y%m%d"), "trade_time_kst": a.strftime("%H%M%S"),
                "opening_price": d[1], "high_price": d[2], "low_price": d[3], "trade_price": p, "prev_closing_price": y[4], "change": "RISE" if p > y[4] else "FALL" if p < y[4] else "EVEN", "change_price": abs(p - y[4]),
                "change_rate": abs(p / y[4] - 1), "signed_change_price": p - y[4], "signed_change_rate": p / y[4] - 1, "trade_volume": 1.0, "acc_trade_price": d[5] * d[4], "acc_trade_price_24h": d[5] * d[4],
                "acc_trade_volume": d[5], "acc_trade_volume_24h": d[5], "timestamp": int(self.account.now * 1000), "trade_timestamp": int(self.account.now * 1000), "ask_bid": "BID", "stream_type": "REALTIME",
                "highest_52_week_price": d[2], "lowest_52_week_price": d[3]}

    def ohlcv(self, ticker="KRW-BTC", interval="day", count=200, to=None, period=0.1, *a, **k):
        return self.frame(ticker, interval, int(count or 200), to) if self.m(ticker) else None

    def ohlcv_from(self, ticker="KRW-BTC", interval="day", fromDatetime=None, to=None, period=0.1, *a, **k):
        return self.frame(ticker, interval, None if fromDatetime is not None else 200, to, fromDatetime)

    def ohlcv_base(self, ticker="KRW-BTC", base=0, *a, **k):
        d = self.frame(ticker, "minute60", 24 * 30)
        d.index = d.index - pd.Timedelta(hours=base)
        g = d.resample("24h")
        return pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last(), "volume": g["volume"].sum()})

    def orderbook(self, ticker="KRW-BTC", limit_info=False, tickers=None, *a, **k):
        names = tickers or ticker
        if isinstance(names, (list, tuple, set)):
            return [self.orderbook(t) for t in names]
        self.price(names)
        rows = book(self.m(names), self.account.now)
        return Book(market=names, timestamp=int(self.account.now * 1000), total_ask_size=sum(r["ask_size"] for r in rows), total_bid_size=sum(r["bid_size"] for r in rows), orderbook_units=rows)


class Messages(Core):
    """WebSocketManager: get() brings one coin after the other, a round a minute"""

    def __init__(self, type="ticker", codes=None, currency="KRW", *a, **k):
        self.type, self.codes, self.rows, self.last = type, list(codes or ["KRW-BTC"]), collections.deque(), None

    def start(self):
        pass

    join = terminate = close = kill = start

    def is_alive(self):
        return True

    def empty(self):
        return not self.rows and self.last == self.account.now // 60

    def one(self, code) -> dict:
        d = PyUpbit().day(code)
        if self.type == "orderbook":
            return {**PyUpbit().orderbook(code), "type": "orderbook", "code": code}
        return {**d, "type": self.type}

    def get(self, *a, **k):
        if not self.rows:
            if self.last == self.account.now // 60:
                time.sleep(max(60.0 - self.account.now % 60.0, 0.01))
            self.last = self.account.now // 60
            self.rows.extend(self.one(c) for c in self.codes)
        return self.rows.popleft()


class Bithumb(Core):
    """an account, and on the class itself the public questions: Bithumb.get_current_price("BTC")"""

    def __init__(self, conkey="", seckey="", *a, **k):
        self.api = self

    # the public side, asked on the class, the module or an account
    @staticmethod
    def get_tickers(payment_currency="KRW", limit_info=False, *a, **k):
        return Core().coins()

    @staticmethod
    def get_current_price(order_currency="BTC", payment_currency="KRW", *a, **k):
        c = Core()
        if str(order_currency).upper() == "ALL":
            return {x: Bithumb._day(x) for x in c.coins()}
        return c.price(order_currency)

    @staticmethod
    def _day(coin) -> dict:
        d = PyUpbit().day("KRW-" + coin)
        return {"opening_price": str(d["opening_price"]), "closing_price": str(d["trade_price"]), "min_price": str(d["low_price"]), "max_price": str(d["high_price"]), "units_traded": str(d["acc_trade_volume"]),
                "acc_trade_value": str(d["acc_trade_price"]), "prev_closing_price": str(d["prev_closing_price"]), "units_traded_24H": str(d["acc_trade_volume"]), "acc_trade_value_24H": str(d["acc_trade_price"]),
                "fluctate_24H": str(d["signed_change_price"]), "fluctate_rate_24H": str(round(d["signed_change_rate"] * 100, 2))}

    @staticmethod
    def get_market_detail(order_currency="BTC", payment_currency="KRW", *a, **k):
        d = PyUpbit().day("KRW-" + str(order_currency))
        return d["opening_price"], d["high_price"], d["low_price"], d["trade_price"], d["acc_trade_volume"]

    @staticmethod
    def get_ohlcv(order_currency="BTC", payment_currency="KRW", interval="day", *a, **k):
        if str(payment_currency).lower() in FRAMES:
            interval = payment_currency
        d = Core().frame(order_currency, interval, 3000)
        if d is not None:
            d.index.name = "time"
        return None if d is None else d.drop(columns="value")

    @staticmethod
    def get_candlestick(order_currency="BTC", payment_currency="KRW", chart_intervals="24h", *a, **k):
        return Bithumb.get_ohlcv(order_currency, payment_currency, chart_intervals)

    @staticmethod
    def get_orderbook(order_currency="BTC", payment_currency="KRW", limit=5, *a, **k):
        c = Core()
        c.price(order_currency)
        rows = book(c.m(order_currency), c.account.now)
        return {"timestamp": int(c.account.now * 1000), "payment_currency": "KRW", "order_currency": order_currency, "bids": [{"price": r["bid_price"], "quantity": r["bid_size"]} for r in rows],
                "asks": [{"price": r["ask_price"], "quantity": r["ask_size"]} for r in rows]}

    @staticmethod
    def get_transaction_history(order_currency="BTC", payment_currency="KRW", limit=20, *a, **k):
        return pd.DataFrame({"price": [Core().price(order_currency)], "units_traded": [1.0]})

    # the account
    def get_balance(self, order_currency="BTC", payment_currency="KRW", *a, **k):
        self.ask(("balance", order_currency))
        free, bound, _ = self.held(order_currency) if self.coin(order_currency) != "KRW" else (0.0, 0.0, 0.0)
        return free + bound, bound, max(self.account.free(), 0.0) + self.account.reserved(), self.account.reserved()

    def get_trading_fee(self, *a, **k):
        return 0.0025

    def _said(self, o, coin):
        return {"status": "5600", "message": str(o)} if isinstance(o, ex.Refused) else ("bid" if o.side > 0 else "ask", coin, o.id, "KRW")

    def buy_market_order(self, order_currency, unit, payment_currency="KRW", *a, **k):
        return self._said(self.order(order_currency, 1, quantity=float(unit or 0)), order_currency)

    def sell_market_order(self, order_currency, unit, payment_currency="KRW", *a, **k):
        return self._said(self.order(order_currency, -1, quantity=float(unit or 0)), order_currency)

    def buy_limit_order(self, order_currency, price, unit, payment_currency="KRW", *a, **k):
        return self._said(self.order(order_currency, 1, quantity=float(unit or 0), kind="limit", price=price), order_currency)

    def sell_limit_order(self, order_currency, price, unit, payment_currency="KRW", *a, **k):
        return self._said(self.order(order_currency, -1, quantity=float(unit or 0), kind="limit", price=price), order_currency)

    def _of(self, desc):
        return self.account.orders.get(str(desc[2])) if isinstance(desc, (list, tuple)) and len(desc) > 2 else None

    def cancel_order(self, order_desc, *a, **k):
        o = self._of(order_desc)
        if o is None or not o.open:
            return False
        self.account.cancel(o.id)
        return True

    def get_outstanding_order(self, order_desc, *a, **k):
        o = self._of(order_desc)
        return None if o is None else (o.quantity if o.open else 0.0)

    def get_order_completed(self, order_desc, *a, **k):
        o = self._of(order_desc)
        if o is None:
            return None
        done = o.quantity if o.status == "filled" else 0.0
        return {"status": "0000", "data": {"order_date": str(int(o.created * 1e6)), "type": "bid" if o.side > 0 else "ask", "order_status": "Completed" if done else "Pending", "order_currency": self.coin(o.name),
                                           "payment_currency": "KRW", "order_price": str(o.price or 0), "order_qty": str(o.quantity),
                                           "contract": [{"transaction_date": str(int((o.updated or o.created) * 1e6)), "price": str(o.average), "units": str(done), "fee": "0", "total": str(done * (o.average or 0))}] if done else []}}


def rest(method, url, params=None, data=None):
    """[ADDRESSES] an address of api.upbit.com: (status, answer), or None where it is another's. The prices are in won, also for a program whose account counts in dollars."""
    found = re.match(r"https?://api\.upbit\.com/v1/([\w/.-]*)", url)
    if "FRX.KRWUSD" in url and re.match(r"https?://(?:quotation-api-cdn|crix-api-cdn)[.]dunamu[.]com/", url):
        return 200, [{"code": "FRX.KRWUSD", "currencyCode": "USD", "basePrice": WON, "openingPrice": WON, "cashBuyingPrice": WON, "cashSellingPrice": WON, "timestamp": int(Core.account.now * 1000)}]
    if not found:
        return None
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    for more in (params, data):
        if isinstance(more, (str, bytes)):
            more = more.decode() if isinstance(more, bytes) else more
            more = json.loads(more) if more.startswith("{") else dict(urllib.parse.parse_qsl(more))
        q |= dict(more or {})
    p, u, path, won = PyUpbit(), Upbit(), found[1].strip("/"), WON / Core.account.unit

    def dear(row, *keys):
        return {k: v * won if k in keys and isinstance(v, (int, float)) else v for k, v in row.items()}

    def listed():
        names = [n for n in str(q.get("markets") or q.get("market") or "").split(",") if n]
        return [n for n in names or p.tickers() if n.startswith("KRW-") and n[4:] in p.coins()]

    if path == "market/all":
        return 200, p.tickers(is_details=True)
    if path.startswith("ticker"):
        rows = [dear(p.day(n), "opening_price", "high_price", "low_price", "trade_price", "prev_closing_price", "change_price", "signed_change_price", "acc_trade_price", "acc_trade_price_24h", "highest_52_week_price", "lowest_52_week_price") for n in listed()]
        return (200, rows) if rows else (404, {"error": {"name": 404, "message": "Code not found"}})
    if path.startswith("orderbook"):
        return 200, [{**p.orderbook(n), "orderbook_units": [dear(r, "ask_price", "bid_price") for r in p.orderbook(n)["orderbook_units"]]} for n in listed()]
    if path.startswith("candles/"):
        kind, _, size = path[8:].partition("/")
        names, frame = listed(), {"minutes": "minute" + (size or "1"), "days": "day", "weeks": "week", "months": "month"}.get(kind)
        d = p.frame(names[0], frame, min(int(q.get("count") or 1), 200), q.get("to")) if names and frame in FRAMES else None
        if d is None:
            return 404, {"error": {"name": 404, "message": "Code not found"}}
        text = "%Y-%m-%dT%H:%M:%S"
        return 200, [{"market": names[0], "candle_date_time_utc": (at - pd.Timedelta(seconds=EAST)).strftime(text), "candle_date_time_kst": at.strftime(text), "opening_price": r.open * won, "high_price": r.high * won,
                      "low_price": r.low * won, "trade_price": r.close * won, "timestamp": int((at.timestamp() - EAST) * 1000), "candle_acc_trade_price": r.value * won, "candle_acc_trade_volume": r.volume,
                      **({"unit": int(size or 1)} if kind == "minutes" else {})} for at, r in zip(d.index[::-1], list(d.itertuples())[::-1])]
    if path == "accounts":
        return 200, [{**b, **({k: str(float(b[k]) * won) for k in (("balance", "locked") if b["currency"] == "KRW" else ("avg_buy_price",))} if won != 1.0 else {})} for b in u.get_balances()]
    if path == "orders/chance":
        return 200, u.get_chance(q.get("market", "KRW-BTC"))
    if path in ("order", "orders", "orders/open", "orders/closed"):
        way = str(method).upper()
        if way == "DELETE":
            got = u.cancel_order(q.get("uuid"))
        elif way == "POST":
            side, kind, name, size, price = 1 if q.get("side") == "bid" else -1, q.get("ord_type"), q.get("market", "KRW-BTC"), float(q.get("volume") or 0), float(q.get("price") or 0) / won
            got = u.order(name, side, money=price or -1.0) if kind == "price" else u.order(name, side, quantity=size, **({"kind": "limit", "price": price} if kind == "limit" else {}))
            if isinstance(got, ex.Refused):
                return 400, {"error": {"name": "insufficient_funds_" + str(q.get("side")) if got.args[0] == "balance" else "validation_error", "message": str(got.args[-1])}}
            got = u._row(got)
        elif path == "order":
            got = u.get_individual_order(q.get("uuid")) or {"error": {"name": "order_not_found", "message": "order_not_found"}}
        else:
            got = u.get_order(q.get("market"), "done" if path == "orders/closed" else q.get("state", "wait"))
        return (404, got) if isinstance(got, dict) and "error" in got else (200, got)
    return 404, {"error": {"name": 404, "message": "no Route matched with those values"}}


def modules(account: ex.Account, ask) -> dict:
    Core.account, Core.ask = account, staticmethod(ask)
    out, p = {}, PyUpbit()

    def module(path, **names):
        m = out[path] = types.ModuleType(path)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = path.rpartition(".")
        if above in out:
            setattr(out[above], last, m)

    names = {"get_tickers": p.tickers, "get_current_price": p.current, "get_ohlcv": p.ohlcv, "get_ohlcv_from": p.ohlcv_from, "get_daily_ohlcv_from_base": p.ohlcv_base, "get_orderbook": p.orderbook, "get_tick_size": tick_size,
             "get_price_scale_tick": lambda price: tick_size(price)}
    module("pyupbit", Upbit=Upbit, WebSocketManager=Messages, **names)
    module("pyupbit.quotation_api", **names)
    module("pyupbit.exchange_api", Upbit=Upbit, get_tick_size=tick_size)
    module("pyupbit.websocket_api", WebSocketManager=Messages, WebSocketClient=Messages)
    b = {n: getattr(Bithumb, n) for n in ("get_tickers", "get_current_price", "get_market_detail", "get_ohlcv", "get_candlestick", "get_orderbook", "get_transaction_history")}
    module("pybithumb", Bithumb=Bithumb, WebSocketManager=Messages, **b)
    module("pybithumb.client", Bithumb=Bithumb)
    module("pybithumb.core", BithumbHttp=Bithumb, PublicApi=Bithumb, PrivateApi=Bithumb)
    return out

