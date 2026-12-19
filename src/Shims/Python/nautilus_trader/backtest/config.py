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
"""nautilus_trader.backtest.config: the backtest configs (venue, data, engine, run) and the model configs"""
from ..cache.config import CacheConfig
from ..common import Environment
from ..common.config import ActorConfig, ImportableConfig, NautilusConfig, resolve_path
from ..data.config import DataEngineConfig
from ..execution.config import ExecEngineConfig
from ..risk.config import RiskEngineConfig
from ..system.config import NautilusKernelConfig


class SimulationModuleConfig(ActorConfig, kw_only=True, frozen=True):
    pass


class FXRolloverInterestConfig(SimulationModuleConfig, kw_only=True, frozen=True):
    rate_data: object


class MarginModelConfig(NautilusConfig, frozen=True):
    model_type: str = "leveraged"
    config: dict = {}


class ImportableFillModelConfig(ImportableConfig, frozen=True):
    fill_model_path: str
    config_path: str
    config: dict


class ImportableFeeModelConfig(ImportableConfig, frozen=True):
    fee_model_path: str
    config_path: str
    config: dict


class FeeModelConfig(NautilusConfig, frozen=True):
    """[FEE-MODEL-CONFIGS] the base of the fee model configs, no fields (measured on the original 19.12.2026)"""


class FixedFeeModelConfig(FeeModelConfig, frozen=True):
    commission: str
    charge_commission_once: bool = True


class MakerTakerFeeModelConfig(FeeModelConfig, frozen=True):
    pass


class PerContractFeeModelConfig(FeeModelConfig, frozen=True):
    commission: str


class ImportableLatencyModelConfig(ImportableConfig, frozen=True):
    latency_model_path: str
    config_path: str
    config: dict


class FeeModelFactory:
    @staticmethod
    def create(config: ImportableFeeModelConfig):
        cls = resolve_path(config.fee_model_path)
        cfg_cls = resolve_path(config.config_path)
        return cls(config=cfg_cls(**config.config))


class BacktestVenueConfig(NautilusConfig, frozen=True):
    name: str
    oms_type: str
    account_type: str
    starting_balances: list
    base_currency: str | None = None
    default_leverage: float = 1.0
    leverages: dict | None = None
    margin_model: MarginModelConfig | None = None
    modules: list | None = None
    fill_model: object = None
    latency_model: object = None
    fee_model: object = None
    book_type: str = "L1_MBP"
    routing: bool = False
    reject_stop_orders: bool = True
    support_gtd_orders: bool = True
    support_contingent_orders: bool = True
    oto_trigger_mode: str = "PARTIAL"
    use_position_ids: bool = True
    use_random_ids: bool = False
    use_reduce_only: bool = True
    use_market_order_acks: bool = False
    bar_execution: bool = True
    bar_adaptive_high_low_ordering: bool = False
    trade_execution: bool = True
    liquidity_consumption: bool = False
    queue_position: bool = False
    allow_cash_borrowing: bool = False
    frozen_account: bool = False
    price_protection_points: int = 0
    settlement_prices: dict | None = None
    liquidation_enabled: bool = False
    liquidation_trigger_ratio: float = 1.0
    liquidation_cancel_open_orders: bool = True


class BacktestDataConfig(NautilusConfig, frozen=True):
    catalog_path: str
    data_cls: object
    catalog_fs_protocol: str | None = None
    catalog_fs_storage_options: dict | None = None
    catalog_fs_rust_storage_options: dict | None = None
    instrument_id: object = None
    start_time: object = None
    end_time: object = None
    filter_expr: str | None = None
    client_id: str | None = None
    metadata: dict | None = None
    bar_spec: str | None = None
    instrument_ids: list | None = None
    bar_types: list | None = None
    optimize_file_loading: bool = False

    @property
    def data_type(self):
        if isinstance(self.data_cls, str):
            return resolve_path(self.data_cls)
        return self.data_cls


class BacktestEngineConfig(NautilusKernelConfig, frozen=True):
    environment: Environment = Environment.BACKTEST
    trader_id: str = "BACKTESTER-001"
    instance_id: str | None = None
    cache: object = CacheConfig(drop_instruments_on_reset=False)
    message_bus: object = None
    data_engine: object = DataEngineConfig()
    risk_engine: object = RiskEngineConfig()
    exec_engine: object = ExecEngineConfig()
    run_analysis: bool = True


class BacktestRunConfig(NautilusConfig, frozen=True):
    venues: list
    data: list
    engine: BacktestEngineConfig | None = None
    chunk_size: int | None = None
    raise_exception: bool = False
    dispose_on_completion: bool = True
    start: object = None
    end: object = None
    data_clients: dict | None = None
