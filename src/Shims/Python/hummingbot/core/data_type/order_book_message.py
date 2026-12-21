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
"""OrderBookMessage: a snapshot, diff or trade message of an exchange feed (type, content dict, timestamp)."""
from collections import namedtuple
from enum import Enum
from functools import total_ordering
from typing import Dict, List, Optional

from hummingbot.core.data_type.order_book_row import OrderBookRow


class OrderBookMessageType(Enum):
    SNAPSHOT = 1
    DIFF = 2
    TRADE = 3


@total_ordering
class OrderBookMessage(namedtuple("_OrderBookMessage", "type, content, timestamp")):
    type: OrderBookMessageType
    content: Dict[str, any]
    timestamp: float

    def __new__(cls, message_type: OrderBookMessageType, content: Dict[str, any], timestamp: Optional[float] = None,
                *args, **kwargs):
        return super(OrderBookMessage, cls).__new__(cls, message_type, content, timestamp, *args, **kwargs)

    @property
    def update_id(self) -> int:
        if self.type in (OrderBookMessageType.DIFF, OrderBookMessageType.SNAPSHOT):
            return self.content["update_id"]
        return -1

    @property
    def first_update_id(self) -> int:
        if self.type is OrderBookMessageType.DIFF:
            return self.content.get("first_update_id", self.update_id)
        return -1

    @property
    def trade_id(self) -> int:
        if self.type is OrderBookMessageType.TRADE:
            return self.content["trade_id"]
        return -1

    @property
    def trading_pair(self) -> str:
        return self.content["trading_pair"]

    @property
    def asks(self) -> List[OrderBookRow]:
        return [OrderBookRow(float(p), float(a), self.update_id) for p, a, *_ in self.content["asks"]]

    @property
    def bids(self) -> List[OrderBookRow]:
        return [OrderBookRow(float(p), float(a), self.update_id) for p, a, *_ in self.content["bids"]]

    @property
    def has_update_id(self) -> bool:
        return self.type in {OrderBookMessageType.DIFF, OrderBookMessageType.SNAPSHOT}

    @property
    def has_trade_id(self) -> bool:
        return self.type == OrderBookMessageType.TRADE

    def __eq__(self, other: "OrderBookMessage") -> bool:
        if self.type != other.type:
            return False
        return (self.has_update_id and self.update_id == other.update_id) or self.trade_id == other.trade_id

    def __hash__(self):
        return hash((self.type, self.update_id, self.trade_id))

    def __lt__(self, other: "OrderBookMessage") -> bool:
        """by update id, by trade id, else by timestamp; at equal timestamps book messages come before trades"""
        if self.has_update_id and other.has_update_id and self.update_id < other.update_id:
            return True
        if self.has_trade_id and other.has_trade_id and self.trade_id < other.trade_id:
            return True
        return (self.timestamp != other.timestamp and self.timestamp < other.timestamp) or self.has_update_id
