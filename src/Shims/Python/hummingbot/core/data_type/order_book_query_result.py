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
"""The answer of an order book query: what was asked (price or volume) and what the book gives (price, volume)."""


class OrderBookQueryResult:
    """float values, from the order book itself"""
    __slots__ = ("query_price", "query_volume", "result_price", "result_volume")

    def __init__(self, query_price: float, query_volume: float, result_price: float, result_volume: float):
        self.query_price = float(query_price)
        self.query_volume = float(query_volume)
        self.result_price = float(result_price)
        self.result_volume = float(result_volume)


class ClientOrderBookQueryResult:
    """Decimal values, from a connector"""
    __slots__ = ("query_price", "query_volume", "result_price", "result_volume")

    def __init__(self, query_price, query_volume, result_price, result_volume):
        self.query_price = query_price
        self.query_volume = query_volume
        self.result_price = result_price
        self.result_volume = result_volume
