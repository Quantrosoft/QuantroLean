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
"""black-box probe, part 88: the price the risk engine converts a quote quantity into base at, per order kind and
side, on a cash account (BTCUSDT, L1 quotes): sells of 1000 USDT against a free base balance too small for them and
buys of 20000 USDT against 10000 USDT free, so every order is denied and its reason prints the converted amount;
each order kind with its trigger / limit below, inside and above the market, on two quotes (argv[1] = site)"""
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
PRICES = [(95200.0, 95210.0), (95300.0, 95320.0)]
BUY, SELL = OrderSide.BUY, OrderSide.SELL


def px(v):
    return Price.from_str(f"{v:.2f}")


class P(Strategy):
    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.n = 0

    def submit(self, tag, make):
        try:
            o = make()
        except Exception as ex:  # noqa: BLE001
            print(" ", tag, f"!{type(ex).__name__}: {ex}")
            return
        print(" ", tag)
        self.submit_order(o)
        print("   status", o.status.name, str(o.quantity), o.is_quote_quantity)

    def on_quote_tick(self, t):
        self.n += 1
        print("tick", self.n, t.bid_price, t.ask_price)
        f = self.order_factory
        s = Quantity.from_str("1000.000000")
        b = Quantity.from_str("20000.000000")
        sells = [
            ("market", lambda: f.market(INST.id, SELL, s, quote_quantity=True)),
            ("market-to-limit", lambda: f.market_to_limit(INST.id, SELL, s, quote_quantity=True)),
            ("limit 97000 (above)", lambda: f.limit(INST.id, SELL, s, px(97000), quote_quantity=True)),
            ("limit 93000 (marketable)", lambda: f.limit(INST.id, SELL, s, px(93000), quote_quantity=True)),
            ("limit 97000 post-only", lambda: f.limit(INST.id, SELL, s, px(97000), post_only=True,
                                                      quote_quantity=True)),
            ("stop-market 94500", lambda: f.stop_market(INST.id, SELL, s, px(94500), quote_quantity=True)),
            ("mit 96000", lambda: f.market_if_touched(INST.id, SELL, s, px(96000), quote_quantity=True)),
            ("stop-limit trig 94500 lim 93200", lambda: f.stop_limit(INST.id, SELL, s, px(93200), px(94500),
                                                                     quote_quantity=True)),
            ("stop-limit trig 94500 lim 96000", lambda: f.stop_limit(INST.id, SELL, s, px(96000), px(94500),
                                                                     quote_quantity=True)),
            ("stop-limit trig 94000 lim 94000", lambda: f.stop_limit(INST.id, SELL, s, px(94000), px(94000),
                                                                     quote_quantity=True)),
            ("stop-limit trig 96000 lim 95000 (in market)", lambda: f.stop_limit(INST.id, SELL, s, px(95000),
                                                                                 px(96000), quote_quantity=True)),
            ("lit trig 96000 lim 95800", lambda: f.limit_if_touched(INST.id, SELL, s, px(95800), px(96000),
                                                                    quote_quantity=True)),
            ("lit trig 94000 lim 93800 (in market)", lambda: f.limit_if_touched(INST.id, SELL, s, px(93800),
                                                                                px(94000), quote_quantity=True)),
            ("trailing-stop-limit no trigger", lambda: f.trailing_stop_limit(
                INST.id, SELL, s, limit_offset=Decimal("100"), trailing_offset=Decimal("50"),
                trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=TriggerType.BID_ASK, quote_quantity=True)),
            ("trailing-stop-limit trig 94000 lim 93900", lambda: f.trailing_stop_limit(
                INST.id, SELL, s, limit_offset=Decimal("100"), trailing_offset=Decimal("50"), price=px(93900),
                trigger_price=px(94000), trailing_offset_type=TrailingOffsetType.PRICE,
                trigger_type=TriggerType.BID_ASK, quote_quantity=True)),
            ("trailing-stop-market trig 94000", lambda: f.trailing_stop_market(
                INST.id, SELL, s, trailing_offset=Decimal("50"), trigger_price=px(94000),
                trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=TriggerType.BID_ASK, quote_quantity=True)),
        ]
        buys = [
            ("market", lambda: f.market(INST.id, BUY, b, quote_quantity=True)),
            ("limit 93000", lambda: f.limit(INST.id, BUY, b, px(93000), quote_quantity=True)),
            ("limit 97000 (marketable)", lambda: f.limit(INST.id, BUY, b, px(97000), quote_quantity=True)),
            ("stop-market 96000", lambda: f.stop_market(INST.id, BUY, b, px(96000), quote_quantity=True)),
            ("stop-limit trig 96000 lim 97000", lambda: f.stop_limit(INST.id, BUY, b, px(97000), px(96000),
                                                                     quote_quantity=True)),
            ("stop-limit trig 96000 lim 95500", lambda: f.stop_limit(INST.id, BUY, b, px(95500), px(96000),
                                                                     quote_quantity=True)),
            ("lit trig 94000 lim 94100", lambda: f.limit_if_touched(INST.id, BUY, b, px(94100), px(94000),
                                                                    quote_quantity=True)),
        ]
        for tag, make in sells:
            self.submit(f"sell {tag}", make)
        for tag, make in buys:
            self.submit(f"buy {tag}", make)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderRejected", "OrderDenied"):
            print("   event", name, f"reason={e.reason}")
        elif name in ("OrderUpdated", "OrderFilled", "OrderTriggered", "OrderAccepted"):
            print("   event", name)


