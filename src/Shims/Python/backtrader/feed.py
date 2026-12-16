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
"""Data feeds. A feed is loaded completely when the run starts (_ql_arrays: one array per line, the datetime as
backtrader's day number); its clock carries the times at which its bars become visible to the run."""
from __future__ import annotations

import datetime as _dt

import numpy as np

from . import _core
from ._core import Clock, FeedLineBuffer, LineBuffer, Lines, date2num, num2date
from ._filtering import run_filters
from .dataseries import OHLCDateTime, TimeFrame

FIELDS = ("datetime", "open", "high", "low", "close", "volume", "openinterest")


def dates_to_num(values) -> np.ndarray:
    """an array of datetimes (pandas/numpy, tz-aware converted to UTC) as day numbers, summed like date2num"""
    import pandas as pd
    idx = pd.DatetimeIndex(pd.to_datetime(values))
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    epoch_days = (idx.normalize() - pd.Timestamp("1970-01-01")).days.to_numpy().astype(float)
    ordinal = epoch_days + float(_dt.date(1970, 1, 1).toordinal())
    h = idx.hour.to_numpy() / 24.0
    m = idx.minute.to_numpy() / 1440.0
    s = idx.second.to_numpy() / 86400.0
    us = idx.microsecond.to_numpy() / 86400000000.0
    return ordinal + (((h + m) + s) + us)


