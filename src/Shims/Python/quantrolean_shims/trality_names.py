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
"""trality_names.py: the words of Trality's bots, a platform for coin bots in Python that closed in 2023

A bot is a file with initialize(state) and handlers under @schedule(interval=, symbol=, window_size=). A handler gets the state and the last
candles: of one symbol, or a dictionary by symbol where the schedule names a list. Written from what the bots do with the words; the platform's
pages are gone.
- [WINDOW] A handler sees window_size candles (500 unless it says so: the bots that want 200 say so, and one names 500 as the most), an indicator starts at the first of them and gives only the values it
  has; without any it is None. The indicators are those of tulipy, under the names of its lines ("dx" for adx, "bbands_upper" ...).
- [NO-FEE] An order costs nothing here, so subtract_order_fees() takes nothing off and a position is as large as the order that opened it.
- [DUST] What is worth less than ten units of the quote currency is no position for include_dust=False."""
from __future__ import annotations

import collections
import contextlib
import types

import numpy as np
import pandas as pd
from scipy.signal import lfilter

from quantrolean_shims import indicator_packages as tulip
from quantrolean_shims.bars import tf_seconds

DUST = 10.0
FIELDS = ("open", "high", "low", "close", "volume")
# method: (function, what it reads, its parameters with their defaults, its lines); without a function its name is the method's
SINGLE = {"ema": 20, "sma": 20, "wma": 20, "rsi": 14, "roc": 10, "mom": 10, "stddev": 20, "linreg": 20, "kama": 20, "stochrsi": 14, "dpo": 20}
BARS = {"atr": 14, "cci": 20, "willr": 14, "adx": 14, "dx": 14}


class Line(np.ndarray):
    """the values of one line, oldest first"""
    names: tuple = ()

    def __array_finalize__(self, other):
        self.names = getattr(other, "names", ())

    def __getitem__(self, key):
        return self if isinstance(key, str) else super().__getitem__(key)

    @property
    def last(self):
        return float(self[-1])

    def select(self, name=None):
        return np.asarray(self)

    def as_np(self):
        return np.atleast_2d(np.asarray(self))

    to_numpy = as_np

    def max(self, period=None, **more):
        return self._most(np.max, period, more)

    def min(self, period=None, **more):
        return self._most(np.min, period, more)

    def _most(self, how, period, more):
        """of all, or of the last period values at each"""
        x = np.asarray(self)
        if period is None:
            return how(x, **more)
        return line(self.names[0] if self.names else "", how(np.lib.stride_tricks.sliding_window_view(x, int(period)), axis=1)) if len(x) >= period else None

    def __getattr__(self, name):
        if name in SINGLE or name in ("macd", "bbands"):        # an indicator of an indicator
            return lambda *a, **k: study(name, {"close": np.asarray(self)}, a, k)
        raise AttributeError(name)


class Lines:
    """an indicator of several lines"""
    def __init__(self, lines: dict):
        self.lines = {k: line(k, v) for k, v in lines.items()}

    def __getitem__(self, key):
        return self.lines[key]

    def __getattr__(self, name):
        if name.startswith("__") or name == "lines" or name not in self.lines:
            raise AttributeError(name)
        return self.lines[name]

    def select(self, name):
        return np.asarray(self.lines[name])

    def as_np(self):
        return np.vstack([np.asarray(v) for v in self.lines.values()])

    to_numpy = as_np

    def __len__(self):
        return len(next(iter(self.lines.values())))

    @property
    def last(self):
        return {k: v.last for k, v in self.lines.items()}


def line(name, values) -> Line:
    out = np.array(values, dtype=float).view(Line)
    out.names = (name,)
    return out


def taken(args, kwargs, *given) -> list:
    """the parameters by place or by a name that holds one of the words: taken(a, k, ("short", 12), ("long", 26))"""
    out = []
    for i, (word, usual) in enumerate(given):
        named = next((v for k, v in kwargs.items() if word in k), None)
        out.append(args[i] if i < len(args) else usual if named is None else named)
    return out


