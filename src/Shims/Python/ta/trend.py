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
"""Trend indicators of the `ta` shim (ta.trend): same classes, functions, defaults and output names as the
library, computed by this module. The library's own way of starting and ending its recursions is kept (ADX leaves
its last smoothed value at 0, TRIX / KST / DPO fill shifted-in values with the series mean, Ichimoku span B always
starts on partial windows), so strategies see the same numbers."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ta.utils import IndicatorMixin, _ema, _get_min_max, _roll, _sma, _window_apply

_NAN = float("nan")


def _mp(fillna: bool, window: int) -> int:
    return 0 if fillna else window


def _floats(s) -> list:
    return pd.Series(s).to_numpy(dtype=float).tolist()


class AroonIndicator(IndicatorMixin):
    """bars since the highest high / lowest low within the last window+1 bars, in % of window"""

    def __init__(self, high: pd.Series, low: pd.Series, window: int = 25, fillna: bool = False):
        self._high, self._low, self._window, self._fillna = high, low, window, fillna
        self._run()

    def _run(self):
        span = self._window + 1
        mp = 1 if self._fillna else span
        w = self._window
        up = _window_apply(self._high, span, mp, lambda r: np.argmax(r, axis=1).astype(float) / w * 100)
        down = _window_apply(self._low, span, mp, lambda r: np.argmin(r, axis=1).astype(float) / w * 100)
        self._aroon_up = pd.Series(up, index=self._high.index)
        self._aroon_down = pd.Series(down, index=self._low.index)

    def aroon_up(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._aroon_up, value=0), name=f"aroon_up_{self._window}")

    def aroon_down(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._aroon_down, value=0), name=f"aroon_down_{self._window}")

    def aroon_indicator(self) -> pd.Series:
        diff = self._aroon_up - self._aroon_down
        return pd.Series(self._check_fillna(diff, value=0), name=f"aroon_ind_{self._window}")


class MACD(IndicatorMixin):
    def __init__(self, close: pd.Series, window_slow: int = 26, window_fast: int = 12, window_sign: int = 9,
                 fillna: bool = False):
        self._close, self._window_slow, self._window_fast, self._window_sign, self._fillna = (
            close, window_slow, window_fast, window_sign, fillna)
        self._run()

    def _run(self):
        self._emafast = _ema(self._close, self._window_fast, self._fillna)
        self._emaslow = _ema(self._close, self._window_slow, self._fillna)
        self._macd = self._emafast - self._emaslow
        self._macd_signal = _ema(self._macd, self._window_sign, self._fillna)
        self._macd_diff = self._macd - self._macd_signal

    def _named(self, s, part):
        return pd.Series(self._check_fillna(s, value=0), name=f"MACD{part}_{self._window_fast}_{self._window_slow}")

    def macd(self) -> pd.Series:
        return self._named(self._macd, "")

    def macd_signal(self) -> pd.Series:
        return self._named(self._macd_signal, "_sign")

    def macd_diff(self) -> pd.Series:
        return self._named(self._macd_diff, "_diff")


class EMAIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 14, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna

    def ema_indicator(self) -> pd.Series:
        return pd.Series(_ema(self._close, self._window, self._fillna), name=f"ema_{self._window}")


class SMAIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna

    def sma_indicator(self) -> pd.Series:
        return pd.Series(_sma(self._close, self._window, self._fillna), name=f"sma_{self._window}")


class WMAIndicator(IndicatorMixin):
    """linear weights 1..window (newest heaviest), normalised to a sum of 1"""

    def __init__(self, close: pd.Series, window: int = 9, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna
        self._run()

    def _run(self):
        n = self._window
        weights = np.array([i * 2 / (n * (n + 1)) for i in range(1, n + 1)])
        vals = _window_apply(self._close, n, None, lambda r: (r * weights).sum(axis=1))
        self._wma = pd.Series(vals, index=self._close.index)

    def wma(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._wma, value=0), name=f"wma_{self._window}")


class TRIXIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 15, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna
        self._run()

    def _run(self):
        e = self._close
        for _ in range(3):
            e = _ema(e, self._window, self._fillna)
        before = e.shift(1, fill_value=e.mean())
        self._trix = (e - before) / before
        self._trix *= 100

    def trix(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._trix, value=0), name=f"trix_{self._window}")


class MassIndex(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, window_fast: int = 9, window_slow: int = 25,
                 fillna: bool = False):
        self._high, self._low, self._window_fast, self._window_slow, self._fillna = (
            high, low, window_fast, window_slow, fillna)
        self._run()

    def _run(self):
        span = self._high - self._low
        e1 = _ema(span, self._window_fast, self._fillna)
        e2 = _ema(e1, self._window_fast, self._fillna)
        self._mass = _roll(e1 / e2, self._window_slow, "sum", _mp(self._fillna, self._window_slow))

    def mass_index(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._mass, value=0),
                         name=f"mass_index_{self._window_fast}_{self._window_slow}")


class IchimokuIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, window1: int = 9, window2: int = 26, window3: int = 52,
                 visual: bool = False, fillna: bool = False):
        self._high, self._low = high, low
        self._window1, self._window2, self._window3 = window1, window2, window3
        self._visual, self._fillna = visual, fillna
        self._run()

    def _mid(self, window, mp):
        return 0.5 * (_roll(self._high, window, "max", mp) + _roll(self._low, window, "min", mp))

    def _run(self):
        self._conv = self._mid(self._window1, _mp(self._fillna, self._window1))
        self._base = self._mid(self._window2, _mp(self._fillna, self._window2))

    def _suffix(self):
        return f"{self._window1}_{self._window2}"

    def ichimoku_conversion_line(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._conv, value=-1), name=f"ichimoku_conv_{self._suffix()}")

    def ichimoku_base_line(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._base, value=-1), name=f"ichimoku_base_{self._suffix()}")

    def ichimoku_a(self) -> pd.Series:
        span = 0.5 * (self._conv + self._base)
        if self._visual:
            span = span.shift(self._window2, fill_value=span.mean())
        return pd.Series(self._check_fillna(span, value=-1), name=f"ichimoku_a_{self._suffix()}")

    def ichimoku_b(self) -> pd.Series:
        span = self._mid(self._window3, 0)
        if self._visual:
            span = span.shift(self._window2, fill_value=span.mean())
        return pd.Series(self._check_fillna(span, value=-1), name=f"ichimoku_b_{self._suffix()}")


class KSTIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, roc1: int = 10, roc2: int = 15, roc3: int = 20, roc4: int = 30,
                 window1: int = 10, window2: int = 10, window3: int = 10, window4: int = 15, nsig: int = 9,
                 fillna: bool = False):
        self._close = close
        self._r1, self._r2, self._r3, self._r4 = roc1, roc2, roc3, roc4
        self._window1, self._window2, self._window3, self._window4 = window1, window2, window3, window4
        self._nsig, self._fillna = nsig, fillna
        self._run()

    def _rocma(self, r, window):
        before = self._close.shift(r, fill_value=self._close.mean())
        return _roll((self._close - before) / before, window, "mean", _mp(self._fillna, window))

    def _run(self):
        parts = [self._rocma(self._r1, self._window1), self._rocma(self._r2, self._window2),
                 self._rocma(self._r3, self._window3), self._rocma(self._r4, self._window4)]
        self._kst = 100 * (parts[0] + 2 * parts[1] + 3 * parts[2] + 4 * parts[3])
        self._kst_sig = _roll(self._kst, self._nsig, "mean", 0)

    def kst(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._kst, value=0), name="kst")

    def kst_sig(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._kst_sig, value=0), name="kst_sig")

    def kst_diff(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._kst - self._kst_sig, value=0), name="kst_diff")


class DPOIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window: int = 20, fillna: bool = False):
        self._close, self._window, self._fillna = close, window, fillna
        self._run()

    def _run(self):
        lagged = self._close.shift(int(0.5 * self._window + 1), fill_value=self._close.mean())
        self._dpo = lagged - _roll(self._close, self._window, "mean", _mp(self._fillna, self._window))

    def dpo(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._dpo, value=0), name="dpo_" + str(self._window))


class CCIIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 20,
                 constant: float = 0.015, fillna: bool = False):
        self._high, self._low, self._close = high, low, close
        self._window, self._constant, self._fillna = window, constant, fillna
        self._run()

    def _run(self):
        mp = _mp(self._fillna, self._window)
        typical = (self._high + self._low + self._close) / 3.0

        def mean_dev(rows):
            return np.mean(np.abs(rows - np.mean(rows, axis=1, keepdims=True)), axis=1)

        dev = pd.Series(_window_apply(typical, self._window, mp, mean_dev), index=typical.index)
        self._cci = (typical - _roll(typical, self._window, "mean", mp)) / (self._constant * dev)

    def cci(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._cci, value=0), name="cci")


class ADXIndicator(IndicatorMixin):
    """Wilder sums of true range and directional movement, seeded with the sum of the first `window` defined
    values; as in the library the last smoothed value stays 0 and +DI / -DI start one bar after the seed."""

    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14, fillna: bool = False):
        self._high, self._low, self._close, self._window, self._fillna = high, low, close, window, fillna
        self._run()

    def _wilder(self, moves: pd.Series) -> np.ndarray:
        w = self._window
        out = np.zeros(len(self._close) - (w - 1))
        out[0] = moves.dropna().iloc[0:w].sum()
        x = moves.reset_index(drop=True).to_numpy(dtype=float).tolist()
        acc = float(out[0])
        vals = out.tolist()
        wf = float(w)
        for i in range(1, len(vals) - 1):
            acc = acc - acc / wf + x[w + i]
            vals[i] = acc
        return np.array(vals, dtype=float)

    def _run(self):
        if self._window == 0:
            raise ValueError("window may not be 0")
        prev = self._close.shift(1)
        span = _get_min_max(self._high, prev, "max") - _get_min_max(self._low, prev, "min")
        self._trs_initial = np.zeros(self._window - 1)
        self._trs = self._wilder(span)
        up = self._high - self._high.shift(1)
        down = self._low.shift(1) - self._low
        pos = abs(((up > down) & (up > 0)) * up)
        neg = abs(((down > up) & (down > 0)) * down)
        self._dip = self._wilder(pos)
        self._din = self._wilder(neg)

    def adx(self) -> pd.Series:
        w = self._window
        trs, dip_s, din_s = self._trs.tolist(), self._dip.tolist(), self._din.tolist()
        m = len(trs)
        dip = [100 * (dip_s[k] / trs[k]) if trs[k] != 0 else 0 for k in range(m)]
        din = [100 * (din_s[k] / trs[k]) if trs[k] != 0 else 0 for k in range(m)]
        dx = np.zeros(m)
        for k in range(m):
            total = dip[k] + din[k]
            dx[k] = 100 * np.abs((dip[k] - din[k]) / total) if total != 0 else 0
        line = np.zeros(m)
        line[w] = dx[0:w].mean()
        prev = float(line[w])
        dxl = dx.tolist()
        wf = float(w)
        for i in range(w + 1, m):
            prev = (prev * (w - 1) + dxl[i - 1]) / wf
            line[i] = prev
        full = pd.Series(np.concatenate((self._trs_initial, line), axis=0), index=self._close.index)
        return pd.Series(self._check_fillna(full, value=20), name="adx")

    def _di(self, part: np.ndarray, name: str) -> pd.Series:
        w = self._window
        out = np.zeros(len(self._close))
        trs = self._trs.tolist()
        vals = part.tolist()
        for i in range(1, len(trs) - 1):
            out[i + w] = 100 * (vals[i] / trs[i]) if trs[i] != 0 else 0
        s = pd.Series(out, index=self._close.index)
        return pd.Series(self._check_fillna(s, value=20), name=name)

    def adx_pos(self) -> pd.Series:
        return self._di(self._dip, "adx_pos")

    def adx_neg(self) -> pd.Series:
        return self._di(self._din, "adx_neg")


class VortexIndicator(IndicatorMixin):
    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14, fillna: bool = False):
        self._high, self._low, self._close, self._window, self._fillna = high, low, close, window, fillna
        self._run()

    def _run(self):
        prev = self._close.shift(1, fill_value=self._close.mean())
        mp = _mp(self._fillna, self._window)
        trn = _roll(self._true_range(self._high, self._low, prev), self._window, "sum", mp)
        plus = np.abs(self._high - self._low.shift(1))
        minus = np.abs(self._low - self._high.shift(1))
        self._vip = _roll(plus, self._window, "sum", mp) / trn
        self._vin = _roll(minus, self._window, "sum", mp) / trn

    def vortex_indicator_pos(self):
        return pd.Series(self._check_fillna(self._vip, value=1), name="vip")

    def vortex_indicator_neg(self):
        return pd.Series(self._check_fillna(self._vin, value=1), name="vin")

    def vortex_indicator_diff(self):
        return pd.Series(self._check_fillna(self._vip - self._vin, value=0), name="vid")


class PSARIndicator(IndicatorMixin):
    """Parabolic SAR starting in an up trend from the first bar; the first two values are the closes. Positions
    are used throughout (the library mixes in one label lookup, which is the same on a 0-based or date index)."""

    def __init__(self, high: pd.Series, low: pd.Series, close: pd.Series, step: float = 0.02,
                 max_step: float = 0.2, fillna: bool = False):
        self._high, self._low, self._close = high, low, close
        self._step, self._max_step, self._fillna = step, max_step, fillna
        self._run()

    def _run(self):
        h, lo = _floats(self._high), _floats(self._low)
        sar = self._close.copy()
        vals = sar.to_numpy(dtype=float).tolist()
        n = len(vals)
        ups = [_NAN] * n
        downs = [_NAN] * n
        rising = True
        af = self._step
        high_mark = h[0] if n else _NAN
        low_mark = lo[0] if n else _NAN
        for i in range(2, n):
            flip = False
            bar_high, bar_low = h[i], lo[i]
            if rising:
                v = vals[i - 1] + af * (high_mark - vals[i - 1])
                if bar_low < v:
                    flip, v, low_mark, af = True, high_mark, bar_low, self._step
                else:
                    if bar_high > high_mark:
                        high_mark = bar_high
                        af = min(af + self._step, self._max_step)
                    if lo[i - 2] < v:
                        v = lo[i - 2]
                    elif lo[i - 1] < v:
                        v = lo[i - 1]
            else:
                v = vals[i - 1] - af * (vals[i - 1] - low_mark)
                if bar_high > v:
                    flip, v, high_mark, af = True, low_mark, bar_high, self._step
                else:
                    if bar_low < low_mark:
                        low_mark = bar_low
                        af = min(af + self._step, self._max_step)
                    if h[i - 2] > v:
                        v = h[i - 2]
                    elif h[i - 1] > v:
                        v = h[i - 1]
            vals[i] = v
            rising = rising != flip
            if rising:
                ups[i] = v
            else:
                downs[i] = v
        self._psar = pd.Series(vals, index=sar.index, name=sar.name, dtype="float64")
        self._psar_up = pd.Series(ups, index=sar.index, dtype="float64")
        self._psar_down = pd.Series(downs, index=sar.index, dtype="float64")

    def psar(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._psar, value=-1), name="psar")

    def psar_up(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._psar_up, value=-1), name="psarup")

    def psar_down(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._psar_down, value=-1), name="psardown")

    def psar_up_indicator(self) -> pd.Series:
        mark = self._psar_up.where(self._psar_up.notnull() & self._psar_up.shift(1).isnull(), 0)
        mark = mark.where(mark == 0, 1)
        return pd.Series(mark, index=self._close.index, name="psariup")

    def psar_down_indicator(self) -> pd.Series:
        # the library takes the up series' values where the down series starts; those are gaps, so the start
        # becomes 1 and every other bar 0
        mark = self._psar_up.where(self._psar_down.notnull() & self._psar_down.shift(1).isnull(), 0)
        mark = mark.where(mark == 0, 1)
        return pd.Series(mark, index=self._close.index, name="psaridown")


class STCIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, window_slow: int = 50, window_fast: int = 23, cycle: int = 10,
                 smooth1: int = 3, smooth2: int = 3, fillna: bool = False):
        self._close, self._window_slow, self._window_fast, self._cycle = close, window_slow, window_fast, cycle
        self._smooth1, self._smooth2, self._fillna = smooth1, smooth2, fillna
        self._run()

    def _stoch(self, x):
        lo = _roll(x, self._cycle, "min")
        hi = _roll(x, self._cycle, "max")
        return 100 * (x - lo) / (hi - lo)

    def _run(self):
        line = _ema(self._close, self._window_fast, self._fillna) - _ema(self._close, self._window_slow, self._fillna)
        d = _ema(self._stoch(line), self._smooth1, self._fillna)
        self._stc = _ema(self._stoch(d), self._smooth2, self._fillna)

    def stc(self):
        return pd.Series(self._check_fillna(self._stc), name="stc")


def ema_indicator(close, window=12, fillna=False):
    return EMAIndicator(close=close, window=window, fillna=fillna).ema_indicator()


def sma_indicator(close, window=12, fillna=False):
    return SMAIndicator(close=close, window=window, fillna=fillna).sma_indicator()


def wma_indicator(close, window=9, fillna=False):
    return WMAIndicator(close=close, window=window, fillna=fillna).wma()


def macd(close, window_slow=26, window_fast=12, fillna=False):
    return MACD(close=close, window_slow=window_slow, window_fast=window_fast, window_sign=9, fillna=fillna).macd()


def macd_signal(close, window_slow=26, window_fast=12, window_sign=9, fillna=False):
    return MACD(close=close, window_slow=window_slow, window_fast=window_fast, window_sign=window_sign,
                fillna=fillna).macd_signal()


def macd_diff(close, window_slow=26, window_fast=12, window_sign=9, fillna=False):
    return MACD(close=close, window_slow=window_slow, window_fast=window_fast, window_sign=window_sign,
                fillna=fillna).macd_diff()


def adx(high, low, close, window=14, fillna=False):
    return ADXIndicator(high=high, low=low, close=close, window=window, fillna=fillna).adx()


def adx_pos(high, low, close, window=14, fillna=False):
    return ADXIndicator(high=high, low=low, close=close, window=window, fillna=fillna).adx_pos()


def adx_neg(high, low, close, window=14, fillna=False):
    return ADXIndicator(high=high, low=low, close=close, window=window, fillna=fillna).adx_neg()


def vortex_indicator_pos(high, low, close, window=14, fillna=False):
    return VortexIndicator(high=high, low=low, close=close, window=window, fillna=fillna).vortex_indicator_pos()


def vortex_indicator_neg(high, low, close, window=14, fillna=False):
    return VortexIndicator(high=high, low=low, close=close, window=window, fillna=fillna).vortex_indicator_neg()


def trix(close, window=15, fillna=False):
    return TRIXIndicator(close=close, window=window, fillna=fillna).trix()


def mass_index(high, low, window_fast=9, window_slow=25, fillna=False):
    return MassIndex(high=high, low=low, window_fast=window_fast, window_slow=window_slow,
                     fillna=fillna).mass_index()


def cci(high, low, close, window=20, constant=0.015, fillna=False):
    return CCIIndicator(high=high, low=low, close=close, window=window, constant=constant, fillna=fillna).cci()


def dpo(close, window=20, fillna=False):
    return DPOIndicator(close=close, window=window, fillna=fillna).dpo()


def kst(close, roc1=10, roc2=15, roc3=20, roc4=30, window1=10, window2=10, window3=10, window4=15, fillna=False):
    return KSTIndicator(close=close, roc1=roc1, roc2=roc2, roc3=roc3, roc4=roc4, window1=window1, window2=window2,
                        window3=window3, window4=window4, nsig=9, fillna=fillna).kst()


def stc(close, window_slow=50, window_fast=23, cycle=10, smooth1=3, smooth2=3, fillna=False):
    return STCIndicator(close=close, window_slow=window_slow, window_fast=window_fast, cycle=cycle, smooth1=smooth1,
                        smooth2=smooth2, fillna=fillna).stc()


def kst_sig(close, roc1=10, roc2=15, roc3=20, roc4=30, window1=10, window2=10, window3=10, window4=15, nsig=9,
            fillna=False):
    return KSTIndicator(close=close, roc1=roc1, roc2=roc2, roc3=roc3, roc4=roc4, window1=window1, window2=window2,
                        window3=window3, window4=window4, nsig=nsig, fillna=fillna).kst_sig()


def ichimoku_conversion_line(high, low, window1=9, window2=26, visual=False, fillna=False) -> pd.Series:
    return IchimokuIndicator(high=high, low=low, window1=window1, window2=window2, window3=52, visual=visual,
                             fillna=fillna).ichimoku_conversion_line()


def ichimoku_base_line(high, low, window1=9, window2=26, visual=False, fillna=False) -> pd.Series:
    return IchimokuIndicator(high=high, low=low, window1=window1, window2=window2, window3=52, visual=visual,
                             fillna=fillna).ichimoku_base_line()


def ichimoku_a(high, low, window1=9, window2=26, visual=False, fillna=False):
    return IchimokuIndicator(high=high, low=low, window1=window1, window2=window2, window3=52, visual=visual,
                             fillna=fillna).ichimoku_a()


def ichimoku_b(high, low, window2=26, window3=52, visual=False, fillna=False):
    return IchimokuIndicator(high=high, low=low, window1=9, window2=window2, window3=window3, visual=visual,
                             fillna=fillna).ichimoku_b()


def aroon_up(high, low, window=25, fillna=False):
    return AroonIndicator(high=high, low=low, window=window, fillna=fillna).aroon_up()


def aroon_down(high, low, window=25, fillna=False):
    return AroonIndicator(high=high, low=low, window=window, fillna=fillna).aroon_down()


def psar_up(high, low, close, step=0.02, max_step=0.2, fillna=False):
    return PSARIndicator(high=high, low=low, close=close, step=step, max_step=max_step, fillna=fillna).psar_up()


def psar_down(high, low, close, step=0.02, max_step=0.2, fillna=False):
    return PSARIndicator(high=high, low=low, close=close, step=step, max_step=max_step, fillna=fillna).psar_down()


def psar_up_indicator(high, low, close, step=0.02, max_step=0.2, fillna=False):
    return PSARIndicator(high=high, low=low, close=close, step=step, max_step=max_step,
                         fillna=fillna).psar_up_indicator()


def psar_down_indicator(high, low, close, step=0.02, max_step=0.2, fillna=False):
    return PSARIndicator(high=high, low=low, close=close, step=step, max_step=max_step,
                         fillna=fillna).psar_down_indicator()
