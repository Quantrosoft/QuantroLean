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
"""The numeric kernels behind jesse's indicators, as plain float64 loops.

jesse computes these in its compiled helper library; each loop here follows the same recurrence in the same order
of operations, so the results agree bit for bit (checked with quantrolean_shims/probes/jesse/kernels_vs_reference.py
on random series of several lengths and periods). Sums run left to right; NaN propagates as in IEEE arithmetic.
A division by zero gives inf / NaN like IEEE instead of raising."""
import math

import numpy as np

NAN = float("nan")


def _div(a: float, b: float) -> float:
    if b != 0.0:
        return a / b
    if a != a or a == 0.0:
        return NAN
    return math.copysign(math.inf, a) * math.copysign(1.0, b)


def _arr(x) -> list:
    return np.asarray(x, dtype=np.float64).tolist()


def _out(values) -> np.ndarray:
    return np.array(values, dtype=np.float64)


# ---- moving averages ----
def ema(source, period: int) -> np.ndarray:
    x = _arr(source)
    n = len(x)
    if n < period:
        return np.full(n, np.nan)
    a = 2.0 / (period + 1)
    b = 1.0 - a
    out = [0.0] * n
    v = x[0]
    out[0] = v
    for i in range(1, n):
        v = a * x[i] + b * v
        out[i] = v
    return _out(out)


def ema_from_first(x: list, period: int) -> list:
    """ema seeded with the first value, no warm-up NaN (macd)"""
    a = 2.0 / (period + 1)
    b = 1.0 - a
    out = [0.0] * len(x)
    if not x:
        return out
    v = x[0]
    out[0] = v
    for i in range(1, len(x)):
        v = a * x[i] + b * v
        out[i] = v
    return out


def ema_last(source, period: int) -> float:
    r = ema(source, period)
    return float(r[-1]) if len(r) else NAN


def sma(source, period: int) -> np.ndarray:
    """[SMA-NAN] a running sum over the window that leaves NaN values out and divides by the count of the others;
    a window of NaN values only is NaN (measured on jesse_rust 1.3.1: [nan, nan, 1, 2] period 3 -> [nan, nan, 1, 1.5],
    so kdj's D of a K with a NaN head is a number)"""
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    if n < period or period <= 0:
        return _out(out)
    s = 0.0
    c = 0
    for i in range(n):
        if i >= period:   # the leaving value first, then the new one (the order of the measured recurrence)
            w = x[i - period]
            if w == w:
                s -= w
                c -= 1
        v = x[i]
        if v == v:
            s += v
            c += 1
        if i >= period - 1:
            out[i] = s / c if c else NAN
    return _out(out)


def sma_last(source, period: int) -> float:
    r = sma(source, period)
    return float(r[-1]) if len(r) else NAN


def wma(source, period: int) -> np.ndarray:
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    if n < period or period <= 0:
        return _out(out)
    den = period * (period + 1) / 2.0
    for i in range(period - 1, n):
        s = 0.0
        base = i - period + 1
        for k in range(period):
            s += x[base + k] * (k + 1)
        out[i] = s / den
    return _out(out)


def rma(source, length: int) -> np.ndarray:
    """jesse's rma: out starts as a copy of the source; out[i] = a*x[i] + (1-a)*out[i-1] with a = 1/length for every
    i, where out[-1] at i = 0 is the source's last value (Python's index wrap)"""
    x = _arr(source)
    n = len(x)
    out = list(x)
    a = 1.0 / length
    b = 1.0 - a
    for i in range(n):
        out[i] = a * x[i] + b * out[i - 1]
    return _out(out)


def smma(source, period: int) -> np.ndarray:
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    if n < period or period <= 0:
        return _out(out)
    s = 0.0
    for i in range(period):
        s += x[i]
    v = s / period
    out[period - 1] = v
    a = 1.0 / period
    b = 1.0 - a
    for i in range(period, n):
        v = a * x[i] + b * v
        out[i] = v
    return _out(out)


def shift(source, k: int) -> np.ndarray:
    x = np.asarray(source, dtype=np.float64)
    out = np.full(len(x), np.nan)
    if k == 0:
        out[:] = x
    elif k > 0:
        if k < len(x):
            out[k:] = x[:-k]
    else:
        if -k < len(x):
            out[:k] = x[-k:]
    return out


