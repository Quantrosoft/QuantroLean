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
"""spec41: what the original refuses - request_* without their required start, writing order_id_tag, DataType of a
class with its own metaclass or of a non-type, a timer canceled in its own callback, an order whose quantity
precision differs from the instrument's, a trailing stop on LAST_PRICE with only quotes fed, timer events due in a
data gap when the callback cancels its timer or sets another (argv[1] = site path)"""
import abc
import datetime as dt
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.core.data import Data  # noqa: E402
from nautilus_trader.model.currencies import USD, USDT  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, DataType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import (AccountType, OmsType, OrderSide, TrailingOffsetType,  # noqa: E402
                                         TriggerType)
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
BTC = TestInstrumentProvider.btcusdt_binance()
IID = INST.id
SEC = 1_000_000_000
T0 = 1_700_000_000_000_000_000
BT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-EXTERNAL")
LAST1 = BarType.from_str("EUR/USD.SIM-1-MINUTE-LAST-EXTERNAL")


def say(*a):
    print(*a, flush=True)


def tryit(label, f):
    try:
        out = f()
        say(label, "->", type(out).__name__ if label.startswith("req") else out)
    except Exception as e:  # noqa: BLE001
        say(label, "raised", type(e).__name__, str(e)[:200])


class Meta(abc.ABCMeta):
    pass


class WithAbc(Data, metaclass=Meta):
    pass


class Plain(Data):
    pass


class Probe(Strategy):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.sent = False
        self.fired = 0

    def on_start(self):
        if self.mode == "gap":
            self.clock.set_timer("g", dt.timedelta(seconds=2), callback=self._g)
            self.clock.set_timer("h", dt.timedelta(seconds=3), callback=self._h)
            return
        if self.mode.startswith("bars_"):
            self.subscribe_bars(LAST1 if self.mode.startswith("bars_last") else BT)
            return
        if self.mode != "api":
            self.subscribe_quote_ticks(BTC.id if self.mode == "precision_btc" else IID)
            return
        start = dt.datetime(2023, 11, 1, tzinfo=dt.timezone.utc)
        tryit("request_bars(bt)", lambda: self.request_bars(BT))
        tryit("request_bars(bt, None)", lambda: self.request_bars(BT, None))
        tryit("request_bars(bt, start=)", lambda: self.request_bars(BT, start=start))
        tryit("request_quote_ticks(iid)", lambda: self.request_quote_ticks(IID))
        tryit("request_quote_ticks(iid, None)", lambda: self.request_quote_ticks(IID, None))
        tryit("request_trade_ticks(iid, None)", lambda: self.request_trade_ticks(IID, None))
        tryit("request_aggregated_bars([bt], None)", lambda: self.request_aggregated_bars([BT], None))
        tryit("request_data(dt, None)", lambda: self.request_data(DataType(Plain), None))
        tryit("request_bars(bt, start, end before start)",
              lambda: self.request_bars(BT, start, start - dt.timedelta(days=1)))
        tryit("request_trade_ticks(iid)", lambda: self.request_trade_ticks(IID))
        tryit("request_aggregated_bars([bt])", lambda: self.request_aggregated_bars([BT]))
        tryit("request_instrument(iid)", lambda: self.request_instrument(IID))
        tryit("request_data(dt)", lambda: self.request_data(DataType(Plain)))
        tryit("order_id_tag =", lambda: setattr(self, "order_id_tag", "X"))
        tryit("order_id_tag", lambda: self.order_id_tag)
        tryit("change_order_id_tag", lambda: (self.change_order_id_tag("007"), self.order_id_tag, str(self.id)))
        tryit("DataType(plain)", lambda: str(DataType(Plain)))
        tryit("DataType(plain, meta)", lambda: (str(DataType(Plain, {"a": 1})), repr(DataType(Plain, {"a": 1})),
                                                DataType(Plain, {"a": 1}).topic))
        tryit("DataType(plain) repr topic", lambda: (repr(DataType(Plain)), DataType(Plain).topic))
        tryit("DataType(own metaclass)", lambda: str(DataType(WithAbc)))
        tryit("DataType(5)", lambda: str(DataType(5)))
        tryit("DataType(int)", lambda: str(DataType(int)))
        self.clock.set_timer("t1", dt.timedelta(seconds=2), callback=self._t1)
        self.clock.set_timer("t2", dt.timedelta(seconds=2), stop_time=self.clock.utc_now() + dt.timedelta(seconds=2),
                             callback=self._t2)
        self.clock.set_time_alert("t3", self.clock.utc_now() + dt.timedelta(seconds=3), callback=self._t3)

    def _g(self, event):
        say("g fired", (event.ts_event - T0) / SEC, "now", (self.clock.timestamp_ns() - T0) / SEC, "names",
            self.clock.timer_names)
        tryit("cancel g", lambda: self.clock.cancel_timer("g"))
        if self.fired == 0:
            self.fired = 1
            self.clock.set_time_alert("k", self.clock.utc_now() + dt.timedelta(seconds=1), callback=self._k)

    def _h(self, event):
        say("h fired", (event.ts_event - T0) / SEC, "now", (self.clock.timestamp_ns() - T0) / SEC)

    def _k(self, event):
        say("k fired", (event.ts_event - T0) / SEC, "now", (self.clock.timestamp_ns() - T0) / SEC)

    def on_quote_tick_gap(self, tick):
        say("quote", (tick.ts_event - T0) / SEC)

    def _t1(self, event):
        self.fired += 1
        say("t1 fired", event.name, "names", self.clock.timer_names)
        tryit("cancel t1 in its callback", lambda: self.clock.cancel_timer("t1"))

    def _t2(self, event):
        say("t2 fired", event.name, "names", self.clock.timer_names)
        tryit("cancel t2 (stop time reached) in its callback", lambda: self.clock.cancel_timer("t2"))

    def _t3(self, event):
        say("t3 fired", event.name, "names", self.clock.timer_names)
        tryit("cancel t3 (alert) in its callback", lambda: self.clock.cancel_timer("t3"))

    def on_bar(self, bar):
        if self.sent:
            return
        self.sent = True
        trig = TriggerType.LAST_PRICE if self.mode.endswith("_last") else TriggerType.DEFAULT
        self.submit_order(self.order_factory.market(IID, OrderSide.BUY, Quantity.from_int(10000)))
        self.submit_order(self.order_factory.trailing_stop_market(
            IID, OrderSide.SELL, Quantity.from_int(10000), trailing_offset=Decimal("0.0010"),
            trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=trig, reduce_only=True))
        say("submitted", self.mode)

    def on_quote_tick(self, tick):
        if self.mode == "gap":
            self.on_quote_tick_gap(tick)
            return
        if self.sent:
            return
        self.sent = True
        if self.mode == "precision":
            for q in (Quantity.from_str("10000.0"), Quantity.from_str("10000")):
                say("submit market buy", repr(q))
                self.submit_order(self.order_factory.market(IID, OrderSide.BUY, q))
        elif self.mode == "precision_btc":
            for q in (Quantity.from_str("0.001"), Quantity.from_str("0.001000")):
                say("submit market buy", repr(q))
                self.submit_order(self.order_factory.market(BTC.id, OrderSide.BUY, q))
        elif self.mode.startswith("trail"):
            trig = TriggerType.LAST_PRICE if self.mode == "trail_last" else TriggerType.DEFAULT
            self.submit_order(self.order_factory.market(IID, OrderSide.BUY, Quantity.from_int(10000)))
            self.submit_order(self.order_factory.trailing_stop_market(
                IID, OrderSide.SELL, Quantity.from_int(10000), trailing_offset=Decimal("0.0010"),
                trailing_offset_type=TrailingOffsetType.PRICE, trigger_type=trig, reduce_only=True))
            say("submitted", self.mode)

    def on_order_event(self, e):
        name = type(e).__name__
        if name in ("OrderFilled",):
            say("event", name, e.order_side.name, e.last_qty, "@", e.last_px)
        elif name in ("OrderRejected", "OrderDenied", "OrderCanceled"):
            say("event", name, getattr(e, "reason", ""))
        else:
            say("event", name)


