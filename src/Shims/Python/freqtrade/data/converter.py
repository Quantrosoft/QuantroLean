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
"""converters strategies call"""
from __future__ import annotations

import pandas as pd


def order_book_to_dataframe(bids: list, asks: list) -> pd.DataFrame:
    b = pd.DataFrame(bids, columns=["bids", "b_size"]) if bids else pd.DataFrame(columns=["bids", "b_size"])
    a = pd.DataFrame(asks, columns=["asks", "a_size"]) if asks else pd.DataFrame(columns=["asks", "a_size"])
    b["b_sum"] = b["b_size"].cumsum()
    a["a_sum"] = a["a_size"].cumsum()
    return pd.concat([b[["b_sum", "b_size", "bids"]], a[["asks", "a_size", "a_sum"]]], axis=1)


def ohlcv_to_dataframe(ohlcv: list, timeframe: str, pair: str, *, fill_missing: bool = True,
                       drop_incomplete: bool = True) -> pd.DataFrame:
    df = pd.DataFrame(ohlcv, columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"], unit="ms", utc=True)
    return df


def trim_dataframe(df: pd.DataFrame, timerange=None, *, df_date_col: str = "date", startup_candles: int = 0):
    return df.iloc[startup_candles:] if startup_candles else df


def clean_ohlcv_dataframe(data, timeframe, pair, *, fill_missing=True, drop_incomplete=True):
    return data
