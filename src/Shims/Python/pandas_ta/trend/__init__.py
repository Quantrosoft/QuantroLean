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
"""Trend indicators of pandas_ta. AROON / AROONOSC and the ATR inside ADX, CHOP and CKSP run on Lean through the
TA-Lib shim; ADX's own smoothing is the library's pandas RMA (an exponential mean, not Wilder's sum), kept as it is.
Full rolling windows go through Lean."""
from __future__ import annotations

import numpy as np
from pandas import DataFrame, Series

import talib as _talib
from pandas_ta._kit import NAN, done, fill, frame, min_periods, pint, roll, tag, use_talib
from pandas_ta.overlap import dema, ema, hl2, hma, ma, rma, sma
from pandas_ta.utils import (get_drift, get_offset, is_percent, non_zero_range, recent_maximum_index,
                             recent_minimum_index, verify_series, zero)
from pandas_ta.utils._signals import cross_value

_CAT = "trend"


def _cols(parts, offset, kwargs):
    out = []
    for s in parts:
        if offset != 0:
            s = s.shift(offset)
        out.append(fill(s, kwargs))
    return out


def adx(high, low, close, length=None, lensig=None, scalar=None, mamode=None, drift=None, offset=None, **kwargs):
    from pandas_ta.volatility import atr
    length = length if length and length > 0 else 14
    lensig = lensig if lensig and lensig > 0 else length
    mamode = mamode if isinstance(mamode, str) else "rma"
    scalar = float(scalar) if scalar else 100
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    atr_ = atr(high=high, low=low, close=close, length=length)
    up = high - high.shift(drift)
    dn = low.shift(drift) - low
    pos = (((up > dn) & (up > 0)) * up).apply(zero)
    neg = (((dn > up) & (dn > 0)) * dn).apply(zero)
    k = scalar / atr_
    dmp = k * ma(mamode, pos, length=length)
    dmn = k * ma(mamode, neg, length=length)
    dx = scalar * (dmp - dmn).abs() / (dmp + dmn)
    a = ma(mamode, dx, length=lensig)
    dmp, dmn, a = _cols([dmp, dmn, a], offset, kwargs)
    tag(a, f"ADX_{lensig}", _CAT)
    tag(dmp, f"DMP_{length}", _CAT)
    tag(dmn, f"DMN_{length}", _CAT)
    return frame({a.name: a, dmp.name: dmp, dmn.name: dmn}, f"ADX_{lensig}", _CAT)


def amat(close=None, fast=None, slow=None, lookback=None, mamode=None, offset=None, **kwargs):
    fast, slow, lookback = pint(fast, 8), pint(slow, 21), pint(lookback, 2)
    mamode = mamode.lower() if isinstance(mamode, str) else "ema"
    close = verify_series(close, max(fast, slow, lookback))
    offset = get_offset(offset)
    kwargs.pop("length", None)
    if close is None:
        return None
    fm = ma(mamode, close, length=fast, **kwargs)
    sm = ma(mamode, close, length=slow, **kwargs)
    lr, sr = _cols([long_run(fm, sm, length=lookback), short_run(fm, sm, length=lookback)], offset, kwargs)
    p = f"_{fast}_{slow}_{lookback}"
    return frame({f"AMAT{mamode[0]}_LR{p}": lr, f"AMAT{mamode[0]}_SR{p}": sr}, f"AMAT{mamode[0]}{p}", _CAT)


def aroon(high, low, length=None, scalar=None, talib=None, offset=None, **kwargs):
    length = length if length and length > 0 else 14
    scalar = float(scalar) if scalar else 100
    high, low = verify_series(high, length), verify_series(low, length)
    offset = get_offset(offset)
    if high is None or low is None:
        return None
    if use_talib(talib):
        dn, up = _talib.AROON(high, low, length)
        osc = _talib.AROONOSC(high, low, length)
    else:
        hh = high.rolling(length + 1).apply(recent_maximum_index, raw=True)
        ll = low.rolling(length + 1).apply(recent_minimum_index, raw=True)
        up = scalar * (1 - hh / length)
        dn = scalar * (1 - ll / length)
        osc = up - dn
    # the library fills before it shifts here
    up, dn, osc = (fill(s, kwargs) for s in (up, dn, osc))
    if offset != 0:
        up, dn, osc = up.shift(offset), dn.shift(offset), osc.shift(offset)
    tag(up, f"AROONU_{length}", _CAT)
    tag(dn, f"AROOND_{length}", _CAT)
    tag(osc, f"AROONOSC_{length}", _CAT)
    return frame({dn.name: dn, up.name: up, osc.name: osc}, f"AROON_{length}", _CAT)


