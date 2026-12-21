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
"""nautilus_trader.model.orders.base: the order state machine and every order type.

[ORDER-STATES] measured on the original: INITIALIZED is active locally; SUBMITTED is in flight; ACCEPTED,
TRIGGERED, PARTIALLY_FILLED and the two PENDING states are open (the PENDING ones also in flight); DENIED, REJECTED,
CANCELED, EXPIRED and FILLED are closed. A market order goes SUBMITTED -> FILLED without an accepted event and
takes the fill time as ts_accepted. An update or a refused modify / cancel returns a PENDING order to the status it
had before. An order keeps the venue order id of its acceptance or first fill. A trade id seen twice raises
KeyError; a status change the table has no entry for raises InvalidStateTrigger('A -> B')."""
from decimal import Decimal

from nautilus_trader.core.datetime import unix_nanos_to_dt, unix_nanos_to_iso8601
from nautilus_trader.core.fsm import InvalidStateTrigger
from nautilus_trader.core._cyname import CyNamed
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import (ContingencyType, LiquiditySide, OrderSide, OrderStatus, OrderType,
                                         PositionSide, TimeInForce, TrailingOffsetType, TriggerType,
                                         order_status_to_str)
from nautilus_trader.model.events.order import (OrderAccepted, OrderCanceled, OrderCancelRejected, OrderDenied,
                                                OrderEmulated, OrderExpired, OrderFilled, OrderInitialized,
                                                OrderModifyRejected, OrderPendingCancel, OrderPendingUpdate,
                                                OrderRejected, OrderReleased, OrderSubmitted, OrderTriggered,
                                                OrderUpdated)
from nautilus_trader.model.objects import Money, Price, Quantity

S = OrderStatus
_OPEN = {S.ACCEPTED, S.TRIGGERED, S.PENDING_UPDATE, S.PENDING_CANCEL, S.PARTIALLY_FILLED}
_CLOSED = {S.DENIED, S.REJECTED, S.CANCELED, S.EXPIRED, S.FILLED}
_INFLIGHT = {S.SUBMITTED, S.PENDING_UPDATE, S.PENDING_CANCEL}
_LOCAL = {S.INITIALIZED, S.EMULATED, S.RELEASED}
_LIVE = [S.SUBMITTED, S.ACCEPTED, S.TRIGGERED, S.PENDING_UPDATE, S.PENDING_CANCEL, S.PARTIALLY_FILLED]
# [ORDER-STATES] status -> statuses an event may move it to
_NEXT = {
    # measured (spec78): a fill of an INITIALIZED order and a trigger of a SUBMITTED one are invalid
    S.INITIALIZED: {S.DENIED, S.EMULATED, S.RELEASED, S.SUBMITTED, S.REJECTED, S.ACCEPTED, S.CANCELED, S.EXPIRED,
                    S.TRIGGERED},
    S.EMULATED: {S.CANCELED, S.EXPIRED, S.RELEASED, S.PENDING_UPDATE},
    S.RELEASED: {S.DENIED, S.SUBMITTED, S.CANCELED},
    S.SUBMITTED: {S.PENDING_UPDATE, S.PENDING_CANCEL, S.REJECTED, S.CANCELED, S.ACCEPTED, S.EXPIRED,
                  S.PARTIALLY_FILLED, S.FILLED},
    S.ACCEPTED: {S.REJECTED, S.PENDING_UPDATE, S.PENDING_CANCEL, S.CANCELED, S.TRIGGERED, S.EXPIRED,
                 S.PARTIALLY_FILLED, S.FILLED, S.ACCEPTED},
    S.TRIGGERED: {S.REJECTED, S.PENDING_UPDATE, S.PENDING_CANCEL, S.CANCELED, S.EXPIRED, S.PARTIALLY_FILLED,
                  S.FILLED, S.TRIGGERED},
    S.PENDING_UPDATE: {S.REJECTED, S.ACCEPTED, S.CANCELED, S.EXPIRED, S.TRIGGERED, S.PENDING_UPDATE,
                       S.PENDING_CANCEL, S.PARTIALLY_FILLED, S.FILLED},
    S.PENDING_CANCEL: {S.REJECTED, S.PENDING_CANCEL, S.CANCELED, S.EXPIRED, S.ACCEPTED, S.TRIGGERED,
                       S.PARTIALLY_FILLED, S.FILLED},
    S.PARTIALLY_FILLED: {S.PENDING_UPDATE, S.PENDING_CANCEL, S.CANCELED, S.EXPIRED, S.TRIGGERED,
                         S.PARTIALLY_FILLED, S.FILLED},
}
_EVENT_STATUS = {OrderDenied: S.DENIED, OrderEmulated: S.EMULATED, OrderReleased: S.RELEASED,
                 OrderSubmitted: S.SUBMITTED, OrderAccepted: S.ACCEPTED, OrderRejected: S.REJECTED,
                 OrderCanceled: S.CANCELED, OrderExpired: S.EXPIRED, OrderTriggered: S.TRIGGERED,
                 OrderPendingUpdate: S.PENDING_UPDATE, OrderPendingCancel: S.PENDING_CANCEL}


def _s(x):
    return str(x) if x is not None else None


