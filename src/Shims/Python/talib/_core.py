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
"""The indicator arithmetic of the TA-Lib shim, on float64 numpy arrays without leading NaNs.

Each function takes arrays that start at the first bar where every input is defined (the caller, `_api.wrap`, cuts
leading NaNs off and pads the result back, as TA-Lib's Python binding does) and returns arrays of the same length
with NaN where the indicator is not defined yet (its lookback). The rules follow TA-Lib's documented behaviour
(own implementation, no TA-Lib code): EMA starts from the simple average of its first `n` values; RSI, ATR, the
directional movement family and CMO use Wilder's smoothing started from a simple average or sum; MACD seeds both
averages at the slow average's first bar; BBANDS and STDDEV use the population standard deviation.
"""
from __future__ import annotations

import math

import numpy as np

from talib import _hilbert as _ht

NAN = np.nan


def _out(n):
    return np.full(n, NAN)


# ---------------------------------------------------------------------------------------------------- averages
def sma(x, n):
    o = _out(len(x))
    if n < 1 or len(x) < n:
        return o
    c = np.cumsum(np.r_[0.0, x])
    o[n - 1:] = (c[n:] - c[:-n]) / n
    return o


def ema_k(x, n, k):
    o = _out(len(x))
    if n < 1 or len(x) < n:
        return o
    prev = float(np.mean(x[:n]))
    o[n - 1] = prev
    for i in range(n, len(x)):
        prev = (x[i] - prev) * k + prev
        o[i] = prev
    return o


def ema(x, n):
    return ema_k(x, n, 2.0 / (n + 1))


def wma(x, n):
    o = _out(len(x))
    if n < 1 or len(x) < n:
        return o
    w = np.arange(1, n + 1, dtype=float)
    o[n - 1:] = np.convolve(x, w[::-1], mode="valid") / w.sum()
    return o


def _defined(a):
    """index of the first finite value (len when none)"""
    f = np.flatnonzero(np.isfinite(a))
    return int(f[0]) if len(f) else len(a)


def _chain(f, x, *args):
    """f applied to x from its first defined value on (an average of an average)"""
    s = _defined(x)
    o = _out(len(x))
    if s < len(x):
        o[s:] = f(x[s:], *args)
    return o


def dema(x, n):
    e1 = ema(x, n)
    e2 = _chain(ema, e1, n)
    return 2 * e1 - e2


def tema(x, n):
    e1 = ema(x, n)
    e2 = _chain(ema, e1, n)
    e3 = _chain(ema, e2, n)
    return 3 * e1 - 3 * e2 + e3


def trima(x, n):
    if n % 2:
        a = b = (n + 1) // 2
    else:
        a, b = n // 2, n // 2 + 1
    return _chain(sma, sma(x, a), b)


def kama(x, n):
    o = _out(len(x))
    if len(x) <= n:
        return o
    fast, slow = 2.0 / 3.0, 2.0 / 31.0
    prev = x[n - 1]
    for i in range(n, len(x)):
        change = abs(x[i] - x[i - n])
        vol = float(np.sum(np.abs(np.diff(x[i - n:i + 1]))))
        er = change / vol if vol != 0 else 0.0
        sc = (er * (fast - slow) + slow) ** 2
        prev = prev + sc * (x[i] - prev)
        o[i] = prev
    return o


def t3(x, n, v):
    c1 = -v ** 3
    c2 = 3 * v * v + 3 * v ** 3
    c3 = -6 * v * v - 3 * v - 3 * v ** 3
    c4 = 1 + 3 * v + v ** 3 + 3 * v * v
    e1 = ema(x, n)
    e2 = _chain(ema, e1, n)
    e3 = _chain(ema, e2, n)
    e4 = _chain(ema, e3, n)
    e5 = _chain(ema, e4, n)
    e6 = _chain(ema, e5, n)
    return c1 * e6 + c2 * e5 + c3 * e4 + c4 * e3


def ma(x, n, matype=0):
    f = {0: sma, 1: ema, 2: wma, 3: dema, 4: tema, 5: trima, 6: kama}.get(int(matype))
    if f is not None:
        return f(x, n)
    if int(matype) == 7:
        return mama(x, 0.5, 0.05)[0]
    if int(matype) == 8:
        return t3(x, n, 0.7)
    raise ValueError(f"unknown MA type {matype}")


