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
"""Backtest, Strategy, Order, Trade, Position and the broker of the backtesting.py API.

The run, as backtesting.py describes it: Strategy.init() declares indicators (Strategy.I), then for each bar from the
first one on which every indicator kept as an attribute of the strategy has a value (and never the first bar) the
broker fills the waiting orders on that bar and books the equity, then Strategy.next() sees the data and those
indicators up to that bar. Market orders fill at the next bar's open (with trade_on_close at the close of the bar they
were placed on), limit / stop orders when the bar reaches their price, a new trade's stop-loss / take-profit become
contingent orders of the trade. Sizes between 0 and 1 are fractions of the available margin; whole numbers are
units. Without hedging an order first closes opposite trades (oldest first). Commission: a fraction of the order
value, (fixed, fraction) or a function (size, price); spread widens the entry price."""
from __future__ import annotations

import sys
import warnings
from abc import ABCMeta, abstractmethod
from copy import copy
from itertools import chain, product
from math import copysign
from numbers import Number
from typing import Callable, Optional, Sequence, Tuple, Type, Union

import numpy as np
import pandas as pd

from ._stats import compute_stats, warmup_bars
from ._util import _Data, _Indicator, _as_str, try_

__all__ = ["Backtest", "Strategy", "Order", "Trade", "Position"]

_INF = float("inf")


class _OutOfMoneyError(Exception):
    pass


