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
"""quantdinger_names.py: the words of a strategy for QuantDinger's Strategy API V2, after the platform's public guide for authors

initialize(context) says what it wants (context.set_universe, subscribe, set_warmup ...), handle_data(context, data) is called at the close of every
candle of the fastest timeframe; `g` keeps what it wants to keep.
- [CLOSED-CANDLES] get_history, data.current and data.history end with the last candle that is over, in every timeframe by itself.
- [PARAMETERS] context.params holds the defaults of the "# @param name type default" lines.
- [PROTECTION] stop_loss_pct, take_profit_price, trailing_stop_points ... of an order wait in the book as soon as it is filled, for the position as it
  then is; a price or points go before a share, and a price on the wrong side of the entry is none. A trigger that takes a part of the position off
  works once, the others go on for the rest.
- [ONE-POSITION] a position is one signed number, also for a strategy that asks for its long and its short leg.
- [NOT-HERE] pools, members of an index, factors and company figures end the run with their name."""
from __future__ import annotations

import datetime as dt
import re
import types

import numpy as np
import pandas as pd

from quantrolean_shims.bars import tf_seconds

PARAMETER = re.compile(r"^#\s*@param\s+(\w+)\s+(int|integer|float|number|bool|boolean|str|string|\w+)\s+(\S+)", re.M)
FIELDS = ["open", "high", "low", "close", "volume"]
KEYS = ("stop_loss_pct", "stop_loss_price", "take_profit_pct", "take_profit_price", "trailing_stop_pct", "trailing_stop_points", "trailing_activation_pct",
        "trailing_activation_points", "exit_fraction", "stop_loss_exit_fraction", "take_profit_exit_fraction", "trailing_exit_fraction", "time_limit_exit_fraction",
        "time_limit_seconds", "trailing_rebase_on_scale_in")
SAME = {"daily": "1d", "day": "1d", "d": "1d", "weekly": "1w", "week": "1w", "w": "1w", "hourly": "1h", "hour": "1h", "minute": "1m"}


class NotHere(Exception):
    """something of the platform that no bars can answer"""


def parameters(text: str) -> dict:
    """[PARAMETERS]"""
    out = {}
    for name, kind, value in PARAMETER.findall(text):
        try:
            out[name] = (int(float(value)) if kind.startswith("int") else float(value) if kind in ("float", "number")
                         else value.lower() in ("true", "1", "yes") if kind.startswith("bool") else value.strip("'\""))
        except ValueError:
            pass
    return out


def seconds_of(frequency) -> int:
    word = str(frequency).strip()
    return tf_seconds(SAME.get(word.lower(), word.lower() if word != "1M" else word))


def market_words(name) -> str:
    """Crypto:BTC/USDT@swap, USStock:AAPL: the instrument without the market before it and the venue behind it"""
    return str(name).split(":")[-1].split("@")[0]


class Position(types.SimpleNamespace):
    """what get_position answers; one that is not there has amount 0"""

    def get(self, name, default=None):
        return getattr(self, name, default)

    __getitem__ = get

    def __bool__(self):
        return bool(self.amount)


class Portfolio:
    def __init__(self, platform):
        self._p = platform

    starting_cash = property(lambda self: self._p.book.start)
    available_cash = cash = property(lambda self: self._p.book.cash)
    total_value = property(lambda self: self._p.book.value())
    positions = property(lambda self: self._p.get_positions())


class View:
    """`data`: what is over at this moment"""

    def __init__(self, platform):
        self._p = platform

    def __getitem__(self, symbol):
        return self._p.get_history(10 ** 9, None, FIELDS, symbol)

    def __contains__(self, symbol):
        return symbol in self._p.universe

    def current(self, symbol, field="close", frequency=None):
        got = self._p.get_history(1, frequency, field, symbol)
        if isinstance(field, str):
            return float(got[field].iloc[-1]) if len(got) else float("nan")
        return got.iloc[-1] if len(got) else pd.Series(np.nan, index=list(field))

    def history(self, symbols, count, fields=None, frequency=None):
        return self._p.get_history(count, frequency, fields, symbols)


