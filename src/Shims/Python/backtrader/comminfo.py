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
"""Commission schemes: stock-like (cash pays the full value, commission in percent) or futures-like (cash pays a
margin per contract, profit and loss is booked to cash every bar, fixed commission per contract)."""
from __future__ import annotations

from ._core import MetaBase


class CommInfoBase(MetaBase):
    COMM_PERC, COMM_FIXED = range(2)
    params = (("commission", 0.0), ("mult", 1.0), ("margin", None), ("commtype", None), ("stocklike", False),
              ("percabs", False), ("interest", 0.0), ("interest_long", False), ("leverage", 1.0),
              ("automargin", False))

    def __init__(self, *args, **kwargs):
        self._stocklike = self.p.stocklike
        self._commtype = self.p.commtype
        if self._commtype is None:
            if self.p.margin:
                self._stocklike = False
                self._commtype = self.COMM_FIXED
            else:
                self._stocklike = True
                self._commtype = self.COMM_PERC
        if not self._stocklike and not self.p.margin:
            self.p.margin = 1.0
        if self._commtype == self.COMM_PERC and not self.p.percabs:
            self.p.commission /= 100.0
        self._creditrate = self.p.interest / 365.0

    @property
    def margin(self):
        return self.p.margin

    @property
    def stocklike(self):
        return self._stocklike

    def get_margin(self, price):
        if not self.p.automargin:
            return self.p.margin
        if self.p.automargin < 0:
            return price * self.p.mult
        return price * self.p.automargin

    def get_leverage(self):
        return self.p.leverage

    def getsize(self, price, cash):
        if not self._stocklike:
            return int(self.p.leverage * (cash // self.get_margin(price)))
        return int(self.p.leverage * (cash // price))

    def getoperationcost(self, size, price):
        if not self._stocklike:
            return abs(size) * self.get_margin(price)
        return abs(size) * price

    def getvaluesize(self, size, price):
        if not self._stocklike:
            return abs(size) * self.get_margin(price)
        return size * price

    def getvalue(self, position, price):
        if not self._stocklike:
            return abs(position.size) * self.get_margin(price)
        size = position.size
        if size >= 0:
            return size * price
        value = position.price * size
        value += (position.price - price) * size
        return value

    def _getcommission(self, size, price, pseudoexec):
        if self._commtype == self.COMM_PERC:
            return abs(size) * self.p.commission * price
        return abs(size) * self.p.commission

    def getcommission(self, size, price):
        return self._getcommission(size, price, pseudoexec=True)

    def confirmexec(self, size, price):
        return self._getcommission(size, price, pseudoexec=False)

    def profitandloss(self, size, price, newprice):
        return size * (newprice - price) * self.p.mult

    def cashadjust(self, size, price, newprice):
        if not self._stocklike:
            return size * (newprice - price) * self.p.mult
        return 0.0

    def get_credit_interest(self, data, pos, dt):
        size, price = pos.size, pos.price
        if size > 0 and not self.p.interest_long:
            return 0.0
        dt0 = dt.date()
        dt1 = pos.datetime.date()      # a position whose size was set by hand has none: AttributeError, as there
        if dt0 <= dt1:
            return 0.0
        return self._get_credit_interest(data, size, price, (dt0 - dt1).days, dt0, dt1)

    def _get_credit_interest(self, data, size, price, days, dt0, dt1):
        return days * self._creditrate * abs(size) * price


class CommissionInfo(CommInfoBase):
    params = (("percabs", True),)


class ComminfoDC(CommInfoBase):
    params = (("stocklike", False), ("commtype", CommInfoBase.COMM_PERC), ("percabs", True))


class ComminfoFuturesPercent(CommInfoBase):
    """[FORK-NAMES] a futures contract whose margin and commission are shares of its value, price x mult. Not in
    backtrader itself: a class of a widely copied fork, which scripts written for that one import"""
    params = (("stocklike", False), ("commtype", CommInfoBase.COMM_PERC), ("percabs", True))

    def get_margin(self, price):
        return price * self.p.mult * self.p.margin

    def _getcommission(self, size, price, pseudoexec):
        return abs(size) * price * self.p.mult * self.p.commission


class ComminfoFuturesFixed(CommInfoBase):
    """[FORK-NAMES] as ComminfoFuturesPercent, with one amount per contract"""
    params = (("stocklike", False), ("commtype", CommInfoBase.COMM_FIXED), ("percabs", True))

    def get_margin(self, price):
        return price * self.p.mult * self.p.margin

    def _getcommission(self, size, price, pseudoexec):
        return abs(size) * self.p.commission


class CommInfo(CommInfoBase):
    pass


class CommInfo_Futures(CommInfoBase):
    params = (("stocklike", False),)


class CommInfo_Futures_Perc(CommInfo_Futures):
    params = (("commtype", CommInfoBase.COMM_PERC),)


class CommInfo_Futures_Fixed(CommInfo_Futures):
    params = (("commtype", CommInfoBase.COMM_FIXED),)


class CommInfo_Stocks(CommInfoBase):
    params = (("stocklike", True),)


class CommInfo_Stocks_Perc(CommInfo_Stocks):
    params = (("commtype", CommInfoBase.COMM_PERC),)


class CommInfo_Stocks_Fixed(CommInfo_Stocks):
    params = (("commtype", CommInfoBase.COMM_FIXED),)
