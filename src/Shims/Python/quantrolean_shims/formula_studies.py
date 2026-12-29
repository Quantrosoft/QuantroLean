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
"""formula_studies.py: the functions of the Chinese formula languages (Wenhua's My language, Tongdaxin) on one bar after the other.

A series is an array with one place per bar; k is the bar at hand, whose place holds the value of this moment. Functions look at places up to k alone. R is an
array of the function's own with its results: what grows from bar to bar (EMA, BARSLAST ...) is reckoned from R[k - 1], so a bar may be reckoned again while it
is still moving. nan is the languages' empty value: every comparison with it is false."""
from __future__ import annotations

import math

import numpy as np
from numba import njit

nan = math.nan


def f(fn):
    return njit(fn, cache=True, error_model="numpy")      # compiled once for all files


@f
def ref(A, k, n):
    if not n >= 0 or k - n < 0:
        return nan
    return A[k - int(n)]


@f
def ma(A, k, n):
    n = int(n) if n > 0 else 1
    if k + 1 < n:
        return nan
    s = 0.0
    for i in range(k - n + 1, k + 1):
        s += A[i]
    return s / n


@f
def total(A, R, k, n):
    """SUM(X, n); n = 0: from the first bar on"""
    x = A[k]
    R[k] = (R[k - 1] if k > 0 else 0.0) + (0.0 if x != x else x)
    if not n > 0:
        return R[k]
    s = 0.0
    for i in range(max(0, k - int(n) + 1), k + 1):
        s += A[i]
    return s


@f
def count(A, R, k, n):
    x = A[k]
    R[k] = (R[k - 1] if k > 0 else 0.0) + (1.0 if x == x and x != 0 else 0.0)
    if not n > 0:
        return R[k]
    s = 0.0
    for i in range(max(0, k - int(n) + 1), k + 1):
        if A[i] == A[i] and A[i] != 0:
            s += 1
    return s


@f
def hhv(A, R, k, n):
    x, p = A[k], (R[k - 1] if k > 0 else nan)
    R[k] = x if not p >= x else p
    if n != n:
        return nan
    if n <= 0:
        return R[k]
    m = nan
    for i in range(max(0, k - int(n) + 1), k + 1):
        if not m >= A[i] and A[i] == A[i]:
            m = A[i]
    return m


@f
def llv(A, R, k, n):
    x, p = A[k], (R[k - 1] if k > 0 else nan)
    R[k] = x if not p <= x else p
    if n != n:
        return nan
    if n <= 0:
        return R[k]
    m = nan
    for i in range(max(0, k - int(n) + 1), k + 1):
        if not m <= A[i] and A[i] == A[i]:
            m = A[i]
    return m


@f
def hv(A, k, n):
    """the highest of the n bars before this one"""
    m = nan
    for i in range(max(0, k - int(n if n == n else 0)), k):
        if not m >= A[i] and A[i] == A[i]:
            m = A[i]
    return m


@f
def lv(A, k, n):
    m = nan
    for i in range(max(0, k - int(n if n == n else 0)), k):
        if not m <= A[i] and A[i] == A[i]:
            m = A[i]
    return m


@f
def hhvbars(A, k, n):
    """bars since the highest of n"""
    m, at = nan, k
    for i in range(k, max(-1, k - int(n) if n > 0 else -1), -1):
        if not m >= A[i] and A[i] == A[i]:
            m, at = A[i], i
    return float(k - at)


@f
def llvbars(A, k, n):
    m, at = nan, k
    for i in range(k, max(-1, k - int(n) if n > 0 else -1), -1):
        if not m <= A[i] and A[i] == A[i]:
            m, at = A[i], i
    return float(k - at)


@f
def smooth(x, R, k, a):
    """a * X + (1 - a) * what it was: EMA, SMA, DMA"""
    p = R[k - 1] if k > 0 else nan
    R[k] = p if x != x else x if p != p else a * x + (1 - a) * p
    return R[k]


