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
"""The names of PyBroker that strategies use, written from its public guide on an engine of our own.

A strategy's functions are called for every symbol at the end of every bar with a context that holds the bars so far; what they set on
it (buy_shares, sell_shares, hold_bars, stops ...) becomes orders that are filled buy_delay / sell_delay bars later.

[MARKET-FILL] An order without a price of its own fills at the open of its bar; the package books the middle of the bar's high and low unless told
otherwise, a price nobody can ask for, and so are the bar's high, low and average. CLOSE stays the close. A price the script works out (a
number, or a function that is shown the bar it fills on) holds, moved into the bar's range; "fill_by" counts who named the prices.
A limit order fills at its limit, or at the open where the bar opens better; with a price the script works out it fills at that price unless
the price is worse than the limit.
[GAP-FILL] A stop fills at its price, or at the open where the bar opens beyond it. A bar that holds a stop and a target ends at the stop.
[AS-OF] An indicator is worked out once over all bars. Where it tells something else for a bar when the bars after it are missing, it is
worked out again for each bar from the bars so far, and the run names it ("saw_ahead").
[WALK] walkforward() trains the models of each window on the bars before it and trades the window's own; the account goes on.
[ALL-BARS] The dates of a script do not cut the prices.
[ROTATION] enable_rotation() holds the symbols with the best scores, as many as set_max_long_positions allows (short alike, with short scores),
and sells one that is no longer among the first worst_rank_held; it buys equal shares of the equity, or what the sizer sets.
[OWN-SOURCE] A data source the script writes for a vendor of its own gives the folder's bars like any other.
SOURCE[0](symbol, timeframe) gives a frame of bars, FRAME[0](frame) is shown a frame the script brought itself and gives the one to
use; RUNS holds what ran."""
from __future__ import annotations

import datetime as dt_
import inspect
import math
import sys
import types
from collections import OrderedDict
from decimal import Decimal
from enum import Enum

import numpy as np
import pandas as pd

SOURCE = [None]
FRAME = [lambda frame: frame]
RUNS: list = []
MAX_RUNS = [4]
STOP_AT = [lambda: False]
BASE = ("symbol", "date", "open", "high", "low", "close", "volume", "vwap")
CUTS = (0.35, 0.6, 0.85, 0.97)      # where an indicator is asked again without the bars after it


class Stopped(Exception):
    """the run's time or its number of runs is used up"""


class PriceType(Enum):
    OPEN = "open"
    LOW = "low"
    HIGH = "high"
    CLOSE = "close"
    MIDDLE = "middle"
    AVERAGE = "average"


class PositionMode(Enum):
    DEFAULT = "default"
    LONG_ONLY = "long_only"
    SHORT_ONLY = "short_only"


class FeeMode(Enum):
    ORDER_PERCENT = "order_percent"
    PER_ORDER = "per_order"
    PER_SHARE = "per_share"


class StopType(Enum):
    BAR = "bar"
    LOSS = "loss"
    PROFIT = "profit"
    TRAILING = "trailing"


class DataCol(Enum):
    DATE = "date"
    SYMBOL = "symbol"
    OPEN = "open"
    HIGH = "high"
    LOW = "low"
    CLOSE = "close"
    VOLUME = "volume"
    VWAP = "vwap"


class Day(Enum):
    MON, TUES, WEDS, THURS, FRI, SAT, SUN = range(7)


def to_decimal(value) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value if not isinstance(value, np.generic) else value.item()))


def to_datetime(date):
    return pd.Timestamp(date).to_pydatetime()


# --- vectors -----------------------------------------------------------------------------------------------------------------------

def _window(array, n: int, fn):
    a = np.asarray(array, float)
    out = np.full(len(a), np.nan)
    if 0 < n <= len(a):
        out[n - 1:] = fn(np.lib.stride_tricks.sliding_window_view(a, n), axis=1)
    return out


def highv(array, n):
    return _window(array, n, np.max)


def lowv(array, n):
    return _window(array, n, np.min)


def sumv(array, n):
    return _window(array, n, np.sum)


def returnv(array, n=1):
    a = np.asarray(array, float)
    out = np.full(len(a), np.nan)
    out[n:] = a[n:] / a[:-n] - 1.0
    return out


def cross(a, b):
    """1 where a rises above b"""
    a, b = np.asarray(a, float), np.broadcast_to(np.asarray(b, float), np.shape(a))
    up = a > b
    return np.r_[False, up[1:] & ~up[:-1]].astype(int)


# --- data --------------------------------------------------------------------------------------------------------------------------

CUSTOM: "OrderedDict[str, None]" = OrderedDict()
PARAMS: dict = {}
INDICATORS: dict = {}
MODELS: dict = {}
HYPER: dict = {}


def _names(names) -> list:
    return [x for n in names for x in ([n] if isinstance(n, str) else list(n))]


def register_columns(names, *args):
    CUSTOM.update(dict.fromkeys(_names([names, *args])))


def unregister_columns(names, *args):
    for n in _names([names, *args]):
        CUSTOM.pop(n, None)


def param(name, value=None):
    if value is not None:
        PARAMS[name] = value
    return PARAMS.get(name)


class BarData:
    """a symbol's columns as arrays"""

    def __init__(self, date=None, open=None, high=None, low=None, close=None, volume=None, vwap=None, **more):
        self.date, self.open, self.high, self.low, self.close, self.volume, self.vwap = date, open, high, low, close, volume, vwap
        self.__dict__.update(more)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        raise AttributeError(f"Attribute {name!r} not found. Was {name!r} registered with pybroker.register_columns?")


def _bar_data(columns: dict, n=None) -> BarData:
    return BarData(**{k: (v if n is None else v[:n]) for k, v in columns.items() if k != "symbol"})