class Order(CyNamed):
    """the common part of every order, built from its OrderInitialized event"""

    def __init__(self, init: OrderInitialized):
        self._events = [init]
        self.trader_id = init.trader_id
        self.strategy_id = init.strategy_id
        self.instrument_id = init.instrument_id
        self.client_order_id = init.client_order_id
        self.venue_order_id = None
        self.position_id = None
        self.account_id = None
        self.last_trade_id = None
        self.side = init.side
        self.order_type = init.order_type
        self.quantity = init.quantity
        self.time_in_force = init.time_in_force
        self.liquidity_side = LiquiditySide.NO_LIQUIDITY_SIDE
        self.is_post_only = init.post_only
        self.is_reduce_only = init.reduce_only
        self.is_quote_quantity = init.quote_quantity
        self.emulation_trigger = init.emulation_trigger
        self.trigger_instrument_id = init.trigger_instrument_id
        self.contingency_type = init.contingency_type
        self.order_list_id = init.order_list_id
        self.linked_order_ids = init.linked_order_ids
        self.parent_order_id = init.parent_order_id
        self.exec_algorithm_id = init.exec_algorithm_id
        self.exec_algorithm_params = init.exec_algorithm_params
        self.exec_spawn_id = init.exec_spawn_id
        self.tags = init.tags
        self.filled_qty = Quantity.zero(init.quantity.precision)
        self.leaves_qty = init.quantity
        self.overfill_qty = Quantity.zero(init.quantity.precision)
        self.avg_px = 0.0
        self.slippage = 0.0
        self.init_id = init.id
        self.ts_init = init.ts_init
        self.ts_submitted = 0
        self.ts_accepted = 0
        self.ts_closed = 0
        self.ts_last = init.ts_init
        self._status = S.INITIALIZED
        self._previous_status = S.INITIALIZED
        self._trade_ids = []
        self._commissions = {}
        self._fill_value = 0.0

    # ------------------------------------------------------------------ flags

    @property
    def status(self):
        return self._status

    @property
    def symbol(self):
        return self.instrument_id.symbol

    @property
    def venue(self):
        return self.instrument_id.venue

    @property
    def init_event(self):
        return self._events[0]

    @property
    def last_event(self):
        return self._events[-1]

    @property
    def events(self) -> list:
        return list(self._events)

    @property
    def event_count(self) -> int:
        return len(self._events)

    @property
    def trade_ids(self) -> list:
        return list(self._trade_ids)

    @property
    def venue_order_ids(self) -> list:
        return []

    @property
    def has_price(self) -> bool:
        return getattr(self, "price", None) is not None

    @property
    def has_trigger_price(self) -> bool:
        return getattr(self, "trigger_price", None) is not None

    @property
    def has_activation_price(self) -> bool:
        return getattr(self, "activation_price", None) is not None

    @property
    def is_buy(self) -> bool:
        return self.side == OrderSide.BUY

    @property
    def is_sell(self) -> bool:
        return self.side == OrderSide.SELL

    @property
    def is_passive(self) -> bool:
        return self.order_type != OrderType.MARKET

    @property
    def is_aggressive(self) -> bool:
        return self.order_type == OrderType.MARKET

    @property
    def is_emulated(self) -> bool:
        return self._status == S.EMULATED

    @property
    def is_active_local(self) -> bool:
        return self._status in _LOCAL

    @property
    def is_primary(self) -> bool:
        return self.exec_algorithm_id is not None and self.exec_spawn_id == self.client_order_id

    @property
    def is_spawned(self) -> bool:
        return self.exec_algorithm_id is not None and self.exec_spawn_id != self.client_order_id

    @property
    def is_contingency(self) -> bool:
        return self.contingency_type != ContingencyType.NO_CONTINGENCY

    @property
    def is_parent_order(self) -> bool:
        return self.contingency_type == ContingencyType.OTO

    @property
    def is_child_order(self) -> bool:
        return self.parent_order_id is not None

    @property
    def is_open(self) -> bool:
        return self._status in _OPEN

    @property
    def is_closed(self) -> bool:
        return self._status in _CLOSED

    @property
    def is_inflight(self) -> bool:
        return self._status in _INFLIGHT

    @property
    def is_canceled(self) -> bool:
        return self._status == S.CANCELED

    @property
    def is_pending_update(self) -> bool:
        return self._status == S.PENDING_UPDATE

    @property
    def is_pending_cancel(self) -> bool:
        return self._status == S.PENDING_CANCEL

    def status_string(self) -> str:
        return order_status_to_str(self._status)

    def side_string(self) -> str:
        return self.side.name

    def type_string(self) -> str:
        return self.order_type.name

    def tif_string(self) -> str:
        return self.time_in_force.name

    def signed_decimal_qty(self) -> Decimal:
        q = self.quantity.as_decimal().normalize()
        return q if self.side == OrderSide.BUY else -q

    def set_quote_quantity(self, value: bool):
        self.is_quote_quantity = bool(value)

    def commissions(self) -> list:
        return list(self._commissions.values())

    def would_reduce_only(self, position_side, position_qty) -> bool:
        if position_side == PositionSide.FLAT:
            return False
        if self.side == OrderSide.BUY:
            return position_side == PositionSide.SHORT and self.leaves_qty <= position_qty
        return position_side == PositionSide.LONG and self.leaves_qty <= position_qty

    def is_duplicate_fill(self, fill) -> bool:
        return fill.trade_id in self._trade_ids

    @staticmethod
    def opposite_side(side):
        if side == OrderSide.BUY:
            return OrderSide.SELL
        if side == OrderSide.SELL:
            return OrderSide.BUY
        raise ValueError(f"invalid `OrderSide`, was {side}")

    @staticmethod
    def closing_side(position_side):
        if position_side == PositionSide.LONG:
            return OrderSide.SELL
        if position_side == PositionSide.SHORT:
            return OrderSide.BUY
        if position_side == PositionSide.FLAT:
            return OrderSide.NO_ORDER_SIDE
        raise ValueError(f"invalid `PositionSide`, was {position_side}")

    # ------------------------------------------------------------------ text

    def _tif(self) -> str:
        if self.time_in_force == TimeInForce.GTD:
            return f"GTD {unix_nanos_to_iso8601(self.expire_time_ns, nanos_precision=False)}"
        return self.time_in_force.name

    def _body(self) -> str:
        return f"{self.side.name} {self.quantity.to_formatted_str()} {self.instrument_id} {self.order_type.name}"

    def info(self) -> str:
        out = f"{self._body()} {self._tif()}"
        if self.emulation_trigger != TriggerType.NO_TRIGGER:
            out += f" EMULATED[{self.emulation_trigger.name}]"
        return out

    def __repr__(self) -> str:
        parts = [f"status={self.status_string()}", f"client_order_id={self.client_order_id}",
                 f"venue_order_id={self.venue_order_id}", f"position_id={self.position_id}"]
        if self.contingency_type != ContingencyType.NO_CONTINGENCY:
            parts.append(f"contingency_type={self.contingency_type.name}")
            ids = ", ".join(str(i) for i in self.linked_order_ids or [])
            parts.append(f"linked_order_ids=[{ids}]")
        if self.parent_order_id is not None:
            parts.append(f"parent_order_id={self.parent_order_id}")
        if self.exec_algorithm_id is not None:
            parts.append(f"exec_algorithm_id={self.exec_algorithm_id}")
            parts.append(f"exec_spawn_id={self.exec_spawn_id}")
        parts.append(f"tags={self.tags}")
        return f"{type(self).__name__}({self.info()}, {', '.join(parts)})"

    __str__ = __repr__

    def __eq__(self, other) -> bool:
        if not isinstance(other, Order):
            return False
        return self.client_order_id == other.client_order_id

    def __hash__(self) -> int:
        return hash(self.client_order_id)

    # ------------------------------------------------------------------ dict

    # [ORDER-DICT] measured key order of to_dict per order type (the head and the tail are common)
    _DICT_KEYS = ("time_in_force is_reduce_only is_quote_quantity filled_qty liquidity_side avg_px slippage "
                  "commissions emulation_trigger status")

    def _dict_value(self, key: str):
        if key in ("price", "trigger_price", "activation_price", "display_qty", "trigger_instrument_id"):
            return _s(getattr(self, key, None))
        if key in ("trigger_type", "trailing_offset_type", "time_in_force", "liquidity_side", "emulation_trigger"):
            return getattr(self, key).name
        if key in ("trailing_offset", "limit_offset", "filled_qty"):
            return str(getattr(self, key))
        if key == "expire_time_ns":
            return self.expire_time_ns or None
        if key == "avg_px":
            return self.avg_px if self.filled_qty.raw > 0 else None
        if key == "slippage":
            return self.slippage if self.slippage else None
        if key == "commissions":
            return [str(c) for c in self._commissions.values()] or None
        if key == "status":
            return self.status_string()
        return getattr(self, key)

    def to_dict(self) -> dict:
        d = {"trader_id": str(self.trader_id), "strategy_id": str(self.strategy_id),
             "instrument_id": str(self.instrument_id), "client_order_id": str(self.client_order_id),
             "venue_order_id": _s(self.venue_order_id), "position_id": _s(self.position_id),
             "account_id": _s(self.account_id), "last_trade_id": _s(self.last_trade_id),
             "type": self.order_type.name, "side": self.side.name, "quantity": str(self.quantity)}
        for key in self._DICT_KEYS.split():
            d[key] = self._dict_value(key)
        d.update({"contingency_type": self.contingency_type.name, "order_list_id": _s(self.order_list_id),
                  "linked_order_ids": [str(i) for i in self.linked_order_ids] if self.linked_order_ids else None,
                  "parent_order_id": _s(self.parent_order_id), "exec_algorithm_id": _s(self.exec_algorithm_id),
                  "exec_algorithm_params": self.exec_algorithm_params, "exec_spawn_id": _s(self.exec_spawn_id),
                  "tags": self.tags, "init_id": str(self.init_id), "ts_init": self.ts_init,
                  "ts_last": self.ts_last})
        return d

    # ------------------------------------------------------------------ events

    def _move(self, new):
        if new not in _NEXT.get(self._status, ()):
            raise InvalidStateTrigger(f"{self.status_string()} -> {order_status_to_str(new)}")
        if new in (S.PENDING_UPDATE, S.PENDING_CANCEL) and self._status not in (S.PENDING_UPDATE,
                                                                                 S.PENDING_CANCEL):
            self._previous_status = self._status
        self._status = new

    def apply(self, event):
        if event.client_order_id != self.client_order_id:
            raise ValueError(f"'event.client_order_id' {event.client_order_id} was not equal to "
                             f"'self.client_order_id' {self.client_order_id}")
        kind = type(event)
        if kind is OrderFilled:
            if event.trade_id in self._trade_ids:
                raise KeyError(f"'event.trade_id' {event.trade_id} already contained in '_trade_ids' collection")
            filled = self.filled_qty + event.last_qty
            self._move(S.FILLED if filled >= self.quantity else S.PARTIALLY_FILLED)
            self._fill(event, filled)
        elif kind is OrderUpdated:
            if self._status == S.PENDING_UPDATE:
                self._status = self._previous_status
            elif self._status not in _NEXT or S.PENDING_UPDATE not in _NEXT[self._status]:
                raise InvalidStateTrigger(f"{self.status_string()} -> UPDATED")
            if event.venue_order_id is not None:
                self.venue_order_id = event.venue_order_id
            self._update(event)
        elif kind in (OrderModifyRejected, OrderCancelRejected):
            if self._status in (S.PENDING_UPDATE, S.PENDING_CANCEL):
                self._status = self._previous_status
        else:
            new = _EVENT_STATUS.get(kind)
            if new is None:
                raise ValueError(f"invalid `OrderEvent`, was {kind.__name__}")
            if kind is OrderTriggered and self.order_type not in (OrderType.STOP_LIMIT, OrderType.TRAILING_STOP_LIMIT,
                                                                  OrderType.LIMIT_IF_TOUCHED):
                # measured (spec78): checked before the status, in every status
                raise ValueError("can only trigger STOP_LIMIT, TRAILING_STOP_LIMIT, and LIMIT_IF_TOUCHED orders")
            self._move(new)
            if kind is OrderSubmitted:
                self.account_id = event.account_id
                self.ts_submitted = event.ts_event
            elif kind is OrderAccepted:
                self.venue_order_id = event.venue_order_id
                self.account_id = event.account_id
                self.ts_accepted = event.ts_event
            elif kind is OrderTriggered:
                self._triggered(event)
            if new in _CLOSED:
                self.ts_closed = event.ts_event
        self._events.append(event)
        self.ts_last = event.ts_event

    def _fill(self, fill, filled):
        if self.venue_order_id is None:
            self.venue_order_id = fill.venue_order_id
        self.position_id = fill.position_id
        self.account_id = fill.account_id
        self.last_trade_id = fill.trade_id
        self._trade_ids.append(fill.trade_id)
        self.liquidity_side = fill.liquidity_side
        self._fill_value += float(fill.last_px) * float(fill.last_qty)
        self.filled_qty = filled
        self.leaves_qty = self.quantity - filled if filled < self.quantity else Quantity.zero(
            self.quantity.precision)
        self.avg_px = self._fill_value / float(filled)
        if self.ts_accepted == 0:
            self.ts_accepted = fill.ts_event
        if fill.commission is not None:
            cur = fill.commission.currency
            prev = self._commissions.get(cur)
            self._commissions[cur] = fill.commission if prev is None else prev + fill.commission
        if self._status == S.FILLED:
            self.ts_closed = fill.ts_event

    def _update(self, event):
        self.is_quote_quantity = False   # [QUOTE-QTY] measured (spec47): every applied update, whatever it carries
        if event.quantity is not None:
            self.quantity = event.quantity
            self.leaves_qty = event.quantity - self.filled_qty
        if event.price is not None and hasattr(self, "price"):
            self.price = event.price
        if event.trigger_price is not None and hasattr(self, "trigger_price"):
            self.trigger_price = event.trigger_price

    def _triggered(self, event):
        self.is_triggered = True
        self.ts_triggered = event.ts_event


