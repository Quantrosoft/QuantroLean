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
"""spec28: clock in on_start with data, orders sent in on_stop, cancel_all_orders / close_all_positions events,
timers set in on_start, end of run (argv[1] = site path)"""
import sys
from decimal import Decimal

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
NS = 1_000_000_000


def say(*a):
    print(*a, flush=True)


def ev_text(e):
    s = type(e).__name__
    for k in ("client_order_id", "last_qty", "last_px", "quantity", "reason", "trigger_price"):
        if hasattr(e, k):
            s += f" {k}={getattr(e, k)}"
    return s


class Probe(Strategy):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.n = 0

    def on_start(self):
        say("on_start clock", self.clock.timestamp_ns() - T0 if self.clock.timestamp_ns() else 0)
        self.subscribe_quote_ticks(INST.id)
        if self.mode == "timer":
            self.clock.set_timer("t1", __import__("pandas").Timedelta(seconds=30), callback=self.on_t)
            self.clock.set_time_alert("a1", __import__("pandas").Timestamp(T0 + 45 * NS, tz="UTC"),
                                      callback=self.on_t)
        if self.mode == "early":
            self.submit_order(self.order_factory.market(INST.id, OrderSide.BUY, Quantity.from_int(10000)))

    def on_t(self, e):
        say("timer", e.name, (e.ts_event - T0) // NS, "clock", (self.clock.timestamp_ns() - T0) // NS)

    def on_quote_tick(self, t):
        self.n += 1
        say("quote", self.n, (t.ts_init - T0) // NS, f"{t.bid_price}/{t.ask_price}")
        f = self.order_factory
        if self.mode in ("stop", "cancelall") and self.n == 1:
            self.submit_order(f.market(INST.id, OrderSide.BUY, Quantity.from_int(10000)))
            self.submit_order(f.limit(INST.id, OrderSide.BUY, Quantity.from_int(10000), Price.from_str("1.09000")))
            self.submit_order(f.limit(INST.id, OrderSide.SELL, Quantity.from_int(10000), Price.from_str("1.12000")))
        if self.mode == "cancelall" and self.n == 2:
            self.cancel_all_orders(INST.id)
            say("after cancel_all", [o.status_string() for o in self.cache.orders()])
            self.close_all_positions(INST.id)
            say("after close_all", [o.status_string() for o in self.cache.orders()])

    def on_stop(self):
        say("on_stop clock", (self.clock.timestamp_ns() - T0) // NS)
        if self.mode == "stop":
            self.cancel_all_orders(INST.id)
            self.close_all_positions(INST.id)
            say("on_stop after", [o.status_string() for o in self.cache.orders()])

    def on_event(self, e):
        say("  ev", ev_text(e))


def run(mode):
    say("=====", mode)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for i, px in enumerate([1.10000, 1.10010, 1.10030, 1.09990]):
        data.append(QuoteTick(INST.id, Price(px, 5), Price(px + 0.0001, 5), Quantity.from_int(1000000),
                              Quantity.from_int(1000000), T0 + (20 * i + 1) * NS, T0 + (20 * i + 1) * NS))
    engine.add_data(data)
    engine.add_strategy(Probe(mode))
    engine.run()
    say("end orders", [(str(o.client_order_id)[-1:], o.status_string()) for o in engine.cache.orders()])
    say("end positions", [str(p) for p in engine.cache.positions()])
    say("balance", engine.portfolio.account(Venue("SIM")).balance_total(USD))
    say("iteration", engine.iteration)
    engine.dispose()


for m in ("stop", "cancelall", "timer", "early"):
    try:
        run(m)
    except Exception as exc:  # noqa: BLE001
        say("ERROR", type(exc).__name__, exc)