# ---------------------------------------------------------------------------------------------------- momentum
def _wilder_avg(gain, loss, n):
    """Wilder averages of gain / loss series that start at index 1 (index 0 has no change); first value at n."""
    L = len(gain)
    ag, al = _out(L), _out(L)
    if L <= n:
        return ag, al
    g, l_ = float(np.mean(gain[1:n + 1])), float(np.mean(loss[1:n + 1]))
    ag[n], al[n] = g, l_
    for i in range(n + 1, L):
        g = (g * (n - 1) + gain[i]) / n
        l_ = (l_ * (n - 1) + loss[i]) / n
        ag[i], al[i] = g, l_
    return ag, al


def rsi(x, n):
    d = np.r_[0.0, np.diff(x)]
    ag, al = _wilder_avg(np.maximum(d, 0), np.maximum(-d, 0), n)
    s = ag + al
    with np.errstate(divide="ignore", invalid="ignore"):
        o = np.where(s != 0, 100.0 * ag / s, 0.0)
    o[np.isnan(ag)] = NAN
    return o


def cmo(x, n):
    d = np.r_[0.0, np.diff(x)]
    ag, al = _wilder_avg(np.maximum(d, 0), np.maximum(-d, 0), n)
    s = ag + al
    with np.errstate(divide="ignore", invalid="ignore"):
        o = np.where(s != 0, 100.0 * (ag - al) / s, 0.0)
    o[np.isnan(ag)] = NAN
    return o


def mom(x, n):
    o = _out(len(x))
    o[n:] = x[n:] - x[:-n]
    return o


def roc(x, n):
    o = _out(len(x))
    with np.errstate(divide="ignore", invalid="ignore"):
        o[n:] = np.where(x[:-n] != 0, (x[n:] / x[:-n] - 1) * 100, 0.0)
    return o


def rocp(x, n):
    o = _out(len(x))
    with np.errstate(divide="ignore", invalid="ignore"):
        o[n:] = np.where(x[:-n] != 0, (x[n:] - x[:-n]) / x[:-n], 0.0)
    return o


def rocr(x, n):
    o = _out(len(x))
    with np.errstate(divide="ignore", invalid="ignore"):
        o[n:] = np.where(x[:-n] != 0, x[n:] / x[:-n], 0.0)
    return o


def macd_ext(x, fast, slow, signal, fast_f=None, slow_f=None, sig_f=None):
    """MACD with TA-Lib's alignment: the fast average is seeded at the slow average's first bar."""
    if slow < fast:
        fast, slow = slow, fast
    L = len(x)
    out = (_out(L), _out(L), _out(L))
    if L < slow:
        return out
    slow_e = (slow_f or ema)(x, slow)
    start = slow - 1
    fast_e = _out(L)
    fast_e[start - fast + 1:] = (fast_f or ema)(x[start - fast + 1:], fast)
    m = fast_e - slow_e
    m[:start] = NAN
    sig = _out(L)
    sig[start:] = (sig_f or ema)(m[start:], signal)
    look = start + signal - 1
    m[:look] = NAN
    h = m - sig
    return m, sig, h


def macd(x, fast=12, slow=26, signal=9):
    if fast == 0 and slow == 0:
        fast, slow = 12, 26
    return macd_ext(x, fast, slow, signal)


def macdfix(x, signal=9):
    return macd_ext(x, 12, 26, signal, lambda a, n: ema_k(a, n, 0.15), lambda a, n: ema_k(a, n, 0.075))


def apo(x, fast, slow, matype=0):
    return ma(x, fast, matype) - ma(x, slow, matype)


def ppo(x, fast, slow, matype=0):
    f, s = ma(x, fast, matype), ma(x, slow, matype)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(s != 0, (f - s) / s * 100, 0.0)


def trix(x, n):
    e = _chain(ema, _chain(ema, ema(x, n), n), n)
    return _chain(lambda a, k: rocp(a, k) * 100, e, 1)


