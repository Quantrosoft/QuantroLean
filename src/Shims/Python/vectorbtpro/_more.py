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
"""vectorbtpro beside data, indicators and portfolios: prices of one time frame on the bars of another, functions run over parameters,
dictionaries of arguments, dates."""
from __future__ import annotations

import functools
import inspect
import re

import numpy as np
import pandas as pd

import vectorbt as _vbt
from vectorbt._wrap import Wrapper
from vectorbt.accessors import VbtAccessor

from .data import symbol_dict  # noqa: F401
from .portfolio.base import Param, combine, names_of


def _step(index, freq=None):
    freq = offset(freq)
    return freq if freq is not None else pd.Series(index).diff().median()


class Resampler:
    """the bars of a source and of a target; source_freq and target_freq are the lengths of their bars"""

    def __init__(self, source_index, target_index=None, source_freq=None, target_freq=None, **kwargs):
        self.source_index = source_index.index if hasattr(source_index, "index") and not isinstance(source_index, pd.Index) else source_index
        self.target_index = target_index.index if hasattr(target_index, "index") and not isinstance(target_index, pd.Index) else target_index
        self.source_freq, self.target_freq = source_freq, target_freq


    def index_difference(self, reverse=False, **kwargs):
        """how long after the source bar before it (reverse) or after itself each target bar begins, in nanoseconds"""
        a, b = np.asarray(self.source_index.asi8), np.asarray(self.target_index.asi8)
        if reverse:
            at = np.searchsorted(b, a, side="right") - 1
            return np.where(at >= 0, a - b[np.maximum(at, 0)], np.nan)
        at = np.searchsorted(a, b, side="right") - 1
        return np.where(at >= 0, b - a[np.maximum(at, 0)], np.nan)


def _onto(obj, resampler, freq, closing: bool):
    """the values of obj on the bars of the target: closing - the last source bar that has closed when the target bar closes; opening - the
    last one that has opened when the target bar opens"""
    if isinstance(resampler, Resampler):
        target, own, other = resampler.target_index, resampler.source_freq, resampler.target_freq
    elif isinstance(resampler, (pd.Index, pd.Series, pd.DataFrame)):
        target, own, other = resampler if isinstance(resampler, pd.Index) else resampler.index, None, freq
    else:
        rule = offset(resampler)
        target, own, other = pd.Series(0, index=obj.index).resample(rule).first().index, None, rule
    if closing:
        have, want = obj.index + _step(obj.index, own), target + _step(target, other)
    else:
        have, want = obj.index, target
    at = np.asarray(have).searchsorted(np.asarray(want), side="right") - 1
    values = np.asarray(obj.to_numpy())
    flags = values.dtype.kind == "b"
    out = values[np.maximum(at, 0)]
    if (at < 0).any():
        out = np.array(out, dtype=bool if flags else float)
        out[at < 0] = False if flags else np.nan
    return pd.Series(out, index=target, name=obj.name) if isinstance(obj, pd.Series) else pd.DataFrame(out, index=target, columns=obj.columns)


def _resample_apply(self, rule, function=None, *args, **kwargs):
    if callable(rule) and not isinstance(rule, (str, pd.Timedelta, Resampler)):
        function, rule = rule, function
    group = self._obj.resample(offset(rule.target_freq if isinstance(rule, Resampler) else rule))
    name = getattr(function, "__name__", str(function)).replace("_reduce", "").replace("_nb", "").replace("nan", "")
    if name in ("any", "all"):
        return group.max() if name == "any" else group.min()
    return getattr(group, name)() if name in ("last", "first", "max", "min", "sum", "mean", "std", "count") else group.apply(function)


def _latest(self, index, freq=None, **kwargs):
    return _onto(self._obj, index, freq, False)


VbtAccessor.realign_closing = lambda self, resampler, freq=None, **kwargs: _onto(self._obj, resampler, freq, True)
VbtAccessor.realign_opening = lambda self, resampler, freq=None, **kwargs: _onto(self._obj, resampler, freq, False)
VbtAccessor.resample_closing, VbtAccessor.resample_opening = VbtAccessor.realign_closing, VbtAccessor.realign_opening
VbtAccessor.realign = VbtAccessor.latest_at_index = _latest
VbtAccessor.resample_apply = _resample_apply


def offset(freq):
    """a frequency as pandas takes it: "15m", "1 day", "4h", "1d" """
    if not isinstance(freq, str):
        return freq
    found = re.fullmatch("([0-9]*)([a-zA-Z]+)", freq.replace(" ", ""))
    if not found:
        return pd.Timedelta(freq)
    n, unit = int(found.group(1) or 1), found.group(2)
    if unit in ("M", "ME", "MS") or unit.lower().startswith("mo"):
        return pd.offsets.MonthBegin(n)
    if unit.lower().startswith("y"):
        return pd.offsets.YearBegin(n)
    if unit.lower().startswith("w"):
        return pd.offsets.Week(n, weekday=0)
    for head, name in (("m", "minutes"), ("t", "minutes"), ("h", "hours"), ("d", "days"), ("s", "seconds")):
        if unit.lower().startswith(head):
            return pd.Timedelta(**{name: n})
    return pd.tseries.frequencies.to_offset(freq)


