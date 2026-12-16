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
"""Volatility indicators of `technical.indicators`."""
from __future__ import annotations

import numpy as np
import pandas as pd

import talib
from technical._ops import rolling


def atr_percent(dataframe, period: int = 14):
    """qtpylib's ATR as a percentage of the close"""
    from freqtrade.vendor.qtpylib.indicators import atr
    return (atr(dataframe, period) / dataframe["close"]) * 100


def chopiness(dataframe, period: int = 14):
    """Choppiness index, 0..100: 100 x log10(sum of the true ranges / (highest high - lowest low)) / log10(period).
    The true range starts at the second bar (the first has no previous close), so the first value is at bar
    `period`."""
    h, l_, c = (dataframe[k].to_numpy(dtype=float, na_value=np.nan) for k in ("high", "low", "close"))
    # bars without high, low or previous close carry no true range and are left out of the window (the window
    # counts the bars that have one), as the library's dropna() before its rolling sum does
    pc = np.r_[np.nan, c[:-1]]
    has_tr = ~(np.isnan(h) | np.isnan(l_) | np.isnan(pc))
    tr = pd.Series(talib.TRANGE(h, l_, c), index=dataframe.index)[has_tr]
    tr_sum = rolling(tr, period, "sum").reindex(dataframe.index)
    rng = rolling(dataframe["high"], period, "max") - rolling(dataframe["low"], period, "min")
    return 100 * np.log10(tr_sum / rng) / np.log10(period)
