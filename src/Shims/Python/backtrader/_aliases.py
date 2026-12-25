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
"""backtrader's module paths. The reference spreads its classes over submodules (backtrader.indicators.macd,
backtrader.analyzers.sharpe, backtrader.feeds.pandafeed ...); QuantroLean keeps each family in one package. Every
such path is a module here that hands each name on to its package, so `from backtrader.indicators.macd import MACD`,
`import backtrader.analyzers.sharpe` and `bt.indicators.pivotpoint.PivotPoint` work; a name the package has not got
raises AttributeError / ImportError as usual."""
from __future__ import annotations

import importlib
import sys
import types

# package -> its submodule paths in the reference (the names inside come from the package itself)
PATHS = {
    "backtrader.indicators": (
        "accdecoscillator aroon atr awesomeoscillator basicops bollinger cci contrib contrib.vortex crossover dema "
        "deviation directionalmove dma dpo dv2 ema envelope hadelta heikinashi hma hurst ichimoku kama kst lrsi "
        "mabase macd momentum ols oscillator percentchange percentrank pivotpoint prettygoodoscillator "
        "priceoscillator psar rmi rsi sma smma stochastic trix tsi ultimateoscillator vortex williams wma zlema "
        "zlind"),
    "backtrader.analyzers": ("annualreturn calmar drawdown leverage logreturnsrolling periodstats positions pyfolio "
                             "returns sharpe sqn timereturn tradeanalyzer transactions vwr"),
    "backtrader.brokers": "bbroker ibbroker oandabroker vcbroker",
    "backtrader.feeds": ("blaze btcsv chainer csvgeneric ibdata influxfeed mt4csv oanda pandafeed quandl rollover "
                         "sierrachart vcdata vchart vchartcsv vchartfile yahoo"),
    "backtrader.filters": "bsplitter calendardays datafiller datafilter daysteps heikinashi renko session",
    "backtrader.observers": "benchmark broker buysell drawdown logreturns timereturn trades",
    "backtrader.sizers": "fixedsize percents_sizer",
    "backtrader.stores": "ibstore oandastore vchartfile vcstore",
    "backtrader.strategies": "sma_crossover",
    "backtrader": "commissions",
}
HOLDS = {"backtrader.commissions": "backtrader.comminfo"}   # a path whose names come from another module than its package


class _PathModule(types.ModuleType):
    """a reference module path: every attribute comes from `_ql_target`"""

    def __getattr__(self, name):
        if name == "__all__":
            return [n for n in dir(importlib.import_module(self._ql_target)) if not n.startswith("_")]
        if name.startswith("__"):
            raise AttributeError(name)
        try:
            return getattr(importlib.import_module(self._ql_target), name)
        except AttributeError:
            raise AttributeError(f"module '{self.__name__}' has no attribute '{name}'") from None

    def __dir__(self):
        return dir(importlib.import_module(self._ql_target))

    def __call__(self, *args, **kwargs):
        # the original's path is a plain module: calling it (bt.indicators.macd(...)) is this error there
        raise TypeError("'module' object is not callable")


def install():
    for target, subs in PATHS.items():
        for sub in subs.split():
            full = f"{target}.{sub}"
            if full in sys.modules:
                continue
            mod = _PathModule(full)
            mod._ql_target = HOLDS.get(full, target)
            mod.__path__ = []           # a package, so deeper paths (contrib.vortex) import too
            mod.__package__ = full
            sys.modules[full] = mod
            parent_name, _, leaf = full.rpartition(".")
            parent = sys.modules.get(parent_name)
            if parent is not None and not hasattr(parent, leaf):
                setattr(parent, leaf, mod)
