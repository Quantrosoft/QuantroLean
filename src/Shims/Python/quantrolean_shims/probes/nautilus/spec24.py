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
"""black-box probe, part 24: bracket variants, create_list, factory errors, every order type's repr / info /
to_dict / init event outside an engine (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.common.component import TestClock  # noqa: E402
from nautilus_trader.common.factories import OrderFactory  # noqa: E402
from nautilus_trader.model.enums import (OrderSide, OrderType, TimeInForce, TrailingOffsetType,  # noqa: E402
                                         TriggerType)
from nautilus_trader.model.identifiers import StrategyId, TraderId  # noqa: E402
from nautilus_trader.model.objects import Price, Quantity  # noqa: E402
from nautilus_trader.model.orders import OrderUnpacker  # noqa: E402
from nautilus_trader.model.events import OrderInitialized  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

I = TestInstrumentProvider.default_fx_ccy("EUR/USD").id
c = TestClock()
c.set_time(1_700_000_000_123_456_789)
f = OrderFactory(TraderId("T-001"), StrategyId("S-001"), c)


def show(o):
    print(repr(o), o.emulation_trigger, o.is_post_only, o.is_reduce_only, o.time_in_force)
    d = o.to_dict()
    d.pop("init_id", None)
    print("  dict", d)
    ie = OrderInitialized.to_dict(o.init_event)
    ie.pop("event_id", None)
    print("  init", ie)
    back = OrderUnpacker.unpack(OrderInitialized.to_dict(o.init_event))
    print("  back", repr(back))


b = f.bracket(I, OrderSide.SELL, Quantity.from_int(1000), entry_tags=["X"], sl_tags=["Y"], tp_tags=["Z"],
              sl_trigger_price=Price(1.2, 5), tp_price=Price(1.0, 5), emulation_trigger=TriggerType.BID_ASK)
for o in b.orders:
    show(o)
b = f.bracket(I, OrderSide.BUY, Quantity.from_int(1000), entry_order_type=OrderType.STOP_LIMIT,
              entry_price=Price(1.1, 5), entry_trigger_price=Price(1.09, 5), sl_trigger_price=Price(1.0, 5),
              tp_order_type=OrderType.MARKET_IF_TOUCHED, tp_trigger_price=Price(1.2, 5), contingency_type=3)
for o in b.orders:
    show(o)
for kw in ({"tp_price": Price(1.2, 5)}, {"sl_trigger_price": Price(1.0, 5)}):
    try:
        f.bracket(I, OrderSide.BUY, Quantity.from_int(1000), **kw)
    except Exception as e:  # noqa: BLE001
        print("bracket err", type(e).__name__, e)
b = f.bracket(I, OrderSide.BUY, Quantity.from_int(1000), sl_order_type=OrderType.TRAILING_STOP_MARKET,
              sl_trailing_offset=Decimal("0.001"), tp_price=Price(1.2, 5))
for o in b.orders:
    show(o)
lst = f.create_list([f.market(I, OrderSide.BUY, Quantity.from_int(1)), f.market(I, OrderSide.SELL,
                                                                                 Quantity.from_int(2))])
print(repr(lst), [o.order_list_id for o in lst.orders], lst.is_bracket())
for bad in (lambda: f.create_list([]),
            lambda: f.limit(I, OrderSide.BUY, Quantity.from_int(1), Price(1.1, 5), time_in_force=TimeInForce.GTD),
            lambda: f.market(I, OrderSide.BUY, Quantity.from_int(0)),
            lambda: f.market(I, OrderSide.BUY, Quantity.from_int(1), time_in_force=TimeInForce.GTD),
            lambda: f.limit(I, OrderSide.BUY, Quantity.from_int(1), None)):
    try:
        bad()
    except Exception as e:  # noqa: BLE001
        print("err", type(e).__name__, e)
show(f.stop_limit(I, OrderSide.BUY, Quantity.from_int(3), Price(1.2, 5), Price(1.19, 5),
                  trigger_type=TriggerType.LAST_PRICE, time_in_force=TimeInForce.GTD, expire_time=c.utc_now(),
                  post_only=True, display_qty=Quantity.from_int(1), tags=["T"]))
show(f.limit_if_touched(I, OrderSide.SELL, Quantity.from_int(3), Price(1.2, 5), Price(1.21, 5)))
show(f.market_if_touched(I, OrderSide.SELL, Quantity.from_int(3), Price(1.2, 5), time_in_force=TimeInForce.DAY))
show(f.market_to_limit(I, OrderSide.SELL, Quantity.from_int(3), time_in_force=TimeInForce.IOC))
show(f.trailing_stop_market(I, OrderSide.SELL, Quantity.from_int(3), Decimal("10"),
                            trailing_offset_type=TrailingOffsetType.BASIS_POINTS,
                            activation_price=Price(1.3, 5), trigger_price=Price(1.25, 5)))
show(f.trailing_stop_limit(I, OrderSide.BUY, Quantity.from_int(3), Decimal("0.0005"), Decimal("0.001"),
                           price=Price(1.1, 5), trigger_price=Price(1.09, 5)))
show(f.market(I, OrderSide.BUY, Quantity.from_int(3), time_in_force=TimeInForce.FOK, reduce_only=True,
              quote_quantity=True))
o = f.limit(I, OrderSide.BUY, Quantity.from_int(7), Price(1.1, 5))
print("flags", o.is_buy, o.is_sell, o.is_passive, o.is_aggressive, o.is_open, o.is_closed, o.is_inflight,
      o.is_active_local, o.is_emulated, o.is_contingency, o.is_parent_order, o.is_child_order, o.is_primary,
      o.is_spawned, o.has_price, o.has_trigger_price, o.symbol, o.venue, o.signed_decimal_qty(),
      o.side_string(), o.type_string(), o.tif_string(), o.status_string(), o.event_count, o.events, o.last_event,
      o.venue_order_ids, o.trade_ids, o.commissions(), o.expire_time, o.would_reduce_only(3, Quantity.from_int(10)))
