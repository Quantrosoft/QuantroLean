# MIT License
#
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
"""PyAlgoTrade's strategies (BacktestingStrategy, positions, feeds, technical filters) without PyAlgoTrade.

Written after PyAlgoTrade's public documentation, for run_pyalgotrade.py. A feed holds the instruments a file names, whatever
file it wants to read them from; their bars come from SOURCE, which the runner sets.

[ONE-DAY-ORDERS] As documented: orders are looked at on the bars after the one that sent them, a market order fills at the
open (or, on close, at the close), a limit at the better of limit and open, a stop at the worse of stop and open; an order that
is not good till cancelled ends with its day - on daily bars with the first bar that sees it. What the cash does not cover is
not filled."""
from __future__ import annotations

import collections
import datetime as dt
import math
import types

import numpy as np

from quantrolean_shims.quiet import Quiet, module

DAY = 86400
SOURCE = [None]         # instrument, seconds -> (epochs, naive datetimes, o, h, l, c, v, scale)
RUNS: list = []         # every strategy whose run() was called
MAX_RUNS = [6]
STOP_AT = [lambda: False]


class Frequency:
    TRADE, SECOND, REALTIME, MINUTE, HOUR, DAY, WEEK, MONTH = -1, 1, 1, 60, 3600, DAY, DAY * 7, DAY * 31


class Event:
    def __init__(self):
        self.handlers = []

    def subscribe(self, f):
        if f not in self.handlers:
            self.handlers.append(f)

    def unsubscribe(self, f):
        self.handlers = [h for h in self.handlers if h != f]

    def emit(self, *a):
        for h in list(self.handlers):
            h(*a)


# ---- data series ----------------------------------------------------------------------------------------------------
class DataSeries:
    def __init__(self, maxLen=None):      # noqa: N803 - PyAlgoTrade's names throughout
        self._v, self._t, self._event = [], [], Event()

    def __len__(self):
        return len(self._v)

    def __getitem__(self, i):
        return self._v[i]

    def __iter__(self):
        return iter(self._v)

    def getValue(self, back=0):
        return self._v[-1 - back] if len(self._v) > back else None

    def getDateTimes(self):
        return self._t

    def getNewValueEvent(self):
        return self._event

    def append(self, value):
        self.appendWithDateTime(None, value)

    def appendWithDateTime(self, at, value):
        self._v.append(value)
        self._t.append(at)
        self._event.emit(self, at, value)

    def getMaxLen(self):
        return None

    def setMaxLen(self, n):
        pass

    def getLength(self):
        return len(self._v)

    def getFirstValidIndex(self):
        return 0


class Bar:
    def __init__(self, dateTime, open_, high, low, close, volume=0.0, adjClose=None, frequency=DAY, extra=None):       # noqa: N803
        self._x = [dateTime, open_, high, low, close, volume, adjClose, frequency, extra or {}]
        self._adjusted = False

    def setUseAdjustedValue(self, on):
        self._adjusted = on

    def getUseAdjValue(self):
        return self._adjusted

    def getDateTime(self):
        return self._x[0]

    def getOpen(self, adjusted=False):
        return self._x[1]

    def getHigh(self, adjusted=False):
        return self._x[2]

    def getLow(self, adjusted=False):
        return self._x[3]

    def getClose(self, adjusted=False):
        return self._x[4]

    def getVolume(self):
        return self._x[5]

    def getAdjClose(self):
        return self._x[4]

    def getAdjOpen(self):
        return self._x[1]

    def getAdjHigh(self):
        return self._x[2]

    def getAdjLow(self):
        return self._x[3]

    def getFrequency(self):
        return self._x[7]

    def getPrice(self):
        return self._x[4]

    def getTypicalPrice(self):
        return (self._x[2] + self._x[3] + self._x[4]) / 3.0

    def getExtraColumns(self):
        return self._x[8]


class Bars:
    def __init__(self, bars: dict):
        self._b = bars
        self._t = next(iter(bars.values())).getDateTime() if bars else None

    def __getitem__(self, name):
        return self._b[name]

    def __contains__(self, name):
        return name in self._b

    def items(self):
        return list(self._b.items())

    def keys(self):
        return list(self._b)

    getInstruments = keys

    def getDateTime(self):
        return self._t

    def getBar(self, name):
        return self._b.get(name)


class BarDataSeries(DataSeries):
    PARTS = ("Open", "High", "Low", "Close", "Volume")

    def __init__(self, maxLen=None):        # noqa: N803
        super().__init__()
        self._parts = {p: DataSeries() for p in self.PARTS}
        self._extra = {}

    def appendWithDateTime(self, at, bar):
        self._v.append(bar)
        self._t.append(at)
        for p, x in zip(self.PARTS, bar._x[1:6]):
            self._parts[p].appendWithDateTime(at, x)
        for name, x in self._extra.items():
            x.appendWithDateTime(at, bar.getExtraColumns().get(name))
        self._event.emit(self, at, bar)

    def append(self, bar):
        self.appendWithDateTime(bar.getDateTime(), bar)

    def getOpenDataSeries(self):
        return self._parts["Open"]

    def getHighDataSeries(self):
        return self._parts["High"]

    def getLowDataSeries(self):
        return self._parts["Low"]

    def getCloseDataSeries(self):
        return self._parts["Close"]

    getAdjCloseDataSeries = getPriceDataSeries = getCloseDataSeries

    def getVolumeDataSeries(self):
        return self._parts["Volume"]

    def getExtraDataSeries(self, name):
        return self._extra.setdefault(name, DataSeries())

    def setUseAdjustedValues(self, on):
        pass


