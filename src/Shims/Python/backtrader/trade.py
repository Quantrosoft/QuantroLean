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
"""A trade: from the fill that opens a position on a data (and trade id) to the fill that brings it back to zero.
pnl collects the profit of the closing fills, pnlcomm subtracts every commission of the trade."""
from __future__ import annotations

import itertools

from ._core import num2date
from .utils import AutoOrderedDict


class TradeHistory(AutoOrderedDict):
    def __init__(self, status, dt, barlen, size, price, value, pnl, pnlcomm, tz, event=None):
        super().__init__()
        self.status.status = status
        self.status.dt = dt
        self.status.barlen = barlen
        self.status.size = size
        self.status.price = price
        self.status.value = value
        self.status.pnl = pnl
        self.status.pnlcomm = pnlcomm
        self.status.tz = tz
        if event is not None:
            self.event = event

    def doupdate(self, order, size, price, commission):
        self.event.order = order
        self.event.size = size
        self.event.price = price
        self.event.commission = commission


class Trade:
    refbasis = itertools.count(1)
    status_names = ["Created", "Open", "Closed"]
    Created, Open, Closed = range(3)

    def __init__(self, data=None, tradeid=0, historyon=False, size=0, price=0.0, value=0.0, commission=0.0):
        self.ref = next(self.refbasis)
        self.data = data
        self.tradeid = tradeid
        self.size = size
        self.price = price
        self.value = value
        self.commission = commission
        self.pnl = 0.0
        self.pnlcomm = 0.0
        self.justopened = False
        self.isopen = False
        self.isclosed = False
        self.baropen = 0
        self.dtopen = 0.0
        self.barclose = 0
        self.dtclose = 0.0
        self.barlen = 0
        self.historyon = historyon
        self.history = []
        self.status = self.Created
        self.long = None

    def __str__(self):
        return (f"Ref: {self.ref}\nData: {self.data}\nTradeId: {self.tradeid}\nSize: {self.size}\n"
                f"Price: {self.price}\nValue: {self.value}\nCommission: {self.commission}\nPnl: {self.pnl}\n"
                f"PnlComm: {self.pnlcomm}\nJustOpened: {self.justopened}\nIsOpen: {self.isopen}\n"
                f"IsClosed: {self.isclosed}\nBarOpen: {self.baropen}\nDtOpen: {self.dtopen}\n"
                f"BarClose: {self.barclose}\nDtClose: {self.dtclose}\nBarLen: {self.barlen}\n"
                f"Status: {self.status_names[self.status]}")

    def __len__(self):
        return abs(self.size)

    def __bool__(self):
        return self.size != 0

    def getdataname(self):
        return getattr(self.data, "_name", "")

    def open_datetime(self, tz=None, naive=True):
        return num2date(self.dtopen, tz, naive)

    def close_datetime(self, tz=None, naive=True):
        return num2date(self.dtclose, tz, naive)

    def update(self, order, size, price, value, commission, pnl, comminfo):
        if not size:
            return
        self.commission += commission
        oldsize = self.size
        self.size += size
        self.justopened = bool(not oldsize and size)
        if self.justopened:
            self.baropen = len(self.data)
            self.dtopen = 0.0 if order.p.simulated else self.data.datetime[0]
            self.long = self.size > 0
        self.isclosed = bool(oldsize and not self.size)
        if self.isclosed:
            self.isopen = False
            self.barclose = len(self.data)
            self.dtclose = self.data.datetime[0]
            self.status = self.Closed
        elif self.size:
            self.isopen = True
            self.status = self.Open
        if abs(self.size) > abs(oldsize):
            self.price = (oldsize * self.price + size * price) / self.size
            pnl = 0.0
        else:   # reduced or closed: from the trade's own price, as backtrader (not the broker's position, which
            #     strategies trading the same data share)
            pnl = comminfo.profitandloss(-size, self.price, price) if comminfo is not None \
                else -size * (price - self.price)
        self.pnl += pnl
        self.pnlcomm = self.pnl - self.commission          # net of every commission so far, also while open
        self.barlen = len(self.data) - self.baropen
        self.value = comminfo.getvaluesize(self.size, self.price) if comminfo is not None else self.size * self.price
        if self.historyon:
            dt0 = self.data.datetime[0] if not order.p.simulated else 0.0
            histentry = TradeHistory(self.status, dt0, self.barlen, self.size, self.price, self.value, self.pnl,
                                     self.pnlcomm, getattr(self.data, "_tz", None))
            histentry.doupdate(order, size, price, commission)
            self.history.append(histentry)
