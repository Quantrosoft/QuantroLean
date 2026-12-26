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
"""QuantroLean's TA-Lib shim: the `talib` module a trading strategy imports (no TA-Lib library, no TA-Lib code).
Function form: `talib.RSI(close, timeperiod=14)`. The abstract form is `talib.abstract`.

Lean's indicators compute what they compute the way TA-Lib does (talib._lean); the rest is own code written from
TA-Lib's published algorithms, step by step in double precision where TA-Lib's running sums decide the result
(talib._exact: window statistics, extremes, CCI / MFI / ULTOSC; talib._hilbert: the Hilbert-transform cycle functions
and MAMA; talib._candles), and plain numpy for the rest (talib._core). Measured against TA-Lib 0.6.7 over 1050 cases
(plain, tiny-priced, huge-volume, flat and gapped series, default and short periods): equal except where a gap (NaN)
sits inside the input of AD, ADOSC, OBV, SAREXT, AROON, STOCHF, WILLR, WMA and two patterns, and STOCHRSI on a flat
stretch (TA-Lib's rounding noise). The module functions of talib.abstract keep their last full input set and
reuse it on a call without inputs, as TA-Lib's do (talib.abstract)."""
from __future__ import annotations

from enum import IntEnum

from . import _api

__version__ = "0.6.0-quantrolean"
__ta_version__ = __version__


class MA_Type(IntEnum):
    SMA = 0
    EMA = 1
    WMA = 2
    DEMA = 3
    TEMA = 4
    TRIMA = 5
    KAMA = 6
    MAMA = 7
    T3 = 8


for _name in list(_api.FUNCS) + _api.MISSING:
    globals()[_name] = _api.function_form(_name)

__TA_FUNCTION_NAMES__ = sorted(list(_api.FUNCS) + _api.MISSING)


def get_functions():
    return list(__TA_FUNCTION_NAMES__)


def get_function_groups():
    return {k: list(v) for k, v in _api.GROUPS.items()}


def set_unstable_period(name, period):
    """accepted and ignored: the shim has no unstable-period setting"""


def get_unstable_period(name):
    return 0


def set_compatibility(value):
    """accepted and ignored: the shim computes the default (classic) compatibility"""


def get_compatibility():
    return 0


def __getattr__(name):
    from quantrolean_shims import slips     # [AUTHOR-SLIPS]
    return slips.function("talib", slips.TALIB, name)