class Strategy(metaclass=ABCMeta):
    """a trading strategy: subclass it, declare parameters as class variables, indicators in init(), decisions in
    next()"""

    def __init__(self, broker, data, params):
        self._indicators = []
        self._broker = broker
        self._data = data
        self._params = self._check_params(params)

    def __repr__(self):
        return "<Strategy " + str(self) + ">"

    def __str__(self):
        args = ",".join(f"{k}={_as_str(v)}" for k, v in self._params.items())
        return type(self).__name__ + (f"({args})" if args else "")

    def _check_params(self, params):
        for name, value in params.items():
            if not hasattr(self, name):
                raise AttributeError(
                    f"Strategy '{type(self).__name__}' is missing parameter '{name}'. Strategy class should define "
                    "parameters as class variables before they can be optimized or run with.")
            setattr(self, name, value)
        return params

    def I(self, func: Callable, *args, name=None, plot=True, overlay=None, color=None, scatter=False,  # noqa: E743
          **kwargs) -> np.ndarray:
        """declare an indicator: func(*args, **kwargs) gives one array (or several) as long as the data"""
        if name is None:
            shown = ",".join(filter(None, map(_as_str, chain(args, kwargs.values()))))
            name = _as_str(func) + (f"({shown})" if shown else "")
        elif isinstance(name, str):
            pass
        else:
            name = list(name)
        try:
            value = func(*args, **kwargs)
        except Exception as e:
            raise RuntimeError(f'Indicator "{name}" error. See traceback above.') from e
        if isinstance(value, pd.DataFrame):
            value = value.values.T
        if value is not None:
            value = try_(lambda: np.asarray(value, order="C"), None)
        has_shape = bool(value is not None and value.shape)
        if has_shape and int(np.argmax(value.shape)) == 0:
            value = value.T
        if isinstance(name, list) and np.atleast_2d(value).shape[0] != len(name):
            raise ValueError(f"Length of `name=` ({len(name)}) must agree with the number of arrays the indicator "
                             f"returns ({value.shape[0]}).")
        n = len(self._data.Close)
        if not has_shape or not 1 <= value.ndim <= 2 or value.shape[-1] != n:
            raise ValueError("Indicators must return (optionally a tuple of) numpy.arrays of same length as `data` "
                             f"(data shape: {self._data.Close.shape}; indicator \"{name}\" shape: "
                             f"{getattr(value, 'shape', '')}, returned value: {value})")
        if overlay is None and np.issubdtype(value.dtype, np.number):
            x = value / self._data.Close
            with np.errstate(invalid="ignore"):
                overlay = bool(((x < 1.4) & (x > .6)).mean() > .6)
        ind = _Indicator(value, name=name, plot=plot, overlay=overlay, color=color, scatter=scatter,
                         index=self.data.index)
        self._indicators.append(ind)
        return ind

    @abstractmethod
    def init(self):
        """declare indicators; called once before the run"""

    @abstractmethod
    def next(self):
        """called on each bar of the run"""

    class __FULL_EQUITY(float):  # noqa: N801 - the default size: as much as the margin allows
        def __repr__(self):
            return ".9999"

    _FULL_EQUITY = __FULL_EQUITY(1 - sys.float_info.epsilon)

    def __getattr__(self, name):
        """[AUTHOR-SLIPS] self.broker.equity, self.cash: the account the library keeps to itself; the open trades, the bar's number and the
        orders under the names other libraries give them"""
        meant = _STRATEGY.get(name)
        if meant:
            from quantrolean_shims import slips
            if slips.asked(f"self.{name}"):
                return meant(self)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'", name=name, obj=self)

    def __len__(self):
        """[AUTHOR-SLIPS] len(self) of a backtrader strategy: the bars so far"""
        from quantrolean_shims import slips
        if slips.asked("len(self)", ("CALL",)):
            return len(self._data)
        raise TypeError(f"object of type '{type(self).__name__}' has no len()")

    def __bool__(self):
        return True

    @staticmethod
    def _units(size):
        """[AUTHOR-SLIPS] 1.37 units are 1, no units (0, nan) no order; the original ends the run with an error"""
        fine = size == size and abs(size) != np.inf and (0 < size < 1 or round(size) == size >= 1)
        if not fine:
            from quantrolean_shims import slips
            if slips.on():
                if 1 < size < np.inf:
                    slips.note("part of a unit")
                    return round(size)
                if size == 0 or size != size:
                    slips.note("an order of no units")
                    return None
        return size

    def buy(self, *, size: float = _FULL_EQUITY, limit: Optional[float] = None, stop: Optional[float] = None,
            sl: Optional[float] = None, tp: Optional[float] = None, tag: object = None) -> "Order":
        """place a long order; market orders fill on the next bar's open"""
        size = self._units(size)
        if size is None:
            return None
        assert 0 < size < 1 or round(size) == size >= 1, \
            "size must be a positive fraction of equity, or a positive whole number of units"
        return self._broker.new_order(size, limit, stop, sl, tp, tag)

    def sell(self, *, size: float = _FULL_EQUITY, limit: Optional[float] = None, stop: Optional[float] = None,
             sl: Optional[float] = None, tp: Optional[float] = None, tag: object = None) -> "Order":
        """place a short order"""
        size = self._units(size)
        if size is None:
            return None
        assert 0 < size < 1 or round(size) == size >= 1, \
            "size must be a positive fraction of equity, or a positive whole number of units"
        return self._broker.new_order(-size, limit, stop, sl, tp, tag)

    @property
    def equity(self) -> float:
        return self._broker.equity

    @property
    def data(self) -> _Data:
        return self._data

    @data.setter
    def data(self, frame):
        from quantrolean_shims import slips     # [AUTHOR-SLIPS] self.data = self.data.drop(columns=[...]): the same bars with other columns
        if not (isinstance(frame, pd.DataFrame) and len(frame) == len(self._data) and slips.asked("self.data = frame", ("STORE_ATTR",))):
            raise AttributeError(f"property 'data' of '{type(self).__name__}' object has no setter")
        self._data._ql["df"] = frame.copy()
        self._data._update()

    @property
    def position(self) -> "Position":
        return self._broker.position

    @property
    def orders(self) -> "Tuple[Order, ...]":
        return _Orders(self._broker.orders)

    @property
    def trades(self) -> "Tuple[Trade, ...]":
        return tuple(self._broker.trades)

    @property
    def closed_trades(self) -> "Tuple[Trade, ...]":
        return tuple(self._broker.closed_trades)


_STRATEGY = {"broker": lambda s: s._broker, "cash": lambda s: s._broker._cash, "positions": lambda s: s.trades, "_i": lambda s: len(s._data) - 1,
             "enter_long": lambda s: s.buy, "enter_short": lambda s: s.sell}


class _Amount(np.float64):
    """[AUTHOR-SLIPS] the equity, also when the author calls it (self.equity()) or reads the last of its values (self.equity[-1])"""

    def __call__(self):
        from quantrolean_shims import slips
        if slips.asked("equity()", ("CALL", "CALL_FUNCTION_EX", "CALL_KW")):
            return np.float64(self)
        raise TypeError("'numpy.float64' object is not callable")

    def __getitem__(self, key):
        from quantrolean_shims import slips
        if key == -1 and slips.asked("equity[-1]", ("BINARY_SUBSCR", "BINARY_OP")):
            return np.float64(self)
        raise IndexError("invalid index to scalar variable.")


def _amount(value):
    from quantrolean_shims import slips
    return _Amount(value) if slips.on() else value


