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
"""OrderExecutor: places one order (market, limit, limit maker, or a limit maker that chases the price) and holds
the position when it fills. Retries a failed order up to max_retries."""
import asyncio
import logging
from decimal import Decimal
from typing import Dict, Optional, Union

from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.core.data_type.common import OrderType, PriceType, TradeType
from hummingbot.core.data_type.order_candidate import OrderCandidate, PerpetualOrderCandidate
from hummingbot.core.event.events import (
    BuyOrderCompletedEvent,
    BuyOrderCreatedEvent,
    MarketOrderFailureEvent,
    OrderCancelledEvent,
    OrderFilledEvent,
    SellOrderCompletedEvent,
    SellOrderCreatedEvent,
)
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.executor_base import ExecutorBase
from hummingbot.strategy_v2.executors.order_executor.data_types import ExecutionStrategy, OrderExecutorConfig
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder


class OrderExecutor(ExecutorBase):
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, strategy: ScriptStrategyBase, config: OrderExecutorConfig,
                 update_interval: float = 1.0, max_retries: int = 10):
        super().__init__(strategy=strategy, config=config, connectors=[config.connector_name],
                         update_interval=update_interval)
        self.config: OrderExecutorConfig = config
        self._order: Optional[TrackedOrder] = None
        self._failed_orders: list = []
        self._canceled_orders: list = []
        self._partial_filled_orders: list = []
        self._current_retries = 0
        self._max_retries = max_retries

    @property
    def current_market_price(self) -> Decimal:
        price_type = PriceType.BestBid if self.config.side == TradeType.BUY else PriceType.BestAsk
        return self.get_price(self.config.connector_name, self.config.trading_pair, price_type=price_type)

    async def control_task(self):
        if self.status == RunnableStatus.RUNNING:
            self.control_order()
        elif self.status == RunnableStatus.SHUTTING_DOWN:
            await self.control_shutdown_process()
        self.evaluate_max_retries()

    def control_order(self):
        if not self._order:
            self.place_open_order()
        elif self.config.execution_strategy == ExecutionStrategy.LIMIT_CHASER:
            self.control_limit_chaser()

    def control_limit_chaser(self):
        if not self._order or not self._order.order or not self._order.order.is_open:
            return
        price = self.current_market_price
        threshold = self.config.chaser_config.refresh_threshold
        if self.config.side == TradeType.BUY:
            if price - self._order.order.price > price * threshold:
                self.renew_order()
        elif self._order.order.price - price > price * threshold:
            self.renew_order()

    def early_stop(self, keep_position: bool = True):
        self._status = RunnableStatus.SHUTTING_DOWN

    async def control_shutdown_process(self):
        if self._order:
            if self._order.is_open:
                self.cancel_order()
            elif self._order.is_filled:
                self.close_type = CloseType.POSITION_HOLD
                self._held_position_orders.append(self._order.order.to_json())
                self._held_position_orders.extend([o.order.to_json() for o in self._partial_filled_orders])
                self.stop()
        else:
            self._held_position_orders.extend([o.order.to_json() for o in self._partial_filled_orders])
            self.close_type = CloseType.POSITION_HOLD
            self.stop()
        await self._sleep(5.0)

    def evaluate_max_retries(self):
        if self._current_retries > self._max_retries:
            self.stop()

    def place_open_order(self):
        order_id = self.place_order(connector_name=self.config.connector_name, trading_pair=self.config.trading_pair,
                                    order_type=self.get_order_type(), amount=self.config.amount,
                                    price=self.get_order_price(), side=self.config.side,
                                    position_action=self.config.position_action)
        self._order = TrackedOrder(order_id=order_id)
        self.logger().debug(f"Executor ID: {self.config.id} - Placing order {order_id}")

    def get_order_type(self) -> OrderType:
        if self.config.execution_strategy == ExecutionStrategy.MARKET:
            return OrderType.MARKET
        if self.config.execution_strategy in [ExecutionStrategy.LIMIT_MAKER, ExecutionStrategy.LIMIT_CHASER]:
            return OrderType.LIMIT_MAKER
        return OrderType.LIMIT

    def get_order_price(self) -> Decimal:
        strategy = self.config.execution_strategy
        if strategy == ExecutionStrategy.MARKET:
            return Decimal("NaN")
        if strategy == ExecutionStrategy.LIMIT_CHASER:
            distance = self.config.chaser_config.distance
            if self.config.side == TradeType.BUY:
                return self.current_market_price * (Decimal("1") - distance)
            return self.current_market_price * (Decimal("1") + distance)
        if strategy == ExecutionStrategy.LIMIT_MAKER:
            if self.config.side == TradeType.BUY:
                return min(self.config.price, self.current_market_price)
            return max(self.config.price, self.current_market_price)
        return self.config.price

    def renew_order(self):
        self.cancel_order()
        self.place_open_order()
        self.logger().debug("Renewing order")

    def cancel_order(self):
        if self._order and self._order.order and self._order.order.is_open:
            self._strategy.cancel(connector_name=self.config.connector_name, trading_pair=self.config.trading_pair,
                                  order_id=self._order.order_id)
            self.logger().debug("Cancelling order")

    def update_tracked_order_with_order_id(self, order_id: str):
        in_flight = self.get_in_flight_order(self.config.connector_name, order_id)
        if self._order and self._order.order_id == order_id:
            self._order.order = in_flight

    def process_order_created_event(self, _, market, event: Union[BuyOrderCreatedEvent, SellOrderCreatedEvent]):
        self.update_tracked_order_with_order_id(event.order_id)

    def process_order_filled_event(self, _, market, event: OrderFilledEvent):
        self.update_tracked_order_with_order_id(event.order_id)

    def process_order_completed_event(self, _, market,
                                      event: Union[BuyOrderCompletedEvent, SellOrderCompletedEvent]):
        self.update_tracked_order_with_order_id(event.order_id)
        if self._order and self._order.order_id == event.order_id:
            self._held_position_orders.append(self._order.order.to_json())
            self.close_type = CloseType.POSITION_HOLD
            self.stop()

    def process_order_canceled_event(self, _, market: ConnectorBase, event: OrderCancelledEvent):
        if self._order and event.order_id == self._order.order_id:
            if self._order.executed_amount_base > Decimal("0"):
                self._partial_filled_orders.append(self._order)
            else:
                self._canceled_orders.append(self._order)
            self._order = None

    def process_order_failed_event(self, _, market, event: MarketOrderFailureEvent):
        if self._order and event.order_id == self._order.order_id:
            self._failed_orders.append(self._order)
            self._order = None
            self.logger().error(f"Order failed {event.order_id}. Retrying {self._current_retries}/{self._max_retries}")
            self._current_retries += 1

    def get_custom_info(self) -> Dict:
        return {
            "level_id": self.config.level_id,
            "current_retries": self._current_retries,
            "max_retries": self._max_retries,
            "order_id": self._order.order_id if self._order else None,
            "order_last_update": self._order.last_update_timestamp if self._order else None,
            "held_position_orders": self._held_position_orders,
        }

    def to_format_status(self, scale=1.0):
        price = self._order.order.price if self._order and self._order.order else 'N/A'
        return [f"""
| Trading Pair: {self.config.trading_pair} | Exchange: {self.config.connector_name} | Action: {self.config.position_action}
| Amount: {self.config.amount} | Price: {price}
| Execution Strategy: {self.config.execution_strategy} | Retries: {self._current_retries}/{self._max_retries}
"""]

    async def validate_sufficient_balance(self):
        common = dict(trading_pair=self.config.trading_pair, is_maker=self.get_order_type().is_limit_type(),
                      order_type=self.get_order_type(), order_side=self.config.side, amount=self.config.amount,
                      price=self.config.price)
        if self.is_perpetual_connector(self.config.connector_name):
            candidate = PerpetualOrderCandidate(leverage=Decimal(self.config.leverage), **common)
        else:
            candidate = OrderCandidate(**common)
        adjusted = self.adjust_order_candidates(self.config.connector_name, [candidate])
        if adjusted[0].amount == Decimal("0"):
            self.close_type = CloseType.INSUFFICIENT_BALANCE
            self.logger().error("Not enough budget to open position.")
            self.stop()

    async def _sleep(self, delay: float):
        await asyncio.sleep(delay)

    def get_net_pnl_pct(self) -> Decimal:
        return Decimal("0")

    def get_net_pnl_quote(self) -> Decimal:
        return Decimal("0")

    def get_cum_fees_quote(self) -> Decimal:
        return Decimal("0")
