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
"""black-box probe, part 9: is a fill synchronous inside submit_order, touch fills of limits, marketable limits, stops
beyond the market, trade ticks and matching, modify_order, close_position, orders before any quote"""
import sys
sys.path.insert(0, sys.argv[1])

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as P  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

FX = P.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
Q = Quantity.from_int(100000)
PX = [1.1000, 1.1000, 1.0990, 1.0985, 1.0990, 1.1010, 1.1020, 1.1000, 1.1000, 1.0995, 1.1030, 1.1030]
TRADE_ONLY = {8}     # at these steps only a trade tick, no quote


class S(Strategy):
    def __init__(self):
        super().__init__()
        self.n = 0

    def t(self):
        return f"{(self.clock.timestamp_ns() - T0) // 1_000_000_000:>4}s"

    def pos(self):
        return f"net={self.portfolio.net_position(FX.id)} open_orders={len(self.cache.orders_open())}"

    def on_start(self):
        print(self.t(), "start", self.pos())
        o = self.order_factory.market(FX.id, OrderSide.BUY, Q)
        self.submit_order(o)
        print(self.t(), "after submit before any quote:", o.status_string(), self.pos())
        self.subscribe_quote_ticks(FX.id)
        self.subscribe_trade_ticks(FX.id)

    def on_quote_tick(self, tick):
        self.step(tick, "quote")

    def on_trade_tick(self, tick):
        self.step(tick, "trade")

    def step(self, tick, kind):
        self.n += 1
        px = getattr(tick, "bid_price", None) or tick.price
        print(self.t(), f"{kind} {self.n} px={px}", self.pos())
        f = self.order_factory
        if self.n == 1:
            o = f.market(FX.id, OrderSide.BUY, Q)
            self.submit_order(o)
            print(self.t(), "  sync after market submit:", o.status_string(), self.pos())
            lim = f.limit(FX.id, OrderSide.SELL, Q, FX.make_price(1.0990))    # marketable sell limit
            self.submit_order(lim)
            print(self.t(), "  sync after marketable limit:", lim.status_string(), self.pos())
            self.touch = f.limit(FX.id, OrderSide.BUY, Q, FX.make_price(1.0990))   # touched at step 3
            self.submit_order(self.touch)
            self.stop_beyond = f.stop_market(FX.id, OrderSide.SELL, Q, FX.make_price(1.1005))  # already beyond
            self.submit_order(self.stop_beyond)
            print(self.t(), "  sync after stop beyond:", self.stop_beyond.status_string(), self.pos())
        elif self.n == 4:
            self.modify = f.limit(FX.id, OrderSide.SELL, Q, FX.make_price(1.1050))
            self.submit_order(self.modify)
        elif self.n == 5:
            self.modify_order(self.modify, price=FX.make_price(1.1005))
            print(self.t(), "  sync after modify:", self.modify.status_string(), self.modify.price, self.pos())
        elif self.n == 7:
            self.tl = f.limit(FX.id, OrderSide.BUY, Q, FX.make_price(1.1000))   # trade-only tick at 1.1000 next
            self.submit_order(self.tl)
        elif self.n == 10:
            for p in self.cache.positions_open():
                self.close_position(p)
                print(self.t(), "  sync after close_position:", self.pos())

    def on_event(self, e):
        name = type(e).__name__
        if name.startswith("Order") and name not in ("OrderInitialized", "OrderSubmitted"):
            extra = f" px={e.last_px} liq={e.liquidity_side}" if name == "OrderFilled" else ""
            reason = f" reason={e.reason}" if hasattr(e, "reason") else ""
            print(self.t(), "    event", name, str(e.client_order_id)[-2:], extra, reason)


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(FX)
data = []
for k, x in enumerate(PX):
    ts = T0 + (k + 1) * 10_000_000_000
    p = FX.make_price(x)
    if k not in TRADE_ONLY:
        data.append(QuoteTick(FX.id, p, p, Quantity.from_int(1000000), Quantity.from_int(1000000), ts, ts))
    data.append(TradeTick(FX.id, p, Quantity.from_int(5), AggressorSide.BUYER, TradeId(str(k)), ts, ts))
engine.add_data(data)
engine.add_strategy(S())
engine.run()
for o in engine.cache.orders():
    print("order", str(o.client_order_id)[-2:], o.status_string(), o.type_string(), o.side_string(), o.avg_px,
          [type(e).__name__ for e in o.events])
engine.dispose()
