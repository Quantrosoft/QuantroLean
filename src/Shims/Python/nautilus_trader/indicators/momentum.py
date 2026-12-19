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
"""nautilus_trader.indicators.momentum: RSI, CMO, CCI, ROC, efficiency ratio, psychological line, RVI, stochastics.

[MOMENTUM] Measured on nautilus_trader 1.231.0 (spec29), bars only unless named: RSI is on a 0..1 scale, its gain and
loss averages take 0 and 0 on the first close, the value is 1 while the loss average is 0; CMO feeds its averages the
same way and shows 0 until initialized; CCI shows 0 until its average of the typical price is initialized; ROC compares
the last of `period` closes with the first; the efficiency ratio is |last - first| of `period` closes over the sum of
the last `period` absolute changes; the psychological line is 100 x the average of "close above the previous close"
(0 on the first close); RVI starts once `period` closes are there (population deviation), its averages take the
deviation on an up close and 0 otherwise; stochastics %K over `period_k` bars, %D by ratio (100 x sum(close - low) /
sum(high - low) over `period_d`) or as an average of the slowed %K."""
import math
from collections import deque

import numpy as np

from .averages import MovingAverageFactory, MovingAverageType, ma_type_of
from .base import Indicator, check_positive, check_positive_int, naive_sum


class RelativeStrengthIndex(Indicator):
    def __init__(self, period: int, ma_type=None):
        check_positive_int(period, "period")
        ma_type = ma_type_of(ma_type, MovingAverageType.EXPONENTIAL)
        super().__init__([period, ma_type])
        self.period = period
        self.value = 0.0
        self._rsi_max = 1.0
        self._average_gain = MovingAverageFactory.create(period, ma_type)
        self._average_loss = MovingAverageFactory.create(period, ma_type)
        self._last_value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, value: float):
        if not self._has_inputs:
            self._last_value = value
            self._set_has_inputs(True)
        gain = value - self._last_value
        if gain > 0.0:
            self._average_gain.update_raw(gain)
            self._average_loss.update_raw(0.0)
        elif gain < 0.0:
            self._average_gain.update_raw(0.0)
            self._average_loss.update_raw(-gain)
        else:
            self._average_gain.update_raw(0.0)
            self._average_loss.update_raw(0.0)
        if not self._initialized and self._average_gain.initialized:
            self._set_initialized(True)
        self._last_value = value
        if self._average_loss.value == 0.0:
            self.value = self._rsi_max
            return
        rs = self._average_gain.value / self._average_loss.value
        self.value = self._rsi_max - (self._rsi_max / (1.0 + rs))

    def _reset(self):
        self._average_gain.reset()
        self._average_loss.reset()
        self._last_value = 0.0
        self.value = 0.0


class ChandeMomentumOscillator(Indicator):
    def __init__(self, period: int, ma_type=None):
        check_positive_int(period, "period")
        ma_type = ma_type_of(ma_type, MovingAverageType.WILDER)
        super().__init__([period, ma_type])
        self.period = period
        self.value = 0.0
        self._average_gain = MovingAverageFactory.create(period, ma_type)
        self._average_loss = MovingAverageFactory.create(period, ma_type)
        self._previous_close = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        if not self._has_inputs:
            self._previous_close = close
            self._set_has_inputs(True)
        gain = close - self._previous_close
        if gain > 0.0:
            self._average_gain.update_raw(gain)
            self._average_loss.update_raw(0.0)
        elif gain < 0.0:
            self._average_gain.update_raw(0.0)
            self._average_loss.update_raw(-gain)
        else:
            self._average_gain.update_raw(0.0)
            self._average_loss.update_raw(0.0)
        if not self._initialized and self._average_gain.initialized:
            self._set_initialized(True)
        if self._initialized:
            total = self._average_gain.value + self._average_loss.value
            if total != 0.0:
                self.value = 100.0 * (self._average_gain.value - self._average_loss.value) / total
        self._previous_close = close

    def _reset(self):
        self._average_gain.reset()
        self._average_loss.reset()
        self._previous_close = 0.0
        self.value = 0.0


