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
"""zipline.utils.events: the date and time rules of schedule_function and the event manager that runs them.

[ZIP-DATE-RULES] week and month rules are computed from the calendar's sessions: a week is an ISO week, a month a
calendar month; week_start(n) is the (n+1)-th session of the week, week_end(n) the (n+1)-th from its end, the same
for months - measured over year and month ends and holiday weeks (probe 15).
[ZIP-TIME-RULES] market_open(offset) fires at the minute open + offset, market_close(offset) at close - offset; the
default offset is one minute, so market_open() is the first bar (14:31 UTC) and market_close() the bar before the
close (20:59 UTC); in a daily run the time rules are not used (probe 09)."""
import datetime
import warnings
from abc import ABCMeta, abstractmethod
from collections import namedtuple

import numpy as np
import pandas as pd

from .context_tricks import nop_context

__all__ = ["EventManager", "Event", "EventRule", "StatelessRule", "ComposedRule", "Always", "Never", "AfterOpen",
           "BeforeClose", "NotHalfDay", "NthTradingDayOfWeek", "NDaysBeforeLastTradingDayOfWeek",
           "NthTradingDayOfMonth", "NDaysBeforeLastTradingDayOfMonth", "StatefulRule", "OncePerDay",
           "date_rules", "time_rules", "calendars", "make_eventrule"]

MAX_MONTH_RANGE = 23
MAX_WEEK_RANGE = 5


def ensure_utc(time, tz="UTC"):
    if not time.tzinfo:
        time = time.replace(tzinfo=pd.Timestamp(time).tz_localize(tz).tzinfo)
    return time.replace(tzinfo=datetime.timezone.utc)


def _out_of_range_error(a, b=None, var="offset"):
    if b is None:
        a, b = 0, a
    return ValueError("{var} must be in between {a} and {b} inclusive".format(var=var, a=a, b=b))


def _td_check(td):
    seconds = td.total_seconds()
    if 60 <= seconds <= 43200:
        return td
    raise ValueError("offset must be in between 1 minute and 12 hours, inclusive.")


def _build_offset(offset, kwargs, default):
    if offset is None:
        if not kwargs:
            return default
        return _td_check(datetime.timedelta(**kwargs))
    elif kwargs:
        raise ValueError("Cannot pass kwargs and an offset")
    elif isinstance(offset, datetime.timedelta):
        return _td_check(offset)
    else:
        raise TypeError("Must pass 'hours' and/or 'minutes' as keywords")


def _build_date(date, kwargs):
    if date is None:
        if not kwargs:
            raise ValueError("Must pass a date or kwargs")
        return datetime.date(**kwargs)
    elif kwargs:
        raise ValueError("Cannot pass kwargs and a date")
    return date


def _build_time(time, kwargs):
    tz = kwargs.pop("tz", "UTC")
    if time:
        if kwargs:
            raise ValueError("Cannot pass kwargs and a time")
        return ensure_utc(time, tz)
    elif not kwargs:
        raise ValueError("Must pass a time or kwargs")
    return datetime.time(**kwargs)


def lossless_float_to_int(funcname, func, argname, arg):
    if not isinstance(arg, float):
        return arg
    arg_as_int = int(arg)
    if arg == arg_as_int:
        warnings.warn("{f} expected an int for argument {name!r}, but got float {arg}. Coercing to int."
                      .format(f=funcname, name=argname, arg=arg))
        return arg_as_int
    raise TypeError(arg)


class EventManager:
    """runs every registered event for each bar, in registration order"""

    def __init__(self, create_context=None):
        self._events = []
        self._create_context = create_context if create_context is not None else (lambda *_: nop_context)

    def add_event(self, event, prepend=False):
        if prepend:
            self._events.insert(0, event)
        else:
            self._events.append(event)

    def handle_data(self, context, data, dt):
        with self._create_context(data):
            for event in self._events:
                event.handle_data(context, data, dt)


class Event(namedtuple("Event", ["rule", "callback"])):
    """a callback and the rule that says when it runs"""

    def __new__(cls, rule, callback=None):
        callback = callback or (lambda *args, **kwargs: None)
        return super(cls, cls).__new__(cls, rule=rule, callback=callback)

    def handle_data(self, context, data, dt):
        if self.rule.should_trigger(dt):
            self.callback(context, data)


