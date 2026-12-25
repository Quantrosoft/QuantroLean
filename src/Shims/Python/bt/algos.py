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
"""The algos of bt: when to act (Run...), what to choose (Select...), how much of it (Weigh..., Limit...), and the orders (Rebalance).
They speak to each other through target.temp: 'selected' (names), 'stat' (a figure for each), 'weights' (name -> share)."""
from __future__ import annotations

import abc
import math
import random
import re

import numpy as np
import pandas as pd

import ffn
from bt.core import Algo, AlgoStack, SecurityBase, is_zero

MONTHS3 = pd.DateOffset(months=3)


def run_always(f):
    f.run_always = True
    return f


def _table(x, target):
    """a table itself, or the additional data of that name"""
    return target.get_data(x) if isinstance(x, str) else x


def _alive(target, names, include_no_data=False, include_negative=False):
    """those of the names that have a price today"""
    if include_no_data:
        return list(names)
    row = target.universe.loc[target.now, list(names)].dropna()
    return list(row.index if include_negative else row[row > 0].index)


def _chosen(target):
    return list(target.temp["selected"]) if "selected" in target.temp else list(target.universe.columns)


def _history(target, names, lookback, lag):
    t0 = target.now - lag
    return target.universe.loc[t0 - lookback:t0, names]


# ------------------------------------------------------------------------------------------------ talk
class PrintDate(Algo):
    def __call__(self, target):
        print(target.now)
        return True


class PrintTempData(Algo):
    def __init__(self, fmt_string=None):
        super().__init__()
        self.fmt_string = fmt_string

    def __call__(self, target):
        print(self.fmt_string.format(**target.temp) if self.fmt_string else target.temp)
        return True


class PrintInfo(Algo):
    def __init__(self, fmt_string="{name} {now}"):
        super().__init__()
        self.fmt_string = fmt_string

    def __call__(self, target):
        print(self.fmt_string.format(**{**target.__dict__, "value": target.value, "price": target.price}))
        return True


class Debug(Algo):
    def __call__(self, target):
        return True


class PrintRisk(PrintInfo):
    pass


# ------------------------------------------------------------------------------------------------ when
class RunOnce(Algo):
    """the first date only"""

    def __init__(self):
        super().__init__()
        self.has_run = False

    def __call__(self, target):
        go, self.has_run = not self.has_run, True
        return go


class RunPeriod(Algo):
    """the first date of each new period (the last with run_on_end_of_period), the first of all, on wish the last of all"""

    def __init__(self, run_on_first_date=True, run_on_end_of_period=False, run_on_last_date=False):
        super().__init__()
        self._run_on_first_date, self._run_on_end_of_period, self._run_on_last_date = run_on_first_date, run_on_end_of_period, run_on_last_date

    def __call__(self, target):
        i, d = target.root._i, target.root._dates
        if i <= 0:
            return False
        if i == 1:
            return bool(self._run_on_first_date)
        if i == len(d) - 1:
            return bool(self._run_on_last_date)
        return bool(self.compare_dates(pd.Timestamp(d[i]), pd.Timestamp(d[i + 1 if self._run_on_end_of_period else i - 1])))

    @abc.abstractmethod
    def compare_dates(self, now, date_to_compare):
        raise NotImplementedError


class RunDaily(RunPeriod):
    def compare_dates(self, now, date_to_compare):
        return now.date() != date_to_compare.date()


class RunWeekly(RunPeriod):
    def compare_dates(self, now, date_to_compare):
        return now.isocalendar()[:2] != date_to_compare.isocalendar()[:2]


class RunMonthly(RunPeriod):
    def compare_dates(self, now, date_to_compare):
        return (now.year, now.month) != (date_to_compare.year, date_to_compare.month)


class RunQuarterly(RunPeriod):
    def compare_dates(self, now, date_to_compare):
        return (now.year, now.quarter) != (date_to_compare.year, date_to_compare.quarter)


