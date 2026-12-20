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
"""nautilus_trader.model.tick_scheme.base: the tick scheme registry and the float rounding helpers.

[TICK-SCHEME] Measured on nautilus_trader 1.231.0 (spec54): schemes are kept by name; registering a name twice and
asking for an unknown one raise KeyError "'name' <n> already contained in / not contained in 'TICK_SCHEMES'
collection"; FOREX_3DECIMAL, FOREX_5DECIMAL and TOPIX100 are there from the start. An instrument built with a
tick_scheme_name that is not registered raises KeyError "'tick_scheme_name' <n> not contained in 'TICK_SCHEMES'
collection". round_down/round_up work in floats: floor/ceil of value / base times base, except that a value whose
quotient is a whole number up to a relative 1e-14 comes back unchanged (0.3 on 0.1 stays 0.3, 5.00000000001 on 1.0
rounds up to 6.0).
"""

from __future__ import annotations

import math

_TICK_SCHEMES: dict = {}


def _builtins() -> None:
    """the built-in schemes register when their module loads"""
    from nautilus_trader.model.tick_scheme.implementations import fixed, tiered  # noqa: F401


def round_down(value, base) -> float:
    value, base = float(value), float(base)
    q = value / base
    if math.isclose(q, round(q), rel_tol=1e-14):
        return value
    return math.floor(q) * base


def round_up(value, base) -> float:
    value, base = float(value), float(base)
    q = value / base
    if math.isclose(q, round(q), rel_tol=1e-14):
        return value
    return math.ceil(q) * base


def _check_n(n) -> int:
    if n < 0:
        raise ValueError(f"n must be >= 0, was {n}")
    return int(n)


class TickScheme:
    """a named price grid between min_price and max_price"""

    def __init__(self, name: str, min_tick, max_tick):
        if not isinstance(name, str):
            got = type(name)
            got_name = got.__name__ if got.__module__ == "builtins" else f"{got.__module__}.{got.__qualname__}"
            raise TypeError(f"Argument 'name' has incorrect type (expected str, got {got_name})")
        self.name = name
        self.min_price = min_tick
        self.max_price = max_tick

    def next_ask_price(self, value, n: int = 0):
        raise NotImplementedError("method `next_ask_price` must be implemented in the subclass")

    def next_bid_price(self, value, n: int = 0):
        raise NotImplementedError("method `next_bid_price` must be implemented in the subclass")


def register_tick_scheme(tick_scheme) -> None:
    _builtins()
    _register(tick_scheme)


def _register(tick_scheme) -> None:
    if tick_scheme.name in _TICK_SCHEMES:
        raise KeyError(f"'name' {tick_scheme.name} already contained in 'TICK_SCHEMES' collection")
    _TICK_SCHEMES[tick_scheme.name] = tick_scheme


def get_tick_scheme(name: str):
    _builtins()
    if name not in _TICK_SCHEMES:
        raise KeyError(f"'name' {name} not contained in 'TICK_SCHEMES' collection")
    return _TICK_SCHEMES[name]


def _check_tick_scheme_name(name) -> None:
    """an instrument's tick_scheme_name must be a registered name (spec54)"""
    if name is None:
        return
    if not isinstance(name, str):
        got = type(name)
        got_name = got.__name__ if got.__module__ == "builtins" else f"{got.__module__}.{got.__qualname__}"
        raise TypeError(f"Argument 'tick_scheme_name' has incorrect type (expected str, got {got_name})")
    _builtins()
    if name not in _TICK_SCHEMES:
        raise KeyError(f"'tick_scheme_name' {name} not contained in 'TICK_SCHEMES' collection")


__all__ = ["TickScheme", "get_tick_scheme", "register_tick_scheme", "round_down", "round_up"]