class Indicator:
    def __init__(self, name, fn, kwargs):
        self.name, self.fn, self._kwargs = name, fn, {k: v.default if isinstance(v, Hyperparam) else v for k, v in kwargs.items()}

    def values(self, columns: dict, n=None):
        return np.asarray(self.fn(_bar_data(columns, n), **self._kwargs), float)

    def __call__(self, data):
        if isinstance(data, pd.DataFrame):
            data = data.sort_values("date") if "date" in data else data
            cols = {c: data[c].to_numpy() for c in data.columns}
            return pd.Series(self.values(cols), index=pd.DatetimeIndex(data["date"]))
        return pd.Series(np.asarray(self.fn(data, **self._kwargs), float), index=pd.DatetimeIndex(data.date))


def indicator(name, fn, **kwargs):
    INDICATORS[name] = Indicator(name, fn, kwargs)
    return INDICATORS[name]


def highest(name, field, period):
    return indicator(name, lambda data: highv(getattr(data, field), period))


def lowest(name, field, period):
    return indicator(name, lambda data: lowv(getattr(data, field), period))


def returns(name, field, period=1):
    return indicator(name, lambda data: returnv(getattr(data, field), period))


def close_minus_ma(name, lookback, atr_length, scale=1.0):
    """the logarithm of the close against its average over the bars before, in units of the average range, as a place between -50 and 50"""
    def fn(data):
        c, h, lo = (np.log(np.asarray(x, float)) for x in (data.close, data.high, data.low))
        before = np.r_[np.nan, c[:-1]]
        tr = np.fmax(h, before) - np.fmin(lo, before)
        out = np.full(len(c), np.nan)
        ma, atr = _window(c, lookback, np.mean), _window(tr, atr_length, np.mean)
        out[1:] = (c[1:] - ma[:-1]) / np.where(atr[1:] > 0, atr[1:] * math.sqrt(lookback + 1.0), np.nan)
        return np.array([100.0 * 0.5 * math.erfc(-scale * x / math.sqrt(2.0)) - 50.0 if x == x else np.nan for x in out])
    return indicator(name, fn)


class IndicatorSet:
    def __init__(self):
        self.items = []

    def add(self, indicators, *args):
        self.items += [i for x in (indicators, *args) for i in (x if isinstance(x, (list, tuple, set)) else [x])]

    def __call__(self, df, disable_parallel=False):
        parts = []
        for symbol, d in df.groupby("symbol", sort=False):
            d = d.sort_values("date")
            cols = {c: d[c].to_numpy() for c in d.columns}
            parts.append(pd.DataFrame({"symbol": symbol, "date": d["date"].to_numpy(), **{i.name: i.values(cols) for i in self.items}}))
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


class ModelSource:
    def __init__(self, name, fn, indicators, input_data_fn, predict_fn, pretrained, pooled, kwargs):
        self.name, self.fn, self.indicators, self.input_data_fn, self.predict_fn, self.pretrained, self.pooled, self.kwargs = name, fn, indicators, input_data_fn, predict_fn, pretrained, pooled, kwargs


def model(name, fn, indicators=None, lags=None, input_data_fn=None, predict_fn=None, pretrained=False, pooled=False, per_bar=False, **kwargs):
    if lags or per_bar:
        raise NotImplementedError("a model with lags or a prediction for each bar is not here")
    names = [i.name if isinstance(i, Indicator) else i for i in (indicators if isinstance(indicators, (list, tuple, set)) else [indicators] if indicators is not None else [])]
    MODELS[name] = ModelSource(name, fn, names, input_data_fn, predict_fn, pretrained, pooled, kwargs)
    return MODELS[name]


class Hyperparam:
    def __init__(self, name, default):
        self.name, self.default = name, default


def hyperparam(name, default=None, low=None, high=None, step=None, **kwargs):
    HYPER[name] = default if default is not None else low
    return Hyperparam(name, HYPER[name])


class DataSource:
    """query() gives the bars of the symbols in one frame"""

    def __init__(self, *args, **kwargs):
        pass

    def query(self, symbols, start_date=None, end_date=None, timeframe="", adjust=None, **kwargs):
        return pd.concat([SOURCE[0](s, timeframe) for s in ([symbols] if isinstance(symbols, str) else symbols)], ignore_index=True)     # [OWN-SOURCE]

    def _format_timeframe(self, timeframe):
        return timeframe or ""


class YFinance(DataSource):
    """its bars have a column more, the adjusted close"""
    ADJ_CLOSE = "adj_close"

    def __init__(self, *args, **kwargs):
        register_columns(self.ADJ_CLOSE)

    def query(self, *args, **kwargs):
        d = super().query(*args, **kwargs)
        return d.assign(adj_close=d["close"])


class AKShare(DataSource):
    pass


class YQuery(DataSource):
    pass


class Alpaca(DataSource):
    pass


class AlpacaCrypto(DataSource):
    pass


# --- the account ---------------------------------------------------------------------------------------------------------------------

class StrategyConfig:
    def __init__(self, initial_cash=100_000, fee_mode=None, fee_amount=0, subtract_fees=False, enable_fractional_shares=False, round_fill_price=True, position_mode=PositionMode.DEFAULT, max_long_positions=None,
                 max_short_positions=None, buy_delay=1, sell_delay=1, bootstrap_samples=10_000, bootstrap_sample_size=1_000, exit_on_last_bar=False, exit_cover_fill_price=PriceType.MIDDLE,
                 exit_sell_fill_price=PriceType.MIDDLE, bars_per_year=None, return_signals=False, return_stops=False, round_test_result=True, **more):
        self.__dict__.update({k: v for k, v in locals().items() if k not in ("self", "more")}, **more)
        if min(self.buy_delay, self.sell_delay) < 1:
            raise ValueError("buy_delay and sell_delay must be greater than 0.")


class Entry:
    def __init__(self, i, date, symbol, shares, price, kind):
        self.id, self.date, self.symbol, self.shares, self.price, self.type, self.bars, self.stops = i, date, symbol, to_decimal(shares), to_decimal(price), kind, 0, []