def willr(h, l_, c, n):
    o = _out(len(c))
    for i in range(n - 1, len(c)):
        hh, ll = np.max(h[i - n + 1:i + 1]), np.min(l_[i - n + 1:i + 1])
        o[i] = (hh - c[i]) / (hh - ll) * -100 if hh != ll else 0.0
    return o


def _hh_ll(h, l_, n):
    L = len(h)
    hh, ll = _out(L), _out(L)
    if L >= n:
        from numpy.lib.stride_tricks import sliding_window_view as sw
        hh[n - 1:] = sw(h, n).max(axis=1)
        ll[n - 1:] = sw(l_, n).min(axis=1)
    return hh, ll


def stochf(h, l_, c, fastk, fastd, matype=0):
    hh, ll = _hh_ll(h, l_, fastk)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(hh != ll, (c - ll) / (hh - ll) * 100, 0.0)
    k[np.isnan(hh)] = NAN
    d = _chain(ma, k, fastd, matype)
    k[np.isnan(d)] = NAN
    return k, d


def stoch(h, l_, c, fastk, slowk, slowk_ma, slowd, slowd_ma):
    k0, _ = stochf(h, l_, c, fastk, 1)
    sk = _chain(ma, k0, slowk, slowk_ma)
    sd = _chain(ma, sk, slowd, slowd_ma)
    sk[np.isnan(sd)] = NAN
    return sk, sd


def stochrsi(x, n, fastk, fastd, matype=0):
    r = rsi(x, n)
    s = _defined(r)
    k, d = _out(len(x)), _out(len(x))
    if s < len(x):
        k[s:], d[s:] = stochf(r[s:], r[s:], r[s:], fastk, fastd, matype)
    return k, d


def ultosc(h, l_, c, p1, p2, p3):
    pc = np.r_[NAN, c[:-1]]
    bp = c - np.fmin(l_, pc)
    tr = np.fmax(h, pc) - np.fmin(l_, pc)
    bp[0] = tr[0] = NAN
    L = len(c)
    o = _out(L)
    lp = max(p1, p2, p3)
    for i in range(lp, L):
        a = [np.sum(bp[i - p + 1:i + 1]) / np.sum(tr[i - p + 1:i + 1]) if np.sum(tr[i - p + 1:i + 1]) else 0.0
             for p in (p1, p2, p3)]
        o[i] = 100 * (4 * a[0] + 2 * a[1] + a[2]) / 7
    return o


def bop(o_, h, l_, c):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(h != l_, (c - o_) / (h - l_), 0.0)


def aroon(h, l_, n):
    # over the n + 1 bars up to bar i; on a tie the most recent highest high / lowest low counts
    L = len(h)
    up, dn = _out(L), _out(L)
    for i in range(n, L):
        wh, wl = h[i - n:i + 1], l_[i - n:i + 1]
        ih = len(wh) - 1 - int(np.argmax(wh[::-1]))
        il = len(wl) - 1 - int(np.argmin(wl[::-1]))
        up[i] = 100.0 * ih / n
        dn[i] = 100.0 * il / n
    return dn, up


def aroonosc(h, l_, n):
    dn, up = aroon(h, l_, n)
    return up - dn


def cci(h, l_, c, n):
    tp = (h + l_ + c) / 3
    L = len(c)
    o = _out(L)
    for i in range(n - 1, L):
        w = tp[i - n + 1:i + 1]
        m = w.mean()
        md = np.mean(np.abs(w - m))
        o[i] = (tp[i] - m) / (0.015 * md) if md != 0 else 0.0
    return o


def mfi(h, l_, c, v, n):
    tp = (h + l_ + c) / 3
    L = len(c)
    pos, neg = np.zeros(L), np.zeros(L)
    d = np.r_[0.0, np.diff(tp)]
    flow = tp * v
    pos[d > 0] = flow[d > 0]
    neg[d < 0] = flow[d < 0]
    o = _out(L)
    for i in range(n, L):
        p, q = pos[i - n + 1:i + 1].sum(), neg[i - n + 1:i + 1].sum()
        o[i] = 100 * p / (p + q) if (p + q) else 0.0
    return o


