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
"""Volatility indicators of the `ta` shim (ta.volatility): same classes, functions, defaults and output names as
the library, computed by this module (ATR is 0 before its first value, Keltner's original bands always average
partial windows, the Donchian functions default to window 10 except high / low band, as in the library)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ta.utils import IndicatorMixin, _roll, _window_apply


def _mp(fillna: bool, window: int) -> int:
    return 0 if fillna else window


class AverageTrueRange(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14, fillna: bool = False):
        self._high, self._low, self._close, self._window, self._fillna = high, low, close, window, fillna
        self._run()

    def _run(self):
        w = self._window
        tr = self._true_range(self._high, self._low, self._close.shift(1))
        atr = np.zeros(len(self._close))
        atr[w - 1] = tr.iloc[0:w].mean()
        trs = tr.to_numpy(dtype=float).tolist()
        prev = float(atr[w - 1])
        wf = float(w)
        for i in range(w, len(atr)):
            prev = (prev * (w - 1) + trs[i]) / wf
            atr[i] = prev
        self._atr = pd.Series(data=atr, index=tr.index)

    def average_true_range(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._atr, value=0), name="atr")


class BollingerBands(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 20, window_dev: int = 2, fillna: bool = False):
        self._close, self._window, self._window_dev, self._fillna = close, window, window_dev, fillna
        self._run()

    def _run(self):
        mp = _mp(self._fillna, self._window)
        self._mavg = _roll(self._close, self._window, "mean", mp)
        self._mstd = _roll(self._close, self._window, "std", mp, ddof=0)
        self._hband = self._mavg + self._window_dev * self._mstd
        self._lband = self._mavg - self._window_dev * self._mstd

    def bollinger_mavg(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._mavg, value=-1), name="mavg")

    def bollinger_hband(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._hband, value=-1), name="hband")

    def bollinger_lband(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._lband, value=-1), name="lband")

    def bollinger_wband(self) -> pd.Series:
        width = (self._hband - self._lband) / self._mavg * 100
        return pd.Series(self._check_fillna(width, value=0), name="bbiwband")

    def bollinger_pband(self) -> pd.Series:
        span = (self._hband - self._lband).where(self._hband != self._lband, np.nan)
        return pd.Series(self._check_fillna((self._close - self._lband) / span, value=0), name="bbipband")

    def bollinger_hband_indicator(self) -> pd.Series:
        above = pd.Series(np.where(self._close > self._hband, 1.0, 0.0), index=self._close.index)
        return pd.Series(self._check_fillna(above, value=0), index=self._close.index, name="bbihband")

    def bollinger_lband_indicator(self) -> pd.Series:
        below = pd.Series(np.where(self._close < self._lband, 1.0, 0.0), index=self._close.index)
        return pd.Series(self._check_fillna(below, value=0), name="bbilband")


class KeltnerChannel(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 20, window_atr: int = 10,
                 fillna: bool = False, original_version: bool = True, multiplier: int = 2):
        self._high, self._low, self._close = high, low, close
        self._window, self._window_atr, self._fillna = window, window_atr, fillna
        self._original_version, self._multiplier = original_version, multiplier
        self._run()

    def _run(self):
        mp = 1 if self._fillna else self._window
        if self._original_version:
            h, lo, c = self._high, self._low, self._close
            self._tp = _roll((h + lo + c) / 3.0, self._window, "mean", mp)
            self._tp_high = _roll((4 * h - 2 * lo + c) / 3.0, self._window, "mean", 0)
            self._tp_low = _roll((-2 * h + 4 * lo + c) / 3.0, self._window, "mean", 0)
        else:
            self._tp = self._close.ewm(span=self._window, min_periods=mp, adjust=False).mean()
            atr = AverageTrueRange(close=self._close, high=self._high, low=self._low, window=self._window_atr,
                                   fillna=self._fillna).average_true_range()
            self._tp_high = self._tp + self._multiplier * atr
            self._tp_low = self._tp - self._multiplier * atr

    def keltner_channel_mband(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._tp, value=-1), name="mavg")

    def keltner_channel_hband(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._tp_high, value=-1), name="kc_hband")

    def keltner_channel_lband(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._tp_low, value=-1), name="kc_lband")

    def keltner_channel_wband(self) -> pd.Series:
        width = (self._tp_high - self._tp_low) / self._tp * 100
        return pd.Series(self._check_fillna(width, value=0), name="bbiwband")

    def keltner_channel_pband(self) -> pd.Series:
        where = (self._close - self._tp_low) / (self._tp_high - self._tp_low)
        return pd.Series(self._check_fillna(where, value=0), name="bbipband")

    def keltner_channel_hband_indicator(self) -> pd.Series:
        above = pd.Series(np.where(self._close > self._tp_high, 1.0, 0.0), index=self._close.index)
        return pd.Series(self._check_fillna(above, value=0), name="dcihband")

    def keltner_channel_lband_indicator(self) -> pd.Series:
        below = pd.Series(np.where(self._close < self._tp_low, 1.0, 0.0), index=self._close.index)
        return pd.Series(self._check_fillna(below, value=0), name="dcilband")


class DonchianChannel(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 20, offset: int = 0,
                 fillna: bool = False):
        self._offset, self._close, self._high, self._low = offset, close, high, low
        self._window, self._fillna = window, fillna
        self._run()

    def _run(self):
        self._min_periods = 1 if self._fillna else self._window
        self._hband = _roll(self._high, self._window, "max", self._min_periods)
        self._lband = _roll(self._low, self._window, "min", self._min_periods)

    def _out(self, s, value, name):
        s = self._check_fillna(s, value=value)
        if self._offset != 0:
            s = s.shift(self._offset)
        return pd.Series(s, name=name)

    def donchian_channel_hband(self) -> pd.Series:
        return self._out(self._hband, -1, "dchband")

    def donchian_channel_lband(self) -> pd.Series:
        return self._out(self._lband, -1, "dclband")

    def donchian_channel_mband(self) -> pd.Series:
        return self._out((self._hband - self._lband) / 2.0 + self._lband, -1, "dcmband")

    def donchian_channel_wband(self) -> pd.Series:
        mavg = _roll(self._close, self._window, "mean", self._min_periods)
        return self._out((self._hband - self._lband) / mavg * 100, 0, "dcwband")

    def donchian_channel_pband(self) -> pd.Series:
        return self._out((self._close - self._lband) / (self._hband - self._lband), 0, "dcpband")


class UlcerIndex(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 14, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna
        self._run()

    def _run(self):
        w = self._window
        peak = _roll(self._close, w, "max", 1)
        drawdown = 100 * (self._close - peak) / peak
        vals = _window_apply(drawdown, w, None, lambda r: np.sqrt((r ** 2 / w).sum(axis=1)))
        self._ulcer_idx = pd.Series(vals, index=self._close.index)

    def ulcer_index(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._ulcer_idx), name="ui")


def average_true_range(high, low, close, window=14, fillna=False):
    return AverageTrueRange(high=high, low=low, close=close, window=window, fillna=fillna).average_true_range()


def bollinger_mavg(close, window=20, fillna=False):
    return BollingerBands(close=close, window=window, fillna=fillna).bollinger_mavg()


def bollinger_hband(close, window=20, window_dev=2, fillna=False):
    return BollingerBands(close=close, window=window, window_dev=window_dev, fillna=fillna).bollinger_hband()


def bollinger_lband(close, window=20, window_dev=2, fillna=False):
    return BollingerBands(close=close, window=window, window_dev=window_dev, fillna=fillna).bollinger_lband()


def bollinger_wband(close, window=20, window_dev=2, fillna=False):
    return BollingerBands(close=close, window=window, window_dev=window_dev, fillna=fillna).bollinger_wband()


def bollinger_pband(close, window=20, window_dev=2, fillna=False):
    return BollingerBands(close=close, window=window, window_dev=window_dev, fillna=fillna).bollinger_pband()


def bollinger_hband_indicator(close, window=20, window_dev=2, fillna=False):
    return BollingerBands(close=close, window=window, window_dev=window_dev,
                          fillna=fillna).bollinger_hband_indicator()


def bollinger_lband_indicator(close, window=20, window_dev=2, fillna=False):
    return BollingerBands(close=close, window=window, window_dev=window_dev,
                          fillna=fillna).bollinger_lband_indicator()


def _kc(high, low, close, window, window_atr, fillna, original_version):
    return KeltnerChannel(high=high, low=low, close=close, window=window, window_atr=window_atr, fillna=fillna,
                          original_version=original_version)


def keltner_channel_mband(high, low, close, window=20, window_atr=10, fillna=False, original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_mband()


def keltner_channel_hband(high, low, close, window=20, window_atr=10, fillna=False, original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_hband()


def keltner_channel_lband(high, low, close, window=20, window_atr=10, fillna=False, original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_lband()


def keltner_channel_wband(high, low, close, window=20, window_atr=10, fillna=False, original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_wband()


def keltner_channel_pband(high, low, close, window=20, window_atr=10, fillna=False, original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_pband()


def keltner_channel_hband_indicator(high, low, close, window=20, window_atr=10, fillna=False,
                                    original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_hband_indicator()


def keltner_channel_lband_indicator(high, low, close, window=20, window_atr=10, fillna=False,
                                    original_version=True):
    return _kc(high, low, close, window, window_atr, fillna, original_version).keltner_channel_lband_indicator()


def _dc(high, low, close, window, offset, fillna):
    return DonchianChannel(high=high, low=low, close=close, window=window, offset=offset, fillna=fillna)


def donchian_channel_hband(high, low, close, window=20, offset=0, fillna=False):
    return _dc(high, low, close, window, offset, fillna).donchian_channel_hband()


def donchian_channel_lband(high, low, close, window=20, offset=0, fillna=False):
    return _dc(high, low, close, window, offset, fillna).donchian_channel_lband()


def donchian_channel_mband(high, low, close, window=10, offset=0, fillna=False):
    return _dc(high, low, close, window, offset, fillna).donchian_channel_mband()


def donchian_channel_wband(high, low, close, window=10, offset=0, fillna=False):
    return _dc(high, low, close, window, offset, fillna).donchian_channel_wband()


def donchian_channel_pband(high, low, close, window=10, offset=0, fillna=False):
    return _dc(high, low, close, window, offset, fillna).donchian_channel_pband()


def ulcer_index(close, window=14, fillna=False):
    return UlcerIndex(close=close, window=window, fillna=fillna).ulcer_index()
