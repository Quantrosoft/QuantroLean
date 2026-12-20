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
"""zipline.pipeline.factors.technical: technical factors."""
import numpy as np

from ..data.equity_pricing import EquityPricing
from ..term import CustomFactor
from .basic import Returns


class BollingerBands(CustomFactor):
    params = ("k",)
    inputs = (EquityPricing.close,)
    outputs = ("lower", "middle", "upper")

    def compute(self, today, assets, out, close, k):
        with np.errstate(all="ignore"):
            difference = k * np.nanstd(close, axis=0)
            out.middle = middle = np.nanmean(close, axis=0)
            out.upper = middle + difference
            out.lower = middle - difference


class MovingAverageConvergenceDivergenceSignal(CustomFactor):
    inputs = (EquityPricing.close,)
    params = {"fast_period": 12, "slow_period": 26, "signal_period": 9}

    def __init__(self, inputs=None, fast_period=12, slow_period=26, signal_period=9, **kw):
        kw.pop("window_length", None)
        super().__init__(inputs=inputs if inputs is not None else self.inputs,
                         window_length=slow_period + signal_period - 1, fast_period=fast_period,
                         slow_period=slow_period, signal_period=signal_period, **kw)

    @staticmethod
    def _ewma(data, length):
        decay_rate = 1.0 - (2.0 / (1.0 + length))
        return np.average(data, axis=1, weights=np.full(length, decay_rate) ** np.arange(length + 1, 1, -1))

    def compute(self, today, assets, out, close, fast_period, slow_period, signal_period):
        from numpy.lib.stride_tricks import sliding_window_view
        with np.errstate(all="ignore"):
            slow = self._ewma(sliding_window_view(close, self.slow_period, axis=0), self.slow_period)
            fast = self._ewma(sliding_window_view(close, self.fast_period, axis=0)[-len(slow):], self.fast_period)
            macd = fast - slow
            out[:] = self._ewma(macd.T, self.signal_period).T if macd.ndim == 1 else \
                np.average(macd, axis=0, weights=np.full(self.signal_period,
                                                         1.0 - (2.0 / (1.0 + self.signal_period)))
                           ** np.arange(self.signal_period + 1, 1, -1))


MACDSignal = MovingAverageConvergenceDivergenceSignal


class _Rolling(CustomFactor):
    params = ("target_column",)

    def __init__(self, base_factor=None, target=None, correlation_length=None, mask=None, **kw):
        self.target = target
        super().__init__(inputs=[base_factor], window_length=correlation_length)


class RollingPearson(_Rolling):
    def compute(self, today, assets, out, base_data, **params):
        target = getattr(self, "target_data", None)
        with np.errstate(all="ignore"):
            for i in range(base_data.shape[1]):
                out[i] = np.corrcoef(base_data[:, i], target)[0, 1] if target is not None else np.nan

    def __init__(self, base_factor, target, correlation_length, mask=None):
        CustomFactor.__init__(self, inputs=[base_factor], window_length=correlation_length)
        self.target = target


class RollingSpearman(RollingPearson):
    pass


class SimpleBeta(CustomFactor):
    params = ("allowed_missing_count",)

    def __init__(self, target, regression_length, allowed_missing_percentage=0.25):
        CustomFactor.__init__(self, inputs=[Returns(window_length=2)], window_length=regression_length,
                              allowed_missing_count=int(allowed_missing_percentage * regression_length))
        self.target = target

    def existence_targets(self):
        """[ZIP-CHUNK-CHECK] the target over the regression window: window_length - 1 rows before the chunk"""
        return [(self.target, self.window_length - 1)]

    def values(self, engine, day, assets):
        dep = self.inputs[0].window_of(engine, day, assets, self.window_length)
        ind = self.inputs[0].window_of(engine, day, [self.target], self.window_length)[:, 0]
        out = np.full(len(assets), np.nan)
        with np.errstate(all="ignore"):
            for i in range(dep.shape[1]):
                y = dep[:, i]
                ok = ~np.isnan(y) & ~np.isnan(ind)
                if (len(y) - ok.sum()) > self.allowed_missing_count:
                    continue
                x = ind[ok] - ind[ok].mean()
                out[i] = (x * (y[ok] - y[ok].mean())).sum() / (x * x).sum()
        return out
