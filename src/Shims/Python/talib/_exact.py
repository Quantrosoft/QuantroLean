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
"""Window statistics as TA-Lib computes them: running double sums (add the new value, drop the oldest), the same
order of operations, TA-Lib's zero rules, so results agree to the last bit - also where the sums cancel (a flat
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
