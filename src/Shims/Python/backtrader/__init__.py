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
"""QuantroLean's backtrader-compatible package: strategies written for backtrader import it as `backtrader` and
run unchanged on QuantroLean data. It is an independent implementation of backtrader's documented interface (same
class names, parameters, lines and results); it contains no backtrader code."""
from __future__ import absolute_import, annotations, division, print_function, unicode_literals

__version__ = "1.9.78.123"
__btversion__ = (1, 9, 78, 123)

from . import _core  # noqa: E402
from ._core import (All, And, Any, Cmp, CmpEx, DivByZero, DivZeroByZero, If, LineBuffer, Logic, Max, Min,  # noqa
                    Or, Sum, date2num, num2date, num2time, time2num)
from .dataseries import (DataSeries, OHLC, OHLCDateTime, SimpleFilterWrapper, TimeFrame)  # noqa: E402,F401
from .lineiterator import LineIterator  # noqa: E402,F401
from ._core import LineSeries, MetaParams, ParamsBase as AutoInfoClass  # noqa: E402,F401
from .indicator import Indicator, IndicatorBase, LinePlotterIndicator, MtLinePlotterIndicator  # noqa: E402,F401
from . import indicators  # noqa: E402
from .order import (BuyOrder, Order, OrderBase, OrderData, OrderExecutionBit, SellOrder,  # noqa: E402,F401
                    StopBuyOrder, StopLimitBuyOrder, StopLimitSellOrder, StopSellOrder)
from .position import Position  # noqa: E402,F401
from .trade import Trade, TradeHistory  # noqa: E402,F401
from .comminfo import CommInfoBase, CommissionInfo  # noqa: E402,F401
from .sizer import Sizer, SizerBase  # noqa: E402,F401
from . import sizers  # noqa: E402
from .sizers import SizerFix  # noqa: E402,F401
from .broker import BackBroker, BrokerBase  # noqa: E402,F401
from . import brokers  # noqa: E402,F401
from .feed import AbstractDataBase, CSVDataBase, CSVFeedBase, DataBase, DataClone, FeedBase  # noqa: E402,F401
from . import feeds  # noqa: E402
from .analyzer import Analyzer, TimeFrameAnalyzerBase  # noqa: E402,F401
from . import analyzers  # noqa: E402
from .observer import Observer  # noqa: E402,F401
from . import observers  # noqa: E402
from .signal import *  # noqa: E402,F401,F403
from .signal import Signal  # noqa: E402,F401
from .strategy import MetaStrategy, SignalStrategy, Strategy, StrategyBase, StrategySkipError  # noqa: F401
from . import strategies  # noqa: E402,F401
from .timer import SESSION_END, SESSION_START, SESSION_TIME, Timer  # noqa: E402,F401
from . import timer  # noqa: E402,F401
from .cerebro import Cerebro, OptReturn  # noqa: E402,F401
from . import filters  # noqa: E402,F401
from . import stores  # noqa: E402,F401
from . import utils  # noqa: E402,F401
from . import errors  # noqa: E402,F401
from .errors import BacktraderError, StrategySkipError as _SkipError  # noqa: E402,F401
from . import mathsupport  # noqa: E402,F401
from . import talib  # noqa: E402,F401
from . import functions  # noqa: E402,F401
from . import metabase  # noqa: E402,F401
from . import linebuffer, lineseries, lineroot  # noqa: E402,F401
from . import writer  # noqa: E402,F401
from .writer import WriterFile, WriterBase  # noqa: E402,F401
from .utils import num2date as _n2d  # noqa: E402,F401

ind = indicators
obs = observers
feed = __import__(__name__ + ".feed", fromlist=["feed"])
linebuffer = linebuffer
LineActions = _core.LineBuffer
LineRoot = _core.LineRoot
LineSingle = _core.LineBuffer
LineMultiple = _core.LineSeries
Lines = _core.Lines
MetaLineSeries = _core.MetaParams
MetaIndicator = _core.MetaParams
MetaParams = _core.MetaParams

