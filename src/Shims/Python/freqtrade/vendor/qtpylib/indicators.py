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
"""The qtpylib indicator functions freqtrade strategies use (`import freqtrade.vendor.qtpylib.indicators as qtpylib`),
own implementation with the semantics of the module freqtrade bundled up to its 2025 releases (the one the strategies
were written against). Kept as the strategies see them:

- rolling_mean / rolling_std with min_periods == window (the default) and more rows than the window take a plain
  mean / sample std over each full window (numpy's sums), otherwise pandas' rolling; bollinger_bands uses
  min_periods = 1 (the first bars carry partial windows, the first std is NaN); weighted_bollinger_bands is an EWM mid
  with the plain rolling std.
- "weighted" means exponentially weighted with span = window (rolling_weighted_mean, wma, hull_moving_average);
  awesome_oscillator(weighted=True) passes fast / slow as the EWM centre of mass.
- rsi seeds Wilder's averages with the first window + 1 changes over window, writes that value into the first window
  bars and then steps from bar window on (the first step reuses the last seed change).
- zlma smooths over lag = (window - 1) // 2 bars with min_periods = window (zlsma therefore rejects its arguments as
  pandas does), cci divides by 0.015 x the population std of the whole rolling-mean series, ibs rounds to 2 places,
  vwap refuses (look-ahead) and rolling_vwap carries the last value over zero-volume windows.
- heikinashi returns open / high / low / close (by position: the original needs a 0-based index); importing the
  module silences RuntimeWarnings process-wide and attaches the functions to pandas objects (DataFrame.rsi(...),
  Series.crossed_above(...)), as the original does.
"""
from __future__ import annotations

import warnings
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from pandas.core.base import PandasObject

warnings.simplefilter(action="ignore", category=RuntimeWarning)


def _series(x, index=None):
    if isinstance(x, pd.Series):
        return x
    return pd.Series(x, index=index)


# ------------------------------------------------------------------------------------------- numpy window helpers
def numpy_rolling_window(data, window):
    """a read-only view of every full window of the last axis (window x rows - window + 1)"""
    return np.lib.stride_tricks.sliding_window_view(np.asarray(data), int(window), axis=-1)


def numpy_rolling_series(func):
    """decorator: func(values, window) gives one value per full window; the wrapper pads the front with NaN to the
    input's length and returns a Series on the input's index when as_source is set (fewer rows than the window: all
    NaN, where the original stops with numpy's negative-dimension error)"""
    def run(data, window, as_source=False):
        values = data.to_numpy() if isinstance(data, pd.Series) else np.asarray(data)
        out = np.full(len(values), np.nan)
        if 0 < window <= len(values):
            res = func(values, window)
            if len(res):
                out[len(values) - len(res):] = res
        if as_source and isinstance(data, pd.Series):
            return pd.Series(out, index=data.index)
        return out
    return run


@numpy_rolling_series
def numpy_rolling_mean(data, window, as_source=False):
    return np.mean(numpy_rolling_window(data, window), axis=-1)


@numpy_rolling_series
def numpy_rolling_std(data, window, as_source=False):
    return np.std(numpy_rolling_window(data, window), axis=-1, ddof=1)


def nans(length=1):
    return np.full(length, np.nan)


# ------------------------------------------------------------------------------------------- session filter
def session(df, start="17:00", end="16:00"):
    """the rows of the trading session the last row belongs to (sessions that cross midnight start the day before)"""
    if df.empty:
        return df
    sh, sm = (int(v) for v in start.split(":"))
    eh, em = (int(v) for v in end.split(":"))
    start_key = (sh + sm - 1 / 100) - 0.0001
    end_key = eh + em / 100
    now_key = df[-1:].index.hour[0] + df[:1].index.minute[0] / 100
    day = df[-1:].index[0].strftime("%Y-%m-%d")
    prev_day = day
    if not end_key > start_key:
        prev_day = (datetime.strptime(day, "%Y-%m-%d") - timedelta(1)).strftime("%Y-%m-%d")
    first = (day if now_key >= start_key else prev_day) + " " + start
    return df[df.index >= first].copy()


