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
"""An order: plain attributes with jesse's defaults.

An order created without its own 'vars' gets the one process-wide default dict, as jesse's orders do (probes/jesse:
a value written into one order's vars shows in every other such order); the exchange's margin bookkeeping reads
'submitted_price' from it."""
import jesse.helpers as jh
from jesse.enums import order_statuses, order_submitted_via

_SHARED_VARS = {}

_DEFAULTS = (('id', None), ('trade_id', None), ('session_id', None), ('exchange_id', None), ('symbol', None),
             ('exchange', None), ('side', None), ('type', None), ('reduce_only', None), ('qty', None),
             ('filled_qty', 0), ('price', None), ('status', order_statuses.ACTIVE), ('created_at', None),
             ('updated_at', None), ('executed_at', None), ('canceled_at', None), ('session_mode', None),
             ('jesse_submitted', True), ('submitted_via', None), ('order_exist_in_exchange', True), ('fee', None))


class Order:
    def __init__(self, attributes: dict = None, **kwargs) -> None:
        for name, value in _DEFAULTS:
            setattr(self, name, value)
        self.vars = _SHARED_VARS
        for a, v in (attributes or {}).items():
            setattr(self, a, v)
        for a, v in kwargs.items():
            setattr(self, a, v)

    @property
    def is_canceled(self) -> bool:
        return self.status == order_statuses.CANCELED

    @property
    def is_active(self) -> bool:
        return self.status == order_statuses.ACTIVE

    @property
    def is_cancellable(self):
        return self.is_active or self.is_partially_filled or self.is_queued

    @property
    def is_queued(self) -> bool:
        return self.status == order_statuses.QUEUED

    @property
    def is_new(self) -> bool:
        return self.is_active

    @property
    def is_executed(self) -> bool:
        return self.status == order_statuses.EXECUTED

    @property
    def is_filled(self) -> bool:
        return self.is_executed

    @property
    def is_partially_filled(self) -> bool:
        return self.status == order_statuses.PARTIALLY_FILLED

    @property
    def is_stop_loss(self):
        return self.submitted_via == order_submitted_via.STOP_LOSS

    @property
    def is_take_profit(self):
        return self.submitted_via == order_submitted_via.TAKE_PROFIT

    @property
    def to_dict(self):
        keys = ('id', 'trade_id', 'session_id', 'exchange_id', 'symbol', 'side', 'type', 'qty', 'filled_qty', 'price',
                'status', 'created_at', 'canceled_at', 'executed_at', 'exchange', 'reduce_only', 'submitted_via',
                'jesse_submitted', 'order_exist_in_exchange', 'updated_at', 'session_mode')
        return {k: getattr(self, k) for k in keys}

    @property
    def value(self) -> float:
        return abs(self.qty) * self.price

    @property
    def remaining_qty(self) -> float:
        return jh.prepare_qty(abs(self.qty) - abs(self.filled_qty), self.side)