def run(mode):
    say("=====", mode)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(bypass_logging=True)))
    data = []
    if mode == "precision_btc":
        engine.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                         starting_balances=[Money(1_000_000, USDT)], base_currency=USDT)
        engine.add_instrument(BTC)
        for i in range(4):
            ts = T0 + (1 + i) * SEC
            data.append(QuoteTick(BTC.id, Price(50000 + i, 2), Price(50001 + i, 2), Quantity(5, 6), Quantity(5, 6),
                                  ts, ts))
    else:
        engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                         starting_balances=[Money(1_000_000, USD)], base_currency=USD)
        engine.add_instrument(INST)
        steps = [1, 11, 12] if mode == "gap" else range(1, 9)
        if mode.startswith("bars_"):
            bt = LAST1 if mode.startswith("bars_last") else BT
            for i in range(6):
                c = 1.1 + i * 0.0003
                ts = T0 + (i + 1) * 60 * SEC
                data.append(Bar(bt, Price(c, 5), Price(c + 0.0004, 5), Price(c - 0.0004, 5), Price(c, 5),
                                Quantity.from_int(100000), ts, ts))
            steps = []
        for i, sec in enumerate(steps):
            px = 1.1 + i * 0.0001
            ts = T0 + sec * SEC
            data.append(QuoteTick(IID, Price(px, 5), Price(px + 0.0002, 5), Quantity.from_int(50000),
                                  Quantity.from_int(50000), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe(mode))
    try:
        engine.run()
        say("run ended")
    except Exception as exc:  # noqa: BLE001
        say("run raised", type(exc).__name__, str(exc)[:200])
    engine.dispose()


run("api")
run("precision")
run("trail_last")
run("trail_default")
run("precision_btc")
run("bars_last_last")
run("bars_bid_last")
run("bars_bid_default")
run("gap")
