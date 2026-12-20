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
"""zipline.data.bundles.core: the bundle registry, ingest and load.

The shim keeps an ingested bundle in the process (the writers below fill in-memory readers); an ingest call
records the bundle under its name, a load returns its readers. Prices are stored as the bcolz writers of the
reference store them: uint32 thousandths, rint(price * 1000); 0 and nan read back as nan, volume truncated."""
import os
import warnings
from collections import namedtuple
from types import MappingProxyType

import numpy as np
import pandas as pd

try:
    import click
    _ClickException = click.ClickException
except ImportError:  # the shim without click: the same message and exit code
    class _ClickException(Exception):
        exit_code = 1

        def __init__(self, message):
            super().__init__(message)
            self.message = message

from ...utils.calendar_utils import get_calendar
from ..bar_reader import NoDataOnDate, NoDataBeforeDate, NoDataAfterDate  # noqa: F401
from ...assets.assets import AssetFinder

RegisteredBundle = namedtuple("RegisteredBundle", ["calendar_name", "start_session", "end_session",
                                                   "minutes_per_day", "ingest", "create_writers"])
BundleData = namedtuple("BundleData", "asset_finder equity_minute_bar_reader equity_daily_bar_reader "
                                      "adjustment_reader")


class UnknownBundle(_ClickException, LookupError):
    """Raised if no bundle with the given name was registered."""

    exit_code = 1

    def __init__(self, name):
        super().__init__("No bundle registered with the name %r" % name)
        self.name = name

    def __str__(self):
        return self.message


class BadClean(_ClickException, ValueError):
    def __init__(self, before, after, keep_last):
        super().__init__("Cannot pass a combination of `before` and `after` with `keep_last`. Must pass one. "
                         "Got: before=%r, after=%r, keep_last=%r\n" % (before, after, keep_last))

    def __str__(self):
        return self.message


_bundles = {}
_ingested = {}
bundles = MappingProxyType(_bundles)

OHLC = ("open", "high", "low", "close")


def _to_uint_prices(values):
    v = np.asarray(values, dtype=np.float64)
    bad = ~np.isfinite(v) | (v < 0) | (np.rint(v * 1000) > np.iinfo(np.uint32).max)
    out = np.where(bad, 0.0, np.rint(np.where(bad, 0.0, v) * 1000))
    return out.astype(np.uint32), int(bad.sum() - np.isnan(v).sum())


def _to_uint_volume(values):
    v = np.asarray(values, dtype=np.float64)
    bad = ~np.isfinite(v) | (v < 0) | (v > np.iinfo(np.uint32).max)
    return np.where(bad, 0.0, v).astype(np.uint32)


def _naive_day(ts):
    t = pd.Timestamp(ts)
    if t.tzinfo is not None:
        t = t.tz_convert(None)
    return t.normalize()


def sessions_index(cal, first, last):
    """the reader's sessions as the reference prints them: DatetimeIndex with freq 'C'"""
    sessions = cal.sessions_in_range(first, last)
    if not len(sessions):
        return pd.DatetimeIndex([], dtype="datetime64[ns]")
    days = pd.date_range(sessions[0], sessions[-1], freq="D")
    holidays = days[(days.dayofweek < 5) & ~days.isin(sessions)]
    freq = pd.offsets.CustomBusinessDay(holidays=list(holidays))
    try:
        return pd.DatetimeIndex(sessions.values, freq=freq)
    except ValueError:
        return pd.DatetimeIndex(sessions.values)


class _Store:
    """the data of one bundle"""

    def __init__(self, cal):
        self.calendar = cal
        self.asset_finder = AssetFinder()
        self.daily = {}
        self.minute = {}
        self.daily_sessions = pd.DatetimeIndex([])


class AssetDBWriter:
    def __init__(self, store):
        self._store = store

    def write(self, equities=None, futures=None, exchanges=None, root_symbols=None,
              equity_supplementary_mappings=None, chunk_size=None):
        finder = self._store.asset_finder
        finder._add_exchanges(exchanges)
        finder._add_equities(equities)
        finder._add_futures(futures)

    def write_direct(self, equities=None, equity_symbol_mappings=None, equity_supplementary_mappings=None,
                     futures=None, exchanges=None, root_symbols=None, chunk_size=None):
        self.write(equities=equities, futures=futures, exchanges=exchanges)

    def init_db(self, txn=None):
        return None


