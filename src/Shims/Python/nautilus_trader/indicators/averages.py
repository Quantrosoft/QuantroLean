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
"""nautilus_trader.indicators.averages: the moving averages and their factory.

[MOVING-AVERAGES] Measured on nautilus_trader 1.231.0 (spec29): a bar feeds its close, a trade tick its price, a quote
tick the price of the average's price type (LAST raises "Cannot extract with PriceType LAST"); the first input is the
value; an average is initialized after `period` inputs and averages what it has before that (SMA, WMA); EMA alpha
2 / (period + 1), Wilder 1 / period; a WMA without weights is the plain mean, with weights it takes the last weights
for a short window; DEMA = 2 EMA - EMA(EMA) and its count stays 0; Hull = WMA(int(sqrt(n))) of 2 WMA(n // 2) - WMA(n)
with linear weights; AMA = Kaufman's average on the efficiency ratio (seeded with the first input); VIDYA starts at 0
and moves by alpha * |CMO| / 100 once its CMO (simple averages, period inputs) is initialized, from the next input on;
the factory returns None for ADAPTIVE."""
import math
from collections import deque

import numpy as np

from nautilus_trader.model.enums import PriceType

from ..core._flags import NautFlag, all_members
from .base import Indicator, check_positive_int, naive_sum


class MovingAverageType(NautFlag):
    """[ENUM-FLAG] a flag like the original's (core/_flags.py)"""
    SIMPLE = 0
    EXPONENTIAL = 1
    DOUBLE_EXPONENTIAL = 2
    WILDER = 3
    HULL = 4
    ADAPTIVE = 5
    WEIGHTED = 6
    VARIABLE_INDEX_DYNAMIC = 7


all_members(globals())   # [ENUM-FLAG]
del NautFlag, all_members   # not names of the original module


class MovingAverage(Indicator):
    """the base of the moving averages: period, price type, count, value"""

    def __init__(self, period: int, params: list, price_type=PriceType.LAST):
        check_positive_int(period, "period")
        super().__init__(params)
        self.period = period
        self.price_type = PriceType(int(price_type)) if price_type is not None else PriceType.LAST
        self.count = 0
        self.value = 0.0

    def handle_quote_tick(self, tick):
        self.update_raw(float(tick.extract_price(self.price_type)))

    def handle_trade_tick(self, tick):
        self.update_raw(float(tick.price))

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, value: float):
        raise NotImplementedError("method `update_raw` must be implemented in the subclass")

    def _increment_count(self):
        self.count += 1
        if not self._initialized:
            self._set_has_inputs(True)
            if self.count >= self.period:
                self._set_initialized(True)

    def _reset(self):
        self._reset_ma()
        self.count = 0
        self.value = 0.0

    def _reset_ma(self):
        pass


class SimpleMovingAverage(MovingAverage):
    def __init__(self, period: int, price_type=PriceType.LAST):
        super().__init__(period, [period], price_type)
        self._inputs = deque(maxlen=period)

    def update_raw(self, value: float):
        self._inputs.append(value)
        self.value = naive_sum(self._inputs) / len(self._inputs)
        self._increment_count()

    def _reset_ma(self):
        self._inputs.clear()


class ExponentialMovingAverage(MovingAverage):
    def __init__(self, period: int, price_type=PriceType.LAST):
        super().__init__(period, [period], price_type)
        self.alpha = 2.0 / (period + 1.0)

    def update_raw(self, value: float):
        if not self._has_inputs:
            self.value = value
        else:
            self.value = self.alpha * value + (1.0 - self.alpha) * self.value
        self._increment_count()


class WilderMovingAverage(MovingAverage):
    def __init__(self, period: int, price_type=PriceType.LAST):
        super().__init__(period, [period], price_type)
        self.alpha = 1.0 / period

    def update_raw(self, value: float):
        if not self._has_inputs:
            self.value = value
        else:
            self.value = self.alpha * value + (1.0 - self.alpha) * self.value
        self._increment_count()


class WeightedMovingAverage(MovingAverage):
    def __init__(self, period: int, weights=None, price_type=PriceType.LAST):
        check_positive_int(period, "period")
        if weights is not None:
            weights = np.asarray(weights, dtype=np.float64)
            if len(weights) != period:
                raise ValueError(f"'len(weights)' <class 'int'> of {len(weights)} was not equal to 'period' "
                                 f"<class 'int'> of {period}")
            eps = np.finfo(np.float64).eps
            if not weights.sum() > eps:
                raise ValueError(f"sum of weights must be positive > {eps}")
        super().__init__(period, [period, repr(weights)], price_type)
        self.weights = weights
        self._inputs = deque(maxlen=period)

    def update_raw(self, value: float):
        self._inputs.append(value)
        if self.weights is None:
            self.value = float(np.mean(self._inputs))
        else:
            self.value = float(np.average(self._inputs, weights=self.weights[-len(self._inputs):]))
        self._increment_count()

    def _reset_ma(self):
        self._inputs.clear()


class DoubleExponentialMovingAverage(MovingAverage):
    def __init__(self, period: int, price_type=PriceType.LAST):
        super().__init__(period, [period], price_type)
        self._ma1 = ExponentialMovingAverage(period)
        self._ma2 = ExponentialMovingAverage(period)

    def update_raw(self, value: float):
        if not self._has_inputs:
            self._set_has_inputs(True)
        self._ma1.update_raw(value)
        self._ma2.update_raw(self._ma1.value)
        self.value = 2.0 * self._ma1.value - self._ma2.value
        if not self._initialized and self._ma2.initialized:
            self._set_initialized(True)

    def _reset_ma(self):
        self._ma1.reset()
        self._ma2.reset()


