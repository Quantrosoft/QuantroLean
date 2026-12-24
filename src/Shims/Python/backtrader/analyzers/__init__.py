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
"""The analyzers strategies and scripts use, with backtrader's result layout."""
from __future__ import annotations

import collections
import math

from .._core import _Ctx
from ..analyzer import Analyzer, TimeFrameAnalyzerBase  # noqa: F401
from ..dataseries import TimeFrame
from ..mathsupport import average, standarddev
from ..utils import AutoDict, AutoOrderedDict

MAXINT = 9223372036854775807


def _add(node, key, value):
    """node[key] += value; a key not there yet counts as zero of the value's type"""
    node[key] = (node[key] if key in node else type(value)()) + value


def _extreme(node, key, value, pick, neutral):
    """node[key] = pick(node[key], value); a key not there yet - or holding 0 - starts from `neutral`"""
    held = node[key] if key in node else None
    node[key] = pick(held or neutral, value)


class TradeAnalyzer(Analyzer):
    """Statistics of the closed trades in the layout of the reference's analysis (same keys, appearing in the same
    order): open / closed counts; win and loss streaks; gross (pnl) and net (pnlcomm) totals and averages; per
    outcome (won: net >= 0, else lost) and per side (long / short) the count and the net total, average and extreme;
    bar lengths overall, per outcome and per side.

    Every closed trade updates every group, as 0 in the groups it does not belong to - so a group without trades
    shows an extreme of 0, and a bar-length minimum restarts from MAXINT whenever it stood at 0 (a side without
    trades shows MAXINT) - the figures the reference reports."""

    def create_analysis(self):
        self.rets = AutoOrderedDict()
        self.rets.total.total = 0

    def stop(self):
        super().stop()
        self.rets._close()

    def notify_trade(self, trade):
        r = self.rets
        if trade.justopened:
            _add(r.total, "total", 1)
            _add(r.total, "open", 1)
            return
        if trade.status != trade.Closed:
            return
        net, bars = trade.pnlcomm, trade.barlen
        won = int(net >= 0.0)
        member = {"won": won, "lost": 1 - won}               # outcome flags
        side = {"long": bool(trade.long), "short": not trade.long}
        pick = {"won": max, "lost": min}                      # the extreme kept per outcome
        _add(r.total, "open", -1)
        _add(r.total, "closed", 1)
        closed = r.total.closed

        for kind, inside in member.items():                   # streaks: count up inside, reset outside
            run = r.streak[kind]
            now = (run["current"] if "current" in run else 0) * inside + inside
            run.current = now
            _extreme(run, "longest", now, max, 0)

        for name, value in (("gross", trade.pnl), ("net", net)):
            _add(r.pnl[name], "total", value)
            r.pnl[name].average = r.pnl[name].total / closed

        for kind, inside in member.items():
            group = r[kind]
            _add(group, "total", inside)
            _add(group.pnl, "total", net * inside)
            group.pnl.average = group.pnl.total / (group.total or 1.0)
            _extreme(group.pnl, "max", net * inside, pick[kind], 0.0)

        for name, on in side.items():
            group = r[name]
            _add(group, "total", on)
            _add(group.pnl, "total", net * on)
            group.pnl.average = group.pnl.total / (group.total or 1.0)
            for kind, inside in member.items():
                _add(group, kind, inside * on)
                part = group.pnl[kind]
                _add(part, "total", net * inside * on)
                part.average = part.total / (group[kind] or 1.0)
                _extreme(part, "max", net * inside * on, pick[kind], 0.0)

        span = r.len
        _add(span, "total", bars)
        span.average = span.total / closed
        _extreme(span, "max", bars, max, 0)
        _extreme(span, "min", bars, min, MAXINT)
        for kind, inside in member.items():
            part, length = span[kind], bars * inside
            _add(part, "total", length)
            part.average = part.total / (r[kind].total or 1.0)
            _extreme(part, "max", length, max, 0)
            if length:
                _extreme(part, "min", length, min, MAXINT)
        for name, on in side.items():
            part, length = span[name], bars * on
            _add(part, "total", length)
            part.average = part.total / (r[name].total or 1.0)
            _extreme(part, "max", length, max, 0)
            _extreme(part, "min", length or _held(part, "min", MAXINT), min, MAXINT)
            for kind, inside in member.items():
                sub, length2 = part[kind], bars * on * inside
                _add(sub, "total", length2)
                sub.average = sub.total / (r[name][kind] or 1.0)
                _extreme(sub, "max", length2, max, 0)
                _extreme(sub, "min", length2 or _held(sub, "min", MAXINT), min, MAXINT)


