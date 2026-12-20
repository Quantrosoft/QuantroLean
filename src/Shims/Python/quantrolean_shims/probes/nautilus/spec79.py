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
"""black-box probe, part 79: margin-account balances for options, binary options and futures when a position opens,
grows, shrinks, flips and closes, and the position the strategy sees in on_order_filled (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as TIP  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

MIN = 60 * 10 ** 9


class P(Strategy):
    def __init__(self, inst, plan):
        super().__init__()
        self.inst = inst
        self.plan = plan
        self.n = 0

    def on_start(self):
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        step = self.plan[self.n] if self.n < len(self.plan) else None
        self.n += 1
        if step is None:
            return
        side, q = step
        self.submit_order(self.order_factory.market(self.inst.id, side, Quantity(q, self.inst.size_precision)))

    def on_order_filled(self, e):
        acc = self.portfolio.account(self.inst.id.venue)
        cur = self.inst.quote_currency
        b = acc.balance(cur)
        m = acc.margins().get(self.inst.id) if hasattr(acc, "margins") else None
        pos = self.cache.positions(instrument_id=self.inst.id)
        pnl = [str(p.realized_pnl) for p in pos]
        print(f"    fill {e.order_side.name} {e.last_qty}@{e.last_px} comm={e.commission} -> total={b.total} "
              f"locked={b.locked} free={b.free} margin={m} pnl={pnl}")
        sys.stdout.flush()


def run(label, inst, plan, prices, acct=AccountType.MARGIN, start=1_000_000):
    print(label, type(inst).__name__)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=inst.id.venue, oms_type=OmsType.NETTING, account_type=acct,
                starting_balances=[Money(start, inst.quote_currency)],
                base_currency=inst.quote_currency if acct == AccountType.MARGIN else None)
    e.add_instrument(inst)
    t0 = (getattr(inst, "expiration_ns", 0) or 1_700_000_000 * 10 ** 9) - 60 * MIN
    data = []
    for i, b in enumerate(prices):
        ts = t0 + i * MIN
        bid = Price(b, inst.price_precision)
        ask = Price(b + float(inst.price_increment), inst.price_precision)
        size = Quantity(1000, inst.size_precision)
        data.append(QuoteTick(inst.id, bid, ask, size, size, ts, ts))
    e.add_data(data)
    e.add_strategy(P(inst, plan))
    try:
        e.run()
    except Exception as ex:  # noqa: BLE001
        print("    run !", type(ex).__name__, str(ex)[:150])
    acc = e.portfolio.account(inst.id.venue)
    print("    end", acc.balance_total(inst.quote_currency), "events", len(acc.events),
          "unrealized", e.portfolio.unrealized_pnl(inst.id), "net", e.portfolio.net_exposure(inst.id))
    e.dispose()
    sys.stdout.flush()


B, S = OrderSide.BUY, OrderSide.SELL
opt = TIP.aapl_option()
run("option long open add reduce close", opt, [(B, 2), (B, 1), (S, 2), (S, 1)], [0.5, 0.8, 1.2, 0.3, 0.3])
run("option short open close", opt, [(S, 2), (B, 2)], [0.5, 0.9, 0.9])
run("option flip", opt, [(B, 2), (S, 5), (B, 3)], [0.5, 0.9, 0.4, 0.4])
run("option cash long", opt, [(B, 2), (S, 2)], [0.5, 0.9, 0.9], acct=AccountType.CASH)
binop = TIP.binary_option()
run("binary long close", binop, [(B, 5), (S, 5)], [0.4, 0.7, 0.7])
run("binary short close", binop, [(S, 5), (B, 5)], [0.4, 0.7, 0.7])
es = TIP.es_future(2025, 3)
run("future long close", es, [(B, 1), (S, 1)], [5000.0, 5010.0, 5010.0])
