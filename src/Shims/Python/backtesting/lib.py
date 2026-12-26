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
"""backtesting.lib: crossover / cross / barssince / quantile, resample_apply, SignalStrategy, TrailingStrategy,
FractionalBacktest, MultiBacktest, compute_stats; plot_heatmaps draws nothing in QuantroLean."""
from __future__ import annotations

import inspect
import warnings
from collections import OrderedDict
from itertools import count
from numbers import Number
from typing import Callable, Optional, Sequence, Union

import numpy as np
import pandas as pd

from ._stats import compute_stats as _compute_stats
from ._util import _Array, _as_str
from .backtesting import Backtest, Strategy

__all__ = ["OHLCV_AGG", "TRADES_AGG", "barssince", "cross", "crossover", "quantile", "compute_stats",
           "plot_heatmaps", "random_ohlc_data", "resample_apply", "SignalStrategy", "TrailingStrategy",
           "FractionalBacktest", "MultiBacktest"]

OHLCV_AGG = OrderedDict((("Open", "first"), ("High", "max"), ("Low", "min"), ("Close", "last"), ("Volume", "sum")))
TRADES_AGG = OrderedDict((("Size", "sum"), ("EntryBar", "first"), ("ExitBar", "last"), ("EntryPrice", "mean"),
                          ("ExitPrice", "mean"), ("PnL", "sum"), ("ReturnPct", "mean"), ("EntryTime", "first"),
                          ("ExitTime", "last"), ("Duration", "sum")))


def barssince(condition: Sequence[bool], default=np.inf) -> int:
    """bars since `condition` was last true (0 = on the last bar), else `default`"""
    for k, flag in enumerate(reversed(condition)):
        if flag:
            return k
    return default


def _pair(x):
    if isinstance(x, pd.Series):
        return x.values
    if isinstance(x, Number):
        return (x, x)
    return x


def crossover(series1: Sequence, series2: Sequence) -> bool:
    """true when series1 was below series2 on the previous bar and is above it on the last one"""
    a, b = _pair(series1), _pair(series2)
    try:
        return bool(a[-2] < b[-2] and a[-1] > b[-1])
    except IndexError:
        return False


def cross(series1: Sequence, series2: Sequence) -> bool:
    """true when the two series just crossed, either way"""
    return crossover(series1, series2) or crossover(series2, series1)


def quantile(series: Sequence, quantile: Union[None, float] = None):
    """quantile None: the share of the earlier values below the last one; else the value at that quantile"""
    if quantile is None:
        try:
            last, before = series[-1], series[:-1]
            return np.mean(before < last)
        except IndexError:
            return np.nan
    assert 0 <= quantile <= 1, "quantile must be within [0, 1]"
    return np.nanpercentile(series, quantile * 100)


def compute_stats(*, stats: pd.Series, data: pd.DataFrame, trades: pd.DataFrame = None,
                  risk_free_rate: float = 0.) -> pd.Series:
    """the statistics again, for a subset of the trades or another risk-free rate"""
    equity = stats._equity_curve.Equity
    if trades is None:
        trades = stats._trades
    else:
        equity = equity.copy()
        equity[:] = stats._equity_curve.Equity.iloc[0]
        for t in trades.itertuples(index=False):
            equity.iloc[t.EntryBar:] += t.PnL
    return _compute_stats(trades=trades, equity=equity.values, ohlc_data=data, risk_free_rate=risk_free_rate,
                          strategy_instance=stats._strategy)


def plot_heatmaps(heatmap: pd.Series, agg: Union[str, Callable] = "max", *, ncols: int = 3, plot_width: int = 1200,
                  filename: str = "", open_browser: bool = True):
    """QuantroLean draws no heatmaps: returns None"""
    return None