@f
def wma(A, k, n):
    n = int(n) if n > 0 else 1
    if k + 1 < n:
        return nan
    s = 0.0
    for i in range(n):
        s += A[k - i] * (n - i)
    return s / (n * (n + 1) / 2)


@f
def spread(A, k, n, how):
    """0 variance and 1 standard deviation of a sample, 2 and 3 those of all, 4 sum of squares, 5 mean distance from the mean"""
    n = int(n) if n > 0 else 1
    if k + 1 < n:
        return nan
    m = 0.0
    for i in range(k - n + 1, k + 1):
        m += A[i]
    m /= n
    s = 0.0
    for i in range(k - n + 1, k + 1):
        s += abs(A[i] - m) if how == 5 else (A[i] - m) ** 2
    if how == 5:
        return s / n
    if how == 4:
        return s
    s /= max(n - 1, 1) if how < 2 else n
    return math.sqrt(s) if how in (1, 3) else s


@f
def line(A, k, n, how):
    """the straight line through n values: 0 its slope, 1 its value now"""
    n = int(n) if n > 0 else 1
    if k + 1 < n:
        return nan
    if n < 2:
        return 0.0 if how == 0 else A[k]
    mx, my, a, b = (n - 1) / 2, 0.0, 0.0, 0.0
    for i in range(n):
        my += A[k - n + 1 + i]
    my /= n
    for i in range(n):
        a += (i - mx) * (A[k - n + 1 + i] - my)
        b += (i - mx) ** 2
    return a / b if how == 0 else my + a / b * (n - 1 - mx)


@f
def together(A, B, k, n, how):
    """0 covariance, 1 correlation"""
    n = int(n) if n > 0 else 1
    if k + 1 < n:
        return nan
    a = b = p = q = r = 0.0
    for i in range(k - n + 1, k + 1):
        a += A[i]
        b += B[i]
    a, b = a / n, b / n
    for i in range(k - n + 1, k + 1):
        p += (A[i] - a) * (B[i] - b)
        q += (A[i] - a) ** 2
        r += (B[i] - b) ** 2
    return p / n if how == 0 else p / math.sqrt(q * r) if q * r > 0 else nan


@f
def every(A, k, n):
    if k + 1 < n or not n > 0:
        return 0.0
    for i in range(k - int(n) + 1, k + 1):
        if not (A[i] < 0 or A[i] > 0):
            return 0.0
    return 1.0


@f
def exist(A, k, n):
    for i in range(max(0, k - int(n if n == n else 0) + 1), k + 1):
        if A[i] < 0 or A[i] > 0:
            return 1.0
    return 0.0


@f
def between(A, k, a, b):
    """LAST(X, a, b): held on every bar from a bars ago to b bars ago"""
    if not k - a >= 0:
        return 0.0
    for i in range(int(k - a), int(k - b) + 1):
        if not (A[i] < 0 or A[i] > 0):
            return 0.0
    return 1.0


@f
def barslast(x, R, k):
    p = R[k - 1] if k > 0 else nan
    R[k] = 0.0 if x < 0 or x > 0 else p + 1
    return R[k]


@f
def barssince(x, R, k):
    """bars since it held for the first time"""
    p = R[k - 1] if k > 0 else nan
    R[k] = p + 1 if p == p else 0.0 if x < 0 or x > 0 else nan
    return R[k]


@f
def barscount(x, R, k):
    """bars since the first value"""
    p = R[k - 1] if k > 0 else nan
    R[k] = p + 1 if p == p else 1.0 if x == x else nan
    return R[k]


@f
def inarow(x, R, k):
    """how many bars in a row it holds (CONDBARS of one condition, BARSLASTCOUNT)"""
    R[k] = ((R[k - 1] if k > 0 else 0.0) + 1) if x < 0 or x > 0 else 0.0
    return R[k]


@f
def valuewhen(x, y, R, k):
    R[k] = y if x < 0 or x > 0 else R[k - 1] if k > 0 else nan
    return R[k]


