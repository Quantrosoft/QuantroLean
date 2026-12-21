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
"""nautilus_trader.execution.engine: order commands to the venues, venue events to the orders, positions and
strategies.

[EXEC] Measured on nautilus_trader 1.231.0 (spec11, spec18, spec26, spec28): OrderSubmitted, OrderPendingUpdate and
OrderPendingCancel are made at once, inside the strategy's call, the venue's answer comes when the venue processes
its queue; cancel_all_orders marks each open order PENDING_CANCEL without passing that event to the strategy; an order
event reaches the strategy before the position event it causes; a fill that crosses a NETTING position closes it
(PositionClosed) and opens the rest as a new position with the same id (PositionOpened), the commission split in
proportion to the quantities and rounded per part; a fill on a closed position opens a new one with the same id."""
from nautilus_trader.common.component import Component
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.core.fsm import InvalidStateTrigger
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import ContingencyType, OmsType, OrderSide, OrderStatus
from nautilus_trader.model.events.order import (OrderFilled, OrderPendingCancel, OrderPendingUpdate,
                                                 OrderSubmitted)
from nautilus_trader.model.events.position import PositionChanged, PositionClosed, PositionOpened
from nautilus_trader.model.objects import Money, Quantity
from nautilus_trader.model.position import Position


def _split(fill, qty, commission) -> OrderFilled:
    return OrderFilled(fill.trader_id, fill.strategy_id, fill.instrument_id, fill.client_order_id,
                       fill.venue_order_id, fill.account_id, fill.trade_id, fill.position_id, fill.order_side,
                       fill.order_type, qty, fill.last_px, fill.currency, commission, fill.liquidity_side,
                       UUID4(), fill.ts_event, fill.ts_init)