def winsorise_uint32(df, invalid_data_behavior, column, *columns):
    """[ZIP-UINT32] count the values a uint32 column cannot hold (nan, negative, above the maximum; prices
    after the x1000 scaling) and warn / raise with the rows that hold them (probe 16)"""
    names = [c for c in (column,) + columns if c in df]
    if not names or invalid_data_behavior == "ignore":
        return df
    vals = df[names].astype(np.float64).values.copy()
    for j, c in enumerate(names):
        if c in OHLC:
            vals[:, j] = vals[:, j] * 1000
    with np.errstate(invalid="ignore"):
        bad = ~(vals >= 0) | (vals > np.iinfo(np.uint32).max)
    n = int(bad.sum())
    if n:
        msg = "Ignoring %d values because they are out of bounds for uint32:\n%s" % (n, df[bad.any(axis=1)])
        if invalid_data_behavior == "raise":
            raise ValueError(msg)
        warnings.warn(msg, stacklevel=2)
    return df


class BcolzDailyBarWriter:
    def __init__(self, store, start_session=None, end_session=None):
        self._store = store
        self._calendar = store.calendar
        self._start_session = start_session
        self._end_session = end_session

    def write(self, data, assets=None, show_progress=False, invalid_data_behavior="warn"):
        firsts, lasts = [], []
        for sid, frame in data:
            frame = pd.DataFrame(frame)
            idx = pd.DatetimeIndex([_naive_day(t) for t in frame.index])
            raw_data = frame
            winsorise_uint32(raw_data, invalid_data_behavior, "volume", *OHLC)
            cols = {}
            for f in OHLC:
                cols[f] = _to_uint_prices(frame[f].values if f in frame else np.full(len(frame), np.nan))[0]
            cols["volume"] = _to_uint_volume(frame["volume"].values if "volume" in frame else np.zeros(len(frame)))
            self._store.daily[int(sid)] = pd.DataFrame(cols, index=idx)
            if len(idx):
                firsts.append(idx[0])
                lasts.append(idx[-1])
        if firsts:
            self._store.daily_sessions = sessions_index(self._calendar, min(firsts), max(lasts))
        return None

    def write_csvs(self, asset_map, show_progress=False, invalid_data_behavior="warn"):
        def gen():
            for sid, path in asset_map.items():
                yield sid, pd.read_csv(path, parse_dates=["day"], index_col="day")
        return self.write(gen(), show_progress=show_progress, invalid_data_behavior=invalid_data_behavior)


class BcolzMinuteBarWriter:
    def __init__(self, store=None, rootdir=None, calendar=None, start_session=None, end_session=None,
                 minutes_per_day=390, default_ohlc_ratio=1000, ohlc_ratios_per_sid=None,
                 expectedlen=None, write_metadata=True):
        self._store = store
        self._minutes_per_day = minutes_per_day

    def write(self, data, show_progress=False, invalid_data_behavior="warn"):
        for sid, frame in data:
            self.write_sid(sid, frame, invalid_data_behavior=invalid_data_behavior)

    def write_sid(self, sid, df, invalid_data_behavior="warn"):
        frame = pd.DataFrame(df)
        idx = pd.DatetimeIndex(frame.index)
        idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
        cols = {}
        for f in OHLC:
            cols[f] = _to_uint_prices(frame[f].values if f in frame else np.full(len(frame), np.nan))[0]
        cols["volume"] = _to_uint_volume(frame["volume"].values if "volume" in frame else np.zeros(len(frame)))
        new = pd.DataFrame(cols, index=idx)
        old = self._store.minute.get(int(sid))
        if old is not None and len(old):
            new = pd.concat([old, new])
            new = new[~new.index.duplicated(keep="last")].sort_index()
        self._store.minute[int(sid)] = new

    def last_date_in_output_for_sid(self, sid):
        m = self._store.minute.get(int(sid))
        return pd.NaT if m is None or not len(m) else m.index[-1].tz_convert(None).normalize()

    def set_sid_attrs(self, sid, **kwargs):
        return None


