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
"""The standard observers: account cash and value, fills, closed trades, drawdown, returns."""
from __future__ import annotations

import math

from .. import analyzers as _an
from ..dataseries import TimeFrame
from ..observer import Observer  # noqa: F401

NAN = float("nan")


class Broker(Observer):
    alias = ("CashValue",)
    lines = ("cash", "value")
    params = (("fund", None),)

    def start(self):
        b = self._owner.broker
        self._fundmode = b.fundmode if self.p.fund is None else self.p.fund

    def next(self):
        b = self._owner.broker
        self.lines.cash[0] = b.getcash()
        self.lines.value[0] = b.fundvalue if getattr(self, "_fundmode", False) else b.getvalue()


CashValue = Broker


class Cash(Observer):
    lines = ("cash",)

    def next(self):
        self.lines.cash[0] = self._owner.broker.getcash()


class Value(Observer):
    lines = ("value",)
    params = (("fund", None),)

    def next(self):
        self.lines.value[0] = self._owner.broker.getvalue()


class FundValue(Observer):
    alias = ("FundShareValue", "FundVal")
    lines = ("fundval",)

    def next(self):
        self.lines.fundval[0] = self._owner.broker.fundvalue


class FundShares(Observer):
    lines = ("fundshares",)

    def next(self):
        self.lines.fundshares[0] = self._owner.broker.fundshares


class BuySell(Observer):
    """this step's buys and sells on the observer's data: the average fill price, or with barplot a marker just
    below the bar's low (buy) / above its high (sell), bardist apart in relative terms; NaN when none"""
    lines = ("buy", "sell")
    params = (("barplot", False), ("bardist", 0.015))

    def next(self):
        fills = {True: [], False: []}
        for order in self._owner._orderspending:
            if order.data is self.data and order.executed.size:
                fills[order.isbuy()].append(order.executed.price)
        for isbuy, name in ((True, "buy"), (False, "sell")):
            prices = fills[isbuy]
            if not prices:
                continue
            if self.p.barplot:
                mark = self.data.low[0] * (1 - self.p.bardist) if isbuy else self.data.high[0] * (1 + self.p.bardist)
            else:
                mark = math.fsum(prices) / len(prices)
            getattr(self.lines, name)[0] = mark


class Trades(Observer):
    """net (or gross) result of the trades closed on this step: winners in pnlplus, losers in pnlminus"""
    lines = ("pnlplus", "pnlminus")
    params = (("pnlcomm", True),)

    def next(self):
        mine = set(self._owner.datas)
        for trade in self._owner._tradespending:
            if trade.data not in mine or not trade.isclosed:
                continue
            pnl = trade.pnlcomm if self.p.pnlcomm else trade.pnl
            (self.lines.pnlplus if pnl >= 0.0 else self.lines.pnlminus)[0] = pnl


class DataTrades(Observer):
    """one line per data, named after it: the result of the trades on that data closed on this step"""
    _ql_line_per_data = True
    lines = ()                                   # one per data, made when the strategy adds it
    params = (("usenames", True), ("pnlcomm", False))

    def next(self):
        datas = self._owner.datas
        for trade in self._owner._tradespending:
            if not trade.isclosed or trade.data not in datas:
                continue
            k = datas.index(trade.data)
            if k < len(self.lines):
                self.lines[k][0] = trade.pnlcomm if self.p.pnlcomm else trade.pnl


class DrawDown(Observer):
    lines = ("drawdown", "maxdrawdown")
    params = (("fund", None),)

    def __init__(self, *args, **kwargs):
        self._dd = self._owner._addanalyzer_slave(_an.DrawDown, fund=self.p.fund)

    def next(self):
        self.lines.drawdown[0] = self._dd.rets.drawdown
        self.lines.maxdrawdown[0] = self._dd.rets.max.drawdown


class DrawDownLength(Observer):
    lines = ("len", "maxlen")

    def __init__(self, *args, **kwargs):
        self._dd = self._owner._addanalyzer_slave(_an.DrawDown)

    def next(self):
        self.lines.len[0] = self._dd.rets.len
        self.lines.maxlen[0] = self._dd.rets.max.len


class DrawDown_Old(Observer):
    lines = ("drawdown", "maxdrawdown")

    def __init__(self, *args, **kwargs):
        self._peak = -math.inf
        self._max = 0.0

    def next(self):
        value = self._owner.broker.getvalue()
        self._peak = max(self._peak, value)
        dd = 100.0 * (self._peak - value) / self._peak if self._peak else 0.0
        self._max = max(self._max, dd)
        self.lines.drawdown[0] = dd
        self.lines.maxdrawdown[0] = self._max


class TimeReturn(Observer):
    lines = ("timereturn",)
    params = (("timeframe", None), ("compression", None), ("fund", None))

    def __init__(self, *args, **kwargs):
        self.treturn = self._owner._addanalyzer_slave(_an.TimeReturn, timeframe=self.p.timeframe,
                                                      compression=self.p.compression, fund=self.p.fund)

    def next(self):
        self.lines.timereturn[0] = self.treturn.rets.get(self.treturn.dtkey, NAN)


class Benchmark(TimeReturn):
    lines = ("benchmark",)
    params = (("data", None), ("_doprenext", False), ("firstopen", False))

    def __init__(self, *args, **kwargs):
        super().__init__()
        data = self.p.data if self.p.data is not None else self.data
        self.tbench = self._owner._addanalyzer_slave(_an.TimeReturn, data=data, timeframe=self.p.timeframe,
                                                     compression=self.p.compression, firstopen=self.p.firstopen)

    def next(self):
        super().next()
        self.lines.benchmark[0] = self.tbench.rets.get(self.treturn.dtkey, NAN)


class LogReturns(Observer):
    lines = ("logret1",)
    params = (("timeframe", None), ("compression", None), ("fund", None))

    def __init__(self, *args, **kwargs):
        self.logret1 = self._owner._addanalyzer_slave(_an.LogReturnsRolling, timeframe=self.p.timeframe,
                                                      compression=self.p.compression, fund=self.p.fund)

    def next(self):
        self.lines.logret1[0] = self.logret1.rets.get(self.logret1.dtkey, NAN)


class LogReturns2(LogReturns):
    lines = ("logret2",)
    params = (("data", None),)

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.logret2 = self._owner._addanalyzer_slave(_an.LogReturnsRolling, data=self.p.data or self.data1,
                                                      timeframe=self.p.timeframe, compression=self.p.compression)

    def next(self):
        super().next()
        self.lines.logret2[0] = self.logret2.rets.get(self.logret2.dtkey, NAN)


_ = TimeFrame