class RunYearly(RunPeriod):
    def compare_dates(self, now, date_to_compare):
        return now.year != date_to_compare.year


class RunOnDate(Algo):
    def __init__(self, *dates):
        super().__init__()
        self.dates = {pd.Timestamp(d) for d in dates}

    def __call__(self, target):
        return target.now in self.dates


class RunAfterDate(Algo):
    def __init__(self, date):
        super().__init__()
        self.date = pd.Timestamp(date)

    def __call__(self, target):
        return target.now > self.date


class RunAfterDays(Algo):
    """not before that many dates have gone by"""

    def __init__(self, days):
        super().__init__()
        self.days = days

    def __call__(self, target):
        if self.days > 0:
            self.days -= 1
            return False
        return True


class RunEveryNPeriods(Algo):
    def __init__(self, n, offset=0):
        super().__init__()
        self.n, self.offset, self.idx, self.lcall = n, offset, n - offset - 1, 0

    def __call__(self, target):
        if self.lcall == target.now:
            return False
        self.lcall = target.now
        if self.idx == self.n - 1:
            self.idx = 0
            return True
        self.idx += 1
        return False


class RunIfOutOfBounds(Algo):
    """when a holding has left its last target by more than that share of it"""

    def __init__(self, tolerance):
        super().__init__()
        self.tolerance = float(tolerance)

    def __call__(self, target):
        if "weights" not in target.temp:
            return True
        w = target.temp["weights"]
        for name in w.keys():
            if name in target.children and w[name] and abs((target.children[name].weight - w[name]) / w[name]) > self.tolerance:
                return True
        if "cash" in target.temp and target.temp["cash"] and target.value:
            return abs((target.capital / target.value - target.temp["cash"]) / target.temp["cash"]) > self.tolerance
        return False


# ------------------------------------------------------------------------------------------------ what
class SelectAll(Algo):
    def __init__(self, include_no_data=False, include_negative=False):
        super().__init__()
        self.how = include_no_data, include_negative

    def __call__(self, target):
        target.temp["selected"] = _alive(target, target.universe.columns, *self.how)
        return True


class SelectThese(Algo):
    def __init__(self, tickers, include_no_data=False, include_negative=False):
        super().__init__()
        self.tickers, self.how = tickers, (include_no_data, include_negative)

    def __call__(self, target):
        target.temp["selected"] = _alive(target, self.tickers, *self.how)
        return True


class SelectHasData(Algo):
    """those with enough prices in the time before"""

    def __init__(self, lookback=MONTHS3, min_count=None, include_no_data=False, include_negative=False):
        super().__init__()
        self.lookback, self.how = lookback, (include_no_data, include_negative)
        self.min_count = ffn.get_num_days_required(lookback) if min_count is None else min_count

    def __call__(self, target):
        n = target.universe.loc[target.now - self.lookback:, _chosen(target)].count()
        target.temp["selected"] = _alive(target, n[n >= self.min_count].index, *self.how)
        return True


class SelectN(Algo):
    """the n best of temp['stat'] (n below 1: that share of them)"""

    def __init__(self, n, sort_descending=True, all_or_none=False, filter_selected=False):
        super().__init__()
        if n < 0:
            raise ValueError("n cannot be negative")
        self.n, self.ascending, self.all_or_none, self.filter_selected = n, not sort_descending, all_or_none, filter_selected

    def __call__(self, target):
        s = target.temp["stat"].dropna()
        if self.filter_selected and "selected" in target.temp:
            s = s.loc[s.index.intersection(target.temp["selected"])]
        s = s.sort_values(ascending=self.ascending)
        n = int(self.n * len(s)) if self.n < 1 else int(self.n)
        out = list(s.index[:n])
        target.temp["selected"] = [] if self.all_or_none and len(out) < n else out
        return True


class SetStat(Algo):
    def __init__(self, stat):
        super().__init__()
        self.stat = stat

    def __call__(self, target):
        target.temp["stat"] = _table(self.stat, target).loc[target.now]
        return True


