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
"""nautilus_trader.model.events.order: the order events.

[EVENT-TEXT] measured on the original: repr() = Name(trader_id, strategy_id, instrument_id, client_order_id, <own
fields>, event_id, [ts_event,] ts_init); str() = Name(instrument_id, client_order_id, <own fields>[, ts_event]).
Initialized, Denied, Emulated and Released have no ts_event in either. Quantities and money print grouped
(100_000, 1_243.92 USD). to_dict() has its own key order per event type ([EVENT-DICT])."""
from nautilus_trader.core.message import Event
from nautilus_trader.core.uuid import UUID4
from nautilus_trader.model.enums import (ContingencyType, LiquiditySide, OrderSide, OrderType, TimeInForce,
                                         TriggerType)
from nautilus_trader.model.identifiers import (AccountId, ClientOrderId, ExecAlgorithmId, InstrumentId, OrderListId,
                                               PositionId, StrategyId, TradeId, TraderId, VenueOrderId)
from nautilus_trader.model.objects import Currency, Money, Price, Quantity


def _q(qty) -> str:
    return qty.to_formatted_str() if qty is not None else "None"


def _m(money) -> str:
    return money.to_formatted_str() if money is not None else "None"


def _ids(ids) -> str:
    return "None" if ids is None else repr([str(i) for i in ids])


def _s(x):
    return str(x) if x is not None else None


def _opt(cls, value):
    return cls(value) if value is not None else None


class OrderEvent(Event):
    """The abstract base class for all order events."""

    _HAS_TS_EVENT = True

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id, event_id,
                 ts_event, ts_init, reconciliation=False):
        self.trader_id = trader_id
        self.strategy_id = strategy_id
        self.instrument_id = instrument_id
        self.client_order_id = client_order_id
        self.venue_order_id = venue_order_id
        self.account_id = account_id
        self._event_id = event_id
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)
        self.reconciliation = bool(reconciliation)

    @property
    def id(self):
        return self._event_id

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def set_client_order_id(self, client_order_id):
        self.client_order_id = client_order_id

    def __eq__(self, other):
        if not isinstance(other, Event):
            return False
        return int(self._event_id == other.id)

    def __hash__(self) -> int:
        return hash(self._event_id)

    def _body(self) -> str:
        """the event's own fields, as they appear in repr() and str()"""
        return f"venue_order_id={self.venue_order_id}, account_id={self.account_id}"

    def __repr__(self) -> str:
        body = self._body()
        ts = f"ts_event={self._ts_event}, " if self._HAS_TS_EVENT else ""
        return (f"{type(self).__name__}(trader_id={self.trader_id}, strategy_id={self.strategy_id}, "
                f"instrument_id={self.instrument_id}, client_order_id={self.client_order_id}, "
                f"{body + ', ' if body else ''}event_id={self._event_id}, {ts}ts_init={self._ts_init})")

    def __str__(self) -> str:
        body = self._body()
        ts = f", ts_event={self._ts_event}" if self._HAS_TS_EVENT else ""
        return (f"{type(self).__name__}(instrument_id={self.instrument_id}, client_order_id={self.client_order_id}"
                f"{', ' + body if body else ''}{ts})")

    @staticmethod
    def _head_dict(obj) -> dict:
        return {"type": type(obj).__name__, "trader_id": str(obj.trader_id), "strategy_id": str(obj.strategy_id),
                "instrument_id": str(obj.instrument_id), "client_order_id": str(obj.client_order_id)}

    @staticmethod
    def _ts_dict(obj) -> dict:
        return {"event_id": str(obj.id), "ts_event": obj.ts_event, "ts_init": obj.ts_init}

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update(venue_order_id=_s(obj.venue_order_id), account_id=_s(obj.account_id))
        d.update(OrderEvent._ts_dict(obj))
        d["reconciliation"] = obj.reconciliation
        return d


