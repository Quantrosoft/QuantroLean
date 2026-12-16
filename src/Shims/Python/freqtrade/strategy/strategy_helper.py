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
"""merge_informative_pair and the stoploss helpers (freqtrade's documented formulas)."""
from __future__ import annotations

import pandas as pd

from freqtrade.exchange import timeframe_to_minutes


def merge_informative_pair(dataframe: pd.DataFrame, informative: pd.DataFrame, timeframe: str, timeframe_inf: str,
                           ffill: bool = True, append_timeframe: bool = True, date_column: str = "date",
                           suffix: str | None = None) -> pd.DataFrame:
    """Merge a slower timeframe into the strategy's frame without lookahead: an informative candle is joined to the
    first strategy candle that opens when it has closed (its date + its length - the strategy's candle length).
    Columns get `_<timeframe_inf>` (or `_<suffix>`) appended; with ffill the merged frame is forward-filled."""
    informative = informative.copy()
    minutes_inf = timeframe_to_minutes(timeframe_inf)
    minutes = timeframe_to_minutes(timeframe)
    if minutes == minutes_inf:
        informative["date_merge"] = informative[date_column]
    elif minutes < minutes_inf:
        informative["date_merge"] = (informative[date_column] + pd.to_timedelta(minutes_inf, "m")
                                     - pd.to_timedelta(minutes, "m"))
    else:
        raise ValueError("Tried to merge a faster timeframe to a slower timeframe."
                         "This would create new rows, and can throw off your regular indicators.")
    date_merge = "date_merge"
    if suffix and append_timeframe:
        raise ValueError("You can not specify `append_timeframe` as True and a `suffix`.")
    if append_timeframe:
        date_merge = f"date_merge_{timeframe_inf}"
        informative.columns = [f"{col}_{timeframe_inf}" for col in informative.columns]
    elif suffix:
        date_merge = f"date_merge_{suffix}"
        informative.columns = [f"{col}_{suffix}" for col in informative.columns]
    if ffill:
        dataframe = pd.merge_ordered(dataframe, informative, fill_method="ffill", left_on="date", right_on=date_merge,
                                     how="left")
    else:
        dataframe = pd.merge(dataframe, informative, left_on="date", right_on=date_merge, how="left")
    return dataframe.drop(date_merge, axis=1)


def stoploss_from_open(open_relative_stop: float, current_profit: float, is_short: bool = False,
                       leverage: float = 1.0) -> float:
    """the stoploss (relative to the current rate) that puts the stop at open x (1 + open_relative_stop);
    0 when that stop would be on the wrong side of the current rate"""
    _cp = current_profit / leverage
    _rs = open_relative_stop / leverage
    if _cp == -1 and not is_short:
        return 1.0
    if is_short:
        if _cp == 1:
            return 1.0
        stoploss = -1 + ((1 - _rs) / (1 - _cp))
    else:
        stoploss = 1 - ((1 + _rs) / (1 + _cp))
    return max(stoploss * leverage, 0.0)


def stoploss_from_absolute(stop_rate: float, current_rate: float, is_short: bool = False,
                           leverage: float = 1.0) -> float:
    """the stoploss (relative to the current rate) of an absolute stop price, between 0 and 1"""
    if current_rate == 0:
        return 1.0
    stoploss = 1 - (stop_rate / current_rate)
    if is_short:
        stoploss = -stoploss
    return max(min(stoploss, 1.0), 0.0) * leverage
