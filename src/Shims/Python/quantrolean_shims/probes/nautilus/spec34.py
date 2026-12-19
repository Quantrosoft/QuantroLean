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
"""spec34: stop() called inside on_start - the state it leaves, whether on_stop runs and when, whether data and
order events still reach the strategy, an order submitted after the stop, a second strategy beside it, the actor
variant (argv[1] = site path)"""
import sys

sys.path.insert(0, sys.argv[1])

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.common.actor import Actor  # noqa: E402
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


def st(c):
    s = c.state
    return getattr(s, "name", str(s))


def flags(c):
    return f"running={c.is_running} stopped={c.is_stopped} degraded={c.is_degraded} faulted={c.is_faulted}"


class Probe(Strategy):
    def __init__(self, mode, tag="P"):
        super().__init__()
        self.mode = mode
        self.tag = tag
        self.n = 0

    def on_start(self):
        say(self.tag, "on_start state", st(self))
        if self.mode in ("sub_then_stop", "stop_then_order", "stop_no_return"):
            self.subscribe_quote_ticks(INST.id)
        if self.mode != "keep":
            self.stop()
            say(self.tag, "after stop() in on_start", st(self), flags(self))
        if self.mode == "stop_then_sub":
            self.subscribe_quote_ticks(INST.id)
            say(self.tag, "subscribed after stop", st(self))
        if self.mode == "stop_then_order":
            try:
                self.submit_order(self.order_factory.market(INST.id, OrderSide.BUY, Quantity.from_int(10000)))
                say(self.tag, "order submitted after stop", [o.status_string() for o in self.cache.orders()])
            except Exception as exc:  # noqa: BLE001
                say(self.tag, "submit after stop raised", type(exc).__name__, exc)
        if self.mode == "keep":
            self.subscribe_quote_ticks(INST.id)
        say(self.tag, "on_start returns", st(self))

    def on_quote_tick(self, t):
        self.n += 1
        say(self.tag, "quote", self.n, (t.ts_init - T0) // NS, st(self))

    def on_stop(self):
        say(self.tag, "on_stop state", st(self), "clock", (self.clock.timestamp_ns() - T0) // NS
            if self.clock.timestamp_ns() else 0)

    def on_event(self, e):
        say(self.tag, "  ev", type(e).__name__)


class ProbeActor(Actor):
    def on_start(self):
        say("A on_start state", st(self))
        self.subscribe_quote_ticks(INST.id)
        self.stop()
        say("A after stop() in on_start", st(self), flags(self))

    def on_quote_tick(self, t):
        say("A quote", (t.ts_init - T0) // NS)

    def on_stop(self):
        say("A on_stop state", st(self))


def run(mode):
    say("=====", mode)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for i, px in enumerate([1.10000, 1.10010, 1.10030]):
        data.append(QuoteTick(INST.id, Price(px, 5), Price(px + 0.0001, 5), Quantity.from_int(1000000),
                              Quantity.from_int(1000000), T0 + (20 * i + 1) * NS, T0 + (20 * i + 1) * NS))
    engine.add_data(data)
    if mode == "actor":
        a = ProbeActor()
        engine.add_actor(a)
        engine.add_strategy(Probe("keep", "K"))
    else:
        s = Probe(mode)
        engine.add_strategy(s)
        if mode == "two":
            engine.add_strategy(Probe("keep", "K"))
    try:
        engine.run()
        say("run returned")
    except Exception as exc:  # noqa: BLE001
        say("run raised", type(exc).__name__, exc)
    for c in engine.trader.strategies():
        say("end", c.id, st(c), flags(c))
    for c in engine.trader.actors():
        say("end actor", st(c), flags(c))
    say("end orders", [o.status_string() for o in engine.cache.orders()])
    say("end positions", [str(p) for p in engine.cache.positions()])
    say("iteration", engine.iteration)
    engine.dispose()


for m in ("sub_then_stop", "stop_then_sub", "stop_then_order", "stop_no_return", "two", "actor"):
    try:
        run(m)
    except Exception as exc:  # noqa: BLE001
        say("ERROR", type(exc).__name__, exc)
