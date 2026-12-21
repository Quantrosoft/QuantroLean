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
"""MarketsRecorder: the one recorder of a run (get_instance). hummingbot writes to an SQL database; see
model/__init__.py [HB-NO-DB] - here the stored executors and positions stay in memory. The constructor takes the
same arguments, so get_instance() without a recorder made by the application fails as in hummingbot."""
import json
import logging
import threading
from typing import Dict, List

from hummingbot.core.event.events import MarketEvent
from hummingbot.model.executors import Executors
from hummingbot.model.position import Position


class MarketsRecorder:
    _logger = None
    _shared_instance: "MarketsRecorder" = None
    market_event_tag_map: Dict[int, MarketEvent] = {e.value: e for e in MarketEvent.__members__.values()}

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    @classmethod
    def get_instance(cls, *args, **kwargs) -> "MarketsRecorder":
        if cls._shared_instance is None:
            cls._shared_instance = MarketsRecorder(*args, **kwargs)
        return cls._shared_instance

    def __init__(self, sql, markets: list, config_file_path: str, strategy_name: str, market_data_collection):
        if threading.current_thread() != threading.main_thread():
            raise EnvironmentError("MarketsRecorded can only be initialized from the main thread.")
        self._sql_manager = sql
        self._markets = markets
        self._config_file_path = config_file_path
        self._strategy_name = strategy_name
        self._market_data_collection_config = market_data_collection
        self._executors: Dict[str, Executors] = {}
        self._positions: List[Position] = []
        self._controllers: List[dict] = []
        MarketsRecorder._shared_instance = self

    def start(self):
        pass

    def stop(self):
        pass

    def store_or_update_executor(self, executor):
        data = json.loads(executor.executor_info.model_dump_json())
        existing = self._executors.get(executor.config.id)
        if existing:
            for attr, value in data.items():
                setattr(existing, attr, value)
        else:
            self._executors[executor.config.id] = Executors(**data)

    def store_position(self, position: Position):
        self._positions.append(position)

    def update_or_store_position(self, position: Position):
        for p in self._positions:
            if (p.controller_id, p.connector_name, p.trading_pair, p.side) == \
                    (position.controller_id, position.connector_name, position.trading_pair, position.side):
                for attr in ("timestamp", "volume_traded_quote", "amount", "breakeven_price",
                             "unrealized_pnl_quote", "cum_fees_quote"):
                    setattr(p, attr, getattr(position, attr))
                return
        self._positions.append(position)

    def store_controller_config(self, controller_config):
        self._controllers.append(json.loads(controller_config.model_dump_json()))

    def get_executors_by_ids(self, executor_ids: List[str]):
        return [e for e in self._executors.values() if e.id in executor_ids]

    def get_executors_by_controller(self, controller_id: str = None):
        return [e.to_executor_info() for e in self._executors.values() if e.controller_id == controller_id]

    def get_all_executors(self):
        return [e.to_executor_info() for e in self._executors.values()]

    def get_positions_by_ids(self, position_ids: List[str]) -> List[Position]:
        return [p for p in self._positions if p.id in position_ids]

    def get_positions_by_controller(self, controller_id: str = None) -> List[Position]:
        return [p for p in self._positions if p.controller_id == controller_id]

    def get_all_positions(self) -> List[Position]:
        return list(self._positions)
