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
"""Overlap indicators of pandas_ta (moving averages, price transforms, bands drawn on the price).

The library takes TA-Lib's function where TA-Lib is installed (DEMA, EMA, SMA, T3, TEMA, TRIMA, WMA, MIDPOINT,
MIDPRICE, TYPPRICE, WCLPRICE); TA-Lib here is the QuantroLean TA-Lib shim on Lean's indicators, so those run on Lean.
`talib=False` selects the library's pandas formulas, rebuilt here. Rolling sums, means, maxima and minima of full
windows go through Lean (quantrolean_shims.rolling)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from pandas import DataFrame, Series

import talib as _talib
from pandas_ta._kit import NAN, done, fill, frame, min_periods, pfloat, pint, roll, seq, tag, use_talib, frac
from pandas_ta.utils import (fibonacci, get_drift, get_offset, is_datetime_ordered, non_zero_range,
                             pascals_triangle, symmetric_triangle, verify_series, weights)

_CAT = "overlap"


def _window_dot(close: Series, w) -> Series:
    """close.rolling(len(w)).apply(weights(w), raw=True): w . window for every full window"""
    w = np.asarray(w, dtype=float)
    n = len(w)
    x = close.to_numpy(dtype=float, na_value=np.nan)
    out = np.full(len(x), NAN)
    if len(x) >= n:
        win = np.lib.stride_tricks.sliding_window_view(x, n)
        vals = win @ w
        vals[np.isnan(win).any(axis=1)] = NAN
        out[n - 1:] = vals
    return Series(out, index=close.index)


# ------------------------------------------------------------------------------------------------ averages
def ema(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    adjust = kwargs.pop("adjust", False)
    seed_sma = kwargs.pop("sma", True)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.EMA(close, length)
    else:
        src = close
        if seed_sma:
            src = close.copy()
            first = close[0:length].mean()
            src[:length - 1] = NAN
            src.iloc[length - 1] = first
        out = src.ewm(span=length, adjust=adjust).mean()
    return done(out, offset, kwargs, f"EMA_{length}", _CAT)


def sma(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    minp = min_periods(kwargs, length)
    close = verify_series(close, max(length, minp))
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.SMA(close, length)
    else:
        out = roll(close, length, "mean", min_periods=minp)
    return done(out, offset, kwargs, f"SMA_{length}", _CAT)


def wma(close, length=None, asc=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    asc = asc if asc else True
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.WMA(close, length)
    else:
        w = np.arange(1, length + 1, dtype=float)
        w = w if asc else w[::-1]
        out = close.rolling(length, min_periods=length).apply(
            lambda x: np.dot(x, w) / (0.5 * length * (length + 1)), raw=True)
    return done(out, offset, kwargs, f"WMA_{length}", _CAT)


def dema(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.DEMA(close, length)
    else:
        e1 = ema(close=close, length=length)
        e2 = ema(close=e1, length=length)
        out = 2 * e1 - e2
    return done(out, offset, kwargs, f"DEMA_{length}", _CAT)


def tema(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.TEMA(close, length)
    else:
        e1 = ema(close=close, length=length, **kwargs)
        e2 = ema(close=e1, length=length, **kwargs)
        e3 = ema(close=e2, length=length, **kwargs)
        out = 3 * (e1 - e2) + e3
    return done(out, offset, kwargs, f"TEMA_{length}", _CAT)


def trima(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.TRIMA(close, length)
    else:
        half = round(0.5 * (length + 1))
        out = sma(sma(close, length=half), length=half)
    return done(out, offset, kwargs, f"TRIMA_{length}", _CAT)


def t3(close, length=None, a=None, talib=None, offset=None, **kwargs):
    length = pint(length, 10)
    a = frac(a, 0.7)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.T3(close, length, a)
    else:
        c1 = -a * a ** 2
        c2 = 3 * a ** 2 + 3 * a ** 3
        c3 = -6 * a ** 2 - 3 * a - 3 * a ** 3
        c4 = a ** 3 + 3 * a ** 2 + 3 * a + 1
        e = [close]
        for _ in range(6):
            e.append(ema(close=e[-1], length=length, **kwargs))
        out = c1 * e[6] + c2 * e[5] + c3 * e[4] + c4 * e[3]
    return done(out, offset, kwargs, f"T3_{length}_{a}", _CAT)


def rma(close, length=None, offset=None, **kwargs):
    """the library's RMA: pandas' adjusted exponential mean with alpha 1 / length, from bar `length` on"""
    length = pint(length, 10)
    alpha = 1.0 / length if length > 0 else 0.5
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = close.ewm(alpha=alpha, min_periods=length).mean()
    return done(out, offset, kwargs, f"RMA_{length}", _CAT)


def hma(close, length=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    half, root = int(length / 2), int(np.sqrt(length))
    out = wma(close=2 * wma(close=close, length=half) - wma(close=close, length=length), length=root)
    return done(out, offset, kwargs, f"HMA_{length}", _CAT)


def fwma(close, length=None, asc=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = close.rolling(length, min_periods=length).apply(weights(fibonacci(n=length, weighted=True)), raw=True)
    return done(out, offset, kwargs, f"FWMA_{length}", _CAT)


def pwma(close, length=None, asc=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    w = pascals_triangle(n=length - 1, weighted=True)
    out = close.rolling(length, min_periods=length).apply(weights(w), raw=True)
    return done(out, offset, kwargs, f"PWMA_{length}", _CAT)


def swma(close, length=None, asc=None, offset=None, **kwargs):
    length = pint(length, 10)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    w = symmetric_triangle(length, weighted=True)
    out = close.rolling(length, min_periods=length).apply(weights(w), raw=True)
    return done(out, offset, kwargs, f"SWMA_{length}", _CAT)


def sinwma(close, length=None, offset=None, **kwargs):
    length = pint(length, 14)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    sines = Series([np.sin((i + 1) * np.pi / (length + 1)) for i in range(length)])
    w = sines / sines.sum()
    out = close.rolling(length, min_periods=length).apply(weights(w), raw=True)
    return done(out, offset, kwargs, f"SINWMA_{length}", _CAT)


def alma(close, length=None, sigma=None, distribution_offset=None, offset=None, **kwargs):
    """Arnaud Legoux MA. As in the library, the weight of index j goes to the price j bars back and the first two
    possible bars stay NaN / 0."""
    length = pint(length, 10)
    sigma = pfloat(sigma, 6.0)
    dist = pfloat(distribution_offset, 0.85)
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    m, s = dist * (length - 1), length / sigma
    w = [np.exp(-1 * ((i - m) * (i - m)) / (2 * s * s)) for i in range(length)]
    x = seq_positional(close)
    out = [NAN] * (length - 1) + [0]
    for i in range(length, close.size):
        num = den = 0
        for j in range(length):
            num = num + w[j] * x[i - j]
            den = den + w[j]
        out.append(NAN if i == length else num / den)
    return done(Series(out, index=close.index), offset, kwargs, f"ALMA_{length}_{sigma}_{dist}", _CAT)


def seq_positional(s: Series) -> np.ndarray:
    return s.to_numpy(dtype=float, na_value=np.nan)


def hwma(close, na=None, nb=None, nc=None, offset=None, **kwargs):
    na, nb, nc = frac(na, 0.2), frac(nb, 0.1), frac(nc, 0.1)
    close = verify_series(close)
    offset = get_offset(offset)
    x = close.to_numpy(dtype=float, na_value=np.nan)
    last_a = last_v = 0
    last_f = x[0]
    out = []
    for p in x:
        F = (1.0 - na) * (last_f + last_v + 0.5 * last_a) + na * p
        V = (1.0 - nb) * (last_v + last_a) + nb * (F - last_f)
        A = (1.0 - nc) * last_a + nc * (V - last_v)
        out.append(F + V + 0.5 * A)
        last_a, last_f, last_v = A, F, V
    return done(Series(out, index=close.index), offset, kwargs, f"HWMA_{na}_{nb}_{nc}", _CAT)


def jma(close, length=None, phase=None, offset=None, **kwargs):
    """Jurik MA as the library computes it"""
    n = pint(length, 7)
    phase = float(phase) if phase and phase != 0 else 0
    close = verify_series(close, n)
    offset = get_offset(offset)
    if close is None:
        return None
    x = seq(close)
    m = x.shape[0]
    out = np.zeros(m)
    volty = np.zeros(m)
    v_sum = np.zeros(m)
    det0 = det1 = 0.0
    out[0] = ma1 = upper = lower = x[0]
    half = 0.5 * (n - 1)
    pr = 0.5 if phase < -100 else 2.5 if phase > 100 else 1.5 + phase * 0.01
    length1 = max(np.log(np.sqrt(half)) / np.log(2.0) + 2.0, 0)
    pow1 = max(length1 - 2.0, 0.5)
    length2 = length1 * np.sqrt(half)
    bet = length2 / (length2 + 1)
    beta = 0.45 * (n - 1) / (0.45 * (n - 1) + 2.0)
    for i in range(1, m):
        price = x[i]
        d1, d2 = price - upper, price - lower
        volty[i] = max(abs(d1), abs(d2)) if abs(d1) != abs(d2) else 0
        v_sum[i] = v_sum[i - 1] + (volty[i] - volty[max(i - 10, 0)]) / 10
        avg = np.average(v_sum[max(i - 65, 0):i + 1])
        dv = 0 if avg == 0 else volty[i] / avg
        rv = max(1.0, min(np.power(length1, 1 / pow1), dv))
        kv = np.power(bet, np.sqrt(np.power(rv, pow1)))
        upper = price if d1 > 0 else price - kv * d1
        lower = price if d2 < 0 else price - kv * d2
        alpha = np.power(beta, np.power(rv, pow1))
        ma1 = (1 - alpha) * price + alpha * ma1
        det0 = (price - ma1) * (1 - beta) + beta * det0
        ma2 = ma1 + pr * det0
        det1 = (ma2 - out[i - 1]) * (1 - alpha) * (1 - alpha) + alpha * alpha * det1
        out[i] = out[i - 1] + det1
    out[0:n - 1] = NAN
    return done(Series(out, index=close.index), offset, kwargs, f"JMA_{n}_{phase}", _CAT)


def kama(close, length=None, fast=None, slow=None, drift=None, offset=None, **kwargs):
    length = pint(length, 10)
    fast = pint(fast, 2)
    slow = pint(slow, 30)
    close = verify_series(close, max(fast, slow, length))
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    fr, sr = 2 / (fast + 1), 2 / (slow + 1)
    change = non_zero_range(close, close.shift(length)).abs()
    noise = non_zero_range(close, close.shift(drift)).abs().rolling(length).sum()
    sc = ((change / noise) * (fr - sr) + sr) ** 2
    sc_ = sc.to_numpy(dtype=float, na_value=np.nan)
    x = close.to_numpy(dtype=float, na_value=np.nan)
    out = [NAN] * (length - 1) + [0]
    for i in range(length, close.size):
        out.append(sc_[i] * x[i] + (1 - sc_[i]) * out[i - 1])
    return done(Series(out, index=close.index), offset, kwargs, f"KAMA_{length}_{fast}_{slow}", _CAT)


def mcgd(close, length=None, offset=None, c=None, **kwargs):
    """McGinley Dynamic as the library computes it: its two-bar window function writes each result back into the
    price it walks over, so every value starts from the previous McGinley value; a window touching a NaN is skipped
    (no write-back), and the next one starts again from the raw price."""
    length = pint(length, 10)
    c = float(c) if c and 0 < c <= 1 else 1
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    x = close.to_numpy(dtype=np.float64, na_value=np.nan).copy()
    out = np.full(x.size, NAN)
    if x.size:
        out[0] = x[0]
    k = np.float64(c * length)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        for t in range(1, x.size):
            a, b = x[t - 1], x[t]
            if a != a or b != b:
                continue
            v = a + (b - a) / (k * (b / a) ** 4)
            x[t] = v
            out[t] = v
    return done(Series(out, index=close.index), offset, kwargs, f"MCGD_{length}", _CAT)


def vidya(close, length=None, drift=None, offset=None, **kwargs):
    length = pint(length, 14)
    close = verify_series(close, length)
    drift = get_drift(drift)
    offset = get_offset(offset)
    if close is None:
        return None
    mom = close.diff(drift)
    up = mom.clip(lower=0).rolling(length).sum()
    dn = mom.clip(upper=0).abs().rolling(length).sum()
    k = ((up - dn) / (up + dn)).abs().to_numpy(dtype=float, na_value=np.nan)
    x = close.to_numpy(dtype=float, na_value=np.nan)
    alpha = 2 / (length + 1)
    out = np.zeros(close.size)
    for i in range(length, close.size):
        out[i] = alpha * k[i] * x[i] + out[i - 1] * (1 - alpha * k[i])
    out[out == 0] = NAN
    return done(Series(out, index=close.index), offset, kwargs, f"VIDYA_{length}", _CAT)


def linreg(close, length=None, offset=None, **kwargs):
    """rolling least-squares line over x = 1..length: the line's value at the last bar (default), its slope,
    intercept, angle, Pearson r or the next bar's forecast (tsf)"""
    length = pint(length, 14)
    close = verify_series(close, length)
    offset = get_offset(offset)
    angle, intercept = kwargs.pop("angle", False), kwargs.pop("intercept", False)
    degrees, r = kwargs.pop("degrees", False), kwargs.pop("r", False)
    slope, tsf = kwargs.pop("slope", False), kwargs.pop("tsf", False)
    if close is None:
        return None
    n = length
    xs = 0.5 * n * (n + 1)
    x2s = xs * (2 * n + 1) / 3
    div = n * x2s - xs * xs
    y = np.array(close)
    if len(y) >= n:
        win = np.lib.stride_tricks.sliding_window_view(y.astype(float), n)
        ys = win.sum(axis=1)
        xy = (np.arange(1, n + 1) * win).sum(axis=1)
        m = (n * xy - xs * ys) / div
        if slope:
            vals = m
        else:
            b = (ys * x2s - xs * xy) / div
            if intercept:
                vals = b
            elif angle:
                vals = np.arctan(m)
                if degrees:
                    vals = vals * (180 / np.pi)
            elif r:
                y2 = (win * win).sum(axis=1)
                with np.errstate(divide="ignore", invalid="ignore"):
                    vals = (n * xy - xs * ys) / (div * (n * y2 - ys * ys)) ** 0.5
            else:
                vals = m * n + b if tsf else m * (n - 1) + b
        values = [NAN] * (n - 1) + list(vals)
    else:
        values = [NAN] * len(y)
    out = Series(values, index=close.index)
    name = "LR" + ("m" if slope else "") + ("b" if intercept else "") + ("a" if angle else "") + \
        ("r" if r else "") + f"_{length}"
    return done(out, offset, kwargs, name, _CAT)


