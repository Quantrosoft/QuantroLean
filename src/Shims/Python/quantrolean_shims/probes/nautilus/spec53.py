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
"""black-box probe, part 53: the risk engine on order lists: the price of earlier orders reused for market orders, the
free balance after a sell, reduce-only sells, precision failures in lists, balance_impact (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USD, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OrderSide, TrailingOffsetType  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BT = TestInstrumentProvider.btcusdt_binance()
AAPL = TestInstrumentProvider.equity("AAPL", "XNAS")
BUY, SELL = OrderSide.BUY, OrderSide.SELL
I = BT.id


def px(s):
    return Price.from_str(s)


def q(s):
    return Quantity.from_str(s)


class P(Strategy):
    def __init__(self, make, as_list):
        super().__init__()
        self.make = make
        self.as_list = as_list
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(I)
        self.subscribe_trade_ticks(I)

    def _go(self):
        orders = self.make(self.order_factory)
        self.orders.extend(orders)
        if self.as_list:
            self.submit_order_list(self.order_factory.create_list(orders))
        else:
            for o in orders:
                self.submit_order(o)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            self._go()

    def on_trade_tick(self, t):
        self.n += 1
        if self.n == 1:
            self._go()

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderDenied", "OrderRejected"):
            idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == e.client_order_id), "?")
            print(f"    #{idx} {name} {e.reason}")

    def on_stop(self):
        print("    end", [f"#{i} {o.status.name}" for i, o in enumerate(self.orders)])


def run(title, make, as_list=True, trades=False, balances=None):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances or [Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(BT)
    if trades:
        e.add_data([TradeTick(I, Price(95005.0, 2), Quantity(5, 6), AggressorSide.BUYER, TradeId("1"), 60 * NS,
                              60 * NS)])
    else:
        e.add_data([QuoteTick(I, Price(95000.0, 2), Price(95010.0, 2), Quantity(5, 6), Quantity(5, 6), 60 * NS,
                              60 * NS)])
    e.add_strategy(P(make, as_list))
    e.run()
    sys.stdout.flush()
    e.dispose()


run("L1 list: limit buy 0.05 @50000 + market buy 0.1",
    lambda f: [f.limit(I, BUY, q("0.050000"), px("50000.00")), f.market(I, BUY, q("0.100000"))])
run("L2 list: market buy 0.1 + limit buy 0.05 @50000",
    lambda f: [f.market(I, BUY, q("0.100000")), f.limit(I, BUY, q("0.050000"), px("50000.00"))])
run("L3 list: reduce-only limit sell 0.05 @96000 + limit buy 0.11 @90000",
    lambda f: [f.limit(I, SELL, q("0.050000"), px("96000.00"), reduce_only=True),
               f.limit(I, BUY, q("0.110000"), px("90000.00"))])
run("L4 list: limit sell 0.05 @96000 + limit buy 0.011 @90000",
    lambda f: [f.limit(I, SELL, q("0.050000"), px("96000.00")), f.limit(I, BUY, q("0.011000"), px("90000.00"))])
run("L5 list: two orders with a bad quantity precision",
    lambda f: [f.limit(I, BUY, q("0.0100001"), px("90000.00")), f.limit(I, BUY, q("0.0100002"), px("90000.00"))])
run("L6 list: good + bad precision",
    lambda f: [f.limit(I, BUY, q("0.010000"), px("90000.00")), f.limit(I, BUY, q("0.0100002"), px("90000.00"))])
run("L7 list: reduce-only limit sells 0.06 + 0.06 @96000",
    lambda f: [f.limit(I, SELL, q("0.060000"), px("96000.00"), reduce_only=True),
               f.limit(I, SELL, q("0.060000"), px("96000.00"), reduce_only=True)])
run("L8 single: trailing stop buy 0.11 without trigger, offset 500",
    lambda f: [f.trailing_stop_market(I, BUY, q("0.110000"), trailing_offset=Decimal("500.00"),
                                      trailing_offset_type=TrailingOffsetType.PRICE)], as_list=False)
run("L9 single on a trade tick: market sell 0.11",
    lambda f: [f.market(I, SELL, q("0.110000"))], as_list=False, trades=True)
run("L10 list: two market buys 0.06 + 0.06",
    lambda f: [f.market(I, BUY, q("0.060000")), f.market(I, BUY, q("0.060000"))])
run("L11 list: sell 0.05 + sell 0.06 (free BTC 0.1)",
    lambda f: [f.limit(I, SELL, q("0.050000"), px("96000.00")), f.limit(I, SELL, q("0.060000"), px("96000.00"))])
run("L12 list: buy 0.06 @94000 + sell 0.05 @96000 + buy 0.05 @94000",
    lambda f: [f.limit(I, BUY, q("0.060000"), px("94000.00")), f.limit(I, SELL, q("0.050000"), px("96000.00")),
               f.limit(I, BUY, q("0.050000"), px("94000.00"))])
run("L13 single: market buy 0.05 with only BTC", lambda f: [f.market(I, BUY, q("0.050000"))], as_list=False,
    balances=[Money(Decimal("0.1"), BTC)])

print("balance_impact")
from nautilus_trader.accounting.accounts.cash import CashAccount  # noqa: E402,F401
e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
            starting_balances=[Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None)
e.add_instrument(BT)
e.add_data([QuoteTick(I, Price(95000.0, 2), Price(95010.0, 2), Quantity(5, 6), Quantity(5, 6), 60 * NS, 60 * NS)])
e.run()
acc = e.cache.account_for_venue(Venue("BINANCE"))
for inst, qty, p in ((BT, "0.012345", "95010.37"), (AAPL, "10", "150.02"),
                     (TestInstrumentProvider.es_future(2025, 3), "2", "5000.25")):
    for side in (BUY, SELL):
        try:
            r = acc.balance_impact(inst, q(qty), px(p), side)
            print(f"  {inst.id} {side.name} {qty} @ {p} -> {r!r}")
        except Exception as ex:  # noqa: BLE001
            print(f"  {inst.id} {side.name} ! {type(ex).__name__} {ex}")
e.dispose()
