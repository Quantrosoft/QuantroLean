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
"""ClientConfigMap: the client settings a strategy can read. The shim keeps the parts a backtest touches (instance
id, tick size, paper-trade balances, data collection, kill switch off) with hummingbot's defaults."""
from decimal import Decimal
from typing import Dict, List

from pydantic import ConfigDict, Field

from hummingbot.client.config.config_data_types import BaseClientModel


class PaperTradeConfigMap(BaseClientModel):
    paper_trade_exchanges: List = Field(default=["binance", "kucoin", "kraken", "gate_io"])
    paper_trade_account_balance: Dict[str, float] = Field(
        default={"BTC": 1, "USDT": 100000, "USDC": 100000, "ETH": 20, "WETH": 20, "SOL": 100, "DOGE": 1000000,
                 "HBOT": 10000000})


class MarketDataCollectionConfigMap(BaseClientModel):
    market_data_collection_enabled: bool = Field(default=False)
    market_data_collection_interval: int = Field(default=60, ge=1)
    market_data_collection_depth: int = Field(default=20, ge=2)


class KillSwitchDisabledMode(BaseClientModel):
    model_config = ConfigDict(title="kill_switch_disabled")

    def get_kill_switch(self, hb):
        from hummingbot.core.utils.kill_switch import PassThroughKillSwitch
        return PassThroughKillSwitch()


class GatewayConfigMap(BaseClientModel):
    """where hummingbot's gateway (the DEX middleware) listens; a backtest starts none (core/gateway)"""
    gateway_api_host: str = Field(default="localhost")
    gateway_api_port: str = Field(default="15888")
    gateway_use_ssl: bool = Field(default=False)


class ClientConfigMap(BaseClientModel):
    instance_id: str = Field(default="")
    tick_size: float = Field(default=1.0, ge=0.1)
    paper_trade: PaperTradeConfigMap = Field(default=PaperTradeConfigMap())
    market_data_collection: MarketDataCollectionConfigMap = Field(default=MarketDataCollectionConfigMap())
    kill_switch_mode: KillSwitchDisabledMode = Field(default=KillSwitchDisabledMode())
    rate_limits_share_pct: Decimal = Field(default=Decimal("100"), gt=Decimal("0"), le=Decimal("100"))
    gateway: GatewayConfigMap = Field(default=GatewayConfigMap())
    fetch_pairs_from_all_exchanges: bool = Field(default=False)
