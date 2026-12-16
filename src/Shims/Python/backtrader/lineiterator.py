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
"""Objects that take data (lines or feeds) and produce lines: indicators, observers and the strategy.

An object's data are the line objects at the start of its arguments; numbers among them become constant lines while
the object still needs more data (`_mindatas`: CrossOver(rsi, 30), and SMA(20) is an SMA of the constant 20).
Without data it takes its owner's first data. Its minimum period starts at the largest of its data's and grows with
every indicator or line operation it creates and with addminperiod()."""
from __future__ import annotations

import functools

import numpy as np

from . import _core
from ._core import (_Ctx, Clock, DataAccessMixin, LineBuffer, LineSeries, _as_line, _is_line, _owner, _register)


class LineNum(LineBuffer):
    """a number as a line; bt.LineNum(value) inside __init__ runs on the clock of the object being built"""

    def __init__(self, value, clock=None):
        if clock is None:
            owner = _owner()
            datas = getattr(owner, "datas", None) or []
            clock = clock_of(datas[0]) if datas else _Ctx.run_clock
        if clock is None:
            raise RuntimeError("LineNum needs a data: create it inside a strategy's or indicator's __init__")
        super().__init__(clock, np.full(clock.length, float(value)), 1, "num")
        self._ql_value = float(value)

    def __getitem__(self, ago):
        try:
            return super().__getitem__(ago)
        except IndexError:              # before the first bar or past the last one: still the number
            return self._ql_value


class LineSeriesStub(LineSeries):
    """a single line used as data: data[0], data.lines[0], len(data)"""
    _ql_lines = ("line",)

    def __new__(cls, *a, **k):
        return object.__new__(cls)

    def __init__(self, line):
        object.__setattr__(self, "lines", _core.Lines([line], ["line"]))
        self.l = self.lines
        self.params = self.p = type(self).params()

    @property
    def clock(self):
        return self.lines[0].clock

    @property
    def _minperiod(self):
        return self.lines[0]._minperiod


def LineSeriesMaker(arg, slave=False):
    """a line series as it is, a single line wrapped as one (LineSeriesStub)"""
    return as_data(arg)


def LinesCoupler(cdata, clock=None, **kwargs):
    """backtrader couples an object of another timeframe to the owner's clock; QuantroLean reads every object on its
    own data's clock, so the object is used as it is in next mode, and is NaN in vectorised mode as backtrader's
    coupler (see _core._couple)"""
    return _core._couple(cdata)


LineCoupler = LinesCoupler


class SingleCoupler(LineBuffer):
    """backtrader's coupled single line (QuantroLean creates none: LinesCoupler returns the line itself, or a NaN
    line in vectorised mode)"""


def as_data(x):
    if isinstance(x, LineSeries):
        return x
    if isinstance(x, LineBuffer):
        return LineSeriesStub(x)
    raise TypeError(type(x).__name__)


def clock_of(data):
    if isinstance(data, LineSeries):
        return data.lines[0].clock
    return _as_line(data).clock


