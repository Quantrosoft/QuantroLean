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
"""Resampling helpers of `technical.util`.

resample_to_interval(df, interval)  candles of a larger interval (minutes or a timeframe string), labelled by their
                                    open time; incomplete trailing candles are kept as the bars exist
resampled_merge(original, resampled) joins the resampled candles back, prefixed `resample_<minutes>_`; a larger
                                    candle becomes visible on the last small candle inside it (its close), never
                                    earlier, and is carried forward (the whole frame is forward-filled when fill_na)
"""
from __future__ import annotations

import pandas as pd


def _minutes(interval) -> int:
    if isinstance(interval, (int, float)):
        return int(interval)
    from freqtrade.exchange import timeframe_to_minutes
    return timeframe_to_minutes(str(interval))


def compute_interval(dataframe: pd.DataFrame, exchange_interval=False) -> int:
    """the candle length of a frame in minutes (smallest gap between two dates)"""
    if exchange_interval:
        return _minutes(exchange_interval)
    d = pd.to_datetime(dataframe["date"])
    return int((d - d.shift()).min().total_seconds() // 60)


def resample_to_interval(dataframe: pd.DataFrame, interval) -> pd.DataFrame:
    minutes = _minutes(interval)
    df = dataframe.copy()
    df = df.set_index(pd.DatetimeIndex(df["date"]))
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    df = df.resample(f"{minutes}min", label="left", closed="left").agg(agg).dropna()
    df = df.rename_axis("date").reset_index()
    return df


def resampled_merge(original: pd.DataFrame, resampled: pd.DataFrame, fill_na=True) -> pd.DataFrame:
    original_int = compute_interval(original)
    resampled_int = compute_interval(resampled)
    if resampled_int < original_int:
        raise ValueError("resampled_merge needs a resampled frame of a larger interval than the original")
    res = resampled.copy()
    res["date_merge"] = (pd.to_datetime(res["date"]) + pd.to_timedelta(resampled_int, "m")
                         - pd.to_timedelta(original_int, "m"))
    prefix = f"resample_{resampled_int}_"
    res.columns = [prefix + str(c) for c in res.columns]
    out = pd.merge(original, res, how="left", left_on="date", right_on=prefix + "date_merge")
    out = out.drop(columns=[prefix + "date_merge"])
    if fill_na:
        out = out.ffill()
    return out


def ticker_history_to_dataframe(ticker) -> pd.DataFrame:
    """[[ms, open, high, low, close, volume], ...] -> candle frame"""
    df = pd.DataFrame(ticker, columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"], unit="ms", utc=True)
    return df


def heikinashi(bars):
    from technical.candles import heikinashi as _ha
    return _ha(bars)