# ---- feeds ----------------------------------------------------------------------------------------------------------
class Feed:
    """any feed: the instruments that were added, with SOURCE's bars - or the very bars a file brings itself"""

    def __init__(self, frequency=None, timezone=None, maxLen=None, *more, **named):     # noqa: N803
        self._f = frequency if isinstance(frequency, int) and frequency > 0 else DAY
        self._ds, self._own, self._event, self._now, self._last = {}, {}, Event(), None, {}

    def _add(self, name):
        if name not in self._ds:
            self._ds[name] = BarDataSeries()

    def addBarsFromCSV(self, instrument, *args, **named):
        self._add(instrument)

    addValuesFromCSV = loadBars = addInstrument = registerInstrument = addBarsFromCSV

    def addBarsFromSequence(self, instrument, bars):
        self._add(instrument)
        bars = list(bars)
        if bars:
            self._own.setdefault(instrument, []).extend(bars)

    addBarsFromDataFrame = addBarsFromDB = addBarsFromCSV

    def __getitem__(self, name):
        if name not in self._ds:
            raise KeyError(name)
        return self._ds[name]

    def __contains__(self, name):
        return name in self._ds

    def __iter__(self):
        for bars in self._steps():
            yield bars.getDateTime(), bars

    def getDataSeries(self, name=None):
        return self[name or self.getDefaultInstrument()]

    def getDefaultInstrument(self):
        return next(iter(self._ds), None)

    def getRegisteredInstruments(self):
        return list(self._ds)

    getInstruments = getKeys = getRegisteredInstruments

    def getNewValuesEvent(self):
        return self._event

    getNewBarsEvent = getNewValuesEvent

    def getCurrentBars(self):
        return self._now

    def getCurrentDateTime(self):
        return self._now.getDateTime() if self._now else None

    def getLastBar(self, name):
        return self._last.get(name)

    def getFrequency(self):
        return self._f

    def isIntraday(self):
        return self._f < DAY

    def barsHaveAdjClose(self):
        return True

    def __getattr__(self, name):        # sanitizeBars, setBarFilter, setDateTimeFormat, setUseAdjustedValues, setNoAdjClose ...
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: None

    def _steps(self):
        rows, self._epoch = {}, {}
        self.scale = {}
        for name in self._ds:
            if name in self._own:
                self.scale[name] = 1.0
                for b in self._own[name]:
                    at = b.getDateTime()
                    self._epoch.setdefault(at, int(at.replace(tzinfo=at.tzinfo or dt.timezone.utc).timestamp()))
                    rows.setdefault(at, {})[name] = b
                continue
            epochs, stamps, o, h, l, c, v, self.scale[name] = SOURCE[0](name, self._f)
            for e, at, *x in zip(epochs, stamps, o, h, l, c, v):
                self._epoch.setdefault(at, e)
                rows.setdefault(at, {})[name] = Bar(at, *x, None, self._f)
        for at in sorted(rows):
            self._now = Bars(rows[at])
            self._last.update(rows[at])
            for name, bar in rows[at].items():
                self._ds[name].appendWithDateTime(at, bar)
            self._event.emit(at, self._now)
            yield self._now


def build_feed(instruments, *args, frequency=DAY, **named):
    feed = Feed(frequency)
    for name in [instruments] if isinstance(instruments, str) else instruments:
        feed.addBarsFromCSV(name)
    return feed


# ---- technical filters ----------------------------------------------------------------------------------------------
class EventWindow:
    def __init__(self, windowSize, dtype=float, skipNone=True):       # noqa: N803
        self._n, self._skip, self._w = windowSize, skipNone, collections.deque(maxlen=windowSize)

    def onNewValue(self, at, value):
        if value is not None or not self._skip:
            self._w.append(value)

    def getValues(self):
        return np.array(self._w)

    def getWindowSize(self):
        return self._n

    def windowFull(self):
        return len(self._w) == self._n

    def getValue(self):
        raise NotImplementedError()


class EventBasedFilter(DataSeries):
    def __init__(self, dataSeries, eventWindow, maxLen=None):      # noqa: N803
        super().__init__()
        self._source, self._window = dataSeries, eventWindow
        dataSeries.getNewValueEvent().subscribe(self._new)

    def _new(self, source, at, value):
        self._window.onNewValue(at, value)
        self.appendWithDateTime(at, self._window.getValue())

    def getDataSeries(self):
        return self._source

    def getEventWindow(self):
        return self._window


class _Window(EventWindow):
    """a window whose value is f of the last n values"""

    def __init__(self, n, f, first=lambda x: x):
        super().__init__(n)
        self._f, self._first = f, first

    def onNewValue(self, at, value):
        super().onNewValue(at, None if value is None else self._first(value))

    def getValue(self):
        return self._f(self._w) if self.windowFull() else None


class SMAEventWindow(_Window):
    def __init__(self, period):
        super().__init__(period, lambda w: math.fsum(w) / len(w))


class _Recursive(EventWindow):
    """starts with the mean of its first n values, then value = (previous * a + new * b)"""

    def __init__(self, n, a, b):
        super().__init__(n)
        self._a, self._b, self._x = a, b, None

    def onNewValue(self, at, value):
        super().onNewValue(at, value)
        if value is not None and self.windowFull():
            self._x = math.fsum(self._w) / self._n if self._x is None else self._x * self._a + value * self._b

    def getValue(self):
        return self._x


class EMAEventWindow(_Recursive):
    def __init__(self, period):
        super().__init__(period, 1 - 2.0 / (period + 1), 2.0 / (period + 1))


def SMA(ds, period, maxLen=None):        # noqa: N802,N803
    return EventBasedFilter(ds, SMAEventWindow(period))


def EMA(ds, period, maxLen=None):        # noqa: N802,N803
    return EventBasedFilter(ds, EMAEventWindow(period))


def WMA(ds, weights, maxLen=None):       # noqa: N802,N803
    total = float(sum(weights))
    return EventBasedFilter(ds, _Window(len(weights), lambda w: sum(a * b for a, b in zip(w, weights)) / total))


def _deviation(w, ddof=0):
    return float(np.std(w, ddof=ddof))


def StdDev(ds, period, ddof=0, maxLen=None):     # noqa: N802,N803
    return EventBasedFilter(ds, _Window(period, lambda w: _deviation(w, ddof)))


def ZScore(ds, period, ddof=0, maxLen=None):     # noqa: N802,N803
    def score(w):
        s = _deviation(w, ddof)
        return (w[-1] - math.fsum(w) / len(w)) / s if s else None
    return EventBasedFilter(ds, _Window(period, score))


def VWAP(ds, period, useTypicalPrice=False, maxLen=None):        # noqa: N802,N803
    def value(w):
        v = math.fsum(b.getVolume() for b in w)
        return math.fsum((b.getTypicalPrice() if useTypicalPrice else b.getPrice()) * b.getVolume() for b in w) / v if v else None
    return EventBasedFilter(ds, _Window(period, value))


def High(ds, period, maxLen=None):       # noqa: N802,N803
    return EventBasedFilter(ds, _Window(period, max))


def Low(ds, period, maxLen=None):        # noqa: N802,N803
    return EventBasedFilter(ds, _Window(period, min))


