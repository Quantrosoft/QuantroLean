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
"""Shapes, labels and the index frequency of vectorbt arrays: broadcasting the inputs of a portfolio or an
indicator to one (rows x columns) shape, and wrapping 2-D results back into a Series or DataFrame."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._settings import settings

FREQ_ERROR = "Index frequency is None. Pass it as `freq` or define it globally under `settings.array_wrapper`."


def to_timedelta(freq) -> pd.Timedelta | None:
    """a frequency as a Timedelta ('1D', 'h', '15min', pd.Timedelta, an offset); None stays None"""
    if freq is None:
        return None
    if isinstance(freq, pd.Timedelta):
        return freq
    if isinstance(freq, (np.timedelta64,)):
        return pd.Timedelta(freq)
    if isinstance(freq, str):
        s = freq.strip()
        try:
            return pd.Timedelta(s if s[:1].isdigit() else "1" + s)
        except ValueError:
            pass
        low = s.lower()
        months = {"m": 30, "me": 30, "ms": 30, "y": 365, "a": 365, "ye": 365, "ys": 365, "q": 90, "qe": 90}
        digits = "".join(ch for ch in low if ch.isdigit())
        unit = low[len(digits):]
        if unit in months:
            return pd.Timedelta(days=months[unit] * int(digits or 1))
    try:
        off = pd.tseries.frequencies.to_offset(freq)
        return pd.Timedelta(off.nanos)
    except (ValueError, TypeError, AttributeError):
        return None


def infer_freq(index, freq=None) -> pd.Timedelta | None:
    """the frequency given, else the global one, else what pandas infers from a DatetimeIndex"""
    for f in (freq, settings["array_wrapper"].get("freq")):
        if f is not None:
            return to_timedelta(f)
    if isinstance(index, pd.DatetimeIndex):
        if index.freq is not None:
            return to_timedelta(index.freq)
        if len(index) >= 3:
            try:
                f = pd.infer_freq(index)
            except (TypeError, ValueError):
                f = None
            if f is not None:
                return to_timedelta(f)
    return None


class Wrapper:
    """index, columns and dimensionality of a result (ndim 1 = a Series named `name`)"""

    def __init__(self, index, columns, ndim, name=None, freq=None):
        self.index = index
        self.columns = columns
        self.ndim = ndim
        self.name = name
        self._freq = freq

    @property
    def shape(self):
        """as vectorbt's ArrayWrapper.shape: (rows,) for a Series result"""
        return (len(self.index),) if self.ndim == 1 else (len(self.index), len(self.columns))

    @property
    def shape_2d(self):
        return (len(self.index), len(self.columns))

    @property
    def freq(self):
        return infer_freq(self.index, self._freq)

    def wrap(self, a, columns=None, index=None, name=None):
        a = np.asarray(a)
        idx = self.index if index is None else index
        cols = self.columns if columns is None else columns
        if a.ndim == 1:
            a = a[:, None]
        if self.ndim == 1 and a.shape[1] == 1 and columns is None:
            return pd.Series(a[:, 0], index=idx, name=self.name if name is None else name)
        return pd.DataFrame(a, index=idx, columns=cols)

    def wrap_reduced(self, v, name=None):
        v = np.asarray(v)
        if self.ndim == 1 and v.size == 1:
            # as vectorbt: the element of a pandas Series - a numpy scalar (np.float64 has .item()), a Timestamp
            return pd.Series(v.reshape(-1))[0]
        return pd.Series(v.reshape(-1), index=self.columns, name=name)


def _as_frame(x):
    if isinstance(x, pd.DataFrame):
        return x
    if isinstance(x, pd.Series):
        return x.to_frame()
    return None


def _target_columns(frames: list):
    """the column index of the broadcast result: the widest one; a narrower one must fit into it"""
    best = None
    for f in frames:
        if best is None or len(f.columns) > len(best) or (
                len(f.columns) == len(best) and f.columns.nlevels > best.nlevels):
            best = f.columns
    return best


