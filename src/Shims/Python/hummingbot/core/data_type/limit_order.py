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
"""LimitOrder: a resting limit order (id, pair, side, assets, Decimal price / quantity / filled quantity, creation
timestamp in microseconds, status, position action).

[HB-WIN-LONG32] hummingbot keeps the creation timestamp in a C++ `long` (cpp/LimitOrder.h). 64-bit Linux and macOS
compilers make that 64 bits, Windows (MSVC) 32 bits, so a Windows build wraps microsecond timestamps of today
(1.8e15) to a signed 32-bit number, often negative; age() then returns -1 and creation-time age checks misfire.
The shim keeps the full value. Setting the environment variable QL_HB_LONG32=1 reproduces the Windows wrap, for
comparing a whole corpus against a Windows reference build."""
import os
import time
from decimal import Decimal
from typing import List

import pandas as pd

from hummingbot.core.data_type.common import OrderType, PositionAction
from hummingbot.core.event.events import LimitOrderStatus

_LONG32 = os.environ.get("QL_HB_LONG32") == "1"


def _as_cpp_long(value: int) -> int:
    if _LONG32:
        return (value + 2 ** 31) % 2 ** 32 - 2 ** 31
    return value


class LimitOrder:
    __slots__ = ("_client_order_id", "_trading_pair", "_is_buy", "_base_currency", "_quote_currency", "_price",
                 "_quantity", "_filled_quantity", "_creation_timestamp", "_status", "_position")

    @classmethod
    def to_pandas(cls, limit_orders: List["LimitOrder"], mid_price: float = 0.0, hanging_ids: List[str] = None,
                  end_time_order_age: int = 0) -> pd.DataFrame:
        """sells then buys, each by price high to low: id (last 4 characters), side, price, spread to mid, amount,
        age (HH:MM:SS), hanging"""
        buys = sorted((o for o in limit_orders if o.is_buy), key=lambda o: o.price, reverse=True)
        sells = sorted((o for o in limit_orders if not o.is_buy), key=lambda o: o.price, reverse=True)
        now = int(time.time() * 1e6) if end_time_order_age == 0 else end_time_order_age
        data = []
        for order in sells + buys:
            oid = order.client_order_id
            oid_txt = oid if len(oid) <= 7 else f"...{oid[-4:]}"
            price = float(order.price)
            spread = 0 if mid_price == 0 else abs(float(order.price) - mid_price) / mid_price
            age = order.age_til(now)
            age_txt = pd.Timestamp(age, unit="s", tz="UTC").strftime("%H:%M:%S") if age >= 0 else "n/a"
            hang_txt = "n/a" if hanging_ids is None else ("yes" if oid in hanging_ids else "no")
            data.append([oid_txt, "buy" if order.is_buy else "sell", price, f"{spread:.2%}", float(order.quantity),
                         age_txt, hang_txt])
        return pd.DataFrame(data=data, columns=["Order ID", "Type", "Price", "Spread", "Amount", "Age", "Hang"])

    def __init__(self, client_order_id: str, trading_pair: str, is_buy: bool, base_currency: str,
                 quote_currency: str, price: Decimal, quantity: Decimal, filled_quantity: Decimal = Decimal("NaN"),
                 creation_timestamp: int = 0, status: LimitOrderStatus = LimitOrderStatus.UNKNOWN,
                 position: PositionAction = PositionAction.NIL):
        self._client_order_id = str(client_order_id)
        self._trading_pair = str(trading_pair)
        self._is_buy = bool(is_buy)
        self._base_currency = str(base_currency)
        self._quote_currency = str(quote_currency)
        self._price = price
        self._quantity = quantity
        self._filled_quantity = filled_quantity
        self._creation_timestamp = _as_cpp_long(int(creation_timestamp))
        self._status = LimitOrderStatus(status.value)
        self._position = PositionAction(position.value)

    @property
    def client_order_id(self) -> str:
        return self._client_order_id

    @property
    def trading_pair(self) -> str:
        return self._trading_pair

    @property
    def is_buy(self) -> bool:
        return self._is_buy

    @property
    def base_currency(self) -> str:
        return self._base_currency

    @property
    def quote_currency(self) -> str:
        return self._quote_currency

    @property
    def price(self) -> Decimal:
        return self._price

    @property
    def quantity(self) -> Decimal:
        return self._quantity

    @property
    def filled_quantity(self) -> Decimal:
        return self._filled_quantity

    @property
    def creation_timestamp(self) -> int:
        return self._creation_timestamp

    @property
    def status(self) -> LimitOrderStatus:
        return self._status

    @property
    def position(self) -> PositionAction:
        return self._position

    def c_age_til(self, end_timestamp: int) -> int:
        """whole seconds from creation (or the microsecond nonce at the end of the id) to end_timestamp, else -1"""
        start = 0
        if self._creation_timestamp > 0:
            start = self._creation_timestamp
        elif len(self._client_order_id) > 16 and self._client_order_id[-16:].isnumeric():
            start = int(self._client_order_id[-16:])
        end = int(end_timestamp)
        if 0 < start < end:
            return int((end - start) / 1e6)
        return -1

    def c_age(self) -> int:
        return self.c_age_til(int(time.time() * 1e6))

    def age(self) -> int:
        return self.c_age()

    def age_til(self, start_timestamp: int) -> int:
        return self.c_age_til(start_timestamp)

    def order_type(self) -> OrderType:
        return OrderType.LIMIT

    def copy_with_id(self, client_order_id: str):
        return LimitOrder(client_order_id=client_order_id, trading_pair=self.trading_pair, is_buy=self.is_buy,
                          base_currency=self.base_currency, quote_currency=self.quote_currency, price=self.price,
                          quantity=self.quantity, filled_quantity=self.filled_quantity,
                          creation_timestamp=self.creation_timestamp, status=self.status, position=self.position)

    def __repr__(self) -> str:
        return (f"LimitOrder('{self.client_order_id}', '{self.trading_pair}', {self.is_buy}, '{self.base_currency}', "
                f"'{self.quote_currency}', {self.price}, {self.quantity}, {self.filled_quantity}, "
                f"{self.creation_timestamp})")
