# MIT License
# Copyright (c) 2025 Quantrosoft Pte. Ltd.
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

from datetime import datetime

from AlgorithmImports import *


class SmaCrossoverAlgorithm(QCAlgorithm):
    '''Example algorithm, same logic as SmaCrossoverAlgorithm.cs: simple moving average crossover on SPY minute
    bars, 2013-10-07 to 2013-10-11 (Lean's sample data, put into data/ by tools/SampleData). Goes long when the fast average is
    above the slow one and flat when it is below. The periods are the parameters "fast-period" and "slow-period"
    (config.json "parameters", or set per backtest by QuantroLeanOptimizer).

    Walk-forward ready: the parameters "wfo-start" and "wfo-end" (yyyy-MM-dd), which LeanWfoHost sets per window, set the
    backtest period; without them the algorithm keeps its own default dates (tools/LeanWfoHost). A Lean algorithm sets its
    own start/end date - there is no config override - so reading the window from parameters is how an algorithm takes
    part in a walk-forward.'''

    def initialize(self):
        start = self._wfo_date("wfo-start")
        end = self._wfo_date("wfo-end")
        self.set_start_date(start if start is not None else datetime(2013, 10, 7))
        self.set_end_date(end if end is not None else datetime(2013, 10, 11))
        self.set_cash(100000)

        self._symbol = self.add_equity("SPY", Resolution.MINUTE).symbol
        self._fast = self.sma(self._symbol, self.get_parameter("fast-period", 10), Resolution.MINUTE)
        self._slow = self.sma(self._symbol, self.get_parameter("slow-period", 30), Resolution.MINUTE)

    def _wfo_date(self, name):
        '''A walk-forward window date (yyyy-MM-dd) from the parameter, or None when it is absent or not a date, so the
        caller keeps the default.'''
        text = self.get_parameter(name)
        if not text:
            return None
        try:
            return datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return None

    def on_data(self, slice):
        if not self._slow.is_ready:
            return

        fast_above_slow = self._fast.current.value > self._slow.current.value
        if not self.portfolio.invested and fast_above_slow:
            self.set_holdings(self._symbol, 1)
        elif self.portfolio.invested and not fast_above_slow:
            self.liquidate(self._symbol)
