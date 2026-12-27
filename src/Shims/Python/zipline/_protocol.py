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
"""zipline._protocol: BarData, the data object handle_data and scheduled functions get.

[ZIP-BARDATA-SHAPES] current(asset, field) -> scalar; current(asset, [fields]) -> Series by field named after the
asset's symbol; current([assets], field) -> Series by asset named after the field; current([assets], [fields]) ->
DataFrame (assets x fields). history(asset, field) -> Series by time; history([assets], field) -> DataFrame (time x
assets); history(asset or [assets], [fields]) -> DataFrame with the index (date for "1d" / date_time, asset) and
the columns named "fields". The object is no mapping: subscripting, len, iteration and `in` raise TypeError with the
engine's type name."""
import os
from collections.abc import Iterable

import numpy as np
import pandas as pd

from .assets._assets import Asset
from .assets.continuous_futures import ContinuousFuture

_TYPE_NAME = "zipline._protocol.BarData"


def _is_iterable(x):
    return isinstance(x, Iterable) and not isinstance(x, str)


def _many(x):
    """[ZIP-SEQ] probe 18: an iterable argument (assets or fields) is read with len() and then x[0], x[1] ... - a
    generator or an object with __iter__ only ends in TypeError "object of type '...' has no len()", a set in
    "'set' object is not subscriptable", a dict in KeyError 0; a tuple, numpy array, pandas Index / Series are read
    as a list."""
    return [x[i] for i in range(len(x))]


# os._exit takes a C int: 0xC0000005 as a signed 32-bit value; Windows reports it as 3221225477 (measured, probe 17)
_ACCESS_VIOLATION = 0xC0000005 - (1 << 32)


def _die_on_str(asset):
    """[ZIP-STR-CRASH] probe 17: the original's process dies on can_trade("AAA") and on is_stale("AAA") - no
    traceback, no further output, exit code 3221225477 (0xC0000005, an access violation in its compiled code). The
    shim ends the process the same way: os._exit drops what is still buffered, as the crash does."""
    if isinstance(asset, str):
        os._exit(_ACCESS_VIOLATION)


def _die_on_field(field):
    """[ZIP-FIELD-CRASH] probe 18: a field that is no str ends the process as [ZIP-STR-CRASH] does - a number,
    None, a bound pipeline column, an object with __len__ / __getitem__ only (not iterable), and each byte of a
    bytes field (bytes is iterable: its items are ints), in current and in history"""
    if not isinstance(field, str):
        os._exit(_ACCESS_VIOLATION)


def _die_on_asset(asset):
    """[ZIP-ASSET-CRASH] probe 18: one asset argument that is neither an Asset nor a str ends the process as
    [ZIP-STR-CRASH] does - a number, None, an object with __len__ / __getitem__ only - in current, history,
    can_trade and is_stale. A str keeps its own outcome ([ZIP-STR-ASSET], [ZIP-STR-CRASH]); a ContinuousFuture is
    not measured and keeps the shim's outcome."""
    if not isinstance(asset, (Asset, str, ContinuousFuture)):
        os._exit(_ACCESS_VIOLATION)


class check_parameters:
    def __init__(self, keyword_names, types):
        self.keyword_names = keyword_names
        self.types = types

    def __call__(self, func):
        return func