class AbstractDataBase(OHLCDateTime):
    params = (("dataname", None), ("name", ""), ("compression", 1), ("timeframe", TimeFrame.Days),
              ("fromdate", None), ("todate", None), ("sessionstart", None), ("sessionend", None), ("filters", []),
              ("tz", None), ("tzinput", None), ("qcheck", 0.0), ("calendar", None))
    _clone = False
    _ql_arrays = None
    # the status a live feed reports with notify_data (a backtest feed never sends one)
    (CONNECTED, DISCONNECTED, CONNBROKEN, DELAYED, LIVE, NOTSUBSCRIBED, NOTSUPPORTED_TF, UNKNOWN) = range(8)
    _NOTIFNAMES = ["CONNECTED", "DISCONNECTED", "CONNBROKEN", "DELAYED", "LIVE", "NOTSUBSCRIBED",
                   "NOTSUPPORTED_TIMEFRAME", "UNKNOWN"]

    @classmethod
    def _getstatusname(cls, status):
        return cls._NOTIFNAMES[status]

    def __init__(self, *args, **kwargs):
        self._name = self.p.name
        self._dataname = self.p.dataname
        self._compression = self.p.compression
        self._timeframe = self.p.timeframe
        self._compensate = None
        self._id = 0
        self._laststatus = 0
        self._started = False
        self._tz = self._tzinput = self._calendar = self._feed = self._owner = None
        if self.p.sessionstart is None:
            self.p.sessionstart = _dt.time.min
        if self.p.sessionend is None:
            self.p.sessionend = _dt.time(23, 59, 59, 999990)
        self.lines = Lines([], [])
        for fp in self.p.filters or ():
            self._ql_addfilter(fp)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        lines = self.__dict__.get("lines")
        if lines is not None and name in lines._names:
            return getattr(lines, name)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    # -- loading
    def _ql_load(self) -> dict:
        """one array per line; subclasses read their source here"""
        raise NotImplementedError(f"{type(self).__name__} cannot load data in QuantroLean")

    def _ql_start(self):
        if self._started:
            return
        arrays = self._ql_arrays if self._ql_arrays is not None else self._ql_load()
        dt = np.asarray(arrays["datetime"], dtype=float)
        keep = np.ones(len(dt), bool)
        if self.p.fromdate is not None:
            keep &= dt >= date2num(self.p.fromdate)
        if self.p.todate is not None:
            td = self.p.todate
            if isinstance(td, _dt.date) and not isinstance(td, _dt.datetime):
                td = _dt.datetime.combine(td, self.p.sessionend)
            keep &= dt <= date2num(td)
        visible = np.asarray(arrays.get("_visible", dt), dtype=float)[keep]
        cut = {k: np.asarray(v, dtype=float)[keep] for k, v in arrays.items() if k != "_visible"}
        if self.__dict__.get("_ql_filters"):
            cut = run_filters(self, cut)
            visible = cut["datetime"]
        self._ql_set_arrays(cut, visible)
        self._started = True

    def _ql_set_arrays(self, arrays: dict, visible: np.ndarray):
        clock = Clock(visible)
        self._ql_clock = clock
        names = list(self._ql_lines)
        bufs = []
        for n in names:
            a = arrays.get(n)
            if a is None or len(a) != clock.length:
                a = np.full(clock.length, np.nan)
            bufs.append(FeedLineBuffer(clock, np.array(a, dtype=float), 1, n))
        object.__setattr__(self, "lines", Lines(bufs, names))
        self.l = self.lines

    @property
    def clock(self):
        return self._ql_clock

    @property
    def _minperiod(self):
        return 1

    # -- queries strategies use
    def islive(self):
        return False

    def haslivedata(self):
        return False

    def getfeed(self):
        return None

    def qbuffer(self, savemem=0, replaying=False):
        pass

    def num2date(self, dt=None, tz=None, naive=True):
        return num2date(self.lines.datetime[0] if dt is None else dt, tz, naive)

    def date2num(self, dt):
        return date2num(dt)

    def setenvironment(self, env):
        self._env = env

    def getenvironment(self):
        return getattr(self, "_env", None)

    def addfilter(self, p, *args, **kwargs):
        """a filter for the bars of this data (backtrader._filtering): a class is instantiated now with the data and
        the arguments, anything else is called with them for every bar. A Resampler / Replayer class on a DataClone
        turns it into the resampled bars of its source instead (backtrader.resamplerfilter)."""
        tf = getattr(p, "_ql_timeframe", None)
        if tf is not None:
            if isinstance(self, DataClone):
                self.__class__ = _ResampledData
                self._ql_opts = dict(kwargs, timeframe=tf)
            elif isinstance(self, _ResampledData):
                self._ql_opts.update(kwargs, timeframe=tf)
            return
        self._ql_addfilter(p, *args, **kwargs)

    def _ql_addfilter(self, p, *args, **kwargs):
        filters = self.__dict__.setdefault("_ql_filters", [])
        lasts = self.__dict__.setdefault("_ql_ffilters", [])
        if isinstance(p, type):
            obj = p(self, *args, **kwargs)
            filters.append((obj, (), {}))
            if hasattr(obj, "last"):
                lasts.append((obj, (), {}))
        else:
            filters.append((p, args, kwargs))

    def addfilter_simple(self, f, *args, **kwargs):
        """a filter that only says True for a bar to drop (backtrader.dataseries.SimpleFilterWrapper)"""
        from .dataseries import SimpleFilterWrapper
        self._ql_addfilter(SimpleFilterWrapper, f, *args, **kwargs)

    # -- the bar protocol of the filters (only while the data loads through them, backtrader._filtering)
    def forward(self, value=float("nan"), size=1):
        for ln in self.lines:
            ln.vals.extend([float(value)] * int(size))

    def backwards(self, size=1, force=False):
        for ln in self.lines:
            del ln.vals[len(ln.vals) - min(int(size), len(ln.vals)):]

    def _add2stack(self, bar, stash=False):
        (self._barstash if stash else self._barstack).append(list(bar))

    def _save2stack(self, erase=False, force=False, stash=False):
        self._add2stack([ln[0] for ln in self.lines], stash=stash)
        if erase:
            self.backwards(force=force)

    def _updatebar(self, bar, forward=False, ago=0):
        if forward:
            self.forward()
        for ln, v in zip(self.lines, bar):
            ln[ago] = v

    def _fromstack(self, forward=False, stash=False):
        coll = self.__dict__.get("_barstash" if stash else "_barstack")
        if not coll:
            return False
        if forward:
            self.forward()
        for ln, v in zip(self.lines, coll.popleft()):
            ln[0] = v
        return True

    def compensate(self, other):
        self._compensate = other

    def resample(self, **kwargs):
        self._ql_resample = kwargs

    def replay(self, **kwargs):
        self._ql_resample = kwargs

    def start(self):
        pass

    def stop(self):
        pass

    def preload(self):
        pass

    def put_notification(self, status, *args, **kwargs):
        pass

    def get_notifications(self):
        return []

    def _gettz(self):
        return None

    def _gettzinput(self):
        return None

    def __len__(self):
        return len(self.lines[0]) if len(self.lines) else 0

    def __repr__(self):
        return f"<{type(self).__name__} {self._name}>"

    __hash__ = object.__hash__

    def __eq__(self, other):
        return self is other

    def __ne__(self, other):
        return self is not other


class DataBase(AbstractDataBase):
    pass


