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
"""Momentum indicators of pandas_ta. TA-Lib branches (APO, BOP, CCI, CMO, PLUS_DM / MINUS_DM, MACD, MOM, PPO, ROC,
RSI, ULTOSC, WILLR) run on Lean through the TA-Lib shim; full rolling windows go through Lean too. Bar loops keep
the library's order of operations, including its quirks (documented where they change a number)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas import DataFrame, Series

import talib as _talib
from pandas_ta._kit import NAN, done, fill, frame, min_periods, pfloat, pint, roll, seq, tag, use_talib
from pandas_ta.overlap import ema, hl2, hlc3, linreg, ma, rma, sma, swma, wma
from pandas_ta.utils import (get_drift, get_offset, high_low_range, non_zero_range, signals, tal_ma,
                             unsigned_differences, verify_series, weights, zero)

_CAT = "momentum"


def _scalar(x, default):
    return float(x) if x else default


def _signals_frame(ind, kwargs, xa, xb, offset):
    """the optional signal columns of rsi / rsx / er"""
    return pd.concat([DataFrame({ind.name: ind}),
                      signals(indicator=ind, xa=kwargs.pop("xa", xa), xb=kwargs.pop("xb", xb),
                              xserie=kwargs.pop("xserie", None), xserie_a=kwargs.pop("xserie_a", None),
                              xserie_b=kwargs.pop("xserie_b", None), cross_values=kwargs.pop("cross_values", False),
                              cross_series=kwargs.pop("cross_series", True), offset=offset)], axis=1)


def _cols(parts, offset, kwargs):
    """shift and fill every output of a multi-output indicator"""
    out = []
    for s in parts:
        if offset != 0:
            s = s.shift(offset)
        out.append(fill(s, kwargs))
    return out


def ao(high, low, fast=None, slow=None, offset=None, **kwargs):
    fast, slow = pint(fast, 5), pint(slow, 34)
    if slow < fast:
        fast, slow = slow, fast
    n = max(fast, slow)
    high, low = verify_series(high, n), verify_series(low, n)
    offset = get_offset(offset)
    if high is None or low is None:
        return None
    mp = 0.5 * (high + low)
    return done(sma(mp, fast) - sma(mp, slow), offset, kwargs, f"AO_{fast}_{slow}", _CAT)


def apo(close, fast=None, slow=None, mamode=None, talib=None, offset=None, **kwargs):
    fast, slow = pint(fast, 12), pint(slow, 26)
    if slow < fast:
        fast, slow = slow, fast
    close = verify_series(close, max(fast, slow))
    mamode = mamode if isinstance(mamode, str) else "sma"
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.APO(close, fast, slow, tal_ma(mamode))
    else:
        out = ma(mamode, close, length=fast) - ma(mamode, close, length=slow)
    return done(out, offset, kwargs, f"APO_{fast}_{slow}", _CAT)


def bias(close, length=None, mamode=None, offset=None, **kwargs):
    length = pint(length, 26)
    mamode = mamode if isinstance(mamode, str) else "sma"
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    bma = ma(mamode, close, length=length, **kwargs)
    return done(close / bma - 1, offset, kwargs, f"BIAS_{bma.name}", _CAT)


def bop(open_, high, low, close, scalar=None, talib=None, offset=None, **kwargs):
    open_, high, low, close = (verify_series(s) for s in (open_, high, low, close))
    scalar = _scalar(scalar, 1)
    offset = get_offset(offset)
    if use_talib(talib):
        out = _talib.BOP(open_, high, low, close)
    else:
        out = scalar * non_zero_range(close, open_) / non_zero_range(high, low)
    return done(out, offset, kwargs, "BOP", _CAT)


def brar(open_, high, low, close, length=None, scalar=None, drift=None, offset=None, **kwargs):
    length = pint(length, 26)
    scalar = _scalar(scalar, 100)
    hor = non_zero_range(high, open_)
    olr = non_zero_range(open_, low)
    open_, high, low, close = (verify_series(s, length) for s in (open_, high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if open_ is None or high is None or low is None or close is None:
        return None
    hcy = non_zero_range(high, close.shift(drift))
    cyl = non_zero_range(close.shift(drift), low)
    hcy[hcy < 0] = 0
    cyl[cyl < 0] = 0
    ar = scalar * roll(hor, length, "sum") / roll(olr, length, "sum")
    br = scalar * roll(hcy, length, "sum") / roll(cyl, length, "sum")
    if offset != 0:
        ar = ar.shift(offset)
        br = ar.shift(offset)  # the library shifts AR a second time into BR
    ar, br = fill(ar, kwargs), fill(br, kwargs)
    tag(ar, f"AR_{length}", _CAT)
    tag(br, f"BR_{length}", _CAT)
    return frame({ar.name: ar, br.name: br}, f"BRAR_{length}", _CAT)


def cci(high, low, close, length=None, c=None, talib=None, offset=None, **kwargs):
    length = pint(length, 14)
    c = pfloat(c, 0.015)
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    if use_talib(talib):
        out = _talib.CCI(high, low, close, length)
    else:
        from pandas_ta.statistics import mad
        tp = hlc3(high=high, low=low, close=close)
        out = (tp - sma(tp, length=length)) / (c * mad(tp, length=length))
    return done(out, offset, kwargs, f"CCI_{length}_{c}", _CAT)


def cfo(close, length=None, scalar=None, drift=None, offset=None, **kwargs):
    length = pint(length, 9)
    scalar = _scalar(scalar, 100)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = scalar * (close - linreg(close, length=length, tsf=True))
    out /= close
    return done(out, offset, kwargs, f"CFO_{length}", _CAT)


def cg(close, length=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    coef = [length - i for i in range(length)]
    num = -close.rolling(length).apply(weights(coef), raw=True)
    return done(num / roll(close, length, "sum"), offset, kwargs, f"CG_{length}", _CAT)


def cmo(close, length=None, scalar=None, talib=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    scalar = _scalar(scalar, 100)
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    mode_tal = bool(talib) if isinstance(talib, bool) else True
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.CMO(close, length)
    else:
        m = close.diff(drift)
        pos, neg = m.copy().clip(lower=0), m.copy().clip(upper=0).abs()
        if mode_tal:
            p_, n_ = rma(pos, length), rma(neg, length)
        else:
            p_, n_ = roll(pos, length, "sum"), roll(neg, length, "sum")
        out = scalar * (p_ - n_) / (p_ + n_)
    return done(out, offset, kwargs, f"CMO_{length}", _CAT)


def coppock(close, length=None, fast=None, slow=None, offset=None, **kwargs):
    length, fast, slow = pint(length, 10), pint(fast, 11), pint(slow, 14)
    close = verify_series(close, max(length, fast, slow))
    offset = get_offset(offset)
    if close is None:
        return None
    out = wma(roc(close, fast) + roc(close, slow), length)
    return done(out, offset, kwargs, f"COPC_{fast}_{slow}_{length}", _CAT)


def cti(close, length=None, offset=None, **kwargs):
    length = pint(length, 12)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = linreg(close, length=length, r=True)
    if offset != 0:
        out = out.shift(offset)
    from pandas_ta._kit import fill_by
    if "fillna" in kwargs:
        out = fill_by(out, kwargs["fillna"])  # the library passes fillna as a fill *method* here
    if "fill_method" in kwargs:
        out = fill_by(out, kwargs["fill_method"])
    return tag(out, f"CTI_{length}", _CAT)


def dm(high, low, length=None, mamode=None, talib=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    mamode = mamode.lower() if mamode and isinstance(mamode, str) else "rma"
    high, low = verify_series(high), verify_series(low)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None:
        return None
    if use_talib(talib):
        pos = _talib.PLUS_DM(high, low, length)
        neg = _talib.MINUS_DM(high, low, length)
    else:
        up = high - high.shift(drift)
        dn = low.shift(drift) - low
        pos_ = (((up > dn) & (up > 0)) * up).apply(zero)
        neg_ = (((dn > up) & (dn > 0)) * dn).apply(zero)
        pos = ma(mamode, pos_, length=length)
        neg = ma(mamode, neg_, length=length)
    if offset != 0:
        pos, neg = pos.shift(offset), neg.shift(offset)
    return frame({f"DMP_{length}": pos, f"DMN_{length}": neg}, f"DM_{length}", "trend")


def er(close, length=None, drift=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    drift = get_drift(drift)
    if close is None:
        return None
    out = close.diff(length).abs()
    out /= roll(close.diff(drift).abs(), length, "sum")
    out = done(out, offset, kwargs, f"ER_{length}", _CAT)
    if kwargs.pop("signal_indicators", False):
        return _signals_frame(out, kwargs, 80, 20, offset)
    return out


def eri(high, low, close, length=None, offset=None, **kwargs):
    length = pint(length, 13)
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    e = ema(close, length)
    bull, bear = _cols([high - e, low - e], offset, kwargs)
    tag(bull, f"BULLP_{length}", _CAT)
    tag(bear, f"BEARP_{length}", _CAT)
    return frame({bull.name: bull, bear.name: bear}, f"ERI_{length}", _CAT)


def fisher(high, low, length=None, signal=None, offset=None, **kwargs):
    length, signal = pint(length, 9), pint(signal, 1)
    n = max(length, signal)
    high, low = verify_series(high, n), verify_series(low, n)
    offset = get_offset(offset)
    if high is None or low is None:
        return None
    mid = hl2(high, low)
    hi, lo = roll(mid, length, "max"), roll(mid, length, "min")
    hlr = high_low_range(hi, lo)
    hlr[hlr < 0.001] = 0.001
    pos = ((mid - lo) / hlr - 0.5).to_numpy(dtype=float, na_value=np.nan)
    v = 0
    res = [NAN] * (length - 1) + [0]
    for i in range(length, high.size):
        v = 0.66 * pos[i] + 0.67 * v
        if v < -0.99:
            v = -0.999
        if v > 0.99:
            v = 0.999
        res.append(0.5 * (np.log((1 + v) / (1 - v)) + res[i - 1]))
    f = Series(res, index=high.index)
    f, s = _cols([f, f.shift(signal)], offset, kwargs)
    props = f"_{length}_{signal}"
    tag(f, f"FISHERT{props}", _CAT)
    tag(s, f"FISHERTs{props}", _CAT)
    return frame({f.name: f, s.name: s}, f"FISHERT{props}", _CAT)


def inertia(close=None, high=None, low=None, length=None, rvi_length=None, scalar=None, refined=None, thirds=None,
            mamode=None, drift=None, offset=None, **kwargs):
    from pandas_ta.volatility import rvi
    length, rvi_length = pint(length, 20), pint(rvi_length, 14)
    scalar = pfloat(scalar, 100)
    refined = refined is not None
    thirds = thirds is not None
    mamode = mamode if isinstance(mamode, str) else "ema"
    n = max(length, rvi_length)
    close = verify_series(close, n)
    offset = get_offset(offset)
    if close is None:
        return None
    if refined or thirds:
        high, low = verify_series(high, n), verify_series(low, n)
        if high is None or low is None:
            return None
    if refined:
        mode, r = "r", rvi(close, high=high, low=low, length=rvi_length, scalar=scalar, refined=refined,
                           mamode=mamode)
    elif thirds:
        mode, r = "t", rvi(close, high=high, low=low, length=rvi_length, scalar=scalar, thirds=thirds, mamode=mamode)
    else:
        mode, r = "", rvi(close, length=rvi_length, scalar=scalar, mamode=mamode)
    return done(linreg(r, length=length), offset, kwargs, f"INERTIA{mode}_{length}_{rvi_length}", _CAT)


def kdj(high=None, low=None, close=None, length=None, signal=None, offset=None, **kwargs):
    length, signal = pint(length, 9), pint(signal, 3)
    n = max(length, signal)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    hh, ll = roll(high, length, "max"), roll(low, length, "min")
    fastk = 100 * (close - ll) / non_zero_range(hh, ll)
    k = rma(fastk, length=signal)
    d = rma(k, length=signal)
    j = 3 * k - 2 * d
    k, d, j = _cols([k, d, j], offset, kwargs)
    p = f"_{length}_{signal}"
    for s, nm in ((k, "K"), (d, "D"), (j, "J")):
        tag(s, f"{nm}{p}", _CAT)
    return frame({k.name: k, d.name: d, j.name: j}, f"KDJ{p}", _CAT)


def kst(close, roc1=None, roc2=None, roc3=None, roc4=None, sma1=None, sma2=None, sma3=None, sma4=None, signal=None,
        drift=None, offset=None, **kwargs):
    r1, r2, r3, r4 = pint(roc1, 10), pint(roc2, 15), pint(roc3, 20), pint(roc4, 30)
    s1, s2, s3, s4 = pint(sma1, 10), pint(sma2, 10), pint(sma3, 10), pint(sma4, 15)
    signal = pint(signal, 9)
    close = verify_series(close, max(r1, r2, r3, r4, s1, s2, s3, s4, signal))
    offset = get_offset(offset)
    if close is None:
        return None
    m1, m2 = roll(roc(close, r1), s1, "mean"), roll(roc(close, r2), s2, "mean")
    m3, m4 = roll(roc(close, r3), s3, "mean"), roll(roc(close, r4), s4, "mean")
    k = 100 * (m1 + 2 * m2 + 3 * m3 + 4 * m4)
    ks = roll(k, signal, "mean")
    k, ks = _cols([k, ks], offset, kwargs)
    props = f"_{r1}_{r2}_{r3}_{r4}_{s1}_{s2}_{s3}_{s4}"
    tag(k, f"KST{props}", _CAT)
    tag(ks, f"KSTs_{signal}", _CAT)
    return frame({k.name: k, ks.name: ks}, f"KST{props}_{signal}", _CAT)


def macd(close, fast=None, slow=None, signal=None, talib=None, offset=None, **kwargs):
    fast, slow, signal = pint(fast, 12), pint(slow, 26), pint(signal, 9)
    if slow < fast:
        fast, slow = slow, fast
    close = verify_series(close, max(fast, slow, signal))
    offset = get_offset(offset)
    if close is None:
        return None
    as_mode = kwargs.setdefault("asmode", False)
    if use_talib(talib):
        m, s, h = _talib.MACD(close, fast, slow, signal)
    else:
        m = ema(close, length=fast) - ema(close, length=slow)
        s = ema(close=m.loc[m.first_valid_index():, ], length=signal)
        h = m - s
    if as_mode:
        m = m - s
        s = ema(close=m.loc[m.first_valid_index():, ], length=signal)
        h = m - s
    m, h, s = _cols([m, h, s], offset, kwargs)
    a = "AS" if as_mode else ""
    p = f"_{fast}_{slow}_{signal}"
    tag(m, f"MACD{a}{p}", _CAT)
    tag(h, f"MACD{a}h{p}", _CAT)
    tag(s, f"MACD{a}s{p}", _CAT)
    df = frame({m.name: m, h.name: h, s.name: s}, f"MACD{a}{p}", _CAT)
    if kwargs.pop("signal_indicators", False):
        return pd.concat([df,
                          signals(indicator=h, xa=kwargs.pop("xa", 0), xb=kwargs.pop("xb", None),
                                  xserie=kwargs.pop("xserie", None), xserie_a=kwargs.pop("xserie_a", None),
                                  xserie_b=kwargs.pop("xserie_b", None), cross_values=kwargs.pop("cross_values", True),
                                  cross_series=kwargs.pop("cross_series", True), offset=offset),
                          signals(indicator=m, xa=kwargs.pop("xa", 0), xb=kwargs.pop("xb", None),
                                  xserie=kwargs.pop("xserie", None), xserie_a=kwargs.pop("xserie_a", None),
                                  xserie_b=kwargs.pop("xserie_b", None),
                                  cross_values=kwargs.pop("cross_values", False),
                                  cross_series=kwargs.pop("cross_series", True), offset=offset)], axis=1)
    return df


def mom(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = _talib.MOM(close, length) if use_talib(talib) else close.diff(length)
    return done(out, offset, kwargs, f"MOM_{length}", _CAT)


def pgo(high, low, close, length=None, offset=None, **kwargs):
    from pandas_ta.volatility import atr
    length = pint(length, 14)
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    out = close - sma(close, length)
    out /= ema(atr(high, low, close, length), length)
    return done(out, offset, kwargs, f"PGO_{length}", _CAT)


def ppo(close, fast=None, slow=None, signal=None, scalar=None, mamode=None, talib=None, offset=None, **kwargs):
    fast, slow, signal = pint(fast, 12), pint(slow, 26), pint(signal, 9)
    scalar = _scalar(scalar, 100)
    mamode = mamode if isinstance(mamode, str) else "sma"
    if slow < fast:
        fast, slow = slow, fast
    close = verify_series(close, max(fast, slow, signal))
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        p = _talib.PPO(close, fast, slow, tal_ma(mamode))
    else:
        fm, sm = ma(mamode, close, length=fast), ma(mamode, close, length=slow)
        p = scalar * (fm - sm)
        p /= sm
    s = ma("ema", p, length=signal)
    h = p - s
    p, h, s = _cols([p, h, s], offset, kwargs)
    pr = f"_{fast}_{slow}_{signal}"
    tag(p, f"PPO{pr}", _CAT)
    tag(h, f"PPOh{pr}", _CAT)
    tag(s, f"PPOs{pr}", _CAT)
    return frame({p.name: p, h.name: h, s.name: s}, f"PPO{pr}", _CAT)


def psl(close, open_=None, length=None, scalar=None, drift=None, offset=None, **kwargs):
    length = pint(length, 12)
    scalar = pfloat(scalar, 100)
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    if open_ is not None:
        open_ = verify_series(open_)
        diff = np.sign(close - open_)
    else:
        diff = np.sign(close.diff(drift))
    diff = diff.fillna(0)
    diff[diff <= 0] = 0
    out = scalar * roll(diff, length, "sum")
    out /= length
    return done(out, offset, kwargs, f"PSL_{length}", _CAT)


def pvo(volume, fast=None, slow=None, signal=None, scalar=None, offset=None, **kwargs):
    fast, slow, signal = pint(fast, 12), pint(slow, 26), pint(signal, 9)
    scalar = _scalar(scalar, 100)
    if slow < fast:
        fast, slow = slow, fast
    volume = verify_series(volume, max(fast, slow, signal))
    offset = get_offset(offset)
    if volume is None:
        return None
    fm, sm = ema(volume, length=fast), ema(volume, length=slow)
    p = scalar * (fm - sm)
    p /= sm
    s = ema(p, length=signal)
    h = p - s
    p, h, s = _cols([p, h, s], offset, kwargs)
    pr = f"_{fast}_{slow}_{signal}"
    tag(p, f"PVO{pr}", _CAT)
    tag(h, f"PVOh{pr}", _CAT)
    tag(s, f"PVOs{pr}", _CAT)
    return frame({p.name: p, h.name: h, s.name: s}, p.name, _CAT)


def qqe(close, length=None, smooth=None, factor=None, mamode=None, drift=None, offset=None, **kwargs):
    length, smooth = pint(length, 14), pint(smooth, 5)
    factor = _scalar(factor, 4.236)
    wl = 2 * length - 1
    mamode = mamode if isinstance(mamode, str) else "ema"
    close = verify_series(close, max(length, smooth, wl))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    rsi_ = rsi(close, length)
    mode = mamode.lower()[0] if mamode != "ema" else ""
    rsi_ma = ma(mamode, rsi_, length=smooth)
    tr = rsi_ma.diff(drift).abs()
    dar = factor * ma("ema", ma("ema", tr, length=wl), length=wl)
    upper = (rsi_ma + dar).to_numpy(dtype=float, na_value=np.nan)
    lower = (rsi_ma - dar).to_numpy(dtype=float, na_value=np.nan)
    r = rsi_ma.to_numpy(dtype=float, na_value=np.nan)
    m = close.size
    long_, short_ = np.zeros(m), np.zeros(m)
    trend = np.ones(m)
    q = np.full(m, r[0])
    ql, qs = np.full(m, NAN), np.full(m, NAN)
    for i in range(1, m):
        c_rsi, p_rsi = r[i], r[i - 1]
        c_long, p_long = long_[i - 1], long_[i - 2]
        c_short, p_short = short_[i - 1], short_[i - 2]
        long_[i] = np.maximum(c_long, lower[i]) if (p_rsi > c_long and c_rsi > c_long) else lower[i]
        short_[i] = np.minimum(c_short, upper[i]) if (p_rsi < c_short and c_rsi < c_short) else upper[i]
        if (c_rsi > c_short and p_rsi < p_short) or (c_rsi <= c_short and p_rsi >= p_short):
            trend[i] = 1
            q[i] = ql[i] = long_[i]
        elif (c_rsi > c_long and p_rsi < p_long) or (c_rsi <= c_long and p_rsi >= p_long):
            trend[i] = -1
            q[i] = qs[i] = short_[i]
        else:
            trend[i] = trend[i - 1]
            if trend[i] == 1:
                q[i] = ql[i] = long_[i]
            else:
                q[i] = qs[i] = short_[i]
    idx = close.index
    q, ql, qs = Series(q, index=idx), Series(ql, index=idx), Series(qs, index=idx)
    if offset != 0:
        rsi_ma, q = rsi_ma.shift(offset), q.shift(offset)
    rsi_ma, q, ql, qs = (fill(s, kwargs) for s in (rsi_ma, q, ql, qs))
    p = f"{mode}_{length}_{smooth}_{factor}"
    tag(q, f"QQE{p}", _CAT)
    tag(rsi_ma, f"QQE{p}_RSI{mode.upper()}MA", _CAT)
    tag(ql, f"QQEl{p}", _CAT)
    tag(qs, f"QQEs{p}", _CAT)
    return frame({q.name: q, rsi_ma.name: rsi_ma, ql.name: ql, qs.name: qs}, f"QQE{p}", _CAT)


def roc(close, length=None, scalar=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    scalar = pfloat(scalar, 100)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.ROC(close, length)
    else:
        out = scalar * mom(close=close, length=length) / close.shift(length)
    return done(out, offset, kwargs, f"ROC_{length}", _CAT)


def rsi(close, length=None, scalar=None, talib=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    scalar = _scalar(scalar, 100)
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.RSI(close, length)
    else:
        neg = close.diff(drift)
        pos = neg.copy()
        pos[pos < 0] = 0
        neg[neg > 0] = 0
        pa, na = rma(pos, length=length), rma(neg, length=length)
        out = scalar * pa / (pa + na.abs())
    out = done(out, offset, kwargs, f"RSI_{length}", _CAT)
    if kwargs.pop("signal_indicators", False):
        return _signals_frame(out, kwargs, 80, 20, offset)
    return out


def rsx(close, length=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    x = close.to_numpy(dtype=float, na_value=np.nan)
    vC = v1C = 0
    v4 = v8 = v10 = v14 = v18 = v20 = 0
    f0 = f8 = f10 = f18 = f20 = f28 = f30 = f38 = 0
    f40 = f48 = f50 = f58 = f60 = f68 = f70 = f78 = 0
    f80 = f88 = f90 = 0
    res = [NAN] * (length - 1) + [0]
    for i in range(length, close.size):
        if f90 == 0:
            f90, f0 = 1.0, 0.0
            f88 = length - 1.0 if length - 1.0 >= 5 else 5.0
            f8 = 100.0 * x[i]
            f18 = 3.0 / (length + 2.0)
            f20 = 1.0 - f18
        else:
            f90 = f88 + 1 if f88 <= f90 else f90 + 1
            f10 = f8
            f8 = 100 * x[i]
            v8 = f8 - f10
            f28 = f20 * f28 + f18 * v8
            f30 = f18 * f28 + f20 * f30
            vC = 1.5 * f28 - 0.5 * f30
            f38 = f20 * f38 + f18 * vC
            f40 = f18 * f38 + f20 * f40
            v10 = 1.5 * f38 - 0.5 * f40
            f48 = f20 * f48 + f18 * v10
            f50 = f18 * f48 + f20 * f50
            v14 = 1.5 * f48 - 0.5 * f50
            f58 = f20 * f58 + f18 * abs(v8)
            f60 = f18 * f58 + f20 * f60
            v18 = 1.5 * f58 - 0.5 * f60
            f68 = f20 * f68 + f18 * v18
            f70 = f18 * f68 + f20 * f70
            v1C = 1.5 * f68 - 0.5 * f70
            f78 = f20 * f78 + f18 * v1C
            f80 = f18 * f78 + f20 * f80
            v20 = 1.5 * f78 - 0.5 * f80
            if f88 >= f90 and f8 != f10:
                f0 = 1.0
            if f88 == f90 and f0 == 0.0:
                f90 = 0.0
        if f88 < f90 and v20 > 1e-10:
            v4 = (v14 / v20 + 1.0) * 50.0
            v4 = 100.0 if v4 > 100.0 else v4
            v4 = 0.0 if v4 < 0.0 else v4
        else:
            v4 = 50.0
        res.append(v4)
    out = done(Series(res, index=close.index), offset, kwargs, f"RSX_{length}", _CAT)
    if kwargs.pop("signal_indicators", False):
        return _signals_frame(out, kwargs, 80, 20, offset)
    return out


def rvgi(open_, high, low, close, length=None, swma_length=None, offset=None, **kwargs):
    hlr = non_zero_range(high, low)
    cor = non_zero_range(close, open_)
    length, sl = pint(length, 14), pint(swma_length, 4)
    n = max(length, sl)
    open_, high, low, close = (verify_series(s, n) for s in (open_, high, low, close))
    offset = get_offset(offset)
    if open_ is None or high is None or low is None or close is None:
        return None
    r = roll(swma(cor, length=sl), length, "sum") / roll(swma(hlr, length=sl), length, "sum")
    s = swma(r, length=sl)
    r, s = _cols([r, s], offset, kwargs)
    tag(r, f"RVGI_{length}_{sl}", _CAT)
    tag(s, f"RVGIs_{length}_{sl}", _CAT)
    return frame({r.name: r, s.name: s}, f"RVGI_{length}_{sl}", _CAT)


def slope(close, length=None, as_angle=None, to_degrees=None, vertical=None, offset=None, **kwargs):
    length = pint(length, 1)
    # the library switches on whenever a bool is passed, also for False
    as_angle = isinstance(as_angle, bool)
    to_degrees = isinstance(to_degrees, bool)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = close.diff(length) / length
    if as_angle:
        out = out.apply(np.arctan)
        if to_degrees:
            out *= 180 / np.pi
    name = f"SLOPE_{length}" if not as_angle else f"ANGLE{'d' if to_degrees else 'r'}_{length}"
    return done(out, offset, kwargs, name, _CAT)


def smi(close, fast=None, slow=None, signal=None, scalar=None, offset=None, **kwargs):
    fast, slow, signal = pint(fast, 5), pint(slow, 20), pint(signal, 5)
    if slow < fast:
        fast, slow = slow, fast
    scalar = _scalar(scalar, 1)
    close = verify_series(close, max(fast, slow, signal))
    offset = get_offset(offset)
    if close is None:
        return None
    t = tsi(close, fast=fast, slow=slow, signal=signal, scalar=scalar)
    s, sig = t.iloc[:, 0], t.iloc[:, 1]
    s, sig, o = _cols([s, sig, s - sig], offset, kwargs)
    sc = f"_{scalar}" if scalar != 1 else ""
    p = f"_{fast}_{slow}_{signal}{sc}"
    tag(s, f"SMI{p}", _CAT)
    tag(sig, f"SMIs{p}", _CAT)
    tag(o, f"SMIo{p}", _CAT)
    return frame({s.name: s, sig.name: sig, o.name: o}, f"SMI{p}", _CAT)


def _simplify_columns(df, n=3):
    df.columns = df.columns.str.lower()
    return [c.split("_")[0][n - 1:n] for c in df.columns]


def _detailed(df, sq, kwargs, prefix):
    from pandas_ta.trend import decreasing, increasing
    pos_inc, pos_dec = unsigned_differences(sq[sq >= 0], asint=True)
    neg_inc, neg_dec = unsigned_differences(sq[sq < 0], asint=True)
    pos_inc, pos_dec, neg_dec, neg_inc = (x * sq for x in (pos_inc, pos_dec, neg_dec, neg_inc))
    inc, dec = sq * increasing(sq), sq * decreasing(sq)
    parts = [x.replace(0, NAN) for x in (inc, dec, pos_inc, pos_dec, neg_dec, neg_inc)]
    parts = [fill(x, kwargs) for x in parts]
    for key, x in zip(("INC", "DEC", "PINC", "PDEC", "NDEC", "NINC"), parts):
        df[f"{prefix}_{key}"] = x
    return df


def _squeeze_momentum(close, mom_length, mom_smooth, mamode):
    m = mom(close, length=mom_length)
    return ema(m, length=mom_smooth) if mamode.lower() == "ema" else sma(m, length=mom_smooth)


def squeeze(high, low, close, bb_length=None, bb_std=None, kc_length=None, kc_scalar=None, mom_length=None,
            mom_smooth=None, use_tr=None, mamode=None, offset=None, **kwargs):
    from pandas_ta.volatility import bbands, kc
    bb_length, bb_std = pint(bb_length, 20), pfloat(bb_std, 2.0)
    kc_length, kc_scalar = pint(kc_length, 20), pfloat(kc_scalar, 1.5)
    mom_length, mom_smooth = pint(mom_length, 12), pint(mom_smooth, 6)
    n = max(bb_length, kc_length, mom_length, mom_smooth)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    use_tr = kwargs.setdefault("tr", True)
    asint = kwargs.pop("asint", True)
    detailed = kwargs.pop("detailed", False)
    lazybear = kwargs.pop("lazybear", False)
    mamode = mamode if isinstance(mamode, str) else "sma"
    bbd = bbands(close, length=bb_length, std=bb_std, mamode=mamode)
    kch = kc(high, low, close, length=kc_length, scalar=kc_scalar, mamode=mamode, tr=use_tr)
    bbd.columns = _simplify_columns(bbd)
    kch.columns = _simplify_columns(kch)
    if lazybear:
        hh, ll = roll(high, kc_length, "max"), roll(low, kc_length, "min")
        avg = 0.25 * (hh + ll) + 0.5 * kch.b
        sq = linreg(close - avg, length=kc_length)
    else:
        sq = _squeeze_momentum(close, mom_length, mom_smooth, mamode)
    on = (bbd.l > kch.l) & (bbd.u < kch.u)
    off = (bbd.l < kch.l) & (bbd.u > kch.u)
    no = ~on & ~off
    sq, on, off, no = _cols([sq, on, off, no], offset, kwargs)
    p = ("" if use_tr else "hlr") + f"_{bb_length}_{bb_std}_{kc_length}_{kc_scalar}" + ("_LB" if lazybear else "")
    sq.name = f"SQZ{p}"
    cast = (lambda x: x.astype(int)) if asint else (lambda x: x)
    df = DataFrame({sq.name: sq, "SQZ_ON": cast(on), "SQZ_OFF": cast(off), "SQZ_NO": cast(no)})
    df = tag(df, sq.name, _CAT)
    tag(sq, None, _CAT)
    if detailed:
        df = _detailed(df, sq, kwargs, "SQZ")
    return df


def squeeze_pro(high, low, close, bb_length=None, bb_std=None, kc_length=None, kc_scalar_wide=None,
                kc_scalar_normal=None, kc_scalar_narrow=None, mom_length=None, mom_smooth=None, use_tr=None,
                mamode=None, offset=None, **kwargs):
    from pandas_ta.volatility import bbands, kc
    bb_length, bb_std = pint(bb_length, 20), pfloat(bb_std, 2.0)
    kc_length = pint(kc_length, 20)
    w, nrm, nar = pfloat(kc_scalar_wide, 2), pfloat(kc_scalar_normal, 1.5), pfloat(kc_scalar_narrow, 1)
    mom_length, mom_smooth = pint(mom_length, 12), pint(mom_smooth, 6)
    n = max(bb_length, kc_length, mom_length, mom_smooth)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    offset = get_offset(offset)
    if not (w > nrm and nrm > nar):
        return None
    if high is None or low is None or close is None:
        return None
    use_tr = kwargs.setdefault("tr", True)
    asint = kwargs.pop("asint", True)
    detailed = kwargs.pop("detailed", False)
    mamode = mamode if isinstance(mamode, str) else "sma"
    bbd = bbands(close, length=bb_length, std=bb_std, mamode=mamode)
    kw, kn, kr = (kc(high, low, close, length=kc_length, scalar=s, mamode=mamode, tr=use_tr) for s in (w, nrm, nar))
    for d in (bbd, kw, kn, kr):
        d.columns = _simplify_columns(d)
    sq = _squeeze_momentum(close, mom_length, mom_smooth, mamode)
    on_w = (bbd.l > kw.l) & (bbd.u < kw.u)
    on_n = (bbd.l > kn.l) & (bbd.u < kn.u)
    on_r = (bbd.l > kr.l) & (bbd.u < kr.u)
    off_w = (bbd.l < kw.l) & (bbd.u > kw.u)
    no = ~on_w & ~off_w
    sq, on_w, on_n, on_r, off_w, no = _cols([sq, on_w, on_n, on_r, off_w, no], offset, kwargs)
    p = ("" if use_tr else "hlr") + f"_{bb_length}_{bb_std}_{kc_length}_{w}_{nrm}_{nar}"
    sq.name = f"SQZPRO{p}"
    cast = (lambda x: x.astype(int)) if asint else (lambda x: x)
    df = DataFrame({sq.name: sq, "SQZPRO_ON_WIDE": cast(on_w), "SQZPRO_ON_NORMAL": cast(on_n),
                    "SQZPRO_ON_NARROW": cast(on_r), "SQZPRO_OFF": cast(off_w), "SQZPRO_NO": cast(no)})
    df = tag(df, sq.name, _CAT)
    tag(sq, None, _CAT)
    if detailed:
        df = _detailed(df, sq, kwargs, "SQZPRO")
    return df


def _schaff(close, xmacd, tclength, factor):
    """the library's two-stage Schaff loop, element by element as it reads them (values rounded to 8 places with
    the rounding of the operand's own type, as there)"""
    lo1 = roll(xmacd, tclength, "min")
    rng1 = non_zero_range(roll(xmacd, tclength, "max"), lo1)
    x, l1, r1 = seq(xmacd), seq(lo1), seq(rng1)
    m = len(xmacd)
    st1, pf = list(xmacd), list(xmacd)
    st1[0], pf[0] = 0, 0
    for i in range(1, m):
        st1[i] = 100 * ((x[i] - l1[i]) / r1[i]) if l1[i] > 0 else st1[i - 1]
        pf[i] = round(pf[i - 1] + factor * (st1[i] - pf[i - 1]), 8)
    pf = Series(pf, index=close.index)
    lo2 = roll(pf, tclength, "min")
    rng2 = non_zero_range(roll(pf, tclength, "max"), lo2)
    p, l2, r2 = seq(pf), seq(lo2), seq(rng2)
    st2, pff = list(xmacd), list(xmacd)
    st2[0], pff[0] = 0, 0
    for i in range(1, m):
        st2[i] = 100 * ((p[i] - l2[i]) / r2[i]) if r2[i] > 0 else st2[i - 1]
        pff[i] = round(pff[i - 1] + factor * (st2[i] - pff[i - 1]), 8)
    return pff, pf


