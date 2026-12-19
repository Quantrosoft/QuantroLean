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
"""black-box probe, part 33 (part 32 with sizes that separate the rounding rules): volume of internal MID bars
with half sizes (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import BarType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)


class Probe(Strategy):
    def on_start(self):
        for kind in ("MID", "BID", "ASK"):
            self.subscribe_bars(BarType.from_str(f"EUR/USD.SIM-1-MINUTE-{kind}-INTERNAL"))
            self.subscribe_bars(BarType.from_str(f"EUR/USD.SIM-2-TICK-{kind}-INTERNAL"))

    def on_bar(self, bar):
        print(bar.bar_type, repr(bar.volume), bar.volume.precision, repr(bar.close), bar.close.precision)


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD)
engine.add_instrument(INST)
sizes = [(1, 2), (1, 2), (2, 3), (2, 1), (0, 1), (0, 1)]
data = []
for i, (bs, a_s) in enumerate(sizes):
    ts = T0 + i * 20_000_000_000 + 1_000_000_000
    data.append(QuoteTick(INST.id, Price(1.10000 + i / 1e5, 5), Price(1.10011 + i / 1e5, 5), Quantity(bs, 0),
                          Quantity(a_s, 0), ts, ts))
engine.add_data(data)
engine.add_strategy(Probe())
engine.run()
engine.dispose()