def _init(trader_id, strategy_id, instrument_id, client_order_id, order_side, order_type, quantity, time_in_force,
          post_only, reduce_only, quote_quantity, options, emulation_trigger, trigger_instrument_id, contingency_type,
          order_list_id, linked_order_ids, parent_order_id, exec_algorithm_id, exec_algorithm_params, exec_spawn_id,
          tags, init_id, ts_init):
    if quantity is None or not isinstance(quantity, Quantity):
        raise TypeError(f"Argument 'quantity' has incorrect type (expected "
                        f"nautilus_trader.model.objects.Quantity, got {type(quantity).__name__})")
    if quantity.raw <= 0:
        raise ValueError(f"'init.quantity' not a positive real, was {float(quantity)}")
    return OrderInitialized(trader_id, strategy_id, instrument_id, client_order_id, order_side, order_type, quantity,
                            time_in_force, post_only, reduce_only, quote_quantity, options, emulation_trigger,
                            trigger_instrument_id, contingency_type, order_list_id, linked_order_ids,
                            parent_order_id, exec_algorithm_id, exec_algorithm_params, exec_spawn_id, tags, init_id,
                            ts_init)


def _need(value, name: str, cls=Price):
    """[ORDER-ARGS] a missing price raises TypeError like the original's typed arguments"""
    if not isinstance(value, cls):
        raise TypeError(f"Argument '{name}' has incorrect type (expected nautilus_trader.model.objects."
                        f"{cls.__name__}, got {type(value).__name__})")
    return value


