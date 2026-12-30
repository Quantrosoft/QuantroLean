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
"""[SESSION-DAYS] The packages pandas_market_calendars and exchange_calendars after their public documentation: which days an exchange trades and when.
Every exchange trades on the days on which the shares of the corpus trade (exchange.session), because the prices a program sees are theirs; the hours
are the exchange's own. The New York exchanges close at 13:00 on their three short days. The package holidays names the same days for every country."""
from __future__ import annotations

import datetime as dt
import importlib.machinery
import types
from zoneinfo import ZoneInfo

import pandas as pd

try:
    from . import exchange as ex
except ImportError:
    import exchange as ex

NEW_YORK = ("America/New_York", (9, 30), (16, 0))
HOURS = {"LSE": ("Europe/London", (8, 0), (16, 30)), "XLON": ("Europe/London", (8, 0), (16, 30)), "NSE": ("Asia/Kolkata", (9, 15), (15, 30)), "HKEX": ("Asia/Hong_Kong", (9, 30), (16, 0)),
         "XHKG": ("Asia/Hong_Kong", (9, 30), (16, 0)), "JPX": ("Asia/Tokyo", (9, 0), (15, 0)), "XTKS": ("Asia/Tokyo", (9, 0), (15, 0)), "SSE": ("Asia/Shanghai", (9, 30), (15, 0)), "XSHG": ("Asia/Shanghai", (9, 30), (15, 0)),
         "XETR": ("Europe/Berlin", (9, 0), (17, 30)), "EUREX": ("Europe/Berlin", (9, 0), (17, 30)), "XFRA": ("Europe/Berlin", (9, 0), (17, 30)), "XPAR": ("Europe/Paris", (9, 0), (17, 30)),
         "TSX": NEW_YORK, "XTSE": NEW_YORK, "ASX": ("Australia/Sydney", (10, 0), (16, 0)), "XASX": ("Australia/Sydney", (10, 0), (16, 0))}
HOURS |= {"BSE": HOURS["NSE"], "XNSE": HOURS["NSE"], "XBOM": HOURS["NSE"]}
NAMES = ["NYSE", "NASDAQ", "BATS", "AMEX", "XNYS", "XNAS", "stock", *HOURS]


def day_of(value) -> dt.date:
    return (pd.Timestamp.now() if value is None else pd.Timestamp(value)).date()


def utc(value) -> pd.Timestamp:
    t = pd.Timestamp(value)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


class Calendar:
    def __init__(self, name="NYSE", *a, **k):
        self.name = str(name)
        zone, self._from, self._to = HOURS.get(self.name.upper(), NEW_YORK)
        self.tz, self._new_york = ZoneInfo(zone), zone == NEW_YORK[0]
        self.open_time, self.close_time = dt.time(*self._from, tzinfo=self.tz), dt.time(*self._to, tzinfo=self.tz)

    def _hours(self, day: dt.date):
        """(open, close) of a day in UTC, None on a day without a session"""
        s = ex.session(day)
        if s is None:
            return None
        if self._new_york:
            return tuple(pd.Timestamp(x, unit="s", tz="UTC") for x in s)
        return tuple(pd.Timestamp(dt.datetime.combine(day, dt.time(*x), self.tz)).tz_convert("UTC") for x in (self._from, self._to))

    def _days(self, start, end) -> list:
        a, b = day_of(start), day_of(end)
        return [d for d in (a + dt.timedelta(n) for n in range((b - a).days + 1)) if ex.session(d)]

    # ---- pandas_market_calendars
    def valid_days(self, start_date, end_date, tz="UTC"):
        return pd.DatetimeIndex([pd.Timestamp(d, tz=tz) for d in self._days(start_date, end_date)], tz=tz)

    def table(self, start_date=None, end_date=None, tz="UTC", **k):
        days = self._days(start_date, end_date)
        rows = [self._hours(d) for d in days]
        index = pd.DatetimeIndex(pd.to_datetime(days))
        return pd.DataFrame({n: pd.DatetimeIndex([r[i] for r in rows], tz="UTC").tz_convert(tz) for i, n in enumerate(("market_open", "market_close"))}, index=index)

    def open_at_time(self, schedule, timestamp, include_close=False, only_rth=False):
        t = utc(timestamp)
        return any(a <= t < b or include_close and t == b for a, b in zip(schedule["market_open"], schedule["market_close"]))

    def is_open_now(self, schedule, include_close=False, only_rth=False):
        return self.open_at_time(schedule, pd.Timestamp.now(tz="UTC"), include_close)

    def early_closes(self, schedule):
        return schedule[[(b - a) < pd.Timedelta(hours=self._to[0] - self._from[0]) for a, b in zip(schedule["market_open"], schedule["market_close"])]]

    def holidays(self):
        return types.SimpleNamespace(holidays=tuple(sorted(pd.Timestamp(d).to_datetime64() for d in ex.SHUT_DAYS)))

    # ---- exchange_calendars
    def is_session(self, date, *a, **k):
        return self._hours(day_of(date)) is not None

    def sessions_in_range(self, start, end, *a, **k):
        return pd.DatetimeIndex(pd.to_datetime(self._days(start, end)))

    def is_open_on_minute(self, minute, *a, **k):
        t = utc(minute)
        h = self._hours(t.tz_convert(self.tz).date())
        return h is not None and h[0] <= t < h[1]

    def session_open(self, session, *a, **k):
        return self._hours(day_of(session))[0]

    def session_close(self, session, *a, **k):
        return self._hours(day_of(session))[1]

    def session_open_close(self, session, *a, **k):
        return self._hours(day_of(session))

    def _next(self, day, step, part=None, t=None):
        while True:
            h = self._hours(day)
            if h is not None and (part is None or (h[part] > t if step > 0 else h[part] < t)):
                return pd.Timestamp(day) if part is None else h[part]
            day += dt.timedelta(step)

    def next_session(self, session, *a, **k):
        return self._next(day_of(session) + dt.timedelta(1), 1)

    def previous_session(self, session, *a, **k):
        return self._next(day_of(session) - dt.timedelta(1), -1)

    def date_to_session(self, date, direction="none", *a, **k):
        day = day_of(date)
        if direction == "none" and self._hours(day) is None:
            raise ValueError(f"`date` '{day}' does not represent a session")
        return self._next(day, -1 if direction == "previous" else 1)

    def minute_to_session(self, minute, direction="next", *a, **k):
        t = utc(minute)
        return self._next(t.tz_convert(self.tz).date(), 1) if self.is_open_on_minute(t) else pd.Timestamp((self.next_open(t) if direction == "next" else self.previous_close(t)).tz_convert(self.tz).date())

    def next_open(self, minute, *a, **k):
        t = utc(minute)
        return self._next(t.tz_convert(self.tz).date(), 1, 0, t)

    def next_close(self, minute, *a, **k):
        t = utc(minute)
        return self._next(t.tz_convert(self.tz).date(), 1, 1, t)

    def previous_open(self, minute, *a, **k):
        t = utc(minute)
        return self._next(t.tz_convert(self.tz).date(), -1, 0, t)

    def previous_close(self, minute, *a, **k):
        t = utc(minute)
        return self._next(t.tz_convert(self.tz).date(), -1, 1, t)

    @property
    def sessions(self):
        return self.sessions_in_range("2010-01-01", pd.Timestamp.now() + pd.Timedelta(days=365))

    @property
    def first_session(self):
        return self.sessions[0]

    @property
    def last_session(self):
        return self.sessions[-1]


