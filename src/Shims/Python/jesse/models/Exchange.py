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
"""Base of the simulated exchange accounts: assets per currency and the open-order books used for margin."""
from abc import ABC, abstractmethod

import jesse.helpers as jh
from jesse.info import exchange_info
from jesse.libs import DynamicNumpyArray
from jesse.routes import router


class Exchange(ABC):
    def __init__(self, name: str, starting_balance: float, fee_rate: float, exchange_type: str):
        self.assets = {}
        self.temp_reduced_amount = {}
        self.starting_assets = {}
        self.available_assets = {}
        self.fee_rate = fee_rate
        self.vars = {}
        self.buy_orders = {}
        self.sell_orders = {}
        self.name = name
        self.type = exchange_type.lower()
        self.starting_balance = starting_balance
        routes = router.routes
        if self.name in exchange_info and 'settlement_currency' in exchange_info[self.name]:
            self.settlement_currency = exchange_info[self.name]['settlement_currency']
        else:
            self.settlement_currency = jh.quote_asset(routes[0].symbol)
        cur = self.settlement_currency
        for r in routes:
            base = jh.base_asset(r.symbol)
            self.buy_orders[base] = DynamicNumpyArray((10, 2))
            self.sell_orders[base] = DynamicNumpyArray((10, 2))
            self.assets[base] = 0.0
            self.assets[cur] = starting_balance
            self.temp_reduced_amount[base] = 0.0
            self.temp_reduced_amount[cur] = 0.0
            self.starting_assets[base] = 0.0
            self.starting_assets[cur] = starting_balance
            self.available_assets[base] = 0.0
            self.available_assets[cur] = starting_balance

    @property
    def is_spot(self) -> bool:
        return self.type == 'spot'

    @property
    def uses_margin_accounting(self) -> bool:
        return self.type in ('futures', 'margin')

    @property
    @abstractmethod
    def wallet_balance(self) -> float:
        pass

    @property
    @abstractmethod
    def available_margin(self) -> float:
        pass

    @abstractmethod
    def on_order_submission(self, order) -> None:
        pass

    @abstractmethod
    def on_order_execution(self, order) -> None:
        pass

    @abstractmethod
    def on_order_cancellation(self, order) -> None:
        pass
