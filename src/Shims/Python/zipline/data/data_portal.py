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
"""zipline.data.data_portal: spot values and history windows of a bundle's daily and minute bars.

[ZIP-SPOT] daily: open/high/low/close of the session (nan where none or 0 was written), volume (0 where none),
price = the close, else the last close before it; last_traded = the last session with volume > 0 (NaT before).
minute: the values of the minute; price = the close of the minute, else the close of the last minute with
volume > 0; last_traded = that minute. [ZIP-HISTORY] '1d' windows of completed sessions come from the daily bars;
in a minute run the current session is the aggregate of its minutes so far. A window that starts before the first
written session raises the daily reader's LookupError. 'price' is the close forward filled from before the
window. '1m' in a daily run asks the calendar for minutes around midnight: NotTradingMinuteError."""
import numpy as np
import pandas as pd

from ..assets._assets import Asset
from ..utils.pandas_utils import find_in_sorted_index

BASE_FIELDS = frozenset(["open", "high", "low", "close", "volume", "price", "contract", "sid", "last_traded"])
OHLCV_FIELDS = frozenset(["open", "high", "low", "close", "volume"])
OHLCVP_FIELDS = frozenset(["open", "high", "low", "close", "volume", "price"])
HISTORY_FREQUENCIES = {"1m", "1d"}
DEFAULT_MINUTE_HISTORY_PREFETCH = 1560
DEFAULT_DAILY_HISTORY_PREFETCH = 40


def _utc(dt):
    t = pd.Timestamp(dt)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _naive_day(dt):
    t = pd.Timestamp(dt)
    if t.tzinfo is not None:
        t = t.tz_convert(None)
    return t.normalize()


class _Daily:
    """one sid's daily arrays aligned to the reader's sessions"""

    def __init__(self, frame, sessions):
        raw = frame.reindex(sessions)
        self.present = raw["close"].notna().values
        f = {}
        for col in ("open", "high", "low", "close"):
            v = raw[col].values.astype(np.float64)
            f[col] = np.where((v == 0) | np.isnan(v), np.nan, v / 1000)
            f[col + "_spot"] = np.array([np.nan if (x == 0 or x != x) else int(x) * 0.001 for x in v])
        f["volume"] = raw["volume"].fillna(0).values.astype(np.float64)
        f["price"] = pd.Series(f["close"]).ffill().values
        f["price_spot"] = pd.Series(f["close_spot"]).ffill().values
        self.f = f
        vol = f["volume"]
        idx = np.where(vol > 0, np.arange(len(vol)), -1)
        self.last_traded_pos = np.maximum.accumulate(idx) if len(idx) else idx


class _Minute:
    """one sid's minute arrays (only the written minutes)"""

    def __init__(self, frame):
        self.index = frame.index
        self.ns = frame.index.asi8
        f = {}
        for col in ("open", "high", "low", "close"):
            v = frame[col].values.astype(np.float64)
            f[col] = np.where(v == 0, np.nan, v / 1000)
            f[col + "_spot"] = np.array([np.nan if x == 0 else int(x) * 0.001 for x in v])
        f["volume"] = frame["volume"].values.astype(np.float64)
        self.f = f
        vol = f["volume"]
        idx = np.where(vol > 0, np.arange(len(vol)), -1)
        self.last_traded_pos = np.maximum.accumulate(idx) if len(idx) else idx
        closes = f["close"]
        cidx = np.where(~np.isnan(closes), np.arange(len(closes)), -1)
        self.last_close_pos = np.maximum.accumulate(cidx) if len(cidx) else cidx

    def pos(self, dt_ns):
        """index of the written minute == dt_ns, else -1; and the count of minutes <= dt_ns"""
        k = int(np.searchsorted(self.ns, dt_ns, side="right"))
        return (k - 1 if k and self.ns[k - 1] == dt_ns else -1), k


