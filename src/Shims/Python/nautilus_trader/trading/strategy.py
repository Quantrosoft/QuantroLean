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
"""nautilus_trader.trading.strategy: an actor that trades.

[STRATEGY] Measured on nautilus_trader 1.231.0 (spec2, spec9, spec21, spec27): the id is <class>-<order id tag>
(tag 'None' before registration, then 000, 001 ... in the order strategies are added); submit_order hands the order's
OrderInitialized and OrderSubmitted to the strategy before it returns, the venue's answer comes after the handler;
order events go to the specific handler (on_order_filled ...), then on_order_event, then on_event; position events
to on_position_opened / _changed / _closed, then on_position_event, then on_event; close_position of a closed
position does nothing."""
from nautilus_trader.common.actor import Actor
from nautilus_trader.common.enums import ComponentState
from nautilus_trader.common.factories import OrderFactory
from nautilus_trader.model.enums import OmsType, OrderSide, PositionSide, TimeInForce
from nautilus_trader.model.events.order import (OrderAccepted, OrderCanceled, OrderCancelRejected, OrderDenied,
                                                 OrderEmulated, OrderEvent, OrderExpired, OrderFilled,
                                                 OrderInitialized, OrderModifyRejected, OrderPendingCancel,
                                                 OrderPendingUpdate, OrderRejected, OrderReleased, OrderSubmitted,
                                                 OrderTriggered, OrderUpdated)
from nautilus_trader.model.events.position import PositionChanged, PositionClosed, PositionEvent, PositionOpened
from nautilus_trader.model.identifiers import StrategyId
from nautilus_trader.model.orders.base import Order
from nautilus_trader.trading.config import ImportableStrategyConfig, StrategyConfig

_ORDER_HANDLERS = {
    OrderInitialized: "on_order_initialized", OrderDenied: "on_order_denied", OrderEmulated: "on_order_emulated",
    OrderReleased: "on_order_released", OrderSubmitted: "on_order_submitted", OrderRejected: "on_order_rejected",
    OrderAccepted: "on_order_accepted", OrderCanceled: "on_order_canceled", OrderExpired: "on_order_expired",
    OrderTriggered: "on_order_triggered", OrderPendingUpdate: "on_order_pending_update",
    OrderPendingCancel: "on_order_pending_cancel", OrderModifyRejected: "on_order_modify_rejected",
    OrderCancelRejected: "on_order_cancel_rejected", OrderUpdated: "on_order_updated", OrderFilled: "on_order_filled"}
_POSITION_HANDLERS = {PositionOpened: "on_position_opened", PositionChanged: "on_position_changed",
                      PositionClosed: "on_position_closed"}


def _oms(value):
    if value is None:
        return OmsType.UNSPECIFIED
    if isinstance(value, OmsType):
        return value
    return OmsType[str(value).upper()]


class _Commands:
    """the order commands of a Strategy; they go to the risk engine of the node the strategy is registered with"""

    def _execute(self, command: tuple) -> None:
        if self.msgbus is None:
            raise RuntimeError("The strategy has not been registered")
        self.msgbus.send("RiskEngine.execute", command)

    def _publish_init(self, order) -> None:
        self.handle_event(order.init_event)

    def submit_order(self, order, position_id=None, client_id=None, params=None) -> None:
        if order is not None and not isinstance(order, Order):   # measured (spec53): the compiled argument check
            kind = type(order)   # (a compiled type is named with its module, a Python class by its name)
            name = "nautilus_trader.model.orders.list.OrderList" if kind.__name__ == "OrderList" else kind.__name__
            raise TypeError(f"Argument 'order' has incorrect type (expected nautilus_trader.model.orders.base.Order, "
                            f"got {name})")
        self.cache.add_order(order, position_id, client_id)
        self._publish_init(order)
        self._execute(("submit", self, order, position_id, params))

    def submit_order_list(self, order_list, position_id=None, client_id=None, params=None) -> None:
        for order in order_list.orders:
            self.cache.add_order(order, position_id, client_id)
        self.cache.add_order_list(order_list)
        for order in order_list.orders:
            self._publish_init(order)
        self._execute(("submit_list", self, order_list, position_id, params))

    def modify_order(self, order, quantity=None, price=None, trigger_price=None, client_id=None, params=None):
        self._execute(("modify", self, order, quantity, price, trigger_price, params))

    def cancel_order(self, order, client_id=None, params=None) -> None:
        self._execute(("cancel", self, order, params))

    def cancel_orders(self, orders, client_id=None, params=None) -> None:
        for order in list(orders):
            self.cancel_order(order, client_id, params)

    def cancel_all_orders(self, instrument_id, order_side=OrderSide.NO_ORDER_SIDE, client_id=None,
                          params=None) -> None:
        self._execute(("cancel_all", self, instrument_id, order_side, params))

    def cancel_gtd_expiry(self, order) -> None:
        pass

    def query_order(self, order, client_id=None, params=None) -> None:
        pass

    def query_account(self, account_id, client_id=None, params=None) -> None:
        pass

    def close_position(self, position, client_id=None, tags=None, time_in_force=TimeInForce.GTC, reduce_only=True,
                       quote_quantity=False, params=None) -> None:
        if position.is_closed:
            self.log.warning(f"Cannot close position (the position is already closed), {position!r}")
            return
        order = self.order_factory.market(position.instrument_id, position.closing_order_side(), position.quantity,
                                          time_in_force=time_in_force, reduce_only=reduce_only,
                                          quote_quantity=quote_quantity, tags=tags)
        self.submit_order(order, position_id=position.id, client_id=client_id, params=params)

    def close_all_positions(self, instrument_id, position_side=PositionSide.NO_POSITION_SIDE, client_id=None,
                            tags=None, time_in_force=TimeInForce.GTC, reduce_only=True, quote_quantity=False,
                            params=None) -> None:
        for position in self.cache.positions_open(instrument_id=instrument_id, strategy_id=self.id,
                                                  side=position_side):
            self.close_position(position, client_id, tags, time_in_force, reduce_only, quote_quantity, params)

    def market_exit(self) -> None:
        self._is_exiting = True
        self.on_market_exit()
        for iid in {o.instrument_id for o in self.cache.orders_open(strategy_id=self.id)}:
            self.cancel_all_orders(iid)
        for p in self.cache.positions_open(strategy_id=self.id):
            self.close_position(p)
        self._is_exiting = False
        self.post_market_exit()

    # -- events [STRATEGY]
    def handle_event(self, event) -> None:
        if isinstance(event, OrderEvent):
            if self._state != ComponentState.RUNNING:
                return
            name = _ORDER_HANDLERS.get(type(event))
            if name is not None:
                getattr(self, name)(event)
            self.on_order_event(event)
            self.on_event(event)
        elif isinstance(event, PositionEvent):
            if self._state != ComponentState.RUNNING:
                return
            name = _POSITION_HANDLERS.get(type(event))
            if name is not None:
                getattr(self, name)(event)
            self.on_position_event(event)
            self.on_event(event)
        elif self._state == ComponentState.RUNNING:
            self.on_event(event)



