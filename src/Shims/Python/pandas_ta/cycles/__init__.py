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
"""Cycle indicators of pandas_ta: Ehlers' even better sine wave. As in the library, the angles go into sin / cos as
radians although they are written in degrees, which changes the numbers; strategies were tuned on them."""
from __future__ import annotations

import numpy as np
from pandas import Series

from pandas_ta._kit import NAN, done, seq
from pandas_ta.utils import get_offset, verify_series


def ebsw(close, length=None, bars=None, offset=None, **kwargs):
    length = int(length) if length and length > 38 else 40
    bars = int(bars) if bars and bars > 0 else 10
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    x = seq(close)
    HP = 0
    last_close = last_hp = 0
    hist = [0, 0]
    res = [NAN] * (length - 1) + [0]
    for i in range(length, close.size):
        alpha1 = (1 - np.sin(360 / length)) / np.cos(360 / length)
        HP = 0.5 * (1 + alpha1) * (x[i] - last_close) + alpha1 * last_hp
        a1 = np.exp(-np.sqrt(2) * np.pi / bars)
        b1 = 2 * a1 * np.cos(np.sqrt(2) * 180 / bars)
        c2 = b1
        c3 = -1 * a1 * a1
        c1 = 1 - c2 - c3
        filt = c1 * (HP + last_hp) / 2 + c2 * hist[1] + c3 * hist[0]
        wave = (filt + hist[1] + hist[0]) / 3
        pwr = (filt * filt + hist[1] * hist[1] + hist[0] * hist[0]) / 3
        wave = wave / np.sqrt(pwr)
        hist.append(filt)
        hist.pop(0)
        last_hp = HP
        last_close = x[i]
        res.append(wave)
    return done(Series(res, index=close.index), offset, kwargs, f"EBSW_{length}_{bars}", "cycles")
