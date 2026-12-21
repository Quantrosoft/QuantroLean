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
"""StrategyV2Base: a script strategy that runs controllers and executors. Controllers come from YAML config files,
an ExecutorOrchestrator creates, stops and stores executors and reports per controller; the strategy's own
create/stop proposals act each tick once the market data provider is ready."""
import asyncio
import importlib
import inspect
import os
from decimal import Decimal
from typing import Callable, Dict, List, Optional, Set

import pandas as pd
import yaml
from pydantic import Field, field_validator

from hummingbot.client import settings
from hummingbot.client.config.config_data_types import BaseClientModel
from hummingbot.client.ui.interface_utils import format_df_for_printout
from hummingbot.connector.connector_base import ConnectorBase
from hummingbot.connector.markets_recorder import MarketsRecorder
from hummingbot.core.clock import Clock
from hummingbot.core.data_type.common import MarketDict, PositionMode
from hummingbot.data_feed.candles_feed.data_types import CandlesConfig
from hummingbot.data_feed.market_data_provider import MarketDataProvider
from hummingbot.exceptions import InvalidController
from hummingbot.remote_iface.mqtt import ETopicPublisher
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.controllers.controller_base import ControllerBase, ControllerConfigBase
from hummingbot.strategy_v2.controllers.directional_trading_controller_base import (
    DirectionalTradingControllerConfigBase,
)
from hummingbot.strategy_v2.controllers.market_making_controller_base import MarketMakingControllerConfigBase
from hummingbot.strategy_v2.executors.data_types import PositionSummary
from hummingbot.strategy_v2.executors.executor_orchestrator import ExecutorOrchestrator
from hummingbot.strategy_v2.models.base import RunnableStatus
from hummingbot.strategy_v2.models.executor_actions import (
    CreateExecutorAction,
    ExecutorAction,
    StopExecutorAction,
    StoreExecutorAction,
)
from hummingbot.strategy_v2.models.executors_info import ExecutorInfo


class StrategyV2ConfigBase(BaseClientModel):
    markets: MarketDict = Field(default=..., json_schema_extra={
        "prompt": "Enter markets in format 'exchange1.tp1,tp2:exchange2.tp1,tp2':", "prompt_on_new": True})
    candles_config: List[CandlesConfig] = Field(default=..., json_schema_extra={
        "prompt": "Enter candle configs in format "
                  "'exchange1.tp1.interval1.max_records:exchange2.tp2.interval2.max_records':",
        "prompt_on_new": True})
    controllers_config: List[str] = Field(default=[], json_schema_extra={
        "prompt": "Enter controller configurations (comma-separated file paths), leave it empty if none: ",
        "prompt_on_new": True})

    @field_validator("controllers_config", mode="before")
    @classmethod
    def parse_controllers_config(cls, v):
        if isinstance(v, str):
            if v == "":
                return []
            return [item.strip() for item in v.split(",") if item.strip()]
        if v is None:
            return []
        return v

    def load_controller_configs(self):
        loaded = []
        for config_path in self.controllers_config:
            with open(os.path.join(settings.CONTROLLERS_CONF_DIR_PATH, config_path), "r") as file:
                data = yaml.safe_load(file)
            controller_type = data.get("controller_type")
            controller_name = data.get("controller_name")
            if not controller_type or not controller_name:
                raise ValueError(f"Missing controller_type or controller_name in {config_path}")
            module = importlib.import_module(f"{settings.CONTROLLERS_MODULE}.{controller_type}.{controller_name}")
            bases = [ControllerConfigBase, MarketMakingControllerConfigBase, DirectionalTradingControllerConfigBase]
            config_class = next((member for _, member in inspect.getmembers(module)
                                 if inspect.isclass(member) and member not in bases
                                 and issubclass(member, ControllerConfigBase)), None)
            if not config_class:
                raise InvalidController(f"No configuration class found in the module {controller_name}.")
            loaded.append(config_class(**data))
        return loaded

    @field_validator("markets", mode="before")
    @classmethod
    def parse_markets(cls, v) -> Dict[str, Set[str]]:
        if isinstance(v, str):
            return cls.parse_markets_str(v)
        if isinstance(v, dict):
            return v
        raise ValueError("Invalid type for markets. Expected str or Dict[str, Set[str]]")

    @staticmethod
    def parse_markets_str(v: str) -> Dict[str, Set[str]]:
        markets = {}
        if v.strip():
            for exchange in v.split(":"):
                parts = exchange.split(".")
                if len(parts) != 2 or not parts[1]:
                    raise ValueError(f"Invalid market format in segment '{exchange}'. "
                                     "Expected format: 'exchange.tp1,tp2'")
                name, pairs = parts
                markets[name] = set(pairs.split(","))
        return markets

    @field_validator("candles_config", mode="before")
    @classmethod
    def parse_candles_config(cls, v) -> List[CandlesConfig]:
        if isinstance(v, str):
            return cls.parse_candles_config_str(v)
        if isinstance(v, list):
            return v
        raise ValueError("Invalid type for candles_config. Expected str or List[CandlesConfig]")

    @staticmethod
    def parse_candles_config_str(v: str) -> List[CandlesConfig]:
        configs = []
        if v.strip():
            for entry in v.split(":"):
                parts = entry.split(".")
                if len(parts) != 4:
                    raise ValueError(f"Invalid candles config format in segment '{entry}'. "
                                     "Expected format: 'exchange.tradingpair.interval.maxrecords'")
                connector, trading_pair, interval, max_records_text = parts
                try:
                    max_records = int(max_records_text)
                except ValueError:
                    raise ValueError(f"Invalid max_records value '{max_records_text}' in segment '{entry}'. "
                                     "max_records should be an integer.")
                configs.append(CandlesConfig(connector=connector, trading_pair=trading_pair, interval=interval,
                                             max_records=max_records))
        return configs


