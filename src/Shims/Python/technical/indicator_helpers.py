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
"""`technical.indicator_helpers`: direction tests, Ehlers' super smoother and the inverse Fisher transform."""
from __future__ import annotations

from math import cos, exp, pi, sqrt

import numpy as np
from pandas import Series

import talib


def went_up(series: Series) -> Series:
    return series > series.shift(1)


def went_down(series: Series) -> Series:
    return series < series.shift(1)


def ehlers_super_smoother(series: Series, smoothing: float = 6) -> Series:
    """two-pole filter; the first two values pass through unchanged"""
    arg = pi * sqrt(2) / smoothing
    a1 = exp(-arg)
    c2 = 2 * a1 * cos(arg)
    c3 = -a1 * a1
    c1 = (1 - c2 - c3) / 2
    src = series.to_numpy(dtype=float, na_value=np.nan)
    out = src.copy()
    for i in range(2, len(src)):
        out[i] = c1 * (src[i] + src[i - 1]) + c2 * out[i - 1] + c3 * out[i - 2]
    filtered = series.copy()
    filtered.iloc[:] = out if series.dtype.kind == "f" else out.astype(series.dtype)
    return filtered


def fishers_inverse(series: Series, smoothing: float = 0) -> np.ndarray:
    """inverse Fisher transform of a 0..100 oscillator: tanh(0.1 x (value - 50)), optionally WMA-smoothed first"""
    v1 = 0.1 * (series - 50)
    v2 = talib.WMA(v1.values, timeperiod=smoothing) if smoothing > 0 else v1
    return (np.exp(2 * v2) - 1) / (np.exp(2 * v2) + 1)
