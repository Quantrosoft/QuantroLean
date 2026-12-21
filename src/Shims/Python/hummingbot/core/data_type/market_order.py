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
"""MarketOrder: a market order as the order tracker keeps it."""
from typing import List, NamedTuple

import pandas as pd

from hummingbot.core.data_type.common import OrderType, PositionAction


class MarketOrder(NamedTuple):
    order_id: str
    trading_pair: str
    is_buy: bool
    base_asset: str
    quote_asset: str
    amount: float
    timestamp: float
    position: PositionAction = PositionAction.NIL

    @classmethod
    def to_pandas(cls, market_orders: List["MarketOrder"]) -> pd.DataFrame:
        columns = ["order_id", "trading_pair", "is_buy", "base_asset", "quote_asset", "quantity", "timestamp"]
        data = [[o.order_id, o.trading_pair, o.is_buy, o.base_asset, o.quote_asset, o.amount,
                 pd.Timestamp(o.timestamp, unit="s", tz="UTC").strftime("%Y-%m-%d %H:%M:%S")] for o in market_orders]
        return pd.DataFrame(data=data, columns=columns)

    @property
    def client_order_id(self):
        return self.order_id

    @property
    def quantity(self):
        return self.amount

    @property
    def price(self):
        return None

    def order_type(self) -> OrderType:
        return OrderType.MARKET

    def copy_with_id(self, client_order_id: str):
        return MarketOrder(order_id=client_order_id, trading_pair=self.trading_pair, is_buy=self.is_buy,
                           base_asset=self.base_asset, quote_asset=self.quote_asset, amount=self.amount,
                           timestamp=self.timestamp, position=self.position)