def zlma(close, length=None, mamode=None, offset=None, **kwargs):
    length = pint(length, 10)
    mamode = mamode.lower() if isinstance(mamode, str) else "ema"
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    lag = int(0.5 * (length - 1))
    src = 2 * close - close.shift(lag)
    fns = {"dema": dema, "hma": hma, "linreg": linreg, "rma": rma, "sma": sma, "swma": swma, "t3": t3,
           "tema": tema, "trima": trima, "vidya": vidya, "wma": wma}
    out = fns.get(mamode, ema)(src, length=length, **kwargs)
    return done(out, offset, kwargs, f"ZL_{out.name}", _CAT)


_MAS = ["dema", "ema", "fwma", "hma", "linreg", "midpoint", "pwma", "rma", "sinwma", "sma", "swma", "t3", "tema",
        "trima", "vidya", "wma", "zlma"]


def ma(name: str = None, source: Series = None, **kwargs) -> Series:
    """the moving average called `name` (EMA for an unknown name); without arguments the list of names"""
    if name is None and source is None:
        return list(_MAS)
    name = name.lower() if isinstance(name, str) and name.lower() in _MAS else "ema"
    return globals()[name](source, **kwargs)


# ------------------------------------------------------------------------------------------------ price transforms
def hl2(high, low, offset=None, **kwargs):
    high, low = verify_series(high), verify_series(low)
    offset = get_offset(offset)
    out = 0.5 * (high + low)
    if offset != 0:
        out = out.shift(offset)
    return tag(out, "HL2", _CAT)


