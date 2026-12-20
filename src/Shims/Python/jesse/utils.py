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
"""jesse.utils: sizing, crossing and series helpers for strategies (`from jesse import utils`).

sum_floats / subtract_floats add through decimal strings (float(Decimal(str(a)) +- Decimal(str(b)))), which is what
jesse-rust's versions return (probes/jesse)."""
import math
from decimal import Decimal
from typing import Optional, Union

import numpy as np

import jesse.helpers as jh
from jesse.constants import TIMEFRAME_TO_ONE_MINUTES
from jesse.enums import timeframes

_ANCHOR = {
    timeframes.MINUTE_1: timeframes.MINUTE_5, timeframes.MINUTE_3: timeframes.MINUTE_15,
    timeframes.MINUTE_5: timeframes.MINUTE_30, timeframes.MINUTE_15: timeframes.HOUR_2,
    timeframes.MINUTE_30: timeframes.HOUR_3, timeframes.MINUTE_45: timeframes.HOUR_3,
    timeframes.HOUR_1: timeframes.HOUR_4, timeframes.HOUR_2: timeframes.HOUR_6, timeframes.HOUR_3: timeframes.DAY_1,
    timeframes.HOUR_4: timeframes.DAY_1, timeframes.HOUR_6: timeframes.DAY_1, timeframes.HOUR_8: timeframes.DAY_1,
    timeframes.HOUR_12: timeframes.DAY_1,
}


def anchor_timeframe(timeframe: str) -> str:
    return _ANCHOR[timeframe]


def crossed(series1: np.ndarray, series2: Union[float, int, np.ndarray], direction: str = None,
            sequential: bool = False) -> bool:
    if sequential:
        s1_prev = jh.np_shift(series1, 1, np.nan)
        s2_prev = jh.np_shift(series2, 1, np.nan) if type(series2) is np.ndarray else series2
        if direction is None or direction == "above":
            above = np.logical_and(series1 > series2, s1_prev <= s2_prev)
        if direction is None or direction == "below":
            below = np.logical_and(series1 < series2, s1_prev >= s2_prev)
        if direction is None:
            return np.logical_or(above, below)
    else:
        if type(series2) is not np.ndarray:
            series2 = np.array([series2, series2])
        if direction is None or direction == "above":
            above = series1[-2] <= series2[-2] and series1[-1] > series2[-1]
        if direction is None or direction == "below":
            below = series1[-2] >= series2[-2] and series1[-1] < series2[-1]
        if direction is None:
            return above or below
    return above if direction == "above" else below


def estimate_risk(entry_price: float, stop_price: float) -> float:
    if math.isnan(entry_price) or math.isnan(stop_price):
        raise TypeError()
    return abs(entry_price - stop_price)


def limit_stop_loss(entry_price: float, stop_price: float, trade_type: str, max_allowed_risk_percentage: int) -> float:
    risk = min(abs(entry_price - stop_price), entry_price * (max_allowed_risk_percentage / 100))
    return (entry_price - risk) if trade_type == 'long' else (entry_price + risk)


def numpy_candles_to_dataframe(candles: np.ndarray, name_date: str = "date", name_open: str = "open",
                               name_high: str = "high", name_low: str = "low", name_close: str = "close",
                               name_volume: str = "volume"):
    import pandas as pd
    columns = [name_date, name_open, name_close, name_high, name_low, name_volume]
    df = pd.DataFrame(data=candles, index=pd.to_datetime(candles[:, 0], unit="ms"), columns=columns)
    df[name_date] = pd.to_datetime(df.index, unit="ms")
    return df


def qty_to_size(qty: float, price: float) -> float:
    if math.isnan(qty) or math.isnan(price):
        raise TypeError()
    return qty * price


def risk_to_qty(capital: float, risk_per_capital: float, entry_price: float, stop_loss_price: float, precision: int = 8,
                fee_rate: float = 0) -> float:
    risk_per_qty = abs(entry_price - stop_loss_price)
    if risk_per_qty == 0:
        raise ValueError('risk cannot be zero')
    qty = (capital * risk_per_capital / 100) / (risk_per_qty + fee_rate * (entry_price + stop_loss_price))
    if qty * entry_price > capital:
        return size_to_qty(capital, entry_price, precision=precision, fee_rate=fee_rate)
    return jh.floor_with_precision(qty, precision)


