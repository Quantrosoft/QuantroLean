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
"""nautilus_trader.indicators.volatility: ATR, Bollinger, Donchian, Keltner, VHF, volatility ratio.

[VOLATILITY] Measured on nautilus_trader 1.231.0 (spec29): the true range of the first bar is high - low, later bars
take the previous close into the range when use_previous; the ATR value is the average, at least value_floor;
Bollinger takes the typical price (high + low + close) / 3 of a bar, the mid price of a quote, the price of a trade,
and its deviation is the root mean square of the window around the average's value; Donchian takes the highs and lows
(ask and bid of a quote); Keltner centres an average of the typical price with k ATR either side, the position is
(close - middle) / (upper - middle); VHF is (max - min) / (period x average |change|) over `period` closes, shown once
the average has `period` changes; the volatility ratio is the slow ATR over the fast ATR."""
import math
from collections import deque

import numpy as np

from nautilus_trader.model.enums import PriceType

from .averages import MovingAverageFactory, MovingAverageType, ma_type_required
from .base import Indicator, check_not_negative, check_positive, check_positive_int


class AverageTrueRange(Indicator):
    def __init__(self, period: int, ma_type=MovingAverageType.SIMPLE, use_previous: bool = True,
                 value_floor: float = 0):
        check_positive_int(period, "period")
        ma_type = ma_type_required(ma_type)
        check_not_negative(value_floor, "value_floor")
        super().__init__([period, ma_type, bool(use_previous), float(value_floor)])
        self.period = period
        self._ma = MovingAverageFactory.create(period, ma_type)
        self._use_previous = bool(use_previous)
        self._value_floor = float(value_floor)
        self._previous_close = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        if self._use_previous:
            if not self._has_inputs:
                self._previous_close = close
            self._ma.update_raw(max(high, self._previous_close) - min(low, self._previous_close))
        else:
            self._ma.update_raw(high - low)
        self.value = max(self._ma.value, self._value_floor)
        if not self._initialized:
            self._set_has_inputs(True)
            if self._ma.initialized:
                self._set_initialized(True)
        self._previous_close = close

    def _reset(self):
        self._ma.reset()
        self._previous_close = 0.0
        self.value = 0.0


class BollingerBands(Indicator):
    def __init__(self, period: int, k: float, ma_type=MovingAverageType.SIMPLE):
        check_positive_int(period, "period")
        check_positive(k, "k")
        ma_type = ma_type_required(ma_type)
        super().__init__([period, k, ma_type])
        self.period = period
        self.k = k
        self._ma = MovingAverageFactory.create(period, ma_type)
        self._prices = deque(maxlen=period)
        self.upper = 0.0
        self.middle = 0.0
        self.lower = 0.0

    def handle_quote_tick(self, tick):
        mid = float(tick.extract_price(PriceType.MID))
        self.update_raw(mid, mid, mid)

    def handle_trade_tick(self, tick):
        price = float(tick.price)
        self.update_raw(price, price, price)

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        typical = (high + low + close) / 3.0
        self._prices.append(typical)
        self._ma.update_raw(typical)
        mean = self._ma.value
        std = math.sqrt(float(np.mean((np.asarray(self._prices) - mean) ** 2)))
        self.upper = mean + self.k * std
        self.middle = mean
        self.lower = mean - self.k * std
        if not self._initialized:
            self._set_has_inputs(True)
            if len(self._prices) >= self.period:
                self._set_initialized(True)

    def _reset(self):
        self._ma.reset()
        self._prices.clear()
        self.upper = 0.0
        self.middle = 0.0
        self.lower = 0.0


class DonchianChannel(Indicator):
    def __init__(self, period: int):
        check_positive_int(period, "period")
        super().__init__([period])
        self.period = period
        self._upper_prices = deque(maxlen=period)
        self._lower_prices = deque(maxlen=period)
        self.upper = 0.0
        self.middle = 0.0
        self.lower = 0.0

    def handle_quote_tick(self, tick):
        self.update_raw(float(tick.ask_price), float(tick.bid_price))

    def handle_trade_tick(self, tick):
        price = float(tick.price)
        self.update_raw(price, price)

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low))

    def update_raw(self, high: float, low: float):
        self._upper_prices.append(high)
        self._lower_prices.append(low)
        if not self._initialized:
            self._set_has_inputs(True)
            if len(self._upper_prices) >= self.period and len(self._lower_prices) >= self.period:
                self._set_initialized(True)
        self.upper = max(self._upper_prices)
        self.lower = min(self._lower_prices)
        self.middle = (self.upper + self.lower) / 2.0

    def _reset(self):
        self._upper_prices.clear()
        self._lower_prices.clear()
        self.upper = 0.0
        self.middle = 0.0
        self.lower = 0.0


