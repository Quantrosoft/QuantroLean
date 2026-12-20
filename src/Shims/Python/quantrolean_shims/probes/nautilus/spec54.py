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
"""black-box probe, part 54: the risk engine on sells of instruments without a base currency balance: equity, future,
FX with only the quote currency (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL
AAPL = TestInstrumentProvider.equity("AAPL", "XNAS")
ES = TestInstrumentProvider.es_future(2025, 3)
EU = TestInstrumentProvider.default_fx_ccy("EUR/USD")
T0 = 1717200000


class P(Strategy):
    def __init__(self, inst, plan):
        super().__init__()
        self.inst = inst
        self.plan = plan
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for side, qty in self.plan:
                o = self.order_factory.market(self.inst.id, side, Quantity.from_str(qty))
                self.orders.append(o)
                self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderDenied", "OrderRejected"):
            idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == e.client_order_id), "?")
            print(f"    #{idx} {name} {e.reason[:150]}")

    def on_stop(self):
        print("    end", [f"#{i} {o.status.name}" for i, o in enumerate(self.orders)])


def run(title, inst, plan, bid, ask, base=None, balances=None):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=inst.id.venue, oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances or [Money(10000, USD)], base_currency=base, bar_execution=False)
    e.add_instrument(inst)
    p = inst.price_precision
    e.add_data([QuoteTick(inst.id, Price(bid, p), Price(ask, p), Quantity(10 ** 6, inst.size_precision),
                          Quantity(10 ** 6, inst.size_precision), T0 * NS, T0 * NS)])
    e.add_strategy(P(inst, plan))
    e.run()
    sys.stdout.flush()
    e.dispose()


run("S1 equity sell 100 (15000 USD > free)", AAPL, [(SELL, "100")], 150.0, 150.02)
run("S1b equity buy 10 then sell 100 in one tick", AAPL, [(BUY, "10"), (SELL, "100")], 150.0, 150.02)
run("S2 FX sell 100000 EUR, only USD", EU, [(SELL, "100000")], 1.1, 1.10002)
run("S5 ES sell 3 (15000 USD)", ES, [(SELL, "3")], 5000.0, 5000.25)
run("S6 ES buy 3 (15000 USD)", ES, [(BUY, "3")], 5000.0, 5000.25)
