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
"""Window statistics, averages, oscillators, directional movement and regressions as TA-Lib computes them: running
double sums (add the new value, drop the oldest), the same order of operations, TA-Lib's zero rules, so results agree
to the last bit - also where the sums cancel (a flat
stretch leaves rounding noise TA-Lib keeps, a variance under 1e-14 counts as zero for a standard deviation or a
correlation) and where a gap (NaN) enters a running sum (it stays in it for the rest of the series, as in C).

Window extremes keep TA-Lib's tie rule: while the current extreme stays in the window a new equal value takes over
(the index moves to the newest), when it leaves the window the rescan takes the first extreme; a NaN seed of a
rescan is kept until it leaves the window, later NaN values are passed over (C comparisons with NaN are false).

Every function takes float arrays starting at the first value TA-Lib reads and returns arrays of the same length
with NaN before the first output; indices count from that first value.
"""
from __future__ import annotations

import math

import numpy as np

_EPS = 1e-14


def _out(n):
    return np.full(n, np.nan)


def sma(x, n):
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    total = 0.0
    for i in range(n - 1):
        total += xs[i]
    trailing = 0
    for i in range(n - 1, L):
        total += xs[i]
        t = total
        total -= xs[trailing]
        trailing += 1
        o[i] = t / n
    return o


def tsum(x, n):
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    total = 0.0
    for i in range(n - 1):
        total += xs[i]
    trailing = 0
    for i in range(n - 1, L):
        total += xs[i]
        t = total
        total -= xs[trailing]
        trailing += 1
        o[i] = t
    return o


def var(x, n):
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    t1 = t2 = 0.0
    i = 0
    if n > 1:
        while i < n - 1:
            v = xs[i]
            i += 1
            t1 += v
            t2 += v * v
    trailing = 0
    while i < L:
        v = xs[i]
        t1 += v
        t2 += v * v
        m1 = t1 / n
        m2 = t2 / n
        v = xs[trailing]
        trailing += 1
        t1 -= v
        t2 -= v * v
        o[i] = m2 - m1 * m1
        i += 1
    return o


def stddev(x, n, nbdev=1.0):
    v = var(x, n)
    o = _out(len(v))
    ok = ~np.isnan(v)
    vv = v[ok]
    s = np.where(vv < _EPS, 0.0, np.sqrt(np.where(vv < _EPS, 0.0, vv)))
    if nbdev != 1.0:
        s = np.where(vv < _EPS, 0.0, s * nbdev)
    o[ok] = s
    # NaN variance: TA-Lib's test "not (v < 1e-14)" is true for NaN, sqrt(NaN) stays NaN
    return o


def _std_with_ma(x, ma, n):
    """the band width TA-Lib derives from the simple moving average it already has"""
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    t2 = 0.0
    for i in range(n - 1):
        v = xs[i]
        t2 += v * v
    start = 0
    for end in range(n - 1, L):
        v = xs[end]
        t2 += v * v
        m2 = t2 / n
        v = xs[start]
        t2 -= v * v
        start += 1
        m = float(ma[end])
        m2 -= m * m
        o[end] = math.sqrt(m2) if not m2 < _EPS else 0.0
    return o


def bbands(x, n, up, dn, middle=None):
    """middle: TA-Lib's moving average of the chosen type, or None for the simple one (then the width comes from
    the same running sums, else from the standard deviation)"""
    if middle is None:
        mid = sma(x, n)
        sd = _std_with_ma(x, mid, n)
    else:
        mid = np.asarray(middle, float)
        sd = stddev(x, n, 1.0)
        sd[np.isnan(mid)] = np.nan
    if up == dn:
        w = sd if up == 1.0 else sd * up
        return mid + w, mid, mid - w
    if up == 1.0:
        return mid + sd, mid, mid - sd * dn
    if dn == 1.0:
        return mid + sd * up, mid, mid - sd
    return mid + sd * up, mid, mid - sd * dn


