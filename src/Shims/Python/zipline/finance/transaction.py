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
"""zipline.finance.transaction: a fill."""
from copy import copy

from ..assets._assets import Asset  # noqa: F401


class Transaction:
    def __init__(self, asset, amount, dt, price, order_id):
        self.asset = asset
        self.amount = amount
        if amount < 1:
            pass
        self.dt = dt
        self.price = price
        self.order_id = order_id
        self.type = 1

    def __getitem__(self, name):
        return self.__dict__[name]

    def __repr__(self):
        template = "{cls}(asset={asset}, dt={dt}, amount={amount}, price={price})"
        return template.format(cls=type(self).__name__, asset=self.asset, dt=self.dt, amount=self.amount,
                               price=self.price)

    def to_dict(self):
        py = copy(self.__dict__)
        del py["type"]
        del py["asset"]
        py["sid"] = self.asset
        py["commission"] = None
        return py


def create_transaction(order, dt, price, amount):
    amount_magnitude = int(abs(amount))
    if amount_magnitude < 1:
        raise Exception("Transaction magnitude must be at least 1.")
    return Transaction(asset=order.asset, amount=int(amount), dt=dt, price=price, order_id=order.id)
