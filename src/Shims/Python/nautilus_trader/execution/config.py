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
"""nautilus_trader.execution.config: ExecEngineConfig, ExecAlgorithmConfig and their importables"""
from ..common.config import ImportableConfig, NautilusConfig, resolve_path


class ExecEngineConfig(NautilusConfig, frozen=True):
    load_cache: bool = True
    manage_own_order_books: bool = False
    snapshot_orders: bool = False
    snapshot_positions: bool = False
    snapshot_positions_interval_secs: float | None = None
    external_clients: list | None = None
    allow_overfills: bool = False
    purge_closed_orders_interval_mins: int | None = None
    purge_closed_orders_buffer_mins: int | None = None
    purge_closed_positions_interval_mins: int | None = None
    purge_closed_positions_buffer_mins: int | None = None
    purge_account_events_interval_mins: int | None = None
    purge_account_events_lookback_mins: int | None = None
    purge_from_database: bool = False
    debug: bool = False


class ExecAlgorithmConfig(NautilusConfig, kw_only=True, frozen=True):
    exec_algorithm_id: str | None = None
    log_events: bool = True
    log_commands: bool = True


class ImportableExecAlgorithmConfig(ImportableConfig, frozen=True):
    exec_algorithm_path: str
    config_path: str
    config: dict


class ExecAlgorithmFactory:
    @staticmethod
    def create(config: ImportableExecAlgorithmConfig):
        cls = resolve_path(config.exec_algorithm_path)
        cfg_cls = resolve_path(config.config_path)
        return cls(cfg_cls(**config.config))
