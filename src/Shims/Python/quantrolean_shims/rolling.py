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
"""Rolling windows for the Python indicator shims (technical, pandas_ta, ...), Lean first.

A full window (min_periods = window) over a series without gaps after its first value goes through the TA-Lib
shim, i.e. Lean's Maximum / Minimum / Sum / SimpleMovingAverage / StandardDeviation. Everything else keeps pandas'
rolling result: a series with a gap inside (a window that touches the gap is NaN, later windows recover, which Lean
fed bar by bar does not do), windows that may start with fewer values (min_periods < window) and series that
.NET decimal cannot hold to a double's precision (see decimal_safe).

A window of equal values gives exactly the value, value x n and 0 for mean, sum and std, as pandas does (measured:
pandas 2.3 and 3.0 return them after windows of other values; a running sum would not)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import talib

_LEAN = {"max": talib.MAX, "min": talib.MIN, "sum": talib.SUM, "mean": talib.SMA}


def series(x, index=None) -> pd.Series:
    if isinstance(x, pd.Series):
        return x
    return pd.Series(np.asarray(x, dtype=float), index=index)


def gapless(a: np.ndarray) -> bool:
    """True when the values after the first defined one are all defined and none is infinite (pandas' rolling
    windows recover once an inf has left them; a running sum does not)"""
    ok = ~np.isnan(a)
    if not ok.any() or np.isinf(a).any():
        return False
    return bool(ok[int(np.argmax(ok)):].all())


def decimal_safe(a: np.ndarray, kind: str, n: int) -> bool:
    """Lean computes in .NET decimal: 28 places after the point and at most about 7.9e28. A series with values
    below 1e-6 (measured: maximum / minimum of values around 1e-15 came back exact in 26 of 4991 windows, values
    around 1 and 12345.68 in all) or with sums / squares near the upper limit stays with pandas."""
    v = np.abs(a[np.isfinite(a) & (a != 0)])
    if v.size == 0:
        return True
    top = float(v.max())
    if kind in ("std", "var"):
        top = top * top
    return float(v.min()) >= 1e-6 and top * max(n, 1) < 1e26


def same_run(a: np.ndarray) -> np.ndarray:
    """length of the run of equal values that ends at each position"""
    idx = np.arange(len(a))
    start = np.ones(len(a), dtype=bool)
    start[1:] = a[1:] != a[:-1]
    return idx - np.maximum.accumulate(np.where(start, idx, 0)) + 1


def rolling(s, n: int, kind: str, ddof: int = 1, min_periods=None) -> pd.Series:
    """kind: max, min, sum, mean, std or var (ddof 1 like pandas' default, or 0)"""
    s = series(s)
    n = int(n)
    a = s.to_numpy(dtype=float, na_value=np.nan)
    full = min_periods is None or int(min_periods) >= n
    if full and n >= 1 and gapless(a) and not (kind in ("std", "var") and n - ddof <= 0) \
            and s.dtype != object and decimal_safe(a, kind, n):
        if kind in ("std", "var"):
            out = talib.STDDEV(a, timeperiod=n, nbdev=1.0)
            if ddof:
                out = out * math.sqrt(n / (n - ddof))
            if kind == "var":
                out = out * out
        else:
            out = _LEAN[kind](a, timeperiod=n)
        if kind in ("mean", "sum", "std", "var"):
            same = (same_run(a) >= n) & ~np.isnan(out)
            exact = {"mean": a, "sum": a * n, "std": np.zeros(len(a)), "var": np.zeros(len(a))}[kind]
            out = np.where(same, exact, out)
        return pd.Series(out, index=s.index, name=s.name)
    r = s.rolling(n) if min_periods is None else s.rolling(n, min_periods=int(min_periods))
    if kind in ("std", "var"):
        return getattr(r, kind)(ddof=ddof)
    return getattr(r, kind)()