@f
def filtered(x, R, k, n):
    """FILTER(X, n): after a hit the next n bars are none"""
    for i in range(max(0, k - int(n)), k):
        if R[i] == 1:
            R[k] = 0.0
            return 0.0
    R[k] = 1.0 if x < 0 or x > 0 else 0.0
    return R[k]


@f
def cross(A, B, k):
    return 1.0 if k > 0 and A[k] > B[k] and A[k - 1] <= B[k - 1] else 0.0


@f
def longcross(A, B, k, n):
    if k < n or not A[k] > B[k]:
        return 0.0
    for i in range(k - int(n), k):
        if not A[i] < B[i]:
            return 0.0
    return 1.0


@f
def sumbars(A, k, y):
    """how many bars back their sum reaches y"""
    s = 0.0
    for i in range(k, -1, -1):
        s += A[i]
        if s >= y:
            return float(k - i + (0 if i == k else 0) + 1)
    return nan


@f
def harmean(A, k, n):
    if k + 1 < n or not n > 0:
        return nan
    s = 0.0
    for i in range(k - int(n) + 1, k + 1):
        s += 1 / A[i]
    return n / s


@f
def median(A, k, n):
    if k + 1 < n or not n > 0:
        return nan
    return np.median(A[k - int(n) + 1:k + 1])


@f
def nround(x, d):
    if x != x:
        return nan
    p = 10.0 ** int(d)
    return math.floor(abs(x) * p + 0.5) / p * (1 if x >= 0 else -1)


@f
def sar(H, L, S, X, AF, D, k, n, step, top):
    """Wilder's parabolic line; S the line, X the extreme, AF the factor, D the side - four arrays of its own"""
    n = int(n)
    if k < n:
        return nan
    if k == n or D[k - 1] != D[k - 1]:
        hi, lo = H[0], L[0]
        for i in range(k - n, k):
            hi, lo = max(hi if i > k - n else H[i], H[i]), min(lo if i > k - n else L[i], L[i])
        D[k], AF[k] = (1.0 if H[k] + L[k] >= H[k - 1] + L[k - 1] else -1.0), step
        S[k], X[k] = (lo, max(hi, H[k])) if D[k] > 0 else (hi, min(lo, L[k]))
        return S[k]
    d, af, x = D[k - 1], AF[k - 1], X[k - 1]
    s = S[k - 1] + af * (x - S[k - 1])
    if d > 0:
        s = min(s, L[k - 1], L[k - 2] if k > 1 else L[k - 1])
        if L[k] < s:
            D[k], S[k], X[k], AF[k] = -1.0, max(x, H[k]), L[k], step
            return S[k]
        D[k], S[k] = 1.0, s
        X[k], AF[k] = (H[k], min(af + step, top)) if H[k] > x else (x, af)
    else:
        s = max(s, H[k - 1], H[k - 2] if k > 1 else H[k - 1])
        if H[k] > s:
            D[k], S[k], X[k], AF[k] = 1.0, min(x, L[k]), H[k], step
            return S[k]
        D[k], S[k] = -1.0, s
        X[k], AF[k] = (L[k], min(af + step, top)) if L[k] < x else (x, af)
    return S[k]


@f
def mode(A, k, n):
    """the value met most often; none twice: nothing"""
    best, most = nan, 1
    for i in range(max(0, k - int(n) + 1), k + 1):
        m = 0
        for j in range(max(0, k - int(n) + 1), k + 1):
            m += A[j] == A[i]
        if m > most:
            best, most = A[i], m
    return best


@f
def shape(A, k, n, how):
    """0 skewness, 1 kurtosis of n values"""
    n = int(n)
    if k + 1 < n or n < 4:
        return nan
    x = A[k - n + 1:k + 1]
    m = x.mean()
    s = math.sqrt(((x - m) ** 2).sum() / (n - 1))
    if not s > 0:
        return nan
    if how == 0:
        return n / ((n - 1) * (n - 2)) * (((x - m) / s) ** 3).sum()
    return n * (n + 1) / ((n - 1) * (n - 2) * (n - 3)) * (((x - m) / s) ** 4).sum() - 3 * (n - 1) ** 2 / ((n - 2) * (n - 3))


