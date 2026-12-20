# MIT License
#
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
"""black-box probe, part 78: Order.apply of each event kind to an INITIALIZED order, partial fills, OrderTriggered per
order type and status (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.common.component import TestClock  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.enums import LiquiditySide, OrderSide, OrderType  # noqa: E402
from nautilus_trader.model.events import (OrderAccepted, OrderCanceled, OrderDenied, OrderExpired,  # noqa: E402
                                          OrderFilled, OrderRejected, OrderSubmitted, OrderTriggered)
from nautilus_trader.model.identifiers import (AccountId, PositionId, StrategyId, TradeId, TraderId,  # noqa: E402
                                               VenueOrderId)
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.common.factories import OrderFactory  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

ES = TestInstrumentProvider.es_future(2025, 3)
TID, SID, AID = TraderId("TRADER-001"), StrategyId("S-001"), AccountId("GLBX-001")
f = OrderFactory(TID, SID, TestClock())


def mk():
    return f.market(ES.id, OrderSide.SELL, Quantity.from_int(1))


def ev(kind, o):
    ids = (TID, SID, ES.id, o.client_order_id)
    vid = VenueOrderId("V-1")
    if kind == "filled":
        return OrderFilled(*ids, vid, AID, TradeId("T-1"), PositionId("P-1"), OrderSide.SELL, OrderType.MARKET,
                           Quantity.from_int(1), Price.from_str("5000.00"), USD, Money(0, USD), LiquiditySide.TAKER,
                           UUID4(), 1, 1)
    if kind == "accepted":
        return OrderAccepted(*ids, vid, AID, UUID4(), 1, 1)
    if kind == "canceled":
        return OrderCanceled(*ids, vid, AID, UUID4(), 1, 1)
    if kind == "expired":
        return OrderExpired(*ids, vid, AID, UUID4(), 1, 1)
    if kind == "triggered":
        return OrderTriggered(*ids, vid, AID, UUID4(), 1, 1)
    if kind == "rejected":
        return OrderRejected(*ids, AID, "r", UUID4(), 1, 1)
    if kind == "denied":
        return OrderDenied(*ids, "d", UUID4(), 1, 1)
    return OrderSubmitted(*ids, AID, UUID4(), 1, 1)


for kind in ("filled", "accepted", "canceled", "expired", "triggered", "rejected", "submitted"):
    o = mk()
    try:
        o.apply(ev(kind, o))
        print(kind, "->", o.status.name, o.filled_qty, len(o.events))
    except Exception as ex:  # noqa: BLE001
        print(kind, "!", type(ex).__name__, ex, "| status", o.status.name, len(o.events))
o = f.limit(ES.id, OrderSide.SELL, Quantity.from_int(2), Price.from_str("5000.00"))
try:
    o.apply(ev("filled", o))
    print("partial ->", o.status.name)
except Exception as ex:  # noqa: BLE001
    print("partial !", type(ex).__name__, ex, o.status.name)
for maker in ("stop_limit", "limit_if_touched", "stop_market", "market_if_touched", "limit"):
    if maker in ("stop_limit", "limit_if_touched"):
        o = getattr(f, maker)(ES.id, OrderSide.SELL, Quantity.from_int(1), Price.from_str("4990.00"),
                              Price.from_str("4995.00"))
    elif maker == "limit":
        o = f.limit(ES.id, OrderSide.SELL, Quantity.from_int(1), Price.from_str("4990.00"))
    else:
        o = getattr(f, maker)(ES.id, OrderSide.SELL, Quantity.from_int(1), Price.from_str("4995.00"))
    for first in (None, "submitted", "accepted"):
        try:
            if first == "accepted":
                o2 = o
                o2.apply(ev("submitted", o2))
                o2.apply(ev("accepted", o2))
            elif first == "submitted":
                o2 = o
                o2.apply(ev("submitted", o2))
            else:
                o2 = o
            o2.apply(ev("triggered", o2))
            print("trigger", maker, first, "->", o2.status.name)
        except Exception as ex:  # noqa: BLE001
            print("trigger", maker, first, "!", type(ex).__name__, ex)
        o = getattr(f, maker)(ES.id, OrderSide.SELL, Quantity.from_int(1), Price.from_str("4990.00"),
                              Price.from_str("4995.00")) if maker in ("stop_limit", "limit_if_touched") else (
            f.limit(ES.id, OrderSide.SELL, Quantity.from_int(1), Price.from_str("4990.00")) if maker == "limit" else
            getattr(f, maker)(ES.id, OrderSide.SELL, Quantity.from_int(1), Price.from_str("4995.00")))
