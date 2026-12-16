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
"""The analyzer base: it sees every bar, order, trade and cash/value change of its strategy and keeps its results
in self.rets (get_analysis())."""
from __future__ import annotations

import calendar
import collections
import datetime
import pprint as _pprint

from ._core import _Ctx, MetaBase
from .dataseries import TimeFrame


class Analyzer(MetaBase):
    csv = True

    def _ql_pre_init(self, args, kwargs):
        strat = _Ctx.strategy
        self.strategy = self._owner = strat
        self._parent = None
        self._children = []
        self.datas = list(strat.datas) if strat is not None else []
        self.data = self.datas[0] if self.datas else None
        for i, d in enumerate(self.datas):
            setattr(self, f"data{i}", d)
        self.dnames = {getattr(d, "_name", ""): d for d in self.datas}
        self.create_analysis()
        return args, kwargs

    def __init__(self, *args, **kwargs):
        pass

    def __len__(self):
        return len(self.strategy)

    def _register(self, child):
        self._children.append(child)

    # -- driven by the strategy
    def _start(self):
        for c in self._children:
            c._start()
        self.start()

    def _stop(self):
        for c in self._children:
            c._stop()
        self.stop()

    def _prenext(self):
        for c in self._children:
            c._prenext()
        self.prenext()

    def _nextstart(self):
        for c in self._children:
            c._nextstart()
        self.nextstart()

    def _next(self):
        for c in self._children:
            c._next()
        self.next()

    def _notify_order(self, order):
        for c in self._children:
            c._notify_order(order)
        self.notify_order(order)

    def _notify_trade(self, trade):
        for c in self._children:
            c._notify_trade(trade)
        self.notify_trade(trade)

    def _notify_cashvalue(self, cash, value):
        for c in self._children:
            c._notify_cashvalue(cash, value)
        self.notify_cashvalue(cash, value)

    def _notify_fund(self, cash, value, fundvalue, shares):
        for c in self._children:
            c._notify_fund(cash, value, fundvalue, shares)
        self.notify_fund(cash, value, fundvalue, shares)

    # -- what a subclass overrides
    def start(self):
        pass

    def stop(self):
        pass

    def prenext(self):
        self.next()

    def nextstart(self):
        self.next()

    def next(self):
        pass

    def notify_order(self, order):
        pass

    def notify_trade(self, trade):
        pass

    def notify_cashvalue(self, cash, value):
        pass

    def notify_fund(self, cash, value, fundvalue, shares):
        pass

    def create_analysis(self):
        self.rets = collections.OrderedDict()

    def get_analysis(self):
        return self.rets

    def print(self, *args, **kwargs):
        print(f"{type(self).__name__}:")
        for k, v in self.get_analysis().items():
            print(f"  - {k}: {v}")

    def pprint(self, *args, **kwargs):
        _pprint.pprint(self.get_analysis(), *args, **kwargs)


class MetaAnalyzer(type(Analyzer)):
    pass


class MetaTimeFrameAnalyzerBase(type(Analyzer)):
    pass


class TimeFrameAnalyzerBase(Analyzer):
    """An analyzer that works in periods of a timeframe (default: the first data's). Each period is named by its
    last instant at the timeframe's own resolution: the day / the ISO week's Sunday / the month's or year's last day,
    each at midnight; for sub-day timeframes the last unit (minute, second ...) before the next compression
    boundary, counted from midnight. `on_dt_over` runs when a bar opens a new period; `dtkey` is that period's name
    and `dtkey1` the previous one's."""
    params = (("timeframe", None), ("compression", None), ("_doprenext", True))

    _SUBDAY_UNIT_US = {TimeFrame.Minutes: 60_000_000, TimeFrame.Seconds: 1_000_000}

    def _start(self):
        self.timeframe = self.p.timeframe or getattr(self.data, "_timeframe", TimeFrame.Days)
        self.compression = self.p.compression or getattr(self.data, "_compression", 1)
        self.dtcmp, self.dtkey = self._get_dt_cmpkey(datetime.datetime.min)
        self.dtcmp1 = self.dtkey1 = None
        super()._start()

    def _prenext(self):
        for c in self._children:
            c._prenext()
        if self._dt_over():
            self.on_dt_over()
        if self.p._doprenext:
            self.prenext()

    def _nextstart(self):
        for c in self._children:
            c._nextstart()
        if self._dt_over() or not self.p._doprenext:
            self.on_dt_over()
        self.nextstart()

    def _next(self):
        for c in self._children:
            c._next()
        if self._dt_over():
            self.on_dt_over()
        self.next()

    def on_dt_over(self):
        pass

    def _dt_over(self):
        """True when the current bar belongs to a later period than the last one seen (then the keys move on)"""
        if self.timeframe == TimeFrame.NoTimeFrame:
            order, key = float("inf"), datetime.datetime.max
        else:
            order, key = self._get_dt_cmpkey(self.strategy.datetime.datetime())
        if self.dtcmp is not None and not order > self.dtcmp:
            return False
        self.dtcmp1, self.dtkey1 = self.dtcmp, self.dtkey
        self.dtcmp, self.dtkey = order, key
        return True

    def _get_dt_cmpkey(self, dt):
        """(ordering value, name) of the period that contains dt"""
        tf = self.timeframe
        if tf == TimeFrame.NoTimeFrame:
            return None, None
        midnight = datetime.datetime(dt.year, dt.month, dt.day)
        if tf == TimeFrame.Years:
            last = datetime.date(dt.year, 12, 31)          # years are named by a date, the others by a datetime
        elif tf == TimeFrame.Months:
            last = datetime.datetime(dt.year, dt.month, calendar.monthrange(dt.year, dt.month)[1])
        elif tf == TimeFrame.Weeks:
            days_to_sunday = 6 - midnight.weekday()
            last = midnight + datetime.timedelta(days=days_to_sunday) if days_to_sunday <= (
                datetime.datetime.max - midnight).days else midnight
        elif tf == TimeFrame.Days:
            last = midnight
        else:
            return self._get_subday_cmpkey(dt)
        return last, last

    def _get_subday_cmpkey(self, dt):
        unit_us = self._SUBDAY_UNIT_US.get(self.timeframe, 1)
        span_us = unit_us * max(int(self.compression or 1), 1)
        midnight = datetime.datetime(dt.year, dt.month, dt.day)
        since_us = ((dt - midnight) // datetime.timedelta(microseconds=1))
        period_end_us = (since_us // span_us + 1) * span_us - unit_us
        last = midnight + datetime.timedelta(microseconds=period_end_us)
        return last, last
