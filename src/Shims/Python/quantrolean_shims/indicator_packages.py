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
"""Three indicator packages strategies import, written from their public guides: tulipy (the Tulip indicators for numpy arrays; a result starts
where the indicator is first known, so it is shorter than its input) and pyindicators (functions that add a column to a pandas or polars
frame), and stocktrends (Renko bricks of a table). Only the indicators corpus programs ask for."""
from __future__ import annotations

import inspect
import sys
import types

import numpy as np
import pandas as pd
from scipy.signal import lfilter


def _win(v, n: int) -> np.ndarray:
    """a row for each n values in a row"""
    v = np.asarray(v, float)
    return np.lib.stride_tricks.sliding_window_view(v, n) if len(v) >= n else np.empty((0, n))


def _part(a, b) -> np.ndarray:
    """a / b, 0 where b is 0"""
    return np.divide(a, b, out=np.zeros(len(a)), where=b != 0)


def _wilder(v, n: int, start: int = 0) -> np.ndarray:
    """Wilder's average: the mean of the first n values from start on, then a step of 1/n"""
    v = np.asarray(v, float)
    if len(v) < start + n:
        return np.empty(0)
    return _follow(v[start:start + n].mean(), v[start + n:], 1 / n, 1 - 1 / n)


def _follow(a: float, v: np.ndarray, new: float, old: float) -> np.ndarray:
    """a, and after it each time old * the value before + new * the next of v"""
    if not len(v):
        return np.array([a])
    return np.r_[a, lfilter([new], [1.0, -old], v, zi=[old * a])[0]]


def _sums(v, n: int) -> np.ndarray:
    """Wilder's running sum: of the first n - 1 values, then less an n-th of itself and the next value more"""
    v, first = np.asarray(v, float), max(1, n - 1)
    if len(v) < first:
        return np.empty(0)
    return _follow(v[:first].sum(), v[first:], 1.0, 1 - 1 / n)


def _ema(v: np.ndarray, per: float) -> np.ndarray:
    v = np.asarray(v, float)
    if len(v) and np.isfinite(v).all():
        return _follow(v[0], v[1:], per, 1 - per)
    return pd.Series(v).ewm(alpha=per, adjust=False).mean().to_numpy()


# --- tulipy
def sma(real, period):
    return _win(real, period).mean(axis=1)


def ema(real, period):
    return _ema(np.asarray(real, float), 2.0 / (period + 1))


def rsi(real, period):
    d = np.diff(np.asarray(real, float))
    up, down = _wilder(np.maximum(d, 0), period), _wilder(np.maximum(-d, 0), period)
    return 100.0 * _part(up, up + down)


def macd(real, short_period, long_period, signal_period):
    v = np.asarray(real, float)
    a, b = (0.15, 0.075) if (short_period, long_period) == (12, 26) else (2.0 / (short_period + 1), 2.0 / (long_period + 1))
    line = (_ema(v, a) - _ema(v, b))[long_period - 1:]
    signal = _ema(line, 2.0 / (signal_period + 1))
    return line, signal, line - signal


def bbands(real, period, stddev):
    w = _win(real, period)
    m, d = w.mean(axis=1), w.std(axis=1) * stddev
    return m - d, m, m + d


def stoch(high, low, close, pct_k_period, pct_k_slowing_period, pct_d_period):
    top, bottom = _win(high, pct_k_period).max(axis=1), _win(low, pct_k_period).min(axis=1)
    k = sma(100.0 * _part(np.asarray(close, float)[pct_k_period - 1:] - bottom, top - bottom), pct_k_slowing_period)
    return k[pct_d_period - 1:], sma(k, pct_d_period)


def willr(high, low, close, period):
    top, bottom = _win(high, period).max(axis=1), _win(low, period).min(axis=1)
    return -100.0 * _part(top - np.asarray(close, float)[period - 1:], top - bottom)


def cci(high, low, close, period):
    """starts at 2 * (period - 1)"""
    w = _win((np.asarray(high, float) + np.asarray(low, float) + np.asarray(close, float)) / 3.0, period)[period - 1:]
    m = w.mean(axis=1)
    return _part(w[:, -1] - m, 0.015 * np.abs(w - m[:, None]).mean(axis=1))


def tr(high, low, close):
    h, lo, c = np.asarray(high, float), np.asarray(low, float), np.asarray(close, float)
    return np.r_[h[:1] - lo[:1], np.maximum(h[1:], c[:-1]) - np.minimum(lo[1:], c[:-1])]