def timedelta(x, *args, **kwargs):
    return offset(x) if isinstance(x, str) else pd.Timedelta(x, *args, **kwargs)


def utc_timestamp(x=None, *args, **kwargs):
    at = pd.Timestamp(x, *args, **kwargs)
    return at.tz_localize("UTC") if at.tzinfo is None else at.tz_convert("UTC")


def Default(value, *args, **kwargs):
    """a parameter's value that is not to be shown among the column names"""
    return value


def prettify(x, *args, **kwargs):
    return str(x)


def timestamp(x=None, *args, **kwargs):
    return pd.Timestamp(x, *args, **kwargs)


def date_range(start=None, end=None, periods=None, freq=None, tz=None, **kwargs):
    return pd.date_range(start, end, periods=periods, freq=offset(freq), tz=tz)


def indicator(name: str, **kwargs):
    """an indicator by its name: "talib:RSI", "talib_rsi", "rsi", "supertrend" """
    from .indicators import factory
    place, _, short = name.replace("talib_", "talib:").rpartition(":")
    if short.upper() in factory.IndicatorFactory._known:
        return factory.IndicatorFactory._known[short.upper()]
    if place in ("", "vbt") and hasattr(factory, short.upper()):
        return getattr(factory, short.upper())
    if place in ("", "talib"):
        return factory.talib(short.upper())
    if place == "pandas_ta":
        return _vbt.IndicatorFactory.from_pandas_ta(short)
    if place == "ta":
        return _vbt.IndicatorFactory.from_ta(short)
    raise NotImplementedError(f"indicator {name!r} is not supported by the shim")


# ---- functions over parameters
def merged(results: list, keys: pd.Index, how):
    if callable(how):
        return how(results)
    first = results[0]
    if how is not None and isinstance(first, tuple):
        return tuple(merged([r[i] for r in results], keys, how) for i in range(len(first)))
    if how is not None and isinstance(first, (pd.Series, pd.DataFrame)):
        return pd.concat(results, axis=0 if how in ("concat", "row_stack") else 1, keys=list(keys), names=keys.names)
    return pd.Series(results, index=keys)


def parameterized(*args, merge_func=None, **settings):
    """[PARAMETERIZED] a function called with Param arguments runs once for every combination; the answers are put together"""
    def around(function):
        names = inspect.signature(function).parameters

        @functools.wraps(function)
        def call(*given, _merge_func=merge_func, **named):
            named = {k: v for k, v in named.items() if not k.startswith("_") or k in names}
            fixed = {**dict(zip(names, given)), **named}
            wanted = {k: v for k, v in fixed.items() if isinstance(v, Param)}
            if not wanted:
                return function(*given, **named)
            combos = combine(wanted)
            return merged([function(**{**fixed, **c}) for c in combos], names_of(combos), _merge_func)
        return call
    return around(args[0]) if args and callable(args[0]) else around


class run_arg_dict(dict):
    pass


class run_func_dict(dict):
    pass


def to_2d_array(x, **kwargs):
    a = np.asarray(x)
    return a.reshape(-1, 1) if a.ndim == 1 else a


def to_1d_array(x, **kwargs):
    a = np.asarray(x)
    return a[:, 0] if a.ndim == 2 else a


class ArrayWrapper(Wrapper):
    """index and columns of an object, to make others like it"""

    @classmethod
    def from_obj(cls, obj, **kwargs):
        if isinstance(obj, (pd.Series, pd.DataFrame)):
            return cls(obj.index, obj.columns if isinstance(obj, pd.DataFrame) else pd.Index([obj.name]), obj.ndim)
        return cls(obj.wrapper.index, obj.wrapper.columns, obj.wrapper.ndim)

    def get_resampler(self, rule, **kwargs):
        target = rule if isinstance(rule, pd.Index) else pd.Series(0, index=self.index).resample(offset(rule)).first().index
        return Resampler(self.index, target, None, None if isinstance(rule, pd.Index) else rule)

    def get_index_points(self, every=None, **kwargs):
        first = pd.Series(np.arange(len(self.index)), index=self.index).resample(offset(every)).first().dropna()
        return first.to_numpy(dtype=int)

    def fill(self, value=np.nan, **kwargs):
        return self.wrap(np.full(self.shape_2d, value))


class ProgressBar:
    """a counter that shows nothing"""

    def __init__(self, iterable=None, *args, **kwargs):
        self.iterable = iterable

    def __iter__(self):
        return iter(self.iterable)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class Timer(ProgressBar):
    def elapsed(self, *args, **kwargs):
        return "0 seconds"


def quiet(*args, **kwargs):
    return None


def load(path, *args, **kwargs):
    raise FileNotFoundError(str(path))