def correl(x, y, n):
    xs, ys = x.tolist(), y.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    sx = sy = sxx = syy = sxy = 0.0
    for t in range(n):
        a, b = xs[t], ys[t]
        sx += a
        sxx += a * a
        sxy += a * b
        sy += b
        syy += b * b

    def value():
        d = (sxx - ((sx * sx) / n)) * (syy - ((sy * sy) / n))
        if not d < _EPS:
            return (sxy - ((sx * sy) / n)) / math.sqrt(d)
        return 0.0

    tx, ty = xs[0], ys[0]
    trailing = 1
    o[n - 1] = value()
    for t in range(n, L):
        sx -= tx
        sxx -= tx * tx
        sxy -= tx * ty
        sy -= ty
        syy -= ty * ty
        a, b = xs[t], ys[t]
        sx += a
        sxx += a * a
        sxy += a * b
        sy += b
        syy += b * b
        tx, ty = xs[trailing], ys[trailing]
        trailing += 1
        o[t] = value()
    return o


def extremes(x, n, want_high=True, want_low=True):
    """-> (highest, highest index, lowest, lowest index) per bar from bar n - 1 on (TA-Lib's MAX / MIN streams)"""
    xs = x.tolist()
    L = len(xs)
    hi, hix, lo, lox = _out(L), _out(L), _out(L), _out(L)
    if n < 1 or L < n:
        return hi, hix, lo, lox
    h_idx = l_idx = -1
    h = l_ = 0.0
    trailing = 0
    for today in range(n - 1, L):
        v = xs[today]
        if want_high:
            if h_idx < trailing:
                h_idx = trailing
                h = xs[h_idx]
                for i in range(h_idx + 1, today + 1):
                    t = xs[i]
                    if t > h:
                        h_idx = i
                        h = t
            elif v >= h:
                h_idx = today
                h = v
            hi[today] = h
            hix[today] = h_idx
        if want_low:
            if l_idx < trailing:
                l_idx = trailing
                l_ = xs[l_idx]
                for i in range(l_idx + 1, today + 1):
                    t = xs[i]
                    if t < l_:
                        l_idx = i
                        l_ = t
            elif v <= l_:
                l_idx = today
                l_ = v
            lo[today] = l_
            lox[today] = l_idx
        trailing += 1
    return hi, hix, lo, lox


def tmax(x, n):
    return extremes(x, n, True, False)[0]


def tmin(x, n):
    return extremes(x, n, False, True)[2]


def maxindex(x, n):
    return extremes(x, n, True, False)[1]


def minindex(x, n):
    return extremes(x, n, False, True)[3]


def minmax(x, n):
    hi, _, lo, _ = extremes(x, n)
    return lo, hi


def minmaxindex(x, n):
    _, hix, _, lox = extremes(x, n)
    return lox, hix


def _window_seeded(x, n, take_high):
    """per bar: the extreme of the window, NaN when the window's first value is NaN (TA-Lib's rescans)"""
    L = len(x)
    o = _out(L)
    if n < 1 or L < n:
        return o
    from numpy.lib.stride_tricks import sliding_window_view as sw
    w = sw(x, n)
    with np.errstate(invalid="ignore"):
        ext = np.nanmax(w, axis=1) if take_high else np.nanmin(w, axis=1)
    ext[np.isnan(w[:, 0])] = np.nan
    o[n - 1:] = ext
    return o


def midpoint(x, n):
    return (_window_seeded(x, n, True) + _window_seeded(x, n, False)) / 2.0


def midprice(h, l_, n):
    return (_window_seeded(h, n, True) + _window_seeded(l_, n, False)) / 2.0


def cci(h, l_, c, n):
    """typical price minus its window mean over 0.015 x the mean absolute deviation; TA-Lib sums the window in the
    order of its ring buffer (slot = bar number modulo n) and gives 0 when the distance or the deviation is 0"""
    tp = (h + l_ + c) / 3
    L = len(tp)
    o = _out(L)
    if n < 1 or L < n:
        return o
    from numpy.lib.stride_tricks import sliding_window_view as sw
    w = sw(tp, n)
    rows = np.arange(w.shape[0])
    ring = w[rows[:, None], (np.arange(n)[None, :] - rows[:, None]) % n]
    avg = ring[:, 0].copy()
    for j in range(1, n):
        avg += ring[:, j]
    avg /= n
    dev = np.abs(ring[:, 0] - avg)
    for j in range(1, n):
        dev += np.abs(ring[:, j] - avg)
    dist = tp[n - 1:] - avg
    with np.errstate(divide="ignore", invalid="ignore"):
        o[n - 1:] = np.where((dist != 0.0) & (dev != 0.0), dist / (0.015 * (dev / n)), 0.0)
    return o