class ExecutionEngine(Component):
    def __init__(self, msgbus, cache, clock, config=None):
        super().__init__(clock=clock, component_id="ExecEngine", msgbus=msgbus, config=config)
        self._cache = cache
        self._exchanges = {}
        self.command_count = 0
        self.event_count = 0
        self.report_count = 0
        self._ql_state = ComponentState.READY
        msgbus.register("ExecEngine.execute", self.execute)
        msgbus.register("ExecEngine.process", self.process)

    def register_venue(self, exchange) -> None:
        self._exchanges[exchange.id] = exchange

    def registered_clients(self) -> list:
        return list(self._exchanges)

    def _exchange(self, instrument_id):
        return self._exchanges.get(instrument_id.venue)

    def _now(self) -> int:
        return self._ql_clock.timestamp_ns()

    # -- commands (from the risk engine)
    def execute(self, command) -> None:
        self.command_count += 1
        kind = command[0]
        if kind == "submit":
            _, strategy, order, position_id, params = command
            ex = self._exchange(order.instrument_id)
            if ex is None:
                return
            self._submitted(order, ex)
            ex.send(("submit", order))
        elif kind == "submit_list":
            _, strategy, order_list, position_id, params = command
            ex = self._exchange(order_list.orders[0].instrument_id)
            if ex is None:
                return
            for o in order_list.orders:
                self._submitted(o, ex)
            ex.send(("submit_list", order_list))
        elif kind == "modify":
            _, strategy, order, quantity, price, trigger_price, params = command
            ex = self._exchange(order.instrument_id)
            if ex is None or order.is_closed:
                return
            ts = self._now()
            self.process(OrderPendingUpdate(order.trader_id, order.strategy_id, order.instrument_id,
                                            order.client_order_id, order.venue_order_id, order.account_id,
                                            UUID4(), ts, ts))
            ex.send(("modify", order, quantity, price, trigger_price))
        elif kind == "cancel":
            _, strategy, order, params = command
            ex = self._exchange(order.instrument_id)
            if ex is None or order.is_closed or order.is_pending_cancel:
                return
            ts = self._now()
            self.process(OrderPendingCancel(order.trader_id, order.strategy_id, order.instrument_id,
                                            order.client_order_id, order.venue_order_id, order.account_id,
                                            UUID4(), ts, ts))
            ex.send(("cancel", order))
        elif kind == "cancel_all":
            _, strategy, instrument_id, order_side, params = command
            ex = self._exchange(instrument_id)
            if ex is None:
                return
            ts = self._now()
            for o in self._cache.orders_open(instrument_id=instrument_id, strategy_id=strategy.id):
                if o.is_closed or o.is_pending_cancel:
                    continue
                if order_side not in (None, OrderSide.NO_ORDER_SIDE) and o.side != order_side:
                    continue
                ev = OrderPendingCancel(o.trader_id, o.strategy_id, o.instrument_id, o.client_order_id,
                                        o.venue_order_id, o.account_id, UUID4(), ts, ts)
                o.apply(ev)
                self._cache.update_order(o)
            ex.send(("cancel_all", strategy.id, instrument_id, order_side))

    def _submitted(self, order, ex) -> None:
        ts = self._now()
        self.process(OrderSubmitted(order.trader_id, order.strategy_id, order.instrument_id, order.client_order_id,
                                    ex.account_id, UUID4(), ts, ts))

    # -- events (from the venues)
    def process(self, event, account_hook=None, position_hook=None, flip_hook=None) -> None:
        """account_hook: [STATE-BEFORE-EVENT] measured (spec53): the venue's account state for an accepted, updated,
        canceled, expired or (cash) filled order is made after the order took the event and before the strategy
        gets it; position_hook: the same for a margin fill, made after the position took the fill; flip_hook: for a
        netting flip, called once the old position is closed and before the new one opens"""
        if type(event) not in (OrderPendingCancel, OrderPendingUpdate):
            self.event_count += 1   # [EVENT-COUNT] measured (spec26): the pending events made here are not counted
        order = self._cache.order(event.client_order_id)
        if order is None:
            return
        if type(event) is OrderFilled and event.trade_id in order.trade_ids:
            return
        try:
            order.apply(event)
            self._cache.update_order(order)
            if type(event) is OrderFilled and order.contingency_type == ContingencyType.OTO and \
                    event.position_id is not None:
                self._children_position(order, event.position_id)
        except InvalidStateTrigger:
            # [INVALID-TRIGGER] measured (spec44, spec53): the order stays as it is, the strategy still gets the
            # event, the venue makes no account state for it (a margin fill still makes its state: spec77, the
            # expiration close of an order that stays INITIALIZED)
            account_hook = None
        if account_hook is not None:
            account_hook()
        # measured (optacct probe, spec79): the position is up to date when the strategy gets the fill; its event
        # comes after the fill's
        positions = self._position_fill(order, event, flip_hook) if type(event) is OrderFilled else ()
        if position_hook is not None:
            position_hook()
        self._ql_msgbus.publish(f"events.order.{event.strategy_id}", event)
        for position_event in positions:
            self._publish_position(position_event)

    def apply_fill(self, fill) -> None:
        """[BALANCE-NEGATIVE] measured (spec53): a fill that drives a cash balance below zero reaches the order and
        the cache only - no strategy event, no position"""
        self.event_count += 1
        order = self._cache.order(fill.client_order_id)
        if order is None:
            return
        order.apply(fill)
        self._cache.update_order(order)

    def _children_position(self, parent, position_id) -> None:
        """[OTO-CHILD-POSITION] measured (spec18): the fill of a bracket's entry gives its child orders (stop loss, take
        profit) the fill's position id - on the order and in the cache index - before the strategy gets the fill"""
        for cid in parent.linked_order_ids or []:
            child = self._cache.order(cid)
            if child is None or child.position_id is not None:
                continue
            child.position_id = position_id
            self._cache.add_position_id(position_id, child.instrument_id.venue, cid, child.strategy_id)

    def _publish_position(self, event) -> None:
        self._ql_msgbus.publish(f"events.position.{event.strategy_id}", event)

    def _oms(self, fill):
        ex = self._exchange(fill.instrument_id)
        return ex.oms_type if ex is not None else OmsType.NETTING

    def _position_fill(self, order, fill, flip_hook=None) -> list:
        """the fill into its position (cache first); returns the position events to send after the fill's"""
        inst = self._cache.instrument(fill.instrument_id)
        if inst is None:
            return []
        events = []
        pid = fill.position_id
        position = self._cache.position(pid) if pid is not None else None
        ts = fill.ts_event
        if position is None or position.is_closed:
            if position is not None:
                self._cache.snapshot_position(position)
            position = Position(inst, fill)
            self._cache.add_position(position, self._oms(fill))
            events.append(PositionOpened.create(position, fill, UUID4(), ts))
            return events
        closing = (position.is_long and fill.order_side == OrderSide.SELL) or \
                  (position.is_short and fill.order_side == OrderSide.BUY)
        if closing and fill.last_qty > position.quantity and self._oms(fill) == OmsType.NETTING:
            total = fill.last_qty.as_decimal()
            closed = position.quantity
            opened = Quantity.from_raw(fill.last_qty.raw - closed.raw, fill.last_qty.precision)
            c = fill.commission
            c1 = Money(c.as_decimal() * closed.as_decimal() / total, c.currency) if c is not None else None
            c2 = Money(c.as_decimal() * opened.as_decimal() / total, c.currency) if c is not None else None
            f1, f2 = _split(fill, closed, c1), _split(fill, opened, c2)
            position.apply(f1)
            self._cache.update_position(position)
            events.append(PositionClosed.create(position, f1, UUID4(), ts))
            self._cache.snapshot_position(position)
            if flip_hook is not None:
                flip_hook()
            new = Position(inst, f2)
            self._cache.add_position(new, self._oms(fill))
            events.append(PositionOpened.create(new, f2, UUID4(), ts))
            return events
        position.apply(fill)
        self._cache.update_position(position)
        if position.is_closed:
            events.append(PositionClosed.create(position, fill, UUID4(), ts))
        else:
            events.append(PositionChanged.create(position, fill, UUID4(), ts))
        return events

    def _reset(self):
        self.command_count = self.event_count = 0


_ = OrderStatus
