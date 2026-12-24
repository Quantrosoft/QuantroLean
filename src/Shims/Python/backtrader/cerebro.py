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
"""Cerebro: collects feeds, strategies, analyzers, observers and sizers, and runs them.

The run follows backtrader's preloaded, vectorised mode: all feeds are loaded, the strategies are built (their
indicators only describe the computation), every indicator is computed over the whole series, then the run steps
through the union of the feeds' bar times. Each step: the feeds whose next bar has that time advance, the broker
works the orders, order and trade notifications reach the strategy, then prenext / nextstart / next, then the
analyzers and observers. An optimisation (optstrategy) runs every parameter combination in backtrader's order,
each on a fresh broker account. The run notes whether backtrader would be vectorised (runonce and preload on, no
exactbars, no replayed or live data, no Heikin-Ashi indicator): coupled objects (ind(), data.close()) read NaN then,
as backtrader's couplers do, the objects inside an indicator read their last value (see _core._ql_freeze), and an
indicator that overrides next() but not once() moves as backtrader's once phase lets it (lineiterator._ql_once_paths)."""
from __future__ import annotations

import collections
import copy
import datetime as _dt
import itertools

import numpy as np

from . import _core
from ._core import _Ctx, Clock, MetaBase, _compute_registry, _reset_ctx, num2date
from .broker import BackBroker
from .lineiterator import _ql_once_paths
from .feed import AbstractDataBase, _ResampledData
from .strategy import SignalStrategy, Strategy
from .timer import Timer


class _NoFigure:
    """what plot() hands back: every attribute is a function that does nothing"""

    def __getattr__(self, name):
        return lambda *a, **k: None

    def __iter__(self):
        return iter([])


class OptReturn:
    def __init__(self, params, **kwargs):
        self.p = self.params = params
        for k, v in kwargs.items():
            setattr(self, k, v)



def _master_times(clocks) -> np.ndarray:
    """the steps of a run: one clock alone gives its bars in their order (bars with equal stamps, e.g. fill bars of
    a filter, stay steps of their own, as backtrader delivers every bar); several are merged in time order, a stamp
    repeated as often as the clock that has it most often has it"""
    if not clocks:
        return np.array([])
    if len(clocks) == 1:
        return np.array(clocks[0].dt, dtype=float)
    allu = np.unique(np.concatenate([c.dt for c in clocks]))
    rep = np.ones(len(allu), dtype=int)
    for c in clocks:
        u, cnt = np.unique(c.dt, return_counts=True)
        pos = np.searchsorted(allu, u)
        rep[pos] = np.maximum(rep[pos], cnt)
    return np.repeat(allu, rep)


def _clock_ends(times, clocks) -> list:
    """per clock: how many of its bars are out after each step (the m-th step on a stamp takes up to the m-th bar
    of the clock on that stamp)"""
    n = len(times)
    if len(clocks) == 1 and clocks[0].length == n:
        return [np.arange(1, n + 1)]
    occ = np.arange(n) - np.searchsorted(times, times, side="left")
    out = []
    for c in clocks:
        left = np.searchsorted(c.dt, times, side="left")
        right = np.searchsorted(c.dt, times, side="right")
        out.append(left + np.minimum(occ + 1, right - left))
    return out

