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
"""black-box probe, part 90: the account state of a margin account around fills - its balances and margins and the
event count in the strategy handlers: market fill and close, resting limit, partial fills, a netting flip, a partly
filled order when another order is accepted (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
T0 = 1_700_000_000_000_000_000


def st(acc):
    e = acc.last_event
    b = e.balances[0]
    m = [(str(x.initial), str(x.maintenance)) for x in e.margins]
    return f"n={acc.event_count} total={b.total} locked={b.locked} margins={m} acc_locked={acc.balance_locked(USD)}"


class P(Strategy):
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.n = 0

    def acc(self):
        return self.portfolio.account(Venue("SIM"))

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, t):
        self.n += 1
        print(f"tick {self.n}: {st(self.acc())}")
        f = self.plan.get(self.n)
        if f:
            f(self)
            print(f"  after submit: {st(self.acc())}")

    def on_order_accepted(self, e):
        print(f"  accepted {e.client_order_id.value[-1]}: {st(self.acc())}")

    def on_order_filled(self, e):
        print(f"  filled {e.client_order_id.value[-1]} {e.last_qty}: {st(self.acc())}")

    def on_position_opened(self, e):
        print(f"  pos opened: {st(self.acc())}")

    def on_position_changed(self, e):
        print(f"  pos changed: {st(self.acc())}")

    def on_position_closed(self, e):
        print(f"  pos closed: {st(self.acc())}")


def run(label, plan, sizes=10 ** 6):
    print("=====", label)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    e.add_instrument(INST)
    e.add_data([QuoteTick(INST.id, Price(1.1 + i * 0.0001, 5), Price(1.1001 + i * 0.0001, 5),
                          Quantity.from_int(sizes), Quantity.from_int(sizes), T0 + i * 10 ** 9, T0 + i * 10 ** 9)
                for i in range(5)])
    e.add_strategy(P(plan))
    e.run()
    e.dispose()


F = lambda s: s.order_factory  # noqa: E731
run("market buy, then close", {1: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.BUY, Quantity.from_int(100000))),
                               3: lambda s: s.close_all_positions(INST.id)})
run("limit buy resting then filled", {1: lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.SELL,
                                                                              Quantity.from_int(100000),
                                                                              Price(1.1003, 5)))})
run("market buy partial (size 40000)", {1: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.BUY,
                                                                              Quantity.from_int(100000)))},
    sizes=40000)
run("netting flip", {1: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.BUY, Quantity.from_int(100000))),
                     3: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.SELL, Quantity.from_int(150000)))})
run("limit partly filled (size 40000)", {1: lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.BUY,
                                                                                  Quantity.from_int(100000),
                                                                                  Price(1.1005, 5)))},
    sizes=40000)


class P2(P):
    def on_order_filled(self, e):
        super().on_order_filled(e)
        if self.n == 2 and not getattr(self, "done", False):
            self.done = True
            self.submit_order(self.order_factory.limit(INST.id, OrderSide.BUY, Quantity.from_int(10000),
                                                       Price(1.09, 5)))


def run2(label, plan, sizes):
    print("=====", label)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    e.add_instrument(INST)
    e.add_data([QuoteTick(INST.id, Price(1.1 + i * 0.0001, 5), Price(1.1001 + i * 0.0001, 5),
                          Quantity.from_int(sizes), Quantity.from_int(sizes), T0 + i * 10 ** 9, T0 + i * 10 ** 9)
                for i in range(7)])
    e.add_strategy(P2(plan))
    e.run()
    e.dispose()


run2("resting sell limit filled over ticks, second order after the first part",
     {1: lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.SELL, Quantity.from_int(100000), Price(1.1002, 5)))},
     40000)
