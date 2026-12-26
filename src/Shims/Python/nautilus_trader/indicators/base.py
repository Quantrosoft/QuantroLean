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
"""nautilus_trader.indicators.base: the Indicator base class.

[INDICATORS] Measured on nautilus_trader 1.231.0 (spec29: every indicator fed 45 bars, 12 quotes and 12 trades, every
public attribute after each step): str and repr are "<class name>(<params joined by ', '>)", enum parameters by their
name; reset() clears has_inputs and initialized and calls _reset(), which a subclass must provide; a handler the
subclass does not override raises NotImplementedError("Cannot handle <data repr>: method `<handler>` not implemented in
subclass")."""


__path__ = []      # [MOVED-MODULES] older programs import base.indicator


class Indicator:
    """the base of every indicator: params, name, has_inputs, initialized, the three handlers and reset"""

    def __init__(self, params: list):
        self._params = list(params) if params is not None else []
        self._has_inputs = False
        self._initialized = False

    def __repr__(self) -> str:
        return f"{self.name}({self._params_str()})"

    __str__ = __repr__

    def _params_str(self) -> str:
        return ", ".join(str(getattr(p, "name", p)) if _is_enum(p) else str(p) for p in self._params)

    @property
    def name(self) -> str:
        return type(self).__name__

    @property
    def has_inputs(self) -> bool:
        return self._has_inputs

    @property
    def initialized(self) -> bool:
        return self._initialized

    def handle_quote_tick(self, tick):
        raise NotImplementedError(f"Cannot handle {tick!r}: method `handle_quote_tick` not implemented in subclass")

    def handle_trade_tick(self, tick):
        raise NotImplementedError(f"Cannot handle {tick!r}: method `handle_trade_tick` not implemented in subclass")

    def handle_bar(self, bar):
        raise NotImplementedError(f"Cannot handle {bar!r}: method `handle_bar` not implemented in subclass")

    def reset(self):
        self._reset()
        self._has_inputs = False
        self._initialized = False

    def _reset(self):
        raise NotImplementedError("method `_reset` must be implemented in the subclass")

    def _set_has_inputs(self, setting: bool):
        self._has_inputs = bool(setting)

    def _set_initialized(self, setting: bool):
        self._initialized = bool(setting)


def _is_enum(value) -> bool:
    import enum
    return isinstance(value, enum.Enum)


def check_positive_int(value, name: str):
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError("an integer is required")
    if value <= 0:
        raise ValueError(f"'{name}' not a positive integer, was {value}")


def check_positive(value, name: str):
    if value <= 0:
        raise ValueError(f"'{name}' not a positive real, was {float(value)}")


def check_not_negative(value, name: str):
    if value < 0:
        raise ValueError(f"'{name}' not greater than or equal to zero (>= 0), was {float(value)}")


def naive_sum(values) -> float:
    """[NAIVE-SUM] left-to-right float sum without compensation: the reference sums plainly (CCI of spec29 bars 25,
    41 and 43 differ in the 10th decimal with Python's compensated sum() and math.fsum, match with this loop)"""
    total = 0.0
    for value in values:
        total += value
    return total
