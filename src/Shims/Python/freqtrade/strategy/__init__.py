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
"""`from freqtrade.strategy import ...` - the names freqtrade strategies import."""
from freqtrade.enums import CandleType, ExitCheckTuple, ExitType, RunMode, SignalDirection  # noqa: F401
from freqtrade.exchange import (timeframe_to_minutes, timeframe_to_msecs, timeframe_to_next_date,  # noqa: F401
                                timeframe_to_prev_date, timeframe_to_seconds)
from freqtrade.persistence import Order, PairLocks, Trade  # noqa: F401
from freqtrade.strategy.informative_decorator import informative  # noqa: F401
from freqtrade.strategy.interface import IStrategy, SellCheckTuple, SellType  # noqa: F401
from freqtrade.strategy.parameters import (BaseParameter, BooleanParameter, CategoricalParameter,  # noqa: F401
                                           DecimalParameter, IntParameter, NumericParameter, RealParameter)
from freqtrade.strategy.strategy_helper import (merge_informative_pair, stoploss_from_absolute,  # noqa: F401
                                                stoploss_from_open)
from freqtrade.vendor.qtpylib import indicators as qtpylib  # noqa: F401

AnnotationType = dict
