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
"""zipline.finance.execution: the order styles and the rounding of limit and stop prices."""
import abc
from sys import float_info

from numpy import isfinite

from ..errors import BadOrderParameters
from ..utils import math_utils as zp_math
from ..utils.compat import consistent_round


class ExecutionStyle(metaclass=abc.ABCMeta):
    _exchange = None

    @abc.abstractmethod
    def get_limit_price(self, is_buy):
        raise NotImplementedError

    @abc.abstractmethod
    def get_stop_price(self, is_buy):
        raise NotImplementedError

    @property
    def exchange(self):
        return self._exchange


class MarketOrder(ExecutionStyle):
    def __init__(self, exchange=None):
        self._exchange = exchange

    def get_limit_price(self, _is_buy):
        return None

    def get_stop_price(self, _is_buy):
        return None


class LimitOrder(ExecutionStyle):
    def __init__(self, limit_price, asset=None, exchange=None):
        check_stoplimit_prices(limit_price, "limit")
        self.limit_price = limit_price
        self._exchange = exchange
        self.asset = asset

    def get_limit_price(self, is_buy):
        return asymmetric_round_price(self.limit_price, is_buy,
                                      tick_size=(0.01 if self.asset is None else self.asset.tick_size))

    def get_stop_price(self, _is_buy):
        return None


class StopOrder(ExecutionStyle):
    def __init__(self, stop_price, asset=None, exchange=None):
        check_stoplimit_prices(stop_price, "stop")
        self.stop_price = stop_price
        self._exchange = exchange
        self.asset = asset

    def get_limit_price(self, _is_buy):
        return None

    def get_stop_price(self, is_buy):
        return asymmetric_round_price(self.stop_price, not is_buy,
                                      tick_size=(0.01 if self.asset is None else self.asset.tick_size))


class StopLimitOrder(ExecutionStyle):
    def __init__(self, limit_price, stop_price, asset=None, exchange=None):
        check_stoplimit_prices(limit_price, "limit")
        check_stoplimit_prices(stop_price, "stop")
        self.limit_price = limit_price
        self.stop_price = stop_price
        self._exchange = exchange
        self.asset = asset

    def get_limit_price(self, is_buy):
        return asymmetric_round_price(self.limit_price, is_buy,
                                      tick_size=(0.01 if self.asset is None else self.asset.tick_size))

    def get_stop_price(self, is_buy):
        return asymmetric_round_price(self.stop_price, not is_buy,
                                      tick_size=(0.01 if self.asset is None else self.asset.tick_size))


def asymmetric_round_price(price, prefer_round_down, tick_size, diff=0.95):
    """round price to the tick: towards the trader's favour unless the price is within (1 - diff) of a tick of the
    other way (a buy limit and a sell stop round down, a sell limit and a buy stop up)"""
    precision = zp_math.number_of_decimal_places(tick_size)
    multiplier = int(tick_size * (10 ** precision))
    diff -= 0.5
    diff *= 10 ** -precision
    diff *= multiplier
    epsilon = float_info.epsilon * 10
    diff = diff - epsilon
    rounded = tick_size * consistent_round((price - (diff if prefer_round_down else -diff)) / tick_size)
    if zp_math.tolerant_equals(rounded, 0.0):
        return 0.0
    return rounded


def check_stoplimit_prices(price, label):
    try:
        if not isfinite(price):
            raise BadOrderParameters(msg="Attempted to place an order with a {} price of {}.".format(label, price))
    except TypeError:
        raise BadOrderParameters(msg="Attempted to place an order with a {} price of {}.".format(label, type(price)))
    if price < 0:
        raise BadOrderParameters(msg="Can't place a {} order with a negative price.".format(label))
