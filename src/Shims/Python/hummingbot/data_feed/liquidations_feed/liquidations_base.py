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
"""LiquidationsBase: a live stream of an exchange's forced liquidations, kept for max_retention_seconds.
[HB-OFFLINE-FEEDS] Liquidations are a live websocket stream with no history; a QuantroLean backtest has no source
for them. The feed keeps hummingbot's interface, connects to nothing, never gets ready and holds no liquidations
(hummingbot itself, run offline, fails to reach the exchange on every network check instead)."""
import asyncio
from dataclasses import dataclass, fields
from enum import Enum
from typing import Optional, Set

import pandas as pd
from pandas import DataFrame

from hummingbot.core.network_base import NetworkBase
from hummingbot.core.network_iterator import NetworkStatus


class LiquidationSide(Enum):
    SHORT = "SHORT"   # a short position was liquidated (the price went up)
    LONG = "LONG"     # a long position was liquidated (the price went down)

    def __str__(self):
        return "%s" % self.value


@dataclass
class Liquidation:
    timestamp: int
    trading_pair: str
    quantity: float
    price: float
    side: LiquidationSide


class LiquidationsBase(NetworkBase):
    def __init__(self, trading_pairs: Set[str], max_retention_seconds: int):
        super().__init__()
        self._max_retention_seconds = max_retention_seconds
        self._trading_pairs = trading_pairs
        self._liquidations = {}
        self._listen_liquidations_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        self._subscribed_to_channels = False

    async def start_network(self):
        await self.stop_network()

    async def stop_network(self):
        pass

    @property
    def ready(self):
        return self._subscribed_to_channels

    @property
    def name(self):
        raise NotImplementedError

    @property
    def rest_url(self):
        raise NotImplementedError

    @property
    def health_check_url(self):
        raise NotImplementedError

    @property
    def wss_url(self):
        raise NotImplementedError

    @property
    def rate_limits(self):
        raise NotImplementedError

    async def check_network(self) -> NetworkStatus:
        return NetworkStatus.NOT_CONNECTED

    def liquidations_df(self, trading_pair=None) -> DataFrame:
        columns = [f.name for f in fields(Liquidation)]
        if trading_pair:
            rows = self._liquidations.get(trading_pair)
        else:
            rows = [liq for pair_rows in self._liquidations.values() for liq in pair_rows]
        if not rows:
            return pd.DataFrame(columns=columns)
        return pd.DataFrame([liq.__dict__ for liq in rows])

    def get_exchange_trading_pair(self, trading_pair):
        raise NotImplementedError

    async def _sleep(self, delay):
        await asyncio.sleep(delay)
