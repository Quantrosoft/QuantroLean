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
from hummingbot.core.data_type.common import PositionAction
from hummingbot.model import HummingbotBase


class TradeFill(HummingbotBase):
    """one fill of an order"""
    __tablename__ = "TradeFill"
    _columns = ("config_file_path", "strategy", "market", "symbol", "base_asset", "quote_asset", "timestamp",
                "order_id", "trade_type", "order_type", "price", "amount", "leverage", "trade_fee",
                "trade_fee_in_quote", "exchange_trade_id", "position")
    _defaults = {"leverage": 1, "position": PositionAction.NIL.value}

    def __repr__(self) -> str:
        return (f"TradeFill(config_file_path='{self.config_file_path}', strategy='{self.strategy}', "
                f"market='{self.market}', symbol='{self.symbol}', base_asset='{self.base_asset}', "
                f"quote_asset='{self.quote_asset}', timestamp={self.timestamp}, order_id='{self.order_id}', "
                f"trade_type='{self.trade_type}', order_type='{self.order_type}', price={self.price}, "
                f"amount={self.amount}, leverage={self.leverage}, trade_fee={self.trade_fee}, "
                f"trade_fee_in_quote={self.trade_fee_in_quote}, exchange_trade_id={self.exchange_trade_id}, "
                f"position={self.position})")