class Position:
    def __init__(self, symbol, kind, seq):
        self.symbol, self.type, self.bars, self.entries, self.units, self.cost, self.close_, self.stop, self.best, self.at, self.seq = symbol, kind, 0, [], 0.0, 0.0, 0.0, {}, None, None, seq

    @property
    def shares(self):
        return to_decimal(round(self.units, 9)).normalize() + 0

    @property
    def average(self):
        return self.cost / self.units

    @property
    def close(self):
        return to_decimal(self.close_)

    @property
    def pnl(self):
        return to_decimal((self.close_ - self.average) * self.units * (1 if self.type == "long" else -1))

    @property
    def equity(self):
        return to_decimal(self.close_ * self.units) if self.type == "long" else Decimal(0)

    @property
    def market_value(self):
        return to_decimal(self.close_ * self.units) if self.type == "long" else self.pnl

    @property
    def margin(self):
        return Decimal(0) if self.type == "long" else to_decimal(self.close_ * self.units)


class Order:
    def __init__(self, i, side, symbol, date, shares, limit, price, fees=0.0):
        self.id, self.type, self.symbol, self.date, self.shares, self.limit_price, self.fill_price, self.fees = i, side, symbol, date, shares, limit, price, fees


class ExecContext:
    """what a function sees of one symbol at the end of a bar, and where it writes its orders"""
    ORDERS = ("buy_fill_price", "buy_shares", "buy_limit_price", "sell_fill_price", "sell_shares", "sell_limit_price", "hold_bars", "score", "long_score", "short_score", "stop_loss", "stop_loss_pct",
              "stop_loss_limit", "stop_loss_exit_price", "stop_profit", "stop_profit_pct", "stop_profit_limit", "stop_profit_exit_price", "stop_trailing", "stop_trailing_pct", "stop_trailing_limit",
              "stop_trailing_exit_price")

    def __init__(self, run, series, i):
        self._run, self._series, self._i = run, series, i
        self.symbol, self.session, self.config = series.symbol, run.sessions.setdefault(series.symbol, {}), run.config
        for k in self.ORDERS:
            setattr(self, k, None)

    def __getattr__(self, name):
        series = self.__dict__.get("_series")
        if series is not None and name in series.cols:
            return series.cols[name][:self._i + 1]
        raise AttributeError(f"Attribute {name!r} not found. Was {name!r} registered with pybroker.register_columns?")

    @property
    def bars(self):
        return self._i + 1

    @property
    def dt(self):
        return pd.Timestamp(self._series.date[self._i]).to_pydatetime()

    @property
    def _curr_date(self):
        return self._series.date[self._i]

    def _account(self, what):
        return to_decimal(getattr(self._run, what)())

    total_equity = property(lambda self: self._account("equity"))
    cash = property(lambda self: self._account("free"))
    total_market_value = property(lambda self: self._account("market"))
    total_margin = property(lambda self: self._account("margin"))
    win_rate = loss_rate = property(lambda self: Decimal(0))

    def pos(self, symbol=None, pos_type=None):
        p = self._run.positions.get(symbol or self.symbol)
        return p if p is not None and pos_type in (None, p.type) else None

    def long_pos(self, symbol=None):
        return self.pos(symbol, "long")

    def short_pos(self, symbol=None):
        return self.pos(symbol, "short")

    def positions(self, symbol=None, pos_type=None):
        return iter([p for s, p in self._run.positions.items() if symbol in (None, s) and pos_type in (None, p.type)])

    def long_positions(self, symbol=None):
        return self.positions(symbol, "long")

    def short_positions(self, symbol=None):
        return self.positions(symbol, "short")

    def orders(self):
        return iter(self._run.orders)

    def trades(self):
        return iter(self._run.trades)

    def calc_target_shares(self, target_size, price=None, cash=None):
        price = float(price) if price is not None else float(self._series.close[self._i])
        n = float(target_size) * (float(cash) if cash is not None else self._run.equity()) / price
        return to_decimal(n) if self.config.enable_fractional_shares else int(n)

    def indicator(self, name, symbol=None):
        s = self._run.series[symbol] if symbol else self._series
        return self._run.values(s, name)[:s.upto(self._series.date[self._i])]

    def preds(self, model_name, symbol=None):
        s = self._run.series[symbol] if symbol else self._series
        return self._run.predictions(s, model_name)[:s.upto(self._series.date[self._i])]

    def model(self, name, symbol=None):
        return self._run.trained.get((name, symbol or self.symbol))

    def foreign(self, symbol, col=None):
        s = self._run.series[symbol]
        n = s.upto(self._series.date[self._i])
        return s.cols[col][:n] if col else _bar_data(s.cols, n)

    def hyperparam(self, name):
        return HYPER[name]

    def sell_all_shares(self):
        p = self.long_pos()
        self.sell_shares = p.shares if p is not None else None

    def cover_all_shares(self):
        p = self.short_pos()
        self.buy_shares = p.shares if p is not None else None

    @property
    def cover_shares(self):
        return self.buy_shares

    @cover_shares.setter
    def cover_shares(self, n):
        self.buy_shares = n

    cover_fill_price = property(lambda self: self.buy_fill_price, lambda self, v: setattr(self, "buy_fill_price", v))
    cover_limit_price = property(lambda self: self.buy_limit_price, lambda self, v: setattr(self, "buy_limit_price", v))

    def cancel_stops(self, val=None, stop_type=None):
        p = val if isinstance(val, Position) else self._run.positions.get(val if isinstance(val, str) else self.symbol)
        if p is not None:
            p.stop = {k: v for k, v in p.stop.items() if stop_type is not None and k != stop_type.value}

    cancel_stop = cancel_stops

    def cancel_all_pending_orders(self, symbol=None):
        self._run.waiting = [w for w in self._run.waiting if symbol is not None and w["symbol"] != symbol]

    def to_result(self):
        return {k: getattr(self, k) for k in self.ORDERS}


