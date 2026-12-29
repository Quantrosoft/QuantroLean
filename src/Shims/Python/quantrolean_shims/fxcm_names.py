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
"""fxcm_names.py: FXCM's Python client `fxcmpy` on the account of exchange.py, after its public guide and what programs do with its answers.

FXCM keeps every trade by itself: a currency can be bought and sold at once, `close_trade` ends one trade or a part of it, `close_all_for_symbol` all
of a market. So each trade is a position of its own (a bucket of the account named after the trade's number).
[THOUSANDS] An amount counts thousands of units of a currency pair, single contracts of everything else.
[WHOLE-CANDLES] `get_candles` gives candles that are over, the last one the candle that ended last: programs take its close for a signal.
[ONE-PRICE] The prices have one side, bid and ask are the same.
[STREAM] A subscribed market calls the program back once a minute."""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
import types

import numpy as np
import pandas as pd

from . import exchange as ex

FRAMES = {"m1": 60, "m5": 300, "m15": 900, "m30": 1800, "H1": 3600, "H2": 7200, "H3": 10800, "H4": 14400, "H6": 21600, "H8": 28800, "D1": 86400, "W1": 604800, "M1": 2592000}
COLUMNS = ["bidopen", "bidclose", "bidhigh", "bidlow", "askopen", "askclose", "askhigh", "asklow", "tickqty"]
PAIRS = ("EUR/USD", "USD/JPY", "GBP/USD", "USD/CHF", "EUR/CHF", "AUD/USD", "USD/CAD", "NZD/USD", "EUR/GBP", "EUR/JPY", "GBP/JPY", "CHF/JPY", "GBP/CHF", "EUR/AUD", "EUR/CAD", "AUD/CAD", "AUD/JPY", "CAD/JPY",
         "NZD/JPY", "GBP/CAD", "GBP/NZD", "GBP/AUD", "AUD/NZD", "EUR/NZD", "NZD/CAD", "NZD/CHF", "AUD/CHF", "CAD/CHF", "XAU/USD", "XAG/USD", "US30", "SPX500", "NAS100", "UK100", "GER30", "JPN225", "BTC/USD", "ETH/USD")
OPEN = ["accountId", "accountName", "amountK", "close", "com", "currency", "currencyPoint", "grossPL", "isBuy", "isDisabled", "limit", "limitRate", "open", "roll", "stop", "stopMove", "stopRate", "t", "time", "tradeId", "usedMargin",
        "valueDate", "visiblePL"]
CLOSED = ["accountId", "accountName", "amountK", "close", "closeTime", "com", "currency", "grossPL", "isBuy", "open", "openTime", "roll", "tradeId", "visiblePL"]
ORDERS = ["accountId", "accountName", "amountK", "buy", "currency", "currencyPoint", "expireDate", "isBuy", "isEntryOrder", "isLimitOrder", "isStopOrder", "limit", "limitRate", "orderId", "sell", "status", "stop", "stopRate", "t", "time",
          "timeInForce", "tradeId", "type"]
ACCOUNT = "1000000001"


class ServerError(Exception):
    pass


class Thing:
    """a trade or an order: each of its values by `get_<name>()`, all of them by print"""

    def __init__(self, con, row):
        self.__dict__.update(row)
        self._con, self._row = con, row

    def __getattr__(self, name):
        if name.startswith("get_") and name[4:] in self.__dict__.get("_row", {}):
            return lambda: self._row[name[4:]]
        raise AttributeError(name)

    def __str__(self):
        return "".join(f"{k + ':':20}{v}" + chr(10) for k, v in self._row.items())

    def close(self, amount=None):
        return self._con.close_trade(self._row["tradeId"], self._row["amountK"] if amount is None else amount)

    def delete(self):
        return self._con.delete_order(self._row["orderId"])

    def get_trade(self):
        return self._con.get_open_position(self._row["tradeId"]) if str(self._row.get("tradeId")) in self._con.trades() else None

    def get_tradeId(self):
        return self._row.get("tradeId")

    def get_orderId(self):
        return self._row.get("orderId")


