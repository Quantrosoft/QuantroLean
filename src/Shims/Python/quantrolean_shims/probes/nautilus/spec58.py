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
"""black-box probe, part 58: cash locks of reduce-only and contingent orders: plain and reduce-only sells after a buy,
brackets with market and limit entries (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.instruments import CurrencyPair  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL
BASE = TestInstrumentProvider.btcusdt_binance()
I = BASE.id


def inst(**kw):
    d = CurrencyPair.to_dict(BASE)
    d.update(kw)
    return CurrencyPair.from_dict(d)


def px(s):
    return Price.from_str(s)


def q(s):
    return Quantity.from_str(s)


class P(Strategy):
    def __init__(self, make):
        super().__init__()
        self.make = make
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(I)

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for o in self.make(self.order_factory):
                if hasattr(o, "orders"):
                    self.orders.extend(o.orders)
                    self.submit_order_list(o)
                else:
                    self.orders.append(o)
                    self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if not name.startswith("Order") or name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == e.client_order_id), "?")
        extra = ""
        if name == "OrderFilled":
            extra = f" qty={e.last_qty} px={e.last_px}"
        elif name == "OrderUpdated":
            extra = f" qty={e.quantity}"
        elif name in ("OrderRejected", "OrderDenied"):
            extra = f" {e.reason}"
        print(f"    #{idx} {name}{extra}")

    def on_stop(self):
        for i, o in enumerate(self.orders):
            print(f"    end #{i} {o.order_type.name} {o.side.name} {o.status.name} qty={o.quantity} "
                  f"filled={o.filled_qty} ro={o.is_reduce_only}")
        acc = self.portfolio.account(I.venue)
        print("    balances", sorted(f"{c.code}: total={b.total} locked={b.locked} free={b.free}"
                                     for c, b in acc.balances().items()), "states", len(acc.events))
        for p in self.cache.positions():
            print(f"    position {p.side.name} qty={p.quantity} realized={p.realized_pnl}")


def run(title, make, instrument=BASE, balances=None):
    print(title)
    sys.stdout.flush()
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances or [Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None)
    e.add_instrument(instrument)
    size = Quantity(5, 6)
    e.add_data([QuoteTick(I, Price(b, 2), Price(a, 2), size, size, (i + 1) * 60 * NS, (i + 1) * 60 * NS)
                for i, (b, a) in enumerate([(95000.0, 95010.0), (95100.0, 95110.0), (95200.0, 95210.0)])])
    e.add_strategy(P(make))
    try:
        e.run()
    except Exception as ex:  # noqa: BLE001
        print("    run ! ", type(ex).__name__, str(ex)[:160])
    sys.stdout.flush()
    e.dispose()


from nautilus_trader.model.enums import ContingencyType, OrderType  # noqa: E402


def two_step(first, second):
    """first list on tick 1, second list on tick 2"""
    calls = {"n": 0}

    def make(f):
        calls["n"] += 1
        return first(f) if calls["n"] == 1 else second(f)
    return make


class P2(P):
    def on_quote_tick(self, t):
        self.n += 1
        if self.n <= 2:
            for o in self.make(self.order_factory):
                if hasattr(o, "orders"):
                    self.orders.extend(o.orders)
                    self.submit_order_list(o)
                else:
                    self.orders.append(o)
                    self.submit_order(o)

    def on_event(self, e):
        super().on_event(e)
        name = type(e).__name__
        if name in ("OrderAccepted", "OrderFilled", "OrderCanceled", "OrderUpdated"):
            acc = self.portfolio.account(I.venue)
            print("      locked", sorted(f"{c.code}={b.locked}" for c, b in acc.balances().items()))


P_ORIG = P
P = P2
buy = lambda f: [f.market(I, BUY, q("0.050000"))]  # noqa: E731
run("A buy, then limit sell 0.05 (not reduce-only)", two_step(buy, lambda f: [f.limit(I, SELL, q("0.050000"), px("99000.00"))]))
run("B buy, then limit sell 0.05 reduce-only", two_step(buy, lambda f: [f.limit(I, SELL, q("0.050000"), px("99000.00"), reduce_only=True)]))
run("C buy, then stop sell 0.05", two_step(buy, lambda f: [f.stop_market(I, SELL, q("0.050000"), px("90000.00"))]))
run("D buy, then stop sell 0.05 reduce-only", two_step(buy, lambda f: [f.stop_market(I, SELL, q("0.050000"), px("90000.00"), reduce_only=True)]))
run("E no position: limit sell 0.05 reduce-only", lambda f: [f.limit(I, SELL, q("0.050000"), px("99000.00"), reduce_only=True)])
run("F limit buy 0.01 reduce-only", lambda f: [f.limit(I, BUY, q("0.010000"), px("90000.00"), reduce_only=True)])
run("G bracket with limit entry", lambda f: [f.bracket(I, BUY, q("0.050000"), entry_order_type=OrderType.LIMIT, entry_price=px("94000.00"), sl_trigger_price=px("90000.00"), tp_price=px("99000.00"))])
run("H bracket sell 0.05", lambda f: [f.bracket(I, SELL, q("0.050000"), sl_trigger_price=px("99000.00"), tp_price=px("90000.00"))])
run("J buy, then two limit sells 0.03 reduce-only + 0.03 plain", two_step(buy, lambda f: [f.limit(I, SELL, q("0.030000"), px("99000.00"), reduce_only=True), f.limit(I, SELL, q("0.030000"), px("99500.00"))]))
