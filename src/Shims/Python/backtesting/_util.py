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
"""Arrays and the data view a backtesting.py strategy sees.

_Array: a numpy array that keeps a name and options; in a condition or float() it stands for its LAST value (the
current one while the run goes), .s gives it as a pandas Series on the data's index, .df as a DataFrame.
_Indicator: what Strategy.I returns. _Data: the price data of a run; while the run goes, its columns and index end at
the current bar."""
from __future__ import annotations

from numbers import Number

import numpy as np
import pandas as pd


def try_(lazy_func, default=None, exception=Exception):
    try:
        return lazy_func()
    except exception:
        return default


def _as_str(value) -> str:
    """short text of a parameter or function for an indicator's or strategy's name"""
    if isinstance(value, (Number, str)):
        return str(value)
    if isinstance(value, pd.DataFrame):
        return "df"
    name = str(getattr(value, "name", "") or "")
    if name in ("Open", "High", "Low", "Close", "Volume"):
        return name[:1]
    if callable(value):
        name = getattr(value, "__name__", type(value).__name__).replace("<lambda>", "λ")
    if len(name) > 10:
        name = name[:9] + "…"
    return name


def _data_period(index):
    """the usual step of the index (the median of the last 100 steps; for a DatetimeIndex a Timedelta)"""
    values = pd.Series(index[-100:])
    return values.diff().dropna().median()


# [AUTHOR-SLIPS] what a pandas Series and a DataFrame have and the arrays / the data of a run do not (quantrolean_shims.slips)
_SERIES = frozenset(n for n in dir(pd.Series) if n[0] != "_") - frozenset(dir(np.ndarray)) - {"name"}
_FRAME = frozenset(n for n in dir(pd.DataFrame) if n[0] != "_")


class _Array(np.ndarray):
    """an ndarray that keeps .name and options; a condition or float() reads its last value"""

    def __new__(cls, array, *, name=None, **kwargs):
        obj = np.asarray(array).view(cls)
        obj.name = name or getattr(array, "name", "")
        obj._opts = kwargs
        return obj

    def __array_finalize__(self, obj):
        if obj is not None:
            self.name = getattr(obj, "name", "")
            self._opts = getattr(obj, "_opts", {})

    def __reduce__(self):
        value = super().__reduce__()
        return value[:2] + (value[2] + (self.__dict__,),)

    def __setstate__(self, state):
        self.__dict__.update(state[-1])
        super().__setstate__(state[:-1])

    def __bool__(self):
        try:
            return bool(self[-1])
        except IndexError:
            return super().__bool__()

    def __float__(self):
        try:
            return float(self[-1])
        except IndexError:
            return super().__float__()

    def __getattr__(self, name):
        if name in _SERIES and self.ndim == 1:
            from quantrolean_shims import slips
            if slips.asked(f"array.{name}"):
                return getattr(self.s, name)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def to_series(self):
        return self.s

    @property
    def s(self) -> pd.Series:
        values = np.atleast_2d(self)
        index = self._opts["index"][:values.shape[1]]
        return pd.Series(values[0], index=index, name=self.name)

    @property
    def df(self) -> pd.DataFrame:
        values = np.atleast_2d(np.asarray(self))
        index = self._opts["index"][:values.shape[1]]
        return pd.DataFrame(values.T, index=index, columns=[self.name] * len(values))


class _Indicator(_Array):
    pass


_PRICES = ("Open", "High", "Low", "Close", "Volume")


class _Data:
    """the price data of a run: data.Open / .High / .Low / .Close / .Volume (and any other column) as _Arrays,
    .index, .df, .pip; while the run goes all of them end at the current bar"""

    def __init__(self, df: pd.DataFrame):
        object.__setattr__(self, "_ql", {"df": df, "n": len(df), "pip": None, "full": {}, "seen": {}})
        self._update()

    def _update(self):
        """(re)read the frame's columns (after Strategy.init, which may have added some)"""
        st = self._ql
        index = st["df"].index.copy()
        kept = {n: st["full"][n] for n in _PRICES if n in st["full"] and n not in st["df"].columns and len(st["full"][n]) == len(index)}
        if kept:
            from quantrolean_shims import slips
            if slips.on():      # [AUTHOR-SLIPS] init renamed the columns of the frame; the run needs its prices all the same
                slips.note("renamed price columns")
            else:
                kept = {}
        st["full"] = {**kept, **{name: _Array(col, index=index) for name, col in st["df"].items()}}
        st["full"]["__index"] = index
        st["seen"] = {}

    def _set_length(self, n: int):
        self._ql["n"] = n
        self._ql["seen"] = {}

    def _visible(self, key):
        st = self._ql
        out = st["seen"].get(key)
        if out is None:
            out = st["full"][key][:st["n"]]
            st["seen"][key] = out
        return out

    def __getitem__(self, key):
        return self._visible(key)

    def __getattr__(self, name):
        if name.startswith("__") or name == "_ql":
            raise AttributeError(name)
        try:
            return self._visible(name)
        except KeyError:
            from quantrolean_shims import slips
            price = name.capitalize()
            if price != name and price in _PRICES and price in self._ql["full"] and slips.asked(f"data.{name}"):
                return self._visible(price)
            if name in _FRAME and slips.asked(f"data.{name}"):
                return getattr(self.df, name)
            raise AttributeError(f"Column '{name}' not in data") from None

    def __setitem__(self, key, value):
        from quantrolean_shims import slips
        df = self._ql["df"]
        if self._ql["n"] < len(df) or not slips.asked("data[name] = values", ("STORE_SUBSCR",)):
            raise TypeError("'_Data' object does not support item assignment")
        df[key] = np.asarray(value)
        self._update()

    def __len__(self):
        return self._ql["n"]

    def __repr__(self):
        st = self._ql
        i = min(st["n"], len(st["df"])) - 1
        row = ", ".join(f"{k}={v}" for k, v in st["df"].iloc[i].items())
        return f"<Data i={i} ({st['full']['__index'][i]}) {row}>"

    @property
    def df(self) -> pd.DataFrame:
        st = self._ql
        return st["df"] if st["n"] >= len(st["df"]) else st["df"].iloc[:st["n"]]

    @df.setter
    def df(self, frame):
        from quantrolean_shims import slips
        old = self._ql["df"]
        if not isinstance(frame, pd.DataFrame) or len(frame) != len(old) or not slips.asked("data.df = frame", ("STORE_ATTR",)):
            raise AttributeError("property 'df' of '_Data' object has no setter")
        self._ql["df"] = frame.copy()
        self._update()

    @property
    def __df(self) -> pd.DataFrame:
        """data._Data__df: the whole frame (all bars, also during the run); strategies reach it under this name"""
        return self._ql["df"]

    @property
    def __i(self) -> int:
        """data._Data__i: the number of bars so far"""
        return self._ql["n"]

    @property
    def pip(self) -> float:
        st = self._ql
        if st["pip"] is None:
            decimals = [len(text.partition(".")[2]) for text in st["full"]["Close"].astype(str)]
            st["pip"] = float(10 ** -np.median(decimals))
        return st["pip"]

    @property
    def index(self) -> pd.DatetimeIndex:
        return self._visible("__index")

    Open = property(lambda self: self._visible("Open"))
    High = property(lambda self: self._visible("High"))
    Low = property(lambda self: self._visible("Low"))
    Close = property(lambda self: self._visible("Close"))
    Volume = property(lambda self: self._visible("Volume"))

    def __getstate__(self):
        return self._ql

    def __setstate__(self, state):
        object.__setattr__(self, "_ql", state)