def alligator(source):
    x = _arr(source)
    n = len(x)
    if n < 13:
        nan = np.full(n, np.nan)
        return nan, nan.copy(), nan.copy()
    lines = []
    for period, offset in ((13, 8), (8, 5), (5, 3)):
        out = [NAN] * n
        s = 0.0
        for i in range(period):
            s += x[i]
        v = s / period
        out[period - 1] = v
        a = 1.0 / period
        b = 1.0 - a
        for i in range(13, n):
            v = a * x[i] + b * v
            out[i] = v
        lines.append(shift(out, offset))
    return lines[0], lines[1], lines[2]


def linearreg(source, period: int) -> np.ndarray:
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    if n < period or period <= 0:
        return _out(out)
    xm = (period - 1) / 2.0
    sxx = 0.0
    for k in range(period):
        d = k - xm
        sxx += d * d
    for i in range(period - 1, n):
        base = i - period + 1
        s = 0.0
        for k in range(period):
            s += x[base + k]
        ym = s / period
        sxy = 0.0
        for k in range(period):
            sxy += (k - xm) * (x[base + k] - ym)
        b = _div(sxy, sxx)
        out[i] = ym + b * ((period - 1) - xm)
    return _out(out)


# ---- oscillators ----
def rsi(source, period: int) -> np.ndarray:
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    if n <= period or period <= 0:
        return _out(out)
    up = dn = 0.0
    for i in range(1, period + 1):
        d = x[i] - x[i - 1]
        if d != d:   # [RSI-NAN] a NaN move is a NaN gain and a NaN loss: it stays in the averages from there on
            up = dn = NAN
        elif d > 0:
            up += d
        elif d < 0:
            dn -= d
    au = up / period
    ad = dn / period
    out[period] = 100.0 if ad == 0 else 100.0 - 100.0 / (1.0 + au / ad)
    for i in range(period + 1, n):
        d = x[i] - x[i - 1]
        u = d if d > 0 or d != d else 0.0
        w = -d if d < 0 or d != d else 0.0
        au = (au * (period - 1) + u) / period
        ad = (ad * (period - 1) + w) / period
        out[i] = 100.0 if ad == 0 else 100.0 - 100.0 / (1.0 + au / ad)
    return _out(out)


def rsi_last(source, period: int) -> float:
    r = rsi(source, period)
    return float(r[-1]) if len(r) else NAN


def cmo(source, period: int) -> np.ndarray:
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    for i in range(period, n):
        su = sd = 0.0
        for j in range(i - period + 1, i + 1):
            d = x[j] - x[j - 1]
            if d > 0:
                su += d
            elif d < 0:
                sd -= d
        # [CMO-FLAT] a window without an up or a down move is 0 (NaN moves count as none); measured on jesse_rust
        out[i] = 100.0 * (su - sd) / (su + sd) if su + sd != 0.0 else 0.0
    return _out(out)


def willr(candles, period: int) -> np.ndarray:
    c = np.asarray(candles, dtype=np.float64)
    close, high, low = c[:, 2].tolist(), c[:, 3].tolist(), c[:, 4].tolist()
    n = len(close)
    out = [NAN] * n
    for i in range(period - 1, n):
        hh = max(high[i - period + 1:i + 1])
        ll = min(low[i - period + 1:i + 1])
        out[i] = _div(hh - close[i], hh - ll) * -100.0
    return _out(out)


def srsi(source, period: int, period_stoch: int, k: int, d: int):
    r = rsi(source, period).tolist()
    n = len(r)
    stoch = [NAN] * n
    for i in range(n):
        lo = i - period_stoch + 1
        if lo < 0:
            continue
        w = r[lo:i + 1]
        if any(v != v for v in w):
            continue
        hi_v, lo_v = max(w), min(w)
        stoch[i] = 0.0 if hi_v == lo_v else 100.0 * (r[i] - lo_v) / (hi_v - lo_v)
    k_line = _nan_sma(stoch, k)
    d_line = _nan_sma(k_line, d)
    return _out(k_line), _out(d_line)


def _nan_sma(x: list, period: int) -> list:
    """a plain-sum average over each full window of valid values (a window holding NaN gives NaN)"""
    n = len(x)
    out = [NAN] * n
    for i in range(period - 1, n):
        w = x[i - period + 1:i + 1]
        if any(v != v for v in w):
            continue
        s = 0.0
        for v in w:
            s += v
        out[i] = s / period
    return out


