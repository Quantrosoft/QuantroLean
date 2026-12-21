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
"""ExecutorOrchestrator: creates, stops and stores the executors of a V2 strategy per controller, keeps the
positions that executors leave behind (PositionHold) and reports performance per controller."""
import asyncio
import logging
import uuid
from collections import deque
from decimal import Decimal
from typing import TYPE_CHECKING, Dict, List, Optional

from hummingbot.connector.markets_recorder import MarketsRecorder
from hummingbot.core.data_type.common import PositionAction, PositionMode, PriceType, TradeType
from hummingbot.model.position import Position
from hummingbot.strategy_v2.executors.arbitrage_executor.arbitrage_executor import ArbitrageExecutor
from hummingbot.strategy_v2.executors.data_types import PositionSummary
from hummingbot.strategy_v2.executors.dca_executor.dca_executor import DCAExecutor
from hummingbot.strategy_v2.executors.grid_executor.grid_executor import GridExecutor
from hummingbot.strategy_v2.executors.order_executor.order_executor import OrderExecutor
from hummingbot.strategy_v2.executors.position_executor.position_executor import PositionExecutor
from hummingbot.strategy_v2.executors.twap_executor.twap_executor import TWAPExecutor
from hummingbot.strategy_v2.executors.xemm_executor.xemm_executor import XEMMExecutor
from hummingbot.strategy_v2.models.executor_actions import (
    CreateExecutorAction,
    ExecutorAction,
    StopExecutorAction,
    StoreExecutorAction,
)
from hummingbot.strategy_v2.models.executors import CloseType
from hummingbot.strategy_v2.models.executors_info import ExecutorInfo, PerformanceReport

if TYPE_CHECKING:
    from hummingbot.strategy.strategy_v2_base import StrategyV2Base

ZERO = Decimal("0")


class PositionHold:
    """the net position the done executors of one controller left on a connector and pair"""

    def __init__(self, connector_name: str, trading_pair: str, side: TradeType):
        self.connector_name = connector_name
        self.trading_pair = trading_pair
        self.side = side
        self.order_ids = set()
        self.volume_traded_quote = ZERO
        self.cum_fees_quote = ZERO
        self.buy_amount_base = ZERO
        self.buy_amount_quote = ZERO
        self.sell_amount_base = ZERO
        self.sell_amount_quote = ZERO

    def add_orders_from_executor(self, executor: ExecutorInfo):
        orders = executor.custom_info.get("held_position_orders") or []
        for order in orders:
            order_id = order.get("client_order_id")
            if order_id in self.order_ids:
                continue
            self.order_ids.add(order_id)
            base = Decimal(str(order.get("executed_amount_base", 0)))
            quote = Decimal(str(order.get("executed_amount_quote", 0)))
            self.volume_traded_quote += quote
            if order.get("trade_type") == "BUY":
                self.buy_amount_base += base
                self.buy_amount_quote += quote
            else:
                self.sell_amount_base += base
                self.sell_amount_quote += quote
            self.cum_fees_quote += Decimal(str(order.get("cumulative_fee_paid_quote", 0)))

    def get_position_summary(self, mid_price: Decimal):
        if self.buy_amount_quote.is_nan() and self.buy_amount_base > 0:
            self.buy_amount_quote = self.buy_amount_base * mid_price
        if self.sell_amount_quote.is_nan() and self.sell_amount_base > 0:
            self.sell_amount_quote = self.sell_amount_base * mid_price
        buy_be = self.buy_amount_quote / self.buy_amount_base if self.buy_amount_base > 0 else ZERO
        sell_be = self.sell_amount_quote / self.sell_amount_base if self.sell_amount_base > 0 else ZERO
        matched = min(self.buy_amount_base, self.sell_amount_base)
        realized = (sell_be - buy_be) * matched if matched > 0 else ZERO
        net = self.buy_amount_base - self.sell_amount_base
        is_long = net >= 0
        unrealized = ZERO
        breakeven = ZERO
        if net != 0:
            if is_long:
                remaining = net
                breakeven = (self.buy_amount_quote - matched * buy_be) / remaining
                unrealized = (mid_price - breakeven) * remaining
            else:
                remaining = abs(net)
                breakeven = (self.sell_amount_quote - matched * sell_be) / remaining
                unrealized = (breakeven - mid_price) * remaining
        return PositionSummary(connector_name=self.connector_name, trading_pair=self.trading_pair,
                               volume_traded_quote=self.volume_traded_quote, amount=abs(net),
                               side=TradeType.BUY if is_long else TradeType.SELL, breakeven_price=breakeven,
                               unrealized_pnl_quote=unrealized, realized_pnl_quote=realized,
                               cum_fees_quote=self.cum_fees_quote)


