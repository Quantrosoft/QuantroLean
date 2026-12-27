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
"""The names of the investing algorithm framework that strategies use, written from its public guide on an engine of our own.

A strategy names its data sources, its schedule and its symbols. At the close of every bar its schedule falls on it is shown the bars closed
by then, as many as a source's warmup_window, and sends orders (run_strategy) or signals (generate_signals, generate_signal_series, the older
generate_buy_signals / generate_sell_signals, signal_cards); position_sizes, stop_losses, take_profits, scaling_rules and cooldowns do the rest.

[NEXT-OPEN] A signal and a market order fill at the open of the symbol's next bar. A limit order fills from the next bar on, at the open where
the bar opens better, else at its limit once the bar reaches it.
[SERIES-FIRST] A strategy that gives its signals as whole series is read once over all bars; where its last signals are others when the bars
after them are missing it is asked again bar by bar and named ("saw_ahead").
[GAP-FILL] A stop or a target fills at its price, or at the open where the bar opens beyond it; a bar that holds both ends at the stop, and a
trailing price follows the bars before. A trailing target becomes a trailing stop once the price has been there. A rule given to one trade
(add_stop_loss, add_take_profit) is that trade's alone, also when its order has not filled yet [ONE-TRADE].
[ONE-SIDE] Signals close before they open, and a side opens only when the other one is gone.
[NO-DEBT] A buy is cut to the money left, a sale to what is held. No fees are charged.
[WARM-UP] The first step is the one at which every source has the bars of its warmup_window; a source that only gets there in the last third of
the bars is not waited for.
[SERIES-FRAMES] Series are worked out on pandas frames, whatever the source asks for.
[ALL-BARS] The dates of a study do not cut the prices, its engines and its windows change nothing.
SOURCE[0](symbol, time frame) gives a frame of bars (date, open, high, low, close, volume); RUNS holds what ran."""
from __future__ import annotations

import dataclasses
import hashlib
import inspect
import itertools
import json
import math
import re
import sys
import types
from datetime import datetime, timezone
from enum import Enum

import numpy as np
import pandas as pd

from .quiet import Quiet