def hlc3(high, low, close, talib=None, offset=None, **kwargs):
    high, low, close = verify_series(high), verify_series(low), verify_series(close)
    offset = get_offset(offset)
    out = _talib.TYPPRICE(high, low, close) if use_talib(talib) else (high + low + close) / 3.0
    if offset != 0:
        out = out.shift(offset)
    return tag(out, "HLC3", _CAT)


def ohlc4(open_, high, low, close, offset=None, **kwargs):
    open_, high, low, close = (verify_series(s) for s in (open_, high, low, close))
    offset = get_offset(offset)
    out = 0.25 * (open_ + high + low + close)
    if offset != 0:
        out = out.shift(offset)
    return tag(out, "OHLC4", _CAT)


def wcp(high, low, close, talib=None, offset=None, **kwargs):
    high, low, close = verify_series(high), verify_series(low), verify_series(close)
    offset = get_offset(offset)
    out = _talib.WCLPRICE(high, low, close) if use_talib(talib) else (high + low + 2 * close) / 4
    return done(out, offset, kwargs, "WCP", _CAT)


def midpoint(close, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 2)
    minp = min_periods(kwargs, length)
    close = verify_series(close, max(length, minp))
    offset = get_offset(offset)
    if close is None:
        return None
    if use_talib(talib):
        out = _talib.MIDPOINT(close, length)
    else:
        out = 0.5 * (roll(close, length, "min", min_periods=minp) + roll(close, length, "max", min_periods=minp))
    return done(out, offset, kwargs, f"MIDPOINT_{length}", _CAT)


