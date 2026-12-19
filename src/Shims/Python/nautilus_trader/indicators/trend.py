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
"""nautilus_trader.indicators.trend: MACD, directional movement, linear regression, bias, Aroon, Archer trends,
Ichimoku, swings.

[TREND] Measured on nautilus_trader 1.231.0 (spec29): MACD = fast - slow average of the price type; directional
movement feeds +DM / -DM averages (0 and 0 on the first bar) and leaves `value` at 0; the linear regression over x =
1..period gives slope, intercept, value = slope x period + intercept, degree = atan(slope) in degrees, cfo = 100 x
(value - close) / close and R2, all 0 until `period` closes; bias = close / average - 1; Aroon looks at period + 1
highs and lows, up/down = 100 x (1 - bars since the extreme / period); the Archer trends compare the fast and slow
averages with their values `signal_period` updates back, from the update the slow average is initialized; Ichimoku
keeps the leading spans and the lagging close of the update `displacement` steps back, from the first initialized
update on; swings track the last swing high and low over `period` bars."""
import math
from collections import deque

import numpy as np
import pandas as pd

from nautilus_trader.model.enums import PriceType

from .averages import MovingAverageFactory, MovingAverageType, ma_type_required
from .base import Indicator, check_positive_int


class MovingAverageConvergenceDivergence(Indicator):
    def __init__(self, fast_period: int, slow_period: int, ma_type=MovingAverageType.EXPONENTIAL,
                 price_type=PriceType.LAST):
        check_positive_int(fast_period, "fast_period")
        check_positive_int(slow_period, "slow_period")
        if slow_period <= fast_period:
            raise ValueError("slow_period was <= fast_period")
        ma_type = ma_type_required(ma_type)
        super().__init__([fast_period, slow_period, ma_type])
        self.fast_period = fast_period
        self.slow_period = slow_period
        self._price_type = PriceType(int(price_type))
        self._fast_ma = MovingAverageFactory.create(fast_period, ma_type)
        self._slow_ma = MovingAverageFactory.create(slow_period, ma_type)
        self.value = 0.0

    def handle_quote_tick(self, tick):
        self.update_raw(float(tick.extract_price(self._price_type)))

    def handle_trade_tick(self, tick):
        self.update_raw(float(tick.price))

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        self._fast_ma.update_raw(close)
        self._slow_ma.update_raw(close)
        if not self._initialized:
            self._set_has_inputs(True)
            if self._fast_ma.initialized and self._slow_ma.initialized:
                self._set_initialized(True)
        self.value = self._fast_ma.value - self._slow_ma.value

    def _reset(self):
        self._fast_ma.reset()
        self._slow_ma.reset()
        self.value = 0.0


class DirectionalMovement(Indicator):
    def __init__(self, period: int, ma_type=MovingAverageType.EXPONENTIAL):
        check_positive_int(period, "period")
        ma_type = ma_type_required(ma_type)
        super().__init__([period, ma_type])
        self.period = period
        self._pos_ma = MovingAverageFactory.create(period, ma_type)
        self._neg_ma = MovingAverageFactory.create(period, ma_type)
        self._previous_high = 0.0
        self._previous_low = 0.0
        self.pos = 0.0
        self.neg = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low))

    def update_raw(self, high: float, low: float):
        if not self._has_inputs:
            self._previous_high = high
            self._previous_low = low
            self._set_has_inputs(True)
        up = high - self._previous_high
        down = self._previous_low - low
        self._pos_ma.update_raw(up if up > down and up > 0.0 else 0.0)
        self._neg_ma.update_raw(down if down > up and down > 0.0 else 0.0)
        self.pos = self._pos_ma.value
        self.neg = self._neg_ma.value
        if not self._initialized and self._pos_ma.initialized:
            self._set_initialized(True)
        self._previous_high = high
        self._previous_low = low

    def _reset(self):
        self._pos_ma.reset()
        self._neg_ma.reset()
        self._previous_high = 0.0
        self._previous_low = 0.0
        self.pos = 0.0
        self.neg = 0.0
        self.value = 0.0


