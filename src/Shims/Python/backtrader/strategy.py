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
"""The strategy: orders, positions, notifications and the per-bar calls.

Per step of the run: the broker tries the pending orders on the new bars, the strategy gets the order and trade
notifications, then prenext / nextstart / next depending on whether every indicator it created has its first
value on its data (per data: the largest minimum period of the indicators living on that data's bars)."""
from __future__ import annotations

import collections
import copy

from . import _core
from ._core import _Ctx, DotDict
from .lineiterator import LineIterator, clock_of
from .order import Order
from .timer import Timer
from .sizers import FixedSize
from .trade import Trade


class StrategySkipError(Exception):
    pass


class ItemCollection:
    """a list whose items are also attributes by name"""

    def __init__(self):
        self._items = []
        self._names = []

    def __len__(self):
        return len(self._items)

    def append(self, item, name=None):
        setattr(self, name, item)
        self._items.append(item)
        if name:
            self._names.append(name)

    def __getitem__(self, key):
        return self._items[key]

    def __iter__(self):
        return iter(self._items)

    def getnames(self):
        return self._names

    def getitems(self):
        return zip(self._names, self._items)

    def getbyname(self, name):
        return self._items[self._names.index(name)]


class Strategy(LineIterator):
    _ql_kind = "strategy"
    csv = True
    lines = ("datetime",)
    _ltype = 2
    IndType, StratType, ObsType = range(3)

    def __init__(self, *args, **kwargs):
        pass

    def _ql_pre_init(self, args, kwargs):
        cerebro = _Ctx.cerebro
        self.env = self.cerebro = cerebro
        self.broker = cerebro.broker if cerebro is not None else None
        self._sizer = FixedSize()
        self._sizer.set(self, self.broker)
        self._orders = []
        self._orderspending = []
        self._trades = collections.defaultdict(lambda: collections.defaultdict(list))
        self._tradespending = []
        self._tradehistoryon = False
        self.analyzers = ItemCollection()
        self._slave_analyzers = []
        self.observers = self.stats = ItemCollection()
        self._ql_multi_observers = []
        self._ql_obs_clock = None
        _Ctx.strategy = self
        self._alnames = collections.defaultdict(int)
        self._ql_timers = []
        args, kwargs = super()._ql_pre_init(args, kwargs)
        self.datas = list(_Ctx.datas)
        self.ddatas = {d: None for d in self.datas}
        self.dnames = DotDict((getattr(d, "_name", "") or f"data{i}", d) for i, d in enumerate(self.datas))
        self._clock = self
        return args, kwargs

    def _ql_periodset(self):
        """per data: the largest minimum period among the indicators and line operations the strategy created on
        that data's bars (the data's own 1 when there are none)"""
        by_clock = collections.defaultdict(list)
        for c in self._ql_children:
            try:
                clk = c.lines[0].clock if len(c.lines) else None
            except (AttributeError, TypeError):
                clk = getattr(c, "clock", None)
            if clk is not None:
                by_clock[id(clk)].append(c._minperiod)
        self._ql_minperiods = []
        for d in self.datas:
            found = by_clock.get(id(clock_of(d)))
            self._ql_minperiods.append((max(found) if found else d._minperiod) + self._ql_extra_mp)

    def _addanalyzer_slave(self, ancls, *anargs, **ankwargs):
        _Ctx.strategy = self
        analyzer = ancls(*anargs, **ankwargs)
        self._slave_analyzers.append(analyzer)
        return analyzer

    def _ql_all_analyzers(self):
        return list(self.analyzers) + self._slave_analyzers

    def addminperiod(self, minperiod):
        self._ql_extra_mp += minperiod - 1

    def _getminperstatus(self):
        return max((mp - len(d) for mp, d in zip(self._ql_minperiods, self.datas)), default=0)

    # -- hooks
    def start(self):
        pass

    def stop(self):
        pass

    def notify_order(self, order):
        pass

    def notify_trade(self, trade):
        pass

    def notify_cashvalue(self, cash, value):
        pass

    def notify_fund(self, cash, value, fundvalue, shares):
        pass

    def notify_store(self, msg, *args, **kwargs):
        pass

    def notify_data(self, data, status, *args, **kwargs):
        pass

    def notify_timer(self, timer, when, *args, **kwargs):
        pass

    def prenext_open(self):
        pass

    def nextstart_open(self):
        self.next_open()

    def next_open(self):
        pass

    # -- data and positions
    def getdatanames(self):
        return list(self.env.datasbyname.keys())

    def getdatabyname(self, name):
        return self.env.datasbyname[name]

    def getposition(self, data=None, broker=None):
        data = data if data is not None else self.datas[0]
        return (broker or self.broker).getposition(data)

    getpositionbyname = lambda self, name=None, broker=None: self.getposition(  # noqa: E731
        self.getdatabyname(name) if name else self.datas[0], broker)

    @property
    def position(self):
        return self.getposition()

    def getpositions(self, broker=None):
        return (broker or self.broker).positions

    positions = property(getpositions)

    def getpositionsbyname(self, broker=None):
        positions = (broker or self.broker).positions
        return collections.OrderedDict((d._name, positions[d]) for d in self.datas)

    positionsbyname = property(getpositionsbyname)

    def getsizer(self):
        return self._sizer

    def setsizer(self, sizer):
        self._sizer = sizer
        sizer.set(self, self.broker)
        return sizer

    sizer = property(getsizer, setsizer)

    def getsizing(self, data=None, isbuy=True):
        data = data if data is not None else self.datas[0]
        return self._sizer.getsizing(data, isbuy=isbuy)

    def set_tradehistory(self, onoff=True):
        self._tradehistoryon = onoff

    def add_timer(self, when, offset=None, repeat=None, weekdays=[], weekcarry=False, monthdays=[],
                  monthcarry=True, allow=None, tzdata=None, strats=False, cheat=False, *args, **kwargs):
        t = Timer(len(self._ql_timers), self, False, when, offset, repeat, weekdays, weekcarry, monthdays,
                  monthcarry, allow, tzdata, cheat, *args, **kwargs)
        self._ql_timers.append(t)
        return t

    def getindicators(self):
        return [c for c in self._ql_children if isinstance(c, LineIterator)]

    def getobservers(self):
        return list(self.observers)

    # -- orders
    def _data_of(self, data):
        if isinstance(data, str):
            return self.getdatabyname(data)
        return data if data is not None else self.datas[0]

    def buy(self, data=None, size=None, price=None, plimit=None, exectype=None, valid=None, tradeid=0, oco=None,
            trailamount=None, trailpercent=None, parent=None, transmit=True, **kwargs):
        data = self._data_of(data)
        size = size if size is not None else self.getsizing(data, isbuy=True)
        if size:
            return self.broker.buy(self, data, size=abs(size), price=price, plimit=plimit, exectype=exectype,
                                   valid=valid, tradeid=tradeid, oco=oco, trailamount=trailamount,
                                   trailpercent=trailpercent, parent=parent, transmit=transmit, **kwargs)
        return None

    def sell(self, data=None, size=None, price=None, plimit=None, exectype=None, valid=None, tradeid=0, oco=None,
             trailamount=None, trailpercent=None, parent=None, transmit=True, **kwargs):
        data = self._data_of(data)
        size = size if size is not None else self.getsizing(data, isbuy=False)
        if size:
            return self.broker.sell(self, data, size=abs(size), price=price, plimit=plimit, exectype=exectype,
                                    valid=valid, tradeid=tradeid, oco=oco, trailamount=trailamount,
                                    trailpercent=trailpercent, parent=parent, transmit=transmit, **kwargs)
        return None

    def close(self, data=None, size=None, **kwargs):
        data = self._data_of(data)
        possize = self.getposition(data, self.broker).size
        size = abs(size if size is not None else possize)
        if possize > 0:
            return self.sell(data=data, size=size, **kwargs)
        if possize < 0:
            return self.buy(data=data, size=size, **kwargs)
        return None

    def cancel(self, order):
        self.broker.cancel(order)

    def _bracket(self, entry, exit_, data, size, price, plimit, exectype, valid, tradeid, trailamount, trailpercent,
                 oargs, stopprice, stopexec, stopargs, limitprice, limitexec, limitargs, kwargs):
        """entry order plus a protective stop and a take-profit limit as its children; only the last order of the
        three is transmitted, which sends the whole group"""
        common = dict(data=data, valid=valid, tradeid=tradeid, trailamount=trailamount, trailpercent=trailpercent)
        first = dict(common, size=size, price=price, plimit=plimit, exectype=exectype)
        first.update(oargs)
        first.update(kwargs)
        first["transmit"] = stopexec is None and limitexec is None
        parent = entry(**first)
        if parent is None:
            return [None, None, None]
        legs = []
        for exec_, px, extra, last in ((stopexec, stopprice, stopargs, limitexec is None),
                                       (limitexec, limitprice, limitargs, True)):
            if exec_ is None:
                legs.append(None)
                continue
            child = dict(common, price=px, exectype=exec_)
            child.update(extra)
            child.update(kwargs)
            child.update(parent=parent, transmit=last, size=abs(parent.size))
            legs.append(exit_(**child))
        return [parent] + legs

    def buy_bracket(self, data=None, size=None, price=None, plimit=None, exectype=Order.Limit, valid=None,
                    tradeid=0, trailamount=None, trailpercent=None, oargs={}, stopprice=None, stopexec=Order.Stop,
                    stopargs={}, limitprice=None, limitexec=Order.Limit, limitargs={}, **kwargs):
        return self._bracket(self.buy, self.sell, data, size, price, plimit, exectype, valid, tradeid, trailamount,
                             trailpercent, oargs, stopprice, stopexec, stopargs, limitprice, limitexec, limitargs,
                             kwargs)

    def sell_bracket(self, data=None, size=None, price=None, plimit=None, exectype=Order.Limit, valid=None,
                     tradeid=0, trailamount=None, trailpercent=None, oargs={}, stopprice=None, stopexec=Order.Stop,
                     stopargs={}, limitprice=None, limitexec=Order.Limit, limitargs={}, **kwargs):
        return self._bracket(self.sell, self.buy, data, size, price, plimit, exectype, valid, tradeid, trailamount,
                             trailpercent, oargs, stopprice, stopexec, stopargs, limitprice, limitexec, limitargs,
                             kwargs)

    def order_target_size(self, data=None, target=0, **kwargs):
        data = self._data_of(data)
        possize = self.getposition(data, self.broker).size
        if not target and possize:
            return self.close(data=data, size=possize, **kwargs)
        if target > possize:
            return self.buy(data=data, size=target - possize, **kwargs)
        if target < possize:
            return self.sell(data=data, size=possize - target, **kwargs)
        return None

    def order_target_value(self, data=None, target=0.0, price=None, **kwargs):
        data = self._data_of(data)
        possize = self.getposition(data, self.broker).size
        if not target and possize:
            return self.close(data=data, size=possize, price=price, **kwargs)
        value = self.broker.getvalue(datas=[data])
        comminfo = self.broker.getcommissioninfo(data)
        price = price if price is not None else data.close[0]
        if target > value:
            size = comminfo.getsize(price, target - value)
            return self.buy(data=data, size=size, price=price, **kwargs)
        if target < value:
            size = comminfo.getsize(price, value - target)
            return self.sell(data=data, size=size, price=price, **kwargs)
        return None

    def order_target_percent(self, data=None, target=0.0, **kwargs):
        data = self._data_of(data)
        target *= self.broker.getvalue()
        return self.order_target_value(data=data, target=target, **kwargs)

    # -- run-time plumbing (called by Cerebro)
    def _ql_addnotification(self, order):
        """an order snapshot from the broker: queue it and turn its new fills into trade updates"""
        self._orderspending.append(order)
        if not order.executed.size:
            return
        tdata = order.data._compensate if order.data._compensate is not None else order.data
        book = self._trades[tdata][order.tradeid]

        def fresh():
            t = Trade(data=tdata, tradeid=order.tradeid, historyon=self._tradehistoryon)
            book.append(t)
            return t

        def report(t):
            self._tradespending.append(copy.copy(t))

        for bit in order.executed.iterpending():
            if bit is None:
                break
            trade = book[-1] if book else fresh()
            if bit.closed:
                trade.update(order, bit.closed, bit.price, bit.closedvalue, bit.closedcomm, bit.pnl,
                             comminfo=order.comminfo)
                if trade.isclosed:
                    report(trade)
            if bit.opened:
                if trade.isclosed:
                    trade = fresh()
                trade.update(order, bit.opened, bit.price, bit.openedvalue, bit.openedcomm, bit.pnl,
                             comminfo=order.comminfo)
                if trade.isclosed:
                    report(trade)
            if trade.justopened:
                report(trade)

    def _ql_notify(self):
        """hand this step's order and trade notifications to the strategy and its analyzers (the queues are
        emptied by _ql_clear after the observers have seen them)"""
        for order in self._orderspending:
            if order.exectype != order.Historical or order.histnotify:
                self.notify_order(order)
            for a in self._ql_all_analyzers():
                a._notify_order(order)
        for trade in self._tradespending:
            self.notify_trade(trade)
            for a in self._ql_all_analyzers():
                a._notify_trade(trade)
        b = self.broker
        cash, value, fundvalue, fundshares = b.getcash(), b.getvalue(), b.fundvalue, b.fundshares
        self.notify_cashvalue(cash, value)
        self.notify_fund(cash, value, fundvalue, fundshares)
        for a in self._ql_all_analyzers():
            a._notify_cashvalue(cash, value)
            a._notify_fund(cash, value, fundvalue, fundshares)

    def _ql_clear(self):
        self._orders.extend(self._orderspending)
        self._orderspending = []
        self._tradespending = []

    def _addanalyzer(self, ancls, *anargs, **ankwargs):
        anname = ankwargs.pop("_name", "") or ancls.__name__.lower()
        nsuffix = self._alnames[anname]
        self._alnames[anname] += 1
        if nsuffix:
            anname += str(nsuffix)
        _Ctx.strategy = self
        analyzer = ancls(*anargs, **ankwargs)
        self.analyzers.append(analyzer, anname)

    def _addobserver(self, multi, obscls, *obsargs, **obskwargs):
        """one observer; with multi one per data, kept as a list under the name (stats.<name>[i]) and run like
        the others, but not part of the collection's names and iteration"""
        obsname = obskwargs.pop("obsname", "") or obscls.__name__.lower()
        if getattr(obscls, "_ql_line_per_data", False):
            names = tuple(getattr(d, "_name", "") or f"data{i}" for i, d in enumerate(self.datas))
            obscls = type(obscls.__name__, (obscls,), {"lines": names, "_ql_line_per_data": False,
                                                       "__module__": obscls.__module__})
        _Ctx.strategy = self
        _Ctx.owners.append(self)
        try:
            if multi:
                made = [obscls(d, *obsargs, **obskwargs) for d in self.datas]
            else:
                made = obscls(*obsargs, **obskwargs)
        finally:
            _Ctx.owners.pop()
        if multi:
            setattr(self.observers, obsname, made)
            self._ql_multi_observers.extend(made)
        else:
            self.observers.append(made, obsname)

    def _ql_all_observers(self):
        return list(self.observers) + self._ql_multi_observers

    def _addsizer(self, sizer, *args, **kwargs):
        if sizer is None:
            self.setsizer(FixedSize())
        else:
            self.setsizer(sizer(*args, **kwargs))