def mfi(h, l_, c, v, n):
    """money flow index: running sums of the positive and negative money flow; 0 while both together stay under 1"""
    hs, ls, cs, vs = h.tolist(), l_.tolist(), c.tolist(), v.tolist()
    L = len(cs)
    o = _out(L)
    if n < 1 or L <= n:
        return o
    pos_buf, neg_buf = [0.0] * n, [0.0] * n
    k = 0
    prev = (hs[0] + ls[0] + cs[0]) / 3.0
    pos = neg = 0.0

    def step(day):
        nonlocal prev, pos, neg
        tp = (hs[day] + ls[day] + cs[day]) / 3.0
        diff = tp - prev
        prev = tp
        flow = tp * vs[day]
        if diff < 0:
            neg_buf[k] = flow
            neg += flow
            pos_buf[k] = 0.0
        elif diff > 0:
            pos_buf[k] = flow
            pos += flow
            neg_buf[k] = 0.0
        else:
            pos_buf[k] = 0.0
            neg_buf[k] = 0.0

    def value():
        s = pos + neg
        return 0.0 if s < 1.0 else 100.0 * (pos / s)

    for day in range(1, n + 1):
        step(day)
        k = (k + 1) % n
    o[n] = value()
    for day in range(n + 1, L):
        pos -= pos_buf[k]
        neg -= neg_buf[k]
        step(day)
        o[day] = value()
        k = (k + 1) % n
    return o


def ultosc(h, l_, c, p1, p2, p3):
    """ultimate oscillator: TA-Lib sorts the three periods (the shortest gets weight 4), running sums of buying
    pressure and true range, a sum within 1e-14 of zero leaves its term out"""
    hs, ls, cs = h.tolist(), l_.tolist(), c.tolist()
    L = len(cs)
    o = _out(L)
    p_short, p_mid, p_long = sorted((int(p1), int(p2), int(p3)))
    start = p_long
    if p_short < 1 or L <= start:
        return o

    def terms(day):
        lo, hi, pc = ls[day], hs[day], cs[day - 1]
        true_low = lo if lo < pc else pc
        bp = cs[day] - true_low
        tr = hi - lo
        t = abs(pc - hi)
        if t > tr:
            tr = t
        t = abs(pc - lo)
        if t > tr:
            tr = t
        return bp, tr

    def prime(p):
        a = b = 0.0
        for i in range(start - p + 1, start):
            bp, tr = terms(i)
            a += bp
            b += tr
        return a, b

    a1, b1 = prime(p_short)
    a2, b2 = prime(p_mid)
    a3, b3 = prime(p_long)
    t1, t2, t3 = start - p_short + 1, start - p_mid + 1, start - p_long + 1
    for today in range(start, L):
        bp, tr = terms(today)
        a1 += bp
        a2 += bp
        a3 += bp
        b1 += tr
        b2 += tr
        b3 += tr
        out = 0.0
        if not (-_EPS < b1 < _EPS):
            out += 4.0 * (a1 / b1)
        if not (-_EPS < b2 < _EPS):
            out += 2.0 * (a2 / b2)
        if not (-_EPS < b3 < _EPS):
            out += a3 / b3
        bp, tr = terms(t1)
        a1 -= bp
        b1 -= tr
        bp, tr = terms(t2)
        a2 -= bp
        b2 -= tr
        bp, tr = terms(t3)
        a3 -= bp
        b3 -= tr
        o[today] = 100.0 * (out / 7.0)
        t1 += 1
        t2 += 1
        t3 += 1
    return o


# ------------------------------------------------------------------ averages and oscillators in TA-Lib's arithmetic
def _is_zero(v):
    return -_EPS < v < _EPS


