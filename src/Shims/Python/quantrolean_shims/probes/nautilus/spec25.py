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
"""black-box probe, part 25: str() versus repr() of every order / position / account event (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.common.component import TestClock  # noqa: E402
from nautilus_trader.common.factories import OrderFactory  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.enums import AccountType, LiquiditySide, OrderSide, OrderType  # noqa: E402
from nautilus_trader.model.events import (AccountState, OrderAccepted, OrderCanceled, OrderCancelRejected,  # noqa: E402
                                          OrderDenied, OrderEmulated, OrderExpired, OrderFilled,
                                          OrderModifyRejected, OrderPendingCancel, OrderPendingUpdate, OrderRejected,
                                          OrderReleased, OrderSubmitted, OrderTriggered, OrderUpdated,
                                          PositionChanged, PositionClosed, PositionOpened)
from nautilus_trader.model.identifiers import (AccountId, PositionId, StrategyId, TradeId, TraderId,  # noqa: E402
                                               VenueOrderId)
from nautilus_trader.model.objects import AccountBalance, MarginBalance, Money, Price, Quantity  # noqa: E402
from nautilus_trader.model.position import Position  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
c = TestClock()
c.set_time(1_700_000_000_123_456_789)
f = OrderFactory(TraderId("T-001"), StrategyId("S-001"), c)
o = f.limit(INST.id, OrderSide.BUY, Quantity.from_int(5000), Price(1.1, 5))
h = (o.trader_id, o.strategy_id, o.instrument_id, o.client_order_id)
A = AccountId("SIM-001")
V = VenueOrderId("V-1")
evs = [o.init_event,
       OrderDenied(*h, "no", UUID4(), 3),
       OrderEmulated(*h, UUID4(), 3),
       OrderReleased(*h, Price(1.1, 5), UUID4(), 3),
       OrderSubmitted(*h, A, UUID4(), 3, 4),
       OrderAccepted(*h, V, A, UUID4(), 3, 4),
       OrderRejected(*h, A, "bad", UUID4(), 3, 4),
       OrderCanceled(*h, V, A, UUID4(), 3, 4),
       OrderExpired(*h, V, A, UUID4(), 3, 4),
       OrderTriggered(*h, V, A, UUID4(), 3, 4),
       OrderPendingUpdate(*h, V, A, UUID4(), 3, 4),
       OrderPendingCancel(*h, V, A, UUID4(), 3, 4),
       OrderModifyRejected(*h, V, A, "mr", UUID4(), 3, 4),
       OrderCancelRejected(*h, V, A, "cr", UUID4(), 3, 4),
       OrderUpdated(*h, V, A, Quantity.from_int(6000), Price(1.2, 5), None, UUID4(), 3, 4),
       ]
fill = OrderFilled(*h, V, A, TradeId("E-1"), PositionId("P-1"), OrderSide.BUY, OrderType.LIMIT,
                   Quantity.from_int(2000), Price(1.1, 5), USD, Money(0.04, USD), LiquiditySide.MAKER, UUID4(), 9, 10)
evs.append(fill)
pos = Position(INST, fill)
evs.append(PositionOpened.create(pos, fill, UUID4(), 11))
fill2 = OrderFilled(*h, V, A, TradeId("E-2"), PositionId("P-1"), OrderSide.SELL, OrderType.LIMIT,
                    Quantity.from_int(1000), Price(1.105, 5), USD, Money(0.02, USD), LiquiditySide.MAKER, UUID4(), 12,
                    13)
pos.apply(fill2)
evs.append(PositionChanged.create(pos, fill2, UUID4(), 14))
fill3 = OrderFilled(*h, V, A, TradeId("E-3"), PositionId("P-1"), OrderSide.SELL, OrderType.LIMIT,
                    Quantity.from_int(1000), Price(1.11, 5), USD, Money(0.02, USD), LiquiditySide.MAKER, UUID4(), 15,
                    16)
pos.apply(fill3)
evs.append(PositionClosed.create(pos, fill3, UUID4(), 17))
evs.append(AccountState(A, AccountType.MARGIN, USD, False,
                        [AccountBalance(Money(10000, USD), Money(30, USD), Money(9970, USD))],
                        [MarginBalance(Money(0, USD), Money(30, USD), INST.id)], {}, UUID4(), 18, 19))
for e in evs:
    print("STR ", str(e))
    print("REPR", repr(e))
    d = type(e).to_dict(e)
    print("DICT", d)
print("pos", repr(pos), pos.to_dict())
