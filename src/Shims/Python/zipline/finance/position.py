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
"""zipline.finance.position: one position and how a fill or a commission changes it.

[ZIP-COST-BASIS] a fill in the position's direction averages the cost basis; a fill against it keeps the cost basis,
or, when it flips the position, takes the fill price; a commission is added to the cost basis of what is left
(a fill that closes the position leaves nothing to add it to)."""
from math import copysign

import numpy as np

from ..assets._assets import Future


class Position:
    __slots__ = ("inner_position", "protocol_position")

    def __init__(self, asset, amount=0, cost_basis=0.0, last_sale_price=0.0, last_sale_date=None):
        from ..protocol import InnerPosition, Position as ProtocolPosition
        inner = InnerPosition(asset=asset, amount=amount, cost_basis=cost_basis, last_sale_price=last_sale_price,
                              last_sale_date=last_sale_date)
        object.__setattr__(self, "inner_position", inner)
        object.__setattr__(self, "protocol_position", ProtocolPosition(inner))

    def __getattr__(self, attr):
        return getattr(self.inner_position, attr)

    def __setattr__(self, attr, value):
        setattr(self.inner_position, attr, value)

    def earn_dividend(self, dividend):
        return {"amount": self.amount * dividend.amount}

    def earn_stock_dividend(self, stock_dividend):
        return {"payment_asset": stock_dividend.payment_asset,
                "share_count": np.floor(self.amount * float(stock_dividend.ratio))}

    def handle_split(self, asset, ratio):
        if self.asset != asset:
            raise Exception("updating split with the wrong asset!")
        raw_share_count = self.amount / float(ratio)
        full_share_count = np.floor(raw_share_count)
        fractional_share_count = raw_share_count - full_share_count
        new_cost_basis = round(self.cost_basis * ratio, 2)
        self.cost_basis = new_cost_basis
        self.amount = full_share_count
        return_cash = round(float(fractional_share_count * new_cost_basis), 2)
        return return_cash

    def update(self, txn):
        if self.asset != txn.asset:
            raise Exception("updating position with txn for a different asset")
        total_shares = self.amount + txn.amount
        if total_shares == 0:
            self.cost_basis = 0.0
        else:
            prev_direction = copysign(1, self.amount)
            txn_direction = copysign(1, txn.amount)
            if prev_direction != txn_direction:
                if abs(txn.amount) > abs(self.amount):
                    self.cost_basis = txn.price
            else:
                prev_cost = self.cost_basis * self.amount
                txn_cost = txn.amount * txn.price
                total_cost = prev_cost + txn_cost
                self.cost_basis = total_cost / total_shares
            if self.last_sale_date is None or txn.dt > self.last_sale_date:
                self.last_sale_price = txn.price
                self.last_sale_date = txn.dt
        self.amount = total_shares

    def adjust_commission_cost_basis(self, asset, cost):
        if asset != self.asset:
            raise Exception("Updating a commission for a different asset?")
        if cost == 0.0:
            return
        if self.amount == 0:
            return
        prev_cost = self.cost_basis * self.amount
        if isinstance(asset, Future):
            cost_to_use = cost / asset.price_multiplier
        else:
            cost_to_use = cost
        new_cost = prev_cost + cost_to_use
        self.cost_basis = new_cost / self.amount

    def __repr__(self):
        template = "asset: {asset}, amount: {amount}, cost_basis: {cost_basis}, last_sale_price: {last_sale_price}"
        return template.format(asset=self.asset, amount=self.amount, cost_basis=self.cost_basis,
                               last_sale_price=self.last_sale_price)

    def to_dict(self):
        return {"sid": self.asset, "amount": self.amount, "cost_basis": self.cost_basis,
                "last_sale_price": self.last_sale_price}
