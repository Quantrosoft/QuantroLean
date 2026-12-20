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
"""zipline.protocol: the objects an algorithm reads - Portfolio, Account, Position(s), Event."""
from enum import IntEnum
from warnings import warn

import pandas as pd

from ._protocol import BarData  # noqa: F401
from .assets._assets import Asset


def _enum(option, *options):
    """a namedtuple of the given names numbered from 0"""
    from collections import namedtuple
    options = (option,) + options
    return namedtuple("Enum", options)(*range(len(options)))


class MutableView:
    """a mutable view over an object"""
    __slots__ = ("_mutable_view_ob",)

    def __init__(self, ob):
        object.__setattr__(self, "_mutable_view_ob", ob)

    def __getattr__(self, attr):
        return getattr(self._mutable_view_ob, attr)

    def __setattr__(self, attr, value):
        vars(self._mutable_view_ob)[attr] = value

    def __repr__(self):
        return "%s(%r)" % (type(self).__name__, self._mutable_view_ob)


DATASOURCE_TYPE = _enum("AS_TRADED_EQUITY", "MERGER", "SPLIT", "DIVIDEND", "TRADE", "TRANSACTION", "ORDER",
                       "EMPTY", "DONE", "CUSTOM", "BENCHMARK", "COMMISSION", "CLOSE_POSITION")

DIVIDEND_FIELDS = ["declared_date", "ex_date", "gross_amount", "net_amount", "pay_date", "payment_sid", "ratio",
                   "sid"]
DIVIDEND_PAYMENT_FIELDS = ["id", "payment_sid", "cash_amount", "share_count"]


class Event:
    def __init__(self, initial_values=None):
        if initial_values:
            self.__dict__.update(initial_values)

    def keys(self):
        return self.__dict__.keys()

    def __eq__(self, other):
        return hasattr(other, "__dict__") and self.__dict__ == other.__dict__

    def __contains__(self, name):
        return name in self.__dict__

    def __repr__(self):
        return "Event({0})".format(self.__dict__)

    def to_series(self, index=None):
        return pd.Series(self.__dict__, index=index)


class Order(Event):
    pass


class Portfolio:
    """the algorithm's portfolio: cash, value, positions, pnl and returns since the start"""

    def __init__(self, start_date=None, capital_base=0.0):
        self_ = MutableView(self)
        self_.cash_flow = 0.0
        self_.starting_cash = capital_base
        self_.portfolio_value = capital_base
        self_.pnl = 0.0
        self_.returns = 0.0
        self_.cash = capital_base
        self_.positions = Positions()
        self_.start_date = start_date
        self_.positions_value = 0.0
        self_.positions_exposure = 0.0

    @property
    def capital_used(self):
        return self.cash_flow

    def __setattr__(self, attr, value):
        raise AttributeError("cannot mutate Portfolio objects")

    def __repr__(self):
        return "Portfolio({0})".format(self.__dict__)

    @property
    def current_portfolio_weights(self):
        position_values = pd.Series({asset: (position.last_sale_price * position.amount * asset.price_multiplier)
                                     for asset, position in self.positions.items()}, dtype=float)
        return position_values / self.portfolio_value


class Account:
    """the account values of the algorithm"""

    def __init__(self):
        self_ = MutableView(self)
        self_.settled_cash = 0.0
        self_.accrued_interest = 0.0
        self_.buying_power = float("inf")
        self_.equity_with_loan = 0.0
        self_.total_positions_value = 0.0
        self_.total_positions_exposure = 0.0
        self_.regt_equity = 0.0
        self_.regt_margin = float("inf")
        self_.initial_margin_requirement = 0.0
        self_.maintenance_margin_requirement = 0.0
        self_.available_funds = 0.0
        self_.excess_liquidity = 0.0
        self_.cushion = 0.0
        self_.day_trades_remaining = float("inf")
        self_.leverage = 0.0
        self_.net_leverage = 0.0
        self_.net_liquidation = 0.0

    def __setattr__(self, attr, value):
        raise AttributeError("cannot mutate Account objects")

    def __repr__(self):
        return "Account({0})".format(self.__dict__)


class InnerPosition:
    """the mutable state of one position"""
    __slots__ = ("asset", "amount", "cost_basis", "last_sale_price", "last_sale_date")

    def __init__(self, asset, amount=0, cost_basis=0.0, last_sale_price=0.0, last_sale_date=None):
        self.asset = asset
        self.amount = amount
        self.cost_basis = cost_basis
        self.last_sale_price = last_sale_price
        self.last_sale_date = last_sale_date

    def __repr__(self):
        return ("InnerPosition(asset=%r, amount=%r, cost_basis=%r, last_sale_price=%r, last_sale_date=%r)"
                % (self.asset, self.amount, self.cost_basis, self.last_sale_price, self.last_sale_date))


class Position:
    """a read-only view of one position"""
    __slots__ = ("_underlying_position",)

    def __init__(self, underlying_position):
        object.__setattr__(self, "_underlying_position", underlying_position)

    def __getattr__(self, attr):
        return getattr(self._underlying_position, attr)

    def __setattr__(self, attr, value):
        raise AttributeError("cannot mutate Position objects")

    @property
    def sid(self):
        return self.asset

    def __repr__(self):
        return "Position(%r)" % {k: getattr(self, k) for k in ("asset", "amount", "cost_basis", "last_sale_price",
                                                               "last_sale_date")}


class _DeprecatedSidLookupPosition:
    def __init__(self, sid):
        self.sid = sid
        self.amount = 0
        self.cost_basis = 0.0
        self.last_sale_price = 0.0
        self.last_sale_date = None

    def __repr__(self):
        return "_DeprecatedSidLookupPosition({0})".format(self.__dict__)

    def __getitem__(self, key):
        warn("position['{0}'] is deprecated. Use position.{0} instead.".format(key), stacklevel=2)
        return getattr(self, key)


class Positions(dict):
    """the open positions by asset; an asset without a position reads as an empty one"""

    def __missing__(self, key):
        if isinstance(key, Asset):
            return Position(InnerPosition(key))
        elif isinstance(key, int):
            warn("Referencing positions by integer is deprecated. Use an asset instead.")
        else:
            warn("Position lookup expected a value of type Asset but got {0} instead.".format(type(key).__name__))
        return _DeprecatedSidLookupPosition(key)