class SQLiteAdjustmentWriter:
    def __init__(self, store=None, equity_daily_bar_reader=None, overwrite=False):
        self._store = store

    def write(self, splits=None, mergers=None, dividends=None, stock_dividends=None):
        return None

    def calc_dividend_ratios(self, dividends):
        return pd.DataFrame()

    def close(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class SQLiteAdjustmentReader:
    """no splits, mergers or dividends: the shim's bundles carry none"""

    def __init__(self, conn=None):
        self.conn = conn

    def load_adjustments(self, columns, dates, sids, should_include_splits, should_include_mergers,
                         should_include_dividends, adjustment_type):
        return {}

    def load_pricing_adjustments(self, columns, dates, assets):
        return [{} for _ in columns]

    def get_adjustments_for_sid(self, table_name, sid):
        return []

    def get_dividends_with_ex_date(self, assets, date, asset_finder):
        return []

    def get_stock_dividends_with_ex_date(self, assets, date, asset_finder):
        return []

    def unpack_db_to_component_dfs(self, convert_dates=False):
        return {}


def register(name, f=None, calendar_name="NYSE", start_session=None, end_session=None, minutes_per_day=390,
             create_writers=True):
    if name in _bundles:
        warnings.warn("Overwriting bundle with name %r" % name, stacklevel=3)
    if f is None:
        def decorator(fn):
            register(name, fn, calendar_name, start_session, end_session, minutes_per_day, create_writers)
            return fn
        return decorator
    _bundles[name] = RegisteredBundle(calendar_name=calendar_name, start_session=start_session,
                                      end_session=end_session, minutes_per_day=minutes_per_day, ingest=f,
                                      create_writers=create_writers)
    return f


def unregister(name):
    try:
        del _bundles[name]
    except KeyError:
        raise UnknownBundle(name)


def ingest(name, environ=os.environ, timestamp=None, assets_versions=(), show_progress=False):
    try:
        bundle = _bundles[name]
    except KeyError:
        raise UnknownBundle(name)
    calendar = get_calendar(bundle.calendar_name)
    start_session = bundle.start_session
    end_session = bundle.end_session
    if start_session is None or start_session < calendar.first_session:
        start_session = calendar.first_session
    if end_session is None or end_session > calendar.last_session:
        end_session = calendar.last_session
    store = _Store(calendar)
    asset_db_writer = AssetDBWriter(store)
    daily_bar_writer = BcolzDailyBarWriter(store, start_session, end_session)
    minute_bar_writer = BcolzMinuteBarWriter(store, minutes_per_day=bundle.minutes_per_day)
    adjustment_writer = SQLiteAdjustmentWriter(store)
    output_dir = os.path.join(environ.get("ZIPLINE_ROOT", os.path.expanduser("~/.zipline")), "data", name)
    bundle.ingest(environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
                  start_session, end_session, None, show_progress, output_dir)
    _ingested[name] = (pd.Timestamp.now(tz="UTC"), store)


def load(name, environ=os.environ, timestamp=None):
    if name not in _bundles:
        raise UnknownBundle(name)
    if timestamp is None:
        timestamp = pd.Timestamp.now(tz="UTC")
    got = _ingested.get(name)
    if got is None:
        raise ValueError("no data for bundle {bundle!r} on or before {timestamp}\n"
                         "maybe you need to run: $ zipline ingest -b {bundle}".format(bundle=name,
                                                                                      timestamp=timestamp))
    store = got[1]
    from ..bcolz_daily_bars import BcolzDailyBarReader
    from ..bcolz_minute_bars import BcolzMinuteBarReader
    return BundleData(asset_finder=store.asset_finder,
                      equity_minute_bar_reader=BcolzMinuteBarReader(store),
                      equity_daily_bar_reader=BcolzDailyBarReader(store),
                      adjustment_reader=SQLiteAdjustmentReader())


def ingestions_for_bundle(bundle, environ=None):
    got = _ingested.get(bundle)
    return [] if got is None else [got[0]]


def clean(name, before=None, after=None, keep_last=None, environ=os.environ):
    if (before is not None or after is not None) and keep_last is not None:
        raise BadClean(before, after, keep_last)
    if name not in _bundles:
        raise UnknownBundle(name)
    return set()


def to_bundle_ingest_dirname(ts):
    return ts.isoformat().replace(":", ";")


def from_bundle_ingest_dirname(cs):
    return pd.Timestamp(cs.replace(";", ":"))


def asset_db_path(bundle_name, timestr, environ=None, db_version=None):
    return os.path.join("data", bundle_name, timestr, "assets-%d.sqlite" % (db_version or 8))


def minute_equity_path(bundle_name, timestr, environ=None):
    return os.path.join("data", bundle_name, timestr, "minute_equities.bcolz")


def daily_equity_path(bundle_name, timestr, environ=None):
    return os.path.join("data", bundle_name, timestr, "daily_equities.bcolz")


def adjustment_db_path(bundle_name, timestr, environ=None):
    return os.path.join("data", bundle_name, timestr, "adjustments.sqlite")


def cache_path(bundle_name, environ=None):
    return os.path.join("data", bundle_name, ".cache")


def _make_bundle_core():
    return bundles, register, unregister, ingest, load, clean
