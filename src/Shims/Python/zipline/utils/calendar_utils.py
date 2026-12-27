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
"""zipline.utils.calendar_utils for QuantroLean: get_calendar and the exchange calendars algorithms ask for.

[XNYS-RULES] The NYSE calendar as the original zipline 3.2.1 hands it out (probe spec01, sessions 1990-01-02 to
2027-12-17 compared day by day): sessions are the weekdays from 1990-01-02 to one year after today without

- New Year's Day (Jan 1, a Sunday moves to Monday, a Saturday is not made up), Martin Luther King Jr. Day (third
  Monday of January, from 1998), Washington's Birthday (third Monday of February), Good Friday, Memorial Day (last
  Monday of May), Juneteenth (June 19 from 2022), Independence Day (July 4), Labor Day (first Monday of September),
  Thanksgiving (fourth Thursday of November), Christmas (Dec 25) - Juneteenth, Independence Day and Christmas on a
  Saturday move to Friday, on a Sunday to Monday;
- the single closures ADHOC_CLOSED (1994-04-27, 2001-09-11 .. 14, 2004-06-11, 2007-01-02, 2012-10-29 / 30,
  2018-12-05, 2025-01-09).

Every session opens at 09:30 and closes at 16:00 New York time, except the early closes at 13:00 (14:00 before
1993): the day after Thanksgiving from 1992, Christmas Eve on a Monday to Thursday, July 3 on a Monday to Thursday
from 1995 (not 1996 and 2002, which closed early on July 5 instead), and ADHOC_EARLY. The minutes of a session are
its open + 1 minute .. its close (a minute is labelled by its end)."""
from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

__all__ = ["get_calendar", "get_calendar_names", "register_calendar", "register_calendar_alias", "ExchangeCalendar",
           "InvalidCalendarName", "NotSessionError", "DateOutOfBounds"]

FIRST_SESSION = pd.Timestamp("1990-01-02")
ADHOC_CLOSED = ["1994-04-27", "2001-09-11", "2001-09-12", "2001-09-13", "2001-09-14", "2004-06-11", "2007-01-02",
                "2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09"]
ADHOC_EARLY = ["1996-07-05", "1997-12-26", "1999-12-31", "2002-07-05", "2003-12-26"]


class InvalidCalendarName(Exception):
    pass


class NotSessionError(ValueError):
    pass


class DateOutOfBounds(ValueError):
    pass


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> _dt.date:
    """the n-th weekday (0 = Monday) of a month; n = -1 the last"""
    if n > 0:
        d = _dt.date(year, month, 1)
        d += _dt.timedelta(days=(weekday - d.weekday()) % 7)
        return d + _dt.timedelta(weeks=n - 1)
    nxt = _dt.date(year + (month == 12), month % 12 + 1, 1)
    d = nxt - _dt.timedelta(days=1)
    return d - _dt.timedelta(days=(d.weekday() - weekday) % 7)


