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
"""black-box probe, part 47: orders with quote_quantity=True on BTCUSDT (cash account, L1 quotes): market BUY / SELL,
limit BUY / SELL resting and marketable, stop-market; every event, the order's quantity / filled / leaves /
is_quote_quantity before and after, the positions and balances (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, TrailingOffsetType, TriggerType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
INST = TestInstrumentProvider.btcusdt_binance()
PRICES = [(95000.0, 95010.0), (95100.0, 95110.0), (94800.0, 94810.0), (95300.0, 95310.0), (95200.0, 95210.0),
          (96000.0, 96010.0), (93000.0, 93010.0), (93100.0, 93110.0)]


def state(o):
    return (o.status.name, str(o.quantity), str(o.filled_qty), str(o.leaves_qty), o.is_quote_quantity,
            None if o.avg_px is None else round(o.avg_px, 4))


class P(Strategy):
    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.n = 0
        self.orders = []

    def submit(self, tag, o):
        self.orders.append((tag, o))
        print(" ", tag, "before", state(o))
        self.submit_order(o)
        print(" ", tag, "after", state(o))

    def on_quote_tick(self, t):
        self.n += 1
        print("tick", self.n, t.bid_price, t.ask_price)
        f = self.order_factory
        if self.n == 1:
            self.submit("mkt buy 2 USDT", f.market(INST.id, OrderSide.BUY, Quantity.from_str("2.000000"),
                                                    quote_quantity=True))
            self.submit("mkt buy 1000 USDT", f.market(INST.id, OrderSide.BUY, Quantity.from_str("1000.000000"),
                                                       quote_quantity=True))
            self.submit("lmt buy 500 USDT rest", f.limit(INST.id, OrderSide.BUY, Quantity.from_str("500.000000"),
                                                          Price.from_str("94900.00"), quote_quantity=True))
            self.submit("lmt sell 300 USDT rest", f.limit(INST.id, OrderSide.SELL, Quantity.from_str("300.000000"),
                                                           Price.from_str("95250.00"), quote_quantity=True))
        if self.n == 2:
            self.submit("mkt sell 200 USDT", f.market(INST.id, OrderSide.SELL, Quantity.from_str("200.000000"),
                                                       quote_quantity=True))
            self.submit("lmt buy 100 USDT marketable", f.limit(INST.id, OrderSide.BUY,
                                                               Quantity.from_str("100.000000"),
                                                               Price.from_str("95200.00"), quote_quantity=True))
            self.submit("stop sell 100 USDT", f.stop_market(INST.id, OrderSide.SELL, Quantity.from_str("100.000000"),
                                                            Price.from_str("94900.00"), quote_quantity=True))
        if self.n == 3:
            q = Quantity.from_str("100.000000")
            self.submit("stop-limit buy 100 USDT", f.stop_limit(INST.id, OrderSide.BUY, q, Price.from_str("95400.00"),
                                                                Price.from_str("95000.00"), quote_quantity=True))
            self.submit("mit sell 100 USDT", f.market_if_touched(INST.id, OrderSide.SELL, q,
                                                                 Price.from_str("95250.00"), quote_quantity=True))
            self.submit("lit sell 100 USDT", f.limit_if_touched(INST.id, OrderSide.SELL, q, Price.from_str("95200.00"),
                                                                Price.from_str("95250.00"), quote_quantity=True))
            self.submit("mtl buy 100 USDT", f.market_to_limit(INST.id, OrderSide.BUY, q, quote_quantity=True))
            self.submit("trailing sell 100 USDT", f.trailing_stop_market(
                INST.id, OrderSide.SELL, q, trailing_offset=Decimal("50"), trailing_offset_type=TrailingOffsetType.PRICE,
                trigger_type=TriggerType.BID_ASK, quote_quantity=True))
        if self.n == 5:
            q = Quantity.from_str("1000.000000")
            # tick 6 gaps: 96000.00 / 96010.00, tick 7 = 93000.00 / 93010.00
            self.submit("stop buy 1000 USDT gap", f.stop_market(INST.id, OrderSide.BUY, q, Price.from_str("95500.00"),
                                                                quote_quantity=True))
            self.submit("mit buy 1000 USDT gap", f.market_if_touched(INST.id, OrderSide.BUY, q,
                                                                     Price.from_str("94000.00"), quote_quantity=True))
            self.submit("lit buy 1000 USDT gap", f.limit_if_touched(INST.id, OrderSide.BUY, q, Price.from_str("93500.00"),
                                                                    Price.from_str("94000.00"), quote_quantity=True))
            self.submit("stop-limit sell 1000 USDT", f.stop_limit(INST.id, OrderSide.SELL, q, Price.from_str("93200.00"),
                                                                  Price.from_str("94500.00"), quote_quantity=True))
            self.submit("lmt sell 1000 USDT post-only", f.limit(INST.id, OrderSide.SELL, q, Price.from_str("97000.00"),
                                                                post_only=True, quote_quantity=True))
            self.submit("mkt buy 1000 USDT reduce-only", f.market(INST.id, OrderSide.BUY, q, reduce_only=True,
                                                                  quote_quantity=True))
            self.submit("mkt buy 999999 USDT", f.market(INST.id, OrderSide.BUY, Quantity.from_str("999999.000000"),
                                                        quote_quantity=True))

    def on_event(self, e):
        name = type(e).__name__
        extra = ""
        if name == "OrderFilled":
            extra = f" last_qty={e.last_qty} last_px={e.last_px} commission={e.commission}"
        elif name == "OrderUpdated":
            extra = (f" quantity={e.quantity} price={e.price} trigger={e.trigger_price} venue_order_id={e.venue_order_id}"
                     f" ts={e.ts_event // NS}")
        elif name in ("OrderRejected", "OrderDenied"):
            extra = f" reason={e.reason}"
        if name.startswith("Order") or name.startswith("Position"):
            cid = getattr(e, "client_order_id", None)
            print("   event", name, cid, extra)

    def on_stop(self):
        for tag, o in self.orders:
            print("end", tag, state(o), [type(x).__name__ for x in o.events])
        for p in self.cache.positions():
            print("position", p.side.name, p.quantity, p.avg_px_open, p.realized_pnl, p.is_open)
        a = self.portfolio.account(INST.id.venue)
        print("balances", sorted((str(b.currency), str(b.total), str(b.locked), str(b.free)) for b in a.balances().values()))


e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
            starting_balances=[Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None,
            bar_execution=False)
e.add_instrument(INST)
e.add_data([QuoteTick(INST.id, Price(b, 2), Price(a, 2), Quantity.from_str("5.000000"), Quantity.from_str("5.000000"),
                      (i + 1) * 60 * NS, (i + 1) * 60 * NS) for i, (b, a) in enumerate(PRICES)])
e.add_strategy(P())
e.run()
e.dispose()

# Order.apply(OrderUpdated) on a quote-quantity order, without an engine
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.events import OrderSubmitted, OrderUpdated  # noqa: E402
from nautilus_trader.model.identifiers import AccountId, ClientOrderId, StrategyId, TraderId  # noqa: E402
from nautilus_trader.model.orders import MarketOrder  # noqa: E402

T, S, A = TraderId("T-001"), StrategyId("S-001"), AccountId("BINANCE-001")
o = MarketOrder(T, S, INST.id, ClientOrderId("O-1"), OrderSide.BUY, Quantity.from_str("1000.000000"), UUID4(), 1,
                quote_quantity=True)
o.apply(OrderSubmitted(T, S, INST.id, o.client_order_id, A, UUID4(), 2, 2))
print("apply submitted", state(o))
o.apply(OrderUpdated(T, S, INST.id, o.client_order_id, None, A, Quantity.from_str("0.010525"), None, None, UUID4(), 3, 3))
print("apply updated qty", state(o))
o2 = MarketOrder(T, S, INST.id, ClientOrderId("O-2"), OrderSide.BUY, Quantity.from_str("1000.000000"), UUID4(), 1,
                 quote_quantity=True)
o2.apply(OrderSubmitted(T, S, INST.id, o2.client_order_id, A, UUID4(), 2, 2))
o2.apply(OrderUpdated(T, S, INST.id, o2.client_order_id, None, A, Quantity.from_str("1000.000000"), None, None,
                      UUID4(), 3, 3))
print("apply updated same qty", state(o2))


def fresh(cid, quote=True, accept=False):
    o = MarketOrder(T, S, INST.id, ClientOrderId(cid), OrderSide.BUY, Quantity.from_str("1000.000000"), UUID4(), 1,
                    quote_quantity=quote)
    o.apply(OrderSubmitted(T, S, INST.id, o.client_order_id, A, UUID4(), 2, 2))
    if accept:
        o.apply(OrderAccepted(T, S, INST.id, o.client_order_id, VenueOrderId("V-1"), A, UUID4(), 3, 3, False))
    return o


def upd(o, qty, vid=None):
    try:
        o.apply(OrderUpdated(T, S, INST.id, o.client_order_id, vid, A, Quantity.from_str(qty), None, None, UUID4(), 4, 4))
    except Exception as ex:  # noqa: BLE001
        return f"!{type(ex).__name__}: {ex}"
    return state(o)


from nautilus_trader.model.events import OrderAccepted  # noqa: E402
from nautilus_trader.model.identifiers import VenueOrderId  # noqa: E402

print("apply submitted same qty with venue id", upd(fresh("O-3"), "1000.000000", VenueOrderId("V-1")))
print("apply accepted same qty", upd(fresh("O-4", accept=True), "1000.000000"))
print("apply accepted same qty with venue id", upd(fresh("O-5", accept=True), "1000.000000", VenueOrderId("V-1")))
print("apply accepted other qty", upd(fresh("O-6", accept=True), "0.010000"))
print("apply submitted other qty, not quote", upd(fresh("O-7", quote=False), "0.010000"))
o8 = fresh("O-8")
print("apply submitted twice", upd(o8, "0.010000"), upd(o8, "0.020000"))

from nautilus_trader.model.orders import LimitOrder, StopMarketOrder  # noqa: E402


def fresh_px(cid, kind):
    if kind == "limit":
        o = LimitOrder(T, S, INST.id, ClientOrderId(cid), OrderSide.BUY, Quantity.from_str("1000.000000"),
                       Price.from_str("94000.00"), UUID4(), 1, quote_quantity=True)
    else:
        o = StopMarketOrder(T, S, INST.id, ClientOrderId(cid), OrderSide.BUY, Quantity.from_str("1000.000000"),
                            Price.from_str("96000.00"), TriggerType.DEFAULT, UUID4(), 1, quote_quantity=True)
    o.apply(OrderSubmitted(T, S, INST.id, o.client_order_id, A, UUID4(), 2, 2))
    o.apply(OrderAccepted(T, S, INST.id, o.client_order_id, VenueOrderId("V-1"), A, UUID4(), 3, 3, False))
    return o


def upd2(o, qty, price=None, trigger=None):
    try:
        o.apply(OrderUpdated(T, S, INST.id, o.client_order_id, VenueOrderId("V-1"), A, Quantity.from_str(qty),
                             None if price is None else Price.from_str(price),
                             None if trigger is None else Price.from_str(trigger), UUID4(), 4, 4))
    except Exception as ex:  # noqa: BLE001
        return f"!{type(ex).__name__}: {ex}"
    return state(o) + (str(getattr(o, "price", None)), str(getattr(o, "trigger_price", None)))


print("apply stop same qty + trigger", upd2(fresh_px("O-9", "stop"), "1000.000000", trigger="96100.00"))
print("apply stop other qty + trigger", upd2(fresh_px("O-10", "stop"), "0.010000", trigger="96100.00"))
print("apply stop same qty + same trigger", upd2(fresh_px("O-11", "stop"), "1000.000000", trigger="96000.00"))
print("apply limit same qty + price", upd2(fresh_px("O-12", "limit"), "1000.000000", price="94100.00"))
print("apply limit other qty + price", upd2(fresh_px("O-13", "limit"), "0.010000", price="94100.00"))
print("apply limit same qty + same price", upd2(fresh_px("O-14", "limit"), "1000.000000", price="94000.00"))
print("apply limit other qty, no price", upd2(fresh_px("O-15", "limit"), "0.010000"))
