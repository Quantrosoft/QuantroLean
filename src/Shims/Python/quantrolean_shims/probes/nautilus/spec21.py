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
"""black-box probe, part 21: handler order for order/position events, request_bars in a backtest, signals, msgbus,
exceptions in handlers, unknown instruments, close_position on a closed position (argv[1] = site)"""
import re
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
EXT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
MODE = sys.argv[2]


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


def clean(s):
    s = re.sub(r"event_id=[0-9a-f-]+", "E", str(s))
    s = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "U", s)
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    return s


class Probe(Strategy):
    def __init__(self):
        super().__init__()
        self.n = 0

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000:>7} {what}: {clean(obj)[:400]}")

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.subscribe_bars(EXT)
        if MODE == "basic":
            rid = self.request_bars(EXT, self.clock.utc_now())
            self.say("request_bars returned", repr(rid))
            self.subscribe_signal("sig")
            self.msgbus.subscribe("my.topic", lambda m: self.say("msgbus got", m))
            self.say("cache bars", (self.cache.bar_count(EXT), self.cache.bar(EXT)))

    def on_historical_data(self, data):
        self.say("on_historical_data", repr(data))

    def on_signal(self, signal):
        self.say("on_signal", (type(signal).__name__, repr(signal), signal.value, signal.ts_event))

    def on_data(self, data):
        self.say("on_data", repr(data))

    def on_bar(self, bar):
        self.say("on_bar", bar)
        if MODE == "raise_bar":
            raise ValueError("boom in on_bar")

    def on_quote_tick(self, tick):
        self.n += 1
        if MODE == "basic":
            if self.n == 1:
                self.submit_order(self.order_factory.market(INST.id, OrderSide.BUY, q(10000)))
                self.publish_signal("sig", 1.5)
                self.msgbus.publish("my.topic", {"a": 1})
            elif self.n == 2:
                pos = self.cache.positions_open()[0]
                self.close_position(pos)
                self.say("bars in cache", (self.cache.bar_count(EXT), self.cache.bar(EXT), self.cache.bar(EXT, 1)))
            elif self.n == 3:
                pos = self.cache.positions()[0]
                self.say("closing closed", pos.is_closed)
                self.close_position(pos)
                self.close_all_positions(INST.id)
                self.cancel_all_orders(INST.id)
            elif self.n == 4:
                try:
                    self.submit_order(self.order_factory.market(InstrumentId.from_str("XXX/USD.SIM"), OrderSide.BUY,
                                                                q(10000)))
                except Exception as e:  # noqa: BLE001
                    self.say("unknown instrument raised", repr(e))
        if MODE == "raise_tick" and self.n == 2:
            raise RuntimeError("boom in on_quote_tick")

    def on_order_filled(self, event):
        self.say("on_order_filled", type(event).__name__)

    def on_order_event(self, event):
        self.say("on_order_event", type(event).__name__)

    def on_order_accepted(self, event):
        self.say("on_order_accepted", type(event).__name__)

    def on_order_denied(self, event):
        self.say("on_order_denied", event.reason)

    def on_order_rejected(self, event):
        self.say("on_order_rejected", event.reason)

    def on_position_opened(self, event):
        self.say("on_position_opened", type(event).__name__)

    def on_position_event(self, event):
        self.say("on_position_event", type(event).__name__)

    def on_event(self, event):
        self.say("on_event", type(event).__name__)

    def on_stop(self):
        self.say("on_stop", self.n)


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(INST)
data = []
for i, x in enumerate([1.10000, 1.10010, 1.10030, 1.09990, 1.09950, 1.09900]):
    ts = T0 + i * 20_000_000_000 + 1_000_000_000
    data.append(QuoteTick(INST.id, p(x), p(x + 0.0001), q(1000000), q(1000000), ts, ts))
for k in range(2):
    ts = T0 + (k + 1) * MIN
    data.append(Bar(EXT, p(1.1), p(1.1), p(1.1), p(1.1), q(5), ts, ts))
engine.add_data(data)
engine.add_strategy(Probe())
try:
    engine.run()
    print("run returned normally")
except BaseException as e:  # noqa: BLE001
    print("run raised", type(e).__name__, e)
print("orders", [o.status_string() for o in engine.cache.orders()])
engine.dispose()