def _hull_weights(n: int):
    return np.arange(1, n + 1, dtype=np.float64)


class HullMovingAverage(MovingAverage):
    def __init__(self, period: int, price_type=PriceType.LAST):
        super().__init__(period, [period], price_type)
        half = int(period / 2)
        root = int(math.sqrt(period))
        self._ma1 = WeightedMovingAverage(half, weights=_hull_weights(half) if half > 0 else None)
        self._ma2 = WeightedMovingAverage(period, weights=_hull_weights(period))
        self._ma3 = WeightedMovingAverage(root, weights=_hull_weights(root) if root > 0 else None)

    def update_raw(self, value: float):
        self._ma1.update_raw(value)
        self._ma2.update_raw(value)
        self._ma3.update_raw(2.0 * self._ma1.value - self._ma2.value)
        self.value = self._ma3.value
        self._increment_count()

    def _reset_ma(self):
        self._ma1.reset()
        self._ma2.reset()
        self._ma3.reset()


class AdaptiveMovingAverage(MovingAverage):
    def __init__(self, period_er: int, period_alpha_fast: int, period_alpha_slow: int, price_type=PriceType.LAST):
        check_positive_int(period_er, "period_er")
        check_positive_int(period_alpha_fast, "period_alpha_fast")
        check_positive_int(period_alpha_slow, "period_alpha_slow")
        if period_alpha_slow <= period_alpha_fast:
            raise ValueError("period_alpha_slow was <= period_alpha_fast")
        super().__init__(period_er, [period_er, period_alpha_fast, period_alpha_slow], price_type)
        from .momentum import EfficiencyRatio
        self.period_er = period_er
        self.period_alpha_fast = period_alpha_fast
        self.period_alpha_slow = period_alpha_slow
        self.alpha_fast = 2.0 / (period_alpha_fast + 1.0)
        self.alpha_slow = 2.0 / (period_alpha_slow + 1.0)
        self.alpha_diff = self.alpha_fast - self.alpha_slow
        self._efficiency_ratio = EfficiencyRatio(period_er)
        self._prior_value = 0.0

    def update_raw(self, value: float):
        self._efficiency_ratio.update_raw(value)
        if not self._has_inputs:
            self.value = value
        else:
            sc = (self._efficiency_ratio.value * self.alpha_diff + self.alpha_slow) ** 2
            self.value = self._prior_value + sc * (value - self._prior_value)
        self._prior_value = self.value
        self.count += 1
        self._set_has_inputs(True)
        if not self._initialized and self._efficiency_ratio.initialized:
            self._set_initialized(True)

    def _reset_ma(self):
        self._efficiency_ratio.reset()
        self._prior_value = 0.0


class VariableIndexDynamicAverage(MovingAverage):
    def __init__(self, period: int, price_type=PriceType.LAST, cmo_ma_type=MovingAverageType.SIMPLE):
        super().__init__(period, [period], price_type)
        from .momentum import ChandeMomentumOscillator
        self.alpha = 2.0 / (period + 1.0)
        self.cmo_pct = 0.0
        self._cmo = ChandeMomentumOscillator(period, cmo_ma_type)

    def update_raw(self, value: float):
        if not self._has_inputs:
            self._set_has_inputs(True)
        self._cmo.update_raw(value)
        self.cmo_pct = abs(self._cmo.value / 100.0)
        if self._initialized:
            k = self.alpha * self.cmo_pct
            self.value = k * value + (1.0 - k) * self.value
        if not self._initialized and self._cmo.initialized:
            self._set_initialized(True)
        self.count += 1

    def _reset_ma(self):
        self._cmo.reset()


class MovingAverageFactory:
    """constructs a moving average of a type"""

    @staticmethod
    def create(period, ma_type, **kwargs):
        t = MovingAverageType(int(ma_type))
        if t == MovingAverageType.SIMPLE:
            return SimpleMovingAverage(period, **kwargs)
        if t == MovingAverageType.EXPONENTIAL:
            return ExponentialMovingAverage(period, **kwargs)
        if t == MovingAverageType.DOUBLE_EXPONENTIAL:
            return DoubleExponentialMovingAverage(period, **kwargs)
        if t == MovingAverageType.WILDER:
            return WilderMovingAverage(period, **kwargs)
        if t == MovingAverageType.HULL:
            return HullMovingAverage(period, **kwargs)
        if t == MovingAverageType.WEIGHTED:
            return WeightedMovingAverage(period, **kwargs)
        if t == MovingAverageType.VARIABLE_INDEX_DYNAMIC:
            return VariableIndexDynamicAverage(period, **kwargs)
        return None


def ma_type_of(value, default):
    """the moving average type of an argument: None takes the default, anything else must be an integer"""
    if value is None:
        return default
    if not isinstance(value, int):
        raise TypeError("an integer is required")
    return MovingAverageType(int(value))


def ma_type_required(value):
    """a moving average type argument that cannot be None"""
    if value is None or not isinstance(value, int):
        raise TypeError("an integer is required")
    return MovingAverageType(int(value))