def macd(source, fast: int, slow: int, signal: int):
    x = _arr(source)
    f = ema_from_first(x, fast)
    s = ema_from_first(x, slow)
    line = [f[i] - s[i] for i in range(len(x))]
    sig = ema_from_first(line, signal)
    hist = [line[i] - sig[i] for i in range(len(x))]
    return _out(line), _out(sig), _out(hist)


def t3(source, period: int, vfactor: float, sequential: bool) -> np.ndarray:
    """six chained EMAs from the first value; non-sequential: a one-element array of the last value"""
    src = _arr(source)
    n = len(src)
    k = 2.0 / (period + 1)
    kr = 1.0 - k
    v = vfactor
    w1 = -v ** 3
    w2 = 3 * v ** 2 + 3 * v ** 3
    w3 = -6 * v ** 2 - 3 * v - 3 * v ** 3
    w4 = 1 + 3 * v + v ** 3 + 3 * v ** 2
    out = [0.0] * n
    if n == 0:
        return _out(out)
    e1 = e2 = e3 = e4 = e5 = e6 = src[0]
    out[0] = w1 * e6 + w2 * e5 + w3 * e4 + w4 * e3
    for i in range(1, n):
        e1 = k * src[i] + kr * e1
        e2 = k * e1 + kr * e2
        e3 = k * e2 + kr * e3
        e4 = k * e3 + kr * e4
        e5 = k * e4 + kr * e5
        e6 = k * e5 + kr * e6
        out[i] = w1 * e6 + w2 * e5 + w3 * e4 + w4 * e3
    return _out(out) if sequential else _out(out[-1:])


def correlation_cycle(source, period: int, threshold: float):
    x = _arr(source)
    n = len(x)
    re = [NAN] * n
    im = [NAN] * n
    two_pi = 4.0 * math.asin(1.0)
    yc = [math.cos(two_pi * j / period) for j in range(1, period + 1)]
    ys = [-math.sin(two_pi * j / period) for j in range(1, period + 1)]
    for i in range(period, n):
        sx = sxx = 0.0
        rxy = ryy = ry = ixy = iyy = iy = 0.0
        for j in range(period):
            v = x[i - (j + 1)]
            c, s = yc[j], ys[j]
            sx += v
            sxx += v * v
            rxy += v * c
            ixy += v * s
            ryy += c * c
            iyy += s * s
            ry += c
            iy += s
        t1 = period * sxx - sx * sx
        for sxy, sy, syy, dest in ((rxy, ry, ryy, re), (ixy, iy, iyy, im)):
            t2 = period * syy - sy * sy
            if t1 > 0 and t2 > 0:
                dest[i] = (period * sxy - sx * sy) / (math.sqrt(t1) * math.sqrt(t2))
    raw = [NAN] * n
    for i in range(n):
        r, m = re[i], im[i]
        if r != r or m != m:
            continue
        a = 0.0 if m == 0 else math.degrees(math.atan(r / m) + math.pi / 2)
        if m > 0.0:
            a -= 180.0
        raw[i] = a
    ang = list(raw)
    for i in range(1, n):
        p, c = raw[i - 1], raw[i]
        if p == p and c == c and p > c and p - c < 270.0:
            ang[i] = p
    state = [0.0] * n
    for i in range(1, n):
        p, c = ang[i - 1], ang[i]
        if p != p or c != c:
            continue
        if abs(c - p) < threshold:
            state[i] = 1.0 if c >= 0 else -1.0
    return _out(re), _out(im), _out(ang), _out(state)


# ---- ranges and channels ----
def _true_ranges(high: list, low: list, close: list) -> list:
    n = len(high)
    tr = [0.0] * n
    if n:
        tr[0] = high[0] - low[0]
    for i in range(1, n):
        pc = close[i - 1]
        tr[i] = max(high[i] - low[i], abs(high[i] - pc), abs(low[i] - pc))
    return tr


def _hlc(candles):
    c = np.asarray(candles, dtype=np.float64)
    return c[:, 3].tolist(), c[:, 4].tolist(), c[:, 2].tolist()


