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
"""black-box probe, part 16: flip accounting, stop() inside a handler, internal bars across gaps, external bars,
indicators registered for bars, strategy timers, the end of a run (argv[1] = site)"""
import sys
import warnings
from datetime import timedelta

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.indicators import ExponentialMovingAverage, SimpleMovingAverage  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
EXT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
INT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL")


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


def clean(s):
    import re
    s = re.sub(r"event_id=[0-9a-f-]+", "E", str(s))
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    s = re.sub(r"T-[0-9a-f]+-(\d+)", r"T-\1", s)
    return s.replace("trader_id=BACKTESTER-001, strategy_id=Probe-000, instrument_id=EUR/USD.SIM, ", "")


class Probe(Strategy):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.n = 0
        self.ema = ExponentialMovingAverage(3)
        self.sma = SimpleMovingAverage(2)

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000:>7} {what}: {clean(repr(obj))}")

    def on_start(self):
        self.say("on_start", (self.state, self.is_running))
        self.subscribe_quote_ticks(INST.id)
        if self.mode == "bars":
            self.subscribe_bars(EXT)
            self.subscribe_bars(INT)
            self.register_indicator_for_bars(EXT, self.ema)
            self.register_indicator_for_bars(EXT, self.sma)
            self.clock.set_timer("t30", timedelta(seconds=30))
            self.clock.set_time_alert("al", self.clock.utc_now() + timedelta(seconds=150),
                                      callback=lambda e: self.say("alert callback", e.name))

    def on_quote_tick(self, tick):
        self.n += 1
        self.say(f"tick {self.n}", f"{tick.bid_price}/{tick.ask_price}")
        f = self.order_factory
        if self.mode == "flip":
            if self.n == 1:
                self.submit_order(f.market(INST.id, OrderSide.BUY, q(100000)))
            elif self.n == 2:
                self.submit_order(f.market(INST.id, OrderSide.SELL, q(250000)))
            elif self.n == 3:
                self.submit_order(f.market(INST.id, OrderSide.BUY, q(50000)))
                self.submit_order(f.market(INST.id, OrderSide.BUY, q(3000000)))
            elif self.n == 4:
                self.submit_order(f.limit(INST.id, OrderSide.SELL, q(10000), p(1.20000)))
                self.say("stopping", "")
                self.stop()
                self.say("after stop", (self.state, self.is_running))
            elif self.n == 6:
                self.say("tick after stop?", "")

    def on_bar(self, bar):
        self.say("on_bar", (bar, self.ema.value if self.ema.initialized else None, self.ema.initialized,
                            self.sma.value if self.sma.initialized else None, self.indicators_initialized()))

    def on_event(self, event):
        self.say("on_event", event)

    def on_stop(self):
        self.say("on_stop", (self.state, len(self.cache.positions_open()), len(self.cache.orders_open())))

    def on_reset(self):
        self.say("on_reset", "")

    def on_dispose(self):
        self.say("on_dispose", "")


def run(mode, prices, gaps=(), ext_bars=()):
    print("=====", mode)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for i, x in enumerate(prices):
        if i in gaps:
            continue
        ts = T0 + i * 20_000_000_000 + 1_000_000_000
        data.append(QuoteTick(INST.id, p(x), p(x + 0.0001), q(1000000), q(1000000), ts, ts))
    for k, (o, h, low, c) in enumerate(ext_bars):
        ts = T0 + (k + 1) * MIN
        data.append(Bar(EXT, p(o), p(h), p(low), p(c), q(5), ts, ts))
    engine.add_data(data)
    s = Probe(mode)
    engine.add_strategy(s)
    engine.run()
    print("end state", s.state, "positions", [clean(repr(x)) for x in engine.cache.positions()],
          "account", engine.portfolio.account(Venue("SIM")).balance_total(USD))
    for ps in engine.cache.positions():
        print("pos", ps.side, ps.quantity, ps.avg_px_open, ps.avg_px_close, ps.realized_pnl, ps.realized_return,
              ps.commissions(), ps.peak_qty, ps.event_count, ps.is_open)
    engine.reset()
    print("after reset", s.state)
    engine.dispose()
    print("after dispose", s.state)


PR = [1.10000, 1.10010, 1.10030, 1.09990, 1.09950, 1.09900, 1.09980, 1.10050, 1.10100, 1.10020, 1.09970, 1.09940,
      1.10060, 1.10120, 1.10000]
run("flip", PR)
run("bars", PR, gaps=(3, 4, 5, 6, 7, 8), ext_bars=[(1.1, 1.101, 1.099, 1.1005), (1.1005, 1.102, 1.1, 1.1015),
                                                    (1.1015, 1.1016, 1.098, 1.0985), (1.0985, 1.099, 1.097, 1.0975),
                                                    (1.0975, 1.1, 1.097, 1.0995)])