def _held(node, key, neutral):
    """the value a minimum holds now (neutral when there is none or it stands at 0)"""
    return (node[key] if key in node else None) or neutral


class DrawDown(Analyzer):
    params = (("fund", None),)

    def start(self):
        self._fundmode = self.strategy.broker.fundmode if self.p.fund is None else self.p.fund

    def create_analysis(self):
        self.rets = AutoOrderedDict()
        self.rets.len = 0
        self.rets.drawdown = 0.0
        self.rets.moneydown = 0.0
        self.rets.max.len = 0.0
        self.rets.max.drawdown = 0.0
        self.rets.max.moneydown = 0.0
        self._maxvalue = float("-inf")
        self._value = 0.0

    def stop(self):
        self.rets._close()

    def notify_fund(self, cash, value, fundvalue, shares):
        self._value = value if not getattr(self, "_fundmode", False) else fundvalue
        self._maxvalue = max(self._maxvalue, self._value)

    def next(self):
        r = self.rets
        r.moneydown = moneydown = self._maxvalue - self._value
        r.drawdown = drawdown = 100.0 * moneydown / self._maxvalue if self._maxvalue else 0.0
        r.max.moneydown = max(r.max.moneydown, moneydown)
        r.max.drawdown = max(r.max.drawdown, drawdown)
        r.len = r.len + 1 if drawdown else 0
        r.max.len = max(r.max.len, r.len)


class TimeDrawDown(TimeFrameAnalyzerBase):
    params = (("fund", None),)

    def start(self):
        self._fundmode = self.strategy.broker.fundmode if self.p.fund is None else self.p.fund
        self.dd = 0.0
        self.maxdd = 0.0
        self.ddlen = 0
        self.maxddlen = 0
        self.peak = float("-inf")

    def on_dt_over(self):
        value = self.strategy.broker.getvalue() if not self._fundmode else self.strategy.broker.fundvalue
        if value > self.peak:
            self.peak = value
            self.ddlen = 0
        self.dd = dd = 100.0 * (self.peak - value) / self.peak if self.peak else 0.0
        self.ddlen += bool(dd)
        self.maxdd = max(self.maxdd, dd)
        self.maxddlen = max(self.maxddlen, self.ddlen)

    def stop(self):
        self.rets["maxdrawdown"] = self.maxdd
        self.rets["maxdrawdownperiod"] = self.maxddlen


class TimeReturn(TimeFrameAnalyzerBase):
    params = (("data", None), ("firstopen", True), ("fund", None))

    def start(self):
        self._fundmode = self.strategy.broker.fundmode if self.p.fund is None else self.p.fund
        self._value_start = 0.0
        self._lastvalue = None
        if self.p.data is None:
            self._lastvalue = self.strategy.broker.getvalue() if not self._fundmode else \
                self.strategy.broker.fundvalue

    def notify_fund(self, cash, value, fundvalue, shares):
        if not self._fundmode:
            self._value = value if self.p.data is None else self.p.data[0]
        else:
            self._value = fundvalue if self.p.data is None else self.p.data[0]

    def on_dt_over(self):
        if self.p.data is None or self._lastvalue is not None:
            self._value_start = self._lastvalue
        else:
            self._value_start = self.p.data.open[0] if self.p.firstopen else self.p.data[0]

    def next(self):
        try:
            self.rets[self.dtkey] = (self._value / self._value_start) - 1.0
        except (ZeroDivisionError, TypeError):
            self.rets[self.dtkey] = 0.0
        self._lastvalue = self._value