def midprice(high, low, length=None, talib=None, offset=None, **kwargs):
    length = pint(length, 2)
    minp = min_periods(kwargs, length)
    n = max(length, minp)
    high, low = verify_series(high, n), verify_series(low, n)
    offset = get_offset(offset)
    if high is None or low is None:
        return None
    if use_talib(talib):
        out = _talib.MIDPRICE(high, low, length)
    else:
        out = 0.5 * (roll(low, length, "min", min_periods=minp) + roll(high, length, "max", min_periods=minp))
    return done(out, offset, kwargs, f"MIDPRICE_{length}", _CAT)


# ------------------------------------------------------------------------------------------------ others
def ssf(close, length=None, poles=None, offset=None, **kwargs):
    """Ehlers' super smoother. As in the library, the filter's first bars read its own values at positions -1 and
    -2 (the series' last bars, still the plain prices)."""
    length = pint(length, 10)
    poles = int(poles) if poles in [2, 3] else 2
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    x = close.to_numpy(dtype=float, na_value=np.nan)
    f = x.copy()
    if poles == 3:
        k = np.pi / length
        a0 = np.exp(-k)
        b0 = 2 * a0 * np.cos(np.sqrt(3) * k)
        c0 = a0 * a0
        c4 = c0 * c0
        c3 = -c0 * (1 + b0)
        c2 = c0 + b0
        c1 = 1 - c2 - c3 - c4
        for i in range(len(x)):
            f[i] = c1 * x[i] + c2 * f[i - 1] + c3 * f[i - 2] + c4 * f[i - 3]
    else:
        k = np.pi * np.sqrt(2) / length
        a0 = np.exp(-k)
        a1 = -a0 * a0
        b1 = 2 * a0 * np.cos(k)
        c1 = 1 - a1 - b1
        for i in range(len(x)):
            f[i] = c1 * x[i] + b1 * f[i - 1] + a1 * f[i - 2]
    return done(Series(f, index=close.index, name=close.name), offset, kwargs, f"SSF_{length}_{poles}", _CAT)


