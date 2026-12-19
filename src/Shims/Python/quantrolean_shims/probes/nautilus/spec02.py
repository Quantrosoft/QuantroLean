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
"""black-box probe of the nautilus backtest engine: every strategy callback with the clock time and the event,
on a handful of hand-made quotes; market / limit / stop / bracket orders, a NETTING flip, close_all_positions"""
import sys
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import BarType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, TimeInForce  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)   # a minute boundary
PRICES = [1.10000, 1.10010, 1.10030, 1.09990, 1.09950, 1.09900, 1.09980, 1.10050, 1.10100, 1.10020,
          1.09970, 1.09940, 1.10060, 1.10120, 1.10000]


def p(x):
    return Price(x, 5)


class Probe(Strategy):
    def __init__(self, config):
        super().__init__(config)
        self.n = 0
        self.bt = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL")
        self.bt_mid = BarType.from_str("EUR/USD.SIM-1-MINUTE-MID-INTERNAL")

    def say(self, what, obj=""):
        acc = self.portfolio.account(Venue("SIM"))
        print(f"{self.clock.timestamp_ns() - T0:>14} {what:<28} {obj!r:.230}"[:330], "| bal", acc.balance_total(USD))

    def on_start(self):
        self.say("on_start")
        self.subscribe_quote_ticks(INST.id)
        self.subscribe_bars(self.bt)
        self.subscribe_bars(self.bt_mid)

    def on_quote_tick(self, tick):
        self.n += 1
        self.say(f"on_quote_tick {self.n}", tick)
        f = self.order_factory
        if self.n == 1:
            self.submit_order(f.market(INST.id, OrderSide.BUY, Quantity.from_int(100000)))
        elif self.n == 3:
            self.submit_order(f.market(INST.id, OrderSide.SELL, Quantity.from_int(200000)))
        elif self.n == 4:
            self.submit_order(f.limit(INST.id, OrderSide.BUY, Quantity.from_int(100000), p(1.09920)))
            self.submit_order(f.stop_market(INST.id, OrderSide.BUY, Quantity.from_int(50000), p(1.10040)))
        elif self.n == 7:
            self.say("net_position", self.portfolio.net_position(INST.id))
            self.say("is_flat", self.portfolio.is_flat(INST.id))
            self.say("positions_open", self.cache.positions_open())
            self.say("unrealized", self.portfolio.unrealized_pnl(INST.id))
        elif self.n == 10:
            b = f.bracket(INST.id, OrderSide.BUY, Quantity.from_int(100000), sl_trigger_price=p(1.09930),
                          tp_price=p(1.10110))
            self.submit_order_list(b)
        elif self.n == 14:
            self.close_all_positions(INST.id)
            self.cancel_all_orders(INST.id)

    def on_bar(self, bar):
        self.say("on_bar", bar)

    def on_event(self, event):
        self.say("on_event " + type(event).__name__, event)

    def on_order_filled(self, event):
        self.say("on_order_filled", event)

    def on_position_opened(self, event):
        self.say("on_position_opened", event)

    def on_position_changed(self, event):
        self.say("on_position_changed", event)

    def on_position_closed(self, event):
        self.say("on_position_closed", event)

    def on_stop(self):
        self.say("on_stop")


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(INST)
ticks = []
for i, x in enumerate(PRICES):
    ts = T0 + i * 20_000_000_000 + 1_000_000_000
    ticks.append(QuoteTick(INST.id, p(x), p(x + 0.0001), Quantity.from_int(1000000), Quantity.from_int(1000000), ts, ts))
engine.add_data(ticks)
engine.add_strategy(Probe(StrategyConfig(strategy_id="Probe-001")))
engine.run()
print("== fills")
for o in engine.cache.orders():
    for e in o.events:
        if type(e).__name__ == "OrderFilled":
            print(e.client_order_id, e.order_side, e.last_qty, e.last_px, e.commission, e.liquidity_side, e.ts_event - T0,
                  e.position_id, e.trade_id)
print("== orders")
for o in engine.cache.orders():
    print(o.client_order_id, o.order_type, o.side, o.quantity, o.status, [type(e).__name__ for e in o.events])
print("== positions")
for ps in engine.cache.positions():
    print(ps.id, ps.side, ps.quantity, ps.avg_px_open, ps.avg_px_close, ps.realized_pnl, ps.is_closed, ps.ts_opened - T0,
          ps.ts_closed - T0 if ps.ts_closed else None)
print("== account", engine.portfolio.account(Venue("SIM")).balance_total(USD))
print("== instrument fees", INST.maker_fee, INST.taker_fee, INST.margin_init, INST.margin_maint, INST.size_precision,
      INST.price_precision, INST.lot_size)
engine.dispose()
