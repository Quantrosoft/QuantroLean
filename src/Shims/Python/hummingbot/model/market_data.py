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
from hummingbot.model import HummingbotBase


class MarketData(HummingbotBase):
    """a snapshot of a market: mid price, best bid and ask, order book"""
    __tablename__ = "MarketData"
    _columns = ("timestamp", "exchange", "trading_pair", "mid_price", "best_bid", "best_ask", "order_book")

    def __repr__(self) -> str:
        return (f"MarketData(id={self.timestamp}, exchange='{self.exchange}', trading_pair='{self.trading_pair}', "
                f"mid_price={self.mid_price}, best_bid={self.best_bid}, best_ask={self.best_ask}, "
                f"order_book={self.order_book})")
