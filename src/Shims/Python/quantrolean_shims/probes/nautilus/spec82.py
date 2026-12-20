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
"""black-box probe, part 82: which orders the cache maps to a position - in on_order_filled, on the next tick and at
the end - on a netting venue (open, close, reopen; open, add, reduce, flip) and a hedging venue (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, PositionSide  # noqa: E402
from nautilus_trader.model.events import PositionOpened  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as TIP  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

MIN = 60 * 10 ** 9


def show(pos):
    if pos is None:
        return "None"
    return (f"{pos.id} side={pos.side.name} bool={bool(pos)} eqBUY={pos.side == OrderSide.BUY} "
            f"eqLONG={pos.side == PositionSide.LONG} closed={pos.is_closed}")


class P(Strategy):
    def __init__(self, inst, plan):
        super().__init__()
        self.inst = inst
        self.plan = plan
        self.n = 0
        self.position = None
        self.coids = []

    def on_start(self):
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        step = self.plan.get(self.n)
        print(f"  tick {self.n} self.position: {show(self.position)}")
        self.n += 1
        for side, q in step or []:
            self.submit_order(self.order_factory.market(self.inst.id, side, Quantity.from_int(q)))

    def on_order_filled(self, order):
        pos = self.cache.position_for_order(order.client_order_id)
        o = self.cache.order(order.client_order_id)
        print(f"  on_order_filled {order.order_side.name} side==str {order.order_side == 'BUY'} "
              f"position_for_order: {show(pos)} | cache.position_id={self.cache.position_id(order.client_order_id)} "
              f"order.position_id={o.position_id} event.position_id={order.position_id} "
              f"open={[str(p.id) for p in self.cache.positions_open()]} "
              f"closed={[str(p.id) for p in self.cache.positions_closed()]}")
        self.position = pos
        self.coids.append(order.client_order_id)

    def on_event(self, e):
        name = type(e).__name__
        if isinstance(e, PositionOpened):
            self.position = self.cache.position(e.position_id)
            print(f"  on_event PositionOpened -> {show(self.position)}")
        else:
            print(f"  on_event {name}")
        sys.stdout.flush()

    def on_stop(self):
        for c in self.coids:
            print(f"  at stop: {c} position_for_order: {show(self.cache.position_for_order(c))} "
                  f"position_id={self.cache.position_id(c)}")
        for p in self.cache.positions():
            print(f"  orders_for_position {p.id}: "
                  f"{sorted(str(o.client_order_id) for o in self.cache.orders_for_position(p.id))}"
                  f" position.client_order_ids {[str(c) for c in p.client_order_ids]}"
                  f" position_ids {sorted(str(x) for x in self.cache.position_ids())}")
        print(f"  FLAT==BUY {PositionSide.FLAT == OrderSide.BUY} FLAT==1 {PositionSide.FLAT == 1} "
              f"BUY==1 {OrderSide.BUY == 1} LONG==BUY {PositionSide.LONG == OrderSide.BUY}")


def run(label, oms, plan):
    print(label)
    eq = TIP.equity("AAPL", "XNAS")
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=eq.id.venue, oms_type=oms, account_type=AccountType.MARGIN,
                starting_balances=[Money(1_000_000, eq.quote_currency)], base_currency=eq.quote_currency)
    e.add_instrument(eq)
    data = []
    for i in range(6):
        ts = 1_700_000_000 * 10 ** 9 + i * MIN
        data.append(QuoteTick(eq.id, Price(100.0, 2), Price(100.01, 2), Quantity.from_int(1000),
                              Quantity.from_int(1000), ts, ts))
    e.add_data(data)
    e.add_strategy(P(eq, plan))
    e.run()
    e.dispose()
    sys.stdout.flush()


B, S = OrderSide.BUY, OrderSide.SELL
run("netting: buy, close, buy again", OmsType.NETTING, {0: [(B, 100)], 1: [(S, 100)], 2: [(B, 100)]})
run("netting: buy, add, reduce, flip", OmsType.NETTING, {0: [(B, 100)], 1: [(B, 50)], 2: [(S, 30)], 3: [(S, 220)]})
run("hedging: buy, sell, buy", OmsType.HEDGING, {0: [(B, 100)], 1: [(S, 100)], 2: [(B, 100)]})