def _fit_columns(f: pd.DataFrame, target: pd.Index) -> np.ndarray:
    """f's values with one column per target column"""
    cols = f.columns
    v = f.to_numpy()
    if len(cols) == len(target):
        return v
    if len(cols) == 1:
        return np.repeat(v, len(target), axis=1)
    if isinstance(target, pd.MultiIndex):
        for lv in range(target.nlevels):
            vals = target.get_level_values(lv)
            if (cols.name is not None and target.names[lv] == cols.name) or set(vals) <= set(cols):
                if set(vals) <= set(cols):
                    pos = [cols.get_loc(x) for x in vals]
                    return v[:, pos]
        if isinstance(cols, pd.MultiIndex) and cols.nlevels < target.nlevels:
            for start in range(target.nlevels - cols.nlevels + 1):
                sub = target.droplevel([i for i in range(target.nlevels) if not start <= i < start + cols.nlevels])
                if set(sub) <= set(cols):
                    return v[:, [cols.get_loc(x) for x in sub]]
    if len(target) % len(cols) == 0:
        return np.tile(v, (1, len(target) // len(cols)))
    raise ValueError(f"operands could not be broadcast together with shapes ({len(f)},{len(cols)}) "
                     f"({len(f)},{len(target)})")


def broadcast(*args, dtypes=None):
    """inputs (scalars, arrays, Series, DataFrames) to 2-D arrays of one shape; returns (arrays, wrapper).
    Columns come from the widest DataFrame (a narrower one is aligned to a matching level of it or tiled);
    Series keep their name only if all named Series agree. Lists and tuples count as arrays (np.asarray), as in
    vectorbt: from_signals(close=[1, 2, ...], entries=[True, ...]) has as many rows as the lists."""
    args = tuple(np.asarray(a) if isinstance(a, (list, tuple)) else a for a in args)
    frames, index, n = [], None, None
    for a in args:
        if isinstance(a, (pd.Series, pd.DataFrame)):
            if index is None:
                index = a.index
            n = len(a)
            if isinstance(a, pd.DataFrame):
                frames.append(a)
        elif isinstance(a, np.ndarray) and a.ndim >= 1 and a.size > 1:
            n = a.shape[0] if n is None else n
    any_df = bool(frames)
    if index is None:
        rows_2d = [a.shape[0] for a in args if isinstance(a, np.ndarray) and a.ndim == 2]
        if rows_2d:   # with 2-D data a 1-D array is a row, its length is not the number of rows
            n = rows_2d[0]
        index = pd.RangeIndex(n or 1)
    n = len(index)
    if any_df:
        target = _target_columns(frames)
    else:
        arr_cols = [a.shape[1] for a in args if isinstance(a, np.ndarray) and a.ndim == 2]
        target = pd.RangeIndex(max(arr_cols)) if arr_cols else None
    names = {a.name for a in args if isinstance(a, pd.Series)}
    sr_name = names.pop() if len(names) == 1 else None
    out = []
    width = len(target) if target is not None else 1
    # vectorbt broadcasts by numpy's rule on the raw shapes (np.broadcast_shapes after turning Series into one-column
    # frames when any input is 2-D): with 2-D data a raw 1-D array is a ROW - it has the width of the result, or it
    # widens a one-column result to its own length (the column label repeated, a default range renumbered)
    two_d = any_df or any(isinstance(a, np.ndarray) and a.ndim == 2 for a in args)
    if two_d:
        for a in args:
            if isinstance(a, np.ndarray) and a.ndim == 1 and len(a) > 1 and len(a) != width:
                if width != 1:
                    raise ValueError(f"operands could not be broadcast together with shapes ({len(a)},) ({n},{width})")
                width = len(a)
                target = (pd.RangeIndex(width) if isinstance(target, pd.RangeIndex) and target.name is None
                          else target.repeat(width))
    for i, a in enumerate(args):
        dt = dtypes[i] if dtypes else None
        if a is None:
            out.append(None)
            continue
        if isinstance(a, pd.DataFrame):
            v = _fit_columns(a, target)
        elif isinstance(a, pd.Series):
            if len(a) != n:
                raise ValueError(f"operands could not be broadcast together with shapes ({len(a)},) ({n},)")
            v = np.repeat(a.to_numpy()[:, None], width, axis=1)
        else:
            v = np.asarray(a)
            if v.ndim == 0:
                v = np.full((n, width), v.item() if hasattr(v, "item") else v,
                            dtype=v.dtype if v.dtype != object else object)
            elif v.ndim == 1:
                if two_d and len(v) == width:
                    v = np.repeat(v[None, :], n, axis=0)
                elif len(v) == n:
                    v = np.repeat(v[:, None], width, axis=1)
                elif len(v) == width:
                    v = np.repeat(v[None, :], n, axis=0)
                elif len(v) == 1:
                    v = np.full((n, width), v[0])
                else:
                    raise ValueError(f"operands could not be broadcast together with shapes ({len(v)},) ({n},)")
            else:
                if v.shape[1] == 1 and width > 1:
                    v = np.repeat(v, width, axis=1)
                if v.shape[0] == 1 and n > 1:
                    v = np.repeat(v, n, axis=0)
        if dt is not None:
            v = v.astype(dt)
        out.append(v)
    if any_df:
        wrapper = Wrapper(index, target, 2)
    elif target is not None and len(target) > 1:
        wrapper = Wrapper(index, target, 2)
    else:
        wrapper = Wrapper(index, pd.Index([sr_name if sr_name is not None else 0]), 1, name=sr_name)
    return out, wrapper