def _strategy_indicators(strategy):
    """(attribute, indicator) of the indicators a strategy keeps: a name of the library that strategies import"""
    return {k: v for k, v in vars(strategy).items() if isinstance(v, _Indicator)}.items()


_indicator_warmup_nbars = warmup_bars       # as well


class _Orders(tuple):
    """the waiting orders (a tuple)"""

    def cancel(self):
        """cancel the waiting orders that are not stop-loss / take-profit of a trade"""
        for order in self:
            if not order.is_contingent:
                order.cancel()

    def __getattr__(self, name):
        removed = {"is_long", "is_short", "sl", "tp", "limit", "stop", "size", "parent_trade", "tag"}
        if name in removed:
            raise AttributeError(f"Strategy.orders.{name} was removed in Backtesting 0.2.0; use Order API instead.")
        raise AttributeError(f"'tuple' object has no attribute {name!r}")


class Position:
    """the open trades taken together"""

    def __init__(self, broker: "_Broker"):
        self.__broker = broker

    def __bool__(self):
        return self.size != 0

    @property
    def size(self) -> float:
        return sum(t.size for t in self.__broker.trades)

    @property
    def pl(self) -> float:
        return np.float64(sum(t.pl for t in self.__broker.trades))  # a numpy float also when flat

    @property
    def pl_pct(self) -> float:
        trades = self.__broker.trades
        invested = sum(t.entry_price * abs(t.size) for t in trades)
        return self.pl / invested * 100 if invested else 0

    @property
    def is_long(self) -> bool:
        return self.size > 0

    @property
    def is_short(self) -> bool:
        return self.size < 0

    def close(self, portion: float = 1.):
        """close this portion of each open trade"""
        for trade in self.__broker.trades:
            trade.close(portion)

    def __repr__(self):
        return f"<Position: {self.size} ({len(self.__broker.trades)} trades)>"

    def __getattr__(self, name):
        """[AUTHOR-SLIPS] what the trades have and the position does not: the average entry, the first trade's bar and
        time, the last trade's stop-loss and take-profit; nan when flat"""
        meant = _MEANT.get(name)
        if meant:
            from quantrolean_shims import slips
            if slips.asked(f"position.{name}"):
                trades = self.__broker.trades
                if not trades:
                    return np.nan
                if meant == "entry_price":
                    return sum(t.entry_price * abs(t.size) for t in trades) / sum(abs(t.size) for t in trades)
                return getattr(self if meant == "pl" else trades[-1 if meant in ("sl", "tp") else 0], meant)
        raise AttributeError(f"'Position' object has no attribute '{name}'")

    def __call__(self):
        from quantrolean_shims import slips
        if slips.asked("position()", ("CALL", "CALL_FUNCTION_EX", "CALL_KW")):
            return self
        raise TypeError("'Position' object is not callable")


_MEANT = {"entry_price": "entry_price", "price": "entry_price", "open_price": "entry_price", "avg_price": "entry_price",
          "average_price": "entry_price", "entry_bar": "entry_bar", "entry_time": "entry_time", "open_time": "entry_time",
          "sl": "sl", "tp": "tp", "pnl": "pl"}


class Order:
    """a waiting order (market, limit, stop or stop-limit; or a trade's stop-loss / take-profit / close order)"""

    def __init__(self, broker: "_Broker", size: float, limit_price: Optional[float] = None,
                 stop_price: Optional[float] = None, sl_price: Optional[float] = None,
                 tp_price: Optional[float] = None, parent_trade: Optional["Trade"] = None, tag: object = None):
        self.__broker = broker
        assert size != 0
        self.__size = size
        self.__limit_price = limit_price
        self.__stop_price = stop_price
        self.__sl_price = sl_price
        self.__tp_price = tp_price
        self.__parent_trade = parent_trade
        self.__tag = tag

    def _replace(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, f"_Order__{k}", v)
        return self

    def __repr__(self):
        parts = [("size", self.__size), ("limit", self.__limit_price), ("stop", self.__stop_price),
                 ("sl", self.__sl_price), ("tp", self.__tp_price),
                 ("contingent", self.is_contingent), ("tag", self.__tag)]
        shown = ", ".join(f"{k}={round(v, 5) if isinstance(v, float) else v}" for k, v in parts
                          if v not in (None, False))
        return f"<Order {shown}>"

    def cancel(self):
        """cancel the order (a stop-loss / take-profit order: the trade has none afterwards)"""
        self.__broker.orders.remove(self)
        trade = self.__parent_trade
        if trade:
            if self is trade._sl_order:
                trade._replace(sl_order=None)
            elif self is trade._tp_order:
                trade._replace(tp_order=None)

    @property
    def size(self) -> float:
        return self.__size

    @property
    def limit(self) -> Optional[float]:
        return self.__limit_price

    @property
    def stop(self) -> Optional[float]:
        return self.__stop_price

    @property
    def sl(self) -> Optional[float]:
        return self.__sl_price

    @property
    def tp(self) -> Optional[float]:
        return self.__tp_price

    @property
    def parent_trade(self):
        return self.__parent_trade

    @property
    def tag(self):
        return self.__tag

    __pdoc__ = {"Order.parent_trade": False}

    @property
    def is_long(self):
        return self.__size > 0

    @property
    def is_short(self):
        return self.__size < 0

    @property
    def is_contingent(self):
        trade = self.__parent_trade
        return bool(trade and (self is trade._sl_order or self is trade._tp_order))