class OrderInitialized(OrderEvent):
    _HAS_TS_EVENT = False

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, order_side, order_type, quantity,
                 time_in_force, post_only, reduce_only, quote_quantity, options, emulation_trigger,
                 trigger_instrument_id, contingency_type, order_list_id, linked_order_ids, parent_order_id,
                 exec_algorithm_id, exec_algorithm_params, exec_spawn_id, tags, event_id, ts_init,
                 reconciliation=False):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, None, None, event_id, ts_init,
                         ts_init, reconciliation)
        self.side = OrderSide(int(order_side))
        self.order_type = OrderType(int(order_type))
        self.quantity = quantity
        self.time_in_force = TimeInForce(int(time_in_force))
        self.post_only = bool(post_only)
        self.reduce_only = bool(reduce_only)
        self.quote_quantity = bool(quote_quantity)
        self.options = options
        self.emulation_trigger = TriggerType(int(emulation_trigger or 0))
        self.trigger_instrument_id = trigger_instrument_id
        self.contingency_type = ContingencyType(int(contingency_type or 0))      # None: a program of the second edition
        self.order_list_id = order_list_id
        self.linked_order_ids = linked_order_ids
        self.parent_order_id = parent_order_id
        self.exec_algorithm_id = exec_algorithm_id
        self.exec_algorithm_params = exec_algorithm_params
        self.exec_spawn_id = exec_spawn_id
        self.tags = tags

    def _body(self) -> str:
        return (f"side={self.side.name}, type={self.order_type.name}, quantity={_q(self.quantity)}, "
                f"time_in_force={self.time_in_force.name}, post_only={self.post_only}, "
                f"reduce_only={self.reduce_only}, quote_quantity={self.quote_quantity}, options={self.options}, "
                f"emulation_trigger={self.emulation_trigger.name}, trigger_instrument_id={self.trigger_instrument_id}, "
                f"contingency_type={self.contingency_type.name}, order_list_id={self.order_list_id}, "
                f"linked_order_ids={_ids(self.linked_order_ids)}, parent_order_id={self.parent_order_id}, "
                f"exec_algorithm_id={self.exec_algorithm_id}, exec_algorithm_params={self.exec_algorithm_params}, "
                f"exec_spawn_id={self.exec_spawn_id}, tags={self.tags}")

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update({"order_side": obj.side.name, "order_type": obj.order_type.name, "quantity": str(obj.quantity),
                  "time_in_force": obj.time_in_force.name, "post_only": obj.post_only,
                  "reduce_only": obj.reduce_only, "quote_quantity": obj.quote_quantity, "options": dict(obj.options),
                  "emulation_trigger": obj.emulation_trigger.name,
                  "trigger_instrument_id": _s(obj.trigger_instrument_id),
                  "contingency_type": obj.contingency_type.name, "order_list_id": _s(obj.order_list_id),
                  "linked_order_ids": [str(i) for i in obj.linked_order_ids] if obj.linked_order_ids else None,
                  "parent_order_id": _s(obj.parent_order_id), "exec_algorithm_id": _s(obj.exec_algorithm_id),
                  "exec_algorithm_params": obj.exec_algorithm_params, "exec_spawn_id": _s(obj.exec_spawn_id),
                  "tags": obj.tags, "event_id": str(obj.id), "ts_init": obj.ts_init, "ts_event": obj.ts_event,
                  "reconciliation": obj.reconciliation})
        return d

    @staticmethod
    def from_dict(values: dict):
        return OrderInitialized(
            TraderId(values["trader_id"]), StrategyId(values["strategy_id"]),
            InstrumentId.from_str(values["instrument_id"]), ClientOrderId(values["client_order_id"]),
            OrderSide[values["order_side"]], OrderType[values["order_type"]], Quantity.from_str(values["quantity"]),
            TimeInForce[values["time_in_force"]], values["post_only"], values["reduce_only"],
            values["quote_quantity"], values["options"], TriggerType[values["emulation_trigger"]],
            _opt(InstrumentId.from_str, values.get("trigger_instrument_id")),
            ContingencyType[values["contingency_type"]], _opt(OrderListId, values.get("order_list_id")),
            [ClientOrderId(i) for i in values["linked_order_ids"]] if values.get("linked_order_ids") else None,
            _opt(ClientOrderId, values.get("parent_order_id")), _opt(ExecAlgorithmId, values.get("exec_algorithm_id")),
            values.get("exec_algorithm_params"), _opt(ClientOrderId, values.get("exec_spawn_id")), values.get("tags"),
            UUID4.from_str(values["event_id"]), values["ts_init"], values.get("reconciliation", False))


