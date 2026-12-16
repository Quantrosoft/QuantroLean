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
"""Trading calendars (cerebro.addcalendar / data parameter calendar): which days trade and when a session opens and
closes. offdays are ISO weekdays (Monday 1 ... Sunday 7), holidays dates, earlydays (date, open, close) sessions with
their own times.

nextday(day) is the next trading day after day; last_weekday / last_monthday / last_yearday(day) are True when that
next trading day falls in another ISO week / month / year. schedule(when) is (open, close) of the session of when's
day while when is not past its close (the day's trading status is not checked), else the session of the next trading
day. QuantroLean does not let a calendar end resampled bars at the session close: resampled bars close with their
period (backtrader.feed), with or without a calendar."""
from __future__ import annotations

import datetime as _dt

from ._core import MetaParams
from .utils.py3 import with_metaclass

ONEDAY = _dt.timedelta(days=1)
(ISONODAY, ISOMONDAY, ISOTUESDAY, ISOWEDNESDAY, ISOTHURSDAY, ISOFRIDAY, ISOSATURDAY, ISOSUNDAY) = range(8)
ISOWEEKEND = [ISOSATURDAY, ISOSUNDAY]
(MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY) = range(7)
WEEKEND = [SATURDAY, SUNDAY]
UTC = _dt.timezone.utc


def _as_date(day):
    return day.date() if isinstance(day, _dt.datetime) else day


class TradingCalendarBase(with_metaclass(MetaParams, object)):
    def _nextday(self, day):
        """(next trading day, its ISO calendar)"""
        raise NotImplementedError

    def schedule(self, day, tz=None):
        raise NotImplementedError

    def nextday(self, day):
        return self._nextday(_as_date(day))[0]

    def nextday_week(self, day):
        self._nextday(_as_date(day))
        return None

    def last_weekday(self, day):
        day = _as_date(day)
        return self._nextday(day)[1][:2] != day.isocalendar()[:2]

    def last_monthday(self, day):
        day = _as_date(day)
        return self._nextday(day)[0].month != day.month

    def last_yearday(self, day):
        day = _as_date(day)
        return self._nextday(day)[0].year != day.year


class TradingCalendar(TradingCalendarBase):
    params = (
        ("open", _dt.time.min),
        ("close", _dt.time(23, 59, 59, 999990)),
        ("holidays", []),
        ("earlydays", []),
        ("offdays", ISOWEEKEND),
    )

    def __init__(self, *args, **kwargs):
        self._earlydays = {_as_date(e[0]): (e[1], e[2]) for e in self.p.earlydays}
        self._holidays = {_as_date(h) for h in self.p.holidays}

    def _trades(self, day):
        return day.isoweekday() not in self.p.offdays and day not in self._holidays

    def _nextday(self, day):
        day = day + ONEDAY
        while not self._trades(day):
            day += ONEDAY
        return day, day.isocalendar()

    def _session(self, day):
        opens, closes = self._earlydays.get(day, (self.p.open, self.p.close))
        return _dt.datetime.combine(day, opens), _dt.datetime.combine(day, closes)

    def schedule(self, day, tz=None):
        when = day if isinstance(day, _dt.datetime) else _dt.datetime.combine(day, _dt.time.min)
        opens, closes = self._session(when.date())
        if when <= closes:
            return opens, closes
        return self._session(self._nextday(when.date())[0])


class PandasMarketCalendar(TradingCalendarBase):
    """an exchange calendar from the pandas_market_calendars package (calendar = its name or a calendar object)"""
    params = (("calendar", None), ("cachesize", 365))

    def __init__(self, *args, **kwargs):
        self._calendar = self.p.calendar
        self._days = {}

    def _valid(self, day):
        if isinstance(self._calendar, str):     # the package is needed only once the calendar is asked
            import pandas_market_calendars as mcal
            self._calendar = mcal.get_calendar(self._calendar)
        if day not in self._days:
            end = day + _dt.timedelta(days=self.p.cachesize)
            sched = self._calendar.schedule(start_date=day, end_date=end)
            for ts, row in sched.iterrows():
                self._days[ts.date()] = (row["market_open"].to_pydatetime().replace(tzinfo=None),
                                         row["market_close"].to_pydatetime().replace(tzinfo=None))
            if day not in self._days:
                self._days[day] = None
        return self._days[day]

    def _nextday(self, day):
        day = day + ONEDAY
        while self._valid(day) is None:
            day += ONEDAY
        return day, day.isocalendar()

    def schedule(self, day, tz=None):
        when = day if isinstance(day, _dt.datetime) else _dt.datetime.combine(day, _dt.time.min)
        session = self._valid(when.date())
        if session is not None and when <= session[1]:
            return session
        return self._valid(self._nextday(when.date())[0])
