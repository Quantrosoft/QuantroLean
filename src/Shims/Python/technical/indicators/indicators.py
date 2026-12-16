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
"""The `technical.indicators.indicators` module: Ichimoku, Laguerre RSI, the Madrid ribbon and squeeze, VFI, STC,
VPCI, Fibonacci steps, ROI, TD sequential, TKE, VW-MACD, RMI, VIDYA, MADR, SSL channels, PMAX and the
TradingView-style averages. Inputs, outputs, the columns they add to the caller's frame and their NaN handling follow
the library; averages and rolling windows go through the TA-Lib shim (Lean) and technical._ops."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numpy import ndarray  # noqa: F401  (the library exports it)
from pandas import DataFrame, Series

import talib
import talib.abstract as ta
from technical._ops import rolling

from .overlap_studies import sma, vwma


# ---------------------------------------------------------------- Ichimoku
def ichimoku(dataframe, conversion_line_period=9, base_line_periods=26, laggin_span=52, displacement=26):
    """dict of Series: tenkan_sen, kijun_sen, the leading spans and the spans shifted by displacement - 1, chikou_span
    (close shifted back: looks ahead), cloud_green / cloud_red"""
    h, l_ = dataframe["high"], dataframe["low"]

    def midline(n):
        return (rolling(h, n, "max") + rolling(l_, n, "min")) / 2

    tenkan = midline(conversion_line_period)
    kijun = midline(base_line_periods)
    lead_a = (tenkan + kijun) / 2
    lead_b = midline(laggin_span)
    span_a = lead_a.shift(displacement - 1)
    span_b = lead_b.shift(displacement - 1)
    return {"tenkan_sen": tenkan, "kijun_sen": kijun, "senkou_span_a": span_a, "senkou_span_b": span_b,
            "leading_senkou_span_a": lead_a, "leading_senkou_span_b": lead_b,
            "chikou_span": dataframe["close"].shift(-displacement + 1),
            "cloud_green": span_a > span_b, "cloud_red": span_b > span_a}


# ---------------------------------------------------------------- Laguerre RSI
def laguerre(dataframe, gamma=0.75, smooth=1, debug=False) -> Series:
    """Ehlers' Laguerre RSI (0..1) over the close; `smooth` and `debug` have no effect, as in the library; the result
    has a fresh 0..n-1 index"""
    g = float(gamma)
    s0 = s1 = s2 = s3 = 0.0
    out = []
    for price in dataframe["close"].to_numpy(dtype=float, na_value=np.nan):
        p0, p1, p2 = s0, s1, s2
        s0 = (1 - g) * price + g * p0
        s1 = -g * s0 + p0 + g * p1
        s2 = -g * s1 + p1 + g * p2
        s3 = -g * s2 + p2 + g * s3
        up = down = 0.0
        for a, b in ((s0, s1), (s1, s2), (s2, s3)):
            if a >= b:
                up += a - b
            else:
                down += b - a
        out.append(up / (up + down) if (up + down) != 0 else 0)
    return Series(out)


# ---------------------------------------------------------------- Madrid ribbon / squeeze
def _ribbon_colour(ma, ma_prev, ref):
    change = ma - ma_prev
    above, below = ma > ref, ma < ref
    return np.select([(change >= 0) & above, (change < 0) & above, (change <= 0) & below, (change >= 0) & below],
                     ["lime", "maroon", "red", "green"], "grey")


def mmar(dataframe, matype="EMA", src="close", debug=False):
    """Madrid moving average ribbon: adds ma05 .. ma100 (EMA, or SMA for matype SMA / sma), their previous values
    (ma05l ..) and the colours leadMA, ma10_c .. ma90_c to the frame; returns the ten colour columns"""
    average = talib.SMA if matype in ("SMA", "sma") else talib.EMA
    df = dataframe
    for p in (5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
        col = f"ma{p:02d}"
        df[col] = average(df[src], p)
        df[col + "l"] = df[col].shift()
    df["leadMA"] = _ribbon_colour(df["ma05"], df["ma05l"], df["ma100"])
    for p in (10, 20, 30, 40, 50, 60, 70, 80, 90):
        df[f"ma{p}_c"] = _ribbon_colour(df[f"ma{p}"], df[f"ma{p}l"], df["ma100"])
    return (df["leadMA"], df["ma10_c"], df["ma20_c"], df["ma30_c"], df["ma40_c"], df["ma50_c"], df["ma60_c"],
            df["ma70_c"], df["ma80_c"], df["ma90_c"])


def madrid_sqz(datafame, length=34, src="close", ref=13, sqzLen=5):
    """Madrid trend squeeze: adds sqz_ma, sqz_cma, sqz_rma, sqz_sma and their colours to the frame; returns the
    colours of close-, reference- and squeeze-distance"""
    df = datafame
    df["sqz_ma"] = talib.EMA(df[src], length)
    df["sqz_cma"] = df["close"] - df["sqz_ma"]
    df["sqz_rma"] = talib.EMA(df[src], ref) - df["sqz_ma"]
    df["sqz_sma"] = talib.EMA(df[src], sqzLen) - df["sqz_ma"]
    cma, rma = df["sqz_cma"], df["sqz_rma"]
    df["sqz_cma_c"] = np.where(cma >= 0, "aqua", "fuchsia")
    df["sqz_sma_c"] = np.where(df["sqz_sma"] >= 0, "lime", "red")
    pause = ((rma >= 0) & (cma < rma)) | ((rma < 0) & (cma > rma))
    df["sqz_rma_c"] = np.where(pause, "yellow", np.where(rma >= 0, "green", "maroon"))
    return df["sqz_cma_c"], df["sqz_rma_c"], df["sqz_sma_c"]


# ---------------------------------------------------------------- oscillators and volume
def osc(dataframe, periods=14):
    """mean upward high move / (mean upward high move + mean downward low move) over `periods` bars (qtpylib's
    rolling_mean, which the library reaches through the method qtpylib attaches to pandas); adds DM / DMn"""
    from freqtrade.vendor.qtpylib.indicators import rolling_mean
    df = dataframe
    df["DM"] = (df["high"] - df["high"].shift()).clip(lower=0)
    df["DMn"] = (df["low"].shift() - df["low"]).clip(lower=0)
    up = rolling_mean(df.DM, periods)
    return up / (up + rolling_mean(df.DMn, periods))


def vfi(dataframe, length=130, coef=0.2, vcoef=2.5, signalLength=5, smoothVFI=False):
    """Volume Flow Indicator: adds vfi, vfima, vfi_hist to the frame and returns them"""
    df = dataframe
    typical = ((df["high"] + df["low"] + df["close"]) / 3).astype(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        step = np.log(typical) - np.log(typical.shift(1))
    cutoff = coef * rolling(step, 30, "std", ddof=0) * df["close"]
    vave = talib.SMA(df["volume"].shift(1), timeperiod=length)
    vmax = vave * vcoef
    vc = pd.Series(np.where(df["volume"] < vmax, df["volume"], vmax), index=df.index)
    flow = typical - typical.shift(1)
    vcp = pd.Series(np.select([flow > cutoff, flow < -cutoff], [vc, -vc], 0.0), index=df.index)
    df["vfi"] = rolling(vcp, length, "sum") / vave
    if smoothVFI is True:
        df["vfi"] = talib.SMA(df["vfi"], timeperiod=3)
    df["vfima"] = talib.EMA(df["vfi"], signalLength)
    df["vfi_hist"] = df["vfi"] - df["vfima"]
    return df["vfi"], df["vfima"], df["vfi_hist"]


def stc(dataframe, fast=23, slow=50, length=10):
    """Schaff trend cycle as the library computes it (adds column stc)"""
    macd = ta.EMA(dataframe, timeperiod=fast) - ta.EMA(dataframe, timeperiod=slow)
    lo, hi = rolling(macd, length, "min"), rolling(macd, length, "max")
    stok = (macd - lo) / (hi - lo) * 100
    stod = rolling(stok, length, "mean")
    dataframe["stc"] = 100 * (macd - (stok * macd)) / ((stod * macd) - (stok * macd))
    return dataframe["stc"]


def vpci(dataframe, period_short=5, period_long=20):
    """Volume Price Confirmation Indicator"""
    confirmation = vwma(dataframe, period_long) - sma(dataframe, period_long)
    ratio = vwma(dataframe, period_short) / sma(dataframe, period_short)
    multiplier = sma(dataframe, period_short, field="volume") / sma(dataframe, period_long, field="volume")
    return confirmation * ratio * multiplier


def vpcii(dataframe, period_short=5, period_long=20, hist=8, hist_long=30):
    """absolute percentage change of VPCI minus its rolling mean (`hist_long` has no effect, as in the library)"""
    df = dataframe.copy()
    df["vpci"] = vpci(df, period_short, period_long)
    df["vpcis"] = rolling(df["vpci"], hist, "mean")
    df["vpci_hist"] = (df["vpci"] - df["vpcis"]).pct_change()
    return df["vpci_hist"].abs()


# ---------------------------------------------------------------- levels and counts
FIB_LEVELS = np.array([0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0])


def fibonacci_retracements(df, field="close", window: int = 120) -> DataFrame:
    """the Fibonacci level at or below the price's position in the high-low range of the last `window` bars (window
    0: of the whole frame, looks ahead)"""
    price = df[field]
    if window:
        lo, hi = rolling(price, window, "min"), rolling(price, window, "max")
    else:
        lo, hi = price.min(), price.max()
    position = (price - lo) / (hi - lo)
    v = position.to_numpy(dtype=float, na_value=np.nan)
    level = FIB_LEVELS[np.clip(np.digitize(np.nan_to_num(v, nan=0.0), FIB_LEVELS) - 1, 0, None)]
    return Series(np.where(np.isnan(v), np.nan, level), index=position.index, name=position.name)


def return_on_investment(dataframe, decimals=2) -> DataFrame:
    """adds roi: the percent change of the close since the latest bar with buy == 1 (0 before the first)"""
    close = np.asarray(dataframe["close"], dtype=float)
    starts = np.flatnonzero(np.asarray(dataframe["buy"]) == 1)
    roi = np.zeros(len(close))
    for k, start in enumerate(starts):
        end = starts[k + 1] if k + 1 < len(starts) else len(close)
        seg = close[start:end]
        roi[start:end] = np.round(100.0 * (seg / seg[0] - 1.0), decimals)
    dataframe["roi"] = roi
    return dataframe


def _run_position(groups: np.ndarray) -> np.ndarray:
    """position of each element inside its run of equal (non-decreasing) group values"""
    n = len(groups)
    idx = np.arange(n)
    start = np.r_[True, groups[1:] != groups[:-1]] if n else np.zeros(0, dtype=bool)
    return idx - np.maximum.accumulate(np.where(start, idx, 0))


def _td_markers(cond: np.ndarray, valid: np.ndarray):
    """bars since the last bar meeting cond, counted over bars with volume (NaN for bars without); returns the
    two marker series: position % 10 == 0, and position % 10 != 0 (true for bars without volume, NaN != 0)"""
    pos = np.full(len(cond), np.nan)
    pos[valid] = _run_position(np.cumsum(cond[valid]))
    with np.errstate(invalid="ignore"):
        zero = np.where(np.isnan(pos), False, pos % 10 == 0)
    return zero, ~zero


def td_sequential(dataframe):
    """TD sequential count (-9 .. +9) as column TD_count of the frame"""
    close = dataframe["close"]
    valid = (dataframe["volume"] > 0).to_numpy()
    up = (close > close.shift(4)).to_numpy()
    down = (close < close.shift(4)).to_numpy()
    b_zero, b_rest = _td_markers(up, valid)
    s_zero, s_rest = _td_markers(down, valid)
    tdb_a, tds_a = _run_position(np.cumsum(b_zero)), _run_position(np.cumsum(s_zero))
    tdb_b, tds_b = _run_position(np.cumsum(b_rest)), _run_position(np.cumsum(s_rest))
    count = tds_a - tdb_a
    count = np.where(tdb_b > 9, tdb_b % 9, count)
    count = np.where(tds_b > 9, -(tds_b % 9), count)
    dataframe.loc[:, "TD_count"] = count
    return dataframe


# ---------------------------------------------------------------- composites
def TKE(dataframe, *, length=14, emaperiod=5):
    """mean of RSI, stochastic %K, ULTOSC, MFI, Williams %R, ROCR100 and CCI (NaN-skipping), and its EMA"""
    df = dataframe
    lo = rolling(df["low"], length, "min")
    hi = rolling(df["high"], length, "max")
    parts = pd.DataFrame({
        "rsi": ta.RSI(df, timeperiod=length),
        "stoch": 100 * (df["close"] - lo) / (hi - lo),
        "ultosc": ta.ULTOSC(df, timeperiod1=7, timeperiod2=14, timeperiod3=28),
        "mfi": ta.MFI(df, timeperiod=length),
        "willr": ta.WILLR(df, timeperiod=length),
        "mom": ta.ROCR100(df, timeperiod=length),
        "cci": ta.CCI(df, timeperiod=length),
    }, index=df.index)
    tke = parts.mean(axis="columns").rename("TKE")
    return tke, pd.Series(ta.EMA(tke, timeperiod=emaperiod), index=df.index, name="TKEema")


def vwmacd(dataframe, *, fastperiod=12, slowperiod=26, signalperiod=9):
    """volume weighted MACD: adds fastMA, slowMA, vwmacd, signal, hist to the frame and returns a copy without
    fastMA / slowMA"""
    df = dataframe
    pv = df["volume"] * df["close"]
    df["fastMA"] = ta.EMA(pv, fastperiod) / ta.EMA(df["volume"], fastperiod)
    df["slowMA"] = ta.EMA(pv, slowperiod) / ta.EMA(df["volume"], slowperiod)
    df["vwmacd"] = df["fastMA"] - df["slowMA"]
    df["signal"] = ta.EMA(df["vwmacd"], signalperiod)
    df["hist"] = df["vwmacd"] - df["signal"]
    return df.drop(["fastMA", "slowMA"], axis=1)


def RMI(dataframe, *, length=20, mom=5):
    """Relative Momentum Index: RSI of the `mom`-bar change, EMA-smoothed"""
    c = dataframe["close"]
    gain = (c - c.shift(mom)).clip(lower=0).fillna(0)
    loss = (c.shift(mom) - c).clip(lower=0).fillna(0)
    inc = talib.EMA(gain, timeperiod=length)
    dec = talib.EMA(loss, timeperiod=length)
    with np.errstate(divide="ignore", invalid="ignore"):
        rmi = np.where(dec == 0, 0, 100 - 100 / (1 + inc / dec))
    return Series(rmi, index=dataframe.index, name="RMI")


def VIDYA(dataframe, length=9, select=True):
    """Variable Index Dynamic Average, started at 0 from bar `length` on; volatility = |CMO| / 100 over `length`
    bars (select) or the sample standard deviation of the close"""
    c = dataframe["close"].to_numpy(dtype=float, na_value=np.nan)
    n = int(length)
    alpha = 2 / (n + 1)
    change = np.r_[np.nan, np.diff(c)] if len(c) else c
    with np.errstate(invalid="ignore"):
        gain = np.where(change >= 0, change, 0.0)
        loss = np.where(change >= 0, 0.0, -change)
    sg = rolling(Series(gain), n, "sum").to_numpy()
    sl = rolling(Series(loss), n, "sum").to_numpy()
    if select:
        with np.errstate(divide="ignore", invalid="ignore"):
            k = np.abs(100 * (sg - sl) / (sg + sl)) / 100
    else:
        k = rolling(dataframe["close"], n, "std").to_numpy()
    k = np.where(np.isnan(k), 0.0, k)
    out = np.zeros(len(c))
    for i in range(n, len(c)):
        w = alpha * k[i]
        out[i] = w * c[i] + (1 - w) * out[i - 1]
    return Series(out, index=dataframe.index, name="VIDYA")


def MADR(dataframe, length=21, stds_dist=2, matype="sma"):
    """Moving Average Deviation Rate: a copy with rate (close vs. its average, %), stdcenter and plusdev / minusdev
    (stdcenter +- stds_dist deviations of the rate over length x stds_dist bars)"""
    df = dataframe.copy()
    average = ta.EMA if str(matype).lower() == "ema" else ta.SMA
    df["rate"] = ((df["close"] / average(df, timeperiod=length)) * 100) - 100
    span = length * stds_dist
    df["stdcenter"] = average(df.rate, timeperiod=span)
    dev = ta.STDDEV(df.rate, timeperiod=span)
    df["plusdev"] = df["stdcenter"] + (dev * stds_dist)
    df["minusdev"] = df["stdcenter"] - (dev * stds_dist)
    return df


def SSLChannels(dataframe, length=10, mode="sma"):
    """SSL channel: returns (sslDown, sslUp), the averages of high and low swapped while the close last broke below
    the low average"""
    kind = str(mode).lower()
    if kind not in ("sma", "ema"):
        raise ValueError(f"Mode {mode} not supported yet")
    if kind == "sma":
        ma_high, ma_low = rolling(dataframe["high"], length, "mean"), rolling(dataframe["low"], length, "mean")
    else:
        ma_high, ma_low = ta.EMA(dataframe["high"], length), ta.EMA(dataframe["low"], length)
    c = dataframe["close"]
    side = pd.Series(np.where(c > ma_high, 1, np.where(c < ma_low, -1, np.nan)), index=dataframe.index).ffill()
    down = Series(np.where(side < 0, ma_high, ma_low), index=dataframe.index, name="sslDown")
    up = Series(np.where(side < 0, ma_low, ma_high), index=dataframe.index, name="sslUp")
    return down, up


def PMAX(dataframe, period=10, multiplier=3, length=12, MAtype=1, src=1):
    """Profit Maximizer: a copy with ATR_<period>, pm_<period>_<multiplier>_<length>_<MAtype> (the stop line) and
    pmX_.. ("up" / "down", "nan" before the line starts)"""
    df = dataframe.copy()
    tag = f"{period}_{multiplier}_{length}_{MAtype}"
    atr_col, pm, pmx = f"ATR_{period}", f"pm_{tag}", f"pmX_{tag}"
    df[atr_col] = ta.ATR(df, timeperiod=period)
    if src == 1:
        source = df["close"]
    elif src == 2:
        source = (df["high"] + df["low"]) / 2
    elif src == 3:
        source = (df["high"] + df["low"] + df["close"] + df["open"]) / 4
    else:
        raise UnboundLocalError("cannot access local variable 'masrc' where it is not associated with a value")
    if MAtype == 1:
        ma = ta.EMA(source, timeperiod=length)
    elif MAtype in (2, 9):
        ma = ta.DEMA(source, timeperiod=length)
    elif MAtype == 3:
        ma = ta.T3(source, timeperiod=length)
    elif MAtype == 4:
        ma = ta.SMA(source, timeperiod=length)
    elif MAtype == 5:
        ma = VIDYA(df, length=length)
    elif MAtype == 6:
        ma = ta.TEMA(source, timeperiod=length)
    elif MAtype == 7:
        ma = ta.WMA(df, timeperiod=length)
    elif MAtype == 8:
        ma = vwma(df, length)
    else:
        raise ValueError(f"MAtype {MAtype} not supported.")
    m = np.asarray(ma, dtype=float)
    a = df[atr_col].to_numpy(dtype=float, na_value=np.nan)
    ub_basic, lb_basic = m + multiplier * a, m - multiplier * a
    n = len(df)
    ub, lb, line = np.zeros(n), np.zeros(n), np.zeros(n)
    p = int(period)
    for i in range(p, n):
        ub[i] = ub_basic[i] if (ub_basic[i] < ub[i - 1] or m[i - 1] > ub[i - 1]) else ub[i - 1]
        lb[i] = lb_basic[i] if (lb_basic[i] > lb[i - 1] or m[i - 1] < lb[i - 1]) else lb[i - 1]
    for i in range(p, n):
        on_upper, on_lower = line[i - 1] == ub[i - 1], line[i - 1] == lb[i - 1]
        if on_upper and m[i] <= ub[i]:
            line[i] = ub[i]
        elif on_upper and m[i] > ub[i]:
            line[i] = lb[i]
        elif on_lower and m[i] >= lb[i]:
            line[i] = lb[i]
        elif on_lower and m[i] < lb[i]:
            line[i] = ub[i]
        else:
            line[i] = 0.0
    df[pm] = line
    df[pmx] = np.where(line > 0.0, np.where(m < line, "down", "up"), "nan")
    df.loc[:, [pm, pmx, atr_col]] = df.loc[:, [pm, pmx, atr_col]].fillna(0.0)
    return df


# ---------------------------------------------------------------- TradingView-style averages
def tv_wma(dataframe: DataFrame, length: int = 9, field="close") -> Series:
    """the library's "TradingView WMA": the previous bars 1 .. length-2 weighted (length - i) x length (the current
    bar is not part of it); 0 when length < 3"""
    data = dataframe if isinstance(dataframe, Series) else dataframe[field]
    weights = [(i, (length - i) * length) for i in range(1, length - 1)]
    norm = sum(w for _, w in weights)
    if norm == 0:
        return 0
    total = 0
    for i, w in weights:
        total = total + data.shift(i) * w
    return total / norm


def tv_hma(dataframe: DataFrame, length: int = 9, field="close") -> Series:
    data = dataframe if isinstance(dataframe, Series) else dataframe[field]
    raw = 2 * tv_wma(data, math.floor(length / 2)) - tv_wma(data, length)
    return tv_wma(raw, math.floor(math.sqrt(length)))


def tv_alma(dataframe: DataFrame, length: int = 8, offset: int = 0, sigma: int = 0, field="close") -> Series:
    """Arnaud Legoux average with the library's parameters (sigma 0 means 1e-10); fresh 0..n-1 index"""
    sigma = sigma or 1e-10
    centre = offset * (length - 1)
    width = length / sigma
    w = np.exp(-np.power(np.arange(length) - centre, 2) / (2 * np.power(width, 2)))
    w = w / w.sum()
    smoothed = np.convolve(dataframe[field], w[::-1], mode="valid")
    return Series(np.pad(smoothed, (length - 1, 0), mode="constant", constant_values=np.nan))


def tv_trama(dataframe: DataFrame, length: int = 99, field="close") -> Series:
    """Trend Regularity Adaptive Moving Average; fresh 0..n-1 index"""
    n = len(dataframe)
    hh = ta.MAX(dataframe["high"], length)
    ll = ta.MIN(dataframe["low"], length)
    with np.errstate(invalid="ignore"):
        hits = np.where(np.diff(hh) > 0, 1, 0) + np.where(np.diff(ll) < 0, 1, 0)
    tc = np.zeros(n)
    tc[:-1] = np.nan_to_num(ta.SMA(hits.astype(float), length) ** 2)
    price = dataframe[field].to_numpy(dtype=float, na_value=np.nan)
    ama = np.zeros(n)
    if n:
        ama[0] = price[0]
    for i in range(1, n):
        ama[i] = ama[i - 1] + tc[i - 1] * (price[i] - ama[i - 1])
    return Series(ama)
