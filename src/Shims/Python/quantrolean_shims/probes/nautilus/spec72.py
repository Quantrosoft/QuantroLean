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
"""black-box probe, part 72: what a backtest does after a cash fill drove a balance below zero: commands from on_stop,
timers, the end time, iterations, a resting fill, a sell with the risk engine bypassed (argv[1] = site)"""
import sys
import warnings
from datetime import timedelta
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, RiskEngineConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL
BT = TestInstrumentProvider.btcusdt_binance()


class P(Strategy):
    def __init__(self, plan, stop_cmds=False, timer=False):
        super().__init__()
        self.plan = plan
        self.stop_cmds = stop_cmds
        self.timer = timer
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(BT.id)
        if self.timer:
            self.clock.set_timer("T", timedelta(seconds=30), callback=self.on_t)

    def on_t(self, ev):
        print(f"    timer {ev.ts_event // NS}")

    def on_quote_tick(self, t):
        self.n += 1
        print(f"    tick {self.n} {t.ts_event // NS} {t.bid_price}/{t.ask_price}")
        for side, qty, price in self.plan.get(self.n, []):
            f = self.order_factory
            qq = Quantity.from_str(qty)
            o = f.market(BT.id, side, qq) if price is None else f.limit(BT.id, side, qq, Price.from_str(price))
            self.orders.append(o)
            self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == getattr(e, "client_order_id", None)),
                   "-")
        extra = f" qty={e.last_qty} px={e.last_px}" if name == "OrderFilled" else ""
        print(f"    #{idx} {name}{extra}")

    def on_stop(self):
        print(f"    on_stop at {self.clock.timestamp_ns() // NS}")
        if self.stop_cmds:
            self.cancel_all_orders(BT.id)
            self.close_all_positions(BT.id)

    def on_dispose(self):
        print("    on_dispose")


def report(e, s):
    for i, o in enumerate(s.orders):
        print(f"    end #{i} {o.status.name} filled={o.filled_qty} events={[type(x).__name__ for x in o.events]}")
    for p in s.cache.positions():
        print(f"    position {p.side.name} qty={p.quantity} open={p.is_open}")
    acc = s.portfolio.account(BT.id.venue)
    print("    balances", sorted(f"{c.code}: total={b.total} locked={b.locked}"
                                 for c, b in acc.balances().items()), "states", len(acc.events))
    r = e.get_result()
    print(f"    result iterations={r.iterations} events={r.total_events} orders={r.total_orders} "
          f"positions={r.total_positions} end={r.backtest_end // NS if r.backtest_end else None}")
    print(f"    strategy state {s.state.name} trader {e.trader.state.name if hasattr(e.trader, 'state') else '?'}")


def run(title, ticks, plan, stop_cmds=False, timer=False, bypass=False, balances=None, second=None):
    print(title)
    cfg = BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR"),
                               risk_engine=RiskEngineConfig(bypass=bypass))
    e = BacktestEngine(cfg)
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances or [Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(BT)
    e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                for ts, b, a in ticks])
    s = P(plan, stop_cmds, timer)
    e.add_strategy(s)
    try:
        e.run()
        print("    run returned")
    except Exception as ex:  # noqa: BLE001
        print("    run ! ", type(ex).__name__, str(ex)[:160])
    sys.stdout.flush()
    report(e, s)
    if second is not None:
        e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                    for ts, b, a in second])
        try:
            e.run()
            print("    second run returned")
        except Exception as ex:  # noqa: BLE001
            print("    second run ! ", type(ex).__name__, str(ex)[:160])
        sys.stdout.flush()
        report(e, s)
    e.dispose()
    sys.stdout.flush()


T4 = [(60, 95000.0, 95010.0), (120, 95100.0, 95110.0), (180, 95200.0, 95210.0), (240, 95300.0, 95310.0)]
run("A: resting limit, then market buy 0.1052 on tick 2; on_stop cancels and closes", T4,
    {1: [(BUY, "0.001000", "90000.00")], 2: [(BUY, "0.104000", None)]}, stop_cmds=True)
run("B: same with a 30 s timer", T4, {2: [(BUY, "0.104900", None)]}, timer=True)
run("C: resting limit buy 0.1052 @94990 fills on tick 2", [(60, 95000.0, 95010.0), (120, 94900.0, 94910.0),
                                                           (180, 95200.0, 95210.0)],
    {1: [(BUY, "0.105200", "94990.00")]})
run("D: risk bypassed, market sell 0.2 with 0.1 BTC", T4, {1: [(SELL, "0.200000", None)]}, bypass=True)
run("E: risk bypassed, market buy 0.2", T4, {1: [(BUY, "0.200000", None)]}, bypass=True)
run("F: stop on tick 1, then a second run", T4, {1: [(BUY, "0.105200", None)]},
    second=[(300, 95400.0, 95410.0), (360, 95500.0, 95510.0)])
run("G: two orders on tick 1, the first drives USDT negative", T4,
    {1: [(BUY, "0.105200", None), (SELL, "0.050000", None)]}, bypass=True)
run("H: only USDT, buy 0.2 bypassed", T4, {1: [(BUY, "0.200000", None)]}, bypass=True,
    balances=[Money(10000, USDT)])
