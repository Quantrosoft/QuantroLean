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
"""Orders: what was asked (created), what happened (executed, one bit per fill), status and notifications.
A sell order carries a negative size."""
from __future__ import annotations

import collections
import copy
import datetime
import itertools

from ._core import date2num, engine_close, num2date
from .utils import AutoOrderedDict


class OrderExecutionBit:
    def __init__(self, dt=None, size=0, price=0.0, closed=0, closedvalue=0.0, closedcomm=0.0, opened=0,
                 openedvalue=0.0, openedcomm=0.0, pnl=0.0, psize=0, pprice=0.0):
        self.dt, self.size, self.price = dt, size, price
        self.closed, self.opened = closed, opened
        self.closedvalue, self.openedvalue = closedvalue, openedvalue
        self.closedcomm, self.openedcomm = closedcomm, openedcomm
        self.value = closedvalue + openedvalue
        self.comm = closedcomm + openedcomm
        self.pnl, self.psize, self.pprice = pnl, psize, pprice


class OrderData:
    def __init__(self, dt=None, size=0, price=0.0, pricelimit=0.0, remsize=0, pclose=0.0, trailamount=0.0,
                 trailpercent=0.0):
        self.pclose = pclose
        self.exbits = collections.deque()
        self.p1, self.p2 = 0, 0
        self.dt = dt
        self.size = size
        self.remsize = remsize
        self.price = price
        self.pricelimit = pricelimit
        self.trailamount = trailamount
        self.trailpercent = trailpercent
        if not pricelimit:
            self.pricelimit = price
        if pricelimit and not price:
            self.price = pricelimit
        self.value = 0.0
        self.comm = 0.0
        self.margin = None
        self.pnl = 0.0
        self.psize = 0
        self.pprice = 0

    def _getplimit(self):
        return self._plimit

    def _setplimit(self, val):
        self._plimit = val

    plimit = property(_getplimit, _setplimit)

    def __len__(self):
        return len(self.exbits)

    def __getitem__(self, key):
        return self.exbits[key]

    def add(self, dt, size, price, closed=0, closedvalue=0.0, closedcomm=0.0, opened=0, openedvalue=0.0,
            openedcomm=0.0, pnl=0.0, psize=0, pprice=0.0):
        self.addbit(OrderExecutionBit(dt, size, price, closed, closedvalue, closedcomm, opened, openedvalue,
                                      openedcomm, pnl, psize, pprice))

    def addbit(self, exbit):
        self.exbits.append(exbit)
        self.remsize -= exbit.size
        self.dt = exbit.dt
        oldvalue = self.size * self.price
        newvalue = exbit.size * exbit.price
        self.size += exbit.size
        self.price = (oldvalue + newvalue) / self.size if self.size else 0.0
        self.value += exbit.value
        self.comm += exbit.comm
        self.pnl += exbit.pnl
        self.psize = exbit.psize
        self.pprice = exbit.pprice

    def getpending(self):
        return list(self.iterpending())

    def iterpending(self):
        return itertools.islice(self.exbits, self.p1, self.p2)

    def markpending(self):
        self.p1, self.p2 = self.p2, len(self.exbits)

    def clone(self):
        self.markpending()
        obj = copy.copy(self)
        return obj


