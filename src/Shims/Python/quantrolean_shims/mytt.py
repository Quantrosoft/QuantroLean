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
"""MyTT: the usual functions of the Chinese charting programs on arrays, after the public definitions of their formula language.

REF, MA, EMA (2 / (N + 1)), SMA (M / N), SUM, HHV, LLV, COUNT, EVERY, EXIST, IF, MAX, MIN, ABS, CROSS, MACD (the bar twice the difference), KDJ, RSI
and ATR (the average of the true range). Each answers an array as long as the one it was given, nan where a window is not full."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _s(x) -> pd.Series:
    return pd.Series(np.asarray(x, float))


def _rolled(x, n, what) -> np.ndarray:
    s, n = _s(x), int(n)
    return getattr(s.rolling(n) if n > 0 else s.expanding(), what)().to_numpy()


def REF(x, n=1):
    return _s(x).shift(int(n)).to_numpy()


def MA(x, n):
    return _rolled(x, n, "mean")


def SUM(x, n):
    return _rolled(x, n, "sum")


def HHV(x, n):
    return _rolled(x, n, "max")


def LLV(x, n):
    return _rolled(x, n, "min")


def COUNT(x, n):
    return _rolled(np.asarray(x, bool), n, "sum")


def EVERY(x, n):
    return COUNT(x, n) == n


def EXIST(x, n):
    return COUNT(x, n) > 0


def EMA(x, n):
    return _s(x).ewm(span=n, adjust=False).mean().to_numpy()


def SMA(x, n, m=1):
    return _s(x).ewm(alpha=m / n, adjust=False).mean().to_numpy()


def IF(ask, a, b):
    return np.where(ask, a, b)


def CROSS(a, b):
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    return np.concatenate(([False], (a[:-1] <= b[:-1]) & (a[1:] > b[1:])))


def MACD(close, short=12, long=26, m=9):
    dif = EMA(close, short) - EMA(close, long)
    dea = EMA(dif, m)
    return dif, dea, 2 * (dif - dea)


def KDJ(close, high, low, n=9, m1=3, m2=3):
    top, bottom = HHV(high, n), LLV(low, n)
    with np.errstate(all="ignore"):
        k = SMA((np.asarray(close, float) - bottom) / (top - bottom) * 100, m1)
    d = SMA(k, m2)
    return k, d, 3 * k - 2 * d


def RSI(close, n=24):
    move = np.asarray(close, float) - REF(close)
    with np.errstate(all="ignore"):
        return SMA(np.maximum(move, 0), n) / SMA(np.abs(move), n) * 100


def ATR(close, high, low, n=20):
    last, high, low = REF(close), np.asarray(high, float), np.asarray(low, float)
    return MA(np.maximum(np.maximum(high - low, np.abs(last - high)), np.abs(last - low)), n)


NAMES = {n: f for n, f in list(globals().items()) if n.isupper() and callable(f)} | {"MAX": np.maximum, "MIN": np.minimum, "ABS": np.abs, "np": np, "pd": pd}
