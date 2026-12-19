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
"""black-box probe, part 10: orders submitted from a timer-driven bar (internal time bar) and from an external bar -
when and at which price do they fill; a market order larger than the book size (several levels?)"""
import sys
sys.path.insert(0, sys.argv[1])

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as P  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

FX = P.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
INT = BarType.from_str("EUR/USD.SIM-1-MINUTE-MID-INTERNAL")
EXT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")


class S(Strategy):
    def __init__(self):
        super().__init__()
        self.nb = 0
        self.nq = 0

    def t(self):
        return f"{(self.clock.timestamp_ns() - T0) / 1e9:>6.1f}s"

    def on_start(self):
        self.subscribe_quote_ticks(FX.id)
        self.subscribe_trade_ticks(FX.id)
        self.subscribe_bars(INT)
        self.subscribe_bars(EXT)

    def on_bar(self, bar):
        self.nb += 1
        print(self.t(), "bar", self.nb, str(bar.bar_type)[12:], bar.close)
        f = self.order_factory
        if self.nb == 1:     # internal 60 s
            self.submit_order(f.market(FX.id, OrderSide.BUY, Quantity.from_int(100000)))
        elif self.nb == 4:   # external at 120 s
            self.submit_order(f.market(FX.id, OrderSide.SELL, Quantity.from_int(100000)))
        elif self.nb == 5:
            self.submit_order(f.market(FX.id, OrderSide.BUY, Quantity.from_int(3000000)))

    def on_quote_tick(self, q):
        self.nq += 1
        print(self.t(), "quote", q.bid_price, q.bid_size)
        if self.nq == 9:
            self.submit_order(self.order_factory.market(FX.id, OrderSide.SELL, Quantity.from_int(2000000)))

    def on_trade_tick(self, t):
        print(self.t(), "trade", t.price, t.size)

    def on_order_filled(self, e):
        print(self.t(), "   FILLED", e.order_side, e.last_qty, e.last_px, e.liquidity_side)


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(FX)
quotes, trades, ext = [], [], []
k = 0
for m in range(4):
    for j, x in enumerate((1.1000, 1.1010, 1.0990, 1.1005)):
        k += 1
        ts = T0 + (m + 1) * MIN - (4 - j) * 100_000_000
        p = FX.make_price(x + m * 0.001)
        quotes.append(QuoteTick(FX.id, p, p, Quantity.from_int(1000000), Quantity.from_int(1000000), ts, ts))
        trades.append(TradeTick(FX.id, p, Quantity.from_int(7), AggressorSide.BUYER, TradeId(str(k)), ts, ts))
    ts = T0 + (m + 1) * MIN
    p = FX.make_price(1.2 + m * 0.001)
    ext.append(Bar(EXT, p, p, p, p, Quantity.from_int(9), ts, ts))
engine.add_data(quotes)
engine.add_data(trades)
engine.add_data(ext)
engine.add_strategy(S())
engine.run()
engine.dispose()