class Trade:
    """an open or closed trade"""

    def __init__(self, broker: "_Broker", size: int, entry_price: float, entry_bar, tag):
        self.__broker = broker
        self.__size = size
        self.__entry_price = entry_price
        self.__exit_price: Optional[float] = None
        self.__entry_bar: int = entry_bar
        self.__exit_bar: Optional[int] = None
        self.__sl_order: Optional[Order] = None
        self.__tp_order: Optional[Order] = None
        self.__tag = tag
        self._commissions = 0

    def __repr__(self):
        return (f"<Trade size={self.__size} time={self.__entry_bar}-{self.__exit_bar or ''} "
                f"price={self.__entry_price}-{self.__exit_price or ''} pl={self.pl:.0f}"
                f"{' tag=' + str(self.__tag) if self.__tag is not None else ''}>")

    def _replace(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, f"_Trade__{k}", v)
        return self

    def _copy(self, **kwargs):
        return copy(self)._replace(**kwargs)

    def close(self, portion: float = 1.):
        """place an order that closes this portion of the trade at the next market price"""
        assert 0 < portion <= 1, "portion must be a fraction between 0 and 1"
        size = copysign(max(1, round(abs(self.__size) * portion)), -self.__size)
        order = Order(self.__broker, size, parent_trade=self, tag=self.__tag)
        self.__broker.orders.insert(0, order)

    @property
    def size(self):
        return self.__size

    @property
    def entry_price(self) -> float:
        return self.__entry_price

    @property
    def exit_price(self) -> Optional[float]:
        return self.__exit_price

    @property
    def entry_bar(self) -> int:
        return self.__entry_bar

    @property
    def exit_bar(self) -> Optional[int]:
        return self.__exit_bar

    @property
    def tag(self):
        return self.__tag

    @property
    def _sl_order(self):
        return self.__sl_order

    @property
    def _tp_order(self):
        return self.__tp_order

    @property
    def entry_time(self):
        return self.__broker._data.index[self.__entry_bar]

    @property
    def exit_time(self):
        if self.__exit_bar is None:
            return None
        return self.__broker._data.index[self.__exit_bar]

    @property
    def is_long(self):
        return self.__size > 0

    @property
    def is_short(self):
        return not self.is_long

    @property
    def pl(self):
        """profit in cash; the commissions count once the trade is closed"""
        price = self.__exit_price or self.__broker.last_price
        return self.__size * (price - self.__entry_price) - self._commissions

    @property
    def pl_pct(self):
        price = self.__exit_price or self.__broker.last_price
        gross = copysign(1, self.__size) * (price / self.__entry_price - 1)
        return gross - self._commissions / (abs(self.__size) * self.__entry_price)

    @property
    def value(self):
        return abs(self.__size) * (self.__exit_price or self.__broker.last_price)

    @property
    def sl(self):
        return self.__sl_order and self.__sl_order.stop

    @sl.setter
    def sl(self, price: float):
        self.__set_contingent("sl", price)

    @property
    def tp(self):
        return self.__tp_order and self.__tp_order.limit

    @tp.setter
    def tp(self, price: float):
        self.__set_contingent("tp", price)

    def __set_contingent(self, kind, price):
        assert kind in ("sl", "tp")
        assert price is None or 0 < price < np.inf, f"Make sure 0 < price < inf! price: {price}"
        attr = f"_Trade__{kind}_order"
        old = getattr(self, attr)
        if old:
            old.cancel()
        if price:
            args = {"stop": price} if kind == "sl" else {"limit": price}
            order = self.__broker.new_order(-self.size, trade=self, tag=self.tag, **args)
            setattr(self, attr, order)


