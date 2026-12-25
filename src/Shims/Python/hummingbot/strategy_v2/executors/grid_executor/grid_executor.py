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
"""GridExecutor: buys (or sells) at evenly spaced levels between two prices and closes each level its take profit further on.

[GRID-STEPS] The range from start_price to end_price holds as many levels as its width allows at the smallest spread between
orders and as the amount allows at the smallest order; each gets the same share of the amount. While the grid runs, the free
levels nearest to the market get opening limit orders, at most max_open_orders at a time and max_orders_per_batch every
order_frequency seconds; a level the market has already passed is opened just beside the best price (safe_extra_spread). A
filled level gets its closing limit order, a closed one is free again. The grid ends when the market passes end_price
(take profit) or limit_price (stop loss), at the time limit, at the stop loss or the trailing stop of the whole position."""
import logging
from decimal import Decimal
from typing import List

from hummingbot.core.data_type.common import OrderType, PriceType, TradeType
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.many_orders import ManyOrdersExecutor
from hummingbot.strategy_v2.models.executors import CloseType
from hummingbot.strategy_v2.executors.grid_executor.data_types import GridExecutorConfig, GridLevel, GridLevelStates


class GridExecutor(ManyOrdersExecutor):
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, strategy: ScriptStrategyBase, config: GridExecutorConfig,
                 update_interval: float = 1.0, max_retries: int = 10):
        self.config: GridExecutorConfig = config
        if config.triple_barrier_config.time_limit_order_type != OrderType.MARKET or \
                config.triple_barrier_config.stop_loss_order_type != OrderType.MARKET:
            error = "Only market orders are supported for time_limit and stop_loss"
            self.logger().error(error)
            raise ValueError(error)
        super().__init__(strategy=strategy, config=config, connectors=[config.connector_name],
                         update_interval=update_interval)
        self.open_order_price_type = PriceType.BestBid if config.side == TradeType.BUY else PriceType.BestAsk
        self.close_order_price_type = PriceType.BestAsk if config.side == TradeType.BUY else PriceType.BestBid
        self.close_order_side = TradeType.BUY if config.side == TradeType.SELL else TradeType.SELL
        self._prepare(max_retries)
        self.grid_levels = self._make_levels()
        self._last_batch = 0.0

    def _make_levels(self) -> List[GridLevel]:
        c = self.config
        width = c.end_price / c.start_price - 1
        smallest = max(c.min_order_amount_quote, self.trading_rules.min_notional_size)
        n = max(1, min(int(width / c.min_spread_between_orders), int(c.total_amount_quote / smallest)))
        step = (c.end_price - c.start_price) / max(1, n - 1) if n > 1 else Decimal("0")
        barriers = c.triple_barrier_config
        profit = barriers.take_profit or c.min_spread_between_orders
        if c.coerce_tp_to_step and n > 1:
            profit = max(profit, step / c.start_price)
        return [GridLevel(id=f"L{i}", price=c.start_price + step * i if n > 1 else (c.start_price + c.end_price) / 2,
                          amount_quote=c.total_amount_quote / n, take_profit=profit, side=c.side,
                          open_order_type=barriers.open_order_type, take_profit_order_type=barriers.take_profit_order_type)
                for i in range(n)]

    def _control(self):
        c, now, up = self.config, self._strategy.current_timestamp, self.config.side == TradeType.BUY
        for level in self.grid_levels:
            level.update_state()
            if level.state == GridLevelStates.COMPLETE:
                level.reset_level()
            elif level.active_open_order and level.active_open_order.is_done and not level.active_open_order.is_filled:
                level.reset_open_order()                         # cancelled or refused: the level is free again
            elif level.active_close_order and level.active_close_order.is_done and not level.active_close_order.is_filled:
                level.reset_close_order()
        market = self.mid_price
        barriers = c.triple_barrier_config
        if (market >= c.end_price) if up else (market <= c.start_price):
            return self._finish(CloseType.POSITION_HOLD if c.keep_position else CloseType.TAKE_PROFIT)
        if (market <= c.limit_price) if up else (market >= c.limit_price):
            return self._finish(CloseType.POSITION_HOLD if c.keep_position else CloseType.STOP_LOSS)
        if barriers.time_limit and now >= c.timestamp + barriers.time_limit:
            return self._finish(CloseType.TIME_LIMIT)
        if self._enough(self.amount_to_close):
            if barriers.stop_loss and self.net_pnl_pct <= -barriers.stop_loss:
                return self._finish(CloseType.STOP_LOSS)
            if self._trailed(barriers.trailing_stop):
                return self._finish(CloseType.TRAILING_STOP)
        best_open = self.get_price(c.connector_name, c.trading_pair, self.open_order_price_type)
        best_close = self.get_price(c.connector_name, c.trading_pair, self.close_order_price_type)
        side = 1 if up else -1
        for level in self.grid_levels:
            if level.state == GridLevelStates.OPEN_ORDER_FILLED:
                price = level.price * (1 + side * level.take_profit)
                beside = best_close * (1 + side * c.safe_extra_spread)
                price = max(price, beside) if up else min(price, beside)
                level.active_close_order = self._send(False, level.active_open_order.executed_amount_base,
                                                      level.take_profit_order_type, price)
        if now - self._last_batch < c.order_frequency:
            return
        waiting = sum(level.state == GridLevelStates.OPEN_ORDER_PLACED for level in self.grid_levels)
        room = min(c.max_open_orders - waiting, c.max_orders_per_batch or c.max_open_orders)
        free = [level for level in self.grid_levels if level.state == GridLevelStates.NOT_ACTIVE]
        if c.activation_bounds:
            free = [x for x in free if (x.price >= market * (1 - c.activation_bounds) if up
                                        else x.price <= market * (1 + c.activation_bounds))]
        for level in sorted(free, key=lambda x: abs(x.price - market))[:max(0, room)]:
            beside = best_open * (1 - side * c.safe_extra_spread)
            price = min(level.price, beside) if up else max(level.price, beside)
            level.active_open_order = self._send(True, level.amount_quote / price, level.open_order_type, price)
            self._last_batch = now

    def process_order_failed_event(self, _, market, event):
        super().process_order_failed_event(_, market, event)
        for level in self.grid_levels:
            if level.active_open_order and level.active_open_order.order_id == event.order_id:
                level.reset_open_order()
            elif level.active_close_order and level.active_close_order.order_id == event.order_id:
                level.reset_close_order()

    def get_custom_info(self):
        count = {}
        for level in self.grid_levels:
            count.setdefault(level.state.name, []).append(level.id)
        return {"side": self.config.side, "level_id": self.config.level_id, "levels_by_state": count,
                "held_position_orders": self._held_position_orders, "order_ids": self._order_ids,
                "current_retries": self._current_retries, "max_retries": self._max_retries}
