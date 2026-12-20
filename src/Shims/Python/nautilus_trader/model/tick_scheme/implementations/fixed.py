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
"""nautilus_trader.model.tick_scheme.implementations.fixed: a grid with one increment.

[TICK-SCHEME] measured (spec54): FixedTickScheme(name, price_precision, min_tick, max_tick, increment=None) takes
Prices for min and max (no check that min < max or that their precision fits); the increment defaults to one unit
of the precision and is kept as a Price. A value below min_price has no neighbour (None); otherwise the bid is
round_down(value, increment) - n increments and the ask round_up(value, increment) + n increments, None when the
result lies outside min..max; n < 0 raises ValueError 'n must be >= 0, was <n>'.
"""

from __future__ import annotations

from nautilus_trader.model.objects import Price
from nautilus_trader.model.tick_scheme.base import TickScheme, _check_n, _register, round_down, round_up


def _typed_price(name: str, value):
    if not isinstance(value, Price):
        got = type(value)
        got_name = got.__name__ if got.__module__ == "builtins" else f"{got.__module__}.{got.__qualname__}"
        raise TypeError(f"Argument '{name}' has incorrect type (expected nautilus_trader.model.objects.Price, "
                        f"got {got_name})")
    return value


class FixedTickScheme(TickScheme):
    """a grid of one increment between min_tick and max_tick"""

    def __init__(self, name: str, price_precision: int, min_tick, max_tick, increment=None):
        super().__init__(name, _typed_price("min_tick", min_tick), _typed_price("max_tick", max_tick))
        self.price_precision = int(price_precision)
        step = 10.0 ** -self.price_precision if increment is None else float(increment)
        self.increment = Price(step, self.price_precision)

    def _inside(self, value: float):
        rounded = round(value, self.price_precision)   # compared before a Price is made (no range error)
        if rounded < self.min_price.as_double() or rounded > self.max_price.as_double():
            return None
        return Price(value, self.price_precision)

    def next_ask_price(self, value, n: int = 0):
        n = _check_n(n)
        value = float(value)
        if value < self.min_price.as_double():
            return None
        inc = self.increment.as_double()
        return self._inside(round_up(value, inc) + n * inc)

    def next_bid_price(self, value, n: int = 0):
        n = _check_n(n)
        value = float(value)
        if value < self.min_price.as_double():
            return None
        inc = self.increment.as_double()
        return self._inside(round_down(value, inc) - n * inc)


FOREX_3DECIMAL_TICK_SCHEME = FixedTickScheme("FOREX_3DECIMAL", 3, Price.from_str("0.001"),
                                             Price.from_str("999.999"))
FOREX_5DECIMAL_TICK_SCHEME = FixedTickScheme("FOREX_5DECIMAL", 5, Price.from_str("0.00001"),
                                             Price.from_str("9.99999"))
for _scheme in (FOREX_3DECIMAL_TICK_SCHEME, FOREX_5DECIMAL_TICK_SCHEME):
    _register(_scheme)

__all__ = ["FOREX_3DECIMAL_TICK_SCHEME", "FOREX_5DECIMAL_TICK_SCHEME", "FixedTickScheme"]
