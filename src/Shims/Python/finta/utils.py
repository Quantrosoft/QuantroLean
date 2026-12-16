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
"""finta.utils: tick list to frame, OHLCV resampling and simple trend flags."""
import pandas as pd

_OHLCV = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}


def to_dataframe(ticks: list) -> pd.DataFrame:
    """list of dicts with a `time` in epoch seconds -> frame indexed by that time"""
    df = pd.DataFrame(ticks)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.set_index("time")


def resample(df: pd.DataFrame, interval: str) -> pd.DataFrame:
    return df.resample(interval).agg(_OHLCV)


def resample_calendar(df: pd.DataFrame, offset: str) -> pd.DataFrame:
    return df.resample(offset).agg(_OHLCV)


def trending_up(df: pd.Series, period: int) -> pd.Series:
    return pd.Series(df.diff(period) > 0, name=f"trending_up {period}")


def trending_down(df: pd.Series, period: int) -> pd.Series:
    return pd.Series(df.diff(period) < 0, name=f"trending_down {period}")
