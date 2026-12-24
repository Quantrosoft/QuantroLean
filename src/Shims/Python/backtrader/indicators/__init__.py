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
"""backtrader's indicators, written from their published formulas (names, lines, parameters and defaults as
backtrader documents them).

Window sums are exact to the last bit in nearly every case (compensated summation, like math.fsum); recursive
averages (EMA, SMMA, KAMA ...) run the recursion in the documented order: seed = simple average of the first
`period` values, then prev * (1 - alpha) + value * alpha."""
from __future__ import annotations

import functools
import math

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .._core import (And, Cmp, CmpEx, DivByZero, DivZeroByZero, If, Max, Min, Or, Sum, _as_line, _Ctx)  # noqa: F401
from ..indicator import Indicator, IndicatorBase, LinePlotterIndicator, MtLinePlotterIndicator, builtin  # noqa: F401

NAN = float("nan")
MAXINT = 9223372036854775807


# ------------------------------------------------------------------------------------------------- window helpers
def fsum_windows(x: np.ndarray, p: int) -> np.ndarray:
    """sum of each window of p values ending at i (NaN before p-1), compensated (Neumaier) so that it equals
    math.fsum of the window except in pathological cases"""
    n = len(x)
    out = np.full(n, NAN)
    if p <= 0 or n < p:
        return out
    m = n - p + 1
    s = np.zeros(m)
    c = np.zeros(m)
    with np.errstate(invalid="ignore"):
        for k in range(p):
            v = x[k:k + m]
            t = s + v
            big = np.abs(s) >= np.abs(v)
            c += np.where(big, (s - t) + v, (v - t) + s)
            s = t
        r = s + c
    bad = ~np.isfinite(s)
    r[bad] = s[bad]
    out[p - 1:] = r
    return out


def window_apply(x: np.ndarray, p: int, fn) -> np.ndarray:
    n = len(x)
    out = np.full(n, NAN)
    if n >= p > 0:
        w = sliding_window_view(x, p)
        with np.errstate(invalid="ignore"):
            out[p - 1:] = fn(w)
    return out


def smooth(x: np.ndarray, start: int, period: int, alpha, alpha1) -> np.ndarray:
    """seed at `start` = average of the `period` values ending there, then prev * alpha1 + x * alpha"""
    n = len(x)
    out = np.full(n, NAN)
    if start >= n or start - period + 1 < 0:
        return out
    prev = math.fsum(x[start - period + 1:start + 1].tolist()) / period
    out[start] = prev
    xs = x.tolist()
    if np.ndim(alpha) == 0:
        a, a1 = float(alpha), float(alpha1)
        for i in range(start + 1, n):
            prev = prev * a1 + xs[i] * a
            out[i] = prev
    else:
        al, al1 = np.asarray(alpha).tolist(), np.asarray(alpha1).tolist()
        for i in range(start + 1, n):
            prev = prev * al1[i] + xs[i] * al[i]
            out[i] = prev
    return out


# ------------------------------------------------------------------------------------------------- basic operations
class PeriodN(Indicator):
    params = (("period", 1),)

    def __init__(self, *args, **kwargs):
        self.addminperiod(self.p.period)


class OperationN(PeriodN):
    func = None

    @builtin
    def _ql_vec(self):
        x = self._in()
        n, p, mp = len(x), self.p.period, self._minperiod
        out = np.full(n, NAN)
        f = self.func
        for i in range(max(mp - 1, p - 1), n):
            out[i] = f(x[i - p + 1:i + 1])
        self._out(out)


class BaseApplyN(OperationN):
    params = (("func", None),)

    def __init__(self, *args, **kwargs):
        self.func = self.p.func
        super().__init__()


class ApplyN(BaseApplyN):
    lines = ("apply",)


class Highest(OperationN):
    alias = ("MaxN",)
    lines = ("highest",)

    @builtin
    def _ql_vec(self):
        self._out(window_apply(self._in(), self.p.period, lambda w: w.max(axis=1)))


class Lowest(OperationN):
    alias = ("MinN",)
    lines = ("lowest",)

    @builtin
    def _ql_vec(self):
        self._out(window_apply(self._in(), self.p.period, lambda w: w.min(axis=1)))


MaxN, MinN = Highest, Lowest


class ReduceN(OperationN):
    """functools.reduce(function, last period values); function is a required first argument, as in backtrader. An
    initializer keyword fails when the indicator is computed (TypeError: reduce() takes no keyword arguments), as in
    backtrader, which hands it to reduce as a keyword."""
    lines = ("reduced",)

    def __init__(self, function, **kwargs):
        if "initializer" in kwargs:
            self.func = functools.partial(functools.reduce, function, initializer=kwargs["initializer"])
        else:
            self.func = functools.partial(functools.reduce, function)
        super().__init__()


class SumN(OperationN):
    lines = ("sumn",)

    @builtin
    def _ql_vec(self):
        self._out(fsum_windows(self._in(), self.p.period))


class AnyN(OperationN):
    lines = ("anyn",)

    @builtin
    def _ql_vec(self):
        self._out(window_apply(self._in(), self.p.period, lambda w: np.any(w != 0, axis=1).astype(float)))


class AllN(OperationN):
    lines = ("alln",)

    @builtin
    def _ql_vec(self):
        self._out(window_apply(self._in(), self.p.period, lambda w: np.all(w != 0, axis=1).astype(float)))


class FindFirstIndex(OperationN):
    lines = ("index",)
    params = (("_evalfunc", None),)

    def _ql_index(self, w):
        m = self.p._evalfunc(w)
        return next(i for i, v in enumerate(reversed(w)) if v == m)

    @builtin
    def _ql_vec(self):
        x = self._in()
        n, p = len(x), self.p.period
        out = np.full(n, NAN)
        for i in range(max(self._minperiod - 1, p - 1), n):
            w = x[i - p + 1:i + 1].tolist()
            try:
                out[i] = self._ql_index(w)
            except StopIteration:
                out[i] = NAN
        self._out(out)


class FindFirstIndexHighest(FindFirstIndex):
    params = (("_evalfunc", max),)


class FindFirstIndexLowest(FindFirstIndex):
    params = (("_evalfunc", min),)


class FindLastIndex(FindFirstIndex):
    def _ql_index(self, w):
        m = self.p._evalfunc(w)
        return self.p.period - 1 - next(i for i, v in enumerate(w) if v == m)


class FindLastIndexHighest(FindLastIndex):
    params = (("_evalfunc", max),)


class FindLastIndexLowest(FindLastIndex):
    params = (("_evalfunc", min),)


class Accum(Indicator):
    alias = ("CumSum", "CumulativeSum")
    lines = ("accum",)
    params = (("seed", 0.0),)

    @builtin
    def _ql_vec(self):
        x = self._in()
        out = np.full(len(x), NAN)
        mp = self._minperiod
        acc = self.p.seed
        xs = x.tolist()
        for i in range(mp - 1, len(x)):
            acc = acc + xs[i]
            out[i] = acc
        self._out(out)


CumSum = CumulativeSum = Accum


class Average(PeriodN):
    alias = ("ArithmeticMean", "Mean")
    lines = ("av",)

    @builtin
    def _ql_vec(self):
        self._out(fsum_windows(self._in(), self.p.period) / self.p.period)


ArithmeticMean = Mean = Average


class ExponentialSmoothing(Average):
    alias = ("ExpSmoothing",)
    params = (("alpha", None),)

    def __init__(self, *args, **kwargs):
        self.alpha = self.p.alpha
        if self.alpha is None:
            self.alpha = 2.0 / (1.0 + self.p.period)
        self.alpha1 = 1.0 - self.alpha
        super().__init__()

    @builtin
    def _ql_vec(self):
        self._out(smooth(self._in(), self._minperiod - 1, self.p.period, self.alpha, self.alpha1))


