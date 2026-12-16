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
"""Candle patterns of pandas_ta. The TA-Lib patterns (CDL...) run through the TA-Lib shim, whose candle patterns are
Lean's where Lean has them; doji and inside are the library's own formulas; Heikin-Ashi and candle z-scores."""
from __future__ import annotations

import numpy as np
from pandas import DataFrame, Series

from pandas_ta._kit import done, fill, fill_by, pint, tag
from pandas_ta.overlap import sma
from pandas_ta.utils import candle_color, get_offset, high_low_range, is_percent, real_body, verify_series

_CAT = "candles"

ALL_PATTERNS = ["2crows", "3blackcrows", "3inside", "3linestrike", "3outside", "3starsinsouth", "3whitesoldiers",
                "abandonedbaby", "advanceblock", "belthold", "breakaway", "closingmarubozu", "concealbabyswall",
                "counterattack", "darkcloudcover", "doji", "dojistar", "dragonflydoji", "engulfing",
                "eveningdojistar", "eveningstar", "gapsidesidewhite", "gravestonedoji", "hammer", "hangingman",
                "harami", "haramicross", "highwave", "hikkake", "hikkakemod", "homingpigeon", "identical3crows",
                "inneck", "inside", "invertedhammer", "kicking", "kickingbylength", "ladderbottom", "longleggeddoji",
                "longline", "marubozu", "matchinglow", "mathold", "morningdojistar", "morningstar", "onneck",
                "piercing", "rickshawman", "risefall3methods", "separatinglines", "shootingstar", "shortline",
                "spinningtop", "stalledpattern", "sticksandwich", "takuri", "tasukigap", "thrusting", "tristar",
                "unique3river", "upsidegap2crows", "xsidegap3methods"]
CDL_PATTERN_NAMES = ALL_PATTERNS


def cdl_doji(open_, high, low, close, length=None, factor=None, scalar=None, asint=True, offset=None, **kwargs):
    length = pint(length, 10)
    factor = float(factor) if is_percent(factor) else 10
    scalar = float(scalar) if scalar else 100
    open_, high, low, close = (verify_series(s, length) for s in (open_, high, low, close))
    offset = get_offset(offset)
    naive = kwargs.pop("naive", False)
    if open_ is None or high is None or low is None or close is None:
        return None
    body = real_body(open_, close).abs()
    hlr = high_low_range(high, low).abs()
    doji = body < 0.01 * factor * sma(hlr, length)
    if naive:
        doji.iloc[:length] = body < 0.01 * factor * hlr
    if asint:
        doji = scalar * doji.astype(int)
    return done(doji, offset, kwargs, f"CDL_DOJI_{length}_{0.01 * factor}", _CAT)


def cdl_inside(open_, high, low, close, asbool=False, offset=None, **kwargs):
    open_, high, low, close = (verify_series(s) for s in (open_, high, low, close))
    offset = get_offset(offset)
    inside = (high.diff() < 0) & (low.diff() > 0)
    if not asbool:
        inside = inside * candle_color(open_, close)
    return done(inside, offset, kwargs, "CDL_INSIDE", _CAT)


def cdl_pattern(open_, high, low, close, name="all", scalar=None, offset=None, **kwargs):
    from pandas_ta import Imports
    open_, high, low, close = (verify_series(s) for s in (open_, high, low, close))
    offset = get_offset(offset)
    scalar = float(scalar) if scalar else 100
    own = {"doji": cdl_doji, "inside": cdl_inside}
    if name == "all":
        name = ALL_PATTERNS
    if type(name) is str:
        name = [name]
    result = {}
    for n in name:
        if n not in ALL_PATTERNS:
            print(f"[X] There is no candle pattern named {n} available!")
            continue
        if n in own:
            r = own[n](open_, high, low, close, offset=offset, scalar=scalar, **kwargs)
            result[r.name] = r
            continue
        if not Imports["talib"]:
            print(f"[X] Please install TA-Lib to use {n}. (pip install TA-Lib)")
            continue
        import talib.abstract as tala
        r = Series(tala.Function(f"CDL{n.upper()}")(open_, high, low, close, **kwargs) / 100 * scalar)
        r.index = close.index
        if offset != 0:
            r = r.shift(offset)
        result[f"CDL_{n.upper()}"] = fill(r, kwargs)
    if len(result) == 0:
        return None
    return tag(DataFrame(result), "CDL_PATTERN", _CAT)


cdl = cdl_pattern


def cdl_z(open_, high, low, close, length=None, full=None, ddof=None, offset=None, **kwargs):
    from pandas_ta.statistics import zscore
    length = pint(length, 30)
    ddof = int(ddof) if ddof and ddof >= 0 and ddof < length else 1
    open_, high, low, close = (verify_series(s, length) for s in (open_, high, low, close))
    offset = get_offset(offset)
    full = bool(full) if full is not None and full else False
    if open_ is None or high is None or low is None or close is None:
        return None
    if full:
        length = close.size
    z = [zscore(s, length=length, ddof=ddof) for s in (open_, high, low, close)]
    props = "a" if full else f"_{length}_{ddof}"
    df = DataFrame({f"open_Z{props}": z[0], f"high_Z{props}": z[1], f"low_Z{props}": z[2],
                    f"close_Z{props}": z[3]})
    if full:
        df = df.bfill()
    if offset != 0:
        df = df.shift(offset)
    df = fill(df, kwargs)
    return tag(df, f"CDL_Z{props}", _CAT)


def ha(open_, high, low, close, offset=None, **kwargs):
    open_, high, low, close = (verify_series(s) for s in (open_, high, low, close))
    offset = get_offset(offset)
    hc = (0.25 * (open_ + high + low + close)).to_numpy(dtype=float, na_value=np.nan)
    ho = np.empty(close.size)
    ho[0] = 0.5 * (open_.iloc[0] + close.iloc[0])
    for i in range(1, close.size):
        ho[i] = 0.5 * (ho[i - 1] + hc[i - 1])
    df = DataFrame({"HA_open": ho, "HA_high": high, "HA_low": low, "HA_close": hc}, index=close.index)
    df["HA_high"] = df[["HA_open", "HA_high", "HA_close"]].max(axis=1)
    df["HA_low"] = df[["HA_open", "HA_low", "HA_close"]].min(axis=1)
    if offset != 0:
        df = df.shift(offset)
    df = fill(df, kwargs)
    return tag(df, "Heikin-Ashi", _CAT)