e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
            starting_balances=[Money(10000, USDT), Money(Decimal("0.000001"), BTC)], base_currency=None,
            bar_execution=False)
e.add_instrument(INST)
e.add_data([QuoteTick(INST.id, Price(b, 2), Price(a, 2), Quantity.from_str("5.000000"), Quantity.from_str("5.000000"),
                      (i + 1) * 60 * NS, (i + 1) * 60 * NS) for i, (b, a) in enumerate(PRICES)])
e.add_strategy(P())
try:
    e.run()
except RuntimeError as ex:
    print("run stopped:", type(ex).__name__, ex)
e.dispose()


# part 2: which trailing orders without a trigger price the risk engine checks - side, quote or base quantity and
# trigger type varied, one quote only (so nothing accepted can fill); a checked sell is denied (base balance too small),
# a checked buy of 0.3 BTC or 20000 USDT too (10000 USDT free)
class T(Strategy):
    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, t):
        print("trailing tick", t.bid_price, t.ask_price)
        f = self.order_factory
        cases = []
        for side, quote_qty, base_qty in ((SELL, "1000.000000", "0.010000"), (BUY, "20000.000000", "0.300000")):
            for qty_kind, qty in (("quote", quote_qty), ("base", base_qty)):
                for trig in (TriggerType.DEFAULT, TriggerType.BID_ASK, TriggerType.MID_POINT, TriggerType.LAST_OR_BID_ASK):
                    for kind, off in ((TrailingOffsetType.PRICE, "50"), (TrailingOffsetType.BASIS_POINTS, "10"),
                                      (TrailingOffsetType.TICKS, "500")):
                        if kind != TrailingOffsetType.PRICE and trig != TriggerType.BID_ASK:
                            continue
                        cases.append((f"{side.name} {qty_kind} {trig.name} {kind.name} {off}", side, qty,
                                      qty_kind == "quote", trig, kind, off))
        for tag, side, qty, quote, trig, kind, off in cases:
            try:
                o = f.trailing_stop_market(INST.id, side, Quantity.from_str(qty), trailing_offset=Decimal(off),
                                           trailing_offset_type=kind, trigger_type=trig, quote_quantity=quote)
            except Exception as ex:  # noqa: BLE001
                print(" ", tag, f"!{type(ex).__name__}: {ex}")
                continue
            print(" ", tag)
            self.submit_order(o)
            print("   status", o.status.name)

    def on_event(self, e):
        if type(e).__name__ in ("OrderRejected", "OrderDenied"):
            print("   event", type(e).__name__, f"reason={e.reason}")


e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
            starting_balances=[Money(10000, USDT), Money(Decimal("0.000001"), BTC)], base_currency=None,
            bar_execution=False)
e.add_instrument(INST)
e.add_data([QuoteTick(INST.id, Price(95200.0, 2), Price(95210.0, 2), Quantity.from_str("5.000000"),
                      Quantity.from_str("5.000000"), 60 * NS, 60 * NS)])
e.add_strategy(T())
try:
    e.run()
except RuntimeError as ex:
    print("run stopped:", type(ex).__name__, ex)
e.dispose()


# part 3: the same with a last trade at 94000 before the quote - trigger types LAST_PRICE, LAST_OR_BID_ASK and BID_ASK
from nautilus_trader.model.data import TradeTick  # noqa: E402
from nautilus_trader.model.enums import AggressorSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId  # noqa: E402


