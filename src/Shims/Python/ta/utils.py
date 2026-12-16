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
"""Shared pieces of the `ta` shim (the bukosabino "ta" library API, version 0.11): the fill rule every indicator
ends with, the true range, the simple / exponential averages and `dropna`.

Full rolling windows go through quantrolean_shims.rolling (Lean first); exponential averages stay pandas' `ewm`
with adjust=False, because the library starts them on the first value, not on a simple average as Lean does."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from quantrolean_shims.rolling import rolling as _rolling


class IndicatorMixin:
    """Base of every indicator class: `fillna=True` turns +-inf into gaps, carries the last value forward and puts
    `value` into what is still empty (-1 = take the next value backwards instead)."""

    _fillna = False

    def _check_fillna(self, series: pd.Series, value=0) -> pd.Series:
        if not self._fillna:
            return series
        out = series.replace([np.inf, -np.inf], np.nan).ffill()
        if isinstance(value, int) and value == -1:
            return out.bfill()
        return out.fillna(value)

    @staticmethod
    def _true_range(high: pd.Series, low: pd.Series, prev_close: pd.Series) -> pd.Series:
        """largest of high-low, |high-prev close|, |low-prev close|; a missing previous close is left out"""
        a = (high - low).to_numpy(dtype=float)
        b = (high - prev_close).abs().to_numpy(dtype=float)
        c = (low - prev_close).abs().to_numpy(dtype=float)
        return pd.Series(np.fmax(np.fmax(a, b), c), index=high.index)


def dropna(df: pd.DataFrame) -> pd.DataFrame:
    """rows with a gap, a zero or a value beyond exp(709) in any numeric column are dropped"""
    df = df.copy()
    cols = df.select_dtypes(include=np.number).columns.tolist()
    part = df[cols]
    part = part.where(part < math.exp(709))
    part = part.where(part != 0.0)
    df[cols] = part
    return df.dropna()


def _sma(series, periods: int, fillna: bool = False):
    return _rolling(series, periods, "mean", min_periods=0 if fillna else periods)


def _ema(series, periods: int, fillna: bool = False):
    return series.ewm(span=periods, min_periods=0 if fillna else periods, adjust=False).mean()


def _get_min_max(series1, series2, function: str = "min"):
    """element-wise min or max of two series (a gap in either gives a gap); positional index"""
    a = np.array(series1)
    b = np.array(series2)
    if function == "min":
        return pd.Series(np.amin([a, b], axis=0))
    if function == "max":
        return pd.Series(np.amax([a, b], axis=0))
    raise ValueError('"f" variable value should be "min" or "max"')


def _roll(series, window: int, kind: str, min_periods=None, ddof: int = 1) -> pd.Series:
    """pandas' rolling `kind` with the given min_periods (None = full window); full windows Lean first"""
    return _rolling(series, window, kind, ddof=ddof, min_periods=min_periods)


def _window_apply(series, window: int, min_periods, rows_fn) -> np.ndarray:
    """pandas' rolling(window, min_periods).apply(f, raw=True) for a vectorised f: `rows_fn` gets a 2-D array, one
    window per row, and returns one value per row. A window is evaluated when it holds at least min_periods finite
    values (None = window), the first window-1 ones over the values seen so far."""
    a = np.asarray(series, dtype=float)
    n = len(a)
    out = np.full(n, np.nan)
    if n == 0:
        return out
    mp = window if min_periods is None else int(min_periods)
    finite = np.isfinite(a).astype(np.int64)
    cnt = np.cumsum(finite)
    if n > window:
        cnt[window:] = cnt[window:] - cnt[:-window]
    for i in range(min(window - 1, n)):
        if cnt[i] >= mp:
            out[i] = rows_fn(a[: i + 1][None, :])[0]
    if n >= window:
        rows = np.lib.stride_tricks.sliding_window_view(a, window)
        with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
            vals = np.asarray(rows_fn(rows), dtype=float)
        tail = cnt[window - 1:] >= mp
        out[window - 1:] = np.where(tail, vals, np.nan)
    return out
