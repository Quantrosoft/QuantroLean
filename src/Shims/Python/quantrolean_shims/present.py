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
"""present.py: what pandas takes for "now", "today" and a bare time of day such as "09:15", on the simulated clock.

pandas reads the computer's clock in native code, which simclock.py does not reach: without this a program that asks Timestamp.now() in a run over 2024
gets the day the run is made on, and bars["time"] == "09:15" compares with a morning years later. numpy's datetime64("now") stays the real one."""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd

WORDS = re.compile(r"\s*(now|today)\s*$", re.I)
CLOCK = re.compile(r"\s*\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s*(?:[ap]\.?m\.?)?\s*$", re.I)


def now(tz=None) -> pd.Timestamp:
    """as Timestamp.now(): the wall clock of the program's computer without a zone, the zone's own with one"""
    return pd.Timestamp(dt.datetime.now(pd.Timestamp(0, tz=tz).tzinfo if isinstance(tz, str) else tz))


def dated(value, tz=None, utc=False):
    """a word or a time of day as a moment of the simulated day; anything else as it is"""
    if not isinstance(value, str) or len(value) > 24:
        return value
    if WORDS.match(value):
        return now("UTC") if utc and tz is None else now(tz)
    return f"{now(tz):%Y-%m-%d} {value.strip()}" if CLOCK.match(value) else value


def _moment(value, utc):
    got = dated(value, None, utc)
    return value if got is value else pd.Timestamp(got)


def _dated_all(arg, utc):
    if isinstance(arg, str):
        return dated(arg, None, utc)
    if isinstance(arg, (list, tuple)) and arg and isinstance(arg[0], str) and dated(arg[0]) is not arg[0]:
        return [_moment(v, utc) for v in arg]
    if isinstance(arg, (pd.Series, pd.Index)) and arg.dtype == object and len(arg):
        first = next((v for v in arg if isinstance(v, str)), None)
        if first is not None and dated(first) is not first:
            return arg.map(lambda v: _moment(v, utc))
    return arg


def install() -> None:
    """after simclock.install()"""
    stamp, make, read = pd.Timestamp, pd.Timestamp.__new__, pd.to_datetime
    where = pd.DatetimeIndex._parse_with_reso

    def new(cls, *a, **k):
        first = a[0] if a else k.get("ts_input")
        if isinstance(first, str):
            zone = k.get("tz", k.get("tzinfo"))
            got = dated(first, zone)
            if got is not first:
                if not isinstance(got, str):
                    return got
                a, k = (got, *a[1:]), {n: v for n, v in k.items() if n != "ts_input"}
        return make(cls, *a, **k)

    def to_datetime(arg, errors="raise", dayfirst=False, yearfirst=False, utc=False, format=None, *a, **k):      # noqa: A002 - pandas' own names
        return read(arg if format is not None else _dated_all(arg, utc), errors, dayfirst, yearfirst, utc, format, *a, **k)

    stamp.__new__ = staticmethod(new)
    stamp.now = classmethod(lambda cls, tz=None: now(tz))
    stamp.today = classmethod(lambda cls, tz=None: now(tz))
    stamp.utcnow = classmethod(lambda cls: now("UTC"))
    stamp.fromtimestamp = classmethod(lambda cls, ts, tz=None: cls(dt.datetime.fromtimestamp(ts, pd.Timestamp(0, tz=tz).tzinfo if isinstance(tz, str) else tz)))
    pd.to_datetime = pd.core.tools.datetimes.to_datetime = to_datetime
    pd.DatetimeIndex._parse_with_reso = lambda self, label: where(self, str(dated(label, self.tz)))
