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
"""Volume indicators of pandas_ta. AD, ADOSC, MFI and OBV run on Lean through the TA-Lib shim (the library takes
TA-Lib's there); full rolling sums go through Lean too."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas import DataFrame, Series

import talib as _talib
from pandas_ta._kit import NAN, done, fill, frame, min_periods, pint, roll, tag, use_talib
from pandas_ta.overlap import ema, hl2, hlc3, ma, sma
from pandas_ta.utils import get_drift, get_offset, non_zero_range, signed_series, verify_series

_CAT = "volume"


def ad(high, low, close, volume, open_=None, talib=None, offset=None, **kwargs):
    high, low, close, volume = (verify_series(s) for s in (high, low, close, volume))
    offset = get_offset(offset)
    if use_talib(talib):
        out = _talib.AD(high, low, close, volume)
    else:
        if open_ is not None:
            open_ = verify_series(open_)
            out = non_zero_range(close, open_)
        else:
            out = 2 * close - (high + low)
        out *= volume / non_zero_range(high, low)
        out = out.cumsum()
    return done(out, offset, kwargs, "AD" if open_ is None else "ADo", _CAT)


def adosc(high, low, close, volume, open_=None, fast=None, slow=None, talib=None, offset=None, **kwargs):
    fast, slow = pint(fast, 3), pint(slow, 10)
    n = max(fast, slow)
    high, low, close, volume = (verify_series(s, n) for s in (high, low, close, volume))
    offset = get_offset(offset)
    kwargs.pop("length", None)
    if high is None or low is None or close is None or volume is None:
        return None
    if use_talib(talib):
        out = _talib.ADOSC(high, low, close, volume, fast, slow)
    else:
        a = ad(high=high, low=low, close=close, volume=volume, open_=open_)
        out = ema(close=a, length=fast, **kwargs) - ema(close=a, length=slow, **kwargs)
    return done(out, offset, kwargs, f"ADOSC_{fast}_{slow}", _CAT)


def aobv(close, volume, fast=None, slow=None, max_lookback=None, min_lookback=None, mamode=None, offset=None,
         **kwargs):
    from pandas_ta.trend import long_run, short_run
    fast, slow = pint(fast, 4), pint(slow, 12)
    mx, mn = pint(max_lookback, 2), pint(min_lookback, 2)
    if slow < fast:
        fast, slow = slow, fast
    mamode = mamode if isinstance(mamode, str) else "ema"
    n = max(fast, slow, mx, mn)
    close, volume = verify_series(close, n), verify_series(volume, n)
    offset = get_offset(offset)
    kwargs.pop("length", None)
    run_length = kwargs.pop("run_length", 2)
    if close is None or volume is None:
        return None
    o = obv(close=close, volume=volume, **kwargs)
    maf = ma(mamode, o, length=fast, **kwargs)
    mas = ma(mamode, o, length=slow, **kwargs)
    lr = long_run(maf, mas, length=run_length)
    sr = short_run(maf, mas, length=run_length)
    parts = []
    for s in (o, maf, mas, lr, sr):
        if offset != 0:
            s = s.shift(offset)
        parts.append(fill(s, kwargs))
    o, maf, mas, lr, sr = parts
    m = mamode.lower()[0] if len(mamode) else ""
    data = {o.name: o, f"OBV_min_{mn}": roll(o, mn, "min"), f"OBV_max_{mx}": roll(o, mx, "max"),
            f"OBV{m}_{fast}": maf, f"OBV{m}_{slow}": mas, f"AOBV_LR_{run_length}": lr,
            f"AOBV_SR_{run_length}": sr}
    return frame(data, f"AOBV{m}_{fast}_{slow}_{mn}_{mx}_{run_length}", _CAT)


def cmf(high, low, close, volume, open_=None, length=None, offset=None, **kwargs):
    length = pint(length, 20)
    minp = min_periods(kwargs, length)
    n = max(length, minp)
    high, low, close, volume = (verify_series(s, n) for s in (high, low, close, volume))
    offset = get_offset(offset)
    if high is None or low is None or close is None or volume is None:
        return None
    if open_ is not None:
        open_ = verify_series(open_)
        a = non_zero_range(close, open_)
    else:
        a = 2 * close - (high + low)
    a *= volume / non_zero_range(high, low)
    out = roll(a, length, "sum", min_periods=minp)
    out /= roll(volume, length, "sum", min_periods=minp)
    return done(out, offset, kwargs, f"CMF_{length}", _CAT)


def efi(close, volume, length=None, mamode=None, drift=None, offset=None, **kwargs):
    length = pint(length, 13)
    mamode = mamode if isinstance(mamode, str) else "ema"
    close, volume = verify_series(close, length), verify_series(volume, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None or volume is None:
        return None
    out = ma(mamode, close.diff(drift) * volume, length=length)
    return done(out, offset, kwargs, f"EFI_{length}", _CAT)


def eom(high, low, close, volume, length=None, divisor=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    divisor = divisor if divisor and divisor > 0 else 100000000
    high, low, close, volume = (verify_series(s, length) for s in (high, low, close, volume))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None or volume is None:
        return None
    hlr = non_zero_range(high, low)
    dist = hl2(high=high, low=low)
    dist -= hl2(high=high.shift(drift), low=low.shift(drift))
    box = volume / divisor
    box /= hlr
    out = sma(dist / box, length=length)
    return done(out, offset, kwargs, f"EOM_{length}_{divisor}", _CAT)


def kvo(high, low, close, volume, fast=None, slow=None, signal=None, mamode=None, drift=None, offset=None, **kwargs):
    fast, slow, signal = pint(fast, 34), pint(slow, 55), pint(signal, 13)
    mamode = mamode.lower() if mamode and isinstance(mamode, str) else "ema"
    n = max(fast, slow, signal)
    high, low, close, volume = (verify_series(s, n) for s in (high, low, close, volume))
    offset = get_offset(offset)
    if high is None or low is None or close is None or volume is None:
        return None
    sv = volume * signed_series(hlc3(high, low, close), 1)
    sv = sv.loc[sv.first_valid_index():, ]
    k = ma(mamode, sv, length=fast) - ma(mamode, sv, length=slow)
    ks = ma(mamode, k.loc[k.first_valid_index():, ], length=signal)
    parts = []
    for s in (k, ks):
        if offset != 0:
            s = s.shift(offset)
        parts.append(fill(s, kwargs))
    k, ks = parts
    p = f"_{fast}_{slow}_{signal}"
    tag(k, f"KVO{p}", _CAT)
    tag(ks, f"KVOs{p}", _CAT)
    return frame({k.name: k, ks.name: ks}, f"KVO{p}", _CAT)


def mfi(high, low, close, volume, length=None, talib=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    high, low, close, volume = (verify_series(s, length) for s in (high, low, close, volume))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None or volume is None:
        return None
    if use_talib(talib):
        out = _talib.MFI(high, low, close, volume, length)
    else:
        tp = hlc3(high=high, low=low, close=close)
        rmf = tp * volume
        tdf = DataFrame({"diff": 0, "rmf": rmf, "+mf": 0, "-mf": 0})
        tdf.loc[tp.diff(drift) > 0, "diff"] = 1
        tdf.loc[tdf["diff"] == 1, "+mf"] = rmf
        tdf.loc[tp.diff(drift) < 0, "diff"] = -1
        tdf.loc[tdf["diff"] == -1, "-mf"] = rmf
        ps, ns = roll(tdf["+mf"], length, "sum"), roll(tdf["-mf"], length, "sum")
        out = 100 * ps / (ps + ns)
    return done(out, offset, kwargs, f"MFI_{length}", _CAT)


def nvi(close, volume, length=None, initial=None, offset=None, **kwargs):
    from pandas_ta.momentum import roc
    length = pint(length, 1)
    initial = int(initial) if initial and initial > 0 else 1000
    close, volume = verify_series(close, length), verify_series(volume, length)
    offset = get_offset(offset)
    if close is None or volume is None:
        return None
    sv = signed_series(volume, 1)
    out = (sv[sv < 0].abs() * roc(close=close, length=length)).fillna(0)
    out.iloc[0] = initial
    return done(out.cumsum(), offset, kwargs, f"NVI_{length}", _CAT)


def obv(close, volume, talib=None, offset=None, **kwargs):
    close, volume = verify_series(close), verify_series(volume)
    offset = get_offset(offset)
    if use_talib(talib):
        out = _talib.OBV(close, volume)
    else:
        out = (signed_series(close, initial=1) * volume).cumsum()
    return done(out, offset, kwargs, "OBV", _CAT)


def pvi(close, volume, length=None, initial=None, offset=None, **kwargs):
    from pandas_ta.momentum import roc
    length = pint(length, 1)
    initial = int(initial) if initial and initial > 0 else 1000
    close, volume = verify_series(close, length), verify_series(volume, length)
    offset = get_offset(offset)
    if close is None or volume is None:
        return None
    sv = signed_series(volume, 1)
    out = (roc(close=close, length=length) * sv[sv > 0].abs()).fillna(0)
    out.iloc[0] = initial
    return done(out.cumsum(), offset, kwargs, f"PVI_{length}", _CAT)


def pvol(close, volume, offset=None, **kwargs):
    close, volume = verify_series(close), verify_series(volume)
    offset = get_offset(offset)
    signed = kwargs.pop("signed", False)
    out = close * volume
    if signed:
        out *= signed_series(close, 1)
    return done(out, offset, kwargs, "PVOL", _CAT)


def pvr(close, volume):
    close, volume = verify_series(close), verify_series(volume)
    cd, vd = close.diff().fillna(0), volume.diff().fillna(0)
    out = Series(NAN, index=close.index)
    out.loc[(cd >= 0) & (vd >= 0)] = 1
    out.loc[(cd >= 0) & (vd < 0)] = 2
    out.loc[(cd < 0) & (vd >= 0)] = 3
    out.loc[(cd < 0) & (vd < 0)] = 4
    return tag(out, "PVR", _CAT)


def pvt(close, volume, drift=None, offset=None, **kwargs):
    from pandas_ta.momentum import roc
    close, volume = verify_series(close), verify_series(volume)
    drift = get_drift(drift)
    offset = get_offset(offset)
    out = (roc(close=close, length=drift) * volume).cumsum()
    return done(out, offset, kwargs, "PVT", _CAT)


def vp(close, volume, width=None, **kwargs):
    width = pint(width, 10)
    close, volume = verify_series(close, width), verify_series(volume, width)
    sort_close = kwargs.pop("sort_close", False)
    if close is None or volume is None:
        return None
    sp = signed_series(close, 1)
    pos = volume * sp[sp > 0]
    pos.name = volume.name
    neg = -volume * sp[sp < 0]
    neg.name = volume.name
    v = pd.concat([close, pos, neg], axis=1)
    cc = f"{v.columns[0]}"
    hc, lc, mc = f"high_{cc}", f"low_{cc}", f"mean_{cc}"
    vc = f"{v.columns[1]}"
    pc, nc, tc = f"pos_{vc}", f"neg_{vc}", f"total_{vc}"
    v.columns = [cc, pc, nc]
    if sort_close:
        v[mc] = v[cc]
        out = v.groupby(pd.cut(v[cc], width, include_lowest=True, precision=2), observed=False).agg(
            {mc: "mean", pc: "sum", nc: "sum"})
        out[lc] = [x.left for x in out.index]
        out[hc] = [x.right for x in out.index]
        out = out.reset_index(drop=True)[[lc, mc, hc, pc, nc]]
    else:
        n = len(v)
        bounds = np.array_split(np.arange(n), width)
        out = DataFrame({lc: v[cc].iloc[b].min(), mc: v[cc].iloc[b].mean(), hc: v[cc].iloc[b].max(),
                         pc: v[pc].iloc[b].sum(), nc: v[nc].iloc[b].sum()} for b in bounds)
    out[tc] = out[pc] + out[nc]
    out = fill(out, kwargs)
    return tag(out, f"VP_{width}", _CAT)