class LinearRegression(Indicator):
    def __init__(self, period: int = 0):
        check_positive_int(period, "period")
        super().__init__([period])
        self.period = period
        self._inputs = deque(maxlen=period)
        self._x = np.arange(1, period + 1, dtype=np.float64)
        self.slope = 0.0
        self.intercept = 0.0
        self.degree = 0.0
        self.cfo = 0.0
        self.R2 = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        self._inputs.append(close)
        if not self._initialized:
            self._set_has_inputs(True)
            if len(self._inputs) >= self.period:
                self._set_initialized(True)
            else:
                return
        y = np.asarray(self._inputs, dtype=np.float64)
        x = self._x
        x_mean = x.mean()
        y_mean = y.mean()
        sxx = float(np.sum((x - x_mean) ** 2))
        sxy = float(np.sum((x - x_mean) * (y - y_mean)))
        self.slope = sxy / sxx
        self.intercept = float(y_mean - self.slope * x_mean)
        fitted = self.slope * x + self.intercept
        ss_res = float(np.sum((y - fitted) ** 2))
        ss_tot = float(np.sum((y - y_mean) ** 2))
        self.R2 = 1.0 - ss_res / ss_tot if ss_tot != 0.0 else 0.0
        self.value = float(self.slope * self.period + self.intercept)
        self.cfo = float(100.0 * (self.value - close) / close) if close != 0.0 else 0.0
        self.degree = math.degrees(math.atan(self.slope))

    def _reset(self):
        self._inputs.clear()
        self.slope = 0.0
        self.intercept = 0.0
        self.degree = 0.0
        self.cfo = 0.0
        self.R2 = 0.0
        self.value = 0.0


class Bias(Indicator):
    def __init__(self, period: int, ma_type=MovingAverageType.SIMPLE):
        check_positive_int(period, "period")
        ma_type = ma_type_required(ma_type)
        super().__init__([period, ma_type])
        self.period = period
        self._ma = MovingAverageFactory.create(period, ma_type)
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        self._ma.update_raw(close)
        self.value = close / self._ma.value - 1.0
        if not self._initialized:
            self._set_has_inputs(True)
            if self._ma.initialized:
                self._set_initialized(True)

    def _reset(self):
        self._ma.reset()
        self.value = 0.0


class AroonOscillator(Indicator):
    def __init__(self, period: int):
        check_positive_int(period, "period")
        super().__init__([period])
        self.period = period
        self._high_inputs = deque(maxlen=period + 1)
        self._low_inputs = deque(maxlen=period + 1)
        self.aroon_up = 0.0
        self.aroon_down = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low))

    def update_raw(self, high: float, low: float):
        self._high_inputs.append(high)
        self._low_inputs.append(low)
        if not self._initialized:
            self._set_has_inputs(True)
            if len(self._high_inputs) >= self.period + 1:
                self._set_initialized(True)
        highs = list(self._high_inputs)
        lows = list(self._low_inputs)
        n = len(highs)
        since_high = n - 1 - (n - 1 - highs[::-1].index(max(highs)))
        since_low = n - 1 - (n - 1 - lows[::-1].index(min(lows)))
        self.aroon_up = 100.0 * (1.0 - since_high / self.period)
        self.aroon_down = 100.0 * (1.0 - since_low / self.period)
        self.value = self.aroon_up - self.aroon_down

    def _reset(self):
        self._high_inputs.clear()
        self._low_inputs.clear()
        self.aroon_up = 0.0
        self.aroon_down = 0.0
        self.value = 0.0


class ArcherMovingAveragesTrends(Indicator):
    def __init__(self, fast_period: int, slow_period: int, signal_period: int,
                 ma_type=MovingAverageType.EXPONENTIAL):
        check_positive_int(fast_period, "fast_period")
        check_positive_int(slow_period, "slow_period")
        check_positive_int(signal_period, "signal_period")
        if slow_period <= fast_period:
            raise ValueError("slow_period was <= fast_period")
        ma_type = ma_type_required(ma_type)
        super().__init__([fast_period, slow_period, signal_period, ma_type])
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.signal_period = signal_period
        self._fast_ma = MovingAverageFactory.create(fast_period, ma_type)
        self._slow_ma = MovingAverageFactory.create(slow_period, ma_type)
        self._fast_ma_price = deque(maxlen=signal_period + 1)
        self._slow_ma_price = deque(maxlen=signal_period + 1)
        self.long_run = 0
        self.short_run = 0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        self._fast_ma.update_raw(close)
        self._slow_ma.update_raw(close)
        if not self._has_inputs:
            self._set_has_inputs(True)
        if self._slow_ma.initialized:
            self._fast_ma_price.append(self._fast_ma.value)
            self._slow_ma_price.append(self._slow_ma.value)
            fast_diff = self._fast_ma_price[-1] - self._fast_ma_price[0]
            slow_diff = self._slow_ma_price[-1] - self._slow_ma_price[0]
            self.long_run = int((fast_diff > 0.0 and slow_diff < 0.0) or (fast_diff > 0.0 and slow_diff > 0.0))
            self.short_run = int((fast_diff < 0.0 and slow_diff > 0.0) or (fast_diff < 0.0 and slow_diff < 0.0))
            if not self._initialized and len(self._fast_ma_price) >= self.signal_period + 1:
                self._set_initialized(True)

    def _reset(self):
        self._fast_ma.reset()
        self._slow_ma.reset()
        self._fast_ma_price.clear()
        self._slow_ma_price.clear()
        self.long_run = 0
        self.short_run = 0