class Series:
    """a symbol's bars"""

    def __init__(self, symbol, frame):
        frame = frame.sort_values("date").drop_duplicates("date", keep="last")
        self.symbol, self.date = symbol, pd.DatetimeIndex(frame["date"]).as_unit("ns").to_numpy()
        self.cols = {c: (self.date if c == "date" else frame[c].to_numpy(float) if c != "symbol" and pd.api.types.is_numeric_dtype(frame[c]) else frame[c].to_numpy()) for c in frame.columns if c != "symbol"}
        self.open, self.high, self.low, self.close = (self.cols[c] for c in ("open", "high", "low", "close"))
        self.at = {d: i for i, d in enumerate(self.date.tolist())}

    def upto(self, date) -> int:
        """the number of bars up to that date"""
        i = self.at.get(int(np.datetime64(date, "ns").astype("int64")))
        return i + 1 if i is not None else int(np.searchsorted(self.date, date, "right"))


class Run:
    """one backtest over one list of dates"""

    def __init__(self, config, series: dict, executions: list, hooks: dict):
        if len(RUNS) >= MAX_RUNS[0]:
            raise Stopped("enough runs of one file")
        self.config, self.series, self.executions, self.hooks = config, series, executions, hooks
        self.cash = self.first_cash = float(config.initial_cash)
        self.positions, self.sessions, self.waiting, self.orders, self.trades, self.fills = {}, {}, [], [], [], []
        self.known, self.trained, self.preds_, self.saw_ahead = {}, {}, {}, []
        self.stamps, self.values_, self.worst, self.finished, self.seq = [], [], [], False, 0
        self.asked = {}
        RUNS.append(self)

    # -- the account
    def market(self):
        return sum(p.close_ * p.units for p in self.positions.values() if p.type == "long")

    def margin(self):
        return sum(p.close_ * p.units for p in self.positions.values() if p.type == "short")

    def equity(self, price=lambda p: p.close_):
        return self.cash + sum(price(p) * p.units * (1 if p.type == "long" else -1) for p in self.positions.values())

    def free(self):
        """the cash without what a sale of borrowed shares has brought in"""
        return self.cash - sum(p.cost for p in self.positions.values() if p.type == "short")

    # -- indicators and models
    def values(self, s: Series, name: str):
        if (s.symbol, name) not in self.known:
            if name not in INDICATORS:
                raise ValueError(f"Indicator {name!r} not found.")
            ind, n = INDICATORS[name], len(s.date)
            x = ind.values(s.cols)
            for part in CUTS:        # [AS-OF]
                k = int(n * part)
                if k < 2:
                    continue
                y = ind.values(s.cols, k)
                a, b = x[k - 1], y[k - 1] if len(y) == k else np.nan
                if not (a == b or a != a and b != b or abs(a - b) <= 1e-9 * max(1.0, abs(a))):
                    self.saw_ahead.append(name)
                    x = np.array([np.nan] + [self._last(ind, s, j) for j in range(2, n + 1)])
                    break
            self.known[s.symbol, name] = x
        return self.known[s.symbol, name]

    @staticmethod
    def _last(ind, s, j):
        if j % 256 == 0 and STOP_AT[0]():
            raise Stopped("time limit")
        y = ind.values(s.cols, j)
        return y[-1] if len(y) else np.nan

    def _table(self, s: Series, names: list, a: int, b: int):
        return pd.DataFrame({"symbol": s.symbol, **{c: v[a:b] for c, v in s.cols.items()}, **{n: self.values(s, n)[a:b] for n in names}})

    def train(self, src: ModelSource, group: list, train: tuple, test: tuple):
        """group: one symbol's bars; those of all symbols of the model when it is pooled, whose function gets their names and their rows one below the other"""
        def before(s):
            return max(s.upto(train[0]) - 1, 0) if train else 0, s.upto(train[1]) if train else 0

        def after(s):
            return max(s.upto(test[0]) - 1, 0), s.upto(test[1])
        who = [s.symbol for s in group] if src.pooled else group[0].symbol
        if src.pretrained:
            made = src.fn(who, train[0] if train else None, train[1] if train else None, **src.kwargs)
        else:
            made = src.fn(who, *(pd.concat([self._table(s, src.indicators, *span(s)) for s in group], ignore_index=len(group) > 1) for span in (before, after)), **src.kwargs)
        for s in group:
            self.predict(src, s, made, *after(s))

    def predict(self, src: ModelSource, s: Series, made, c: int, d: int):
        m, cols = made if isinstance(made, tuple) else (made, src.indicators)
        x = self._table(s, src.indicators, 0, d)
        x = src.input_data_fn(x) if src.input_data_fn else x[list(cols)] if cols else x
        out = self.preds_.setdefault((s.symbol, src.name), np.full(len(s.date), np.nan))
        if d > c:
            part = x.iloc[c:d]
            good = part.notna().all(axis=1).to_numpy()
            if good.any():
                y = np.asarray(src.predict_fn(m, part[good]) if src.predict_fn else m.predict(part[good]))
                y = y.reshape(len(y), -1)
                if y.shape[1] > 1 and out.ndim == 1:
                    out = self.preds_[s.symbol, src.name] = np.full((len(s.date), y.shape[1]), np.nan)
                out[np.arange(c, d)[good]] = y if y.shape[1] > 1 else y[:, 0]
        self.trained[src.name, s.symbol] = m

    def predictions(self, s, name):
        if (s.symbol, name) not in self.preds_:
            raise ValueError(f"Model {name!r} not found for {s.symbol}.")
        return self.preds_[s.symbol, name]

    # -- fills
    def fill(self, s: Series, i: int, side: str, units: float, price: float, stop=None):
        """units bought or sold at a price: against what is held first, the rest opens"""
        date, symbol, mode = s.date[i], s.symbol, self.config.position_mode
        p, left = self.positions.get(symbol), units
        sign = 1 if side == "buy" else -1
        if p is not None and (p.type == "short") == (side == "buy"):
            n = min(left, p.units)
            pnl = (price - p.average) * n * (1 if p.type == "long" else -1)
            self.trades.append(types.SimpleNamespace(id=len(self.trades) + 1, type=p.type, symbol=symbol, entry_date=pd.Timestamp(p.entries[0].date), exit_date=pd.Timestamp(date), entry=round(p.average, 9),
                                                     exit=price, shares=n, pnl=pnl, return_pct=100 * pnl / (p.average * n), bars=p.bars, stop=stop))
            p.cost -= p.average * n
            p.units -= n
            self._book(s, i, side, n, price, sign)
            left -= n
            if p.units <= 1e-9:
                del self.positions[symbol]
                p = None
        kind = "long" if side == "buy" else "short"
        if left <= 1e-9 or stop is not None or mode is (PositionMode.SHORT_ONLY if kind == "long" else PositionMode.LONG_ONLY):
            return
        limit = self.config.max_long_positions if kind == "long" else self.config.max_short_positions
        if p is None and limit is not None and sum(q.type == kind for q in self.positions.values()) >= limit:
            return
        if kind == "long":      # no more than the money there is
            most = self.free() / price
            left = min(left, most if self.config.enable_fractional_shares else math.floor(most + 1e-9))
        if left <= 1e-9:
            return
        if p is None:
            self.seq += 1
            p = self.positions[symbol] = Position(symbol, kind, self.seq)
        p.units += left
        p.cost += left * price
        p.close_, p.at = price, i if p.at is None else p.at
        p.entries.append(Entry(len(self.orders) + 1, pd.Timestamp(date).to_pydatetime(), symbol, left, price, kind))
        self._book(s, i, side, left, price, sign)

    def _book(self, s, i, side, n, price, sign):
        self.cash -= sign * n * price
        self.orders.append(Order(len(self.orders) + 1, side, s.symbol, pd.Timestamp(s.date[i]), n, None, price))
        self.fills.append((s.symbol, int(s.date[i].astype("datetime64[s]").astype("int64")), sign * n, price))

    def price(self, s: Series, i: int, wanted) -> float:
        """[MARKET-FILL]"""
        name = wanted.value if isinstance(wanted, Enum) else "nobody" if wanted is None else "a function" if callable(wanted) else "a number"
        self.asked[name] = self.asked.get(name, 0) + 1
        if wanted is None or isinstance(wanted, Enum):
            return float(s.close[i] if wanted is PriceType.CLOSE else s.open[i])
        return float(wanted(s.symbol, _bar_data(s.cols, i + 1)) if callable(wanted) else wanted)

    def due(self, s: Series, i: int):
        mine = [w for w in self.waiting if w["symbol"] == s.symbol and w["i"] == i]
        self.waiting = [w for w in self.waiting if w["symbol"] != s.symbol or w["i"] > i]
        return mine

    def order(self, w):
        s, i, side = self.series[w["symbol"]], w["i"], w["side"]
        price = self.price(s, i, w["price"])
        if w["limit"] is not None:
            limit, own = float(w["limit"]), w["price"] is not None and not isinstance(w["price"], Enum)
            if side == "buy":
                price = price if price <= limit else limit if s.low[i] <= limit and not own else None
            else:
                price = price if price >= limit else limit if s.high[i] >= limit and not own else None
            if price is None:
                return
        price = min(max(price, float(s.low[i])), float(s.high[i]))
        before = self.positions.get(s.symbol)
        self.fill(s, i, side, w["units"], price)
        p = self.positions.get(s.symbol)
        if p is not None and p is not before and w["stops"]:
            p.stop = w["stops"]
        elif p is not None and w["stops"] and (p.type == "long") == (side == "buy"):
            p.stop = {**p.stop, **w["stops"]}

    def stops(self, s: Series, i: int):
        """[GAP-FILL] the stops of a position on a bar after its entry's bar, and on that one when it was opened at its open"""
        p = self.positions.get(s.symbol)
        if p is None or not p.stop:
            return
        up = 1.0 if p.type == "long" else -1.0
        side, entry, o = "sell" if up > 0 else "buy", p.average, s.open[i]
        worst, best = (s.low[i], s.high[i]) if up > 0 else (s.high[i], s.low[i])
        first = i == p.at
        level = []
        for kind in ("loss", "trailing", "profit"):
            if kind not in p.stop:
                continue
            points, pct, limit = p.stop[kind]
            from_ = entry if kind != "trailing" else (p.best if p.best is not None else entry)
            far = float(points) if points is not None else from_ * float(pct) / 100.0
            px = from_ + (up if kind == "profit" else -up) * far
            hit = (best - px) * up >= 0 if kind == "profit" else (px - worst) * up >= 0
            if hit:
                gap = not first and ((o - px) * up >= 0 if kind == "profit" else (px - o) * up >= 0)
                level.append((kind, o if gap else px, limit))
        p.best = max(p.best if p.best is not None else entry, s.high[i]) if up > 0 else min(p.best if p.best is not None else entry, s.low[i])
        for kind, px, limit in level:
            if limit is None or (px - float(limit)) * up >= 0:
                self.fill(s, i, side, p.units, float(px), stop=kind)
                return

    def bar(self, date, running: bool, last: bool):
        """everything of one date: orders due, stops, positions held long enough, then the functions"""
        here = [(s, s.at[date]) for s in self.series.values() if date in s.at]
        due = [w for s, i in here for w in self.due(s, i)]
        closing = [w for w in due if w["side"] == "sell" and self._held(w, "long") or w["side"] == "buy" and self._held(w, "short")]
        for w in closing:
            self.order(w)
        for s, i in here:
            p = self.positions.get(s.symbol)
            hold = p.stop.get("bar") if p is not None else None
            if hold is not None and i - p.at >= hold[0]:
                self.fill(s, i, "sell" if p.type == "long" else "buy", p.units, self.price(s, i, hold[1]), stop="bar")
        for w in sorted([w for w in due if w not in closing], key=lambda w: -(w["score"] if w["score"] is not None else 0.0)):
            self.order(w)
        for s, i in here:
            self.stops(s, i)
        low = {}
        for s, i in here:
            p = self.positions.get(s.symbol)
            if p is not None:
                p.bars, p.close_ = i - p.at, s.close[i]
                low[s.symbol] = s.low[i] if p.type == "long" else s.high[i]
                for e in p.entries:
                    e.bars = p.bars
        if last and self.config.exit_on_last_bar:
            for s, i in here:
                p = self.positions.get(s.symbol)
                if p is not None:
                    self.fill(s, i, "sell" if p.type == "long" else "buy", p.units, float(s.close[i]), stop="bar")
        self.stamps.append(date)
        self.values_.append(self.equity())
        self.worst.append(self.equity(lambda p: low.get(p.symbol, p.close_)))
        if not running or last:
            return
        ready = {}
        if self.hooks.get("before"):        # it sees the contexts of all symbols before any function of one
            ready = {s.symbol: ExecContext(self, s, i) for s, i in here if any(s.symbol in x["symbols"] and x["fn"] is not None for x in self.executions)}
            if ready:
                self.hooks["before"](ready)
        for x in self.executions:
            for s, i in here:
                if s.symbol in x["symbols"] and x["fn"] is not None:
                    ctx = ready.get(s.symbol) or ExecContext(self, s, i)
                    x["fn"](ctx)
                    ready[s.symbol] = ctx
        if self.hooks.get("rotation") and ready:
            self.rotate(ready, **self.hooks["rotation"])
        if self.hooks.get("sizes") and ready:
            self.hooks["sizes"](PosSizeContext(self, ready))
        if self.hooks.get("after") and ready:
            self.hooks["after"](ready)
        for ctx in ready.values():
            self.take(ctx)

    def rotate(self, ready: dict, worst_rank_held=None, sizer=None):
        """[ROTATION]"""
        told = RotationContext(ready)
        for kind, most, score in (("long", self.config.max_long_positions, "long_score"), ("short", self.config.max_short_positions, "short_score")):
            points = {s: getattr(c, score) if getattr(c, score) is not None else c.score if kind == "long" else None for s, c in ready.items()}
            order = sorted((s for s, x in points.items() if x is not None and x == x), key=lambda s: -float(points[s]))
            ranks = {s: i + 1 for i, s in enumerate(order)}
            setattr(told, kind + "_ranks", ranks)
            if not most or not ranks:
                continue
            held = [s for s, p in self.positions.items() if p.type == kind]
            for c in ready.values():
                if (kind == "long" or not self.config.max_long_positions):
                    c.buy_shares = c.sell_shares = None
            keep = [s for s in held if s not in ready or ranks.get(s, math.inf) <= (worst_rank_held or most)]
            for s in held:
                if s not in keep:
                    ready[s].sell_all_shares() if kind == "long" else ready[s].cover_all_shares()
            for s in [s for s in order if s not in held][:max(0, most - len(keep))]:
                if ranks[s] <= (worst_rank_held or most):
                    setattr(ready[s], "buy_shares" if kind == "long" else "sell_shares", ready[s].calc_target_shares(1.0 / most))
        if sizer is not None:
            sizer(told)

    def _held(self, w, kind):
        p = self.positions.get(w["symbol"])
        return p is not None and p.type == kind

    def take(self, ctx: ExecContext):
        """the orders a context holds"""
        s, i, c = ctx._series, ctx._i, self.config
        stops = {}
        if ctx.hold_bars is not None:
            if ctx.hold_bars < 1:
                raise ValueError("hold_bars must be greater than 0.")
            stops["bar"] = (int(ctx.hold_bars), ctx.sell_fill_price if ctx.buy_shares else ctx.buy_fill_price)
        for kind in ("loss", "profit", "trailing"):
            points, pct = getattr(ctx, f"stop_{kind}"), getattr(ctx, f"stop_{kind}_pct")
            if points is not None or pct is not None:
                stops[kind] = (points, pct, getattr(ctx, f"stop_{kind}_limit"))
        both = [("sell", ctx.sell_shares, c.sell_delay, ctx.sell_fill_price, ctx.sell_limit_price, ctx.short_score), ("buy", ctx.buy_shares, c.buy_delay, ctx.buy_fill_price, ctx.buy_limit_price, ctx.long_score)]
        orders = [x for x in both if x[1]]
        if not orders:
            p = self.positions.get(s.symbol)
            if stops and p is None and not self.hooks.get("rotation"):
                raise ValueError("Either buy_shares or sell_shares must be set when a stop is set.")
            if stops and p is not None:
                p.stop = {**p.stop, **stops}
            return
        if len(orders) == 2:
            raise ValueError("For each bar, only one of buy_shares or sell_shares can be set.")
        side, units, delay, price, limit, score = orders[0]
        if float(units) < 0:
            raise ValueError(f"{side}_shares must be greater than 0.")
        if i + delay < len(s.date):
            score = score if score is not None else ctx.score
            self.waiting.append({"symbol": s.symbol, "i": i + delay, "side": side, "units": float(units), "price": price, "limit": limit, "score": float(score) if score is not None else None, "stops": stops})