def ema_k(x, n, k):
    """an exponential average with factor k: the seed is the plain sum of the first n values divided by n (summed
    one by one, as TA-Lib does - not numpy's pairwise mean), then prev = (x - prev) * k + prev"""
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    total = 0.0
    for i in range(n):
        total += xs[i]
    prev = total / n
    o[n - 1] = prev
    for i in range(n, L):
        prev = ((xs[i] - prev) * k) + prev
        o[i] = prev
    return o


def ema(x, n):
    return ema_k(x, n, 2.0 / (n + 1))


def _chain(f, x, *args):
    """f applied to x from its first defined value on (an average of an average, as TA-Lib feeds the output of one
    into the next)"""
    o = _out(len(x))
    ok = np.flatnonzero(~np.isnan(x))
    if len(ok):
        s = int(ok[0])
        o[s:] = f(x[s:], *args)
    return o


def dema(x, n):
    e1 = ema(x, n)
    e2 = _chain(ema, e1, n)
    return (2.0 * e1) - e2


def tema(x, n):
    e1 = ema(x, n)
    e2 = _chain(ema, e1, n)
    e3 = _chain(ema, e2, n)
    return e3 + ((3.0 * e1) - (3.0 * e2))


def wma(x, n):
    """weighted average with weights 1..n: a running weighted sum and a running plain sum, the weighted sum lowered
    by the plain sum after each output, divided by n(n+1)/2"""
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    divider = float((n * (n + 1)) >> 1)
    sub = 0.0
    tot = 0.0
    for i in range(n - 1):
        sub += xs[i]
        tot += xs[i] * float(i + 1)
    trailing_value = 0.0
    trailing = 0
    for i in range(n - 1, L):
        v = xs[i]
        sub += v
        sub -= trailing_value
        tot += v * float(n)
        trailing_value = xs[trailing]
        trailing += 1
        o[i] = tot / divider
        tot -= sub
    return o


def _wilder(xs, n):
    """Wilder's average gain and loss of the changes of xs, first output at index n: the first n changes summed
    (gains added, losses subtracted as negatives) and divided by n, then avg = (avg * (n - 1) + change) / n"""
    L = len(xs)
    g, lo = _out(L), _out(L)
    if n < 1 or L <= n:
        return g, lo
    prev = xs[0]
    pg = 0.0
    pl = 0.0
    for i in range(1, n + 1):
        d = xs[i] - prev
        prev = xs[i]
        if d < 0:
            pl -= d
        else:
            pg += d
    pl /= n
    pg /= n
    g[n], lo[n] = pg, pl
    m = float(n - 1)
    for i in range(n + 1, L):
        d = xs[i] - prev
        prev = xs[i]
        pl *= m
        pg *= m
        if d < 0:
            pl -= d
        else:
            pg += d
        pl /= n
        pg /= n
        g[i], lo[i] = pg, pl
    return g, lo


def rsi(x, n):
    xs = x.tolist()
    g, lo = _wilder(xs, n)
    o = _out(len(xs))
    for i in np.flatnonzero(~np.isnan(g)).tolist():
        s = g[i] + lo[i]
        o[i] = 100.0 * (g[i] / s) if not _is_zero(s) else 0.0
    return o


def cmo(x, n):
    xs = x.tolist()
    g, lo = _wilder(xs, n)
    o = _out(len(xs))
    for i in np.flatnonzero(~np.isnan(g)).tolist():
        s = g[i] + lo[i]
        o[i] = 100.0 * ((g[i] - lo[i]) / s) if not _is_zero(s) else 0.0
    return o


def kama(x, n):
    """Kaufman's adaptive average: efficiency = |x[t] - x[t-n]| / sum of the n one-bar moves (1 when the move is at
    least that sum or the sum is zero), factor = (efficiency * (2/3 - 2/31) + 2/31) squared, started from x[n-1]"""
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L <= n:
        return o
    cmax = 2.0 / (30.0 + 1.0)
    cdiff = 2.0 / (2.0 + 1.0) - cmax
    roc1 = 0.0
    for i in range(n):
        roc1 += abs(xs[i] - xs[i + 1])
    prev = xs[n - 1]
    trailing_value = xs[0]
    proc = xs[n] - trailing_value
    trailing = 1

    def factor(roc1, proc):
        er = 1.0 if (roc1 <= proc or _is_zero(roc1)) else abs(proc / roc1)
        f = (er * cdiff) + cmax
        return f * f

    prev = ((xs[n] - prev) * factor(roc1, proc)) + prev
    o[n] = prev
    for t in range(n + 1, L):
        v = xs[t]
        t2 = xs[trailing]
        trailing += 1
        proc = v - t2
        roc1 -= abs(trailing_value - t2)
        roc1 += abs(v - xs[t - 1])
        trailing_value = t2
        prev = ((v - prev) * factor(roc1, proc)) + prev
        o[t] = prev
    return o


