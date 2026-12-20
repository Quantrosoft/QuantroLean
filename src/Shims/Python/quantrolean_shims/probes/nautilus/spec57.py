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
"""black-box probe, part 57: cash locks for an equity (no base currency) and locks above the balance (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, RiskEngineConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USD, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9


class L(Strategy):
    def __init__(self, inst, spec):
        super().__init__()
        self.inst = inst
        self.spec = spec
        self.n = 0

    def on_start(self):
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for side, q, p in self.spec:
                f = self.order_factory
                o = f.market(self.inst.id, side, Quantity.from_str(q)) if p is None else \
                    f.limit(self.inst.id, side, Quantity.from_str(q), Price.from_str(p))
                self.submit_order(o)
        acc = self.portfolio.account(self.inst.id.venue)
        print(f"    tick {self.n}", [(o.side.name, o.status.name, getattr(o.last_event, "reason", ""))
                                     for o in self.cache.orders()])
        print("     ", sorted(f"{c.code} total={b.total} locked={b.locked} free={b.free}"
                              for c, b in acc.balances().items()), "states", len(acc.events))


def run(title, inst, venue, balances, ticks, spec, bypass=False):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR"),
                                            risk_engine=RiskEngineConfig(bypass=bypass)))
    e.add_venue(venue=Venue(venue), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances, base_currency=None, bar_execution=False)
    e.add_instrument(inst)
    p, s = inst.price_precision, inst.size_precision
    e.add_data([QuoteTick(inst.id, Price(b, p), Price(a, p), Quantity(10 ** 6, s), Quantity(10 ** 6, s), ts * NS,
                          ts * NS) for ts, b, a in ticks])
    e.add_strategy(L(inst, spec))
    try:
        e.run()
    except Exception as ex:  # noqa: BLE001
        print("    run !", type(ex).__name__, str(ex)[:160])
    sys.stdout.flush()
    e.dispose()


EQ = TestInstrumentProvider.equity("AAPL", "XNAS")
print("equity", EQ.id, "base", getattr(EQ, "base_currency", "n/a"), "quote", EQ.quote_currency,
      "mult", EQ.multiplier, "size_prec", EQ.size_precision)
TE = [(60, 150.0, 150.02), (120, 150.1, 150.12), (180, 150.2, 150.22)]
run("E1 equity buy limit 10 @149", EQ, "XNAS", [Money(10000, USD)], TE, [(OrderSide.BUY, "10", "149.00")])
run("E2 equity sell limit 10 @151 (flat)", EQ, "XNAS", [Money(10000, USD)], TE, [(OrderSide.SELL, "10", "151.00")])
run("E3 equity market buy 10, then sell limit 10 @151", EQ, "XNAS", [Money(10000, USD)], TE,
    [(OrderSide.BUY, "10", None), (OrderSide.SELL, "10", "151.00")])
run("E4 equity market buy 70 (over cash)", EQ, "XNAS", [Money(10000, USD)], TE, [(OrderSide.BUY, "70", None)])
run("E5 equity market sell 10 (flat)", EQ, "XNAS", [Money(10000, USD)], TE, [(OrderSide.SELL, "10", None)])
BT = TestInstrumentProvider.btcusdt_binance()
TB = [(60, 95000.0, 95010.0), (120, 95100.0, 95110.0), (180, 95200.0, 95210.0)]
run("B1 bypassed: sell limit 2 BTC @96000 with 1 BTC", BT, "BINANCE", [Money(10000, USDT), Money(Decimal(1), BTC)],
    TB, [(OrderSide.SELL, "2.000000", "96000.00")], bypass=True)
run("B2 bypassed: buy limit 0.2 @94000 with 10000 USDT", BT, "BINANCE",
    [Money(10000, USDT), Money(Decimal(1), BTC)], TB, [(OrderSide.BUY, "0.200000", "94000.00")], bypass=True)