def RateOfChange(ds, valuesAgo, maxLen=None):        # noqa: N802,N803
    return EventBasedFilter(ds, _Window(valuesAgo + 1, lambda w: (w[-1] - w[0]) / float(w[0]) if w[0] else None))


def Ratio(ds, maxLen=None):      # noqa: N802,N803
    return RateOfChange(ds, 1)


class _Cumulative(EventWindow):
    def __init__(self):
        super().__init__(1)
        self._x = 0.0

    def onNewValue(self, at, value):
        self._x = (1 + self._x) * (1 + (value or 0.0)) - 1

    def getValue(self):
        return self._x


def CumulativeReturn(ds, maxLen=None):       # noqa: N802,N803
    return EventBasedFilter(ds, _Cumulative())


class RSIEventWindow(EventWindow):
    """Wilder's: the first value from the plain means of the first n changes"""

    def __init__(self, period):
        super().__init__(period + 1)
        self._p, self._gain, self._loss, self._before = period, None, None, None

    def onNewValue(self, at, value):
        before = self._w[-1] if self._w else None
        super().onNewValue(at, value)
        if value is None or not self.windowFull():
            return
        if self._gain is None:
            w = list(self._w)
            d = [b - a for a, b in zip(w, w[1:])]
            self._gain, self._loss = sum(x for x in d if x > 0) / self._p, -sum(x for x in d if x < 0) / self._p
        else:
            d = value - before
            self._gain = (self._gain * (self._p - 1) + max(d, 0.0)) / self._p
            self._loss = (self._loss * (self._p - 1) + max(-d, 0.0)) / self._p

    def getValue(self):
        if self._gain is None:
            return None
        return 100.0 if self._loss == 0 else 100 - 100 / (1 + self._gain / self._loss)


def RSI(ds, period, maxLen=None):        # noqa: N802,N803
    return EventBasedFilter(ds, RSIEventWindow(period))


def rsi(values, period):
    w = RSIEventWindow(period)
    for x in values:
        w.onNewValue(None, x)
    return w.getValue()


class _TrueRange(EventWindow):
    def __init__(self, period):
        super().__init__(period)
        self._x = self._c = None

    def onNewValue(self, at, bar):
        h, l = bar.getHigh(), bar.getLow()
        tr = h - l if self._c is None else max(h - l, abs(h - self._c), abs(l - self._c))
        self._c = bar.getClose()
        super().onNewValue(at, tr)
        if self.windowFull():
            self._x = math.fsum(self._w) / self._n if self._x is None else (self._x * (self._n - 1) + tr) / self._n

    def getValue(self):
        return self._x


def ATR(ds, period, useAdjustedValues=False, maxLen=None):       # noqa: N802,N803
    return EventBasedFilter(ds, _TrueRange(period))


class MACD(DataSeries):
    def __init__(self, dataSeries, fastEMA, slowEMA, signalEMA, maxLen=None):       # noqa: N803
        super().__init__()
        self._fast, self._slow, self._sig = EMAEventWindow(fastEMA), EMAEventWindow(slowEMA), EMAEventWindow(signalEMA)
        self._signal, self._hist, self._skip = DataSeries(), DataSeries(), slowEMA - fastEMA
        dataSeries.getNewValueEvent().subscribe(self._new)

    def getSignal(self):
        return self._signal

    def getHistogram(self):
        return self._hist

    def _new(self, source, at, value):
        macd = sig = hist = None
        if value is not None:
            self._slow.onNewValue(at, value)
            if self._skip > 0:      # both averages start on the same bar
                self._skip -= 1
            else:
                self._fast.onNewValue(at, value)
            if self._fast.getValue() is not None and self._slow.getValue() is not None:
                x = self._fast.getValue() - self._slow.getValue()
                self._sig.onNewValue(at, x)
                if self._sig.getValue() is not None:
                    macd, sig = x, self._sig.getValue()
                    hist = macd - sig
        self.appendWithDateTime(at, macd)
        self._signal.appendWithDateTime(at, sig)
        self._hist.appendWithDateTime(at, hist)


class BollingerBands:
    def __init__(self, dataSeries, period, numStdDev, maxLen=None):     # noqa: N803
        self._mid = SMA(dataSeries, period)
        dev = StdDev(dataSeries, period)
        self._up, self._down = DataSeries(), DataSeries()

        def new(source, at, value):
            m, s = self._mid[-1], dev[-1]
            self._up.appendWithDateTime(at, None if m is None else m + s * numStdDev)
            self._down.appendWithDateTime(at, None if m is None else m - s * numStdDev)
        dataSeries.getNewValueEvent().subscribe(new)

    def getUpperBand(self):
        return self._up

    def getMiddleBand(self):
        return self._mid

    def getLowerBand(self):
        return self._down


class StochasticOscillator(EventBasedFilter):
    def __init__(self, barDataSeries, period, dSMAPeriod=3, useAdjustedValues=False, maxLen=None):      # noqa: N803
        def k(w):
            h, l = max(b.getHigh() for b in w), min(b.getLow() for b in w)
            return 100.0 * (w[-1].getClose() - l) / (h - l) if h > l else 0.0
        super().__init__(barDataSeries, _Window(period, k))
        self._d = SMA(self, dSMAPeriod)

    def getD(self):
        return self._d


def _fit(w):
    y = np.asarray(w, float)
    return np.polyfit(np.arange(len(y)), y, 1)


def LeastSquaresRegression(ds, windowSize, maxLen=None):     # noqa: N802,N803
    def last(w):
        a, b = _fit(w)
        return a * (len(w) - 1) + b
    return EventBasedFilter(ds, _Window(windowSize, last))


def Slope(ds, period, maxLen=None):      # noqa: N802,N803
    return EventBasedFilter(ds, _Window(period, lambda w: float(_fit(w)[0])))


def _crossings(values1, values2, start, end, up):
    a = values1[start:end]
    b = values2[start:end] if hasattr(values2, "__getitem__") else [values2] * len(a)
    n = min(len(a), len(b))
    d = [x - y for x, y in zip(a[len(a) - n:], b[len(b) - n:]) if x is not None and y is not None]
    d = [x for x in d if x != 0]
    return sum(1 for x, y in zip(d, d[1:]) if (x < 0 < y if up else x > 0 > y))


def cross_above(values1, values2, start=-2, end=None):
    return _crossings(values1, values2, start, end, True)


