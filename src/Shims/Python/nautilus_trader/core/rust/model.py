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
"""nautilus_trader.core.rust.model: the model enums under this name [RUST-ENUMS] - measured on nautilus_trader 1.231
(corpus files import TimeInForce, TriggerType, AggressorSide, BookType from here): the same classes as
nautilus_trader.model.enums (`is` the same class); the two internal tag types the original also lists are left out"""
from nautilus_trader.model.enums import (AccountType, AggregationSource, AggressorSide, AssetClass,  # noqa: F401
                                         BookAction, BookType, ContingencyType, CurrencyType, InstrumentClass,
                                         InstrumentCloseType, LiquiditySide, MarketStatus, MarketStatusAction,
                                         OmsType, OptionKind, OrderSide, OrderStatus, OrderType, OtoTriggerMode,
                                         PositionAdjustmentType, PositionSide, PriceType, RecordFlag, TimeInForce,
                                         TradingState, TrailingOffsetType, TriggerType)