def roc_ratio_pct(x):
    """TRIX's last step: the one-bar rate of change of x in percent, ((x / x[-1]) - 1) * 100, 0 where x[-1] is 0"""
    xs = x.tolist()
    o = _out(len(xs))
    for i in range(1, len(xs)):
        p = xs[i - 1]
        o[i] = ((xs[i] / p) - 1.0) * 100.0 if p != 0.0 else 0.0
    return o


def trix(x, n):
    e3 = _chain(ema, _chain(ema, ema(x, n), n), n)
    return _chain(roc_ratio_pct, e3)


# ------------------------------------------------------- range oscillators, directional movement, T3, regression
def willr(h, l_, c, n):
    """Williams %R: (highest - close) / ((highest - lowest) / -100), 0 where the range is 0"""
    hs, ls, cs = h.tolist(), l_.tolist(), c.tolist()
    L = len(cs)
    o = _out(L)
    for i in range(n - 1, L):
        hh = max(hs[i - n + 1:i + 1])
        ll = min(ls[i - n + 1:i + 1])
        diff = (hh - ll) / (-100.0)
        o[i] = (hh - cs[i]) / diff if diff != 0.0 else 0.0
    return o


def stoch_k(hh, ll, c):
    """the raw %K of a stochastic: (close - lowest) / ((highest - lowest) / 100), 0 where the range is 0"""
    o = _out(len(c))
    for i in np.flatnonzero(~np.isnan(hh)).tolist():
        diff = (hh[i] - ll[i]) / 100.0
        o[i] = (c[i] - ll[i]) / diff if diff != 0.0 else 0.0
    return o


def _last_extreme(w, high):
    """index in w of its highest (lowest) value, the most recent one on a tie"""
    best = 0
    for j in range(1, len(w)):
        if (w[j] >= w[best]) if high else (w[j] <= w[best]):
            best = j
    return best


def aroon(h, l_, n):
    """over the n + 1 bars up to the bar: up = 100/n * (n - bars since the highest high), down likewise for the
    lowest low (the most recent one on a tie); returns (down, up)"""
    hs, ls = h.tolist(), l_.tolist()
    L = len(hs)
    up, dn = _out(L), _out(L)
    factor = 100.0 / n
    for i in range(n, L):
        ih = i - n + _last_extreme(hs[i - n:i + 1], True)
        il = i - n + _last_extreme(ls[i - n:i + 1], False)
        up[i] = factor * (n - (i - ih))
        dn[i] = factor * (n - (i - il))
    return dn, up


def aroonosc(h, l_, n):
    hs, ls = h.tolist(), l_.tolist()
    L = len(hs)
    o = _out(L)
    factor = 100.0 / n
    for i in range(n, L):
        ih = i - n + _last_extreme(hs[i - n:i + 1], True)
        il = i - n + _last_extreme(ls[i - n:i + 1], False)
        o[i] = factor * (ih - il)
    return o


def wilder_sum(a, n):
    """the smoothed sums of the DM / TR family: the plain sum of bars 1..n-1 (one by one) at bar n-1, then
    s = s - s / n + a from bar n on (a[0] is the bar without a previous one)"""
    xs = a.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    s = 0.0
    for i in range(1, n):
        s += xs[i]
    o[n - 1] = s
    for i in range(n, L):
        s = s - (s / n) + xs[i]
        o[i] = s
    return o


