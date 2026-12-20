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
"""The jesse indicators the shim offers, with jesse's signatures and results.

Common rules, as in jesse: a 2-D candles array (time, open, close, high, low, volume) is cut to the last
env.data.warmup_candles_num rows (default 240) unless sequential=True, and source_type picks the price column; a
1-D array is used as the source itself, uncut. sequential=True returns the whole series, otherwise its last value.
The recurrences run in _kernels.py (bit-identical to jesse's compiled kernels)."""
from collections import namedtuple
from typing import Union

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from jesse.helpers import get_candle_source, slice_candles

from . import _kernels as K

DonchianChannel = namedtuple('DonchianChannel', ['upperband', 'middleband', 'lowerband'])
IchimokuCloud = namedtuple('IchimokuCloud', ['conversion_line', 'base_line', 'span_a', 'span_b'])
MACD = namedtuple('MACD', ['macd', 'signal', 'hist'])
DI = namedtuple('DI', ['plus', 'minus'])
StochasticRSI = namedtuple('StochasticRSI', ['k', 'd'])
AG = namedtuple('AG', ['jaw', 'teeth', 'lips'])
BollingerBands = namedtuple('BollingerBands', ['upperband', 'middleband', 'lowerband'])
KDJ = namedtuple('KDJ', ['k', 'd', 'j'])
KeltnerChannel = namedtuple("KeltnerChannel", ["upperband", "middleband", "lowerband"])
SuperTrend = namedtuple("SuperTrend", ["trend", "changed"])
CC = namedtuple("CC", ["real", "imag", "angle", "state"])


def _source(candles: np.ndarray, source_type: str, sequential: bool) -> np.ndarray:
    if len(candles.shape) == 1:
        return candles
    return get_candle_source(slice_candles(candles, sequential), source_type=source_type)


def _pick(result, sequential: bool):
    return result if sequential else result[-1]


# ---- moving averages ----
def ema(candles: np.ndarray, period: int = 5, source_type: str = "close",
        sequential: bool = False) -> Union[float, np.ndarray]:
    source = _source(candles, source_type, sequential)
    return K.ema(source, period) if sequential else np.float64(K.ema_last(source, period))


def sma(candles: np.ndarray, period: int = 5, source_type: str = "close",
        sequential: bool = False) -> Union[float, np.ndarray]:
    source = _source(candles, source_type, sequential)
    return K.sma(source, period) if sequential else np.float64(K.sma_last(source, period))


def wma(candles: np.ndarray, period: int = 30, source_type: str = "close",
        sequential: bool = False) -> Union[float, np.ndarray]:
    return _pick(K.wma(np.asarray(_source(candles, source_type, sequential), dtype=np.float64), period), sequential)


def rma(candles: np.ndarray, length: int = 14, source_type="close", sequential=False) -> Union[float, np.ndarray]:
    if length < 1:
        raise ValueError("Bad parameters.")
    return _pick(K.rma(_source(candles, source_type, sequential), length), sequential)


def linearreg(candles: np.ndarray, period: int = 14, source_type: str = "close",
              sequential: bool = False) -> Union[float, np.ndarray]:
    return _pick(K.linearreg(_source(candles, source_type, sequential), period), sequential)


def t3(candles: np.ndarray, period: int = 5, vfactor: float = 0, source_type: str = "close",
       sequential: bool = False) -> Union[float, np.ndarray]:
    if len(candles.shape) == 1:
        source = candles
    else:
        source = get_candle_source(slice_candles(candles, sequential), source_type)
    return _pick(K.t3(source, period, vfactor, sequential), sequential)


_MA = {0: sma, 1: ema, 2: wma, 11: linearreg}
_MA_KNOWN = set(range(0, 40)) - {7, 8, 19}


def ma(candles: np.ndarray, period: int = 30, matype: int = 0, source_type: str = "close",
       sequential: bool = False) -> Union[float, np.ndarray]:
    """jesse's moving-average switch; the shim offers matype 0 (SMA), 1 (EMA), 2 (WMA) and 11 (linear regression)"""
    candles = slice_candles(candles, sequential)
    if matype in (7, 8, 19):
        raise ValueError("Invalid matype value.")
    if matype not in _MA_KNOWN:
        raise UnboundLocalError("cannot access local variable 'res' where it is not associated with a value")
    if matype not in _MA:
        raise NotImplementedError(f'jesse shim: ma matype {matype} is not offered (0, 1, 2 and 11 are)')
    return _pick(_MA[matype](candles, period, source_type=source_type, sequential=True), sequential)


# ---- oscillators ----
def rsi(candles: np.ndarray, period: int = 14, source_type: str = "close",
        sequential: bool = False) -> Union[float, np.ndarray]:
    p = np.asarray(_source(candles, source_type, sequential), dtype=np.float64)
    return K.rsi(p, period) if sequential else np.float64(K.rsi_last(p, period))


def cmo(candles: np.ndarray, period: int = 14, source_type: str = "close",
        sequential: bool = False) -> Union[float, np.ndarray]:
    candles = slice_candles(candles, sequential)
    return _pick(K.cmo(get_candle_source(candles, source_type=source_type), period), sequential)


