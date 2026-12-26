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
"""Series checks and small series transforms of pandas_ta.utils."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from pandas import DataFrame, Series  # noqa: F401  (public through `from pandas_ta.utils import *`)
from pandas.api.types import is_datetime64_any_dtype

EPSILON = sys.float_info.epsilon


def _camelCase2Title(x: str):
    return re.sub(r"([a-z])([A-Z])", r"\g<1> \g<2>", x).title()


def category_files(category: str) -> list:
    """indicator names of a category (the shim keeps one module per category)"""
    from pandas_ta import Category
    return list(Category.get(category, []))


def get_drift(x: int) -> int:
    return int(x) if isinstance(x, int) and x != 0 else 1


def get_offset(x: int) -> int:
    return int(x) if isinstance(x, int) else 0


def is_datetime_ordered(df) -> bool:
    if not is_datetime64_any_dtype(df.index):
        return False
    return bool(df.index[0] < df.index[-1])


def is_percent(x) -> bool:
    if isinstance(x, (int, float)):
        return x is not None and 0 <= x <= 100
    return False


def non_zero_range(high: Series, low: Series) -> Series:
    """high - low, lifted by the float epsilon everywhere when any difference is exactly zero"""
    diff = high - low
    if diff.eq(0).any().any():
        diff = diff + EPSILON
    return diff


def recent_maximum_index(x):
    """bars back to the newest maximum of a window (raw ndarray)"""
    return int(np.argmax(x[::-1]))


def recent_minimum_index(x):
    return int(np.argmin(x[::-1]))


def signed_series(series: Series, initial: int = None) -> Series:
    """+1 / -1 where the series rises / falls, 0 where it stays, `initial` on the first bar"""
    series = verify_series(series)
    sign = series.diff(1)
    sign[sign > 0] = 1
    sign[sign < 0] = -1
    sign.iloc[0] = initial
    return sign


def tal_ma(name: str) -> int:
    from pandas_ta import Imports
    if Imports["talib"] and isinstance(name, str) and len(name) > 1:
        from talib import MA_Type
        codes = {"sma": MA_Type.SMA, "ema": MA_Type.EMA, "wma": MA_Type.WMA, "dema": MA_Type.DEMA,
                 "tema": MA_Type.TEMA, "trima": MA_Type.TRIMA, "kama": MA_Type.KAMA, "mama": MA_Type.MAMA,
                 "t3": MA_Type.T3}
        return codes.get(name.lower(), 0)
    return 0


def unsigned_differences(series: Series, amount: int = None, **kwargs):
    """(rising, falling) flags of series.diff(amount), 0 / 1 (floats unless asint)"""
    amount = int(amount) if amount is not None else 1
    d = series.diff(amount).fillna(0)
    positive = (d > 0).astype(float)
    negative = (d < 0).astype(float)
    positive.name = negative.name = series.name
    if kwargs.pop("asint", False):
        positive = positive.astype(int)
        negative = negative.astype(int)
    return positive, negative


def verify_series(series: Series, min_length: int = None) -> Series:
    """the series, or None when it is not a Series or shorter than min_length"""
    has_length = min_length is not None and isinstance(min_length, int)
    if series is not None and isinstance(series, Series):
        return None if has_length and series.size < min_length else series
    if getattr(series, "ndim", 0) == 1 and getattr(series, "dtype", None) != object:
        from quantrolean_shims import slips     # [AUTHOR-SLIPS] an array of backtesting.py or numpy: the library gives None
        if slips.on():
            slips.note("pandas_ta given an array")
            return verify_series(slips._series(series), min_length)
    return None


def _module_path() -> Path:
    return Path(__file__).resolve().parent
