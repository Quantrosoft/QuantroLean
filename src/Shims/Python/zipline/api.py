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
"""zipline.api: the functions an algorithm calls; each api method of TradingAlgorithm is added here when
zipline.algorithm is imported (zipline.utils.api_support.api_method)."""
from . import finance  # noqa: F401
from .finance import cancel_policy, commission, execution, slippage
from .finance.asset_restrictions import (RESTRICTION_STATES, HistoricalRestrictions, Restriction,
                                         StaticRestrictions)
from .finance.cancel_policy import EODCancel, NeverCancel
from .finance.slippage import FixedBasisPointsSlippage, FixedSlippage, VolumeShareSlippage
from .utils import events, math_utils
from .utils.events import calendars, date_rules, time_rules

__all__ = [
    "EODCancel",
    "FixedSlippage",
    "FixedBasisPointsSlippage",
    "NeverCancel",
    "VolumeShareSlippage",
    "Restriction",
    "StaticRestrictions",
    "HistoricalRestrictions",
    "RESTRICTION_STATES",
    "cancel_policy",
    "commission",
    "date_rules",
    "events",
    "execution",
    "math_utils",
    "slippage",
    "time_rules",
    "calendars",
]