def chop(high, low, close, length=None, atr_length=None, ln=None, scalar=None, drift=None, offset=None, **kwargs):
    from pandas_ta.volatility import atr
    length = pint(length, 14)
    atr_length = int(atr_length) if atr_length is not None and atr_length > 0 else 1
    ln = bool(ln) if isinstance(ln, bool) else False
    scalar = float(scalar) if scalar else 100
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    diff = roll(high, length, "max") - roll(low, length, "min")
    s = roll(atr(high=high, low=low, close=close, length=atr_length), length, "sum")
    f = np.log if ln else np.log10
    out = scalar * ((f(s) - f(diff)) / f(length))
    return done(out, offset, kwargs, f"CHOP{'ln' if ln else ''}_{length}_{atr_length}_{scalar}", _CAT)


def cksp(high, low, close, p=None, x=None, q=None, tvmode=None, offset=None, **kwargs):
    from pandas_ta.volatility import atr
    p = int(p) if p and p > 0 else 10
    # the library picks x and q before it defaults tvmode to True
    x = float(x) if x and x > 0 else 1 if tvmode is True else 3
    q = int(q) if q and q > 0 else 9 if tvmode is True else 20
    n = max(p, q, x)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    if high is None or low is None or close is None:
        return None
    offset = get_offset(offset)
    tvmode = tvmode if isinstance(tvmode, bool) else True
    a = atr(high=high, low=low, close=close, length=p, mamode="rma" if tvmode is True else "sma")
    ls = roll(roll(high, p, "max") - x * a, q, "max")
    ss = roll(roll(low, p, "min") + x * a, q, "min")
    ls, ss = _cols([ls, ss], offset, kwargs)
    pr = f"_{p}_{x}_{q}"
    tag(ls, f"CKSPl{pr}", _CAT)
    tag(ss, f"CKSPs{pr}", _CAT)
    return frame({ls.name: ls, ss.name: ss}, f"CKSP{pr}", _CAT)


def decay(close, kind=None, length=None, mode=None, offset=None, **kwargs):
    length = pint(length, 5)
    mode = mode.lower() if isinstance(mode, str) else "linear"
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if mode == "exp" or kind == "exponential":
        m, diff = "EXP", close.shift(1) - np.exp(-length)
    else:
        m, diff = "L", close.shift(1) - 1 / length
    diff[0] = close[0]
    ld = DataFrame({"close": close, "diff": diff, "0": 0}).max(axis=1)
    return done(ld, offset, kwargs, f"{m}DECAY_{length}", _CAT)


def _monotone(close, length, strict, asint, percent, drift, offset, kwargs, up):
    length = pint(length, 1)
    strict = strict if isinstance(strict, bool) else False
    asint = asint if isinstance(asint, bool) else True
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    percent = float(percent) if is_percent(percent) else False
    if close is None:
        return None
    sign = 1 if up else -1
    c_ = (1 + sign * 0.01 * percent) * close if percent else close

    def cmp(a, b):
        return a > b if up else a < b
    if strict:
        out = cmp(close, c_.shift(drift))
        for x in range(3, length + 1):
            out = out & cmp(close.shift(x - (drift + 1)), c_.shift(x - drift))
        out = out.fillna(0).astype(bool)
    else:
        out = cmp(c_.diff(length), 0)
    if asint:
        out = out.astype(int)
    pc = f"_{0.01 * percent}" if percent else ""
    name = f"{'S' if strict else ''}{'INC' if up else 'DEC'}{'p' if percent else ''}_{length}{pc}"
    return done(out, offset, kwargs, name, _CAT)


def decreasing(close, length=None, strict=None, asint=None, percent=None, drift=None, offset=None, **kwargs):
    return _monotone(close, length, strict, asint, percent, drift, offset, kwargs, up=False)


