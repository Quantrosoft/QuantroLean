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
"""OrderBook: bids and asks as price levels (float price, float amount, integer update id), one level per price.

Behaviour as measured on hummingbot dev-2.12.0 (probe composite_book):
- a snapshot replaces both sides; of two rows with the same price the first is kept; the best bid / ask are the
  highest / lowest price of all rows given (also of rows not kept); crossed levels stay (centralised book).
- a diff replaces the level of its price (amount 0 removes it); afterwards a crossed top is removed level by level:
  of the top bid and the top ask the one with the smaller update id goes (equal ids: the bid); the best prices are
  updated only for a side that is not empty.
- get_price(is_buy) is the cached best ask / bid and raises EnvironmentError when that side is empty."""
import bisect
import logging
import time
from typing import Iterator, List, Tuple

import numpy as np
import pandas as pd

from hummingbot.core.data_type.order_book_message import OrderBookMessage
from hummingbot.core.data_type.order_book_query_result import OrderBookQueryResult
from hummingbot.core.data_type.order_book_row import OrderBookRow
from hummingbot.core.event.events import OrderBookEvent, OrderBookTradeEvent
from hummingbot.core.pubsub import PubSub

ob_logger = None
NaN = float("nan")


class _Level:
    __slots__ = ("price", "amount", "update_id")

    def __init__(self, price, amount, update_id):
        self.price = float(price)
        self.amount = float(amount)
        self.update_id = int(update_id)


class _Side:
    """one side of a book: levels ordered by price, at most one per price"""
    __slots__ = ("_prices", "_levels")

    def __init__(self):
        self._prices = []
        self._levels = {}

    def __len__(self):
        return len(self._prices)

    def size(self):
        return len(self._prices)

    def clear(self):
        self._prices.clear()
        self._levels.clear()

    def find(self, price: float):
        return self._levels.get(price)

    def erase(self, price: float):
        if price in self._levels:
            del self._levels[price]
            del self._prices[bisect.bisect_left(self._prices, price)]

    def insert(self, level: _Level) -> bool:
        """adds the level unless its price is there already (then nothing changes)"""
        if level.price in self._levels:
            return False
        bisect.insort(self._prices, level.price)
        self._levels[level.price] = level
        return True

    def ascending(self) -> List[_Level]:
        return [self._levels[p] for p in self._prices]

    def descending(self) -> List[_Level]:
        return [self._levels[p] for p in reversed(self._prices)]

    def lowest(self):
        return self._levels[self._prices[0]] if self._prices else None

    def highest(self):
        return self._levels[self._prices[-1]] if self._prices else None


def _truncate_overlap(bids: _Side, asks: _Side, dex: bool):
    """remove crossed top levels one by one (centralised: the older update id goes; dex: the smaller value)"""
    while len(bids) and len(asks):
        top_bid = bids.highest()
        top_ask = asks.lowest()
        if not (top_bid.price >= top_ask.price):
            break
        if dex:
            ask_goes = top_bid.amount * top_bid.price > top_ask.amount * top_ask.price
        else:
            ask_goes = top_bid.update_id > top_ask.update_id
        if ask_goes:
            asks.erase(top_ask.price)
        else:
            bids.erase(top_bid.price)


