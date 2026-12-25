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
"""Volatility indicators of pandas_ta. ATR, BBANDS, NATR and TRANGE run on Lean through the TA-Lib shim (the library
takes TA-Lib's there); full rolling windows go through Lean too."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas import DataFrame, Series

import talib as _talib
from pandas_ta._kit import NAN, done, fill, frame, pfloat, pint, roll, seq, tag, use_talib
from pandas_ta.overlap import ema, hlc3, ma, sma
from pandas_ta.utils import (get_drift, get_offset, high_low_range, non_zero_range, tal_ma, unsigned_differences,
                             verify_series)

_CAT = "volatility"


def _cols(parts, offset, kwargs):
    out = []
    for s in parts:
        if offset != 0:
            s = s.shift(offset)
        out.append(fill(s, kwargs))
    return out


def aberration(high, low, close, length=None, atr_length=None, offset=None, **kwargs):
    length, atr_length = pint(length, 5), pint(atr_length, 15)
    n = max(atr_length, length)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    a = atr(high=high, low=low, close=close, length=atr_length)
    zg = sma(hlc3(high=high, low=low, close=close), length)
    zg, sg, xg, a = _cols([zg, zg + a, zg - a, a], offset, kwargs)
    p = f"_{length}_{atr_length}"
    for s, nm in ((zg, "ZG"), (sg, "SG"), (xg, "XG"), (a, "ATR")):
        tag(s, f"ABER_{nm}{p}", _CAT)
    return frame({zg.name: zg, sg.name: sg, xg.name: xg, a.name: a}, f"ABER{p}", _CAT)


def accbands(high, low, close, length=None, c=None, drift=None, mamode=None, offset=None, **kwargs):
    length = pint(length, 20)
    c = pfloat(c, 4)
    mamode = mamode if isinstance(mamode, str) else "sma"
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    ratio = non_zero_range(high, low) / (high + low)
    ratio *= c
    lo = ma(mamode, low * (1 - ratio), length=length)
    mid = ma(mamode, close, length=length)
    up = ma(mamode, high * (1 + ratio), length=length)
    lo, mid, up = _cols([lo, mid, up], offset, kwargs)
    tag(lo, f"ACCBL_{length}", _CAT)
    tag(mid, f"ACCBM_{length}", _CAT)
    tag(up, f"ACCBU_{length}", _CAT)
    return frame({lo.name: lo, mid.name: mid, up.name: up}, f"ACCBANDS_{length}", _CAT)


def atr(high, low, close, length=None, mamode=None, talib=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    mamode = mamode.lower() if mamode and isinstance(mamode, str) else "rma"
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    if use_talib(talib):
        out = _talib.ATR(high, low, close, length)
    else:
        out = ma(mamode, true_range(high=high, low=low, close=close, drift=drift), length=length)
    pct = kwargs.pop("percent", False)
    if pct:
        out *= 100 / close
    return done(out, offset, kwargs, f"ATR{mamode[0]}_{length}{'p' if pct else ''}", _CAT)


NEW_NAMES = False   # set by quantrolean_shims.compat for a source that reads the newer column names


def bbands(close, length=None, std=None, ddof=0, mamode=None, talib=None, offset=None, **kwargs):
    from pandas_ta.statistics import stdev
    length = pint(length, 5)
    # [TWO-STD] from release 0.4 on the function takes a width for each side and names both in its columns
    two = NEW_NAMES or "lower_std" in kwargs or "upper_std" in kwargs
    down, above = pfloat(kwargs.pop("lower_std", std), 2.0), pfloat(kwargs.pop("upper_std", std), 2.0)
    std = pfloat(std, 2.0)
    mamode = mamode if isinstance(mamode, str) else "sma"
    ddof = int(ddof) if ddof >= 0 and ddof < length else 1
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        up, mid, lo = _talib.BBANDS(close, length, above if two else std, down if two else std, tal_ma(mamode))
    else:
        dev = stdev(close=close, length=length, ddof=ddof)
        mid = ma(mamode, close, length=length, **kwargs)
        lo, up = mid - (down if two else std) * dev, mid + (above if two else std) * dev
    ulr = non_zero_range(up, lo)
    bw = 100 * ulr / mid
    pc = non_zero_range(close, lo) / ulr
    if offset != 0:
        lo, mid, up, bw = lo.shift(offset), mid.shift(offset), up.shift(offset), bw.shift(offset)
        pc = bw.shift(offset)  # the library takes the shifted bandwidth here
    lo, mid, up, bw, pc = (fill(s, kwargs) for s in (lo, mid, up, bw, pc))
    p = f"_{length}_{down}_{above}" if two else f"_{length}_{std}"
    for s, nm in ((lo, "BBL"), (mid, "BBM"), (up, "BBU"), (bw, "BBB"), (pc, "BBP")):
        tag(s, f"{nm}{p}", _CAT)
    return frame({lo.name: lo, mid.name: mid, up.name: up, bw.name: bw, pc.name: pc}, f"BBANDS{p}", _CAT)


def donchian(high, low, lower_length=None, upper_length=None, offset=None, **kwargs):
    ll, ul = pint(lower_length, 20), pint(upper_length, 20)
    lmp = int(kwargs["lower_min_periods"]) if kwargs.get("lower_min_periods") is not None else ll
    ump = int(kwargs["upper_min_periods"]) if kwargs.get("upper_min_periods") is not None else ul
    n = max(ll, lmp, ul, ump)
    high, low = verify_series(high, n), verify_series(low, n)
    offset = get_offset(offset)
    if high is None or low is None:
        return None
    lo = roll(low, ll, "min", min_periods=lmp)
    up = roll(high, ul, "max", min_periods=ump)
    mid = 0.5 * (lo + up)
    # the library fills before it shifts here
    lo, mid, up = (fill(s, kwargs) for s in (lo, mid, up))
    if offset != 0:
        lo, mid, up = lo.shift(offset), mid.shift(offset), up.shift(offset)
    p = f"_{ll}_{ul}"
    tag(lo, f"DCL{p}", _CAT)
    tag(mid, f"DCM{p}", _CAT)
    tag(up, f"DCU{p}", _CAT)
    return frame({lo.name: lo, mid.name: mid, up.name: up}, f"DC{p}", _CAT)


def hwc(close, na=None, nb=None, nc=None, nd=None, scalar=None, channel_eval=None, offset=None, **kwargs):
    na, nb, nc, nd = pfloat(na, 0.2), pfloat(nb, 0.1), pfloat(nc, 0.1), pfloat(nd, 0.1)
    scalar = pfloat(scalar, 1)
    channel_eval = bool(channel_eval) if channel_eval else False
    close = verify_series(close)
    offset = get_offset(offset)
    x = seq(close)
    last_a = last_v = last_var = 0
    last_f = last_price = last_result = x[0]
    lower, result, upper, cw, cpw = [], [], [], [], []
    for i in range(close.size):
        F = (1.0 - na) * (last_f + last_v + 0.5 * last_a) + na * x[i]
        V = (1.0 - nb) * (last_v + last_a) + nb * (F - last_f)
        A = (1.0 - nc) * last_a + nc * (V - last_v)
        result.append(F + V + 0.5 * A)
        var = (1.0 - nd) * last_var + nd * (last_price - last_result) * (last_price - last_result)
        sd = np.sqrt(last_var)
        upper.append(result[i] + scalar * sd)
        lower.append(result[i] - scalar * sd)
        if channel_eval:
            cw.append(upper[i] - lower[i])
            cpw.append((x[i] - lower[i]) / (upper[i] - lower[i]))
        last_price, last_a, last_f, last_v, last_var, last_result = x[i], A, F, V, var, result[i]
    idx = close.index
    parts = [Series(result, index=idx), Series(upper, index=idx), Series(lower, index=idx)]
    names = ["HWM", "HWU", "HWL"]
    if channel_eval:
        parts += [Series(cw, index=idx), Series(cpw, index=idx)]
        names += ["HWW", "HWPCT"]
    parts = _cols(parts, offset, kwargs)
    for s, nm in zip(parts, names):
        tag(s, nm, _CAT if nm in ("HWM", "HWU", "HWL") else None)
    return frame({s.name: s for s in parts}, "HWC", _CAT)


def kc(high, low, close, length=None, scalar=None, mamode=None, offset=None, **kwargs):
    length = pint(length, 20)
    scalar = pfloat(scalar, 2)
    mamode = mamode if isinstance(mamode, str) else "ema"
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    rng = true_range(high, low, close) if kwargs.pop("tr", True) else high_low_range(high, low)
    basis = ma(mamode, close, length=length)
    band = ma(mamode, rng, length=length)
    lo, basis, up = _cols([basis - scalar * band, basis, basis + scalar * band], offset, kwargs)
    p = f"{mamode.lower()[0] if len(mamode) else ''}_{length}_{scalar}"
    tag(lo, f"KCL{p}", _CAT)
    tag(basis, f"KCB{p}", _CAT)
    tag(up, f"KCU{p}", _CAT)
    return frame({lo.name: lo, basis.name: basis, up.name: up}, f"KC{p}", _CAT)


def massi(high, low, fast=None, slow=None, offset=None, **kwargs):
    fast, slow = pint(fast, 9), pint(slow, 25)
    if slow < fast:
        fast, slow = slow, fast
    n = max(fast, slow)
    high, low = verify_series(high, n), verify_series(low, n)
    offset = get_offset(offset)
    kwargs.pop("length", None)
    if high is None or low is None:
        return None
    e1 = ema(close=non_zero_range(high, low), length=fast, **kwargs)
    e2 = ema(close=e1, length=fast, **kwargs)
    return done(roll(e1 / e2, slow, "sum", min_periods=slow), offset, kwargs, f"MASSI_{fast}_{slow}", _CAT)


def natr(high, low, close, length=None, scalar=None, mamode=None, talib=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    mamode = mamode if isinstance(mamode, str) else "ema"
    scalar = float(scalar) if scalar else 100
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    if use_talib(talib):
        out = _talib.NATR(high, low, close, length)
    else:
        out = scalar / close
        # the library hands the offset to ATR and shifts once more below
        out *= atr(high=high, low=low, close=close, length=length, mamode=mamode, drift=drift, offset=offset,
                   **kwargs)
    return done(out, offset, kwargs, f"NATR_{length}", _CAT)


def pdist(open_, high, low, close, drift=None, offset=None, **kwargs):
    open_, high, low, close = (verify_series(s) for s in (open_, high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    out = 2 * non_zero_range(high, low)
    out += non_zero_range(open_, close.shift(drift)).abs()
    out -= non_zero_range(close, open_).abs()
    return done(out, offset, kwargs, "PDIST", _CAT)


def rvi(close, high=None, low=None, length=None, scalar=None, refined=None, thirds=None, mamode=None, drift=None,
        offset=None, **kwargs):
    from pandas_ta.statistics import stdev
    length = pint(length, 14)
    scalar = pfloat(scalar, 100)
    refined = False if refined is None else refined
    thirds = False if thirds is None else thirds
    mamode = mamode if isinstance(mamode, str) else "ema"
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    if refined or thirds:
        high, low = verify_series(high), verify_series(low)

    def _rvi(src):
        sd = stdev(src, length)
        pos, neg = unsigned_differences(src, amount=drift)
        pa = ma(mamode, pos * sd, length=length)
        na_ = ma(mamode, neg * sd, length=length)
        r = scalar * pa
        r /= pa + na_
        return r

    mode = ""
    if refined:
        out, mode = 0.5 * (_rvi(high) + _rvi(low)), "r"
    elif thirds:
        out, mode = (_rvi(high) + _rvi(low) + _rvi(close)) / 3.0, "t"
    else:
        out = _rvi(close)
    return done(out, offset, kwargs, f"RVI{mode}_{length}", _CAT)


def thermo(high, low, length=None, long=None, short=None, mamode=None, drift=None, offset=None, **kwargs):
    length = pint(length, 20)
    long, short = pfloat(long, 2), pfloat(short, 0.5)
    mamode = mamode if isinstance(mamode, str) else "ema"
    high, low = verify_series(high, length), verify_series(low, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    asint = kwargs.pop("asint", True)
    if high is None or low is None:
        return None
    tl = (low.shift(drift) - low).abs()
    th = (high - high.shift(drift)).abs()
    t = tl.where(th < tl, th)
    t.index = high.index
    tm = ma(mamode, t, length=length)
    tlong, tshort = t < tm * long, t > tm * short
    if asint:
        tlong, tshort = tlong.astype(int), tshort.astype(int)
    t, tm, tlong, tshort = _cols([t, tm, tlong, tshort], offset, kwargs)
    p = f"_{length}_{long}_{short}"
    for s, nm in ((t, "THERMO"), (tm, "THERMOma"), (tlong, "THERMOl"), (tshort, "THERMOs")):
        tag(s, f"{nm}{p}", _CAT)
    return frame({t.name: t, tm.name: tm, tlong.name: tlong, tshort.name: tshort}, f"THERMO{p}", _CAT)


def true_range(high, low, close, talib=None, drift=None, offset=None, **kwargs):
    high, low, close = verify_series(high), verify_series(low), verify_series(close)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if use_talib(talib):
        out = _talib.TRANGE(high, low, close)
    else:
        pc = close.shift(drift)
        out = pd.concat([non_zero_range(high, low), high - pc, pc - low], axis=1).abs().max(axis=1)
        out.iloc[:drift] = NAN
    return done(out, offset, kwargs, f"TRUERANGE_{drift}", _CAT)


def ui(close, length=None, scalar=None, offset=None, **kwargs):
    length = pint(length, 14)
    scalar = pfloat(scalar, 100)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    hc = roll(close, length, "max")
    down = scalar * (close - hc)
    down /= hc
    d2 = down * down
    everget = kwargs.pop("everget", False)
    if everget:
        out = (sma(d2, length) / length).apply(np.sqrt)
    else:
        out = (roll(d2, length, "sum") / length).apply(np.sqrt)
    return done(out, offset, kwargs, f"UI{'' if not everget else 'e'}_{length}", _CAT)