def willr(candles: np.ndarray, period: int = 14, sequential: bool = False) -> Union[float, np.ndarray]:
    return _pick(K.willr(slice_candles(candles, sequential), period), sequential)


def srsi(candles: np.ndarray, period: int = 14, period_stoch: int = 14, k: int = 3, d: int = 3,
         source_type: str = "close", sequential: bool = False) -> StochasticRSI:
    k_line, d_line = K.srsi(np.asarray(_source(candles, source_type, sequential), dtype=np.float64), period,
                            period_stoch, k, d)
    if sequential:
        return StochasticRSI(k_line, d_line)
    return StochasticRSI(float(k_line[-1]), float(d_line[-1]))


def macd(candles: np.ndarray, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9,
         source_type: str = "close", sequential: bool = False) -> MACD:
    source = _source(candles, source_type, sequential)
    if source.size == 0:
        return MACD(np.array([]), np.array([]), np.array([])) if sequential else MACD(np.nan, np.nan, np.nan)
    line, signal, hist = K.macd(source, fast_period, slow_period, signal_period)
    return MACD(line, signal, hist) if sequential else MACD(line[-1], signal[-1], hist[-1])


def correlation_cycle(candles: np.ndarray, period: int = 20, threshold: int = 9, source_type: str = "close",
                      sequential: bool = False) -> CC:
    candles = slice_candles(candles, sequential)
    parts = K.correlation_cycle(get_candle_source(candles, source_type=source_type), period, float(threshold))
    return CC(*parts) if sequential else CC(*(p[-1] for p in parts))


def kdj(candles: np.ndarray, fastk_period: int = 9, slowk_period: int = 3, slowk_matype: int = 0,
        slowd_period: int = 3, slowd_matype: int = 0, sequential: bool = False) -> KDJ:
    if any(t in (24, 29) for t in (slowk_matype, slowd_matype)):
        raise ValueError("VWMA (matype 24) and VWAP (matype 29) cannot be used in kdj indicator.")
    candles = slice_candles(candles, sequential)
    close, high, low = candles[:, 2], candles[:, 3], candles[:, 4]
    hh = _rolling(high, fastk_period, np.maximum, np.max)
    ll = _rolling(low, fastk_period, np.minimum, np.min)
    stoch = 100 * (close - ll) / (hh - ll)
    k = ma(stoch, period=slowk_period, matype=slowk_matype, sequential=True)
    d = ma(k, period=slowd_period, matype=slowd_matype, sequential=True)
    j = 3 * k - 2 * d
    return KDJ(k, d, j) if sequential else KDJ(k[-1], d[-1], j[-1])


def _rolling(a, window: int, ufunc, reduce):
    """the extreme of the last `window` values; before a full window the extreme so far"""
    a = np.asarray(a)
    if len(a) < window:
        return ufunc.accumulate(a)
    out = np.empty_like(a)
    out[:window - 1] = ufunc.accumulate(a)[:window - 1]
    out[window - 1:] = reduce(sliding_window_view(a, window_shape=window), axis=1)
    return out


# ---- ranges, trend and volatility ----
def trange(candles: np.ndarray, sequential: bool = False) -> Union[float, np.ndarray]:
    candles = slice_candles(candles, sequential)
    high, low, close = candles[:, 3], candles[:, 4], candles[:, 2]
    tr = np.empty_like(high)
    tr[0] = high[0] - low[0]
    if len(candles) > 1:
        tr[1:] = np.maximum(np.maximum(high[1:] - low[1:], np.abs(high[1:] - close[:-1])),
                            np.abs(low[1:] - close[:-1]))
    return _pick(tr, sequential)


def atr(candles: np.ndarray, period: int = 14, sequential: bool = False) -> Union[float, np.ndarray]:
    candles = slice_candles(candles, sequential)
    return K.atr(candles, period) if sequential else np.float64(K.atr_last(candles, period))


def adx(candles: np.ndarray, period: int = 14, sequential: bool = False) -> Union[float, np.ndarray]:
    if len(candles.shape) < 2:
        raise ValueError("adx indicator requires a 2D array of candles")
    candles = slice_candles(candles, sequential)
    if len(candles) <= 2 * period:
        return np.full(len(candles), np.nan) if sequential else np.nan
    return _pick(K.adx(candles, period), sequential)


def di(candles: np.ndarray, period: int = 14, sequential: bool = False) -> DI:
    candles = slice_candles(candles, sequential)
    n = len(candles)
    if n < 2:
        return DI(np.full(n, np.nan), np.full(n, np.nan)) if sequential else DI(np.nan, np.nan)
    plus, minus = K.di(candles, period)
    return DI(plus, minus) if sequential else DI(plus[-1], minus[-1])