def study(name, x: dict, args=(), kwargs=None):
    """[WINDOW] an indicator over the columns x, or None"""
    kwargs, c = kwargs or {}, x["close"]
    try:
        if name in SINGLE:
            got = {name: getattr(tulip, name)(c, taken(args, kwargs, ("period", SINGLE[name]))[0])}
        elif name in BARS:
            got = {"dx" if name in ("adx", "dx") else name: getattr(tulip, name)(x["high"], x["low"], c, taken(args, kwargs, ("period", BARS[name]))[0])}
        elif name == "bbands":
            low, mid, up = tulip.bbands(c, *taken(args, kwargs, ("period", 20), ("std", 2)))
            got = {"bbands_lower": low, "bbands_middle": mid, "bbands_upper": up}
        elif name == "macd":
            m, s, h = tulip.macd(c, *taken(args, kwargs, ("short", 12), ("long", 26), ("signal", 9)))
            got = {"macd": m, "macd_signal": s, "macd_histogram": h}
        elif name == "stoch":
            n, slow, d = (next((v for k, v in kwargs.items() if k.startswith(w)), u) for w, u in (("k_period", 14), ("k_slow", 3), ("d_", 3)))
            n, slow, d = taken(args, {}, ("", n), ("", slow), ("", d))
            k, dd = tulip.stoch(x["high"], x["low"], c, n, slow, d)
            got = {"stoch_k": k, "stoch_d": dd}
        elif name == "vwma":
            got = {name: tulip.vwma(c, x["volume"], taken(args, kwargs, ("period", 20))[0])}
        elif name == "tr":
            got = {name: tulip.tr(x["high"], x["low"], c)}
        elif name == "avgprice":
            got = {name: (x["open"] + x["high"] + x["low"] + c) / 4}
        elif name == "wad":
            before = np.r_[np.nan, c[:-1]]
            got = {name: np.cumsum(np.where(c > before, c - np.fmin(x["low"], before), np.where(c < before, c - np.fmax(x["high"], before), 0.0))[1:])}
        elif name == "mfi":
            n, p = int(taken(args, kwargs, ("period", 14))[0]), (x["high"] + x["low"] + c) / 3
            flow, way = (p * x["volume"])[1:], np.sign(np.diff(p))
            up, down = (np.convolve(np.where(way == s, flow, 0.0), np.ones(n), "valid") for s in (1, -1))
            got = {name: 100 * np.divide(up, up + down, out=np.zeros(len(up)), where=up + down > 0)}
        elif name == "fisher":
            n = int(taken(args, kwargs, ("period", 10))[0])
            got = _fisher((x["high"] + x["low"]) / 2, n)
        elif name == "cdlengulfing":
            o, a, b = x["open"], x["close"] - x["open"], None
            b = np.r_[0.0, a[:-1]]
            po, pc = np.r_[np.nan, o[:-1]], np.r_[np.nan, c[:-1]]
            got = {name: 100.0 * ((a > 0) & (b < 0) & (c >= po) & (o <= pc)) - 100.0 * ((a < 0) & (b > 0) & (c <= po) & (o >= pc))}
        else:
            raise AttributeError(name)
    except (ValueError, IndexError):
        return None
    if any(len(v) == 0 for v in got.values()):
        return None
    return line(*next(iter(got.items()))) if len(got) == 1 else Lines(got)


def _fisher(p, n) -> dict:
    if len(p) < n:
        return {"fisher": [], "fisher_signal": []}
    w = np.lib.stride_tricks.sliding_window_view(p, n)
    lo, hi = w.min(1), w.max(1)
    step = 0.66 * ((p[n - 1:] - lo) / np.where(hi > lo, hi - lo, 0.001) - 0.5)
    a = lfilter([1.0], [1.0, -0.67], step)
    if np.abs(a).max() > 0.999:         # it is held below one: value by value
        x, held = 0.0, []
        for s in step.tolist():
            x = min(max(s + 0.67 * x, -0.999), 0.999)
            held.append(x)
        a = np.array(held)
    f = lfilter([1.0], [1.0, -0.5], 0.5 * np.log((1 + a) / (1 - a)))
    return {"fisher": f, "fisher_signal": np.r_[0.0, f[:-1]]}