class IchimokuCloud(Indicator):
    def __init__(self, tenkan_period: int = 9, kijun_period: int = 26, senkou_period: int = 52,
                 displacement: int = 26):
        check_positive_int(tenkan_period, "tenkan_period")
        check_positive_int(kijun_period, "kijun_period")
        check_positive_int(senkou_period, "senkou_period")
        check_positive_int(displacement, "displacement")
        if kijun_period < tenkan_period:
            raise ValueError("kijun_period was < tenkan_period")
        if senkou_period < kijun_period:
            raise ValueError("senkou_period was < kijun_period")
        super().__init__([tenkan_period, kijun_period, senkou_period, displacement])
        self.tenkan_period = tenkan_period
        self.kijun_period = kijun_period
        self.senkou_period = senkou_period
        self.displacement = displacement
        self._highs = deque(maxlen=senkou_period)
        self._lows = deque(maxlen=senkou_period)
        self._spans = deque(maxlen=displacement + 1)
        self.tenkan_sen = 0.0
        self.kijun_sen = 0.0
        self.senkou_span_a = 0.0
        self.senkou_span_b = 0.0
        self.chikou_span = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def _mid(self, n: int) -> float:
        highs = list(self._highs)[-n:]
        lows = list(self._lows)[-n:]
        return (max(highs) + min(lows)) / 2.0

    def update_raw(self, high: float, low: float, close: float):
        if not self._has_inputs:
            self._set_has_inputs(True)
        self._highs.append(high)
        self._lows.append(low)
        n = len(self._highs)
        if n >= self.tenkan_period:
            self.tenkan_sen = self._mid(self.tenkan_period)
        if n >= self.kijun_period:
            self.kijun_sen = self._mid(self.kijun_period)
        if n >= self.senkou_period:
            if not self._initialized:
                self._set_initialized(True)
            self._spans.append(((self.tenkan_sen + self.kijun_sen) / 2.0, self._mid(self.senkou_period), close))
            if len(self._spans) > self.displacement:
                self.senkou_span_a, self.senkou_span_b, self.chikou_span = self._spans[0]

    def _reset(self):
        self._highs.clear()
        self._lows.clear()
        self._spans.clear()
        self.tenkan_sen = 0.0
        self.kijun_sen = 0.0
        self.senkou_span_a = 0.0
        self.senkou_span_b = 0.0
        self.chikou_span = 0.0


class Swings(Indicator):
    def __init__(self, period: int):
        check_positive_int(period, "period")
        super().__init__([period])
        self.period = period
        self._high_inputs = deque(maxlen=period)
        self._low_inputs = deque(maxlen=period)
        self._reset_values()

    def _reset_values(self):
        self.direction = 0
        self.changed = False
        self.high_datetime = None
        self.low_datetime = None
        self.high_price = 0.0
        self.low_price = 0.0
        self.length = 0.0
        self.duration = 0
        self.since_high = 0
        self.since_low = 0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), pd.Timestamp(bar.ts_init, unit="ns", tz="UTC"))

    def update_raw(self, high: float, low: float, timestamp):
        self._high_inputs.append(high)
        self._low_inputs.append(low)
        is_swing_high = high >= max(self._high_inputs)
        is_swing_low = low <= min(self._low_inputs)
        self.changed = False
        if is_swing_high and not is_swing_low:
            if self.direction == -1:
                self.changed = True
            self.high_price = high
            self.high_datetime = timestamp
            self.direction = 1
            self.since_high = 0
            self.since_low += 1
        elif is_swing_low and not is_swing_high:
            if self.direction == 1:
                self.changed = True
            self.low_price = low
            self.low_datetime = timestamp
            self.direction = -1
            self.since_low = 0
            self.since_high += 1
        else:
            self.since_high += 1
            self.since_low += 1
        if not self._has_inputs:
            self._set_has_inputs(True)
        if self._initialized:
            self.length = self.high_price - self.low_price
            self.duration = self.since_low if self.direction == 1 else self.since_high
        elif self.high_price != 0.0 and self.low_price != 0.0:
            self._set_initialized(True)

    def _reset(self):
        self._high_inputs.clear()
        self._low_inputs.clear()
        self._reset_values()
