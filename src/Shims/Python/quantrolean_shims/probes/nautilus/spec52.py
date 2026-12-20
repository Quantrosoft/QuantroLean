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
"""black-box probe, part 52: the matching price that orders submitted on the same quote tick see after a resting buy
limit filled at its limit above the new ask: with and without other resting orders, after cancels, after market fills,
stops, limits and post-only limits, in on_order_filled, on_position_opened and on_quote_tick (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL
FX = TestInstrumentProvider.default_fx_ccy("EUR/USD")
I = FX.id
Q = Quantity.from_int(1000000)


def px(s):
    return Price.from_str(s)


class P(Strategy):
    def __init__(self, where, follow):
        super().__init__()
        self.where = where
        self.follow = follow
        self.n = 0
        self.done = False
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(I)

    def _sub(self, o):
        self.orders.append(o)
        self.submit_order(o)

    def on_quote_tick(self, t):
        self.n += 1
        print(f"  tick {self.n} {t.bid_price}/{t.ask_price}")
        if self.n == 1:
            self._sub(self.order_factory.market(I, SELL, Q))
            self._sub(self.order_factory.limit(I, BUY, Q, px("1.04910")))
            ws = getattr(self, "with_stop", False)
            if ws is True:
                self._sub(self.order_factory.stop_market(I, BUY, Q, px("1.05400")))
            elif ws == "far_sell":
                self._sub(self.order_factory.limit(I, SELL, Q, px("1.10000")))
        elif self.n == 2 and self.where == "tick":
            self._follow()

    def _follow(self):
        if self.done:
            return
        self.done = True
        for kind, side, p in self.follow:
            f = self.order_factory
            if kind == "market":
                o = f.market(I, side, Q)
            elif kind == "post":
                o = f.limit(I, side, Q, px(p), post_only=True)
            elif kind == "opened":
                self.on_open = (side, p)
                continue
            else:
                o = f.limit(I, side, Q, px(p)) if kind == "limit" else f.stop_market(I, side, Q, px(p))
            self._sub(o)

    def on_position_closed(self, e):
        mode = getattr(self, "on_close", None)
        if mode == "cancel_all":
            self.cancel_all_orders(I)
        elif mode == "cancel_one":
            for o in self.orders:
                if o.is_open:
                    self.cancel_order(o)
                    break

    def on_position_opened(self, e):
        side_p = getattr(self, "on_open", None)
        if side_p is not None and self.n == 2:
            self.on_open = None
            self._sub(self.order_factory.stop_market(I, side_p[0], Q, px(side_p[1])))

    def on_order_filled(self, e):
        if self.where == "filled" and self.n == 2:
            self._follow()

    def on_event(self, e):
        name = type(e).__name__
        if not name.startswith("Order") or name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == e.client_order_id), "?")
        extra = ""
        if name == "OrderFilled":
            extra = f" px={e.last_px} {e.liquidity_side.name}"
        elif name == "OrderRejected":
            extra = f" {e.reason}"
        print(f"    #{idx} {name}{extra}")


def run(title, where, follow, ticks, on_close=None, with_stop=False):
    print(title, where, on_close, with_stop)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(1000000, USD)], base_currency=USD)
    e.add_instrument(FX)
    big = Quantity.from_int(10 ** 9)
    e.add_data([QuoteTick(I, px(b), px(a), big, big, (i + 1) * 60 * NS, (i + 1) * 60 * NS)
                for i, (b, a) in enumerate(ticks)])
    s = P(where, follow)
    s.on_close = on_close
    s.with_stop = with_stop
    e.add_strategy(s)
    e.run()
    e.dispose()


T = [("1.05000", "1.05002"), ("1.04638", "1.04640"), ("1.04700", "1.04702")]
T2 = [("1.05000", "1.05000"), ("1.04638", "1.04638"), ("1.04700", "1.04700")]
MS = [("market", SELL, None), ("opened", BUY, "1.04838")]
run("C1", "tick", MS, T2, "cancel_all", True)
run("C2", "tick", MS, T2, "cancel_all", False)
run("C3", "tick", MS, T2, None, True)
run("C4", "tick", MS, T2, "cancel_one", True)
run("C5 limit buy 1.04800 after cancel", "tick", [("limit", BUY, "1.04800")], T2, "cancel_all", True)
run("D2 far limit then stop", "tick", [("limit", BUY, "1.00000"), ("stop", BUY, "1.04838")], T2)
run("D3 stop then far limit", "tick", [("stop", BUY, "1.04838"), ("limit", BUY, "1.00000")], T2)
run("D4 resting far sell, market sell, opened stop", "tick", MS, T2, None, "far_sell")
run("D5 resting stop, direct stop", "tick", [("stop", BUY, "1.04838")], T2, None, True)
run("D6 resting stop, direct limit buy 1.04800", "tick", [("limit", BUY, "1.04800")], T2, None, True)
run("D8 post-only buy 1.04900", "tick", [("post", BUY, "1.04900")], T2)
run("D9 post-only buy 1.04950", "tick", [("post", BUY, "1.04950")], T2)
run("D10 market buy, then post-only buy 1.04900", "tick", [("market", BUY, None), ("post", BUY, "1.04900")], T2)
run("D7 two far limits then stop", "tick", [("limit", BUY, "1.00000"), ("limit", BUY, "1.00001"),
                                           ("stop", BUY, "1.04838")], T2)
run("market sell, stop buy 1.04838", "tick", [("market", SELL, None), ("stop", BUY, "1.04838")], T2)
run("market sell, then on opened stop buy 1.04838", "tick", [("market", SELL, None), ("opened", BUY, "1.04838")], T2)
run("limit sell 1.04638, then on opened stop buy 1.04838", "tick",
    [("limit", SELL, "1.04638"), ("opened", BUY, "1.04838")], T2)
run("market buy, stop sell 1.04700", "tick", [("market", BUY, None), ("stop", SELL, "1.04700")], T2)
for where in ("filled", "tick"):
    run("stop buy 1.04838", where, [("stop", BUY, "1.04838")], T)
    run("limit buy 1.04800", where, [("limit", BUY, "1.04800")], T)
    run("stop sell 1.04700", where, [("stop", SELL, "1.04700")], T)
    run("limit sell 1.04600", where, [("limit", SELL, "1.04600")], T)
