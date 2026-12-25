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
"""CandlesBase: a feed of OHLCV candles kept in a deque of max_records rows. The shim has no exchange connection: a
backtest engine subclasses it and fills `_candles` from its own bars (rows as `columns`, oldest first); the feed is
ready once the deque is full."""
import asyncio
import os
import time
from collections import deque
from typing import List, Optional

import numpy as np
import pandas as pd

from hummingbot.core.network_base import NetworkBase
from hummingbot.core.network_iterator import NetworkStatus
from hummingbot.data_feed.candles_feed.data_types import HistoricalCandlesConfig


class _TwoWayDict(dict):
    """a dict with `.inverse` (value -> key), as the interval table is used"""

    @property
    def inverse(self) -> dict:
        return {v: k for k, v in self.items()}


class CandlesBase(NetworkBase):
    interval_to_seconds = _TwoWayDict({
        "1s": 1, "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400,
        "6h": 21600, "8h": 28800, "12h": 43200, "1d": 86400, "3d": 259200, "1w": 604800, "1M": 2592000})
    columns = ["timestamp", "open", "high", "low", "close", "volume", "quote_asset_volume", "n_trades",
               "taker_buy_base_volume", "taker_buy_quote_volume"]

    def __init__(self, trading_pair: str, interval: str = "1m", max_records: int = 150):
        super().__init__()
        self._rate_limits = self.rate_limits   # a feed class must name its rate limits, as for the throttler
        self.max_records = max_records
        self._candles = deque(maxlen=max_records)
        self._listen_candles_task: Optional[asyncio.Task] = None
        self._trading_pair = trading_pair
        self._ex_trading_pair = self.get_exchange_trading_pair(trading_pair)
        self._ws_candle_available = asyncio.Event()
        self._ping_timeout = None
        if interval in self.intervals.keys():
            self.interval = interval
        else:
            self.logger().exception(
                f"Interval {interval} is not supported. Available Intervals: {self.intervals.keys()}")
            raise RuntimeError("No active exception to reraise")

    async def start_network(self):
        await self.stop_network()
        await self.initialize_exchange_data()

    async def stop_network(self):
        if self._listen_candles_task is not None:
            self._listen_candles_task.cancel()
            self._listen_candles_task = None

    async def initialize_exchange_data(self):
        pass

    @property
    def ready(self):
        return len(self._candles) == self._candles.maxlen

    @property
    def is_ready(self):                                          # its name until 1.23
        return self.ready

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
    def candles_url(self):
        raise NotImplementedError

    @property
    def candles_endpoint(self):
        raise NotImplementedError

    @property
    def candles_max_result_per_rest_request(self):
        raise NotImplementedError

    @property
    def wss_url(self):
        raise NotImplementedError

    @property
    def rate_limits(self):
        raise NotImplementedError

    @property
    def intervals(self):
        raise NotImplementedError

    async def check_network(self) -> NetworkStatus:
        raise NotImplementedError

    @property
    def interval_in_seconds(self):
        return self.get_seconds_from_interval(self.interval)

    @property
    def candles_df(self) -> pd.DataFrame:
        return pd.DataFrame(self._candles, columns=self.columns, dtype=float)

    def get_exchange_trading_pair(self, trading_pair):
        raise NotImplementedError

    def load_candles_from_csv(self, data_path: str):
        file_path = os.path.join(data_path, f"candles_{self.name}_{self.interval}.csv")
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File '{file_path}' does not exist.")
        df = pd.read_csv(file_path)
        df.sort_values(by="timestamp", ascending=False, inplace=True)
        self._candles.extendleft(df.values.tolist())

    async def get_historical_candles(self, config: HistoricalCandlesConfig):
        raise NotImplementedError("the shim has no exchange connection; a backtest engine supplies the candles")

    def check_candles_sorted_and_equidistant(self, candles: np.ndarray):
        if len(self._candles) <= 1:
            return
        stamps = candles[:, 0].astype(float)
        if not np.all(np.diff(stamps) >= 0):
            self.logger().warning("Candles are not sorted by timestamp in ascending order.")
            self._reset_candles()
            return
        steps = np.unique(np.diff(stamps))
        if not np.all(steps == self.get_seconds_from_interval(self.interval)):
            self.logger().warning("Candles are malformed. Restarting...")
            self._reset_candles()

    def _reset_candles(self):
        self._ws_candle_available.clear()
        self._candles.clear()

    def _round_timestamp_to_interval_multiple(self, timestamp: int) -> int:
        return timestamp - (timestamp % self.interval_in_seconds)

    def get_seconds_from_interval(self, interval: str) -> int:
        return self.interval_to_seconds[interval]

    @staticmethod
    def ensure_timestamp_in_seconds(timestamp: float) -> float:
        ts = int(float(timestamp))
        if ts >= 1e18:
            return ts / 1e9
        if ts >= 1e15:
            return ts / 1e6
        if ts >= 1e12:
            return ts / 1e3
        if ts >= 1e9:
            return ts
        raise ValueError("Timestamp is not in a recognized format. Must be in seconds, milliseconds, microseconds or "
                         "nanoseconds.")

    @staticmethod
    def _time():
        return time.time()

    def _parse_rest_candles(self, data: dict, end_time: Optional[int] = None) -> List[List[float]]:
        raise NotImplementedError
