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
"""jesse.factories: made-up candles for tests. Like jesse, the module draws its first prices from Python's `random`
when it is imported, and every candle draws again."""
from random import randint
from typing import Union

import numpy as np

_START = 1609459080000   # one minute before 2021-01-01T00:00:00+00:00
first_timestamp = _START
open_price = randint(40, 100)
close_price = randint(open_price, 110) if randint(0, 1) else randint(30, open_price)
max_price = max(open_price, close_price)
high_price = max_price if randint(0, 1) else randint(max_price, max_price + 10)
min_price = min(open_price, close_price)
low_price = min_price if randint(0, 1) else randint(min_price, min_price + 10)


def fake_candle(attributes: dict = None, reset: bool = False) -> np.ndarray:
    global first_timestamp, open_price, close_price, high_price, low_price
    if reset:
        first_timestamp = _START
        open_price = randint(40, 100)
        close_price = randint(open_price, 110)
        high_price = max(open_price, close_price)
        low_price = min(open_price, close_price)
    attributes = attributes or {}
    first_timestamp += 60000
    open_price = close_price
    close_price += randint(1, 8)
    high_price = max(open_price, close_price)
    low_price = min(open_price - 1, close_price)
    volume = randint(1, 100)
    return np.array([attributes.get('timestamp', first_timestamp), attributes.get('open', open_price),
                     attributes.get('close', close_price), attributes.get('high', high_price),
                     attributes.get('low', low_price), attributes.get('volume', volume)], dtype=np.float64)


def range_candles(count: int) -> np.ndarray:
    fake_candle(reset=True)
    arr = np.zeros((count, 6))
    for i in range(count):
        arr[i] = fake_candle()
    return arr


def candles_from_close_prices(prices: Union[list, range]) -> np.ndarray:
    """one 1-minute candle per close; each opens at the previous close (the first half a unit below its close)"""
    global first_timestamp
    fake_candle(reset=True)
    rows = []
    prev = np.nan
    for p in prices:
        if np.isnan(prev):
            prev = p - 0.5
        first_timestamp += 60000
        rows.append([first_timestamp, prev, p, max(prev, p), min(prev, p), randint(0, 200)])
        prev = p
    return np.array(rows)


_order_timestamp = 1552309186171


def fake_order(attributes: dict = None):
    """an active Sandbox BTC-USD limit buy at a random price (40-100) and qty (1-10), a minute after the last one"""
    global _order_timestamp
    from jesse.models import Order
    import jesse.helpers as jh
    attributes = attributes or {}
    _order_timestamp += 60000
    price = randint(40, 100)
    qty = randint(1, 10)
    return Order({'id': jh.generate_unique_id(),
                  'symbol': attributes.get('symbol', 'BTC-USD'),
                  'exchange': attributes.get('exchange', 'Sandbox'),
                  'side': attributes.get('side', 'buy'),
                  'type': attributes.get('type', 'LIMIT'),
                  'qty': attributes.get('qty', qty),
                  'price': attributes.get('price', price),
                  'status': attributes.get('status', 'ACTIVE'),
                  'created_at': attributes.get('created_at', _order_timestamp)})