class ExecutorOrchestrator:
    _logger = None
    _executor_mapping = {
        "position_executor": PositionExecutor,
        "grid_executor": GridExecutor,
        "dca_executor": DCAExecutor,
        "arbitrage_executor": ArbitrageExecutor,
        "twap_executor": TWAPExecutor,
        "xemm_executor": XEMMExecutor,
        "order_executor": OrderExecutor,
    }

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    def __init__(self, strategy: "StrategyV2Base", executors_update_interval: float = 1.0,
                 executors_max_retries: int = 10, initial_positions_by_controller: Optional[dict] = None):
        self.strategy = strategy
        self.executors_update_interval = executors_update_interval
        self.executors_max_retries = executors_max_retries
        self.active_executors = {}
        self.positions_held = {}
        self.executors_ids_position_held = deque(maxlen=50)
        self.cached_performance = {}
        self.initial_positions_by_controller = initial_positions_by_controller or {}
        self._initialize_cached_performance()

    def _add_controller(self, controller_id: str):
        self.cached_performance[controller_id] = PerformanceReport()
        self.active_executors[controller_id] = []
        self.positions_held[controller_id] = []

    def _in_markets(self, connector_name: str, trading_pair: str) -> bool:
        return (connector_name in self.strategy.markets
                and trading_pair in self.strategy.markets.get(connector_name, set()))

    def _initialize_cached_performance(self):
        for controller_id in self.strategy.controllers.keys():
            if controller_id not in self.cached_performance:
                self._add_controller(controller_id)
        for executor in MarketsRecorder.get_instance().get_all_executors():
            if executor.controller_id in self.strategy.controllers:
                self._update_cached_performance(executor.controller_id, executor)
        self._create_initial_positions()
        for position in MarketsRecorder.get_instance().get_all_positions():
            cid = position.controller_id
            if cid in self.initial_positions_by_controller or cid not in self.strategy.controllers:
                continue
            if not self._in_markets(position.connector_name, position.trading_pair):
                self.logger().warning(f"Skipping position for {position.connector_name}.{position.trading_pair} - "
                                      f"not available in current strategy markets")
                continue
            self._load_position_from_db(cid, position)

    def _update_cached_performance(self, controller_id: str, executor_info: ExecutorInfo):
        report = self.cached_performance[controller_id]
        report.realized_pnl_quote += executor_info.net_pnl_quote
        report.volume_traded += executor_info.filled_amount_quote
        if executor_info.close_type:
            report.close_type_counts[executor_info.close_type] = \
                report.close_type_counts.get(executor_info.close_type, 0) + 1

    def _load_position_from_db(self, controller_id: str, db_position: Position):
        side = TradeType.BUY if db_position.side == "BUY" else TradeType.SELL
        hold = PositionHold(db_position.connector_name, db_position.trading_pair, side)
        hold.volume_traded_quote = db_position.volume_traded_quote
        hold.cum_fees_quote = db_position.cum_fees_quote
        if db_position.side == "BUY":
            hold.buy_amount_base = db_position.amount
            hold.buy_amount_quote = db_position.amount * db_position.breakeven_price
        else:
            hold.sell_amount_base = db_position.amount
            hold.sell_amount_quote = db_position.amount * db_position.breakeven_price
        self.positions_held[controller_id].append(hold)

    def _create_initial_positions(self):
        for controller_id, initial_positions in self.initial_positions_by_controller.items():
            if controller_id not in self.cached_performance:
                self._add_controller(controller_id)
            for cfg in initial_positions:
                hold = PositionHold(cfg.connector_name, cfg.trading_pair, cfg.side)
                if cfg.side == TradeType.BUY:
                    hold.buy_amount_base = cfg.amount
                    hold.buy_amount_quote = Decimal("NaN")
                else:
                    hold.sell_amount_base = cfg.amount
                    hold.sell_amount_quote = Decimal("NaN")
                self.positions_held[controller_id].append(hold)
                self.logger().info(f"Created initial position for controller {controller_id}: {cfg.amount} "
                                   f"{cfg.side.name} {cfg.trading_pair} on {cfg.connector_name}")

    async def stop(self, max_executors_close_attempts: int = 3):
        for executors in self.active_executors.values():
            for executor in executors:
                if not executor.is_closed:
                    executor.early_stop()
        for _ in range(max_executors_close_attempts):
            if all(e.executor_info.is_done for executors in self.active_executors.values() for e in executors):
                continue
            await asyncio.sleep(2.0)
        self.store_all_positions()
        self.active_executors.clear()

    def store_all_positions(self):
        recorder = MarketsRecorder.get_instance()
        for controller_id, positions in self.positions_held.items():
            for position in positions:
                if not self._in_markets(position.connector_name, position.trading_pair):
                    self.logger().warning(f"Skipping position storage for {position.connector_name}."
                                          f"{position.trading_pair} - not available in current strategy markets")
                    continue
                mid = self.strategy.market_data_provider.get_price_by_type(
                    position.connector_name, position.trading_pair, PriceType.MidPrice)
                s = position.get_position_summary(mid)
                recorder.update_or_store_position(Position(
                    id=str(uuid.uuid4()), controller_id=controller_id, connector_name=s.connector_name,
                    trading_pair=s.trading_pair, side=s.side.name,
                    timestamp=int(self.strategy.current_timestamp * 1e3), volume_traded_quote=s.volume_traded_quote,
                    amount=s.amount, breakeven_price=s.breakeven_price, unrealized_pnl_quote=s.unrealized_pnl_quote,
                    cum_fees_quote=s.cum_fees_quote))
        self.positions_held.clear()

    def store_all_executors(self):
        for executors in self.active_executors.values():
            for executor in executors:
                MarketsRecorder.get_instance().store_or_update_executor(executor)
        self.active_executors = {}

    def execute_action(self, action: ExecutorAction):
        if action.controller_id not in self.cached_performance:
            self._add_controller(action.controller_id)
        if isinstance(action, CreateExecutorAction):
            self.create_executor(action)
        elif isinstance(action, StopExecutorAction):
            self.stop_executor(action)
        elif isinstance(action, StoreExecutorAction):
            self.store_executor(action)

    def execute_actions(self, actions: List[ExecutorAction]):
        for action in actions:
            self.execute_action(action)

    def create_executor(self, action: CreateExecutorAction):
        controller_id = action.controller_id
        config = action.executor_config
        config.controller_id = controller_id
        executor_class = self._executor_mapping.get(config.type)
        if executor_class is None:
            raise ValueError("Unsupported executor config type")
        executor = executor_class(strategy=self.strategy, config=config,
                                  update_interval=self.executors_update_interval,
                                  max_retries=self.executors_max_retries)
        executor.start()
        self.active_executors[controller_id].append(executor)
        self.logger().debug(f"Created {type(executor).__name__} for controller {controller_id}")

    def _find(self, controller_id: str, executor_id: str):
        return next((e for e in self.active_executors[controller_id] if e.config.id == executor_id), None)

    def stop_executor(self, action: StopExecutorAction):
        executor = self._find(action.controller_id, action.executor_id)
        if not executor:
            self.logger().error(f"Executor ID {action.executor_id} not found for controller {action.controller_id}.")
            return
        executor.early_stop(action.keep_position)

    def _update_positions_from_done_executors(self):
        for controller_id, executors in self.active_executors.items():
            done = [e for e in executors
                    if (e.executor_info.is_done and e.executor_info.close_type == CloseType.POSITION_HOLD
                        and e.executor_info.config.id not in self.executors_ids_position_held)]
            if not done:
                continue
            positions = self.positions_held.get(controller_id, [])
            for executor in done:
                info = executor.executor_info
                self.executors_ids_position_held.append(info.config.id)
                side = self._determine_position_side(info)
                existing = self._find_existing_position(positions, info, side)
                if existing:
                    existing.add_orders_from_executor(info)
                else:
                    hold = PositionHold(info.connector_name, info.trading_pair, side if side else info.config.side)
                    hold.add_orders_from_executor(info)
                    positions.append(hold)

    def _determine_position_side(self, executor_info: ExecutorInfo) -> Optional[TradeType]:
        if "_perpetual" not in executor_info.connector_name:
            return None
        market = self.strategy.connectors.get(executor_info.connector_name)
        if not market or not hasattr(market, 'position_mode'):
            return None
        side = executor_info.config.side
        if hasattr(executor_info.config, "position_action") and market.position_mode == PositionMode.HEDGE:
            opposite = TradeType.BUY if side == TradeType.SELL else TradeType.SELL
            return opposite if executor_info.config.position_action == PositionAction.CLOSE else side
        return side

    def _find_existing_position(self, positions: List[PositionHold], executor_info: ExecutorInfo,
                                position_side: Optional[TradeType]) -> Optional[PositionHold]:
        for position in positions:
            if (position.trading_pair == executor_info.trading_pair
                    and position.connector_name == executor_info.connector_name):
                if position_side is None or position.side == position_side:
                    return position
        return None

    def store_executor(self, action: StoreExecutorAction):
        controller_id, executor_id = action.controller_id, action.executor_id
        executor = self._find(controller_id, executor_id)
        if not executor:
            self.logger().error(f"Executor ID {executor_id} not found for controller {controller_id}.")
            return
        if executor.is_active:
            self.logger().error(f"Executor ID {executor_id} is still active.")
            return
        try:
            MarketsRecorder.get_instance().store_or_update_executor(executor)
            self._update_cached_performance(controller_id, executor.executor_info)
        except Exception as e:
            self.logger().error(f"Error storing executor id {executor_id}: {str(e)}.")
            self.logger().error(f"Executor info: {executor.executor_info} | Config: {executor.config}")
        self.active_executors[controller_id].remove(executor)

    def get_executors_report(self) -> Dict[str, List[ExecutorInfo]]:
        return {cid: [e.executor_info for e in executors if e] for cid, executors in self.active_executors.items()}

    def get_positions_report(self) -> Dict[str, List[PositionSummary]]:
        report = {}
        for controller_id, positions in self.positions_held.items():
            summaries = []
            for position in positions:
                mid = self.strategy.market_data_provider.get_price_by_type(
                    position.connector_name, position.trading_pair, PriceType.MidPrice)
                summaries.append(position.get_position_summary(mid))
            report[controller_id] = summaries
        return report

    def get_all_reports(self) -> Dict[str, Dict]:
        self._update_positions_from_done_executors()
        executors = self.get_executors_report()
        positions = self.get_positions_report()
        ids = set(list(self.active_executors.keys()) + list(self.positions_held.keys())
                  + list(self.cached_performance.keys()))
        return {cid: {"executors": executors.get(cid, []), "positions": positions.get(cid, []),
                      "performance": self.generate_performance_report(cid)} for cid in ids}

    def generate_performance_report(self, controller_id: str) -> PerformanceReport:
        report = PerformanceReport()
        cached = self.cached_performance.get(controller_id, PerformanceReport())
        report.realized_pnl_quote = cached.realized_pnl_quote
        report.volume_traded = cached.volume_traded
        report.close_type_counts = cached.close_type_counts.copy() if cached.close_type_counts else {}
        for executor in self.active_executors.get(controller_id, []):
            info = executor.executor_info
            if not info.is_done:
                report.unrealized_pnl_quote += info.net_pnl_quote
            else:
                report.realized_pnl_quote += info.net_pnl_quote
                if info.close_type:
                    report.close_type_counts[info.close_type] = report.close_type_counts.get(info.close_type, 0) + 1
            report.volume_traded += info.filled_amount_quote
        summaries = []
        for position in self.positions_held.get(controller_id, []):
            if not self._in_markets(position.connector_name, position.trading_pair):
                self.logger().warning(f"Skipping position in performance report for {position.connector_name}."
                                      f"{position.trading_pair} - not available in current strategy markets")
                continue
            mid = self.strategy.market_data_provider.get_price_by_type(
                position.connector_name, position.trading_pair, PriceType.MidPrice)
            s = position.get_position_summary(mid if not mid.is_nan() else ZERO)
            report.realized_pnl_quote += s.realized_pnl_quote - s.cum_fees_quote
            report.volume_traded += s.volume_traded_quote
            report.unrealized_pnl_quote += s.unrealized_pnl_quote
            summaries.append(s)
        report.positions_summary = summaries
        report.global_pnl_quote = report.unrealized_pnl_quote + report.realized_pnl_quote
        volume = report.volume_traded
        report.global_pnl_pct = (report.global_pnl_quote / volume) * 100 if volume != 0 else Decimal(0)
        report.unrealized_pnl_pct = (report.unrealized_pnl_quote / volume) * 100 if volume != 0 else Decimal(0)
        report.realized_pnl_pct = (report.realized_pnl_quote / volume) * 100 if volume != 0 else Decimal(0)
        return report