def _expiry(time_in_force, expire_time_ns: int) -> int:
    if TimeInForce(int(time_in_force)) == TimeInForce.GTD and not expire_time_ns:
        raise ValueError("`expire_time_ns` cannot be <= UNIX epoch.")
    return int(expire_time_ns or 0)


class _Expiring:
    """expire_time / expire_time_ns of the order types that can be GTD"""

    @property
    def expire_time(self):
        return unix_nanos_to_dt(self.expire_time_ns) if self.expire_time_ns else None


class MarketOrder(Order):
    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, init_id, ts_init,
                 time_in_force=TimeInForce.GTC, reduce_only=False, quote_quantity=False,
                 contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None, linked_order_ids=None,
                 parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None, exec_spawn_id=None,
                 tags=None):
        if TimeInForce(int(time_in_force)) in (TimeInForce.GTD, TimeInForce.AT_THE_OPEN, TimeInForce.AT_THE_CLOSE):
            tif = TimeInForce(int(time_in_force))
            raise ValueError(f"'time_in_force' <flag 'TimeInForce'> of {int(tif)} was equal to '{tif.name}' "
                             f"<flag 'TimeInForce'> of {int(tif)}")
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side, OrderType.MARKET,
                               quantity, time_in_force, False, reduce_only, quote_quantity, {},
                               TriggerType.NO_TRIGGER, None, contingency_type, order_list_id, linked_order_ids,
                               parent_order_id, exec_algorithm_id, exec_algorithm_params, exec_spawn_id, tags,
                               init_id, ts_init))

    @staticmethod
    def create(init):
        return _from_init(MarketOrder, init)


