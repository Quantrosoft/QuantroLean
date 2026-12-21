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
"""black-box probe, part 18: add_venue defaults, fills after trade ticks, marketable limits, stop-limit, LIT,
bracket with a resting entry, reduce-only when flat, cancel of a bracket parent, margin of open orders (argv[1])"""
import inspect
import re
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OrderSide, OrderType  # noqa: E402
from nautilus_trader.model.identifiers import TradeId, Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
print("add_venue", inspect.signature(BacktestEngine.add_venue))
print("add_data", inspect.signature(BacktestEngine.add_data))
print("run", inspect.signature(BacktestEngine.run))


def p(x):
    return Price(x, 5)


def q(n):
    return Quantity.from_int(n)


def clean(s):
    s = re.sub(r"event_id=[0-9a-f-]+", "E", str(s))
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    s = re.sub(r"OL-2023\d+-\d+-\d+-\d+-(\d+)", r"OL-\1", s)
    s = re.sub(r"T-[0-9a-f]+-(\d+)", r"T-\1", s)
    s = s.replace("trader_id=BACKTESTER-001, strategy_id=Probe-000, instrument_id=EUR/USD.SIM, ", "")
    s = re.sub(r", emulation_trigger=NO_TRIGGER, trigger_instrument_id=None", "", s)
    s = re.sub(r", exec_algorithm_id=None, exec_algorithm_params=None, exec_spawn_id=None, tags=None", "", s)
    return s


class Probe(Strategy):
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.n = 0

    def say(self, what, obj=""):
        print(f"{(self.clock.timestamp_ns() - T0) // 1_000_000:>7} {what}: {clean(repr(obj))[:700]}")

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)
        self.subscribe_trade_ticks(INST.id)

    def on_quote_tick(self, tick):
        self.n += 1
        self.say(f"quote {self.n}", f"{tick.bid_price}x{tick.bid_size}/{tick.ask_price}x{tick.ask_size}")
        act = self.plan.get(("q", self.n))
        if act:
            act(self)

    def on_trade_tick(self, tick):
        self.say("trade", f"{tick.price}x{tick.size}")
        act = self.plan.get(("t", self.n))
        if act:
            act(self)

    def on_event(self, event):
        name = type(event).__name__
        if name in ("OrderInitialized",):
            self.say(name, (event.order_type.name, event.side.name, event.quantity, event.options,
                            event.contingency_type.name, event.linked_order_ids, event.parent_order_id,
                            event.order_list_id, event.reduce_only, event.post_only))
            return
        self.say("ev", event)

    def acc(self):
        a = self.portfolio.account(Venue("SIM"))
        self.say("account", (a.balance_total(), a.balance_locked(), a.margins_init(), a.margins_maint()))


def run(label, plan, quotes, trades=()):
    print("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for i, x in enumerate(quotes):
        ts = T0 + i * 20_000_000_000 + 1_000_000_000
        data.append(QuoteTick(INST.id, p(x), p(x + 0.0001), q(1000000), q(1000000), ts, ts))
    for k, (i, x, size) in enumerate(trades):
        ts = T0 + i * 20_000_000_000 + 1_000_000_000
        data.append(TradeTick(INST.id, p(x), q(size), AggressorSide.BUYER, TradeId(f"t{k}"), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe(plan))
    engine.run()
    print("account end", engine.portfolio.account(Venue("SIM")).balance_total(USD))
    engine.dispose()


F = lambda s: s.order_factory  # noqa: E731
QS = [1.10000, 1.10010, 1.10030, 1.09990, 1.09950, 1.09900, 1.09980, 1.10050, 1.10100, 1.10020]

run("market after trade tick", {
    ("t", 1): lambda s: s.submit_order(F(s).market(INST.id, OrderSide.BUY, q(300000))),
    ("q", 2): lambda s: s.submit_order(F(s).market(INST.id, OrderSide.SELL, q(300000))),
}, QS[:4], trades=[(0, 1.10005, 100000), (2, 1.10050, 50000)])

run("marketable limit + open-order margin", {
    ("q", 1): lambda s: (s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(100000), p(1.10100))),
                         s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(2000000), p(1.10500))),
                         s.submit_order(F(s).limit(INST.id, OrderSide.SELL, q(100000), p(1.12000)))),
    ("q", 2): lambda s: s.acc(),
    ("q", 3): lambda s: (s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(50000), p(1.09000))), s.acc()),
    ("q", 4): lambda s: s.acc(),
}, QS[:5])