def hilo(high, low, close, high_length=None, low_length=None, mamode=None, offset=None, **kwargs):
    high_length = pint(high_length, 13)
    low_length = pint(low_length, 21)
    mamode = mamode.lower() if isinstance(mamode, str) else "sma"
    n = max(high_length, low_length)
    high, low, close = verify_series(high, n), verify_series(low, n), verify_series(close, n)
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    hma_ = ma(mamode, high, length=high_length).to_numpy(dtype=float, na_value=np.nan)
    lma_ = ma(mamode, low, length=low_length).to_numpy(dtype=float, na_value=np.nan)
    c = close.to_numpy(dtype=float, na_value=np.nan)
    m = close.size
    line, up, dn = np.full(m, NAN), np.full(m, NAN), np.full(m, NAN)
    for i in range(1, m):
        if c[i] > hma_[i - 1]:
            line[i] = up[i] = lma_[i]
        elif c[i] < lma_[i - 1]:
            line[i] = dn[i] = hma_[i]
        else:
            line[i] = line[i - 1]
            up[i] = dn[i] = line[i - 1]
    props = f"_{high_length}_{low_length}"
    cols = {}
    for key, v in ((f"HILO{props}", line), (f"HILOl{props}", up), (f"HILOs{props}", dn)):
        s = Series(v, index=close.index)
        if offset != 0:
            s = s.shift(offset)
        cols[key] = done(s, 0, kwargs)
    return frame(cols, f"HILO{props}", _CAT, index=close.index)


