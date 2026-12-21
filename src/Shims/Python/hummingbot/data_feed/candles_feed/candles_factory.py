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
"""CandlesFactory: a candle feed for a CandlesConfig. The connector names are hummingbot's; the shim has no
exchange connection, so every name maps to an offline feed that stays empty until a backtest engine fills it (the
engines replace get_candle with their own)."""
from typing import Dict, Type

from hummingbot.core.network_iterator import NetworkStatus
from hummingbot.data_feed.candles_feed.candles_base import CandlesBase
from hummingbot.data_feed.candles_feed.data_types import CandlesConfig


class UnsupportedConnectorException(Exception):
    def __init__(self, connector: str):
        super().__init__(f"The connector {connector} is not available. Please select another one.")


class OfflineCandles(CandlesBase):
    """a feed without a data source"""
    connector_name = ""

    @property
    def name(self):
        return f"{self.connector_name}_{self._trading_pair}"

    @property
    def rate_limits(self):
        return []

    @property
    def intervals(self):
        return {k: k for k in CandlesBase.interval_to_seconds}

    def get_exchange_trading_pair(self, trading_pair):
        return trading_pair.replace("-", "")

    async def check_network(self) -> NetworkStatus:
        return NetworkStatus.NOT_CONNECTED


def _offline(connector: str) -> Type[CandlesBase]:
    cls_name = "".join(p.capitalize() for p in connector.split("_")) + "Candles"
    return type(cls_name, (OfflineCandles,), {"connector_name": connector})


class CandlesFactory:
    _candles_map: Dict[str, Type[CandlesBase]] = {
        name: _offline(name) for name in (
            "binance_perpetual", "binance", "bitget", "bitget_perpetual", "gate_io", "gate_io_perpetual", "kucoin",
            "kucoin_perpetual", "ascend_ex", "okx_perpetual", "okx", "kraken", "mexc", "mexc_perpetual", "bybit",
            "bybit_perpetual", "hyperliquid", "hyperliquid_perpetual", "dexalot", "bitmart_perpetual", "btc_markets")}

    @classmethod
    def get_candle(cls, candles_config: CandlesConfig) -> CandlesBase:
        connector_class = cls._candles_map.get(candles_config.connector)
        if connector_class:
            return connector_class(candles_config.trading_pair, candles_config.interval, candles_config.max_records)
        raise UnsupportedConnectorException(candles_config.connector)
