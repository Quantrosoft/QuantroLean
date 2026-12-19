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
"""black-box probe, part 22: OrderFactory outside an engine - bracket event reprs, ids, order list repr, event
equality/hash, Order.apply errors, Position built from fills directly (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.common.component import TestClock  # noqa: E402
from nautilus_trader.common.factories import OrderFactory  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.enums import LiquiditySide, OrderSide, OrderType, TimeInForce  # noqa: E402
from nautilus_trader.model.events import OrderAccepted, OrderFilled, OrderSubmitted  # noqa: E402
from nautilus_trader.model.identifiers import (AccountId, PositionId, StrategyId, TradeId, TraderId,  # noqa: E402
                                               VenueOrderId)
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.model.position import Position  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
clock = TestClock()
clock.set_time(1_700_000_000_123_456_789)
f = OrderFactory(TraderId("T-001"), StrategyId("S-001"), clock)
bl = f.bracket(INST.id, OrderSide.BUY, Quantity.from_int(10000), entry_order_type=OrderType.LIMIT,
               entry_price=Price(1.1, 5), sl_trigger_price=Price(1.09, 5), tp_price=Price(1.12, 5),
               time_in_force=TimeInForce.GTD, expire_time=clock.utc_now())
print("list repr", repr(bl))
print("list str", str(bl))
print("list attrs", bl.id, bl.first, bl.instrument_id, bl.strategy_id, bl.ts_init, bl.is_bracket(), len(bl.orders))
for o in bl.orders:
    print("order", repr(o))
    print("init", repr(o.init_event))
o = f.market(INST.id, OrderSide.SELL, Quantity.from_int(5000), tags=["A", "B"])
print("market tags", repr(o), repr(o.init_event))
print("ids", f.get_client_order_id_count(), f.get_order_list_id_count(), f.generate_client_order_id(),
      f.generate_order_list_id())
f.set_client_order_id_count(100)
print("after set", f.market(INST.id, OrderSide.SELL, Quantity.from_int(5000)).client_order_id)
f.reset()
print("after reset", f.market(INST.id, OrderSide.SELL, Quantity.from_int(5000)).client_order_id)
f2 = OrderFactory(TraderId("T-001"), StrategyId("S-001"), clock, use_hyphens_in_client_order_ids=False)
print("no hyphens", f2.market(INST.id, OrderSide.SELL, Quantity.from_int(5000)).client_order_id)
o = f.limit(INST.id, OrderSide.BUY, Quantity.from_int(5000), Price(1.1, 5))
sub = OrderSubmitted(o.trader_id, o.strategy_id, o.instrument_id, o.client_order_id, AccountId("SIM-001"), UUID4(),
                     5, 6)
o.apply(sub)
acc = OrderAccepted(o.trader_id, o.strategy_id, o.instrument_id, o.client_order_id, VenueOrderId("V-1"),
                    AccountId("SIM-001"), UUID4(), 7, 8)
o.apply(acc)
fill = OrderFilled(o.trader_id, o.strategy_id, o.instrument_id, o.client_order_id, VenueOrderId("V-1"),
                   AccountId("SIM-001"), TradeId("E-1"), PositionId("P-1"), OrderSide.BUY, OrderType.LIMIT,
                   Quantity.from_int(2000), Price(1.1, 5), INST.quote_currency, Money(0.04, INST.quote_currency),
                   LiquiditySide.MAKER, UUID4(), 9, 10)
print("fill repr", repr(fill))
print("fill eq/hash", fill == fill, type(hash(fill)).__name__)
o.apply(fill)
print("partial", repr(o), o.filled_qty, o.leaves_qty, o.avg_px, o.status_string())
try:
    o.apply(acc)
except Exception as e:  # noqa: BLE001
    print("apply accepted again", type(e).__name__, e)
try:
    o.apply(fill)
except Exception as e:  # noqa: BLE001
    print("apply dup fill", type(e).__name__, e)
pos = Position(INST, fill)
print("pos", repr(pos), pos.id, pos.side, pos.quantity, pos.avg_px_open, pos.realized_pnl, pos.commissions(),
      pos.event_count, pos.ts_opened, pos.strategy_id, pos.opening_order_id, pos.entry)
fill2 = OrderFilled(o.trader_id, o.strategy_id, o.instrument_id, o.client_order_id, VenueOrderId("V-1"),
                    AccountId("SIM-001"), TradeId("E-2"), PositionId("P-1"), OrderSide.SELL, OrderType.LIMIT,
                    Quantity.from_int(3000), Price(1.105, 5), INST.quote_currency, Money(0.07, INST.quote_currency),
                    LiquiditySide.MAKER, UUID4(), 11, 12)
pos.apply(fill2)
print("pos flip", repr(pos), pos.side, pos.quantity, pos.avg_px_open, pos.avg_px_close, pos.realized_pnl,
      pos.commissions(), pos.event_count, pos.realized_return, pos.peak_qty, pos.is_closed, pos.ts_closed,
      pos.duration_ns, pos.closing_order_id)
print("decimal", Decimal("1.5"))
