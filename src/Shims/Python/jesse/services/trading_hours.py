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
"""Trading-hours schedules (jesse.services.trading_hours): a strategy's `trading_hours()` dict, answered for one
moment (is_in_trading_hours) or for a candles array (filter_candles).

A schedule as jesse reads it:
    {'timezone': 'America/New_York',              # IANA name, required
     'hours': {'Mon-Fri': '09:30-16:00'},          # day spec -> 'HH:MM-HH:MM' or a list of them
     'closed': ['2026-11-26'],                     # optional ISO dates without trading
     'overrides': {'2026-11-27': '09:30-13:00'}}   # optional ISO date -> window(s) of that day
Each local window becomes a half-open UTC interval [open, close) of its local date (zoneinfo handles daylight
saving); a close not after the open runs past midnight and belongs to the day it opens on. Days missing from
'hours' are closed. Precedence per date: 'closed', then 'overrides', then the weekday rule. The texts of the
ValueErrors are jesse's."""
from __future__ import annotations

import datetime as dt
import json
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np

TradingHoursSpec = Optional[dict]

_DAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
_DAY_NO = {d: i for i, d in enumerate(_DAYS)}
_DAY_MIN = 1440
_KEYS = {'timezone', 'hours', 'closed', 'overrides'}


def _minutes(text: str, where: str) -> int:
    hh_mm = text.strip().split(':')
    if len(hh_mm) != 2 or not (hh_mm[0].isdigit() and hh_mm[1].isdigit()):
        raise ValueError(f"{where}: time '{text}' must look like 'HH:MM'")
    h, m = int(hh_mm[0]), int(hh_mm[1])
    if m > 59 or h > 24 or (h == 24 and m != 0):
        raise ValueError(f"{where}: time '{text}' is out of range (00:00 to 24:00)")
    return h * 60 + m


def _window(text, where: str) -> Tuple[int, int]:
    if not isinstance(text, str) or text.count('-') != 1:
        raise ValueError(f"{where}: window '{text}' must look like 'HH:MM-HH:MM'")
    a, b = text.split('-')
    start, end = _minutes(a, where), _minutes(b, where)
    if start == _DAY_MIN:
        raise ValueError(f"{where}: a window cannot open at 24:00")
    if start == end:
        raise ValueError(f"{where}: window '{text}' has the same open and close time")
    return start, end


def _windows(value, where: str) -> List[Tuple[int, int]]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError(f"{where}: expected a window string or a non-empty list of windows")
    return [_window(v, where) for v in value]


def _weekdays(text) -> List[int]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"'hours' key '{text}' must name days like 'Mon-Fri', 'Mon,Wed,Fri' or 'Sun'")
    out: List[int] = []
    for part in (p.strip() for p in text.split(',')):
        if '-' in part:
            a, b = (x.strip() for x in part.split('-', 1))
            if a not in _DAY_NO or b not in _DAY_NO:
                raise ValueError(f"'hours' key '{text}': unknown day in range '{part}' (use Mon..Sun)")
            first = _DAY_NO[a]
            out += [(first + k) % 7 for k in range((_DAY_NO[b] - first) % 7 + 1)]
        else:
            if part not in _DAY_NO:
                raise ValueError(f"'hours' key '{text}': unknown day '{part}' (use Mon..Sun)")
            out.append(_DAY_NO[part])
    return out


def _date(value, where: str) -> dt.date:
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError as e:
        raise ValueError(f"{where}: '{value}' is not an ISO date (YYYY-MM-DD)") from e


