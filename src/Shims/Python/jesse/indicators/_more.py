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
"""Eight more indicators of jesse, after their public definitions (the shared rules are in _impl.py): the stochastic
oscillator, the wave trend, the inverse Fisher transform of the RSI, the volume-weighted average price of a period, the
MACD of volume-weighted averages, the angle of the regression line and the width of the Bollinger bands."""
import math
from collections import namedtuple
from typing import Union

import numpy as np
import pandas as pd

from jesse.helpers import get_candle_source, slice_candles

from . import _impl as I

Stochastic = namedtuple("Stochastic", ["k", "d"])
StochasticFast = namedtuple("StochasticFast", ["k", "d"])
Wavetrend = namedtuple("Wavetrend", ["wt1", "wt2", "wtCrossUp", "wtCrossDown", "wtOversold", "wtOverbought", "wtVwap"])
VWMACD = namedtuple("VWMACD", ["macd", "signal", "hist"])
ANCHORS = {"m": 1, "h": 60, "4h": 240, "12h": 720, "d": 1440, "w": 10080}   # minutes, counted from 1970 (weeks begin on Thursday); others: the day


def _raw_stochastic(candles: np.ndarray, period: int) -> np.ndarray:
    high, low = pd.Series(candles[:, 3]).rolling(period).max().to_numpy(), pd.Series(candles[:, 4]).rolling(period).min().to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100 * (candles[:, 2] - low) / (high - low)


def stoch(candles: np.ndarray, fastk_period: int = 14, slowk_period: int = 3, slowk_matype: int = 0, slowd_period: int = 3,
          slowd_matype: int = 0, sequential: bool = False) -> Stochastic:
    k = I.ma(_raw_stochastic(slice_candles(candles, sequential), fastk_period), period=slowk_period, matype=slowk_matype, sequential=True)
    d = I.ma(k, period=slowd_period, matype=slowd_matype, sequential=True)
    return Stochastic(k, d) if sequential else Stochastic(k[-1], d[-1])


def stochf(candles: np.ndarray, fastk_period: int = 5, fastd_period: int = 3, fastd_matype: int = 0,
           sequential: bool = False) -> StochasticFast:
    k = _raw_stochastic(slice_candles(candles, sequential), fastk_period)
    d = I.ma(k, period=fastd_period, matype=fastd_matype, sequential=True)
    return StochasticFast(k, d) if sequential else StochasticFast(k[-1], d[-1])


def _from_first(x: np.ndarray, period: int) -> np.ndarray:
    """an exponential average that starts with the first value"""
    return pd.Series(x).ewm(span=period, adjust=False).mean().to_numpy()


def wt(candles: np.ndarray, wtchannellen: int = 9, wtaveragelen: int = 12, wtmalen: int = 3, oblevel: int = 53, oslevel: int = -53,
       source_type: str = "hlc3", sequential: bool = False) -> Wavetrend:
    price = np.asarray(I._source(candles, source_type, sequential), dtype=np.float64)
    middle = _from_first(price, wtchannellen)
    away = _from_first(np.abs(price - middle), wtchannellen)
    with np.errstate(divide="ignore", invalid="ignore"):
        wt1 = _from_first(np.nan_to_num((price - middle) / (0.015 * away), nan=0.0, posinf=0.0, neginf=0.0), wtaveragelen)
    wt2 = pd.Series(wt1).rolling(wtmalen, min_periods=1).mean().to_numpy()
    out = Wavetrend(wt1, wt2, wt2 - wt1 <= 0, wt2 - wt1 >= 0, wt2 <= oslevel, wt2 >= oblevel, wt1 - wt2)
    return out if sequential else Wavetrend(*(x[-1] for x in out))


def ift_rsi(candles: np.ndarray, rsi_period: int = 5, wma_period: int = 9, source_type: str = "close",
            sequential: bool = False) -> Union[float, np.ndarray]:
    source = np.asarray(I._source(candles, source_type, sequential), dtype=np.float64)
    square = (2 * I.wma(0.1 * (I.rsi(source, rsi_period, sequential=True) - 50), wma_period, sequential=True)) ** 2
    return I._pick((square - 1) / (square + 1), sequential)         # jesse squares where Fisher has exp(2 x)


def vwap(candles: np.ndarray, source_type: str = "hlc3", anchor: str = "D", sequential: bool = False) -> Union[float, np.ndarray]:
    candles = slice_candles(candles, sequential)
    price, volume = get_candle_source(candles, source_type=source_type), candles[:, 5]
    period = candles[:, 0].astype("int64") // (ANCHORS.get(anchor.lower(), 1440) * 60_000)
    sums = pd.DataFrame({"money": price * volume, "volume": volume}).groupby(period).cumsum()
    with np.errstate(divide="ignore", invalid="ignore"):
        return I._pick(sums["money"].to_numpy() / sums["volume"].to_numpy(), sequential)


def _weighted(price: np.ndarray, volume: np.ndarray, period: int) -> np.ndarray:
    a, b = pd.Series(price * volume).rolling(period, min_periods=1).sum(), pd.Series(volume).rolling(period, min_periods=1).sum()
    return (a / b).to_numpy()


def vwmacd(candles: np.ndarray, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9, sequential: bool = False) -> VWMACD:
    candles = slice_candles(candles, sequential)
    close, volume = candles[:, 2], candles[:, 5]
    line = np.nan_to_num(_weighted(close, volume, fast_period) - _weighted(close, volume, slow_period))
    signal = pd.Series(line).rolling(signal_period, min_periods=1).mean().to_numpy()
    out = VWMACD(line, signal, line - signal)
    return out if sequential else VWMACD(*(x[-1] for x in out))


def linearreg_angle(candles: np.ndarray, period: int = 14, source_type: str = "close", sequential: bool = False) -> Union[float, np.ndarray]:
    return I._pick(np.arctan(I.linearreg_slope(I._source(candles, source_type, sequential), period, sequential=True)) * 180 / math.pi, sequential)


def bollinger_bands_width(candles: np.ndarray, period: int = 20, mult: float = 2.0, source_type: str = "close",
                          sequential: bool = False) -> Union[float, np.ndarray]:
    up, middle, low = I.bollinger_bands(np.asarray(I._source(candles, source_type, sequential), dtype=np.float64), period, mult, mult, sequential=True)
    return I._pick((up - low) / middle, sequential)