class StatTotalReturn(Algo):
    """the gain of each selected one over the lookback"""

    def __init__(self, lookback=MONTHS3, lag=pd.DateOffset(days=0)):
        super().__init__()
        self.lookback, self.lag = lookback, lag

    def __call__(self, target):
        t0 = target.now - self.lag
        if target.universe.index[0] > t0:
            return False
        target.temp["stat"] = ffn.calc_total_return(_history(target, _chosen(target), self.lookback, self.lag))
        return True


class SelectMomentum(AlgoStack):
    """the n with the largest gain over the lookback"""

    def __init__(self, n, lookback=MONTHS3, lag=pd.DateOffset(days=0), sort_descending=True, all_or_none=False):
        super().__init__(StatTotalReturn(lookback=lookback, lag=lag), SelectN(n=n, sort_descending=sort_descending, all_or_none=all_or_none))


class SelectWhere(Algo):
    """those whose signal is True today; a date without a signal leaves the choice as it is"""

    def __init__(self, signal, include_no_data=False, include_negative=False):
        super().__init__()
        self.signal, self.how = signal, (include_no_data, include_negative)

    def __call__(self, target):
        s = _table(self.signal, target)
        if target.now in s.index:
            row = s.loc[target.now]
            target.temp["selected"] = _alive(target, row.index[row == True], *self.how)          # noqa: E712 - nan is neither
        return True


class SelectRandomly(Algo):
    def __init__(self, n=None, include_no_data=False, include_negative=False):
        super().__init__()
        self.n, self.how = n, (include_no_data, include_negative)

    def __call__(self, target):
        s = _alive(target, _chosen(target), *self.how)
        target.temp["selected"] = s if self.n is None else random.sample(s, min(int(self.n), len(s)))
        return True


class SelectRegex(Algo):
    def __init__(self, regex):
        super().__init__()
        self.regex = re.compile(regex)

    def __call__(self, target):
        target.temp["selected"] = [s for s in target.temp["selected"] if self.regex.search(s)]
        return True


class SelectTypes(Algo):
    """the children of these kinds"""

    def __init__(self, include_types=(object,), exclude_types=()):
        super().__init__()
        self.include_types, self.exclude_types = include_types, exclude_types or (type(None),)

    def __call__(self, target):
        s = [n for n, c in target.children.items() if isinstance(c, self.include_types) and not isinstance(c, self.exclude_types)]
        target.temp["selected"] = [n for n in s if n in target.temp["selected"]] if "selected" in target.temp else s
        return True


class SelectActive(Algo):
    """without those closed or rolled before"""

    def __call__(self, target):
        gone = target.perm.get("rolled", set()) | target.perm.get("closed", set())
        target.temp["selected"] = [s for s in target.temp["selected"] if s not in gone]
        return True


# ------------------------------------------------------------------------------------------------ how much
class WeighEqually(Algo):
    def __call__(self, target):
        s = target.temp["selected"]
        target.temp["weights"] = {x: 1.0 / len(s) for x in s}
        return True


class WeighSpecified(Algo):
    def __init__(self, **weights):
        super().__init__()
        self.weights = weights

    def __call__(self, target):
        target.temp["weights"] = self.weights.copy()
        return True


class ScaleWeights(Algo):
    def __init__(self, scale):
        super().__init__()
        self.scale = scale

    def __call__(self, target):
        target.temp["weights"] = {k: self.scale * v for k, v in target.temp["weights"].items()}
        return True


class WeighTarget(Algo):
    """the weights of a table, on the dates it has"""

    def __init__(self, weights):
        super().__init__()
        self.weights = weights

    def __call__(self, target):
        w = _table(self.weights, target)
        if target.now not in w.index:
            return False
        target.temp["weights"] = w.loc[target.now].dropna()
        return True


