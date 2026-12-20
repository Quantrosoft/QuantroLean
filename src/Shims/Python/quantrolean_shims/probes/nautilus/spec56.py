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
"""black-box probe, part 56: cash locks on EUR/USD: rounding per order and per sum (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import EUR, USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
FX = TestInstrumentProvider.default_fx_ccy("EUR/USD")


class L(Strategy):
    def __init__(self, orders):
        super().__init__()
        self.spec = orders
        self.n = 0

    def on_start(self):
        self.subscribe_quote_ticks(FX.id)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for side, q, p in self.spec:
                self.submit_order(self.order_factory.limit(FX.id, side, Quantity.from_str(q), Price.from_str(p)))
        elif self.n == 2:
            acc = self.portfolio.account(FX.id.venue)
            print("    orders", [(o.status.name, getattr(o, "last_event").__class__.__name__, getattr(getattr(o, "last_event"), "reason", "")) for o in self.cache.orders()])
            print("   ", sorted(f"{c.code} total={b.total} locked={b.locked} free={b.free}"
                              for c, b in acc.balances().items()))


for spec in ([(OrderSide.BUY, "1500", "1.00003")], [(OrderSide.BUY, "2500", "1.00001")],
             [(OrderSide.BUY, "1500", "1.00003"), (OrderSide.BUY, "1500", "1.00003")],
             [(OrderSide.BUY, "1100", "1.00005")], [(OrderSide.BUY, "3500", "1.00001")],
             [(OrderSide.BUY, "4500", "1.00001")], [(OrderSide.BUY, "1500", "1.00009")],
             [(OrderSide.BUY, "1500", "1.00007")], [(OrderSide.SELL, "1500", "1.30003")]):
    print(spec)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=[Money(10000, USD), Money(10000, EUR)], base_currency=None, bar_execution=False)
    e.add_instrument(FX)
    e.add_data([QuoteTick(FX.id, Price(b, 5), Price(a, 5), Quantity(10 ** 9, 0), Quantity(10 ** 9, 0), ts * NS,
                          ts * NS) for ts, b, a in ((60, 1.2, 1.20002), (120, 1.2001, 1.20012))])
    e.add_strategy(L(spec))
    e.run()
    sys.stdout.flush()
    e.dispose()