def cross_below(values1, values2, start=-2, end=None):
    return _crossings(values1, values2, start, end, False)


class _TaLib:
    """talibext.indicator.F(series, count, ...): TA-Lib's F over the last count values"""
    HLC = "ATR NATR ADX ADXR CCI DX MINUS_DI PLUS_DI STOCH STOCHF WILLR TRANGE ULTOSC TYPPRICE WCLPRICE".split()
    HL = "AROON AROONOSC MINUS_DM PLUS_DM SAR SAREXT MEDPRICE".split()
    READ = {"o": Bar.getOpen, "h": Bar.getHigh, "l": Bar.getLow, "c": Bar.getClose, "v": Bar.getVolume}

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        import talib
        f = getattr(talib, name)
        parts = "hlc" if name in self.HLC else "hl" if name in self.HL else "hlcv" if name in ("AD", "ADOSC", "MFI") else "ohlc" if name.startswith("CDL") or name in ("BOP", "AVGPRICE") else "c"

        def call(series, *args, **named):
            args, more = list(args), []
            while args and isinstance(args[0], DataSeries):
                more.append(args.pop(0))
            count = named.pop("count", None) or args.pop(0)
            bars = series[-count:]
            given = [[self.READ[p](x) for x in bars] for p in parts] if bars and isinstance(bars[-1], Bar) else [bars]
            given += [m[-count:] for m in more]
            return f(*(np.array([np.nan if x is None else x for x in g], float) for g in given), *args, **named)
        return call


# ---- broker ---------------------------------------------------------------------------------------------------------
class Action:
    BUY, BUY_TO_COVER, SELL, SELL_SHORT = 1, 2, 3, 4


class State:
    INITIAL, SUBMITTED, ACCEPTED, CANCELED, PARTIALLY_FILLED, FILLED = 1, 2, 3, 4, 5, 6

    @staticmethod
    def toString(state):
        return {1: "INITIAL", 2: "SUBMITTED", 3: "ACCEPTED", 4: "CANCELED", 5: "PARTIALLY_FILLED", 6: "FILLED"}[state]


class Type:
    MARKET, LIMIT, STOP, STOP_LIMIT = 1, 2, 3, 4


class Fill:
    def __init__(self, price, quantity, commission, at):
        self._x = price, quantity, commission, at

    def getPrice(self):
        return self._x[0]

    def getQuantity(self):
        return self._x[1]

    def getCommission(self):
        return self._x[2]

    def getDateTime(self):
        return self._x[3]


class Order:
    Action, State, Type = Action, State, Type

    def __init__(self, number, kind, action, instrument, quantity, limit=None, stop=None, on_close=False):
        self.id, self.kind, self.action, self.instrument, self.quantity = number, kind, action, instrument, quantity
        self.limit, self.stop, self.on_close, self.state, self.gtc, self.fill, self.hit = limit, stop, on_close, State.INITIAL, False, None, False
        self.submitted = self.accepted = None

    def getId(self):
        return self.id

    def getType(self):
        return self.kind

    def getAction(self):
        return self.action

    def getInstrument(self):
        return self.instrument

    def getInstrumentTraits(self):
        return IntegerTraits()

    def getState(self):
        return self.state

    def getQuantity(self):
        return self.quantity

    def getFilled(self):
        return self.quantity if self.fill else 0

    def getRemaining(self):
        return 0 if self.fill else self.quantity

    def getAvgFillPrice(self):
        return self.fill.getPrice() if self.fill else None

    def getExecutionInfo(self):
        return self.fill

    def getCommissions(self):
        return self.fill.getCommission() if self.fill else 0

    def getLimitPrice(self):
        return self.limit

    def getStopPrice(self):
        return self.stop

    def getSubmitDateTime(self):
        return self.submitted

    def getAcceptedDateTime(self):
        return self.accepted

    def getGoodTillCanceled(self):
        return self.gtc

    def setGoodTillCanceled(self, on):
        self.gtc = bool(on)

    def getAllOrNone(self):
        return False

    def setAllOrNone(self, on):
        pass

    def getFillOnClose(self):
        return self.on_close

    def isBuy(self):
        return self.action in (Action.BUY, Action.BUY_TO_COVER)

    def isSell(self):
        return not self.isBuy()

    def isActive(self):
        return self.state not in (State.CANCELED, State.FILLED)

    def isInitial(self):
        return self.state == State.INITIAL

    def isSubmitted(self):
        return self.state == State.SUBMITTED

    def isAccepted(self):
        return self.state == State.ACCEPTED

    def isCanceled(self):
        return self.state == State.CANCELED

    def isFilled(self):
        return self.state == State.FILLED

    def isPartiallyFilled(self):
        return False


class NoCommission:
    def calculate(self, order, price, quantity):
        return 0.0


class FixedPerTrade(NoCommission):
    def __init__(self, amount):
        self._a = amount

    def calculate(self, order, price, quantity):
        return self._a


class TradePercentage(FixedPerTrade):
    def calculate(self, order, price, quantity):
        return price * quantity * self._a


class DefaultStrategy:
    def __init__(self, volumeLimit=0.25):        # noqa: N803
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class OrderEvent:
    class Type:
        SUBMITTED, ACCEPTED, CANCELED, PARTIALLY_FILLED, FILLED = 1, 2, 3, 4, 5

    def __init__(self, order, kind, info=None):
        self._x = order, kind, info

    def getOrder(self):
        return self._x[0]

    def getEventType(self):
        return self._x[1]

    def getEventInfo(self):
        return self._x[2]


