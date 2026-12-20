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
"""black-box probe, part 51: the risk engine on cash accounts: size limits of quote-quantity orders, the instrument's
min/max notional, order lists and brackets, fills in a currency the account does not hold (argv[1] = site)"""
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


SMALL = inst(max_quantity="0.050000", min_quantity="0.001000")
run("1 max qty 0.05: quote buy 9000 USDT", lambda f: [f.market(I, BUY, q("9000.000000"), quote_quantity=True)], SMALL)
run("2 max qty 0.05: quote buy 4000 USDT", lambda f: [f.market(I, BUY, q("4000.000000"), quote_quantity=True)], SMALL)
run("3 min qty 0.001: quote buy 50 USDT", lambda f: [f.market(I, BUY, q("50.000000"), quote_quantity=True)], SMALL)
run("4 min qty 0.001: buy 0.0005", lambda f: [f.market(I, BUY, q("0.000500"))], SMALL)
run("5 instrument max_notional 5000: buy 0.06", lambda f: [f.market(I, BUY, q("0.060000"))],
    inst(max_notional="5000.00000000 USDT"))
run("6 list: limit buys 0.06 + 0.06 @94000",
    lambda f: [f.create_list([f.limit(I, BUY, q("0.060000"), px("94000.00")),
                              f.limit(I, BUY, q("0.060000"), px("94000.00"))])])
run("7 list: limit sells 0.06 + 0.06 @96000",
    lambda f: [f.create_list([f.limit(I, SELL, q("0.060000"), px("96000.00")),
                              f.limit(I, SELL, q("0.060000"), px("96000.00"))])])
run("8 bracket buy 0.05", lambda f: [f.bracket(I, BUY, q("0.050000"), sl_trigger_price=px("90000.00"),
                                               tp_price=px("99000.00"))])
run("9 bracket buy 0.11", lambda f: [f.bracket(I, BUY, q("0.110000"), sl_trigger_price=px("90000.00"),
                                               tp_price=px("99000.00"))])
run("10 bracket sell 0.08", lambda f: [f.bracket(I, SELL, q("0.080000"), sl_trigger_price=px("99000.00"),
                                                 tp_price=px("90000.00"))])
run("11 list: limit buy 0.0001 @94000 (min notional) + limit buy 0.01 @94000",
    lambda f: [f.create_list([f.limit(I, BUY, q("0.000100"), px("94000.00")),
                              f.limit(I, BUY, q("0.010000"), px("94000.00"))])])
run("12 only BTC: buy 0.0002", lambda f: [f.market(I, BUY, q("0.000200"))], balances=[Money(Decimal("0.1"), BTC)])
run("13 only USDT: sell 0.0002", lambda f: [f.market(I, SELL, q("0.000200"))], balances=[Money(10000, USDT)])
run("14 only BTC: buy 0.0002 then sell 0.0002",
    lambda f: [f.market(I, BUY, q("0.000200")), f.market(I, SELL, q("0.000200"))],
    balances=[Money(Decimal("0.1"), BTC)])
run("15 submit_order(OrderList)", lambda f: [type("X", (), {"orders": None})()] and [], SMALL)