class Data:
    """the candles a handler sees of one symbol"""
    def __init__(self, symbol, candles, a, z):
        self.symbol, self._x = symbol, {k: getattr(candles, k[0])[a:z] for k in FIELDS}
        self._end = candles.end[a:z]

    times = property(lambda self: self._end * 1000)
    last_time = property(lambda self: int(self._end[-1]) * 1000)
    first_time = property(lambda self: int(self._end[0]) * 1000)
    price_last = property(lambda self: float(self._x["close"][-1]))

    def __len__(self):
        return len(self._end)

    def __getattr__(self, name):
        if name.startswith("__") or name == "_x":
            raise AttributeError(name)
        if name in FIELDS:
            return line(name, self._x[name])
        if name.endswith("_last") and name[:-5] in FIELDS:
            return float(self._x[name[:-5]][-1])
        return lambda *a, **k: study(name, self._x, a, k)

    def select(self, name):
        return self._x[name].copy()

    def __getitem__(self, name):
        return line(name, self._x[name])

    def as_np(self):
        return np.vstack([self._x[k] for k in FIELDS])

    to_numpy = as_np

    def to_pandas(self):
        return pd.DataFrame({k: v.copy() for k, v in self._x.items()})


class State(dict):
    """state.name and state["name"]; a name nobody has set is None"""
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self.get(name)

    __setattr__ = dict.__setitem__


class OrderStatus:
    Created, Pending, Filled, Canceled, Error, Rejected = "created", "pending", "filled", "canceled", "error", "rejected"


STATUS = {"waiting": OrderStatus.Pending, "filled": OrderStatus.Filled, "cancelled": OrderStatus.Canceled, "refused": OrderStatus.Rejected}


class Sent:
    """an order as the bot sees it"""
    def __init__(self, o):
        self._o = o
        self.id, self.symbol, self.quantity, self.created_time, self.fees = o.number, o.name, abs(o.units), int(o.made * 1000), 0.0
        self.stop_price, self.limit_price = (o.price if o.kind != "limit" else None), (o.price if o.kind == "limit" else None)
        self.side, self.type = 1 if o.units > 0 else -1, o.kind

    status = property(lambda self: STATUS[self._o.status])
    error = property(lambda self: self._o.why or None)
    executed_price = property(lambda self: self._o.filled)
    executed_quantity = property(lambda self: abs(self._o.units) if self._o.status == "filled" else 0.0)
    executed_time = property(lambda self: int(self._o.filled_at * 1000) if self._o.filled_at else None)

    def refresh(self):
        return self

    def is_filled(self):
        return self._o.status == "filled"

    def is_pending(self):
        return self._o.status == "waiting"

    def is_canceled(self):
        return self._o.status == "cancelled"

    def is_rejected(self):
        return self._o.status == "refused"

    is_error = is_rejected

    def cancel(self):
        self._o.book.cancel(self._o)


class Portfolio:
    """the account; its statistics are reckoned when they are asked for"""
    def __init__(self, platform):
        book = platform.book
        self._p, self.portfolio_value, self.excess_liquidity, self.excess_liquidity_quoted, self.start_portfolio = platform, book.value(), book.cash, book.cash, book.start
        self.pnl, self.number_of_offsetting_trades, self.balances = self.portfolio_value - book.start, len(platform.ended), []
        self.number_offset_trades = self.number_of_offsetting_trades

    cum_fee_quoted = 0.0
    open_positions = property(lambda self: self._p.query_open_positions())
    realized_pnl = property(lambda self: sum(p for p, _ in self._p.ended))
    unrealized_pnl = property(lambda self: self.pnl - self.realized_pnl)
    number_of_trades = property(lambda self: len(self._p.book.fills))
    number_of_winning_trades = property(lambda self: sum(p > 0 for p, _ in self._p.ended))
    number_of_losing_trades = property(lambda self: sum(p <= 0 for p, _ in self._p.ended))
    average_profit_per_winning_trade = property(lambda self: float(np.mean([p for p, _ in self._p.ended if p > 0] or [0.0])))
    average_loss_per_losing_trade = property(lambda self: float(np.mean([p for p, _ in self._p.ended if p <= 0] or [0.0])))
    average_return_per_trade = property(lambda self: float(np.mean([r for _, r in self._p.ended] or [0.0])))
    best_trade_return = property(lambda self: max((r for _, r in self._p.ended), default=0.0))
    worst_trade_return = property(lambda self: min((r for _, r in self._p.ended), default=0.0))


