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
"""vectorbtpro.portfolio.enums: the names of vectorbt's enums with the values PRO adds"""
from vectorbt.portfolio.enums import *  # noqa: F401,F403
from vectorbt.portfolio.enums import _enum

SizeType = _enum("SizeType", ["Amount", "Value", "Percent", "Percent100", "ValuePercent", "ValuePercent100", "TargetAmount", "TargetValue", "TargetPercent",
                              "TargetPercent100"])
DeltaFormat = _enum("DeltaFormat", ["Absolute", "Percent", "Percent100", "Target"])
TimeDeltaFormat = _enum("TimeDeltaFormat", ["Rows", "Index"])
LeverageMode = _enum("LeverageMode", ["Lazy", "Eager"])
PriceType = _enum("PriceType", ["Open", "Close", "NextOpen", "NextClose"])._replace(Open=-1, Close=-2, NextOpen=-3, NextClose=-4)
PriceAreaVioMode = _enum("PriceAreaVioMode", ["Ignore", "Cap", "Error"])
StopExitPrice = _enum("StopExitPrice", ["Stop", "HardStop", "Close"])._replace(Stop=0, HardStop=0, Close=3)
OrderType = _enum("OrderType", ["Market", "Limit"])
StopType = _enum("StopType", ["SL", "TSL", "TTP", "TP", "TD", "DT"])


def __getattr__(name):
    """the names of the types for annotations: SizeTypeT, DirectionT"""
    if name.endswith("T") and name[:-1] in globals():
        return type(globals()[name[:-1]])
    raise AttributeError(name)
