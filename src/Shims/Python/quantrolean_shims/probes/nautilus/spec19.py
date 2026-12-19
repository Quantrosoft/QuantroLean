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
"""black-box probe, part 19: order reprs of every type, order flags per status, info/to_dict, position helpers,
cache queries per status, order book / price helpers the corpus calls (argv[1] = site)"""
import re
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, PriceType, TrailingOffsetType  # noqa: E402
from nautilus_trader.model.enums import PositionSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
FLAGS = ["status", "is_open", "is_closed", "is_inflight", "is_active_local", "is_pending_update", "is_pending_cancel",
         "is_canceled", "is_passive", "is_aggressive", "is_emulated", "is_primary", "is_contingency", "is_parent_order",
         "is_child_order", "avg_px", "slippage", "filled_qty", "leaves_qty", "ts_submitted", "ts_accepted", "ts_closed",
         "ts_last", "liquidity_side", "venue_order_ids", "trade_ids", "event_count", "last_trade_id", "account_id",
         "position_id"]


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


def clean(s):
    s = re.sub(r"event_id=[0-9a-f-]+", "E", str(s))
    s = re.sub(r"UUID4\('[0-9a-f-]+'\)", "U", s)
    s = re.sub(r"'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'", "'U'", s)
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    s = re.sub(r"OL-2023\d+-\d+-\d+-\d+-(\d+)", r"OL-\1", s)
    s = re.sub(r"T-[0-9a-f]+-(\d+)", r"T-\1", s)
    return s


def flags(o):
    out = []
    for f in FLAGS:
        try:
            v = getattr(o, f)
            out.append(f"{f}={v!r}")
        except Exception as e:  # noqa: BLE001
            out.append(f"{f}=!{type(e).__name__}:{e}")
    return clean(", ".join(out))