def atr(high, low, close, period):
    return _wilder(tr(high, low, close), period)


def di(high, low, close, period):
    """starts at period - 1"""
    h, lo = np.diff(np.asarray(high, float)), -np.diff(np.asarray(low, float))
    up, down, rng = (_sums(x, period) for x in (np.where((h > lo) & (h > 0), h, 0.0), np.where((lo > h) & (lo > 0), lo, 0.0), tr(high, low, close)[1:]))
    return 100.0 * _part(up, rng), 100.0 * _part(down, rng)


def dx(high, low, close, period):
    up, down = di(high, low, close, period)
    return 100.0 * _part(np.abs(up - down), up + down)


def adx(high, low, close, period):
    return _wilder(dx(high, low, close, period), period)


def crossover(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return ((a[1:] > b[1:]) & (a[:-1] <= b[:-1])).astype(float)


def crossany(a, b):
    return np.maximum(crossover(a, b), crossover(b, a))


def roc(real, period):
    v = np.asarray(real, float)
    return v[period:] / v[:-period] - 1.0


def mom(real, period):
    v = np.asarray(real, float)
    return v[period:] - v[:-period]


def stddev(real, period):
    return _win(real, period).std(axis=1)


def wma(real, period):
    return _win(real, period) @ (np.arange(1, period + 1) / (period * (period + 1) / 2.0))


def vwma(real, volume, period):
    return _part(_win(np.asarray(real, float) * np.asarray(volume, float), period).sum(axis=1), _win(volume, period).sum(axis=1))


def linreg(real, period):
    """the end of the straight line through the last bars"""
    x = np.arange(period) - (period - 1) / 2.0
    w = _win(real, period)
    return w.mean(axis=1) + (w @ x) / ((x @ x) or 1.0) * x[-1]


def kama(real, period):
    """Kaufman's average between those of 2 and 30 bars, from the period's last bar on"""
    v = np.asarray(real, float)
    way = _part(np.abs(v[period:] - v[:-period]), _win(np.abs(np.diff(v)), period).sum(axis=1)) if len(v) > period else np.empty(0)
    k = v[period - 1] if len(v) >= period else np.nan
    out = [k] if len(v) >= period else []
    for x, s in zip(v[period:].tolist(), ((way * (2 / 3 - 2 / 31) + 2 / 31) ** 2).tolist()):
        k += s * (x - k)
        out.append(k)
    return np.array(out)


def stochrsi(real, period):
    w = _win(rsi(real, period), period)
    low = w.min(axis=1)
    return _part(w[:, -1] - low, w.max(axis=1) - low)


def dpo(real, period):
    """the price half a period back less the average of the period"""
    v = np.asarray(real, float)
    m, back = sma(v, period), period // 2 + 1
    at = np.arange(period - 1, len(v)) - back
    return np.where(at >= 0, v[np.maximum(at, 0)], np.nan) - m


def kvo(high, low, close, volume, short_period, long_period):
    """Klinger's volume force, its two averages apart; starts at the second bar"""
    h, lo, v = np.asarray(high, float), np.asarray(low, float), np.asarray(volume, float)
    typical, spread = (h + lo + np.asarray(close, float)).tolist(), (h - lo).tolist()
    trend, total, force = -1, 0.0, []
    for i in range(1, len(typical)):
        now = 1 if typical[i] > typical[i - 1] else 0 if typical[i] < typical[i - 1] else trend
        if now != trend:
            trend, total = now, spread[i - 1]
        total += spread[i]
        force.append(v[i] * abs(spread[i] / total * 2 - 1) * 100 * (1 if trend == 1 else -1) if total else 0.0)
    return _ema(np.array(force), 2.0 / (short_period + 1)) - _ema(np.array(force), 2.0 / (long_period + 1)) if force else np.empty(0)


# --- pyindicators
class _Cols:
    """a polars frame's columns as pandas series, each made when it is asked for"""

    def __init__(self, data):
        self.data = data

    def __getitem__(self, name):
        return pd.Series(self.data[name].to_numpy())


def _columns(fn):
    """fn works on a pandas frame and gives its new columns; the caller gets the kind of frame it came with"""
    def call(data, *args, **kwargs):
        polars = not isinstance(data, pd.DataFrame) and hasattr(data, "with_columns")
        new = {k: v.to_numpy() if isinstance(v, pd.Series) else v for k, v in fn(_Cols(data) if polars else data, *args, **kwargs).items()}
        if not polars:
            return data.assign(**new)
        import polars as pl
        return data.with_columns(*(pl.Series(k, v) for k, v in new.items()))
    call.__name__, call.__doc__ = fn.__name__, fn.__doc__
    return call


def _range(f, high="High", low="Low", close="Close"):
    c = f[close].shift()
    return pd.concat([f[high] - f[low], (f[high] - c).abs(), (f[low] - c).abs()], axis=1).max(axis=1)


def pi_sma(data, source_column="Close", period=20, result_column=None):
    return {result_column or f"sma_{period}": data[source_column].rolling(period).mean()}


def pi_ema(data, source_column="Close", period=20, result_column=None):
    return {result_column or f"ema_{period}": data[source_column].ewm(span=period, adjust=False).mean()}


def pi_wma(data, source_column="Close", period=20, result_column=None):
    w = np.arange(1, period + 1) / (period * (period + 1) / 2.0)
    return {result_column or f"wma_{period}": data[source_column].rolling(period).apply(lambda v: float(v @ w), raw=True)}


def pi_rsi(data, source_column="Close", period=14, result_column=None):
    """plain averages of gains and losses; wilders_rsi smooths them"""
    d = data[source_column].diff()
    up, down = d.clip(lower=0).rolling(period).mean(), -d.clip(upper=0).rolling(period).mean()
    return {result_column or f"rsi_{period}": 100.0 - 100.0 / (1.0 + up / down)}


def pi_wilders_rsi(data, source_column="Close", period=14, result_column=None):
    d = data[source_column].diff()
    up, down = d.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean(), -d.clip(upper=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    return {result_column or f"rsi_{period}": 100.0 - 100.0 / (1.0 + up / down)}


def pi_macd(data, source_column="Close", short_period=12, long_period=26, signal_period=9, macd_column="macd", signal_column="macd_signal", histogram_column="macd_histogram"):
    line = data[source_column].ewm(span=short_period, adjust=False).mean() - data[source_column].ewm(span=long_period, adjust=False).mean()
    signal = line.ewm(span=signal_period, adjust=False).mean()
    return {macd_column: line, signal_column: signal, histogram_column: line - signal}


def pi_bollinger_bands(data, source_column="Close", period=20, std_dev=2, middle_band_column_result_column="bollinger_middle", upper_band_column_result_column="bollinger_upper", lower_band_column_result_column="bollinger_lower"):
    m, d = data[source_column].rolling(period).mean(), data[source_column].rolling(period).std(ddof=0) * std_dev
    return {middle_band_column_result_column: m, upper_band_column_result_column: m + d, lower_band_column_result_column: m - d}


def pi_atr(data, period=14, result_column=None):
    return {result_column or f"ATR_{period}": _range(data).ewm(alpha=1 / period, adjust=False).mean()}


def pi_stochastic_oscillator(data, high_column="High", low_column="Low", close_column="Close", k_period=14, k_slowing=3, d_period=3, result_column=None):
    top, bottom, name = data[high_column].rolling(k_period).max(), data[low_column].rolling(k_period).min(), f"{result_column}_" if result_column else ""
    k = (100.0 * (data[close_column] - bottom) / (top - bottom)).rolling(k_slowing).mean()
    return {f"{name}%K": k, f"{name}%D": k.rolling(d_period).mean()}


def pi_williams_r(data, period=14, result_column=None, high_column="High", low_column="Low", close_column="Close"):
    top, bottom = data[high_column].rolling(period).max(), data[low_column].rolling(period).min()
    return {result_column or f"williams_r_{period}": -100.0 * (top - data[close_column]) / (top - bottom)}


def pi_cci(data, period=20, result_column=None, high_column="High", low_column="Low", close_column="Close"):
    t = (data[high_column] + data[low_column] + data[close_column]) / 3.0
    return {result_column or f"cci_{period}": (t - t.rolling(period).mean()) / (0.015 * t.rolling(period).apply(lambda v: np.abs(v - v.mean()).mean(), raw=True))}


def pi_roc(data, source_column="Close", period=12, result_column=None):
    return {result_column or f"roc_{period}": 100.0 * (data[source_column] / data[source_column].shift(period) - 1.0)}


def pi_supertrend(data, atr_length=10, factor=3.0, supertrend_column="supertrend", trend_column="supertrend_trend", signal_column="supertrend_signal", upper_column="supertrend_upper", lower_column="supertrend_lower"):
    """trend 1 above the lower band and 0 below the upper one; signal 1 / -1 on the bar the trend turns"""
    mid, a = (data["High"] + data["Low"]).to_numpy(float) / 2.0, _range(data).ewm(alpha=1 / atr_length, adjust=False).mean().to_numpy() * factor
    c, top, low = data["Close"].to_numpy(float), mid + a, mid - a
    trend, line = np.ones(len(c), int), np.array(low)
    for i in range(1, len(c)):
        low[i] = max(low[i], low[i - 1]) if c[i - 1] > low[i - 1] else low[i]
        top[i] = min(top[i], top[i - 1]) if c[i - 1] < top[i - 1] else top[i]
        trend[i] = 1 if c[i] > top[i - 1] else 0 if c[i] < low[i - 1] else trend[i - 1]
        line[i] = low[i] if trend[i] else top[i]
    return {supertrend_column: line, trend_column: trend, signal_column: np.r_[0, np.diff(trend)] if len(c) else trend, upper_column: top, lower_column: low}


def _cross(up):
    def fn(data, first_column, second_column, result_column=None, data_points=None, strict=True):
        a, b = data[first_column], data[second_column]
        if not up:
            a, b = b, a
        before = a.shift() < b.shift() if strict else a.shift() <= b.shift()
        now = (before | (a.shift() == b.shift())) & (a > b)
        return {result_column or ("crossover" if up else "crossunder"): now.astype(int)}
    fn.__name__ = "crossover" if up else "crossunder"
    return fn


def _side(up):
    """is the first column above (below) the second on each of the last bars"""
    def fn(data, first_column, second_column, number_of_data_points=1, **more):
        a, b = (np.asarray(data[k], float)[-number_of_data_points:] for k in (first_column, second_column))
        return bool((a > b if up else a < b).all())
    return fn


def _crossed(up):
    def fn(data, first_column=None, second_column=None, crossover_column=None, number_of_data_points=1, strict=True):
        if not crossover_column:        # the last bars and the one before them tell it
            data = {k: pd.Series(np.asarray(data[k], float)[-number_of_data_points - 1:]) for k in (first_column, second_column)}
        v = data[crossover_column] if crossover_column else next(iter(_cross(up)(data, first_column, second_column).values()))
        return bool(np.asarray(v)[-number_of_data_points:].any())
    return fn


def _named(fn):
    """an option written with a name of the caller's own is the next one still open: stoch(high, low, close, k_period=14, k_slow_period=1, d_period=3)"""
    wanted = list(inspect.signature(fn).parameters)

    def call(*args, **kwargs):
        left = [n for n in wanted[len(args):] if n not in kwargs]
        return fn(*args, **{k if k in wanted or not left else left.pop(0): v for k, v in kwargs.items()})
    call.__name__, call.__doc__ = fn.__name__, fn.__doc__
    return call


class Renko:
    """bricks of a table with the columns date, open, high, low, close: one for every brick_size the close went on, two for a turn"""
    PERIOD_CLOSE, PRICE_MOVEMENT = 1, 2
    TREND_CHANGE_CLOSE = 2

    def __init__(self, df):
        missing = [c for c in ("open", "high", "low", "close") if c not in df.columns]
        if missing:
            raise ValueError(f"DataFrame should have OHLC {missing}")
        self.df, self.brick_size, self.chart_type = df, 1, self.PERIOD_CLOSE

    def get_ohlc_data(self):
        size = float(self.brick_size)
        if not size > 0:
            raise ValueError("brick_size must be above 0")
        close = self.df["close"].to_numpy(float)
        dates = self.df["date"].to_numpy() if "date" in self.df.columns else self.df.index.to_numpy()
        rows, level, up = [], None, None
        for date, c in zip(dates, close):
            if not np.isfinite(c):
                continue
            if level is None:
                level = np.floor(c / size) * size
                continue
            for way in (1, -1):
                turn = up is not None and up != (way > 0)
                count = int(np.floor(way * (c - level) / size + 1e-9)) - turn
                if count < 1:
                    continue
                level += way * size * turn
                for _ in range(count):
                    a, level = level, level + way * size
                    rows.append((date, a, max(a, level), min(a, level), level, way > 0))
                up = way > 0
                break
        return pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "uptrend"])

    get_bricks = get_ohlc_data