class Platform:
    """the words of a run"""
    def __init__(self, book, market_of, shown=None):
        self.book, self.market_of, self.plans, self.asked = book, market_of, [], collections.Counter()
        self.groups, self.group, self.fail = 0, None, False
        self.trips, self.ended, self.read = {}, [], 0

    def schedule(self, interval="1h", symbol=None, window_size=500, **_):
        def keep(fn):
            self.plans.append((fn, tf_seconds(interval), symbol, max(int(window_size), 1)))
            return fn
        return keep

    # --- positions
    def _trips(self, market) -> list:
        """the positions a market had: [first fill, last fill, units bought, money paid, money got, fills, units left, orders]"""
        for at, m, u, px, number in self.book.fills[self.read:]:
            out = self.trips.setdefault(m, [])
            if not out or out[-1][1]:
                out.append([at, None, 0.0, 0.0, 0.0, 0, 0.0, []])
            q = out[-1]
            if u > 0:
                q[2], q[3] = q[2] + u, q[3] + u * px
            else:
                q[4] -= u * px
            q[7].append(number)
            q[5], q[6] = q[5] + 1, q[6] + u
            if abs(q[6]) < 1e-9:
                q[1] = at
                self.ended.append((q[4] - q[3], (q[4] - q[3]) / q[3] if q[3] else 0.0))
        self.read = len(self.book.fills)
        return self.trips.get(market, [])

    def _position(self, symbol, market, number, q):
        price, paid = self.book.last(market), q[3] / q[2] if q[2] else 0.0
        return types.SimpleNamespace(
            id=f"{market}:{number}", symbol=symbol, exposure=q[6], position_value=q[6] * price, entry_price=paid, entry_time=int(q[0] * 1000), number_of_trades=q[5], order_ids=list(q[7]),
            exit_price=(q[4] / q[2] if q[1] and q[2] else None), exit_time=int(q[1] * 1000) if q[1] else None, cum_fee_quoted=0.0, fees=0.0,
            realized_pnl=q[4] - paid * (q[2] - q[6]), unrealized_pnl=q[6] * (price - paid))

    def query_open_position_by_symbol(self, symbol, include_dust=True):
        market = self.market_of(symbol)
        units = self.book.units.get(market, 0.0) if market else 0.0
        if not units or not include_dust and units * self.book.last(market) < DUST:
            return None
        trips = self._trips(market)
        return self._position(symbol, market, len(trips) - 1, trips[-1])

    def has_open_position(self, symbol, include_dust=True):
        return self.query_open_position_by_symbol(symbol, include_dust) is not None

    def query_position_by_id(self, ident):
        market, number = str(ident).split(":")
        return self._position(self.book.names.get(market, market), market, int(number), self._trips(market)[int(number)])

    def query_open_positions(self, include_dust=True):
        got = (self.query_open_position_by_symbol(self.book.names[m], include_dust) for m, u in self.book.units.items() if u)
        return [p for p in got if p is not None]

    # --- the account
    def query_portfolio(self):
        self._trips("")
        return Portfolio(self)

    def query_portfolio_value(self):
        return self.book.value()

    def query_portfolio_pnl(self):
        return self.book.value() - self.book.start

    def query_balance_free(self, asset):
        market = self.market_of(asset + "USDT") if not asset.upper().startswith(("USD", "BUSD", "EUR")) else None
        return self.book.units.get(market, 0.0) if market else self.book.cash

    query_balance_full = query_balance_free

    def query_balance(self, asset):
        free = self.query_balance_free(asset)
        return types.SimpleNamespace(asset=asset, free=free, locked=0.0, total=free)

    def query_balances(self):
        return [self.query_balance("USDT")]

    # --- orders
    def _send(self, symbol, units, kind="market", price=None, trail=None) -> Sent:
        market = self.market_of(symbol)
        if market is None:
            raise ValueError(f"no market {symbol}")
        o = self.book.send(symbol, market, units, kind, price, trail, self.group)
        o.book = self.book
        self.asked[kind] += 1
        if self.fail and o.status == "refused":
            raise RuntimeError(o.why)
        return Sent(o)

    def _price(self, symbol):
        return self.book.last(self.market_of(symbol) or symbol)

    def order_market_amount(self, symbol, amount, **_):
        return self._send(symbol, amount)

    def order_market_value(self, symbol, value, **_):
        return self._send(symbol, float(value) / self._price(symbol))

    def order_market_target(self, symbol, target_percent, **_):
        want = float(target_percent) * self.book.value() / self._price(symbol)
        return self._send(symbol, want - self.book.units.get(self.market_of(symbol), 0.0))

    adjust_position = order_market_target

    def close_position(self, symbol, **_):
        return self._send(symbol, -self.book.units.get(self.market_of(symbol), 0.0))

    def order_limit_amount(self, symbol, amount, limit_price, **_):
        return self._send(symbol, amount, "limit", limit_price)

    def order_limit_value(self, symbol, value, limit_price, **_):
        return self._send(symbol, float(value) / float(limit_price), "limit", limit_price)

    def order_iftouched_market_amount(self, symbol, amount, stop_price, **_):
        return self._send(symbol, amount, "touch", stop_price)

    def order_iftouched_market_value(self, symbol, value, stop_price, **_):
        return self._send(symbol, float(value) / float(stop_price), "touch", stop_price)

    def order_take_profit(self, symbol, amount, profit_percent, subtract_fees=False, **_):
        return self._send(symbol, -abs(float(amount)), "touch", self._price(symbol) * (1 + float(profit_percent)))

    def order_stop_loss(self, symbol, amount, stop_percent, subtract_fees=False, **_):
        return self._send(symbol, -abs(float(amount)), "touch", self._price(symbol) * (1 - float(stop_percent)))

    def order_trailing_iftouched_amount(self, symbol, amount, trailing_percent, stop_price, **_):
        return self._send(symbol, amount, "trail", stop_price, float(trailing_percent))

    def order_trailing_iftouched_value(self, symbol, value, trailing_percent, stop_price, **_):
        return self._send(symbol, float(value) / float(stop_price), "trail", stop_price, float(trailing_percent))

    def cancel_order(self, ident):
        self.book.cancel(self.book.orders[getattr(ident, "id", ident)])

    def query_order(self, ident):
        return Sent(self.book.orders[ident])

    def query_open_orders(self):
        return [Sent(o) for o in self.book.waiting]

    @contextlib.contextmanager
    def _together(self, *_, **__):
        self.groups += 1
        before, self.group = self.group, self.groups
        try:
            yield
        finally:
            self.group = before

    @contextlib.contextmanager
    def _strict(self, *_, **__):
        before, self.fail = self.fail, True
        try:
            yield
        finally:
            self.fail = before

    def names(self) -> dict:
        """what a bot finds without importing it"""
        nothing = lambda *a, **k: None  # noqa: E731
        plots = types.SimpleNamespace(group=lambda *a, **k: contextlib.nullcontext(), root=lambda *a, **k: contextlib.nullcontext())
        words = {k: getattr(self, k) for k in dir(self) if k.startswith(("query_", "order_")) or k in ("schedule", "close_position", "cancel_order", "adjust_position", "has_open_position")}
        return words | {"OrderStatus": OrderStatus, "OrderScope": types.SimpleNamespace(one_cancels_others=self._together, fail_on_error=self._strict), "PlotScope": plots,
                        "plot": nothing, "plot_line": nothing, "plot_histogram": nothing, "log": nothing, "subtract_order_fees": lambda amount: amount}