# ------------------------------------------------------------------------------------------- price helpers
def heikinashi(bars):
    o, h, l_, c = (bars[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    ha_close = (o + h + l_ + c) / 4
    ha_open = np.empty(len(o))
    if len(o):
        ha_open[0] = (o[0] + c[0]) / 2
        for i in range(1, len(o)):
            ha_open[i] = (ha_open[i - 1] + ha_close[i - 1]) / 2
    # the row max / min skip a missing value like pandas' max(axis=1)
    ha_high = np.fmax(np.fmax(h, ha_open), ha_close)
    ha_low = np.fmin(np.fmin(l_, ha_open), ha_close)
    return pd.DataFrame({"open": ha_open, "high": ha_high, "low": ha_low, "close": ha_close}, index=bars.index)


def tdi(series, rsi_lookback=13, rsi_smooth_len=2, rsi_signal_len=7, bb_lookback=34, bb_std=1.6185):
    r = rsi(series, rsi_lookback)
    bb = bollinger_bands(r, bb_lookback, bb_std)
    return pd.DataFrame({"rsi": r, "rsi_signal": sma(r, rsi_signal_len), "rsi_smooth": sma(r, rsi_smooth_len),
                         "rsi_bb_upper": bb["upper"], "rsi_bb_lower": bb["lower"], "rsi_bb_mid": bb["mid"]},
                        index=series.index)


def awesome_oscillator(df, weighted=False, fast=5, slow=34):
    mid = (df["high"] + df["low"]) / 2
    if weighted:
        ao = (mid.ewm(com=fast).mean() - mid.ewm(com=slow).mean()).to_numpy()
    else:
        ao = numpy_rolling_mean(mid, fast) - numpy_rolling_mean(mid, slow)
    return pd.Series(ao, index=df.index)


def typical_price(bars):
    return pd.Series((bars["high"] + bars["low"] + bars["close"]) / 3.0, index=bars.index)


def mid_price(bars):
    return pd.Series((bars["high"] + bars["low"]) / 2.0, index=bars.index)


def ibs(bars):
    return pd.Series(np.round((bars["close"] - bars["low"]) / (bars["high"] - bars["low"]), 2), index=bars.index)


def true_range(bars):
    prev_close = bars["close"].shift(1)
    return pd.DataFrame({"hl": bars["high"] - bars["low"], "hc": (bars["high"] - prev_close).abs(),
                         "lc": (bars["low"] - prev_close).abs()}).max(axis=1)


def atr(bars, window=14, exp=False):
    tr = true_range(bars)
    return pd.Series(rolling_weighted_mean(tr, window) if exp else rolling_mean(tr, window))


# ------------------------------------------------------------------------------------------- crossings
def crossed(series1, series2, direction=None):
    if isinstance(series1, np.ndarray):
        series1 = pd.Series(series1)
    if isinstance(series2, (float, int, np.ndarray, np.integer, np.floating)):
        series2 = pd.Series(series2, index=series1.index)
    above = pd.Series((series1 > series2) & (series1.shift(1) <= series2.shift(1)))
    below = pd.Series((series1 < series2) & (series1.shift(1) >= series2.shift(1)))
    if direction is None:
        return above | below
    return above if direction == "above" else below


def crossed_above(series1, series2):
    return crossed(series1, series2, "above")


def crossed_below(series1, series2):
    return crossed(series1, series2, "below")


# ------------------------------------------------------------------------------------------- rolling helpers
def _pandas_rolling(series, window, min_periods):
    return _series(series).rolling(window=window, min_periods=min_periods)


def rolling_std(series, window=200, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    if min_periods == window and len(series) > window:
        return numpy_rolling_std(series, window, True)
    return _pandas_rolling(series, window, min_periods).std()


def rolling_mean(series, window=200, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    if min_periods == window and len(series) > window:
        return numpy_rolling_mean(series, window, True)
    return _pandas_rolling(series, window, min_periods).mean()


def rolling_min(series, window=14, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    return _pandas_rolling(series, window, min_periods).min()


def rolling_max(series, window=14, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    return _pandas_rolling(series, window, min_periods).max()


def rolling_weighted_mean(series, window=200, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    return _series(series).ewm(span=window, min_periods=min_periods).mean()


def hull_moving_average(series, window=200, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    ma = (2 * rolling_weighted_mean(series, window / 2, min_periods)) - rolling_weighted_mean(series, window,
                                                                                            min_periods)
    return rolling_weighted_mean(ma, np.sqrt(window), min_periods)


def sma(series, window=200, min_periods=None):
    return rolling_mean(series, window=window, min_periods=min_periods)


def wma(series, window=200, min_periods=None):
    return rolling_weighted_mean(series, window=window, min_periods=min_periods)


def hma(series, window=200, min_periods=None):
    return hull_moving_average(series, window=window, min_periods=min_periods)


def vwap(bars):
    e = ValueError("using `qtpylib.vwap` facilitates lookahead bias. Please use `qtpylib.rolling_vwap` instead, "
                   "which calculates vwap in a rolling manner.")
    e.ql_caller_error = True  # freqtrade stops here too (older releases raise this, newer ones have no vwap)
    raise e


def rolling_vwap(bars, window=200, min_periods=None):
    min_periods = window if min_periods is None else min_periods
    typical = (bars["high"] + bars["low"] + bars["close"]) / 3
    volume = bars["volume"]
    num = (volume * typical).rolling(window=window, min_periods=min_periods).sum()
    den = volume.rolling(window=window, min_periods=min_periods).sum()
    return pd.Series(num / den, index=bars.index).replace([np.inf, -np.inf], np.nan).ffill()


# ------------------------------------------------------------------------------------------- oscillators
def rsi(series, window=14):
    values = np.asarray(series)
    changes = np.diff(values)
    seed = changes[:window + 1]
    up = seed[seed > 0].sum() / window
    down = -seed[seed < 0].sum() / window
    out = np.zeros_like(values)
    out[:window] = 100.0 - 100.0 / (1.0 + up / down)
    for i in range(window, len(values)):
        change = changes[i - 1]
        gain, loss = (change, 0) if change > 0 else (0, -change)
        up = (up * (window - 1) + gain) / window
        down = (down * (window - 1.0) + loss) / window
        out[i] = 100.0 - 100.0 / (1.0 + up / down)
    return pd.Series(out, index=series.index)


def macd(series, fast=3, slow=10, smooth=16):
    line = rolling_weighted_mean(series, window=fast) - rolling_weighted_mean(series, window=slow)
    signal = rolling_weighted_mean(line, window=smooth)
    return pd.DataFrame({"macd": line.to_numpy(), "signal": signal.to_numpy(),
                         "histogram": (line - signal).to_numpy()}, index=series.index)


def bollinger_bands(series, window=20, stds=2):
    mid = rolling_mean(series, window=window, min_periods=1)
    sd = rolling_std(series, window=window, min_periods=1)
    return pd.DataFrame({"upper": mid + sd * stds, "mid": mid, "lower": mid - sd * stds}, index=series.index)


def weighted_bollinger_bands(series, window=20, stds=2):
    mid = rolling_weighted_mean(series, window=window)
    sd = rolling_std(series, window=window)
    return pd.DataFrame({"upper": (mid + sd * stds).to_numpy(), "mid": mid.to_numpy(),
                         "lower": (mid - sd * stds).to_numpy()}, index=series.index)


def returns(series):
    return pd.Series((series / series.shift(1) - 1).replace([np.inf, -np.inf], np.nan), index=series.index)


def log_returns(series):
    return pd.Series(np.log(series / series.shift(1)).replace([np.inf, -np.inf], np.nan), index=series.index)


def implied_volatility(series, window=252):
    logret = np.log(series / series.shift(1)).replace([np.inf, -np.inf], np.nan)
    return pd.Series(numpy_rolling_std(logret, window) * np.sqrt(window), index=series.index)


def keltner_channel(bars, window=14, atrs=2):
    mid = rolling_mean(typical_price(bars), window)
    band = atr(bars, window) * atrs
    return pd.DataFrame({"upper": (mid + band).to_numpy(), "mid": mid.to_numpy(), "lower": (mid - band).to_numpy()},
                        index=bars.index)


def roc(series, window=14):
    return pd.Series((series - series.shift(window)) / series.shift(window), index=series.index)


def cci(series, window=14):
    price = typical_price(series)
    mean = rolling_mean(price, window)
    # pandas' std of the whole rolling-mean series (population, NaN skipped): a look-ahead the original carries
    return pd.Series((price - mean) / (0.015 * mean.std(ddof=0)), index=series.index)


def stoch(df, window=14, d=3, k=3, fast=False):
    hh = df["high"].rolling(window).max()
    ll = df["low"].rolling(window).min()
    fast_k = 100 * (df["close"] - ll) / (hh - ll)
    fast_d = fast_k.rolling(d).mean()
    if fast:
        return pd.DataFrame({"fast_k": fast_k, "fast_d": fast_d}, index=df.index)
    slow_k = fast_k.rolling(k).mean()
    return pd.DataFrame({"slow_k": slow_k, "slow_d": slow_k.rolling(d).mean()}, index=df.index)


def zlma(series, window=20, min_periods=None, kind="ema"):
    min_periods = window if min_periods is None else min_periods
    lag = (window - 1) // 2
    series = 2 * series - series.shift(lag)
    if kind in ("ewm", "ema"):
        return wma(series, lag, min_periods)
    if kind == "hma":
        return hma(series, lag, min_periods)
    return sma(series, lag, min_periods)


def zlema(series, window, min_periods=None):
    return zlma(series, window, min_periods, kind="ema")


def zlsma(series, window, min_periods=None):
    return zlma(series, window, min_periods, kind="sma")


def zlhma(series, window, min_periods=None):
    return zlma(series, window, min_periods, kind="hma")


def zscore(bars, window=20, stds=1, col="close"):
    sd = numpy_rolling_std(bars[col], window)
    mean = numpy_rolling_mean(bars[col], window)
    return (bars[col] - mean) / (sd * stds)


def pvt(bars):
    c = bars["close"]
    return ((c - c.shift(1)) / c.shift(1) * bars["volume"]).cumsum()


def chopiness(bars, window=14):
    tr_sum = true_range(bars).rolling(window).sum()
    hh = bars["high"].rolling(window).max()
    ll = bars["low"].rolling(window).min()
    return 100 * np.log10(tr_sum / (hh - ll)) / np.log10(window)


# the library attaches these to pandas objects (DataFrame.rsi(...), Series.crossed_above(...)); ema / zlwma are the
# library's aliases for wma / zlema there
for _attr, _fn in (("session", session), ("atr", atr), ("bollinger_bands", bollinger_bands), ("cci", cci),
                   ("crossed", crossed), ("crossed_above", crossed_above), ("crossed_below", crossed_below),
                   ("heikinashi", heikinashi), ("hull_moving_average", hull_moving_average), ("ibs", ibs),
                   ("implied_volatility", implied_volatility), ("keltner_channel", keltner_channel),
                   ("log_returns", log_returns), ("macd", macd), ("returns", returns), ("roc", roc),
                   ("rolling_max", rolling_max), ("rolling_min", rolling_min), ("rolling_mean", rolling_mean),
                   ("rolling_std", rolling_std), ("rsi", rsi), ("stoch", stoch), ("zscore", zscore), ("pvt", pvt),
                   ("chopiness", chopiness), ("tdi", tdi), ("true_range", true_range), ("mid_price", mid_price),
                   ("typical_price", typical_price), ("vwap", vwap), ("rolling_vwap", rolling_vwap),
                   ("weighted_bollinger_bands", weighted_bollinger_bands),
                   ("rolling_weighted_mean", rolling_weighted_mean), ("sma", sma), ("wma", wma), ("ema", wma),
                   ("hma", hma), ("zlsma", zlsma), ("zlwma", zlema), ("zlema", zlema), ("zlhma", zlhma),
                   ("zlma", zlma)):
    setattr(PandasObject, _attr, _fn)
