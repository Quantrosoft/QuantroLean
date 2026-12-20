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
"""A trade from opening to closing: its executed orders as (qty, price) rows per side and the figures from them."""
import numpy as np

import jesse.helpers as jh
from jesse.libs.dynamic_numpy_array import DynamicNumpyArray

_FIELDS = ('id', 'session_id', 'strategy_name', 'symbol', 'exchange', 'type', 'timeframe', 'opened_at', 'closed_at',
           'leverage', 'created_at', 'updated_at', 'session_mode', 'soft_deleted_at')


class ClosedTrade:
    def __init__(self, attributes: dict = None, **kwargs) -> None:
        for f in _FIELDS:
            setattr(self, f, None)
        for a, v in (attributes or {}).items():
            setattr(self, a, v)
        for a, v in kwargs.items():
            setattr(self, a, v)
        self.buy_orders = DynamicNumpyArray((10, 2))
        self.sell_orders = DynamicNumpyArray((10, 2))
        self.orders = []

    def _dict(self) -> dict:
        return {'id': self.id, 'strategy_name': jh.get_class_name(self.strategy_name), 'symbol': self.symbol,
                'exchange': self.exchange, 'type': self.type, 'entry_price': self.entry_price,
                'exit_price': self.exit_price, 'qty': self.qty, 'fee': self.fee, 'size': self.size, 'PNL': self.pnl,
                'PNL_percentage': self.pnl_percentage, 'holding_period': self.holding_period,
                'opened_at': self.opened_at, 'closed_at': self.closed_at}

    @property
    def to_json(self) -> dict:
        return self._dict()

    @property
    def to_dict(self) -> dict:
        d = self._dict()
        order = ('id', 'strategy_name', 'symbol', 'exchange', 'type', 'entry_price', 'exit_price', 'qty', 'opened_at',
                 'closed_at', 'fee', 'size', 'PNL', 'PNL_percentage', 'holding_period')
        return {k: d[k] for k in order}

    @property
    def to_dict_with_orders(self) -> dict:
        d = self.to_dict
        d['orders'] = [o.to_dict for o in self.orders]
        return d

    @property
    def fee(self) -> float:
        return sum(o.fee or 0 for o in self.orders)

    @property
    def size(self) -> float:
        return self.qty * self.entry_price

    @property
    def pnl(self) -> float:
        qty = self.exit_qty if self.is_spot else abs(self.qty)
        profit = qty * (self.exit_price - self.entry_price)
        if self.type == 'short':
            profit *= -1
        return profit - self.fee

    @property
    def pnl_percentage(self) -> float:
        return self.roi

    @property
    def roi(self) -> float:
        return self.pnl / self.total_cost * 100

    @property
    def total_cost(self) -> float:
        return self.entry_price * abs(self.qty) / self.leverage

    @property
    def holding_period(self):
        if self.closed_at is None:
            return None
        return (self.closed_at - self.opened_at) / 1000

    @property
    def is_long(self) -> bool:
        return self.type == 'long'

    @property
    def is_short(self) -> bool:
        return self.type == 'short'

    @property
    def is_spot(self) -> bool:
        return jh.get_config(f'env.exchanges.{self.exchange}.type') == 'spot'

    def _entry_rows(self):
        if self.is_long:
            return self.buy_orders[:]
        if self.is_short:
            return self.sell_orders[:]
        return None

    def _exit_rows(self):
        if self.is_long:
            return self.sell_orders[:]
        if self.is_short:
            return self.buy_orders[:]
        return None

    @property
    def qty(self) -> float:
        rows = self._entry_rows()
        return 0.0 if rows is None else rows[:, 0].sum()

    @property
    def exit_qty(self) -> float:
        rows = self._exit_rows()
        return 0.0 if rows is None else rows[:, 0].sum()

    @staticmethod
    def _avg(rows) -> float:
        if rows is None:
            return np.nan
        q = rows[:, 0].sum()
        if q == 0:
            return np.nan
        return (rows[:, 0] * rows[:, 1]).sum() / q

    @property
    def entry_price(self) -> float:
        return self._avg(self._entry_rows())

    @property
    def exit_price(self) -> float:
        return self._avg(self._exit_rows())

    @property
    def current_qty(self) -> float:
        from jesse.utils import sum_floats
        qty = 0.0
        for o in sorted((o for o in self.orders if o.status == 'EXECUTED'), key=lambda o: o.executed_at):
            qty = sum_floats(qty, o.filled_qty)
        return qty

    @property
    def is_open(self) -> bool:
        return self.opened_at is not None