def donchian(candles: np.ndarray, period: int = 20, sequential: bool = False) -> DonchianChannel:
    candles = slice_candles(candles, sequential)
    if sequential:
        r = K.donchian(candles, period)
        return DonchianChannel(r['upperband'], r['middleband'], r['lowerband'])
    if candles.shape[0] < period:
        return DonchianChannel(np.nan, np.nan, np.nan)
    window = candles[-period:]
    upper = window[:, 3].max()
    lower = window[:, 4].min()
    return DonchianChannel(upper, (upper + lower) / 2, lower)


def chande(candles: np.ndarray, period: int = 22, mult: float = 3.0, direction: str = "long",
           sequential: bool = False) -> Union[float, np.ndarray]:
    candles = slice_candles(candles, sequential)
    if direction not in ['long', 'short']:
        raise ValueError('The direction parameter must be \'short\' or \'long\'')
    return _pick(K.chande(candles, period, mult, direction), sequential)


def supertrend(candles: np.ndarray, period: int = 10, factor: float = 3, sequential: bool = False) -> SuperTrend:
    trend, changed = K.supertrend(slice_candles(candles, sequential), period, factor)
    return SuperTrend(trend, changed) if sequential else SuperTrend(trend[-1], changed[-1])


def bollinger_bands(candles: np.ndarray, period: int = 20, devup: float = 2, devdn: float = 2, matype: int = 0,
                    devtype: int = 0, source_type: str = "close", sequential: bool = False) -> BollingerBands:
    if len(candles.shape) == 1:
        source = candles
    else:
        candles = slice_candles(candles, sequential)
        source = get_candle_source(candles, source_type=source_type)
    if matype == 0 and devtype == 0:
        source = source.astype(np.float64) if source.dtype != np.float64 else source
        if not sequential:
            u, m, l = K.bollinger_bands_last(source, period, devup, devdn)
            return BollingerBands(np.float64(u), np.float64(m), np.float64(l))
        return BollingerBands(*K.bollinger_bands(source, period, devup, devdn))
    if devtype != 0:
        raise NotImplementedError('jesse shim: bollinger_bands devtype 1 and 2 (mean / median absolute deviation) '
                                  'are not offered')
    middle = ma(candles if matype in (24, 29) else source, period=period, matype=matype, sequential=True)
    dev = K.moving_std(source, period)
    upper, lower = middle + devup * dev, middle - devdn * dev
    return BollingerBands(upper, middle, lower) if sequential else BollingerBands(upper[-1], middle[-1], lower[-1])


def stddev(candles: np.ndarray, period: int = 5, nbdev: float = 1, source_type: str = "close",
           sequential: bool = False) -> Union[float, np.ndarray]:
    source = _source(candles, source_type, sequential)
    out = np.full(len(source), np.nan, dtype=float)
    if len(source) >= period:
        out[period - 1:] = np.std(sliding_window_view(source, window_shape=period), axis=1, ddof=0) * nbdev
    return _pick(out, sequential)


def linearreg_slope(candles: np.ndarray, period: int = 14, source_type: str = "close",
                    sequential: bool = False) -> Union[float, np.ndarray]:
    source = _source(candles, source_type, sequential)
    out = np.full(len(source), np.nan, dtype=float)
    if len(source) < period:
        return _pick(out, sequential)
    x = np.arange(period, dtype=float)
    sx = x.sum()
    sx2 = (x ** 2).sum()
    den = period * sx2 - sx ** 2
    windows = sliding_window_view(source, window_shape=period)
    out[period - 1:] = (period * (windows * x).sum(axis=1) - sx * windows.sum(axis=1)) / den
    return _pick(out, sequential)


def keltner(candles: np.ndarray, period: int = 20, multiplier: float = 2, matype: int = 1, source_type: str = "close",
            sequential: bool = False) -> KeltnerChannel:
    candles = slice_candles(candles, sequential)
    source = get_candle_source(candles, source_type=source_type)
    if matype in (24, 29):
        mid = ma(candles, period=period, matype=matype, source_type=source_type, sequential=True)
    else:
        mid = ma(source, period=period, matype=matype, sequential=True)
    up, middle, low = K.keltner_inner(mid, candles[:, 3], candles[:, 4], candles[:, 2], period, multiplier)
    return KeltnerChannel(up, middle, low) if sequential else KeltnerChannel(up[-1], middle[-1], low[-1])


def alligator(candles: np.ndarray, source_type: str = "hl2", sequential: bool = False) -> AG:
    candles = slice_candles(candles, sequential)
    jaw, teeth, lips = K.alligator(get_candle_source(candles, source_type=source_type))
    return AG(jaw, teeth, lips) if sequential else AG(jaw[-1], teeth[-1], lips[-1])


def ichimoku_cloud(candles: np.ndarray, conversion_line_period: int = 9, base_line_period: int = 26,
                   lagging_line_period: int = 52, displacement: int = 26) -> IchimokuCloud:
    if candles.shape[0] < 80:
        return IchimokuCloud(np.nan, np.nan, np.nan, np.nan)
    if candles.shape[0] > 80:
        candles = candles[-80:]
    return IchimokuCloud(*K.ichimoku_cloud(candles, conversion_line_period, base_line_period, lagging_line_period,
                                           displacement))
