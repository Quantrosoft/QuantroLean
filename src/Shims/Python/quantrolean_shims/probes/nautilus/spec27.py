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
"""black-box probe, part 27: a strategy / actor before and after registration - ids, clock, cache, log, config,
order factory, indicators, two strategies of one class, actor ids (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.common.actor import Actor  # noqa: E402
from nautilus_trader.config import ActorConfig, BacktestEngineConfig, LoggingConfig, StrategyConfig  # noqa: E402
from nautilus_trader.indicators import ExponentialMovingAverage  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import BarType  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402


def say(what, obj=""):
    print(f"{what}: {str(obj)[:600]}")


def tryget(o, name):
    try:
        v = getattr(o, name)
        return f"{type(v).__name__}:{v!r}"[:120]
    except Exception as e:  # noqa: BLE001
        return f"!{type(e).__name__}:{e}"[:120]


class MyConfig(StrategyConfig, frozen=True):
    fast: int = 3


class Probe(Strategy):
    def __init__(self, config=None):
        super().__init__(config)
        say("init", {n: tryget(self, n) for n in ("id", "order_id_tag", "trader_id", "clock", "cache", "portfolio",
                                                   "msgbus", "log", "config", "order_factory", "oms_type",
                                                   "state", "is_initialized", "registered_indicators",
                                                   "external_order_claims", "manage_contingent_orders")})
        self.ema = ExponentialMovingAverage(3)

    def on_start(self):
        say("start", {n: tryget(self, n) for n in ("id", "order_id_tag", "trader_id", "clock", "log", "config",
                                                    "oms_type", "state", "is_running", "registered_indicators")})
        self.register_indicator_for_bars(BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL"), self.ema)
        say("registered", (self.registered_indicators, self.indicators_initialized()))
        say("log name", (self.log.name, type(self.log).__name__))
        say("clock", (type(self.clock).__name__, self.clock.timestamp_ns(), str(self.clock.utc_now())))


class Plain(Strategy):
    pass


class MyActor(Actor):
    def on_start(self):
        say("actor start", {n: tryget(self, n) for n in ("id", "trader_id", "config", "state", "portfolio")})


def main():
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    inst = TestInstrumentProvider.default_fx_ccy("EUR/USD")
    engine.add_instrument(inst)
    p1 = Probe(MyConfig(fast=5))
    p2 = Plain()
    p3 = Plain()
    say("before add", (str(p2.id), p2.order_id_tag, repr(p2)))
    engine.add_strategy(p1)
    engine.add_strategy(p2)
    engine.add_strategy(p3)
    engine.add_actor(MyActor(ActorConfig(component_id="ACT")))
    engine.add_actor(MyActor())
    say("after add", [(str(s.id), s.order_id_tag) for s in (p1, p2, p3)])
    say("config", (repr(p1.config), p1.config.fast, repr(p2.config)))
    try:
        p4 = Plain(StrategyConfig(order_id_tag="001"))
        engine.add_strategy(p4)
        engine.add_strategy(Plain(StrategyConfig(order_id_tag="001")))
    except Exception as e:  # noqa: BLE001
        say("dup tag", f"{type(e).__name__}: {e}")
    try:
        engine.add_strategy(p2)
    except Exception as e:  # noqa: BLE001
        say("dup add", f"{type(e).__name__}: {e}")
    engine.run()
    say("strategies", [str(s.id) for s in engine.trader.strategies()])
    say("actors", [str(a.id) for a in engine.trader.actors()])
    say("strategy states", [(str(s.id), s.state.name) for s in engine.trader.strategies()])
    say("trader ids", (engine.trader.strategy_ids(), engine.trader.actor_ids()))
    say("strategy_states", engine.trader.strategy_states())


main()