class FeedBase:
    params = ()

    def __init__(self, **kwargs):
        self.datas = []

    DataCls = None

    def getdata(self, dataname, name=None, **kwargs):
        """a data of the feed's DataCls (None when the feed names none)"""
        if self.DataCls is None:
            return None
        data = self.DataCls(dataname=dataname, **kwargs)
        if name is not None:
            data._name = name
        self.datas.append(data)
        return data


class CSVDataBase(DataBase):
    params = (("headers", True), ("separator", ","))

    def _ql_load(self):
        import pandas as pd
        src = self.p.dataname
        df = pd.read_csv(src, sep=self.p.separator, header=0 if self.p.headers else None)
        return self._ql_from_frame(df)

    def _ql_from_frame(self, df):
        raise NotImplementedError


class CSVFeedBase(FeedBase):
    pass


class DataClone(AbstractDataBase):
    _clone = True

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.data = self.p.dataname
        self._name = getattr(self.data, "_name", "")


class _ResampledData(AbstractDataBase):
    """the bars of another feed grouped into a longer time frame; a bar becomes visible with the first source bar
    of the next period; the last one, and all of them when the source is not a data of the run, on a step of their
    own at their stamp"""

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.data = self.p.dataname
        self._ql_opts = {}

    def _ql_load(self):
        src = self.data
        src._ql_start()
        tf = self._ql_opts.get("timeframe", src._timeframe)
        comp = self._ql_opts.get("compression", 1) or 1
        rsonly = bool(self._ql_opts.get("_rsonly", False))
        self._timeframe, self._compression = tf, comp
        dt = src.lines.datetime.arr
        dts = [num2date(x) for x in dt.tolist()]
        keys = [_period_key(d, tf, comp) for d in dts]
        n = len(dts)
        out = {k: [] for k in FIELDS}
        out["_visible"] = []
        o, h, lo, c = (src.lines.open.arr, src.lines.high.arr, src.lines.low.arr, src.lines.close.arr)
        v, oi = src.lines.volume.arr, src.lines.openinterest.arr
        start = 0
        for i in range(1, n + 1):
            if i < n and keys[i] == keys[start]:
                continue
            sl = slice(start, i)
            out["open"].append(o[start])
            out["high"].append(np.nanmax(h[sl]) if np.isfinite(h[sl]).any() else np.nan)
            out["low"].append(np.nanmin(lo[sl]) if np.isfinite(lo[sl]).any() else np.nan)
            out["close"].append(c[i - 1])
            out["volume"].append(np.nansum(v[sl]))
            out["openinterest"].append(oi[i - 1])
            last = dts[i - 1]
            if tf >= TimeFrame.Days:
                stamp = _dt.datetime.combine(last.date(), _dt.time(23, 59, 59, 999990))
            else:
                stamp = _period_end(dts[start], tf, comp)
            stamp_num = date2num(stamp)
            out["datetime"].append(stamp_num)
            # shown with the source's first bar of the next period; the last one (and every one when the source
            # is not a data of the run) on a step of its own at its stamp
            out["_visible"].append(dt[i] if i < n and not rsonly else max(stamp_num, dt[min(i, n) - 1]))
            start = i
        return out


def _period_key(d, tf, comp):
    if tf >= TimeFrame.Years:
        return (d.year // comp,)
    if tf == TimeFrame.Months:
        return ((d.year * 12 + d.month - 1) // comp,)
    if tf == TimeFrame.Weeks:
        iso = d.isocalendar()
        return ((iso[0] * 53 + iso[1]) // comp,)
    if tf == TimeFrame.Days:
        return (d.toordinal() // comp,)
    secs = {TimeFrame.Minutes: 60, TimeFrame.Seconds: 1, TimeFrame.MicroSeconds: 1e-6}.get(tf, 60) * comp
    t = (d - _dt.datetime(1970, 1, 1)).total_seconds()
    return (int(t // secs),)


def _period_end(d, tf, comp):
    secs = {TimeFrame.Minutes: 60, TimeFrame.Seconds: 1, TimeFrame.MicroSeconds: 1e-6}.get(tf, 60) * comp
    t = (d - _dt.datetime(1970, 1, 1)).total_seconds()
    return _dt.datetime(1970, 1, 1) + _dt.timedelta(seconds=(int(t // secs) + 1) * secs)


MetaAbstractDataBase = MetaCSVDataBase = type(AbstractDataBase)
