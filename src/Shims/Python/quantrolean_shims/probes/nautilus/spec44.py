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
"""black-box probe, part 44: MARKET_TO_LIMIT orders on an L1 book whose top size is smaller than the order - the
events and order state at the arrival, while the rest rests away from the market, when the market comes back, and
a cancel / modify of a resting rest; a market order larger than the top size for comparison (argv[1] = site)"""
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
STATE = ["status", "price", "quantity", "filled_qty", "leaves_qty", "avg_px", "venue_order_id", "is_open",
         "is_closed", "is_inflight", "liquidity_side", "ts_accepted", "event_count"]


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


def clean(s):
    s = re.sub(r"event_id=[0-9a-f-]+", "E", str(s))
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    s = re.sub(r"T-[0-9a-f]+-(\d+)", r"T-\1", s)
    return s


def state(o):
    out = []
    for f in STATE:
        try:
            out.append(f"{f}={getattr(o, f)!r}")
        except Exception as e:  # noqa: BLE001
            out.append(f"{f}=!{type(e).__name__}:{e}")
    return clean(", ".join(out))


class Probe(Strategy):
    def __init__(self):
        super().__init__()
        self.n = 0
        self.o = {}

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000:>7} {what}: {clean(obj)[:1200]}")

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, tick):
        self.n += 1
        f = self.order_factory
        self.say(f"tick {self.n}", (tick.bid_price, tick.ask_price, tick.bid_size, tick.ask_size))
        if self.n == 1:
            self.o = {"mtl_buy": f.market_to_limit(INST.id, OrderSide.BUY, q(12000)),
                      "mtl_sell": f.market_to_limit(INST.id, OrderSide.SELL, q(3000)),
                      "mkt_buy": f.market(INST.id, OrderSide.BUY, q(9000))}
            for k in ("mtl_buy", "mtl_sell", "mkt_buy"):
                self.submit_order(self.o[k])
                self.say(f"submitted {k}", state(self.o[k]))
        elif self.n == 2:
            self.o["mtl_buy2"] = f.market_to_limit(INST.id, OrderSide.BUY, q(8000))
            self.submit_order(self.o["mtl_buy2"])
        elif self.n == 4:
            if self.o["mtl_buy2"].is_open:
                self.modify_order(self.o["mtl_buy2"], quantity=q(6000))
        elif self.n == 5:
            if self.o["mtl_buy2"].is_open:
                self.cancel_order(self.o["mtl_buy2"])
        for k, o in self.o.items():
            self.say(f"state {k}", state(o))
        self.say("open", sorted(str(o.client_order_id)[-2:] for o in self.cache.orders_open()))

    def on_event(self, event):
        self.say("ev", repr(event))

    def on_stop(self):
        for k, o in self.o.items():
            self.say(f"events {k}", [type(e).__name__ for e in o.events])
        pos = self.cache.positions()
        self.say("positions", [(str(x.side), str(x.quantity), str(x.avg_px_open)) for x in pos])


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(100000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(INST)
data = []
#                bid      ask      bid size  ask size
for i, (b, a, bs, az) in enumerate([(1.10000, 1.10010, 2000, 5000),
                                    (1.10020, 1.10030, 4000, 3000),
                                    (1.10000, 1.10010, 4000, 4000),
                                    (1.10040, 1.10050, 4000, 2000),
                                    (1.10040, 1.10050, 4000, 2000),
                                    (1.10010, 1.10020, 4000, 9000)]):
    ts = T0 + i * 20_000_000_000 + 1_000_000_000
    data.append(QuoteTick(INST.id, p(b), p(a), q(bs), q(az), ts, ts))
engine.add_data(data)
engine.add_strategy(Probe())
engine.run()
engine.dispose()