_ACCOUNT = {**dict.fromkeys(("starting_cash", "startingcash", "initial_cash", "start_cash"), "ql_start"),
            **dict.fromkeys(("cash", "get_cash", "getcash"), "_cash"), **dict.fromkeys(("get_value", "getvalue", "get_equity"), "equity")}


class _Broker:
    def __init__(self, *, data, cash, spread, commission, margin, trade_on_close, hedging, exclusive_orders, index):
        assert cash > 0, f"cash should be > 0, is {cash}"
        assert 0 < margin <= 1, f"margin should be between 0 and 1, is {margin}"
        self._data: _Data = data
        self._cash = cash
        if callable(commission):
            self._commission = commission
        else:
            try:
                fixed, relative = commission
            except TypeError:
                fixed, relative = 0, commission
            assert fixed >= 0, "Need fixed cash commission in $ >= 0"
            assert -.1 <= relative < .1, \
                ("commission should be between -10% (e.g. market-maker's rebates) and 10% (fees), "
                 f"is {relative}")
            self._commission = lambda order_size, price: fixed + abs(order_size) * price * relative
        self._spread = spread
        self._leverage = 1 / margin
        self._trade_on_close = trade_on_close
        self._hedging = hedging
        self._exclusive_orders = exclusive_orders
        self._equity = np.tile(np.nan, len(index))
        self.orders: list = []
        self.trades: list = []
        self.position = Position(self)
        self.closed_trades: list = []
        self.ql_unpaid = 0      # orders of a flat account that it could not pay [ENOUGH-MARGIN]
        self.ql_start = cash

    def __getattr__(self, name):
        """[AUTHOR-SLIPS] the account under the names other libraries give it"""
        meant = _ACCOUNT.get(name)
        if meant:
            from quantrolean_shims import slips
            if slips.asked(f"broker.{name}"):
                return (lambda *_: getattr(self, meant)) if name.startswith("get") else getattr(self, meant)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'", name=name, obj=self)

    def __repr__(self):
        return f"<Broker: {self._cash:.0f}{self.position.pl:+.1f} ({len(self.trades)} trades)>"

    def new_order(self, size: float, limit: Optional[float] = None, stop: Optional[float] = None,
                  sl: Optional[float] = None, tp: Optional[float] = None, tag: object = None, *,
                  trade: Optional[Trade] = None) -> Order:
        size = float(size)
        stop = stop and float(stop)
        limit = limit and float(limit)
        sl = sl and float(sl)
        tp = tp and float(tp)
        is_long = size > 0
        assert size != 0, size
        ref = limit or stop or self._adjusted_price(size)
        if not trade and (not (sl or -_INF) < ref < (tp or _INF) if is_long else not (tp or -_INF) < ref < (sl or _INF)):
            from quantrolean_shims import slips
            if slips.on():      # [AUTHOR-SLIPS] a broker refuses such an order; the original ends the run
                slips.note("an order with its stop or target on the wrong side")
                return None
        if is_long:
            if not (sl or -_INF) < ref < (tp or _INF):
                raise ValueError(f"Long orders require: SL ({sl}) < LIMIT ({ref}) < TP ({tp})")
        elif not (tp or -_INF) < ref < (sl or _INF):
            raise ValueError(f"Short orders require: TP ({tp}) < LIMIT ({ref}) < SL ({sl})")
        order = Order(self, size, limit, stop, sl, tp, trade, tag)
        if trade:
            if stop:                    # a stop-loss goes first, a take-profit last (as backtesting.py queues them)
                self.orders.insert(0, order)
            else:
                self.orders.append(order)
            return order
        if self._exclusive_orders:
            for waiting in self.orders:          # the live list, as backtesting.py iterates it
                if not waiting.is_contingent:
                    waiting.cancel()
            for t in self.trades:
                t.close()
        self.orders.append(order)
        return order

    @property
    def last_price(self) -> float:
        return self._data.Close[-1]

    def _adjusted_price(self, size=None, price=None) -> float:
        return (price or self.last_price) * (1 + copysign(self._spread, size))

    @property
    def equity(self) -> float:
        return _amount(self._cash + np.float64(sum(t.pl for t in self.trades)))  # a numpy float also when flat

    @property
    def margin_available(self) -> float:
        used = sum(t.value / self._leverage for t in self.trades)
        return max(0, self.equity - used)

    def next(self):
        i = self._i = len(self._data) - 1
        self._process_orders()
        equity = self.equity
        self._equity[i] = equity
        if equity <= 0:
            assert self.margin_available <= 0
            for t in self.trades:
                self._close_trade(t, self._data.Close[-1], i)
            self._cash = 0
            self._equity[i:] = 0
            raise _OutOfMoneyError

    def _process_orders(self):
        data = self._data
        o, h, lo = data.Open[-1], data.High[-1], data.Low[-1]
        again = False
        for order in list(self.orders):
            if order not in self.orders:      # cancelled with its trade
                continue
            stop = order.stop
            if stop:
                if not (h >= stop if order.is_long else lo <= stop):
                    continue
                if not order.is_contingent:
                    order._replace(stop_price=None)  # the stop was reached: a market / limit order from now
            if order.limit:
                touched = lo <= order.limit if order.is_long else h >= order.limit
                before_stop = touched and (order.limit <= (stop or -_INF) if order.is_long
                                           else order.limit >= (stop or _INF))
                if not touched or before_stop:
                    continue
                price = min(stop or o, order.limit) if order.is_long else max(stop or o, order.limit)
            else:
                price = data.Close[-2] if self._trade_on_close and not order.is_contingent else o
                if stop:
                    price = max(price, stop) if order.is_long else min(price, stop)
            market = not order.limit and not stop
            bar = self._i - 1 if market and self._trade_on_close and not order.is_contingent else self._i

            if order.parent_trade:
                trade = order.parent_trade
                before = trade.size
                size = copysign(min(abs(before), abs(order.size)), order.size)
                if trade in self.trades:
                    self._reduce_trade(trade, price, size, bar)
                if order not in (trade._sl_order, trade._tp_order):
                    self.orders.remove(order)        # a Trade.close() order: done
                continue

            fill = self._adjusted_price(order.size, price)
            fill_plus_fee = fill + self._commission(order.size, price) / abs(order.size)
            size = order.size
            if -1 < size < 1:
                size = copysign(int((self.margin_available * self._leverage * abs(size)) // fill_plus_fee), size)
                if not size:
                    self.ql_unpaid += not self.trades
                    warnings.warn(f"time={self._i}: Broker canceled the relative-sized order due to insufficient "
                                  "margin.", category=UserWarning)
                    self.orders.remove(order)
                    continue
            assert size == round(size)
            need = int(size)
            if not self._hedging:
                for t in list(self.trades):
                    if t.is_long == order.is_long:
                        continue
                    if abs(need) >= abs(t.size):
                        self._close_trade(t, price, bar)
                        need += t.size
                    else:
                        self._reduce_trade(t, price, need, bar)
                        need = 0
                    if not need:
                        break
            if abs(need) * fill_plus_fee > self.margin_available * self._leverage:
                self.ql_unpaid += not self.trades
                self.orders.remove(order)
                continue
            if need:
                self._open_trade(fill, need, order.sl, order.tp, bar, order.tag)
                if order.sl or order.tp:
                    if market:
                        again = True
                    elif stop and not order.limit and order.tp and (
                            (order.is_long and order.tp <= h and (order.sl or -_INF) < lo)
                            or (order.is_short and order.tp >= lo and (order.sl or _INF) > h)):
                        again = True
                    elif lo <= (order.sl or -_INF) <= h or lo <= (order.tp or -_INF) <= h:
                        warnings.warn(
                            f"({data.index[-1]}) A contingent SL/TP order would execute in the same bar its parent "
                            "stop/limit order was turned into a trade. Since we can't assert the precise intra-candle "
                            "price movement, the affected SL/TP order will instead be executed on the next (matching) "
                            "price/bar, making the result (of this trade) somewhat dubious. "
                            "See https://github.com/kernc/backtesting.py/issues/119", UserWarning)
            self.orders.remove(order)
        if again:
            self._process_orders()

    def _reduce_trade(self, trade: Trade, price: float, size: float, bar: int):
        left = trade.size + size
        if not left:
            part = trade
        else:
            trade._replace(size=left)
            if trade._sl_order:
                trade._sl_order._replace(size=-trade.size)
            if trade._tp_order:
                trade._tp_order._replace(size=-trade.size)
            part = trade._copy(size=-size, sl_order=None, tp_order=None)
            self.trades.append(part)
        self._close_trade(part, price, bar)

    def _close_trade(self, trade: Trade, price: float, bar: int):
        self.trades.remove(trade)
        if trade._sl_order:
            self.orders.remove(trade._sl_order)
        if trade._tp_order:
            self.orders.remove(trade._tp_order)
        trade._replace(exit_price=price, exit_bar=bar)
        self.closed_trades.append(trade)
        fee_in = self._commission(trade.size, trade.entry_price)    # booked when the trade was opened
        trade._commissions = fee_in + self._commission(trade.size, price)
        self._cash += trade.pl + fee_in

    def _open_trade(self, price: float, size: int, sl: Optional[float], tp: Optional[float], bar: int, tag):
        trade = Trade(self, size, price, bar, tag)
        self.trades.append(trade)
        self._cash -= self._commission(size, price)
        if tp:
            trade.tp = tp
        if sl:
            trade.sl = sl


class Backtest:
    """a backtest of one strategy class on one data frame (columns Open, High, Low, Close, optionally Volume)"""

    def __init__(self, data: pd.DataFrame, strategy: Type[Strategy], *, cash: float = 10_000, spread: float = .0,
                 commission: Union[float, Tuple[float, float]] = .0, margin: float = 1., trade_on_close=False,
                 hedging=False, exclusive_orders=False, finalize_trades=False):
        if not (isinstance(strategy, type) and issubclass(strategy, Strategy)):
            raise TypeError("`strategy` must be a Strategy sub-type")
        if not isinstance(data, pd.DataFrame):
            raise TypeError("`data` must be a pandas.DataFrame with columns")
        if not isinstance(spread, Number):
            raise TypeError("`spread` must be a float value, percent of entry order price")
        if not isinstance(commission, (Number, tuple)) and not callable(commission):
            raise TypeError("`commission` must be a float percent of order value, a tuple of `(fixed, relative)` "
                            "commission, or a function that takes `(order_size, price)`and returns commission "
                            "dollar value")
        data = data.copy(deep=False)
        idx = data.index
        if (not isinstance(idx, (pd.DatetimeIndex, pd.RangeIndex)) and pd.api.types.is_numeric_dtype(idx)
                and (idx > pd.Timestamp("1975").timestamp()).mean() > .8):
            try:
                data.index = pd.to_datetime(idx)
            except ValueError:
                pass
        if "Volume" not in data:
            data["Volume"] = np.nan
        if len(data) == 0:
            raise ValueError("OHLC `data` is empty")
        if len(data.columns.intersection({"Open", "High", "Low", "Close", "Volume"})) != 5:
            raise ValueError("`data` must be a pandas.DataFrame with columns "
                             "'Open', 'High', 'Low', 'Close', and (optionally) 'Volume'")
        if data[["Open", "High", "Low", "Close"]].isnull().values.any():
            raise ValueError("Some OHLC values are missing (NaN). Please strip those lines with `df.dropna()` or "
                             "fill them in with `df.interpolate()` or whatever.")
        if np.any(data["Close"] > cash):
            warnings.warn("Some prices are larger than initial cash value. Note that fractional trading is not "
                          "supported by this class. If you want to trade Bitcoin, increase initial cash, or trade "
                          "μBTC or satoshis instead (see e.g. class `backtesting.lib.FractionalBacktest`.",
                          stacklevel=2)
        if not data.index.is_monotonic_increasing:
            warnings.warn("Data index is not sorted in ascending order. Sorting.", stacklevel=2)
            data = data.sort_index()
        if not isinstance(data.index, pd.DatetimeIndex):
            warnings.warn("Data index is not datetime. Assuming simple periods, but `pd.DateTimeIndex` is advised.",
                          stacklevel=2)
        self._data: pd.DataFrame = data
        self._broker_args = dict(cash=cash, spread=spread, commission=commission, margin=margin,
                                 trade_on_close=trade_on_close, hedging=hedging, exclusive_orders=exclusive_orders,
                                 index=data.index)
        self._strategy = strategy
        self._results: Optional[pd.Series] = None
        self._finalize_trades = bool(finalize_trades)

    def run(self, **kwargs) -> pd.Series:
        """run the backtest; keyword arguments are strategy parameters. Returns the statistics (a Series)."""
        data = _Data(self._data.copy(deep=False))
        broker = _Broker(data=data, **self._broker_args)
        strategy = self._strategy(broker, data, kwargs)
        strategy.init()
        data._update()
        attrs = [(k, v) for k, v in strategy.__dict__.items() if isinstance(v, _Indicator)]
        first = 1 + warmup_bars(strategy)
        n = len(self._data)
        with np.errstate(invalid="ignore"):
            broke = False
            for i in range(first, n):
                data._set_length(i + 1)
                for k, v in attrs:
                    setattr(strategy, k, v[..., :i + 1])
                try:
                    broker.next()
                except _OutOfMoneyError:
                    broke = True
                    break
                strategy.next()
            if not broke:
                if self._finalize_trades:
                    for t in reversed(broker.trades):
                        t.close()
                    if first < n:
                        try_(broker.next, exception=_OutOfMoneyError)
                elif broker.trades:
                    warnings.warn("Some trades remain open at the end of backtest. Use "
                                  "`Backtest(..., finalize_trades=True)` to close them and include them in stats.",
                                  stacklevel=2)
            data._set_length(n)
            equity = pd.Series(broker._equity).bfill().fillna(broker._cash).values
            self._results = compute_stats(trades=broker.closed_trades, equity=equity, ohlc_data=self._data,
                                          risk_free_rate=0.0, strategy_instance=strategy)
        return self._results

    def optimize(self, *, maximize: Union[str, Callable[[pd.Series], float]] = "SQN", method: str = "grid",
                 max_tries: Optional[Union[int, float]] = None, constraint: Optional[Callable[[dict], bool]] = None,
                 return_heatmap: bool = False, return_optimization: bool = False,
                 random_state: Optional[int] = None, **kwargs):
        """grid search over the parameter lists given as keyword arguments (randomised to max_tries); "sambo" is
        run as a randomised grid search of max_tries (default 200) combinations"""
        if not kwargs:
            raise ValueError("Need some strategy parameters to optimize")
        if isinstance(maximize, str):
            key = maximize
            stats_keys = self._results.index if self._results is not None else None
            if stats_keys is not None and key not in stats_keys:
                raise ValueError("`maximize`, if str, must match a key in pd.Series result of backtest.run()")

            def maximize(stats: pd.Series, _key=key):
                return stats[_key]
        elif not callable(maximize):
            raise TypeError("`maximize` must be str (a field of backtest.run() result Series) or a function that "
                            "accepts result Series and returns a number; the higher the better")
        if constraint is None:
            def constraint(_):
                return True
        elif not callable(constraint):
            raise TypeError("`constraint` must be a function that accepts a dict of strategy parameters and returns "
                            "a bool whether the combination of parameters is admissible or not")
        if method not in ("grid", "sambo"):
            raise ValueError(f"Method should be 'grid' or 'sambo', not {method!r}")
        if method == "sambo" and max_tries is None:
            max_tries = 200
        for k, v in kwargs.items():
            if len(_tuple(v)) == 0:
                raise ValueError(f"Optimization variable '{k}' is passed no optimization values: {k}={v}")
        names = list(kwargs)
        combos = [dict(zip(names, values)) for values in product(*(_tuple(kwargs[k]) for k in names))]
        combos = [c for c in combos if constraint(_AttrDict(c))]
        if not combos:
            raise ValueError("No admissible parameter combinations to test")
        if max_tries is not None:
            n = int(max_tries if max_tries >= 1 else max(1, round(max_tries * len(combos))))
            if n < len(combos):
                rng = np.random.default_rng(random_state)
                pick = sorted(rng.choice(len(combos), size=n, replace=False))
                combos = [combos[i] for i in pick]
        heat = pd.Series(np.nan, name=maximize.__name__ if hasattr(maximize, "__name__") else "value",
                         index=pd.MultiIndex.from_tuples([tuple(c.values()) for c in combos], names=names))
        best, best_value = None, -np.inf
        for c in combos:
            stats = self.run(**c)
            value = maximize(stats)
            heat[tuple(c.values())] = value
            if not np.isnan(value) and value > best_value:
                best, best_value = c, value
        heat.dropna(inplace=True)
        if best is None:
            best = combos[0]
        stats = self.run(**best)
        out = [stats]
        if return_heatmap:
            out.append(heat)
        if return_optimization and method == "sambo":
            out.append(None)
        return stats if len(out) == 1 else tuple(out)

    def plot(self, *, results: pd.Series = None, filename=None, plot_width=None, plot_equity=True,
             plot_return=False, plot_pl=True, plot_volume=True, plot_drawdown=False, plot_trades=True,
             smooth_equity=False, relative_equity=True, superimpose: Union[bool, str] = True, resample=True,
             reverse_indicators=False, show_legend=True, open_browser=True):
        """QuantroLean does not draw backtesting.py plots: returns None"""
        if results is None and self._results is None:
            raise RuntimeError("First issue `backtest.run()` to obtain results.")
        return None


class _AttrDict(dict):
    def __getattr__(self, item):
        try:
            return self[item]
        except KeyError:
            raise AttributeError(item) from None


def _tuple(x):
    if isinstance(x, str) or not isinstance(x, (Sequence, np.ndarray, pd.Index, range)) and \
            not hasattr(x, "__iter__"):
        return (x,)
    return tuple(x)