def increasing(close, length=None, strict=None, asint=None, percent=None, drift=None, offset=None, **kwargs):
    return _monotone(close, length, strict, asint, percent, drift, offset, kwargs, up=True)


def dpo(close, length=None, centered=True, offset=None, **kwargs):
    length = pint(length, 20)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if not kwargs.get("lookahead", True):
        centered = False
    if close is None:
        return None
    t = int(0.5 * length) + 1
    m = sma(close, length)
    out = close - m.shift(t)
    if centered:
        out = (close.shift(t) - m).shift(-t)
    return done(out, offset, kwargs, f"DPO_{length}", _CAT)


def long_run(fast, slow, length=None, offset=None, **kwargs):
    length = pint(length, 2)
    fast, slow = verify_series(fast, length), verify_series(slow, length)
    offset = get_offset(offset)
    if fast is None or slow is None:
        return None
    out = (increasing(fast, length) & decreasing(slow, length)) | (increasing(fast, length) & increasing(slow, length))
    return done(out, offset, kwargs, f"LR_{length}", _CAT)


def short_run(fast, slow, length=None, offset=None, **kwargs):
    length = pint(length, 2)
    fast, slow = verify_series(fast, length), verify_series(slow, length)
    offset = get_offset(offset)
    if fast is None or slow is None:
        return None
    out = (decreasing(fast, length) & increasing(slow, length)) | (decreasing(fast, length) & decreasing(slow, length))
    return done(out, offset, kwargs, f"SR_{length}", _CAT)


def psar(high, low, close=None, af0=None, af=None, max_af=None, offset=None, **kwargs):
    high, low = verify_series(high), verify_series(low)
    af = float(af) if af and af > 0 else 0.02
    af0 = float(af0) if af0 and af0 > 0 else af
    max_af = float(max_af) if max_af and max_af > 0 else 0.2
    offset = get_offset(offset)
    h2, l2 = high.iloc[:2], low.iloc[:2]
    up_, dn_ = h2 - h2.shift(1), l2.shift(1) - l2
    falling = (((dn_ > up_) & (dn_ > 0)) * dn_).apply(zero).iloc[-1] > 0
    h = high.to_numpy(dtype=float, na_value=np.nan)
    lo = low.to_numpy(dtype=float, na_value=np.nan)
    sar, ep = (h[0], lo[0]) if falling else (lo[0], h[0])
    if close is not None:
        close = verify_series(close)
        sar = close.iloc[0]
    m = high.shape[0]
    lng, sht = np.full(m, NAN), np.full(m, NAN)
    afs = np.full(m, NAN)
    afs[0:2] = af0
    rev = np.zeros(m, dtype=np.int64)
    for row in range(1, m):
        hi_, lo_ = h[row], lo[row]
        if falling:
            _sar = sar + af * (ep - sar)
            reverse = hi_ > _sar
            if lo_ < ep:
                ep = lo_
                af = min(af + af0, max_af)
            _sar = max(h[row - 1], h[row - 2], _sar)
        else:
            _sar = sar + af * (ep - sar)
            reverse = lo_ < _sar
            if hi_ > ep:
                ep = hi_
                af = min(af + af0, max_af)
            _sar = min(lo[row - 1], lo[row - 2], _sar)
        if reverse:
            _sar = ep
            af = af0
            falling = not falling
            ep = lo_ if falling else hi_
        sar = _sar
        if falling:
            sht[row] = sar
        else:
            lng[row] = sar
        afs[row] = af
        rev[row] = int(reverse)
    idx = high.index
    parts = _cols([Series(afs, index=idx), Series(lng, index=idx), Series(sht, index=idx), Series(rev, index=idx)],
                  offset, kwargs)
    a_, l_, s_, r_ = parts
    p = f"_{af0}_{max_af}"
    df = DataFrame({f"PSARl{p}": l_, f"PSARs{p}": s_, f"PSARaf{p}": a_, f"PSARr{p}": r_})
    return tag(df, f"PSAR{p}", _CAT)


