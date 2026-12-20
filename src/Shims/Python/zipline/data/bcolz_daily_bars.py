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
"""zipline.data.bcolz_daily_bars: daily bars of a bundle (the shim reads the in-memory store of the ingest)."""
import numpy as np
import pandas as pd

from .bar_reader import BarReader, NoDataAfterDate, NoDataBeforeDate, NoDataOnDate, NoDataForSid
from .bundles.core import BcolzDailyBarWriter  # noqa: F401
from ..utils.pandas_utils import find_in_sorted_index

US_EQUITY_PRICING_BCOLZ_COLUMNS = ("open", "high", "low", "close", "volume", "day", "id")
OHLC = frozenset(["open", "high", "low", "close"])


def _naive(dt):
    t = pd.Timestamp(dt)
    return t.tz_convert(None) if t.tzinfo is not None else t


class BcolzDailyBarReader(BarReader):
    """daily OHLCV of the written sessions; prices are the stored thousandths times 0.001 (0 -> nan)"""

    def __init__(self, table=None, read_all_threshold=3000):
        self._store = table
        self._sessions = table.daily_sessions
        self._frames = table.daily
        self._calendar = table.calendar

    @property
    def data_frequency(self):
        return "daily"

    @property
    def sessions(self):
        return self._sessions

    @property
    def trading_calendar(self):
        return self._calendar

    @property
    def first_trading_day(self):
        return self._sessions[0] if len(self._sessions) else pd.NaT

    @property
    def last_available_dt(self):
        return self._sessions[-1] if len(self._sessions) else pd.NaT

    def currency_codes(self, sids):
        return np.full(len(sids), "USD", dtype=object)

    def _frame(self, sid):
        try:
            return self._frames[int(sid)]
        except KeyError:
            raise NoDataForSid("No minute data for sid {}.".format(sid))

    def _row(self, sid, dt):
        frame = self._frame(sid)
        day = _naive(dt).normalize()
        if not len(frame) or day < frame.index[0]:
            raise NoDataBeforeDate()
        if day > frame.index[-1]:
            raise NoDataAfterDate()
        pos = frame.index.searchsorted(day)
        if pos >= len(frame) or frame.index[pos] != day:
            raise NoDataOnDate()
        return frame.iloc[pos]

    def get_value(self, sid, dt, field):
        row = self._row(sid, dt)
        raw = row[field]
        if field == "volume":
            return float(raw)
        return np.nan if raw == 0 else int(raw) * 0.001

    def get_last_traded_dt(self, asset, day):
        frame = self._frame(int(asset))
        day = _naive(day).normalize()
        upto = frame[frame.index <= day]
        nz = upto.index[upto["volume"].values > 0]
        return nz[-1] if len(nz) else pd.NaT

    def load_raw_arrays(self, columns, start_date, end_date, assets):
        start, end = _naive(start_date), _naive(end_date)
        start_ix = find_in_sorted_index(self._sessions, start)
        end_ix = find_in_sorted_index(self._sessions, end)
        days = self._sessions[start_ix:end_ix + 1]
        out = []
        for col in columns:
            arr = np.full((len(days), len(assets)), np.nan if col != "volume" else 0.0)
            for j, a in enumerate(assets):
                frame = self._frames.get(int(a))
                if frame is None:
                    continue
                vals = frame[col].reindex(days)
                if col == "volume":
                    arr[:, j] = vals.fillna(0).values.astype(np.float64)
                else:
                    v = vals.values.astype(np.float64)
                    arr[:, j] = np.where((v == 0) | np.isnan(v), np.nan, v / 1000)
            out.append(arr)
        return out

    def sid_day_index(self, sid, day):
        frame = self._frame(sid)
        return frame.index.get_loc(_naive(day))


BcolzDailyBarReader.__module__ = "zipline.data.bcolz_daily_bars"
