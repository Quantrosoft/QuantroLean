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
"""zipline.utils.math_utils: float comparison and rounding helpers."""
import math
from decimal import Decimal

import numpy as np

nanmean = np.nanmean
nanstd = np.nanstd
nansum = np.nansum
nanmax = np.nanmax
nanmin = np.nanmin
nanargmax = np.nanargmax
nanargmin = np.nanargmin
nanmedian = np.nanmedian


def tolerant_equals(a, b, atol=10e-7, rtol=10e-7, equal_nan=False):
    """|a - b| <= atol + rtol * |b|"""
    if equal_nan and math.isnan(a) and math.isnan(b):
        return True
    return math.fabs(a - b) <= (atol + rtol * math.fabs(b))


def round_if_near_integer(a, epsilon=1e-4):
    """a rounded to the nearest integer if it is within epsilon of it, else a"""
    if abs(a - round(a)) <= epsilon:
        return round(a)
    return a


def number_of_decimal_places(n):
    decimal = Decimal(str(n))
    return -decimal.as_tuple().exponent
