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
"""black-box probe, part 81: position ids on a hedging venue (a resting order first, two strategies, two instruments, a
close by position id) and the account states of netting flips (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as TIP  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

MIN = 60 * 10 ** 9


class Cfg(StrategyConfig, frozen=True):
    tag: str = "000"


class P(Strategy):
    def __init__(self, insts, plan, tag):
        super().__init__(Cfg(order_id_tag=tag))
        self.insts = insts
        self.plan = plan
        self.n = 0

    def on_start(self):
        for i in self.insts:
            self.subscribe_quote_ticks(i.id)

    def on_quote_tick(self, t):
        if t.instrument_id != self.insts[0].id:
            return
        step = self.plan.get(self.n)
        self.n += 1
        for kind, k, side, q in step or []:
            inst = self.insts[k]
            f = self.order_factory
            if kind == "market":
                self.submit_order(f.market(inst.id, side, Quantity.from_int(q)))
            elif kind == "limit":
                self.submit_order(f.limit(inst.id, side, Quantity.from_int(q), inst.make_price(0.5)))
            elif kind == "close":
                pos = [p for p in self.cache.positions_open(instrument_id=inst.id, strategy_id=self.id)]
                if pos:
                    self.submit_order(f.market(inst.id, side, Quantity.from_int(q)), position_id=pos[0].id)

    def on_event(self, e):
        name = type(e).__name__
        if name == "OrderFilled":
            print(f"    {self.id} fill {e.instrument_id} {e.order_side.name} {e.last_qty} voi={e.venue_order_id} "
                  f"pos={e.position_id}")
        elif name.startswith("Position"):
            print(f"    {self.id} {name} {e.position_id} {e.side.name} {e.quantity}")
        elif name == "OrderAccepted":
            print(f"    {self.id} accepted {e.client_order_id} voi={e.venue_order_id}")
        sys.stdout.flush()


def run(label, oms, plans, two=False):
    print(label)
    a = TIP.audusd_cfd() if hasattr(TIP, "audusd_cfd") else None
    eq = TIP.equity("AAPL", "XNAS")
    eq2 = TIP.equity("MSFT", "XNAS")
    insts = [eq, eq2] if two else [eq]
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=eq.id.venue, oms_type=oms, account_type=AccountType.MARGIN,
                starting_balances=[Money(1_000_000, eq.quote_currency)], base_currency=eq.quote_currency)
    for i in insts:
        e.add_instrument(i)
    data = []
    for i in range(5):
        for inst in insts:
            ts = 1_700_000_000 * 10 ** 9 + i * MIN
            data.append(QuoteTick(inst.id, Price(100.0, 2), Price(100.01, 2), Quantity.from_int(1000),
                                  Quantity.from_int(1000), ts, ts))
    e.add_data(data)
    for tag, plan in plans:
        e.add_strategy(P(insts, plan, tag))
    e.run()
    acc = e.portfolio.account(eq.id.venue)
    print("    account events", len(acc.events), "positions", sorted(str(p.id) for p in e.cache.positions()))
    e.dispose()
    del a
    sys.stdout.flush()


H, N = OmsType.HEDGING, OmsType.NETTING
B, S = OrderSide.BUY, OrderSide.SELL
run("hedging: resting limit, then two markets, close the first", H,
    [("000", {0: [("limit", 0, B, 1)], 1: [("market", 0, B, 2)], 2: [("market", 0, B, 3)],
              3: [("close", 0, S, 2)]})])
run("hedging: two instruments, two strategies", H,
    [("000", {0: [("market", 0, B, 1), ("market", 1, B, 1)], 1: [("market", 0, S, 1)]}),
     ("001", {0: [("market", 0, B, 4)], 1: [("market", 1, S, 2)]})], two=True)
run("netting flip", N, [("000", {0: [("market", 0, B, 2)], 1: [("market", 0, S, 5)], 2: [("market", 0, B, 3)]})])
run("netting close and reopen", N, [("000", {0: [("market", 0, B, 2)], 1: [("market", 0, S, 2)],
                                             2: [("market", 0, B, 1)]})])