class Probe(Strategy):
    def __init__(self):
        super().__init__()
        self.n = 0
        self.o = {}

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000:>7} {what}: {clean(obj)[:1500]}")

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, tick):
        self.n += 1
        f = self.order_factory
        if self.n == 1:
            mk = {
                "mkt": f.market(INST.id, OrderSide.BUY, q(10000)),
                "lim": f.limit(INST.id, OrderSide.BUY, q(10000), p(1.09000), post_only=True, display_qty=q(5000)),
                "stm": f.stop_market(INST.id, OrderSide.SELL, q(10000), p(1.09000), reduce_only=True),
                "stl": f.stop_limit(INST.id, OrderSide.BUY, q(10000), p(1.11100), p(1.11000)),
                "mit": f.market_if_touched(INST.id, OrderSide.BUY, q(10000), p(1.09500)),
                "lit": f.limit_if_touched(INST.id, OrderSide.SELL, q(10000), p(1.11100), p(1.11000)),
                "mtl": f.market_to_limit(INST.id, OrderSide.BUY, q(10000)),
                "tsm": f.trailing_stop_market(INST.id, OrderSide.SELL, q(10000), Decimal("0.00100"),
                                              trailing_offset_type=TrailingOffsetType.PRICE),
                "tsl": f.trailing_stop_limit(INST.id, OrderSide.SELL, q(10000), Decimal("0.00050"),
                                             Decimal("0.00100"), trailing_offset_type=TrailingOffsetType.PRICE),
                "tsb": f.trailing_stop_market(INST.id, OrderSide.SELL, q(10000), Decimal("10"),
                                              trailing_offset_type=TrailingOffsetType.BASIS_POINTS,
                                              activation_price=p(1.10500)),
            }
            self.o = mk
            for k, o in mk.items():
                self.say(f"repr {k}", repr(o))
            self.say("flags init", flags(mk["lim"]))
            self.say("info", mk["lim"].info())
            self.say("to_dict", mk["tsl"].to_dict())
            self.say("init event", repr(mk["tsl"].init_event))
            self.say("strings", (mk["lim"].side_string(), mk["lim"].type_string(), mk["lim"].status_string(),
                                 mk["lim"].tif_string(), mk["lim"].signed_decimal_qty(), mk["stm"].signed_decimal_qty()))
            self.say("would_reduce", (mk["stm"].would_reduce_only(PositionSide.LONG, q(20000)),
                                      mk["stm"].would_reduce_only(PositionSide.LONG, q(5000)),
                                      mk["stm"].would_reduce_only(PositionSide.FLAT, q(0))))
            for k in ("mkt", "lim", "stl", "mtl", "tsm", "tsl", "tsb"):
                self.submit_order(mk[k])
            self.say("flags submitted lim", flags(mk["lim"]))
            self.say("cache", (len(self.cache.orders()), len(self.cache.orders_open()), len(self.cache.orders_inflight()),
                               len(self.cache.orders_closed()), self.cache.orders_open_count(),
                               self.cache.orders_total_count(), self.cache.is_order_inflight(mk["lim"].client_order_id)))
        elif self.n == 2:
            for k in ("mkt", "lim", "stl", "mtl", "tsm", "tsl", "tsb"):
                self.say(f"flags {k}", flags(self.o[k]))
                self.say(f"repr2 {k}", repr(self.o[k]))
            self.say("cache2", (len(self.cache.orders_open()), len(self.cache.orders_inflight()),
                                len(self.cache.orders_closed()), self.cache.orders_open_count(side=OrderSide.BUY),
                                [str(o.client_order_id)[-2:] for o in self.cache.orders_open(side=OrderSide.SELL)]))
            self.modify_order(self.o["lim"], quantity=q(20000))
            self.say("flags pending update", flags(self.o["lim"]))
            self.cancel_order(self.o["stl"])
            self.say("flags pending cancel", flags(self.o["stl"]))
            self.say("cache3", (len(self.cache.orders_open()), len(self.cache.orders_inflight())))
            pos = self.cache.positions_open()[0]
            self.say("pos", (pos.notional_value(p(1.2)), pos.total_pnl(p(1.2)), pos.unrealized_pnl(p(1.2)),
                             pos.calculate_pnl(1.1, 1.2, q(5000)), pos.closing_order_side(), pos.is_long,
                             pos.signed_decimal_qty(), pos.is_opposite_side(OrderSide.SELL), pos.info()))
            self.say("pos dict", pos.to_dict())
            self.say("cache price", (self.cache.price(INST.id, PriceType.BID), self.cache.price(INST.id, PriceType.MID),
                                     self.cache.price(INST.id, PriceType.LAST), self.cache.quote_tick(INST.id),
                                     self.cache.quote_tick(INST.id, index=1), self.cache.quote_tick_count(INST.id),
                                     self.cache.has_quote_ticks(INST.id)))
            self.say("portfolio", (self.portfolio.net_position(INST.id), self.portfolio.net_exposure(INST.id),
                                   self.portfolio.unrealized_pnl(INST.id), self.portfolio.realized_pnl(INST.id),
                                   self.portfolio.unrealized_pnls(Venue("SIM")), self.portfolio.net_exposures(Venue("SIM")),
                                   self.portfolio.is_net_long(INST.id), self.portfolio.is_flat(INST.id),
                                   self.portfolio.is_completely_flat(), self.portfolio.margins_init(Venue("SIM")),
                                   self.portfolio.margins_maint(Venue("SIM")), self.portfolio.balances_locked(Venue("SIM"))))
            try:
                self.say("portfolio2", (self.portfolio.total_pnl(INST.id), self.portfolio.total_pnls(Venue("SIM")),
                                        self.portfolio.equity(Venue("SIM")), self.portfolio.mark_values(Venue("SIM"))))
            except Exception as e:  # noqa: BLE001
                self.say("portfolio2 error", repr(e))
        elif self.n == 3:
            for k in ("lim", "stl"):
                self.say(f"flags3 {k}", flags(self.o[k]))
            self.say("order events", [type(e).__name__ for e in self.o["lim"].events])
            self.say("last event", repr(self.o["lim"].last_event))

    def on_event(self, event):
        self.say("ev", repr(event))


engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                 starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
engine.add_instrument(INST)
data = []
for i, x in enumerate([1.10000, 1.10010, 1.10030, 1.09990]):
    ts = T0 + i * 20_000_000_000 + 1_000_000_000
    data.append(QuoteTick(INST.id, p(x), p(x + 0.0001), q(1000000), q(1000000), ts, ts))
engine.add_data(data)
engine.add_strategy(Probe())
engine.run()
engine.dispose()
