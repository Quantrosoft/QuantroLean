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
"""Momentum indicators of the `ta` shim (ta.momentum): same classes, functions, defaults and output names as the
library, computed by this module."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ta.utils import IndicatorMixin, _ema, _roll


def _mp(fillna: bool, window: int) -> int:
    return 0 if fillna else window


class RSIIndicator(IndicatorMixin):
    """Wilder-style RSI from exponential averages (alpha 1/window) that start on the first change"""

    def __init__(self, close: pd.Series, window: int = 14, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna
        self._run()

    def _run(self):
        change = self._close.diff(1)
        gain = change.where(change > 0, 0.0)
        loss = -change.where(change < 0, 0.0)
        mp = _mp(self._fillna, self._window)
        avg_gain = gain.ewm(alpha=1 / self._window, min_periods=mp, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1 / self._window, min_periods=mp, adjust=False).mean()
        ratio = avg_gain / avg_loss
        self._rsi = pd.Series(np.where(avg_loss == 0, 100, 100 - 100 / (1 + ratio)), index=self._close.index)

    def rsi(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._rsi, value=50), name="rsi")


class TSIIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window_slow: int = 25, window_fast: int = 13, fillna: bool = False):
        self._close, self._window_slow, self._window_fast, self._fillna = close, window_slow, window_fast, fillna
        self._run()

    def _run(self):
        change = self._close - self._close.shift(1)
        mp_slow = _mp(self._fillna, self._window_slow)
        mp_fast = _mp(self._fillna, self._window_fast)

        def double(x):
            first = x.ewm(span=self._window_slow, min_periods=mp_slow, adjust=False).mean()
            return first.ewm(span=self._window_fast, min_periods=mp_fast, adjust=False).mean()

        self._tsi = double(change) / double(abs(change))
        self._tsi *= 100

    def tsi(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._tsi, value=0), name="tsi")


class UltimateOscillator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window1: int = 7, window2: int = 14,
                 window3: int = 28, weight1: float = 4.0, weight2: float = 2.0, weight3: float = 1.0,
                 fillna: bool = False):
        self._high, self._low, self._close = high, low, close
        self._window1, self._window2, self._window3 = window1, window2, window3
        self._weight1, self._weight2, self._weight3 = weight1, weight2, weight3
        self._fillna = fillna
        self._run()

    def _run(self):
        prev = self._close.shift(1)
        tr = self._true_range(self._high, self._low, prev)
        floor = pd.Series(np.minimum(self._low.to_numpy(dtype=float), prev.to_numpy(dtype=float)),
                          index=self._close.index)
        pressure = self._close - floor

        def avg(w):
            mp = _mp(self._fillna, w)
            return _roll(pressure, w, "sum", mp) / _roll(tr, w, "sum", mp)

        a1, a2, a3 = avg(self._window1), avg(self._window2), avg(self._window3)
        self._uo = 100.0 * (self._weight1 * a1 + self._weight2 * a2 + self._weight3 * a3) / (
            self._weight1 + self._weight2 + self._weight3)

    def ultimate_oscillator(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._uo, value=50), name="uo")


class StochasticOscillator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14,
                 smooth_window: int = 3, fillna: bool = False):
        self._close, self._high, self._low = close, high, low
        self._window, self._smooth_window, self._fillna = window, smooth_window, fillna
        self._run()

    def _run(self):
        mp = _mp(self._fillna, self._window)
        lowest = _roll(self._low, self._window, "min", mp)
        highest = _roll(self._high, self._window, "max", mp)
        self._stoch_k = 100 * (self._close - lowest) / (highest - lowest)

    def stoch(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._stoch_k, value=50), name="stoch_k")

    def stoch_signal(self) -> pd.Series:
        d = _roll(self._stoch_k, self._smooth_window, "mean", _mp(self._fillna, self._smooth_window))
        return pd.Series(self._check_fillna(d, value=50), name="stoch_k_signal")


class KAMAIndicator(IndicatorMixin):
    """Kaufman's adaptive average. Like the library, the change over `window` bars and the one-bar changes wrap
    around the series' ends (np.roll), so the first values compare against the last bars."""

    def __init__(self, close: pd.Series, window: int = 10, pow1: int = 2, pow2: int = 30, fillna: bool = False):
        self._close, self._window, self._pow1, self._pow2, self._fillna = close, window, pow1, pow2, fillna
        self._run()

    def _run(self):
        price = self._close.values
        steps = pd.Series(abs(self._close - np.roll(price, 1)))
        direction = abs(price - np.roll(price, self._window))
        path = _roll(steps, self._window, "sum", _mp(self._fillna, self._window)).to_numpy(dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(path != 0, direction / path, 0.0)
        fast, slow = 2.0 / (self._pow1 + 1), 2.0 / (self._pow2 + 1.0)
        sc = (ratio * (fast - slow) + 2 / (self._pow2 + 1.0)) ** 2.0
        out = np.zeros(sc.size)
        started = False
        for i in range(sc.size):
            if np.isnan(sc[i]):
                out[i] = np.nan
            elif not started:
                out[i] = price[i]
                started = True
            else:
                out[i] = out[i - 1] + sc[i] * (price[i] - out[i - 1])
        self._kama = out

    def kama(self) -> pd.Series:
        s = pd.Series(self._kama, index=self._close.index)
        return pd.Series(self._check_fillna(s, value=self._close), name="kama")


class ROCIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 12, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna
        self._run()

    def _run(self):
        before = self._close.shift(self._window)
        self._roc = (self._close - before) / before * 100

    def roc(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._roc), name="roc")


class AwesomeOscillatorIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, window1: int = 5, window2: int = 34, fillna: bool = False):
        self._high, self._low, self._window1, self._window2, self._fillna = high, low, window1, window2, fillna
        self._run()

    def _run(self):
        mid = 0.5 * (self._high + self._low)
        self._ao = (_roll(mid, self._window1, "mean", _mp(self._fillna, self._window1))
                    - _roll(mid, self._window2, "mean", _mp(self._fillna, self._window2)))

    def awesome_oscillator(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._ao, value=0), name="ao")


class WilliamsRIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, lbp: int = 14, fillna: bool = False):
        self._high, self._low, self._close, self._lbp, self._fillna = high, low, close, lbp, fillna
        self._run()

    def _run(self):
        mp = _mp(self._fillna, self._lbp)
        hh = _roll(self._high, self._lbp, "max", mp)
        ll = _roll(self._low, self._lbp, "min", mp)
        self._wr = -100 * (hh - self._close) / (hh - ll)

    def williams_r(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._wr, value=-50), name="wr")


class StochRSIIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 14, smooth1: int = 3, smooth2: int = 3, fillna: bool = False):
        self._close, self._window, self._smooth1, self._smooth2, self._fillna = close, window, smooth1, smooth2, fillna
        self._run()

    def _run(self):
        self._rsi = RSIIndicator(close=self._close, window=self._window, fillna=self._fillna).rsi()
        lo = _roll(self._rsi, self._window, "min")
        hi = _roll(self._rsi, self._window, "max")
        self._stochrsi = (self._rsi - lo) / (hi - lo)
        self._stochrsi_k = _roll(self._stochrsi, self._smooth1, "mean")

    def stochrsi(self):
        return pd.Series(self._check_fillna(self._stochrsi), name="stochrsi")

    def stochrsi_k(self):
        return pd.Series(self._check_fillna(self._stochrsi_k), name="stochrsi_k")

    def stochrsi_d(self):
        d = _roll(self._stochrsi_k, self._smooth2, "mean")
        return pd.Series(self._check_fillna(d), name="stochrsi_d")


class _PercentOscillator(IndicatorMixin):
    _tag = ""

    def __init__(self, series, window_slow, window_fast, window_sign, fillna):
        self._window_slow, self._window_fast, self._window_sign, self._fillna = (
            window_slow, window_fast, window_sign, fillna)
        fast = _ema(series, window_fast, fillna)
        slow = _ema(series, window_slow, fillna)
        self._line = (fast - slow) / slow * 100
        self._signal = _ema(self._line, window_sign, fillna)
        self._hist = self._line - self._signal

    def _out(self, s, part):
        return pd.Series(self._check_fillna(s, value=0),
                         name=f"{self._tag}{part}_{self._window_fast}_{self._window_slow}")


class PercentagePriceOscillator(_PercentOscillator):
    _tag = "PPO"

    def __init__(self, close: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
                 fillna: bool = False):
        self._close = close
        super().__init__(close, window_slow, window_fast, window_sign, fillna)
        self._ppo, self._ppo_signal, self._ppo_hist = self._line, self._signal, self._hist

    def ppo(self):
        return self._out(self._ppo, "")

    def ppo_signal(self):
        return self._out(self._ppo_signal, "_sign")

    def ppo_hist(self):
        return self._out(self._ppo_hist, "_hist")


class PercentageVolumeOscillator(_PercentOscillator):
    _tag = "PVO"

    def __init__(self, volume: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
                 fillna: bool = False):
        self._volume = volume
        super().__init__(volume, window_slow, window_fast, window_sign, fillna)
        self._pvo, self._pvo_signal, self._pvo_hist = self._line, self._signal, self._hist

    def pvo(self) -> pd.Series:
        return self._out(self._pvo, "")

    def pvo_signal(self) -> pd.Series:
        return self._out(self._pvo_signal, "_sign")

    def pvo_hist(self) -> pd.Series:
        return self._out(self._pvo_hist, "_hist")


