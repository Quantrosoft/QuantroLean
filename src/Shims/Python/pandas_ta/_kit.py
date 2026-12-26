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
"""Internal helpers of the pandas_ta shim: argument defaults, the TA-Lib switch, the common tail of every indicator
(offset, fillna, fill_method, name, category) and index-faithful element access for the bar loops."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from quantrolean_shims.rolling import rolling as _rolling

NAN = np.nan


def pint(x, default, above=0):
    """the library's `int(x) if x and x > above else default`"""
    return int(x) if x and x > above else default


def pfloat(x, default, above=0):
    return float(x) if x and x > above else default


def nfloat(x, default):
    """`float(x) if x else default` (scalars that may be negative)"""
    return float(x) if x else default


def frac(x, default):
    """`float(x) if x and 0 < x < 1 else default`"""
    return float(x) if x and x > 0 and x < 1 else default


def min_periods(kwargs, default):
    v = kwargs.get("min_periods")
    return int(v) if "min_periods" in kwargs and v is not None else default


def use_talib(talib) -> bool:
    """the TA-Lib branch: talib importable (the QuantroLean TA-Lib shim on Lean is) and not switched off"""
    from pandas_ta import Imports
    return bool(Imports["talib"]) and (bool(talib) if isinstance(talib, bool) else True)


def fill(obj, kwargs):
    """fillna value, then fill_method, as every indicator ends"""
    if obj is None:
        return obj
    if "fillna" in kwargs:
        obj = obj.fillna(kwargs["fillna"])
    if "fill_method" in kwargs:
        obj = fill_by(obj, kwargs["fill_method"])
    return obj


def fill_by(obj, method):
    """pandas' fillna(method=...) of the library's time"""
    if method in ("ffill", "pad"):
        return obj.ffill()
    if method in ("bfill", "backfill"):
        return obj.bfill()
    if method is None:
        raise ValueError("Must specify a fill 'value' or 'method'.")
    raise ValueError(f"Invalid fill method. Expecting pad (ffill) or backfill (bfill). Got {method}")


def tag(obj, name=None, category=None):
    """name and category of a result (the category is a plain attribute, as in the library)"""
    if isinstance(obj, pd.DataFrame):
        from quantrolean_shims import slips
        if slips.on():      # [AUTHOR-SLIPS] a column is also found as BBU_20_2 (for BBU_20_2.0)
            obj = slips.named_frame()(obj)
    if name is not None:
        obj.name = name
    if category is not None:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            obj.category = category
    return obj


def done(obj, offset, kwargs, name=None, category=None):
    """offset shift, fillna / fill_method, name, category: the tail of a single-series indicator"""
    if offset != 0:
        obj = obj.shift(offset)
    obj = fill(obj, kwargs)
    return tag(obj, name, category)


def frame(cols: dict, name, category, index=None):
    df = pd.DataFrame(cols) if index is None else pd.DataFrame(cols, index=index)
    return tag(df, name, category)


def roll(s, n, kind, min_periods=None, ddof=1):
    """pandas' s.rolling(n, min_periods).<kind>() with Lean's windows where they give the same numbers"""
    return _rolling(s, n, kind, ddof=ddof, min_periods=min_periods)


def seq(s: pd.Series) -> np.ndarray:
    """the values the library's loops read with s[i] for i = 0, 1, ...: positions for a non-integer index or a
    0..m-1 range, labels otherwise (pandas raises KeyError for a missing label, as the library then does)"""
    idx = s.index
    if not pd.api.types.is_integer_dtype(idx) or (isinstance(idx, pd.RangeIndex) and idx.start == 0
                                                   and idx.step == 1):
        return s.to_numpy(dtype=float, na_value=np.nan)
    return s.loc[list(range(len(s)))].to_numpy(dtype=float, na_value=np.nan)


def arr(s) -> np.ndarray:
    return s.to_numpy(dtype=float, na_value=np.nan) if isinstance(s, pd.Series) else np.asarray(s, dtype=float)