class RotationContext:
    def __init__(self, ctxs: dict):
        self.ctxs, self.long_ranks, self.short_ranks = ctxs, {}, {}


class PosSizeContext:
    """the orders of one bar before they are placed"""

    def __init__(self, run: Run, ready: dict):
        self.config, self.sessions, self.cash, self.total_equity = run.config, run.sessions, to_decimal(run.free()), to_decimal(run.equity())
        self._signals = [types.SimpleNamespace(id=i, symbol=c.symbol, shares=getattr(c, side + "_shares"), score=c.score, bar_data=_bar_data(c._series.cols, c._i + 1), type=side, ctx=c)
                         for i, (c, side) in enumerate((c, side) for c in ready.values() for side in ("buy", "sell") if getattr(c, side + "_shares"))]

    def signals(self, signal_type=None):
        return iter([s for s in self._signals if signal_type in (None, s.type)])

    def set_shares(self, signal, shares):
        signal.shares = shares
        setattr(signal.ctx, signal.type + "_shares", shares)


class _Metrics(types.SimpleNamespace):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return float("nan")


class TestResult:
    __test__ = False

    def __init__(self, run: Run, start, end):
        self.start_date, self.end_date, self.signals, self.stops, self.bootstrap = start, end, None, None, None
        if getattr(run.config, "return_signals", False):
            named = {s: [n for x in run.executions if s in x["symbols"] for n in x["indicators"]] for s in run.series}
            self.signals = {s: pd.DataFrame({"date": run.series[s].date, **{n: run.values(run.series[s], n) for n in dict.fromkeys(v)}}) for s, v in named.items()}
        t = pd.DataFrame([vars(x) for x in run.trades], columns=["id", "type", "symbol", "entry_date", "exit_date", "entry", "exit", "shares", "pnl", "return_pct", "bars", "stop"])
        t["agg_pnl"], t["pnl_per_bar"], t["mae"], t["mfe"] = t["pnl"].cumsum(), t["pnl"] / t["bars"].clip(lower=1), np.nan, np.nan
        self.trades = t.set_index("id")
        if self.bootstrap is None:
            self.bootstrap = types.SimpleNamespace(conf_intervals=pd.DataFrame(columns=["lower", "upper"]), drawdown_conf=pd.DataFrame(columns=["amount", "percent"]), profit_factor=None, sharpe=None, drawdown=None)
        self.orders = pd.DataFrame([vars(o) for o in run.orders], columns=["id", "type", "symbol", "date", "shares", "limit_price", "fill_price", "fees"]).set_index("id")
        idx = pd.DatetimeIndex(np.array(run.stamps, "datetime64[ns]"), name="date")
        eq = pd.Series(run.values_, index=idx, dtype=float)
        self.portfolio = pd.DataFrame({"cash": np.nan, "equity": eq, "margin": 0.0, "market_value": eq, "pnl": eq - run.first_cash, "unrealized_pnl": 0.0, "fees": 0.0})
        self.positions = pd.DataFrame(columns=["long_shares", "short_shares", "close", "equity", "market_value", "margin", "unrealized_pnl"])
        r, dd = eq.pct_change().dropna(), eq - eq.cummax()
        sd, per = float(r.std()) if len(r) > 1 else 0.0, float(getattr(run.config, "bars_per_year", None) or 1) ** 0.5
        down = float(np.sqrt(np.mean(np.minimum(r, 0.0) ** 2))) if len(r) else 0.0
        win, loss = t["pnl"][t["pnl"] > 0], t["pnl"][t["pnl"] < 0]
        n = len(t)

        def pick(rows, column, what):
            return float(getattr(t.loc[rows.index, column], what)()) if len(rows) else 0.0

        def row(rows):
            """the longest run of trades of that kind"""
            is_, best, now = t.index.isin(rows.index), 0, 0
            for x in is_:
                now = now + 1 if x else 0
                best = max(best, now)
            return best
        below = dd / eq.cummax() * 100 if len(eq) else dd
        fit = np.corrcoef(np.arange(len(eq)), eq)[0, 1] ** 2 if len(eq) > 2 and float(eq.std()) > 0 else 0.0
        ulcer = float(np.sqrt(np.mean(below ** 2))) if len(eq) else 0.0
        self.metrics = _Metrics(avg_profit_pct=pick(win, "return_pct", "mean"), avg_loss_pct=pick(loss, "return_pct", "mean"), largest_win_pct=pick(win, "return_pct", "max"), largest_loss_pct=pick(loss, "return_pct", "min"),
                                largest_win_bars=pick(win, "bars", "max"), largest_loss_bars=pick(loss, "bars", "max"), avg_winning_trade_bars=pick(win, "bars", "mean"), avg_losing_trade_bars=pick(loss, "bars", "mean"),
                                max_wins=row(win), max_losses=row(loss), ulcer_index=ulcer, upi=float(r.mean() * 100) / ulcer if ulcer else 0.0, equity_r2=float(fit), std_error=float(eq.std()) if len(eq) > 1 else 0.0,
                                annual_std_error=None, annual_volatility_pct=None, trade_count=n, initial_market_value=run.first_cash, end_market_value=float(eq.iloc[-1]) if len(eq) else run.first_cash, total_pnl=float(t["pnl"].sum()), unrealized_pnl=0.0,
                                total_return_pct=100 * float(t["pnl"].sum()) / run.first_cash, total_profit=float(win.sum()), total_loss=float(loss.sum()), total_fees=0.0, max_drawdown=float(dd.min()) if len(eq) else 0.0,
                                max_drawdown_pct=float((dd / eq.cummax()).min() * 100) if len(eq) else 0.0, max_drawdown_date=dd.idxmin() if len(eq) else None, win_rate=100 * len(win) / n if n else 0.0, loss_rate=100 * len(loss) / n if n else 0.0,
                                winning_trades=len(win), losing_trades=len(loss), avg_pnl=float(t["pnl"].mean()) if n else 0.0, avg_return_pct=float(t["return_pct"].mean()) if n else 0.0,
                                avg_trade_bars=float(t["bars"].mean()) if n else 0.0, avg_profit=float(win.mean()) if len(win) else 0.0, avg_loss=float(loss.mean()) if len(loss) else 0.0,
                                largest_win=float(win.max()) if len(win) else 0.0, largest_loss=float(loss.min()) if len(loss) else 0.0, sharpe=float(r.mean()) / sd * per if sd else 0.0,
                                sortino=float(r.mean()) / down * per if down else 0.0, profit_factor=float(win.sum() / -loss.sum()) if len(loss) else 0.0, calmar=float("nan"), annual_return_pct=None)
        self.metrics_df = pd.DataFrame(list(vars(self.metrics).items()), columns=["name", "value"])


