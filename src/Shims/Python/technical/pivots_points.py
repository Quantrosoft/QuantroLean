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
"""Rolling pivot points of `technical.pivots_points`: pivot = rolling mean of the typical price, first resistance /
support from the rolling mean high / low, further levels stacked on the previous pair."""
from __future__ import annotations

import pandas as pd


def pivots_points(dataframe: pd.DataFrame, timeperiod=30, levels=3) -> pd.DataFrame:
    low = dataframe["low"].rolling(timeperiod, min_periods=timeperiod).mean()
    high = dataframe["high"].rolling(timeperiod, min_periods=timeperiod).mean()
    typical = (dataframe["high"] + dataframe["low"] + dataframe["close"]) / 3
    data = {"pivot": typical.rolling(timeperiod, min_periods=timeperiod).mean()}
    data["r1"] = 2 * data["pivot"] - low
    data["s1"] = 2 * data["pivot"] - high
    for i in range(2, levels + 1):
        ps, pr = data[f"s{i - 1}"], data[f"r{i - 1}"]
        data[f"r{i}"] = (data["pivot"] - ps) + pr
        data[f"s{i}"] = data["pivot"] - (pr - ps)
    return pd.DataFrame(index=dataframe.index, data=data)
