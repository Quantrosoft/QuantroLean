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
"""Volume indicators of the `ta` shim (ta.volume): same classes, functions, defaults and output names as the
library, computed by this module."""
from __future__ import annotations

import typing as tp

import numpy as np
import pandas as pd

from ta.utils import IndicatorMixin, _ema, _roll, _window_apply


def _mp(fillna: bool, window: int) -> int:
    return 0 if fillna else window


def _close_location(high, low, close) -> pd.Series:
    """where the close sits in the bar, -1 (low) .. +1 (high); a bar without range counts 0"""
    return ((close - low - (high - close)) / (high - low)).fillna(0.0)


class AccDistIndexIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, fillna: bool = False):
        self._high, self._low, self._close, self._volume, self._fillna = high, low, close, volume, fillna
        self._run()

    def _run(self):
        self._adi = (_close_location(self._high, self._low, self._close) * self._volume).cumsum()

    def acc_dist_index(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._adi, value=0), name="adi")


class OnBalanceVolumeIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, volume: pd.Series, fillna: bool = False):
        self._close, self._volume, self._fillna = close, volume, fillna
        self._run()

    def _run(self):
        signed = np.where(self._close < self._close.shift(1), -self._volume, self._volume)
        self._obv = pd.Series(signed, index=self._close.index).cumsum()

    def on_balance_volume(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._obv, value=0), name="obv")


class ChaikinMoneyFlowIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, window: int = 20,
                 fillna: bool = False):
        self._high, self._low, self._close, self._volume = high, low, close, volume
        self._window, self._fillna = window, fillna
        self._run()

    def _run(self):
        flow = _close_location(self._high, self._low, self._close)
        flow *= self._volume
        mp = _mp(self._fillna, self._window)
        self._cmf = _roll(flow, self._window, "sum", mp) / _roll(self._volume, self._window, "sum", mp)

    def chaikin_money_flow(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._cmf, value=0), name="cmf")


class ForceIndexIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, volume: pd.Series, window: int = 13, fillna: bool = False):
        self._close, self._volume, self._window, self._fillna = close, volume, window, fillna
        self._run()

    def _run(self):
        self._fi = _ema((self._close - self._close.shift(1)) * self._volume, self._window, fillna=self._fillna)

    def force_index(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._fi, value=0), name=f"fi_{self._window}")


class EaseOfMovementIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, volume: pd.Series, window: int = 14, fillna: bool = False):
        self._high, self._low, self._volume, self._window, self._fillna = high, low, volume, window, fillna
        self._run()

    def _run(self):
        self._emv = (self._high.diff(1) + self._low.diff(1)) * (self._high - self._low) / (2 * self._volume)
        self._emv *= 100000000

    def ease_of_movement(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._emv, value=0), name=f"eom_{self._window}")

    def sma_ease_of_movement(self) -> pd.Series:
        avg = _roll(self._emv, self._window, "mean", _mp(self._fillna, self._window))
        return pd.Series(self._check_fillna(avg, value=0), name=f"sma_eom_{self._window}")


class VolumePriceTrendIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, volume: pd.Series, fillna: bool = False,
                 smoothing_factor: tp.Optional[int] = None, dropnans: bool = False):
        self._close, self._volume, self._fillna = close, volume, fillna
        self._smoothing_factor, self._dropnans = smoothing_factor, dropnans
        self._run()

    def _run(self):
        self._vpt = (self._close.pct_change() * self._volume).cumsum()
        if self._smoothing_factor:
            self._vpt = _roll(self._vpt, self._smoothing_factor, "mean",
                              _mp(self._fillna, self._smoothing_factor))
        if self._dropnans:
            self._vpt = self._vpt.dropna()

    def volume_price_trend(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._vpt, value=0), name="vpt")