class Broker:
    def __init__(self, cash=1000000, barFeed=None, commission=None, *more, **named):        # noqa: N803
        self._cash, self._feed, self._commission = float(cash), barFeed, commission or NoCommission()
        self._shares, self._orders, self._n, self._event, self._fs, self._debt = {}, {}, 0, Event(), DefaultStrategy(), False
        self.fills, self.short_of_cash = [], 0

    def getCash(self, includeShort=True):       # noqa: N803
        if includeShort:
            return self._cash
        return self._cash + sum(q * self._price(i) for i, q in self._shares.items() if q < 0)

    getAvailableCash = getCash

    def setUseAdjustedValues(self, *args):      # noqa: N802 - older versions; prices here are adjusted
        pass

    def setCash(self, cash):
        self._cash = float(cash)

    def _price(self, name):
        bar = self._feed.getLastBar(name)
        return bar.getClose() if bar else 0.0

    def getEquity(self):
        return self._cash + sum(q * self._price(i) for i, q in self._shares.items())

    getValue = getEquity

    def getShares(self, name):
        return self._shares.get(name, 0)

    def getPositions(self):
        return dict(self._shares)

    getActiveInstruments = getPositions

    def getActiveOrders(self, name=None):
        return [o for o in self._orders.values() if name is None or o.instrument == name]

    def getPendingOrders(self):
        return self.getActiveOrders()

    def getFillStrategy(self):
        return self._fs

    def setFillStrategy(self, x):
        self._fs = x

    def getCommission(self):
        return self._commission

    def setCommission(self, x):
        self._commission = x

    def setAllowNegativeCash(self, on):
        self._debt = bool(on)

    def getOrderUpdatedEvent(self):
        return self._event

    def getInstrumentTraits(self, name):
        return IntegerTraits()

    def setShares(self, name, quantity, price=None):
        self._shares[name] = quantity

    def getFeed(self):
        return self._feed

    def _order(self, kind, action, name, quantity, limit=None, stop=None, on_close=False):
        if not quantity > 0:
            raise Exception("Invalid quantity")
        self._n += 1
        return Order(self._n, kind, action, name, quantity, limit, stop, bool(on_close))

    def createMarketOrder(self, action, instrument, quantity, onClose=False):        # noqa: N803
        return self._order(Type.MARKET, action, instrument, quantity, on_close=onClose)

    def createLimitOrder(self, action, instrument, limitPrice, quantity):        # noqa: N803
        return self._order(Type.LIMIT, action, instrument, quantity, limitPrice)

    def createStopOrder(self, action, instrument, stopPrice, quantity):      # noqa: N803
        return self._order(Type.STOP, action, instrument, quantity, None, stopPrice)

    def createStopLimitOrder(self, action, instrument, stopPrice, limitPrice, quantity):     # noqa: N803
        return self._order(Type.STOP_LIMIT, action, instrument, quantity, limitPrice, stopPrice)

    def submitOrder(self, order):
        if not order.isInitial():
            raise Exception("The order was already processed")
        order.state, order.submitted = State.SUBMITTED, self._feed.getCurrentDateTime()
        self._orders[order.id] = order
        self._event.emit(self, OrderEvent(order, OrderEvent.Type.SUBMITTED))

    placeOrder = submitOrder

    def cancelOrder(self, order):
        if order.id not in self._orders:
            raise Exception("The order is not active anymore")
        if order.isFilled():
            raise Exception("Can't cancel order that has already been filled")
        self._end(order, "User requested cancellation")

    def _end(self, order, why):
        self._orders.pop(order.id, None)
        order.state = State.CANCELED
        self._event.emit(self, OrderEvent(order, OrderEvent.Type.CANCELED, why))

    def _reach(self, order, bar):
        o, h, l, c = bar.getOpen(), bar.getHigh(), bar.getLow(), bar.getClose()
        if order.kind == Type.MARKET:
            return c if order.on_close else o
        buy = order.isBuy()
        if order.kind != Type.LIMIT and not order.hit:
            if h < order.stop if buy else l > order.stop:
                return None
            order.hit = True
            at = max(order.stop, o) if buy else min(order.stop, o)
            if order.kind == Type.STOP:
                return at
            if at <= order.limit if buy else at >= order.limit:
                return at
            return order.limit if (l <= order.limit if buy else h >= order.limit) else None
        if l <= order.limit if buy else h >= order.limit:
            return min(order.limit, o) if buy else max(order.limit, o)
        return None

    def onBars(self, at, bars, epoch):
        for order in list(self._orders.values()):
            bar = bars.getBar(order.instrument)
            if bar is None or order.id not in self._orders:
                continue
            if order.state == State.SUBMITTED:
                order.state, order.accepted = State.ACCEPTED, at
                self._event.emit(self, OrderEvent(order, OrderEvent.Type.ACCEPTED))
                if not order.isActive():
                    continue
            if not order.gtc and order.accepted.date() < at.date():
                self._end(order, "Order expired")
                continue
            price = self._reach(order, bar)
            if price is not None:
                sign = 1 if order.isBuy() else -1
                fee = float(self._commission.calculate(order, price, order.quantity) or 0.0)
                cash = self._cash - sign * price * order.quantity - fee
                if cash >= 0 or self._debt or cash >= self._cash:
                    self._cash = cash
                    left = round(self._shares.get(order.instrument, 0) + sign * order.quantity, 10)
                    if left:
                        self._shares[order.instrument] = left
                    else:
                        self._shares.pop(order.instrument, None)
                    self._orders.pop(order.id, None)
                    order.state, order.fill = State.FILLED, Fill(price, order.quantity, fee, at)
                    self.fills.append((order.instrument, epoch, sign * order.quantity, price, fee))
                    self._event.emit(self, OrderEvent(order, OrderEvent.Type.FILLED, order.fill))
                    continue
                self.short_of_cash += 1
            if not order.gtc and self._feed.getFrequency() >= DAY:
                self._end(order, "Session closed")


class IntegerTraits:
    def roundQuantity(self, quantity):
        return int(quantity)

    def getPrecision(self):
        return 0