def modules() -> dict:
    """trality.indicator: the indicators as functions of plain arrays; an answer has a row for each line, a crossing is a 1 in a row"""
    whole, part = types.ModuleType("trality"), types.ModuleType("trality.indicator")
    whole.__path__, whole.indicator = [], part

    def of(name):
        def call(*args, **kwargs):
            rows = [np.asarray(x, float) for x in args if isinstance(x, (np.ndarray, list))]
            rows = [r for x in rows for r in np.atleast_2d(x)]
            args = [x for x in args if not isinstance(x, (np.ndarray, list))]
            x = {"close": rows[0]} if len(rows) == 1 else dict(zip(("high", "low", "close", "volume"), rows))
            got = study(name, x, args, kwargs)
            return None if got is None else got.as_np()
        return call

    for name in [*SINGLE, *BARS, "bbands", "macd", "stoch", "vwma", "tr", "mfi", "fisher"]:
        setattr(part, name, of(name))

    def crossing(up, down):
        def call(lines):
            above = np.sign(np.asarray(lines[0], float) - np.asarray(lines[1], float))
            before = np.r_[above[:1], above[:-1]]
            return np.atleast_2d(((above > 0) & (before <= 0) & up | (above < 0) & (before >= 0) & down).astype(float))
        return call

    part.crossover, part.crosses_over, part.crosses_under = crossing(True, True), crossing(True, False), crossing(False, True)
    return {"trality": whole, "trality.indicator": part}
