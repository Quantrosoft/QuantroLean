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
"""TWAPExecutor: splits an amount into equal orders over a duration.

[TWAP-STEPS] One order every order_interval seconds, total_duration / order_interval + 1 of them. TAKER: market orders.
MAKER: limit orders limit_order_buffer away from the middle price; one that still waits after order_resubmission_time is
taken back and what is left of it sent again at the new price. The executor ends when every order is filled."""
import logging
from decimal import Decimal

from hummingbot.core.data_type.common import TradeType
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.many_orders import ManyOrdersExecutor
from hummingbot.strategy_v2.executors.twap_executor.data_types import TWAPExecutorConfig
from hummingbot.strategy_v2.models.executors import CloseType


class TWAPExecutor(ManyOrdersExecutor):
    _logger = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, strategy: ScriptStrategyBase, config: TWAPExecutorConfig, update_interval: float = 1.0,
                 max_retries: int = 15):
        super().__init__(strategy=strategy, connectors=[config.connector_name], config=config,
                         update_interval=update_interval)
        self.config = config
        self._prepare(max_retries)
        if self.config.order_amount_quote < self.trading_rules.min_order_size:
            self.close_execution_by(CloseType.FAILED)
        self._sent = 0                                           # slices sent for the first time
        self._waiting = {}                                       # order id -> (its time, its amount)
        self._filled = {}                                        # order id -> what of it is filled
        self._start_timestamp = self._strategy.current_timestamp

    def close_execution_by(self, close_type):
        self.close_type = close_type
        self.close_timestamp = self._strategy.current_timestamp
        self.stop()

    def _slice(self, amount: Decimal = None):
        price, c = self.mid_price, self.config
        if c.is_maker:
            price *= 1 - c.limit_order_buffer if c.side == TradeType.BUY else 1 + c.limit_order_buffer
        amount = amount or c.order_amount_quote / price
        order = self._send(True, amount, c.order_type, price)
        self._waiting[order.order_id] = (self._strategy.current_timestamp, amount)

    def _control(self):
        now, c = self._strategy.current_timestamp, self.config
        if self._sent < c.number_of_orders and now >= self._start_timestamp + self._sent * c.order_interval:
            self._sent += 1
            self._slice()
        for order_id, (sent, amount) in list(self._waiting.items()):
            tracked = self._opening.get(order_id)
            if tracked is None:                                  # filled, taken back or refused
                del self._waiting[order_id]
                rest = amount - self._filled.pop(order_id, Decimal("0"))
                if self._enough(rest) and rest > amount * Decimal("0.001"):
                    self._slice(rest)
            elif c.is_maker and c.order_resubmission_time and now - sent >= c.order_resubmission_time and tracked.order is not None:
                self._strategy.cancel(connector_name=c.connector_name, trading_pair=c.trading_pair, order_id=order_id)
        if self._sent >= c.number_of_orders and not self._waiting:
            self.close_execution_by(CloseType.COMPLETED)

    def _control_shutdown(self):
        """stopped early: the open orders are taken back, what is filled stays"""
        if self._opening:
            self._cancel()
        else:
            self.stop()

    def process_order_filled_event(self, _, market, event):
        if event.order_id in self._waiting:
            self._filled[event.order_id] = self._filled.get(event.order_id, Decimal("0")) + event.amount

    def get_custom_info(self):
        return {"side": self.config.side, "order_ids": self._order_ids, "orders_sent": self._sent,
                "current_retries": self._current_retries, "max_retries": self._max_retries}