class fxcmpy:
    account, ask = None, staticmethod(lambda question=None: 0.0)

    def __init__(self, access_token="", config_file="", log_file=None, log_level="", server="demo", proxy_url=None, proxy_port=None, proxy_type=None, **more):
        self.access_token, self.server, self.on = access_token, server, True
        self.prices, self.calls, self.thread = {}, {}, None
        self.default_account, self.connection_status, self.instruments = int(ACCOUNT), "established", list(PAIRS)

    # ---- the connection
    def connect(self):
        self.on, self.connection_status = True, "established"

    def is_connected(self):
        self.ask("connected")
        return self.on

    def close(self):
        self.on, self.connection_status = False, "aborted"

    # ---- prices
    def m(self, name):
        name = str(name)
        m = self.account.market(name)
        if m is None:
            raise ValueError("Unknown instrument " + name + ".")
        return m

    def many(self, name) -> float:
        """[THOUSANDS] the units of an amount of 1"""
        return 1000.0 if self.m(name).pair and not re.match("XA|XP", self.m(name).name) else 1.0

    def point(self, name) -> float:
        p = self.m(name).price
        return (0.01 if p > 20 else 0.0001) if self.m(name).pair else 0.1 if p < 100 else 1.0

    @staticmethod
    def moment(value):
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            return float(value)
        t = pd.Timestamp(value)
        return t.timestamp()

    def get_candles(self, instrument="", offer_id=None, period="H1", number=10, start=None, end=None, with_index=True, columns=(), stop=None, **more):
        seconds = FRAMES.get(str(period)) or FRAMES.get(str(period).upper()) or FRAMES.get(str(period).lower())
        if seconds is None:
            raise ValueError("Error in fxcmpy: period must be one of " + str(list(FRAMES)))
        m, end = self.m(instrument), self.moment(end if end is not None else stop)
        self.account.asked[m.name, seconds] = self.account.asked.get((m.name, seconds), 0) + 1
        self.ask(("candles", m.name, seconds))
        begin = self.moment(start)
        if begin is not None and end is None:
            end = begin + seconds * 10_000
        r = m.candles(seconds, None if begin is not None else min(max(int(number or 10), 1), 10_000), begin, end, whole=True)[-10_000:]       # [WHOLE-CANDLES]
        o, h, lo, c, v = (r[:, k] for k in range(1, 6))
        table = pd.DataFrame(dict(zip(COLUMNS, (o, c, h, lo, o, c, h, lo, v.astype(np.int64)))), index=pd.DatetimeIndex((r[:, 0] * 1e9).astype("datetime64[ns]"), name="date"))
        want = [columns] if isinstance(columns, str) else list(columns)
        want = [x for w in want for x in ([q for q in COLUMNS if q.startswith(w[:-1])] if w in ("bids", "asks") else [w])]
        if want:
            table = table[[w for w in want if w in COLUMNS]]
        return table if with_index else table.reset_index()

    def _row(self, name):
        m = self.m(name)
        day = m.candles(86400, 1)
        return {"Bid": m.price, "Ask": m.price, "High": float(day[-1][2]) if len(day) else m.price, "Low": float(day[-1][3]) if len(day) else m.price}

    def _tick(self, name):
        at = pd.Timestamp(self.account.now, unit="s").floor("ms")
        t = self.prices.setdefault(name, pd.DataFrame(columns=["Bid", "Ask", "High", "Low"], dtype=float))
        if not len(t) or t.index[-1] != at:
            self.prices[name] = t = pd.concat([t.iloc[-5000:], pd.DataFrame([self._row(name)], index=[at])]) if len(t) else pd.DataFrame([self._row(name)], index=[at])
        return t

    def get_prices(self, symbol):
        self.ask(("price", symbol))
        return self._tick(symbol).copy() if symbol in self.prices else pd.DataFrame(columns=["Bid", "Ask", "High", "Low"], dtype=float)

    def get_last_price(self, symbol):
        self.ask(("price", symbol))
        return self._tick(symbol).iloc[-1]

    def _loop(self):
        while self.prices and self.on:        # [STREAM]
            for name in list(self.prices):
                if self.account.trades(self.m(name)):
                    table = self._tick(name)
                    last = table.iloc[-1]
                    data = {"Updated": int(self.account.now * 1000), "Rates": [last.Bid, last.Ask, last.High, last.Low], "Symbol": name}
                    for f in self.calls.get(name, ()):
                        f(data, table)
            time.sleep(max(60.0 - self.account.now % 60.0, 0.01))
        self.thread = None

    def subscribe_market_data(self, symbol="", add_callbacks=()):
        self._tick(symbol)
        self.calls.setdefault(symbol, []).extend([add_callbacks] if callable(add_callbacks) else [f for f in add_callbacks or () if f is not None])
        if self.calls[symbol] and self.thread is None:
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def unsubscribe_market_data(self, symbol=""):
        self.prices.pop(symbol, None)
        self.calls.pop(symbol, None)

    subscribe_instrument = unsubscribe_instrument = subscribe_data_model = unsubscribe_data_model = lambda self, *a, **k: None

    def is_subscribed(self, symbol=""):
        self.ask(("subscribed", symbol))
        return symbol in self.prices

    def get_subscribed_symbols(self):
        return list(self.prices)

    def get_instruments(self):
        return list(PAIRS)

    get_instruments_for_candles = get_instruments

    def get_offers(self, kind="dataframe"):
        rows = [{"currency": n, "buy": self.m(n).price, "sell": self.m(n).price, "offerId": i + 1, "spread": 0.0} for i, n in enumerate(self.prices or ["EUR/USD"])]
        return rows if kind == "list" else pd.DataFrame(rows)

    # ---- the account
    def trades(self) -> dict:
        """number: position, of what is open"""
        return {b: p for (_, b), p in self.account.positions.items() if p.quantity and b}

    def _level(self, bucket, kinds):
        return next((o.price or o.stop for o in self.account.waiting.values() if o.bucket == bucket and o.kind in kinds), 0)

    def _open_row(self, b, p):
        m, name = p.market, p.name
        many, gain = self.many(name), round(self.account.profit(p) / self.account.unit, 2)
        lots = abs(p.quantity) / many
        stop, limit = self._level(b, ("stop", "trail")), self._level(b, ("target", "limit"))
        return dict(zip(OPEN, (ACCOUNT, "0" + ACCOUNT, int(lots) if lots == int(lots) else lots, m.price, 0, name, self.point(name) * many, gain, p.quantity > 0, False, limit, limit, p.average, 0, stop, 0, stop, 1,
                               self.clock(p.since), int(b), round(abs(p.quantity) * m.price * self.account.rate(m) / self.account.leverage, 2), "", round((m.price - p.average) / self.point(name) * (1 if p.quantity > 0 else -1), 1))))

    @staticmethod
    def clock(t) -> str:
        return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%m%d%Y%H%M%S")

    @staticmethod
    def _give(rows, kind, columns, total=False):
        if kind == "list":
            return rows
        return pd.DataFrame(rows, columns=columns if rows else None)

    def get_open_positions(self, kind="dataframe"):
        self.ask("positions")
        return self._give([self._open_row(b, p) for b, p in self.trades().items()], kind, OPEN)

    def _closed(self):
        """a row for each part of a trade that was closed"""
        rows, began = [], {}
        for o, t, q, px, gain in self.account.fills:
            if not o.bucket:
                continue
            at, held = began.get(o.bucket, (None, 0.0))
            if held * q >= 0:
                began[o.bucket] = ((t, px), held + q)
                continue
            many = self.many(o.name)
            began[o.bucket] = (at, held + q)
            lots = abs(q) / many
            rows.append(dict(zip(CLOSED, (ACCOUNT, "0" + ACCOUNT, int(lots) if lots == int(lots) else lots, px, self.clock(t), 0, o.name, round(gain / self.account.unit, 2), held > 0, at[1], self.clock(at[0]), 0, int(o.bucket),
                                          round((px - at[1]) / self.point(o.name) * (1 if held > 0 else -1), 1)))))
        return rows

    def get_closed_positions(self, kind="dataframe"):
        self.ask("closed")
        return self._give(self._closed(), kind, CLOSED)

    @staticmethod
    def _summary(rows, kind):
        """one row a currency, and the sum over all of them, which is there without any"""
        out = []
        for name in dict.fromkeys(r["currency"] for r in rows):
            of = [r for r in rows if r["currency"] == name]
            buys, sells = [r for r in of if r["isBuy"]], [r for r in of if not r["isBuy"]]
            mean = lambda some: sum(r["open"] * r["amountK"] for r in some) / sum(r["amountK"] for r in some) if some else 0
            out.append({"currency": name, "amountK": sum(r["amountK"] for r in of), "amountKBuy": sum(r["amountK"] for r in buys), "amountKSell": sum(r["amountK"] for r in sells), "avgBuy": mean(buys), "avgSell": mean(sells),
                        "grossPL": round(sum(r["grossPL"] for r in of), 2), "netPL": round(sum(r["grossPL"] for r in of), 2), "visiblePL": round(sum(r["visiblePL"] for r in of), 1), "isTotal": False})
        out.append({"currency": "", "grossPL": round(sum(r["grossPL"] for r in out), 2), "netPL": round(sum(r["netPL"] for r in out), 2), "amountK": sum(r["amountK"] for r in out), "isTotal": True})
        return out if kind == "list" else pd.DataFrame(out)

    def get_open_positions_summary(self, kind="dataframe"):
        return self._summary(self.get_open_positions("list"), kind)

    def get_closed_positions_summary(self, kind="dataframe"):
        return self._summary(self.get_closed_positions("list"), kind)

    def get_summary(self, kind="dataframe"):
        rows = [r for r in self._summary(self.get_open_positions("list"), "list") if not r["isTotal"]]
        columns = ["currency", "amountK", "amountKBuy", "amountKSell", "avgBuy", "avgSell", "grossPL", "netPL", "visiblePL", "isTotal"]
        return rows if kind == "list" else pd.DataFrame(rows, columns=columns)

    def get_accounts(self, kind="dataframe"):
        self.ask("accounts")
        a = self.account
        equity, today = a.equity() / a.unit, 86400 * (a.now // 86400)
        rows = [{"accountId": ACCOUNT, "accountName": "0" + ACCOUNT, "balance": round(a.cash / a.unit, 2), "dayPL": round(sum(f[4] for f in a.fills if f[1] >= today) / a.unit, 2), "equity": round(equity, 2),
                 "grossPL": round(equity - a.cash / a.unit, 2), "hedging": "Y", "mc": "N", "mcDate": "", "ratePrecision": 0, "t": 6, "usableMargin": round(a.free() / a.unit, 2), "usableMargin3": round(a.free() / a.unit, 2),
                 "usableMargin3Perc": 100, "usableMarginPerc": round(100 * a.free() / max(a.equity(), 1e-9)), "usdMr": round(a.bound() / a.unit, 2), "usdMr3": round(a.bound() / a.unit, 2)}]
        return rows if kind == "list" else pd.DataFrame(rows)

    get_accounts_summary = get_accounts

    def get_account_ids(self):
        return [int(ACCOUNT)]

    def get_default_account(self):
        return int(ACCOUNT)

    def set_default_account(self, *a, **k):
        return None

    # ---- trades
    def _token(self, o):
        row = self._order_row(o)
        row["tradeId"] = int(o.bucket)
        return Thing(self, row)

    def _level_price(self, value, base, side, pips, name):
        """a stop or a limit as a price; in pips it is the way from the entry"""
        value = float(value or 0)
        if not value:
            return None
        return base + side * value * self.point(name) if pips else value

    def open_trade(self, symbol, is_buy, amount, time_in_force="GTC", order_type="AtMarket", rate=0, is_in_pips=True, limit=None, at_market=0, stop=None, trailing_step=None, account_id=None, **more):
        side, m = 1 if is_buy else -1, self.m(symbol)
        if order_type not in ("AtMarket", "MarketRange"):
            raise ValueError("order_type must be one of 'AtMarket' or 'MarketRange'.")
        if time_in_force not in ("IOC", "GTC", "FOK", "DAY", "GTD"):
            raise ValueError("time_in_force must be one of 'IOC', 'GTC', 'FOK', 'DAY' or 'GTD'.")
        if not m.trading(self.account.now):
            raise ServerError("FXCM Server reports an error: The market is closed.")
        bucket = str(self.account.number + 1)
        try:
            o = self.account.order(symbol, side, float(amount) * self.many(symbol), "market", bucket=bucket)
            base = o.average or m.price
            loss, gain = self._level_price(stop, base, side, is_in_pips, symbol), self._level_price(limit, base, side, is_in_pips, symbol)
            loss, gain = (x if x is not None and (x - base) * side * way > 0 else None for x, way in ((loss, -1), (gain, 1)))
            if loss or gain:
                self.account.attach(o, loss=loss, gain=gain)
        except ex.Refused as e:
            raise ServerError("FXCM Server reports an error: " + str(e.args[-1])) from None
        return self._token(o)

    def create_market_buy_order(self, symbol, amount, account_id=None):
        return self.open_trade(symbol, True, amount)

    def create_market_sell_order(self, symbol, amount, account_id=None):
        return self.open_trade(symbol, False, amount)

    def close_trade(self, trade_id, amount, order_type="AtMarket", time_in_force="IOC", rate=0, at_market=0, **more):
        p = self.trades().get(str(trade_id))
        if p is None:
            raise ValueError(f"There is no open trade with id {trade_id}.")
        units = min(float(amount) * self.many(p.name), abs(p.quantity)) or abs(p.quantity)
        self.account.order(p.name, -1 if p.quantity > 0 else 1, units, "market", bucket=str(trade_id), reduce=True)
        return True

    def close_all_for_symbol(self, symbol, order_type="AtMarket", time_in_force="GTC", account_id=None):
        for b, p in list(self.trades().items()):
            if p.market is self.m(symbol):
                self.close_trade(b, abs(p.quantity) / self.many(p.name))

    def close_all(self, order_type="AtMarket", time_in_force="GTC", account_id=None):
        for b, p in list(self.trades().items()):
            self.close_trade(b, abs(p.quantity) / self.many(p.name))

    def get_open_trade_ids(self):
        self.ask("positions")
        return [int(b) for b in self.trades()]

    def get_closed_trade_ids(self):
        self.ask("closed")
        return list(dict.fromkeys(r["tradeId"] for r in self._closed()))

    def get_all_trade_ids(self):
        return list(dict.fromkeys(self.get_open_trade_ids() + self.get_closed_trade_ids()))

    def get_open_position(self, position_id):
        p = self.trades().get(str(position_id))
        if p is None:
            raise ValueError(f"No open position with id {position_id}.")
        return Thing(self, self._open_row(str(position_id), p))

    def get_closed_position(self, position_id):
        row = next((r for r in self._closed() if r["tradeId"] == int(position_id)), None)
        if row is None:
            raise ValueError(f"No closed position with id {position_id}.")
        return Thing(self, row)

    def get_open_trade_id(self, *a, **k):
        return (self.get_open_trade_ids() or [None])[-1]

    def change_trade_stop_limit(self, trade_id, is_stop, rate, is_in_pips=True, trailing_step=0):
        p = self.trades().get(str(trade_id))
        if p is None:
            raise ValueError(f"No open position with id {trade_id}.")
        side, kinds = 1 if p.quantity > 0 else -1, ("stop", "trail") if is_stop else ("target", "limit")
        level = self._level_price(rate, p.average, side, is_in_pips, p.name)
        for o in [o for o in self.account.waiting.values() if o.bucket == str(trade_id) and o.reduce and o.kind in kinds]:
            self.account.cancel(o.id)
        if level:
            try:
                self.account.order(p.name, -side, abs(p.quantity), kinds[0], stop=level, bucket=str(trade_id), reduce=True, group=f"t{trade_id}", strict=True)
            except ex.Refused as e:
                raise ServerError("FXCM Server reports an error: " + str(e.args[-1])) from None

    # ---- orders
    def _order_row(self, o):
        many = self.many(o.name)
        lots, at, buy = o.quantity / many, o.price or o.stop or 0, o.side > 0
        return dict(zip(ORDERS, (ACCOUNT, "0" + ACCOUNT, int(lots) if lots == int(lots) else lots, at if buy else 0, o.name, self.point(o.name) * many, "", buy, o.kind != "market", o.kind == "limit", o.kind == "stop", 0, 0, int(o.id),
                                 0 if buy else at, {"new": "Waiting", "filled": "Executed"}.get(o.status, "Canceled"), 0, 0, 3, self.clock(o.created), "GTC", int(o.bucket or 0), "LE" if o.kind == "limit" else "SE" if o.kind == "stop" else "OM")))

    def create_entry_order(self, symbol, is_buy, amount, time_in_force="GTC", order_type="Entry", limit=0, is_in_pips=True, account_id=None, rate=0, stop=None, trailing_step=None, trailing_stop_step=None, **more):
        side, now = 1 if is_buy else -1, self.m(symbol).price
        if not float(rate or 0) > 0:
            raise ValueError("rate must be a positive number.")
        rate, kind = float(rate), "limit" if (float(rate) - now) * side <= 0 else "stop"
        bucket = str(self.account.number + 1)
        try:
            o = self.account.order(symbol, side, float(amount) * self.many(symbol), kind, bucket=bucket, **{"price" if kind == "limit" else "stop": rate})
            loss, gain = self._level_price(stop, rate, side, is_in_pips, symbol), self._level_price(limit, rate, side, is_in_pips, symbol)
            if loss or gain:
                self.account.attach(o, loss=loss, gain=gain)
        except ex.Refused as e:
            raise ServerError("FXCM Server reports an error: " + str(e.args[-1])) from None
        return self._token(o)

    def _entries(self):
        return [o for o in self.account.orders.values() if not o.reduce]

    def get_orders(self, kind="dataframe"):
        self.ask("orders")
        return self._give([self._order_row(o) for o in self._entries() if o.open], kind, ORDERS)

    def get_order_ids(self):
        self.ask("orders")
        return [int(o.id) for o in self._entries() if o.open]

    def get_order(self, order_id):
        o = self.account.orders.get(str(order_id))
        if o is None:
            raise ValueError(f"No order with id {order_id}.")
        return Thing(self, self._order_row(o))

    def delete_order(self, order_id):
        if self.account.orders.get(str(order_id)) is None:
            raise ValueError(f"No order with id {order_id}.")
        self.account.cancel(order_id)

    def get_model(self, models=(), summary=False):
        given = {"Offer": self.get_offers, "OpenPosition": self.get_open_positions, "ClosedPosition": self.get_closed_positions, "Order": self.get_orders, "Account": self.get_accounts}
        return {m: given[m]("list") for m in models if m in given}


def modules(account: ex.Account, ask) -> dict:
    fxcmpy.account, fxcmpy.ask = account, staticmethod(ask)
    m = types.ModuleType("fxcmpy")
    m.__path__ = []
    m.fxcmpy, m.ServerError, m.__version__ = fxcmpy, ServerError, "1.2.10"
    out = {"fxcmpy": m}
    for name, given in (("fxcmpy.fxcmpy", {"fxcmpy": fxcmpy, "ServerError": ServerError}), ("fxcmpy.fxcmpy_open_position", {"fxcmpy_open_position": Thing}), ("fxcmpy.fxcmpy_order", {"fxcmpy_order": Thing}),
                        ("fxcmpy.fxcmpy_closed_position", {"fxcmpy_closed_position": Thing})):
        out[name] = types.ModuleType(name)
        out[name].__dict__.update(given)
    return out
