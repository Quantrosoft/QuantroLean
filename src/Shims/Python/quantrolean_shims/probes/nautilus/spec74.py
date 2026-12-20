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
"""black-box probe, part 74: the risk engine on cash accounts: market and limit buys and sells against the free
balance, quote-quantity orders without a market, brackets, submit_order with an order list (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL
BT = TestInstrumentProvider.btcusdt_binance()
I = BT.id


def px(s):
    return Price.from_str(s)


def q(s):
    return Quantity.from_str(s)


class P(Strategy):
    def __init__(self, kind, make):
        super().__init__()
        self.kind = kind
        self.make = make
        self.n = 0
        self.orders = []

    def on_start(self):
        if self.kind == "quote":
            self.subscribe_quote_ticks(I)
        elif self.kind == "trade":
            self.subscribe_trade_ticks(I)
        else:
            self.subscribe_bars(BarType.from_str(f"{I}-1-MINUTE-{self.kind}-EXTERNAL"))

    def _go(self):
        self.n += 1
        if self.n == 1:
            for o in self.make(self.order_factory):
                self.orders.append(o)
                self.submit_order(o)

    def on_quote_tick(self, t):
        self._go()

    def on_trade_tick(self, t):
        self._go()

    def on_bar(self, b):
        self._go()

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
            print(f"    end #{i} {o.status.name} qty={o.quantity} filled={o.filled_qty}")


def run(title, make, kind="quote", balances=None, mx=None, account_type=AccountType.CASH):
    print(title)
    sys.stdout.flush()
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=account_type,
                starting_balances=balances or [Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None,
                bar_execution=True)
    e.add_instrument(BT)
    size = Quantity(5, 6)
    if kind == "quote":
        data = [QuoteTick(I, Price(b, 2), Price(a, 2), size, size, (i + 1) * 60 * NS, (i + 1) * 60 * NS)
                for i, (b, a) in enumerate([(95000.0, 95010.0), (95100.0, 95110.0)])]
    elif kind == "trade":
        data = [TradeTick(I, Price(p, 2), size, AggressorSide.BUYER, TradeId(str(i + 1)), (i + 1) * 60 * NS,
                          (i + 1) * 60 * NS) for i, p in enumerate([95005.0, 95105.0])]
    else:
        bt = BarType.from_str(f"{I}-1-MINUTE-{kind}-EXTERNAL")
        data = [Bar(bt, Price(o, 2), Price(h, 2), Price(lo, 2), Price(c, 2), Quantity(100, 6), (i + 1) * 60 * NS,
                    (i + 1) * 60 * NS) for i, (o, h, lo, c) in
                enumerate([(94900.0, 95200.0, 94800.0, 95000.0), (95000.0, 95300.0, 94950.0, 95100.0)])]
    e.add_data(data)
    e.add_strategy(P(kind, make))
    if mx is not None:
        e.kernel.risk_engine.set_max_notional_per_order(I, mx)
    try:
        e.run()
    except Exception as ex:  # noqa: BLE001
        print("    run ! ", type(ex).__name__, str(ex)[:160])
    sys.stdout.flush()
    e.dispose()


run("a max 5 + buy 0.00009", lambda f: [f.market(I, BUY, q("0.000090"))], mx=Decimal("5"))
run("b cash 5 USDT + buy 0.00009", lambda f: [f.market(I, BUY, q("0.000090"))],
    balances=[Money(5, USDT), Money(Decimal("0.1"), BTC)])
run("c max 5000 + buy 0.11", lambda f: [f.market(I, BUY, q("0.110000"))], mx=Decimal("5000"))
run("d cash 9501 + buy 0.1 (equal)", lambda f: [f.market(I, BUY, q("0.100000"))],
    balances=[Money(9501, USDT), Money(Decimal("0.1"), BTC)])
run("e max 9501 + buy 0.1 (equal)", lambda f: [f.market(I, BUY, q("0.100000"))], mx=Decimal("9501"))
run("f reduce-only sell 0.00009", lambda f: [f.market(I, SELL, q("0.000090"), reduce_only=True)])
run("f2 reduce-only buy 0.2", lambda f: [f.market(I, BUY, q("0.200000"), reduce_only=True)])
run("g quote sell 9 USDT", lambda f: [f.market(I, SELL, q("9.000000"), quote_quantity=True)])
run("g2 quote buy 9 USDT", lambda f: [f.market(I, BUY, q("9.000000"), quote_quantity=True)])
for kind in ("LAST", "BID", "ASK", "MID", "trade"):
    run(f"h {kind}: buy 0.11", lambda f: [f.market(I, BUY, q("0.110000"))], kind=kind)
    run(f"h {kind}: sell 0.00009", lambda f: [f.market(I, SELL, q("0.000090"))], kind=kind)
    run(f"h {kind}: quote buy 10500 USDT", lambda f: [f.market(I, BUY, q("10500.000000"), quote_quantity=True)],
        kind=kind)
run("i only BTC: buy 0.0002", lambda f: [f.market(I, BUY, q("0.000200"))], balances=[Money(Decimal("0.1"), BTC)])
run("i2 only USDT: sell 0.0002", lambda f: [f.market(I, SELL, q("0.000200"))], balances=[Money(10000, USDT)])
run("j exact -1: cash 9509.501 + buy 0.1", lambda f: [f.market(I, BUY, q("0.100000"))],
    balances=[Money(Decimal("9509.501"), USDT), Money(Decimal("0.1"), BTC)])
run("k trailing stop buy 0.11", lambda f: [f.trailing_stop_market(I, BUY, q("0.110000"), trailing_offset=Decimal("100"),
                                                                  trigger_price=px("96000.00"))])
run("l limit buy 0.11 @90000 + limit buy 0.0001 @90000 (2 orders)",
    lambda f: [f.limit(I, BUY, q("0.110000"), px("90000.00")), f.limit(I, BUY, q("0.000100"), px("90000.00"))])
run("m bracket buy 0.11", lambda f: [f.bracket(I, BUY, q("0.110000"), sl_trigger_price=px("90000.00"),
                                               tp_price=px("99000.00"))])
