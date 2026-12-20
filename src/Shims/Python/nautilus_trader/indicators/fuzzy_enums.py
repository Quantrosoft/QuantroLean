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
"""nautilus_trader.indicators.fuzzy_enums: the classes of a fuzzy candle (names and values as in 1.231.0; flags like
the original's, [ENUM-FLAG] in core/_flags.py)."""
from ..core._flags import NautFlag, all_members


class CandleDirection(NautFlag):
    DIRECTION_BEAR = -1
    DIRECTION_NONE = 0
    DIRECTION_BULL = 1


class CandleSize(NautFlag):
    SIZE_NONE = 0
    SIZE_VERY_SMALL = 1
    SIZE_SMALL = 2
    SIZE_MEDIUM = 3
    SIZE_LARGE = 4
    SIZE_VERY_LARGE = 5
    SIZE_EXTREMELY_LARGE = 6


class CandleBodySize(NautFlag):
    BODY_NONE = 0
    BODY_SMALL = 1
    BODY_MEDIUM = 2
    BODY_LARGE = 3
    BODY_TREND = 4


class CandleWickSize(NautFlag):
    WICK_NONE = 0
    WICK_SMALL = 1
    WICK_MEDIUM = 2
    WICK_LARGE = 3


all_members(globals())   # [ENUM-FLAG]
del NautFlag, all_members   # not names of the original module
