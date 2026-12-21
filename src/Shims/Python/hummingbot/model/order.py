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


class Order(HummingbotBase):
    """one order with its last status"""
    __tablename__ = "Order"
    _columns = ("id", "config_file_path", "strategy", "market", "symbol", "base_asset", "quote_asset",
                "creation_timestamp", "order_type", "amount", "leverage", "price", "last_status",
                "last_update_timestamp", "exchange_order_id", "position")
    _defaults = {"leverage": 1}

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, config_file_path='{self.config_file_path}', strategy='{self.strategy}', "
                f"market='{self.market}', symbol='{self.symbol}', base_asset='{self.base_asset}', "
                f"quote_asset='{self.quote_asset}', creation_timestamp={self.creation_timestamp}, "
                f"order_type='{self.order_type}', amount={self.amount}, leverage={self.leverage}, "
                f"price={self.price}, last_status='{self.last_status}', "
                f"last_update_timestamp={self.last_update_timestamp}, "
                f"exchange_order_id={self.exchange_order_id}, position={self.position})")
