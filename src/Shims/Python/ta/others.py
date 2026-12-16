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
"""Return series of the `ta` shim (ta.others), in percent like the library."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ta.utils import IndicatorMixin


class DailyReturnIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, fillna: bool = False):
        self._close, self._fillna = close, fillna
        self._run()

    def _run(self):
        self._dr = self._close / self._close.shift(1) - 1
        self._dr *= 100

    def daily_return(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._dr, value=0), name="d_ret")


class DailyLogReturnIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, fillna: bool = False):
        self._close, self._fillna = close, fillna
        self._run()

    def _run(self):
        self._dr = pd.Series(np.log(self._close)).diff()
        self._dr *= 100

    def daily_log_return(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._dr, value=0), name="d_logret")


class CumulativeReturnIndicator(IndicatorMixin):
    def __init__(self, close: pd.Series, fillna: bool = False):
        self._close, self._fillna = close, fillna
        self._run()

    def _run(self):
        self._cr = self._close / self._close.iloc[0] - 1
        self._cr *= 100

    def cumulative_return(self) -> pd.Series:
        return pd.Series(self._check_fillna(self._cr, value=-1), name="cum_ret")


def daily_return(close, fillna=False):
    return DailyReturnIndicator(close=close, fillna=fillna).daily_return()


def daily_log_return(close, fillna=False):
    return DailyLogReturnIndicator(close=close, fillna=fillna).daily_log_return()


def cumulative_return(close, fillna=False):
    return CumulativeReturnIndicator(close=close, fillna=fillna).cumulative_return()
