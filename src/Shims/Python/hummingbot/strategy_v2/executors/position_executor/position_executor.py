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
"""PositionExecutor: opens one position and closes it at the first of its barriers - stop loss, take profit, time limit,
trailing stop - or when it is told to. The barriers are measured on the result after fees, relative to the opening value.

[EXECUTOR-STEPS] Each pass of the control loop does, while the executor runs: send the opening order (within the
activation bounds, before the time limit); once something of it is filled, check stop loss, trailing stop, take profit
(as a resting limit order when its order type asks for one) and time limit. A barrier sends a market order for what is
open and the executor shuts down: it waits until as much is closed as was opened, then it ends."""
import logging
from decimal import Decimal
from typing import Dict, List, Optional

from hummingbot.core.data_type.common import OrderType, PositionAction, PriceType, TradeType
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.executor_base import ExecutorBase
from hummingbot.strategy_v2.executors.position_executor.data_types import PositionExecutorConfig
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder

ZERO = Decimal("0")


class PositionExecutor(ExecutorBase):
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, strategy: ScriptStrategyBase, config: PositionExecutorConfig,
                 update_interval: float = 1.0, max_retries: int = 10):
        if config.triple_barrier_config.time_limit_order_type != OrderType.MARKET or \
                config.triple_barrier_config.stop_loss_order_type != OrderType.MARKET:
            error = "Only market orders are supported for time_limit and stop_loss"
            self.logger().error(error)
            raise ValueError(error)
        super().__init__(strategy=strategy, config=config, connectors=[config.connector_name],
                         update_interval=update_interval)
        if not config.entry_price:
            price_type = PriceType.BestBid if config.side == TradeType.BUY else PriceType.BestAsk
            config.entry_price = self.get_price(config.connector_name, config.trading_pair, price_type=price_type)
        self.config: PositionExecutorConfig = config
        self.trading_rules = self.get_trading_rules(self.config.connector_name, self.config.trading_pair)
        self._open_order: Optional[TrackedOrder] = None
        self._close_order: Optional[TrackedOrder] = None
        self._take_profit_limit_order: Optional[TrackedOrder] = None
        self._failed_orders: List[TrackedOrder] = []
        self._trailing_stop_trigger_pct: Optional[Decimal] = None
        self._total_executed_amount_backup: Decimal = Decimal("0")
        self._current_retries = 0
        self._max_retries = max_retries

    # ---- what is open and what it is worth ----
    @property
    def is_perpetual(self) -> bool:
        return self.is_perpetual_connector(self.config.connector_name)

    @property
    def _direction(self) -> int:
        return 1 if self.config.side == TradeType.BUY else -1

    @property
    def close_order_side(self) -> TradeType:
        return TradeType.SELL if self.config.side == TradeType.BUY else TradeType.BUY

    @property
    def open_filled_amount(self) -> Decimal:
        return self._open_order.executed_amount_base if self._open_order else ZERO

    @property
    def open_filled_amount_quote(self) -> Decimal:
        return self.open_filled_amount * self.entry_price

    def _closings(self) -> List[TrackedOrder]:
        return [o for o in (self._close_order, self._take_profit_limit_order) if o is not None]

    @property
    def close_filled_amount(self) -> Decimal:
        return sum((o.executed_amount_base for o in self._closings()), ZERO)

    @property
    def close_filled_amount_quote(self) -> Decimal:
        return sum((o.executed_amount_base * o.average_executed_price for o in self._closings()
                    if o.executed_amount_base > 0), ZERO)

    @property
    def amount_to_close(self) -> Decimal:
        return self.open_filled_amount - self.close_filled_amount

    @property
    def filled_amount(self) -> Decimal:
        return self.open_filled_amount + self.close_filled_amount

    @property
    def filled_amount_quote(self) -> Decimal:
        return self.open_filled_amount_quote + self.close_filled_amount_quote

    @property
    def is_trading(self):
        return self.is_active and self.open_filled_amount > 0

    @property
    def entry_price(self) -> Decimal:
        if self._open_order and self._open_order.executed_amount_base > 0:
            return self._open_order.average_executed_price
        return self.config.entry_price

    @property
    def current_market_price(self) -> Decimal:
        kind = PriceType.BestBid if self.config.side == TradeType.BUY else PriceType.BestAsk
        return self.get_price(self.config.connector_name, self.config.trading_pair, price_type=kind)

    @property
    def close_price(self) -> Decimal:
        """the mean price of what was closed, valued at the market for the rest"""
        if self.open_filled_amount == 0:
            return self.entry_price
        closed, rest = self.close_filled_amount, self.amount_to_close
        if closed == 0:
            return self.current_market_price
        if rest <= 0:
            return self.close_filled_amount_quote / closed
        return (self.close_filled_amount_quote + rest * self.current_market_price) / (closed + rest)

    @property
    def trade_pnl_pct(self) -> Decimal:
        if self.open_filled_amount == 0 or self.entry_price == 0:
            return ZERO
        return (self.close_price - self.entry_price) / self.entry_price * self._direction

    @property
    def trade_pnl_quote(self) -> Decimal:
        return self.trade_pnl_pct * self.open_filled_amount_quote

    def get_cum_fees_quote(self) -> Decimal:
        return sum((o.cum_fees_quote for o in (self._open_order, *self._closings()) if o is not None), ZERO)

    def get_net_pnl_quote(self) -> Decimal:
        return self.trade_pnl_quote - self.cum_fees_quote

    def get_net_pnl_pct(self) -> Decimal:
        value = self.open_filled_amount_quote
        return self.net_pnl_quote / value if value > 0 else ZERO

    @property
    def end_time(self) -> Optional[float]:
        limit = self.config.triple_barrier_config.time_limit
        return self.config.timestamp + limit if limit else None

    @property
    def is_expired(self) -> bool:
        return self.end_time is not None and self.end_time <= self._strategy.current_timestamp

    @property
    def take_profit_price(self) -> Decimal:
        return self.entry_price * (1 + self._direction * self.config.triple_barrier_config.take_profit)

    # ---- orders ----
    def _refresh(self):
        for tracked in (self._open_order, *self._closings()):
            if tracked is not None and tracked.order is None and tracked.order_id:
                tracked.order = self.get_in_flight_order(self.config.connector_name, tracked.order_id)

    def _enough(self, amount: Decimal) -> bool:
        return amount >= max(self.trading_rules.min_order_size, Decimal("1e-7"))

    def _within_activation_bounds(self, price: Decimal, side: TradeType) -> bool:
        """an order far from the market waits until the market is within the first bound of its price"""
        bounds = self.config.activation_bounds
        if not bounds:
            return True
        mid = self.get_price(self.config.connector_name, self.config.trading_pair, PriceType.MidPrice)
        return price >= mid * (1 - bounds[0]) if side == TradeType.BUY else price <= mid * (1 + bounds[0])

    async def validate_sufficient_balance(self):
        base, quote = self.config.trading_pair.split("-")[:2]
        if self.config.side == TradeType.BUY:
            enough = self.get_available_balance(self.config.connector_name, quote) >= \
                self.config.amount * self.config.entry_price
        else:
            enough = self.get_available_balance(self.config.connector_name, base) >= self.config.amount
        if not enough:
            self.close_type = CloseType.INSUFFICIENT_BALANCE
            self.logger().error("Not enough budget to open position.")
            self.stop()

    def place_open_order(self):
        order_id = self.place_order(connector_name=self.config.connector_name, trading_pair=self.config.trading_pair,
                                    order_type=self.config.triple_barrier_config.open_order_type,
                                    amount=self.config.amount, price=self.config.entry_price, side=self.config.side,
                                    position_action=PositionAction.OPEN)
        self._open_order = TrackedOrder(order_id=order_id)

    def place_close_order_and_cancel_open_orders(self, close_type: CloseType, price: Decimal = Decimal("NaN")):
        self.cancel_open_orders()
        if close_type != CloseType.POSITION_HOLD and self._enough(self.amount_to_close):
            order_id = self.place_order(connector_name=self.config.connector_name,
                                        trading_pair=self.config.trading_pair, order_type=OrderType.MARKET,
                                        amount=self.amount_to_close, price=price, side=self.close_order_side,
                                        position_action=PositionAction.CLOSE)
            self._close_order = TrackedOrder(order_id=order_id)
        self.close_type = close_type
        self._status = RunnableStatus.SHUTTING_DOWN

    def place_take_profit_limit_order(self):
        order_id = self.place_order(connector_name=self.config.connector_name, trading_pair=self.config.trading_pair,
                                    amount=self.amount_to_close, price=self.take_profit_price,
                                    order_type=self.config.triple_barrier_config.take_profit_order_type,
                                    position_action=PositionAction.CLOSE, side=self.close_order_side)
        self._take_profit_limit_order = TrackedOrder(order_id=order_id)

    def cancel_open_orders(self):
        for tracked in (self._open_order, self._take_profit_limit_order):
            if tracked is not None and tracked.order is not None and tracked.is_open:
                self._strategy.cancel(connector_name=self.config.connector_name, trading_pair=self.config.trading_pair,
                                      order_id=tracked.order_id)

    def early_stop(self, keep_position: bool = False):
        self._refresh()
        self.place_close_order_and_cancel_open_orders(
            CloseType.POSITION_HOLD if keep_position else CloseType.EARLY_STOP)

    # ---- the control loop ----
    async def control_task(self):
        self._refresh()
        if self.status == RunnableStatus.RUNNING:
            self.control_open_order()
            if self.status == RunnableStatus.RUNNING:
                self.control_barriers()
        elif self.status == RunnableStatus.SHUTTING_DOWN:
            self.control_shutdown()
        if self._current_retries > self._max_retries and self.status != RunnableStatus.TERMINATED:
            self.close_type = CloseType.FAILED
            self.stop()

    def control_open_order(self):
        if self._open_order is None:
            if self.is_expired:
                self.close_type = CloseType.EXPIRED
                self.stop()
            elif self._within_activation_bounds(self.config.entry_price, self.config.side):
                self.place_open_order()
        elif self.open_filled_amount == 0 and self._open_order.is_open:
            if self.is_expired:
                self.place_close_order_and_cancel_open_orders(CloseType.EXPIRED)
            elif not self._within_activation_bounds(self.config.entry_price, self.config.side):
                self.cancel_open_orders()

    def control_barriers(self):
        if not self._enough(self.amount_to_close):
            return
        barriers = self.config.triple_barrier_config
        net = self.net_pnl_pct
        if barriers.stop_loss and net <= -barriers.stop_loss:
            self.place_close_order_and_cancel_open_orders(CloseType.STOP_LOSS)
            return
        if barriers.trailing_stop:
            trail = barriers.trailing_stop
            if self._trailing_stop_trigger_pct is None:
                if net > trail.activation_price:
                    self._trailing_stop_trigger_pct = net - trail.trailing_delta
            elif net < self._trailing_stop_trigger_pct:
                self.place_close_order_and_cancel_open_orders(CloseType.TRAILING_STOP)
                return
            else:
                self._trailing_stop_trigger_pct = max(self._trailing_stop_trigger_pct, net - trail.trailing_delta)
        if barriers.take_profit:
            if barriers.take_profit_order_type.is_limit_type():
                if self._take_profit_limit_order is None:
                    if self._within_activation_bounds(self.take_profit_price, self.close_order_side):
                        self.place_take_profit_limit_order()
            elif net >= barriers.take_profit:
                self.place_close_order_and_cancel_open_orders(CloseType.TAKE_PROFIT)
                return
        if self.is_expired:
            self.place_close_order_and_cancel_open_orders(CloseType.TIME_LIMIT)

    def control_shutdown(self):
        opening = self._open_order is not None and (self._open_order.order is None or self._open_order.is_open)
        if opening:
            self.cancel_open_orders()
            return
        if self.close_type == CloseType.POSITION_HOLD:
            if self._open_order and self._open_order.order:
                self._held_position_orders.append(self._open_order.order.to_json())
            self.stop()
        elif not self._enough(self.amount_to_close):
            self.stop()
        elif self._close_order is None or (self._close_order.is_done and not self._close_order.is_filled):
            self.place_close_order_and_cancel_open_orders(self.close_type)

    # ---- order events ----
    def _tracked(self, order_id: str) -> Optional[TrackedOrder]:
        return next((o for o in (self._open_order, *self._closings()) if o is not None and o.order_id == order_id), None)

    def process_order_created_event(self, _, market, event):
        if self._tracked(event.order_id):
            self._refresh()

    def process_order_filled_event(self, _, market, event):
        if self._tracked(event.order_id):
            self._refresh()

    def process_order_completed_event(self, _, market, event):
        self._total_executed_amount_backup += event.base_asset_amount if self._tracked(event.order_id) else ZERO
        if self._take_profit_limit_order and event.order_id == self._take_profit_limit_order.order_id:
            self._refresh()
            self.close_type = CloseType.TAKE_PROFIT
            self._close_order = self._take_profit_limit_order
            self._take_profit_limit_order = None
            self._status = RunnableStatus.SHUTTING_DOWN

    def process_order_canceled_event(self, _, market, event):
        if self._open_order and event.order_id == self._open_order.order_id and self.open_filled_amount == 0:
            if self.status == RunnableStatus.RUNNING:
                self._open_order = None                  # outside the activation bounds: it is sent again later
        elif self._take_profit_limit_order and event.order_id == self._take_profit_limit_order.order_id \
                and self._take_profit_limit_order.executed_amount_base == 0:
            self._take_profit_limit_order = None

    def process_order_failed_event(self, _, market, event):
        tracked = self._tracked(event.order_id)
        if tracked is None:
            return
        self._failed_orders.append(tracked)
        self._current_retries += 1
        if tracked is self._open_order:
            self._open_order = None
        elif tracked is self._close_order:
            self._close_order = None
        else:
            self._take_profit_limit_order = None

    # ---- reports ----
    def get_custom_info(self) -> Dict:
        opened = self._open_order.last_update_timestamp if self._open_order else None
        return {"level_id": self.config.level_id, "open_order_last_update": opened, "current_position_average_price": self.entry_price,
                "side": self.config.side, "current_retries": self._current_retries, "max_retries": self._max_retries,
                "close_price": self.close_price, "held_position_orders": self._held_position_orders,
                "order_ids": [o.order_id for o in (self._open_order, *self._closings()) if o is not None]}

    def to_format_status(self, scale=1.0):
        return [f"| Trading Pair: {self.config.trading_pair} | Exchange: {self.config.connector_name} | "
                f"Side: {self.config.side} | Entry price: {self.entry_price:.6f} | Close price: {self.close_price:.6f} | "
                f"Amount: {self.config.amount:.4f} | Net PNL: {self.net_pnl_quote:.6f} | Close type: {self.close_type}"]
