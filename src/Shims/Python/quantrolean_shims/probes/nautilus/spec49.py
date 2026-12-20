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
"""black-box probe, part 49: the order in which one quote tick fills several resting orders (cash account, BTCUSDT,
base quantities): buy and sell sides, limit / stop / if-touched / trailing types, price and submission order, equal
prices (argv[1] = site)"""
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
Q = Quantity.from_str("0.001000")
BUY, SELL = OrderSide.BUY, OrderSide.SELL


def px(s):
    return Price.from_str(s)


def lim(side, p):
    return lambda f: f.limit(INST.id, side, Q, px(p))


def stop(side, p):
    return lambda f: f.stop_market(INST.id, side, Q, px(p))


def mit(side, p):
    return lambda f: f.market_if_touched(INST.id, side, Q, px(p))


def stoplim(side, p, t):
    return lambda f: f.stop_limit(INST.id, side, Q, px(p), px(t))


def lit(side, p, t):
    return lambda f: f.limit_if_touched(INST.id, side, Q, px(p), px(t))


def trail(side, off):
    return lambda f: f.trailing_stop_market(INST.id, side, Q, trailing_offset=Decimal(off),
                                            trailing_offset_type=TrailingOffsetType.PRICE,
                                            trigger_type=TriggerType.BID_ASK)


UP = [("95000", "95010"), ("95300", "95310")]
DOWN = [("95000", "95010"), ("94700", "94710")]
SCEN = [
    ("sell limits 95280 then 95250", UP, [lim(SELL, "95280.00"), lim(SELL, "95250.00")]),
    ("sell limits 95250 then 95280", UP, [lim(SELL, "95250.00"), lim(SELL, "95280.00")]),
    ("sell limits equal", UP, [lim(SELL, "95250.00"), lim(SELL, "95250.00"), lim(SELL, "95250.00")]),
    ("buy limits 94800 then 94900", DOWN, [lim(BUY, "94800.00"), lim(BUY, "94900.00")]),
    ("buy limits 94900 then 94800", DOWN, [lim(BUY, "94900.00"), lim(BUY, "94800.00")]),
    ("sell limit 95280, sell mit 95250", UP, [lim(SELL, "95280.00"), mit(SELL, "95250.00")]),
    ("sell mit 95280, sell limit 95250", UP, [mit(SELL, "95280.00"), lim(SELL, "95250.00")]),
    ("sell limit 95250, buy stop 95200", UP, [lim(SELL, "95250.00"), stop(BUY, "95200.00")]),
    ("buy stop 95200, sell limit 95250", UP, [stop(BUY, "95200.00"), lim(SELL, "95250.00")]),
    ("buy stops 95250 then 95100", UP, [stop(BUY, "95250.00"), stop(BUY, "95100.00")]),
    ("buy stops 95100 then 95250", UP, [stop(BUY, "95100.00"), stop(BUY, "95250.00")]),
    ("sell stops 94800 then 94900", DOWN, [stop(SELL, "94800.00"), stop(SELL, "94900.00")]),
    ("buy limit 94800, buy mit 94900", DOWN, [lim(BUY, "94800.00"), mit(BUY, "94900.00")]),
    ("sell stop 94800, buy limit 94900", DOWN, [stop(SELL, "94800.00"), lim(BUY, "94900.00")]),
    ("buy limit 94900, sell stop 94800", DOWN, [lim(BUY, "94900.00"), stop(SELL, "94800.00")]),
    ("sell stoplimit 94750/94900, sell stop 94950", DOWN, [stoplim(SELL, "94750.00", "94900.00"),
                                                          stop(SELL, "94950.00")]),
    ("buy lit 94800/94900, buy limit 94850", DOWN, [lit(BUY, "94800.00", "94900.00"), lim(BUY, "94850.00")]),
    ("sell trail 50, sell stop 94900", DOWN, [trail(SELL, "50"), stop(SELL, "94900.00")]),
    ("sell stop 94900, sell trail 50", DOWN, [stop(SELL, "94900.00"), trail(SELL, "50")]),
]


class P(Strategy):
    def __init__(self, make):
        super().__init__()
        self.make = make
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for m in self.make:
                o = m(self.order_factory)
                self.orders.append(o)
                self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name not in ("OrderFilled", "OrderTriggered", "OrderRejected", "OrderDenied"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == e.client_order_id), "?")
        extra = f" px={e.last_px}" if name == "OrderFilled" else (f" {e.reason}" if hasattr(e, "reason") else "")
        print(f"    #{idx} ts={e.ts_event // NS} {name}{extra}")


for name, ticks, make in SCEN:
    print(name)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=[Money(10000, USDT), Money(Decimal("1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(INST)
    e.add_data([QuoteTick(INST.id, px(b + ".00"), px(a + ".00"), Quantity.from_str("5.000000"),
                          Quantity.from_str("5.000000"), (i + 1) * 60 * NS, (i + 1) * 60 * NS)
                for i, (b, a) in enumerate(ticks)])
    e.add_strategy(P(make))
    e.run()
    e.dispose()
