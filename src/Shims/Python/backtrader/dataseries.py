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
"""Time frames and the price-series base classes."""
from __future__ import annotations

import datetime

from ._core import LineSeries


class TimeFrame:
    (Ticks, MicroSeconds, Seconds, Minutes, Days, Weeks, Months, Years, NoTimeFrame) = range(1, 10)
    Names = ["", "Ticks", "MicroSeconds", "Seconds", "Minutes", "Days", "Weeks", "Months", "Years", "NoTimeFrame"]
    names = Names

    @classmethod
    def getname(cls, tframe, compression=None):
        tname = cls.Names[tframe]
        if compression > 1 or tname == cls.Names[-1]:
            return tname
        return tname[:-1]

    @classmethod
    def TFrame(cls, name):
        return getattr(cls, name)

    @classmethod
    def TName(cls, tframe):
        return cls.Names[tframe]


class DataSeries(LineSeries):
    _name = ""
    _compression = 1
    _timeframe = TimeFrame.Days
    Close, Low, High, Open, Volume, OpenInterest, DateTime = range(7)
    LineOrder = [DateTime, Open, High, Low, Close, Volume, OpenInterest]

    def getwriterheaders(self):
        return [self._name, "len"] + list(self.lines.getlinealiases())

    def getwritervalues(self):
        return [self._name, len(self)] + [ln[0] for ln in self.lines]

    def getwriterinfo(self):
        return {"Name": self._name, "Timeframe": TimeFrame.TName(self._timeframe),
                "Compression": self._compression}


class OHLC(DataSeries):
    lines = ("close", "low", "high", "open", "volume", "openinterest")


class OHLCDateTime(OHLC):
    lines = ("datetime",)


class SimpleFilterWrapper:
    """a "simple" filter in the filter protocol: the wrapped callable (a class is instantiated with the data and
    the arguments) returns True for a bar to drop, the wrapper takes the bar out of the stream"""

    def __init__(self, data, *args, **kwargs):
        ffilter, args = (args[0], args[1:]) if args else (None, ())
        if isinstance(ffilter, type):
            ffilter, args, kwargs = ffilter(data, *args, **kwargs), (), {}
        self.ffilter, self.args, self.kwargs = ffilter, args, kwargs

    def __call__(self, data):
        if self.ffilter is not None and self.ffilter(data, *self.args, **self.kwargs):
            data.backwards()
            return True
        return False


class _Bar:
    pass


SESSION_TIME, SESSION_START, SESSION_END = range(3)
TIME_MAX = datetime.time(23, 59, 59, 999990)
