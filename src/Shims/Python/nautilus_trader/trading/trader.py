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
"""nautilus_trader.trading.trader: the strategies and actors of one node.

[TRADER] Measured on nautilus_trader 1.231.0 (spec02, spec27, spec30, spec31): a strategy without its own order id tag
gets the next of 000, 001, ... (the count of strategies added before it) and the id <part of its id before the first
hyphen>-<tag> (a config strategy_id "Probe-001" becomes Probe-000, "A-B-C" A-000, "Mine" Mine-<tag>); a strategy with an
id already registered raises RuntimeError "Already registered a strategy with ID <id>, try specifying a different
strategy ID.", then one with an order id tag already in use "strategy `order_id_tag` conflict for '<tag>', explicitly
define all `order_id_tag` values in your strategy configs"; actors start before strategies; strategy_ids() / actor_ids()
are sorted; strategies() keeps the order they were added in."""
from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.model.identifiers import StrategyId


class Trader(Component):
    def __init__(self, trader_id, instance_id=None, msgbus=None, cache=None, portfolio=None, data_engine=None,
                 risk_engine=None, exec_engine=None, clock=None, environment=None, has_controller=False,
                 loop=None):
        super().__init__(clock=clock, trader_id=trader_id, component_id=trader_id, msgbus=msgbus)
        self._cache = cache
        self._portfolio = portfolio
        self._strategies = []
        self._actors = []
        self._exec_algorithms = []
        self._clock_factory = None
        self._ql_state = ComponentState.READY

    def __repr__(self) -> str:
        return f"Trader({self._ql_trader_id})"

    @property
    def id(self):
        return self._ql_trader_id

    # -- members
    def strategies(self) -> list:
        return list(self._strategies)

    def actors(self) -> list:
        return list(self._actors)

    def exec_algorithms(self) -> list:
        return list(self._exec_algorithms)

    def strategy_ids(self) -> list:
        return sorted((s.id for s in self._strategies), key=str)

    def actor_ids(self) -> list:
        return sorted((a.id for a in self._actors), key=str)

    def exec_algorithm_ids(self) -> list:
        return []

    def strategy_states(self) -> dict:
        return {s.id: s.state.name for s in self._strategies}

    def actor_states(self) -> dict:
        return {a.id: a.state.name for a in self._actors}

    def exec_algorithm_states(self) -> dict:
        return {}

    def _new_clock(self):
        return self._clock_factory() if self._clock_factory is not None else self._ql_clock

    def add_strategy(self, strategy) -> None:
        if strategy.order_id_tag == "None":
            tag = f"{len(self._strategies):03d}"
            strategy.change_order_id_tag(tag)
            strategy.change_id(StrategyId(f"{strategy.id.value.partition('-')[0]}-{tag}"))
        if any(s.id == strategy.id for s in self._strategies):
            raise RuntimeError(f"Already registered a strategy with ID {strategy.id}, try specifying a different "
                               f"strategy ID.")
        if any(s.order_id_tag == strategy.order_id_tag for s in self._strategies):
            raise RuntimeError(f"strategy `order_id_tag` conflict for '{strategy.order_id_tag}', explicitly define "
                               f"all `order_id_tag` values in your strategy configs")
        strategy.register(self._ql_trader_id, self._portfolio, self._ql_msgbus, self._cache, self._new_clock())
        self._strategies.append(strategy)

    def add_strategies(self, strategies) -> None:
        for s in strategies:
            self.add_strategy(s)

    def add_actor(self, actor) -> None:
        if any(a.id == actor.id for a in self._actors):
            raise RuntimeError(f"Already registered an actor with ID {actor.id}, try specifying a different "
                               f"actor ID.")
        actor.register_base(self._portfolio, self._ql_msgbus, self._cache, self._new_clock())
        actor._ql_trader_id = self._ql_trader_id   # [READ-ONLY-ATTRS] the public trader_id is read-only
        self._actors.append(actor)

    def add_actors(self, actors) -> None:
        for a in actors:
            self.add_actor(a)

    def add_exec_algorithm(self, exec_algorithm) -> None:
        self._exec_algorithms.append(exec_algorithm)

    def add_exec_algorithms(self, exec_algorithms) -> None:
        for e in exec_algorithms:
            self.add_exec_algorithm(e)

    def clear_strategies(self) -> None:
        for s in self._strategies:
            if s.state not in (ComponentState.DISPOSED,):
                s.dispose()
        self._strategies.clear()

    def clear_exec_algorithms(self) -> None:
        self._exec_algorithms.clear()

    def clear_actors(self) -> None:
        for a in self._actors:
            if a.state not in (ComponentState.DISPOSED,):
                a.dispose()
        self._actors.clear()

    def remove_strategy(self, strategy_id) -> None:
        self._strategies = [s for s in self._strategies if s.id != strategy_id]

    def remove_actor(self, actor_id) -> None:
        self._actors = [a for a in self._actors if a.id != actor_id]

    def start_strategy(self, strategy_id) -> None:
        for s in self._strategies:
            if s.id == strategy_id:
                s.start()

    def stop_strategy(self, strategy_id) -> None:
        for s in self._strategies:
            if s.id == strategy_id:
                s.stop()

    def save(self) -> None:
        pass

    def load(self) -> None:
        pass

    def check_residuals(self) -> None:
        pass

    def generate_orders_report(self):
        from nautilus_trader.backtest.results import orders_report
        return orders_report(self._cache.orders())

    def generate_order_fills_report(self):
        from nautilus_trader.backtest.results import order_fills_report
        return order_fills_report(self._cache.orders())

    def generate_fills_report(self):
        from nautilus_trader.backtest.results import fills_report
        return fills_report(self._cache.orders())

    def generate_positions_report(self):
        from nautilus_trader.backtest.results import positions_report
        return positions_report(self._cache.positions())

    def generate_account_report(self, venue):
        from nautilus_trader.backtest.results import account_report
        return account_report(self._cache.account_for_venue(venue))

    # -- lifecycle: actors first, then strategies
    def _members(self) -> list:
        return self._actors + self._strategies

    def _start(self):
        for m in self._members():
            if m.state in (ComponentState.READY, ComponentState.STOPPED):
                m.start() if m.state == ComponentState.READY else m.resume()

    def _stop(self):
        for m in self._members():
            if m.state in (ComponentState.RUNNING, ComponentState.DEGRADED):
                m.stop()

    def _reset(self):
        for m in self._members():
            if m.state in (ComponentState.READY, ComponentState.STOPPED):
                m.reset()

    def _dispose(self):
        for m in self._members():
            if m.state in (ComponentState.READY, ComponentState.STOPPED):
                m.dispose()