def rsi(close, window=14, fillna=False) -> pd.Series:
    return RSIIndicator(close=close, window=window, fillna=fillna).rsi()


def tsi(close, window_slow=25, window_fast=13, fillna=False) -> pd.Series:
    return TSIIndicator(close=close, window_slow=window_slow, window_fast=window_fast, fillna=fillna).tsi()


def ultimate_oscillator(high, low, close, window1=7, window2=14, window3=28, weight1=4.0, weight2=2.0, weight3=1.0,
                        fillna=False) -> pd.Series:
    return UltimateOscillator(high=high, low=low, close=close, window1=window1, window2=window2, window3=window3,
                              weight1=weight1, weight2=weight2, weight3=weight3,
                              fillna=fillna).ultimate_oscillator()


def stoch(high, low, close, window=14, smooth_window=3, fillna=False) -> pd.Series:
    return StochasticOscillator(high=high, low=low, close=close, window=window, smooth_window=smooth_window,
                                fillna=fillna).stoch()


def stoch_signal(high, low, close, window=14, smooth_window=3, fillna=False) -> pd.Series:
    return StochasticOscillator(high=high, low=low, close=close, window=window, smooth_window=smooth_window,
                                fillna=fillna).stoch_signal()


def williams_r(high, low, close, lbp=14, fillna=False) -> pd.Series:
    return WilliamsRIndicator(high=high, low=low, close=close, lbp=lbp, fillna=fillna).williams_r()


def awesome_oscillator(high, low, window1=5, window2=34, fillna=False) -> pd.Series:
    return AwesomeOscillatorIndicator(high=high, low=low, window1=window1, window2=window2,
                                      fillna=fillna).awesome_oscillator()


def kama(close, window=10, pow1=2, pow2=30, fillna=False) -> pd.Series:
    return KAMAIndicator(close=close, window=window, pow1=pow1, pow2=pow2, fillna=fillna).kama()


def roc(close: pd.Series, window: int = 12, fillna: bool = False) -> pd.Series:
    return ROCIndicator(close=close, window=window, fillna=fillna).roc()


def stochrsi(close: pd.Series, window: int = 14, smooth1: int = 3, smooth2: int = 3,
             fillna: bool = False) -> pd.Series:
    return StochRSIIndicator(close=close, window=window, smooth1=smooth1, smooth2=smooth2, fillna=fillna).stochrsi()


def stochrsi_k(close: pd.Series, window: int = 14, smooth1: int = 3, smooth2: int = 3,
               fillna: bool = False) -> pd.Series:
    return StochRSIIndicator(close=close, window=window, smooth1=smooth1, smooth2=smooth2,
                             fillna=fillna).stochrsi_k()


def stochrsi_d(close: pd.Series, window: int = 14, smooth1: int = 3, smooth2: int = 3,
               fillna: bool = False) -> pd.Series:
    return StochRSIIndicator(close=close, window=window, smooth1=smooth1, smooth2=smooth2,
                             fillna=fillna).stochrsi_d()


def ppo(close: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
        fillna: bool = False) -> pd.Series:
    return PercentagePriceOscillator(close=close, window_slow=window_slow, window_fast=window_fast,
                                     window_sign=window_sign, fillna=fillna).ppo()


def ppo_signal(close: pd.Series, window_slow=26, window_fast=12, window_sign=9, fillna=False) -> pd.Series:
    return PercentagePriceOscillator(close=close, window_slow=window_slow, window_fast=window_fast,
                                     window_sign=window_sign, fillna=fillna).ppo_signal()


def ppo_hist(close: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
             fillna: bool = False) -> pd.Series:
    return PercentagePriceOscillator(close=close, window_slow=window_slow, window_fast=window_fast,
                                     window_sign=window_sign, fillna=fillna).ppo_hist()


def pvo(volume: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
        fillna: bool = False) -> pd.Series:
    return PercentageVolumeOscillator(volume=volume, window_slow=window_slow, window_fast=window_fast,
                                      window_sign=window_sign, fillna=fillna).pvo()


def pvo_signal(volume: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
               fillna: bool = False) -> pd.Series:
    return PercentageVolumeOscillator(volume=volume, window_slow=window_slow, window_fast=window_fast,
                                      window_sign=window_sign, fillna=fillna).pvo_signal()


def pvo_hist(volume: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
             fillna: bool = False) -> pd.Series:
    return PercentageVolumeOscillator(volume=volume, window_slow=window_slow, window_fast=window_fast,
                                      window_sign=window_sign, fillna=fillna).pvo_hist()
