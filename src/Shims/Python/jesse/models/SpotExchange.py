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
"""Simulated spot account: buying moves quote into base (fee taken in base), selling moves base back (fee in quote).

Amounts are added and subtracted with jesse.utils.sum_floats / subtract_floats, as jesse does."""
from math import isclose

import jesse.helpers as jh
from jesse.exceptions import InsufficientBalance
from jesse.models.Exchange import Exchange
from jesse.utils import subtract_floats, sum_floats


class SpotExchange(Exchange):
    def __init__(self, name: str, starting_balance: float, fee_rate: float):
        super().__init__(name, starting_balance, fee_rate, 'spot')
        self.stop_orders_sum = {}
        self.limit_orders_sum = {}
        self._started_balance = 0

    @property
    def started_balance(self) -> float:
        return self.starting_assets[jh.app_currency()]

    @property
    def wallet_balance(self) -> float:
        return self.assets[self.settlement_currency]

    @property
    def available_margin(self) -> float:
        return self.wallet_balance

    def on_order_submission(self, order) -> None:
        sym = order.symbol
        if order.side == 'sell':
            if order.type == 'STOP':
                self.stop_orders_sum[sym] = sum_floats(self.stop_orders_sum.get(sym, 0), abs(order.qty))
            elif order.type == 'LIMIT':
                self.limit_orders_sum[sym] = sum_floats(self.limit_orders_sum.get(sym, 0), abs(order.qty))
        base = jh.base_asset(sym)
        cur = self.settlement_currency
        if order.side == 'buy':
            before = self.assets[cur]
            self.assets[cur] = subtract_floats(self.assets[cur], abs(order.qty) * order.price)
            if self.assets[cur] < 0:
                raise InsufficientBalance(
                    f"Not enough balance. Available balance at {self.name} for {cur} is {before} but you're trying "
                    f"to spend {abs(order.qty * order.price)}")
            return
        have = self.assets[base]
        if order.type == 'MARKET':
            need = sum_floats(abs(order.qty), self.limit_orders_sum.get(sym, 0))
        elif order.type == 'STOP':
            need = self.stop_orders_sum[sym]
        elif order.type == 'LIMIT':
            need = self.limit_orders_sum[sym]
        else:
            raise Exception(f"Unknown order type {order.type}")
        if need > have and not isclose(need, have, rel_tol=1e-9, abs_tol=1e-9):
            raise InsufficientBalance(
                f"Not enough balance. Available balance at {self.name} for {base} is {have} but you're trying to "
                f"sell {need}")

    def on_order_execution(self, order) -> None:
        sym = order.symbol
        if order.side == 'sell':
            if order.type == 'STOP':
                self.stop_orders_sum[sym] = subtract_floats(self.stop_orders_sum[sym], abs(order.qty))
            elif order.type == 'LIMIT':
                self.limit_orders_sum[sym] = subtract_floats(self.limit_orders_sum[sym], abs(order.qty))
        base = jh.base_asset(sym)
        cur = self.settlement_currency
        if order.side == 'buy':
            submitted = (order.vars or {}).get('submitted_price', order.price)
            if submitted != order.price:
                self.assets[cur] = sum_floats(self.assets[cur], abs(order.qty) * (submitted - order.price))
            self.assets[base] = sum_floats(self.assets[base], abs(order.qty) * (1 - self.fee_rate))
        else:
            have = self.assets[base]
            qty = abs(have) if abs(order.qty) > have else abs(order.qty)
            self.assets[cur] = sum_floats(self.assets[cur], (qty * order.price) * (1 - self.fee_rate))
            self.assets[base] = subtract_floats(self.assets[base], qty)

    def on_order_cancellation(self, order) -> None:
        sym = order.symbol
        if order.side == 'buy':
            cur = self.settlement_currency
            self.assets[cur] = sum_floats(self.assets[cur], abs(order.qty) * order.price)
        elif order.type == 'STOP':
            self.stop_orders_sum[sym] = subtract_floats(self.stop_orders_sum[sym], abs(order.qty))
        elif order.type == 'LIMIT':
            self.limit_orders_sum[sym] = subtract_floats(self.limit_orders_sum[sym], abs(order.qty))