class LimitOrder(_Expiring, Order):
    _DICT_KEYS = ("price time_in_force expire_time_ns filled_qty liquidity_side avg_px slippage commissions "
                  "status is_post_only is_reduce_only is_quote_quantity display_qty emulation_trigger "
                  "trigger_instrument_id")

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, price, init_id,
                 ts_init, time_in_force=TimeInForce.GTC, expire_time_ns=0, post_only=False, reduce_only=False,
                 quote_quantity=False, display_qty=None, emulation_trigger=TriggerType.NO_TRIGGER,
                 trigger_instrument_id=None, contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None,
                 linked_order_ids=None, parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None,
                 exec_spawn_id=None, tags=None):
        expire_time_ns = _expiry(time_in_force, expire_time_ns)
        options = {"price": str(_need(price, "price")), "display_qty": _s(display_qty),
                   "expire_time_ns": expire_time_ns}
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side, OrderType.LIMIT,
                               quantity, time_in_force, post_only, reduce_only, quote_quantity, options,
                               emulation_trigger, trigger_instrument_id, contingency_type, order_list_id,
                               linked_order_ids, parent_order_id, exec_algorithm_id, exec_algorithm_params,
                               exec_spawn_id, tags, init_id, ts_init))
        self.price = price
        self.expire_time_ns = expire_time_ns
        self.display_qty = display_qty

    def _body(self) -> str:
        return f"{super()._body()} @ {self.price}"

    @staticmethod
    def create(init):
        return _from_init(LimitOrder, init)


class StopMarketOrder(_Expiring, Order):
    _DICT_KEYS = ("trigger_price trigger_type expire_time_ns time_in_force filled_qty liquidity_side avg_px "
                  "slippage commissions status is_reduce_only is_quote_quantity emulation_trigger "
                  "trigger_instrument_id")

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, trigger_price,
                 trigger_type, init_id, ts_init, time_in_force=TimeInForce.GTC, expire_time_ns=0, reduce_only=False,
                 quote_quantity=False, emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                 contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None, linked_order_ids=None,
                 parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None, exec_spawn_id=None,
                 tags=None, _order_type=OrderType.STOP_MARKET):
        expire_time_ns = _expiry(time_in_force, expire_time_ns)
        trigger_type = TriggerType(int(trigger_type))
        options = {"trigger_price": str(_need(trigger_price, "trigger_price")), "trigger_type": trigger_type.name,
                   "expire_time_ns": expire_time_ns}
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side, _order_type,
                               quantity, time_in_force, False, reduce_only, quote_quantity, options, emulation_trigger,
                               trigger_instrument_id, contingency_type, order_list_id, linked_order_ids,
                               parent_order_id, exec_algorithm_id, exec_algorithm_params, exec_spawn_id, tags,
                               init_id, ts_init))
        self.trigger_price = trigger_price
        self.trigger_type = trigger_type
        self.expire_time_ns = expire_time_ns

    def _body(self) -> str:
        return f"{super()._body()} @ {self.trigger_price}[{self.trigger_type.name}]"

    @staticmethod
    def create(init):
        return _from_init(StopMarketOrder, init)


class MarketIfTouchedOrder(StopMarketOrder):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, _order_type=OrderType.MARKET_IF_TOUCHED, **kwargs)

    @staticmethod
    def create(init):
        return _from_init(MarketIfTouchedOrder, init)


