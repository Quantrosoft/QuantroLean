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
"""black-box probe, part 46: Cache.price(instrument_id, PriceType) for LAST / MID / BID / ASK / MARK while the engine
is fed EXTERNAL bars of one price type (LAST, BID, ASK, MID) with and without quote ticks and trade ticks, asked in
on_bar, on_quote_tick and on_trade_tick; Cache.prices(LAST / MID) alike (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, PriceType  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
KINDS = (PriceType.LAST, PriceType.MID, PriceType.BID, PriceType.ASK, PriceType.MARK)


def run(bar_side, quotes, trades):
    inst = TestInstrumentProvider.default_fx_ccy("EUR/USD")
    bt = BarType.from_str(f"EUR/USD.SIM-1-MINUTE-{bar_side}-EXTERNAL")

    class P(Strategy):
        def on_start(self):
            self.subscribe_bars(bt)
            if quotes:
                self.subscribe_quote_ticks(inst.id)
            if trades:
                self.subscribe_trade_ticks(inst.id)

        def show(self, where):
            out = []
            for k in KINDS:
                try:
                    out.append(f"{k.name}={self.cache.price(inst.id, k)}")
                except Exception as e:  # noqa: BLE001
                    out.append(f"{k.name}=!{type(e).__name__}")
            for k in (PriceType.LAST, PriceType.MID):
                out.append(f"prices({k.name})={sorted((str(i), str(p)) for i, p in self.cache.prices(k).items())}")
            print("   ", where, " ".join(out))

        def on_bar(self, b):
            self.show(f"bar {b.close} ts {b.ts_event // NS}")

        def on_quote_tick(self, t):
            self.show(f"quote {t.bid_price}/{t.ask_price} ts {t.ts_event // NS}")

        def on_trade_tick(self, t):
            self.show(f"trade {t.price} ts {t.ts_event // NS}")

    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=True)
    e.add_instrument(inst)
    data = []
    for i in range(3):
        t0 = (i + 1) * 60 * NS
        c = 1.1 + i * 0.001
        data.append(Bar(bt, Price(c - 0.0002, 5), Price(c + 0.0004, 5), Price(c - 0.0004, 5), Price(c, 5),
                        Quantity.from_int(1000), t0, t0))
        if quotes:
            data.append(QuoteTick(inst.id, Price(c + 0.0001, 5), Price(c + 0.0003, 5), Quantity.from_int(10 ** 6),
                                  Quantity.from_int(10 ** 6), t0 + 10 * NS, t0 + 10 * NS))
        if trades:
            data.append(TradeTick(inst.id, Price(c + 0.0002, 5), Quantity.from_int(1000), AggressorSide.BUYER,
                                  TradeId(f"T{i}"), t0 + 20 * NS, t0 + 20 * NS))
    e.add_data(data)
    e.add_strategy(P())
    print("bars", bar_side, "quotes", quotes, "trades", trades)
    e.run()
    e.dispose()


for side in ("LAST", "BID", "ASK", "MID"):
    for quotes, trades in ((False, False), (True, False), (False, True), (True, True)):
        run(side, quotes, trades)
