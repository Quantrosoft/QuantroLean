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
"""Date and time helpers of pandas_ta.utils. The `*_to_date` filters and get_time read the wall clock, as in the
library (they are reporting helpers, not indicator inputs)."""
from __future__ import annotations

from datetime import datetime
from time import localtime, perf_counter

from pandas import DataFrame, Timestamp


def df_dates(df: DataFrame, dates=None) -> DataFrame:
    if dates is None:
        return None
    if not isinstance(dates, list):
        dates = [dates]
    return df[df.index.isin(dates)]


def df_month_to_date(df: DataFrame) -> DataFrame:
    keep = df.index >= Timestamp.now().strftime("%Y-%m-01")
    return df[keep] if any(keep) else df


def df_quarter_to_date(df: DataFrame) -> DataFrame:
    now = Timestamp.now()
    for m in (1, 4, 7, 10):
        if now.month <= m:
            keep = df.index >= datetime(now.year, m, 1).strftime("%Y-%m-01")
            if any(keep):
                return df[keep]
    return df[df.index >= now.strftime("%Y-%m-01")]


def df_year_to_date(df: DataFrame) -> DataFrame:
    keep = df.index >= Timestamp.now().strftime("%Y-01-01")
    return df[keep] if any(keep) else df


def final_time(stime: float) -> str:
    dt = perf_counter() - stime
    return f"{dt * 1000:2.4f} ms ({dt:2.4f} s)"


def get_time(exchange: str = "NYSE", full: bool = True, to_string: bool = False):
    from pandas_ta import EXCHANGE_TZ
    tz = EXCHANGE_TZ["NYSE"]
    if isinstance(exchange, str):
        exchange = exchange.upper()
        tz = EXCHANGE_TZ[exchange]
    today = Timestamp.now()
    date = f"{today.day_name()} {today.month_name()} {today.day}, {today.year}"
    t = today.timetuple()
    exchange_time = f"{(t.tm_hour + tz) % 24}:{t.tm_min:02d}:{t.tm_sec:02d}"
    if full:
        lt = localtime()
        local_ = f"Local: {lt.tm_hour}:{lt.tm_min:02d}:{lt.tm_sec:02d} {lt.tm_zone}"
        doy = f"Day {today.dayofyear}/365 ({100 * round(today.dayofyear / 365, 2):.2f}%)"
        s = f"{date}, {exchange}: {exchange_time}, {local_}, {doy}"
    else:
        s = f"{date}, {exchange}: {exchange_time}"
    if to_string:
        return s
    print(s)
    return None


def total_time(df: DataFrame, tf: str = "years") -> float:
    """time between the first and the last index stamp; 'years' counts 252 trading days per year"""
    from pandas_ta import RATE
    diff = df.index[-1] - df.index[0]
    frames = {"years": diff.days / RATE["TRADING_DAYS_PER_YEAR"], "months": diff.days / 30.417,
              "weeks": diff.days / 7, "days": diff.days, "hours": diff.days * 24,
              "minutes": diff.total_seconds() / 60, "seconds": diff.total_seconds()}
    return frames[tf] if isinstance(tf, str) and tf in frames else frames["years"]


def to_utc(df: DataFrame) -> DataFrame:
    if not df.empty:
        try:
            df.index = df.index.tz_localize("UTC")
        except TypeError:
            df.index = df.index.tz_convert("UTC")
    return df


mtd = df_month_to_date
qtd = df_quarter_to_date
ytd = df_year_to_date
