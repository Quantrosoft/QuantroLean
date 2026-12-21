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
"""CompositeOrderBook: the paper exchange's book. It keeps the exchange's levels unchanged and records what market
orders took in a second book (the traded book); the entries a strategy sees are the levels minus what was taken.

Behaviour as measured on hummingbot dev-2.12.0 (probe composite_book):
- record_filled_order adds the fill amount to the traded level of its price (asks for a buy, bids for a sell); the
  level's update id becomes the fill's timestamp, truncated to an integer.
- iterating the entries yields each level minus its traded amount, skipping levels taken completely. Only when an
  iteration runs to its end is the traded book cleaned up: traded levels at prices the book no longer has are
  removed, a fully taken level is kept at the level's own amount. An iteration stopped early (a market order that
  found enough volume, the price query) changes nothing.
- get_price(is_buy) is the first composite entry of that side."""
from typing import Iterator

from hummingbot.core.data_type.common import TradeType
from hummingbot.core.data_type.order_book import OrderBook, _Level
from hummingbot.core.data_type.order_book_row import OrderBookRow


class CompositeOrderBook(OrderBook):
    def __init__(self, order_book: OrderBook = None):
        super().__init__()
        self._traded_order_book = OrderBook()

    @property
    def traded_order_book(self) -> OrderBook:
        return self._traded_order_book

    def clear_traded_order_book(self):
        self._traded_order_book._bid_book.clear()
        self._traded_order_book._ask_book.clear()

    def record_filled_order(self, order_fill_event):
        price = float(order_fill_event.price)
        amount = float(order_fill_event.amount)
        timestamp = order_fill_event.timestamp
        traded = self._traded_order_book
        bids, asks = [], []
        if order_fill_event.trade_type is TradeType.BUY:
            level = traded._ask_book.find(price)
            if level is not None:
                amount += level.amount
            asks.append(_Level(price, amount, int(timestamp)))
        elif order_fill_event.trade_type is TradeType.SELL:
            level = traded._bid_book.find(price)
            if level is not None:
                amount += level.amount
            bids.append(_Level(price, amount, int(timestamp)))
        traded.c_apply_diffs(bids, asks, int(timestamp))

    def original_bid_entries(self) -> Iterator[OrderBookRow]:
        return super().bid_entries()

    def original_ask_entries(self) -> Iterator[OrderBookRow]:
        return super().ask_entries()

    def bid_entries(self) -> Iterator[OrderBookRow]:
        """highest first; a traded level above the current level is stale and goes at the end of the iteration"""
        traded = self._traded_order_book._bid_book.descending()
        t = 0
        changes = []
        for level in self._bid_book.descending():
            price, amount, uid = level.price, level.amount, level.update_id
            while t < len(traded):
                tl = traded[t]
                if tl.price == price:
                    rest = amount - tl.amount
                    if rest > 0:
                        yield OrderBookRow(price, rest, uid)
                    else:
                        changes.append(_Level(price, min(amount, tl.amount), tl.update_id))
                    t += 1
                    break
                elif tl.price > price:
                    changes.append(_Level(tl.price, 0, tl.update_id))
                    t += 1
                else:
                    yield OrderBookRow(price, amount, uid)
                    break
            else:
                yield OrderBookRow(price, amount, uid)
        self._traded_order_book.c_apply_diffs(changes, [], self._last_diff_uid)

    def ask_entries(self) -> Iterator[OrderBookRow]:
        """lowest first; a traded level below the current level is stale and goes at the end of the iteration"""
        traded = self._traded_order_book._ask_book.ascending()
        t = 0
        changes = []
        for level in self._ask_book.ascending():
            price, amount, uid = level.price, level.amount, level.update_id
            while t < len(traded):
                tl = traded[t]
                if tl.price == price:
                    rest = amount - tl.amount
                    if rest > 0:
                        yield OrderBookRow(price, rest, uid)
                    else:
                        changes.append(_Level(price, min(amount, tl.amount), tl.update_id))
                    t += 1
                    break
                elif tl.price > price:
                    yield OrderBookRow(price, amount, uid)
                    break
                else:
                    changes.append(_Level(tl.price, 0, tl.update_id))
                    t += 1
            else:
                yield OrderBookRow(price, amount, uid)
        self._traded_order_book.c_apply_diffs([], changes, self._last_diff_uid)

    def c_get_price(self, is_buy: bool) -> float:
        book = self._ask_book if is_buy else self._bid_book
        if book.size() < 1:
            raise EnvironmentError("Order book is empty - no price quote is possible.")
        entries = self.ask_entries() if is_buy else self.bid_entries()
        return next(entries).price
