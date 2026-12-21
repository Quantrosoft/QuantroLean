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
"""CloseType: why an executor ended; TrackedOrder: an order id and, once the connector knows it, its InFlightOrder."""
from decimal import Decimal
from enum import Enum
from typing import Optional

from hummingbot.core.data_type.in_flight_order import InFlightOrder


class CloseType(Enum):
    TIME_LIMIT = 1
    STOP_LOSS = 2
    TAKE_PROFIT = 3
    EXPIRED = 4
    EARLY_STOP = 5
    TRAILING_STOP = 6
    INSUFFICIENT_BALANCE = 7
    FAILED = 8
    COMPLETED = 9
    POSITION_HOLD = 10


class TrackedOrder:
    def __init__(self, order_id: Optional[str] = None):
        self._order_id = order_id
        self._order = None

    @property
    def order_id(self):
        return self._order_id

    @order_id.setter
    def order_id(self, order_id: str):
        self._order_id = order_id

    @property
    def order(self):
        return self._order

    @order.setter
    def order(self, order: InFlightOrder):
        self._order = order

    def _of(self, getter, empty=None):
        return getter(self.order) if self.order else empty

    @property
    def creation_timestamp(self):
        return self._of(lambda o: o.creation_timestamp)

    @property
    def price(self):
        return self._of(lambda o: o.price)

    @property
    def last_update_timestamp(self):
        return self._of(lambda o: o.last_update_timestamp)

    @property
    def average_executed_price(self):
        return self._of(lambda o: o.average_executed_price or o.price, Decimal("0"))

    @property
    def executed_amount_base(self):
        return self._of(lambda o: o.executed_amount_base, Decimal("0"))

    @property
    def executed_amount_quote(self):
        return self._of(lambda o: o.executed_amount_quote, Decimal("0"))

    @property
    def fee_asset(self):
        if self.order and len(self.order.order_fills) > 0:
            return list(self.order.order_fills.values())[0].fee_asset
        return None

    @property
    def cum_fees_base(self):
        return self._of(lambda o: o.cumulative_fee_paid(token=o.base_asset), Decimal("0"))

    @property
    def cum_fees_quote(self):
        return self._of(lambda o: o.cumulative_fee_paid(token=o.quote_asset), Decimal("0"))

    @property
    def is_done(self):
        return self._of(lambda o: o.is_done, False)

    @property
    def is_open(self):
        return self._of(lambda o: o.is_open, False)

    @property
    def is_filled(self):
        return self._of(lambda o: o.is_filled, False)