class StopLimitOrder(_Expiring, Order):
    _DICT_KEYS = ("price trigger_price trigger_type expire_time_ns time_in_force filled_qty liquidity_side "
                  "avg_px slippage commissions status is_post_only is_reduce_only is_quote_quantity "
                  "display_qty emulation_trigger trigger_instrument_id")

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, price,
                 trigger_price, trigger_type, init_id, ts_init, time_in_force=TimeInForce.GTC, expire_time_ns=0,
                 post_only=False, reduce_only=False, quote_quantity=False, display_qty=None,
                 emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                 contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None, linked_order_ids=None,
                 parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None, exec_spawn_id=None,
                 tags=None, _order_type=OrderType.STOP_LIMIT):
        expire_time_ns = _expiry(time_in_force, expire_time_ns)
        trigger_type = TriggerType(int(trigger_type))
        options = {"price": str(_need(price, "price")), "trigger_price": str(_need(trigger_price, "trigger_price")),
                   "trigger_type": trigger_type.name, "expire_time_ns": expire_time_ns, "display_qty": _s(display_qty)}
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side, _order_type,
                               quantity, time_in_force, post_only, reduce_only, quote_quantity, options,
                               emulation_trigger, trigger_instrument_id, contingency_type, order_list_id,
                               linked_order_ids, parent_order_id, exec_algorithm_id, exec_algorithm_params,
                               exec_spawn_id, tags, init_id, ts_init))
        self.price = price
        self.trigger_price = trigger_price
        self.trigger_type = trigger_type
        self.expire_time_ns = expire_time_ns
        self.display_qty = display_qty
        self.is_triggered = False
        self.ts_triggered = 0

    def _body(self) -> str:
        return (f"{super()._body()} @ {self.trigger_price}-STOP[{self.trigger_type.name}] "
                f"{self.price}-LIMIT")

    @staticmethod
    def create(init):
        return _from_init(StopLimitOrder, init)


class LimitIfTouchedOrder(StopLimitOrder):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, _order_type=OrderType.LIMIT_IF_TOUCHED, **kwargs)

    @staticmethod
    def create(init):
        return _from_init(LimitIfTouchedOrder, init)


class MarketToLimitOrder(_Expiring, Order):
    _DICT_KEYS = ("price time_in_force expire_time_ns is_reduce_only is_quote_quantity display_qty "
                  "filled_qty liquidity_side avg_px slippage commissions status")

    def _dict_value(self, key: str):
        if key == "price":
            return str(self.price)  # measured: 'None' as text until the order is filled
        return super()._dict_value(key)

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, init_id, ts_init,
                 time_in_force=TimeInForce.GTC, expire_time_ns=0, reduce_only=False, quote_quantity=False,
                 display_qty=None, contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None,
                 linked_order_ids=None, parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None,
                 exec_spawn_id=None, tags=None):
        expire_time_ns = _expiry(time_in_force, expire_time_ns)
        options = {"display_qty": _s(display_qty), "expire_time_ns": expire_time_ns}
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side,
                               OrderType.MARKET_TO_LIMIT, quantity, time_in_force, False, reduce_only,
                               quote_quantity, options, TriggerType.NO_TRIGGER, None, contingency_type, order_list_id,
                               linked_order_ids, parent_order_id, exec_algorithm_id, exec_algorithm_params,
                               exec_spawn_id, tags, init_id, ts_init))
        self.price = None
        self.expire_time_ns = expire_time_ns
        self.display_qty = display_qty

    def _body(self) -> str:
        return f"{super()._body()} @ {self.price}"

    @staticmethod
    def create(init):
        return _from_init(MarketToLimitOrder, init)


def _offset(x) -> str:
    return str(x)


class TrailingStopMarketOrder(_Expiring, Order):
    _DICT_KEYS = ("activation_price trigger_price trigger_type trailing_offset trailing_offset_type "
                  "expire_time_ns time_in_force filled_qty liquidity_side avg_px slippage commissions status "
                  "is_reduce_only is_quote_quantity emulation_trigger trigger_instrument_id")

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, trigger_price,
                 trigger_type, trailing_offset, trailing_offset_type, init_id, ts_init, activation_price=None,
                 time_in_force=TimeInForce.GTC, expire_time_ns=0, reduce_only=False, quote_quantity=False,
                 emulation_trigger=TriggerType.NO_TRIGGER, trigger_instrument_id=None,
                 contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None, linked_order_ids=None,
                 parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None, exec_spawn_id=None,
                 tags=None):
        expire_time_ns = _expiry(time_in_force, expire_time_ns)
        trigger_type = TriggerType(int(trigger_type))
        trailing_offset_type = TrailingOffsetType(int(trailing_offset_type))
        trailing_offset = Decimal(str(trailing_offset))
        options = {"activation_price": _s(activation_price), "trigger_price": _s(trigger_price),
                   "trigger_type": trigger_type.name, "trailing_offset": _offset(trailing_offset),
                   "trailing_offset_type": trailing_offset_type.name, "expire_time_ns": expire_time_ns}
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side,
                               OrderType.TRAILING_STOP_MARKET, quantity, time_in_force, False, reduce_only,
                               quote_quantity, options, emulation_trigger, trigger_instrument_id, contingency_type,
                               order_list_id, linked_order_ids, parent_order_id, exec_algorithm_id,
                               exec_algorithm_params, exec_spawn_id, tags, init_id, ts_init))
        self.trigger_price = trigger_price
        self.trigger_type = trigger_type
        self.trailing_offset = trailing_offset
        self.trailing_offset_type = trailing_offset_type
        self.activation_price = activation_price
        self.is_activated = False
        self.expire_time_ns = expire_time_ns

    def _trail(self) -> str:
        out = f"{self.order_type.name}[{self.trigger_type.name}]"
        if self.activation_price is not None:
            out += f" @ {self.activation_price}-ACTIVATION"
        if self.trigger_price is not None:
            out += f" @ {self.trigger_price}-STOP"
        return out

    def _body(self) -> str:
        return (f"{self.side.name} {self.quantity.to_formatted_str()} {self.instrument_id} {self._trail()} "
                f"{self.trailing_offset}-TRAILING_OFFSET[{self.trailing_offset_type.name}]")

    @staticmethod
    def create(init):
        return _from_init(TrailingStopMarketOrder, init)