class MetaStrategy(type(Strategy)):
    pass


class SignalStrategy(Strategy):
    """trades on signal lines: > 0 long, < 0 short (backtrader's signal types)"""
    params = (("signals", []), ("_accumulate", False), ("_concurrent", False), ("_data", None))

    def _ql_pre_init(self, args, kwargs):
        # before any __init__: a subclass's own __init__ (not calling this one) may add signals with signal_add
        self._signals = collections.defaultdict(list)
        self._sentinel = None
        return super()._ql_pre_init(args, kwargs)

    def __init__(self, *args, **kwargs):
        for sigtype, sigcls, sigargs, sigkwargs in self.p.signals:
            self._signals[sigtype].append(sigcls(*sigargs, **sigkwargs))

    # which kinds of signal the strategy has: read when trading, so signals added in any __init__ count
    def _has(self, name):
        from . import signal as _s
        return bool(self._signals[getattr(_s, name)])

    _longshort = property(lambda self: self._has("SIGNAL_LONGSHORT"))
    _long = property(lambda self: self._has("SIGNAL_LONG"))
    _short = property(lambda self: self._has("SIGNAL_SHORT"))
    _longexit = property(lambda self: self._has("SIGNAL_LONGEXIT"))
    _shortexit = property(lambda self: self._has("SIGNAL_SHORTEXIT"))

    def signal_add(self, sigtype, signal):
        self._signals[sigtype].append(signal)

    def _sig(self, sigtype):
        sigs = self._signals[sigtype]
        if not sigs:
            return False, False
        vals = [s[0] for s in sigs]
        return all(v > 0 for v in vals), all(v < 0 for v in vals)

    def next(self):
        from .signal import (SIGNAL_LONG, SIGNAL_LONGEXIT, SIGNAL_LONGSHORT, SIGNAL_SHORT, SIGNAL_SHORTEXIT)
        if self._sentinel is not None and self._sentinel.alive():
            return
        lsl, lss = self._sig(SIGNAL_LONGSHORT)
        ll, _ = self._sig(SIGNAL_LONG)
        _, ss = self._sig(SIGNAL_SHORT)
        _, lxs = self._sig(SIGNAL_LONGEXIT)
        sxl, _ = self._sig(SIGNAL_SHORTEXIT)
        golong = lsl or ll
        goshort = lss or ss
        size = self.position.size
        if size > 0:
            if goshort or lxs or (lss and self._longshort):
                self._sentinel = self.close()
                if goshort and (self._longshort or self._short):
                    self._sentinel = self.sell()
        elif size < 0:
            if golong or sxl:
                self._sentinel = self.close()
                if golong and (self._longshort or self._long):
                    self._sentinel = self.buy()
        else:
            if golong:
                self._sentinel = self.buy()
            elif goshort and (self._longshort or self._short):
                self._sentinel = self.sell()


StrategyBase = Strategy
_core.ItemCollection = ItemCollection


MetaSigStrategy = MetaStrategy
