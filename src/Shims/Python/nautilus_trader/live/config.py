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
"""nautilus_trader.live.config: the live configs (data, risk, execution, clients, controller, trading node)
[CONTROLLER-CONFIG] measured on the original (20.12.2026): ControllerConfig is an ActorConfig without fields of its
own (component_id, log_events, log_commands; keyword-only); corpus libraries subclass it (frozen=True)."""
from ..common import Environment
from ..common.config import ActorConfig, InstrumentProviderConfig, NautilusConfig, resolve_path
from ..data.config import DataEngineConfig
from ..execution.config import ExecEngineConfig
from ..risk.config import RiskEngineConfig
from ..system.config import NautilusKernelConfig


class LiveDataEngineConfig(DataEngineConfig, frozen=True):
    qsize: int = 100_000
    graceful_shutdown_on_exception: bool = False


class LiveRiskEngineConfig(RiskEngineConfig, frozen=True):
    qsize: int = 100_000
    graceful_shutdown_on_exception: bool = False


class LiveExecEngineConfig(ExecEngineConfig, frozen=True):
    reconciliation: bool = True
    reconciliation_lookback_mins: int | None = None
    reconciliation_instrument_ids: list | None = None
    filter_unclaimed_external_orders: bool = False
    filter_position_reports: bool = False
    filtered_client_order_ids: list | None = None
    generate_missing_orders: bool = True
    inflight_check_interval_ms: int = 2000
    inflight_check_threshold_ms: int = 5000
    inflight_check_retries: int = 5
    own_books_audit_interval_secs: float | None = None
    open_check_interval_secs: float | None = None
    open_check_open_only: bool = True
    open_check_lookback_mins: int = 60
    open_check_threshold_ms: int = 5000
    open_check_missing_retries: int = 5
    max_single_order_queries_per_cycle: int = 10
    single_order_query_delay_ms: int = 100
    position_check_interval_secs: float | None = None
    position_check_lookback_mins: int = 60
    position_check_threshold_ms: int = 5000
    position_check_retries: int = 3
    reconciliation_startup_delay_secs: float = 10.0
    qsize: int = 100_000
    graceful_shutdown_on_exception: bool = False


class RoutingConfig(NautilusConfig, frozen=True):
    default: bool = False
    venues: frozenset | None = None


class LiveDataClientConfig(NautilusConfig, frozen=True):
    handle_revised_bars: bool = False
    instrument_provider: InstrumentProviderConfig = InstrumentProviderConfig()
    routing: RoutingConfig = RoutingConfig()


class LiveExecClientConfig(NautilusConfig, frozen=True):
    instrument_provider: InstrumentProviderConfig = InstrumentProviderConfig()
    routing: RoutingConfig = RoutingConfig()


class ControllerConfig(ActorConfig, kw_only=True, frozen=True):
    pass


class ControllerFactory:
    @staticmethod
    def create(config, trader):
        cls = resolve_path(config.controller_path)
        cfg_cls = resolve_path(config.config_path)
        return cls(cfg_cls(**config.config), trader)


class TradingNodeConfig(NautilusKernelConfig, frozen=True):
    environment: Environment = Environment.LIVE
    trader_id: str = "TRADER-001"
    data_engine: object = LiveDataEngineConfig()
    risk_engine: object = LiveRiskEngineConfig()
    exec_engine: object = LiveExecEngineConfig()
    data_clients: dict = {}
    exec_clients: dict = {}
