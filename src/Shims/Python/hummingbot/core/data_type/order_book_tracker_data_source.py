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
"""OrderBookTrackerDataSource: where an order book tracker gets its books from. The backtest fills books itself,
so the network parts raise NotImplementedError; the factory for new books is kept."""
import asyncio
import logging
from abc import ABCMeta
from collections import defaultdict
from typing import Callable, Dict, List, Optional

from hummingbot.core.data_type.order_book import OrderBook
from hummingbot.core.data_type.order_book_message import OrderBookMessage


class OrderBookTrackerDataSource(metaclass=ABCMeta):
    FULL_ORDER_BOOK_RESET_DELTA_SECONDS = 60 * 60
    _logger = None

    def __init__(self, trading_pairs: List[str]):
        self._trade_messages_queue_key = "trade"
        self._diff_messages_queue_key = "order_book_diff"
        self._snapshot_messages_queue_key = "order_book_snapshot"
        self._trading_pairs: List[str] = trading_pairs
        self._order_book_create_function = lambda: OrderBook()
        self._message_queue: Dict[str, asyncio.Queue] = defaultdict(asyncio.Queue)
        self._ws_assistant = None

    @classmethod
    def logger(cls):
        if cls._logger is None:
            cls._logger = logging.getLogger(__name__)
        return cls._logger

    @property
    def order_book_create_function(self) -> Callable[[], OrderBook]:
        return self._order_book_create_function

    @order_book_create_function.setter
    def order_book_create_function(self, func: Callable[[], OrderBook]):
        self._order_book_create_function = func

    async def get_last_traded_prices(self, trading_pairs: List[str], domain: Optional[str] = None) -> Dict[str, float]:
        raise NotImplementedError

    async def get_new_order_book(self, trading_pair: str) -> OrderBook:
        msg: OrderBookMessage = await self._order_book_snapshot(trading_pair=trading_pair)
        book = self.order_book_create_function()
        book.apply_snapshot(msg.bids, msg.asks, msg.update_id)
        return book

    async def listen_for_subscriptions(self):
        raise NotImplementedError

    async def listen_for_order_book_diffs(self, ev_loop, output: asyncio.Queue):
        raise NotImplementedError

    async def listen_for_order_book_snapshots(self, ev_loop, output: asyncio.Queue):
        raise NotImplementedError

    async def listen_for_trades(self, ev_loop, output: asyncio.Queue):
        raise NotImplementedError

    async def _order_book_snapshot(self, trading_pair: str) -> OrderBookMessage:
        raise NotImplementedError

    async def _sleep(self, delay):
        await asyncio.sleep(delay)

    def _time(self):
        import time
        return time.time()

    def add_trading_pair(self, trading_pair: str):
        if trading_pair not in self._trading_pairs:
            self._trading_pairs.append(trading_pair)

    def remove_trading_pair(self, trading_pair: str):
        if trading_pair in self._trading_pairs:
            self._trading_pairs.remove(trading_pair)

    async def subscribe_to_trading_pair(self, trading_pair: str) -> bool:
        raise NotImplementedError

    async def unsubscribe_from_trading_pair(self, trading_pair: str) -> bool:
        raise NotImplementedError
