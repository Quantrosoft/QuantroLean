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
import os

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
    # values of the class, as in backtrader: a feed whose __init__ does not call this one's has them too
    _compensate = _feed = _store = _tz = _tzinput = _calendar = _owner = None
    _started = False
    _id = _laststatus = 0
    _qcheck = 0.0
    _tmoffset = _dt.timedelta()
    _ql_feed = True        # a data feed: a coupler of it runs on its owner's clock (_core._coupler_clock)
    resampling = 0         # set to 1 on a resampled data, replaying to True on a replayed one, as in backtrader
    replaying = 0
    _ql_arrays = None
    # the status a live feed reports with notify_data (a backtest feed never sends one)
    (CONNECTED, DISCONNECTED, CONNBROKEN, DELAYED, LIVE, NOTSUBSCRIBED, NOTSUPPORTED_TF, UNKNOWN) = range(8)
    _NOTIFNAMES = ["CONNECTED", "DISCONNECTED", "CONNBROKEN", "DELAYED", "LIVE", "NOTSUBSCRIBED",
                   "NOTSUPPORTED_TIMEFRAME", "UNKNOWN"]

    @classmethod
    def _getstatusname(cls, status):
        return cls._NOTIFNAMES[status]

    def __init__(self, *args, **kwargs):
        # the name parameter, else a ticker given as the data's name (as backtrader's data base class)
        self._name = self.p.name or (self.p.dataname if isinstance(self.p.dataname, str) else "")
        self._dataname = self.p.dataname
        self._compression = self.p.compression
        self._timeframe = self.p.timeframe
        self._compensate = None
        self._id = 0
        self._laststatus = 0
        self._started = False
        self._tz = self._tzinput = self._calendar = self._feed = self._owner = None
        # as backtrader's feed does after its parameters are set: a datetime session bound keeps its time, a missing one
        # spans the day; a fromdate / todate without a time starts / ends with the session
        if isinstance(self.p.sessionstart, _dt.datetime):
            self.p.sessionstart = self.p.sessionstart.time()
        elif self.p.sessionstart is None:
            self.p.sessionstart = _dt.time.min
        if isinstance(self.p.sessionend, _dt.datetime):
            self.p.sessionend = self.p.sessionend.time()
        elif self.p.sessionend is None:
            self.p.sessionend = _dt.time(23, 59, 59, 999990)
        if isinstance(self.p.fromdate, _dt.date) and not hasattr(self.p.fromdate, "hour"):
            self.p.fromdate = _dt.datetime.combine(self.p.fromdate, self.p.sessionstart)
        if isinstance(self.p.todate, _dt.date) and not hasattr(self.p.todate, "hour"):
            self.p.todate = _dt.datetime.combine(self.p.todate, self.p.sessionend)
        # empty lines until the data is loaded, as backtrader's buffers are (data.open.array before the run is empty)
        empty = Clock(np.array([], dtype=float))
        names = list(self._ql_lines)
        self.lines = Lines([FeedLineBuffer(empty, np.array([], dtype=float), 1, n) for n in names], names)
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

    def _last(self, datamaster=None):
        """nothing is held back by a filter at the end (strategies ask it to find the last bar)"""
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
        turns it into the resampled (replayed) bars of its source instead (backtrader.resamplerfilter)."""
        tf = getattr(p, "_ql_timeframe", None)
        if tf is not None:
            if isinstance(self, DataClone):
                self.__class__ = _ResampledData
                self._ql_resample_state()
                # _clonefilter: backtrader shows the bars of a clone with a resample filter at their stamp (measured
                # weekly from daily: the week's bar with its last day), cerebro.resampledata's one source bar later
                self._ql_opts = dict(kwargs, timeframe=tf, _clonefilter=True)
                if getattr(p, "_ql_replay", False):    # a Replayer filter replays, as cerebro.replaydata
                    self._ql_replay = True
                    self.replaying = True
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        src = self.p.dataname
        if not self.p.name and isinstance(src, (str, os.PathLike)):
            # backtrader names a CSV data after its file, without folder and extension
            self._name = os.path.splitext(os.path.basename(src))[0]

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
    _ql_resampled = True
    resampling = 1

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.data = self.p.dataname
        self._ql_resample_state()

    def _ql_resample_state(self):
        self._ql_opts = {}
        self._ql_replay = False
        self._ql_carry = None      # the filter state the bars were built from (None: a new filter)
        self._ql_left = None       # the filter state they leave for the next run of the same cerebro
        self._ql_fail = False

    def _ql_later_run(self):
        """backtrader builds a data's resample or replay filter once, when the data is added, and every later run of
        the same cerebro (an optimisation's next parameter set) restarts the data but not the filter. A resample to
        days whose run ended inside a session keeps that session's end as the next one: no bar closes on the next
        run, which gets one bar of all the source bars at the end. A resample to minutes or seconds keeps its session
        end and bar count the same way. A replay whose run ended inside a bar fails on the next run's first update
        with IndexError (array assignment index out of range); Cerebro._run_once raises it before the first step"""
        left = self._ql_left
        if not self._started or left is None:
            return
        if self._ql_replay:
            self._ql_fail = not left.get("firstbar", True)
            return
        if left != self._ql_carry:
            self._ql_carry = left
            self._started = False

    def _ql_load(self):
        src = self.data
        src._ql_start()
        tf = self._ql_opts.get("timeframe", src._timeframe)
        comp = self._ql_opts.get("compression", 1) or 1
        rsonly = bool(self._ql_opts.get("_rsonly", False))
        self._timeframe, self._compression = tf, comp
        if TimeFrame.Ticks < tf < TimeFrame.Days:
            self._ql_subday = True
            return self._ql_load_subday(src, tf, comp)
        dt = src.lines.datetime.arr
        dts = [num2date(x) for x in dt.tolist()]
        # ticks: backtrader counts source bars (compcount), across days, and stamps each bar with the end of the
        # session the last of them is in (_calcadjtime gives _lastdteos, the next session end of that bar)
        ticks = tf == TimeFrame.Ticks
        keys = [i // comp for i in range(len(dts))] if ticks else [_period_key(d, tf, comp) for d in dts]
        n = len(dts)
        out = {k: [] for k in FIELDS}
        out["_visible"] = []
        o, h, lo, c = (src.lines.open.arr, src.lines.high.arr, src.lines.low.arr, src.lines.close.arr)
        v, oi = src.lines.volume.arr, src.lines.openinterest.arr
        # backtrader's day resampler closes bars on session ends, unless the source has the target's time frame
        # (then it counts bars: compression only)
        eosdays = tf == TimeFrame.Days and not (src._timeframe == tf and not comp % (src._compression or 1))
        send = src.p.sessionend or _dt.time(23, 59, 59, 999990)
        if isinstance(send, _dt.datetime):
            send = send.time()
        carry = self._ql_carry or {}
        if eosdays and carry.get("eosnum") is not None and n:
            # a later run with the session end the last run left: one bar of everything, at the end
            stamp = date2num(_dt.datetime.combine(dts[-1].date(), _dt.time(23, 59, 59, 999990)))
            for k, x in (("open", o[0]), ("high", np.nanmax(h) if np.isfinite(h).any() else np.nan),
                         ("low", np.nanmin(lo) if np.isfinite(lo).any() else np.nan), ("close", c[-1]),
                         ("volume", np.nansum(v)), ("openinterest", oi[-1]), ("datetime", stamp),
                         ("_visible", max(stamp, dt[-1]))):
                out[k].append(x)
            self._ql_left = dict(carry)
            return out
        self._ql_left = {"eosnum": _days_eos_left(dt, send) if eosdays else None,
                         "firstbar": _replay_ends_bar(dt, src, tf, comp, send)}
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
            if tf > TimeFrame.Days:
                # weeks, months, years: backtrader adjusts no bar time above days (doadjusttime needs subweeks),
                # the bar keeps the time of its last source bar
                stamp = last
            elif tf == TimeFrame.Days:
                stamp = _dt.datetime.combine(last.date(), _dt.time(23, 59, 59, 999990))
            elif ticks:
                stamp = _dt.datetime.combine(last.date(), send)
                while last > stamp:
                    stamp += _dt.timedelta(days=1)
            else:
                stamp = _period_end(dts[start], tf, comp)
            stamp_num = date2num(stamp)
            out["datetime"].append(stamp_num)
            # shown with the source's first bar of the next period; the last one (and every one when the source
            # is not a data of the run) on a step of its own at its stamp; a tick bar with its last source bar
            if ticks:
                out["_visible"].append(dt[i - 1])
            else:
                if i < n and not rsonly:
                    out["_visible"].append(dt[i])
                elif rsonly:
                    out["_visible"].append(max(stamp_num, dt[min(i, n) - 1]))
                else:
                    # the last bar comes from the filter's last() once the source is exhausted: a step after the
                    # source's last one, also when it keeps that bar's time (weeks, months, years)
                    out["_visible"].append(max(stamp_num, float(np.nextafter(dt[n - 1], np.inf))))
            start = i
        return out

    def _ql_load_subday(self, src, tf, comp):
        """backtrader's resampling to minutes or seconds, bar by bar (its Resampler with bar2edge, adjbartime,
        rightedge, boundoff and takelate): a bar holds the source bars after the previous boundary up to and
        including its own; a source bar stamped on a boundary closes the bar at once and gives it its stamp; a bar
        closed by a later source bar gets the stamp of its boundary, or the end of the session it was in when the
        later bar is past that end; a source bar not later than the last bar delivered goes into the next bar, which
        then carries a stamp just after that one. Each bar is stamped; when it shows is decided with the other
        datas of the run (Cerebro._ql_resample_visibility)"""
        opts = self._ql_opts
        bar2edge = bool(opts.get("bar2edge", True))
        adjust = bar2edge and bool(opts.get("adjbartime", True))
        right = 1 if opts.get("rightedge", True) else 0
        boundoff = opts.get("boundoff", 0) or 0
        takelate = bool(opts.get("takelate", True))
        send = src.p.sessionend or _dt.time(23, 59, 59, 999990)
        if isinstance(send, _dt.datetime):
            send = send.time()
        dt = src.lines.datetime.arr
        o, h, lo, c = (src.lines.open.arr, src.lines.high.arr, src.lines.low.arr, src.lines.close.arr)
        v, oi = src.lines.volume.arr, src.lines.openinterest.arr
        out = {k: [] for k in FIELDS}
        out["_visible"] = []
        st = {"eos": None, "eosnum": float("-inf"), "lasteos": None, "count": 0,
              "open": np.nan, "high": -np.inf, "low": np.inf, "close": np.nan, "vol": 0.0, "oi": 0.0, "dt": None}
        st.update(self._ql_carry or {})        # a later run: what the last one left in the filter (_ql_later_run)

        def point(x):
            p = x.hour * 60 + x.minute
            rest = 0
            if tf < TimeFrame.Minutes:
                p = p * 60 + x.second
                if tf < TimeFrame.Seconds:
                    p = p * 1e6 + x.microsecond
                else:
                    rest = x.microsecond
            else:
                rest = x.second + x.microsecond
            return p + boundoff, rest

        def is_open():
            return st["open"] == st["open"]

        def update(i):
            st["dt"] = dt[i]
            st["high"] = h[i] if h[i] > st["high"] else st["high"]
            st["low"] = lo[i] if lo[i] < st["low"] else st["low"]
            st["close"] = c[i]
            st["vol"] += v[i]
            st["oi"] = oi[i]
            if not is_open():
                st["open"] = o[i]

        def eos_check(t, exact):
            if st["eos"] is None:                   # the session end at or after this bar
                x = num2date(t)
                e = num2date(date2num(_dt.datetime.combine(x.date(), send)))
                while x > e:
                    e += _dt.timedelta(days=1)
                st["eos"], st["eosnum"] = e, date2num(e)
            if exact or t <= st["eosnum"]:
                hit = t == st["eosnum"]
            else:
                hit = is_open() and st["dt"] <= st["eosnum"]
            if hit:
                st["lasteos"], st["eos"], st["eosnum"] = st["eosnum"], None, float("-inf")
            return hit

        def bar_over(t):
            if eos_check(t, False):
                over = True
            elif t < st["dt"]:
                over = False
            else:
                p = point(num2date(st["dt"]))[0]
                bp = point(num2date(t))[0]
                over = bp > p and (not bar2edge or comp == 1 or bp // comp > p // comp)
            if not over:
                return False
            if bar2edge:
                return True
            st["count"] += 1
            return st["count"] % comp == 0

        def edge_stamp():
            if st["eos"] is None:
                return st["lasteos"]
            x = num2date(st["dt"])
            p = (point(x)[0] // comp + right) * comp
            if tf == TimeFrame.Minutes:
                ph, pm = divmod(p, 60)
                ps = pus = 0
            elif tf == TimeFrame.Seconds:
                ph, pm = divmod(p, 3600)
                pm, ps = divmod(pm, 60)
                pus = 0
            else:
                ph, pm = divmod(p, 3600e6)
                pm, psec = divmod(pm, 60e6)
                ps, pus = divmod(psec, 1e6)
            days = 0
            if ph > 23:
                days, ph = divmod(ph, 24)
            x = x.replace(hour=int(ph), minute=int(pm), second=int(ps), microsecond=int(pus))
            return date2num(x + _dt.timedelta(days=int(days)))

        def emit():
            for k, key in (("open", "open"), ("high", "high"), ("low", "low"), ("close", "close"),
                           ("volume", "vol"), ("openinterest", "oi"), ("datetime", "dt")):
                out[k].append(st[key])
            out["_visible"].append(st["dt"])
            st.update(open=np.nan, high=-np.inf, low=np.inf, close=np.nan, vol=0.0, oi=0.0, dt=None)

        ends = True     # whether the last source bar closed a bar (a replay filter then starts the next run anew)
        for i in range(len(dt)):
            t = dt[i]
            if out["datetime"] and t <= out["datetime"][-1]:   # not later than the last bar delivered
                if takelate:
                    update(i)
                    st["dt"] = out["datetime"][-1] + 0.000001
                ends = False
                continue
            onedge = eos_check(t, True)
            if not onedge:
                p, rest = point(num2date(t))
                onedge = not rest and p % comp == 0
            if onedge:
                update(i)
            if is_open() and (onedge or bar_over(t)):
                if not onedge and adjust:
                    stamp = edge_stamp()
                    if stamp > st["dt"]:
                        st["dt"] = stamp
                emit()
            if not onedge:
                update(i)
            ends = onedge
        if is_open():
            if adjust:
                st["dt"] = edge_stamp()
            emit()
        self._ql_left = {"eos": st["eos"], "eosnum": st["eosnum"], "lasteos": st["lasteos"], "count": st["count"],
                         "firstbar": ends}
        return out


def _session_end(t, send):
    """the end of the session a date number is in (backtrader's _getnexteos without a calendar)"""
    x = num2date(t)
    e = num2date(date2num(_dt.datetime.combine(x.date(), send)))
    while x > e:
        e += _dt.timedelta(days=1)
    return date2num(e)


def _days_eos_left(dt, send):
    """the session end backtrader's day resampler still holds after the last source bar, as a date number (None when
    a bar closed on the last source bar): it takes the end of the session of a source bar when it holds none, and lets
    it go when a source bar sits on it (that bar closes the bar) or is past it with the open bar before it (the open
    bar closes, the source bar opens the next)"""
    eos = None
    bar_dt = None
    for t in dt.tolist():
        if eos is None:
            eos = _session_end(t, send)
        if t == eos:
            eos, bar_dt = None, None
            continue
        if bar_dt is not None and bar_dt <= eos < t:
            eos = None
        bar_dt = t
    return eos


def _replay_ends_bar(dt, src, tf, comp, send):
    """whether backtrader's replay filter (days and longer) starts a new bar after the last source bar; if not, the
    next run of the same cerebro fails on its first update: with the source in the target's time frame when the
    source bars fill the last compressed bar, on days when the last source bar sits on its session's end, never on
    weeks, months or years (no edge without a trading calendar)"""
    n = len(dt)
    if not n:
        return True
    if src._timeframe == tf and not comp % (src._compression or 1):
        return n % comp == 0
    if tf == TimeFrame.Days:
        return float(dt[-1]) == _session_end(float(dt[-1]), send)
    return False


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