@f
def yes(x):
    return x < 0 or x > 0


@f
def max2(a, b):
    return a if a >= b else b if b == b and a == a else nan


@f
def min2(a, b):
    return a if a <= b else b if b == b and a == a else nan


@f
def middle(x):
    return np.median(x)


@f
def nup(A, k, n, side):
    """n bars in a row higher (side 1) or lower (-1) than the one before"""
    if k < n:
        return False
    for i in range(k - int(n) + 1, k + 1):
        if not (A[i] - A[i - 1]) * side > 0:
            return False
    return True


@f
def above(A, B, k, n):
    if k + 1 < n:
        return 0.0
    for i in range(k - int(n) + 1, k + 1):
        if not A[i] > B[i]:
            return 0.0
    return 1.0


@f
def allowed(code, line, filtered, again, bk, sk, lots, lastline, inrow):
    """may this order be sent. Filtered (AUTOFILTER): an opening while flat, a closing of what is open, BPK and SPK against the other side; otherwise every
    order, but the same line at most `again` times in a row"""
    if lots <= 0:
        return False
    if code == 7:
        return bk > 0 or sk > 0
    if code == 3:
        ok = sk > 0
    elif code == 4:
        ok = bk > 0
    elif not filtered:
        ok = True
    elif code < 3:
        ok = bk == 0 and sk == 0
    else:
        ok = bk == 0 if code == 5 else sk == 0
    return ok and (filtered or line != lastline or inrow < again)


# P, the position: 0 lots bought, 1 lots sold, 2 3 price of the last BK and SK, 4 5 of the last SP and BP, 6 7 mean price of what is open, 8 9 highest and
# lowest since the bar after BK, 10 11 the same since SK, 12-15 the bar of the last BK, SK, SP, BP, 16 the last order, 17 orders on this bar, 18 fills so far,
# 19 the line of the last order, 20 how often in a row, 21 the bar at hand; for tradeblazer.py: 22 price of the first entry, 23 of the last one, 24 of the exit,
# 25 how many entries, 26 bar of the first, 27 of the last, 28 of the exit, 29 orders may be sent
@f
def position():
    P = np.full(30, nan)
    for j in (0, 1, 16, 17, 18, 19, 20):
        P[j] = 0.0
    P[12:16] = -1
    P[21] = -1
    return P


@f
def step(P, i, k, SO, SH, SL, SC, SV, O, H, L, C, V, live, done):
    """the next bar, or the next minute of it (live). done: orders it counts as sent already"""
    if live:
        if k != P[21]:
            O[k], H[k], L[k], V[k] = SO[i], SH[i], SL[i], SV[i]
        else:
            H[k], L[k], V[k] = max(H[k], SH[i]), min(L[k], SL[i]), V[k] + SV[i]
        C[k] = SC[i]
    if k != P[21]:
        P[17] = 0
    P[21] = k
    if P[0] > 0 and P[12] < k:
        P[8], P[9] = max(P[8], SH[i]), min(P[9], SL[i])
    if P[1] > 0 and P[13] < k:
        P[10], P[11] = max(P[10], SH[i]), min(P[11], SL[i])
    if done > 0:
        P[17] = done


@f
def act(P, code, line, lots, filtered, again, p, k, i, fi, fq):
    """an order: 1 BK, 2 SK, 3 BP, 4 SP, 5 BPK, 6 SPK, 7 CLOSEOUT at price p"""
    if not allowed(code, line, filtered, again, P[0], P[1], lots, P[19], P[20]):
        return
    was = P[0] - P[1]
    if code in (4, 6, 7) and P[0] > 0:
        P[0] -= P[0] if code != 4 or filtered or lots != lots else min(lots, P[0])
        P[4], P[14] = p, k
    if code in (3, 5, 7) and P[1] > 0:
        P[1] -= P[1] if code != 3 or filtered or lots != lots else min(lots, P[1])
        P[5], P[15] = p, k
    q = lots if lots == lots else 1.0
    if code in (1, 5):
        P[6] = (P[6] * P[0] + p * q) / (P[0] + q) if P[0] > 0 else p
        P[0] += q
        P[2] = P[8] = P[9] = p
        P[12] = k
    if code in (2, 6):
        P[7] = (P[7] * P[1] + p * q) / (P[1] + q) if P[1] > 0 else p
        P[1] += q
        P[3] = P[10] = P[11] = p
        P[13] = k
    P[20] = P[20] + 1 if line == P[19] else 1
    P[19], P[16] = line, code
    P[17] += 1
    if P[0] - P[1] != was:
        m = int(P[18])
        if m < len(fi):
            fi[m], fq[m] = i, P[0] - P[1] - was
        P[18] += 1


