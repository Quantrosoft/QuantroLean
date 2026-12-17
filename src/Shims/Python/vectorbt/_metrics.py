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
"""Return-based ratios on 2-D arrays of per-bar returns (rows = bars, columns = series), as vectorbt reports them:
annualized with ann_factor = year length / bar frequency (settings.returns.year_freq, 365 days by default)."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from ._settings import settings
from ._wrap import FREQ_ERROR, to_timedelta


def ann_factor(freq, year_freq=None) -> float:
    if freq is None:
        raise ValueError(FREQ_ERROR)
    yf = to_timedelta(year_freq if year_freq is not None else settings["returns"]["year_freq"])
    if yf is None:
        raise ValueError("Year frequency is None. Pass it as `year_freq` or define it globally under "
                         "`settings.returns`.")
    return yf / to_timedelta(freq)


def _nanmean(a):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(a, axis=0)


def _nanstd(a, ddof=1):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanstd(a, axis=0, ddof=ddof)


def sharpe(r, af, risk_free=0.0, ddof=1):
    x = r - risk_free
    with np.errstate(divide="ignore", invalid="ignore"):
        return _nanmean(x) / _nanstd(x, ddof) * np.sqrt(af)


def downside_risk(r, af, required=0.0):
    x = np.where(np.isnan(r), np.nan, np.minimum(r - required, 0.0))
    return np.sqrt(_nanmean(x ** 2)) * np.sqrt(af)


def sortino(r, af, required=0.0):
    x = r - required
    with np.errstate(divide="ignore", invalid="ignore"):
        return _nanmean(x) * af / downside_risk(r, af, required)


def annualized_volatility(r, af, ddof=1):
    return _nanstd(r, ddof) * np.sqrt(af)


def total_return_from_returns(r):
    return np.nanprod(r + 1.0, axis=0) - 1.0


def rolling_mean(a, window, minp=None):
    """as vectorbt's rolling_mean_1d_nb, column by column: the running sum of the values (NaN skipped) minus the
    running sum `window` rows back, over the number of values in the window; NaN below `minp` values. The same
    additions in the same order, so a mean that pandas' compensated sum puts exactly on a level (an RSI of 60.0) is
    where vectorbt puts it."""
    a = np.asarray(a, dtype=float)
    w = int(window)
    minp = w if minp is None else int(minp)
    if minp > w:
        raise ValueError("minp must be <= window")
    # columns spelled out, not -1: numpy cannot infer -1 for an array with 0 rows, and vectorbt returns an empty
    # mean for empty input
    a2 = a.reshape(a.shape[0], int(np.prod(a.shape[1:], dtype=np.int64)))
    isn = np.isnan(a2)
    cs = np.cumsum(np.where(isn, 0.0, a2), axis=0)
    nc = np.cumsum(isn, axis=0)
    rows = np.arange(a2.shape[0])[:, None]
    win_sum = cs.copy()
    win_len = (rows + 1 - nc).astype(float)
    if a2.shape[0] > w:
        win_sum[w:] = cs[w:] - cs[:-w]
        win_len[w:] = w - (nc[w:] - nc[:-w])
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(win_len < minp, np.nan, win_sum / win_len)
    return out.reshape(a.shape)


def annualized_return(r, af):
    # as vectorbt's annualized_return_1d_nb: the exponent counts every row, NaN rows included
    n = r.shape[0]
    with np.errstate(divide="ignore", invalid="ignore"):
        return (np.nanprod(r + 1.0, axis=0)) ** (af / n) - 1.0 if n else np.full(r.shape[1:], np.nan)


def max_drawdown_from_returns(r):
    # as vectorbt's drawdown_1d_nb: the cumulative product from 100 (a NaN row keeps the value)
    v = np.nancumprod(r + 1.0, axis=0) * 100.0
    return max_drawdown_from_value(v)


def max_drawdown_from_value(v):
    peak = np.fmax.accumulate(v, axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = v / peak - 1.0
    return np.nanmin(dd, axis=0)


def calmar(r, af):
    mdd = max_drawdown_from_returns(r)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(mdd == 0, np.nan, annualized_return(r, af) / np.abs(mdd))


def omega(r, af, risk_free=0.0, required=0.0):
    thr = (1 + required) ** (1 / af) - 1 if af else required
    x = r - risk_free - thr
    num = np.nansum(np.where(x > 0, x, 0.0), axis=0)
    den = -np.nansum(np.where(x < 0, x, 0.0), axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den == 0, np.inf, num / den)


def returns_from_value(value, init):
    """per-bar returns of a value series; the first bar against the initial value"""
    v = np.asarray(value, dtype=float)
    prev = np.vstack([np.asarray(init, dtype=float).reshape(1, -1), v[:-1]])
    with np.errstate(divide="ignore", invalid="ignore"):
        r = v / prev - 1.0
    r[(prev == 0) & (v == 0)] = 0.0
    return r


def as2d(x):
    if isinstance(x, pd.DataFrame):
        return x.to_numpy(dtype=float)
    if isinstance(x, pd.Series):
        return x.to_numpy(dtype=float)[:, None]
    a = np.asarray(x, dtype=float)
    return a[:, None] if a.ndim == 1 else a