def _easter(year: int) -> _dt.date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)"""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    day = (h + m - 7 * n + 114) % 31 + 1
    return _dt.date(year, month, day)


def _observed(d: _dt.date) -> _dt.date:
    if d.weekday() == 5:
        return d - _dt.timedelta(days=1)
    if d.weekday() == 6:
        return d + _dt.timedelta(days=1)
    return d


def _xnys_holidays(year: int) -> set:
    out = set()
    jan1 = _dt.date(year, 1, 1)
    if jan1.weekday() == 6:
        out.add(jan1 + _dt.timedelta(days=1))
    elif jan1.weekday() < 5:
        out.add(jan1)
    if year >= 1998:
        out.add(_nth_weekday(year, 1, 0, 3))
    out.add(_nth_weekday(year, 2, 0, 3))
    out.add(_easter(year) - _dt.timedelta(days=2))
    out.add(_nth_weekday(year, 5, 0, -1))
    if year >= 2022:
        out.add(_observed(_dt.date(year, 6, 19)))
    out.add(_observed(_dt.date(year, 7, 4)))
    out.add(_nth_weekday(year, 9, 0, 1))
    out.add(_nth_weekday(year, 11, 3, 4))
    out.add(_observed(_dt.date(year, 12, 25)))
    return out


def _xnys_early(year: int) -> set:
    out = set()
    if year >= 1992:
        out.add(_nth_weekday(year, 11, 3, 4) + _dt.timedelta(days=1))
    eve = _dt.date(year, 12, 24)
    if eve.weekday() < 4:
        out.add(eve)
    jul3 = _dt.date(year, 7, 3)
    if year >= 1995 and year not in (1996, 2002) and jul3.weekday() < 4:
        out.add(jul3)
    return out


def _ts(x) -> pd.Timestamp:
    return x if isinstance(x, pd.Timestamp) else pd.Timestamp(x)


class ExchangeCalendar:
    """an exchange calendar: sessions (tz-naive dates), opens / closes (UTC), minutes labelled by their end"""
    name = ""
    tz = ZoneInfo("UTC")

    def __init__(self, sessions: pd.DatetimeIndex, opens: pd.Series, closes: pd.Series):
        self.sessions = sessions
        self.opens = opens
        self.closes = closes
        self._open_ns = opens.values.astype("datetime64[ns]").astype(np.int64)
        self._close_ns = closes.values.astype("datetime64[ns]").astype(np.int64)
        self._regular_close = None

    def __repr__(self):
        return f"<{type(self).__name__}>"

    # ------------------------------------------------------------- bounds and parsing
    @property
    def first_session(self) -> pd.Timestamp:
        return self.sessions[0]

    @property
    def last_session(self) -> pd.Timestamp:
        return self.sessions[-1]

    @property
    def first_session_open(self) -> pd.Timestamp:
        return self.opens.iloc[0]

    @property
    def last_session_close(self) -> pd.Timestamp:
        return self.closes.iloc[-1]

    @property
    def early_closes(self) -> pd.DatetimeIndex:
        local = self.closes.dt.tz_convert(self.tz)
        mins = local.dt.hour * 60 + local.dt.minute
        return self.sessions[(mins < mins.max()).to_numpy()]

    def _date(self, value, param: str) -> pd.Timestamp:
        ts = _ts(value)
        if ts.tzinfo is not None:   # [ZIP-TZ-DATE] the message names the tz object's kind
            key = getattr(ts.tzinfo, "key", None)
            if key is not None:
                raise ValueError(f"Parameter `{param}` received with timezone defined as '{key}' although a Date "
                                 f"must be timezone naive.")
            name = "datetime.timezone" if type(ts.tzinfo).__module__ == "datetime" else type(ts.tzinfo).__name__
            raise AttributeError(f"'{name}' object has no attribute 'key'")
        if ts != ts.normalize():
            raise ValueError(f"Parameter `{param}` parsed as '{ts}' although a Date must have a time component of "
                             f"00:00.")
        if ts < self.first_session:
            raise DateOutOfBounds(f"Parameter `{param}` received as '{ts}' although cannot be earlier than the first "
                                  f"session of calendar '{self.name}' ('{self.first_session}').")
        if ts > self.last_session:
            raise DateOutOfBounds(f"Parameter `{param}` received as '{ts}' although cannot be later than the last "
                                  f"session of calendar '{self.name}' ('{self.last_session}').")
        return ts

    def _session(self, value, param: str = "session") -> int:
        ts = self._date(value, param)
        i = self.sessions.searchsorted(ts)
        if i >= len(self.sessions) or self.sessions[i] != ts:
            raise NotSessionError(f"Parameter `{param}` takes a session although received input that parsed to "
                                  f"'{ts}' which is not a session of calendar '{self.name}'.")
        return int(i)

    # ------------------------------------------------------------- sessions
    def is_session(self, dt) -> bool:
        ts = self._date(dt, "dt")
        i = self.sessions.searchsorted(ts)
        return bool(i < len(self.sessions) and self.sessions[i] == ts)

    def sessions_in_range(self, start, end) -> pd.DatetimeIndex:
        a = self.sessions.searchsorted(self._date(start, "start"))
        b = self.sessions.searchsorted(self._date(end, "end"), side="right")
        return self.sessions[a:b]

    def sessions_distance(self, start, end) -> int:
        return len(self.sessions_in_range(start, end))

    def sessions_window(self, session, count: int) -> pd.DatetimeIndex:
        i = self._session(session)
        if count >= 0:
            return self.sessions[i:i + count]
        return self.sessions[i + count + 1:i + 1]

    def next_session(self, session) -> pd.Timestamp:
        return self.sessions[self._session(session) + 1]

    def previous_session(self, session) -> pd.Timestamp:
        return self.sessions[self._session(session) - 1]

    def date_to_session(self, date, direction: str = "none") -> pd.Timestamp:
        ts = self._date(date, "date")
        i = self.sessions.searchsorted(ts)
        if i < len(self.sessions) and self.sessions[i] == ts:
            return ts
        if direction == "next":
            return self.sessions[i]
        if direction == "previous":
            return self.sessions[i - 1]
        raise ValueError(f"`date` '{ts}' does not represent a session. Consider passing a `direction`.")

    def session_open(self, session) -> pd.Timestamp:
        return self.opens.iloc[self._session(session)]

    def session_close(self, session) -> pd.Timestamp:
        return self.closes.iloc[self._session(session)]

    def session_open_close(self, session) -> tuple:
        i = self._session(session)
        return self.opens.iloc[i], self.closes.iloc[i]

    def session_break_start(self, session):
        self._session(session)
        return pd.NaT   # no calendar here has a lunch break

    def session_break_end(self, session):
        self._session(session)
        return pd.NaT

    def session_minutes(self, session) -> pd.DatetimeIndex:
        i = self._session(session)
        return pd.date_range(self.opens.iloc[i] + pd.Timedelta(minutes=1), self.closes.iloc[i], freq="min")

    def sessions_minutes(self, start, end) -> pd.DatetimeIndex:
        parts = [self.session_minutes(s) for s in self.sessions_in_range(start, end)]
        return parts[0].append(parts[1:]) if parts else pd.DatetimeIndex([], tz="UTC")

    # ------------------------------------------------------------- minutes
    @staticmethod
    def _minute_ns(minute) -> int:
        ts = _ts(minute)
        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        return int(ts.value)

    def is_open_on_minute(self, dt) -> bool:
        ns = self._minute_ns(dt)
        i = int(np.searchsorted(self._close_ns, ns))
        return bool(i < len(self._close_ns) and self._open_ns[i] < ns <= self._close_ns[i])

    def minute_to_session(self, minute, direction: str = "next") -> pd.Timestamp:
        ns = self._minute_ns(minute)
        i = int(np.searchsorted(self._close_ns, ns))
        if i < len(self._close_ns) and self._open_ns[i] < ns <= self._close_ns[i]:
            return self.sessions[i]
        if direction == "next":
            return self.sessions[i]
        if direction == "previous":
            return self.sessions[i - 1]
        raise ValueError(f"`minute` '{_ts(minute)}' is not a trading minute. Consider passing `direction` as 'next' "
                         f"or 'previous'.")

    def minutes_in_range(self, start_minute, end_minute) -> pd.DatetimeIndex:
        a, b = self._minute_ns(start_minute), self._minute_ns(end_minute)
        i0 = int(np.searchsorted(self._close_ns, a))
        i1 = int(np.searchsorted(self._open_ns, b))
        parts = []
        for i in range(i0, i1):
            m = pd.date_range(self.opens.iloc[i] + pd.Timedelta(minutes=1), self.closes.iloc[i], freq="min")
            parts.append(m[(m.asi8 >= a) & (m.asi8 <= b)])
        return parts[0].append(parts[1:]) if parts else pd.DatetimeIndex([], tz="UTC")

    def minutes_for_sessions_in_range(self, start, end) -> pd.DatetimeIndex:
        return self.sessions_minutes(start, end)

    def _trading_minute(self, minute, param: str = "minute") -> int:
        """ns of a trading minute, else NotTradingMinuteError (zipline's history in a daily run passes midnight)"""
        ns = self._minute_ns(minute)
        if not self.is_open_on_minute(minute):
            ts = pd.Timestamp(ns, tz="UTC")
            raise NotTradingMinuteError(f"Parameter `{param}` takes a trading minute although received input that "
                                        f"parsed to '{ts}' which is not a trading minute of calendar '{self.name}'.")
        return ns

    def minutes_window(self, minute, count: int) -> pd.DatetimeIndex:
        """count trading minutes from minute on (count > 0) or ending at minute (count < 0); [WINDOW-CACHE] the last one is kept:
        a history of several assets and fields asks for the same minutes again and again"""
        ns = self._trading_minute(minute)
        kept = self.__dict__.get("_last_window")
        if kept is None or kept[0] != (ns, count):
            kept = self.__dict__["_last_window"] = ((ns, count), self._minutes_window(ns, count))
        return kept[1].view()

    def _minutes_window(self, ns: int, count: int) -> pd.DatetimeIndex:
        i = int(np.searchsorted(self._close_ns, ns))
        need = abs(count)
        parts, got = [], 0
        step = 1 if count >= 0 else -1
        while got < need and 0 <= i < len(self.sessions):
            m = pd.date_range(self.opens.iloc[i] + pd.Timedelta(minutes=1), self.closes.iloc[i], freq="min")
            m = m[m.asi8 >= ns] if step > 0 and not parts else m
            m = m[m.asi8 <= ns] if step < 0 and not parts else m
            take = m[:need - got] if step > 0 else m[max(0, len(m) - (need - got)):]
            parts.append(take)
            got += len(take)
            i += step
        if step < 0:
            parts = parts[::-1]
        return parts[0].append(parts[1:]) if parts else pd.DatetimeIndex([], tz="UTC")

    def previous_minute(self, minute) -> pd.Timestamp:
        ns = self._minute_ns(minute)
        prev = ns - 60_000_000_000
        i = int(np.searchsorted(self._close_ns, prev))
        if i < len(self._close_ns) and self._open_ns[i] < prev <= self._close_ns[i]:
            return pd.Timestamp(prev, tz="UTC")
        j = int(np.searchsorted(self._close_ns, ns, side="left")) - 1
        return pd.Timestamp(int(self._close_ns[j]), tz="UTC")

    def next_minute(self, minute) -> pd.Timestamp:
        ns = self._minute_ns(minute)
        i = int(np.searchsorted(self._close_ns, ns + 60_000_000_000))
        if i < len(self._close_ns) and self._open_ns[i] < ns + 60_000_000_000 <= self._close_ns[i]:
            return pd.Timestamp(ns + 60_000_000_000, tz="UTC")
        return pd.Timestamp(int(self._open_ns[i]) + 60_000_000_000, tz="UTC")

    @property
    def day(self):
        days = pd.date_range(self.first_session, self.last_session, freq="D")
        holidays = days[(days.dayofweek < 5) & ~days.isin(self.sessions)]
        return pd.offsets.CustomBusinessDay(holidays=list(holidays))

    @property
    def regular_holidays(self):
        return None

    @property
    def adhoc_holidays(self):
        return []

    def minute_index_to_session_labels(self, index) -> pd.DatetimeIndex:
        return pd.DatetimeIndex([self.minute_to_session(m) for m in index])


class NotTradingMinuteError(ValueError):
    """a minute that is not a trading minute of the calendar was passed where one is required"""


NotTradingMinuteError.__module__ = "exchange_calendars.errors"


def get_calendar_names(include_aliases: bool = True) -> list:
    names = sorted(_FACTORIES)
    if include_aliases:
        names = sorted(set(names) | set(_ALIASES))
    return names


def _today() -> pd.Timestamp:
    return pd.Timestamp.now().normalize()


def _us_futures_closed(year: int) -> set:
    """[US-FUTURES-RULES] New Year's Day (a Sunday moves to Monday, a Saturday is not made up), Good Friday,
    Christmas (Saturday -> Friday, Sunday -> Monday)"""
    out = {_easter(year) - _dt.timedelta(days=2), _observed(_dt.date(year, 12, 25))}
    jan1 = _dt.date(year, 1, 1)
    if jan1.weekday() == 6:
        out.add(jan1 + _dt.timedelta(days=1))
    elif jan1.weekday() < 5:
        out.add(jan1)
    return out


class _RulesCalendar(ExchangeCalendar):
    """sessions from rules: WEEKMASK days from start to end without closed_days(); a session opens at OPEN (local
    time, days relative to the session date) and closes at CLOSE, or at the time early_closes_of() gives"""
    WEEKMASK = "Mon Tue Wed Thu Fri"
    OPEN = (_dt.time(0, 0), 0)
    CLOSE = (_dt.time(0, 0), 1)

    def closed_days(self, year: int) -> set:
        return set()

    def early_closes_of(self, year: int) -> dict:
        return {}

    def __init__(self, start: pd.Timestamp | None = None, end: pd.Timestamp | None = None):
        end = pd.Timestamp(end) if end is not None else _today() + pd.DateOffset(years=1)
        start = pd.Timestamp(start) if start is not None else _today() - pd.DateOffset(years=20)
        closed, early = set(), {}
        for y in range(start.year, end.year + 1):
            closed |= self.closed_days(y)
            early.update(self.early_closes_of(y))
        sessions = pd.bdate_range(start, end, freq="C", weekmask=self.WEEKMASK, holidays=sorted(closed))
        (ot, od), (ct, cd) = self.OPEN, self.CLOSE
        o_local = sessions + pd.Timedelta(days=od) + pd.Timedelta(hours=ot.hour, minutes=ot.minute)
        c_times = [early.get(s.date(), ct) for s in sessions]
        c_local = pd.DatetimeIndex([s + pd.Timedelta(days=cd, hours=t.hour, minutes=t.minute)
                                    for s, t in zip(sessions, c_times)])
        opens = pd.Series(o_local.tz_localize(self.tz).tz_convert("UTC"), index=sessions)
        closes = pd.Series(c_local.tz_localize(self.tz).tz_convert("UTC"), index=sessions)
        super().__init__(sessions, opens, closes)


class XNYSExchangeCalendar(_RulesCalendar):
    """[XNYS-RULES]"""
    name = "XNYS"
    tz = ZoneInfo("America/New_York")
    OPEN = (_dt.time(9, 30), 0)
    CLOSE = (_dt.time(16, 0), 0)

    def closed_days(self, year: int) -> set:
        return _xnys_holidays(year) | {d.date() for d in pd.to_datetime(ADHOC_CLOSED) if d.year == year}

    def early_closes_of(self, year: int) -> dict:
        days = _xnys_early(year) | {d.date() for d in pd.to_datetime(ADHOC_EARLY) if d.year == year}
        return {d: _dt.time(14, 0) if year < 1993 else _dt.time(13, 0) for d in days}


class QuantopianUSFuturesCalendar(_RulesCalendar):
    """[US-FUTURES-RULES] (probe spec03, 1990-01-02 .. 2027-12-17): weekdays without _us_futures_closed(); a session
    opens at 18:00 New York time on the day before and closes at 18:00 on its day; no early closes"""
    name = "us_futures"
    tz = ZoneInfo("America/New_York")
    OPEN = (_dt.time(18, 0), -1)
    CLOSE = (_dt.time(18, 0), 0)

    def closed_days(self, year: int) -> set:
        return _us_futures_closed(year)


CMES_CLOSED = ["1994-04-27", "2004-06-11", "2007-01-02", "2018-12-05", "2025-01-09"]


class CMESExchangeCalendar(_RulesCalendar):
    """[CMES-RULES] (probe spec03, 1990-01-02 .. 2027-12-17): weekdays without _us_futures_closed() and CMES_CLOSED;
    a session opens at 17:00 Chicago time on the day before and closes at 16:00 on its day, at 12:00 on Martin Luther
    King Jr. Day (from 1998), Washington's Birthday, Memorial Day, Juneteenth (from 2022, observed), Independence Day
    (observed), Labor Day, Thanksgiving, the day after Thanksgiving (from 1993) and Christmas Eve on a Monday to
    Thursday"""
    name = "CMES"
    tz = ZoneInfo("America/Chicago")
    OPEN = (_dt.time(17, 0), -1)
    CLOSE = (_dt.time(16, 0), 0)

    def closed_days(self, year: int) -> set:
        return _us_futures_closed(year) | {d.date() for d in pd.to_datetime(CMES_CLOSED) if d.year == year}

    def early_closes_of(self, year: int) -> dict:
        days = {_nth_weekday(year, 2, 0, 3), _nth_weekday(year, 5, 0, -1), _observed(_dt.date(year, 7, 4)),
                _nth_weekday(year, 9, 0, 1), _nth_weekday(year, 11, 3, 4)}
        if year >= 1998:
            days.add(_nth_weekday(year, 1, 0, 3))
        if year >= 2022:
            days.add(_observed(_dt.date(year, 6, 19)))
        if year >= 1993:
            days.add(_nth_weekday(year, 11, 3, 4) + _dt.timedelta(days=1))
        eve = _dt.date(year, 12, 24)
        if eve.weekday() < 4:
            days.add(eve)
        return {d: _dt.time(12, 0) for d in days}


class AlwaysOpenCalendar(_RulesCalendar):
    """24/7: every day a session from 00:00 to 24:00 UTC"""
    name = "24/7"
    WEEKMASK = "Mon Tue Wed Thu Fri Sat Sun"


class WeekdayCalendar(_RulesCalendar):
    """24/5: every weekday a session from 00:00 to 24:00 UTC"""
    name = "24/5"


_FACTORIES = {"XNYS": XNYSExchangeCalendar, "us_futures": QuantopianUSFuturesCalendar, "CMES": CMESExchangeCalendar,
              "24/7": AlwaysOpenCalendar, "24/5": WeekdayCalendar}
_ALIASES = {"NYSE": "XNYS", "NASDAQ": "XNYS", "XNAS": "XNYS", "XASE": "XNYS", "ARCX": "XNYS",
            "CME": "CMES", "CBOT": "CMES", "COMEX": "CMES", "NYMEX": "CMES"}
# [CAL-START] these names start at 1990-01-01, every other name 20 years before today (probe spec03: "CMES" starts
# 1990-01-02, its alias "CME" 2006-12-20 - two different objects; "NYSE" is the object of "XNYS")
START_1990 = ("XNYS", "NYSE", "us_futures", "CMES")
_CACHE: dict = {}


def resolve_alias(name: str) -> str:
    seen = set()
    while name in _ALIASES and name not in seen:
        seen.add(name)
        name = _ALIASES[name]
    return name


def get_calendar(name, *args, **kwargs) -> ExchangeCalendar:
    real = resolve_alias(str(name))
    start = pd.Timestamp("1990-01-01") if str(name) in START_1990 else None
    key = (real, start)
    if key in _CACHE:
        return _CACHE[key]
    if real not in _FACTORIES:
        raise InvalidCalendarName(f"The requested ExchangeCalendar, {name}, does not exist.")
    f = _FACTORIES[real]
    cal = f(start=start) if isinstance(f, type) else f
    _CACHE[key] = cal
    return cal


def register_calendar(name, calendar, force: bool = False) -> None:
    _FACTORIES[name] = calendar
    for key in [k for k in _CACHE if k[0] == name]:
        del _CACHE[key]


def register_calendar_type(name, calendar_type, force: bool = False) -> None:
    register_calendar(name, calendar_type, force)


def register_calendar_alias(alias, real_name, force: bool = False) -> None:
    _ALIASES[alias] = real_name
