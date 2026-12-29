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
"""The compiled functions of vectorbtpro (vbt.nb, vbt.pf_nb.select_nb, vbt.dt_nb, vbt.ret_nb) that scripts call: [NB-WORDS] arrays of
one column (.._1d_nb) or of several; times are nanoseconds since 1970, days start at midnight UTC as the index stores them."""
from __future__ import annotations

import types

import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(*args, **kwargs):
        return args[0] if args and callable(args[0]) else (lambda f: f)


@njit
def fshift_1d_nb(arr, n=1, fill_value=np.nan):
    out = np.empty(len(arr), dtype=np.float64)
    for i in range(len(arr)):
        out[i] = arr[i - n] if 0 <= i - n < len(arr) else fill_value
    return out


@njit
def bshift_1d_nb(arr, n=1, fill_value=np.nan):
    return fshift_1d_nb(arr, -n, fill_value)


@njit
def diff_1d_nb(arr, n=1):
    return arr - fshift_1d_nb(arr, n)


@njit
def pct_change_1d_nb(arr, n=1):
    return arr / fshift_1d_nb(arr, n) - 1


@njit
def ffill_1d_nb(arr):
    out, last = np.empty(len(arr), dtype=np.float64), np.nan
    for i in range(len(arr)):
        if not np.isnan(arr[i]):
            last = arr[i]
        out[i] = last
    return out


@njit
def bfill_1d_nb(arr):
    return ffill_1d_nb(arr[::-1])[::-1]


@njit
def fbfill_1d_nb(arr):
    return bfill_1d_nb(ffill_1d_nb(arr))


@njit
def crossed_above_1d_nb(arr1, arr2, wait=0, dropna=False):
    out, below = np.zeros(len(arr1), dtype=np.bool_), False
    for i in range(len(arr1)):
        a, b = arr1[i], arr2[i]
        if np.isnan(a) or np.isnan(b):
            below = False
        elif a > b:
            out[i], below = below, False
        elif a < b:
            below = True
    return out


@njit
def crossed_below_1d_nb(arr1, arr2, wait=0, dropna=False):
    return crossed_above_1d_nb(arr2, arr1, wait, dropna)


@njit
def rolling_mean_1d_nb(arr, window, minp=None):
    need = window if minp is None else minp
    out = np.full(len(arr), np.nan)
    for i in range(len(arr)):
        s, n = 0.0, 0
        for k in range(max(0, i - window + 1), i + 1):
            if not np.isnan(arr[k]):
                s += arr[k]
                n += 1
        if n >= need and n > 0:
            out[i] = s / n
    return out


@njit
def rolling_std_1d_nb(arr, window, minp=None, ddof=0):
    need, mean = window if minp is None else minp, rolling_mean_1d_nb(arr, window, minp)
    out = np.full(len(arr), np.nan)
    for i in range(len(arr)):
        s, n = 0.0, 0
        for k in range(max(0, i - window + 1), i + 1):
            if not np.isnan(arr[k]):
                s += (arr[k] - mean[i]) ** 2
                n += 1
        if n >= need and n > ddof:
            out[i] = np.sqrt(s / (n - ddof))
    return out


@njit
def rolling_max_1d_nb(arr, window, minp=None):
    need = window if minp is None else minp
    out = np.full(len(arr), np.nan)
    for i in range(len(arr)):
        best, n = -np.inf, 0
        for k in range(max(0, i - window + 1), i + 1):
            if not np.isnan(arr[k]):
                best, n = max(best, arr[k]), n + 1
        if n >= need and n > 0:
            out[i] = best
    return out


@njit
def rolling_min_1d_nb(arr, window, minp=None):
    return -rolling_max_1d_nb(-arr, window, minp)