class TrailingStopLimitOrder(_Expiring, Order):
    _DICT_KEYS = ("price activation_price trigger_price trigger_type limit_offset trailing_offset "
                  "trailing_offset_type expire_time_ns time_in_force filled_qty liquidity_side avg_px "
                  "slippage commissions status is_post_only is_reduce_only is_quote_quantity display_qty "
                  "emulation_trigger trigger_instrument_id")

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, quantity, price,
                 trigger_price, trigger_type, limit_offset, trailing_offset, trailing_offset_type, init_id, ts_init,
                 activation_price=None, time_in_force=TimeInForce.GTC, expire_time_ns=0, post_only=False,
                 reduce_only=False, quote_quantity=False, display_qty=None, emulation_trigger=TriggerType.NO_TRIGGER,
                 trigger_instrument_id=None, contingency_type=ContingencyType.NO_CONTINGENCY, order_list_id=None,
                 linked_order_ids=None, parent_order_id=None, exec_algorithm_id=None, exec_algorithm_params=None,
                 exec_spawn_id=None, tags=None):
        expire_time_ns = _expiry(time_in_force, expire_time_ns)
        trigger_type = TriggerType(int(trigger_type))
        trailing_offset_type = TrailingOffsetType(int(trailing_offset_type))
        trailing_offset = Decimal(str(trailing_offset))
        limit_offset = Decimal(str(limit_offset))
        options = {"price": _s(price), "activation_price": _s(activation_price), "trigger_price": _s(trigger_price),
                   "trigger_type": trigger_type.name, "limit_offset": _offset(limit_offset),
                   "trailing_offset": _offset(trailing_offset), "trailing_offset_type": trailing_offset_type.name,
                   "expire_time_ns": expire_time_ns, "display_qty": _s(display_qty)}
        super().__init__(_init(trader_id, strategy_id, instrument_id, client_order_id, order_side,
                               OrderType.TRAILING_STOP_LIMIT, quantity, time_in_force, post_only, reduce_only,
                               quote_quantity, options, emulation_trigger, trigger_instrument_id, contingency_type,
                               order_list_id, linked_order_ids, parent_order_id, exec_algorithm_id,
                               exec_algorithm_params, exec_spawn_id, tags, init_id, ts_init))
        self.price = price
        self.trigger_price = trigger_price
        self.trigger_type = trigger_type
        self.limit_offset = limit_offset
        self.trailing_offset = trailing_offset
        self.trailing_offset_type = trailing_offset_type
        self.activation_price = activation_price
        self.is_activated = False
        self.is_triggered = False
        self.ts_triggered = 0
        self.expire_time_ns = expire_time_ns
        self.display_qty = display_qty

    _trail = TrailingStopMarketOrder._trail

    def _body(self) -> str:
        return (f"{self.side.name} {self.quantity.to_formatted_str()} {self.instrument_id} {self._trail()} "
                f"[{self.trigger_type.name}] {self.price}-LIMIT "
                f"{self.trailing_offset}-TRAILING_OFFSET[{self.trailing_offset_type.name}] "
                f"{self.limit_offset}-LIMIT_OFFSET[{self.trailing_offset_type.name}]")

    @staticmethod
    def create(init):
        return _from_init(TrailingStopLimitOrder, init)


def _p(text):
    return Price.from_str(text) if text is not None else None


def _qty(text):
    return Quantity.from_str(text) if text is not None else None