# ------------------------------------------------------------------ names backtrader's package also exposes
# standard modules and helpers strategies reach through it (bt.datetime.datetime(...), bt.math, bt.string_types ...)
import array, calendar, collections, copy, datetime, functools, inspect, io, itertools, math  # noqa: E401,E402,F401
import multiprocessing, operator, os, sys  # noqa: E401,E402,F401
import collections.abc as collectionsAbc  # noqa: E402,F401
import pprint as pp  # noqa: E402,F401
from collections import OrderedDict  # noqa: E402,F401
from datetime import date  # noqa: E402,F401
from itertools import islice  # noqa: E402,F401
from .utils.py3 import (MAXINT, cmp, filter, integer_types, iteritems, itervalues, keys, map, range,  # noqa: F401
                        string_types, with_metaclass, zip)
from .utils import AutoDictList, AutoOrderedDict, DotDict, tzparse  # noqa: E402,F401
from .metabase import findowner  # noqa: E402,F401
from .strategy import ItemCollection  # noqa: E402,F401
from . import fillers, store, tradingcal  # noqa: E402,F401
from .store import Store  # noqa: E402,F401
from .tradingcal import PandasMarketCalendar, TradingCalendar, TradingCalendarBase  # noqa: E402,F401
from .writer import WriterStringIO  # noqa: E402,F401
from .lineiterator import LineNum, LineSeriesMaker, LineSeriesStub  # noqa: E402,F401
from .lineiterator import LineCoupler, LinesCoupler, MultiCoupler, SingleCoupler  # noqa: E402,F401
from .feed import MetaAbstractDataBase, MetaCSVDataBase  # noqa: E402,F401
from .strategy import MetaSigStrategy  # noqa: E402,F401

filler = fillers
NAN = float("nan")
strats = strategies
LinesOperation = _core.LinesOperation
LineOwnOperation = _core.LineOwnOperation
LineDelay = _core.LineDelay
DataAccessor = LineIterator
ObserverBase = Observer
MetaLineIterator = MetaLineActions = MetaAnalyzer = MetaBroker = MetaObserver = _core.MetaParams
MetaTimeFrameAnalyzerBase = _core.MetaParams

# backtrader.plot is imported when a strategy imports it (the package does not: bt.plot() is an AttributeError)
from . import flt, resamplerfilter, signals, version  # noqa: E402,F401
from .flt import Filter  # noqa: E402,F401
from .resamplerfilter import (DTFaker, Replayer, ReplayerDaily, ReplayerMinutes, ReplayerMonthly,  # noqa: F401
                              ReplayerSeconds, ReplayerTicks, ReplayerWeekly, Resampler, ResamplerDaily,
                              ResamplerMinutes, ResamplerMonthly, ResamplerSeconds, ResamplerTicks, ResamplerWeekly,
                              ResamplerYearly)

bt = sys.modules[__name__]
from . import studies  # noqa: E402,F401
from . import _aliases  # noqa: E402
_aliases.install()
comms = commissions  # noqa: F821 - the module path _aliases made

# lineiterator and indicators also carry these names in backtrader
for _mod, _names in ((linebuffer, ()), (__import__(__name__ + ".lineiterator", fromlist=["x"]),
                     ("DataAccessor", "IndicatorBase", "ObserverBase", "StrategyBase", "MetaLineIterator",
                      "LineActions", "LineRoot", "LineSingle", "DataSeries", "DotDict")),
                     (indicators, ("All", "Any", "Logic", "LineActions"))):
    for _n in _names:
        if not hasattr(_mod, _n):
            setattr(_mod, _n, globals()[_n])
backtrader = bt

# the top-level names as in backtrader 1.9.78.123: sizers, commission schemes and the moving-average aliases are
# reached through their modules there (bt.sizers.FixedSize, bt.indicators.MovAv); its __future__ imports and
# datetime.timedelta are package names there
from datetime import timedelta  # noqa: E402,F401
del annotations
