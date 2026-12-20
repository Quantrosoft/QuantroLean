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
"""A position on one exchange-symbol: signed qty, entry price, current price and the values derived from them.

Backtest view: the minimum qty is 0, the mark price is the current price and the funding rate 0."""
import numpy as np


class Position:
    id = None
    entry_price = None
    exit_price = None
    current_price = None
    qty = 0
    previous_qty = 0
    opened_at = None
    closed_at = None
    _mark_price = None
    _funding_rate = None
    _next_funding_timestamp = None
    _liquidation_price = None
    exchange_name = None
    exchange = None
    symbol = None
    strategy = None
    _min_qty = 0
    _min_notional_size = 0

    def __init__(self, attributes: dict = None) -> None:
        for a, v in (attributes or {}).items():
            setattr(self, a, v)

    @property
    def mark_price(self) -> float:
        return self.current_price

    @property
    def funding_rate(self) -> float:
        return 0

    @property
    def next_funding_timestamp(self):
        return None

    @property
    def value(self) -> float:
        if self.is_close:
            return 0
        if self.current_price is None:
            return None
        return abs(self.current_price * self.qty)

    @property
    def type(self) -> str:
        if self.qty > 0:
            return 'long'
        if self.qty < 0:
            return 'short'
        return 'close'

    @property
    def pnl_percentage(self) -> float:
        return self.roi

    @property
    def roi(self) -> float:
        pnl = self.pnl
        return 0 if pnl == 0 else pnl / self.total_cost * 100

    @property
    def total_cost(self) -> float:
        if self.is_close:
            return np.nan
        cost = self.entry_price * abs(self.qty)
        return cost / self.leverage if self.strategy else cost

    @property
    def leverage(self):
        if self.exchange_type == 'spot':
            return 1
        return self.strategy.leverage if self.strategy else np.nan

    @property
    def exchange_type(self) -> str:
        return self.exchange.type

    @property
    def entry_margin(self) -> float:
        return self.total_cost

    @property
    def pnl(self) -> float:
        if abs(self.qty) < 0 or self.entry_price is None:
            return 0
        value = self.value
        if value is None:
            return 0
        diff = value - abs(self.entry_price * self.qty)
        return -diff if self.type == 'short' else diff

    @property
    def is_open(self) -> bool:
        return self.type != 'close'

    @property
    def is_close(self) -> bool:
        return self.type == 'close'

    @property
    def is_long(self) -> bool:
        return self.qty > 0

    @property
    def is_short(self) -> bool:
        return self.qty < 0

    @property
    def mode(self) -> str:
        if self.exchange.type == 'spot':
            return 'spot'
        if self.exchange.type == 'margin':
            return 'cross'
        return self.exchange.futures_leverage_mode

    @property
    def liquidation_price(self):
        if self.is_close:
            return np.nan
        mode = self.mode
        if mode in ('cross', 'spot'):
            return np.nan
        if mode == 'isolated':
            if self.type == 'long':
                return self.entry_price * (1 - self._initial_margin_rate + 0.004)
            if self.type == 'short':
                return self.entry_price * (1 + self._initial_margin_rate - 0.004)
            return np.nan
        raise ValueError

    @property
    def _initial_margin_rate(self) -> float:
        return 1 / self.leverage

    @property
    def bankruptcy_price(self):
        if self.type == 'long':
            return self.entry_price * (1 - self._initial_margin_rate)
        if self.type == 'short':
            return self.entry_price * (1 + self._initial_margin_rate)
        return np.nan

    @property
    def to_dict(self):
        return {'entry_price': self.entry_price, 'qty': self.qty, 'current_price': self.current_price,
                'value': self.value, 'type': self.type, 'exchange': self.exchange_name, 'pnl': self.pnl,
                'pnl_percentage': self.pnl_percentage, 'leverage': self.leverage,
                'liquidation_price': self.liquidation_price, 'bankruptcy_price': self.bankruptcy_price,
                'mode': self.mode}

    @property
    def _can_mutate_qty(self):
        return True
