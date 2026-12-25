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
"""DCAExecutor: builds a position in levels - each level an amount at a price - and closes all of it at a take profit, stop
loss, trailing stop or time limit, measured on the result after fees relative to the value opened.

[DCA-STEPS] MAKER: each level is a limit order at its price, sent once the market is within the first activation bound of
it (at once without bounds). TAKER: a level is bought at the market once the price has reached it. The stop loss counts when
every level is filled; the other barriers as soon as anything is."""
import logging
from decimal import Decimal

from hummingbot.core.data_type.common import OrderType, TradeType
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.dca_executor.data_types import DCAExecutorConfig, DCAMode
from hummingbot.strategy_v2.executors.many_orders import ManyOrdersExecutor
from hummingbot.strategy_v2.models.executors import CloseType


class DCAExecutor(ManyOrdersExecutor):
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, strategy: ScriptStrategyBase, config: DCAExecutorConfig, update_interval: float = 1.0,
                 max_retries: int = 15):
        if len(config.amounts_quote) != len(config.prices):
            raise ValueError("Amounts and prices lists must have the same length")
        super().__init__(strategy=strategy, connectors=[config.connector_name], config=config,
                         update_interval=update_interval)
        self.config: DCAExecutorConfig = config
        if self.is_any_amount_lower_than_min_order_size():
            self.close_execution_by(CloseType.FAILED)
        self.n_levels = len(config.amounts_quote)
        if self.config.mode == DCAMode.TAKER and not self.config.activation_bounds:
            self.config.activation_bounds = [Decimal("0.0001"), Decimal("0.005")]
        self._prepare(max_retries)
        self._level = 0                                          # the next level to open

    def is_any_amount_lower_than_min_order_size(self):
        rules = self.connectors[self.config.connector_name].trading_rules[self.config.trading_pair]
        notional = any(amount < rules.min_notional_size for amount in self.config.amounts_quote)
        base = any(amount / price < rules.min_order_size
                   for amount, price in zip(self.config.amounts_quote, self.config.prices))
        return notional or base

    def close_execution_by(self, close_type):
        self.close_type = close_type
        self.close_timestamp = self._strategy.current_timestamp
        self.stop()

    @property
    def all_open_orders_executed(self) -> bool:
        return self._level >= self.n_levels and not self._opening

    def _reached(self, price) -> bool:
        """TAKER: the market is at the level or beyond it; MAKER: within the first bound of it"""
        market, bounds = self.mid_price, self.config.activation_bounds
        if self.config.mode == DCAMode.TAKER:
            return market <= price if self.config.side == TradeType.BUY else market >= price
        if not bounds:
            return True
        return price >= market * (1 - bounds[0]) if self.config.side == TradeType.BUY else price <= market * (1 + bounds[0])

    def _control(self):
        c = self.config
        expired = c.time_limit and self._strategy.current_timestamp >= c.timestamp + c.time_limit
        if self._level < self.n_levels and not expired and self._reached(c.prices[self._level]):
            price = c.prices[self._level]
            self._send(True, c.amounts_quote[self._level] / price,
                       OrderType.MARKET if c.mode == DCAMode.TAKER else OrderType.LIMIT, price)
            self._level += 1
        if self._enough(self.amount_to_close):
            net = self.net_pnl_pct
            if c.stop_loss and self.all_open_orders_executed and net <= -c.stop_loss:
                return self._finish(CloseType.STOP_LOSS)
            if self._trailed(c.trailing_stop):
                return self._finish(CloseType.TRAILING_STOP)
            if c.take_profit and net >= c.take_profit:
                return self._finish(CloseType.TAKE_PROFIT)
            if expired:
                return self._finish(CloseType.TIME_LIMIT)
        elif expired:
            return self._finish(CloseType.EXPIRED)

    def get_custom_info(self):
        return {"side": self.config.side, "level_id": self.config.level_id, "order_ids": self._order_ids,
                "current_position_average_price": self.current_position_average_price,
                "current_retries": self._current_retries, "max_retries": self._max_retries,
                "all_open_orders_executed": self.all_open_orders_executed}