class Returns(TimeFrameAnalyzerBase):
    params = (("tann", None), ("fund", None))
    _TANN = {TimeFrame.Days: 252.0, TimeFrame.Weeks: 52.0, TimeFrame.Months: 12.0, TimeFrame.Years: 1.0}

    def start(self):
        self._fundmode = self.strategy.broker.fundmode if self.p.fund is None else self.p.fund
        self._value_start = self.strategy.broker.getvalue() if not self._fundmode else \
            self.strategy.broker.fundvalue
        self._tcount = 0

    def stop(self):
        self._value_end = self.strategy.broker.getvalue() if not self._fundmode else \
            self.strategy.broker.fundvalue
        try:
            nlrtot = self._value_end / self._value_start
        except ZeroDivisionError:
            rtot = float("-inf")
        else:
            rtot = math.log(nlrtot) if nlrtot > 0.0 else float("-inf")
        self.rets["rtot"] = rtot
        self.rets["ravg"] = ravg = rtot / self._tcount if self._tcount else 0.0
        tann = self.p.tann or self._TANN.get(self.timeframe, None)
        if tann is None:
            tann = self._TANN.get(self.data._timeframe, 1.0)
        if ravg > float("-inf"):
            self.rets["rnorm"] = rnorm = math.expm1(ravg * tann)
        else:
            self.rets["rnorm"] = rnorm = ravg
        self.rets["rnorm100"] = rnorm * 100.0

    def _on_dt_over(self):
        self._tcount += 1

    def on_dt_over(self):
        self._tcount += 1


class AnnualReturn(Analyzer):
    def start(self):
        self._values = []

    def next(self):
        self._values.append((self.data.datetime.date(0), self.strategy.broker.getvalue()))

    def stop(self):
        cur_year, value_start, value_end = -1, 0.0, 0.0
        self.rets = list()
        self.ret = collections.OrderedDict()
        for dt, value_cur in self._values:
            if dt.year > cur_year:
                if cur_year >= 0:
                    annualret = (value_end / value_start) - 1.0
                    self.rets.append(annualret)
                    self.ret[cur_year] = annualret
                    value_start = value_end
                else:
                    value_start = value_cur
                cur_year = dt.year
            value_end = value_cur
        if cur_year not in self.ret and cur_year >= 0:
            annualret = (value_end / value_start) - 1.0
            self.rets.append(annualret)
            self.ret[cur_year] = annualret

    def get_analysis(self):
        return self.ret


class SharpeRatio(Analyzer):
    """The Sharpe ratio of the period returns (TimeReturn over timeframe / compression) against riskfreerate, a
    yearly rate. With a number of periods per year - Days 252, Weeks 52, Months 12, Years 1, or `factor` - the
    yearly rate becomes one per period (convertrate), or else the period returns become yearly ones; annualize then
    scales the ratio by the square root of that number (only together with convertrate). stddev_sample uses the
    sample deviation (n - 1). legacyannual: the yearly returns of AnnualReturn instead - their mean excess over the
    rate divided by the deviation of the returns themselves. None when there is nothing to divide."""
    params = (("timeframe", TimeFrame.Years), ("compression", 1), ("riskfreerate", 0.01), ("factor", None),
              ("convertrate", True), ("annualize", False), ("stddev_sample", False), ("daysfactor", None),
              ("legacyannual", False), ("fund", None))
    RATEFACTORS = {TimeFrame.Days: 252, TimeFrame.Weeks: 52, TimeFrame.Months: 12, TimeFrame.Years: 1}

    def __init__(self, *args, **kwargs):
        if self.p.legacyannual:
            self.anret = AnnualReturn()
            self._register(self.anret)
        else:
            self.timereturn = TimeReturn(timeframe=self.p.timeframe, compression=self.p.compression,
                                         fund=self.p.fund)
            self._register(self.timereturn)

    def stop(self):
        super().stop()
        self.ratio = self._from_years() if self.p.legacyannual else self._from_periods()
        self.rets["sharperatio"] = self.ratio

    def _from_years(self):
        yearly = list(self.anret.rets)
        if not yearly:
            return None
        spread = standarddev(yearly)
        excess = average([y - self.p.riskfreerate for y in yearly])
        return excess / spread if spread else None

    def _from_periods(self):
        returns = list(self.timereturn.get_analysis().values())
        rate = self.p.riskfreerate
        per_year = self.p.factor if self.p.factor is not None else self.RATEFACTORS.get(self.p.timeframe)
        if per_year is not None:
            if self.p.convertrate:
                rate = (1.0 + rate) ** (1.0 / per_year) - 1.0
            else:
                returns = [(1.0 + x) ** per_year - 1.0 for x in returns]
        if len(returns) == int(self.p.stddev_sample):          # nothing left to measure a deviation on
            return None
        try:
            excess = [x - rate for x in returns]
            mean = average(excess)
            ratio = mean / standarddev(excess, avgx=mean, bessel=self.p.stddev_sample)
        except (ValueError, TypeError, ZeroDivisionError):
            return None
        if per_year is not None and self.p.convertrate and self.p.annualize:
            ratio = math.sqrt(per_year) * ratio
        return ratio