def di_pair(sp, sm, st, n):
    """+DI and -DI from the smoothed sums: 100 * (DM / TR), 0 where TR is zero (TA-Lib's 1e-14 rule), from bar n"""
    L = len(st)
    pdi, mdi = _out(L), _out(L)
    for i in range(n, L):
        t = st[i]
        if math.isnan(t):
            continue
        if _is_zero(t):
            pdi[i] = mdi[i] = 0.0
        else:
            pdi[i] = 100.0 * (sp[i] / t)
            mdi[i] = 100.0 * (sm[i] / t)
    return pdi, mdi


def dx_from(sp, sm, st, n):
    """DX = 100 * (|-DI - +DI| / (-DI + +DI)); where TR or the DI sum is zero the previous DX stays (0 at the first
    bar)"""
    L = len(st)
    o = _out(L)
    prev = 0.0
    for i in range(n, L):
        t = st[i]
        if math.isnan(t):
            continue
        if not _is_zero(t):
            m = 100.0 * (sm[i] / t)
            p = 100.0 * (sp[i] / t)
            s = m + p
            if not _is_zero(s):
                prev = 100.0 * (abs(m - p) / s)
        o[i] = prev
    return o


def adx_from(sp, sm, st, n):
    """ADX: the mean of the n DX values of bars n..2n-1 at bar 2n-1, then (adx * (n - 1) + dx) / n; a bar whose TR
    or DI sum is zero leaves it unchanged (and adds nothing to the first mean)"""
    L = len(st)
    o = _out(L)
    first = 2 * n - 1
    if L <= first:
        return o

    def dx_at(i):
        t = st[i]
        if _is_zero(t):
            return None
        m = 100.0 * (sm[i] / t)
        p = 100.0 * (sp[i] / t)
        s = m + p
        if _is_zero(s):
            return None
        return 100.0 * (abs(m - p) / s)

    total = 0.0
    for i in range(n, first + 1):
        d = dx_at(i)
        if d is not None:
            total += d
    prev = total / n
    o[first] = prev
    for i in range(first + 1, L):
        d = dx_at(i)
        if d is not None:
            prev = ((prev * (n - 1)) + d) / n
        o[i] = prev
    return o


def t3(x, n, v):
    """Tillson's T3: six exponential averages of factor k = 2 / (n + 1) updated as k * value + (1 - k) * previous,
    each seeded with the mean of the first n values of the one before; then c1*e6 + c2*e5 + c3*e4 + c4*e3"""
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    look = 6 * (n - 1)
    if n < 1 or L <= look:
        return o
    k = 2.0 / (n + 1.0)
    mk = 1.0 - k
    today = 0
    tot = 0.0
    for _ in range(n):
        tot += xs[today]
        today += 1
    e = [tot / n]
    for level in range(1, 6):
        tot = e[level - 1]
        for _ in range(n - 1):
            val = xs[today]
            today += 1
            for j in range(level):
                e[j] = (k * val) + (mk * e[j])
                val = e[j]
            tot += e[level - 1]
        e.append(tot / n)
    t = v * v
    c1 = -t * v
    c2 = 3.0 * (t - c1)
    c3 = -6.0 * t - 3.0 * (v - c1)
    c4 = 1.0 + 3.0 * v - c1 + 3.0 * t
    o[look] = c1 * e[5] + c2 * e[4] + c3 * e[3] + c4 * e[2]
    while today < L:
        val = xs[today]
        for j in range(6):
            e[j] = (k * val) + (mk * e[j])
            val = e[j]
        o[today] = c1 * e[5] + c2 * e[4] + c3 * e[3] + c4 * e[2]
        today += 1
    return o