class Strategy(_Commands, Actor):
    _KIND = "strategy"   # [DEFAULT-HANDLER-WARN]

    def __init__(self, config=None):
        if config is None:
            config = StrategyConfig()
        if not isinstance(config, StrategyConfig):
            raise TypeError(f"Argument 'config' has incorrect type (expected StrategyConfig, got "
                            f"{type(config).__name__})")
        super().__init__()
        self.config = config
        self._order_id_tag = str(config.order_id_tag)
        sid = config.strategy_id   # [STRATEGY-ID] a given strategy_id gets "-<order id tag>" appended
        self._component_id = StrategyId(f"{sid}-{self.order_id_tag}") if sid is not None else \
            StrategyId(f"{type(self).__name__}-{self.order_id_tag}")
        self.oms_type = _oms(config.oms_type)
        self.external_order_claims = list(config.external_order_claims or [])
        self.manage_contingent_orders = bool(config.manage_contingent_orders)
        self.manage_gtd_expiry = bool(config.manage_gtd_expiry)
        self.use_uuid_client_order_ids = bool(config.use_uuid_client_order_ids)
        self.use_hyphens_in_client_order_ids = bool(config.use_hyphens_in_client_order_ids)
        self.order_factory = None
        self._is_exiting = False

    # -- identity
    def change_id(self, strategy_id) -> None:
        self._component_id = strategy_id

    def change_order_id_tag(self, order_id_tag: str) -> None:
        self._order_id_tag = str(order_id_tag)   # measured: the id stays as it is

    @property
    def order_id_tag(self) -> str:
        """[ORDER-ID-TAG-READONLY] measured (spec41): readable, not writable (change_order_id_tag changes it)"""
        return self._order_id_tag

    @order_id_tag.setter
    def order_id_tag(self, value) -> None:
        raise AttributeError("attribute 'order_id_tag' of 'nautilus_trader.trading.strategy.Strategy' objects is not "
                             "writable")

    def is_exiting(self):
        """[IS-EXITING-METHOD] a method as in the original (`strategy.is_exiting()`), so a subclass may set an
        attribute of that name (`self.is_exiting = False`), which a property would refuse"""
        return self._is_exiting

    def to_importable_config(self):
        return ImportableStrategyConfig(strategy_path=self.fully_qualified_name(),
                                        config_path=type(self.config).__module__ + ":" + type(self.config).__name__,
                                        config={})

    # -- registration
    def register(self, trader_id, portfolio, msgbus, cache, clock) -> None:
        self.register_base(portfolio, msgbus, cache, clock)
        self.trader_id = trader_id
        self._trader_id = trader_id
        self.order_factory = OrderFactory(trader_id, self.id, clock, cache,
                                          use_uuid_client_order_ids=self.use_uuid_client_order_ids,
                                          use_hyphens_in_client_order_ids=self.use_hyphens_in_client_order_ids)
        msgbus.subscribe(f"events.order.{self.id}", self.handle_event)
        msgbus.subscribe(f"events.position.{self.id}", self.handle_event)

    # -- hooks
    def on_order_event(self, event) -> None:
        pass

    def on_position_event(self, event) -> None:
        pass

    def on_market_exit(self) -> None:
        pass

    def post_market_exit(self) -> None:
        pass

    def _reset(self):
        if self.order_factory is not None:
            self.order_factory.reset()
        self._is_exiting = False
        super()._reset()


def _order_handler(name):
    def handler(self, event) -> None:
        pass
    handler.__name__ = name
    return handler


for _name in list(_ORDER_HANDLERS.values()) + list(_POSITION_HANDLERS.values()):
    setattr(Strategy, _name, _order_handler(_name))


del _name

__all__ = ["Strategy", "StrategyConfig", "ImportableStrategyConfig"]
