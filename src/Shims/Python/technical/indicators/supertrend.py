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
"""SuperTrend of `technical.indicators`: returns (value ndarray, direction ndarray of "up" / "down" / None)."""
from __future__ import annotations

import numpy as np
import pandas as pd

import talib
from technical._ops import rolling


def supertrend(dataframe: pd.DataFrame, period: int = 10, multiplier: int = 3):
    """bands = (high + low) / 2 +- multiplier x SMA(true range, period); each band only tightens until the close
    crosses it; the trend line follows the upper band until the close rises above it, then the lower band"""
    h, l_, c = (dataframe[k].to_numpy(dtype=float, na_value=np.nan) for k in ("high", "low", "close"))
    n = len(c)
    p = int(period)
    avg_tr = rolling(pd.Series(talib.TRANGE(h, l_, c)), p, "mean").to_numpy()
    mid = (h + l_) / 2
    up_basic, lo_basic = mid + multiplier * avg_tr, mid - multiplier * avg_tr
    up, lo, st = np.zeros(n), np.zeros(n), np.zeros(n)
    for i in range(p, n):
        up[i] = up_basic[i] if (up_basic[i] < up[i - 1] or c[i - 1] > up[i - 1]) else up[i - 1]
        lo[i] = lo_basic[i] if (lo_basic[i] > lo[i - 1] or c[i - 1] < lo[i - 1]) else lo[i - 1]
    for i in range(p, n):
        if st[i - 1] == up[i - 1]:
            st[i] = up[i] if c[i] <= up[i] else lo[i]
        elif st[i - 1] == lo[i - 1]:
            st[i] = lo[i] if c[i] >= lo[i] else up[i]
    direction = np.where(st > 0, np.where(c < st, "down", "up"), None)
    return st, direction
