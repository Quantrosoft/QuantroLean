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
"""Candlestick patterns of the TA-Lib shim (own implementation of TA-Lib's documented rules).

A pattern returns per bar 100 (bullish), -100 (bearish), 80 / -80 where TA-Lib grades a weaker form, else 0. The
size words compare a bar with the average of the previous bars, TA-Lib's default candle settings:
body long / short (real body, 10 bars, x1), body doji (high-low, 10 bars, x0.1), shadow long / very long (the bar's own
real body, x1 / x2), shadow very short (high-low, 10 bars, x0.1), near / far (high-low, 5 bars, x0.2 / x0.6),
equal (high-low, 5 bars, x0.05).
"""
from __future__ import annotations

from itertools import accumulate

import numpy as np

# setting: (range kind, average period, factor); kinds: "body" real body, "hl" high-low, "shadows" both shadows / 2
SETTINGS = {
    "BodyLong": ("body", 10, 1.0), "BodyVeryLong": ("body", 10, 3.0), "BodyShort": ("body", 10, 1.0),
    "BodyDoji": ("hl", 10, 0.1), "ShadowLong": ("body", 0, 1.0), "ShadowVeryLong": ("body", 0, 2.0),
    "ShadowShort": ("shadows", 10, 1.0), "ShadowVeryShort": ("hl", 10, 0.1), "Near": ("hl", 5, 0.2),
    "Far": ("hl", 5, 0.6), "Equal": ("hl", 5, 0.05),
}


class C:
    """the bars of one call with the size averages"""

    def __init__(self, o, h, l_, c, start=0):
        self.o, self.h, self.l, self.c = o, h, l_, c
        self.start = start                                      # the pattern's first bar (its lookback)
        self.body = np.abs(c - o)
        self.hl = h - l_
        self.top = np.maximum(o, c)
        self.bot = np.minimum(o, c)
        self.upper = h - self.top
        self.lower = self.bot - l_
        self.color = np.where(c >= o, 1, -1)
        self.n = len(c)
        self._cache = {}

    def rng(self, kind):
        if kind == "body":
            return self.body
        if kind == "hl":
            return self.hl
        return self.upper + self.lower

    def at(self, name, k):
        """per bar i: the setting's threshold for bar i-k. With an average period p it is factor x (total / p) over
        the p bars before i-k, the total kept as TA-Lib keeps it: summed up bar by bar for the pattern's first bar,
        then moved on each bar by (new range - dropped range) - the same doubles, so equal edges decide alike"""
        key = (name, k)
        if key in self._cache:
            return self._cache[key]
        kind, p, f = SETTINGS[name]
        r = self.rng(kind)
        n = self.n
        if p == 0:
            a = sh(r * f, k)
        else:
            a = np.full(n, np.nan)
            s = max(self.start, k + p)
            if s < n:
                total = 0.0
                for v in r[s - k - p:s - k].tolist():
                    total += v
                steps = (r[s - k:n - 1 - k] - r[s - k - p:n - 1 - k - p]).tolist()
                a[s:] = f * (np.array(list(accumulate([total] + steps))) / p)
        if kind == "shadows":
            a = a / 2.0
        self._cache[key] = a
        return a


def sh(a, k):
    return np.r_[np.full(k, np.nan), a[:len(a) - k]] if k else a


def _res(cond, val, lookback):
    o = np.where(cond, val, 0).astype(np.int64)
    o[:lookback] = 0
    return o


