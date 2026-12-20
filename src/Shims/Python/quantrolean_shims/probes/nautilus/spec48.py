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
"""black-box probe, part 48: quote-quantity orders one per engine (cash account, BTCUSDT, L1 quotes): which price
converts the quote amount into the base quantity for each order type, and when (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, TrailingOffsetType, TriggerType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
INST = TestInstrumentProvider.btcusdt_binance()
Q = Quantity.from_str("100.000000")
B1 = Quantity.from_str("0.001000")
BUY, SELL = OrderSide.BUY, OrderSide.SELL


def px(s):
    return Price.from_str(s)


SCEN = [
    ("mit sell gap", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.market_if_touched(INST.id, SELL, Q, px("95250.00"), quote_quantity=True)]),
    ("mit sell touch", [("95000", "95010"), ("95250", "95260")],
     lambda f: [f.market_if_touched(INST.id, SELL, Q, px("95250.00"), quote_quantity=True)]),
    ("mit sell after limit fill", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.limit(INST.id, SELL, Quantity.from_str("300.000000"), px("95250.00"), quote_quantity=True),
                f.market_if_touched(INST.id, SELL, Q, px("95250.00"), quote_quantity=True)]),
    ("mit buy gap", [("95000", "95010"), ("93000", "93010")],
     lambda f: [f.market_if_touched(INST.id, BUY, Q, px("94000.00"), quote_quantity=True)]),
    ("stop sell gap", [("95000", "95010"), ("94800", "94810")],
     lambda f: [f.stop_market(INST.id, SELL, Q, px("94900.00"), quote_quantity=True)]),
    ("stop buy gap", [("95000", "95010"), ("96000", "96010")],
     lambda f: [f.stop_market(INST.id, BUY, Q, px("95500.00"), quote_quantity=True)]),
    ("stop sell after limit fill", [("95000", "95010"), ("94800", "94810")],
     lambda f: [f.limit(INST.id, BUY, Quantity.from_str("500.000000"), px("94900.00"), quote_quantity=True),
                f.stop_market(INST.id, SELL, Q, px("94900.00"), quote_quantity=True)]),
    ("trailing sell", [("95000", "95010"), ("95300", "95310"), ("93000", "93010")],
     lambda f: [f.trailing_stop_market(INST.id, SELL, Q, trailing_offset=Decimal("50"),
                                       trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=TriggerType.BID_ASK,
                                       quote_quantity=True)]),
    ("lit sell gap", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.limit_if_touched(INST.id, SELL, Q, px("95200.00"), px("95260.00"), quote_quantity=True)]),
    ("lit buy", [("95000", "95010"), ("93000", "93010")],
     lambda f: [f.limit_if_touched(INST.id, BUY, Q, px("93500.00"), px("94100.00"), quote_quantity=True)]),
    ("stop-limit sell", [("95000", "95010"), ("94800", "94810"), ("94700", "94710")],
     lambda f: [f.stop_limit(INST.id, SELL, Q, px("94750.00"), px("94950.00"), quote_quantity=True)]),
    ("stop-limit buy", [("95000", "95010"), ("95500", "95510")],
     lambda f: [f.stop_limit(INST.id, BUY, Q, px("95600.00"), px("95400.00"), quote_quantity=True)]),
    ("lit sell gap base", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.limit_if_touched(INST.id, SELL, B1, px("95200.00"), px("95260.00"))]),
    ("lit buy gap base", [("95000", "95010"), ("93000", "93010")],
     lambda f: [f.limit_if_touched(INST.id, BUY, B1, px("93500.00"), px("94100.00"))]),
    ("stop-limit sell gap base", [("95000", "95010"), ("94800", "94810")],
     lambda f: [f.stop_limit(INST.id, SELL, B1, px("94750.00"), px("94950.00"))]),
    ("stop-limit buy gap base", [("95000", "95010"), ("95500", "95510")],
     lambda f: [f.stop_limit(INST.id, BUY, B1, px("95600.00"), px("95400.00"))]),
    ("stop-limit buy gap, limit below ask", [("95000", "95010"), ("95500", "95510"), ("95300", "95310")],
     lambda f: [f.stop_limit(INST.id, BUY, B1, px("95450.00"), px("95400.00"))]),
    ("stop-limit sell gap, limit above bid", [("95000", "95010"), ("94800", "94810"), ("94900", "94910")],
     lambda f: [f.stop_limit(INST.id, SELL, B1, px("94850.00"), px("94950.00"))]),
    ("lit buy touch exact", [("95000", "95010"), ("94090", "94100")],
     lambda f: [f.limit_if_touched(INST.id, BUY, B1, px("94200.00"), px("94100.00"))]),
    ("mit buy after limit buy fill", [("95000", "95010"), ("93000", "93010")],
     lambda f: [f.limit(INST.id, BUY, Quantity.from_str("500.000000"), px("94000.00"), quote_quantity=True),
                f.market_if_touched(INST.id, BUY, Q, px("94000.00"), quote_quantity=True)]),
    ("stop buy after limit sell fill", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.limit(INST.id, SELL, Quantity.from_str("300.000000"), px("95250.00"), quote_quantity=True),
                f.stop_market(INST.id, BUY, Q, px("95200.00"), quote_quantity=True)]),
    ("mit sell after limit fill, base", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.limit(INST.id, SELL, B1, px("95250.00")),
                f.market_if_touched(INST.id, SELL, Q, px("95250.00"), quote_quantity=True)]),
    ("mit sell after limit fill 95280", [("95000", "95010"), ("95300", "95310")],
     lambda f: [f.limit(INST.id, SELL, Quantity.from_str("300.000000"), px("95280.00"), quote_quantity=True),
                f.market_if_touched(INST.id, SELL, Q, px("95250.00"), quote_quantity=True)]),
    ("limit buy marketable", [("95000", "95010")],
     lambda f: [f.limit(INST.id, BUY, Q, px("95300.00"), quote_quantity=True)]),
    ("limit sell marketable", [("95000", "95010")],
     lambda f: [f.limit(INST.id, SELL, Q, px("94700.00"), quote_quantity=True)]),
    ("market sell", [("95000", "95010")],
     lambda f: [f.market(INST.id, SELL, Q, quote_quantity=True)]),
    ("market buy ioc", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Q, quote_quantity=True)]),
    ("market buy 0.5 USDT", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("0.500000"), quote_quantity=True)]),
    ("market buy 15 USDT", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("15.000000"), quote_quantity=True)]),
    ("market buy 9.5 USDT", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("9.500000"), quote_quantity=True)]),
    ("market buy 9000 USDT", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("9000.000000"), quote_quantity=True)]),
    ("market buy 9990 USDT", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("9990.000000"), quote_quantity=True)]),
    ("market buy 0.01 BTC", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("0.010000"))]),
    ("market buy 0.0001 BTC", [("95000", "95010")],
     lambda f: [f.market(INST.id, BUY, Quantity.from_str("0.000100"))]),
    ("market sell 0.2 BTC", [("95000", "95010")],
     lambda f: [f.market(INST.id, SELL, Quantity.from_str("0.200000"))]),
    ("limit buy 0.2 BTC", [("95000", "95010")],
     lambda f: [f.limit(INST.id, BUY, Quantity.from_str("0.200000"), px("94000.00"))]),
]


class P(Strategy):
    def __init__(self, ticks_n, make):
        super().__init__()
        self.make = make
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for o in self.make(self.order_factory):
                self.orders.append(o)
                self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if not name.startswith("Order") or name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == e.client_order_id), "?")
        extra = ""
        if name == "OrderFilled":
            extra = f" qty={e.last_qty} px={e.last_px} comm={e.commission}"
        elif name == "OrderUpdated":
            extra = f" qty={e.quantity} trig={e.trigger_price} vid={e.venue_order_id is not None}"
        elif name in ("OrderRejected", "OrderDenied"):
            extra = f" {e.reason}"
        print(f"    #{idx} ts={e.ts_event // NS} {name}{extra}")

    def on_stop(self):
        for i, o in enumerate(self.orders):
            print(f"    end #{i} {o.status.name} qty={o.quantity} filled={o.filled_qty} quote={o.is_quote_quantity}")


for name, ticks, make in SCEN:
    print(name)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=[Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(INST)
    e.add_data([QuoteTick(INST.id, px(b + ".00"), px(a + ".00"), Quantity.from_str("5.000000"),
                          Quantity.from_str("5.000000"), (i + 1) * 60 * NS, (i + 1) * 60 * NS)
                for i, (b, a) in enumerate(ticks)])
    e.add_strategy(P(len(ticks), make))
    e.run()
    e.dispose()