class SharpeRatio_A(SharpeRatio):
    params = (("annualize", True),)


class SQN(Analyzer):
    alias = ("SystemQualityNumber",)

    def create_analysis(self):
        self.rets = AutoOrderedDict()
        self.rets.sqn = 0.0
        self.rets.trades = 0

    def start(self):
        super().start()
        self.pnl = []
        self.count = 0

    def notify_trade(self, trade):
        if trade.status == trade.Closed:
            self.pnl.append(trade.pnlcomm)
            self.count += 1

    def stop(self):
        if self.count > 1:
            pnl_av = average(self.pnl)
            pnl_stddev = standarddev(self.pnl)
            try:
                sqn = math.sqrt(len(self.pnl)) * pnl_av / pnl_stddev
            except ZeroDivisionError:
                sqn = None
        else:
            sqn = 0
        self.rets.sqn = sqn
        self.rets.trades = self.count


SystemQualityNumber = SQN


class Transactions(Analyzer):
    """One entry per bar with fills: per data the net size of the bar's fills and the price a position built from
    them would carry (fills merged like a fresh position), with the cash value -size * price."""
    params = (("headers", False), ("_pfheaders", ("date", "amount", "price", "sid", "symbol", "value")))

    def start(self):
        super().start()
        if self.p.headers:
            self.rets[self.p._pfheaders[0]] = [list(self.p._pfheaders[1:])]
        self._bar_fills = {}

    def notify_order(self, order):
        if order.status not in (order.Partial, order.Completed):
            return
        from ..position import Position
        net = self._bar_fills.setdefault(id(order.data), (order.data, Position()))[1]
        for exbit in order.executed.iterpending():
            if exbit is None:
                break
            net.update(exbit.size, exbit.price)

    def next(self):
        entries = []
        for i, data in enumerate(self.strategy.datas):
            item = self._bar_fills.pop(id(data), None)
            if item is not None and item[1].size:
                net = item[1]
                entries.append([net.size, net.price, i, getattr(data, "_name", ""), -net.size * net.price])
        self._bar_fills.clear()
        if entries:
            self.rets[self.strategy.datetime.datetime()] = entries


class PositionsValue(Analyzer):
    params = (("headers", False), ("cash", False))

    def start(self):
        if self.p.headers:
            headers = [d._name or f"Data{i}" for i, d in enumerate(self.datas)]
            self.rets["Datetime"] = headers + ["cash"] * self.p.cash

    def next(self):
        pvals = [self.strategy.broker.get_value([d]) for d in self.datas]
        if self.p.cash:
            pvals.append(self.strategy.broker.get_cash())
        daily = getattr(self.data, "_timeframe", TimeFrame.Days) >= TimeFrame.Days
        self.rets[self.strategy.datetime.date() if daily else self.strategy.datetime.datetime()] = pvals


class GrossLeverage(Analyzer):
    params = (("fund", None),)

    def start(self):
        self._fundmode = self.strategy.broker.fundmode if self.p.fund is None else self.p.fund

    def notify_fund(self, cash, value, fundvalue, shares):
        self._cash = cash
        self._value = value if not self._fundmode else fundvalue

    def next(self):
        lev = (self._value - self._cash) / self._value if self._value else 0.0
        self.rets[self.data0.datetime.datetime()] = lev