# ---- strategy -------------------------------------------------------------------------------------------------------
class Position:
    """an entry order and what closes it"""

    def __init__(self, strategy, order, gtc, *more):
        self._s, self._entry, self._exit, self._shares, self._gtc = strategy, order, None, 0, gtc
        self._fills, self._at = [], None
        order.setGoodTillCanceled(gtc)
        strategy.getBroker().submitOrder(order)
        strategy._orders[order.id] = self

    def getStrategy(self):
        return self._s

    def getInstrument(self):
        return self._entry.instrument

    def getShares(self):
        return self._shares

    def getQuantity(self):
        return abs(self._shares)

    def getEntryOrder(self):
        return self._entry

    def getExitOrder(self):
        return self._exit

    def entryActive(self):
        return self._entry.isActive()

    def entryFilled(self):
        return self._entry.isFilled()

    def exitActive(self):
        return self._exit is not None and self._exit.isActive()

    def exitFilled(self):
        return self._exit is not None and self._exit.isFilled()

    def isOpen(self):
        return self._entry.isActive() or self._shares != 0

    def getLastPrice(self):
        return self._s.getLastPrice(self.getInstrument())

    def getPnL(self, includeCommissions=True):       # noqa: N803
        cash = sum(-q * p - (fee if includeCommissions else 0) for q, p, fee in self._fills)
        return cash + self._shares * (self.getLastPrice() or 0.0) if self._shares else cash

    getNetProfit = getUnrealizedNetProfit = getPnL

    def getReturn(self, includeCommissions=True):        # noqa: N803
        spent = self._entry.fill.getPrice() * self._entry.quantity if self._entry.fill else 0
        return self.getPnL(includeCommissions) / spent if spent else 0

    getUnrealizedReturn = getReturn

    def getAge(self):
        last = self._exit.fill.getDateTime() if self.exitFilled() else self._s.getCurrentDateTime()
        return last - self._at if self._at else dt.timedelta()

    def cancelEntry(self):
        if self.entryActive():
            self._s.getBroker().cancelOrder(self._entry)

    def cancelExit(self):
        if self.exitActive():
            self._s.getBroker().cancelOrder(self._exit)

    def _close(self, make, gtc):
        if self.entryActive():
            self.cancelEntry()
        if not self._shares:
            return
        if self.exitActive():
            raise Exception("Exit order is active and it should be canceled first")
        action = Action.SELL if self._shares > 0 else Action.BUY_TO_COVER
        self._exit = make(action, self.getInstrument(), abs(self._shares))
        self._exit.setGoodTillCanceled(self._gtc if gtc is None else gtc)
        self._s._orders[self._exit.id] = self
        self._s.getBroker().submitOrder(self._exit)

    def exitMarket(self, goodTillCanceled=None):        # noqa: N803
        self._close(self._s.getBroker().createMarketOrder, goodTillCanceled)

    def exitLimit(self, limitPrice, goodTillCanceled=None):      # noqa: N803
        self._close(lambda a, i, q: self._s.getBroker().createLimitOrder(a, i, limitPrice, q), goodTillCanceled)

    def exitStop(self, stopPrice, goodTillCanceled=None):        # noqa: N803
        self._close(lambda a, i, q: self._s.getBroker().createStopOrder(a, i, stopPrice, q), goodTillCanceled)

    def exitStopLimit(self, stopPrice, limitPrice, goodTillCanceled=None):       # noqa: N803
        self._close(lambda a, i, q: self._s.getBroker().createStopLimitOrder(a, i, stopPrice, limitPrice, q), goodTillCanceled)

    def exit(self, limitPrice=None, stopPrice=None, goodTillCanceled=None):      # noqa: N803 - before 0.16
        if limitPrice is None and stopPrice is None:
            self.exitMarket(goodTillCanceled)
        elif stopPrice is None:
            self.exitLimit(limitPrice, goodTillCanceled)
        elif limitPrice is None:
            self.exitStop(stopPrice, goodTillCanceled)
        else:
            self.exitStopLimit(stopPrice, limitPrice, goodTillCanceled)

    def _update(self, order):
        """an order of this position was filled or cancelled"""
        if order.isFilled():
            sign = 1 if order.isBuy() else -1
            self._shares = round(self._shares + sign * order.quantity, 10)
            self._fills.append((sign * order.quantity, order.fill.getPrice(), order.fill.getCommission()))
            if order is self._entry:
                self._at = order.fill.getDateTime()
                self._s.onEnterOk(self)
            else:
                self._s.onExitOk(self)
        elif order is self._entry:
            self._s.onEnterCanceled(self)
        else:
            self._s.onExitCanceled(self)


def _enter(kind, buy):
    action = Action.BUY if buy else Action.SELL_SHORT

    def market(self, instrument, quantity, goodTillCanceled=False, allOrNone=False):     # noqa: N803
        return Position(self, self.getBroker().createMarketOrder(action, instrument, quantity), goodTillCanceled)

    def limit(self, instrument, limitPrice, quantity, goodTillCanceled=False, allOrNone=False):      # noqa: N803
        return Position(self, self.getBroker().createLimitOrder(action, instrument, limitPrice, quantity), goodTillCanceled)

    def stop(self, instrument, stopPrice, quantity, goodTillCanceled=False, allOrNone=False):        # noqa: N803
        return Position(self, self.getBroker().createStopOrder(action, instrument, stopPrice, quantity), goodTillCanceled)

    def both(self, instrument, stopPrice, limitPrice, quantity, goodTillCanceled=False, allOrNone=False):        # noqa: N803
        return Position(self, self.getBroker().createStopLimitOrder(action, instrument, stopPrice, limitPrice, quantity), goodTillCanceled)
    return {"market": market, "limit": limit, "stop": stop, "both": both}[kind]