class CommodityChannelIndex(Indicator):
    def __init__(self, period: int, scalar: float = 0.015, ma_type=None):
        check_positive_int(period, "period")
        ma_type = ma_type_of(ma_type, MovingAverageType.SIMPLE)
        super().__init__([period, scalar, ma_type])
        self.period = period
        self.scalar = scalar
        self.value = 0.0
        self._ma = MovingAverageFactory.create(period, ma_type)
        self._prices = deque(maxlen=period)
        self._mad = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        typical = (high + low + close) / 3.0
        self._prices.append(typical)
        self._ma.update_raw(typical)
        mean = self._ma.value
        self._mad = naive_sum(abs(x - mean) for x in self._prices) / len(self._prices)
        if self._ma.initialized and self._mad != 0.0:
            self.value = (typical - self._ma.value) / (self.scalar * self._mad)
        if not self._initialized:
            self._set_has_inputs(True)
            if self._ma.initialized:
                self._set_initialized(True)

    def _reset(self):
        self._ma.reset()
        self._prices.clear()
        self._mad = 0.0
        self.value = 0.0


class RateOfChange(Indicator):
    def __init__(self, period: int, use_log: bool = False):
        if period <= 1:
            raise ValueError("period was <= 1")
        super().__init__([period])
        self.period = period
        self._use_log = use_log
        self._prices = deque(maxlen=period)
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, price: float):
        self._prices.append(price)
        if not self._initialized:
            self._set_has_inputs(True)
            if len(self._prices) >= self.period:
                self._set_initialized(True)
        first = self._prices[0]
        if self._use_log:
            self.value = math.log(price / first)
        else:
            self.value = (price - first) / first

    def _reset(self):
        self._prices.clear()
        self.value = 0.0


class EfficiencyRatio(Indicator):
    def __init__(self, period: int):
        if period < 2:
            raise ValueError("period was < 2")
        super().__init__([period])
        self.period = period
        self._inputs = deque(maxlen=period)
        self._deltas = deque(maxlen=period)
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, price: float):
        if self._inputs:
            self._deltas.append(abs(price - self._inputs[-1]))
        self._inputs.append(price)
        if not self._initialized:
            self._set_has_inputs(True)
            if len(self._inputs) >= self.period:
                self._set_initialized(True)
        total = naive_sum(self._deltas)
        self.value = abs(price - self._inputs[0]) / total if total != 0.0 else 0.0

    def _reset(self):
        self._inputs.clear()
        self._deltas.clear()
        self.value = 0.0


class PsychologicalLine(Indicator):
    def __init__(self, period: int, ma_type=None):
        check_positive_int(period, "period")
        ma_type = ma_type_of(ma_type, MovingAverageType.SIMPLE)
        super().__init__([period, ma_type])
        self.period = period
        self.value = 0.0
        self._ma = MovingAverageFactory.create(period, ma_type)
        self._diff = 0.0
        self._previous_close = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        if not self._has_inputs:
            self._previous_close = close
            self._set_has_inputs(True)
        self._diff = close - self._previous_close
        self._ma.update_raw(1.0 if self._diff > 0.0 else 0.0)
        self.value = 100.0 * self._ma.value
        if not self._initialized and self._ma.initialized:
            self._set_initialized(True)
        self._previous_close = close

    def _reset(self):
        self._ma.reset()
        self._diff = 0.0
        self._previous_close = 0.0
        self.value = 0.0