class BarData:
    """what an algorithm reads for the current simulation time"""

    def __init__(self, data_portal, simulation_dt_func, data_frequency, trading_calendar, restrictions,
                 universe_func=None):
        object.__setattr__(self, "data_portal", data_portal)
        object.__setattr__(self, "simulation_dt_func", simulation_dt_func)
        object.__setattr__(self, "data_frequency", data_frequency)
        object.__setattr__(self, "_views", {})
        object.__setattr__(self, "_daily_mode", data_frequency == "daily")
        object.__setattr__(self, "_universe_func", universe_func)
        object.__setattr__(self, "_last_calculated_universe", None)
        object.__setattr__(self, "_universe_last_updated_at", None)
        object.__setattr__(self, "_adjust_minutes", False)
        object.__setattr__(self, "_trading_calendar", trading_calendar)
        object.__setattr__(self, "_is_restricted", restrictions.is_restricted)

    # ------------------------------------------------------------ not a mapping
    def __getitem__(self, key):
        raise TypeError(f"'{_TYPE_NAME}' object is not subscriptable")

    def __len__(self):
        raise TypeError(f"object of type '{_TYPE_NAME}' has no len()")

    def __iter__(self):
        raise TypeError(f"'{_TYPE_NAME}' object is not iterable")

    def __contains__(self, key):
        raise TypeError(f"argument of type '{_TYPE_NAME}' is not iterable")

    def __getattr__(self, name):
        raise AttributeError(f"'{_TYPE_NAME}' object has no attribute '{name}'")

    def __setattr__(self, name, value):
        if name in type(self).__dict__ or name in self.__dict__:
            object.__setattr__(self, name, value)
            return
        raise AttributeError(f"'{_TYPE_NAME}' object has no attribute '{name}'")

    # ------------------------------------------------------------ time
    @property
    def current_dt(self):
        return self.simulation_dt_func()

    @property
    def current_session(self):
        return self._trading_calendar.minute_to_session(self.simulation_dt_func(), direction="next")

    @property
    def current_session_minutes(self):
        return self._trading_calendar.session_minutes(self.current_session)

    @property
    def fetcher_assets(self):
        return []

    def _spot_dt(self):
        """the time the spot values are read for: a minute run before the open reads the minute before"""
        dt = self.simulation_dt_func()
        if not self._daily_mode and self._adjust_minutes:
            return self._trading_calendar.previous_minute(dt)
        return dt

    # ------------------------------------------------------------ current
    def _spot(self, asset, field):
        if isinstance(asset, str):
            # [ZIP-STR-ASSET] probe 17: current("AAA", f) is nan for every field (price, close, volume, last_traded,
            # open) and for an unknown symbol alike; current("AAA", [f, g]) ends in AttributeError "'str' object has no
            # attribute 'symbol'" (the Series' name in current), current(["AAA", "BBB"], f) is a Series of nan
            return np.nan
        if not isinstance(asset, Asset):
            raise TypeError("Expected an Asset, got {}".format(type(asset).__name__))
        return self.data_portal.get_spot_value(asset, field, self._spot_dt(), self.data_frequency)

    def current(self, assets, fields):
        multiple_assets = _is_iterable(assets)
        multiple_fields = _is_iterable(fields)
        if not multiple_assets:
            asset = assets
            _die_on_asset(asset)
            if not multiple_fields:
                _die_on_field(fields)
                return self._spot(asset, fields)
            fields = _many(fields)
            for f in fields:
                _die_on_field(f)
            return pd.Series(data={f: self._spot(asset, f) for f in fields}, index=fields, name=asset.symbol)
        assets = _many(assets)
        if not multiple_fields:
            field = fields
            _die_on_field(field)
            return pd.Series(data=[self._spot(a, field) for a in assets], index=assets, name=field)
        fields = _many(fields)
        for f in fields:
            _die_on_field(f)
        if not fields:
            # probe 18: current([a, b], []) is an empty frame without the assets as index
            return pd.DataFrame()
        data = {f: [self._spot(a, f) for a in assets] for f in fields}
        return pd.DataFrame(data, index=assets, columns=fields)

    # ------------------------------------------------------------ can_trade / is_stale
    def _can_trade_for_asset(self, asset, dt):
        if self._is_restricted(asset, dt):
            return False
        session = self._trading_calendar.minute_to_session(dt, "next") if not self._daily_mode else \
            pd.Timestamp(dt).tz_localize(None).normalize() if pd.Timestamp(dt).tzinfo else pd.Timestamp(dt).normalize()
        if not asset.is_alive_for_session(session):
            return False
        if not self._daily_mode and not self._trading_calendar.is_open_on_minute(dt):
            return False
        price = self.data_portal.get_spot_value(asset, "price", self._spot_dt(), self.data_frequency)
        return not (price != price)

    def can_trade(self, assets):
        dt = self.simulation_dt_func()
        if _is_iterable(assets):
            assets = _many(assets)
            return pd.Series(data=[self._can_trade_for_asset(a, dt) for a in assets], index=assets, dtype=bool)
        _die_on_str(assets)
        _die_on_asset(assets)
        return self._can_trade_for_asset(assets, dt)

    def _is_stale_for_asset(self, asset, dt):
        session = pd.Timestamp(dt).tz_localize(None).normalize() if self._daily_mode else \
            self._trading_calendar.minute_to_session(dt, "next")
        if not asset.is_alive_for_session(session):
            return False
        current_volume = self.data_portal.get_spot_value(asset, "volume", self._spot_dt(), self.data_frequency)
        if current_volume > 0:
            return False
        last_traded = self.data_portal.get_spot_value(asset, "last_traded", self._spot_dt(), self.data_frequency)
        return not pd.isnull(last_traded)

    def is_stale(self, assets):
        dt = self.simulation_dt_func()
        if _is_iterable(assets):
            assets = _many(assets)
            # probe 18: is_stale([]) is Series([], dtype: object) (can_trade([]): dtype bool); with assets the
            # values are bool either way
            return pd.Series(data=[self._is_stale_for_asset(a, dt) for a in assets], index=assets,
                             dtype=bool if assets else object)
        _die_on_str(assets)
        _die_on_asset(assets)
        return self._is_stale_for_asset(assets, dt)

    # ------------------------------------------------------------ history
    def _history_dt(self):
        dt = self.simulation_dt_func()
        if not self._daily_mode and self._adjust_minutes:
            return self._trading_calendar.previous_minute(dt)
        return dt

    def history(self, assets, fields, bar_count, frequency):
        dt = self._history_dt()
        if self._daily_mode and frequency == "1m":
            self._trading_calendar._trading_minute(dt.normalize() if dt.tzinfo is None else
                                                   pd.Timestamp(dt).normalize())
        single_asset = not _is_iterable(assets)
        single_field = not _is_iterable(fields)
        if single_asset:
            _die_on_asset(assets)
        # [ZIP-STR-ASSET] probe 17: history("AAA", ...) takes the str as a sequence of assets -> int('A') fails
        asset_list = list(assets) if isinstance(assets, str) else [assets] if single_asset else _many(assets)
        if single_field:
            _die_on_field(fields)
        else:
            fields = _many(fields)
            for f in fields:
                _die_on_field(f)
            if not fields:
                # probe 18: history(asset, [], ...) ends in pandas' "No objects to concatenate"
                pd.concat([])
        df_dt = dt if not self._daily_mode else pd.Timestamp(dt).tz_localize(None).normalize() \
            if pd.Timestamp(dt).tzinfo is not None else pd.Timestamp(dt).normalize()
        if single_field:
            df = self.data_portal.get_history_window(asset_list, df_dt, bar_count, frequency, fields,
                                                     self.data_frequency)
            if single_asset:
                return df[assets]
            return df
        fields = list(fields)
        frames = {f: self.data_portal.get_history_window(asset_list, df_dt, bar_count, frequency, f,
                                                         self.data_frequency) for f in fields}
        out = stacked(frames, fields)
        # [ZIP-HIST-INDEX] probe 18 (daily bars, "1d"): the time level is "date"; probe 10 (minute bars): "date_time"
        out.index = out.index.set_names(["date" if frequency == "1d" else "date_time", None])
        out.columns.name = "fields"
        return out

    @property
    def _get_universe(self):
        return self._universe_func() if self._universe_func is not None else []


def stacked(frames: dict, fields: list) -> pd.DataFrame:
    """the tables of the fields (time by asset) as one: a row for each time and asset, a column for each field"""
    first = frames[fields[0]]
    index, columns = first.index, first.columns
    if not (len(index) and len(columns) and index.is_unique and columns.is_unique and len(set(fields)) == len(fields)
            and all(f.shape == first.shape and f.index.equals(index) and all(d == np.float64 for d in f.dtypes) for f in frames.values())):
        return pd.DataFrame({f: frames[f].stack(future_stack=True) for f in fields}, columns=fields)
    codes = [np.repeat(np.arange(len(index)), len(columns)), np.tile(np.arange(len(columns)), len(index))]
    rows = pd.MultiIndex(levels=[index, columns], codes=codes, names=[index.name, columns.name], verify_integrity=False)
    return pd.DataFrame(np.column_stack([frames[f].to_numpy().ravel() for f in fields]), index=rows, columns=fields)


def handle_non_market_minutes(bar_data):
    class _Ctx:
        def __enter__(self_):
            object.__setattr__(bar_data, "_adjust_minutes", True)

        def __exit__(self_, *exc):
            object.__setattr__(bar_data, "_adjust_minutes", False)
    return _Ctx()

