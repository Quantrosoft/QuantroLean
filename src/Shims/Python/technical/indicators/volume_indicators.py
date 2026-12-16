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
"""Volume indicators of `technical.indicators`."""
from __future__ import annotations

from technical._ops import rolling


def chaikin_money_flow(dataframe, period=21):
    """Chaikin money flow: rolling sum of (money-flow multiplier x volume) over rolling sum of volume; a bar with
    high == low has no multiplier (NaN), so windows over it are NaN, as in the library"""
    h, l_, c, v = dataframe["high"], dataframe["low"], dataframe["close"], dataframe["volume"]
    multiplier = ((c - l_) - (h - c)) / (h - l_)
    return rolling(multiplier * v, period, "sum") / rolling(v, period, "sum")


cmf = chaikin_money_flow
