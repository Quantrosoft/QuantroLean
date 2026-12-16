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
"""vectorbt's built-in indicators (MA, MSTD, BBANDS, RSI, STOCH, MACD, ATR, OBV) on 2-D arrays, column by column:
simple moving windows need `window` values and add up as vectorbt does (a running sum minus the sum `window` rows back,
_metrics.rolling_mean); the exponential variants (ewm=True; ATR's default) are pandas' ewm with span=window,
adjust=False, also starting after `window` values."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import _metrics as M
from .factory import IndicatorFactory


def _ma(a, window, ewm=False):
    w = int(window)
    if ewm:
        return pd.DataFrame(a).ewm(span=w, adjust=False, min_periods=w).mean().to_numpy()
    return M.rolling_mean(a, w)  # vectorbt's running-sum mean (ma_nb -> rolling_mean_nb), not pandas' rolling


def _mstd(a, window, ewm=False, ddof=0):
    df = pd.DataFrame(a)
    w = int(window)
    if ewm:
        return df.ewm(span=w, adjust=False, min_periods=w).std(bias=ddof == 0).to_numpy()
    return df.rolling(w, min_periods=w).std(ddof=ddof).to_numpy()


def ma_compute(close, window, ewm=False):
    return _ma(close, window, ewm)


def mstd_compute(close, window, ewm=False, ddof=0):
    return _mstd(close, window, ewm, ddof)


def bbands_compute(close, window=20, ewm=False, alpha=2):
    mid = _ma(close, window, ewm)
    sd = _mstd(close, window, ewm)
    upper = mid + alpha * sd
    lower = mid - alpha * sd
    with np.errstate(divide="ignore", invalid="ignore"):
        pct = (close - lower) / (upper - lower)
        bw = (upper - lower) / mid
    return mid, upper, lower, pct, bw


def rsi_compute(close, window=14, ewm=False):
    d = np.diff(close, axis=0, prepend=np.nan)
    up = np.where(d > 0, d, np.where(np.isnan(d), np.nan, 0.0))
    dn = np.where(d < 0, -d, np.where(np.isnan(d), np.nan, 0.0))
    au = _ma(up, window, ewm)
    ad = _ma(dn, window, ewm)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100.0 - 100.0 / (1.0 + au / ad)


def stoch_compute(high, low, close, k_window=14, d_window=3, d_ewm=False):
    w = int(k_window)
    hh = pd.DataFrame(high).rolling(w, min_periods=w).max().to_numpy()
    ll = pd.DataFrame(low).rolling(w, min_periods=w).min().to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        k = 100.0 * (close - ll) / (hh - ll)
    return k, _ma(k, d_window, d_ewm)


def macd_compute(close, fast_window=12, slow_window=26, signal_window=9, macd_ewm=False, signal_ewm=False):
    macd = _ma(close, fast_window, macd_ewm) - _ma(close, slow_window, macd_ewm)
    sig = _ma(macd, signal_window, signal_ewm)
    return macd, sig, macd - sig


def atr_compute(high, low, close, window=14, ewm=True):
    pc = np.vstack([np.full((1, close.shape[1]), np.nan), close[:-1]])
    tr = np.fmax(high - low, np.fmax(np.abs(high - pc), np.abs(low - pc)))
    return tr, _ma(tr, window, ewm)


def obv_compute(close, volume):
    """volume added on every bar, subtracted where the close fell (the first bar adds); NaN counts as 0"""
    prev = np.vstack([np.full((1, close.shape[1]), np.nan), close[:-1]])
    signed = np.where(close < prev, -volume, volume)
    return np.nancumsum(signed, axis=0)


MA = IndicatorFactory(class_name="MA", short_name="ma", input_names=["close"], param_names=["window", "ewm"],
                      output_names=["ma"]).from_apply_func(ma_compute, ewm=False)
MSTD = IndicatorFactory(class_name="MSTD", short_name="mstd", input_names=["close"],
                        param_names=["window", "ewm"], output_names=["mstd"]).from_apply_func(mstd_compute, ewm=False)
BBANDS = IndicatorFactory(class_name="BBANDS", short_name="bb", input_names=["close"],
                          param_names=["window", "ewm", "alpha"],
                          output_names=["middle", "upper", "lower", "percent_b", "bandwidth"]).from_apply_func(
    bbands_compute, window=20, ewm=False, alpha=2)
RSI = IndicatorFactory(class_name="RSI", short_name="rsi", input_names=["close"], param_names=["window", "ewm"],
                       output_names=["rsi"]).from_apply_func(rsi_compute, window=14, ewm=False)
STOCH = IndicatorFactory(class_name="STOCH", short_name="stoch", input_names=["high", "low", "close"],
                         param_names=["k_window", "d_window", "d_ewm"],
                         output_names=["percent_k", "percent_d"]).from_apply_func(stoch_compute, k_window=14,
                                                                                  d_window=3, d_ewm=False)
MACD = IndicatorFactory(class_name="MACD", short_name="macd", input_names=["close"],
                        param_names=["fast_window", "slow_window", "signal_window", "macd_ewm", "signal_ewm"],
                        output_names=["macd", "signal", "hist"]).from_apply_func(
    macd_compute, fast_window=12, slow_window=26, signal_window=9, macd_ewm=False, signal_ewm=False)
ATR = IndicatorFactory(class_name="ATR", short_name="atr", input_names=["high", "low", "close"],
                       param_names=["window", "ewm"], output_names=["tr", "atr"]).from_apply_func(
    atr_compute, window=14, ewm=True)
OBV = IndicatorFactory(class_name="OBV", short_name="obv", input_names=["close", "volume"], param_names=[],
                       output_names=["obv"]).from_apply_func(obv_compute)
