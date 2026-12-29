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
"""vectorbtpro's indicators: vectorbt's factory in PRO's words, and the built-in indicators with PRO's names of the averages (wtype)"""
from __future__ import annotations

import numpy as np
import pandas as pd

import vectorbt as _vbt
from vectorbt import _metrics as M


def _by_column(function):
    """a function of single columns on the 2-D arrays the factory hands out"""
    def call(*arrays, **params):
        wide = [a for a in arrays if isinstance(a, np.ndarray) and a.ndim == 2]
        rest = [a for a in arrays if not (isinstance(a, np.ndarray) and a.ndim == 2)]
        parts = [function(*(a[:, i] for a in wide), *rest, **params) for i in range(wide[0].shape[1])]
        if isinstance(parts[0], tuple):
            return tuple(np.column_stack([p[k] for p in parts]) for k in range(len(parts[0])))
        return np.column_stack(parts)
    return call


class IndicatorFactory(_vbt.IndicatorFactory):
    _known: dict = {}

    def _make(self, *args, **kwargs):
        made = super()._make(*args, **kwargs)
        made.short_name = self.short_name
        return made

    @classmethod
    def register_custom_indicator(cls, indicator, name=None, **kwargs):
        cls._known[str(name or getattr(indicator, "_short_name", "")).rpartition(":")[2].upper()] = indicator

    @classmethod
    def get_indicator(cls, name, **kwargs):
        from .._more import indicator
        return indicator(name)

    def with_apply_func(self, apply_func, *args, takes_1d=False, **defaults):
        function = apply_func
        drop = ("jitted_loop", "kwargs_as_args", "execute_kwargs", "cache_pd", "keep_pd", "to_2d", "pass_packed", "param_settings", "jit_kwargs")
        return self.from_apply_func(_by_column(function) if takes_1d else function, *args, **{k: v for k, v in defaults.items() if k not in drop})

    def with_custom_func(self, custom_func, *args, **defaults):
        return self.from_custom_func(custom_func, *args, **defaults)

    @classmethod
    def from_expr(cls, *args, **kwargs):
        raise NotImplementedError("IndicatorFactory.from_expr is not supported by the shim")

    @staticmethod
    def list_indicators(pattern=None, **kwargs):
        return ["talib:" + n for n in _vbt.IndicatorFactory.get_talib_indicators()]


def _average(a, window, wtype="simple"):
    kind, w = str(wtype).lower(), int(window)
    frame = pd.DataFrame(a)
    if kind in ("simple", "0"):
        return M.rolling_mean(np.asarray(a, dtype=float), w)
    if kind in ("exp", "2"):
        return frame.ewm(span=w, adjust=False, min_periods=w).mean().to_numpy()
    if kind in ("wilder", "3"):
        return frame.ewm(alpha=1 / w, adjust=False, min_periods=w).mean().to_numpy()
    if kind in ("weighted", "1"):
        weights = np.arange(1, w + 1) / (w * (w + 1) / 2)
        return frame.rolling(w).apply(lambda x: float(np.dot(x, weights)), raw=True).to_numpy()
    raise NotImplementedError(f"wtype {wtype!r} is not supported by the shim")


def _rsi(close, window, wtype):
    move = np.diff(close, axis=0, prepend=np.nan)
    up, down = np.where(np.isnan(move), np.nan, np.maximum(move, 0)), np.where(np.isnan(move), np.nan, np.maximum(-move, 0))
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100 - 100 / (1 + _average(up, window, wtype) / _average(down, window, wtype))


def _true_range(high, low, close):
    before = np.vstack([np.full((1, close.shape[1]), np.nan), close[:-1]])
    return np.fmax(high - low, np.fmax(np.abs(high - before), np.abs(low - before)))


def _atr(high, low, close, window, wtype):
    tr = _true_range(high, low, close)
    return tr, _average(tr, window, wtype)


def _bbands(close, window, wtype, alpha):
    middle = _average(close, window, wtype)
    dev = pd.DataFrame(close).rolling(int(window)).std(ddof=0).to_numpy()
    up, low = middle + alpha * dev, middle - alpha * dev
    with np.errstate(divide="ignore", invalid="ignore"):
        return up, middle, low, (close - low) / (up - low), (up - low) / middle


def _macd(close, fast_window, slow_window, signal_window, wtype):
    line = _average(close, fast_window, wtype) - _average(close, slow_window, wtype)
    signal = _average(line, signal_window, wtype)
    return line, signal, line - signal