def ichimoku(high, low, close, tenkan=None, kijun=None, senkou=None, include_chikou=True, offset=None, **kwargs):
    """(ichimoku frame, the two spans projected `kijun` bars past the data)"""
    tenkan = pint(tenkan, 9)
    kijun = pint(kijun, 26)
    senkou = pint(senkou, 52)
    n = max(tenkan, kijun, senkou)
    high, low, close = verify_series(high, n), verify_series(low, n), verify_series(close, n)
    offset = get_offset(offset)
    if not kwargs.get("lookahead", True):
        include_chikou = False
    if high is None or low is None or close is None:
        return None, None
    ts = midprice(high=high, low=low, length=tenkan)
    ks = midprice(high=high, low=low, length=kijun)
    sa = 0.5 * (ts + ks)
    sb = midprice(high=high, low=low, length=senkou)
    future_a, future_b = sa[-kijun:].copy(), sb[-kijun:].copy()
    sa, sb = sa.shift(kijun), sb.shift(kijun)
    cs = close.shift(-kijun)
    if offset != 0:
        ts, ks, sa, sb, cs = (s.shift(offset) for s in (ts, ks, sa, sb, cs))
    fill_keys = {k: kwargs[k] for k in ("fillna", "fill_method") if k in kwargs}
    sa, sb, cs = (done(s, 0, fill_keys) for s in (sa, sb, cs))
    tag(sa, f"ISA_{tenkan}")
    tag(sb, f"ISB_{kijun}")
    tag(ts, f"ITS_{tenkan}", "trend")
    tag(ks, f"IKS_{kijun}", "trend")
    tag(cs, f"ICS_{kijun}", "trend")
    data = {sa.name: sa, sb.name: sb, ts.name: ts, ks.name: ks}
    if include_chikou:
        data[cs.name] = cs
    df = frame(data, f"ICHIMOKU_{tenkan}_{kijun}_{senkou}", _CAT)
    last = close.index[-1]
    if close.index.dtype == "int64":
        ext = pd.RangeIndex(start=last + 1, stop=last + kijun + 1)
    else:
        freq = close.index.value_counts().mode()[0]
        ext = pd.date_range(start=last + pd.Timedelta(freq, unit="d"), periods=kijun, freq="B")
    span = DataFrame(index=ext, columns=[sa.name, sb.name])
    future_a.index = future_b.index = ext
    span[sa.name] = future_a
    span[sb.name] = future_b
    tag(span, f"ICHISPAN_{tenkan}_{kijun}", _CAT)
    return df, span