# ---------------------------------------------------------------------------------------------------- volatility
def trange(h, l_, c):
    pc = np.r_[NAN, c[:-1]]
    o = np.fmax(h - l_, np.fmax(np.abs(h - pc), np.abs(l_ - pc)))
    o[0] = NAN
    return o


def atr(h, l_, c, n):
    tr = trange(h, l_, c)
    L = len(c)
    o = _out(L)
    if n < 1 or L <= n:
        return o
    if n == 1:
        return tr
    prev = float(np.mean(tr[1:n + 1]))
    o[n] = prev
    for i in range(n + 1, L):
        prev = (prev * (n - 1) + tr[i]) / n
        o[i] = prev
    return o


def natr(h, l_, c, n):
    a = atr(h, l_, c, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(c != 0, a / c * 100, 0.0)


def stddev(x, n, nbdev=1.0):
    return np.sqrt(np.maximum(var(x, n), 0)) * nbdev


def var(x, n, nbdev=1.0):
    m = sma(x, n)
    m2 = sma(x * x, n)
    return m2 - m * m


def bbands(x, n, up, dn, matype=0):
    mid = ma(x, n, matype)
    sd = stddev(x, n)
    return mid + up * sd, mid, mid - dn * sd


# ---------------------------------------------------------------------------------------------------- directional
def _dm(h, l_):
    up = np.r_[NAN, np.diff(h)]
    dn = np.r_[NAN, -np.diff(l_)]
    p = np.where((up > dn) & (up > 0), up, 0.0)
    m = np.where((dn > up) & (dn > 0), dn, 0.0)
    p[0] = m[0] = NAN
    return p, m


def _wilder_sum(a, n):
    """TA-Lib's smoothed sums of the DM / TR family: the first is the sum of bars 1..n-1, then
    prev - prev/n + cur from bar n on; values from bar n on."""
    L = len(a)
    o = _out(L)
    if L <= n:
        return o
    prev = float(np.sum(a[1:n]))
    for i in range(n, L):
        prev = prev - prev / n + a[i]
        o[i] = prev
    return o


def _dm_out(a, n):
    """PLUS_DM / MINUS_DM: lookback n-1, the first value is the plain sum of bars 1..n-1"""
    if n <= 1:
        return a
    o = _wilder_sum(a, n)
    if len(a) >= n:
        o[n - 1] = float(np.sum(a[1:n]))
    return o


def plus_dm(h, l_, n):
    return _dm_out(_dm(h, l_)[0], n)


def minus_dm(h, l_, n):
    return _dm_out(_dm(h, l_)[1], n)


def _di(h, l_, c, n):
    p, m = _dm(h, l_)
    tr = trange(h, l_, c)
    sp, sm, st = _wilder_sum(p, n), _wilder_sum(m, n), _wilder_sum(tr, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = np.where(st != 0, 100 * sp / st, 0.0)
        mdi = np.where(st != 0, 100 * sm / st, 0.0)
    pdi[np.isnan(st)] = NAN
    mdi[np.isnan(st)] = NAN
    return pdi, mdi


def plus_di(h, l_, c, n):
    return _di(h, l_, c, n)[0]


def minus_di(h, l_, c, n):
    return _di(h, l_, c, n)[1]


def dx(h, l_, c, n):
    pdi, mdi = _di(h, l_, c, n)
    s = pdi + mdi
    with np.errstate(divide="ignore", invalid="ignore"):
        o = np.where(s != 0, 100 * np.abs(pdi - mdi) / s, 0.0)
    o[np.isnan(pdi)] = NAN
    return o


def adx(h, l_, c, n):
    d = dx(h, l_, c, n)
    L = len(c)
    o = _out(L)
    first = 2 * n - 1
    if L <= first:
        return o
    prev = float(np.mean(d[n:first + 1]))
    o[first] = prev
    for i in range(first + 1, L):
        prev = (prev * (n - 1) + d[i]) / n
        o[i] = prev
    return o


def adxr(h, l_, c, n):
    """(ADX of the bar + ADX n-1 bars back) / 2"""
    a = adx(h, l_, c, n)
    return (a + np.r_[_out(n - 1), a[:len(a) - n + 1]]) / 2


def sar(h, l_, acc=0.02, maxacc=0.2):
    """Parabolic SAR from bar 1 on. Start direction: short when bar 1's minus directional movement is positive
    (its low fell more than its high rose), else long; start SAR = the extreme of bar 0 on the other side, start
    extreme point = bar 1's high (long) / low (short). Each bar: output the SAR, then move it towards the extreme
    point and keep it outside the range of this bar and the one before; a bar that crosses the SAR reverses."""
    L = len(h)
    o = _out(L)
    if L < 2:
        return o
    up, dn = h[1] - h[0], l_[0] - l_[1]
    long = not (dn > 0 and dn > up)
    acc = min(acc, maxacc)                                     # an acceleration above the maximum is the maximum
    af = acc
    if long:
        ep, s = h[1], l_[0]
    else:
        ep, s = l_[1], h[0]
    new_low, new_high = l_[1], h[1]
    for i in range(1, L):
        prev_low, prev_high = new_low, new_high
        new_low, new_high = l_[i], h[i]
        if long:
            if new_low <= s:
                long, s = False, max(ep, prev_high, new_high)
                o[i] = s
                af, ep = acc, new_low
                s = max(s + af * (ep - s), prev_high, new_high)
            else:
                o[i] = s
                if new_high > ep:
                    ep, af = new_high, min(af + acc, maxacc)
                s = min(s + af * (ep - s), prev_low, new_low)
        else:
            if new_high >= s:
                long, s = True, min(ep, prev_low, new_low)
                o[i] = s
                af, ep = acc, new_high
                s = min(s + af * (ep - s), prev_low, new_low)
            else:
                o[i] = s
                if new_low < ep:
                    ep, af = new_low, min(af + acc, maxacc)
                s = max(s + af * (ep - s), prev_high, new_high)
    return o


def sarext(h, l_, startvalue=0.0, offsetonreverse=0.0, accinitlong=0.02, acclong=0.02, accmaxlong=0.2,
           accinitshort=0.02, accshort=0.02, accmaxshort=0.2):
    """SAR with its own accelerations long and short, a start value (0: direction as SAR; > 0 long from that SAR;
    < 0 short from its absolute value) and an offset on each reversal (the new SAR moved away from the price by
    offsetonreverse x SAR). A short SAR is output negative."""
    L = len(h)
    o = _out(L)
    if L < 2:
        return o
    accinitlong, acclong = min(accinitlong, accmaxlong), min(acclong, accmaxlong)
    accinitshort, accshort = min(accinitshort, accmaxshort), min(accshort, accmaxshort)
    if startvalue == 0:
        up, dn = h[1] - h[0], l_[0] - l_[1]
        long = not (dn > 0 and dn > up)
        s = l_[0] if long else h[0]
    else:
        long = startvalue > 0
        s = abs(startvalue)
    if long:
        ep, af = h[1], accinitlong
    else:
        ep, af = l_[1], accinitshort
    new_low, new_high = l_[1], h[1]
    for i in range(1, L):
        prev_low, prev_high = new_low, new_high
        new_low, new_high = l_[i], h[i]
        if long:
            if new_low <= s:
                long, s = False, max(ep, prev_high, new_high)
                if offsetonreverse != 0.0:
                    s += s * offsetonreverse
                o[i] = -s
                af, ep = accinitshort, new_low
                s = max(s + af * (ep - s), prev_high, new_high)
            else:
                o[i] = s
                if new_high > ep:
                    ep, af = new_high, min(af + acclong, accmaxlong)
                s = min(s + af * (ep - s), prev_low, new_low)
        else:
            if new_high >= s:
                long, s = True, min(ep, prev_low, new_low)
                if offsetonreverse != 0.0:
                    s -= s * offsetonreverse
                o[i] = s
                af, ep = accinitlong, new_high
                s = min(s + af * (ep - s), prev_low, new_low)
            else:
                o[i] = -s
                if new_low < ep:
                    ep, af = new_low, min(af + accshort, accmaxshort)
                s = max(s + af * (ep - s), prev_high, new_high)
    return o


# ---------------------------------------------------------------------------------------------------- volume
def obv(c, v):
    d = np.sign(np.r_[0.0, np.diff(c)])
    o = np.cumsum(np.where(np.arange(len(c)) == 0, v, d * v))
    return o.astype(float)


def ad(h, l_, c, v):
    rng = h - l_
    with np.errstate(divide="ignore", invalid="ignore"):
        clv = np.where(rng != 0, ((c - l_) - (h - c)) / rng, 0.0)
    return np.cumsum(clv * v)


def _ema_from_first(x, n):
    """an EMA seeded with the first value (ADOSC's averages)"""
    k = 2.0 / (n + 1)
    o = np.empty(len(x))
    prev = x[0] if len(x) else 0.0
    for i in range(len(x)):
        prev = (x[i] - prev) * k + prev
        o[i] = prev
    return o


def adosc(h, l_, c, v, fast, slow):
    a = ad(h, l_, c, v)
    o = _ema_from_first(a, fast) - _ema_from_first(a, slow)
    o[:max(fast, slow) - 1] = NAN
    return o


# ---------------------------------------------------------------------------------------------------- statistics
def _linreg_parts(x, n):
    L = len(x)
    b, a = _out(L), _out(L)
    if L < n:
        return b, a
    from numpy.lib.stride_tricks import sliding_window_view as sw
    w = sw(x, n)
    t = np.arange(n, dtype=float)
    st, stt = t.sum(), (t * t).sum()
    sy = w.sum(axis=1)
    sty = (w * t).sum(axis=1)
    den = n * stt - st * st
    slope = (n * sty - st * sy) / den
    inter = (sy - slope * st) / n
    b[n - 1:], a[n - 1:] = slope, inter
    return b, a


def linearreg(x, n):
    b, a = _linreg_parts(x, n)
    return a + b * (n - 1)


def linearreg_slope(x, n):
    return _linreg_parts(x, n)[0]


def linearreg_intercept(x, n):
    return _linreg_parts(x, n)[1]


def linearreg_angle(x, n):
    return np.degrees(np.arctan(_linreg_parts(x, n)[0]))


def tsf(x, n):
    b, a = _linreg_parts(x, n)
    return a + b * n


def rolling(x, n, f):
    L = len(x)
    o = _out(L)
    if L >= n:
        from numpy.lib.stride_tricks import sliding_window_view as sw
        o[n - 1:] = f(sw(x, n), axis=1)
    return o


def correl(x, y, n):
    mx, my = sma(x, n), sma(y, n)
    cov = sma(x * y, n) - mx * my
    vx = sma(x * x, n) - mx * mx
    vy = sma(y * y, n) - my * my
    with np.errstate(divide="ignore", invalid="ignore"):
        o = np.where(vx * vy > 0, cov / np.sqrt(vx * vy), 0.0)
    o[np.isnan(mx)] = NAN
    return o


def beta(x, y, n):
    rx, ry = rocp(x, 1), rocp(y, 1)
    rx[0] = ry[0] = 0
    mx, my = sma(rx[1:], n), sma(ry[1:], n)
    cov = sma(rx[1:] * ry[1:], n) - mx * my
    vx = sma(rx[1:] * rx[1:], n) - mx * mx
    with np.errstate(divide="ignore", invalid="ignore"):
        b = np.where(vx != 0, cov / vx, 0.0)
    return np.r_[NAN, b]


# ---------------------------------------------------------------------------------------------------- Hilbert transform
# TA-Lib's step-by-step algorithm in talib._hilbert (bit-equal results, see there)
def ht_sine(x):
    return _ht.run(x, "sine")


def ht_dcperiod(x):
    return _ht.run(x, "dcperiod")[0]


def ht_dcphase(x):
    return _ht.run(x, "dcphase")[0]


def ht_trendline(x):
    return _ht.run(x, "trendline")[0]


def ht_trendmode(x):
    return _ht.run(x, "trendmode")[0]


def ht_phasor(x):
    return _ht.run(x, "phasor")


def mama(x, fast=0.5, slow=0.05):
    return _ht.run(x, "mama", float(fast), float(slow))