def qstick(open_, close, length=None, offset=None, **kwargs):
    length = pint(length, 10)
    mamode = kwargs.pop("ma", "sma")
    open_, close = verify_series(open_, length), verify_series(close, length)
    offset = get_offset(offset)
    if open_ is None or close is None:
        return None
    diff = non_zero_range(close, open_)
    if mamode == "dema":
        out = dema(diff, length=length, **kwargs)
    elif mamode == "ema":
        out = ema(diff, length=length, **kwargs)
    elif mamode == "hma":
        out = hma(diff, length=length)
    elif mamode == "rma":
        out = rma(diff, length=length)
    else:
        out = sma(diff, length=length)
    return done(out, offset, kwargs, f"QS_{length}", _CAT)


def tsignals(trend, asbool=None, trend_reset=0, trade_offset=None, drift=None, offset=None, **kwargs):
    trend = verify_series(trend)
    asbool = bool(asbool) if isinstance(asbool, bool) else False
    if trade_offset != 0:
        trade_offset = int(trade_offset) if trade_offset and isinstance(trade_offset, int) else 0
    drift = get_drift(drift)
    offset = get_offset(offset)
    trends = trend.astype(int)
    trades = trends.diff(drift).shift(trade_offset).fillna(0).astype(int)
    entries = (trades > 0).astype(int)
    exits = (trades < 0).abs().astype(int)
    if asbool:
        trends, entries, exits = trends.astype(bool), entries.astype(bool), exits.astype(bool)
    df = DataFrame({"TS_Trends": trends, "TS_Trades": trades, "TS_Entries": entries, "TS_Exits": exits},
                   index=trends.index)
    if offset != 0:
        df = df.shift(offset)
    df = fill(df, kwargs)
    return tag(df, "TS", _CAT)


def ttm_trend(high, low, close, length=None, offset=None, **kwargs):
    length = pint(length, 6)
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    avg = hl2(high, low)
    for i in range(1, length):
        avg = avg + hl2(high.shift(i), low.shift(i))
    avg = avg / length
    t = (close > avg).astype(int).replace(0, -1)
    t = done(t, offset, kwargs, f"TTM_TRND_{length}", "momentum")
    return frame({t.name: t}, f"TTMTREND_{length}", "momentum")


def vhf(close, length=None, drift=None, offset=None, **kwargs):
    length = pint(length, 28)
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    hcp, lcp = roll(close, length, "max"), roll(close, length, "min")
    diff = np.fabs(close.diff(drift))
    out = np.fabs(non_zero_range(hcp, lcp)) / roll(diff, length, "sum")
    return done(out, offset, kwargs, f"VHF_{length}", _CAT)


def vortex(high, low, close, length=None, drift=None, offset=None, **kwargs):
    from pandas_ta.volatility import true_range
    length = length if length and length > 0 else 14
    minp = min_periods(kwargs, length)
    n = max(length, minp)
    high, low, close = (verify_series(s, n) for s in (high, low, close))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    trs = roll(true_range(high=high, low=low, close=close), length, "sum", min_periods=minp)
    vip = roll((high - low.shift(drift)).abs(), length, "sum", min_periods=minp) / trs
    vim = roll((low - high.shift(drift)).abs(), length, "sum", min_periods=minp) / trs
    vip, vim = _cols([vip, vim], offset, kwargs)
    tag(vip, f"VTXP_{length}", _CAT)
    tag(vim, f"VTXM_{length}", _CAT)
    return frame({vip.name: vip, vim.name: vim}, f"VTX_{length}", _CAT)


def xsignals(signal, xa, xb, above: bool = True, long: bool = True, asbool: bool = None, trend_reset: int = 0,
             trade_offset: int = None, offset: int = None, **kwargs):
    signal = verify_series(signal)
    offset = get_offset(offset)
    if above:
        entries, exits = cross_value(signal, xa), -cross_value(signal, xb, above=False)
    else:
        entries, exits = cross_value(signal, xa, above=False), -cross_value(signal, xb)
    trades = (entries + exits).replace({0: NAN}).ffill().fillna(0)
    trends = (trades > 0).astype(int)
    if not long:
        trends = 1 - trends
    df = tsignals(trends, asbool=asbool, trade_offset=trade_offset, trend_reset=trend_reset, offset=offset)
    df = fill(df, kwargs)
    return tag(df, "XS", _CAT)