def random_ohlc_data(example_data: pd.DataFrame, *, frac=1., random_state: Optional[int] = None):
    """endless frames of random bars with the bar-to-bar changes of `example_data` (sampled with replacement)"""
    if len(example_data.columns.intersection({"Open", "High", "Low", "Close"})) != 4:
        raise ValueError("`data` must be a pandas.DataFrame with columns 'Open', 'High', 'Low', 'Close'")
    rng = np.random.default_rng(random_state)
    cols = ["Open", "High", "Low", "Close"]
    rel = example_data[cols].div(example_data["Close"].shift(), axis=0).iloc[1:]
    step = example_data["Close"].pct_change().iloc[1:].values
    n = max(1, int(round(len(rel) * frac)))
    while True:
        pick = rng.integers(0, len(rel), n)
        closes = example_data["Close"].iloc[0] * np.cumprod(1 + step[pick])
        prev = np.concatenate(([example_data["Close"].iloc[0]], closes[:-1]))
        df = pd.DataFrame(rel.values[pick] * prev[:, None], columns=cols,
                          index=example_data.index[1:n + 1] if n <= len(rel) else pd.RangeIndex(n))
        df["Close"] = closes
        if "Volume" in example_data:
            df["Volume"] = example_data["Volume"].iloc[1:].values[pick]
        yield df


def resample_apply(rule: str, func: Optional[Callable[..., Sequence]], series, *args, agg=None, **kwargs):
    """apply func to `series` resampled to `rule` (bars labelled with their end) and spread the result back over
    the series' index (forward filled); inside Strategy.init the result is declared with Strategy.I"""
    if func is None:
        def func(x, *_, **__):
            return x
    assert callable(func), "resample_apply(func=) must be callable"
    if not isinstance(series, (pd.Series, pd.DataFrame)):
        assert isinstance(series, _Array) and isinstance(series._opts.get("index"), pd.DatetimeIndex), \
            "resample_apply(series=) must be `pd.Series`, `pd.DataFrame`, or a `Strategy.data.*` array"
        series = series.s
    if agg is None:
        if isinstance(series, pd.DataFrame):
            agg = {c: OHLCV_AGG.get(c, "last") for c in series.columns}
        else:
            agg = OHLCV_AGG.get(getattr(series, "name", ""), "last")
    resampled = series.resample(rule, label="right").agg(agg).dropna()
    resampled.name = _as_str(series) + "[" + rule + "]"

    declare = None
    frame = inspect.currentframe()
    for _ in range(4):
        frame = frame.f_back if frame else None
        if frame is None:
            break
        owner = frame.f_locals.get("self")
        if isinstance(owner, Strategy):
            declare = owner.I
            break
    if declare is None:
        def declare(f, *a, **kw):
            return f(*a, **kw)

    def wrap(res, *a, **kw):
        out = func(res, *a, **kw)
        if not isinstance(out, (pd.DataFrame, pd.Series)):
            out = np.asarray(out)
            if out.ndim == 1:
                out = pd.Series(out, name=res.name)
            elif out.ndim == 2:
                out = pd.DataFrame(out.T)
        if not isinstance(out.index, pd.DatetimeIndex):
            out.index = res.index
        return out.reindex(index=series.index.union(res.index), method="ffill").reindex(series.index)

    wrap.__name__ = getattr(func, "__name__", "func")
    return declare(wrap, resampled, *args, **kwargs)


class SignalStrategy(Strategy):
    """trades on signal arrays set in init() with set_signal(entry_size, exit_portion)"""

    __entry_signal = (0,)
    __exit_signal = (False,)

    def set_signal(self, entry_size: Sequence[float], exit_portion: Sequence[float] = None, *, plot: bool = True):
        """entry_size > 0 buys that size, < 0 sells; exit_portion > 0 closes that portion of the long trades,
        < 0 of the short ones"""
        self.__entry_signal = self.I(lambda: pd.Series(entry_size, dtype=float).replace(0, np.nan).values,
                                     name="entry size", plot=plot, overlay=False, scatter=True, color="black")
        if exit_portion is not None:
            self.__exit_signal = self.I(lambda: pd.Series(exit_portion, dtype=float).replace(0, np.nan).values,
                                        name="exit portion", plot=plot, overlay=False, scatter=True, color="black")

    # no init() here: it stays abstract, and super().init() of a subclass reaches the next base (TrailingStrategy ...)

    def next(self):
        super().next()
        portion = self.__exit_signal[-1]
        if portion > 0:
            for t in self.trades:
                if t.is_long:
                    t.close(portion)
        elif portion < 0:
            for t in self.trades:
                if t.is_short:
                    t.close(-portion)
        size = self.__entry_signal[-1]
        if size > 0:
            self.buy(size=size)
        elif size < 0:
            self.sell(size=-size)