class RelativeVolatilityIndex(Indicator):
    def __init__(self, period: int, scalar: float = 100.0, ma_type=None):
        check_positive_int(period, "period")
        check_positive(scalar, "scalar")
        ma_type = ma_type_of(ma_type, MovingAverageType.EXPONENTIAL)
        super().__init__([period, scalar, ma_type])
        self.period = period
        self.scalar = scalar
        self.value = 0.0
        self._prices = deque(maxlen=period)
        self._pos_ma = MovingAverageFactory.create(period, ma_type)
        self._neg_ma = MovingAverageFactory.create(period, ma_type)
        self._previous_close = 0.0
        self._std = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        self._prices.append(close)
        if not self._has_inputs:
            self._set_has_inputs(True)
        if len(self._prices) < self.period:
            self._previous_close = close
            return
        self._std = float(np.std(self._prices))
        if close > self._previous_close:
            self._pos_ma.update_raw(self._std)
            self._neg_ma.update_raw(0.0)
        elif close < self._previous_close:
            self._pos_ma.update_raw(0.0)
            self._neg_ma.update_raw(self._std)
        else:
            self._pos_ma.update_raw(0.0)
            self._neg_ma.update_raw(0.0)
        total = self._pos_ma.value + self._neg_ma.value
        if total != 0.0:
            self.value = self.scalar * self._pos_ma.value / total
        if not self._initialized and self._pos_ma.initialized:
            self._set_initialized(True)
        self._previous_close = close

    def _reset(self):
        self._prices.clear()
        self._pos_ma.reset()
        self._neg_ma.reset()
        self._previous_close = 0.0
        self._std = 0.0
        self.value = 0.0


class StochasticsDMethod:
    """how %D is calculated: RATIO (100 x sum(close - lowest low) / sum(highest high - lowest low) over period_d) or
    MOVING_AVERAGE (an average of the slowed %K)"""
    RATIO = "ratio"
    MOVING_AVERAGE = "moving_average"


class Stochastics(Indicator):
    def __init__(self, period_k: int, period_d: int, slowing: int = 1, ma_type=None, d_method: str = "ratio"):
        check_positive_int(period_k, "period_k")
        check_positive_int(period_d, "period_d")
        check_positive_int(slowing, "slowing")
        ma_type = ma_type_of(ma_type, MovingAverageType.EXPONENTIAL)
        if d_method not in (StochasticsDMethod.RATIO, StochasticsDMethod.MOVING_AVERAGE):
            raise ValueError(f"d_method must be 'ratio' or 'moving_average', was {d_method!r}")
        super().__init__([period_k, period_d, slowing, ma_type, d_method])
        self.period_k = period_k
        self.period_d = period_d
        self.slowing = slowing
        self.ma_type = ma_type
        self.d_method = d_method
        self.value_k = 0.0
        self.value_d = 0.0
        self._highs = deque(maxlen=period_k)
        self._lows = deque(maxlen=period_k)
        self._c_sub_l = deque(maxlen=period_d)
        self._h_sub_l = deque(maxlen=period_d)
        self._slowing_ma = MovingAverageFactory.create(slowing, ma_type) if slowing > 1 else None
        self._d_ma = (MovingAverageFactory.create(period_d, ma_type)
                      if d_method == StochasticsDMethod.MOVING_AVERAGE else None)

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        if not self._has_inputs:
            self._set_has_inputs(True)
        self._highs.append(high)
        self._lows.append(low)
        if not self._initialized and len(self._highs) >= self.period_k:
            self._set_initialized(True)
        k_max_high = max(self._highs)
        k_min_low = min(self._lows)
        if k_max_high == k_min_low:
            return
        self._c_sub_l.append(close - k_min_low)
        self._h_sub_l.append(k_max_high - k_min_low)
        raw_k = 100.0 * (close - k_min_low) / (k_max_high - k_min_low)
        if self._slowing_ma is None:
            self.value_k = raw_k
        else:
            self._slowing_ma.update_raw(raw_k)
            self.value_k = self._slowing_ma.value
        if self._d_ma is None:
            self.value_d = 100.0 * naive_sum(self._c_sub_l) / naive_sum(self._h_sub_l)
        else:
            self._d_ma.update_raw(self.value_k)
            self.value_d = self._d_ma.value

    def _reset(self):
        self._highs.clear()
        self._lows.clear()
        self._c_sub_l.clear()
        self._h_sub_l.clear()
        if self._slowing_ma is not None:
            self._slowing_ma.reset()
        if self._d_ma is not None:
            self._d_ma.reset()
        self.value_k = 0.0
        self.value_d = 0.0
