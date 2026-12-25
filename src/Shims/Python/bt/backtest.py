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
"""Backtest, run and Result of bt: a strategy over a table of prices, one column for each security, one row for each date."""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd

import ffn
from bt.core import SecurityBase, StrategyBase

started = []                    # every Backtest a script ran, for the worker


def run(*backtests, progress_bar=False):
    """run them all and report on them"""
    for b in backtests:
        b.run()
    return Result(*backtests)


def benchmark_random(backtest, random_strategy, nsim=100):
    """the strategy beside nsim runs of one that draws its choice"""
    if backtest.name is None:
        backtest.name = "original"
    backtest.run()
    others = []
    for i in range(nsim):
        random_strategy.name = f"random_{i}"
        b = Backtest(random_strategy, backtest.data)
        b.random = True
        b.run()
        others.append(b)
    return RandomBenchmarkResult(backtest, *others)


class Backtest:
    def __init__(self, strategy, data, name=None, initial_capital=1000000.0, commissions=None, integer_positions=True, progress_bar=False, additional_data=None):
        if data.columns.duplicated().any():
            raise Exception(f"data provided has some duplicate column names: \n{data.columns[data.columns.duplicated()].tolist()} \nPlease remove duplicates!")
        self.strategy = copy.deepcopy(strategy)
        self.strategy.use_integer_positions(integer_positions)
        self.name = name if name is not None else strategy.name
        self.initial_capital = initial_capital
        self.data = data
        first = data.index[0] - pd.DateOffset(days=1)               # a date before the first, at the price 100
        self.dates = data.index.insert(0, first)
        self._table = pd.concat([pd.DataFrame(np.nan, columns=data.columns, index=[first]), data])
        self.additional_data = {k: self._longer(v, first) for k, v in (additional_data or {}).items()}
        if commissions is not None:
            self.strategy.set_commissions(commissions)
        self.stats, self._weights, self._sweights, self.has_run = {}, None, None, False

    @staticmethod
    def _longer(v, first):
        if isinstance(v, (pd.DataFrame, pd.Series)) and isinstance(v.index, pd.DatetimeIndex) and len(v) and v.index[0] > first:
            row = pd.DataFrame(np.nan, columns=v.columns, index=[first]) if isinstance(v, pd.DataFrame) else pd.Series(np.nan, index=[first], name=v.name)
            return pd.concat([row.astype(object) if v.empty else row, v])
        return v

    def run(self):
        if self.has_run:
            return
        self.has_run = True
        started.append(self)
        s = self.strategy
        s.setup(self._table, **self.additional_data)
        s.adjust(self.initial_capital)
        for i, now in enumerate(self.dates):
            s._step(i, now)
        self.stats = ffn.PerformanceStats(s.prices)
        self._original_prices = s.prices

    @property
    def weights(self):
        """share of every node, by its full name"""
        if self._weights is None:
            total = self.strategy.values
            self._weights = pd.DataFrame({m.full_name: m.values / total for m in self.strategy.members}).fillna(0.0)
        return self._weights

    @property
    def security_weights(self):
        if self._sweights is None:
            out = {}
            for m in self.strategy.members:
                if isinstance(m, SecurityBase):
                    out[m.name] = out[m.name] + m.values if m.name in out else m.values
            self._sweights = pd.DataFrame({k: v / self.strategy.values for k, v in out.items()}, index=self.strategy.values.index).fillna(0.0)
        return self._sweights

    @property
    def positions(self):
        return self.strategy.positions

    @property
    def herfindahl_index(self):
        w = self.security_weights
        return (w ** 2).sum(axis=1)

    @property
    def turnover(self):
        """the smaller of what was bought and sold, as a share of the value"""
        o = self.strategy.outlays
        return np.minimum(o[o >= 0].fillna(0).sum(axis=1), o[o < 0].fillna(0).abs().sum(axis=1)) / self.strategy.values


class Result(ffn.GroupStats):
    def __init__(self, *backtests):
        super().__init__(*[pd.DataFrame({b.name: b.strategy.prices}) for b in backtests])
        self.backtest_list = backtests
        self.backtests = {b.name: b for b in backtests}

    def _pick(self, which):
        if which is None:
            which = 0
        return self.backtest_list[which] if isinstance(which, int) else self.backtests[which]

    def display_monthly_returns(self, backtest=0):
        print(self[backtest].return_table.to_string())

    def get_weights(self, backtest=0, filter=None):
        w = self._pick(backtest).weights
        return w if filter is None else w[filter]

    def get_security_weights(self, backtest=0, filter=None):
        w = self._pick(backtest).security_weights
        return w if filter is None else w[filter]

    def get_transactions(self, strategy_name=None):
        return self._pick(strategy_name).strategy.get_transactions()

    def plot_weights(self, backtest=0, filter=None, *a, **k):
        return ffn.drawn()

    plot_security_weights = plot_histogram = plot_weights


class RandomBenchmarkResult(Result):
    def __init__(self, *backtests):
        super().__init__(*backtests)
        self.base_name = backtests[0].name
        self.r_stats = self.stats.drop(self.base_name, axis=1)
        self.b_stats = self.stats[self.base_name]