class NegativeVolumeIndexIndicator(IndicatorMixin):
    """starts at 1000 and moves with the price only on bars whose volume fell"""

    def __init__(self, close: pd.Series, volume: pd.Series, fillna: bool = False):
        self._close, self._volume, self._fillna = close, volume, fillna
        self._run()

    def _run(self):
        change = self._close.pct_change().to_numpy(dtype=float).tolist()
        fell = (self._volume.shift(1) > self._volume).to_numpy().tolist()
        n = len(change)
        vals = [np.nan] * n
        if n:
            vals[0] = 1000.0
        for i in range(1, n):
            vals[i] = vals[i - 1] * (1.0 + change[i]) if fell[i] else vals[i - 1]
        self._nvi = pd.Series(vals, index=self._close.index, dtype="float64", name="nvi")

    def negative_volume_index(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._nvi, value=1000), name="nvi")


class MFIIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, window: int = 14,
                 fillna: bool = False):
        self._high, self._low, self._close, self._volume = high, low, close, volume
        self._window, self._fillna = window, fillna
        self._run()

    def _run(self):
        typical = (self._high + self._low + self._close) / 3.0
        before = typical.shift(1)
        direction = np.where(typical > before, 1, np.where(typical < before, -1, 0))
        flow = typical * self._volume * direction
        mp = _mp(self._fillna, self._window)
        plus = _window_apply(flow, self._window, mp, lambda r: np.where(r >= 0.0, r, 0.0).sum(axis=1))
        minus = np.abs(_window_apply(flow, self._window, mp, lambda r: np.where(r < 0.0, r, 0.0).sum(axis=1)))
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = pd.Series(plus, index=typical.index) / pd.Series(minus, index=typical.index)
        self._mfi = 100 - 100 / (1 + ratio)

    def money_flow_index(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._mfi, value=50), name=f"mfi_{self._window}")


class VolumeWeightedAveragePrice(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series, window: int = 14,
                 fillna: bool = False):
        self._high, self._low, self._close, self._volume = high, low, close, volume
        self._window, self._fillna = window, fillna
        self._run()

    def _run(self):
        typical = (self._high + self._low + self._close) / 3.0
        mp = _mp(self._fillna, self._window)
        self.vwap = (_roll(typical * self._volume, self._window, "sum", mp)
                     / _roll(self._volume, self._window, "sum", mp))

    def volume_weighted_average_price(self) -> pd.Series:
        return pd.Series(self._check_fillna(self.vwap), name=f"vwap_{self._window}")


def acc_dist_index(high, low, close, volume, fillna=False):
    return AccDistIndexIndicator(high=high, low=low, close=close, volume=volume, fillna=fillna).acc_dist_index()


def on_balance_volume(close, volume, fillna=False):
    return OnBalanceVolumeIndicator(close=close, volume=volume, fillna=fillna).on_balance_volume()


def chaikin_money_flow(high, low, close, volume, window=20, fillna=False):
    return ChaikinMoneyFlowIndicator(high=high, low=low, close=close, volume=volume, window=window,
                                     fillna=fillna).chaikin_money_flow()


def force_index(close, volume, window=13, fillna=False):
    return ForceIndexIndicator(close=close, volume=volume, window=window, fillna=fillna).force_index()


def ease_of_movement(high, low, volume, window=14, fillna=False):
    return EaseOfMovementIndicator(high=high, low=low, volume=volume, window=window, fillna=fillna).ease_of_movement()


def sma_ease_of_movement(high, low, volume, window=14, fillna=False):
    return EaseOfMovementIndicator(high=high, low=low, volume=volume, window=window,
                                   fillna=fillna).sma_ease_of_movement()


def volume_price_trend(close, volume, fillna=False, smoothing_factor: tp.Optional[int] = None,
                       dropnans: bool = False):
    return VolumePriceTrendIndicator(close=close, volume=volume, fillna=fillna, smoothing_factor=smoothing_factor,
                                     dropnans=dropnans).volume_price_trend()


def negative_volume_index(close, volume, fillna=False):
    return NegativeVolumeIndexIndicator(close=close, volume=volume, fillna=fillna).negative_volume_index()


def money_flow_index(high, low, close, volume, window=14, fillna=False):
    return MFIIndicator(high=high, low=low, close=close, volume=volume, window=window, fillna=fillna).money_flow_index()


def volume_weighted_average_price(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series,
                                  window: int = 14, fillna: bool = False):
    return VolumeWeightedAveragePrice(high=high, low=low, close=close, volume=volume, window=window,
                                      fillna=fillna).volume_weighted_average_price()
