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
"""zipline.data.bcolz_minute_bars: minute bars of a bundle (in-memory store of the ingest)."""
import numpy as np
import pandas as pd

from .bar_reader import BarReader, NoDataForSid
from .bundles.core import BcolzMinuteBarWriter  # noqa: F401

US_EQUITIES_MINUTES_PER_DAY = 390
FUTURES_MINUTES_PER_DAY = 1440
DEFAULT_EXPECTEDLEN = US_EQUITIES_MINUTES_PER_DAY * 252 * 15
OHLC_RATIO = 1000


class BcolzMinuteOverlappingData(Exception):
    pass


class BcolzMinuteWriterColumnMismatch(Exception):
    pass


def _utc(dt):
    t = pd.Timestamp(dt)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


class BcolzMinuteBarReader(BarReader):
    """minute OHLCV by UTC minute end; a minute that was not written reads as nan prices and 0 volume"""

    def __init__(self, rootdir=None, sid_cache_sizes=None):
        self._store = rootdir
        self._frames = rootdir.minute
        self._calendar = rootdir.calendar
        firsts = [f.index[0] for f in self._frames.values() if len(f)]
        lasts = [f.index[-1] for f in self._frames.values() if len(f)]
        self._first = min(firsts) if firsts else pd.NaT
        self._last = max(lasts) if lasts else pd.NaT

    @property
    def data_frequency(self):
        return "minute"

    @property
    def trading_calendar(self):
        return self._calendar

    @property
    def calendar(self):
        return self._calendar

    @property
    def first_trading_day(self):
        return self._first if self._first is pd.NaT else self._first.tz_convert(None).normalize()

    @property
    def last_available_dt(self):
        return self._last

    def currency_codes(self, sids):
        return np.full(len(sids), "USD", dtype=object)

    def _frame(self, sid):
        try:
            return self._frames[int(sid)]
        except KeyError:
            raise NoDataForSid("No minute data for sid {}.".format(sid))

    def get_value(self, sid, dt, field):
        frame = self._frames.get(int(sid))
        dt = _utc(dt)
        if frame is None or not len(frame):
            return 0.0 if field == "volume" else np.nan
        pos = frame.index.searchsorted(dt)
        if pos >= len(frame) or frame.index[pos] != dt:
            return 0.0 if field == "volume" else np.nan
        raw = frame[field].values[pos]
        if field == "volume":
            return float(raw)
        return np.nan if raw == 0 else int(raw) * 0.001

    def get_last_traded_dt(self, asset, dt):
        frame = self._frames.get(int(asset))
        if frame is None or not len(frame):
            return pd.NaT
        dt = _utc(dt)
        pos = frame.index.searchsorted(dt, side="right")
        vol = frame["volume"].values[:pos]
        nz = np.flatnonzero(vol > 0)
        return frame.index[nz[-1]] if len(nz) else pd.NaT

    def load_raw_arrays(self, fields, start_dt, end_dt, sids):
        minutes = self._calendar.minutes_in_range(_utc(start_dt), _utc(end_dt))
        return self.load_raw_minutes(fields, minutes, sids)

    def load_raw_minutes(self, fields, minutes, sids):
        out = []
        for f in fields:
            arr = np.full((len(minutes), len(sids)), np.nan if f != "volume" else 0.0)
            for j, s in enumerate(sids):
                frame = self._frames.get(int(s))
                if frame is None or not len(frame):
                    continue
                vals = frame[f].reindex(minutes)
                if f == "volume":
                    arr[:, j] = vals.fillna(0).values.astype(np.float64)
                else:
                    v = vals.values.astype(np.float64)
                    arr[:, j] = np.where((v == 0) | np.isnan(v), np.nan, v / 1000)
            out.append(arr)
        return out

    def table_len(self, sid):
        return len(self._frame(sid))


BcolzMinuteBarReader.__module__ = "zipline.data.bcolz_minute_bars"