class OrderDenied(OrderEvent):
    _HAS_TS_EVENT = False

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, reason, event_id, ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, None, None, event_id, ts_init,
                         ts_init)
        self.reason = str(reason)

    def _body(self) -> str:
        return f"reason='{self.reason}'"

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d["reason"] = obj.reason
        d.update(OrderEvent._ts_dict(obj))
        return d


class OrderEmulated(OrderEvent):
    _HAS_TS_EVENT = False

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, event_id, ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, None, None, event_id, ts_init,
                         ts_init)

    def _body(self) -> str:
        return ""

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update(OrderEvent._ts_dict(obj))
        return d


class OrderReleased(OrderEvent):
    _HAS_TS_EVENT = False

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, released_price, event_id, ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, None, None, event_id, ts_init,
                         ts_init)
        self.released_price = released_price

    def _body(self) -> str:
        return f"released_price={self.released_price}"

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d["released_price"] = str(obj.released_price)
        d.update(OrderEvent._ts_dict(obj))
        return d


class OrderSubmitted(OrderEvent):
    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, account_id, event_id, ts_event,
                 ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, None, account_id, event_id,
                         ts_event, ts_init)

    def _body(self) -> str:
        return f"account_id={self.account_id}"

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d["account_id"] = str(obj.account_id)
        d.update(OrderEvent._ts_dict(obj))
        return d


class _VenueOrderEvent(OrderEvent):
    """an order event that only names the venue order id and the account (accepted, canceled, expired, ...)"""

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id, event_id,
                 ts_event, ts_init, reconciliation=False):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id,
                         event_id, ts_event, ts_init, reconciliation)


class OrderAccepted(_VenueOrderEvent):
    pass


class OrderRejected(OrderEvent):
    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, account_id, reason, event_id,
                 ts_event, ts_init, reconciliation=False, due_post_only=False):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, None, account_id, event_id,
                         ts_event, ts_init, reconciliation)
        self.reason = str(reason)
        self.due_post_only = bool(due_post_only)

    def _body(self) -> str:
        return f"account_id={self.account_id}, reason='{self.reason}', due_post_only={self.due_post_only}"

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update(account_id=str(obj.account_id), reason=obj.reason)
        d.update(OrderEvent._ts_dict(obj))
        d.update(reconciliation=obj.reconciliation, due_post_only=obj.due_post_only)
        return d


class OrderCanceled(_VenueOrderEvent):
    pass


class OrderExpired(_VenueOrderEvent):
    pass


class OrderTriggered(_VenueOrderEvent):
    pass


class OrderPendingUpdate(_VenueOrderEvent):
    pass


class OrderPendingCancel(_VenueOrderEvent):
    pass


class _ReasonEvent(OrderEvent):
    """a refused modify or cancel request, with the venue's reason"""

    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id, reason,
                 event_id, ts_event, ts_init, reconciliation=False):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id,
                         event_id, ts_event, ts_init, reconciliation)
        self.reason = str(reason)

    def _body(self) -> str:
        return f"venue_order_id={self.venue_order_id}, account_id={self.account_id}, reason='{self.reason}'"

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update(venue_order_id=_s(obj.venue_order_id), account_id=_s(obj.account_id), reason=obj.reason)
        d.update(OrderEvent._ts_dict(obj))
        d["reconciliation"] = obj.reconciliation
        return d


class OrderModifyRejected(_ReasonEvent):
    pass


class OrderCancelRejected(_ReasonEvent):
    pass


