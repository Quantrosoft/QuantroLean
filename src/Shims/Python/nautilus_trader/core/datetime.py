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
"""nautilus_trader.core.datetime: the nanosecond / timestamp helpers (UTC everywhere; a naive time counts as UTC)"""
import datetime as _dt

import pandas as pd
import pytz

__all__ = ["as_utc_index", "as_utc_timestamp", "dt_to_unix_nanos", "ensure_pydatetime_utc", "format_iso8601",
           "format_optional_iso8601", "is_datetime64_ns_dtype", "is_datetime_utc", "is_tz_aware", "is_tz_naive",
           "max_date", "maybe_dt_to_unix_nanos", "maybe_unix_nanos_to_dt", "micros_to_nanos", "millis_to_nanos",
           "min_date", "nanos_to_micros", "nanos_to_millis", "nanos_to_secs", "pd", "pytz", "secs_to_millis",
           "secs_to_nanos", "time_object_to_dt", "unix_nanos_to_dt", "unix_nanos_to_iso8601"]

_NANOS_PER_SEC = 1_000_000_000


def secs_to_nanos(secs: float) -> int:
    return int(round(secs * _NANOS_PER_SEC))


def secs_to_millis(secs: float) -> int:
    return int(round(secs * 1_000))


def millis_to_nanos(millis: float) -> int:
    return int(round(millis * 1_000_000))


def micros_to_nanos(micros: float) -> int:
    return int(round(micros * 1_000))


def nanos_to_secs(nanos: int) -> float:
    return nanos / _NANOS_PER_SEC


def nanos_to_millis(nanos: int) -> int:
    return nanos // 1_000_000


def nanos_to_micros(nanos: int) -> int:
    return nanos // 1_000


def unix_nanos_to_dt(nanos: int) -> pd.Timestamp:
    return pd.Timestamp(int(nanos), unit="ns", tz="UTC")


def maybe_unix_nanos_to_dt(nanos):
    return None if nanos is None else unix_nanos_to_dt(nanos)


def as_utc_timestamp(timestamp) -> pd.Timestamp:
    ts = pd.Timestamp(timestamp)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def dt_to_unix_nanos(dt) -> int:
    return int(as_utc_timestamp(dt).value)


def maybe_dt_to_unix_nanos(dt):
    return None if dt is None else dt_to_unix_nanos(dt)


def _iso(ts: pd.Timestamp, nanos_precision: bool = True) -> str:
    ts = as_utc_timestamp(ts)
    base = ts.strftime("%Y-%m-%dT%H:%M:%S")
    if nanos_precision:
        return f"{base}.{ts.microsecond * 1000 + ts.nanosecond:09d}Z"
    return f"{base}.{ts.microsecond // 1000:03d}Z"


def unix_nanos_to_iso8601(unix_nanos: int, nanos_precision: bool = True) -> str:
    return _iso(unix_nanos_to_dt(unix_nanos), nanos_precision)


def format_iso8601(dt, nanos_precision: bool = True) -> str:
    return _iso(dt, nanos_precision)


def format_optional_iso8601(dt, nanos_precision: bool = True):
    return None if dt is None else format_iso8601(dt, nanos_precision)


def time_object_to_dt(time_object):
    if time_object is None:
        return None
    if isinstance(time_object, int) and not isinstance(time_object, bool):
        return unix_nanos_to_dt(time_object)
    return as_utc_timestamp(time_object)


def is_datetime_utc(dt) -> bool:
    return dt.tzinfo is not None and dt.utcoffset() == _dt.timedelta(0)


def is_tz_aware(time_object) -> bool:
    if isinstance(time_object, (pd.DataFrame, pd.Series)):
        idx = time_object.index
        return getattr(idx, "tz", None) is not None
    return getattr(time_object, "tzinfo", None) is not None


def is_tz_naive(time_object) -> bool:
    return not is_tz_aware(time_object)


def is_datetime64_ns_dtype(obj) -> bool:
    return str(getattr(obj, "dtype", "")).startswith("datetime64[ns")


def as_utc_index(data):
    if data.empty:
        return data
    data = data.copy()
    idx = data.index
    data.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    return data


def ensure_pydatetime_utc(timestamp):
    if timestamp is None:
        return None
    return as_utc_timestamp(timestamp).to_pydatetime()


def max_date(date1=None, date2=None):
    if date1 is None:
        return date2
    if date2 is None:
        return date1
    return max(as_utc_timestamp(date1), as_utc_timestamp(date2))


def min_date(date1=None, date2=None):
    if date1 is None:
        return date2
    if date2 is None:
        return date1
    return min(as_utc_timestamp(date1), as_utc_timestamp(date2))
