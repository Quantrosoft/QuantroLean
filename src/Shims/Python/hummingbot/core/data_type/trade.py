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
"""Trade: one fill as the strategy reports it."""
from collections import namedtuple
from datetime import datetime
from typing import List

import pandas as pd

from hummingbot.core.data_type.common import OrderType, TradeType
from hummingbot.core.data_type.trade_fee import TradeFeeBase


class Trade(namedtuple("_Trade", "trading_pair, side, price, amount, order_type, market, timestamp, trade_fee")):
    trading_pair: str
    side: TradeType
    price: float
    amount: float
    order_type: OrderType
    market: str
    timestamp: float
    trade_fee: TradeFeeBase

    @classmethod
    def to_pandas(cls, trades: List):
        columns = ["trading_pair", "price", "quantity", "order_type", "trade_side", "market", "timestamp",
                   "fee_percent", "flat_fee / gas"]
        data = []
        for t in trades:
            flat = t.trade_fee.flat_fees
            flat_txt = "None" if len(flat) == 0 else ",".join(f"{f[0]} {f[1]}" for f in flat)
            data.append([t.trading_pair, t.price, t.amount, t.order_type.name.lower(), t.side.name.lower(), t.market,
                         datetime.fromtimestamp(t.timestamp).strftime("%Y-%m-%d %H:%M:%S"), t.trade_fee.percent,
                         flat_txt])
        return pd.DataFrame(data=data, columns=columns)

    @property
    def trade_type(self):
        return self.side.name