class Cerebro(MetaBase):
    params = (("preload", True), ("runonce", True), ("maxcpus", None), ("stdstats", True), ("oldbuysell", False),
              ("oldtrades", False), ("lookahead", 0), ("exactbars", False), ("optdatas", True), ("optreturn", True),
              ("objcache", False), ("live", False), ("writer", False), ("tradehistory", False), ("oldsync", False),
              ("tz", None), ("cheat_on_open", False), ("broker_coo", True), ("quicknotify", False))

    def __init__(self, *args, **kwargs):
        self._broker = BackBroker()
        self.datas = []
        self.datasbyname = collections.OrderedDict()
        self.strats = []
        self.optcbs = []
        self.observers = []
        self.analyzers = []
        self.indicators = []
        self.sizers = {}
        self.writers = []
        self.storecbs = []
        self.datacbs = []
        self.signals = []
        self.stores = []
        self.feeds = []
        self.runstrats = []
        self.runningstrats = []
        self._signal_strat = (None, (), {})
        self._signal_concurrent = False
        self._signal_accumulate = False
        self._timers = []
        self._dataid = itertools.count(1)
        self._event_stop = False
        self._dooptimize = False
        self._exactbars = 0
        self._dorunonce = True
        self._dopreload = True

    # ------------------------------------------------------------------ setup
    def setbroker(self, broker):
        self._broker = broker
        broker.cerebro = self
        return broker

    def getbroker(self):
        return self._broker

    broker = property(getbroker, setbroker)

    def addstore(self, store):
        if store not in self.stores:
            self.stores.append(store)

    def adddata(self, data, name=None):
        if name is not None:
            data._name = name
        data._id = next(self._dataid)
        data.setenvironment(self)
        self.datas.append(data)
        self.datasbyname[data._name] = data
        return data

    def resampledata(self, dataname, name=None, **kwargs):
        """backtrader preloads no data of a run with a resampled data, so such a run is in next mode.
        backtrader hangs the resampler on the data itself (on a clone when the data is already one of the run), so
        the script's own reference to the source reads the resampled bars (an analyzer with data=source, source[0]);
        here a private copy of the source feeds the resampler and the object passed in becomes the resampled data"""
        src = dataname
        morph = (isinstance(dataname, AbstractDataBase) and not isinstance(dataname, _ResampledData)
                 and not any(dataname is x for x in self.datas))
        if morph:
            src = copy.copy(dataname)
        data = _ResampledData(dataname=src)
        data._ql_opts = dict(kwargs)
        data._name = name if name is not None else getattr(dataname, "_name", "")
        if morph:
            dataname.__class__ = data.__class__
            dataname.__dict__ = data.__dict__
            data = dataname
        return self.adddata(data, name=name)

    def replaydata(self, dataname, name=None, **kwargs):
        """as resampledata (a run in next mode)"""
        data = self.resampledata(dataname, name=name, **kwargs)
        data._ql_replay = True
        data.replaying = True
        return data

    def _disable_runonce(self):
        """backtrader's switch to next mode (an indicator that needs it, such as Heikin-Ashi)"""
        self._dorunonce = _Ctx.runonce = False

    def chaindata(self, *args, **kwargs):
        from .feeds import Chainer
        data = Chainer(*args)
        return self.adddata(data, name=kwargs.get("name"))

    def rolloverdata(self, *args, **kwargs):
        from .feeds import RollOver
        data = RollOver(*args, **{k: v for k, v in kwargs.items() if k != "name"})
        return self.adddata(data, name=kwargs.get("name"))

    def addstrategy(self, strategy, *args, **kwargs):
        self.strats.append([(strategy, args, kwargs)])
        return len(self.strats) - 1

    @staticmethod
    def _ql_iterize(values):
        """strings and single values become one-value tuples, iterables stay"""
        return [(v,) if isinstance(v, (str, bytes)) or not hasattr(v, "__iter__") else v for v in values]

    def optstrategy(self, strategy, *args, **kwargs):
        """every combination of the iterable arguments (itertools.product, the last parameter varies fastest); run()
        runs each combination as a run of its own"""
        self._dooptimize = True
        keys = list(kwargs)
        optargs = list(itertools.product(*self._ql_iterize(args)))
        optkwargs = [dict(zip(keys, vals)) for vals in itertools.product(*self._ql_iterize(kwargs.values()))]
        self.strats.append([(strategy, a, kw) for a in optargs for kw in optkwargs])
        return len(self.strats) - 1

    def optcallback(self, cb):
        self.optcbs.append(cb)

    def addanalyzer(self, ancls, *args, **kwargs):
        self.analyzers.append((ancls, args, kwargs))

    def addobserver(self, obscls, *args, **kwargs):
        self.observers.append((False, obscls, args, kwargs))

    def addobservermulti(self, obscls, *args, **kwargs):
        self.observers.append((True, obscls, args, kwargs))

    def addindicator(self, indcls, *args, **kwargs):
        self.indicators.append((indcls, args, kwargs))

    def addsizer(self, sizercls, *args, **kwargs):
        self.sizers[None] = (sizercls, args, kwargs)

    def addsizer_byidx(self, idx, sizercls, *args, **kwargs):
        self.sizers[idx] = (sizercls, args, kwargs)

    def addwriter(self, wrtcls, *args, **kwargs):
        self.writers.append((wrtcls, args, kwargs))

    def addcalendar(self, cal):
        self._calendar = cal

    def addtz(self, tz):
        self.p.tz = tz

    def add_signal(self, sigtype, sigcls, *sigargs, **sigkwargs):
        self.signals.append((sigtype, sigcls, sigargs, sigkwargs))

    def signal_strategy(self, stratcls, *args, **kwargs):
        self._signal_strat = (stratcls, args, kwargs)

    def signal_concurrent(self, onoff):
        self._signal_concurrent = onoff

    def signal_accumulate(self, onoff):
        self._signal_accumulate = onoff

    def addsizer_default(self, *args, **kwargs):
        self.addsizer(*args, **kwargs)

    def notify_store(self, msg, *args, **kwargs):
        pass

    def notify_data(self, data, status, *args, **kwargs):
        pass

    def notify_timer(self, timer, when, *args, **kwargs):
        pass

    def add_timer(self, when, offset=_dt.timedelta(), repeat=_dt.timedelta(), weekdays=[], weekcarry=False,
                  monthdays=[], monthcarry=True, allow=None, tzdata=None, strats=False, cheat=False, *args,
                  **kwargs):
        t = Timer(len(self._timers), self, strats, when, offset, repeat, weekdays, weekcarry, monthdays,
                  monthcarry, allow, tzdata, cheat, *args, **kwargs)
        self._timers.append(t)
        return t

    def runstop(self):
        self._event_stop = True

    def plot(self, plotter=None, numfigs=1, iplot=True, start=None, end=None, width=16, height=9, dpi=300,
             tight=True, use=None, **kwargs):
        """QuantroLean draws nothing; returns one empty figure per strategy so `cerebro.plot()[0][0]` works"""
        return [[_NoFigure()] for _ in (self.runstrats or [None])]

    def save(self, *args, **kwargs):
        pass

    # ------------------------------------------------------------------ run
    def run(self, **kwargs):
        for k, v in kwargs.items():
            if k in self.p._getkeys():
                setattr(self.p, k, v)
        if self.signals and not self.strats:
            cls, sargs, skw = self._signal_strat
            skw = dict(skw)
            skw.update(signals=self.signals, _accumulate=self._signal_accumulate,
                       _concurrent=self._signal_concurrent)
            self.strats.append([(cls or SignalStrategy, sargs, skw)])
        elif self.signals:
            for entry in self.strats:
                cls, sargs, skw = entry[0]
                if issubclass(cls, SignalStrategy) and "signals" not in skw:
                    skw = dict(skw, signals=self.signals)
                    entry[0] = (cls, sargs, skw)
        if not self.datas:
            return []
        if not self.strats:                 # datas but no strategy: backtrader runs its base Strategy
            self.addstrategy(Strategy)
        self.runstrats = []
        for combo in itertools.product(*self.strats):  # one run per combination (optstrategy), else one run
            strategies = self._run_once(list(combo))
            if self._dooptimize and self.p.optreturn:
                strategies = [OptReturn(s.params, analyzers=s.analyzers, strategycls=type(s)) for s in strategies]
            self.runstrats.append(strategies)
            if self._dooptimize:
                for cb in self.optcbs:
                    cb(strategies)
            else:
                break
        if not self._dooptimize:
            return self.runstrats[0] if self.runstrats else []
        return self.runstrats

    def _ql_resample_visibility(self):
        """backtrader steps by the plain datas when there are any: a bar resampled to minutes or seconds shows on the
        first step at or after its stamp (one past the plain datas' end on a step of its own); a bar resampled to
        days or longer whose source is a data of the run shows on the first step of any plain data after its period
        has ended (a later bar of another data closes it as well as the source's next bar)"""
        plain = [d.clock.dt for d in self.datas if not isinstance(d, _ResampledData) and len(d.clock.dt)]
        if not plain:
            return
        steps = np.unique(np.concatenate(plain))
        for d in self.datas:
            if not isinstance(d, _ResampledData) or not len(d.clock.dt):
                continue
            if d.__dict__.get("_ql_subday"):
                stamps = d.lines.datetime.arr
                pos = np.searchsorted(steps, stamps, side="left")
                d.clock.dt[:] = np.where(pos < len(steps), steps[np.minimum(pos, len(steps) - 1)], stamps)
                continue
            if d._ql_opts.get("_rsonly"):
                continue
            stamps = d.lines.datetime.arr
            pos = np.searchsorted(steps, stamps, side="right")
            later = np.where(pos < len(steps), steps[np.minimum(pos, len(steps) - 1)], np.inf)
            d.clock.dt[:] = np.minimum(d.clock.dt, later)

    def _run_once(self, entries):
        _reset_ctx()
        _Ctx.cerebro = self
        _Ctx.datas = list(self.datas)
        p = self.p
        self._dorunonce = bool(p.runonce) and bool(p.preload) and not int(p.exactbars or 0) \
            and not any(isinstance(d, _ResampledData) for d in self.datas) \
            and not (p.live or any(d.islive() for d in self.datas))
        _Ctx.runonce = self._dorunonce
        _Ctx.preload = bool(p.preload) and int(p.exactbars or 0) < 1 \
            and not any(isinstance(d, _ResampledData) for d in self.datas) \
            and not (p.live or any(d.islive() for d in self.datas))
        for d in self.datas:
            if isinstance(d, _ResampledData):           # its source not among the datas: bars show at their stamp
                d._ql_opts["_rsonly"] = d._ql_opts.get("_clonefilter", False) or all(
                    d.data is not x for x in self.datas)  # so do a DataClone's with a Resampler filter
                d._ql_later_run()                       # its filter as the last run left it
            d._ql_start()
        self._ql_resample_visibility()
        clocks = []
        for d in self.datas:
            c = d.clock
            if all(c is not x for x in clocks):
                clocks.append(c)
        times = _master_times(clocks)
        master = Clock(times)
        _Ctx.run_clock = master
        _Ctx.clocks = clocks + [master]
        broker = self._broker
        broker.cerebro = self
        broker.start()
        if self.p.cheat_on_open and self.p.broker_coo and hasattr(broker, "set_coo"):
            broker.set_coo(True)
        strats = []
        for idx, (cls, sargs, skwargs) in enumerate(entries):
            strat = cls(*sargs, **skwargs)
            if '_id' not in strat.__dict__:
                strat._id = idx
            dtl = strat.lines.datetime
            if dtl.arr.shape[0] == times.shape[0]:    # not when __init__ bound it to a data's (self.datetime = ...)
                dtl.arr[:] = times
            for icls, iargs, ikw in self.indicators:
                _Ctx.owners.append(strat)
                try:
                    icls(*iargs, **ikw)
                finally:
                    _Ctx.owners.pop()
            for ancls, aargs, akw in self.analyzers:
                strat._addanalyzer(ancls, *aargs, **akw)
            sizer = self.sizers.get(idx, self.sizers.get(None))
            if sizer is not None:
                strat._addsizer(sizer[0], *sizer[1], **sizer[2])
            if self.p.stdstats:
                from . import observers as obs
                strat._addobserver(False, obs.Broker)
                strat._addobserver(True, obs.BuySell, barplot=not self.p.oldbuysell)
                strat._addobserver(False, obs.Trades if len(strat.datas) == 1 else obs.DataTrades)
            for multi, ocls, oargs, okw in self.observers:
                strat._addobserver(multi, ocls, *oargs, **okw)
            strat._tradehistoryon = strat._tradehistoryon or self.p.tradehistory
            strats.append(strat)
        self.runningstrats = strats
        if self._dorunonce:
            _ql_once_paths(_Ctx.registry)
        _compute_registry(_Ctx.registry)
        _Ctx.stage = 2
        for strat in strats:
            strat._ql_periodset()
            _Ctx.strategy = strat
            for a in strat._ql_all_analyzers():
                a._start()
            for o in strat._ql_all_observers():
                o._start()
            strat.start()
        # the writers start after the strategies, as in backtrader (WriterFile opens its out file there)
        writers = [wcls(*wargs, **wkw) for wcls, wargs, wkw in self.writers]
        for w in writers:
            w.start()
        for d in self.datas:        # a replay filter left inside a bar: backtrader's first update of this run fails
            if isinstance(d, _ResampledData) and d._ql_fail:
                raise IndexError("array assignment index out of range")
        if self._dorunonce:
            _core._ql_freeze(strats)
        _Ctx.frozen = self._dorunonce
        try:
            self._loop(strats, master, clocks)
        finally:
            _Ctx.frozen = False
        for strat in strats:
            strat.stop()
            for a in strat._ql_all_analyzers():
                a._stop()
            for o in strat._ql_all_observers():
                o.stop()
        broker.stop()
        for w in writers:
            w.stop()
        return strats

    def _route_notifications(self, strats):
        broker = self._broker
        while True:
            order = broker.get_notification()
            if order is None:
                break
            owner = order.owner if isinstance(order.owner, Strategy) else strats[0]
            owner._ql_addnotification(order, quick=self.p.quicknotify)

    def _fire_timers(self, strats, now, cheat):
        """notify_timer with the timer's scheduled moment as `when` (not the step time)"""
        data0 = self.datas[0] if self.datas else None
        for t in self._timers:
            when = t.check(now, data0) if t.cheat == cheat else None
            if when is None:
                continue
            self.notify_timer(t, when, *t.args, **t.kwargs)
            if t.strats:
                for s in strats:
                    s.notify_timer(t, when, *t.args, **t.kwargs)
        for s in strats:
            for t in s._ql_timers:
                when = t.check(now, data0) if t.cheat == cheat else None
                if when is not None:
                    s.notify_timer(t, when, *t.args, **t.kwargs)

    def _step_view(self, master, clocks, i, before, heads, ahead):
        """ahead: the feeds on the new bar, the strategy, its indicators and its clock still on the previous one
        (cheat phase and timers); else everything on the new bar"""
        if ahead:
            master.idx = i - 1
            for k, c in enumerate(clocks):
                c.idx = before[k] - 1
                c.lead = heads[k] - before[k]
        else:
            master.idx = i
            for k, c in enumerate(clocks):
                c.lead = 0
                c.idx = heads[k] - 1

    def _loop(self, strats, master, clocks):
        times = master.dt
        n = len(times)
        heads = [0] * len(clocks)
        for c in clocks:
            c.idx = -1
        has_timers = bool(self._timers) or any(s._ql_timers for s in strats)
        ends = _clock_ends(times, clocks)
        for i in range(n):
            t = times[i]
            before = list(heads)
            for k in range(len(clocks)):
                heads[k] = int(ends[k][i])
            now = num2date(t) if has_timers else None
            if has_timers or self.p.cheat_on_open:
                # cheat-on-open phase: the feeds already show the new bar, the strategy, its indicators and its
                # clock still stand on the previous one
                self._step_view(master, clocks, i, before, heads, True)
                _Ctx.opening = True   # [OPEN-READ]
                if has_timers:
                    self._fire_timers(strats, now, cheat=True)
                if self.p.cheat_on_open:
                    for s in strats:
                        status = s._getminperstatus()
                        if status < 0:
                            s.next_open()
                        elif status == 0:
                            s.nextstart_open()
                        else:
                            s.prenext_open()
                _Ctx.opening = False
            self._step_view(master, clocks, i, before, heads, False)
            self._broker.next()
            if self.p.quicknotify:
                # backtrader hands each notification over as the broker gives it out, before the strategy steps
                # (cerebro.py _brokernotify): len(self) and the indicators still stand on the previous bar
                self._step_view(master, clocks, i, before, heads, True)
                self._route_notifications(strats)
                self._step_view(master, clocks, i, before, heads, False)
            else:
                self._route_notifications(strats)
            if self._event_stop:
                return
            if has_timers:
                # after the broker has filled this bar's orders, before the strategy's step: the view of the cheat
                # phase again
                self._step_view(master, clocks, i, before, heads, True)
                self._fire_timers(strats, now, cheat=False)
                self._step_view(master, clocks, i, before, heads, False)
            for s in strats:
                s._ql_notify()
                status = s._getminperstatus()
                if status < 0:
                    s.next()
                elif status == 0:
                    s.nextstart()
                else:
                    s.prenext()
                for a in s._ql_all_analyzers():
                    if status < 0:
                        a._next()
                    elif status == 0:
                        a._nextstart()
                    else:
                        a._prenext()
                if s._ql_obs_clock is not None:
                    s._ql_obs_clock.idx = master.idx
                for o in s._ql_all_observers():
                    o.next()
                s.clear()          # a strategy of its own clear() replaces this, as in backtrader
                if self._event_stop:
                    return


_core.Cerebro = Cerebro
