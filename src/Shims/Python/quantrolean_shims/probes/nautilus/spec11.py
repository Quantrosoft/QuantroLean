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
"""black-box probe, part 11: full text forms of every order event, order, position and account; denials, rejections,
modify / cancel paths, GTD expiry, stop-limit, market-if-touched, trailing stop, reduce-only refusal, post-only
rejection, order queries of the cache and portfolio (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from decimal import Decimal  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import (AccountType, OmsType, OrderSide, TimeInForce, TriggerType,  # noqa: E402
                                         TrailingOffsetType)
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
PRICES = [1.10000, 1.10010, 1.10030, 1.09990, 1.09950, 1.09900, 1.09980, 1.10050, 1.10100, 1.10020,
          1.09970, 1.09940, 1.10060, 1.10120, 1.10000, 1.10000, 1.10000]


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


class Probe(Strategy):
    def __init__(self, config=None):
        super().__init__(config)
        self.n = 0
        self.keep = {}

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000_000:>4} {what}: {obj!r}")

    def on_start(self):
        self.say("on_start")
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, tick):
        self.n += 1
        f = self.order_factory
        n = self.n
        self.say(f"tick {n}", f"{tick.bid_price}/{tick.ask_price}")
        if n == 1:
            o = f.market(INST.id, OrderSide.BUY, q(100000))
            self.say("market repr", o)
            self.say("market str", str(o))
            self.say("status before submit", (o.status, o.status_string(), o.is_open, o.is_closed, o.is_inflight))
            self.submit_order(o)
            self.say("status after submit", (o.status, o.status_string(), o.is_open, o.is_inflight))
            self.say("cache.orders_inflight", self.cache.orders_inflight())
            self.say("cache.orders_open", self.cache.orders_open())
            self.say("order denied qty", "")
            self.submit_order(f.market(INST.id, OrderSide.BUY, q(100)))
            self.submit_order(f.market(INST.id, OrderSide.BUY, Quantity.from_str("1000.5")))
            self.submit_order(f.limit(INST.id, OrderSide.SELL, q(1000), Price(1.123456, 6)))
            self.submit_order(f.market(INST.id, OrderSide.BUY, q(20_000_000)))
        elif n == 2:
            pos = self.cache.positions_open()[0]
            self.say("position repr", pos)
            self.say("position str", str(pos))
            self.say("position fields", (pos.side, pos.signed_qty, pos.quantity, pos.peak_qty, pos.entry,
                                         pos.avg_px_open, pos.realized_pnl, pos.realized_return, pos.commissions(),
                                         pos.unrealized_pnl(tick.bid_price), pos.total_pnl(tick.bid_price),
                                         pos.notional_value(tick.bid_price), pos.is_long, pos.is_short,
                                         pos.duration_ns, pos.ts_opened - T0, pos.opening_order_id,
                                         pos.last_trade_id, pos.event_count, pos.trade_ids))
            self.say("portfolio", (self.portfolio.net_position(INST.id), self.portfolio.is_net_long(INST.id),
                                   self.portfolio.net_exposure(INST.id), self.portfolio.unrealized_pnl(INST.id),
                                   self.portfolio.realized_pnl(INST.id), self.portfolio.total_pnl(INST.id),
                                   self.portfolio.is_completely_flat()))
            acc = self.portfolio.account(Venue("SIM"))
            self.say("account repr", acc)
            self.say("account", (acc.id, acc.type, acc.base_currency, acc.balance_total(), acc.balance_free(),
                                 acc.balance_locked(), acc.balances(), acc.margins_init(), acc.margins_maint(),
                                 acc.is_margin_account, acc.leverage(INST.id), acc.default_leverage,
                                 acc.starting_balances(), acc.event_count))
            self.say("account last_event", acc.last_event)
            o = f.limit(INST.id, OrderSide.BUY, q(10000), p(1.09000), post_only=True)
            self.keep["lim"] = o
            self.submit_order(o)
            self.submit_order(f.limit(INST.id, OrderSide.BUY, q(10000), p(1.20000), post_only=True))
            self.submit_order(f.stop_limit(INST.id, OrderSide.SELL, q(10000), p(1.09700), p(1.09800)))
            self.submit_order(f.market_if_touched(INST.id, OrderSide.SELL, q(10000), p(1.10090)))
            self.submit_order(f.limit(INST.id, OrderSide.SELL, q(10000), p(1.12000), time_in_force=TimeInForce.GTD,
                                      expire_time=self.clock.utc_now() + __import__("pandas").Timedelta(seconds=30)))
            self.submit_order(f.trailing_stop_market(INST.id, OrderSide.SELL, q(10000), trailing_offset=Decimal("0.00050"),
                                                     trailing_offset_type=TrailingOffsetType.PRICE,
                                                     trigger_type=TriggerType.BID_ASK))
        elif n == 3:
            o = self.keep["lim"]
            self.say("limit repr", o)
            self.modify_order(o, quantity=q(20000), price=p(1.09100))
            self.say("after modify", (o.status_string(), o.quantity, o.price))
        elif n == 4:
            o = self.keep["lim"]
            self.say("limit after modify", o)
            self.cancel_order(o)
            self.say("after cancel", o.status_string())
            self.submit_order(f.market(INST.id, OrderSide.SELL, q(5000), reduce_only=True))
            self.submit_order(f.market(INST.id, OrderSide.SELL, q(500000), reduce_only=True))
        elif n == 6:
            for o in self.cache.orders():
                self.say("order", o)
        elif n == 15:
            self.close_all_positions(INST.id)
            self.cancel_all_orders(INST.id)

    def on_event(self, event):
        self.say("on_event", event)


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(INST)
ticks = []
for i, x in enumerate(PRICES):
    ts = T0 + i * 20_000_000_000 + 1_000_000_000
    ticks.append(QuoteTick(INST.id, p(x), p(x + 0.0001), q(1000000), q(1000000), ts, ts))
engine.add_data(ticks)
engine.add_strategy(Probe())
engine.run()
print("== orders end")
for o in engine.cache.orders():
    print(o.client_order_id, o.type_string(), o.side_string(), o.quantity, o.filled_qty, o.leaves_qty, o.status_string(),
          o.avg_px, o.price if o.has_price else None, o.trigger_price if o.has_trigger_price else None,
          [type(e).__name__ for e in o.events])
print("== positions end")
for ps in engine.cache.positions():
    print(repr(ps))
print("== account end", engine.portfolio.account(Venue("SIM")).balance_total(USD))
print("== cache counts", engine.cache.orders_total_count(), engine.cache.positions_total_count(),
      len(engine.cache.position_snapshots()) if hasattr(engine.cache, "position_snapshots") else "-")
engine.dispose()
