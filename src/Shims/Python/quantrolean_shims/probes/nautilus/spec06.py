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
"""black-box probe, part 6: to_dict/from_dict formats, from_raw, timedelta of the calendar units, Data base"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402,F401

import pandas as pd  # noqa: E402,F401
from nautilus_trader.core.data import Data  # noqa: E402,F401
from nautilus_trader.model.data import (Bar, BarSpecification, BarType, DataType, QuoteTick,  # noqa: E402,F401
                                        TradeTick)
from nautilus_trader.model.enums import AggressorSide, BarAggregation, PriceType  # noqa: E402,F401
from nautilus_trader.model.identifiers import InstrumentId, TradeId  # noqa: E402,F401
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402,F401

IID = InstrumentId.from_str("EUR/USD.SIM")
BT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
B = Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"),
        Quantity.from_int(10), 5, 6)
Q = QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4)
T = TradeTick(IID, Price.from_str("1.10005"), Quantity.from_int(5), AggressorSide.BUYER, TradeId("7"), 3, 4)


class MyData(Data):
    def __init__(self, x, ts_event, ts_init):
        self.x = x
        self._ts_event = ts_event
        self._ts_init = ts_init

    @property
    def ts_event(self):
        return self._ts_event

    @property
    def ts_init(self):
        return self._ts_init


class Plain(Data):
    pass


EXPRS = r"""
Bar.to_dict(B)
Bar.from_dict(Bar.to_dict(B))
Bar.from_dict(Bar.to_dict(B)) == B
QuoteTick.to_dict(Q)
QuoteTick.from_dict(QuoteTick.to_dict(Q))
TradeTick.to_dict(T)
TradeTick.from_dict(TradeTick.to_dict(T))
Bar.from_raw
QuoteTick.from_raw(IID, 1100000000, 1100100000, 5, 5, 1000000000, 2000000000, 0, 0, 3, 4)
Bar.fully_qualified_name()
QuoteTick.fully_qualified_name()
B.is_signal()
B.ts_event
B.ts_init
B.volume
B.bar_type
B.open
B == B
B != B
Q == Q
Q != Q
T == T
BT.spec == BT.spec
BT.spec != BT.spec
BarSpecification.from_str("1-WEEK-BID").timedelta
BarSpecification.from_str("1-YEAR-BID").timedelta
BarSpecification.from_str("2-DAY-BID").timedelta
BarSpecification.from_str("100-MILLISECOND-BID").timedelta
BarSpecification.from_str("1-MONTH-BID").get_interval_ns()
BarSpecification.from_str("1-TICK-BID").get_interval_ns()
BarSpecification.from_str("1-VOLUME-BID").is_threshold_aggregated()
BarSpecification.from_str("1-VALUE-BID").is_information_aggregated()
BarSpecification.from_str("1-TICK_RUNS-BID").is_information_aggregated()
BarSpecification.from_str("1-RENKO-BID").is_threshold_aggregated()
BarSpecification.from_timedelta(pd.Timedelta(minutes=7), PriceType.BID)
BarSpecification.from_timedelta(pd.Timedelta(seconds=90), PriceType.BID)
BarSpecification.from_timedelta(pd.Timedelta(days=7), PriceType.BID)
BarSpecification.from_str("1-MINUTE")
BarSpecification.from_str("7-MINUTE-BID")
hash(BT.spec) == hash(BarSpecification.from_str("1-MINUTE-BID"))
BT.id_spec_key()
MyData(1, 2, 3).ts_event
MyData(1, 2, 3).ts_init
Plain()
Plain().ts_event
MyData.fully_qualified_name()
MyData(1, 2, 3).is_signal()
DataType(MyData)
DataType(MyData, metadata={"a": 1}).topic
DataType(MyData) == DataType(MyData)
hash(DataType(MyData)) == hash(DataType(MyData))
DataType(MyData).identifier
"""


def show(expr):
    try:
        v = eval(expr)
        print(f"{expr[:110]} -> {v!r}"[:500])
    except Exception as e:  # noqa: BLE001
        print(f"{expr[:110]} -> !{type(e).__name__}: {e}"[:500])


for line in EXPRS.strip().splitlines():
    show(line)