def stc(close, tclength=None, fast=None, slow=None, factor=None, offset=None, **kwargs):
    tclength, fast, slow = pint(tclength, 10), pint(fast, 12), pint(slow, 26)
    factor = pfloat(factor, 0.5)
    if slow < fast:
        fast, slow = slow, fast
    n = max(tclength, fast, slow)
    close = verify_series(close, n)
    offset = get_offset(offset)
    if close is None:
        return None
    ma1, ma2, osc = kwargs.pop("ma1", False), kwargs.pop("ma2", False), kwargs.pop("osc", False)
    if isinstance(ma1, Series) and isinstance(ma2, Series) and not osc:
        ma1, ma2 = verify_series(ma1, n), verify_series(ma2, n)
        if ma1 is None or ma2 is None:
            return None
        xmacd = ma1 - ma2
    elif isinstance(osc, Series):
        osc = verify_series(osc, n)
        if osc is None:
            return None
        xmacd = osc
    else:
        xmacd = ema(close, length=fast) - ema(close, length=slow)
    pff, pf = _schaff(close, xmacd, tclength, factor)
    s, m_, st = (Series(v, index=close.index) for v in (pff, xmacd, pf))
    s, m_, st = _cols([s, m_, st], offset, kwargs)
    p = f"_{tclength}_{fast}_{slow}_{factor}"
    tag(s, f"STC{p}", _CAT)
    tag(m_, f"STCmacd{p}", _CAT)
    tag(st, f"STCstoch{p}", _CAT)
    return frame({s.name: s, m_.name: m_, st.name: st}, f"STC{p}", _CAT)


