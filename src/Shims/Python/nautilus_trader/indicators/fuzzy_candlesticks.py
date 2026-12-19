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
"""nautilus_trader.indicators.fuzzy_candlesticks: bars reduced to fuzzy classes.

[FUZZY-CANDLES] Fitted black-box to nautilus_trader 1.231.0 (spec29, 45 bars, period 10, thresholds t1..t4 = 0.5, 1,
2, 3; one unique fit per feature): over the last `period` bars (a flat bar counts with 0) the length high - low, the
body |open - close| / length and the wicks (high - max(open, close)) / length, (min(open, close) - low) / length are
compared with mean + population sd x c: size VERY_SMALL <= -t2, SMALL <= t1, MEDIUM <= t2, LARGE <= t3, VERY_LARGE <=
t4, else EXTREMELY_LARGE; body SMALL <= -t1, MEDIUM <= t1, LARGE <= t2, else TREND; each wick SMALL <= -t1, MEDIUM <=
t2, else LARGE; a zero length or zero feature is NONE. A FuzzyCandle prints (direction, size, body, lower wick, upper
wick); the vector is [direction, size, body, upper wick, lower wick]."""
from collections import deque

import numpy as np

from .base import Indicator, check_positive_int
from .fuzzy_enums import CandleBodySize, CandleDirection, CandleSize, CandleWickSize


class FuzzyCandle:
    """a candle as fuzzy classes"""
    __hash__ = None

    def __init__(self, direction, size, body_size, upper_wick_size, lower_wick_size):
        self.direction = direction
        self.size = size
        self.body_size = body_size
        self.upper_wick_size = upper_wick_size
        self.lower_wick_size = lower_wick_size

    def __eq__(self, other) -> bool:
        if not isinstance(other, FuzzyCandle):
            return NotImplemented
        return (self.direction == other.direction and self.size == other.size
                and self.body_size == other.body_size and self.upper_wick_size == other.upper_wick_size
                and self.lower_wick_size == other.lower_wick_size)

    def __str__(self) -> str:
        return (f"({int(self.direction)}, {int(self.size)}, {int(self.body_size)}, {int(self.lower_wick_size)}, "
                f"{int(self.upper_wick_size)})")

    def __repr__(self) -> str:
        return f"FuzzyCandle{self}"


class FuzzyCandlesticks(Indicator):
    def __init__(self, period: int, threshold1: float = 0.5, threshold2: float = 1.0, threshold3: float = 2.0,
                 threshold4: float = 3.0):
        check_positive_int(period, "period")
        if threshold1 < 0:
            raise ValueError(f"'threshold1' not greater than or equal to zero (>= 0), was {float(threshold1)}")
        if threshold2 <= threshold1:
            raise ValueError("threshold2 was <= threshold1")
        if threshold3 <= threshold2:
            raise ValueError("threshold3 was <= threshold2")
        if threshold4 <= threshold3:
            raise ValueError("threshold4 was <= threshold3")
        super().__init__([period, threshold1, threshold2, threshold3, threshold4])
        self.period = period
        self._t = (threshold1, threshold2, threshold3, threshold4)
        self._lengths = deque(maxlen=period)
        self._body_percents = deque(maxlen=period)
        self._upper_wick_percents = deque(maxlen=period)
        self._lower_wick_percents = deque(maxlen=period)
        self.vector = None
        self.value = None

    def handle_bar(self, bar):
        self.update_raw(float(bar.open), float(bar.high), float(bar.low), float(bar.close))

    @staticmethod
    def _stats(values):
        xs = np.asarray(values, dtype=np.float64)
        return float(xs.mean()), float(xs.std())

    @staticmethod
    def _classify(x, mean, sd, factors) -> int:
        for j, c in enumerate(factors):
            if x <= mean + sd * c:
                return j + 1
        return len(factors) + 1

    def update_raw(self, open: float, high: float, low: float, close: float):  # noqa: A002
        if not self._has_inputs:
            self._set_has_inputs(True)
        length = abs(high - low)
        if length != 0.0:
            body = abs(open - close) / length
            upper = (high - max(open, close)) / length
            lower = (min(open, close) - low) / length
        else:
            body = upper = lower = 0.0
        self._lengths.append(length)
        self._body_percents.append(body)
        self._upper_wick_percents.append(upper)
        self._lower_wick_percents.append(lower)
        if not self._initialized and len(self._lengths) >= self.period:
            self._set_initialized(True)
        t1, t2, t3, t4 = self._t
        direction = (CandleDirection.DIRECTION_BULL if close > open else
                     CandleDirection.DIRECTION_BEAR if close < open else CandleDirection.DIRECTION_NONE)
        if length == 0.0:
            size = CandleSize.SIZE_NONE
        else:
            size = CandleSize(self._classify(length, *self._stats(self._lengths), (-t2, t1, t2, t3, t4)))
        if length == 0.0 or body == 0.0:
            body_size = CandleBodySize.BODY_NONE
        else:
            body_size = CandleBodySize(self._classify(body, *self._stats(self._body_percents), (-t1, t1, t2)))
        if length == 0.0 or upper == 0.0:
            upper_size = CandleWickSize.WICK_NONE
        else:
            upper_size = CandleWickSize(self._classify(upper, *self._stats(self._upper_wick_percents), (-t1, t2)))
        if length == 0.0 or lower == 0.0:
            lower_size = CandleWickSize.WICK_NONE
        else:
            lower_size = CandleWickSize(self._classify(lower, *self._stats(self._lower_wick_percents), (-t1, t2)))
        self.value = FuzzyCandle(direction, size, body_size, upper_size, lower_size)
        self.vector = [direction, size, body_size, upper_size, lower_size]

    def _reset(self):
        self._lengths.clear()
        self._body_percents.clear()
        self._upper_wick_percents.clear()
        self._lower_wick_percents.clear()
        self.vector = None
        self.value = None
