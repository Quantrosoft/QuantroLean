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
"""black-box probe, part 23 (part 20 with the full, untruncated event texts): which price the maintenance
margin uses, when it is recomputed, oversize orders vs free balance, fills when the book has a trade tick only
(argv[1] = site)"""
import re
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
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


def clean(s):
    s = re.sub(r"event_id=[0-9a-f-]+", "E", str(s))
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    s = re.sub(r"T-[0-9a-f]+-(\d+)", r"T-\1", s)
    s = s.replace("trader_id=BACKTESTER-001, strategy_id=Probe-000, instrument_id=EUR/USD.SIM, ", "")
    return s


class Probe(Strategy):
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.n = 0

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000:>7} {what}: {clean(obj)}")

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def acc(self):
        a = self.portfolio.account(Venue("SIM"))
        self.say("account", (str(a.balance_total()), str(a.balance_free()), str(a.balance_locked()),
                             str(a.margin_init(INST.id)), str(a.margin_maint(INST.id)), a.event_count))

    def on_quote_tick(self, tick):
        self.n += 1
        self.say(f"quote {self.n}", f"{tick.bid_price}/{tick.ask_price}")
        act = self.plan.get(self.n)
        if act:
            act(self)
        self.acc()

    def on_event(self, event):
        name = type(event).__name__
        if name in ("OrderFilled", "OrderDenied", "OrderRejected", "PositionOpened", "PositionChanged",
                    "PositionClosed"):
            self.say("ev", repr(event))


def run(label, plan, quotes):
    print("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for i, (b, a) in enumerate(quotes):
        ts = T0 + i * 20_000_000_000 + 1_000_000_000
        data.append(QuoteTick(INST.id, p(b), p(a), q(1000000), q(1000000), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe(plan))
    engine.run()
    print("account events", [clean(repr(e))[:400] for e in engine.portfolio.account(Venue("SIM")).events][-3:])
    engine.dispose()


F = lambda s: s.order_factory  # noqa: E731
run("short at bid, partial close at ask, maker fill below ask", {
    1: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.SELL, q(100000))),
    2: lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(50000), p(1.10100))),
    3: lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(200000), p(1.10000))),
}, [(1.10000, 1.10010), (1.10010, 1.10020), (1.10030, 1.10040), (1.09950, 1.09960), (1.09900, 1.09990),
    (1.10500, 1.10600)])

run("oversize orders vs free balance", {
    1: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.BUY, q(9000000))),
    2: lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(9000000), p(1.0))),
    3: lambda s: s.submit_order(F(s).market(INST.id, OrderSide.SELL, q(9000000))),
}, [(1.10000, 1.10010), (1.10010, 1.10020), (1.10030, 1.10040), (1.09950, 1.09960), (1.05000, 1.05010),
    (0.90000, 0.90010)])
