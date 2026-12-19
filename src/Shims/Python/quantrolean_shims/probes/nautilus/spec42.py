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
"""spec42: timer events over a data gap - the events of every timer up to the next data time are made at once (a timer
canceled in a callback still fires them), timers and alerts set in a callback, ties in (time, name) order
(argv[1] = site path)"""
import datetime as dt
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
SEC = 1_000_000_000
T0 = 1_700_000_000_000_000_000


def say(*a):
    print(*a, flush=True)


def tryit(label, f):
    try:
        f()
        say(" ", label, "ok")
    except Exception as e:  # noqa: BLE001
        say(" ", label, "raised", type(e).__name__, str(e)[:120])


class P(Strategy):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.n = {}

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.clock.set_timer("g", dt.timedelta(seconds=2), callback=self.cb)
        self.clock.set_timer("h", dt.timedelta(seconds=3), callback=self.cb)

    def on_quote_tick(self, t):
        say("quote", (t.ts_event - T0) / SEC)

    def alert(self, name, secs):
        self.clock.set_time_alert(name, self.clock.utc_now() + dt.timedelta(seconds=secs), callback=self.cb)

    def cb(self, e):
        name = e.name
        self.n[name] = self.n.get(name, 0) + 1
        say(name, (e.ts_event - T0) / SEC, "now", (self.clock.timestamp_ns() - T0) / SEC, "names",
            self.clock.timer_names)
        first = self.n[name] == 1
        if self.mode == "a" and name == "g" and first:
            tryit("cancel h", lambda: self.clock.cancel_timer("h"))
            tryit("set m every 2", lambda: self.clock.set_timer("m", dt.timedelta(seconds=2), callback=self.cb))
            tryit("set alert k at 6", lambda: self.clock.set_time_alert(
                "k", self.clock.utc_now() + dt.timedelta(seconds=3), callback=self.cb))
            tryit("set alert z at 3 (now)", lambda: self.clock.set_time_alert(
                "z", self.clock.utc_now(), callback=self.cb))
        if self.mode == "a" and name == "m" and first:
            tryit("cancel m", lambda: self.clock.cancel_timer("m"))
        if self.mode == "b" and name == "g" and first:
            tryit("cancel g", lambda: self.clock.cancel_timer("g"))
            tryit("set g again every 3", lambda: self.clock.set_timer("g", dt.timedelta(seconds=3), callback=self.cb))
        if self.mode == "d" and name == "g" and first:
            tryit("set alert a at 4", lambda: self.alert("a", 1))
            tryit("set alert zz at 5", lambda: self.alert("zz", 2))
            tryit("set alert b at 5", lambda: self.alert("b", 2))
            tryit("set alert c at 11", lambda: self.alert("c", 8))
            tryit("set alert d at 10.5", lambda: self.alert("d", 7.5))
        if self.mode == "c" and name == "h" and first:
            tryit("cancel_timers", lambda: self.clock.cancel_timers())


def run(mode):
    say("=====", mode)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(1_000_000, USD)], base_currency=USD)
    e.add_instrument(INST)
    data = []
    for i, sec in enumerate([1, 11, 12]):
        ts = T0 + sec * SEC
        data.append(QuoteTick(INST.id, Price(1.1, 5), Price(1.1002, 5), Quantity.from_int(1), Quantity.from_int(1),
                              ts, ts))
    e.add_data(data)
    e.add_strategy(P(mode))
    try:
        e.run()
    except Exception as exc:  # noqa: BLE001
        say("run raised", type(exc).__name__, str(exc)[:150])
    e.dispose()


for m in ("a", "b", "c", "d"):
    run(m)