class OrderBase:
    Market, Close, Limit, Stop, StopLimit, StopTrail, StopTrailLimit, Historical = range(8)
    ExecTypes = ["Market", "Close", "Limit", "Stop", "StopLimit", "StopTrail", "StopTrailLimit", "Historical"]
    OrdTypes = ["Buy", "Sell"]
    Buy, Sell = range(2)
    Created, Submitted, Accepted, Partial, Completed, Canceled, Expired, Margin, Rejected = range(9)
    Cancelled = Canceled
    Status = ["Created", "Submitted", "Accepted", "Partial", "Completed", "Canceled", "Expired", "Margin", "Rejected"]
    T_Close, T_Day, T_Date, T_None = range(4)
    V_None = range(1)
    DAY = datetime.timedelta()
    refbasis = itertools.count(1)

    class _P:
        pass

    def __init__(self, owner=None, data=None, size=None, price=None, pricelimit=None, exectype=None, valid=None,
                 tradeid=0, oco=None, trailamount=None, trailpercent=None, parent=None, transmit=True,
                 simulated=False, histnotify=False, **kwargs):
        self.ref = next(self.refbasis)
        self.broker = None
        self.info = AutoOrderedDict()
        self.comminfo = None
        self.triggered = False
        self.owner, self.data = owner, data
        self.size = size
        self.price, self.pricelimit = price, pricelimit
        self.exectype = exectype if exectype is not None else self.Market
        self.valid = valid
        self.tradeid = tradeid
        self.oco = oco
        self.trailamount, self.trailpercent = trailamount, trailpercent
        self.parent, self.transmit = parent, transmit
        self.simulated, self.histnotify = simulated, histnotify
        self.p = self.params = self._P()
        for k in ("owner", "data", "size", "price", "pricelimit", "exectype", "valid", "tradeid", "oco",
                  "trailamount", "trailpercent", "parent", "transmit", "simulated", "histnotify"):
            setattr(self.p, k, getattr(self, k))
        self._active = self.parent is None
        self.status = self.Created
        self.plimit = pricelimit
        if self.exectype == self.Market and self.price is None:
            pass
        if not self.isbuy():
            self.size = -self.size
        # the data's current bar, as backtrader reads it: an order given in a strategy's __init__ (before the first
        # bar) reads the preloaded data at its home position, the last bar, so it is created at the last bar's time
        # and a market order never executes (it may only execute on a later bar)
        dt = pclose = 0.0
        if data is not None:
            try:
                dt, pclose = data.datetime[0], engine_close(data)
            except IndexError:
                dt = pclose = 0.0
        self._plen = len(data) if data is not None else 0
        # an order without a price carries the creation bar's close as its reference price
        price = self.price if (self.price or self.pricelimit) else pclose
        self.created = OrderData(dt=dt, size=self.size, price=price, pricelimit=self.pricelimit, pclose=pclose,
                                 trailamount=trailamount, trailpercent=trailpercent)
        self.created.remsize = self.size
        if self.exectype in (self.StopTrail, self.StopTrailLimit):
            self._limitoffset = (self.created.price or 0.0) - (self.created.pricelimit or 0.0)
            p = self.created.price
            self.created.price = float("inf") * (1 if self.isbuy() else -1)
            self.trailadjust(p)
        else:
            self._limitoffset = 0.0
        self.executed = OrderData(remsize=self.size)
        self.position = 0
        if isinstance(valid, datetime.date):
            self.valid = date2num(valid)
        elif isinstance(valid, datetime.timedelta):
            if valid == self.DAY:
                v = datetime.datetime.combine(num2date(dt).date(), datetime.time(23, 59, 59, 9999))
            else:
                v = num2date(dt) + valid
            self.valid = date2num(v)
        elif valid is not None:
            if not valid:
                v = datetime.datetime.combine(num2date(dt).date(), datetime.time(23, 59, 59, 9999))
                self.valid = date2num(v)
            else:
                self.valid = float(valid)
        # end of the session the order was created in (a Close order fills at or after it)
        self.dteos = 0.0
        if data is not None and len(data) and not simulated:
            here = num2date(dt)
            send = getattr(getattr(data, "p", None), "sessionend", None) or datetime.time(23, 59, 59, 999990)
            eos = datetime.datetime.combine(here.date(), send)
            if eos < here:
                eos += datetime.timedelta(days=1)
            self.dteos = date2num(eos)
        for k, v in kwargs.items():
            self.info[k] = v

    # -- queries
    def isbuy(self):
        return self.ordtype == self.Buy

    def issell(self):
        return self.ordtype == self.Sell

    def ordtypename(self, ordtype=None):
        return self.OrdTypes[self.ordtype if ordtype is None else ordtype]

    def getordername(self, exectype=None):
        return self.ExecTypes[self.exectype if exectype is None else exectype]

    def getstatusname(self, status=None):
        return self.Status[self.status if status is None else status]

    def alive(self):
        return self.status in (self.Created, self.Submitted, self.Partial, self.Accepted)

    def active(self):
        return self._active

    def activate(self):
        self._active = True

    def setposition(self, position):
        self.position = position

    def addcomminfo(self, comminfo):
        self.comminfo = comminfo

    def addinfo(self, **kwargs):
        for k, v in kwargs.items():
            self.info[k] = v

    def clone(self):
        self.executed.markpending()
        obj = copy.copy(self)
        obj.executed = copy.copy(self.executed)
        return obj

    @property
    def plen(self):
        return self._plen

    # -- state changes
    def submit(self, broker=None):
        self.status = self.Submitted
        self.broker = broker
        self.plen = len(self.data) if self.data is not None else 0

    @plen.setter
    def plen(self, v):
        self._plen = v

    def accept(self, broker=None):
        self.status = self.Accepted
        self.broker = broker

    def brokerstatus(self):
        return self.status

    def reject(self, broker=None):
        if self.status == self.Rejected:
            return False
        self.status = self.Rejected
        self.executed.dt = self.data.datetime[0]
        self.broker = broker
        return True

    def cancel(self):
        self.status = self.Canceled
        self.executed.dt = self.data.datetime[0]

    def margin(self):
        self.status = self.Margin
        self.executed.dt = self.data.datetime[0]

    def completed(self):
        self.status = self.Completed

    def partial(self):
        self.status = self.Partial

    def execute(self, dt, size, price, closed, closedvalue, closedcomm, opened, openedvalue, openedcomm, margin,
                pnl, psize, pprice):
        if not size:
            return
        self.executed.add(dt, size, price, closed, closedvalue, closedcomm, opened, openedvalue, openedcomm, pnl,
                          psize, pprice)
        self.executed.margin = margin
        if self.executed.remsize:
            self.status = self.Partial
        else:
            self.status = self.Completed

    def expire(self):
        if self.exectype == self.Market:
            return False
        if self.valid and self.data.datetime[0] > self.valid:
            self.status = self.Expired
            self.executed.dt = self.data.datetime[0]
            return True
        return False

    def trailadjust(self, price):
        if self.trailamount:
            pamount = self.trailamount
        elif self.trailpercent:
            pamount = price * self.trailpercent
        else:
            pamount = 0.0
        if self.isbuy():
            price += pamount
            if price < self.created.price:
                self.created.price = price
                if self.exectype == self.StopTrailLimit:
                    self.created.pricelimit = price - self._limitoffset
        else:
            price -= pamount
            if price > self.created.price:
                self.created.price = price
                if self.exectype == self.StopTrailLimit:
                    self.created.pricelimit = price - self._limitoffset

    def __str__(self):
        return (f"Ref: {self.ref}\nOrdType: {self.ordtype}\nOrdType: {self.ordtypename()}\nStatus: {self.status}\n"
                f"Status: {self.getstatusname()}\nSize: {self.size}\nPrice: {self.price}\n"
                f"Price Limit: {self.pricelimit}\nTrailAmount: {self.trailamount}\n"
                f"TrailPercent: {self.trailpercent}\nExecType: {self.exectype}\nExecType: {self.getordername()}\n"
                f"CommInfo: {self.comminfo}\nEnd of Session: {self.dteos}\nInfo: {self.info}\n"
                f"Broker: {self.broker}\nAlive: {self.alive()}")

    # backtrader compares orders by .ref only: == with None is False, == / != with anything without .ref (a tuple, a
    # number) raises AttributeError, != None too; an order is unhashable (no dict key, no set member)
    def __eq__(self, other):
        return other is not None and self.ref == other.ref

    def __ne__(self, other):
        return self.ref != other.ref

    __hash__ = None


class Order(OrderBase):
    ordtype = None


class BuyOrder(Order):
    ordtype = Order.Buy


class SellOrder(Order):
    ordtype = Order.Sell


class StopBuyOrder(BuyOrder):
    pass


class StopLimitBuyOrder(BuyOrder):
    pass


class StopSellOrder(SellOrder):
    pass


class StopLimitSellOrder(SellOrder):
    pass