ExpSmoothing = ExponentialSmoothing


class ExponentialSmoothingDynamic(ExponentialSmoothing):
    alias = ("ExpSmoothingDynamic",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        diff = max(0, self.alpha._minperiod - self.p.period)
        self.lines[0].incminperiod(diff)
        self._ql_mp = self._minperiod_lines()

    @builtin
    def _ql_vec(self):
        clock = self.lines[0].clock
        from .._core import _aligned
        al = _aligned(_as_line(self.alpha), clock)
        al1 = _aligned(_as_line(self.alpha1), clock) if not np.isscalar(self.alpha1) else 1.0 - al
        self._out(smooth(self._in(), self._minperiod - 1, self.p.period, al, al1))


ExpSmoothingDynamic = ExponentialSmoothingDynamic


class AverageWeighted(PeriodN):
    alias = ("WeightedAverage",)
    lines = ("av",)
    params = (("coef", 1.0), ("weights", ()))

    @builtin
    def _ql_vec(self):
        x = self._in()
        n, p = len(x), self.p.period
        w = [float(v) for v in self.p.weights]
        out = np.full(n, NAN)
        if n >= p:
            m = n - p + 1
            s = np.zeros(m)
            c = np.zeros(m)
            with np.errstate(invalid="ignore"):
                for k in range(min(p, len(w))):                 # pairs as far as both reach: no weights -> 0
                    v = x[k:k + m] * w[k]
                    t = s + v
                    big = np.abs(s) >= np.abs(v)
                    c += np.where(big, (s - t) + v, (v - t) + s)
                    s = t
                out[p - 1:] = self.p.coef * (s + c)
        self._out(out)


WeightedAverage = AverageWeighted


# ------------------------------------------------------------------------------------------------- moving averages
class MovingAverageBase(Indicator):
    params = (("period", 30),)


class MovingAverageSimple(MovingAverageBase):
    alias = ("SMA", "SimpleMovingAverage")
    lines = ("sma",)

    def __init__(self, *args, **kwargs):
        self.addminperiod(self.p.period)

    @builtin
    def _ql_vec(self):
        self._out(fsum_windows(self._in(), self.p.period) / self.p.period)


SMA = SimpleMovingAverage = MovingAverageSimple


class ExponentialMovingAverage(MovingAverageBase):
    alias = ("EMA", "MovingAverageExponential")
    lines = ("ema",)

    def __init__(self, *args, **kwargs):
        self.alpha = 2.0 / (1.0 + self.p.period)
        self.alpha1 = 1.0 - self.alpha
        self.addminperiod(self.p.period)

    @builtin
    def _ql_vec(self):
        self._out(smooth(self._in(), self._minperiod - 1, self.p.period, self.alpha, self.alpha1))


EMA = MovingAverageExponential = ExponentialMovingAverage


class SmoothedMovingAverage(MovingAverageBase):
    alias = ("SMMA", "WilderMA", "MovingAverageSmoothed", "MovingAverageWilder", "ModifiedMovingAverage")
    lines = ("smma",)

    def __init__(self, *args, **kwargs):
        self.alpha = 1.0 / self.p.period
        self.alpha1 = 1.0 - self.alpha
        self.addminperiod(self.p.period)

    @builtin
    def _ql_vec(self):
        self._out(smooth(self._in(), self._minperiod - 1, self.p.period, self.alpha, self.alpha1))


SMMA = WilderMA = MovingAverageSmoothed = MovingAverageWilder = ModifiedMovingAverage = SmoothedMovingAverage


class WeightedMovingAverage(MovingAverageBase):
    alias = ("WMA", "MovingAverageWeighted")
    lines = ("wma",)

    def __init__(self, *args, **kwargs):
        coef = 2.0 / (self.p.period * (self.p.period + 1.0))
        weights = tuple(float(x) for x in range(1, self.p.period + 1))
        self.lines.wma = AverageWeighted(self.data, period=self.p.period, weights=weights, coef=coef)


WMA = MovingAverageWeighted = WeightedMovingAverage


class AdaptiveMovingAverage(MovingAverageBase):
    alias = ("KAMA", "MovingAverageAdaptive")
    lines = ("kama",)
    params = (("fast", 2), ("slow", 30))

    def __init__(self, *args, **kwargs):
        direction = self.data - self.data(-self.p.period)
        volatility = SumN(abs(self.data - self.data(-1)), period=self.p.period)
        er = abs(direction / volatility)
        fast = 2.0 / (self.p.fast + 1.0)
        slow = 2.0 / (self.p.slow + 1.0)
        sc = pow((er * (fast - slow)) + slow, 2)
        self.lines[0] = ExponentialSmoothingDynamic(self.data, period=self.p.period, alpha=sc)


KAMA = MovingAverageAdaptive = AdaptiveMovingAverage


class DoubleExponentialMovingAverage(MovingAverageBase):
    alias = ("DEMA", "MovingAverageDoubleExponential")
    lines = ("dema",)
    params = (("_movav", ExponentialMovingAverage),)

    def __init__(self, *args, **kwargs):
        ema = self.p._movav(self.data, period=self.p.period)
        ema2 = self.p._movav(ema, period=self.p.period)
        self.lines.dema = 2.0 * ema - ema2


DEMA = MovingAverageDoubleExponential = DoubleExponentialMovingAverage


class TripleExponentialMovingAverage(MovingAverageBase):
    alias = ("TEMA", "MovingAverageTripleExponential")
    lines = ("tema",)
    params = (("_movav", ExponentialMovingAverage),)

    def __init__(self, *args, **kwargs):
        ema1 = self.p._movav(self.data, period=self.p.period)
        ema2 = self.p._movav(ema1, period=self.p.period)
        ema3 = self.p._movav(ema2, period=self.p.period)
        self.lines.tema = 3.0 * ema1 - 3.0 * ema2 + ema3


TEMA = MovingAverageTripleExponential = TripleExponentialMovingAverage


class HullMovingAverage(MovingAverageBase):
    alias = ("HMA", "HullMA")
    lines = ("hma",)
    params = (("_movav", WeightedMovingAverage),)

    def __init__(self, *args, **kwargs):
        wma = self.p._movav(self.data, period=self.p.period)
        wma2 = 2.0 * self.p._movav(self.data, period=self.p.period // 2)
        sqrtperiod = int(math.sqrt(self.p.period))           # truncated, as the reference does (7 -> 2)
        self.lines.hma = self.p._movav(wma2 - wma, period=sqrtperiod)


HMA = HullMA = HullMovingAverage


class ZeroLagExponentialMovingAverage(MovingAverageBase):
    alias = ("ZLEMA", "ZeroLagEma")
    lines = ("zlema",)
    params = (("_movav", ExponentialMovingAverage),)

    def __init__(self, *args, **kwargs):
        lag = (self.p.period - 1) // 2
        data = 2 * self.data - self.data(-lag)
        self.lines.zlema = self.p._movav(data, period=self.p.period)


ZLEMA = ZeroLagEma = ZeroLagExponentialMovingAverage


class ZeroLagIndicator(MovingAverageBase):
    """Ehlers' error-correcting average. The reference computes it bar by bar, after anything a subclass binds to
    its line: its generated Oscillator therefore shows the average itself and its Envelope has NaN bands - both
    reproduced (see _family)"""
    alias = ("ZLIndicator", "ZLInd", "EC", "ErrorCorrecting")
    lines = ("ec",)
    params = (("gainlimit", 50), ("_movav", ExponentialMovingAverage))
    _ql_ref_stepwise = True

    def __init__(self, *args, **kwargs):
        self.ema = self.p._movav(self.data, period=self.p.period)
        self.limits = [x / 10.0 for x in range(-self.p.gainlimit, self.p.gainlimit + 1)]
        self.addminperiod(self.p.period)

    @builtin
    def _ql_vec(self):
        from .._core import _aligned
        clock = self.lines[0].clock
        ema = _aligned(_as_line(self.ema), clock).tolist()
        x = self._in().tolist()
        a, a1 = self.ema.alpha, self.ema.alpha1
        n, mp = len(x), self._minperiod
        out = np.full(n, NAN)
        if mp - 1 < n:
            ec1 = ema[mp - 1]
            out[mp - 1] = ec1
            for i in range(mp, n):
                least, best = MAXINT, ema[i]
                for g in self.limits:
                    ec = a * (ema[i] + g * (x[i] - ec1)) + a1 * ec1
                    err = abs(x[i] - ec)
                    if err < least:
                        least, best = err, ec
                out[i] = ec1 = best
        self._out(out)


ZLIndicator = ZLInd = EC = ErrorCorrecting = ZeroLagIndicator


class DicksonMovingAverage(MovingAverageBase):
    alias = ("DMA", "DicksonMA")
    lines = ("dma",)
    params = (("gainlimit", 50), ("hperiod", 7), ("_movav", ExponentialMovingAverage),
              ("_hma", HullMovingAverage))

    def __init__(self, *args, **kwargs):
        ec = ZeroLagIndicator(period=self.p.period, gainlimit=self.p.gainlimit, _movav=self.p._movav)
        hull = self.p._hma(period=self.p.hperiod)
        self.lines.dma = (ec + hull) / 2.0


DMA = DicksonMA = DicksonMovingAverage


class MovingAverage:
    """MovingAverage.SMA, MovAv.EMA, MovAv.Smoothed ...: the moving averages by name"""
    _movavs = []

    @classmethod
    def register(cls, regcls):
        cls._movavs.append(regcls)
        names = [regcls.__name__] + list(getattr(regcls, "alias", ()))
        for name in names:
            setattr(cls, name, regcls)
            for pre in ("MovingAverage",):
                if name.startswith(pre) and len(name) > len(pre):
                    setattr(cls, name[len(pre):], regcls)
            for suf in ("MovingAverage",):
                if name.endswith(suf) and len(name) > len(suf):
                    setattr(cls, name[:-len(suf)], regcls)


MovAv = MovingAverage
for _ma in (MovingAverageSimple, ExponentialMovingAverage, SmoothedMovingAverage, WeightedMovingAverage,
            AdaptiveMovingAverage, DoubleExponentialMovingAverage, TripleExponentialMovingAverage, HullMovingAverage,
            ZeroLagExponentialMovingAverage, ZeroLagIndicator, DicksonMovingAverage):
    MovingAverage.register(_ma)


# ------------------------------------------------------------------------------------------------- simple differences
class UpDay(Indicator):
    lines = ("upday",)
    params = (("period", 1),)

    def __init__(self, *args, **kwargs):
        self.lines.upday = Max(self.data - self.data(-self.p.period), 0.0)


class DownDay(Indicator):
    lines = ("downday",)
    params = (("period", 1),)

    def __init__(self, *args, **kwargs):
        self.lines.downday = Max(self.data(-self.p.period) - self.data, 0.0)


class UpDayBool(Indicator):
    lines = ("upday",)
    params = (("period", 1),)

    def __init__(self, *args, **kwargs):
        self.lines.upday = self.data > self.data(-self.p.period)


class DownDayBool(Indicator):
    lines = ("downday",)
    params = (("period", 1),)

    def __init__(self, *args, **kwargs):
        self.lines.downday = self.data(-self.p.period) > self.data


class UpMove(Indicator):
    lines = ("upmove",)

    def __init__(self, *args, **kwargs):
        self.lines.upmove = self.data - self.data(-1)


class DownMove(Indicator):
    lines = ("downmove",)

    def __init__(self, *args, **kwargs):
        self.lines.downmove = self.data(-1) - self.data


class Momentum(Indicator):
    lines = ("momentum",)
    params = (("period", 12),)

    def __init__(self, *args, **kwargs):
        self.l.momentum = self.data - self.data(-self.p.period)


class MomentumOscillator(Indicator):
    alias = ("MomentumOsc",)
    lines = ("momosc",)
    params = (("period", 12), ("band", 100.0))

    def __init__(self, *args, **kwargs):
        self.l.momosc = 100.0 * (self.data / self.data(-self.p.period))


MomentumOsc = MomentumOscillator


class RateOfChange(Indicator):
    alias = ("ROC",)
    lines = ("roc",)
    params = (("period", 12),)

    def __init__(self, *args, **kwargs):
        dperiod = self.data(-self.p.period)
        self.l.roc = (self.data - dperiod) / dperiod


ROC = RateOfChange


class RateOfChange100(Indicator):
    alias = ("ROC100",)
    lines = ("roc100",)
    params = (("period", 12),)

    def __init__(self, *args, **kwargs):
        self.l.roc100 = 100.0 * RateOfChange(self.data, period=self.p.period)


ROC100 = RateOfChange100


class PercentChange(Indicator):
    alias = ("PctChange",)
    lines = ("pctchange",)
    params = (("period", 30),)

    def __init__(self, *args, **kwargs):
        self.lines.pctchange = self.data / self.data(-self.p.period) - 1.0


PctChange = PercentChange


class PercentRank(OperationN):
    alias = ("PctRank",)
    lines = ("pctrank",)
    params = (("period", 50), ("func", None))

    def __init__(self, *args, **kwargs):
        self.func = self.p.func or (lambda d: math.fsum(x < d[-1] for x in d) / len(d))
        super().__init__()

    @builtin
    def _ql_vec(self):
        x = self._in()
        if self.p.func is not None:
            return OperationN._ql_vec(self)
        p = self.p.period
        self._out(window_apply(x, p, lambda w: (w < w[:, -1:]).sum(axis=1) / p))


PctRank = PercentRank


class NonZeroDifference(Indicator):
    alias = ("NZD",)
    lines = ("nzd",)
    _mindatas = 2

    @builtin
    def _ql_vec(self):
        a, b = self._in(0), self._in(1)
        n, mp = len(a), self._minperiod
        out = np.full(n, NAN)
        if mp - 1 < n:
            d = (a - b).tolist()
            prev = d[mp - 1]
            out[mp - 1] = prev
            for i in range(mp, n):
                if d[i]:
                    prev = d[i]
                out[i] = prev
        self._out(out)


NZD = NonZeroDifference


class _CrossBase(Indicator):
    _mindatas = 2
    _crossup = True
    lines = ("cross",)

    def __init__(self, *args, **kwargs):
        nzd = NonZeroDifference(self.data0, self.data1)
        if self._crossup:
            before = nzd(-1) < 0.0
            after = self.data0 > self.data1
        else:
            before = nzd(-1) > 0.0
            after = self.data0 < self.data1
        self.lines.cross = And(before, after)


class CrossUp(_CrossBase):
    _crossup = True


class CrossDown(_CrossBase):
    _crossup = False


class CrossOver(Indicator):
    lines = ("crossover",)
    _mindatas = 2

    def __init__(self, *args, **kwargs):
        upcross = CrossUp(self.data0, self.data1)
        downcross = CrossDown(self.data0, self.data1)
        self.lines.crossover = upcross - downcross


# ------------------------------------------------------------------------------------------------- volatility
class TrueHigh(Indicator):
    lines = ("truehigh",)

    def __init__(self, *args, **kwargs):
        self.lines.truehigh = Max(self.data.high, self.data.close(-1))


class TrueLow(Indicator):
    lines = ("truelow",)

    def __init__(self, *args, **kwargs):
        self.lines.truelow = Min(self.data.low, self.data.close(-1))


class TrueRange(Indicator):
    alias = ("TR",)
    lines = ("tr",)

    def __init__(self, *args, **kwargs):
        self.lines.tr = TrueHigh(self.data) - TrueLow(self.data)


TR = TrueRange


class AverageTrueRange(Indicator):
    alias = ("ATR",)
    lines = ("atr",)
    params = (("period", 14), ("movav", SmoothedMovingAverage))

    def __init__(self, *args, **kwargs):
        self.lines.atr = self.p.movav(TR(self.data), period=self.p.period)


ATR = AverageTrueRange


class StandardDeviation(Indicator):
    alias = ("StdDev",)
    lines = ("stddev",)
    params = (("period", 20), ("movav", MovingAverageSimple), ("safepow", True))

    def __init__(self, *args, **kwargs):
        if len(self.datas) > 1:
            mean = self.data1
        else:
            mean = self.p.movav(self.data, period=self.p.period)
        meansq = self.p.movav(pow(self.data, 2), period=self.p.period)
        sqmean = pow(mean, 2)
        if self.p.safepow:
            self.lines.stddev = pow(Max(meansq - sqmean, 0.0), 0.5)
        else:
            self.lines.stddev = pow(meansq - sqmean, 0.5)


StdDev = StandardDeviation


class MeanDeviation(Indicator):
    alias = ("MeanDev",)
    lines = ("meandev",)
    params = (("period", 20), ("movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        if len(self.datas) > 1:
            mean = self.data1
        else:
            mean = self.p.movav(self.data, period=self.p.period)
        absdev = abs(self.data - mean)
        self.lines.meandev = self.p.movav(absdev, period=self.p.period)


MeanDev = MeanDeviation


class BollingerBands(Indicator):
    alias = ("BBands",)
    lines = ("mid", "top", "bot")
    params = (("period", 20), ("devfactor", 2.0), ("movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        self.lines.mid = ma = self.p.movav(self.data, period=self.p.period)
        stddev = self.p.devfactor * StandardDeviation(self.data, ma, period=self.p.period, movav=self.p.movav)
        self.lines.top = ma + stddev
        self.lines.bot = ma - stddev


BBands = BollingerBands


class BollingerBandsPct(BollingerBands):
    lines = ("pctb",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.l.pctb = (self.data - self.l.bot) / (self.l.top - self.l.bot)


# ------------------------------------------------------------------------------------------------- oscillators
class RelativeStrengthIndex(Indicator):
    alias = ("RSI", "RSI_SMMA", "RSI_Wilder")
    lines = ("rsi",)
    params = (("period", 14), ("movav", SmoothedMovingAverage), ("upperband", 70.0), ("lowerband", 30.0),
              ("safediv", False), ("safehigh", 100.0), ("safelow", 50.0), ("lookback", 1))

    def __init__(self, *args, **kwargs):
        upday = UpDay(self.data, period=self.p.lookback)
        downday = DownDay(self.data, period=self.p.lookback)
        maup = self.p.movav(upday, period=self.p.period)
        madown = self.p.movav(downday, period=self.p.period)
        if not self.p.safediv:
            rs = maup / madown
        else:
            highrs = self._rscalc(self.p.safehigh)
            lowrs = self._rscalc(self.p.safelow)
            rs = DivZeroByZero(maup, madown, highrs, lowrs)
        self.lines.rsi = 100.0 - 100.0 / (1.0 + rs)

    def _rscalc(self, rsi):
        try:
            return (-100.0 / (rsi - 100.0)) - 1.0
        except ZeroDivisionError:
            return float("inf")


RSI = RSI_SMMA = RSI_Wilder = RelativeStrengthIndex


class RSI_SMA(RelativeStrengthIndex):
    alias = ("RSI_Cutler",)
    params = (("movav", MovingAverageSimple),)


RSI_Cutler = RSI_SMA


class RSI_EMA(RelativeStrengthIndex):
    params = (("movav", ExponentialMovingAverage),)


class RSI_Safe(RelativeStrengthIndex):
    params = (("safediv", True),)


class RelativeMomentumIndex(RelativeStrengthIndex):
    alias = ("RMI",)
    params = (("period", 20), ("lookback", 5))


RMI = RelativeMomentumIndex


class LaguerreRSI(PeriodN):
    alias = ("LRSI",)
    lines = ("lrsi",)
    params = (("gamma", 0.5), ("period", 6))

    @builtin
    def _ql_vec(self):
        x = self._in().tolist()
        n, mp, g = len(x), self._minperiod, self.p.gamma
        out = np.full(n, NAN)
        l0 = l1 = l2 = l3 = 0.0
        for i in range(mp - 1, n):
            l0_1, l1_1, l2_1 = l0, l1, l2
            l0 = (1.0 - g) * x[i] + g * l0_1
            l1 = -g * l0 + l0_1 + g * l1_1
            l2 = -g * l1 + l1_1 + g * l2_1
            l3 = -g * l2 + l2_1 + g * l3
            cu = cd = 0.0
            if l0 >= l1:
                cu = l0 - l1
            else:
                cd = l1 - l0
            if l1 >= l2:
                cu += l1 - l2
            else:
                cd += l2 - l1
            if l2 >= l3:
                cu += l2 - l3
            else:
                cd += l3 - l2
            den = cu + cd
            out[i] = 1.0 if not den else cu / den
        self._out(out)


LRSI = LaguerreRSI


class LaguerreFilter(PeriodN):
    alias = ("LAGF",)
    lines = ("lfilter",)
    params = (("gamma", 0.5),)

    @builtin
    def _ql_vec(self):
        x = self._in().tolist()
        n, mp, g = len(x), self._minperiod, self.p.gamma
        out = np.full(n, NAN)
        l0 = l1 = l2 = l3 = 0.0
        for i in range(mp - 1, n):
            l0_1, l1_1, l2_1 = l0, l1, l2
            l0 = (1.0 - g) * x[i] + g * l0_1
            l1 = -g * l0 + l0_1 + g * l1_1
            l2 = -g * l1 + l1_1 + g * l2_1
            l3 = -g * l2 + l2_1 + g * l3
            out[i] = (l0 + (2 * l1) + (2 * l2) + l3) / 6
        self._out(out)


LAGF = LaguerreFilter


class _StochasticBase(Indicator):
    lines = ("percK", "percD")
    params = (("period", 14), ("period_dfast", 3), ("movav", MovingAverageSimple), ("upperband", 80.0),
              ("lowerband", 20.0), ("safediv", False), ("safezero", 0.0))

    def __init__(self, *args, **kwargs):
        highesthigh = Highest(self.data.high, period=self.p.period)
        lowestlow = Lowest(self.data.low, period=self.p.period)
        knum = self.data.close - lowestlow
        kden = highesthigh - lowestlow
        if self.p.safediv:
            self.k = 100.0 * DivByZero(knum, kden, zero=self.p.safezero)
        else:
            self.k = 100.0 * (knum / kden)
        self.d = self.p.movav(self.k, period=self.p.period_dfast)


class StochasticFast(_StochasticBase):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.percK = self.k
        self.lines.percD = self.d


class Stochastic(_StochasticBase):
    alias = ("StochasticSlow",)
    params = (("period_dslow", 3),)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.percK = self.d
        self.l.percD = self.p.movav(self.l.percK, period=self.p.period_dslow)


StochasticSlow = Stochastic


class StochasticFull(_StochasticBase):
    lines = ("percDSlow",)
    params = (("period_dslow", 3),)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.percK = self.k
        self.lines.percD = self.d
        self.l.percDSlow = self.p.movav(self.l.percD, period=self.p.period_dslow)


class WilliamsR(Indicator):
    lines = ("percR",)
    params = (("period", 14), ("upperband", -20.0), ("lowerband", -80.0))

    def __init__(self, *args, **kwargs):
        h = Highest(self.data.high, period=self.p.period)
        lo = Lowest(self.data.low, period=self.p.period)
        c = self.data.close
        self.lines.percR = -100.0 * (h - c) / (h - lo)


class WilliamsAD(Indicator):
    lines = ("ad",)

    def __init__(self, *args, **kwargs):
        upday = UpDay(self.data.close)
        downday = DownDay(self.data.close)
        adup = If(upday, self.data.close - TrueLow(self.data), 0.0)
        addown = If(downday, self.data.close - TrueHigh(self.data), 0.0)
        self.lines.ad = Accum(adup + addown)


class CommodityChannelIndex(Indicator):
    alias = ("CCI",)
    lines = ("cci",)
    params = (("period", 20), ("factor", 0.015), ("movav", MovingAverageSimple), ("upperband", 100.0),
              ("lowerband", -100.0))

    def __init__(self, *args, **kwargs):
        tp = (self.data.high + self.data.low + self.data.close) / 3.0
        tpmean = self.p.movav(tp, period=self.p.period)
        dev = tp - tpmean
        meandev = MeanDeviation(tp, tpmean, period=self.p.period, movav=self.p.movav)
        self.lines.cci = dev / (self.p.factor * meandev)


CCI = CommodityChannelIndex


# [FORK-NAMES] three indicators of a widely copied fork of backtrader that scripts written for it use; backtrader itself
# has none of them. They follow the indicators' published formulas.
class AppliedPriceCCI(Indicator):
    """the Commodity Channel Index of one price line, the mean deviation taken from the last bar's mean (as MetaTrader and
    TA-Lib do; CommodityChannelIndex above takes each bar's own mean, as backtrader does)"""
    lines = ("cci",)
    params = (("period", 20), ("factor", 0.015))

    def __init__(self, *args, **kwargs):
        self.addminperiod(self.p.period)

    def next(self):
        last = self.data.get(size=self.p.period)
        mean = math.fsum(last) / self.p.period
        dev = math.fsum(abs(x - mean) for x in last) / self.p.period
        self.lines.cci[0] = (last[-1] - mean) / (self.p.factor * dev) if dev else 0.0


class WeightedPrice(Indicator):
    """(high + low + 2 x close) / 4, MetaTrader's PRICE_WEIGHTED"""
    lines = ("value",)

    def __init__(self, *args, **kwargs):
        self.lines.value = (self.data.high + self.data.low + 2.0 * self.data.close) / 4.0


class MoneyFlowIndex(Indicator):
    """100 x the share of the money flow (typical price x volume) of the last `period` bars that came on bars with a
    typical price above that of the bar before; 100 without any falling bar"""
    lines = ("mfi",)
    params = (("period", 14),)

    def __init__(self, *args, **kwargs):
        self.addminperiod(self.p.period + 1)

    def next(self):
        up = down = 0.0
        d = self.data
        for i in range(1 - self.p.period, 1):
            now = (d.high[i] + d.low[i] + d.close[i]) / 3.0
            before = (d.high[i - 1] + d.low[i - 1] + d.close[i - 1]) / 3.0
            if now > before:
                up += now * d.volume[i]
            elif now < before:
                down += now * d.volume[i]
        self.lines.mfi[0] = 100.0 - 100.0 / (1.0 + up / down) if down else 100.0


MFI = MoneyFlowIndex


class MACD(Indicator):
    lines = ("macd", "signal")
    params = (("period_me1", 12), ("period_me2", 26), ("period_signal", 9), ("movav", ExponentialMovingAverage))

    def __init__(self, *args, **kwargs):
        me1 = self.p.movav(self.data, period=self.p.period_me1)
        me2 = self.p.movav(self.data, period=self.p.period_me2)
        self.lines.macd = me1 - me2
        self.lines.signal = self.p.movav(self.lines.macd, period=self.p.period_signal)


class MACDHisto(MACD):
    alias = ("MACDHistogram",)
    lines = ("histo",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.histo = self.lines.macd - self.lines.signal


MACDHistogram = MACDHisto


class AwesomeOscillator(Indicator):
    alias = ("AwesomeOsc", "AO")
    lines = ("ao",)
    params = (("fast", 5), ("slow", 34), ("movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        median_price = (self.data.high + self.data.low) / 2.0
        sma1 = self.p.movav(median_price, period=self.p.fast)
        sma2 = self.p.movav(median_price, period=self.p.slow)
        self.l.ao = sma1 - sma2


AwesomeOsc = AO = AwesomeOscillator


class AccelerationDecelerationOscillator(Indicator):
    alias = ("AccDeOsc",)
    lines = ("accde",)
    params = (("period", 5), ("movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        ao = AwesomeOscillator()
        self.l.accde = ao - self.p.movav(ao, period=self.p.period)


AccDeOsc = AccelerationDecelerationOscillator


class _PriceOscBase(Indicator):
    params = (("period1", 12), ("period2", 26), ("_movav", ExponentialMovingAverage))

    def __init__(self, *args, **kwargs):
        self.ma1 = self.p._movav(self.data, period=self.p.period1)
        self.ma2 = self.p._movav(self.data, period=self.p.period2)
        self.lines[0] = self.ma1 - self.ma2


class PriceOscillator(_PriceOscBase):
    alias = ("PriceOsc", "AbsolutePriceOscillator", "APO", "AbsPriceOsc")
    lines = ("po",)


PriceOsc = AbsolutePriceOscillator = APO = AbsPriceOsc = PriceOscillator


class PercentagePriceOscillator(_PriceOscBase):
    _long = True
    alias = ("PPO", "PercPriceOsc")
    lines = ("ppo", "signal", "histo")
    params = (("period_signal", 9),)

    def __init__(self, *args, **kwargs):
        super().__init__()
        den = self.ma2 if self._long else self.ma1
        self.lines.ppo = 100.0 * self.lines[0] / den
        self.lines.signal = self.p._movav(self.lines.ppo, period=self.p.period_signal)
        self.lines.histo = self.lines.ppo - self.lines.signal


PPO = PercPriceOsc = PercentagePriceOscillator


class PercentagePriceOscillatorShort(PercentagePriceOscillator):
    _long = False
    alias = ("PPOShort", "PercPriceOscShort")


PPOShort = PercPriceOscShort = PercentagePriceOscillatorShort


class Trix(Indicator):
    alias = ("TRIX",)
    lines = ("trix",)
    params = (("period", 15), ("_rocperiod", 1), ("_movav", ExponentialMovingAverage))

    def __init__(self, *args, **kwargs):
        ema1 = self.p._movav(self.data, period=self.p.period)
        ema2 = self.p._movav(ema1, period=self.p.period)
        ema3 = self.p._movav(ema2, period=self.p.period)
        self.lines.trix = 100.0 * (ema3 / ema3(-self.p._rocperiod) - 1.0)


TRIX = Trix


class TrixSignal(Trix):
    lines = ("signal",)
    params = (("sigperiod", 9),)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.l.signal = self.p._movav(self.lines[0], period=self.p.sigperiod)


class TrueStrengthIndicator(Indicator):
    alias = ("TSI",)
    lines = ("tsi",)
    params = (("period1", 25), ("period2", 13), ("pchange", 1), ("_movav", ExponentialMovingAverage))

    def __init__(self, *args, **kwargs):
        pc = self.data - self.data(-self.p.pchange)
        sm1 = self.p._movav(pc, period=self.p.period1)
        sm12 = self.p._movav(sm1, period=self.p.period2)
        sm2 = self.p._movav(abs(pc), period=self.p.period1)
        sm22 = self.p._movav(sm2, period=self.p.period2)
        self.lines.tsi = 100.0 * (sm12 / sm22)


TSI = TrueStrengthIndicator


class KnowSureThing(Indicator):
    alias = ("KST",)
    lines = ("kst", "signal")
    params = (("rp1", 10), ("rp2", 15), ("rp3", 20), ("rp4", 30), ("rma1", 10), ("rma2", 10), ("rma3", 10),
              ("rma4", 10), ("rsignal", 9), ("rfactors", [1.0, 2.0, 3.0, 4.0]), ("_rmovav", MovingAverageSimple),
              ("_smovav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        rcma1 = self.p._rmovav(ROC100(period=self.p.rp1), period=self.p.rma1)
        rcma2 = self.p._rmovav(ROC100(period=self.p.rp2), period=self.p.rma2)
        rcma3 = self.p._rmovav(ROC100(period=self.p.rp3), period=self.p.rma3)
        rcma4 = self.p._rmovav(ROC100(period=self.p.rp4), period=self.p.rma4)
        f = self.p.rfactors
        self.l.kst = f[0] * rcma1 + f[1] * rcma2 + f[2] * rcma3 + f[3] * rcma4
        self.l.signal = self.p._smovav(self.l.kst, period=self.p.rsignal)


KST = KnowSureThing


class DetrendedPriceOscillator(Indicator):
    alias = ("DPO",)
    lines = ("dpo",)
    params = (("period", 20), ("movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        ma = self.p.movav(self.data, period=self.p.period)
        self.lines.dpo = self.data - ma(-self.p.period // 2 + 1)


DPO = DetrendedPriceOscillator


class PrettyGoodOscillator(Indicator):
    alias = ("PGO", "PrettyGoodOsc")
    lines = ("pgo",)
    params = (("period", 14), ("_movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        movav = self.p._movav(self.data, period=self.p.period)
        self.lines.pgo = (self.data - movav) / ATR(self.data, period=self.p.period)


PGO = PrettyGoodOsc = PrettyGoodOscillator


class UltimateOscillator(Indicator):
    lines = ("uo",)
    params = (("p1", 7), ("p2", 14), ("p3", 28), ("upperband", 70.0), ("lowerband", 30.0))

    def __init__(self, *args, **kwargs):
        bp = self.data.close - TrueLow(self.data)
        tr = TrueRange(self.data)
        av7 = SumN(bp, period=self.p.p1) / SumN(tr, period=self.p.p1)
        av14 = SumN(bp, period=self.p.p2) / SumN(tr, period=self.p.p2)
        av28 = SumN(bp, period=self.p.p3) / SumN(tr, period=self.p.p3)
        factor = 100.0 / (4.0 + 2.0 + 1.0)
        uo = (4.0 * factor) * av7 + (2.0 * factor) * av14 + factor * av28
        self.lines.uo = uo


# ------------------------------------------------------------------------------------------------- directional movement
class _DirectionalIndicator(Indicator):
    params = (("period", 14), ("movav", SmoothedMovingAverage))

    def __init__(self, _plus=True, _minus=True, *args, **kwargs):
        atr = ATR(self.data, period=self.p.period, movav=self.p.movav)
        upmove = self.data.high - self.data.high(-1)
        downmove = self.data.low(-1) - self.data.low
        if _plus:
            plus = And(upmove > downmove, upmove > 0.0)
            plusDM = If(plus, upmove, 0.0)
            plusDMav = self.p.movav(plusDM, period=self.p.period)
            self.DIplus = 100.0 * plusDMav / atr
        if _minus:
            minus = And(downmove > upmove, downmove > 0.0)
            minusDM = If(minus, downmove, 0.0)
            minusDMav = self.p.movav(minusDM, period=self.p.period)
            self.DIminus = 100.0 * minusDMav / atr


class DirectionalIndicator(_DirectionalIndicator):
    alias = ("DI",)
    lines = ("plusDI", "minusDI")

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.plusDI = self.DIplus
        self.lines.minusDI = self.DIminus


DI = DirectionalIndicator


class PlusDirectionalIndicator(_DirectionalIndicator):
    alias = ("PlusDI", "+DI")
    lines = ("plusDI",)

    def __init__(self, *args, **kwargs):
        super().__init__(_minus=False)
        self.lines.plusDI = self.DIplus


PlusDI = PlusDirectionalIndicator


class MinusDirectionalIndicator(_DirectionalIndicator):
    alias = ("MinusDI", "-DI")
    lines = ("minusDI",)

    def __init__(self, *args, **kwargs):
        super().__init__(_plus=False)
        self.lines.minusDI = self.DIminus


MinusDI = MinusDirectionalIndicator


class AverageDirectionalMovementIndex(_DirectionalIndicator):
    alias = ("ADX",)
    lines = ("adx",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        dx = abs(self.DIplus - self.DIminus) / (self.DIplus + self.DIminus)
        self.lines.adx = 100.0 * self.p.movav(dx, period=self.p.period)


ADX = AverageDirectionalMovementIndex


class AverageDirectionalMovementIndexRating(AverageDirectionalMovementIndex):
    alias = ("ADXR",)
    lines = ("adxr",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.adxr = (self.l.adx + self.l.adx(-self.p.period)) / 2.0


ADXR = AverageDirectionalMovementIndexRating


class DirectionalMovementIndex(AverageDirectionalMovementIndex):
    alias = ("DMI",)
    lines = ("plusDI", "minusDI")

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.plusDI = self.DIplus
        self.lines.minusDI = self.DIminus


DMI = DirectionalMovementIndex


class DirectionalMovement(AverageDirectionalMovementIndexRating):
    alias = ("DM",)
    lines = ("plusDI", "minusDI")

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.plusDI = self.DIplus
        self.lines.minusDI = self.DIminus


DM = DirectionalMovement


class _AroonBase(Indicator):
    _up = False
    _down = False
    params = (("period", 14), ("upperband", 70), ("lowerband", 30))

    def __init__(self, *args, **kwargs):
        idxperiod = self.p.period + 1
        if self._up:
            hhidx = FindFirstIndexHighest(self.data.high, period=idxperiod)
            self.up = (100.0 / self.p.period) * (self.p.period - hhidx)
        if self._down:
            llidx = FindFirstIndexLowest(self.data.low, period=idxperiod)
            self.down = (100.0 / self.p.period) * (self.p.period - llidx)


class AroonUp(_AroonBase):
    _up = True
    lines = ("aroonup",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.aroonup = self.up


class AroonDown(_AroonBase):
    _down = True
    lines = ("aroondown",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.aroondown = self.down


class AroonUpDown(_AroonBase):
    _up = _down = True
    alias = ("AroonIndicator",)
    lines = ("aroonup", "aroondown")

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.aroonup = self.up
        self.lines.aroondown = self.down


AroonIndicator = AroonUpDown


class AroonOscillator(_AroonBase):
    _up = _down = True
    alias = ("AroonOsc",)
    lines = ("aroonosc",)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.aroonosc = self.up - self.down


AroonOsc = AroonOscillator


class AroonUpDownOscillator(_AroonBase):
    _up = _down = True
    alias = ("AroonUpDownOsc",)
    lines = ("aroonup", "aroondown", "aroonosc")

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.lines.aroonup = self.up
        self.lines.aroondown = self.down
        self.lines.aroonosc = self.up - self.down


AroonUpDownOsc = AroonUpDownOscillator


# ------------------------------------------------------------------------------------------------- trend / price
class ParabolicSAR(PeriodN):
    alias = ("PSAR",)
    lines = ("psar",)
    params = (("period", 2), ("af", 0.02), ("afmax", 0.2))

    @builtin
    def _ql_vec(self):
        h, lo, c = self._inl("high"), self._inl("low"), self._inl("close")
        n, mp = len(h), self._minperiod
        out = np.full(n, NAN)
        i0 = mp - 1
        if i0 < 1 or i0 >= n:
            self._out(out)
            return
        hs, ls, cs = h.tolist(), lo.tolist(), c.tolist()
        afs, afmax = self.p.af, self.p.afmax
        sar = (hs[i0] + ls[i0]) / 2.0
        af = afs
        if cs[i0] >= cs[i0 - 1]:
            tr, ep = False, ls[i0 - 1]
        else:
            tr, ep = True, hs[i0 - 1]
        for i in range(i0, n):
            hi, low = hs[i], ls[i]
            if (tr and sar >= low) or (not tr and sar <= hi):
                tr = not tr
                sar = ep
                ep = hi if tr else low
                af = afs
            out[i] = sar
            if tr:
                if hi > ep:
                    ep = hi
                    af = min(af + afs, afmax)
            else:
                if low < ep:
                    ep = low
                    af = min(af + afs, afmax)
            sar = sar + af * (ep - sar)
            if tr:
                lo1 = ls[i - 1]
                if sar > low or sar > lo1:
                    sar = min(low, lo1)
            else:
                hi1 = hs[i - 1]
                if sar < hi or sar < hi1:
                    sar = max(hi, hi1)
        self._out(out)


PSAR = ParabolicSAR


class Ichimoku(Indicator):
    lines = ("tenkan_sen", "kijun_sen", "senkou_span_a", "senkou_span_b", "chikou_span")
    params = (("tenkan", 9), ("kijun", 26), ("senkou", 52), ("senkou_lead", 26), ("chikou", 26))

    def __init__(self, *args, **kwargs):
        hi_tenkan = Highest(self.data.high, period=self.p.tenkan)
        lo_tenkan = Lowest(self.data.low, period=self.p.tenkan)
        self.l.tenkan_sen = (hi_tenkan + lo_tenkan) / 2.0
        hi_kijun = Highest(self.data.high, period=self.p.kijun)
        lo_kijun = Lowest(self.data.low, period=self.p.kijun)
        self.l.kijun_sen = (hi_kijun + lo_kijun) / 2.0
        senkou_span_a = (self.l.tenkan_sen + self.l.kijun_sen) / 2.0
        self.l.senkou_span_a = senkou_span_a(-self.p.senkou_lead)
        hi_senkou = Highest(self.data.high, period=self.p.senkou)
        lo_senkou = Lowest(self.data.low, period=self.p.senkou)
        senkou_span_b = (hi_senkou + lo_senkou) / 2.0
        self.l.senkou_span_b = senkou_span_b(-self.p.senkou_lead)
        self.l.chikou_span = self.data.close(self.p.chikou)


class HeikinAshi(Indicator):
    """ha_open starts at (open + close) / 2 of the first bar and ha_close is there from the first bar; ha_high and
    ha_low, and the indicator as a whole, count from the second bar"""
    lines = ("ha_open", "ha_high", "ha_low", "ha_close")
    _nextforce = True

    def __init__(self, *args, **kwargs):
        self.addminperiod(2)
        cerebro = _Ctx.cerebro  # backtrader runs a strategy with this indicator in next mode
        if cerebro is not None and hasattr(cerebro, "_disable_runonce"):
            cerebro._disable_runonce()

    @builtin
    def _ql_vec(self):
        o, h, lo, c = self._inl("open"), self._inl("high"), self._inl("low"), self._inl("close")
        hc = (o + h + lo + c) / 4.0
        n = len(o)
        ho = np.full(n, NAN)
        if n:
            ho[0] = (o[0] + c[0]) / 2.0
            hcs, prev = hc.tolist(), ho[0]
            for i in range(1, n):
                prev = (prev + hcs[i - 1]) / 2.0
                ho[i] = prev
        self.lines.ha_close.arr[:] = hc
        self.lines.ha_open.arr[:] = ho
        hi, low = np.maximum(np.maximum(h, ho), hc), np.minimum(np.minimum(lo, ho), hc)
        if n:
            hi[0] = low[0] = NAN
        self.lines.ha_high.arr[:] = hi
        self.lines.ha_low.arr[:] = low


class PivotPoint(Indicator):
    lines = ("p", "s1", "s2", "r1", "r2")
    params = (("open", False), ("close", False), ("_autoplot", True))

    def __init__(self, *args, **kwargs):
        o, h, lo, c = self.data.open, self.data.high, self.data.low, self.data.close
        if self.p.close:
            self.lines.p = p = (h + lo + 2.0 * c) / 4.0
        elif self.p.open:
            self.lines.p = p = (h + lo + c + o) / 4.0
        else:
            self.lines.p = p = (h + lo + c) / 3.0
        self.lines.s1 = 2.0 * p - h
        self.lines.r1 = 2.0 * p - lo
        self.lines.s2 = p - (h - lo)
        self.lines.r2 = p + (h - lo)


class FibonacciPivotPoint(Indicator):
    lines = ("p", "s1", "s2", "s3", "r1", "r2", "r3")
    params = (("open", False), ("close", False), ("_autoplot", True), ("level1", 0.382), ("level2", 0.618),
              ("level3", 1.0))

    def __init__(self, *args, **kwargs):
        o, h, lo, c = self.data.open, self.data.high, self.data.low, self.data.close
        if self.p.close:
            self.lines.p = p = (h + lo + 2.0 * c) / 4.0
        elif self.p.open:
            self.lines.p = p = (h + lo + c + o) / 4.0
        else:
            self.lines.p = p = (h + lo + c) / 3.0
        self.lines.s1 = p - self.p.level1 * (h - lo)
        self.lines.s2 = p - self.p.level2 * (h - lo)
        self.lines.s3 = p - self.p.level3 * (h - lo)
        self.lines.r1 = p + self.p.level1 * (h - lo)
        self.lines.r2 = p + self.p.level2 * (h - lo)
        self.lines.r3 = p + self.p.level3 * (h - lo)


class DemarkPivotPoint(Indicator):
    lines = ("p", "s1", "r1")
    params = (("open", False), ("close", False), ("_autoplot", True), ("level1", 0.382), ("level2", 0.618),
              ("level3", 1.0))

    def __init__(self, *args, **kwargs):
        o, h, lo, c = self.data.open, self.data.high, self.data.low, self.data.close
        # a falling bar weighs the low twice, a rising one the close and an unchanged one the high - measured against
        # the reference, whose documentation gives the last two the other way round
        x = If(c < o, h + 2.0 * lo + c, If(c > o, h + lo + 2.0 * c, 2.0 * h + lo + c))
        self.lines.p = x / 4.0
        self.lines.s1 = x / 2.0 - h
        self.lines.r1 = x / 2.0 - lo


# ------------------------------------------------------------------------------------------------- envelopes, oscillators
class Envelope(Indicator):
    lines = ("src", "top", "bot")
    params = (("perc", 2.5),)

    def __init__(self, *args, **kwargs):
        self.lines.src = self.data
        perc = self.p.perc / 100.0
        self.lines.top = self.data * (1.0 + perc)
        self.lines.bot = self.data * (1.0 - perc)


class Oscillator(Indicator):
    lines = ("osc",)
    _mindatas = 2

    def __init__(self, *args, **kwargs):
        self.lines.osc = self.data0 - self.data1


def _family(ma):
    """<MA>Envelope and <MA>Oscillator (and the alias variants) for a moving average"""
    linename = ma._ql_lines[0]

    stepwise = getattr(ma, "_ql_ref_stepwise", False)

    class _Env(ma):
        lines = ("top", "bot")
        params = (("perc", 2.5),)

        def __init__(self, *args, **kwargs):
            own = self.lines[0]
            super().__init__(*args, **kwargs)
            perc = self.p.perc / 100.0
            if stepwise:
                return                                          # bands stay NaN, as in the reference
            if self.lines[0] is own:                            # the average fills its own line: bands after it
                self._ql_env_perc = perc
                return
            self.lines.top = self.lines[0] * (1.0 + perc)
            self.lines.bot = self.lines[0] * (1.0 - perc)

        def _ql_after_compute(self):
            perc = getattr(self, "_ql_env_perc", None)
            if perc is not None:
                src = self.lines[0].arr
                self.lines.top.arr[:] = src * (1.0 + perc)
                self.lines.bot.arr[:] = src * (1.0 - perc)

    class _Osc(Indicator):
        lines = (linename,)
        params = ma.params._items

        def __init__(self, *args, **kwargs):
            kw = dict(self.p._getitems())
            avg = ma(self.data, **kw)
            self.lines[0] = avg if stepwise else self.data - avg   # stepwise: the reference shows the average

    out = {}
    for name in [ma.__name__] + list(getattr(ma, "alias", ())):
        if not name.isidentifier():
            continue
        env = type(name + "Envelope", (_Env,), {"__module__": __name__})
        osc = type(name + "Oscillator", (_Osc,), {"__module__": __name__})
        out[name + "Envelope"] = env
        out[name + "Oscillator"] = osc
        out[name + "Osc"] = osc
    return out


for _ma in list(MovingAverage._movavs):
    globals().update(_family(_ma))


class haDelta(Indicator):
    alias = ("haD",)
    lines = ("haDelta", "smoothed")
    params = (("period", 3), ("movav", MovingAverageSimple), ("autoheikin", True))

    def __init__(self, *args, **kwargs):
        d = HeikinAshi(self.data) if self.p.autoheikin else self.data
        self.lines.haDelta = hd = d.close - d.open if not self.p.autoheikin else d.ha_close - d.ha_open
        self.lines.smoothed = self.p.movav(hd, period=self.p.period)


haD = haDelta


class Vortex(Indicator):
    lines = ("vi_plus", "vi_minus")
    params = (("period", 14),)

    def __init__(self, *args, **kwargs):
        h0l1 = abs(self.data.high(0) - self.data.low(-1))
        vm_plus = SumN(h0l1, period=self.p.period)
        l0h1 = abs(self.data.low(0) - self.data.high(-1))
        vm_minus = SumN(l0h1, period=self.p.period)
        h0c1 = abs(self.data.high(0) - self.data.close(-1))
        l0c1 = abs(self.data.low(0) - self.data.close(-1))
        h0l0 = abs(self.data.high(0) - self.data.low(0))
        tr = SumN(Max(h0l0, h0c1, l0c1), period=self.p.period)
        self.l.vi_plus = vm_plus / tr
        self.l.vi_minus = vm_minus / tr


class DV2(Indicator):
    """David Varadi's bounded alternative to RSI(2): the close over the bar's middle ((high + low) / 2), averaged
    over maperiod bars, then ranked in percent among the last period averages"""
    lines = ("dv2",)
    params = (("period", 252), ("maperiod", 2), ("_movav", MovingAverageSimple))

    def __init__(self, *args, **kwargs):
        ratio = self.data.close / ((self.data.high + self.data.low) / 2.0)
        avg = self.p._movav(ratio, period=self.p.maperiod)
        self.lines.dv2 = PercentRank(avg, period=self.p.period) * 100.0


class HurstExponent(PeriodN):
    """Hurst exponent of the last period values: twice the slope of log(sqrt(std of the lag differences)) over
    log(lag) for the lags lag_start (default 2) up to, not including, lag_end (default period // 2).
    Below 0.5 mean-reverting, 0.5 a random walk, above 0.5 trending"""
    alias = ("Hurst",)
    lines = ("hurst",)
    params = (("period", 40), ("lag_start", None), ("lag_end", None))

    @builtin
    def _ql_vec(self):
        x = self._in()
        n, p = len(x), self.p.period
        first = self.p.lag_start if self.p.lag_start is not None else 2
        last = self.p.lag_end if self.p.lag_end is not None else p // 2
        lags = np.arange(first, last)
        loglags = np.log(lags)
        out = np.full(n, NAN)
        with np.errstate(all="ignore"):
            for i in range(p - 1, n):
                w = x[i - p + 1:i + 1]
                tau = [math.sqrt(np.std(w[k:] - w[:-k])) for k in lags]
                out[i] = 2.0 * np.polyfit(loglags, np.log(tau), 1)[0]
        self._out(out)


Hurst = HurstExponent


# --------------------------------------------------------------------------- pairs: regression and cointegration
def _windows_ok(*ws):
    return all(not np.isnan(w).any() for w in ws)


class OLS_Slope_InterceptN(PeriodN):
    """Least-squares line through the last period bars of two datas: data0 = intercept + slope * data1 (the values
    of both datas at the same bars, the current one included). Lines slope and intercept; needs two datas."""
    lines = ("slope", "intercept")
    params = (("period", 10),)

    @builtin
    def _ql_vec(self):
        y, x = self._in(0), self._in(1)
        n, p = len(y), self.p.period
        slope, icpt = np.full(n, NAN), np.full(n, NAN)
        for i in range(p - 1, n):
            wy, wx = y[i - p + 1:i + 1], x[i - p + 1:i + 1]
            if not _windows_ok(wy, wx):
                continue
            coef = np.linalg.lstsq(np.column_stack([np.ones(p), wx]), wy, rcond=None)[0]
            icpt[i], slope[i] = coef[0], coef[1]
        self._out(slope, 0)
        self._out(icpt, 1)


class OLS_TransformationN(PeriodN):
    """Spread of two datas and its z-score: spread = data0 - (slope * data1 + intercept) from OLS_Slope_InterceptN
    with ITS default period (10, as backtrader builds it: the period parameter does not reach the regression);
    spread_mean and spread_std (population) over period bars of the spread; zscore = (spread - mean) / std"""
    lines = ("spread", "spread_mean", "spread_std", "zscore")
    params = (("period", 10),)

    def __init__(self, *args, **kwargs):
        slint = OLS_Slope_InterceptN(*self.datas)
        spread = self.data0 - (slint.slope * self.data1 + slint.intercept)
        self.lines.spread = spread
        self.lines.spread_mean = MovingAverageSimple(spread, period=self.p.period)
        self.lines.spread_std = StandardDeviation(spread, period=self.p.period)
        self.lines.zscore = (spread - self.lines.spread_mean) / self.lines.spread_std


class OLS_BetaN(PeriodN):
    """Beta of data1 on data0 through pandas.ols, which pandas removed (0.20): as backtrader on a current pandas,
    the run stops with AttributeError when the indicator is computed"""
    lines = ("beta",)
    params = (("period", 10),)

    @builtin
    def _ql_vec(self):
        raise AttributeError("module 'pandas' has no attribute 'ols'")


class CointN(PeriodN):
    """Engle-Granger cointegration test of the last period bars of data0 and data1 (statsmodels
    tsa.stattools.coint, trend parameter as there, default 'c'): lines score (the t statistic) and pvalue.
    Needs statsmodels, as backtrader's does."""
    lines = ("score", "pvalue")
    params = (("period", 10), ("trend", "c"))

    @builtin
    def _ql_vec(self):
        from statsmodels.tsa.stattools import coint
        a, b = self._in(0), self._in(1)
        n, p = len(a), self.p.period
        score, pvalue = np.full(n, NAN), np.full(n, NAN)
        for i in range(p - 1, n):
            wa, wb = a[i - p + 1:i + 1], b[i - p + 1:i + 1]
            if not _windows_ok(wa, wb):
                continue
            score[i], pvalue[i], _ = coint(wa, wb, trend=self.p.trend)
        self._out(score, 0)
        self._out(pvalue, 1)