class EventRule(metaclass=ABCMeta):
    _cal = None

    @property
    def cal(self):
        return self._cal

    @cal.setter
    def cal(self, value):
        self._cal = value

    @abstractmethod
    def should_trigger(self, dt):
        raise NotImplementedError("should_trigger")


def _session_index(cal, dt):
    """the index of the session dt (a UTC minute, or a session close in a daily run) belongs to, or -1"""
    ts = pd.Timestamp(dt)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    ns = ts.value
    close = cal._close_ns
    i = int(np.searchsorted(close, ns))
    if i < len(close) and cal._open_ns[i] < ns <= close[i]:
        return i
    if i < len(close) and ns <= cal._open_ns[i]:
        return i
    return -1


class StatelessRule(EventRule):
    def and_(self, rule):
        return ComposedRule(self, rule, ComposedRule.lazy_and)

    __and__ = and_


class ComposedRule(StatelessRule):
    def __init__(self, first, second, composer):
        if not (isinstance(first, StatelessRule) and isinstance(second, StatelessRule)):
            raise ValueError("Only two StatelessRules can be composed")
        self.first = first
        self.second = second
        self.composer = composer

    def should_trigger(self, dt):
        return self.composer(self.first, self.second, dt)

    @staticmethod
    def lazy_and(first_should_trigger, second_should_trigger, dt):
        return first_should_trigger.should_trigger(dt) and second_should_trigger.should_trigger(dt)

    @property
    def cal(self):
        return self.first.cal

    @cal.setter
    def cal(self, value):
        self.first.cal = self.second.cal = value


class Always(StatelessRule):
    @staticmethod
    def always_trigger(dt):
        return True

    should_trigger = always_trigger


class Never(StatelessRule):
    @staticmethod
    def never_trigger(dt):
        return False

    should_trigger = never_trigger


class AfterOpen(StatelessRule):
    """fires at the minute open + offset of every session"""

    def __init__(self, offset=None, **kwargs):
        self.offset = _build_offset(offset, kwargs, datetime.timedelta(minutes=1))

    def should_trigger(self, dt):
        i = _session_index(self.cal, dt)
        if i < 0:
            return False
        ts = pd.Timestamp(dt)
        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        return ts.value == int(self.cal._open_ns[i]) + int(self.offset.total_seconds() * 1e9)


class BeforeClose(StatelessRule):
    """fires at the minute close - offset of every session"""

    def __init__(self, offset=None, **kwargs):
        self.offset = _build_offset(offset, kwargs, datetime.timedelta(minutes=1))

    def should_trigger(self, dt):
        i = _session_index(self.cal, dt)
        if i < 0:
            return False
        ts = pd.Timestamp(dt)
        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        return ts.value == int(self.cal._close_ns[i]) - int(self.offset.total_seconds() * 1e9)


class NotHalfDay(StatelessRule):
    def should_trigger(self, dt):
        i = _session_index(self.cal, dt)
        return i >= 0 and self.cal.sessions[i] not in self.cal.early_closes


class _PeriodRule(StatelessRule):
    """fires on the sessions that are the n-th from the start (or the end) of their week / month"""
    _max = MAX_WEEK_RANGE
    _from_end = False

    def __init__(self, n=0):
        if not 0 <= n < self._max:
            raise _out_of_range_error(self._max)
        self.td_delta = (-n - 1) if self._from_end else n
        self.n = n
        self._hits = None
        self._hits_cal = None

    @staticmethod
    def _keys(sessions):
        raise NotImplementedError

    def _build(self):
        cal = self.cal
        keys = self._keys(cal.sessions)
        hits = np.zeros(len(cal.sessions), dtype=bool)
        if len(keys):
            change = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1], True])
            for a, b in zip(change[:-1], change[1:]):
                k = (b - 1 - self.n) if self._from_end else (a + self.n)
                if a <= k < b:
                    hits[k] = True
        self._hits = hits
        self._hits_cal = cal

    def should_trigger(self, dt):
        if self._hits is None or self._hits_cal is not self.cal:
            self._build()
        i = _session_index(self.cal, dt)
        return i >= 0 and bool(self._hits[i])