def atr(candles, period: int) -> np.ndarray:
    h, l, c = _hlc(candles)
    n = len(h)
    out = [NAN] * n
    if n < period or period <= 0:
        return _out(out)
    tr = _true_ranges(h, l, c)
    s = 0.0
    for i in range(period):
        s += tr[i]
    v = s / period
    out[period - 1] = v
    a = 1.0 / period
    for i in range(period, n):
        v = v + (tr[i] - v) * a
        out[i] = v
    return _out(out)


def atr_last(candles, period: int) -> float:
    r = atr(candles, period)
    return float(r[-1]) if len(r) else NAN


def _wilder_atr(h: list, l: list, c: list, period: int) -> list:
    n = len(h)
    out = [NAN] * n
    if n < period or period <= 0:
        return out
    tr = _true_ranges(h, l, c)
    s = 0.0
    for i in range(period):
        s += tr[i]
    v = s / period
    out[period - 1] = v
    for i in range(period, n):
        v = (v * (period - 1) + tr[i]) / period
        out[i] = v
    return out


def donchian(candles, period: int) -> dict:
    h, l, _ = _hlc(candles)
    n = len(h)
    up, mid, lo = [NAN] * n, [NAN] * n, [NAN] * n
    for i in range(period - 1, n):
        u = max(h[i - period + 1:i + 1])
        d = min(l[i - period + 1:i + 1])
        up[i], lo[i], mid[i] = u, d, (u + d) / 2
    return {'upperband': _out(up), 'middleband': _out(mid), 'lowerband': _out(lo)}


def bollinger_bands(source, period: int, devup: float, devdn: float):
    x = _arr(source)
    n = len(x)
    up, mid, lo = [NAN] * n, [NAN] * n, [NAN] * n
    if n < period or period <= 0:
        return _out(up), _out(mid), _out(lo)
    s = sq = 0.0
    for i in range(period):
        s += x[i]
        sq += x[i] * x[i]
    for i in range(period - 1, n):
        if i >= period:
            old, new = x[i - period], x[i]
            s = s - old + new
            sq = sq - old * old + new * new
        mu = s / period
        var = sq / period - mu * mu
        dev = math.sqrt(var) if var > 0 else 0.0
        mid[i] = mu
        up[i] = mu + devup * dev
        lo[i] = mu - devdn * dev
    return _out(up), _out(mid), _out(lo)


def bollinger_bands_last(source, period: int, devup: float, devdn: float):
    u, m, l = bollinger_bands(source, period, devup, devdn)
    if not len(u):
        return NAN, NAN, NAN
    return float(u[-1]), float(m[-1]), float(l[-1])


def moving_std(source, period: int) -> np.ndarray:
    """population standard deviation per window (mean first, then the squared deviations). Not bit-exact: jesse's
    kernel differs in the last bit for periods of about 14 and more. jesse uses it only for Bollinger bands on a
    moving average other than the SMA (matype != 0)."""
    x = _arr(source)
    n = len(x)
    out = [NAN] * n
    for i in range(period - 1, n):
        s = 0.0
        for j in range(i - period + 1, i + 1):
            s += x[j]
        mu = s / period
        q = 0.0
        for j in range(i - period + 1, i + 1):
            d = x[j] - mu
            q += d * d
        out[i] = math.sqrt(q / period)
    return _out(out)


def keltner_inner(ma_values, high, low, close, period: int, multiplier: float):
    mid = _arr(ma_values)
    a = _wilder_atr(_arr(high), _arr(low), _arr(close), period)
    n = len(mid)
    up, lo = [NAN] * n, [NAN] * n
    for i in range(period - 1, n):
        up[i] = mid[i] + a[i] * multiplier
        lo[i] = mid[i] - a[i] * multiplier
    return _out(up), _out(mid), _out(lo)


def supertrend(candles, period: int, factor: float):
    h, l, c = _hlc(candles)
    n = len(h)
    trend = [0.0] * n
    changed = [0.0] * n
    a = _wilder_atr(h, l, c, period)
    if n < period or period <= 0:
        return _out(trend), _out(changed)
    upper = lower = 0.0
    for i in range(period - 1, n):
        hl2 = (h[i] + l[i]) / 2
        ub = hl2 + factor * a[i]
        lb = hl2 - factor * a[i]
        if i == period - 1:
            upper, lower = ub, lb
            trend[i] = upper if c[i] <= upper else lower
            continue
        prev_upper, prev_lower = upper, lower
        upper = min(ub, prev_upper) if c[i - 1] <= prev_upper else ub
        lower = max(lb, prev_lower) if c[i - 1] >= prev_lower else lb
        prev = trend[i - 1]
        if prev == prev_upper:
            trend[i] = upper if c[i] <= upper else lower
        else:
            trend[i] = lower if c[i] >= lower else upper
        if (prev == prev_upper) != (trend[i] == upper):
            changed[i] = 1.0
    return _out(trend), _out(changed)


