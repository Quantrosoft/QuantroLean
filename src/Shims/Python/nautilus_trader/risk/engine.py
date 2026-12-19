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
"""nautilus_trader.risk.engine: the checks an order passes before it goes to its venue.

[RISK] Measured on nautilus_trader 1.231.0 (spec11): an order that fails a check gets OrderDenied at once, inside the
strategy's submit_order, with the reason 'Instrument for X not found', 'quantity Q invalid (precision P > S)',
'quantity Q invalid (< minimum trade size of M)', 'quantity Q invalid (> maximum trade size of M)' or 'price X invalid
(precision P > S)'; a margin account is never denied for missing margin."""
from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import TradingState
from nautilus_trader.model.events.order import OrderDenied


def _plain(value) -> str:
    return str(value).replace("_", "")


class RiskEngine(Component):
    def __init__(self, portfolio, msgbus, cache, clock, config=None):
        super().__init__(clock=clock, component_id="RiskEngine", msgbus=msgbus, config=config)
        self._portfolio = portfolio
        self._cache = cache
        self.is_bypassed = bool(getattr(config, "bypass", False)) if config is not None else False
        self.trading_state = TradingState.ACTIVE
        self.command_count = 0
        self.event_count = 0
        self._max_notional = {}
        self._state = ComponentState.READY
        msgbus.register("RiskEngine.execute", self.execute)
        msgbus.register("RiskEngine.process", self.process)

    def set_trading_state(self, state) -> None:
        self.trading_state = state

    def set_max_notional_per_order(self, instrument_id, new_value) -> None:
        self._max_notional[instrument_id] = new_value

    def max_notional_per_order(self, instrument_id):
        return self._max_notional.get(instrument_id)

    def max_notionals_per_order(self) -> dict:
        return dict(self._max_notional)

    def max_order_submit_rate(self) -> tuple:
        return 100, 1_000_000_000

    def max_order_modify_rate(self) -> tuple:
        return 100, 1_000_000_000

    def process(self, event) -> None:
        self.event_count += 1

    def _check(self, order):
        inst = self._cache.instrument(order.instrument_id)
        if inst is None:
            return f"Instrument for {order.instrument_id} not found"
        if self.is_bypassed:
            return None
        q = order.quantity
        if q.precision > inst.size_precision:
            return f"quantity {_plain(q)} invalid (precision {q.precision} > {inst.size_precision})"
        if inst.max_quantity is not None and q > inst.max_quantity:
            return f"quantity {_plain(q)} invalid (> maximum trade size of {_plain(inst.max_quantity)})"
        if inst.min_quantity is not None and q < inst.min_quantity:
            return f"quantity {_plain(q)} invalid (< minimum trade size of {_plain(inst.min_quantity)})"
        for name in ("price", "trigger_price"):
            px = getattr(order, name, None)
            if px is None:
                continue
            if px.precision > inst.price_precision:
                label = "price" if name == "price" else "trigger price"
                return f"{label} {_plain(px)} invalid (precision {px.precision} > {inst.price_precision})"
        return None

    def _deny(self, order, reason: str) -> None:
        ts = self._clock.timestamp_ns()
        self._msgbus.send("ExecEngine.process", OrderDenied(order.trader_id, order.strategy_id,
                                                            order.instrument_id, order.client_order_id, reason,
                                                            UUID4(), ts))

    def execute(self, command) -> None:
        self.command_count += 1
        kind = command[0]
        if kind == "submit":
            order = command[2]
            reason = self._check(order)
            if reason is not None:
                self._deny(order, reason)
                return
        elif kind == "submit_list":
            orders = command[2].orders
            reasons = [self._check(o) for o in orders]
            bad = next((r for r in reasons if r is not None), None)
            if bad is not None:
                for o, r in zip(orders, reasons):
                    self._deny(o, r if r is not None else bad)
                return
        self._msgbus.send("ExecEngine.execute", command)
