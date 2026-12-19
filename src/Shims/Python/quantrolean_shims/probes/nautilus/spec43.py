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
"""spec43: bars into the venue - which price types make a market (BID, ASK, BID+ASK, MID, LAST), market and limit
orders on both sides, trailing stops on LAST_PRICE and DEFAULT (argv[1] = site path)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType  # noqa: E402
from nautilus_trader.model.enums import (AccountType, OmsType, OrderSide, TrailingOffsetType,  # noqa: E402
                                         TriggerType)
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
IID = INST.id
SEC = 1_000_000_000
T0 = 1_700_000_000_000_000_000


def say(*a):
    print(*a, flush=True)


class P(Strategy):
    def __init__(self, kinds, side, trail):
        super().__init__()
        self.kinds = kinds
        self.side = side
        self.trail = trail
        self.sent = False

    def on_start(self):
        for k in self.kinds:
            self.subscribe_bars(BarType.from_str(f"EUR/USD.SIM-1-MINUTE-{k}-EXTERNAL"))

    def on_bar(self, bar):
        if self.sent:
            return
        self.sent = True
        side = OrderSide.BUY if self.side == "BUY" else OrderSide.SELL
        self.submit_order(self.order_factory.market(IID, side, Quantity.from_int(10000)))
        self.submit_order(self.order_factory.limit(IID, side, Quantity.from_int(10000), Price(1.1006, 5)
                                                   if side == OrderSide.BUY else Price(1.0994, 5)))
        if self.trail:
            self.submit_order(self.order_factory.trailing_stop_market(
                IID, OrderSide.SELL if side == OrderSide.BUY else OrderSide.BUY, Quantity.from_int(10000),
                trailing_offset=Decimal("0.0010"), trailing_offset_type=TrailingOffsetType.PRICE,
                trigger_type=TriggerType.LAST_PRICE if self.trail == "last" else TriggerType.DEFAULT,
                reduce_only=True))

    def on_order_event(self, e):
        n = type(e).__name__
        if n == "OrderFilled":
            say(" ", n, e.order_side.name, e.order_type.name, e.last_px, "t", (e.ts_event - T0) // SEC)
        elif n in ("OrderRejected", "OrderDenied"):
            say(" ", n, e.reason)
        elif n == "OrderUpdated":
            say(" ", n, "trigger", e.trigger_price, "t", (e.ts_event - T0) // SEC)
        elif n not in ("OrderInitialized", "OrderSubmitted"):
            say(" ", n)


def run(kinds, side, trail=None):
    say("=====", "+".join(kinds), side, trail or "")
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(1_000_000, USD)], base_currency=USD)
    e.add_instrument(INST)
    data = []
    for k in kinds:
        bt = BarType.from_str(f"EUR/USD.SIM-1-MINUTE-{k}-EXTERNAL")
        off = {"BID": 0.0, "ASK": 0.0002, "MID": 0.0001, "LAST": 0.0001}[k]
        for i in range(5):
            c = 1.1 + i * 0.0003 + off
            ts = T0 + (i + 1) * 60 * SEC
            data.append(Bar(bt, Price(c, 5), Price(c + 0.0004, 5), Price(c - 0.0004, 5), Price(c + 0.0001, 5),
                            Quantity.from_int(100000), ts, ts))
    e.add_data(data)
    e.add_strategy(P(kinds, side, trail))
    try:
        e.run()
        say("  run ended")
    except Exception as exc:  # noqa: BLE001
        say("  run raised", type(exc).__name__, str(exc)[:150])
    e.dispose()


for kinds in (["BID"], ["ASK"], ["BID", "ASK"], ["ASK", "BID"], ["MID"], ["LAST"]):
    for side in ("BUY", "SELL"):
        run(kinds, side)
run(["LAST"], "BUY", "last")
run(["BID", "ASK"], "BUY", "last")
run(["BID", "ASK"], "BUY", "default")
run(["MID"], "BUY", "last")