def _week_keys(sessions):
    iso = sessions.isocalendar()
    return (iso["year"].to_numpy().astype(np.int64) * 100 + iso["week"].to_numpy().astype(np.int64))


def _month_keys(sessions):
    return sessions.year.to_numpy().astype(np.int64) * 100 + sessions.month.to_numpy().astype(np.int64)


class TradingDayOfWeekRule(_PeriodRule):
    _keys = staticmethod(_week_keys)


class NthTradingDayOfWeek(TradingDayOfWeekRule):
    pass


class NDaysBeforeLastTradingDayOfWeek(TradingDayOfWeekRule):
    _from_end = True


class TradingDayOfMonthRule(_PeriodRule):
    _max = MAX_MONTH_RANGE
    _keys = staticmethod(_month_keys)


class NthTradingDayOfMonth(TradingDayOfMonthRule):
    pass


class NDaysBeforeLastTradingDayOfMonth(TradingDayOfMonthRule):
    _from_end = True


class StatefulRule(EventRule):
    def __init__(self, rule=None):
        self.rule = rule or Always()

    @property
    def cal(self):
        return self.rule.cal

    @cal.setter
    def cal(self, value):
        self.rule.cal = value


class OncePerDay(StatefulRule):
    """lets the rule fire at most once per session"""

    def __init__(self, rule=None):
        self.triggered = False
        self.date = None
        self.next_date = None
        super().__init__(rule)

    def should_trigger(self, dt):
        i = _session_index(self.cal, dt)
        if self.date != i:
            self.date = i
            self.triggered = False
        if not self.triggered and self.rule.should_trigger(dt):
            self.triggered = True
            return True
        return False


class date_rules:
    """the date rules of schedule_function"""

    @staticmethod
    def every_day():
        return Always()

    @staticmethod
    def month_start(days_offset=0):
        return NthTradingDayOfMonth(n=days_offset)

    @staticmethod
    def month_end(days_offset=0):
        return NDaysBeforeLastTradingDayOfMonth(n=days_offset)

    @staticmethod
    def week_start(days_offset=0):
        return NthTradingDayOfWeek(n=days_offset)

    @staticmethod
    def week_end(days_offset=0):
        return NDaysBeforeLastTradingDayOfWeek(n=days_offset)


class time_rules:
    """the time rules of schedule_function"""

    @staticmethod
    def market_open(offset=None, hours=None, minutes=None):
        if hours is None and minutes is None:
            return AfterOpen(offset=offset)
        kw = {}
        if hours is not None:
            kw["hours"] = hours
        if minutes is not None:
            kw["minutes"] = minutes
        return AfterOpen(offset=offset, **kw)

    @staticmethod
    def market_close(offset=None, hours=None, minutes=None):
        if hours is None and minutes is None:
            return BeforeClose(offset=offset)
        kw = {}
        if hours is not None:
            kw["hours"] = hours
        if minutes is not None:
            kw["minutes"] = minutes
        return BeforeClose(offset=offset, **kw)

    every_minute = Always


class calendars:
    US_EQUITIES = "us_equities"
    US_FUTURES = "us_futures"


_uncalled_rules = {getattr(c, k): k for c in (date_rules, time_rules) for k in vars(c) if not k.startswith("_")}


def _check_if_not_called(v):
    try:
        name = _uncalled_rules[v]
    except (KeyError, TypeError):
        if not (isinstance(v, type) and issubclass(v, EventRule)):
            return
        name = getattr(v, "__name__", None)
    msg = "invalid rule: %r" % (v,)
    if name is not None:
        msg += " (hint: did you mean %s())" % name
    raise TypeError(msg)


def make_eventrule(date_rule, time_rule, cal, half_days=True):
    """the rule of one scheduled function: date and time rule, once per day"""
    _check_if_not_called(date_rule)
    _check_if_not_called(time_rule)
    if half_days:
        inner_rule = date_rule & time_rule
    else:
        nhd_rule = NotHalfDay()
        nhd_rule.cal = cal
        inner_rule = date_rule & time_rule & nhd_rule
    opd = OncePerDay(rule=inner_rule)
    opd.cal = cal
    return opd