def risk_to_size(capital_size: float, risk_percentage: float, risk_per_qty: float, entry_price: float) -> float:
    if risk_per_qty == 0:
        raise ValueError('risk cannot be zero')
    risk_percentage /= 100
    return min(((risk_percentage * capital_size) / risk_per_qty) * entry_price, capital_size)


def size_to_qty(position_size: float, entry_price: float, precision: int = 3, fee_rate: float = 0) -> float:
    if entry_price is None:
        raise TypeError("entry_price is None")
    if math.isnan(position_size) or math.isnan(entry_price):
        raise TypeError(f"position_size: {position_size}, entry_price: {entry_price}")
    if fee_rate != 0:
        position_size *= 1 - fee_rate * 3
    return jh.floor_with_precision(position_size / entry_price, precision)


def subtract_floats(float1: float, float2: float) -> float:
    return float(Decimal(str(float1)) - Decimal(str(float2)))


def sum_floats(float1: float, float2: float) -> float:
    return float(Decimal(str(float1)) + Decimal(str(float2)))


def strictly_increasing(series: np.ndarray, lookback: int) -> bool:
    return np.all(np.diff(series[-lookback:]) > 0)


def strictly_decreasing(series: np.ndarray, lookback: int) -> bool:
    return np.all(np.diff(series[-lookback:]) < 0)


def streaks(series: np.ndarray, use_diff=True) -> np.ndarray:
    if use_diff:
        series = np.diff(series)
    pos = np.clip(series, 0, 1).astype(bool).cumsum()
    neg = np.clip(series, -1, 0).astype(bool).cumsum()
    streak = np.where(series >= 0, pos - np.maximum.accumulate(np.where(series <= 0, pos, 0)),
                      -neg + np.maximum.accumulate(np.where(series >= 0, neg, 0)))
    return np.concatenate((np.full((series.shape[0] - streak.shape[0]), np.nan), streak))


def signal_line(series: np.ndarray, period: int = 10, matype: int = 0) -> np.ndarray:
    from jesse.indicators.ma import ma
    return ma(series, period=period, matype=matype, sequential=True)


def kelly_criterion(win_rate: float, ratio_avg_win_loss: float) -> float:
    return win_rate - ((1 - win_rate) / ratio_avg_win_loss)


def prices_to_returns(price_series: np.ndarray) -> np.ndarray:
    return jh.same_length(price_series, np.diff(price_series) / price_series[:-1] * 100)


def z_score(series: np.ndarray) -> np.ndarray:
    return (series - np.mean(series)) / np.std(series)


def are_cointegrated(price_returns_1: np.ndarray, price_returns_2: np.ndarray, cutoff=0.05) -> bool:
    from statsmodels.tsa.stattools import coint
    return coint(price_returns_1, price_returns_2)[1] < cutoff


def dd(msg: str) -> None:
    print(msg)
    jh.terminate_app()


def combinations_without_repeat(a: np.ndarray, n: int = 2) -> np.ndarray:
    from itertools import permutations
    if n <= 1:
        raise ValueError("n must be >= 2")
    return np.array(list(permutations(a, n)))


def calculate_alpha_beta(returns1: np.ndarray, returns2: np.ndarray) -> tuple:
    import statsmodels.api as sm
    model = sm.OLS(returns1, sm.add_constant(returns2)).fit()
    return model.params[0], model.params[1]


def timeframe_to_one_minutes(timeframe: str) -> int:
    try:
        return TIMEFRAME_TO_ONE_MINUTES[timeframe]
    except KeyError:
        from jesse.exceptions import InvalidTimeframe
        names = [t for t in jh.class_iter(timeframes)]
        raise InvalidTimeframe(f'Timeframe "{timeframe}" is invalid. Supported timeframes are {", ".join(names)}.')


def filter_candles_by_hours(candles: np.ndarray, hours: Optional[dict]) -> np.ndarray:
    from jesse.services import trading_hours
    return trading_hours.filter_candles(candles, hours)


def is_in_trading_hours(timestamp: int, hours: Optional[dict]) -> bool:
    from jesse.services import trading_hours
    return trading_hours.is_in_trading_hours(timestamp, hours)