def _stoch(high, low, close, fast_k_window, slow_k_window, slow_d_window, wtype):
    top, bottom = pd.DataFrame(high).rolling(int(fast_k_window)).max().to_numpy(), pd.DataFrame(low).rolling(int(fast_k_window)).min().to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        fast = 100 * (close - bottom) / (top - bottom)
    slow = _average(fast, slow_k_window, wtype)
    return fast, slow, _average(slow, slow_d_window, wtype)


def _supertrend(high, low, close, period, multiplier):
    band = multiplier * _average(_true_range(high, low, close), period, "wilder")
    middle = (high + low) / 2
    upper, lower = middle + band, middle - band
    trend, side = np.full(close.shape, np.nan), np.ones(close.shape)
    for c in range(close.shape[1]):
        up, dn, d = np.nan, np.nan, 1
        for i in range(len(close)):
            if np.isnan(upper[i, c]):
                continue
            x = close[i, c]
            before = close[i - 1, c] if i else np.nan
            up = upper[i, c] if not up == up or upper[i, c] < up or before > up else up
            dn = lower[i, c] if not dn == dn or lower[i, c] > dn or before < dn else dn
            d = 1 if x > up else -1 if x < dn else d
            trend[i, c], side[i, c] = (dn, 1) if d == 1 else (up, -1)
    return trend, side, np.where(side == 1, trend, np.nan), np.where(side == -1, trend, np.nan)


def _adx(high, low, close, window, wtype):
    up, down = np.diff(high, axis=0, prepend=np.nan), -np.diff(low, axis=0, prepend=np.nan)
    plus = np.where(np.isnan(up), np.nan, np.where((up > down) & (up > 0), up, 0))
    minus = np.where(np.isnan(up), np.nan, np.where((down > up) & (down > 0), down, 0))
    with np.errstate(divide="ignore", invalid="ignore"):
        tr = _average(_true_range(high, low, close), window, wtype)
        pdi, mdi = 100 * _average(plus, window, wtype) / tr, 100 * _average(minus, window, wtype) / tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    return pdi, mdi, dx, _average(dx, window, wtype)


def _obv(close, volume):
    move = np.sign(np.diff(close, axis=0, prepend=close[:1]))
    return np.cumsum(move * volume, axis=0)


def _make(name, inputs, params, outputs, function):
    return IndicatorFactory(class_name=name, short_name=name.lower(), input_names=inputs, param_names=list(params), output_names=outputs).from_apply_func(
        function, **params)


MA = _make("MA", ["close"], {"window": 14, "wtype": "simple"}, ["ma"], _average)
RSI = _make("RSI", ["close"], {"window": 14, "wtype": "wilder"}, ["rsi"], _rsi)
ATR = _make("ATR", ["high", "low", "close"], {"window": 14, "wtype": "wilder"}, ["tr", "atr"], _atr)
BBANDS = _make("BBANDS", ["close"], {"window": 14, "wtype": "simple", "alpha": 2}, ["upper", "middle", "lower", "percent_b", "bandwidth"], _bbands)
MACD = _make("MACD", ["close"], {"fast_window": 12, "slow_window": 26, "signal_window": 9, "wtype": "exp"}, ["macd", "signal", "hist"], _macd)
STOCH = _make("STOCH", ["high", "low", "close"], {"fast_k_window": 14, "slow_k_window": 3, "slow_d_window": 3, "wtype": "simple"},
              ["fast_k", "slow_k", "slow_d"], _stoch)
SUPERTREND = _make("SUPERTREND", ["high", "low", "close"], {"period": 7, "multiplier": 3}, ["trend", "direction", "long", "short"], _supertrend)
ADX = _make("ADX", ["high", "low", "close"], {"window": 14, "wtype": "wilder"}, ["plus_di", "minus_di", "dx", "adx"], _adx)
OBV = _make("OBV", ["close", "volume"], {}, ["obv"], _obv)


class Frames:
    """[SEVERAL-FRAMES] an indicator reckoned on the bars of other time frames, its values on the bars it was given: those of the last bar
    that has closed; a list of time frames gives a column each, [frame] the values of one"""
    HOW = {"open": "first", "high": "max", "low": "min", "volume": "sum"}

    def __init__(self, made, inputs: dict, frames, kwargs: dict):
        from .._more import offset
        self._list = isinstance(frames, (list, tuple, np.ndarray, pd.Index))
        self._names, self._found = list(frames) if self._list else [frames], {}
        for frame in self._names:
            moved = [x.resample(offset(frame)).agg(self.HOW.get(str(n).lower(), "last")).dropna(how="all") for n, x in inputs.items()]
            one = made.run(*moved, **kwargs)
            index = next(iter(inputs.values())).index
            self._found[frame] = {o: getattr(one, o).vbt.realign_closing(index, freq=pd.Series(index).diff().median()) for o in made._output_names}

    def __getitem__(self, frame):
        one = object.__new__(Frames)
        one._list, one._names, one._found = False, [frame], {frame: self._found[frame]}
        return one

    def __getattr__(self, name):
        found = self.__dict__.get("_found", {})
        if name.startswith("_") or not found or name not in found[self._names[0]]:
            raise AttributeError(name)
        if not self._list:
            return found[self._names[0]][name]
        return pd.concat([found[f][name] for f in self._names], axis=1, keys=pd.Index([str(f) for f in self._names], name="timeframe"))