class L(Strategy):
    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.subscribe_trade_ticks(INST.id)

    def on_trade_tick(self, t):
        print("last trade", t.price)

    def on_quote_tick(self, t):
        print("last tick", t.bid_price, t.ask_price)
        f = self.order_factory
        for side, qty, quote in ((SELL, "1000.000000", True), (SELL, "0.010000", False), (BUY, "20000.000000", True),
                                 (BUY, "0.300000", False)):
            for trig in (TriggerType.LAST_PRICE, TriggerType.LAST_OR_BID_ASK, TriggerType.BID_ASK):
                tag = f"{side.name} {'quote' if quote else 'base'} {trig.name}"
                o = f.trailing_stop_market(INST.id, side, Quantity.from_str(qty), trailing_offset=Decimal("50"),
                                           trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=trig,
                                           quote_quantity=quote)
                print(" ", tag)
                self.submit_order(o)
                print("   status", o.status.name)
        # small enough to pass: the trigger the venue gives each trigger type at acceptance
        for side in (SELL, BUY):
            for trig in (TriggerType.LAST_PRICE, TriggerType.LAST_OR_BID_ASK, TriggerType.BID_ASK, TriggerType.DEFAULT):
                o = f.trailing_stop_market(INST.id, side, Quantity.from_str("0.000001"), trailing_offset=Decimal("50"),
                                           trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=trig)
                print(" ", f"{side.name} small {trig.name}")
                self.submit_order(o)

    def on_event(self, e):
        if type(e).__name__ in ("OrderRejected", "OrderDenied"):
            print("   event", type(e).__name__, f"reason={e.reason}")
        elif type(e).__name__ == "OrderUpdated":
            print("   event OrderUpdated", e.client_order_id, f"trigger={e.trigger_price}")


e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
            starting_balances=[Money(10000, USDT), Money(Decimal("0.000001"), BTC)], base_currency=None,
            bar_execution=False)
e.add_instrument(INST)
e.add_data([TradeTick(INST.id, Price(94000.0, 2), Quantity.from_str("0.001000"), AggressorSide.BUYER, TradeId("1"),
                      30 * NS, 30 * NS),
            QuoteTick(INST.id, Price(95200.0, 2), Price(95210.0, 2), Quantity.from_str("5.000000"),
                      Quantity.from_str("5.000000"), 60 * NS, 60 * NS)])
e.add_strategy(L())
try:
    e.run()
except RuntimeError as ex:
    print("run stopped:", type(ex).__name__, ex)
e.dispose()


# part 4: the trigger the venue gives a trailing stop at acceptance per trigger type, last trade 94000 and quote
# 95200 / 95210, then a second quote 95400 / 95410 (enough balance, so every order is accepted)
class V(Strategy):
    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.done = False

    def on_quote_tick(self, t):
        print("venue tick", t.bid_price, t.ask_price)
        if self.done:
            return
        self.done = True
        f = self.order_factory
        for side in (SELL, BUY):
            for trig in (TriggerType.LAST_PRICE, TriggerType.LAST_OR_BID_ASK, TriggerType.BID_ASK, TriggerType.DEFAULT):
                o = f.trailing_stop_market(INST.id, side, Quantity.from_str("0.001000"), trailing_offset=Decimal("50"),
                                           trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=trig)
                print(" ", f"{side.name} {trig.name}", o.client_order_id)
                self.submit_order(o)
        for trig in (TriggerType.LAST_PRICE, TriggerType.BID_ASK, TriggerType.DEFAULT, TriggerType.LAST_OR_BID_ASK):
            o = f.stop_market(INST.id, BUY, Quantity.from_str("0.001000"), px(94050), trigger_type=trig)
            print(" ", f"stop-market BUY 94050 {trig.name}", o.client_order_id)
            self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderRejected", "OrderDenied"):
            print("   event", name, e.client_order_id, f"reason={e.reason}")
        elif name == "OrderUpdated":
            print("   event OrderUpdated", e.client_order_id, f"trigger={e.trigger_price}")
        elif name == "OrderFilled":
            print("   event OrderFilled", e.client_order_id, e.last_px)


e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
            starting_balances=[Money(100000, USDT), Money(1, BTC)], base_currency=None, bar_execution=False)
e.add_instrument(INST)
e.add_data([TradeTick(INST.id, Price(94000.0, 2), Quantity.from_str("0.001000"), AggressorSide.BUYER, TradeId("1"),
                      30 * NS, 30 * NS),
            QuoteTick(INST.id, Price(95200.0, 2), Price(95210.0, 2), Quantity.from_str("5.000000"),
                      Quantity.from_str("5.000000"), 60 * NS, 60 * NS),
            QuoteTick(INST.id, Price(95400.0, 2), Price(95410.0, 2), Quantity.from_str("5.000000"),
                      Quantity.from_str("5.000000"), 120 * NS, 120 * NS)])
e.add_strategy(V())
try:
    e.run()
except RuntimeError as ex:
    print("run stopped:", type(ex).__name__, ex)
e.dispose()
