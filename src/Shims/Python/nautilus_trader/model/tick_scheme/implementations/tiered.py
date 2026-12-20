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
"""nautilus_trader.model.tick_scheme.implementations.tiered: a grid whose increment changes by price range.

[TICK-SCHEME] measured (spec54): TieredTickScheme(name, tiers, price_precision, max_ticks_per_tier=100) takes a list
of (start, stop, increment); per tier in order: start < stop ('Tier <i>: Start should be less than stop (start=..,
stop=..)'), increment > 0 ('Tier <i>: Increment must be positive (incr=..)'), increment <= stop - start ('Tier <i>:
Increment should be less than tier range (start=.., stop=.., incr=..)'), three values ('Mappings should be list of
tuples like [(start, stop, increment), ...]'). A tier gives numpy's arange(start, stop, increment); an open tier
(stop inf) gives max_ticks_per_tier + 1 ticks; a closed tier longer than max_ticks_per_tier + 1 is cut to
max_ticks_per_tier with the printed line 'None: too many ticks for tier (start=.., stop=.., step=.., trimming to ..
(from ..)'. The ticks are Prices of the precision, kept in tier order (overlaps and gaps stay), min_price and
max_price are their minimum and maximum. find_tick_index is numpy's searchsorted (left) on their float values; the
bid is that tick when it equals the value, else the one before, n ticks lower; the ask is that tick n ticks higher;
None outside the grid.
"""

from __future__ import annotations

import numpy as np

from nautilus_trader.model.objects import Price
from nautilus_trader.model.tick_scheme.base import TickScheme, _check_n, _register


class TieredTickScheme(TickScheme):
    """a grid built from price tiers"""

    def __init__(self, name: str, tiers: list, price_precision: int, max_ticks_per_tier: int = 100):
        if not isinstance(tiers, list):
            raise TypeError(f"Argument 'tiers' has incorrect type (expected list, got {type(tiers).__name__})")
        self._price_precision = int(price_precision)
        self._max_ticks_per_tier = int(max_ticks_per_tier)
        self._tiers = self._validate_tiers(tiers)
        self.ticks = self._build_ticks()
        self._values = np.asarray([p.as_double() for p in self.ticks], dtype=np.float64)
        super().__init__(name, min(self.ticks), max(self.ticks))

    @staticmethod
    def _validate_tiers(tiers: list) -> list:
        for i, tier in enumerate(tiers):
            if len(tier) != 3:
                raise ValueError("Mappings should be list of tuples like [(start, stop, increment), ...]")
            start, stop, incr = tier
            if not start < stop:
                raise ValueError(f"Tier {i}: Start should be less than stop (start={start}, stop={stop})")
            if not incr > 0:
                raise ValueError(f"Tier {i}: Increment must be positive (incr={incr})")
            if incr > stop - start:
                raise ValueError(f"Tier {i}: Increment should be less than tier range "
                                 f"(start={start}, stop={stop}, incr={incr})")
        return tiers

    def _build_ticks(self):
        out = []
        for start, stop, incr in self._tiers:
            if np.isinf(stop):
                values = np.arange(start, start + incr * (self._max_ticks_per_tier + 1), incr)
            else:
                values = np.arange(start, stop, incr)
                if len(values) > self._max_ticks_per_tier + 1:
                    print(f"None: too many ticks for tier (start={start}, stop={stop}, step={incr}, trimming to "
                          f"{self._max_ticks_per_tier} (from {len(values)})")
                    values = values[:self._max_ticks_per_tier]
            out.extend(Price(float(v), self._price_precision) for v in values)
        ticks = np.empty(len(out), dtype=object)
        ticks[:] = out
        return ticks

    def find_tick_index(self, value) -> int:
        return int(np.searchsorted(self._values, float(value)))

    def next_ask_price(self, value, n: int = 0):
        n = _check_n(n)
        idx = self.find_tick_index(value) + n
        if idx >= len(self.ticks):
            return None
        return self.ticks[idx]

    def next_bid_price(self, value, n: int = 0):
        n = _check_n(n)
        value = float(value)
        idx = self.find_tick_index(value)
        if idx >= len(self.ticks):
            return None
        if self._values[idx] != value:
            idx -= 1
        idx -= n
        if idx < 0:
            return None
        return self.ticks[idx]


TOPIX100_TICK_SCHEME = TieredTickScheme(
    name="TOPIX100",
    tiers=[(0.1, 1_000, 0.1), (1_000, 3_000, 0.5), (3_000, 10_000, 1), (10_000, 30_000, 5), (30_000, 100_000, 10),
           (100_000, 300_000, 50), (300_000, 1_000_000, 100), (1_000_000, 3_000_000, 500),
           (3_000_000, 10_000_000, 1_000), (10_000_000, 30_000_000, 5_000), (30_000_000, np.inf, 10_000)],
    price_precision=4,
    max_ticks_per_tier=10_000,
)
_register(TOPIX100_TICK_SCHEME)

__all__ = ["TOPIX100_TICK_SCHEME", "TieredTickScheme"]