class Strategy:
    def __init__(self, data_source, start_date=None, end_date=None, config=None, **kwargs):
        self._data_source, self._start_date, self._end_date, self._config = data_source, start_date, end_date, config or StrategyConfig()
        self._executions, self._hooks = [], {}

    def add_execution(self, fn, symbols, models=None, indicators=None, **kwargs):
        def several(x):
            return [] if x is None else list(x) if isinstance(x, (list, tuple, set, frozenset)) else [x]
        if kwargs.get("intervals"):
            raise NotImplementedError("an execution on several intervals is not here")
        self._executions.append({"fn": fn, "symbols": sorted(several(symbols), key=str) if isinstance(symbols, (set, frozenset)) else several(symbols), "models": several(models),
                                 "indicators": [i.name if isinstance(i, Indicator) else i for i in several(indicators)]})

    def clear_executions(self):
        self._executions.clear()

    def set_slippage_model(self, slippage_model):
        pass

    def set_before_exec(self, fn):
        self._hooks["before"] = fn

    def set_after_exec(self, fn):
        self._hooks["after"] = fn

    def set_pos_size_handler(self, fn):
        self._hooks["sizes"] = fn

    def set_max_long_positions(self, n):
        self._config.max_long_positions = n

    def set_max_short_positions(self, n):
        self._config.max_short_positions = n

    def enable_rotation(self, worst_rank_held=None, sizer=None, **kwargs):
        self._hooks["rotation"] = {"worst_rank_held": worst_rank_held, "sizer": sizer}

    def _bars(self, timeframe):
        names = list(dict.fromkeys(s for x in self._executions for s in x["symbols"]))
        d = self._data_source
        if isinstance(d, pd.DataFrame):
            d = FRAME[0](d.reset_index(drop="date" in d.columns))
        else:
            d = d.query(names, self._start_date, self._end_date, timeframe)
        lack = [c for c in BASE[:6] if c not in d.columns]
        if lack:
            raise ValueError(f"DataFrame is missing required columns: {lack!r}")
        d = d.copy()
        at = pd.to_datetime(d["date"])
        d["date"] = at.dt.tz_localize(None) if at.dt.tz is not None else at
        keep = [c for c in d.columns if c in BASE or c in CUSTOM]
        return {s: Series(s, g[keep]) for s, g in d.dropna(subset=["open", "high", "low", "close"]).groupby("symbol", sort=False) if s in names}

    def walkforward(self, windows, lookahead=1, start_date=None, end_date=None, timeframe="", between_time=None, days=None, train_size=0.5, shuffle=False, warmup=None, **kwargs):
        if not self._executions:
            raise ValueError("No executions were added.")
        run = Run(self._config, self._bars(timeframe), self._executions, self._hooks)
        dates = sorted({d for s in run.series.values() for d in s.at})
        if not dates:
            raise ValueError("DataSource did not return any data.")
        n, sources = len(dates), list({id(m): m for x in self._executions for m in x["models"]}.values())
        part = float(train_size) if sources else 0.0
        test = n / (windows + part / (1.0 - part)) if 0 <= part < 1 else n / windows
        lead = n - test * windows
        starts = [int(round(lead + k * test)) for k in range(windows + 1)]
        stamp = [np.datetime64(d, "ns") for d in dates]
        try:
            for k in range(windows):
                a, b = starts[k], starts[k + 1]
                if a >= b:
                    continue
                for m in sources:
                    group = [run.series[name] for name in dict.fromkeys(s for x in self._executions if m in x["models"] for s in x["symbols"]) if name in run.series]
                    t1 = a - int(lookahead)
                    for some in [group] if m.pooled and group else [[s] for s in group]:
                        run.train(m, some, (stamp[max(0, int(round(a - lead)))], stamp[t1]) if t1 > 0 else None, (stamp[a], stamp[b - 1]))
                for j in range(a, b):
                    if STOP_AT[0]():
                        raise Stopped("time limit")
                    run.bar(dates[j], j - starts[0] >= (warmup or 0) - 1, j == n - 1)
            run.finished = True
        finally:
            run.stamps = [np.datetime64(d, "ns") for d in run.stamps]
        return TestResult(run, stamp[0], stamp[-1])

    def optimize(self, *args, **kwargs):
        """the settings' defaults, once: a search belongs to whoever reads the result"""
        done = self.backtest()
        return types.SimpleNamespace(best_params=dict(HYPER), best_score=None, best_result=done, result=done, trials=[], results_df=pd.DataFrame([dict(HYPER)]))

    def backtest(self, start_date=None, end_date=None, timeframe="", between_time=None, days=None, lookahead=1, train_size=0, shuffle=False, calc_bootstrap=False, disable_parallel=False, warmup=None, **kwargs):
        return self.walkforward(windows=1, lookahead=lookahead, timeframe=timeframe, train_size=train_size or (0.5 if any(not m.pretrained for x in self._executions for m in x["models"]) else 0), warmup=warmup)


