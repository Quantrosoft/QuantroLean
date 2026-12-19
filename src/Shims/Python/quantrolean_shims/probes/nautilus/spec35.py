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
"""spec35: composite bar types (A@B): the bar type the delivered bars carry, its text, equality and hash against the
standard and the composite type, is_composite / standard / composite, which handler subscriptions see them
(argv[1] = site path)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
EXT1 = BarType.from_str("EUR/USD.SIM-1-MINUTE-LAST-EXTERNAL")
STD5 = BarType.from_str("EUR/USD.SIM-5-MINUTE-LAST-INTERNAL")
COMP5 = BarType.from_str("EUR/USD.SIM-5-MINUTE-LAST-INTERNAL@1-MINUTE-EXTERNAL")


def say(*a):
    print(*a, flush=True)


def show(label, bt):
    say(label, str(bt), repr(bt), "composite", bt.is_composite(), "standard", str(bt.standard()),
        "composite()", str(bt.composite()))


show("STD5", STD5)
show("COMP5", COMP5)
show("EXT1", EXT1)
say("COMP5 == STD5", COMP5 == STD5, "hash equal", hash(COMP5) == hash(STD5))
say("COMP5.standard() == STD5", COMP5.standard() == STD5)
say("in set", COMP5 in {STD5}, STD5 in {COMP5})


class Probe(Strategy):
    def __init__(self, subs, tag="A"):
        super().__init__()
        self.subs = subs
        self.tag = tag

    def on_start(self):
        for b in self.subs:
            self.subscribe_bars(b)

    def on_bar(self, bar):
        bt = bar.bar_type
        say(self.tag, "bar", (bar.ts_event - T0) // MIN, (bar.ts_init - T0) // MIN, str(bt), "==STD5", bt == STD5,
            "==COMP5", bt == COMP5, "is_composite", bt.is_composite(), "ohlc", bar.open, bar.high, bar.low,
            bar.close, "v", bar.volume)
        match bt:
            case Probe.STD:
                say("  match STD5")
            case Probe.COMP:
                say("  match COMP5")
            case _:
                say("  match none")


Probe.STD = STD5
Probe.COMP = COMP5


def run(label, subs, other=None, quotes=False):
    say("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=True)
    engine.add_instrument(INST)
    data = []
    for i in range(12):
        c = 1.1 + i * 0.0001
        ts = T0 + (i + 1) * MIN
        data.append(Bar(EXT1, Price(c, 5), Price(c + 0.0002, 5), Price(c - 0.0002, 5), Price(c, 5),
                        Quantity.from_int(3), ts, ts))
    if quotes:
        from nautilus_trader.model.data import QuoteTick
        for i in range(36):
            px = 1.2 + i * 0.0001
            ts = T0 + 20_000_000_000 * (i + 1) + 1
            data.append(QuoteTick(INST.id, Price(px, 5), Price(px + 0.0001, 5), Quantity.from_int(7),
                                  Quantity.from_int(7), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe(subs))
    if other:
        engine.add_strategy(Probe(other, "B"))
    try:
        engine.run()
    except Exception as exc:  # noqa: BLE001
        say("run raised", type(exc).__name__, exc)
    engine.dispose()


run("composite only", [COMP5])
run("1m and composite", [EXT1, COMP5])
run("standard internal only", [STD5])
run("composite A, standard B", [COMP5], [STD5])
run("composite A, 1m B", [COMP5], [EXT1])
run("composite with quotes fed", [COMP5], None, True)
run("composite subscribed twice", [COMP5, COMP5])
COMPB = BarType.from_str("EUR/USD.SIM-5-MINUTE-BID-INTERNAL@1-MINUTE-EXTERNAL")
run("bid composite, last bars and quotes fed", [COMPB], None, True)
run("bid composite and bid internal, quotes fed", [COMPB], [BarType.from_str("EUR/USD.SIM-5-MINUTE-BID-INTERNAL")], True)