def _from_init(cls, init):
    """an order of class cls rebuilt from its OrderInitialized event (the event becomes its first event)"""
    o = init.options
    common = (init.trader_id, init.strategy_id, init.instrument_id, init.client_order_id, init.side, init.quantity)
    tail = dict(contingency_type=init.contingency_type, order_list_id=init.order_list_id,
                linked_order_ids=init.linked_order_ids, parent_order_id=init.parent_order_id,
                exec_algorithm_id=init.exec_algorithm_id, exec_algorithm_params=init.exec_algorithm_params,
                exec_spawn_id=init.exec_spawn_id, tags=init.tags)
    emu = dict(emulation_trigger=init.emulation_trigger, trigger_instrument_id=init.trigger_instrument_id)
    tif = dict(time_in_force=init.time_in_force, reduce_only=init.reduce_only, quote_quantity=init.quote_quantity)
    if cls is MarketOrder:
        order = cls(*common, init.id, init.ts_init, **tif, **tail)
    elif cls is LimitOrder:
        order = cls(*common, _p(o["price"]), init.id, init.ts_init, expire_time_ns=o.get("expire_time_ns", 0),
                    post_only=init.post_only, display_qty=_qty(o.get("display_qty")), **tif, **emu, **tail)
    elif cls in (StopMarketOrder, MarketIfTouchedOrder):
        order = cls(*common, _p(o["trigger_price"]), TriggerType[o["trigger_type"]], init.id, init.ts_init,
                    expire_time_ns=o.get("expire_time_ns", 0), **tif, **emu, **tail)
    elif cls in (StopLimitOrder, LimitIfTouchedOrder):
        order = cls(*common, _p(o["price"]), _p(o["trigger_price"]), TriggerType[o["trigger_type"]], init.id,
                    init.ts_init, expire_time_ns=o.get("expire_time_ns", 0), post_only=init.post_only,
                    display_qty=_qty(o.get("display_qty")), **tif, **emu, **tail)
    elif cls is MarketToLimitOrder:
        order = cls(*common, init.id, init.ts_init, expire_time_ns=o.get("expire_time_ns", 0),
                    display_qty=_qty(o.get("display_qty")), **tif, **tail)
    elif cls is TrailingStopMarketOrder:
        order = cls(*common, _p(o.get("trigger_price")), TriggerType[o["trigger_type"]],
                    Decimal(o["trailing_offset"]), TrailingOffsetType[o["trailing_offset_type"]], init.id,
                    init.ts_init, activation_price=_p(o.get("activation_price")),
                    expire_time_ns=o.get("expire_time_ns", 0), **tif, **emu, **tail)
    else:
        order = cls(*common, _p(o.get("price")), _p(o.get("trigger_price")), TriggerType[o["trigger_type"]],
                    Decimal(o["limit_offset"]), Decimal(o["trailing_offset"]),
                    TrailingOffsetType[o["trailing_offset_type"]], init.id, init.ts_init,
                    activation_price=_p(o.get("activation_price")), expire_time_ns=o.get("expire_time_ns", 0),
                    post_only=init.post_only, display_qty=_qty(o.get("display_qty")), **tif, **emu, **tail)
    order._events[0] = init
    return order


class OrderList(CyNamed):
    """orders submitted together (a bracket: entry, stop loss, take profit)"""

    def __init__(self, order_list_id, orders: list):
        if not orders:
            raise ValueError("Condition failed: the 'orders' list was empty")
        self.id = order_list_id
        self.orders = list(orders)
        self.first = self.orders[0]
        self.instrument_id = self.first.instrument_id
        self.strategy_id = self.first.strategy_id
        self.ts_init = self.first.ts_init

    def instrument_ids(self) -> list:
        return sorted({o.instrument_id for o in self.orders}, key=str)

    def is_uniform_instrument(self) -> bool:
        return all(o.instrument_id == self.instrument_id for o in self.orders)

    def is_bracket(self) -> bool:
        return (len(self.orders) == 3 and self.first.contingency_type == ContingencyType.OTO
                and all(o.parent_order_id == self.first.client_order_id for o in self.orders[1:]))

    def __len__(self) -> int:
        return len(self.orders)

    def __eq__(self, other) -> bool:
        return isinstance(other, OrderList) and self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    def __repr__(self) -> str:
        return (f"OrderList(id={self.id}, instrument_id={self.instrument_id}, strategy_id={self.strategy_id}, "
                f"orders=[{', '.join(repr(o) for o in self.orders)}])")

    __str__ = __repr__


ORDER_CLASSES = {OrderType.MARKET: MarketOrder, OrderType.LIMIT: LimitOrder, OrderType.STOP_MARKET: StopMarketOrder,
                 OrderType.STOP_LIMIT: StopLimitOrder, OrderType.MARKET_IF_TOUCHED: MarketIfTouchedOrder,
                 OrderType.LIMIT_IF_TOUCHED: LimitIfTouchedOrder, OrderType.MARKET_TO_LIMIT: MarketToLimitOrder,
                 OrderType.TRAILING_STOP_MARKET: TrailingStopMarketOrder,
                 OrderType.TRAILING_STOP_LIMIT: TrailingStopLimitOrder}


class OrderUnpacker:
    @staticmethod
    def unpack(values: dict):
        return OrderUnpacker.from_init(OrderInitialized.from_dict(values))

    @staticmethod
    def from_init(init):
        return ORDER_CLASSES[init.order_type].create(init)


# [CY-NAME] measured (spec44): each order class belongs to its own module in the original (repr, missing attributes)
for _cls, _mod in ((MarketOrder, "market"), (LimitOrder, "limit"), (StopMarketOrder, "stop_market"),
                   (MarketIfTouchedOrder, "market_if_touched"), (StopLimitOrder, "stop_limit"),
                   (LimitIfTouchedOrder, "limit_if_touched"), (MarketToLimitOrder, "market_to_limit"),
                   (TrailingStopMarketOrder, "trailing_stop_market"), (TrailingStopLimitOrder, "trailing_stop_limit"),
                   (OrderList, "list"), (OrderUnpacker, "unpacker")):
    _cls.__module__ = f"nautilus_trader.model.orders.{_mod}"
del _cls, _mod

__all__ = ["Order", "MarketOrder", "LimitOrder", "StopMarketOrder", "StopLimitOrder", "MarketIfTouchedOrder",
           "LimitIfTouchedOrder", "MarketToLimitOrder", "TrailingStopMarketOrder", "TrailingStopLimitOrder",
           "OrderList", "OrderUnpacker", "Decimal", "Money", "UUID4"]