class LogReturnsRolling(TimeFrameAnalyzerBase):
    """Per period the log return against the value `compression` periods back: the closing value of each finished
    period is kept in a window of `compression` entries (the first one is the starting value); until the window
    is full the result is NaN. With `data` the data's price takes the portfolio value's place (the first
    reference is its open when `firstopen`)."""
    params = (("data", None), ("firstopen", True), ("fund", None))

    def start(self):
        broker = self.strategy.broker
        self._fundmode = broker.fundmode if self.p.fund is None else self.p.fund
        self._window = collections.deque([float("nan")] * self.compression, maxlen=self.compression)
        self._now = None
        self._closed_at = None
        if self.p.data is None:
            self._closed_at = broker.fundvalue if self._fundmode else broker.getvalue()

    def notify_fund(self, cash, value, fundvalue, shares):
        if self.p.data is not None:
            self._now = self.p.data[0]
        else:
            self._now = fundvalue if self._fundmode else value

    def on_dt_over(self):
        ref = self._closed_at
        if ref is None:                          # tracking a data: its first reference price
            ref = self.p.data.open[0] if self.p.firstopen else self.p.data[0]
        self._window.append(ref)

    def next(self):
        try:
            self.rets[self.dtkey] = math.log(self._now / self._window[0])
        except (ValueError, ZeroDivisionError, TypeError):
            self.rets[self.dtkey] = float("nan")
        self._closed_at = self._now

class TotalValue(Analyzer):
    """[FORK-NAMES] the broker's value at every step, by time. Not in backtrader itself: scripts written for a widely
    copied fork of it add this analyzer"""

    def start(self):
        self.rets = collections.OrderedDict()

    def next(self):
        self.rets[self.strategy.datetime.datetime(0)] = self.strategy.broker.getvalue()

    def get_analysis(self):
        return self.rets


class PeriodStats(Analyzer):
    params = (("timeframe", TimeFrame.Years), ("compression", 1), ("zeroispos", False), ("fund", None))

    def __init__(self, *args, **kwargs):
        self._tr = TimeReturn(timeframe=self.p.timeframe, compression=self.p.compression, fund=self.p.fund)
        self._register(self._tr)

    def stop(self):
        trets = list(self._tr.get_analysis().values())
        self.rets["average"] = avg = average(trets) if trets else 0.0
        self.rets["stddev"] = standarddev(trets, avg) if trets else 0.0
        self.rets["positive"] = sum(x > 0.0 for x in trets) + (sum(x == 0.0 for x in trets) if self.p.zeroispos
                                                               else 0)
        self.rets["negative"] = sum(x < 0.0 for x in trets)
        self.rets["nochange"] = sum(x == 0.0 for x in trets)
        self.rets["best"] = max(trets) if trets else 0.0
        self.rets["worst"] = min(trets) if trets else 0.0


