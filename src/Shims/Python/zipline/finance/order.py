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
"""zipline.finance.order: an order and its states."""
import math
import uuid
from enum import IntEnum

from ..assets._assets import Asset  # noqa: F401
from ..utils.input_validation import expect_types  # noqa: F401


class ORDER_STATUS(IntEnum):
    OPEN = 0
    FILLED = 1
    CANCELLED = 2
    REJECTED = 3
    HELD = 4


SELL = 1 << 0
BUY = 1 << 1
STOP = 1 << 2
LIMIT = 1 << 3

ORDER_FIELDS_TO_IGNORE = {"type", "direction", "_status", "asset"}


class Order:
    __slots__ = ["id", "dt", "reason", "created", "asset", "amount", "filled", "commission", "_status", "stop",
                 "limit", "stop_reached", "limit_reached", "direction", "type", "broker_order_id"]

    def __init__(self, dt, asset, amount, stop=None, limit=None, filled=0, commission=0, id=None):
        self.id = self.make_id() if id is None else id
        self.dt = dt
        self.reason = None
        self.created = dt
        self.asset = asset
        self.amount = amount
        self.filled = filled
        self.commission = commission
        self._status = ORDER_STATUS.OPEN
        self.stop = stop
        self.limit = limit
        self.stop_reached = False
        self.limit_reached = False
        self.direction = math.copysign(1, self.amount)
        self.type = None
        self.broker_order_id = None

    @staticmethod
    def make_id():
        return uuid.uuid4().hex

    def to_dict(self):
        dct = {name: getattr(self, name) for name in self.__slots__ if name not in ORDER_FIELDS_TO_IGNORE}
        if self.broker_order_id is None:
            del dct["broker_order_id"]
        dct["sid"] = self.asset
        dct["status"] = self.status
        return dct

    @property
    def sid(self):
        return self.asset

    def to_api_obj(self):
        from ..protocol import Order as ProtocolOrder
        return ProtocolOrder(initial_values=self.to_dict())

    def check_triggers(self, price, dt):
        stop_reached, limit_reached, sl_stop_reached = self.check_order_triggers(price)
        if (stop_reached, limit_reached) != (self.stop_reached, self.limit_reached):
            self.dt = dt
        self.stop_reached = stop_reached
        self.limit_reached = limit_reached
        if sl_stop_reached:
            self.stop = None

    def check_order_triggers(self, current_price):
        if self.triggered:
            return (self.stop_reached, self.limit_reached, False)
        stop_reached = False
        limit_reached = False
        sl_stop_reached = False
        order_type = 0
        if self.amount > 0:
            order_type |= BUY
        else:
            order_type |= SELL
        if self.stop is not None:
            order_type |= STOP
        if self.limit is not None:
            order_type |= LIMIT
        if order_type == BUY | STOP | LIMIT:
            if current_price >= self.stop:
                sl_stop_reached = True
                if current_price <= self.limit:
                    limit_reached = True
        elif order_type == SELL | STOP | LIMIT:
            if current_price <= self.stop:
                sl_stop_reached = True
                if current_price >= self.limit:
                    limit_reached = True
        elif order_type == BUY | STOP:
            if current_price >= self.stop:
                stop_reached = True
        elif order_type == SELL | STOP:
            if current_price <= self.stop:
                stop_reached = True
        elif order_type == BUY | LIMIT:
            if current_price <= self.limit:
                limit_reached = True
        elif order_type == SELL | LIMIT:
            if current_price >= self.limit:
                limit_reached = True
        return (stop_reached, limit_reached, sl_stop_reached)

    def handle_split(self, ratio):
        self.amount = int(self.amount / ratio)
        if self.limit is not None:
            self.limit = round(self.limit * ratio, 2)
        if self.stop is not None:
            self.stop = round(self.stop * ratio, 2)

    @property
    def status(self):
        if not self.open_amount:
            return ORDER_STATUS.FILLED
        elif self._status == ORDER_STATUS.HELD and self.filled:
            return ORDER_STATUS.OPEN
        else:
            return self._status

    @status.setter
    def status(self, status):
        self._status = status

    def cancel(self):
        self.status = ORDER_STATUS.CANCELLED

    def reject(self, reason=""):
        self.status = ORDER_STATUS.REJECTED
        self.reason = reason

    def hold(self, reason=""):
        self.status = ORDER_STATUS.HELD
        self.reason = reason

    @property
    def open(self):
        return self.status in [ORDER_STATUS.OPEN, ORDER_STATUS.HELD]

    @property
    def triggered(self):
        if self.stop is not None and not self.stop_reached:
            return False
        if self.limit is not None and not self.limit_reached:
            return False
        return True

    @property
    def open_amount(self):
        return self.amount - self.filled

    def __repr__(self):
        return "Order(%s)" % self.to_dict().__repr__()

    def __unicode__(self):
        return str(self.__repr__())