class Context:
    def __init__(self, platform, params):
        self._p, self.params, self.portfolio, self.data = platform, params, Portfolio(platform), View(platform)
        self.metadata, self.benchmark, self.warmup, self.max_leverage = {}, None, 0, 1

    current_dt = property(lambda self: pd.Timestamp(int(self._p.book.now), unit="s"))
    previous_trading_date = property(lambda self: pd.Timestamp(int(self._p.book.now) - self._p.driving, unit="s"))

    def set_universe(self, symbols=None, index=None, pool=None, **more):
        if symbols is None or isinstance(symbols, str) and symbols.upper().startswith("INDEX:"):
            raise NotHere(f"universe {index or pool or symbols or more}")
        self._p.universe = [symbols] if isinstance(symbols, str) else list(symbols)

    def subscribe(self, symbols=None, frequency="1d", fields=None, **_):
        if isinstance(symbols, str) and symbols not in self._p.universe and re.fullmatch(r"\d+[mhdw]", symbols):
            frequency = symbols
        self._p.frequencies.append(seconds_of(frequency))

    def set_benchmark(self, symbol=None, **_):
        self.benchmark = symbol

    def set_warmup(self, bars=0, **_):
        self.warmup = int(bars)

    def set_metadata(self, **words):
        self.metadata.update(words)

    def allow_leverage(self, max_leverage=1, **_):
        self.max_leverage = max_leverage

    def log(self, *words):
        """nobody reads it"""


