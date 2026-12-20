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
"""zipline.assets.synthetic: asset metadata frames for tests and examples."""
from string import ascii_uppercase

import numpy as np
import pandas as pd


def make_rotating_equity_info(num_assets, first_start, frequency, periods_between_starts, asset_lifetime,
                              exchange="TEST"):
    return pd.DataFrame({"symbol": [chr(ord("A") + i) for i in range(num_assets)],
                         "start_date": pd.date_range(first_start, freq=(periods_between_starts * frequency),
                                                     periods=num_assets),
                         "end_date": pd.date_range(first_start + (asset_lifetime * frequency),
                                                   freq=(periods_between_starts * frequency), periods=num_assets),
                         "exchange": exchange}, index=range(num_assets))


def make_simple_equity_info(sids, start_date, end_date, symbols=None, names=None, exchange="TEST"):
    num_assets = len(sids)
    if symbols is None:
        symbols = list(ascii_uppercase[:num_assets])
    else:
        symbols = list(symbols)
    if names is None:
        names = [str(s) + " INC." for s in symbols]
    return pd.DataFrame({"symbol": symbols, "start_date": pd.to_datetime([start_date] * num_assets),
                         "end_date": pd.to_datetime([end_date] * num_assets), "asset_name": list(names),
                         "exchange": exchange}, index=sids, columns=("start_date", "end_date", "symbol", "exchange",
                                                                     "asset_name"))


def make_jagged_equity_info(num_assets, start_date, first_end, frequency, periods_between_ends, auto_close_delta):
    frame = pd.DataFrame({"symbol": [chr(ord("A") + i) for i in range(num_assets)], "start_date": start_date,
                          "end_date": pd.date_range(first_end, freq=(periods_between_ends * frequency),
                                                    periods=num_assets), "exchange": "TEST"},
                         index=range(num_assets))
    if auto_close_delta is not None:
        frame["auto_close_date"] = frame["end_date"] + auto_close_delta
    return frame


def make_future_info(first_sid, root_symbols, years, notice_date_func, expiration_date_func, start_date_func,
                     month_codes=None, multiplier=500):
    raise NotImplementedError("make_future_info")


__all__ = ["make_rotating_equity_info", "make_simple_equity_info", "make_jagged_equity_info", "make_future_info",
           "np"]