class KeltnerChannel(Indicator):
    def __init__(self, period: int, k_multiplier: float, ma_type=MovingAverageType.EXPONENTIAL,
                 ma_type_atr=MovingAverageType.SIMPLE, use_previous: bool = True, atr_floor: float = 0):
        check_positive_int(period, "period")
        check_positive(k_multiplier, "k_multiplier")
        ma_type = ma_type_required(ma_type)
        ma_type_atr = ma_type_required(ma_type_atr)
        check_not_negative(atr_floor, "atr_floor")
        super().__init__([period, k_multiplier, ma_type, ma_type_atr, bool(use_previous), float(atr_floor)])
        self.period = period
        self.k_multiplier = k_multiplier
        self._ma = MovingAverageFactory.create(period, ma_type)
        self._atr = AverageTrueRange(period, ma_type_atr, use_previous, atr_floor)
        self.upper = 0.0
        self.middle = 0.0
        self.lower = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        typical = (high + low + close) / 3.0
        self._ma.update_raw(typical)
        self._atr.update_raw(high, low, close)
        self.upper = self._ma.value + self._atr.value * self.k_multiplier
        self.middle = self._ma.value
        self.lower = self._ma.value - self._atr.value * self.k_multiplier
        if not self._initialized:
            self._set_has_inputs(True)
            if self._ma.initialized:
                self._set_initialized(True)

    def _reset(self):
        self._ma.reset()
        self._atr.reset()
        self.upper = 0.0
        self.middle = 0.0
        self.lower = 0.0


class KeltnerPosition(Indicator):
    def __init__(self, period: int, k_multiplier: float, ma_type=MovingAverageType.EXPONENTIAL,
                 ma_type_atr=MovingAverageType.SIMPLE, use_previous: bool = True, atr_floor: float = 0):
        self._kc = KeltnerChannel(period, k_multiplier, ma_type, ma_type_atr, use_previous, atr_floor)
        super().__init__(list(self._kc._params))
        self.period = period
        self.k_multiplier = k_multiplier
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        self._kc.update_raw(high, low, close)
        if not self._initialized:
            self._set_has_inputs(True)
            if self._kc.initialized:
                self._set_initialized(True)
        width = self._kc.upper - self._kc.middle
        if width != 0.0:
            self.value = (close - self._kc.middle) / width

    def _reset(self):
        self._kc.reset()
        self.value = 0.0


class VerticalHorizontalFilter(Indicator):
    def __init__(self, period: int, ma_type=MovingAverageType.SIMPLE):
        check_positive_int(period, "period")
        ma_type = ma_type_required(ma_type)
        super().__init__([period])   # measured: str is "VerticalHorizontalFilter(10)"
        self.period = period
        self._prices = deque(maxlen=period)
        self._ma = MovingAverageFactory.create(period, ma_type)
        self._previous_close = 0.0
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.close))

    def update_raw(self, close: float):
        if not self._has_inputs:
            self._previous_close = close
            self._set_has_inputs(True)
        else:
            self._ma.update_raw(abs(close - self._previous_close))
        self._prices.append(close)
        if not self._initialized and len(self._prices) >= self.period:
            self._set_initialized(True)
        if self._ma.initialized and self._ma.value != 0.0:
            self.value = (max(self._prices) - min(self._prices)) / (self.period * self._ma.value)
        self._previous_close = close

    def _reset(self):
        self._prices.clear()
        self._ma.reset()
        self._previous_close = 0.0
        self.value = 0.0


class VolatilityRatio(Indicator):
    def __init__(self, fast_period: int, slow_period: int, ma_type=MovingAverageType.SIMPLE,
                 use_previous: bool = True, value_floor: float = 0):
        check_positive_int(fast_period, "fast_period")
        check_positive_int(slow_period, "slow_period")
        if fast_period >= slow_period:
            raise ValueError("fast_period was >= slow_period")
        ma_type = ma_type_required(ma_type)
        check_not_negative(value_floor, "value_floor")
        super().__init__([fast_period, slow_period, ma_type, bool(use_previous), float(value_floor)])
        self.fast_period = fast_period
        self.slow_period = slow_period
        self._atr_fast = AverageTrueRange(fast_period, ma_type, use_previous, value_floor)
        self._atr_slow = AverageTrueRange(slow_period, ma_type, use_previous, value_floor)
        self.value = 0.0

    def handle_bar(self, bar):
        self.update_raw(float(bar.high), float(bar.low), float(bar.close))

    def update_raw(self, high: float, low: float, close: float):
        self._atr_fast.update_raw(high, low, close)
        self._atr_slow.update_raw(high, low, close)
        if self._atr_fast.value > 0.0:   # measured: the slow ATR over the fast one (spec29 bar 3: 0.9315)
            self.value = self._atr_slow.value / self._atr_fast.value
        if not self._initialized:
            self._set_has_inputs(True)
            if self._atr_fast.initialized and self._atr_slow.initialized:
                self._set_initialized(True)

    def _reset(self):
        self._atr_fast.reset()
        self._atr_slow.reset()
        self.value = 0.0
