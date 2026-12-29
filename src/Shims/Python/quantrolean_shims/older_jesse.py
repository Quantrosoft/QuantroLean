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
"""[OLDER-JESSE] strategies written for an older jesse than 3.7.7, or for none at all, in the words of 3.7.7:
- self.capital is the balance (3.7.7 refuses the name); both answer in __init__ already, with the starting balance;
- self.leverage = 10 is no error: the leverage stays the one of the exchange settings;
- prepare(self) runs before each candle, as before(self) does;
- on_close_position(self, order) without the closed trade is called with the order alone;
- risk_to_qty / size_to_qty(..., self.fee_rate) in the place that is the precision today: a precision below 1 is a fee;
- self.metrics before the first closed trade answers "not a number" for what it does not hold;
- jesse.utils.timestamp_to_time is the one of jesse.helpers.
The worker run_jesse.py installs this for the shim only, never for the reference."""
import functools
import inspect
import math


class _Numbers(dict):
    def __missing__(self, key):
        return math.nan


def _fee_or_precision(function):
    place = list(inspect.signature(function).parameters).index("precision")

    @functools.wraps(function)
    def call(*args, **named):
        given = args[place] if len(args) > place else named.get("precision")
        if isinstance(given, float) and 0 <= given < 1 and "fee_rate" not in named and len(args) <= place + 1:
            args = args[:place]
            named.pop("precision", None)
            named["fee_rate"] = given
        return function(*args, **named)
    return call


def install(start: float) -> None:
    import jesse.helpers as helpers
    from jesse import utils
    from jesse.strategies import Strategy
    leverage, metrics, balance = Strategy.leverage, Strategy.metrics, Strategy.balance

    def current(self):
        return 1 if self.position is None else leverage.fget(self)     # asked for in __init__
    Strategy.balance = property(lambda self: start if self.position is None else balance.fget(self))
    Strategy.capital = property(lambda self: self.balance)
    Strategy.leverage = property(current, lambda self, value: None)
    Strategy.metrics = property(lambda self: _Numbers(metrics.fget(self) or {}))
    for name in ("risk_to_qty", "size_to_qty"):
        setattr(utils, name, _fee_or_precision(getattr(utils, name)))
    if not hasattr(utils, "timestamp_to_time"):
        utils.timestamp_to_time = helpers.timestamp_to_time


def hooks(cls) -> None:
    """a class with prepare(self), and one whose on_close_position takes the order alone"""
    if callable(getattr(cls, "prepare", None)):
        before = cls.before

        def prepared(self):
            self.prepare()
            before(self)
        cls.before = prepared
    own = cls.on_close_position
    try:
        inspect.signature(own).bind(None, None, None)
    except TypeError:
        cls.on_close_position = lambda self, order, closed_trade=None: own(self, order)