class DataPortal:
    """the bars an algorithm reads (current / history / can_trade) of one bundle"""

    def __init__(self, asset_finder, trading_calendar, first_trading_day, equity_daily_reader=None,
                 equity_minute_reader=None, future_daily_reader=None, future_minute_reader=None,
                 adjustment_reader=None, last_available_session=None, last_available_minute=None,
                 minute_history_prefetch_length=DEFAULT_MINUTE_HISTORY_PREFETCH,
                 daily_history_prefetch_length=DEFAULT_DAILY_HISTORY_PREFETCH):
        self.asset_finder = asset_finder
        self.trading_calendar = trading_calendar
        self._first_trading_day = first_trading_day
        self._daily_reader = equity_daily_reader
        self._minute_reader = equity_minute_reader
        self._adjustment_reader = adjustment_reader
        self._sessions = equity_daily_reader.sessions if equity_daily_reader is not None else pd.DatetimeIndex([])
        self._daily = {}
        self._minute = {}
        cal = trading_calendar
        self._cal_sessions = cal.sessions
        self._cal_open_ns = cal.opens.values.astype("datetime64[ns]").astype(np.int64)
        self._cal_close_ns = cal.closes.values.astype("datetime64[ns]").astype(np.int64)
        self._at = (None, None)         # [WINDOW-CACHE] (minute, its session)
        self._heads = (None, {})        # (session, what stays the same during it)
        self._places = (None, {})       # (last minute and length of a window, where an asset's minutes stand in it)
        self._columns = {}              # the assets of a window -> its column index

    # ---------------------------------------------------------------- caches
    def _d(self, asset):
        sid = int(asset)
        got = self._daily.get(sid)
        if got is None:
            frame = None if self._daily_reader is None else self._daily_reader._frames.get(sid)
            if frame is None:
                frame = pd.DataFrame(columns=["open", "high", "low", "close", "volume"], dtype=float)
            got = self._daily[sid] = _Daily(frame, self._sessions)
        return got

    def _m(self, asset):
        sid = int(asset)
        got = self._minute.get(sid)
        if got is None:
            frame = None if self._minute_reader is None else self._minute_reader._frames.get(sid)
            if frame is None:
                frame = pd.DataFrame({c: np.array([], dtype=np.uint32) for c in
                                      ("open", "high", "low", "close", "volume")},
                                     index=pd.DatetimeIndex([], tz="UTC"))
            got = self._minute[sid] = _Minute(frame)
        return got

    @property
    def adjustment_reader(self):
        return self._adjustment_reader

    @property
    def last_available_session(self):
        return self._sessions[-1] if len(self._sessions) else None

    @property
    def first_trading_day(self):
        return self._first_trading_day

    # ---------------------------------------------------------------- spot values
    def _session_pos(self, dt):
        day = _naive_day(dt)
        i = int(self._sessions.searchsorted(day))
        if i < len(self._sessions) and self._sessions[i] == day:
            return i
        return None

    def _daily_spot(self, asset, field, dt):
        d = self._d(asset)
        i = self._session_pos(dt)
        if field == "last_traded":
            if i is None:
                day = _naive_day(dt)
                k = int(self._sessions.searchsorted(day, side="right")) - 1
                if k < 0:
                    return pd.NaT
                i = k
            p = d.last_traded_pos[i] if len(d.last_traded_pos) else -1
            return pd.NaT if p < 0 else self._sessions[p]
        if i is None:
            if field == "volume":
                return 0
            if field == "price":
                day = _naive_day(dt)
                k = int(self._sessions.searchsorted(day, side="right")) - 1
                return np.nan if k < 0 else d.f["price_spot"][k]
            return np.nan
        if field == "volume":
            return int(d.f["volume"][i])
        if field == "price":
            return d.f["price_spot"][i]
        return d.f[field + "_spot"][i]

    def _minute_spot(self, asset, field, dt):
        m = self._m(asset)
        ns = _utc(dt).value
        pos, k = m.pos(ns)
        if field == "last_traded":
            p = m.last_traded_pos[k - 1] if k else -1
            return pd.NaT if p < 0 else m.index[p]
        if field == "volume":
            return 0 if pos < 0 else int(m.f["volume"][pos])
        if field == "price":
            v = np.nan if pos < 0 else m.f["close_spot"][pos]
            if v == v:
                return v
            p = m.last_traded_pos[k - 1] if k else -1
            return np.nan if p < 0 else m.f["close_spot"][p]
        return np.nan if pos < 0 else m.f[field + "_spot"][pos]

    def get_spot_value(self, assets, field, dt, data_frequency):
        if field not in BASE_FIELDS:
            raise KeyError("Invalid column: " + str(field))
        single = isinstance(assets, Asset)
        items = [assets] if single else list(assets)
        if data_frequency == "minute":
            out = [self._minute_spot(a, field, dt) for a in items]
        else:
            out = [self._daily_spot(a, field, dt) for a in items]
        return out[0] if single else out

    def get_last_traded_dt(self, asset, dt, data_frequency):
        if data_frequency == "minute":
            return self._minute_spot(asset, "last_traded", dt)
        return self._daily_spot(asset, "last_traded", dt)

    def get_adjusted_value(self, asset, field, dt, perspective_dt, data_frequency, spot_value=None):
        if spot_value is None:
            spot_value = self.get_spot_value(asset, field, dt, data_frequency)
        return spot_value

    def get_adjustments(self, assets, field, dt, perspective_dt):
        return [1.0 for _ in (assets if not isinstance(assets, Asset) else [assets])]

    # ---------------------------------------------------------------- history
    def _daily_window_positions(self, end_session, bar_count):
        """reader positions of the bar_count calendar sessions ending at end_session (LookupError as the
        reference when the first is not a written session)"""
        cal = self.trading_calendar
        ci = int(cal.sessions.searchsorted(end_session))
        start_ci = ci - bar_count + 1
        days = cal.sessions[max(start_ci, 0):ci + 1]
        start = days[0] if len(days) else end_session
        a = find_in_sorted_index(self._sessions, start)
        b = find_in_sorted_index(self._sessions, days[-1])
        return a, b, self._sessions[a:b + 1]

    def _session_at(self, end_dt):
        ns = _utc(end_dt).value
        if ns != self._at[0]:
            self._at = (ns, self.trading_calendar.minute_to_session(_utc(end_dt), "previous"))
        if self._heads[0] is not self._at[1] and self._heads[0] != self._at[1]:
            self._heads = (self._at[1], {})
        return self._at[1], ns

    def _day_so_far(self, asset, session, field, end_ns):
        """open/high/low/close/volume of the minutes of session up to end_ns"""
        m, heads = self._m(asset), self._heads[1]
        a = heads.get(int(asset))
        if a is None:
            open_ns = self._cal_open_ns[int(self._cal_sessions.searchsorted(session))]
            a = heads[int(asset)] = int(np.searchsorted(m.ns, open_ns, side="right"))
        b = int(np.searchsorted(m.ns, end_ns, side="right"))
        if b <= a:
            return 0.0 if field == "volume" else np.nan
        if field == "close":
            p = m.last_close_pos[b - 1]
            return m.f["close"][p] if p >= a else np.nan
        v = m.f[field][a:b]
        if field == "volume":
            return float(v.sum())
        v = v[~np.isnan(v)]
        if not len(v):
            return np.nan
        return v[0] if field == "open" else v.max() if field == "high" else v.min()

    def _finished_sessions(self, asset, session, bar_count, field):
        """[WINDOW-CACHE] (index of the whole window, values of the sessions before this one, position of the last of them)"""
        heads, key = self._heads[1], (int(asset), bar_count, field)
        got = heads.get(key)
        if got is None:
            d = self._d(asset)
            if bar_count > 1:
                prev = self.trading_calendar.sessions[int(self.trading_calendar.sessions.searchsorted(session)) - 1]
                a, b, days = self._daily_window_positions(prev, bar_count - 1)
                vals = d.f[field][a:b + 1]
            else:
                days, vals = pd.DatetimeIndex([]), np.array([], dtype=np.float64)
                b = int(self._sessions.searchsorted(session)) - 1
            idx = days.append(pd.DatetimeIndex([session])) if len(days) else pd.DatetimeIndex([session])
            got = heads[key] = (idx, vals, b)
        return got

    def _daily_history(self, asset, end_dt, bar_count, field, data_frequency):
        d = self._d(asset)
        if data_frequency == "minute":
            session, end_ns = self._session_at(end_dt)
            idx, vals, b = self._finished_sessions(asset, session, bar_count, field)
            cur = self._day_so_far(asset, session, "close" if field == "price" else field, end_ns)
            if field == "price" and cur != cur:
                cur = vals[-1] if len(vals) else (d.f["price"][b] if 0 <= b < len(d.f["price"]) else np.nan)
            return idx.view(), np.append(vals, cur)
        session = _naive_day(end_dt)
        a, b, days = self._daily_window_positions(session, bar_count)
        vals = d.f[field][a:b + 1].copy()
        return days, vals

    def _minute_history(self, asset, end_dt, bar_count, field):
        minutes = self.trading_calendar.minutes_window(_utc(end_dt), -bar_count)
        m = self._m(asset)
        col = "close" if field == "price" else field
        if len(m.ns):
            key = (int(minutes.asi8[-1]), len(minutes)) if len(minutes) else None       # [WINDOW-CACHE] one place for all fields
            if self._places[0] != key:
                self._places = (key, {})
            place = self._places[1].get(int(asset))
            if place is None:
                pos = np.searchsorted(m.ns, minutes.asi8)
                pos_c = np.minimum(pos, len(m.ns) - 1)
                place = self._places[1][int(asset)] = (pos_c, m.ns[pos_c] == minutes.asi8)
            pos_c, hit = place
            vals = np.where(hit, m.f[col][pos_c], 0.0 if col == "volume" else np.nan)
        else:
            vals = np.full(len(minutes), 0.0 if col == "volume" else np.nan)
        if field == "price":
            if len(vals) and np.isnan(vals[0]) and len(m.ns):
                k = int(np.searchsorted(m.ns, minutes.asi8[0], side="left"))
                p = m.last_close_pos[k - 1] if k else -1
                if p >= 0:
                    vals[0] = m.f["close"][p]
            vals = pd.Series(vals).ffill().values
        return minutes, vals

    def get_history_window(self, assets, end_dt, bar_count, frequency, field, data_frequency, ffill=True):
        if field not in OHLCVP_FIELDS and field != "sid":
            raise ValueError("Invalid field: {0}".format(field))
        if bar_count < 1:
            raise ValueError("bar_count must be >= 1, but got {}".format(bar_count))
        cols = []
        index = None
        for a in assets:
            if frequency == "1d":
                idx, vals = self._daily_history(a, end_dt, bar_count, field, data_frequency)
            elif frequency == "1m":
                idx, vals = self._minute_history(a, end_dt, bar_count, field)
            else:
                raise ValueError("Invalid frequency: {0}".format(frequency))
            index = idx if index is None else index
            cols.append(vals)
        if index is None:
            if frequency == "1d":
                session = _naive_day(end_dt) if data_frequency != "minute" else \
                    self.trading_calendar.minute_to_session(_utc(end_dt), "previous")
                if data_frequency == "minute":
                    index = pd.DatetimeIndex([session])
                else:
                    index = self._daily_window_positions(session, bar_count)[2]
            else:
                index = self.trading_calendar.minutes_window(_utc(end_dt), -bar_count)
        data = np.column_stack(cols) if cols else np.empty((len(index), 0))
        key = tuple(int(a) for a in assets)
        if key not in self._columns:
            self._columns[key] = pd.DataFrame(columns=list(assets)).columns
        return pd.DataFrame(data, index=index, columns=self._columns[key].view())