# ------------------------------------------------------------------------------------------------ for tradeblazer.py
@f
def deal(P, Q, code, line, lots, price, waits, end, adds, p, k, i, fi, fq, fp):
    """an order of TradeBlazer: 1 Buy, 2 SellShort, 3 BuyToCover, 4 Sell. Q: the bar of each line's last order; price: the one it names, p: the one it gets; waits: priced at the bar's close"""
    if P[29] == 0 or Q[line] == k or (waits and not end) or price != price:
        return
    long, short = P[0], P[1]
    q = lots if lots > 0 else 0.0
    if code in (1, 2):
        mine, other = (long, short) if code == 1 else (short, long)
        if mine > 0 and not adds:
            return
        q = q if q > 0 else 1.0
        if other > 0:
            P[24], P[28] = p, k
        if mine == 0:
            P[22], P[25], P[26] = p, 0, k
        j = 6 if code == 1 else 7
        P[j] = (P[j] * mine + p * q) / (mine + q) if mine > 0 else p
        P[23], P[27] = p, k
        P[25] += 1
        P[0], P[1] = (long + q, 0.0) if code == 1 else (0.0, short + q)
    else:
        mine = short if code == 3 else long
        if not mine > 0:
            return
        q = mine if q == 0 else min(q, mine)
        P[1 if code == 3 else 0] = mine - q
        P[24], P[28] = p, k
        if q == mine:
            P[25] = 0
    Q[line] = k
    m = int(P[18])
    if m < len(fi):
        fi[m], fq[m], fp[m] = i, (P[0] - P[1]) - (long - short), p
    P[18] += 1


@f
def side(P):
    return 1.0 if P[0] > 0 else -1.0 if P[1] > 0 else 0.0


@f
def since(at, k):
    return float(k - at) if at == at else 0.0


@f
def dayon(D, Z, o, h, l, c):
    """the day at hand grows by a minute"""
    if D[0, Z] != D[0, Z]:
        D[0, Z], D[1, Z], D[2, Z] = o, h, l
    D[1, Z], D[2, Z], D[3, Z] = max(D[1, Z], h), min(D[2, Z], l), c


@f
def dayago(D, Z, what, n):
    return D[what, Z - int(n)] if 0 <= n <= Z else nan


@f
def trange(H, L, C, k):
    return H[k] - L[k] if k == 0 else max(H[k], C[k - 1]) - min(L[k], C[k - 1])


@f
def nth(A, k, n):
    """bars since the condition held for the nth time, counted back"""
    m = 0
    for i in range(k, -1, -1):
        if A[i] < 0 or A[i] > 0:
            m += 1
            if m >= n:
                return float(k - i)
    return nan


@f
def whole(x):
    return float(math.trunc(x)) if x == x else nan


@f
def tomins(x):
    """0.0930 -> 570"""
    n = int(x * 10000 + 0.5)
    return float(n // 100 * 60 + n % 100)


@f
def same(a, b):
    """equal, clock values made of fractions included"""
    return abs(a - b) < 1e-9


@f
def part(a, b):
    return a / b if b != 0 else nan


@f
def steps(x, step, up):
    if x != x or not step > 0:
        return nan
    return (math.ceil(x / step - 1e-9) if up else math.floor(x / step + 1e-9)) * step
