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
"""TradingCore: the live client's engine (connectors, clock, strategy start and stop, kill switch, trade database).
[HB-NO-CLIENT] QuantroLean's runner drives one strategy itself; this class keeps the client's configuration and
strategy-type rules importable, starting a live strategy is not modeled."""
import logging
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from hummingbot.client.config.client_config_map import ClientConfigMap
from hummingbot.client.config.config_helpers import ClientConfigAdapter
from hummingbot.core.connector_manager import ConnectorManager

s_logger = None


class StrategyType(Enum):
    SCRIPT = "script"
    REGULAR = "regular"
    V2 = "v2"


class TradingCore:
    KILL_TIMEOUT = 20.0

    @classmethod
    def logger(cls):
        global s_logger
        if s_logger is None:
            s_logger = logging.getLogger(__name__)
        return s_logger

    def __init__(self, client_config, scripts_path: Optional[Path] = None):
        if isinstance(client_config, dict):
            self.client_config_map = ClientConfigAdapter(ClientConfigMap(**client_config))
        elif isinstance(client_config, ClientConfigMap):
            self.client_config_map = ClientConfigAdapter(client_config)
        else:
            self.client_config_map = client_config
        self.scripts_path = scripts_path or Path("scripts")
        self.connector_manager = ConnectorManager(self.client_config_map)
        self.clock = None
        self.strategy = None
        self.strategy_name: Optional[str] = None
        self.strategy_config_map = None
        self.strategy_task = None
        self._strategy_file_name: Optional[str] = None
        self.notifiers: List[Any] = []
        self.kill_switch = None
        self.markets_recorder = None
        self.trade_fill_db = None
        self._is_running = False
        self._strategy_running = False

    @property
    def connectors(self) -> Dict[str, Any]:
        return self.connector_manager.connectors

    @property
    def is_running(self) -> bool:
        return self._is_running

    @property
    def strategy_running(self) -> bool:
        return self._strategy_running

    async def start_strategy(self, strategy_name: str, strategy_config: Optional[Any] = None,
                             strategy_file_name: Optional[str] = None) -> bool:
        raise NotImplementedError("[HB-NO-CLIENT] the live client's strategy start is not modeled in a backtest")

    async def stop_strategy(self) -> bool:
        self._strategy_running = False
        return True

    async def shutdown(self, skip_order_cancellation: bool = False) -> bool:
        self._is_running = False
        self._strategy_running = False
        return True