def doji(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    return _res(b.body <= b.at("BodyDoji", 0), 100, 10)


def dragonflydoji(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = (b.body <= b.at("BodyDoji", 0)) & (b.upper < b.at("ShadowVeryShort", 0)) & (b.lower > b.at("ShadowVeryShort", 0))
    return _res(cond, 100, 10)


def gravestonedoji(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = (b.body <= b.at("BodyDoji", 0)) & (b.lower < b.at("ShadowVeryShort", 0)) & (b.upper > b.at("ShadowVeryShort", 0))
    return _res(cond, 100, 10)


def hammer(o, h, l_, c):
    b = C(o, h, l_, c, 11)
    cond = ((b.body < b.at("BodyShort", 0)) & (b.lower > b.at("ShadowLong", 0)) & (b.upper < b.at("ShadowVeryShort", 0))
            & (b.bot <= sh(l_, 1) + b.at("Near", 1)))
    return _res(cond, 100, 11)


def hangingman(o, h, l_, c):
    b = C(o, h, l_, c, 11)
    cond = ((b.body < b.at("BodyShort", 0)) & (b.lower > b.at("ShadowLong", 0)) & (b.upper < b.at("ShadowVeryShort", 0))
            & (b.bot >= sh(h, 1) - b.at("Near", 1)))
    return _res(cond, -100, 11)


def invertedhammer(o, h, l_, c):
    b = C(o, h, l_, c, 11)
    cond = ((b.body < b.at("BodyShort", 0)) & (b.upper > b.at("ShadowLong", 0)) & (b.lower < b.at("ShadowVeryShort", 0))
            & (b.top < sh(b.bot, 1)))
    return _res(cond, 100, 11)


def shootingstar(o, h, l_, c):
    b = C(o, h, l_, c, 11)
    cond = ((b.body < b.at("BodyShort", 0)) & (b.upper > b.at("ShadowLong", 0)) & (b.lower < b.at("ShadowVeryShort", 0))
            & (b.bot > sh(b.top, 1)))
    return _res(cond, -100, 11)


def spinningtop(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = (b.body < b.at("BodyShort", 0)) & (b.upper > b.body) & (b.lower > b.body)
    return _res(cond, b.color * 100, 10)


def engulfing(o, h, l_, c):
    po, pc = sh(o, 1), sh(c, 1)
    white, black = c >= o, c < o                                 # TA-Lib: an unchanged bar counts as white
    pw, pb = pc >= po, pc < po
    bull = white & pb & (((c >= po) & (o < pc)) | ((c > po) & (o <= pc)))
    bear = black & pw & (((o >= pc) & (c < po)) | ((o > pc) & (c <= po)))
    full = (o != pc) & (c != po)
    val = np.where(bull, np.where(full, 100, 80), np.where(bear, np.where(full, -100, -80), 0))
    return _res(val != 0, val, 2)


def harami(o, h, l_, c, cross=False):
    b = C(o, h, l_, c, 11)
    first_long = sh(b.body, 1) > b.at("BodyLong", 1)
    second = (b.body <= b.at("BodyDoji", 0)) if cross else (b.body <= b.at("BodyShort", 0))
    inside = (b.top < sh(b.top, 1)) & (b.bot > sh(b.bot, 1))
    inside_eq = (b.top <= sh(b.top, 1)) & (b.bot >= sh(b.bot, 1))
    sign = -sh(b.color, 1)
    val = np.where(first_long & second & inside, sign * 100, np.where(first_long & second & inside_eq, sign * 80, 0))
    return _res(val != 0, val, 11)


def haramicross(o, h, l_, c):
    return harami(o, h, l_, c, cross=True)


def piercing(o, h, l_, c):
    b = C(o, h, l_, c, 11)
    rb1 = sh(b.body, 1)
    cond = ((sh(b.color, 1) == -1) & (rb1 > b.at("BodyLong", 1)) & (b.color == 1) & (b.body > b.at("BodyLong", 0))
            & (o < sh(l_, 1)) & (c < sh(o, 1)) & (c > sh(c, 1) + rb1 * 0.5))
    return _res(cond, 100, 11)


def darkcloudcover(o, h, l_, c, penetration=0.5):
    b = C(o, h, l_, c, 11)
    rb1 = sh(b.body, 1)
    cond = ((sh(b.color, 1) == 1) & (rb1 > b.at("BodyLong", 1)) & (b.color == -1) & (o > sh(h, 1))
            & (c > sh(o, 1)) & (c < sh(c, 1) - rb1 * penetration))
    return _res(cond, -100, 11)


def _star(o, h, l_, c, penetration, bull, doji_):
    b = C(o, h, l_, c, 12)
    rb2 = sh(b.body, 2)
    first = (sh(b.color, 2) == (-1 if bull else 1)) & (rb2 > b.at("BodyLong", 2))
    mid = (sh(b.body, 1) <= b.at("BodyDoji", 1)) if doji_ else (sh(b.body, 1) <= b.at("BodyShort", 1))
    gap = (sh(b.top, 1) < sh(b.bot, 2)) if bull else (sh(b.bot, 1) > sh(b.top, 2))
    third = (b.color == (1 if bull else -1)) & (b.body > b.at("BodyShort", 0))
    close_in = (c > sh(c, 2) + rb2 * penetration) if bull else (c < sh(c, 2) - rb2 * penetration)
    return _res(first & mid & gap & third & close_in, 100 if bull else -100, 12)


def morningstar(o, h, l_, c, penetration=0.3):
    return _star(o, h, l_, c, penetration, True, False)


def eveningstar(o, h, l_, c, penetration=0.3):
    return _star(o, h, l_, c, penetration, False, False)


def morningdojistar(o, h, l_, c, penetration=0.3):
    return _star(o, h, l_, c, penetration, True, True)


def eveningdojistar(o, h, l_, c, penetration=0.3):
    return _star(o, h, l_, c, penetration, False, True)


def threewhitesoldiers(o, h, l_, c):
    b = C(o, h, l_, c, 12)
    w = (b.color == 1) & (sh(b.color, 1) == 1) & (sh(b.color, 2) == 1)
    shadows = ((sh(b.upper, 2) < b.at("ShadowVeryShort", 2)) & (sh(b.upper, 1) < b.at("ShadowVeryShort", 1))
               & (b.upper < b.at("ShadowVeryShort", 0)))
    closes = (c > sh(c, 1)) & (sh(c, 1) > sh(c, 2))
    opens = ((sh(o, 1) > sh(o, 2)) & (sh(o, 1) <= sh(c, 2) + b.at("Near", 2)) & (o > sh(o, 1))
             & (o <= sh(c, 1) + b.at("Near", 1)))
    notfar = (sh(b.body, 1) > sh(b.body, 2) - b.at("Far", 2)) & (b.body > sh(b.body, 1) - b.at("Far", 1))
    last = b.body > b.at("BodyShort", 0)
    return _res(w & shadows & closes & opens & notfar & last, 100, 12)


def threeblackcrows(o, h, l_, c):
    b = C(o, h, l_, c, 13)
    cond = ((sh(b.color, 3) == 1) & (sh(b.color, 2) == -1) & (sh(b.color, 1) == -1) & (b.color == -1)
            & (sh(b.lower, 2) < b.at("ShadowVeryShort", 2)) & (sh(b.lower, 1) < b.at("ShadowVeryShort", 1))
            & (b.lower < b.at("ShadowVeryShort", 0))
            & (sh(o, 1) < sh(o, 2)) & (sh(o, 1) > sh(c, 2)) & (o < sh(o, 1)) & (o > sh(c, 1))
            & (sh(h, 3) > sh(c, 2)) & (sh(c, 2) > sh(c, 1)) & (sh(c, 1) > c))
    return _res(cond, -100, 13)


def threeinside(o, h, l_, c):
    b = C(o, h, l_, c, 12)
    c1 = sh(b.color, 2)
    cond = ((sh(b.body, 2) > b.at("BodyLong", 2)) & (sh(b.body, 1) <= b.at("BodyShort", 1))
            & (sh(b.top, 1) < sh(b.top, 2)) & (sh(b.bot, 1) > sh(b.bot, 2))
            & (((c1 == 1) & (b.color == -1) & (c < sh(o, 2))) | ((c1 == -1) & (b.color == 1) & (c > sh(o, 2)))))
    return _res(cond, -c1 * 100, 12)


def threeoutside(o, h, l_, c):
    c1, c2 = sh(np.where(c >= o, 1, -1), 2), sh(np.where(c >= o, 1, -1), 1)
    o1, cl1, o2, cl2 = sh(o, 2), sh(c, 2), sh(o, 1), sh(c, 1)
    bull = (c2 == 1) & (c1 == -1) & (cl2 > o1) & (o2 < cl1) & (c > cl2)
    bear = (c2 == -1) & (c1 == 1) & (o2 > cl1) & (cl2 < o1) & (c < cl2)
    val = np.where(bull, 100, np.where(bear, -100, 0))
    return _res(val != 0, val, 3)


def threelinestrike(o, h, l_, c):
    b = C(o, h, l_, c, 8)
    col = b.color
    same = (sh(col, 3) == sh(col, 2)) & (sh(col, 2) == sh(col, 1)) & (col == -sh(col, 1))
    o2_in = (sh(o, 2) >= sh(b.bot, 3) - b.at("Near", 3)) & (sh(o, 2) <= sh(b.top, 3) + b.at("Near", 3))
    o3_in = (sh(o, 1) >= sh(b.bot, 2) - b.at("Near", 2)) & (sh(o, 1) <= sh(b.top, 2) + b.at("Near", 2))
    white = ((sh(col, 1) == 1) & (sh(c, 1) > sh(c, 2)) & (sh(c, 2) > sh(c, 3)) & (o > sh(c, 1)) & (c < sh(o, 3)))
    black = ((sh(col, 1) == -1) & (sh(c, 1) < sh(c, 2)) & (sh(c, 2) < sh(c, 3)) & (o < sh(c, 1)) & (c > sh(o, 3)))
    cond = same & o2_in & o3_in & (white | black)
    return _res(cond, sh(col, 1) * 100, 8)


def hikkakemod(o, h, l_, c):
    """modified hikkake, step by step as TA-Lib: an inside bar inside an inside bar, then a bar breaking out of the
    third (+-100), the 2nd bar closing near its low (bull) or high (bear) by the Near setting (0.2 x the high-low
    range averaged over the 5 bars before the 2nd bar, a running sum); confirmation within 3 bars by a close beyond
    the 3rd bar's high / low (+-200); a new pattern on the confirmation bar wins"""
    hs, ls, cs = h.tolist(), l_.tolist(), c.tolist()
    n = len(cs)
    out = np.zeros(n, dtype=np.int64)
    period, factor = SETTINGS["Near"][1], SETTINGS["Near"][2]
    start = max(1, period) + 5
    if n <= start:
        return out

    def rng(k):
        return hs[k] - ls[k]

    near_total = 0.0
    trail = start - 3 - period
    for i in range(trail, start - 3):
        near_total += rng(i - 2)
    p_idx = 0
    p_res = 0
    for i in range(start - 3, n):
        near = factor * (near_total / period) / 1.0
        if hs[i - 2] < hs[i - 3] and ls[i - 2] > ls[i - 3] and hs[i - 1] < hs[i - 2] and ls[i - 1] > ls[i - 2] and (
                (hs[i] < hs[i - 1] and ls[i] < ls[i - 1] and cs[i - 2] <= ls[i - 2] + near)
                or (hs[i] > hs[i - 1] and ls[i] > ls[i - 1] and cs[i - 2] >= hs[i - 2] - near)):
            p_res = 100 * (1 if hs[i] < hs[i - 1] else -1)
            p_idx = i
            if i >= start:
                out[i] = p_res
        elif i <= p_idx + 3 and ((p_res > 0 and cs[i] > hs[p_idx - 1]) or (p_res < 0 and cs[i] < ls[p_idx - 1])):
            if i >= start:
                out[i] = p_res + 100 * (1 if p_res > 0 else -1)
            p_idx = 0
        near_total += rng(i - 2) - rng(trail - 2)
        trail += 1
    return out


def highwave(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = (b.body < b.at("BodyShort", 0)) & (b.upper > b.at("ShadowVeryLong", 0)) & (b.lower > b.at("ShadowVeryLong", 0))
    return _res(cond, b.color * 100, 10)


def longleggeddoji(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = (b.body <= b.at("BodyDoji", 0)) & ((b.lower > b.at("ShadowLong", 0)) | (b.upper > b.at("ShadowLong", 0)))
    return _res(cond, 100, 10)


def rickshawman(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    mid = l_ + b.hl / 2.0
    near = b.at("Near", 0)
    cond = ((b.body <= b.at("BodyDoji", 0)) & (b.lower > b.at("ShadowLong", 0)) & (b.upper > b.at("ShadowLong", 0))
            & (b.bot <= mid + near) & (b.top >= mid - near))
    return _res(cond, 100, 10)


def shortline(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = (b.body < b.at("BodyShort", 0)) & (b.upper < b.at("ShadowShort", 0)) & (b.lower < b.at("ShadowShort", 0))
    return _res(cond, b.color * 100, 10)


def takuri(o, h, l_, c):
    b = C(o, h, l_, c, 10)
    cond = ((b.body <= b.at("BodyDoji", 0)) & (b.upper < b.at("ShadowVeryShort", 0))
            & (b.lower > b.at("ShadowVeryLong", 0)))
    return _res(cond, 100, 10)


def matchinglow(o, h, l_, c):
    b = C(o, h, l_, c, 6)
    eq = b.at("Equal", 1)
    pc = sh(c, 1)
    cond = (sh(b.color, 1) == -1) & (b.color == -1) & (c <= pc + eq) & (c >= pc - eq)
    return _res(cond, 100, 6)


PATTERNS = {
    "CDLHIKKAKEMOD": hikkakemod,
    "CDLDOJI": doji, "CDLDRAGONFLYDOJI": dragonflydoji, "CDLGRAVESTONEDOJI": gravestonedoji, "CDLHAMMER": hammer,
    "CDLHANGINGMAN": hangingman, "CDLINVERTEDHAMMER": invertedhammer, "CDLSHOOTINGSTAR": shootingstar,
    "CDLSPINNINGTOP": spinningtop, "CDLENGULFING": engulfing, "CDLHARAMI": harami, "CDLHARAMICROSS": haramicross,
    "CDLPIERCING": piercing, "CDLDARKCLOUDCOVER": darkcloudcover, "CDLMORNINGSTAR": morningstar,
    "CDLEVENINGSTAR": eveningstar, "CDLMORNINGDOJISTAR": morningdojistar, "CDLEVENINGDOJISTAR": eveningdojistar,
    "CDL3WHITESOLDIERS": threewhitesoldiers, "CDL3BLACKCROWS": threeblackcrows, "CDL3INSIDE": threeinside,
    "CDL3OUTSIDE": threeoutside, "CDL3LINESTRIKE": threelinestrike, "CDLHIGHWAVE": highwave,
    "CDLLONGLEGGEDDOJI": longleggeddoji, "CDLRICKSHAWMAN": rickshawman, "CDLSHORTLINE": shortline, "CDLTAKURI": takuri,
    "CDLMATCHINGLOW": matchinglow,
}
WITH_PENETRATION = {"CDLDARKCLOUDCOVER": 0.5, "CDLMORNINGSTAR": 0.3, "CDLEVENINGSTAR": 0.3, "CDLMORNINGDOJISTAR": 0.3,
                    "CDLEVENINGDOJISTAR": 0.3}
