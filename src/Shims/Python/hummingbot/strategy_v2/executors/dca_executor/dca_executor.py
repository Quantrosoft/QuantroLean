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
"""DCAExecutor: builds a position in several orders at a list of prices and closes it at take profit, stop loss,
trailing stop or time limit. See trading_rules_note.py [HB-NO-TRADING-RULES] for how far it gets in a backtest."""
import logging
from decimal import Decimal
from typing import List, Optional

from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.dca_executor.data_types import DCAExecutorConfig, DCAMode
from hummingbot.strategy_v2.executors.executor_base import ExecutorBase
from hummingbot.strategy_v2.executors.trading_rules_note import not_modeled
from hummingbot.strategy_v2.models.executors import CloseType, TrackedOrder


class DCAExecutor(ExecutorBase):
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
        self._open_orders: List[TrackedOrder] = []
        self._close_orders: List[TrackedOrder] = []
        self._failed_orders: List[TrackedOrder] = []
        self._trailing_stop_trigger_pct: Optional[Decimal] = None
        self._current_retries = 0
        self._max_retries = max_retries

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

    async def control_task(self):
        await not_modeled(self)