class StrategyV2Base(ScriptStrategyBase):
    markets: Dict[str, Set[str]]
    _last_config_update_ts: float = 0
    closed_executors_buffer: int = 100
    max_executors_close_attempts: int = 10
    config_update_interval: int = 10

    @classmethod
    def init_markets(cls, config: StrategyV2ConfigBase):
        markets = MarketDict(config.markets)
        for controller_config in config.load_controller_configs():
            markets = controller_config.update_markets(markets)
        cls.markets = markets

    def __init__(self, connectors: Dict[str, ConnectorBase], config: Optional[StrategyV2ConfigBase] = None):
        super().__init__(connectors, config)
        self.config = config
        self.controllers: Dict[str, ControllerBase] = {}
        self.controller_reports: Dict[str, Dict] = {}
        self.market_data_provider = MarketDataProvider(connectors)
        self.market_data_provider.initialize_candles_feed_list(config.candles_config)
        self.actions_queue = asyncio.Queue()
        self.listen_to_executor_actions_task: asyncio.Task = asyncio.create_task(self.listen_to_executor_actions())
        self.initialize_controllers()
        self._is_stop_triggered = False
        self.executor_orchestrator = ExecutorOrchestrator(
            strategy=self, initial_positions_by_controller=self._collect_initial_positions())
        self.mqtt_enabled = False
        self._pub: Optional[ETopicPublisher] = None

    def start(self, clock: Clock, timestamp: float) -> None:
        self._last_timestamp = timestamp
        self.apply_initial_setting()
        from hummingbot.client.hummingbot_application import HummingbotApplication
        if HummingbotApplication.main_application()._mqtt is not None:
            self.mqtt_enabled = True
            self._pub = ETopicPublisher("performance", use_bot_prefix=True)
        for controller in self.controllers.values():
            controller.start()

    def apply_initial_setting(self):
        pass

    def _collect_initial_positions(self) -> Dict[str, List]:
        if not self.config:
            return {}
        result = {}
        try:
            for controller_config in self.config.load_controller_configs():
                if hasattr(controller_config, "initial_positions") and controller_config.initial_positions:
                    result[controller_config.id] = controller_config.initial_positions
        except Exception as e:
            self.logger().error(f"Error collecting initial positions: {e}", exc_info=True)
        return result

    def initialize_controllers(self):
        for controller_config in self.config.load_controller_configs():
            self.add_controller(controller_config)
            MarketsRecorder.get_instance().store_controller_config(controller_config)

    def add_controller(self, config: ControllerConfigBase):
        try:
            controller = config.get_controller_class()(config, self.market_data_provider, self.actions_queue)
            self.controllers[config.id] = controller
        except Exception as e:
            self.logger().error(f"Error adding controller: {e}", exc_info=True)

    def update_controllers_configs(self):
        if self._last_config_update_ts + self.config_update_interval < self.current_timestamp:
            self._last_config_update_ts = self.current_timestamp
            for controller_config in self.config.load_controller_configs():
                if controller_config.id in self.controllers:
                    self.controllers[controller_config.id].update_config(controller_config)
                else:
                    self.add_controller(controller_config)

    async def listen_to_executor_actions(self):
        while True:
            try:
                actions = await self.actions_queue.get()
                self.executor_orchestrator.execute_actions(actions)
                self.update_executors_info()
                controller_id = actions[0].controller_id
                controller = self.controllers.get(controller_id)
                controller.executors_info = self.get_executors_by_controller(controller_id)
                controller.executors_update_event.set()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.logger().error(f"Error executing action: {e}", exc_info=True)

    def update_executors_info(self):
        try:
            self.controller_reports = self.executor_orchestrator.get_all_reports()
            for controller_id, controller in self.controllers.items():
                report = self.controller_reports.get(controller_id, {})
                controller.executors_info = report.get("executors", [])
                controller.positions_held = report.get("positions", [])
                controller.performance_report = report.get("performance", [])
                controller.executors_update_event.set()
        except Exception as e:
            self.logger().error(f"Error updating controller reports: {e}", exc_info=True)

    @staticmethod
    def is_perpetual(connector: str) -> bool:
        return "perpetual" in connector

    async def on_stop(self):
        self._is_stop_triggered = True
        self.listen_to_executor_actions_task.cancel()
        await self.executor_orchestrator.stop(self.max_executors_close_attempts)
        for controller in self.controllers.values():
            controller.stop()
        self.market_data_provider.stop()
        self.executor_orchestrator.store_all_executors()
        if self.mqtt_enabled:
            self._pub({controller_id: {} for controller_id in self.controllers.keys()})
            self._pub = None

    def on_tick(self):
        self.update_executors_info()
        self.update_controllers_configs()
        if self.market_data_provider.ready and not self._is_stop_triggered:
            for action in self.determine_executor_actions():
                self.executor_orchestrator.execute_action(action)

    def determine_executor_actions(self) -> List[ExecutorAction]:
        actions = []
        actions.extend(self.create_actions_proposal())
        actions.extend(self.stop_actions_proposal())
        actions.extend(self.store_actions_proposal())
        return actions

    def create_actions_proposal(self) -> List[CreateExecutorAction]:
        raise NotImplementedError

    def stop_actions_proposal(self) -> List[StopExecutorAction]:
        raise NotImplementedError

    def store_actions_proposal(self) -> List[StoreExecutorAction]:
        done = self.filter_executors(executors=self.get_all_executors(), filter_func=lambda x: x.is_done)
        newest_first = sorted(done, key=lambda x: x.timestamp, reverse=True)
        if len(newest_first) > self.closed_executors_buffer:
            return [StoreExecutorAction(executor_id=e.id, controller_id=e.controller_id)
                    for e in newest_first[self.closed_executors_buffer:]]
        return []

    def get_executors_by_controller(self, controller_id: str) -> List[ExecutorInfo]:
        return self.controller_reports.get(controller_id, {}).get("executors", [])

    def get_all_executors(self) -> List[ExecutorInfo]:
        return [e for report in self.controller_reports.values() for e in report.get("executors", [])]

    def get_positions_by_controller(self, controller_id: str) -> List[PositionSummary]:
        return self.controller_reports.get(controller_id, {}).get("positions", [])

    def get_performance_report(self, controller_id: str):
        return self.controller_reports.get(controller_id, {}).get("performance")

    def set_leverage(self, connector: str, trading_pair: str, leverage: int):
        self.connectors[connector].set_leverage(trading_pair, leverage)

    def set_position_mode(self, connector: str, position_mode: PositionMode):
        self.connectors[connector].set_position_mode(position_mode)

    @staticmethod
    def filter_executors(executors: List[ExecutorInfo],
                         filter_func: Callable[[ExecutorInfo], bool]) -> List[ExecutorInfo]:
        return [e for e in executors if filter_func(e)]

    @staticmethod
    def executors_info_to_df(executors_info: List[ExecutorInfo]) -> pd.DataFrame:
        df = pd.DataFrame([ei.to_dict() for ei in executors_info])
        df["status"] = df["status"].apply(lambda x: x.value)
        df.sort_values(by="status", ascending=True, inplace=True)
        df["status"] = df["status"].apply(RunnableStatus)
        return df

    def format_status(self) -> str:
        if not self.ready_to_trade:
            return "Market connectors are not ready."
        lines = []
        self.network_warning(self.get_market_trading_pair_tuples())   # computed, not shown (as in hummingbot)
        balance_df = self.get_balance_df()
        lines.extend(["", "  Balances:"] + ["    " + line for line in balance_df.to_string(index=False).split("\n")])
        try:
            df = self.active_orders_df()
            lines.extend(["", "  Orders:"] + ["    " + line for line in df.to_string(index=False).split("\n")])
        except ValueError:
            lines.extend(["", "  No active maker orders."])
        performance = []
        for controller_id, controller in self.controllers.items():
            lines.append(f"\n{'=' * 60}")
            lines.append(f"Controller: {controller_id}")
            lines.append(f"{'=' * 60}")
            lines.extend(controller.to_format_status())
            executors = self.get_executors_by_controller(controller_id)
            if executors:
                lines.append("\n  Recent Executors (Last 6):")
                recent = sorted(executors, key=lambda x: x.timestamp, reverse=True)[:6]
                df = self.executors_info_to_df(recent)
                if not df.empty:
                    df["age"] = self.current_timestamp - df["timestamp"]
                    columns = ["type", "side", "status", "net_pnl_pct", "net_pnl_quote", "filled_amount_quote",
                               "is_trading", "close_type", "age"]
                    lines.append(format_df_for_printout(df[[c for c in columns if c in df.columns]],
                                                        table_format="psql", index=False))
            else:
                lines.append("  No executors found.")
            positions = self.get_positions_by_controller(controller_id)
            if positions:
                lines.append("\n  Positions Held:")
                rows = [{
                    "Connector": p.connector_name,
                    "Trading Pair": p.trading_pair,
                    "Side": p.side.name,
                    "Amount": f"{p.amount:.4f}",
                    "Value (USD)": f"${p.amount * p.breakeven_price:.2f}",
                    "Breakeven Price": f"{p.breakeven_price:.6f}",
                    "Unrealized PnL": f"${p.unrealized_pnl_quote:+.2f}",
                    "Realized PnL": f"${p.realized_pnl_quote:+.2f}",
                    "Fees": f"${p.cum_fees_quote:.2f}",
                } for p in positions]
                lines.append(format_df_for_printout(pd.DataFrame(rows), table_format="psql", index=False))
            else:
                lines.append("  No positions held.")
            report = self.get_performance_report(controller_id)
            if report:
                performance.append({
                    "Controller": controller_id,
                    "Realized PnL": f"${report.realized_pnl_quote:.2f}",
                    "Unrealized PnL": f"${report.unrealized_pnl_quote:.2f}",
                    "Global PnL": f"${report.global_pnl_quote:.2f}",
                    "Global PnL %": f"{report.global_pnl_pct:.2f}%",
                    "Volume Traded": f"${report.volume_traded:.2f}",
                })
        if performance:
            lines.append(f"\n{'=' * 80}")
            lines.append("PERFORMANCE SUMMARY")
            lines.append(f"{'=' * 80}")

            def total(key):
                return sum(Decimal(p[key].replace("$", "")) for p in performance)
            realized, unrealized, volume = total("Realized PnL"), total("Unrealized PnL"), total("Volume Traded")
            pnl = realized + unrealized
            pct = (pnl / volume) * 100 if volume > 0 else Decimal(0)
            performance.append({
                "Controller": "GLOBAL TOTAL",
                "Realized PnL": f"${realized:.2f}",
                "Unrealized PnL": f"${unrealized:.2f}",
                "Global PnL": f"${pnl:.2f}",
                "Global PnL %": f"{pct:.2f}%",
                "Volume Traded": f"${volume:.2f}",
            })
            lines.append(format_df_for_printout(pd.DataFrame(performance), table_format="psql", index=False))
        return "\n".join(lines)