class LineIterator(DataAccessMixin, LineSeries):
    _mindatas = 1
    _ql_kind = "ind"

    def __init__(self, *args, **kwargs):
        pass

    def _ql_pre_init(self, args, kwargs):
        owner = _owner()
        self._owner = owner
        datas, rest = [], list(args)
        while rest:
            a = rest[0]
            if _is_line(a):
                datas.append(as_data(a))
                rest.pop(0)
            elif len(datas) < self._mindatas and isinstance(a, (int, float, np.integer, np.floating)) \
                    and self._ql_kind != "strategy":
                # as in backtrader, also as the first argument: SMA(20) is an SMA of the constant 20 (on the clock
                # of the object that creates it), and PivotPoint(data[-1]) gets a single-line data without .open
                odatas = getattr(owner, "datas", None) or []
                clock = clock_of(datas[0]) if datas else (clock_of(odatas[0]) if odatas else _Ctx.run_clock)
                datas.append(as_data(LineNum(a, clock)))
                rest.pop(0)
            else:
                break
        if not datas and owner is not None and self._ql_kind != "strategy":
            datas = list(owner.datas[:self._mindatas])
        self.datas = datas
        self.ddatas = {d: None for d in datas}
        # only datas with a name, as in backtrader (an unnamed data is not in dnames)
        self.dnames = _core.DotDict((d._name, d) for d in datas if getattr(d, "_name", ""))
        self._ql_children = []
        self._ql_extra_mp = 0
        clock = clock_of(datas[0]) if datas else _Ctx.run_clock
        self._clock = datas[0] if datas else None
        if clock is not None:
            self._ql_make_lines(clock)
            mp = max((d._minperiod for d in datas), default=1)
            for ln in self.lines:
                ln._minperiod = mp
        else:
            object.__setattr__(self, "lines", _core.Lines([], []))
            self.l = self.lines
        _Ctx.owners.append(self)
        return tuple(rest), kwargs

    def _ql_post_init(self):
        if _Ctx.owners and _Ctx.owners[-1] is self:
            _Ctx.owners.pop()
        # the object's minimum period: its lines' and that of everything built inside it; the lines keep their own,
        # as in backtrader (an indicator's line passed on - Lowest(macd.macd) - starts at that line's period)
        mp = max([ln._minperiod for ln in self.lines] + [1])
        for c in self._ql_children:
            if c is not self:
                mp = max(mp, getattr(c, "_minperiod", 1))
        self._ql_mp = mp
        if self._ql_kind != "strategy":
            _register(self)

    # -- attributes: lines first, then data shortcuts
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        try:
            return LineSeries.__getattr__(self, name)
        except AttributeError:
            pass
        return self._ql_data_attr(name)

    @property
    def _minperiod(self):
        return getattr(self, "_ql_mp", None) or max([ln._minperiod for ln in self.lines] + [1])

    def addminperiod(self, minperiod):
        super().addminperiod(minperiod)
        self._ql_mp = self._minperiod_lines()

    def incminperiod(self, minperiod):
        super().incminperiod(minperiod)
        self._ql_mp = self._minperiod_lines()

    def setminperiod(self, minperiod):
        super().setminperiod(minperiod)
        self._ql_mp = minperiod

    def updateminperiod(self, minperiod):
        super().updateminperiod(minperiod)
        self._ql_mp = self._minperiod_lines()

    def _minperiod_lines(self):
        return max([ln._minperiod for ln in self.lines] + [1])

    def addindicator(self, ind):
        self._ql_children.append(ind)

    def getindicators(self):
        return [c for c in self._ql_children if isinstance(c, LineIterator)]

    def getindicators_lines(self):
        return [c for c in self.getindicators() if len(c.lines)]

    def getobservers(self):
        return []

    def bindlines(self, owner=None, own=None):
        return self

    bind2lines = bind2line = bindlines

    def qbuffer(self, savemem=0):
        pass

    def minbuffer(self, size):
        pass

    # -- hooks a subclass overrides
    def prenext(self):
        pass

    def nextstart(self):
        self.next()

    def next(self):
        pass

    def preonce(self, start, end):
        pass

    def oncestart(self, start, end):
        self.once(start, end)

    def once(self, start, end):
        pass

    # -- computing the whole series before the run
    def _ql_has(self, name):
        """True when a class below LineIterator (and not one of the built-in indicators) defines `name`"""
        for base in type(self).__mro__:
            if name in base.__dict__:
                f = base.__dict__[name]
                return base is not LineIterator and not getattr(f, "_ql_builtin", False)
        return False

    def _ql_compute(self):
        if hasattr(self, "_ql_vec"):
            self._ql_vec()
        if self._ql_has("once"):
            n = self.lines[0].clock.length if len(self.lines) else 0
            mp = self._minperiod
            self.preonce(0, min(mp - 1, n))
            if mp - 1 < n:
                self.oncestart(mp - 1, mp)
                self.once(mp, n)
        elif self._ql_has("next") or self._ql_has("prenext") or self._ql_has("nextstart"):
            run_loop(self)
        after = getattr(self, "_ql_after_compute", None)       # lines derived from the object's own result
        if after is not None:
            after()


def all_clocks():
    return _Ctx.__dict__.get("clocks") or getattr(_Ctx, "clocks", [])


def _ql_lines_of(x):
    if isinstance(x, LineBuffer):
        return [x]
    return list(getattr(x, "lines", ()) or ())


def _ql_once_quirky(obj):
    """an indicator backtrader computes in its vectorised mode through once_via_next: its class overrides next() but
    not once() (MetaIndicator)"""
    return (isinstance(obj, LineIterator) and getattr(obj, "_ql_kind", "") == "ind" and not hasattr(obj, "_ql_vec")
            and obj._ql_has("next") and not obj._ql_has("once"))