def supertrend(high, low, close, length=None, multiplier=None, offset=None, **kwargs):
    from pandas_ta.volatility import atr
    length = pint(length, 7)
    multiplier = pfloat(multiplier, 3.0)
    high, low, close = (verify_series(s, length) for s in (high, low, close))
    offset = get_offset(offset)
    if high is None or low is None or close is None:
        return None
    m = close.size
    mid = hl2(high, low)
    band = multiplier * atr(high, low, close, length)
    upper = (mid + band).to_numpy(dtype=float, na_value=np.nan)
    lower = (mid - band).to_numpy(dtype=float, na_value=np.nan)
    c = close.to_numpy(dtype=float, na_value=np.nan)
    direction, trend = [1] * m, [0] * m
    up, dn = [NAN] * m, [NAN] * m
    for i in range(1, m):
        if c[i] > upper[i - 1]:
            direction[i] = 1
        elif c[i] < lower[i - 1]:
            direction[i] = -1
        else:
            direction[i] = direction[i - 1]
            if direction[i] > 0 and lower[i] < lower[i - 1]:
                lower[i] = lower[i - 1]
            if direction[i] < 0 and upper[i] > upper[i - 1]:
                upper[i] = upper[i - 1]
        if direction[i] > 0:
            trend[i] = up[i] = lower[i]
        else:
            trend[i] = dn[i] = upper[i]
    props = f"_{length}_{multiplier}"
    df = DataFrame({f"SUPERT{props}": trend, f"SUPERTd{props}": direction, f"SUPERTl{props}": up,
                    f"SUPERTs{props}": dn}, index=close.index)
    if offset != 0:
        return fill(df.shift(offset), kwargs)  # the library names the frame before it shifts: the copy has no name
    return tag(fill(df, kwargs), f"SUPERT{props}", _CAT)


def vwap(high, low, close, volume, anchor=None, offset=None, **kwargs):
    high, low, close, volume = (verify_series(s) for s in (high, low, close, volume))
    anchor = anchor.upper() if anchor and isinstance(anchor, str) and len(anchor) >= 1 else "D"
    offset = get_offset(offset)
    tp = hlc3(high=high, low=low, close=close)
    if not is_datetime_ordered(volume):
        print("[!] VWAP volume series is not datetime ordered. Results may not be as expected.")
    if not is_datetime_ordered(tp):
        print("[!] VWAP price series is not datetime ordered. Results may not be as expected.")
    wp = tp * volume
    out = wp.groupby(wp.index.to_period(anchor)).cumsum()
    out = out / volume.groupby(volume.index.to_period(anchor)).cumsum()
    return done(out, offset, kwargs, f"VWAP_{anchor}", _CAT)


def vwma(close, volume, length=None, offset=None, **kwargs):
    length = pint(length, 10)
    close, volume = verify_series(close, length), verify_series(volume, length)
    offset = get_offset(offset)
    if close is None or volume is None:
        return None
    out = sma(close=close * volume, length=length) / sma(close=volume, length=length)
    return done(out, offset, kwargs, f"VWMA_{length}", _CAT)