def chande(candles, period: int, mult: float, direction: str) -> np.ndarray:
    h, l, _ = _hlc(candles)
    a = atr(candles, period).tolist()
    n = len(h)
    out = [NAN] * n
    for i in range(period - 1, n):
        if direction == 'long':
            out[i] = max(h[i - period + 1:i + 1]) - a[i] * mult
        else:
            out[i] = min(l[i - period + 1:i + 1]) + a[i] * mult
    return _out(out)


def _directional(candles, period: int):
    h, l, c = _hlc(candles)
    n = len(h)
    tr = [0.0] * n
    pdm = [0.0] * n
    mdm = [0.0] * n
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        up = h[i] - h[i - 1]
        dn = l[i - 1] - l[i]
        pdm[i] = up if (up > dn and up > 0) else 0.0
        mdm[i] = dn if (dn > up and dn > 0) else 0.0
    return n, tr, pdm, mdm


def di(candles, period: int):
    n, tr, pdm, mdm = _directional(candles, period)
    plus, minus = [NAN] * n, [NAN] * n
    if n <= period:
        return _out(plus), _out(minus)
    t = s1 = s2 = 0.0
    for i in range(1, period + 1):
        t += tr[i]
        s1 += pdm[i]
        s2 += mdm[i]
    plus[period] = _div(100.0 * s1, t)
    minus[period] = _div(100.0 * s2, t)
    for i in range(period + 1, n):
        t = (t * (period - 1) + tr[i]) / period
        s1 = (s1 * (period - 1) + pdm[i]) / period
        s2 = (s2 * (period - 1) + mdm[i]) / period
        plus[i] = _div(100.0 * s1, t)
        minus[i] = _div(100.0 * s2, t)
    return _out(plus), _out(minus)


def adx(candles, period: int) -> np.ndarray:
    n, tr, pdm, mdm = _directional(candles, period)
    out = [NAN] * n
    if n <= 2 * period:
        return _out(out)
    t = s1 = s2 = 0.0
    for i in range(1, period + 1):
        t += tr[i]
        s1 += pdm[i]
        s2 += mdm[i]
    dx = [NAN] * n
    for i in range(period, n):
        if i > period:
            t = t - t / period + tr[i]
            s1 = s1 - s1 / period + pdm[i]
            s2 = s2 - s2 / period + mdm[i]
        a1 = _div(100.0 * s1, t)
        a2 = _div(100.0 * s2, t)
        dx[i] = 100.0 * abs(a1 - a2) / (a1 + a2) if a1 + a2 != 0 else 0.0
    v = 0.0
    for i in range(period, 2 * period):
        v += dx[i]
    v /= period
    out[2 * period] = v
    for i in range(2 * period + 1, n):
        v = (v * (period - 1) + dx[i]) / period
        out[i] = v
    return _out(out)


def ichimoku_cloud(candles, conversion: int, base: int, lagging: int, displacement: int):
    """[ICHIMOKU-WINDOWS] a midpoint whose window does not fit is NaN: period 0, or fewer candles before its end than
    the period; the displaced values are NaN when their end is not before the last candle (displacement 0 or 1);
    a negative argument is refused as an unsigned conversion (measured on jesse_rust 1.3.1, 80 candles)"""
    if min(conversion, base, lagging, displacement) < 0:
        raise OverflowError("can't convert negative int to unsigned")
    h, l, _ = _hlc(candles)
    e = len(h)
    nan = float("nan")

    def mid(end: int, period: int) -> float:
        if period == 0 or end < period:
            return nan
        return (max(h[end - period:end]) + min(l[end - period:end])) / 2

    conv = mid(e, conversion)
    base_line = mid(e, base)
    end = e - (displacement - 1)
    if end >= e:
        return conv, base_line, nan, nan
    span_a = (mid(end, conversion) + mid(end, base)) / 2
    span_b = mid(end, lagging)
    return conv, base_line, span_a, span_b