class _FromHistory(Algo):
    """weights computed from the returns of the selected ones before today"""

    def __init__(self, lookback, lag):
        super().__init__()
        self.lookback, self.lag = lookback, lag

    def __call__(self, target):
        s = target.temp["selected"]
        if len(s) < 2:
            target.temp["weights"] = {x: 1.0 for x in s}
            return True
        if target.universe.index[0] > target.now - self.lag:
            return False
        target.temp["weights"] = self.weigh(ffn.to_returns(_history(target, s, self.lookback, self.lag)).dropna()).dropna()
        return True


class WeighInvVol(_FromHistory):
    def __init__(self, lookback=MONTHS3, lag=pd.DateOffset(days=0)):
        super().__init__(lookback, lag)

    def weigh(self, r):
        return ffn.calc_inv_vol_weights(r)


class WeighERC(_FromHistory):
    def __init__(self, lookback=MONTHS3, initial_weights=None, risk_weights=None, covar_method="ledoit-wolf", risk_parity_method="ccd", maximum_iterations=100, tolerance=1e-8, lag=pd.DateOffset(days=0)):
        super().__init__(lookback, lag)
        self.how = dict(initial_weights=initial_weights, risk_weights=risk_weights, covar_method=covar_method, risk_parity_method=risk_parity_method, maximum_iterations=maximum_iterations, tolerance=tolerance)

    def weigh(self, r):
        return ffn.calc_erc_weights(r, **self.how)


class WeighMeanVar(_FromHistory):
    def __init__(self, lookback=MONTHS3, bounds=(0.0, 1.0), covar_method="ledoit-wolf", rf=0.0, lag=pd.DateOffset(days=0)):
        super().__init__(lookback, lag)
        self.how = dict(weight_bounds=bounds, covar_method=covar_method, rf=rf)

    def weigh(self, r):
        return ffn.calc_mean_var_weights(r, **self.how)


class WeighRandomly(Algo):
    def __init__(self, bounds=(0.0, 1.0), weight_sum=1):
        super().__init__()
        self.bounds, self.weight_sum = bounds, weight_sum

    def __call__(self, target):
        s = target.temp["selected"]
        try:
            w = ffn.random_weights(len(s), self.bounds, self.weight_sum) if s else []
        except ValueError:
            w = []
        target.temp["weights"] = dict(zip(s, w))
        return True


class LimitDeltas(Algo):
    """no holding moves by more than this share at once"""

    def __init__(self, limit=0.1):
        super().__init__()
        self.limit = limit

    def __call__(self, target):
        w = dict(target.temp["weights"].items())
        for k in {*w, *target.children}:
            now = target.children[k].weight if k in target.children else 0.0
            most = self.limit if not isinstance(self.limit, dict) else self.limit.get(k)
            if most is not None and abs(w.get(k, 0.0) - now) > most:
                w[k] = now + math.copysign(most, w.get(k, 0.0) - now)
        target.temp["weights"] = w
        return True


class LimitWeights(Algo):
    def __init__(self, limit=0.1):
        super().__init__()
        self.limit = limit

    def __call__(self, target):
        w = target.temp.get("weights")
        if w is None or not len(w):
            return True
        target.temp["weights"] = {} if self.limit < 1.0 / len(w) else ffn.limit_weights(w, self.limit)
        return True


class TargetVol(Algo):
    """the weights scaled so that the last months would have had this yearly deviation"""

    def __init__(self, target_volatility, lookback=MONTHS3, lag=pd.DateOffset(days=0), covar_method="standard", annualization_factor=252):
        super().__init__()
        self.target_volatility, self.lookback, self.lag, self.covar_method, self.annualization_factor = target_volatility, lookback, lag, covar_method, annualization_factor

    def __call__(self, target):
        w = target.temp["weights"]
        names = list(w.keys())
        if not names:
            return True
        r = ffn.to_returns(_history(target, names, self.lookback, self.lag)).dropna()
        v = np.array([w[n] for n in names], float)
        vol = math.sqrt(v @ ffn.covariance(r, self.covar_method) @ v * self.annualization_factor)
        aim = self.target_volatility
        if isinstance(aim, (float, int)):
            aim = {n: aim for n in names}
        target.temp["weights"] = {n: w[n] * aim[n] / vol if vol and n in aim else w[n] for n in names}
        return True