class OrderUpdated(OrderEvent):
    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id, quantity,
                 price, trigger_price, event_id, ts_event, ts_init, reconciliation=False, protection_price=None):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id,
                         event_id, ts_event, ts_init, reconciliation)
        self.quantity = quantity
        self.price = price
        self.trigger_price = trigger_price
        self.protection_price = protection_price
        self.is_quote_quantity = False

    def _body(self) -> str:
        return (f"venue_order_id={self.venue_order_id}, account_id={self.account_id}, quantity={_q(self.quantity)}, "
                f"price={self.price}, trigger_price={self.trigger_price}")

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update(venue_order_id=_s(obj.venue_order_id), account_id=_s(obj.account_id), quantity=str(obj.quantity),
                 price=_s(obj.price), trigger_price=_s(obj.trigger_price))
        d.update(OrderEvent._ts_dict(obj))
        d.update(reconciliation=obj.reconciliation, is_quote_quantity=obj.is_quote_quantity)
        return d


class OrderFilled(OrderEvent):
    def __init__(self, trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id, trade_id,
                 position_id, order_side, order_type, last_qty, last_px, currency, commission, liquidity_side,
                 event_id, ts_event, ts_init, reconciliation=False, info=None):
        super().__init__(trader_id, strategy_id, instrument_id, client_order_id, venue_order_id, account_id,
                         event_id, ts_event, ts_init, reconciliation)
        self.trade_id = trade_id
        self.position_id = position_id
        self.order_side = OrderSide(int(order_side))
        self.order_type = OrderType(int(order_type))
        self.last_qty = last_qty
        self.last_px = last_px
        self.currency = currency
        self.commission = commission
        self.liquidity_side = LiquiditySide(int(liquidity_side))
        self.info = info if info is not None else {}

    @property
    def is_buy(self) -> bool:
        return self.order_side == OrderSide.BUY

    @property
    def is_sell(self) -> bool:
        return self.order_side == OrderSide.SELL

    def _body(self) -> str:
        return (f"venue_order_id={self.venue_order_id}, account_id={self.account_id}, trade_id={self.trade_id}, "
                f"position_id={self.position_id}, order_side={self.order_side.name}, "
                f"order_type={self.order_type.name}, last_qty={_q(self.last_qty)}, "
                f"last_px={self.last_px} {self.currency}, commission={_m(self.commission)}, "
                f"liquidity_side={self.liquidity_side.name}")

    @staticmethod
    def to_dict(obj) -> dict:
        d = OrderEvent._head_dict(obj)
        d.update(venue_order_id=_s(obj.venue_order_id), account_id=_s(obj.account_id), trade_id=str(obj.trade_id),
                 position_id=_s(obj.position_id), order_side=obj.order_side.name, order_type=obj.order_type.name,
                 last_qty=str(obj.last_qty), last_px=str(obj.last_px), currency=str(obj.currency),
                 commission=_s(obj.commission), liquidity_side=obj.liquidity_side.name)
        d.update(OrderEvent._ts_dict(obj))
        d.update(info=obj.info, reconciliation=obj.reconciliation)
        return d

    @staticmethod
    def from_dict(values: dict):
        cur = Currency.from_str(values["currency"])
        return OrderFilled(
            TraderId(values["trader_id"]), StrategyId(values["strategy_id"]),
            InstrumentId.from_str(values["instrument_id"]), ClientOrderId(values["client_order_id"]),
            VenueOrderId(values["venue_order_id"]), AccountId(values["account_id"]), TradeId(values["trade_id"]),
            _opt(PositionId, values.get("position_id")), OrderSide[values["order_side"]],
            OrderType[values["order_type"]], Quantity.from_str(values["last_qty"]), Price.from_str(values["last_px"]),
            cur, Money.from_str(values["commission"]) if values.get("commission") else None,
            LiquiditySide[values["liquidity_side"]], UUID4.from_str(values["event_id"]), values["ts_event"],
            values["ts_init"], values.get("reconciliation", False), values.get("info"))


__all__ = ["OrderEvent", "OrderInitialized", "OrderDenied", "OrderEmulated", "OrderReleased", "OrderSubmitted",
           "OrderAccepted", "OrderRejected", "OrderCanceled", "OrderExpired", "OrderTriggered", "OrderPendingUpdate",
           "OrderPendingCancel", "OrderModifyRejected", "OrderCancelRejected", "OrderUpdated", "OrderFilled"]
