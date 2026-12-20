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
"""black-box probe, part 86: nautilus_trader.model.data.OptionGreeks - construction with all, keyword and missing
arguments, None / int / str for the optional values, wrong types; every attribute, repr, str, equality, hashing,
fully_qualified_name, is_signal, the convention argument; the Actor / Strategy members named for greeks. Found on 3
corpus files whose library imports it. (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.common.actor import Actor  # noqa: E402
from nautilus_trader.core.data import Data  # noqa: E402
from nautilus_trader.model.data import OptionGreeks  # noqa: E402
from nautilus_trader.model.identifiers import InstrumentId  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

IID = InstrumentId.from_str("BTC-27DEC26-100000-C.DERIBIT")
ATTRS = ["instrument_id", "delta", "gamma", "vega", "theta", "rho", "mark_iv", "bid_iv", "ask_iv", "underlying_price",
         "open_interest", "ts_event", "ts_init", "convention", "is_signal"]


def show(tag, make):
    try:
        g = make()
    except Exception as e:  # noqa: BLE001
        print(tag, "ERR", type(e).__name__, str(e)[:160])
        return None
    print(tag, "repr", repr(g))
    print(tag, "str", str(g))
    for a in ATTRS:
        try:
            v = getattr(g, a)
            v = v() if callable(v) else v
            print("  ", a, type(v).__name__, repr(v))
        except Exception as e:  # noqa: BLE001
            print("  ", a, "ERR", type(e).__name__, str(e)[:100])
    return g


print("is Data", issubclass(OptionGreeks, Data), "fqn", OptionGreeks.fully_qualified_name())
print("members", sorted(m for m in dir(OptionGreeks) if not m.startswith("_")))
g1 = show("full", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, 0.55, 0.54, 0.56, 98000.0, 1234.0, 10, 20))
g2 = show("same", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, 0.55, 0.54, 0.56, 98000.0, 1234.0, 10, 20))
show("nones", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, None, None, None, None, None, 10, 20))
show("ints", lambda: OptionGreeks(IID, 1, 0, 2, -1, 0, 1, 2, 3, 4, 5, 10, 20))
show("keywords", lambda: OptionGreeks(instrument_id=IID, delta=0.1, gamma=0.2, vega=0.3, theta=0.4, rho=0.5,
                                      mark_iv=None, bid_iv=None, ask_iv=None, underlying_price=None,
                                      open_interest=None, ts_event=1, ts_init=2))
show("missing", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75))
show("str delta", lambda: OptionGreeks(IID, "x", 0.01, 12.5, -3.25, 0.75, None, None, None, None, None, 10, 20))
show("str iv", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, "x", None, None, None, None, 10, 20))
show("neg ts", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, None, None, None, None, None, -1, 20))
show("str id", lambda: OptionGreeks("BTC.X", 0.5, 0.01, 12.5, -3.25, 0.75, None, None, None, None, None, 10, 20))
show("conv None", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, None, None, None, None, None, 10, 20,
                                       convention=None))
show("conv str", lambda: OptionGreeks(IID, 0.5, 0.01, 12.5, -3.25, 0.75, None, None, None, None, None, 10, 20,
                                      convention="x"))
if g1 is not None and g2 is not None:
    print("eq", g1 == g2, "is", g1 is g2)
    try:
        print("hash eq", hash(g1) == hash(g2))
    except Exception as e:  # noqa: BLE001
        print("hash ERR", type(e).__name__, str(e)[:100])
    try:
        g1.delta = 0.9
        print("set delta", g1.delta)
    except Exception as e:  # noqa: BLE001
        print("set ERR", type(e).__name__, str(e)[:100])
print("actor", sorted(m for m in dir(Actor) if "greek" in m.lower()))
print("strategy", sorted(m for m in dir(Strategy) if "greek" in m.lower()))

# the topic subscribe_option_greeks adds, a reading published there reaching on_option_greeks, the unsubscribe
from decimal import Decimal  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType  # noqa: E402
from nautilus_trader.model.objects import Money  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

INST = TestInstrumentProvider.btcusdt_perp_binance()


class P(Strategy):
    def on_start(self):
        before = set(self.msgbus.topics())
        self.subscribe_option_greeks(INST.id)
        print("new topics", sorted(set(self.msgbus.topics()) - before))
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, t):
        g = OptionGreeks(INST.id, 0.5, 0.01, 1.0, -1.0, 0.1, None, None, None, None, None, t.ts_event, t.ts_init)
        for topic in sorted(self.msgbus.topics()):
            if "greek" in topic.lower():
                self.msgbus.publish(topic, g)
                print("published on", topic)

    def on_option_greeks(self, g):
        print("on_option_greeks", g)

    def on_stop(self):
        before = set(self.msgbus.topics())
        self.unsubscribe_option_greeks(INST.id)
        print("gone topics", sorted(before - set(self.msgbus.topics())))


eng = BacktestEngine(config=BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
eng.add_venue(venue=INST.id.venue, oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
              starting_balances=[Money(1_000_000, USDT)], base_currency=USDT, default_leverage=Decimal(10))
eng.add_instrument(INST)
eng.add_data([QuoteTick(INST.id, INST.make_price(100), INST.make_price(101), INST.make_qty(1), INST.make_qty(1),
                        10**9, 10**9)])
eng.add_strategy(P())
eng.run()
eng.dispose()
