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
"""nautilus_trader.indicators.spread_analyzer: the spread of the quotes of one instrument.

[SPREAD-ANALYZER] Measured on nautilus_trader 1.231.0 (capacity 1 and 4, nine quotes): current is ask - bid of the
last quote; average is the mean of the spreads while fewer than `capacity` are stored and then stays; initialized once
`capacity` spreads were stored before the quote; a quote of another instrument raises the equality error."""
from collections import deque

from .base import Indicator, check_positive_int, naive_sum


class SpreadAnalyzer(Indicator):
    def __init__(self, instrument_id, capacity: int):
        check_positive_int(capacity, "capacity")
        super().__init__([repr(instrument_id), capacity])
        self.instrument_id = instrument_id
        self.capacity = capacity
        self._spreads = deque(maxlen=capacity)
        self.current = 0.0
        self.average = 0.0

    def handle_quote_tick(self, tick):
        if tick.instrument_id != self.instrument_id:
            raise ValueError(f"'instrument_id' {type(self.instrument_id)} of {self.instrument_id} was not equal to "
                             f"'tick.instrument_id' {type(tick.instrument_id)} of {tick.instrument_id}")
        if not self._has_inputs:
            self._set_has_inputs(True)
        if not self._initialized and len(self._spreads) == self.capacity:
            self._set_initialized(True)
        spread = float(tick.ask_price) - float(tick.bid_price)
        self._spreads.append(spread)
        self.current = spread
        if len(self._spreads) < self.capacity:
            self.average = naive_sum(self._spreads) / len(self._spreads)

    def _reset(self):
        self._spreads.clear()
        self.current = 0.0
        self.average = 0.0
