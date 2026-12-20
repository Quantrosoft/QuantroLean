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
"""black-box probe, part 83: a strategy's own attributes and methods with the names of the base's private fields
(_state, _trader_id, _order_id_tag, _indicators, _run, _execute, ...): do they touch the base (state, ids, start,
orders, indicators)? Which of _log / _clock / _msgbus / _start ... can it assign, and does a method _log / _clock
of its own win for its own calls? (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.indicators import SimpleMovingAverage  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, PriceType  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as TIP  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

MIN = 60 * 10 ** 9
OWN = ["_KIND", "_add_indicator", "_change_clock", "_change_msgbus", "_component_id", "_data_command", "_execute",
       "_guarded", "_indicators", "_indicators_for_bars", "_indicators_for_quotes", "_indicators_for_trades",
       "_initialize", "_is_exiting", "_live", "_not_overridden", "_order_id_tag", "_pending_requests",
       "_publish_init", "_request", "_required", "_run", "_signal_classes", "_state", "_trader_id", "_trigger",
       "_warning_events", "handle_bars", "handle_instruments", "handle_quote_ticks", "handle_trade_ticks"]
TRY = ["_log", "_clock", "_msgbus", "_start", "_stop", "_reset", "_resume", "_dispose", "_degrade", "_fault",
       "log", "clock", "cache", "portfolio", "msgbus", "config", "id", "trader_id", "order_factory",
       "order_id_tag", "state", "registered_indicators", "is_initialized", "oms_type", "external_order_claims",
       "manage_contingent_orders", "manage_gtd_expiry", "use_uuid_client_order_ids",
       "use_hyphens_in_client_order_ids", "is_exiting", "indicators_initialized", "type", "greeks", "is_running", "is_stopped",
       "is_disposed", "is_degraded", "is_faulted"]


def ids(s):
    return f"id={s.id} trader_id={s.trader_id} order_id_tag={s.order_id_tag} state={s.state.name}"


class Own(Strategy):
    """sets every private name of the base as its own attribute"""

    def __init__(self, inst):
        super().__init__(StrategyConfig(order_id_tag="007"))
        self.inst = inst
        for k, n in enumerate(OWN):
            setattr(self, n, f"mine{k}")
        self.n = 0
        self.sma = SimpleMovingAverage(2, PriceType.MID)

    def on_start(self):
        print(f"  on_start {ids(self)}")
        self.register_indicator_for_quote_ticks(self.inst.id, self.sma)
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        if self.n == 0:
            self.submit_order(self.order_factory.market(self.inst.id, OrderSide.BUY, Quantity.from_int(10)))
        if self.n == 2:
            self.submit_order(self.order_factory.market(self.inst.id, OrderSide.SELL, Quantity.from_int(10)))
        self.n += 1
        print(f"  tick {self.n} sma={self.sma.value} initialized={self.indicators_initialized()} "
              f"registered={len(self.registered_indicators)}")

    def on_order_filled(self, e):
        print(f"  filled {e.client_order_id} {e.order_side.name} {e.last_qty} @ {e.last_px}")

    def on_stop(self):
        print(f"  on_stop {ids(self)}")
        print("  own values kept: " + " ".join(f"{n}={getattr(self, n)}" for n in OWN))


class Methods(Strategy):
    """defines methods with the names of the base's private helpers and of _log / _clock"""

    def __init__(self, inst):
        super().__init__(StrategyConfig(order_id_tag="008"))
        self.inst = inst

    def _run(self):
        return "own _run"

    def _execute(self, *a):
        return "own _execute"

    def _initialize(self):
        return "own _initialize"

    def _request(self, *a):
        return "own _request"

    def _trigger(self, *a):
        return "own _trigger"

    def _live(self):
        return "own _live"

    def _log(self, msg):
        return f"own _log {msg}"

    def _clock(self):
        return "own _clock"

    def on_start(self):
        print(f"  Methods on_start {ids(self)} {self._run()} | {self._execute()} | {self._initialize()} | "
              f"{self._request()} | {self._trigger()} | {self._live()} | {self._log('x')} | {self._clock()}")
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        if not self.cache.orders(strategy_id=self.id):
            self.submit_order(self.order_factory.market(self.inst.id, OrderSide.BUY, Quantity.from_int(5)))

    def on_order_filled(self, e):
        print(f"  Methods filled {e.client_order_id} {e.order_side.name} {e.last_qty}")

    def on_stop(self):
        print(f"  Methods on_stop {ids(self)} clock_now={self.clock.timestamp_ns()}")


class Plain(Strategy):
    pass


print("assigning names a strategy instance shows:")
probe = Plain(StrategyConfig())
for n in TRY:
    try:
        setattr(probe, n, "X")
        print(f"  {n}: set")
    except Exception as e:  # noqa: BLE001
        print(f"  {n}: {type(e).__name__}: {e}")

eq = TIP.equity("AAPL", "XNAS")
e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
e.add_venue(venue=eq.id.venue, oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
            starting_balances=[Money(1_000_000, eq.quote_currency)], base_currency=eq.quote_currency)
e.add_instrument(eq)
data = []
for i in range(5):
    ts = 1_700_000_000 * 10 ** 9 + i * MIN
    data.append(QuoteTick(eq.id, Price(100.0 + i, 2), Price(100.01 + i, 2), Quantity.from_int(1000),
                          Quantity.from_int(1000), ts, ts))
e.add_data(data)
own, meth = Own(eq), Methods(eq)
print(f"before add: {ids(own)} | {ids(meth)}")
e.add_strategy(own)
e.add_strategy(meth)
print(f"after add: {ids(own)} | {ids(meth)}")
e.run()
print(f"after run: {ids(own)} | {ids(meth)}")
for p in e.cache.positions():
    print(f"  position {p.id} {p.side.name} qty={p.quantity} closed={p.is_closed} strategy={p.strategy_id}")
e.dispose()
print(f"after dispose: {own.state.name} {meth.state.name}")
sys.stdout.flush()
