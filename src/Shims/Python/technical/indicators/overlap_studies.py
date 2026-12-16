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
"""Moving averages and bands of `technical.indicators` (overlap studies). The averages are the TA-Lib shim's, i.e.
Lean's; the windows go through technical._ops."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

import talib
import talib.abstract as ta
from technical._ops import rolling

_BAND_MA = {"sma": ta.SMA, "ema": ta.EMA, "dema": ta.DEMA, "tema": ta.TEMA}


def bollinger_bands(dataframe: pd.DataFrame, period: int = 21, stdv: int = 2, field: str = "close",
                    colum_prefix: str = "bb", ma_type: str = "sma") -> pd.DataFrame:
    """a copy of the frame with <prefix>_lower / _middle / _upper: the chosen average +- stdv sample deviations"""
    out = dataframe.copy()
    price = out[field]
    middle = _BAND_MA.get(str(ma_type).lower(), ta.SMA)(price, period)
    width = rolling(price, period, "std") * stdv
    out[f"{colum_prefix}_lower"] = middle - width
    out[f"{colum_prefix}_middle"] = middle
    out[f"{colum_prefix}_upper"] = middle + width
    return out


def dema(dataframe, period, field="close"):
    return ta.DEMA(dataframe, timeperiod=period, price=field)


def zema(dataframe, period, field="close"):
    """the library's alias of dema (with its deprecation warning)"""
    warnings.warn("zema is deprecated, use dema instead", FutureWarning)
    return dema(dataframe, period, field)


def ema(dataframe: pd.DataFrame, period: int, field="close") -> pd.Series:
    return ta.EMA(dataframe, timeperiod=period, price=field)


def rma(dataframe: pd.DataFrame, period: int, field="close") -> pd.Series:
    """Wilder's running average: the SMA of the first `period` values, then (prev x (period - 1) + value) / period;
    NaN before (all NaN when the frame is shorter than one period)"""
    price = dataframe[field].astype("float64")
    n = int(period)
    if len(price) < n:
        return pd.Series(np.nan, index=price.index, name=field)
    a = price.to_numpy(dtype=float, na_value=np.nan)
    if not np.isnan(a).any():
        from quantrolean_shims import lean
        out = lean.run_values(lean.indicators().WilderMovingAverage(n), a)
        return pd.Series(out, index=price.index, name=field)
    # with gaps: pandas' exponential weighting over absolute positions, seeded with the (NaN-skipping) first mean
    seeded = price.copy()
    seeded.iloc[:n - 1] = np.nan
    seeded.iloc[n - 1] = price.iloc[:n].mean()
    return seeded.ewm(alpha=1.0 / n, adjust=False).mean()


def sma(dataframe, period, field="close"):
    return ta.SMA(dataframe, timeperiod=period, price=field)


def tema(dataframe, period, field="close"):
    return ta.TEMA(dataframe, timeperiod=period, price=field)


def hull_moving_average(dataframe, period, field="close"):
    """the library forwards to TA-Lib's HMA (with its deprecation warning)"""
    warnings.warn("technical.indicators.hull_moving_average is deprecated and will be removed in a future version, "
                  "use talib.HMA instead.", FutureWarning, stacklevel=2)
    return talib.HMA(dataframe[field], timeperiod=period)


def vwma(df, window, price="close"):
    """volume weighted average: rolling sum of price x volume over rolling sum of volume"""
    return rolling(df[price] * df["volume"], window, "sum") / rolling(df["volume"], window, "sum")