def stoch(high, low, close, k=None, d=None, smooth_k=None, mamode=None, offset=None, **kwargs):
    k = k if k and k > 0 else 14
    d = d if d and d > 0 else 3
    smooth_k = smooth_k if smooth_k and smooth_k > 0 else 3
    n = max(k, d, smooth_k)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    offset = get_offset(offset)
    mamode = mamode if isinstance(mamode, str) else "sma"
    if high is None or low is None or close is None:
        return None
    ll, hh = roll(low, k, "min"), roll(high, k, "max")
    st = 100 * (close - ll)
    st /= non_zero_range(hh, ll)
    sk = ma(mamode, st.loc[st.first_valid_index():, ], length=smooth_k)
    sd = ma(mamode, sk.loc[sk.first_valid_index():, ], length=d)
    sk, sd = _cols([sk, sd], offset, kwargs)
    p = f"_{k}_{d}_{smooth_k}"
    tag(sk, f"STOCHk{p}", _CAT)
    tag(sd, f"STOCHd{p}", _CAT)
    return frame({sk.name: sk, sd.name: sd}, f"STOCH{p}", _CAT)


def stochrsi(close, length=None, rsi_length=None, k=None, d=None, mamode=None, offset=None, **kwargs):
    length = length if length and length > 0 else 14
    rsi_length = rsi_length if rsi_length and rsi_length > 0 else 14
    k = k if k and k > 0 else 3
    d = d if d and d > 0 else 3
    close = verify_series(close, max(length, rsi_length, k, d))
    offset = get_offset(offset)
    mamode = mamode if isinstance(mamode, str) else "sma"
    if close is None:
        return None
    r = rsi(close, length=rsi_length)
    lo, hi = roll(r, length, "min"), roll(r, length, "max")
    st = 100 * (r - lo)
    st /= non_zero_range(hi, lo)
    sk = ma(mamode, st, length=k)
    sd = ma(mamode, sk, length=d)
    sk, sd = _cols([sk, sd], offset, kwargs)
    p = f"_{length}_{rsi_length}_{k}_{d}"
    tag(sk, f"STOCHRSIk{p}", _CAT)
    tag(sd, f"STOCHRSId{p}", _CAT)
    return frame({sk.name: sk, sd.name: sd}, f"STOCHRSI{p}", _CAT)


