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
"""black-box probe, part 17: which bars reach an indicator registered for a bar type (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.indicators import SimpleMovingAverage  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
EXT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
INT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL")
ASK = BarType.from_str("EUR/USD.SIM-1-MINUTE-ASK-INTERNAL")
EXT2 = BarType.from_str("EUR/USD.SIM-2-MINUTE-BID-EXTERNAL")


class Probe(Strategy):
    def __init__(self, subs, regs):
        super().__init__()
        self.subs, self.regs = subs, regs
        self.ind = {r: SimpleMovingAverage(1) for r in regs}
        self.counts = {r: 0 for r in regs}

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        for s in self.subs:
            self.subscribe_bars(s)
        for r in self.regs:
            self.register_indicator_for_bars(r, self.ind[r])

    def on_bar(self, bar):
        vals = {str(r).split("-", 1)[1]: (self.ind[r].value if self.ind[r].initialized else None, self.ind[r].count)
                for r in self.regs}
        print("  on_bar", str(bar.bar_type).split("-", 1)[1], bar.close, vals)


def run(label, subs, regs, ext_types=(EXT,)):
    print("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for i in range(9):
        ts = T0 + i * 20_000_000_000 + 1_000_000_000
        x = 1.1 + i * 0.0001
        data.append(QuoteTick(INST.id, Price(x, 5), Price(x + 0.0001, 5), Quantity.from_int(1000000),
                              Quantity.from_int(1000000), ts, ts))
    for bt in ext_types:
        for k in range(3):
            ts = T0 + (k + 1) * MIN
            c = 1.2 + k * 0.001 + (0.0005 if bt == EXT2 else 0)
            data.append(Bar(bt, Price(c, 5), Price(c, 5), Price(c, 5), Price(c, 5), Quantity.from_int(5), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe(subs, regs))
    engine.run()
    engine.dispose()


run("sub EXT reg EXT", [EXT], [EXT])
run("sub INT reg EXT", [INT], [EXT])
run("sub EXT+INT reg INT", [EXT, INT], [INT])
run("sub EXT+INT reg EXT+INT", [EXT, INT], [EXT, INT])
run("sub INT+ASK reg ASK", [INT, ASK], [ASK])
run("sub EXT+EXT2 reg EXT2", [EXT, EXT2], [EXT2], ext_types=(EXT, EXT2))
run("no sub reg EXT", [], [EXT])