@njit
def _smooth(arr, alpha, need):
    out, value, n = np.full(len(arr), np.nan), np.nan, 0
    for i in range(len(arr)):
        if not np.isnan(arr[i]):
            value = arr[i] if n == 0 else value + alpha * (arr[i] - value)
            n += 1
        if n >= need and n > 0:
            out[i] = value
    return out


@njit
def ewm_mean_1d_nb(arr, span, minp=None, adjust=False):
    return _smooth(arr, 2 / (span + 1), span if minp is None else minp)


@njit
def wwm_mean_1d_nb(arr, period, minp=None, adjust=False):
    return _smooth(arr, 1 / period, period if minp is None else minp)


@njit
def true_range_1d_nb(high, low, close):
    out = np.empty(len(close), dtype=np.float64)
    for i in range(len(close)):
        out[i] = high[i] - low[i]
        if i > 0 and not np.isnan(close[i - 1]):
            out[i] = max(out[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
    return out


def _columns(function):
    """the same for every column of 2-D arrays"""
    def call(*args, **kwargs):
        wide = [np.asarray(a).reshape(len(a), -1) if isinstance(a, np.ndarray) else a for a in args]
        n = max(a.shape[1] for a in wide if isinstance(a, np.ndarray))
        return np.column_stack([function(*(a[:, min(c, a.shape[1] - 1)] if isinstance(a, np.ndarray) else a for a in wide), **kwargs) for c in range(n)])
    return call


for _name in [n for n in dir() if n.endswith("_1d_nb")]:
    globals()[_name.replace("_1d_nb", "_nb")] = _columns(globals()[_name])


@njit
def nanmean_nb(arr):
    return np.array([np.nanmean(arr[:, c]) for c in range(arr.shape[1])])


@njit
def mean_reduce_nb(arr):
    return np.nanmean(arr)


@njit
def sum_reduce_nb(arr):
    return np.nansum(arr)


@njit
def min_reduce_nb(arr):
    return np.nanmin(arr)


@njit
def max_reduce_nb(arr):
    return np.nanmax(arr)


@njit
def first_reduce_nb(arr):
    return arr[0]


@njit
def last_reduce_nb(arr):
    return arr[-1]


# ---- times: nanoseconds
S, M, H, D = 10 ** 9, 60 * 10 ** 9, 3600 * 10 ** 9, 86400 * 10 ** 9


@njit
def second_nb(ts):
    return ts // S % 60


@njit
def minute_nb(ts):
    return ts // M % 60


@njit
def hour_nb(ts):
    return ts // H % 24


@njit
def days_nb(ts):
    return ts // D


@njit
def weekday_nb(ts):
    """0 is Monday, as pandas counts"""
    return (ts // D + 3) % 7


@njit
def day_changed_nb(ts1, ts2):
    return ts1 // D != ts2 // D


@njit
def hours_nb(ts):
    return ts // H


@njit
def minutes_nb(ts):
    return ts // M


dt_nb = types.ModuleType("vectorbtpro.dt_nb")
for _name in ("second_nb", "minute_nb", "hour_nb", "days_nb", "weekday_nb", "day_changed_nb", "hours_nb", "minutes_nb"):
    setattr(dt_nb, _name, globals()[_name])
dt_nb.s_ns, dt_nb.m_ns, dt_nb.h_ns, dt_nb.d_ns = S, M, H, D


# ---- returns
@njit
def total_return_1d_nb(returns):
    value = 1.0
    for r in returns:
        if not np.isnan(r):
            value *= 1 + r
    return value - 1


@njit
def sharpe_ratio_1d_nb(returns, ann_factor=365.0, ddof=0):
    x = returns[~np.isnan(returns)]
    if len(x) <= ddof:
        return np.nan
    mean = np.mean(x)
    std = np.sqrt(np.sum((x - mean) ** 2) / (len(x) - ddof))
    return mean / std * np.sqrt(ann_factor) if std > 0 else np.inf


@njit
def _over(a, b):
    return a / b if b != 0 else np.inf


@njit
def annualized_return_1d_nb(returns, ann_factor=365.0, log_returns=False, periods=None):
    n = len(returns) if periods is None else periods
    return (1 + total_return_1d_nb(returns)) ** (ann_factor / n) - 1 if n > 0 else np.nan


@njit
def annualized_volatility_1d_nb(returns, ann_factor=365.0, levy_alpha=2.0, ddof=0, minp=None):
    x = returns[~np.isnan(returns)]
    return np.sqrt(np.sum((x - np.mean(x)) ** 2) / (len(x) - ddof)) * ann_factor ** (1 / levy_alpha) if len(x) > ddof else np.nan


@njit
def max_drawdown_1d_nb(returns, log_returns=False):
    value, top, worst = 1.0, 1.0, 0.0
    for r in returns:
        if not np.isnan(r):
            value *= 1 + r
            top = max(top, value)
            worst = min(worst, value / top - 1)
    return worst


@njit
def calmar_ratio_1d_nb(returns, ann_factor=365.0, log_returns=False, periods=None):
    worst = max_drawdown_1d_nb(returns)
    return annualized_return_1d_nb(returns, ann_factor) / abs(worst) if worst != 0 else np.nan


@njit
def downside_risk_1d_nb(returns, ann_factor=365.0):
    x = returns[~np.isnan(returns)]
    return np.sqrt(np.mean(np.minimum(x, 0.0) ** 2)) * np.sqrt(ann_factor) if len(x) else np.nan


@njit
def sortino_ratio_1d_nb(returns, ann_factor=365.0):
    x = returns[~np.isnan(returns)]
    return _over(np.mean(x) * ann_factor, downside_risk_1d_nb(x, ann_factor)) if len(x) else np.nan


@njit
def omega_ratio_1d_nb(returns):
    x = returns[~np.isnan(returns)]
    return _over(np.sum(np.maximum(x, 0.0)), -np.sum(np.minimum(x, 0.0)))


@njit
def profit_factor_1d_nb(returns):
    return omega_ratio_1d_nb(returns)


@njit
def information_ratio_1d_nb(returns, ddof=0):
    return sharpe_ratio_1d_nb(returns, 1.0, ddof)


@njit
def tail_ratio_1d_nb(returns):
    x = returns[~np.isnan(returns)]
    return _over(abs(np.percentile(x, 95)), abs(np.percentile(x, 5))) if len(x) else np.nan


@njit
def value_at_risk_1d_nb(returns, cutoff=0.05):
    x = returns[~np.isnan(returns)]
    return np.percentile(x, 100 * cutoff) if len(x) else np.nan


@njit
def cond_value_at_risk_1d_nb(returns, cutoff=0.05):
    x = np.sort(returns[~np.isnan(returns)])
    return np.mean(x[:int((len(x) - 1) * cutoff) + 1]) if len(x) else np.nan


ret_nb = types.ModuleType("vectorbtpro.ret_nb")
for _name in ("annualized_return", "annualized_volatility", "max_drawdown", "calmar_ratio", "downside_risk", "sortino_ratio", "omega_ratio", "profit_factor",
              "information_ratio", "tail_ratio", "value_at_risk", "cond_value_at_risk"):
    setattr(ret_nb, _name + "_1d_nb", globals()[_name + "_1d_nb"])
ret_nb.total_return_1d_nb, ret_nb.sharpe_ratio_1d_nb = total_return_1d_nb, sharpe_ratio_1d_nb
ret_nb.total_return_nb = lambda returns, *a, **k: np.array([total_return_1d_nb(c) for c in np.asarray(returns).reshape(len(returns), -1).T])
ret_nb.sharpe_ratio_nb = lambda returns, ann_factor=365.0, ddof=0, **k: np.array(
    [sharpe_ratio_1d_nb(c, ann_factor, ddof) for c in np.asarray(returns).reshape(len(returns), -1).T])
