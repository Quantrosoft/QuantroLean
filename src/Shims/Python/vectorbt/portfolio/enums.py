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
"""Named values of portfolio arguments (vbt.portfolio.enums): SizeType.Percent == 2 and so on"""
from collections import namedtuple


def _enum(name, fields):
    return namedtuple(name, fields)(*range(len(fields)))


SizeType = _enum("SizeType", ["Amount", "Value", "Percent", "TargetAmount", "TargetValue", "TargetPercent"])
Direction = _enum("Direction", ["LongOnly", "ShortOnly", "Both"])
InitCashMode = _enum("InitCashMode", ["Auto", "AutoAlign"])
CallSeqType = _enum("CallSeqType", ["Default", "Reversed", "Random", "Auto"])
ConflictMode = _enum("ConflictMode", ["Ignore", "Entry", "Exit", "Adjacent", "Opposite"])
DirectionConflictMode = _enum("DirectionConflictMode", ["Ignore", "Long", "Short", "Adjacent", "Opposite"])
OppositeEntryMode = _enum("OppositeEntryMode", ["Ignore", "Close", "CloseReduce", "Reverse", "ReverseReduce"])
StopEntryPrice = _enum("StopEntryPrice", ["ValPrice", "Price", "FillPrice", "Close"])
StopExitPrice = _enum("StopExitPrice", ["StopLimit", "StopMarket", "Price", "Close"])
StopExitMode = _enum("StopExitMode", ["Close", "CloseReduce", "Reverse", "ReverseReduce"])
StopUpdateMode = _enum("StopUpdateMode", ["Keep", "Override", "OverrideNaN"])
AccumulationMode = _enum("AccumulationMode", ["Disabled", "Both", "AddOnly", "RemoveOnly"])
OrderSide = _enum("OrderSide", ["Buy", "Sell"])
OrderStatus = _enum("OrderStatus", ["Filled", "Ignored", "Rejected"])
OrderStatusInfo = _enum("OrderStatusInfo", ["SizeNaN", "PriceNaN", "ValPriceNaN", "ValueNaN", "ValueZeroNeg", "SizeZero", "NoCashShort", "NoCashLong",
                                            "NoOpenPosition", "MaxSizeExceeded", "RandomEvent", "CantCoverFees", "MinSizeNotReached", "PartialFill"])
TradeDirection = _enum("TradeDirection", ["Long", "Short"])
TradeStatus = _enum("TradeStatus", ["Open", "Closed"])
NoOrder = None


class RejectedOrderError(Exception):
    """an order with raise_reject=True that could not be filled"""