# ---- pyti: one module a function, lists or arrays in, an array as long out
def _pyti() -> dict:
    def rolled(f):
        def run(data, period, *a, **k):
            x = np.asarray(data, float)
            if period > len(x):
                raise Exception("Error: data_len < period")
            return np.r_[np.full(period - 1, np.nan), f(np.lib.stride_tricks.sliding_window_view(x, period), *a, **k)]
        return run

    def exponential(data, period):
        w = (1 - 2 / (period + 1)) ** np.arange(period)[::-1]
        return rolled(lambda v: v @ w / w.sum())(data, int(period))

    def smoothed(data, period):
        return pd.Series(np.asarray(data, float)).ewm(alpha=1 / period).mean().to_numpy()

    def strength(data, period):
        x = np.asarray(data, float)
        move = np.diff(x, prepend=np.nan)
        up, down = (pd.Series(np.where(move * s > 0, abs(move), 0.0)) for s in (1, -1))
        a, b = (np.r_[np.full(period, np.nan), [s[1:period + 1].mean()], s[period + 1:]] for s in (up, down))
        for s in (a, b):
            for i in range(period + 1, len(s)):
                s[i] = (s[i - 1] * (period - 1) + s[i]) / period
        with np.errstate(divide="ignore", invalid="ignore"):
            return 100.0 - 100.0 / (1.0 + a / b)

    mean, dev = rolled(lambda v: v.mean(axis=1)), rolled(lambda v: v.std(axis=1))
    k = rolled(lambda v: 100.0 * (v[:, -1] - v.min(axis=1)) / np.where(v.max(axis=1) > v.min(axis=1), v.max(axis=1) - v.min(axis=1), np.nan))
    upper = lambda data, period, std_mult=2.0: mean(data, period) + std_mult * dev(data, period)
    lower = lambda data, period, std=2.0: mean(data, period) - std * dev(data, period)
    bands = {"upper_bollinger_band": upper, "middle_bollinger_band": lambda data, period, std=2.0: mean(data, period), "lower_bollinger_band": lower,
             "bandwidth": lambda data, period, std=2.0: 100.0 * (upper(data, period, std) - lower(data, period, std)) / mean(data, period), "bb_range": lambda data, period, std=2.0: upper(data, period, std) - lower(data, period, std),
             "percent_bandwidth": lambda data, period, std=2.0: 100.0 * (np.asarray(data, float) - lower(data, period, std)) / (upper(data, period, std) - lower(data, period, std))}
    return {"simple_moving_average": {"simple_moving_average": mean}, "exponential_moving_average": {"exponential_moving_average": exponential}, "smoothed_moving_average": {"smoothed_moving_average": smoothed},
            "weighted_moving_average": {"weighted_moving_average": rolled(lambda v: v @ np.arange(1.0, v.shape[1] + 1) / (v.shape[1] * (v.shape[1] + 1) / 2))}, "relative_strength_index": {"relative_strength_index": strength},
            "stochastic": {"percent_k": k, "percent_d": lambda data, period: mean(k(data, period), 3)}, "bollinger_bands": bands, "standard_deviation": {"standard_deviation": dev},
            "williams_percent_r": {"williams_percent_r": lambda data, period=14: k(data, period) - 100.0}, "momentum": {"momentum": lambda data, period: np.asarray(data, float) - np.r_[np.full(period, np.nan), np.asarray(data, float)[:-period]]},
            "moving_average_convergence_divergence": {"moving_average_convergence_divergence": lambda data, short_period, long_period: exponential(data, short_period) - exponential(data, long_period)}}


def install():
    tulip, frames, bricks = types.ModuleType("tulipy"), types.ModuleType("pyindicators"), types.ModuleType("stocktrends")
    tulip.__dict__.update({k: _named(v) for k, v in globals().items() if callable(v) and getattr(v, "__module__", "") == __name__ and k != "Renko" and not k.startswith(("_", "pi_")) and k != "install"})
    tulip.InvalidOptionError = ValueError
    tulip.lib = types.SimpleNamespace(InvalidOptionError=ValueError)
    frames.__dict__.update({k[3:]: _columns(v) for k, v in globals().items() if k.startswith("pi_")})
    frames.__dict__.update(crossover=_columns(_cross(True)), crossunder=_columns(_cross(False)), is_crossover=_crossed(True), is_crossunder=_crossed(False), is_above=_side(True), is_below=_side(False))
    bricks.Renko = Renko
    whole = types.ModuleType("pyti")
    whole.__path__ = []
    for name, given in _pyti().items():
        m = types.ModuleType("pyti." + name)
        m.__dict__.update(given)
        setattr(whole, name, m)
        sys.modules[m.__name__] = m
    for m in (tulip, frames, bricks, whole):
        m.__file__ = "quantrolean_shims"
        sys.modules[m.__name__] = m
