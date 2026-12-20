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
"""zipline.pipeline.factors.basic: the built-in factors.

[ZIP-FACTORS] measured in probe 11: SimpleMovingAverage = nanmean of the window; Returns = last / first - 1;
DailyReturns = Returns over 2 rows; AverageDollarVolume = nansum(close * volume) / window length; RSI over the
window's differences: 100 - 100 / (1 + mean up / mean down)."""
import numpy as np

from ..data.equity_pricing import EquityPricing
from ..term import CustomFactor, NotSpecified


def _nan(*a):
    return np.errstate(all="ignore")


class SimpleMovingAverage(CustomFactor):
    params = ()
    window_safe = True

    def compute(self, today, assets, out, data):
        with _nan():
            out[:] = np.nanmean(data, axis=0)


class Returns(CustomFactor):
    inputs = [EquityPricing.close]
    window_safe = True

    def _validate(self):
        if self.window_length < 2:
            raise ValueError("'Returns' expected a window length of at least 2, but was given %d." %
                             self.window_length)

    def compute(self, today, assets, out, close):
        with _nan():
            out[:] = (close[-1] - close[0]) / close[0]


class DailyReturns(Returns):
    inputs = [EquityPricing.close]
    window_length = 2


class PercentChange(CustomFactor):
    window_safe = True

    def compute(self, today, assets, out, values):
        with _nan():
            out[:] = (values[-1] - values[0]) / np.abs(values[0])


class AverageDollarVolume(CustomFactor):
    inputs = [EquityPricing.close, EquityPricing.volume]

    def compute(self, today, assets, out, close, volume):
        with _nan():
            out[:] = np.nansum(close * volume, axis=0) / len(close)


class RSI(CustomFactor):
    window_length = 15
    inputs = (EquityPricing.close,)
    window_safe = True

    def compute(self, today, assets, out, closes):
        with _nan():
            diffs = np.diff(closes, axis=0)
            ups = np.nanmean(np.clip(diffs, 0, np.inf), axis=0)
            downs = np.abs(np.nanmean(np.clip(diffs, -np.inf, 0), axis=0))
            out[:] = 100 - (100 / (1 + (ups / downs)))


class VWAP(CustomFactor):
    inputs = (EquityPricing.close, EquityPricing.volume)

    def compute(self, today, assets, out, close, volume):
        with _nan():
            out[:] = np.nansum(close * volume, axis=0) / np.nansum(volume, axis=0)


class MaxDrawdown(CustomFactor):
    window_safe = True

    def compute(self, today, assets, out, data):
        with _nan():
            drawdowns = np.fmax.accumulate(data, axis=0) - data
            drawdowns[np.isnan(drawdowns)] = -np.inf
            drawdown_ends = np.argmax(drawdowns, axis=0)
            for i, end in enumerate(drawdown_ends):
                peak = np.nanmax(data[: end + 1, i])
                out[i] = (peak - data[end, i]) / data[end, i]


class AnnualizedVolatility(CustomFactor):
    params = {"annualization_factor": 252.0}
    window_length = 252

    def compute(self, today, assets, out, returns, annualization_factor):
        with _nan():
            out[:] = np.nanstd(returns, axis=0) * (annualization_factor ** 0.5)

    def __init__(self, inputs=NotSpecified, window_length=NotSpecified, annualization_factor=252.0, **kw):
        if inputs is NotSpecified:
            inputs = [Returns(window_length=2)]
        super().__init__(inputs=inputs, window_length=window_length, annualization_factor=annualization_factor, **kw)


class ExponentialWeightedMovingAverage(CustomFactor):
    params = ("decay_rate",)
    window_safe = True

    @classmethod
    def from_span(cls, inputs, window_length, span, **kwargs):
        if span <= 1:
            raise ValueError("`span` must be a positive number. %s was passed." % span)
        decay_rate = 1.0 - (2.0 / (1.0 + span))
        return cls(inputs=inputs, window_length=window_length, decay_rate=decay_rate, **kwargs)

    @classmethod
    def from_halflife(cls, inputs, window_length, halflife, **kwargs):
        if halflife <= 0:
            raise ValueError("`span` must be a positive number. %s was passed." % halflife)
        decay_rate = np.exp(np.log(0.5) / halflife)
        return cls(inputs=inputs, window_length=window_length, decay_rate=decay_rate, **kwargs)

    @classmethod
    def from_center_of_mass(cls, inputs, window_length, center_of_mass, **kwargs):
        return cls(inputs=inputs, window_length=window_length, decay_rate=(1.0 - (1.0 / (1.0 + center_of_mass))),
                   **kwargs)

    def compute(self, today, assets, out, data, decay_rate):
        weights = np.full(len(data), decay_rate, dtype=float) ** np.arange(len(data) + 1, 1, -1)
        with _nan():
            out[:] = np.average(data, axis=0, weights=weights)


class ExponentialWeightedMovingStdDev(ExponentialWeightedMovingAverage):
    def compute(self, today, assets, out, data, decay_rate):
        weights = np.full(len(data), decay_rate, dtype=float) ** np.arange(len(data) + 1, 1, -1)
        with _nan():
            mean = np.average(data, axis=0, weights=weights)
            variance = np.average((data - mean) ** 2, axis=0, weights=weights)
            out[:] = np.sqrt(variance)


EWMA = ExponentialWeightedMovingAverage
EWMSTD = ExponentialWeightedMovingStdDev


class LinearWeightedMovingAverage(CustomFactor):
    window_safe = True

    def compute(self, today, assets, out, data):
        ndays = data.shape[0]
        weights = np.arange(1, ndays + 1, dtype=float).reshape(ndays, 1)
        with _nan():
            out[:] = np.nansum(data * weights, axis=0) / weights.sum()


class Clip(CustomFactor):
    window_length = 1
    params = ("min_bound", "max_bound")
    window_safe = True

    def compute(self, today, assets, out, values, min_bound, max_bound):
        np.clip(values[-1], min_bound, max_bound, out=out)