def td_seq(close, asint=None, offset=None, **kwargs):
    """TD sequential counts; as in the library, the result carries a fresh 0..n-1 index"""
    close = verify_series(close)
    offset = get_offset(offset)
    asint = asint if isinstance(asint, bool) else False
    show_all = kwargs.setdefault("show_all", True)

    def calc(direction):
        flag = (close.diff(4) > 0) if direction == "up" else (close.diff(4) < 0)
        b = flag.to_numpy()
        run = np.zeros(len(b))
        c = 0
        for i, v in enumerate(b):
            c = c + 1 if v else 0
            run[i] = min(c, 13)
        num = Series(np.where(b, run, 0))
        return num.mask(num == 0) if show_all else num.mask(~num.between(6, 9))

    up, dn = calc("up"), calc("down")
    if asint:
        if up.hasnans and dn.hasnans:
            up, dn = up.fillna(0), dn.fillna(0)
        up, dn = up.astype(int), dn.astype(int)
    up, dn = _cols([up, dn], offset, kwargs)
    tag(up, "TD_SEQ_UPa" if show_all else "TD_SEQ_UP", _CAT)
    tag(dn, "TD_SEQ_DNa" if show_all else "TD_SEQ_DN", _CAT)
    return frame({up.name: up, dn.name: dn}, "TD_SEQ", _CAT)


