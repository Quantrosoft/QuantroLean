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
"""zipline.finance.controls: trading controls (checked per order) and account controls (checked per session).

[ZIP-CONTROLS] a violated control raises TradingControlViolation / AccountControlViolation naming the control as
ClassName({its arguments}) - LongOnly({}), MaxOrderCount({'max_count': 1}), MaxLeverage({'max_leverage': 0.5})
(probe 12)."""
import abc
import logging

import pandas as pd

from ..errors import AccountControlViolation, TradingControlViolation

log = logging.getLogger("TradingControl")


class TradingControl(metaclass=abc.ABCMeta):
    def __init__(self, on_error, **kwargs):
        self.on_error = on_error
        self.__fail_args = kwargs

    @abc.abstractmethod
    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        raise NotImplementedError

    def _constraint_msg(self, metadata):
        constraint = repr(self)
        if metadata:
            constraint = "{constraint} (Metadata: {metadata})".format(constraint=constraint, metadata=metadata)
        return constraint

    def handle_violation(self, asset, amount, datetime, metadata=None):
        constraint = self._constraint_msg(metadata)
        if self.on_error == "fail":
            raise TradingControlViolation(asset=asset, amount=amount, datetime=datetime, constraint=constraint)
        elif self.on_error == "log":
            log.error("Order for %s shares of %s at %s violates trading constraint %s", amount, asset, datetime,
                      constraint)

    def __repr__(self):
        return "{name}({attrs})".format(name=self.__class__.__name__, attrs=self.__fail_args)


class MaxOrderCount(TradingControl):
    def __init__(self, on_error, max_count):
        super().__init__(on_error, max_count=max_count)
        self.orders_placed = 0
        self.max_count = max_count
        self.current_date = None

    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        algo_date = algo_datetime.date()
        if self.current_date and self.current_date != algo_date:
            self.orders_placed = 0
        self.current_date = algo_date
        if self.orders_placed >= self.max_count:
            self.handle_violation(asset, amount, algo_datetime)
        self.orders_placed += 1


class RestrictedListOrder(TradingControl):
    def __init__(self, on_error, restrictions):
        super().__init__(on_error)
        self.restrictions = restrictions

    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        if self.restrictions.is_restricted(asset, algo_datetime):
            self.handle_violation(asset, amount, algo_datetime)


class MaxOrderSize(TradingControl):
    def __init__(self, on_error, asset=None, max_shares=None, max_notional=None):
        super().__init__(on_error, asset=asset, max_shares=max_shares, max_notional=max_notional)
        self.asset = asset
        self.max_shares = max_shares
        self.max_notional = max_notional
        if max_shares is None and max_notional is None:
            raise ValueError("Must supply at least one of max_shares and max_notional")
        if max_shares and max_shares < 0:
            raise ValueError("max_shares cannot be negative.")
        if max_notional and max_notional < 0:
            raise ValueError("max_notional must be positive.")

    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        if self.asset is not None and self.asset != asset:
            return
        if self.max_shares is not None and abs(amount) > self.max_shares:
            self.handle_violation(asset, amount, algo_datetime)
        current_asset_price = algo_current_data.current(asset, "price")
        order_value = amount * current_asset_price
        too_much_value = self.max_notional is not None and abs(order_value) > self.max_notional
        if too_much_value:
            self.handle_violation(asset, amount, algo_datetime)


class MaxPositionSize(TradingControl):
    def __init__(self, on_error, asset=None, max_shares=None, max_notional=None):
        super().__init__(on_error, asset=asset, max_shares=max_shares, max_notional=max_notional)
        self.asset = asset
        self.max_shares = max_shares
        self.max_notional = max_notional
        if max_shares is None and max_notional is None:
            raise ValueError("Must supply at least one of max_shares and max_notional")
        if max_shares and max_shares < 0:
            raise ValueError("max_shares cannot be negative.")
        if max_notional and max_notional < 0:
            raise ValueError("max_notional must be positive.")

    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        if self.asset is not None and self.asset != asset:
            return
        current_share_count = portfolio.positions[asset].amount
        shares_post_order = current_share_count + amount
        too_many_shares = self.max_shares is not None and abs(shares_post_order) > self.max_shares
        if too_many_shares:
            self.handle_violation(asset, amount, algo_datetime)
        current_price = algo_current_data.current(asset, "price")
        value_post_order = shares_post_order * current_price
        too_much_value = self.max_notional is not None and abs(value_post_order) > self.max_notional
        if too_much_value:
            self.handle_violation(asset, amount, algo_datetime)


class LongOnly(TradingControl):
    def __init__(self, on_error):
        super().__init__(on_error)

    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        if portfolio.positions[asset].amount + amount < 0:
            self.handle_violation(asset, amount, algo_datetime)


class AssetDateBounds(TradingControl):
    def __init__(self, on_error):
        super().__init__(on_error)

    def validate(self, asset, amount, portfolio, algo_datetime, algo_current_data):
        if amount == 0:
            return
        normalized_algo_dt = pd.Timestamp(algo_datetime).normalize().tz_localize(None)
        if asset.start_date:
            normalized_start = pd.Timestamp(asset.start_date).normalize()
            if normalized_algo_dt < normalized_start:
                metadata = {"asset_start_date": normalized_start}
                self.handle_violation(asset, amount, algo_datetime, metadata=metadata)
        if asset.end_date:
            normalized_end = pd.Timestamp(asset.end_date).normalize()
            if normalized_algo_dt > normalized_end:
                metadata = {"asset_end_date": normalized_end}
                self.handle_violation(asset, amount, algo_datetime, metadata=metadata)


class AccountControl(metaclass=abc.ABCMeta):
    def __init__(self, **kwargs):
        self.__fail_args = kwargs

    @abc.abstractmethod
    def validate(self, _portfolio, _account, _algo_datetime, _algo_current_data):
        raise NotImplementedError

    def fail(self):
        raise AccountControlViolation(constraint=repr(self))

    def __repr__(self):
        return "{name}({attrs})".format(name=self.__class__.__name__, attrs=self.__fail_args)


class MaxLeverage(AccountControl):
    def __init__(self, max_leverage):
        super().__init__(max_leverage=max_leverage)
        self.max_leverage = max_leverage
        if max_leverage is None:
            raise ValueError("Must supply max_leverage")
        if max_leverage < 0:
            raise ValueError("max_leverage must be positive")

    def validate(self, _portfolio, _account, _algo_datetime, _algo_current_data):
        if _account.leverage > self.max_leverage:
            self.fail()


class MinLeverage(AccountControl):
    def __init__(self, min_leverage, deadline):
        super().__init__(min_leverage=min_leverage, deadline=deadline)
        self.min_leverage = min_leverage
        self.deadline = deadline

    def validate(self, _portfolio, account, algo_datetime, _algo_current_data):
        if algo_datetime > self.deadline and account.leverage < self.min_leverage:
            self.fail()