def linreg_parts(x, n):
    """least squares over the last n bars as TA-Lib sums them: x counts bars back (n-1 .. 0), sums one by one;
    returns (slope m, b) with the line b + m * (n - 1) at the bar"""
    xs = x.tolist()
    L = len(xs)
    m_o, b_o = _out(L), _out(L)
    if n < 1 or L < n:
        return m_o, b_o
    sx = n * (n - 1) * 0.5
    sxx = float(n * (n - 1) * (2 * n - 1) // 6)
    div = sx * sx - n * sxx
    for today in range(n - 1, L):
        sxy = 0.0
        sy = 0.0
        for i in range(n - 1, -1, -1):
            y = xs[today - i]
            sy += y
            sxy += float(i) * y
        m = (n * sxy - sx * sy) / div
        b = (sy - m * sx) / float(n)
        m_o[today], b_o[today] = m, b
    return m_o, b_o


def linearreg(x, n):
    m, b = linreg_parts(x, n)
    return b + m * float(n - 1)


def linearreg_slope(x, n):
    return linreg_parts(x, n)[0]


def linearreg_intercept(x, n):
    return linreg_parts(x, n)[1]


def linearreg_angle(x, n):
    m = linreg_parts(x, n)[0]
    o = _out(len(m))
    for i in np.flatnonzero(~np.isnan(m)).tolist():
        o[i] = math.atan(m[i]) * (180.0 / math.pi)
    return o


def tsf(x, n):
    m, b = linreg_parts(x, n)
    return b + m * float(n)


def ema_from_first(x, n):
    """an exponential average that starts at the first value and then takes k * value + (1 - k) * previous (ADOSC's
    averages of the A/D line)"""
    xs = x.tolist()
    o = _out(len(xs))
    if not xs:
        return o
    k = 2.0 / (n + 1)
    mk = 1.0 - k
    prev = xs[0]
    o[0] = prev
    for i in range(1, len(xs)):
        prev = (k * xs[i]) + (mk * prev)
        o[i] = prev
    return o


def trima(x, n):
    """the triangular average as one running weighted sum: the weights rise to the middle of the window and fall
    after it; per bar the rising part and the falling part are moved by one value (for an odd period the falling
    part is added before the middle value leaves it, for an even period after), times 1 / (sum of the weights)"""
    xs = x.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L < n:
        return o
    half = n >> 1
    odd = bool(n % 2)
    if odd:
        factor = 1.0 / ((half + 1) * (half + 1))
        mid = half
    else:
        factor = 1.0 / (half * (half + 1))
        mid = half - 1
    today = mid + half
    num = 0.0
    sub = 0.0
    for i in range(mid, -1, -1):
        sub += xs[i]
        num += sub
    add = 0.0
    mid += 1
    for i in range(mid, today + 1):
        add += xs[i]
        num += add
    t = xs[0]
    trailing = 1
    o[today] = num * factor
    today += 1
    while today < L:
        num -= sub
        sub -= t
        t = xs[mid]
        mid += 1
        sub += t
        if odd:
            num += add
            add -= t
        else:
            add -= t
            num += add
        t = xs[today]
        add += t
        num += t
        o[today] = num * factor
        today += 1
        t = xs[trailing]
        trailing += 1
    return o


def beta(x, y, n):
    """the beta of y's one-bar returns against x's over n returns, from running sums of x, y, x*x and x*y:
    (n * Sxy - Sx * Sy) / (n * Sxx - Sx * Sx), 0 where the divisor is zero (1e-14); a return over a zero price is 0"""
    xs, ys = x.tolist(), y.tolist()
    L = len(xs)
    o = _out(L)
    if n < 1 or L <= n:
        return o

    def ret(v, last):
        return (v - last) / last if not _is_zero(last) else 0.0

    sxx = sxy = sx = sy = 0.0
    lx = tlx = xs[0]
    ly = tly = ys[0]
    trailing = 1
    for i in range(1, n):
        a = ret(xs[i], lx)
        lx = xs[i]
        b = ret(ys[i], ly)
        ly = ys[i]
        sxx += a * a
        sxy += a * b
        sx += a
        sy += b
    fn = float(n)
    for i in range(n, L):
        a = ret(xs[i], lx)
        lx = xs[i]
        b = ret(ys[i], ly)
        ly = ys[i]
        sxx += a * a
        sxy += a * b
        sx += a
        sy += b
        a = ret(xs[trailing], tlx)
        tlx = xs[trailing]
        b = ret(ys[trailing], tly)
        tly = ys[trailing]
        trailing += 1
        div = (fn * sxx) - (sx * sx)
        o[i] = ((fn * sxy) - (sx * sy)) / div if not _is_zero(div) else 0.0
        sxx -= a * a
        sxy -= a * b
        sx -= a
        sy -= b
    return o
