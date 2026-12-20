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
"""Simulated perpetual-futures account (also the base of the margin account).

Margin reserved by an order is kept as a (qty, price) row in buy_orders / sell_orders. On execution the row
searched is (qty, vars.get('submitted_price', price)), on cancellation (qty, price); a row is found only by exact
equality (probes/jesse) and is otherwise left in place, still reducing the available margin - jesse's behaviour,
including the shared default vars of jesse.models.Order."""
import numpy as np

import jesse.helpers as jh
import jesse.services.logger as logger
from jesse.exceptions import InsufficientMargin
from jesse.models.Exchange import Exchange


def find_order_index(orders, order_array) -> int:
    hits = np.flatnonzero(np.all(np.asarray(orders, dtype=np.float64) ==
                                 np.asarray(order_array, dtype=np.float64), axis=1))
    return int(hits[0]) if len(hits) else -1


class FuturesExchange(Exchange):
    def __init__(self, name: str, starting_balance: float, fee_rate: float, futures_leverage_mode: str,
                 futures_leverage: int):
        super().__init__(name, starting_balance, fee_rate, 'futures')
        self._available_margin = 0
        self._wallet_balance = 0
        self._started_balance = 0
        self.futures_leverage_mode = futures_leverage_mode
        self.futures_leverage = futures_leverage

    @property
    def started_balance(self) -> float:
        return self.starting_assets[jh.app_currency()]

    @property
    def wallet_balance(self) -> float:
        return self.assets[self.settlement_currency]

    @property
    def available_margin(self) -> float:
        from jesse.store import store
        margin = self.wallet_balance
        spent = 0
        for asset in self.assets:
            if asset == self.settlement_currency:
                continue
            p = store.positions.get_position(self.name, f"{asset}-{self.settlement_currency}")
            if p and p.is_open:
                spent += p.total_cost
                spent -= p.pnl
            buys = self.buy_orders[asset][:]
            sells = self.sell_orders[asset][:]
            sum_buy = (buys[:, 0] * buys[:, 1]).sum()
            sum_sell = (sells[:, 0] * sells[:, 1]).sum()
            spent += max(abs(sum_buy) / self.futures_leverage, abs(sum_sell) / self.futures_leverage)
        return margin - spent

    def charge_fee(self, amount: float) -> None:
        fee = abs(amount) * self.fee_rate
        cur = self.settlement_currency
        new_balance = self.assets[cur] - fee
        if fee != 0:
            logger.info(f'Charged {round(fee, 2)} as fee. Balance for {cur} on {self.name} changed from '
                        f'{round(self.assets[cur], 2)} to {round(new_balance, 2)}')
        self.assets[cur] = new_balance

    def add_realized_pnl(self, realized_pnl: float) -> None:
        cur = self.settlement_currency
        new_balance = self.assets[cur] + realized_pnl
        logger.info(f'Added realized PNL of {round(realized_pnl, 2)}. Balance for {cur} on {self.name} changed from '
                    f'{round(self.assets[cur], 2)} to {round(new_balance, 2)}')
        self.assets[cur] = new_balance

    def on_order_submission(self, order) -> None:
        base = jh.base_asset(order.symbol)
        if not order.reduce_only:
            size = abs(order.qty * order.price) / self.futures_leverage
            if size > self.available_margin:
                raise InsufficientMargin(
                    f'Cannot submit an order with a value of ${round(order.qty * order.price)} when your available '
                    f'margin is ${round(self.available_margin)}. Consider increasing leverage number from the '
                    f'settings or reducing the order size.')
        self.available_assets[base] += order.qty
        if not order.reduce_only:
            book = self.buy_orders if order.side == 'buy' else self.sell_orders
            book[base].append(np.array([order.qty, order.price]))

    def on_order_execution(self, order) -> None:
        base = jh.base_asset(order.symbol)
        if not order.reduce_only:
            submitted = (order.vars or {}).get('submitted_price', order.price)
            book = self.buy_orders if order.side == 'buy' else self.sell_orders
            idx = find_order_index(book[base].array, np.array([order.qty, submitted]))
            if idx != -1:
                book[base].delete(idx, axis=0)

    def on_order_cancellation(self, order) -> None:
        base = jh.base_asset(order.symbol)
        self.available_assets[base] -= order.qty
        if not order.reduce_only:
            book = self.buy_orders if order.side == 'buy' else self.sell_orders
            idx = find_order_index(book[base].array, np.array([order.qty, order.price]))
            if idx != -1:
                book[base].delete(idx, axis=0)