class TrailingStrategy(Strategy):
    """moves each trade's stop-loss behind the close by a multiple of the average true range (6 by default)"""

    __n_atr = 6.
    __atr = None

    def init(self):
        super().init()
        self.set_atr_periods()

    def set_atr_periods(self, periods: int = 100):
        high, low = self.data.High, self.data.Low
        prev = pd.Series(self.data.Close).shift(1)
        tr = np.max([high - low, (prev - high).abs(), (prev - low).abs()], axis=0)
        self.__atr = pd.Series(tr).rolling(periods).mean().bfill().values

    def set_trailing_sl(self, n_atr: float = 6):
        self.__n_atr = n_atr

    def set_trailing_pct(self, pct: float = .05):
        assert 0 < pct < 1, "Need pct= as rate, i.e. 5% == 0.05"
        self.set_trailing_sl(np.mean(self.data.Close * pct / self.__atr))

    def next(self):
        super().next()
        i = len(self.data) - 1
        for t in self.trades:
            if t.is_long:
                t.sl = max(t.sl or -np.inf, self.data.Close[i] - self.__atr[i] * self.__n_atr)
            else:
                t.sl = min(t.sl or np.inf, self.data.Close[i] + self.__atr[i] * self.__n_atr)


class FractionalBacktest(Backtest):
    """a Backtest that trades whole multiples of `fractional_unit` (default one satoshi, 1e-8)"""

    def __init__(self, data, *args, fractional_unit=1 / 100e6, **kwargs):
        if "satoshi" in kwargs:
            warnings.warn("Parameter `FractionalBacktest(..., satoshi=)` is deprecated. Use "
                          "`FractionalBacktest(..., fractional_unit=)`.", category=DeprecationWarning, stacklevel=2)
            fractional_unit = 1 / kwargs.pop("satoshi")
        self._fractional_unit = fractional_unit
        super().__init__(data, *args, **kwargs)

    def run(self, **kwargs) -> pd.Series:
        # the data is kept in whole units; only this run trades in fractional units (Backtest.run(bt) called
        # directly runs on whole units, as a plain Backtest)
        whole = self._data
        data = whole.copy()
        data[["Open", "High", "Low", "Close"]] *= self._fractional_unit
        data["Volume"] /= self._fractional_unit
        self._data = data
        try:
            result = super().run(**kwargs)
        finally:
            self._data = whole
        trades = result["_trades"]
        trades["Size"] *= self._fractional_unit
        trades[["EntryPrice", "ExitPrice", "TP", "SL"]] /= self._fractional_unit
        for ind in result["_strategy"]._indicators:
            if ind._opts.get("overlay"):
                ind /= self._fractional_unit
        return result


class MultiBacktest:
    """the same strategy on several data frames: run() gives a DataFrame of statistics, one column per frame"""

    def __init__(self, df_list, strategy_cls, **kwargs):
        self._dfs = df_list
        self._strategy = strategy_cls
        self._bt_kwargs = kwargs

    def run(self, **kwargs):
        results = [Backtest(df, self._strategy, **self._bt_kwargs).run(**kwargs) for df in self._dfs]
        return pd.DataFrame(dict(zip(count(), results)))

    def optimize(self, **kwargs) -> pd.DataFrame:
        heats = []
        for df in self._dfs:
            _, heat = Backtest(df, self._strategy, **self._bt_kwargs).optimize(return_heatmap=True, **kwargs)
            heats.append(heat)
        return pd.DataFrame(dict(zip(count(), heats)))


def __getattr__(name):
    """[AUTHOR-SLIPS] `from backtesting.lib import crossunder`: the library only has crossover"""
    if name in ("crossunder", "crossbelow", "crossabove"):
        from quantrolean_shims import slips
        if slips.asked(f"backtesting.lib.{name}"):
            return crossover if name == "crossabove" else lambda series1, series2: crossover(series2, series1)
    raise AttributeError(f"module 'backtesting.lib' has no attribute '{name}'")