class Gaps:
    """the values of an indicator put back on all bars"""

    def __init__(self, one, index):
        self._one, self._index = one, index

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        x = getattr(self._one, name)
        return x.reindex(self._index, fill_value=False if x.dtype == bool else np.nan) if isinstance(x, pd.Series) else x


def talib(func_name, **settings):
    """an indicator of TA-Lib; run(timeframe=...) reckons it on other time frames"""
    made = _vbt.talib(func_name)

    class Found(made):
        @classmethod
        def run(cls, *inputs, timeframe=None, skipna=False, broadcast_kwargs=None, wrapper_kwargs=None, **kwargs):
            kwargs = {**{k: v for k, v in settings.items() if k in made._param_names}, **kwargs}
            if skipna and timeframe is None and all(isinstance(x, pd.Series) for x in inputs):      # reckoned on the bars that have a price
                full = inputs[0].index
                inputs = [x[~pd.concat(inputs, axis=1).isna().any(axis=1)] for x in inputs]
                if len(inputs[0]) < len(full):
                    return Gaps(made.run(*inputs, **kwargs), full)
            if timeframe is None:
                return made.run(*inputs, **kwargs)
            names = made._input_names
            return Frames(made, {n: kwargs.pop(n) if n in kwargs else inputs[i] for i, n in enumerate(names)}, timeframe, kwargs)
    Found.__name__ = made.__name__
    return Found


def _pivots(high, low, up_th, down_th):
    """the last turning point that a move of up_th from a low or of down_th from a high has confirmed, and the one after it"""
    n, m = high.shape
    side, value, row, last_side, last_value, last_row = (np.full((n, m), np.nan) for _ in range(6))
    for c in range(m):
        d, extreme, at, known = 0, np.nan, 0, (np.nan, np.nan, np.nan)
        top, bottom, top_at, bottom_at = -np.inf, np.inf, 0, 0
        for i in range(n):
            h, lo = high[i, c], low[i, c]
            if np.isnan(h) or np.isnan(lo):
                continue
            if d == 0:
                if h > top:
                    top, top_at = h, i
                if lo < bottom:
                    bottom, bottom_at = lo, i
                if h >= bottom * (1 + up_th):
                    known, d, extreme, at = (-1, bottom, bottom_at), 1, h, i
                elif lo <= top * (1 - down_th):
                    known, d, extreme, at = (1, top, top_at), -1, lo, i
            elif d == 1:
                if h > extreme:
                    extreme, at = h, i
                elif lo <= extreme * (1 - down_th):
                    known, d, extreme, at = (1, extreme, at), -1, lo, i
            elif lo < extreme:
                extreme, at = lo, i
            elif h >= extreme * (1 + up_th):
                known, d, extreme, at = (-1, extreme, at), 1, h, i
            side[i, c], value[i, c], row[i, c] = known
            last_side[i, c], last_value[i, c], last_row[i, c] = d, extreme, at
    return side, value, row, last_side, last_value, last_row


PIVOTINFO = _make("PIVOTINFO", ["high", "low"], {"up_th": 0.1, "down_th": 0.1},
                  ["conf_pivot", "conf_value", "conf_idx", "last_pivot", "last_value", "last_idx"], _pivots)


class VWAP:
    """the volume-weighted average price of each period of the anchor"""
    input_names = ("high", "low", "close", "volume")

    def __init__(self, vwap):
        self.vwap = vwap

    @classmethod
    def run(cls, high, low, close, volume, anchor="D", **kwargs):
        price = (high + low + close) / 3
        index = close.index.tz_localize(None) if getattr(close.index, "tz", None) is not None else close.index
        period = np.asarray(index.to_period(str(anchor).upper() if len(str(anchor)) == 1 else str(anchor)).astype("int64"))
        return cls((price * volume).groupby(period).cumsum() / volume.groupby(period).cumsum())
