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
"""black-box probe, part 61: SHORT SELLING on cash accounts per instrument kind, flat / long / partial, per order kind,
and the cash changes of buys and sells without a base currency (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, EUR, USD, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL


class S(Strategy):
    def __init__(self, inst, plan):
        super().__init__()
        self.inst = inst
        self.plan = plan
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        self.n += 1
        for kind, side, q, p in self.plan.get(self.n, []):
            f = self.order_factory
            qq = Quantity.from_str(q)
            if kind == "market":
                o = f.market(self.inst.id, side, qq)
            elif kind == "limit":
                o = f.limit(self.inst.id, side, qq, Price.from_str(p))
            elif kind == "stop":
                o = f.stop_market(self.inst.id, side, qq, Price.from_str(p))
            else:
                o = f.limit(self.inst.id, side, qq, Price.from_str(p), reduce_only=True)
            self.orders.append(o)
            self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == getattr(e, "client_order_id", None)),
                   "-")
        extra = f" qty={e.last_qty} px={e.last_px} comm={e.commission}" if name == "OrderFilled" else (
            f" {e.reason}" if hasattr(e, "reason") else "")
        print(f"    #{idx} {name}{extra}")

    def on_stop(self):
        acc = self.portfolio.account(self.inst.id.venue)
        for p in self.cache.positions():
            print(f"    position {p.side.name} qty={p.quantity} open={p.is_open}")
        print("    balances", sorted(f"{c.code}: total={b.total} locked={b.locked}"
                                     for c, b in acc.balances().items()), "states", len(acc.events))


def run(title, inst, venue, balances, plan, oms=OmsType.NETTING, T0=0):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue(venue), oms_type=oms, account_type=AccountType.CASH,
                starting_balances=balances, base_currency=None, bar_execution=False)
    e.add_instrument(inst)
    p, s = inst.price_precision, inst.size_precision
    mid = float(TICKS[inst.id.symbol.value])
    step = 10 ** -p
    e.add_data([QuoteTick(inst.id, Price(mid + i * 10 * step, p), Price(mid + i * 10 * step + 2 * step, p),
                          Quantity(10 ** 6, s), Quantity(10 ** 6, s), (T0 + (i + 1) * 60) * NS, (T0 + (i + 1) * 60) * NS)
                for i in range(3)])
    e.add_strategy(S(inst, plan))
    try:
        e.run()
    except Exception as ex:  # noqa: BLE001
        print("    run !", type(ex).__name__, str(ex)[:200])
    sys.stdout.flush()
    e.dispose()


EQ = TestInstrumentProvider.equity("AAPL", "XNAS")
FUT = TestInstrumentProvider.es_future(2025, 3) if hasattr(TestInstrumentProvider, "es_future") else None
FX = TestInstrumentProvider.default_fx_ccy("EUR/USD")
BT = TestInstrumentProvider.btcusdt_binance()
TICKS = {EQ.id.symbol.value: "150.00", FX.id.symbol.value: "1.10000", BT.id.symbol.value: "95000.00"}
if FUT is not None:
    TICKS[FUT.id.symbol.value] = "5000.00"
    print("future", FUT.id, type(FUT).__name__, "mult", FUT.multiplier, "size_prec", FUT.size_precision,
          "price_prec", FUT.price_precision, "class", FUT.instrument_class.name)
print("equity class", EQ.instrument_class.name, "fx", FX.instrument_class.name, "btc", BT.instrument_class.name)
U = [Money(100000, USD)]
run("Q1 equity: market buy 10, sell 15 next tick", EQ, "XNAS", U,
    {1: [("market", BUY, "10", None)], 2: [("market", SELL, "15", None)]})
run("Q2 equity: market buy 10, sell 10, sell 1", EQ, "XNAS", U,
    {1: [("market", BUY, "10", None)], 2: [("market", SELL, "10", None)], 3: [("market", SELL, "1", None)]})
run("Q3 equity: sell stop 10 @140 flat", EQ, "XNAS", U, {1: [("stop", SELL, "10", "140.00")]})
run("Q4 equity: buy 10, then two sell limits 10 @151 and 10 @152", EQ, "XNAS", U,
    {1: [("market", BUY, "10", None)], 2: [("limit", SELL, "10", "151.00"), ("limit", SELL, "10", "152.00")]})
run("Q5 equity HEDGING: market sell 10 flat", EQ, "XNAS", U, {1: [("market", SELL, "10", None)]}, OmsType.HEDGING)
run("Q6 equity: buy 10 @market, sell 10 @market, check cash", EQ, "XNAS", U,
    {1: [("market", BUY, "10", None)], 2: [("market", SELL, "10", None)]})
run("Q7 FX cash: market sell 100000 flat", FX, "SIM", [Money(100000, USD), Money(100000, EUR)],
    {1: [("market", SELL, "100000", None)]})
run("Q8 BTC cash: market sell 0.01 flat", BT, "BINANCE", [Money(10000, USDT), Money(Decimal(1), BTC)],
    {1: [("market", SELL, "0.010000", None)]})
if FUT is not None:
    run("Q9 future cash: market sell 1 flat", FUT, "GLBX", U, {1: [("market", SELL, "1", None)]}, T0=1717200000)
    run("Q10 future cash: market buy 1, check cash", FUT, "GLBX", [Money(1000000, USD)],
        {1: [("market", BUY, "1", None)], 2: [("market", SELL, "1", None)]}, T0=1717200000)
