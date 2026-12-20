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
"""jesse.exchanges: the Sandbox driver that turns order calls into simulated orders.

cancel_all_orders also empties the symbol's order list (store.orders.storage), as jesse's Sandbox does outside unit
tests."""
from typing import List

import jesse.helpers as jh
from jesse.services import order_service
from jesse.store import store


class Exchange:
    def __init__(self) -> None:
        self.name = None


class Sandbox(Exchange):
    def __init__(self, name='Sandbox'):
        super().__init__()
        self.name = name

    def _order(self, symbol, qty, price, side, reduce_only, kind):
        return order_service.create_order({'id': jh.generate_unique_id(), 'symbol': symbol, 'exchange': self.name,
                                           'side': side, 'type': kind, 'reduce_only': reduce_only,
                                           'qty': jh.prepare_qty(qty, side), 'price': price})

    def market_order(self, symbol, qty, current_price, side, reduce_only):
        return self._order(symbol, qty, current_price, side, reduce_only, 'MARKET')

    def limit_order(self, symbol, qty, price, side, reduce_only):
        return self._order(symbol, qty, price, side, reduce_only, 'LIMIT')

    def stop_order(self, symbol, qty, price, side, reduce_only):
        return self._order(symbol, qty, price, side, reduce_only, 'STOP')

    def cancel_all_orders(self, symbol) -> List:
        canceled = []
        for o in store.orders.get_active_orders(self.name, symbol):
            order_service.cancel_order(o)
            canceled.append(o)
        store.orders.storage[f'{self.name}-{symbol}'].clear()
        return canceled

    def cancel_order(self, symbol, order_id) -> None:
        order_service.cancel_order(store.orders.get_order_by_id(self.name, symbol, order_id))
