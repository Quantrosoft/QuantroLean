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
"""Orders per exchange-symbol (store.orders): all orders of the current trade and the active ones."""
from typing import List


class OrdersState:
    def __init__(self) -> None:
        self.to_execute = []
        self.storage = {}
        self.active_storage = {}

    def reset(self) -> None:
        for key in self.storage:
            self.storage[key].clear()
            self.active_storage[key].clear()

    def reset_trade_orders(self, exchange: str, symbol: str) -> None:
        key = f'{exchange}-{symbol}'
        self.storage[key] = []
        self.active_storage[key] = []

    def add_order(self, order) -> None:
        key = f'{order.exchange}-{order.symbol}'
        self.storage[key].append(order)
        self.active_storage[key].append(order)

    def remove_order(self, order) -> None:
        key = f'{order.exchange}-{order.symbol}'
        self.storage[key] = [o for o in self.storage[key] if o.id != order.id]
        self.active_storage[key] = [o for o in self.active_storage[key] if o.id != order.id]

    def get_orders(self, exchange, symbol) -> List:
        return self.storage.get(f'{exchange}-{symbol}', [])

    def get_active_orders(self, exchange, symbol) -> List:
        return self.active_storage.get(f'{exchange}-{symbol}', [])

    def get_all_orders(self, exchange: str) -> List:
        return [o for key in self.storage for o in self.storage[key] if o.exchange == exchange]

    def count_all_active_orders(self) -> int:
        return sum(1 for key in self.active_storage for o in self.active_storage[key] if o.is_active)

    def count_active_orders(self, exchange: str, symbol: str) -> int:
        return sum(bool(o.is_active) for o in self.get_active_orders(exchange, symbol))

    def count(self, exchange: str, symbol: str) -> int:
        return len(self.get_orders(exchange, symbol))

    def get_order_by_id(self, exchange: str, symbol: str, id: str, use_exchange_id: bool = False):
        orders = self.storage[f'{exchange}-{symbol}']
        if use_exchange_id:
            return next((o for o in orders if o.exchange_id == id), None)
        id = str(id) if id is not None else ''
        if id == '':
            return None
        return next((o for o in reversed(orders) if id in str(o.id)), None)
