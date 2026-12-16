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
"""Statistics of pandas_ta. STDEV and VAR run on Lean through the TA-Lib shim (the library takes TA-Lib's STDDEV and
VAR, population formulas, whatever ddof says); full rolling sums go through Lean too; median, quantile, skew and
kurtosis keep pandas' rolling functions."""
from __future__ import annotations

import numpy as np
from pandas import DataFrame, DatetimeIndex, Series

import talib as _talib
from pandas_ta._kit import done, min_periods, pfloat, pint, roll, tag, use_talib
from pandas_ta.overlap import sma
from pandas_ta.utils import get_offset, verify_series

_CAT = "statistics"


def entropy(close, length=None, base=None, offset=None, **kwargs):
    length = pint(length, 10)
    base = pfloat(base, 2.0)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    p = close / roll(close, length, "sum")
    out = roll(-p * np.log(p) / np.log(base), length, "sum")
    return done(out, offset, kwargs, f"ENTP_{length}", _CAT)


def _rolling_stat(close, length, default, kwargs, fn):
    length = pint(length, default)
    minp = min_periods(kwargs, length)
    close = verify_series(close, max(length, minp))
    if close is None:
        return None, length
    return fn(close.rolling(length, min_periods=minp)), length


def kurtosis(close, length=None, offset=None, **kwargs):
    out, length = _rolling_stat(close, length, 30, kwargs, lambda r: r.kurt())
    if out is None:
        return None
    return done(out, get_offset(offset), kwargs, f"KURT_{length}", _CAT)


def mad(close, length=None, offset=None, **kwargs):
    def mad_(x):
        return np.fabs(x - x.mean()).mean()
    out, length = _rolling_stat(close, length, 30, kwargs, lambda r: r.apply(mad_, raw=True))
    if out is None:
        return None
    return done(out, get_offset(offset), kwargs, f"MAD_{length}", _CAT)


def median(close, length=None, offset=None, **kwargs):
    out, length = _rolling_stat(close, length, 30, kwargs, lambda r: r.median())
    if out is None:
        return None
    return done(out, get_offset(offset), kwargs, f"MEDIAN_{length}", _CAT)


def quantile(close, length=None, q=None, offset=None, **kwargs):
    q = float(q) if q and q > 0 and q < 1 else 0.5
    out, length = _rolling_stat(close, length, 30, kwargs, lambda r: r.quantile(q))
    if out is None:
        return None
    return done(out, get_offset(offset), kwargs, f"QTL_{length}_{q}", _CAT)


def skew(close, length=None, offset=None, **kwargs):
    out, length = _rolling_stat(close, length, 30, kwargs, lambda r: r.skew())
    if out is None:
        return None
    return done(out, get_offset(offset), kwargs, f"SKEW_{length}", _CAT)


def stdev(close, length=None, ddof=None, talib=None, offset=None, **kwargs):
    length = pint(length, 30)
    ddof = int(ddof) if isinstance(ddof, int) and ddof >= 0 and ddof < length else 1
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.STDDEV(close, length)
    else:
        out = variance(close=close, length=length, ddof=ddof).apply(np.sqrt)
    return done(out, offset, kwargs, f"STDEV_{length}", _CAT)


def tos_stdevall(close, length=None, stds=None, ddof=None, offset=None, **kwargs):
    stds = stds if isinstance(stds, list) and len(stds) > 0 else [1, 2, 3]
    if min(stds) <= 0:
        return None
    if not all(i < j for i, j in zip(stds, stds[1:])):
        stds = stds[::-1]
    ddof = int(ddof) if ddof and ddof >= 0 and ddof < length else 1
    offset = get_offset(offset)
    props = "TOS_STDEVALL"
    if length is None:
        length = close.size
    else:
        length = int(length) if isinstance(length, int) and length > 2 else 30
        close = close.iloc[-length:]
        props = f"{props}_{length}"
    close = verify_series(close, length)
    if close is None:
        return None
    X = src_index = close.index
    if isinstance(close.index, DatetimeIndex):
        X = np.arange(length)
        close = np.array(close)
    m, b = np.polyfit(X, close, 1)
    lr = Series(m * X + b, index=src_index)
    sd = np.std(close, ddof=ddof)
    df = DataFrame({f"{props}_LR": lr}, index=src_index)
    for i in stds:
        df[f"{props}_L_{i}"] = lr - i * sd
        df[f"{props}_U_{i}"] = lr + i * sd
    if offset != 0:
        df = df.shift(offset)
    if "fillna" in kwargs:
        df = df.fillna(kwargs["fillna"])
    if "fill_method" in kwargs:
        from pandas_ta._kit import fill_by
        df = fill_by(df, kwargs["fill_method"])
    return tag(df, props, _CAT)


def variance(close, length=None, ddof=None, talib=None, offset=None, **kwargs):
    length = pint(length, 30, above=1)
    ddof = int(ddof) if isinstance(ddof, int) and ddof >= 0 and ddof < length else 1
    minp = min_periods(kwargs, length)
    close = verify_series(close, max(length, minp))
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.VAR(close, length)
    else:
        out = roll(close, length, "var", min_periods=minp, ddof=ddof)
    return done(out, offset, kwargs, f"VAR_{length}", _CAT)


def zscore(close, length=None, std=None, offset=None, **kwargs):
    length = pint(length, 30, above=1)
    std = float(std) if std and std > 1 else 1
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    std *= stdev(close=close, length=length, **kwargs)
    mean = sma(close=close, length=length, **kwargs)
    return done((close - mean) / std, offset, kwargs, f"ZS_{length}", _CAT)