def trix(close, length=None, signal=None, scalar=None, drift=None, offset=None, **kwargs):
    length, signal = pint(length, 30), pint(signal, 9)
    scalar = _scalar(scalar, 100)
    close = verify_series(close, max(length, signal))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    e1 = ema(close=close, length=length, **kwargs)
    e2 = ema(close=e1, length=length, **kwargs)
    e3 = ema(close=e2, length=length, **kwargs)
    t = scalar * e3.pct_change(drift)
    ts = roll(t, signal, "mean")
    t, ts = _cols([t, ts], offset, kwargs)
    tag(t, f"TRIX_{length}_{signal}", _CAT)
    tag(ts, f"TRIXs_{length}_{signal}", _CAT)
    return frame({t.name: t, ts.name: ts}, f"TRIX_{length}_{signal}", _CAT)


def tsi(close, fast=None, slow=None, signal=None, scalar=None, mamode=None, drift=None, offset=None, **kwargs):
    fast, slow, signal = pint(fast, 13), pint(slow, 25), pint(signal, 13)
    scalar = _scalar(scalar, 100)
    close = verify_series(close, max(fast, slow))
    drift = get_drift(drift)
    offset = get_offset(offset)
    mamode = mamode if isinstance(mamode, str) else "ema"
    kwargs.pop("length", None)
    if close is None:
        return None
    diff = close.diff(drift)
    fse = ema(close=ema(close=diff, length=slow, **kwargs), length=fast, **kwargs)
    afse = ema(close=ema(close=diff.abs(), length=slow, **kwargs), length=fast, **kwargs)
    t = scalar * fse / afse
    ts = ma(mamode, t, length=signal)
    t, ts = _cols([t, ts], offset, kwargs)
    tag(t, f"TSI_{fast}_{slow}_{signal}", _CAT)
    tag(ts, f"TSIs_{fast}_{slow}_{signal}", _CAT)
    return frame({t.name: t, ts.name: ts}, f"TSI_{fast}_{slow}_{signal}", _CAT)