class BacktestingStrategy:
    def __init__(self, barFeed=None, cash_or_brk=1000000, *more, **named):      # noqa: N803
        cash = named.get("cash", cash_or_brk)
        self._feed = barFeed
        self._broker = cash if isinstance(cash, Broker) else Broker(cash or 1000000, barFeed)
        if self._broker._feed is None:
            self._broker._feed = barFeed
        self._orders, self._analyzers, self._going, self._processed, self._resampled = {}, [], False, Event(), []
        self._broker.getOrderUpdatedEvent().subscribe(self._changed)
        self.first_cash = self._broker.getCash()

    enterLong, enterShort = _enter("market", True), _enter("market", False)
    enterLongLimit, enterShortLimit = _enter("limit", True), _enter("limit", False)
    enterLongStop, enterShortStop = _enter("stop", True), _enter("stop", False)
    enterLongStopLimit, enterShortStopLimit = _enter("both", True), _enter("both", False)

    def _changed(self, broker, event):
        order = event.getOrder()
        self.onOrderUpdated(order)
        position = self._orders.get(order.id)
        if position is not None and not order.isActive():
            del self._orders[order.id]
            position._update(order)

    def _send(self, make, quantity, gtc):
        if not quantity:
            return None
        order = make(Action.BUY if quantity > 0 else Action.SELL, abs(quantity))
        order.setGoodTillCanceled(gtc)
        self._broker.submitOrder(order)
        return order

    def marketOrder(self, instrument, quantity, onClose=False, goodTillCanceled=False, allOrNone=False):        # noqa: N803
        return self._send(lambda a, q: self._broker.createMarketOrder(a, instrument, q, onClose), quantity, goodTillCanceled)

    order = marketOrder

    def limitOrder(self, instrument, limitPrice, quantity, goodTillCanceled=False, allOrNone=False):     # noqa: N803
        return self._send(lambda a, q: self._broker.createLimitOrder(a, instrument, limitPrice, q), quantity, goodTillCanceled)

    def stopOrder(self, instrument, stopPrice, quantity, goodTillCanceled=False, allOrNone=False):       # noqa: N803
        return self._send(lambda a, q: self._broker.createStopOrder(a, instrument, stopPrice, q), quantity, goodTillCanceled)

    def stopLimitOrder(self, instrument, stopPrice, limitPrice, quantity, goodTillCanceled=False, allOrNone=False):      # noqa: N803
        return self._send(lambda a, q: self._broker.createStopLimitOrder(a, instrument, stopPrice, limitPrice, q), quantity, goodTillCanceled)

    def exitPosition(self, position, limitPrice=None, stopPrice=None, goodTillCanceled=None):        # noqa: N803 - before 0.16
        position.exit(limitPrice, stopPrice, goodTillCanceled)

    def getBroker(self):
        return self._broker

    def getFeed(self):
        return self._feed

    def getCurrentDateTime(self):
        return self._feed.getCurrentDateTime()

    def getLastPrice(self, instrument):
        bar = self._feed.getLastBar(instrument)
        return bar.getPrice() if bar else None

    def getResult(self):
        return self._broker.getEquity()

    def getActivePositions(self):
        return {p for p in self._orders.values()}

    def getUseAdjustedValues(self):
        return True

    def getBarsProcessedEvent(self):
        return self._processed

    def attachAnalyzer(self, analyzer):
        self._analyzers.append(analyzer)

    def attachAnalyzerEx(self, analyzer, name=None):
        self._analyzers.append(analyzer)

    def getNamedAnalyzer(self, name):
        return Quiet(name)

    def getLogger(self):
        return self

    def info(self, message, *more):
        print(self._feed.getCurrentDateTime(), message)

    debug = warning = error = critical = info

    def _nothing(self, *a, **k):
        pass

    setUseAdjustedValues = setDebugMode = setBroker = onStart = onIdle = onOrderUpdated = _nothing
    onEnterStart = onEnterOk = onEnterCanceled = onExitOk = onExitCanceled = onFinish = onExitOnClose = _nothing

    def onBars(self, bars):
        raise NotImplementedError()

    def resampleBarFeed(self, frequency, callback):
        self._resampled.append([frequency, callback, None, {}])

    def _resample(self, epoch, bars, flush=False):
        for r in self._resampled:
            slot = None if flush else epoch // r[0]
            if r[2] is not None and slot != r[2] and r[3]:
                made, r[3] = r[3], {}
                r[1](next(iter(made.values())).getDateTime(), Bars(made))
            r[2] = slot
            for name, b in [] if flush else bars.items():
                a = r[3].get(name)
                r[3][name] = Bar(b.getDateTime(), b.getOpen(), b.getHigh(), b.getLow(), b.getClose(), b.getVolume(), None, r[0]) if a is None else Bar(
                    a.getDateTime(), a.getOpen(), max(a.getHigh(), b.getHigh()), min(a.getLow(), b.getLow()), b.getClose(), a.getVolume() + b.getVolume(), None, r[0])

    def stop(self):
        self._going = False

    def run(self):
        if len(RUNS) >= MAX_RUNS[0]:        # a search over parameters: its first runs say enough
            return
        RUNS.append(self)
        self._going, self.stamps, self.values, self.worst, bars, n = True, [], [], [], None, 0
        self.onStart()
        for bars in self._feed._steps():
            at, epoch = bars.getDateTime(), self._feed._epoch[bars.getDateTime()]
            self._broker.onBars(at, bars, epoch)
            self.onBars(bars)
            self._resample(epoch, bars)
            self._processed.emit(self, bars)
            self.stamps.append(epoch)
            self.values.append(self._broker.getEquity())
            low = self._broker._cash
            for i, q in self._broker._shares.items():
                b = self._feed.getLastBar(i)
                low += q * (b.getLow() if q > 0 else b.getHigh())
            self.worst.append(low)
            n += 1
            if not self._going or not n % 50 and STOP_AT[0]():
                break
        if bars is not None:
            self._resample(0, None, True)
            self.onFinish(bars)
        self.finished = True


class Analyzer:
    """an analyzer of a run that is judged elsewhere: its figures are zero"""

    def __init__(self, *args, **named):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in ("getReturns", "getCumulativeReturns"):
            series = DataSeries()
            series.append(0.0)
            return lambda *a, **k: series
        if name.startswith("getAll") or name.endswith(("Returns", "ForAllTrades")) or name in ("getProfits", "getLosses"):
            return lambda *a, **k: np.array([0.0])
        return lambda *a, **k: dt.timedelta() if "Duration" in name else 0


class Optimizer:
    """an optimizer's run: the strategy once, with the first parameters"""

    @staticmethod
    def run(strategyClass, barFeed, strategyParameters, *more, **named):      # noqa: N803
        first = next(iter(strategyParameters), ())
        strategyClass(barFeed, *(first if isinstance(first, (tuple, list)) else (first,))).run()
        return Quiet("results")

    serve = run


class _Technical(types.ModuleType):
    pass


NAMES = dict(datetime_aligned=lambda *a, **k: datetime_aligned(*a, **k), BacktestingStrategy=BacktestingStrategy, BaseStrategy=BacktestingStrategy, Strategy=BacktestingStrategy, LiveStrategy=BacktestingStrategy, Position=Position, LongPosition=Position,
             ShortPosition=Position, Order=Order, OrderEvent=OrderEvent, Broker=Broker, BacktestingBroker=Broker, PaperTradingBroker=Broker, NoCommission=NoCommission, FixedPerTrade=FixedPerTrade,
             TradePercentage=TradePercentage, DefaultStrategy=DefaultStrategy, IntegerTraits=IntegerTraits, InstrumentTraits=IntegerTraits, Frequency=Frequency, Bar=Bar, BasicBar=Bar, Bars=Bars,
             Feed=Feed, BarFeed=Feed, BaseBarFeed=Feed, GenericBarFeed=Feed, build_feed=build_feed, SequenceDataSeries=DataSeries, DataSeries=DataSeries, BarDataSeries=BarDataSeries,
             DEFAULT_MAX_LEN=1024, EventWindow=EventWindow, EventBasedFilter=EventBasedFilter, SMA=SMA, EMA=EMA, WMA=WMA, VWAP=VWAP, StdDev=StdDev, ZScore=ZScore, High=High, Low=Low,
             RateOfChange=RateOfChange, Ratio=Ratio, CumulativeReturn=CumulativeReturn, RSI=RSI, rsi=rsi, ATR=ATR, MACD=MACD, BollingerBands=BollingerBands, StochasticOscillator=StochasticOscillator,
             LeastSquaresRegression=LeastSquaresRegression, Slope=Slope, SMAEventWindow=SMAEventWindow, EMAEventWindow=EMAEventWindow, RSIEventWindow=RSIEventWindow, cross_above=cross_above,
             cross_below=cross_below, Event=Event, indicator=_TaLib(), Returns=Analyzer, SharpeRatio=Analyzer, DrawDown=Analyzer, Trades=Analyzer, SortinoRatio=Analyzer,
             StrategyAnalyzer=Analyzer, LiveTradeFeed=Feed, RowParser=Quiet("RowParser"), StrategyPlotter=lambda *a, **k: Quiet("plot"), run=Optimizer.run, serve=Optimizer.run)
