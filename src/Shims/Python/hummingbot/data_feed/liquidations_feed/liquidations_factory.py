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
from typing import Dict, Optional, Set, Type

from pydantic import BaseModel

from hummingbot.data_feed.liquidations_feed.binance.binance_liquidations import BinancePerpetualLiquidations
from hummingbot.data_feed.liquidations_feed.liquidations_base import LiquidationsBase


class UnsupportedConnectorException(Exception):
    def __init__(self, connector: str):
        super().__init__(f"The connector {connector} is not available. Please select another one.")


class LiquidationsConfig(BaseModel):
    connector: str
    trading_pairs: Optional[Set[str]] = None   # None: all liquidations of the exchange
    max_retention_seconds: int = 60


class LiquidationsFactory:
    _liquidation_feeds_map: Dict[str, Type[LiquidationsBase]] = {
        "binance": BinancePerpetualLiquidations,
    }

    @classmethod
    def get_liquidations_feed(cls, liquidations_config: LiquidationsConfig) -> LiquidationsBase:
        feed_class = cls._liquidation_feeds_map.get(liquidations_config.connector)
        if feed_class:
            return feed_class(liquidations_config.trading_pairs, liquidations_config.max_retention_seconds)
        raise UnsupportedConnectorException(liquidations_config.connector)