class TradingHours:
    """one validated schedule; UTC intervals are worked out per local date when first asked for"""

    def __init__(self, spec: dict) -> None:
        if not isinstance(spec, dict):
            raise ValueError('trading hours must be a dict or None')
        extra = set(spec) - _KEYS
        if extra:
            raise ValueError(f"trading hours: unknown key(s) {sorted(extra)}; allowed keys are {sorted(_KEYS)}")
        tz = spec.get('timezone')
        if not isinstance(tz, str) or not tz:
            raise ValueError("trading hours: 'timezone' is required and must be an IANA name such as "
                             "'America/New_York'")
        try:
            self.timezone = ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError(f"trading hours: unknown timezone '{tz}'") from e
        hours = spec.get('hours')
        if not isinstance(hours, dict) or not hours:
            raise ValueError("trading hours: 'hours' must be a non-empty dict of day spec -> window(s)")
        self.weekday_windows: Dict[int, List[Tuple[int, int]]] = {}
        for days, value in hours.items():
            w = _windows(value, f"'hours' entry '{days}'")
            for d in _weekdays(days):
                if d in self.weekday_windows:
                    raise ValueError(f"trading hours: {_DAYS[d]} is listed more than once in 'hours'")
                self.weekday_windows[d] = w
        closed = spec.get('closed') or []
        if not isinstance(closed, (list, tuple)):
            raise ValueError("trading hours: 'closed' must be a list of ISO dates")
        self.closed = frozenset(_date(c, "'closed'") for c in closed)
        overrides = spec.get('overrides') or {}
        if not isinstance(overrides, dict):
            raise ValueError("trading hours: 'overrides' must be a dict of ISO date -> window(s)")
        self.overrides = {_date(k, "'overrides'"): _windows(v, f"'overrides' entry '{k}'")
                          for k, v in overrides.items()}
        self._by_day: Dict[dt.date, List[Tuple[int, int]]] = {}

    def _day_windows(self, day: dt.date) -> List[Tuple[int, int]]:
        if day in self.closed:
            return []
        if day in self.overrides:
            return self.overrides[day]
        return self.weekday_windows.get(day.weekday(), [])

    def _ms(self, day: dt.date, minutes: int) -> int:
        more, minutes = divmod(minutes, _DAY_MIN)
        day = day + dt.timedelta(days=more)
        local = dt.datetime(day.year, day.month, day.day, minutes // 60, minutes % 60, tzinfo=self.timezone)
        return int(local.timestamp() * 1000)

    def _local_day(self, ts: int) -> dt.date:
        return dt.datetime.fromtimestamp(ts / 1000, self.timezone).date()

    def _intervals(self, day: dt.date) -> List[Tuple[int, int]]:
        got = self._by_day.get(day)
        if got is None:
            got = []
            for start, end in self._day_windows(day):
                end_day = day if end > start else day + dt.timedelta(days=1)
                got.append((self._ms(day, start), self._ms(end_day, end)))
            self._by_day[day] = got
        return got

    def contains(self, timestamp: int) -> bool:
        ts = int(timestamp)
        today = self._local_day(ts)
        return any(a <= ts < b for d in (today - dt.timedelta(days=1), today) for a, b in self._intervals(d))

    def mask(self, timestamps: np.ndarray) -> np.ndarray:
        ts = np.asarray(timestamps, dtype=np.int64)
        if len(ts) == 0:
            return np.zeros(0, dtype=bool)
        day = self._local_day(int(ts.min())) - dt.timedelta(days=1)
        last = self._local_day(int(ts.max()))
        spans = []
        while day <= last:
            spans += self._intervals(day)
            day += dt.timedelta(days=1)
        spans.sort()
        merged: List[List[int]] = []
        for a, b in spans:
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        if not merged:
            return np.zeros(len(ts), dtype=bool)
        starts = np.array([m[0] for m in merged], dtype=np.int64)
        ends = np.array([m[1] for m in merged], dtype=np.int64)
        k = np.searchsorted(starts, ts, side='right') - 1
        return (k >= 0) & (ts < ends[np.maximum(k, 0)])

    def filter_candles(self, candles: np.ndarray) -> np.ndarray:
        if len(candles) == 0:
            return candles
        return candles[self.mask(np.asarray(candles[:, 0], dtype=np.int64))]


_schedules: Dict[str, TradingHours] = {}


def get_schedule(spec: TradingHoursSpec) -> Optional[TradingHours]:
    """the validated schedule of a spec, cached by its value; None without a spec"""
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise ValueError('trading hours must be a dict or None')
    key = json.dumps(spec, sort_keys=True, default=str)
    if key not in _schedules:
        _schedules[key] = TradingHours(spec)
    return _schedules[key]


def is_in_trading_hours(timestamp: int, spec: TradingHoursSpec) -> bool:
    schedule = get_schedule(spec)
    return True if schedule is None else schedule.contains(timestamp)


def filter_candles(candles: np.ndarray, spec: TradingHoursSpec) -> np.ndarray:
    schedule = get_schedule(spec)
    return candles if schedule is None else schedule.filter_candles(candles)