PATHS = """pyalgotrade pyalgotrade.strategy pyalgotrade.strategy.position pyalgotrade.broker pyalgotrade.broker.backtesting pyalgotrade.broker.fillstrategy pyalgotrade.bar pyalgotrade.barfeed
 pyalgotrade.barfeed.yahoofeed pyalgotrade.barfeed.csvfeed pyalgotrade.barfeed.quandlfeed pyalgotrade.barfeed.googlefeed pyalgotrade.barfeed.ninjatraderfeed pyalgotrade.barfeed.membf
 pyalgotrade.barfeed.sqlitefeed pyalgotrade.barfeed.resampled pyalgotrade.feed pyalgotrade.feed.csvfeed pyalgotrade.tools pyalgotrade.tools.yahoofinance pyalgotrade.tools.quandl
 pyalgotrade.tools.googlefinance pyalgotrade.tools.resample pyalgotrade.technical pyalgotrade.technical.ma pyalgotrade.technical.rsi pyalgotrade.technical.macd pyalgotrade.technical.bollinger
 pyalgotrade.technical.cross pyalgotrade.technical.vwap pyalgotrade.technical.stats pyalgotrade.technical.highlow pyalgotrade.technical.roc pyalgotrade.technical.ratio pyalgotrade.technical.cumret
 pyalgotrade.technical.atr pyalgotrade.technical.stoch pyalgotrade.technical.linreg pyalgotrade.talibext pyalgotrade.dataseries pyalgotrade.dataseries.bards pyalgotrade.dataseries.aligned
 pyalgotrade.stratanalyzer pyalgotrade.stratanalyzer.returns pyalgotrade.stratanalyzer.sharpe pyalgotrade.stratanalyzer.drawdown pyalgotrade.stratanalyzer.trades pyalgotrade.stratanalyzer.sortino
 pyalgotrade.plotter pyalgotrade.optimizer pyalgotrade.optimizer.local pyalgotrade.optimizer.server pyalgotrade.optimizer.worker pyalgotrade.utils pyalgotrade.utils.stats pyalgotrade.utils.dt
 pyalgotrade.observer pyalgotrade.logger pyalgotrade.marketsession pyalgotrade.cn pyalgotrade.cn.csvfeed pyalgotrade.cn.bar pyalgotrade.const pyalgotrade.bitstamp pyalgotrade.bitstamp.broker
 pyalgotrade.bitstamp.barfeed pyalgotrade.bitcoincharts pyalgotrade.bitcoincharts.barfeed pyalgotrade.barfeed.common pyalgotrade.barfeed.dbfeed pyalgotrade.barfeed.tusharefeed
 pyalgotrade.barfeed.pandasfeed pyalgotrade.technical.hurst pyalgotrade.technical.linebreak pyalgotrade.technical.stochastic pyalgotrade.talibext.indicator_ pyalgotrade.resamplebase
 pyalgotrade.dispatcher pyalgotrade.warninghelpers pyalgotrade.utils.collections pyalgotrade.utils.csvutils pyalgotrade.tools.googlefinance_""".split()


def datetime_aligned(ds1, ds2, maxLen=None):        # noqa: N803
    """two series with the values both have at the same moment"""
    out = DataSeries(), DataSeries()

    def new(series, at, value):
        if len(ds1) and len(ds2) and ds1.getDateTimes()[-1] == ds2.getDateTimes()[-1]:
            for a, b in zip(out, (ds1, ds2)):
                a.appendWithDateTime(b.getDateTimes()[-1], b[-1])
    ds1.getNewValueEvent().subscribe(new)
    if ds2 is not ds1:
        ds2.getNewValueEvent().subscribe(new)
    return out


NOT_THERE = {"pyalgotrade.utils.stats", "pyalgotrade.utils.dt", "pyalgotrade.logger", "pyalgotrade.marketsession", "pyalgotrade.utils", "pyalgotrade.const"}


def _statistics(m):
    m.mean = lambda v: float(np.mean(v)) if len(v) else None
    m.stddev = lambda v, ddof=1: float(np.std(v, ddof=ddof)) if len(v) else None
    m.zscore = lambda v, ddof=0: None if not len(v) or not np.std(v, ddof=ddof) else (np.asarray(v) - np.mean(v)) / np.std(v, ddof=ddof)


def _dates(m):
    m.as_utc = m.unlocalize = m.localize = lambda at, *zone: at
    m.datetime_is_naive = lambda at: at.tzinfo is None
    m.timestamp_to_datetime = lambda t, localized=True: dt.datetime(1970, 1, 1) + dt.timedelta(seconds=t)
    m.datetime_to_timestamp = lambda at: (at.replace(tzinfo=None) - dt.datetime(1970, 1, 1)).total_seconds()


def modules() -> dict:
    out = {}
    for name in PATHS:
        m = out[name] = module(name)
        m.__path__ = []
        parent, _, last = name.rpartition(".")
        if name not in NOT_THERE:
            vars(m).update(NAMES)
            m.__all__ = list(NAMES)
    for name in PATHS:
        parent, _, last = name.rpartition(".")
        if parent:
            setattr(out[parent], last, out[name])
    _statistics(out["pyalgotrade.utils.stats"])
    _dates(out["pyalgotrade.utils.dt"])
    ma = out["pyalgotrade.technical.rsi"]
    ma.rsi = rsi
    out["pyalgotrade.broker"].Order = Order
    return out
