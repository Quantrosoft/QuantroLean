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
"""nautilus_trader.trading.config: StrategyConfig, ImportableStrategyConfig, StrategyFactory and the controller configs"""
from __future__ import annotations

from ..common.config import ImportableConfig, NautilusConfig, PositiveInt, resolve_path
from ..model.enums import TimeInForce
from ..model.identifiers import InstrumentId, StrategyId  # noqa: F401


class StrategyConfig(NautilusConfig, kw_only=True, frozen=True):
    strategy_id: StrategyId | None = None
    order_id_tag: str | None = None
    use_uuid_client_order_ids: bool = False
    use_hyphens_in_client_order_ids: bool = True
    oms_type: str | None = None
    external_order_claims: list[InstrumentId] | None = None
    manage_contingent_orders: bool = False
    manage_gtd_expiry: bool = False
    manage_stop: bool = False
    market_exit_interval_ms: PositiveInt = 100
    market_exit_max_attempts: PositiveInt = 100
    market_exit_time_in_force: TimeInForce = TimeInForce.GTC
    market_exit_reduce_only: bool = True
    log_events: bool = True
    log_commands: bool = True
    log_rejected_due_post_only_as_warning: bool = True


class ImportableStrategyConfig(ImportableConfig, frozen=True):
    strategy_path: str
    config_path: str
    config: dict


class StrategyFactory:
    @staticmethod
    def create(config: ImportableStrategyConfig):
        cls = resolve_path(config.strategy_path)
        cfg_cls = resolve_path(config.config_path)
        cfg = config.config if isinstance(config.config, cfg_cls) else cfg_cls(**config.config)
        return cls(config=cfg)


class ImportableControllerConfig(ImportableConfig, frozen=True):
    controller_path: str
    config_path: str
    config: dict
