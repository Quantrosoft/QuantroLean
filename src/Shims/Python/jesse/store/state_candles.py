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
"""Candle storage per exchange-symbol-timeframe (store.candles).

init_storage gives every route '1m' and every considering timeframe (which includes '1m' again, so the 1m buffer is
int(bucket/1) + 1 rows) a DynamicNumpyArray of int(bucket / minutes) + 1 rows."""
import jesse.helpers as jh
from jesse.config import config
from jesse.exceptions import RouteNotFound
from jesse.libs import DynamicNumpyArray
from jesse.routes import router


class CandlesState:
    def __init__(self) -> None:
        self.storage = {}
        self.are_all_initiated = False
        self.initiated_pairs = {}
        self.uses_timestamp_buckets = False
        self.enforce_warmup = False
        self.execution_cutoff = None

    def mark_all_as_initiated(self) -> None:
        for k in self.initiated_pairs:
            self.initiated_pairs[k] = True
        self.are_all_initiated = True

    def get_storage(self, exchange: str, symbol: str, timeframe: str) -> DynamicNumpyArray:
        try:
            return self.storage[f'{exchange}-{symbol}-{timeframe}']
        except KeyError:
            raise RouteNotFound(symbol, timeframe)

    def init_storage(self, bucket_size: int = 1000) -> None:
        for r in router.all_formatted_routes:
            ex, sym = r['exchange'], r['symbol']
            self.storage[jh.key(ex, sym, '1m')] = DynamicNumpyArray((bucket_size, 6))
            for tf in config['app']['considering_timeframes']:
                rows = int((bucket_size / jh.timeframe_to_one_minutes(tf)) + 1)
                self.storage[jh.key(ex, sym, tf)] = DynamicNumpyArray((rows, 6))

    def forming_estimation(self, exchange: str, symbol: str, timeframe: str) -> tuple:
        need = jh.timeframe_to_one_minutes(timeframe)
        have = len(self.get_storage(exchange, symbol, '1m'))
        return have % need, f'{exchange}-{symbol}-{timeframe}', f'{exchange}-{symbol}-1m'