def uo(high, low, close, fast=None, medium=None, slow=None, fast_w=None, medium_w=None, slow_w=None, talib=None,
       drift=None, offset=None, **kwargs):
    fast, medium, slow = pint(fast, 7), pint(medium, 14), pint(slow, 28)
    fw, mw, sw = pfloat(fast_w, 4.0), pfloat(medium_w, 2.0), pfloat(slow_w, 1.0)
    n = max(fast, medium, slow)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    if use_talib(talib):
        out = _talib.ULTOSC(high, low, close, fast, medium, slow)
    else:
        pc = close.shift(drift)
        tdf = DataFrame({"high": high, "low": low, "pc": pc})
        mx, mn = tdf[["high", "pc"]].max(axis=1), tdf[["low", "pc"]].min(axis=1)
        bp, tr = close - mn, mx - mn
        avg = [roll(bp, x, "sum") / roll(tr, x, "sum") for x in (fast, medium, slow)]
        out = 100 * (fw * avg[0] + mw * avg[1] + sw * avg[2]) / (fw + mw + sw)
    return done(out, offset, kwargs, f"UO_{fast}_{medium}_{slow}", _CAT)


def willr(high, low, close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 14)
    minp = min_periods(kwargs, length)
    n = max(length, minp)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    if use_talib(talib):
        out = _talib.WILLR(high, low, close, length)
    else:
        ll = roll(low, length, "min", min_periods=minp)
        hh = roll(high, length, "max", min_periods=minp)
        out = 100 * ((close - ll) / (hh - ll) - 1)
    return done(out, offset, kwargs, f"WILLR_{length}", _CAT)