class MarketCalendar(Calendar):
    schedule = Calendar.table


class ExchangeCalendar(Calendar):
    @property
    def schedule(self):
        t = self.table("2010-01-01", pd.Timestamp.now() + pd.Timedelta(days=365))
        return t.rename(columns={"market_open": "open", "market_close": "close"})


def date_range(schedule, frequency="1D", closed="right", force_close=True, **k):
    """the moments of the sessions of a schedule in steps of the frequency"""
    out = []
    for a, b in zip(schedule["market_open"], schedule["market_close"]):
        steps = pd.date_range(a, b, freq=frequency)
        out += [x for x in steps if (closed != "right" or x > a) and (closed != "left" or x < b)]
        if force_close and (not out or out[-1] != b):
            out.append(b)
    return pd.DatetimeIndex(out)


def merge_schedules(schedules, how="outer"):
    whole = pd.concat(schedules)
    kept = [d for d, n in whole.index.value_counts().items() if how == "outer" or n == len(schedules)]
    rows = whole[whole.index.isin(kept)].groupby(level=0)
    return pd.DataFrame({"market_open": rows["market_open"].min() if how == "outer" else rows["market_open"].max(), "market_close": rows["market_close"].max() if how == "outer" else rows["market_close"].min()})


class Days(dict):
    """holidays.US(years=2025): a day is in it when no share trades"""

    def __init__(self, *a, years=None, **k):
        super().__init__({d: "Holiday" for d in sorted(ex.SHUT_DAYS) if years is None or d.year in (years if hasattr(years, "__iter__") else (years,))})

    def __contains__(self, day):
        return day_of(day) in ex.SHUT_DAYS

    def __getitem__(self, day):
        if day in self:
            return "Holiday"
        raise KeyError(day)

    def get(self, day, default=None):
        return "Holiday" if day in self else default

    def get_list(self, day):
        return ["Holiday"] if day in self else []


def modules() -> dict:
    out = {}
    if not importlib.machinery.PathFinder.find_spec("holidays"):
        m = out["holidays"] = types.ModuleType("holidays")
        m.country_holidays = m.financial_holidays = m.CountryHoliday = lambda name=None, *a, **k: Days(**k)
        m.HolidayBase = m.US = m.UnitedStates = m.USA = m.NYSE = m.IN = m.India = m.GB = m.UnitedKingdom = m.UK = m.DE = m.Germany = m.ECB = Days
    for name, kind in (("pandas_market_calendars", MarketCalendar), ("exchange_calendars", ExchangeCalendar), ("trading_calendars", ExchangeCalendar)):
        m = out[name] = types.ModuleType(name)
        m.__version__, m.get_calendar, m.get_calendar_names, m.date_range, m.merge_schedules, m.MarketCalendar, m.ExchangeCalendar = "4.4.0", kind, lambda: list(NAMES), date_range, merge_schedules, kind, kind
    return out
