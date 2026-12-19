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
"""nautilus_trader.indicators.volume: on-balance volume, VWAP, Klinger, pressure.

[VOLUME] Measured on nautilus_trader 1.231.0 (spec29): OBV adds the bar volume when the close is above the open and
subtracts it when below (period 0: cumulative, initialized at once; otherwise the sum of the last `period`); VWAP is
the volume-weighted typical price of the day; Klinger feeds the fast and slow averages the volume signed by the
typical price against the previous one (the first counts as up), and its value is the signal average of fast - slow,
fed from the update the slow average is initialized; pressure = (close - low - (high - close)) / ATR x volume /
average volume, value_cumulative the running sum."""
from collections import deque

import pandas as pd

from .averages import MovingAverageFactory, MovingAverageType, ma_type_required
from .base import Indicator, check_not_negative, check_positive_int, naive_sum
from .volatility import AverageTrueRange


class OnBalanceVolume(Indicator):
    def __init__(self, period: int = 0):
        check_not_negative(period, "period")
        super().__init__([period])
        self.period = period
        self._obv = deque(maxlen=None if period == 0 else period)
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.open), float(bar.close), float(bar.volume))

    def update_raw(self, open: float, close: float, volume: float):  # noqa: A002
        if close > open:
            self._obv.append(volume)
        elif close < open:
            self._obv.append(-volume)
        else:
            self._obv.append(0.0)
        self.value = naive_sum(self._obv)
        if not self._initialized:
            self._set_has_inputs(True)
            if self.period == 0 or len(self._obv) >= self.period:
                self._set_initialized(True)

    def _reset(self):
        self._obv.clear()
        self.value = 0.0


class VolumeWeightedAveragePrice(Indicator):
    def __init__(self):
        super().__init__([])
        self._day = 0
        self._price_volume = 0.0
        self._volume_total = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        typical = (float(bar.close) + float(bar.high) + float(bar.low)) / 3.0
        self.update_raw(typical, float(bar.volume), pd.Timestamp(bar.ts_init, unit="ns", tz="UTC"))

    def update_raw(self, price: float, volume: float, timestamp):
        if timestamp.day != self._day:
            self.reset()
            self._day = timestamp.day
            self.value = price
        if not self._initialized:
            self._set_has_inputs(True)
            self._set_initialized(True)
        if volume == 0.0:
            return
        self._price_volume += price * volume
        self._volume_total += volume
        self.value = self._price_volume / self._volume_total

    def _reset(self):
        self._day = 0
        self._price_volume = 0.0
        self._volume_total = 0.0
        self.value = 0.0


class KlingerVolumeOscillator(Indicator):
    def __init__(self, fast_period: int, slow_period: int, signal_period: int,
                 ma_type=MovingAverageType.EXPONENTIAL):
        check_positive_int(fast_period, "fast_period")
        check_positive_int(slow_period, "slow_period")
        check_positive_int(signal_period, "signal_period")
        if fast_period >= slow_period:
            raise ValueError("fast_period was >= slow_period")
        ma_type = ma_type_required(ma_type)
        super().__init__([fast_period, slow_period, signal_period, ma_type])
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.signal_period = signal_period
        self._fast_ma = MovingAverageFactory.create(fast_period, ma_type)
        self._slow_ma = MovingAverageFactory.create(slow_period, ma_type)
        self._signal_ma = MovingAverageFactory.create(signal_period, ma_type)
        self._previous_typical = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close), float(bar.volume))

    def update_raw(self, high: float, low: float, close: float, volume: float):
        typical = (high + low + close) / 3.0
        signed = volume if typical > self._previous_typical else -volume
        self._fast_ma.update_raw(signed)
        self._slow_ma.update_raw(signed)
        if self._slow_ma.initialized:
            self._signal_ma.update_raw(self._fast_ma.value - self._slow_ma.value)
            self.value = self._signal_ma.value
        if not self._initialized:
            self._set_has_inputs(True)
            if self._signal_ma.initialized:
                self._set_initialized(True)
        self._previous_typical = typical

    def _reset(self):
        self._fast_ma.reset()
        self._slow_ma.reset()
        self._signal_ma.reset()
        self._previous_typical = 0.0
        self.value = 0.0


class Pressure(Indicator):
    def __init__(self, period: int, ma_type=MovingAverageType.EXPONENTIAL, atr_floor: float = 0):
        check_positive_int(period, "period")
        ma_type = ma_type_required(ma_type)
        check_not_negative(atr_floor, "atr_floor")
        super().__init__([period, ma_type, float(atr_floor)])
        self.period = period
        self._atr = AverageTrueRange(period, ma_type, True, atr_floor)
        self._average_volume = MovingAverageFactory.create(period, ma_type)
        self.value = 0.0
        self.value_cumulative = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close), float(bar.volume))

    def update_raw(self, high: float, low: float, close: float, volume: float):
        self._atr.update_raw(high, low, close)
        self._average_volume.update_raw(volume)
        if not self._initialized:
            self._set_has_inputs(True)
            if self._atr.initialized:
                self._set_initialized(True)
        if self._atr.value <= 0.0 or self._average_volume.value == 0.0:
            self.value = 0.0
            return
        relative_volume = volume / self._average_volume.value
        buy_pressure = ((close - low) / self._atr.value) * relative_volume
        sell_pressure = ((high - close) / self._atr.value) * relative_volume
        self.value = buy_pressure - sell_pressure
        self.value_cumulative += self.value

    def _reset(self):
        self._atr.reset()
        self._average_volume.reset()
        self.value = 0.0
        self.value_cumulative = 0.0