class Platform:
    """the words of a run"""

    def __init__(self, book, feed, market_of, text):
        self.book, self.feed, self.market_of, self.asked = book, feed, market_of, {}
        self.g, self.context = types.SimpleNamespace(), Context(self, parameters(text))
        self.universe, self.frequencies, self.driving, self.frames = [], [], 86400, {}
        self.cost, self.read, self.usual, self.guards, self.reasons, self.sent, self.schedule = {}, 0, {}, {}, {}, {}, []

    # --- prices
    def _market(self, symbol):
        m = self.market_of(symbol)
        if m is None:
            raise NotHere(f"no bars of {symbol}")
        return m

    def _table(self, market, seconds, fields):
        key = market, seconds, tuple(fields)
        if key not in self.frames:
            x = self.feed(market).candles(seconds)
            columns = {"open": x.o, "high": x.h, "low": x.l, "close": x.c, "volume": x.v}
            self.frames[key] = pd.DataFrame({f: columns[f] for f in fields}, index=pd.DatetimeIndex(x.t.astype("datetime64[s]"), name="time")), x
        return self.frames[key]

    def get_history(self, count, frequency=None, fields=None, symbol=None, **more):
        """[CLOSED-CANDLES]"""
        symbol = symbol if symbol is not None else more.get("symbols", more.get("security", self.universe[0] if self.universe else None))
        fields = fields if fields is not None else more.get("field", FIELDS)
        if not isinstance(symbol, str):
            return {s: self.get_history(count, frequency, fields, s) for s in symbol}
        seconds = seconds_of(frequency) if frequency else self.driving
        if self.frequencies and seconds not in self.frequencies:
            raise ValueError("strategyV2.frequencyNotSubscribed")
        frame, x = self._table(self._market(symbol), seconds, [fields] if isinstance(fields, str) else list(fields))
        z = x.closed(self.book.now)
        return frame.iloc[max(z - int(count), 0):z].copy()

    # --- positions
    def _follow(self) -> None:
        """what the fills since the last look made of the positions: the units and the mean price paid"""
        for _, market, units, px, _ in self.book.fills[self.read:]:
            have, cost = self.cost.get(market, (0.0, 0.0))
            now = have + units
            if abs(now) < 1e-10:
                self.cost[market] = 0.0, 0.0
            elif have * now <= 0:
                self.cost[market] = now, px
            else:
                self.cost[market] = now, (cost * have + px * units) / now if abs(now) > abs(have) else cost
        self.read = len(self.book.fills)

    def get_position(self, symbol=None, position_side=None, **_):
        """[ONE-POSITION]"""
        self._follow()
        symbol = symbol if symbol is not None else self.universe[0]
        market = self.market_of(symbol)
        units, cost = self.cost.get(market, (0.0, 0.0))
        if position_side and units * (1 if position_side == "long" else -1) < 0:
            units = 0.0
        price = self.book.last(market) if market else 0.0
        side = position_side or ("short" if units < 0 else "long")
        return Position(symbol=symbol, amount=units, avg_cost=cost if units else 0.0, last_price=price, market_value=units * price, position_side=side)

    def get_positions(self, symbols=None):
        got = {s: self.get_position(s) for s in (symbols or self.universe) if self.market_of(s)}
        return {s: p for s, p in got.items() if p.amount}

    # --- orders
    def _send(self, symbol, units, words) -> str:
        market, own = self._market(symbol), dict(words.pop("protection", None) or {})
        name = str(words.get("client_order_id") or f"order-{len(self.sent) + 1}")
        side, kind = words.get("position_side"), str(words.get("order_type", words.get("type", "market")) or "market").lower()
        price = words.get("limit_price", words.get("price"))
        own.update({k: words[k] for k in KEYS if words.get(k) is not None})
        self._follow()
        have = self.cost.get(market, (0.0, 0.0))[0]
        if side and have * units < 0 and abs(units) > abs(have):       # a leg is closed, not turned
            units = -have
        most = max(float(self.context.max_leverage), 1.0) * self.book.value() / self.book.last(market)          # no more than its leverage allows
        if abs(have + units) > max(most, abs(have)):
            units = (most if have + units > 0 else -most) - have
        if abs(units) * self.book.last(market) < 1e-6 * max(self.book.start, 1.0):
            return name
        o = self.book.send(symbol, market, units, "limit" if kind == "limit" else "market", price if kind == "limit" else None)
        self.sent[name] = o
        rules = own if any(own.get(k) for k in KEYS if k not in ("exit_fraction", "trailing_rebase_on_scale_in")) else dict(self.usual)
        if o.status == "filled":
            self._guard(symbol, market, rules)
        elif o.status == "waiting":
            o.then = lambda _: self._guard(symbol, market, rules)
        return name

    def _guard(self, symbol, market, rules) -> None:
        """[PROTECTION] the orders that wait for a position after one of its strategy's orders was filled"""
        self._follow()
        units, cost = self.cost.get(market, (0.0, 0.0))
        old = self.guards.pop(market, {})
        for o in old.get("orders", {}).values():
            self.book.cancel(o)
        if not units:
            return
        stays = bool(old) and old["units"] * units > 0
        fresh, rules = bool(rules), rules or (old["rules"] if stays else {})             # an order without any changes nothing of what is there
        if not rules:
            return
        keeps = stays and (abs(units) <= abs(old["units"]) or not fresh or rules.get("trailing_rebase_on_scale_in") is False)
        done, begins = old["done"] if stays and not fresh else set(), old["begins"] if keeps else int(self.book.fills[-1][0])
        up, number = units > 0, lambda k: max(float(rules.get(k) or 0.0), 0.0)       # noqa: E731
        guard = self.guards[market] = {"units": units, "rules": rules, "orders": {}, "symbol": symbol, "begins": begins, "done": done, "limit": (0, 1.0)}
        share = {k: min(number(k + "_exit_fraction") or number("exit_fraction") or 1.0, 1.0) for k in ("stop_loss", "take_profit", "trailing", "time_limit")}

        def wait(key, kind, price, **trail):
            if key in done:
                return
            o = self.book.send(symbol, market, -units * share[key], kind, price)
            o.up = up if key == "take_profit" else not up
            for k, v in trail.items():
                setattr(o, k, v)
            o.then = lambda o, key=key: self._took(market, key)
            guard["orders"][key] = o

        stop = number("stop_loss_price")
        stop = stop if stop and (stop < cost) == up else cost * (1 - min(number("stop_loss_pct"), 1.0) * (1 if up else -1)) if number("stop_loss_pct") else 0.0
        if stop > 0:
            wait("stop_loss", "touch", stop)
        goal = number("take_profit_price")
        goal = goal if goal and (goal > cost) == up else cost * (1 + min(number("take_profit_pct"), 5.0) * (1 if up else -1)) if number("take_profit_pct") else 0.0
        if goal > 0:
            wait("take_profit", "touch", goal)
        if number("trailing_stop_points") or number("trailing_stop_pct"):
            ahead = number("trailing_activation_points") or cost * min(number("trailing_activation_pct"), 5.0)
            last = old["orders"].get("trailing") if keeps else None
            wait("trailing", "trail", cost, points=number("trailing_stop_points") or None, trail=min(number("trailing_stop_pct"), 1.0),
                 awake=cost + (ahead if up else -ahead), best=last.best if last is not None else cost, begins=begins)
        if "time_limit" not in done:
            guard["limit"] = number("time_limit_seconds"), share["time_limit"]

    def _took(self, market, key) -> None:
        """a trigger was filled: the reason, and the orders that are left are for what is left"""
        self._follow()
        units, guard = self.cost.get(market, (0.0, 0.0))[0], self.guards.get(market)
        if guard is None:
            return
        self.reasons[guard["symbol"]] = {"trailing": "trailing_stop"}.get(key, key)
        guard["orders"].pop(key, None)
        guard["done"].add(key)
        for k, o in list(guard["orders"].items()):
            if not units:
                self.book.cancel(o)
            else:
                o.units *= units / guard["units"]
        guard["units"] = units
        if not units:
            self.guards.pop(market)

    def over_time(self) -> None:
        """time_limit_seconds, looked at with every candle"""
        for market, guard in list(self.guards.items()):
            most, part = guard.get("limit", (0, 1.0))
            if most and self.book.now - guard["begins"] >= most:
                guard["limit"] = 0, 1.0
                self.book.send(guard["symbol"], market, -guard["units"] * part)
                self._took(market, "time_limit")

    def order(self, symbol, amount, **words):
        return self._send(symbol, float(amount), words)

    def order_value(self, symbol, value, **words):
        return self._send(symbol, float(value) / self.book.last(self._market(symbol)), words)

    def order_target(self, symbol, amount, **words):
        have = self.get_position(symbol, words.get("position_side")).amount
        return self._send(symbol, float(amount) - have, words)

    def order_target_value(self, symbol, value, **words):
        return self.order_target(symbol, float(value) / self.book.last(self._market(symbol)), **words)

    def order_target_percent(self, symbol, percent, **words):
        return self.order_target_value(symbol, float(percent) * self.book.value(), **words)

    def set_default_protection(self, protection=None, **words):
        self.usual = {**(protection or {}), **{k: v for k, v in words.items() if k in KEYS}}

    def consume_last_exit_reason(self, symbol=None):
        return self.reasons.pop(symbol if symbol is not None else self.universe[0], None)

    def get_order_status(self, name, **_):
        o = self.sent.get(str(name))
        word = "unknown" if o is None else {"waiting": "open", "refused": "rejected"}.get(o.status, o.status)
        return {"status": word, "client_order_id": name, "filled_amount": abs(o.units) if word == "filled" else 0.0, "avg_price": o.filled if o is not None else None}

    def cancel_order(self, name, **_):
        if str(name) in self.sent:
            self.book.cancel(self.sent[str(name)])

    # --- the plan
    def _plan(self, kind):
        def keep(fn, day=1, time="", **words):
            if kind == "daily":
                day, time = 0, time or (day if isinstance(day, str) else "")
            day = words.get("weekday", words.get("monthday", day))
            hour = re.match(r"(\d{1,2}):(\d{2})", str(time))
            self.schedule.append((kind, int(day), (int(hour[1]) * 60 + int(hour[2])) * 60 if hour else 0, fn))
        return keep

    def due(self) -> list:
        """the planned functions whose time lies in the candle that begins now"""
        now, out = int(self.book.now), []
        for kind, day, at, fn in self.schedule:
            for k in range(self.driving // 86400 + 2):
                when = now - now % 86400 + k * 86400 + at
                if not now <= when < now + self.driving:
                    continue
                d = dt.datetime.fromtimestamp(when, dt.timezone.utc)
                last = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
                if kind == "daily" or kind == "weekly" and d.isoweekday() == day or kind == "monthly" and d.day == min(day, last.day):
                    out.append(fn)
        return out

    def is_trade(self):
        return any(self.feed(m).candles(self.driving).closed(self.book.now) for m in map(self.market_of, self.universe) if m)

    def names(self) -> dict:
        def not_here(what):
            def call(*_, **__):
                raise NotHere(what)
            return call
        words = ("get_history get_position get_positions order order_value order_target order_target_value order_target_percent set_default_protection consume_last_exit_reason "
                 "get_order_status cancel_order is_trade").split()
        return ({n: getattr(self, n) for n in words} | {f"run_{k}": self._plan(k) for k in ("daily", "weekly", "monthly")}
                | {n: not_here(n) for n in ("get_index_stocks", "get_universe_stocks", "factor", "get_fundamentals", "indicator")}
                | {"g": self.g, "log": lambda *_, **__: None, "np": np, "pd": pd})
