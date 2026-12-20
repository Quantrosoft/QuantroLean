# MIT License
#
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
"""black-box probe, part 71: dispose after a streaming run, after a run that raised and after end(); the error a data
handler logs (argv[1] = site)"""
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

NS = 10 ** 9
EU = TestInstrumentProvider.default_fx_ccy("EUR/USD")


class P(Strategy):
    def __init__(self, fail):
        super().__init__()
        self.fail = fail

    def on_start(self):
        self.subscribe_quote_ticks(EU.id)

    def on_quote_tick(self, t):
        if self.fail:
            raise ValueError("boom")

    def on_stop(self):
        print("    on_stop", flush=True)

    def on_dispose(self):
        print("    on_dispose", flush=True)


def make(fail=False):
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR", log_colors=False)))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(10000, USD)], base_currency=USD)
    e.add_instrument(EU)
    e.add_data([QuoteTick(EU.id, Price(1.1, 5), Price(1.10002, 5), Quantity(10 ** 6, 0), Quantity(10 ** 6, 0),
                          60 * NS, 60 * NS)])
    p = P(fail)
    e.add_strategy(p)
    return e, p


def states(e, p, what):
    sys.stdout.flush()
    print(f"    {what}: strategy {p.state.name} trader {e.trader.state.name} "
          f"data {e.kernel.data_engine.state.name} risk {e.kernel.risk_engine.state.name} "
          f"exec {e.kernel.exec_engine.state.name}", flush=True)


print("A streaming run, dispose", flush=True)
e, p = make()
e.run(streaming=True)
states(e, p, "after run")
e.dispose()
states(e, p, "after dispose")

print("B run raised, dispose", flush=True)
e, p = make(fail=True)
try:
    e.run()
except Exception as ex:  # noqa: BLE001
    sys.stdout.flush()
    print(f"    run ! {type(ex).__name__} {ex}", flush=True)
states(e, p, "after run")
e.dispose()
states(e, p, "after dispose")

print("C streaming run, end, dispose", flush=True)
e, p = make()
e.run(streaming=True)
e.end()
states(e, p, "after end")
e.dispose()
states(e, p, "after dispose")
print("end", flush=True)