class VWR(TimeFrameAnalyzerBase):
    """Variability-weighted return: the annualised average log return, cut by how far the period results stray
    from steady exponential growth: rnorm * (1 - (sdev / sdev_max) ** tau), in percent. ravg = log(end value /
    start value) / the number of periods; sdev is the sample deviation, over the pairs i = 1..n, of
    end_i / (start_i * exp(ravg * i)) - 1.

    The pairs as backtrader 1.9.78.123 forms them (measured): a first pair (start value, value at the first bar),
    then one pair per period, from the value at its first bar to the value at the first bar of the next period
    (at the run's last bar for the last period, which is dropped when it has no bar after its first)."""
    alias = ("VariabilityWeightedReturn",)
    params = (("tann", None), ("tau", 0.20), ("sdev_max", 2.0), ("fund", None))
    _TANN = {TimeFrame.Days: 252.0, TimeFrame.Weeks: 52.0, TimeFrame.Months: 12.0, TimeFrame.Years: 1.0}

    def start(self):
        broker = self.strategy.broker
        self._fundmode = broker.fundmode if self.p.fund is None else self.p.fund
        self._now = broker.fundvalue if self._fundmode else broker.getvalue()
        self._start_value = self._now
        self._pairs = [[self._now, None]]        # [start value, end value]
        self._count = 0                          # periods begun
        self._fresh = False

    def notify_fund(self, cash, value, fundvalue, shares):
        self._now = fundvalue if self._fundmode else value

    def on_dt_over(self):
        self._pairs[-1][1] = self._now
        self._pairs.append([self._now, None])
        self._count += 1
        self._fresh = True

    def next(self):
        if self._fresh:
            self._fresh = False
        else:
            self._pairs[-1][1] = self._now

    def stop(self):
        pairs = self._pairs[:-1] if self._pairs[-1][1] is None else self._pairs
        start, end = self._start_value, self._now
        if not self._count or len(pairs) < 2 or start <= 0 or end <= 0:
            self.rets["vwr"] = 0.0
            return
        ravg = math.log(end / start) / self._count
        devs = [pn / (pi * math.exp(ravg * i)) - 1.0 for i, (pi, pn) in enumerate(pairs, 1) if pi]
        sdev = standarddev(devs, bessel=True) if len(devs) > 1 else 0.0
        tann = self.p.tann or self._TANN.get(self.timeframe, 1.0)
        rnorm = math.expm1(ravg * tann)
        self.rets["vwr"] = rnorm * (1.0 - (sdev / self.p.sdev_max) ** self.p.tau) * 100.0


VariabilityWeightedReturn = VWR


class Calmar(TimeFrameAnalyzerBase):
    params = (("timeframe", TimeFrame.Months), ("period", 36), ("fund", None))

    def start(self):
        self._fundmode = self.strategy.broker.fundmode if self.p.fund is None else self.p.fund
        self._maxdd = 0.0
        self._peak = float("-inf")
        self._values = collections.deque([float("nan")] * self.p.period, maxlen=self.p.period)
        self.calmar = float("nan")

    def notify_fund(self, cash, value, fundvalue, shares):
        v = value if not self._fundmode else fundvalue
        self._peak = max(self._peak, v)
        if self._peak:
            self._maxdd = max(self._maxdd, (self._peak - v) / self._peak)
        self._value = v

    def on_dt_over(self):
        self._values.append(getattr(self, "_value", float("nan")))

    def stop(self):
        vals = [v for v in self._values if v == v]
        if len(vals) > 1 and self._maxdd:
            rann = (vals[-1] / vals[0]) - 1.0
            self.calmar = rann / self._maxdd
        self.rets[self.dtkey] = self.calmar


class PyFolio(Analyzer):
    params = (("timeframe", TimeFrame.Days), ("compression", 1))

    def __init__(self, *args, **kwargs):
        self._returns = TimeReturn(timeframe=self.p.timeframe, compression=self.p.compression)
        self._positions = PositionsValue(headers=True, cash=True)
        self._transactions = Transactions(headers=True)
        self._gross_lev = GrossLeverage()
        for c in (self._returns, self._positions, self._transactions, self._gross_lev):
            self._register(c)

    def stop(self):
        self.rets["returns"] = self._returns.get_analysis()
        self.rets["positions"] = self._positions.get_analysis()
        self.rets["transactions"] = self._transactions.get_analysis()
        self.rets["gross_lev"] = self._gross_lev.get_analysis()

    def get_pf_items(self):
        import pandas as pd
        rets = pd.Series(self.rets["returns"], name="return")
        rets.index = pd.to_datetime(rets.index)
        pss = dict(self.rets["positions"])
        header = pss.pop("Datetime", None)
        positions = pd.DataFrame.from_dict(pss, orient="index", columns=header)
        positions.index = pd.to_datetime(positions.index)
        txss = dict(self.rets["transactions"])
        txss.pop("date", None)
        rows = [[k] + v for k, vs in txss.items() for v in vs]
        transactions = pd.DataFrame(rows, columns=["date", "amount", "price", "sid", "symbol", "value"])
        transactions = transactions.set_index("date")
        gross_lev = pd.Series(self.rets["gross_lev"], name="gross_lev")
        return rets, positions, transactions, gross_lev


def _ctx_strategy():
    return _Ctx.strategy
