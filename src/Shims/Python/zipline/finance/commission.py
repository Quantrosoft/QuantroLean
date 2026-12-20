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
"""zipline.finance.commission: commission models."""
from abc import abstractmethod
from collections import defaultdict

from ..assets._assets import Equity, Future
from ..finance.constants import FUTURE_EXCHANGE_FEES_BY_SYMBOL
from ..finance.shared import AllowedAssetMarker, FinancialModelMeta, FutureSlippageModel  # noqa: F401
from ..utils.dummy import DummyMapping

DEFAULT_PER_SHARE_COST = 0.001
DEFAULT_PER_CONTRACT_COST = 0.85
DEFAULT_PER_DOLLAR_COST = 0.0015
DEFAULT_MINIMUM_COST_PER_EQUITY_TRADE = 0.0
DEFAULT_MINIMUM_COST_PER_FUTURE_TRADE = 0.0


class CommissionModel(metaclass=FinancialModelMeta):
    allowed_asset_types = (Equity, Future)

    @abstractmethod
    def calculate(self, order, transaction):
        raise NotImplementedError("calculate")


class NoCommission(CommissionModel):
    @staticmethod
    def calculate(order, transaction):
        return 0.0


class EquityCommissionModel(CommissionModel, metaclass=FinancialModelMeta):
    allowed_asset_types = (Equity,)


class FutureCommissionModel(CommissionModel, metaclass=FinancialModelMeta):
    allowed_asset_types = (Future,)


def calculate_per_unit_commission(order, transaction, cost_per_unit, initial_commission, min_trade_cost):
    additional_commission = abs(transaction.amount * cost_per_unit)
    if order.commission == 0:
        return max(min_trade_cost, additional_commission + initial_commission)
    per_unit_total = abs(order.filled * cost_per_unit) + additional_commission + initial_commission
    if per_unit_total < min_trade_cost:
        return 0
    return per_unit_total - order.commission


class PerShare(EquityCommissionModel):
    def __init__(self, cost=DEFAULT_PER_SHARE_COST, min_trade_cost=DEFAULT_MINIMUM_COST_PER_EQUITY_TRADE):
        self.cost_per_share = float(cost)
        self.min_trade_cost = min_trade_cost or 0

    def __repr__(self):
        return "{class_name}(cost_per_share={cost_per_share}, min_trade_cost={min_trade_cost})".format(
            class_name=self.__class__.__name__, cost_per_share=self.cost_per_share,
            min_trade_cost=self.min_trade_cost)

    def calculate(self, order, transaction):
        return calculate_per_unit_commission(order=order, transaction=transaction, cost_per_unit=self.cost_per_share,
                                             initial_commission=0, min_trade_cost=self.min_trade_cost)


class PerContract(FutureCommissionModel):
    def __init__(self, cost, exchange_fee, min_trade_cost=DEFAULT_MINIMUM_COST_PER_FUTURE_TRADE):
        if isinstance(cost, (int, float)):
            self._cost_per_contract = DummyMapping(float(cost))
        else:
            self._cost_per_contract = defaultdict(lambda: DEFAULT_PER_CONTRACT_COST, **cost)
        if isinstance(exchange_fee, (int, float)):
            self._exchange_fee = DummyMapping(float(exchange_fee))
        else:
            self._exchange_fee = exchange_fee
        self.min_trade_cost = min_trade_cost or 0

    def __repr__(self):
        if isinstance(self._cost_per_contract, DummyMapping):
            cost_per_contract = self._cost_per_contract["dummy key"]
        else:
            cost_per_contract = "<varies>"
        if isinstance(self._exchange_fee, DummyMapping):
            exchange_fee = self._exchange_fee["dummy key"]
        else:
            exchange_fee = "<varies>"
        return "{class_name}(cost_per_contract={cost_per_contract}, exchange_fee={exchange_fee}, " \
               "min_trade_cost={min_trade_cost})".format(class_name=self.__class__.__name__,
                                                         cost_per_contract=cost_per_contract,
                                                         exchange_fee=exchange_fee,
                                                         min_trade_cost=self.min_trade_cost)

    def calculate(self, order, transaction):
        root_symbol = order.asset.root_symbol
        cost_per_contract = self._cost_per_contract[root_symbol]
        exchange_fee = self._exchange_fee[root_symbol]
        return calculate_per_unit_commission(order=order, transaction=transaction, cost_per_unit=cost_per_contract,
                                             initial_commission=exchange_fee, min_trade_cost=self.min_trade_cost)


class PerTrade(CommissionModel):
    def __init__(self, cost=0.0):
        self.cost = float(cost)

    def __repr__(self):
        return "{class_name}(cost_per_trade={cost})".format(class_name=self.__class__.__name__, cost=self.cost)

    def calculate(self, order, transaction):
        if order.commission == 0:
            return self.cost
        return 0.0


class PerFutureTrade(PerContract):
    def __init__(self, cost=0.0):
        super().__init__(cost=0, exchange_fee=cost, min_trade_cost=0)
        self._cost_per_trade = self._exchange_fee

    def __repr__(self):
        if isinstance(self._cost_per_trade, DummyMapping):
            cost_per_trade = self._cost_per_trade["dummy key"]
        else:
            cost_per_trade = "<varies>"
        return "{class_name}(cost_per_trade={cost_per_trade})".format(class_name=self.__class__.__name__,
                                                                      cost_per_trade=cost_per_trade)


class PerDollar(EquityCommissionModel):
    def __init__(self, cost=DEFAULT_PER_DOLLAR_COST):
        self.cost_per_dollar = float(cost)

    def __repr__(self):
        return "{class_name}(cost_per_dollar={cost})".format(class_name=self.__class__.__name__,
                                                             cost=self.cost_per_dollar)

    def calculate(self, order, transaction):
        cost_per_share = transaction.price * self.cost_per_dollar
        return abs(transaction.amount) * cost_per_share


__all__ = ["CommissionModel", "NoCommission", "EquityCommissionModel", "FutureCommissionModel", "PerShare",
           "PerContract", "PerTrade", "PerFutureTrade", "PerDollar", "calculate_per_unit_commission",
           "FUTURE_EXCHANGE_FEES_BY_SYMBOL"]
