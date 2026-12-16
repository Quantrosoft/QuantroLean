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
"""Timers: notify_timer(timer, when) at a time of day (or the session start / end, + offset), repeated every
`repeat` that day, on the days the weekday and month-day lists allow (missed listed days carried over with weekcarry /
monthcarry, read as the reference reads them - see Timer._take_day). A timer fires on the first step whose time has
reached its moment, `when` being that moment. Cheat timers run before the broker fills the bar's orders, the others
after it; both before the strategy's step, which still stands on the previous bar while the feeds show the new one."""
from __future__ import annotations

import datetime as _dt

SESSION_TIME, SESSION_START, SESSION_END = range(3)


class Timer:
    SESSION_TIME, SESSION_START, SESSION_END = SESSION_TIME, SESSION_START, SESSION_END

    def __init__(self, tid=None, owner=None, strats=False, when=None, offset=_dt.timedelta(), repeat=_dt.timedelta(),
                 weekdays=(), weekcarry=False, monthdays=(), monthcarry=True, allow=None, tzdata=None, cheat=False,
                 *args, **kwargs):
        self.tid = tid
        self.owner = owner
        self.strats = strats
        self.when = when
        self.offset = offset or _dt.timedelta()
        self.repeat = repeat or _dt.timedelta()
        self.weekdays = list(weekdays or [])
        self.weekcarry = weekcarry
        self.monthdays = list(monthdays or [])
        self.monthcarry = monthcarry
        self.allow = allow
        self.tzdata = tzdata
        self.cheat = cheat
        self.args = args
        self.kwargs = kwargs
        self.params = self.p = self
        self._day = None
        self._next = None
        self._week, self._week_open = None, []
        self._month, self._month_open = None, []

    def _first_moment(self, day, data):
        if self.when == SESSION_START or self.when is None:
            t = getattr(getattr(data, "p", None), "sessionstart", None) or _dt.time()
        elif self.when == SESSION_END:
            t = getattr(getattr(data, "p", None), "sessionend", None) or _dt.time(23, 59, 59, 999990)
        elif isinstance(self.when, _dt.time):
            t = self.when
        else:
            t = _dt.time()
        return _dt.datetime.combine(day, t) + self.offset

    @staticmethod
    def _take_day(pending, today, carry):
        """one new day against the listed days still open in the period (`pending`, sorted, changed in place).
        The days before today are missed: with carry they make today a timer day. Today is a timer day when it is
        listed - and, as the reference reads it, also whenever an earlier listed day was missed while a later one
        is still open; that later one is then used up as well. Returns whether today is a timer day."""
        missed = 0
        while missed < len(pending) and pending[missed] < today:
            missed += 1
        hit = False
        if missed < len(pending):
            hit = missed > 0 or pending[missed] == today
            used = missed + (1 if hit else 0)
        else:
            used = missed
        del pending[:used]
        return hit or (carry and missed > 0)

    def _week_ok(self, day):
        if not self.weekdays:
            return True
        iso = day.isocalendar()
        week = (iso[0], iso[1])
        carried = False
        if week != self._week:                                  # a new week: days left open in the old one carry
            carried = self.weekcarry and bool(self._week_open)
            self._week = week
            self._week_open = sorted(self.weekdays)
        return self._take_day(self._week_open, iso[2], self.weekcarry) or carried

    def _month_ok(self, day):
        if not self.monthdays:
            return True
        month = (day.year, day.month)
        carried = False
        if month != self._month:
            carried = self.monthcarry and bool(self._month_open)
            self._month = month
            self._month_open = sorted(self.monthdays)
        return self._take_day(self._month_open, day.day, self.monthcarry) or carried

    def check(self, now, data):
        """the scheduled moment (datetime) when the timer fires at the step time `now`, else None. A day is a timer
        day by its weekday and month-day lists (both always kept up to date) and `allow`; its first moment is `when`
        (+ offset), repeated every `repeat` that day; moments passed between two steps fire once, with the
        earliest of them"""
        day = now.date()
        if day != self._day:
            self._day = day
            week_ok = self._week_ok(day)
            month_ok = self._month_ok(day)
            ok = week_ok and month_ok and (self.allow is None or bool(self.allow(day)))
            self._next = self._first_moment(day, data) if ok else None
        if self._next is None or now < self._next:
            return None
        moment = self._next
        if self.repeat:
            nxt = moment + self.repeat
            while nxt <= now:
                nxt += self.repeat
            self._next = nxt if nxt.date() == day else None
        else:
            self._next = None
        return moment