class OrderBook(PubSub):
    ORDER_BOOK_TRADE_EVENT_TAG = OrderBookEvent.TradeEvent.value

    @classmethod
    def logger(cls):
        global ob_logger
        if ob_logger is None:
            ob_logger = logging.getLogger(__name__)
        return ob_logger

    def __init__(self, dex=False):
        super().__init__()
        self._bid_book = _Side()
        self._ask_book = _Side()
        self._snapshot_uid = 0
        self._last_diff_uid = 0
        self._best_bid = self._best_ask = float("NaN")
        self._last_trade_price = float("NaN")
        self._last_applied_trade = -1000.0
        self._last_trade_price_rest_updated = -1000
        self._dex = bool(dex)

    # --- updates
    def c_apply_diffs(self, bids: List[_Level], asks: List[_Level], update_id: int):
        for level in bids:
            self._bid_book.erase(level.price)
            if level.amount > 0:
                self._bid_book.insert(level)
        for level in asks:
            self._ask_book.erase(level.price)
            if level.amount > 0:
                self._ask_book.insert(level)
        _truncate_overlap(self._bid_book, self._ask_book, self._dex)
        if len(self._bid_book):
            self._best_bid = self._bid_book.highest().price
        if len(self._ask_book):
            self._best_ask = self._ask_book.lowest().price
        self._last_diff_uid = int(update_id)

    def c_apply_snapshot(self, bids: List[_Level], asks: List[_Level], update_id: int):
        best_bid = float("NaN")
        best_ask = float("NaN")
        self._bid_book.clear()
        self._ask_book.clear()
        for level in bids:
            self._bid_book.insert(level)
            if not (level.price <= best_bid):
                best_bid = level.price
        for level in asks:
            self._ask_book.insert(level)
            if not (level.price >= best_ask):
                best_ask = level.price
        if self._dex:
            _truncate_overlap(self._bid_book, self._ask_book, self._dex)
            if len(self._bid_book):
                best_bid = self._bid_book.highest().price
            if len(self._ask_book):
                best_ask = self._ask_book.lowest().price
        self._best_bid = best_bid
        self._best_ask = best_ask
        self._snapshot_uid = int(update_id)

    def c_apply_trade(self, trade_event):
        self._last_trade_price = trade_event.price
        self._last_applied_trade = time.perf_counter()
        self.c_trigger_event(self.ORDER_BOOK_TRADE_EVENT_TAG, trade_event)

    @staticmethod
    def _levels(rows) -> List[_Level]:
        return [_Level(r.price, r.amount, r.update_id) for r in rows]

    def apply_diffs(self, bids: List[OrderBookRow], asks: List[OrderBookRow], update_id: int):
        self.c_apply_diffs(self._levels(bids), self._levels(asks), update_id)

    def apply_snapshot(self, bids: List[OrderBookRow], asks: List[OrderBookRow], update_id: int):
        self.c_apply_snapshot(self._levels(bids), self._levels(asks), update_id)

    def apply_trade(self, trade: OrderBookTradeEvent):
        self.c_apply_trade(trade)

    def apply_pandas_diffs(self, bids_df: pd.DataFrame, asks_df: pd.DataFrame):
        self.apply_numpy_diffs(bids_df.values, asks_df.values)

    @staticmethod
    def _numpy_levels(array) -> Tuple[List[_Level], int]:
        levels = []
        last = 0
        for row in np.asarray(array, dtype=np.float64):
            levels.append(_Level(row[0], row[1], int(row[2])))
            last = max(last, int(row[2]))
        return levels, last

    def apply_numpy_diffs(self, bids_array: np.ndarray, asks_array: np.ndarray):
        bids, last_b = self._numpy_levels(bids_array)
        asks, last_a = self._numpy_levels(asks_array)
        self.c_apply_diffs(bids, asks, max(last_b, last_a))

    def apply_numpy_snapshot(self, bids_array: np.ndarray, asks_array: np.ndarray):
        bids, last_b = self._numpy_levels(bids_array)
        asks, last_a = self._numpy_levels(asks_array)
        self.c_apply_snapshot(bids, asks, max(last_b, last_a))

    def restore_from_snapshot_and_diffs(self, snapshot: OrderBookMessage, diffs: List[OrderBookMessage]):
        replay = diffs[bisect.bisect_right(diffs, snapshot):]
        self.apply_snapshot(snapshot.bids, snapshot.asks, snapshot.update_id)
        for diff in replay:
            self.apply_diffs(diff.bids, diff.asks, diff.update_id)

    # --- state
    @property
    def last_trade_price(self) -> float:
        return self._last_trade_price

    @last_trade_price.setter
    def last_trade_price(self, value: float):
        self._last_trade_price = value

    @property
    def last_applied_trade(self) -> float:
        return self._last_applied_trade

    @property
    def last_trade_price_rest_updated(self) -> float:
        return self._last_trade_price_rest_updated

    @last_trade_price_rest_updated.setter
    def last_trade_price_rest_updated(self, value: float):
        self._last_trade_price_rest_updated = value

    @property
    def snapshot_uid(self) -> int:
        return self._snapshot_uid

    @property
    def last_diff_uid(self) -> int:
        return self._last_diff_uid

    @property
    def snapshot(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        bids_df = pd.DataFrame(data=list(self.bid_entries()), columns=OrderBookRow._fields, dtype="float64")
        asks_df = pd.DataFrame(data=list(self.ask_entries()), columns=OrderBookRow._fields, dtype="float64")
        return bids_df, asks_df

    def bid_entries(self) -> Iterator[OrderBookRow]:
        for level in self._bid_book.descending():
            yield OrderBookRow(level.price, level.amount, level.update_id)

    def ask_entries(self) -> Iterator[OrderBookRow]:
        for level in self._ask_book.ascending():
            yield OrderBookRow(level.price, level.amount, level.update_id)

    def simulate_buy(self, amount: float) -> List[OrderBookRow]:
        """the ask rows a market buy of `amount` takes, the last one cut to what is left"""
        left = amount
        rows = []
        for row in self.ask_entries():
            if row.amount < left:
                rows.append(row)
                left -= row.amount
            else:
                rows.append(OrderBookRow(row.price, left, row.update_id))
                left = 0.0
                break
        return rows

    def simulate_sell(self, amount: float) -> List[OrderBookRow]:
        left = amount
        rows = []
        for row in self.bid_entries():
            if row.amount < left:
                rows.append(row)
                left -= row.amount
            else:
                rows.append(OrderBookRow(row.price, left, row.update_id))
                left = 0.0
                break
        return rows

    # --- queries
    def c_get_price(self, is_buy: bool) -> float:
        book = self._ask_book if is_buy else self._bid_book
        if book.size() < 1:
            raise EnvironmentError("Order book is empty - no price quote is possible.")
        return self._best_ask if is_buy else self._best_bid

    def get_price(self, is_buy: bool) -> float:
        return self.c_get_price(bool(is_buy))

    def _side_rows(self, is_buy: bool):
        return self.ask_entries() if is_buy else self.bid_entries()

    def c_get_price_for_volume(self, is_buy: bool, volume: float) -> OrderBookQueryResult:
        volume = float(volume)
        cumulative = 0.0
        price = NaN
        for row in self._side_rows(is_buy):
            cumulative += row.amount
            if cumulative >= volume:
                price = row.price
                break
        return OrderBookQueryResult(NaN, volume, price, min(cumulative, volume))

    def c_get_vwap_for_volume(self, is_buy: bool, volume: float) -> OrderBookQueryResult:
        volume = float(volume)
        total_cost = 0.0
        total_volume = 0.0
        vwap = NaN
        for row in self._side_rows(is_buy):
            total_cost += row.amount * row.price
            total_volume += row.amount
            if total_volume >= volume:
                total_cost -= row.amount * row.price
                total_volume -= row.amount
                part = volume - total_volume
                total_cost += part * row.price
                total_volume += part
                vwap = total_cost / total_volume
                break
        return OrderBookQueryResult(NaN, volume, vwap, min(total_volume, volume))

    def c_get_price_for_quote_volume(self, is_buy: bool, quote_volume: float) -> OrderBookQueryResult:
        quote_volume = float(quote_volume)
        cumulative = 0.0
        price = NaN
        for row in self._side_rows(is_buy):
            cumulative += row.amount * row.price
            if cumulative >= quote_volume:
                price = row.price
                break
        return OrderBookQueryResult(NaN, quote_volume, price, min(cumulative, quote_volume))

    def c_get_quote_volume_for_base_amount(self, is_buy: bool, base_amount: float) -> OrderBookQueryResult:
        base_amount = float(base_amount)
        cumulative_quote = 0.0
        cumulative_base = 0.0
        for row in self._side_rows(is_buy):
            take = row.amount
            if take + cumulative_base >= base_amount:
                take = base_amount - cumulative_base
            cumulative_base += take
            cumulative_quote += take * row.price
            if cumulative_base >= base_amount:
                break
        return OrderBookQueryResult(NaN, base_amount, NaN, cumulative_quote)

    def c_get_volume_for_price(self, is_buy: bool, price: float) -> OrderBookQueryResult:
        price = float(price)
        cumulative = 0.0
        result_price = NaN
        for row in self._side_rows(is_buy):
            if (row.price > price) if is_buy else (row.price < price):
                break
            cumulative += row.amount
            result_price = row.price
        return OrderBookQueryResult(price, NaN, result_price, cumulative)

    def c_get_quote_volume_for_price(self, is_buy: bool, price: float) -> OrderBookQueryResult:
        price = float(price)
        cumulative = 0.0
        result_price = NaN
        for row in self._side_rows(is_buy):
            if (row.price > price) if is_buy else (row.price < price):
                break
            cumulative += row.amount * row.price
            result_price = row.price
        return OrderBookQueryResult(price, NaN, result_price, cumulative)

    def get_price_for_volume(self, is_buy: bool, volume: float) -> OrderBookQueryResult:
        return self.c_get_price_for_volume(bool(is_buy), volume)

    def get_vwap_for_volume(self, is_buy: bool, volume: float) -> OrderBookQueryResult:
        return self.c_get_vwap_for_volume(bool(is_buy), volume)

    def get_price_for_quote_volume(self, is_buy: bool, quote_volume: float) -> OrderBookQueryResult:
        return self.c_get_price_for_quote_volume(bool(is_buy), quote_volume)

    def get_quote_volume_for_base_amount(self, is_buy: bool, base_amount: float) -> OrderBookQueryResult:
        return self.c_get_quote_volume_for_base_amount(bool(is_buy), base_amount)

    def get_volume_for_price(self, is_buy: bool, price: float) -> OrderBookQueryResult:
        return self.c_get_volume_for_price(bool(is_buy), price)

    def get_quote_volume_for_price(self, is_buy: bool, price: float) -> OrderBookQueryResult:
        return self.c_get_quote_volume_for_price(bool(is_buy), price)
