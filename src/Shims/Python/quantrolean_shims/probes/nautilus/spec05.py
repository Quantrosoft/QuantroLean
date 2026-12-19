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
"""black-box probe, part 5: data objects - public members and behaviour of BarSpecification, BarType, Bar, QuoteTick,
TradeTick, DataType"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402,F401

import pandas as pd  # noqa: E402,F401
from nautilus_trader.model.data import (Bar, BarSpecification, BarType, DataType, QuoteTick,  # noqa: E402,F401
                                        TradeTick)
from nautilus_trader.model.enums import (AggregationSource, AggressorSide, BarAggregation,  # noqa: E402,F401
                                         PriceType)
from nautilus_trader.model.identifiers import InstrumentId, TradeId  # noqa: E402,F401
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402,F401

for cls in (BarSpecification, BarType, Bar, QuoteTick, TradeTick, DataType):
    print(cls.__name__, "members:", ", ".join(n for n in dir(cls) if not n.startswith("_")))

IID = InstrumentId.from_str("EUR/USD.SIM")
BT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
EXPRS = r"""
str(BT)
repr(BT)
BT.instrument_id
BT.spec
BT.aggregation_source
str(BT.spec)
repr(BT.spec)
BT.spec.step
BT.spec.aggregation
type(BT.spec.aggregation).__name__
BT.spec.price_type
BT.spec.timedelta
BT == BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
hash(BT) == hash(BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL"))
BT == "EUR/USD.SIM-1-MINUTE-BID-EXTERNAL"
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID")
BarType.from_str("EUR/USD.SIM-1-MIN-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-1-minute-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-1-MINUTE-bid-EXTERNAL")
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-external")
BarType.from_str("BTC/USDT.BINANCE-1h-LAST-EXTERNAL")
BarType.from_str("BTCUSDT-PERP.BINANCE-1-HOUR-LAST-EXTERNAL")
BarType.from_str("BTCUSDT-PERP.BINANCE-1-HOUR-LAST-EXTERNAL").instrument_id
BarType.from_str("ES.FUT.CME-1-DAY-LAST-EXTERNAL").instrument_id
BarType.from_str("EUR/USD.SIM-0-MINUTE-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-60-MINUTE-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-90-MINUTE-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-24-HOUR-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-5-HOUR-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-2-DAY-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-1-WEEK-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-1-MONTH-BID-EXTERNAL")
BarType.from_str("EUR/USD.SIM-100-TICK-LAST-INTERNAL")
BarType.from_str("EUR/USD.SIM-1000-VOLUME-LAST-INTERNAL")
BarType.from_str("EUR/USD.SIM-1-SECOND-MID-INTERNAL").spec.timedelta
BarType.from_str("EUR/USD.SIM-100-TICK-LAST-INTERNAL").spec.timedelta
BarType.from_str("EUR/USD.SIM-1-MONTH-BID-EXTERNAL").spec.timedelta
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL@1-SECOND-EXTERNAL")
BarType.from_str("EUR/USD.SIM-5-MINUTE-BID-INTERNAL@1-MINUTE-EXTERNAL").composite()
BarType.from_str("EUR/USD.SIM-5-MINUTE-BID-INTERNAL@1-MINUTE-EXTERNAL").standard()
BarType.from_str("EUR/USD.SIM-5-MINUTE-BID-INTERNAL@1-MINUTE-EXTERNAL").is_composite()
BT.is_standard()
BT.is_externally_aggregated()
BT.is_internally_aggregated()
BarType(IID, BarSpecification(5, BarAggregation.MINUTE, PriceType.MID))
BarType(IID, BarSpecification(5, BarAggregation.MINUTE, PriceType.MID), AggregationSource.INTERNAL)
BarType.new_composite
BarSpecification.from_str("5-MINUTE-MID")
BarSpecification(5, BarAggregation.MINUTE, PriceType.MID) == BarSpecification.from_str("5-MINUTE-MID")
BarSpecification(5, 12, 3)
BarSpecification(0, BarAggregation.MINUTE, PriceType.MID)
BarSpecification.from_timedelta(pd.Timedelta(minutes=5), PriceType.BID)
BarSpecification.from_timedelta(pd.Timedelta(hours=1), PriceType.BID)
BarSpecification.from_timedelta(pd.Timedelta(days=1), PriceType.BID)
BarSpecification(5, BarAggregation.MINUTE, PriceType.MID).is_time_aggregated()
BarSpecification(5, BarAggregation.TICK, PriceType.MID).is_time_aggregated()
BarSpecification(5, BarAggregation.TICK, PriceType.MID).is_threshold_aggregated()
BarSpecification(5, BarAggregation.MINUTE, PriceType.MID).get_interval_ns()
BarSpecification.check_time_aggregated(BarAggregation.MINUTE)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.09990"), Price.from_str("1.09980"), Price.from_str("1.09990"), Quantity.from_int(10), 5, 6)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.10010"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10030"), Quantity.from_int(10), 5, 6)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.09980"), Quantity.from_int(10), 5, 6)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6, is_revision=True).is_revision
Bar(BT, Price.from_str("1.1"), Price.from_str("1.1"), Price.from_str("1.1"), Price.from_str("1.1"), Quantity.from_int(10), 5, 6).is_single_price()
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6).to_dict()
Bar.from_dict(Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6).to_dict())
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6) == Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6)
Bar(BT, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6).instrument_id
Bar(bar_type=BT, open=Price.from_str("1.1"), high=Price.from_str("1.2"), low=Price.from_str("1.0"), close=Price.from_str("1.1"), volume=Quantity.from_int(1), ts_event=1, ts_init=2)
Bar(BT, 1.1, 1.2, 1.0, 1.1, 1, 1, 2)
QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4).to_dict()
QuoteTick(instrument_id=IID, bid_price=Price.from_str("1.10000"), ask_price=Price.from_str("1.10010"), bid_size=Quantity.from_int(1), ask_size=Quantity.from_int(2), ts_event=3, ts_init=4)
QuoteTick(IID, Price.from_str("1.10020"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4)
QuoteTick(IID, Price.from_str("1.1000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4)
QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4).extract_price(PriceType.ASK)
QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4).extract_size(PriceType.MID)
QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10011"), Quantity.from_int(1), Quantity.from_int(2), 3, 4).extract_price(PriceType.MID)
QuoteTick(IID, Price.from_str("1.1"), Price.from_str("1.2"), Quantity.from_int(1), Quantity.from_int(2), 3, 4).extract_price(PriceType.MID)
QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4) == QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4)
str(QuoteTick(IID, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1), Quantity.from_int(2), 3, 4))
TradeTick(IID, Price.from_str("1.10005"), Quantity.from_int(5), AggressorSide.BUYER, TradeId("7"), 3, 4).to_dict()
str(TradeTick(IID, Price.from_str("1.10005"), Quantity.from_int(5), AggressorSide.BUYER, TradeId("7"), 3, 4))
TradeTick(IID, Price.from_str("1.10005"), Quantity.from_int(5), AggressorSide.BUYER, TradeId("7"), 3, 4).aggressor_side
TradeTick(IID, Price.from_str("1.10005"), Quantity.from_int(0), AggressorSide.BUYER, TradeId("7"), 3, 4)
DataType(QuoteTick)
DataType(QuoteTick, {"instrument_id": IID})
DataType(QuoteTick, {"instrument_id": IID}).topic
DataType(QuoteTick).type
"""


def show(expr):
    try:
        v = eval(expr)
        print(f"{expr[:110]} -> {v!r}"[:420])
    except Exception as e:  # noqa: BLE001
        print(f"{expr[:110]} -> !{type(e).__name__}: {e}"[:420])


for line in EXPRS.strip().splitlines():
    show(line)