SOURCE = [None]
RUNS: list = []
APPS: list = []
MAX_RUNS = [4]
STOP_AT = [lambda: False]
COUNT = itertools.count(1)
UNITS = {"m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000, "Y": 31536000}
CUTS = (0.35, 0.6, 0.85, 0.97)      # where a strategy's series are asked again without the bars after


def seconds_of(time_frame, default=7200) -> int:
    m = re.match(r"\s*(\d+)\s*([a-zA-Z])", str(getattr(time_frame, "value", time_frame) or ""))
    return int(m[1]) * UNITS[m[2] if m[2] in "MY" and m[2] != "m" else m[2].lower()] if m and m[2].lower() in "mhdwy" else default


def base(symbol) -> str:
    return str(symbol).split("/")[0].upper()


# --- words
class TimeUnit(Enum):
    SECOND = "SECOND"
    MINUTE = "MINUTE"
    HOUR = "HOUR"
    DAY = "DAY"
    WEEK = "WEEK"

    @property
    def seconds(self):
        return {"SECOND": 1, "MINUTE": 60, "HOUR": 3600, "DAY": 86400, "WEEK": 604800}[self.value]


class _Word(Enum):
    """a word that may be written as a text"""
    @classmethod
    def _missing_(cls, value):
        return next((m for m in cls if str(value).upper() in (m.name, str(m.value).upper())), None)

    @classmethod
    def from_string(cls, value):
        return cls(value)


class DataType(_Word):
    OHLCV = "OHLCV"
    TICKER = "TICKER"
    ORDER_BOOK = "ORDER_BOOK"
    CUSTOM = "CUSTOM"


class OrderSide(_Word):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(_Word):
    LIMIT = "LIMIT"
    MARKET = "MARKET"


class SignalSide(_Word):
    OPEN_LONG = "open_long"
    CLOSE_LONG = "close_long"
    OPEN_SHORT = "open_short"
    CLOSE_SHORT = "close_short"
    SCALE_IN = "scale_in"
    SCALE_OUT = "scale_out"


class Operator(_Word):
    GT = ">"
    GTE = ">="
    LT = "<"
    LTE = "<="
    EQ = "=="
    NE = "!="
    CROSS_ABOVE = "cross_above"
    CROSS_BELOW = "cross_below"
    BETWEEN = "between"


@dataclasses.dataclass
class Schedule:
    interval: float = 1
    time_unit: TimeUnit = TimeUnit.HOUR

    @classmethod
    def every(cls, interval, time_unit=TimeUnit.HOUR, *args, **kwargs):
        return cls(interval, time_unit)

    @property
    def seconds(self):
        return float(self.interval) * self.time_unit.seconds


class DataSource:
    def __init__(self, identifier=None, data_type=DataType.OHLCV, symbol=None, market=None, time_frame=None, warmup_window=None, pandas=False, window_size=None, **more):
        self.data_type, self.symbol, self.market, self.time_frame = DataType(data_type), symbol, market, time_frame
        self.warmup_window, self.pandas = warmup_window or window_size, pandas
        self.identifier = identifier or f"{symbol}-{self.data_type.value.lower()}"
        self.__dict__.update(more)


class _Rule:
    """a rule about one symbol: what it was given, by name"""
    fields: tuple = ()
    given: dict = {}

    def __init__(self, *args, **kwargs):
        self.__dict__.update({**self.given, **dict(zip(self.fields, args)), **kwargs})

    def __repr__(self):
        return f"{type(self).__name__}({self.__dict__})"


class PositionSize(_Rule):
    fields, given = ("symbol", "percentage_of_portfolio", "fixed_amount"), {"symbol": None, "percentage_of_portfolio": None, "fixed_amount": None}


class StopLossRule(_Rule):
    fields, given = ("percentage_threshold", "sell_percentage", "symbol", "trailing"), {"symbol": None, "percentage_threshold": 5, "sell_percentage": 100, "trailing": False}


class TakeProfitRule(StopLossRule):
    pass


class ScalingRule(_Rule):
    fields, given = ("symbol", "max_entries", "scale_in_percentage", "scale_out_percentage", "cooldown_in_bars"), {"symbol": None, "max_entries": 1, "scale_in_percentage": 100, "scale_out_percentage": 50, "cooldown_in_bars": 0}


class CooldownRule(_Rule):
    fields, given = ("symbol", "trigger", "blocks", "bars"), {"symbol": None, "trigger": "any", "blocks": "any", "bars": 0}


class ExposureRule(_Rule):
    fields, given = ("max_portfolio_percentage",), {"max_portfolio_percentage": 100}


class ScheduledFunction(_Rule):
    fields, given = ("func", "schedule"), {"func": None, "schedule": None}


class Signal:
    def __init__(self, symbol=None, side=SignalSide.OPEN_LONG, source=None, strength=1.0, metadata=None, **more):
        self.symbol, self.side, self.source, self.strength, self.metadata = symbol, SignalSide(side), source, strength, dict(metadata or {})

    def with_decision_trace(self, trace):
        self.metadata["decision_trace"] = trace
        return self


class SignalSeries(Signal):
    def __init__(self, symbol=None, side=SignalSide.OPEN_LONG, series=None, source=None, **more):
        super().__init__(symbol, side, source, **{k: v for k, v in more.items() if k == "metadata"})
        self.series = series


def _said(column) -> pd.Series:
    return pd.Series(column).astype(object).where(pd.Series(column).notna(), False).astype(bool)


def signal_series_from_column(frame, column, *, side, symbol, source=None, strength_column=None, **more):
    return SignalSeries(symbol, side, _said(frame[column]), source)


def signals_from_column(frame, column, *, side, symbol, source=None, strength_column=None, **more):
    if len(frame) and bool(_said(frame[column]).iloc[-1]):
        yield Signal(symbol, side, source)


class DecisionTraceEntry(_Rule):
    fields = ("name", "value", "unit", "description", "group")


class DecisionTrace(_Rule):
    fields = ("entries", "summary")

    @classmethod
    def of(cls, *entries, summary=None):
        return cls(entries, summary)


# --- conditions and cards
class Expression:
    """a statement about the columns of a row and the row before it"""

    def said(self, now, before):
        raise NotImplementedError

    def evaluate(self, context) -> bool:
        return bool(self.said(context.values.__getitem__, (context.previous_values or {}).__getitem__))

    def evaluate_series(self, frame) -> pd.Series:
        return pd.Series(np.broadcast_to(self.said(frame.__getitem__, lambda c: frame[c].shift(1)), len(frame)), index=frame.index).astype(bool)


@dataclasses.dataclass(frozen=True)
class Condition:
    indicator: str
    operator: Operator
    value: object = None
    reference: str | None = None
    timeframe: str | None = None


@dataclasses.dataclass(frozen=True)
class ConditionExpression(Expression):
    condition: Condition

    def said(self, now, before):
        c = self.condition
        name, other = (f"{c.timeframe}:{n}" if c.timeframe and n else n for n in (c.indicator, c.reference))
        a, b, how = now(name), now(other) if other else c.value, Operator(c.operator)
        if how is Operator.BETWEEN:
            return (a >= b[0]) & (a <= b[1])
        if how in (Operator.CROSS_ABOVE, Operator.CROSS_BELOW):
            a0, b0 = before(name), before(other) if other else c.value
            return (a0 <= b0) & (a > b) if how is Operator.CROSS_ABOVE else (a0 >= b0) & (a < b)
        return {Operator.GT: lambda: a > b, Operator.GTE: lambda: a >= b, Operator.LT: lambda: a < b, Operator.LTE: lambda: a <= b, Operator.EQ: lambda: a == b, Operator.NE: lambda: a != b}[how]()


@dataclasses.dataclass(frozen=True)
class AllOf(Expression):
    expressions: tuple

    def said(self, now, before):
        return np.logical_and.reduce([np.asarray(e.said(now, before), bool) for e in self.expressions])


@dataclasses.dataclass(frozen=True)
class AnyOf(Expression):
    expressions: tuple

    def said(self, now, before):
        return np.logical_or.reduce([np.asarray(e.said(now, before), bool) for e in self.expressions])


@dataclasses.dataclass(frozen=True)
class AtLeast(Expression):
    count: int
    expressions: tuple

    def said(self, now, before):
        return np.sum([np.asarray(e.said(now, before), bool) for e in self.expressions], axis=0) >= self.count


@dataclasses.dataclass(frozen=True)
class Not(Expression):
    expression: Expression

    def said(self, now, before):
        return ~np.asarray(self.expression.said(now, before), bool)


def condition(indicator, operator, value=None, reference=None, timeframe=None):
    return ConditionExpression(Condition(indicator, operator, value, reference, timeframe))


@dataclasses.dataclass(frozen=True)
class EvaluationContext:
    values: dict
    previous_values: dict | None = None


@dataclasses.dataclass(frozen=True)
class ScoreRule:
    name: str
    expression: Expression
    points: float = 1


@dataclasses.dataclass(frozen=True)
class EvidenceGroup:
    name: str = ""
    rules: tuple = ()
    minimum_score: float = 0
    minimum_matches: int = 0

    def score(self, now, before):
        """(is the group's minimum met, its points)"""
        hit = [np.asarray(r.expression.said(now, before), bool) for r in self.rules]
        points, matches = sum(h * r.points for h, r in zip(hit, self.rules)), sum(h * 1 for h in hit)
        return (points >= (self.minimum_score or 0)) & (matches >= (self.minimum_matches or 0)), points


class PrimaryGroup(EvidenceGroup):
    pass


@dataclasses.dataclass(frozen=True)
class ConfluenceCard(Expression):
    name: str = ""
    primary: EvidenceGroup | None = None
    secondary: tuple = ()
    minimum_score: float = 0

    def said(self, now, before):
        met = [g.score(now, before) for g in (self.primary, *self.secondary) if g is not None]
        return np.logical_and.reduce([m for m, _ in met]) & (sum(p for _, p in met) >= self.minimum_score)

    def to_dict(self):
        return {"name": self.name, "minimum_score": self.minimum_score}


# --- screens over many symbols
class Factor:
    """a number for every symbol and bar, worked out from the bars up to it"""

    def __init__(self, work, said=False):
        self.work, self.said = work, said

    def of(self, panel: dict) -> pd.DataFrame:
        return self.work(panel)

    def _with(self, other, how, said=False):
        return Factor(lambda p: how(self.of(p), other.of(p) if isinstance(other, Factor) else other), said)

    def __add__(self, o): return self._with(o, lambda a, b: a + b)
    def __radd__(self, o): return self._with(o, lambda a, b: b + a)
    def __sub__(self, o): return self._with(o, lambda a, b: a - b)
    def __rsub__(self, o): return self._with(o, lambda a, b: b - a)
    def __mul__(self, o): return self._with(o, lambda a, b: a * b)
    def __rmul__(self, o): return self._with(o, lambda a, b: b * a)
    def __truediv__(self, o): return self._with(o, lambda a, b: a / b)
    def __neg__(self): return Factor(lambda p: -self.of(p))
    def __gt__(self, o): return self._with(o, lambda a, b: a > b, True)
    def __ge__(self, o): return self._with(o, lambda a, b: a >= b, True)
    def __lt__(self, o): return self._with(o, lambda a, b: a < b, True)
    def __le__(self, o): return self._with(o, lambda a, b: a <= b, True)
    def __and__(self, o): return self._with(o, lambda a, b: a.astype(bool) & b.astype(bool), True)
    def __or__(self, o): return self._with(o, lambda a, b: a.astype(bool) | b.astype(bool), True)
    def __invert__(self): return Factor(lambda p: ~self.of(p).astype(bool), True)

    def _seen(self, panel, mask):
        f = self.of(panel)
        return f if mask is None else f.where(mask.of(panel).astype(bool))

    def rank(self, mask=None, ascending=True, **more):
        """1 for the smallest value of a bar"""
        return Factor(lambda p: self._seen(p, mask).rank(axis=1, ascending=ascending))

    def top(self, n, mask=None):
        return Factor(lambda p: self._seen(p, mask).rank(axis=1, ascending=False, method="first") <= n, True)

    def bottom(self, n, mask=None):
        return Factor(lambda p: self._seen(p, mask).rank(axis=1, method="first") <= n, True)

    def demean(self, mask=None):
        return Factor(lambda p: self._seen(p, mask).pipe(lambda f: f.sub(f.mean(axis=1), axis=0)))

    def zscore(self, mask=None):
        return Factor(lambda p: self._seen(p, mask).pipe(lambda f: f.sub(f.mean(axis=1), axis=0).div(f.std(axis=1), axis=0)))


class Returns(Factor):
    def __init__(self, window=1, **more):
        super().__init__(lambda p: p["Close"] / p["Close"].shift(window) - 1.0)


class AverageDollarVolume(Factor):
    def __init__(self, window=30, **more):
        super().__init__(lambda p: (p["Close"] * p["Volume"]).rolling(window).mean())


class Volatility(Factor):
    def __init__(self, window=30, **more):
        super().__init__(lambda p: p["Close"].pct_change(fill_method=None).rolling(window).std())


class SMA(Factor):
    def __init__(self, window=30, **more):
        super().__init__(lambda p: p["Close"].rolling(window).mean())


class Pipeline:
    """a table a bar: a row for each symbol its universe holds, a column for each factor"""

    @classmethod
    def tables(cls, panel: dict) -> dict:
        found = {}
        for c in reversed(cls.__mro__):
            found.update({k: v for k, v in vars(c).items() if isinstance(v, Factor)})
        return {k: (v.said, v.of(panel)) for k, v in found.items()}


# --- the strategy
class TradingStrategy:
    algorithm_id = strategy_id = None
    time_unit = interval = schedule = market = trading_symbol = exposure_rule = conflict_policy = None
    symbols = data_sources = market_data_sources = position_sizes = stop_losses = take_profits = scaling_rules = cooldowns = pipelines = scheduled_functions = ()
    signal_cards: dict = {}
    metadata: dict = {}

    def __init__(self, algorithm_id=None, **given):
        for k, v in {"algorithm_id": algorithm_id, **given}.items():
            if v is not None:
                setattr(self, k, v)

    def set_parameters(self, parameters):
        self._parameters = dict(parameters)

    def get_parameters(self):
        return dict(getattr(self, "_parameters", {}))

    def run_strategy(self, context, data): ...
    def apply_strategy(self, algorithm, market_data): ...
    def generate_signals(self, context, data): return ()
    def generate_signal_series(self, data): return ()
    def generate_buy_signals(self, data): return {}
    def generate_sell_signals(self, data): return {}
    def generate_short_signals(self, data): return {}
    def generate_cover_signals(self, data): return {}
    def prepare_signal_data(self, data): return {}

    def _nothing(self, *args, **kwargs): ...
    record_decision_trace = add_trace = on_trade_opened = on_trade_closed = on_trade_updated = on_trade_created = on_trade_stop_loss_triggered = _nothing
    on_trade_trailing_stop_loss_triggered = on_trade_take_profit_triggered = on_order_filled = _nothing


Strategy = TradingStrategy


def own(strategy, name) -> bool:
    """does the strategy write this one itself"""
    return getattr(type(strategy), name, None) is not getattr(TradingStrategy, name, None)


class Bars:
    """a source's bars with the times they close at"""

    def __init__(self, frame, seconds: int):
        d = pd.DatetimeIndex(frame["date"])
        d = d.tz_localize("UTC") if d.tz is None else d.tz_convert("UTC")
        self.seconds, self.at = seconds, d.as_unit("s").asi8
        self.done = self.at + seconds
        self.o, self.h, self.l, self.c = (frame[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        self.pandas = pd.DataFrame({"Datetime": d, "Open": self.o, "High": self.h, "Low": self.l, "Close": self.c, "Volume": frame["volume"].to_numpy(float)}, index=pd.DatetimeIndex(d, name=None))
        self._polars = None

    def upto(self, now) -> int:
        return int(np.searchsorted(self.done, now, side="right"))

    def shown(self, first: int, last: int, pandas: bool):
        if pandas:
            return self.pandas.iloc[first:last].copy()
        if self._polars is None:
            import polars as pl
            f = self.pandas
            self._polars = pl.DataFrame({"Datetime": pl.Series(self.at * 1000).cast(pl.Datetime("ms", "UTC")), **{k: f[k].to_numpy() for k in f.columns[1:]}})
        return self._polars.slice(first, last - first)


class Trade:
    """one entry and what is left of it"""

    def __init__(self, symbol, amount, price, at, inside):
        self.symbol = self.target_symbol = symbol
        self.id = next(COUNT)
        self.amount = self.filled_amount = abs(amount)
        self.last_reported_price, self.orders, self.stop_losses, self.take_profits, self.metadata = price, [], [], [], {}
        self.is_short, self.open_price, self.opened_at, self.closed_at = amount < 0, price, at, None
        self.remaining, self.net_gain, self.status = abs(amount), 0.0, "OPEN"
        self.cost = abs(amount) * price
        self.best, self.inside, self.done, self.armed = price, inside, set(), set()

    available_amount = property(lambda self: self.remaining)
    high_water_mark = property(lambda self: self.best)
    net_gain_absolute = property(lambda self: self.net_gain + (self.last_reported_price - self.open_price) * self.remaining * (-1 if self.is_short else 1))

    def is_manual_stop_loss_trigger(self, current_price, prices, stop_loss_percentage):
        """is the price the given percentage below the highest one since the entry"""
        return current_price <= max([self.open_price, *prices]) * (1 - stop_loss_percentage / 100.0)

    def close(self, amount, price, at):
        self.net_gain += amount * (price - self.open_price) * (-1 if self.is_short else 1)
        self.remaining -= amount
        if self.remaining <= 1e-12:
            self.remaining, self.status, self.closed_at = 0.0, "CLOSED", at


class Order:
    def __init__(self, symbol, amount, limit=None, why="order", trade=None, reduce=False):
        self.target_symbol, self.quantity, self.price, self.why, self.trade, self.reduce = symbol, amount, limit, why, trade, reduce
        self.id, self.symbol, self.amount, self.status = next(COUNT), symbol, abs(amount), "OPEN"
        self.order_side, self.order_type = OrderSide.BUY if amount > 0 else OrderSide.SELL, OrderType.LIMIT if limit is not None else OrderType.MARKET

    def get_amount(self):
        return self.amount


class Position:
    def __init__(self, symbol, amount, cost):
        self.symbol, self.amount, self.cost = symbol, amount, cost

    def get_amount(self):
        return self.amount

    def get_cost(self):
        return self.cost

    def get_symbol(self):
        return self.symbol


class Context:
    """what a strategy may ask and order while it runs"""

    def __init__(self, run):
        self._run = run
        self.config, self.strategies = {}, [run.strategy]

    # what there is
    def get_unallocated(self, *args, **kwargs):
        return max(0.0, self._run.free())

    get_unallocated_size = get_trading_symbol_amount = get_unallocated

    def get_net_size(self, *args, **kwargs):
        return self._run.worth()

    get_total_size = get_portfolio_value = get_net_size

    def get_portfolio(self, *args, **kwargs):
        return types.SimpleNamespace(get_unallocated=self.get_unallocated, get_net_size=self.get_net_size, unallocated=self.get_unallocated(), net_size=self._run.worth(), trading_symbol="USD")

    def get_position(self, symbol, *args, **kwargs):
        q = self._run.held.get(base(symbol), 0.0)
        return Position(base(symbol), q, sum(t.remaining * t.open_price for t in self._run.trades if t.symbol == base(symbol) and t.remaining)) if q else None

    def get_positions(self, *args, **kwargs):
        return [self.get_position(k) for k, q in self._run.held.items() if q]

    def has_position(self, symbol, *args, **kwargs):
        return bool(self._run.held.get(base(symbol), 0.0))

    position_exists = has_position

    def get_position_percentage_of_portfolio(self, symbol, *args, **kwargs):
        return 100.0 * self._run.held.get(base(symbol), 0.0) * self.get_latest_price(symbol) / (self._run.worth() or 1.0)

    def get_latest_price(self, symbol, *args, **kwargs):
        return self._run.last.get(base(symbol), float("nan"))

    def get_open_orders(self, target_symbol=None, *args, **kwargs):
        return [o for o in self._run.orders if target_symbol is None or o.target_symbol == base(target_symbol)]

    get_pending_orders = get_open_orders

    def has_open_orders(self, target_symbol=None, *args, **kwargs):
        return bool(self.get_open_orders(target_symbol))

    def has_open_buy_orders(self, target_symbol=None, *args, **kwargs):
        return any(o.quantity > 0 for o in self.get_open_orders(target_symbol))

    def has_open_sell_orders(self, target_symbol=None, *args, **kwargs):
        return any(o.quantity < 0 for o in self.get_open_orders(target_symbol))

    def get_trades(self, target_symbol=None, *args, **kwargs):
        return [t for t in self._run.trades if target_symbol is None or t.symbol == base(target_symbol)]

    def get_open_trades(self, target_symbol=None, *args, **kwargs):
        return [t for t in self.get_trades(target_symbol) if t.status == "OPEN"]

    def get_trade(self, order_id=None, target_symbol=None, *args, **kwargs):
        """the trade an order opened; the order itself until it has filled"""
        if order_id is None:
            return next(reversed(self.get_trades(target_symbol)), None)
        return next((x for x in [*reversed(self._run.trades), *self._run.orders] if order_id in (x.id, getattr(getattr(x, "order", None), "id", None))), None)

    def get_order(self, order_id=None, *args, **kwargs):
        return next((x for x in [*self._run.orders, *(t.order for t in reversed(self._run.trades))] if x is not None and x.id == order_id), None)

    def get_closed_trades(self, target_symbol=None, *args, **kwargs):
        return [t for t in self.get_trades(target_symbol) if t.status == "CLOSED"]

    # what to do
    def create_order(self, target_symbol, order_side=OrderSide.BUY, order_type=OrderType.LIMIT, amount=None, price=None, percentage_of_portfolio=None, percentage_of_position=None, percentage=None, amount_trading_symbol=None,
                     precision=None, **more):
        run, name, side = self._run, base(target_symbol), OrderSide(order_side)
        at = float(price) if price is not None else run.last.get(name, float("nan"))
        if percentage_of_portfolio is not None:
            amount = min(run.worth() * percentage_of_portfolio / 100.0, max(0.0, run.free())) / at
        elif percentage_of_position is not None:
            amount = abs(run.held.get(name, 0.0)) * percentage_of_position / 100.0
        elif percentage is not None:
            amount = max(0.0, run.free()) * percentage / 100.0 / at
        elif amount_trading_symbol is not None:
            amount = amount_trading_symbol / at
        amount = float(amount or 0.0)
        if precision is not None:
            amount = math.floor(amount * 10 ** precision + 1e-9) / 10 ** precision
        if side is OrderSide.SELL:      # [NO-DEBT]
            amount = min(amount, run.held.get(name, 0.0) + sum(o.quantity for o in run.orders if o.target_symbol == name and o.quantity < 0))
        if not amount > 1e-12 or name not in run.series:
            return None
        return run.send(Order(name, amount if side is OrderSide.BUY else -amount, None if OrderType(order_type) is OrderType.MARKET else at))

    def create_limit_order(self, target_symbol, price=None, order_side=OrderSide.BUY, amount=None, **more):
        return self.create_order(target_symbol, order_side, OrderType.LIMIT, amount, price, **more)

    def create_market_order(self, target_symbol, order_side=OrderSide.BUY, amount=None, **more):
        return self.create_order(target_symbol, order_side, OrderType.MARKET, amount, **more)

    def close_position(self, symbol, *args, **kwargs):
        run, name = self._run, base(getattr(symbol, "symbol", symbol))
        for o in self.get_open_orders(name):
            run.orders.remove(o)
        if run.held.get(name):
            return run.send(Order(name, -run.held[name], why="close", reduce=True))

    def close_trade(self, trade, *args, **kwargs):
        if trade.remaining:
            return self._run.send(Order(trade.symbol, trade.remaining * (1 if trade.is_short else -1), why="close", trade=trade, reduce=True))

    def cancel_order(self, order, *args, **kwargs):
        if order in self._run.orders:
            self._run.orders.remove(order)

    def add_stop_loss(self, trade, percentage=5, trade_risk_type="fixed", sell_percentage=100, **more):
        self._run.stops.append(StopLossRule(of=trade, symbol=trade.symbol, percentage_threshold=percentage, sell_percentage=sell_percentage, trailing="trail" in str(trade_risk_type).lower()))

    def add_take_profit(self, trade, percentage=5, trade_risk_type="fixed", sell_percentage=100, **more):
        self._run.goals.append(TakeProfitRule(of=trade, symbol=trade.symbol, percentage_threshold=percentage, sell_percentage=sell_percentage, trailing="trail" in str(trade_risk_type).lower()))

    def log(self, *args, **kwargs): ...
    record = set_signal = log


Algorithm = Context


class _Data(dict):
    """the sources' data by name; a name without a source is taken for bars of the strategy's first symbol [NO-SOURCE]"""
    run = None

    def __missing__(self, key):
        if self.run is None or not isinstance(key, str) or not re.search(r"(?i)indicator|ohlcv|bars|candles|data", key):
            raise KeyError(key)
        name = next((k for k in self.run.series if k in key.upper()), next(iter(self.run.series)))
        s = self.run.series[name]
        k = s.upto(self.now)
        f = s.shown(max(0, k - self.window), k, True)
        return f if "ohlcv" in key.lower() else f.rename(columns=str.lower)


class Run:
    """one strategy over all bars"""

    def __init__(self, strategy, cash=1000.0):
        self.strategy, self.first_cash, self.cash = strategy, float(cash), float(cash)
        self.held, self.last, self.trades, self.orders, self.fills, self.asked = {}, {}, [], [], [], {}
        self.stamps, self.values_, self.worst, self.saw_ahead, self.finished = [], [], [], [], False
        s = strategy
        self.sources = [d if isinstance(d, DataSource) else self._read(d) for d in [*(s.data_sources or ()), *(s.market_data_sources or ())]]
        plan = s.schedule if isinstance(s.schedule, Schedule) else Schedule(s.interval or 1, s.time_unit) if isinstance(s.time_unit, TimeUnit) else None
        frames = [seconds_of(d.time_frame) for d in self.sources if d.data_type is DataType.OHLCV]
        self.every = plan.seconds if plan else min(frames, default=7200)
        self.step = min(frames, default=max(3600, int(self.every)))
        words = {60: "1m", 300: "5m", 900: "15m", 1800: "30m", 3600: "1h", 7200: "2h", 14400: "4h", 86400: "1d", 604800: "1w"}
        self.time_frame = words.get(self.step) or f"{self.step // 60}m"
        self.bars: dict = {}
        self.series: dict = {}
        for d in self.sources:
            if d.symbol and d.data_type is not DataType.CUSTOM:
                self._bars(d.symbol, d.time_frame if d.data_type is DataType.OHLCV else self.time_frame)
        for name in [*(s.symbols or ()), *(d.symbol for d in self.sources if d.symbol)]:
            key = base(name)
            if key not in self.series:
                have = sorted((b.seconds, str(sym), tf) for (sym, tf), b in self.bars.items() if base(sym) == key)
                self.series[key] = self.bars[have[0][1:]] if have else self._bars(name if "/" in str(name) else f"{name}/USD", self.time_frame)
        self.stops, self.goals = list(s.stop_losses or ()), list(s.take_profits or ())
        self.context, self.since, self.screens = Context(self), {}, {}

    def _read(self, d):
        """[NO-SOURCE] a source that is only a name: "BTC/EUR-ohlcv" """
        name = str(getattr(d, "identifier", None) or d)
        found = re.search(r"[A-Z0-9]{2,}/[A-Z]{3,4}", str(getattr(d, "symbol", None) or name))
        s = self.strategy
        plan = s.schedule if isinstance(s.schedule, Schedule) else Schedule(s.interval or 1, s.time_unit) if isinstance(s.time_unit, TimeUnit) else None
        tf = getattr(d, "time_frame", None) or (f"{max(1, int(plan.seconds // 3600))}h" if plan else "2h")
        return DataSource(name, "TICKER" if "ticker" in name.lower() else "OHLCV", found[0] if found else next(iter(s.symbols or ()), "BTC/USD"), time_frame=tf, warmup_window=getattr(d, "window_size", None) or 200, pandas=True)

    def _bars(self, symbol, time_frame):
        key = (str(symbol), str(getattr(time_frame, "value", time_frame) or self.time_frame))
        if key not in self.bars:
            self.bars[key] = Bars(SOURCE[0](*key), seconds_of(key[1]))
        return self.bars[key]

    # --- money
    def worth(self):
        return self.cash + sum(q * self.last[k] for k, q in self.held.items() if q)

    def free(self):
        """the money no order and no short has claimed"""
        shorts = sum(2 * t.remaining * t.open_price for t in self.trades if t.is_short and t.remaining)
        return self.cash - shorts - sum(o.quantity * (o.price or self.last.get(o.target_symbol, 0.0)) for o in self.orders if o.quantity > 0 and not o.reduce)

    def send(self, order):
        self.orders.append(order)
        return order

    def fill(self, name, amount, price, at, why, inside=False, trade=None, order=None):
        """bookings of one fill; an amount against what is held closes the oldest entries first"""
        when, left = datetime.fromtimestamp(at, timezone.utc), abs(amount)
        self.fills.append((name, at, amount, price))
        self.asked[why] = self.asked.get(why, 0) + 1
        self.cash -= amount * price
        self.held[name] = self.held.get(name, 0.0) + amount
        if abs(self.held[name]) < 1e-12:
            self.held[name] = 0.0
        self.last.setdefault(name, price)
        for t in ([trade] if trade else []) + [t for t in self.trades if t.symbol == name and t.remaining and t is not trade]:
            if left > 1e-12 and t.remaining and t.is_short == (amount > 0):
                part = min(left, t.remaining)
                t.close(part, price, when)
                left -= part
                if t.status == "CLOSED":
                    self.strategy.on_trade_closed(self.context, t)
        if left > 1e-12:
            t = Trade(name, math.copysign(left, amount), price, when, inside)
            t.order, t.orders = order, [order]
            self.trades.append(t)
            self.strategy.on_trade_opened(self.context, t)
        self.since[("buy" if amount > 0 else "sell", name)] = self.since[("buy" if amount > 0 else "sell", None)] = self.count

    # --- a bar
    def bar(self, name, s, i):
        """what waits for the bar and what its prices set off"""
        at, o, h, lo = int(s.at[i]), s.o[i], s.h[i], s.l[i]
        for order in sorted((x for x in self.orders if x.target_symbol == name), key=lambda x: x.quantity > 0):
            q, limit = order.quantity, order.price
            if limit is None or (o <= limit if q > 0 else o >= limit):
                px = o
            elif lo <= limit if q > 0 else h >= limit:
                px = limit
            else:
                continue
            self.orders.remove(order)
            order.status = "CLOSED"
            have = self.held.get(name, 0.0)
            if order.reduce:
                q = math.copysign(min(abs(q), abs(have)), q) if have * q < 0 else 0.0
            elif q > 0:
                q = min(q, max(0.0, self.free()) / px)     # [NO-DEBT]
            elif order.why != "short":
                q = -min(-q, max(0.0, have))
            else:
                q = -min(-q, max(0.0, self.free()) / px)
            if abs(q) > 1e-12:
                self.fill(name, q, px, at, order.why, px != o, order.trade, order)
        for t in [t for t in self.trades if t.symbol == name and t.remaining]:
            side = -1 if t.is_short else 1
            for rules, goal in ((self.stops, False), (self.goals, True)):
                for r in rules:
                    if t.remaining <= 0 or id(r) in t.done or r.symbol and base(r.symbol) != name or getattr(r, "of", None) not in (None, t, t.order):
                        continue
                    share, first = float(r.percentage_threshold) / 100.0, t.opened_at.timestamp() == at
                    if goal and (not r.trailing or id(r) not in t.armed):
                        level = t.open_price * (1 + side * share)
                        if first and t.inside or (h < level if side > 0 else lo > level):
                            continue
                        if r.trailing:
                            t.armed.add(id(r))
                            continue
                        px = level if first or (o < level if side > 0 else o > level) else o
                    else:
                        level = (t.best if r.trailing or goal else t.open_price) * (1 - side * share)
                        if lo > level if side > 0 else h < level:
                            continue
                        px = level if first or (o > level if side > 0 else o < level) else o
                    t.done.add(id(r))
                    amount = min(t.remaining, t.amount * float(r.sell_percentage or 100) / 100.0)
                    self.fill(name, -side * amount, px, at, "target" if goal else "stop", trade=t)
                    hook = "on_trade_take_profit_triggered" if goal else "on_trade_trailing_stop_loss_triggered" if r.trailing else "on_trade_stop_loss_triggered"
                    getattr(self.strategy, hook)(self.context, t)
            if not t.remaining:
                self.stops, self.goals = ([r for r in rules if getattr(r, "of", None) is None or r.of not in (t, t.order)] for rules in (self.stops, self.goals))
            t.best, t.inside, t.last_reported_price = max(t.best, h) if side > 0 else min(t.best, lo), False, s.c[i]
        self.last[name] = s.c[i]

    # --- what the strategy is shown
    def data(self, now, whole=False, series=False):
        out, series = _Data(), series or whole
        out.run, out.now, out.window = self, now, 10 ** 9 if whole else 200
        for d in self.sources:
            if d.data_type is DataType.OHLCV:
                s = self._bars(d.symbol, d.time_frame)
                k = s.upto(now)
                out[d.identifier] = s.shown(0 if whole else max(0, k - int(d.warmup_window or 200)), k, d.pandas or series)
            elif d.data_type is DataType.TICKER:
                px = self.last.get(base(d.symbol), float("nan"))
                out[d.identifier] = {"symbol": d.symbol, "bid": px, "ask": px, "last": px, "price": px, "datetime": datetime.fromtimestamp(now, timezone.utc)}
        for p in self.strategy.pipelines or ():
            out[p.__name__] = self.screen(p, now)
        return out

    def screen(self, pipeline, now):
        import polars as pl
        if pipeline not in self.screens:
            own_, frames = [d for d in self.sources if d.data_type is DataType.OHLCV], {}
            for d in own_:
                frames.setdefault(d.symbol, self._bars(d.symbol, d.time_frame))
            step = max((b.seconds for b in frames.values()), default=86400)
            panel = {c: pd.DataFrame({k: b.pandas[c] for k, b in frames.items()}) for c in ("Close", "Volume")}
            self.screens[pipeline] = (panel["Close"].index.as_unit("s").asi8 + step, list(frames), {k: (said, f.to_numpy()) for k, (said, f) in pipeline.tables(panel).items()})
        done, names, tables = self.screens[pipeline]
        i = int(np.searchsorted(done, now, side="right")) - 1
        rows = {"symbol": names} if i >= 0 else {"symbol": []}
        keep = np.ones(len(rows["symbol"]), bool)
        for k, (said, f) in tables.items():
            v = f[i] if i >= 0 else f[:0].ravel()
            rows[k] = v.astype(bool) if said else v.astype(float)
            keep &= v.astype(bool) if said else ~np.isnan(v.astype(float))
        return pl.DataFrame({k: [x for x, y in zip(np.asarray(v).tolist(), keep) if y] for k, v in rows.items()}, schema={k: pl.String if k == "symbol" else pl.Boolean if tables[k][0] else pl.Float64 for k in rows})

    # --- signals
    def told(self, data) -> list:
        """the strategy's signals as series"""
        s = self.strategy
        if own(s, "generate_signal_series"):
            made = s.generate_signal_series(data)
            return [x for x in (made.values() if isinstance(made, dict) else made or ()) if isinstance(x, SignalSeries)]
        if s.signal_cards:
            out = []
            for name, frame in (s.prepare_signal_data(data) or {}).items():
                cards = s.signal_cards.get(name) if isinstance(s.signal_cards.get(name), dict) else s.signal_cards
                out += [SignalSeries(name, side, card.evaluate_series(frame)) for side, card in cards.items() if isinstance(card, Expression)]
            return out
        pairs = (("generate_buy_signals", SignalSide.OPEN_LONG), ("generate_sell_signals", SignalSide.CLOSE_LONG), ("generate_short_signals", SignalSide.OPEN_SHORT), ("generate_cover_signals", SignalSide.CLOSE_SHORT))
        return [SignalSeries(k, side, v) for m, side in pairs if own(s, m) for k, v in (getattr(s, m)(data) or {}).items()]

    def spread(self, said, nows):
        """(symbol, side) -> is it said at each of these times, from the last bar closed by then"""
        out = {}
        for x in said:
            v = _said(x.series).to_numpy()
            at = pd.DatetimeIndex(x.series.index).as_unit("s").asi8 if isinstance(getattr(x.series, "index", None), pd.DatetimeIndex) else None
            like = next((b for b in self.bars.values() if len(b.at) >= len(v) and len(v) and (at is None or b.at[0] == at[0] and b.at[len(v) - 1] == at[-1])), None)
            done = like.done[:len(v)] if like is not None else at + self.step
            i = np.searchsorted(done, nows, side="right") - 1
            key = (base(x.symbol), x.side)
            out[key] = out.get(key, False) | np.where(i >= 0, v[np.maximum(i, 0)] if len(v) else False, False)
        return out

    def ahead(self, whole, nows) -> bool:
        """[SERIES-FIRST] do the last signals of shorter bars differ from the whole's"""
        for cut in CUTS:
            i = int(len(nows) * cut)
            part = self.spread(self.told(self.data(nows[i], True)), nows[max(0, i - 2):i + 1])
            if any(not np.array_equal(np.asarray(part.get(k, np.zeros(1, bool))), v[max(0, i - 2):i + 1]) for k, v in whole.items() if k in part):
                return True
        return False

    def blocked(self, what, name) -> bool:
        for r in self.strategy.cooldowns or ():
            if r.symbol and base(r.symbol) != name or str(r.blocks) not in ("any", what):
                continue
            last = max((self.since.get((w, base(r.symbol) if r.symbol else None), -10 ** 9) for w in (("buy", "sell") if r.trigger == "any" else (str(r.trigger),))), default=-10 ** 9)
            if self.count - last < int(r.bars or 0):
                return True
        return False

    def act(self, signals):
        """orders for the signals of one bar"""
        s, seen = self.strategy, set()
        for side, name in sorted(((x.side, base(x.symbol)) for x in signals), key=lambda q: q[0].name.startswith(("OPEN", "SCALE_IN"))):        # [ONE-SIDE]
            if (side, name) in seen or name not in self.series:
                continue
            seen.add((side, name))
            have, waits = self.held.get(name, 0.0), [o for o in self.orders if o.target_symbol == name]
            rule = next((r for r in s.scaling_rules or () if not r.symbol or base(r.symbol) == name), None)
            if side in (SignalSide.CLOSE_LONG, SignalSide.CLOSE_SHORT, SignalSide.SCALE_OUT):
                if have * (-1 if side is SignalSide.CLOSE_SHORT else 1) > 0 and not any(o.reduce for o in waits) and not self.blocked("sell", name):
                    self.send(Order(name, -have * (float(rule.scale_out_percentage) / 100.0 if side is SignalSide.SCALE_OUT and rule else 1.0), why="signal", reduce=True))
                continue
            way = -1 if side is SignalSide.OPEN_SHORT or side is SignalSide.SCALE_IN and have < 0 else 1
            if any(not o.reduce for o in waits) or have * way < 0 and not any(o.reduce for o in waits) or have and any(o.reduce for o in waits) and have * way > 0 or self.blocked("buy", name):
                continue
            size = next((p for p in s.position_sizes or () if not p.symbol or base(p.symbol) == name), None)
            money = float(size.fixed_amount) if size is not None and size.fixed_amount else self.worth() * (float(size.percentage_of_portfolio or 0.0) if size is not None else 100.0 / max(1, len(self.series))) / 100.0
            if have * way > 0 and not (side is SignalSide.SCALE_IN and rule is None):
                entries = [t for t in self.trades if t.symbol == name and t.remaining]
                if rule is None or len(entries) >= int(rule.max_entries or 1) or self.count - self.since.get(("buy" if way > 0 else "sell", name), -10 ** 9) < int(rule.cooldown_in_bars or 0):
                    continue
                more = rule.scale_in_percentage
                money *= float(more[min(len(entries), len(more)) - 1] if isinstance(more, (list, tuple)) else more) / 100.0
            if s.exposure_rule is not None:
                out = sum(abs(q) * self.last[k] for k, q in self.held.items() if q)
                money = min(money, self.worth() * float(s.exposure_rule.max_portfolio_percentage) / 100.0 - out)
            if money > 0 and self.last.get(name, 0.0) > 0:
                self.send(Order(name, way * money / self.last[name], why="signal" if way > 0 else "short"))

    # --- all of it
    def go(self):
        s, names = self.strategy, list(self.series)
        if not names:
            return self
        self.count = 0
        stamps = np.unique(np.concatenate([self.series[k].at for k in names]))
        ends = stamps + self.step
        due = np.r_[True, np.floor(ends[1:] / self.every) > np.floor(ends[:-1] / self.every)] if self.every > self.step else np.ones(len(ends), bool)
        at = {k: dict(zip(self.series[k].at.tolist(), range(len(self.series[k].at)))) for k in names}
        mode = "run" if own(s, "run_strategy") else "old" if own(s, "apply_strategy") else "series" if own(s, "generate_signal_series") or s.signal_cards or own(s, "generate_buy_signals") else "signals"
        plan = None
        if mode == "series":
            plan = self.spread(self.told(self.data(ends[-1], True)), ends)
            if self.ahead(plan, ends):
                self.saw_ahead.append(type(s).__name__)
                plan = None
        ready = sorted(b.done[min(int(d.warmup_window or 1), len(b.done)) - 1] for d in self.sources if d.data_type is DataType.OHLCV for b in [self._bars(d.symbol, d.time_frame)] if len(b.done))      # [WARM-UP]
        start = max((x for x in ready if x <= ends[int(0.7 * (len(ends) - 1))]), default=0)
        if not hasattr(s, "context"):
            s.context = s.algorithm = self.context
        for i, stamp in enumerate(stamps.tolist()):
            low = 0.0
            for k in names:
                j = at[k].get(stamp)
                if j is not None:
                    self.bar(k, self.series[k], j)
                q = self.held.get(k, 0.0)
                if q:
                    low += q * ((self.series[k].l if q > 0 else self.series[k].h)[j] if j is not None else self.last[k])
            self.stamps.append(stamp)
            self.values_.append(self.worth())
            self.worst.append(min(self.cash + low, self.values_[-1]))
            if not due[i] or i == len(stamps) - 1 or ends[i] < start:
                continue
            self.count += 1
            now = int(ends[i])
            if plan is not None:
                self.act([Signal(k, side) for (k, side), v in plan.items() if v[i]])
            else:
                data = self.data(now, series=mode == "series")
                if mode == "run":
                    s.run_strategy(self.context, data)
                elif mode == "old":
                    s.apply_strategy(self.context, data)
                elif mode == "series":
                    said = self.spread(self.told(data), np.array([now]))
                    self.act([Signal(k, side) for (k, side), v in said.items() if v[0]])
                else:
                    self.act([x for x in s.generate_signals(self.context, data) or () if isinstance(x, Signal)])
            if i % 64 == 0 and STOP_AT[0]():
                return self
        self.finished = True
        return self


# --- the application
class _Results(Quiet):
    """what a backtest gives back: numbers nobody works out here"""

    def __init__(self):
        super().__init__("backtest")

    def iter_backtests(self, *args, **kwargs):
        return iter([Quiet("backtest")])

    __next__ = None


class App:
    def __init__(self, name=None, config=None, *args, **kwargs):
        self.name, self.config, self.strategies, self.markets, self.context = name, dict(config or {}), [], [], Quiet("context")
        APPS.append(self)

    def add_strategy(self, strategy, *args, **kwargs):
        if isinstance(strategy, (list, tuple)):
            return [self.add_strategy(x) for x in strategy]
        self.strategies.append(strategy)
        return strategy

    add_algorithm = register_algorithm = add_strategy

    def add_strategies(self, strategies, *args, **kwargs):
        return self.add_strategy(list(strategies))

    def strategy(self, function=None, **given):
        """@app.strategy(time_unit=..., interval=..., data_sources=[...])"""
        def take(fn):
            self.strategies.append(type(fn.__name__, (TradingStrategy,), {"run_strategy": lambda s, context, data: fn(context, data), "__module__": fn.__module__})(**given))
            return fn
        return take(function) if callable(function) else take

    def add_market(self, market=None, trading_symbol=None, initial_balance=None, **more):
        self.markets.append(types.SimpleNamespace(market=market, trading_symbol=trading_symbol, initial_balance=initial_balance, **more))

    def add_portfolio_configuration(self, configuration):
        self.markets.append(configuration)

    def cash(self, study=None, more=None):
        found = [getattr(x, k, None) for x, k in ((study, "initial_capital"), (getattr(study, "universe", None), "initial_capital"), *((m, "initial_balance") for m in self.markets)) if x is not None]
        return next((float(x) for x in ((more or {}).get("initial_amount"), *found) if isinstance(x, (int, float)) and x > 0), 1000.0)

    def run_backtest(self, *args, strategy=None, strategies=None, algorithm=None, study=None, **more):
        todo = [x for x in (strategies or ([strategy] if strategy is not None else None) or getattr(algorithm, "strategies", None) or [a for a in args if isinstance(a, TradingStrategy)] or self.strategies)]
        for x in todo:
            if len(RUNS) >= MAX_RUNS[0] or STOP_AT[0]():
                break
            RUNS.append(Run(x() if isinstance(x, type) else x, self.cash(study, more)))
            RUNS[-1].go()
        return _Results()

    run_backtests = run_vector_backtest = run_vector_backtests = run = run_backtest

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(f"app.{name}")


def create_app(*args, **kwargs):
    return App(*args, **kwargs)


class _Lenient(type):
    """a class whose words are their own names: BacktestEngine.VECTOR"""
    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return name if name.isupper() else lambda *args, **kwargs: cls(**kwargs)


class _Record(metaclass=_Lenient):
    """what a study, a window or a provider was given, by name"""

    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Quiet(f"{type(self).__name__}.{name}")


def generate_algorithm_id(params=None, **more):
    return hashlib.sha256(json.dumps(params or more, sort_keys=True, default=str).encode()).hexdigest()[:8]


class _Module(types.ModuleType):
    """a name the guide has and this file does not is a record"""
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in ("DEFAULT_LOGGING_CONFIG", "DEFAULT_LOGGING"):
            value = {"version": 1}
        elif name.isupper():
            value = name
        elif name.islower():
            value = (lambda *args, **kwargs: []) if name.startswith(("generate_", "create_", "get_", "load_")) else Quiet(name)
        else:
            value = _Lenient(name, (_Record,), {"__module__": self.__name__})
        setattr(self, name, value)
        return value


def modules() -> dict:
    own_ = {k: v for k, v in globals().items() if not k.startswith("_") and (inspect.isclass(v) or inspect.isfunction(v)) and v.__module__ == __name__ and k not in ("Run", "Bars", "modules", "install", "base", "own", "seconds_of")}
    own_["Algorithm"] = Context
    out, root = {}, "investing_algorithm_framework"
    for path in ("", "domain", "domain.models", "domain.models.time_frame", "domain.backtesting", "domain.backtesting.bundle", "app", "indicators", "infrastructure", "infrastructure.services", "infrastructure.services.backtesting", "services"):
        m = out[root + ("." + path if path else "")] = _Module(root + ("." + path if path else ""))
        m.__path__, m.__file__ = [], root
        m.__dict__.update(own_)
        above, _, last = m.__name__.rpartition(".")
        if above:
            setattr(out[above], last, m)
    return out


def install():
    sys.modules.update(modules())