# ------------------------------------------------------------------------------------------------ money and orders
class SetCash(Algo):
    def __init__(self, cash):
        super().__init__()
        self.cash = cash

    def __call__(self, target):
        target.temp["cash"] = self.cash
        return True


class CapitalFlow(Algo):
    def __init__(self, amount):
        super().__init__()
        self.amount = float(amount)

    def __call__(self, target):
        target.adjust(self.amount)
        return True


class CloseDead(Algo):
    """close what is worth nothing any more"""

    def __call__(self, target):
        if "weights" in target.temp:
            row = target.universe.loc[target.now]
            for c in [n for n in target.children if n in row.index and row[n] <= 0]:
                target.close(c)
                target.temp["weights"].pop(c, None)
        return True


class ClosePositionsAfterDates(Algo):
    """close each holding after its date (a table with a column 'date')"""

    def __init__(self, close_dates):
        super().__init__()
        self.close_dates = close_dates

    def __call__(self, target):
        d = _table(self.close_dates, target)["date"]
        gone = target.perm.setdefault("closed", set())
        for n in list(target.children):
            if n in d.index and n not in gone and d[n] <= target.now:
                target.close(n)
                gone.add(n)
        return True


class Rebalance(Algo):
    """the holdings become temp['weights'] of the value (less temp['cash']); what is not named is sold"""

    def __call__(self, target):
        if "weights" not in target.temp:
            return True
        w = target.temp["weights"]
        for n in list(target.children):
            if n not in w and target.children[n].value:
                target.close(n)
        base = target.value * (1 - target.temp.get("cash", 0.0))
        for n, x in list(w.items()):
            target.rebalance(x, child=n, base=base)
        return True


class RebalanceOverTime(Algo):
    """the way to new weights in n equal steps, one each date"""

    def __init__(self, n=10):
        super().__init__()
        self.n, self._weights, self._left, self._orders = float(n), None, None, Rebalance()

    run_always = True

    def __call__(self, target):
        if "weights" in target.temp:
            self._weights, self._left = target.temp["weights"], self.n
        if self._weights is not None:
            goal = {}
            for k in {*self._weights.keys(), *target.children}:
                now = target.children[k].weight if k in target.children else 0.0
                goal[k] = now + ((self._weights[k] if k in self._weights.keys() else 0.0) - now) / self._left
            target.temp["weights"] = goal
            self._orders(target)
            self._left -= 1
            if self._left <= 0:
                self._weights = None
        return True


class Margin(Algo):
    def __init__(self, *a, **k):
        super().__init__()

    def __call__(self, target):
        return True


# ------------------------------------------------------------------------------------------------ logic
class Require(Algo):
    """go on only if pred(temp[item]) holds"""

    def __init__(self, pred, item, if_none=False):
        super().__init__()
        self.pred, self.item, self.if_none = pred, item, if_none

    def __call__(self, target):
        x = target.temp.get(self.item)
        return self.if_none if x is None else self.pred(x)


class Not(Algo):
    def __init__(self, algo):
        super().__init__()
        self._algo = algo

    def __call__(self, target):
        return not self._algo(target)


class Or(Algo):
    """all of them run; one yes is enough"""

    def __init__(self, list_of_algos):
        super().__init__()
        self._list_of_algos = list_of_algos

    def __call__(self, target):
        return any([bool(a(target)) for a in self._list_of_algos])


def _no_data(name):
    def __init__(self, *a, **k):
        raise NotImplementedError(f"bt.algos.{name}: no data here")
    return type(name, (Algo,), {"__init__": __init__})


for _n in ("SetNotional", "UpdateRisk", "HedgeRisks", "ResolveOnTheRun", "RollPositionsAfterDates", "ReplayTransactions", "SimulateRFQTransactions", "PTE_Rebalance"):
    globals()[_n] = _no_data(_n)
