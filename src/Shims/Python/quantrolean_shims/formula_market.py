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
"""formula_market.py: the bars a formula runs on, their clock, and the run of it.

Rules (the public manual of My language, chapters on signal models):
- [BAR-CLOSE] A formula is reckoned at the close of a bar; one signal a bar, the first line in the order of the text that may trade. BKPRICE is that close; the
  order is filled at the open of the next bar - at the close itself where the next bar belongs to another day of a day's session.
- [MULTSIG] A formula with MULTSIG is reckoned every minute on the bar as far as it has come, up to N signals a bar, filled at the open of the next minute.
- [AUTOFILTER] opens only while flat and closes what is open; without it a line may add to a position, the same line once in a row or as often as TRADE_AGAIN says.
- [CONSTANT-MONEY] MONEY and MONEYTOT stay 1000000: sizes do not grow with the gains. What a contract is worth differs from exchange to exchange, so the lots
  are given back as parts of the first order: 1 at first, later sizes in their proportion to it.

[CHINESE-DAY] A formula that looks at the clock is written for an exchange's day. It gets the hours 09:30 to 15:30 of New York and a clock that shows 09:00 to 15:00;
others get all hours. [LEVEL] Prices are shown at the height of a Chinese future (3500 at the start, a tick of 1), so that 10 * MINPRICE is what its author
meant; trades are given back in the market's own prices."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numba import njit

from . import formula_studies as S

LEVEL, TICK = 3500.0, 1.0
OPEN_NY, HOURS, SHIFT = 9 * 60 + 30, 360, 30      # minutes


class Market:
    def __init__(self, name, minutes, x, begin, day=False, fine=None, late=False):
        """x: time (UTC s), o, h, l, c, v of the bars; begin: UTC s of the first bar that may trade; day: a day's session; fine: bars of a minute for [MULTSIG];
        late: the session shows 09:15 to 15:15, the hours of the index futures until 2015"""
        self.shift = 15 if late else SHIFT
        t = np.asarray(x[0], np.int64)
        at = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True)).tz_convert("America/New_York").tz_localize(None)
        self.day = day and minutes < 1440
        if self.day:
            m = np.asarray(at.hour * 60 + at.minute) - OPEN_NY
            keep = (m >= 0) & (m < HOURS) & np.asarray(at.dayofweek < 5)
            t, at, m, x = t[keep], at[keep], m[keep], [np.asarray(q)[keep] for q in x]
            if minutes == 60:           # bars of the hour begin with the session: two halves each
                key = np.asarray(at.normalize().asi8) + m // 60
                a = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]) if len(key) else np.zeros(0, int)
                z = np.r_[a[1:], len(key)] - 1
                x = [t[a], x[1][a], np.maximum.reduceat(x[2], a), np.minimum.reduceat(x[3], a), x[4][z], np.add.reduceat(x[5].astype(float), a)]
                t, at = t[a], at[a]
            shown = at - pd.Timedelta(minutes=self.shift)
        else:
            shown = at
        self.name, self.minutes, self.t = name, minutes, t
        self.scale = LEVEL / float(x[1][min(int(np.searchsorted(t, begin)), len(t) - 1)]) if len(t) else 1.0
        self.o, self.h, self.l, self.c = (np.asarray(q, float) * self.scale for q in x[1:5])
        self.v = np.asarray(x[5], float)
        self.first = int(np.searchsorted(t, begin))
        self.T = self._clock(shown, at)
        self.fine = None
        if fine is not None and len(t):
            ft = np.asarray(fine[0], np.int64)
            b = np.searchsorted(t, ft, "right") - 1
            keep = (b >= 0) & (ft - t[np.maximum(b, 0)] < minutes * 60)
            self.fine = (ft[keep], b[keep], *(np.asarray(q, float)[keep] * self.scale for q in fine[1:5]), np.asarray(fine[5], float)[keep])

    def shown(self, ts):
        """the clock on the wall as TradeBlazer writes it: 0.HHMMSS"""
        at = pd.DatetimeIndex(pd.to_datetime(ts, unit="s", utc=True)).tz_convert("America/New_York")
        mins = np.asarray(at.hour * 60 + at.minute) - (self.shift if self.day else 0)
        return (mins // 60 * 100 + mins % 60) / 1e4

    def _clock(self, d, at):
        n = len(d)
        day = np.asarray(d.normalize().asi8) if self.day else np.asarray((at + pd.Timedelta(hours=7)).normalize().asi8)
        new = np.r_[True, day[1:] != day[:-1]] if n else np.zeros(0, bool)
        start = np.maximum.accumulate(np.where(new, np.arange(n), 0)) if n else np.zeros(0, int)
        mins = np.asarray(d.hour * 60 + d.minute)
        if not self.day:
            d = at + pd.Timedelta(hours=7)          # the market's day begins at 17:00 of New York
        begin = OPEN_NY - self.shift if self.day else 0
        end = begin + (HOURS if self.day else 1440)
        return np.array([(d.year % 100) * 10000 + d.month * 100 + d.day, mins // 60 * 100 + mins % 60, d.year, d.month, d.day, mins // 60, mins % 60, (d.dayofweek + 1) % 7, np.arange(n) - start + 1, mins - begin,
                         np.maximum(end - mins - self.minutes, 0), d.quarter], dtype=float).reshape(12, n)


def build(unit):
    """the compiled walk of a unit"""
    space = {"np": np, "math": math, "nan": math.nan, "S": S}
    exec(compile(unit.source, "formula", "exec"), space)      # noqa: S102 - our own Python, made by formula.py out of names, numbers and the functions of its tables
    return njit(space["walk"], error_model="numpy")


def run(unit, walk, m: Market):
    """[(UTC s, signed lots, price)] of the fills at the market shown, and the step each belongs to"""
    n = len(m.t)
    live = unit.live and m.fine is not None
    if live:
        ts, bar, so, sh, sl, sc, sv = m.fine
        first = int(np.searchsorted(ts, m.t[min(m.first, n - 1)]))
        O, H, L, C, V = (np.full(n, math.nan) for _ in range(5))
    else:
        ts, bar, so, sh, sl, sc, sv, first = m.t, np.arange(n), m.o, m.h, m.l, m.c, m.v, m.first
        O, H, L, C, V = m.o, m.h, m.l, m.c, m.v
    size = 4096
    while True:
        A = np.full((max(unit.arrays, 1), n), math.nan)
        fi, fq = np.zeros(size, np.int64), np.zeros(size)
        got = walk(first, bar, so, sh, sl, sc, sv, O, H, L, C, V, m.T, A, m.minutes, TICK, unit.filtered, unit.times if live else 1, unit.again, live, fi, fq)
        if got < size:
            break
        size *= 8
        if size > 3_000_000:
            raise OverflowError("orders without end")
    fi, fq = fi[:got], fq[:got] / (abs(fq[0]) if got else 1.0)
    j = np.minimum(fi + 1, len(ts) - 1)
    gap = (ts[j] // 86400 != ts[fi] // 86400) if m.day else np.zeros(got, bool)
    at_close = gap | (fi + 1 >= len(ts))
    price = np.where(at_close, sc[fi], so[j])
    when = np.where(at_close, ts[fi] + (60 if live else m.minutes * 60), ts[j])
    return when, fq, price, fi, sc


def fall(fq, price, fi, closes) -> float:
    """the deepest fall of the open result, at the prices shown"""
    if not len(fi):
        return 0.0
    n = len(closes)
    cash, pos = np.zeros(n), np.zeros(n)
    j = np.minimum(fi + 1, n - 1)
    np.add.at(cash, j, -fq * price)
    np.add.at(pos, j, fq)
    e = np.cumsum(cash) + np.cumsum(pos) * closes
    return float((np.maximum.accumulate(np.maximum(e, 0)) - e).max())