run("stop-limit, LIT, stop-market buy", {
    ("q", 1): lambda s: (
        s.submit_order(F(s).stop_limit(INST.id, OrderSide.SELL, q(10000), p(1.09950), p(1.09990))),
        s.submit_order(F(s).limit_if_touched(INST.id, OrderSide.BUY, q(10000), p(1.09960), p(1.09980))),
        s.submit_order(F(s).stop_market(INST.id, OrderSide.BUY, q(10000), p(1.10040))),
        s.submit_order(F(s).stop_market(INST.id, OrderSide.BUY, q(10000), p(1.09990)))),
}, QS)

run("bracket with limit entry, cancel parent; reduce-only flat", {
    ("q", 1): lambda s: (
        s.submit_order(F(s).market(INST.id, OrderSide.SELL, q(10000), reduce_only=True)),
        s.submit_order_list(F(s).bracket(INST.id, OrderSide.BUY, q(10000), entry_order_type=OrderType.LIMIT,
                                         entry_price=p(1.09960), sl_trigger_price=p(1.09900), tp_price=p(1.10060))),
        s.submit_order_list(F(s).bracket(INST.id, OrderSide.SELL, q(20000), entry_order_type=OrderType.LIMIT,
                                         entry_price=p(1.10200), sl_trigger_price=p(1.10300), tp_price=p(1.10000)))),
    ("q", 3): lambda s: s.cancel_order([o for o in s.cache.orders_open() if o.price == p(1.10200)][0]),
    ("q", 7): lambda s: [s.say("order", o) for o in s.cache.orders()],
}, QS)


class Pids(Probe):
    """the position id each order carries after every event"""

    def on_event(self, event):
        super().on_event(event)
        if type(event).__name__ != "OrderInitialized":
            print("         pids", [(str(o.client_order_id)[-1:], str(o.position_id),
                                      str(self.cache.position_id(o.client_order_id))) for o in self.cache.orders()],
                  # sorted: the original lists them in a fixed hash order (bracket O-1..3: 2, 3, 1; O-2..4: 3, 2, 4)
                  sorted(str(o.client_order_id)[-1:] for p_ in self.cache.positions()
                         for o in self.cache.orders_for_position(p_.id)))


def run_pids(label, plan, quotes):
    print("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    engine.add_data([QuoteTick(INST.id, p(x), p(x + 0.0001), q(1000000), q(1000000),
                               T0 + i * 20_000_000_000 + 1_000_000_000, T0 + i * 20_000_000_000 + 1_000_000_000)
                     for i, x in enumerate(quotes)])
    engine.add_strategy(Pids(plan))
    engine.run()
    engine.dispose()


run_pids("position ids: bracket with market entry, take profit fills", {
    ("q", 1): lambda s: s.submit_order_list(F(s).bracket(INST.id, OrderSide.BUY, q(10000), sl_trigger_price=p(1.09900),
                                                         tp_price=p(1.10060))),
}, QS)
run_pids("position ids: bracket with limit entry, stop loss fills", {
    ("q", 1): lambda s: s.submit_order_list(F(s).bracket(INST.id, OrderSide.BUY, q(10000),
                                                         entry_order_type=OrderType.LIMIT, entry_price=p(1.09960),
                                                         sl_trigger_price=p(1.09900), tp_price=p(1.10060))),
}, QS)
run_pids("position ids: plain limit order while a position is open, then canceled", {
    ("q", 1): lambda s: s.submit_order(F(s).market(INST.id, OrderSide.BUY, q(10000))),
    ("q", 2): lambda s: s.submit_order(F(s).limit(INST.id, OrderSide.SELL, q(10000), p(1.12000))),
    ("q", 3): lambda s: s.cancel_all_orders(INST.id),
}, QS[:5])
run_pids("position ids: canceled order first, then a bracket with market entry", {
    ("q", 1): lambda s: (s.submit_order(F(s).limit(INST.id, OrderSide.BUY, q(10000), p(1.09000))),
                         s.cancel_all_orders(INST.id)),
    ("q", 2): lambda s: s.submit_order_list(F(s).bracket(INST.id, OrderSide.BUY, q(10000), sl_trigger_price=p(1.09900),
                                                         tp_price=p(1.10060))),
}, QS[:4])