def _ql_once_paths(registry):
    """backtrader's vectorised mode computes every object once, in creation order, before the strategy's first bar
    (LineIterator._once): an indicator homes its datas, its inner objects and itself (length 0), a line operation
    homes itself; an indicator that overrides next() but not once() then walks bar by bar (once_via_next), advancing
    its datas, its inner objects and itself - and an indicator only moves while it is shorter than its clock, its
    first data (Indicator.advance); data feeds, single lines and line operations always move. So an indicator on an
    indicator whose clock stands still never moves: its next() reads the input's last value and writes every value
    to its last bar, all a strategy then sees of it (measured on backtrader 1.9.78.123: a running mean in next() over
    an SMA, RSI or ATR gives one value, over a data line all of them). This replays those length counters over the
    objects as built and keeps, for each such indicator whose positions are not the plain bar index, the position of
    itself, its datas and its inner objects on every bar (_ql_once_path, used by run_loop)."""
    from .indicator import Indicator
    counts = {}

    def length(x):
        ls = _ql_lines_of(x)
        return counts.get(id(ls[0]), 0) if ls else 0

    def home(x):
        for ln in _ql_lines_of(x):
            counts[id(ln)] = 0

    def advance(x):
        if isinstance(x, Indicator):
            datas = getattr(x, "datas", None) or []
            if not datas or length(x) >= length(datas[0]):
                return
        for ln in _ql_lines_of(x):
            counts[id(ln)] = counts.get(id(ln), 0) + 1

    for obj in registry:
        if isinstance(obj, LineBuffer):
            home(obj)
            continue
        if not isinstance(obj, LineIterator) or getattr(obj, "_ql_kind", "") != "ind":
            continue
        datas = list(obj.datas)
        kids = [c for c in obj._ql_children if c is not obj and isinstance(c, (LineBuffer, LineIterator))]
        for x in datas + kids + [obj]:
            home(x)
        if not _ql_once_quirky(obj) or not len(obj.lines):
            continue
        clock = obj.lines[0].clock
        objs = [obj] + datas + kids
        paths = [[] for _ in objs]
        plain = True
        for i in range(clock.length):
            for x in datas:
                advance(x)
            for x in kids:
                advance(x)
            advance(obj)
            for j, x in enumerate(objs):
                pos = length(x) - 1
                paths[j].append(pos)
                plain = plain and pos == i
        same_clock = all(ln.clock is clock for x in objs for ln in _ql_lines_of(x)[:1])
        if not plain and same_clock:
            obj._ql_once_path = (objs, paths)


def _ql_run_path(obj, objs, paths):
    """run_loop for an indicator with a replayed once path: each bar, itself, its datas and its inner objects are
    read and written at backtrader's positions"""
    cur = [0] * len(objs)
    bound, seen = [], set()
    for j, x in enumerate(objs):
        for ln in _ql_lines_of(x):
            if id(ln) not in seen:
                seen.add(id(ln))
                bound.append(ln)
                ln._pos = functools.partial(cur.__getitem__, j)
    clock = obj.lines[0].clock
    saved = clock.idx
    stage, frozen = _Ctx.stage, _Ctx.frozen
    _Ctx.stage, _Ctx.frozen = 2, False
    mp = obj._minperiod
    try:
        for i in range(len(paths[0])):
            clock.idx = i
            for j in range(len(objs)):
                cur[j] = paths[j][i]
            if i + 1 < mp:
                obj.prenext()
            elif i + 1 == mp:
                obj.nextstart()
            else:
                obj.next()
    finally:
        _Ctx.stage, _Ctx.frozen = stage, frozen
        clock.idx = saved
        for ln in bound:
            ln.__dict__.pop("_pos", None)


def run_loop(obj):
    """call prenext / nextstart / next bar by bar over the object's clock, other clocks following by time"""
    path = obj.__dict__.get("_ql_once_path")
    if path is not None:
        return _ql_run_path(obj, *path)
    clock = obj.lines[0].clock if len(obj.lines) else clock_of(obj.datas[0])
    others = [c for c in getattr(_Ctx, "clocks", []) if c is not clock]
    saved = [(c, c.idx) for c in [clock] + others]
    stage, frozen = _Ctx.stage, _Ctx.frozen
    _Ctx.stage, _Ctx.frozen = 2, False
    mp = obj._minperiod
    try:
        for i in range(clock.length):
            clock.idx = i
            if others:
                t = clock.dt[i]
                for c in others:
                    c.idx = int(np.searchsorted(c.dt, t, side="right")) - 1
            if i + 1 < mp:
                obj.prenext()
            elif i + 1 == mp:
                obj.nextstart()
            else:
                obj.next()
    finally:
        _Ctx.stage, _Ctx.frozen = stage, frozen
        for c, ix in saved:
            c.idx = ix


class MultiCoupler(LineIterator):
    """backtrader's coupled line series (QuantroLean creates none: LinesCoupler returns the object itself, or a NaN
    copy of its lines in vectorised mode)"""