def _nothing(*args, **kwargs):
    return None


def modules() -> dict:
    names = {k: v for k, v in globals().items() if not k.startswith("_") and (inspect.isclass(v) or inspect.isfunction(v)) and v.__module__ == __name__ and k not in ("Series", "Run", "Stopped", "modules", "install")}
    quiet = {n: _nothing for n in ("disable_logging", "enable_logging", "disable_progress_bar", "enable_progress_bar", "enable_data_source_cache", "disable_data_source_cache", "clear_data_source_cache", "enable_indicator_cache",
                                   "disable_indicator_cache", "clear_indicator_cache", "enable_model_cache", "disable_model_cache", "clear_model_cache", "enable_caches", "disable_caches", "clear_caches", "set_parallel")}
    names.update(quiet, clear_params=PARAMS.clear)
    out = {}
    for path in ("", "common", "config", "context", "data", "indicator", "model", "portfolio", "strategy", "vect", "scope", "cache", "slippage", "eval", "ext", "ext.data"):
        m = out["pybroker" + ("." + path if path else "")] = types.ModuleType("pybroker" + ("." + path if path else ""))
        m.__path__, m.__file__ = [], "pybroker"
        m.__dict__.update(names)
    out["pybroker"].__version__ = "1.2.11"
    out["pybroker.slippage"].__dict__.update(SlippageModel=object, FixedSlippageModel=_Any, RandomSlippageModel=_Any, VolatilitySlippageModel=_Any, VolumeSlippageModel=_Any)
    out["pybroker"].__dict__.update(FixedSlippageModel=_Any, RandomSlippageModel=_Any)
    for name, m in out.items():
        above, _, last = name.rpartition(".")
        if above and last not in ("indicator", "model"):
            setattr(out[above], last, m)
    return out


class _Any:
    def __init__(self, *args, **kwargs):
        pass


def install():
    sys.modules.update(modules())


_ = dt_
