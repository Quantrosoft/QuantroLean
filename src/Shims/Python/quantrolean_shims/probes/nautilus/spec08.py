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
"""black-box probe, part 8: make_qty rounding, internal bar aggregation with gaps, margin, status strings, ids"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.model.currencies import USD, USDT  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as P  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

FX = P.default_fx_ccy("EUR/USD")
BTC = P.btcusdt_binance()
for v in (1234.5, 1235.5, 2.5, 3.5, 1.5, 1234.51, Decimal("2.5"), Decimal("3.5"), 1e-10):
    try:
        print("make_qty", repr(v), FX.make_qty(v), FX.make_qty(v, round_down=True))
    except Exception as e:  # noqa: BLE001
        print("make_qty", repr(v), "!", e)
for v in (0.0000005, 0.0000015, 0.0000025, 0.1234565, 0.12345650001):
    try:
        print("btc make_qty", repr(v), BTC.make_qty(v), BTC.make_qty(v, round_down=True))
    except Exception as e:  # noqa: BLE001
        print("btc make_qty", repr(v), "!", e)
for v in (1.000005, 1.000015, 1.000025, 1.000035):
    print("make_price", repr(v), FX.make_price(v))

MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)


class S(Strategy):
    def __init__(self, config=None):
        super().__init__(config)
        self.n = 0

    def on_start(self):
        print("ids", self.id, self.trader_id, self.config.strategy_id, self.config.order_id_tag)
        self.subscribe_quote_ticks(FX.id)
        self.subscribe_trade_ticks(FX.id)
        for b in ("1-MINUTE-BID-INTERNAL", "1-MINUTE-LAST-INTERNAL", "2-MINUTE-ASK-INTERNAL",
                  "3-TICK-BID-INTERNAL", "1-MINUTE-BID-EXTERNAL"):
            self.subscribe_bars(BarType.from_str(f"EUR/USD.SIM-{b}"))

    def on_bar(self, bar):
        print(f"{self.clock.timestamp_ns() - T0:>14} bar", bar)

    def on_quote_tick(self, t):
        self.n += 1
        acc = self.portfolio.account(Venue("SIM"))
        print(f"{self.clock.timestamp_ns() - T0:>14} quote {self.n}", t.bid_price, "| total", acc.balance_total(USD),
              "free", acc.balance_free(USD), "locked", acc.balance_locked(USD))
        if self.n == 2:
            self.submit_order(self.order_factory.market(FX.id, OrderSide.BUY, Quantity.from_int(100000)))
        if self.n == 3:
            print("margins", acc.margins_init(), acc.margins_maint())
            self.submit_order(self.order_factory.limit(FX.id, OrderSide.SELL, Quantity.from_int(100000),
                                                       FX.make_price(1.2)))
        if self.n == 4:
            o = self.cache.orders_open()[0]
            print("open order", o.status_string(), o.status, o.side_string(), o.type_string(), o.is_open, o.is_closed)
            self.cancel_order(o)
            self.submit_order(self.order_factory.market(FX.id, OrderSide.BUY, Quantity.from_int(100)))   # < min qty
            self.submit_order(self.order_factory.market(FX.id, OrderSide.BUY, Quantity.from_str("1000.5")))

    def on_trade_tick(self, t):
        print(f"{self.clock.timestamp_ns() - T0:>14} trade", t)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderDenied", "OrderRejected", "OrderCanceled"):
            print(f"{self.clock.timestamp_ns() - T0:>14} event", e)


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(FX)
data = []
# quotes at 10 s, 20 s, 50 s, then a gap until 250 s, then 260 s
for k, s in enumerate((10, 20, 50, 250, 260, 270)):
    ts = T0 + s * 1_000_000_000
    p = FX.make_price(1.1 + k * 0.0001)
    data.append(QuoteTick(FX.id, p, p, Quantity.from_int(1000000), Quantity.from_int(1000000), ts, ts))
    data.append(TradeTick(FX.id, p, Quantity.from_int(5), AggressorSide.BUYER, TradeId(str(k)), ts, ts))
bt_ext = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
for m in (1, 2, 5):
    ts = T0 + m * MIN
    p = FX.make_price(1.2)
    data.append(Bar(bt_ext, p, p, p, p, Quantity.from_int(7), ts, ts))
engine.add_data(data)
engine.add_strategy(S())
engine.run()
for o in engine.cache.orders():
    print("order", o.client_order_id, o.status_string(), o.type_string(), o.side_string(), o.quantity, o.filled_qty,
          o.avg_px)
acc = engine.portfolio.account(Venue("SIM"))
print("account", acc.balance_total(USD), acc.balance_free(USD), acc.balance_locked(USD), type(acc).__name__)
print("positions", [(str(p.id), p.side, str(p.quantity), p.is_open) for p in engine.cache.positions()])
engine.dispose()
