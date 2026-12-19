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
"""black-box probe of nautilus_trader value types: prints expression -> repr(result) or the exception"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402

from nautilus_trader.model.data import Bar, BarSpecification, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import (AggregationSource, AggressorSide, BarAggregation, OrderSide,  # noqa: E402
                                         PositionSide, PriceType, TimeInForce, OrderType, OmsType, AccountType)
from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue, TraderId, StrategyId, ClientOrderId, PositionId, TradeId  # noqa: E402
from nautilus_trader.model.objects import Currency, Money, Price, Quantity  # noqa: E402
from nautilus_trader.model.currencies import USD, EUR, USDT, BTC  # noqa: E402

EXPRS = r"""
Price.from_str("1.10000")
str(Price.from_str("1.10000"))
Price.from_str("1.10000").precision
Price(1.123456, 3)
Price(1.1235, 3)
Price(1.1245, 3)
Price.from_int(5)
Price.from_str("1.1") + Price.from_str("0.05")
type(Price.from_str("1.1") + Price.from_str("0.05"))
Price.from_str("1.1") + 1
Price.from_str("1.1") * 2
Price.from_str("1.1") / 2
Price.from_str("1.1") - 0.1
Price.from_str("1.1") > 1.05
Price.from_str("1.1") == Price.from_str("1.10")
Price.from_str("1.1") == 1.1
Price.from_str("1.1") == Decimal("1.1")
float(Price.from_str("1.1"))
Price.from_str("1.1").as_double()
Price.from_str("1.1").as_decimal()
Price.from_str("1.1").raw
hash(Price.from_str("1.1")) == hash(Price.from_str("1.10"))
round(Price.from_str("1.15"), 1)
abs(Price.from_str("-1.5"))
-Price.from_str("1.5")
Quantity.from_int(100)
Quantity.from_str("1.50")
Quantity(1.5, 0)
Quantity(2.5, 0)
Quantity.from_int(100) + 5
Quantity.from_int(100) * Decimal("0.5")
Quantity.from_int(100) - Quantity.from_int(30)
type(Quantity.from_int(100) - Quantity.from_int(30))
Quantity.from_int(10) - Quantity.from_int(30)
Quantity(-1, 0)
Quantity.zero()
Quantity.zero(2)
Quantity.from_int(0).is_zero()
Quantity.from_str("0.001").is_positive()
Money(100, USD)
str(Money(100, USD))
Money(100.123, USD)
Money(100, USD).as_double()
Money(100, USD) + Money(5, USD)
Money(100, USD) + 5
Money(100, USD).currency
Money.from_str("100.50 USD")
Money(-1, USD)
USD
str(USD)
USD.code
USD.precision
BTC.precision
Currency.from_str("JPY")
Currency.from_str("JPY").precision
InstrumentId.from_str("EUR/USD.SIM")
str(InstrumentId.from_str("EUR/USD.SIM"))
InstrumentId.from_str("EUR/USD.SIM").symbol
InstrumentId.from_str("EUR/USD.SIM").venue
InstrumentId.from_str("EUR/USD.SIM").symbol.value
InstrumentId(Symbol("AAPL"), Venue("XNAS"))
InstrumentId.from_str("BTCUSDT-PERP.BINANCE")
InstrumentId.from_str("ES.FUT.CME")
InstrumentId.from_str("AAPL")
InstrumentId.from_str("EUR/USD.SIM") == InstrumentId.from_str("EUR/USD.SIM")
InstrumentId.from_str("EUR/USD.SIM") == "EUR/USD.SIM"
Venue("SIM")
str(Venue("SIM"))
TraderId("BACKTESTER-001")
StrategyId("MyStrategy-001")
StrategyId("MyStrategy")
ClientOrderId("O-1")
PositionId("P-1")
TradeId("1")
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
str(BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL"))
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").spec
str(BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").spec)
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").spec.step
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").spec.aggregation
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").spec.price_type
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").aggregation_source
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").instrument_id
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID")
BarType.from_str("EUR/USD.SIM-100-TICK-LAST-INTERNAL")
BarType.from_str("EUR/USD.SIM-7-MINUTE-BID-INTERNAL")
BarType.from_str("EUR/USD.SIM-1-HOUR-MID-EXTERNAL").spec.timedelta
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").is_internally_aggregated()
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL").is_externally_aggregated()
BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL") == BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL")
BarType(InstrumentId.from_str("EUR/USD.SIM"), BarSpecification(5, BarAggregation.MINUTE, PriceType.MID))
BarSpecification(5, BarAggregation.MINUTE, PriceType.MID)
str(BarSpecification(5, BarAggregation.MINUTE, PriceType.MID))
BarSpecification.from_str("5-MINUTE-MID")
OrderSide.BUY
str(OrderSide.BUY)
OrderSide.BUY.name
OrderSide.BUY.value
int(OrderSide.BUY)
OrderSide(1)
OrderSide["SELL"]
type(OrderSide.BUY)
OrderSide.BUY == 1
list(OrderSide)
list(PositionSide)
list(TimeInForce)
list(OrderType)
list(BarAggregation)
list(PriceType)
list(AggregationSource)
list(AggressorSide)
list(OmsType)
list(AccountType)
"""


def show(expr):
    try:
        v = eval(expr)
        print(f"{expr} -> {v!r}")
    except Exception as e:  # noqa: BLE001
        print(f"{expr} -> !{type(e).__name__}: {e}")


for line in EXPRS.strip().splitlines():
    show(line)
iid = InstrumentId.from_str("EUR/USD.SIM")
q = QuoteTick(iid, Price.from_str("1.10000"), Price.from_str("1.10010"), Quantity.from_int(1000000), Quantity.from_int(1000000), 1, 2)
print("QuoteTick ->", repr(q), "|", q.bid_price, q.ask_price, q.bid_size, q.ask_size, q.ts_event, q.ts_init)
print("QuoteTick.extract_price(MID) ->", repr(q.extract_price(PriceType.MID)), "LAST:", end=" ")
try:
    print(repr(q.extract_price(PriceType.LAST)))
except Exception as e:  # noqa: BLE001
    print("!", type(e).__name__, e)
t = TradeTick(iid, Price.from_str("1.10005"), Quantity.from_int(5), AggressorSide.BUYER, TradeId("7"), 3, 4)
print("TradeTick ->", repr(t), "|", t.price, t.size, t.aggressor_side, t.trade_id, t.ts_event)
bt = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
b = Bar(bt, Price.from_str("1.10000"), Price.from_str("1.10020"), Price.from_str("1.09990"), Price.from_str("1.10010"), Quantity.from_int(10), 5, 6)
print("Bar ->", repr(b), "|", b.open, b.high, b.low, b.close, b.volume, b.ts_event, b.ts_init, b.bar_type, b.is_single_price())
for bad in ["Bar(bt, Price.from_str('1.1'), Price.from_str('1.0'), Price.from_str('1.05'), Price.from_str('1.05'), Quantity.from_int(1), 0, 0)",
            "Bar(bt, Price.from_str('1.1000'), Price.from_str('1.10020'), Price.from_str('1.09990'), Price.from_str('1.10010'), Quantity.from_int(1), 0, 0)"]:
    show(bad)
