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
"""Data filters (data.addfilter(...), Data(filters=[...])): they run bar by bar as the data loads, before the run
(the protocol: backtrader._filtering). HeikinAshi, SessionFilter / SessionFilterSimple, SessionFiller, CalendarDays
and Renko behave as backtrader 1.9.78.123's, measured on the same bars, its quirks included (noted per class).
DayStepsFilter, BarReplayer_Open and DaySplitter_Close (made for cerebro.replaydata) deliver each bar once, complete
(backtrader delivers an open-only or open-high-low step first, like a replay); DataFilter / DataFiller are accepted
and change nothing (in backtrader they are data feeds over another data)."""
from __future__ import annotations

import datetime as _dt

from .._core import MetaBase, date2num
from ..dataseries import TimeFrame

_NAN = float("nan")


def _fill_bar(data, dtime, price, vol, oi):
    """a bar in the data's line order: OHLC = price, the given volume / open interest, other lines NaN"""
    vals = {"open": price, "high": price, "low": price, "close": price, "volume": vol, "openinterest": oi,
            "datetime": date2num(dtime)}
    return [vals.get(n, _NAN) for n in data.lines.getlinealiases()]


class _Filter(MetaBase):
    """a filter that changes nothing (the bar goes on)"""

    def __init__(self, data=None, *args, **kwargs):
        self.data = data

    def __call__(self, data, *args, **kwargs):
        return False


class HeikinAshi(MetaBase):
    """Heikin-Ashi candles in place of the bars: close = (o + h + l + c) / 4, open = the mean of the previous
    Heikin-Ashi open and close ((o + c) / 2 on the first bar), high / low widened to include them."""

    def __init__(self, data):
        pass

    def __call__(self, data):
        o, h, low, c = data.open[0], data.high[0], data.low[0], data.close[0]
        ha_close = (o + h + low + c) / 4.0
        if len(data) > 1:
            ha_open = (data.open[-1] + data.close[-1]) / 2.0
            data.high[0] = max(h, ha_open, ha_close)
            data.low[0] = min(low, ha_open, ha_close)
        else:
            ha_open = (o + c) / 2.0
        data.open[0] = ha_open
        data.close[0] = ha_close
        return False


def _in_session(data):
    return data.p.sessionstart <= data.datetime.time(0) <= data.p.sessionend


class SessionFilter(MetaBase):
    """Drops the bars whose time of day lies outside the data's sessionstart - sessionend (both included), on any
    time frame (daily bars at 00:00 with a later sessionstart are all dropped, as in backtrader)."""

    def __init__(self, data):
        pass

    def __call__(self, data):
        if _in_session(data):
            return False
        data.backwards()
        return True


class SessionFilterSimple(MetaBase):
    """SessionFilter as a "simple" filter (data.addfilter_simple): True = drop the bar."""

    def __init__(self, data):
        pass

    def __call__(self, data):
        return not _in_session(data)


class SessionFiller(MetaBase):
    """Fills missing bars of an intraday data inside a session, one bar per timeframe x compression, priced at the
    previous bar's close (fill_price None) with fill_vol / fill_oi.

    Measured behaviour of backtrader 1.9.78.123, kept as it is: the session of a bar is its day's sessionstart -
    sessionend; between two bars of one session every missing step is filled (also before sessionstart). A bar past
    the session of the bar before first fills that session on up to its end plus one minute (second / microsecond
    for those time frames) - those fill bars come after the new bar, or before it when it gets fill bars of its own;
    then the new bar opens its day's session and, when it lies inside it, is preceded by fills from sessionstart
    (not for the very first bar with skip_first_fill). So a day's 00:00 bar after a full previous day is followed by
    a 00:00 fill bar, and a missing 00:00 bar is filled twice. The fill price is close[-1], which on the very first
    bar reads the bar itself. Other time frames raise KeyError, as in backtrader."""
    params = (("fill_price", None), ("fill_vol", _NAN), ("fill_oi", _NAN), ("skip_first_fill", True))
    _UNITS = {TimeFrame.Minutes: _dt.timedelta(minutes=1), TimeFrame.Seconds: _dt.timedelta(seconds=1),
              TimeFrame.MicroSeconds: _dt.timedelta(microseconds=1)}

    def __init__(self, data):
        self._unit = self._UNITS[data._timeframe]
        self._step = self._unit * data._compression
        self._sessend = None
        self._prev = None
        self._seen = False

    def __call__(self, data):
        cur = data.datetime.datetime(0)
        removed = False
        if self._sessend is not None and cur > self._sessend:
            self._fill(data, self._prev, self._sessend + self._unit, stack_current=False)
            self._sessend = None
        if self._sessend is None:
            day = cur.date()
            start = _dt.datetime.combine(day, data.p.sessionstart)
            self._sessend = _dt.datetime.combine(day, data.p.sessionend)
            if start <= cur <= self._sessend and (self._seen or not self.p.skip_first_fill):
                removed = self._fill(data, start - self._step, cur)
            self._seen = True
        else:
            removed = self._fill(data, self._prev, cur)
        self._prev = cur
        return removed

    def _fill(self, data, after, before, stack_current=True):
        price = data.close[-1] if self.p.fill_price is None else self.p.fill_price
        t = after + self._step
        added = False
        while t < before:
            data._add2stack(_fill_bar(data, t, price, self.p.fill_vol, self.p.fill_oi))
            added = True
            t += self._step
        if added and stack_current:
            data._save2stack(erase=True)
            return True
        return False


class CalendarDays(MetaBase):
    """Adds a bar for each calendar day missing between two bars.

    Measured behaviour of backtrader 1.9.78.123, kept as it is: for a gap of n days it adds n bars, the days after
    the previous bar up to and including the new bar's own day, all at the new bar's time of day, so the new bar
    follows a fill bar with its own time stamp. fill_price > 0: that price; 0: the previous close; -1: the midpoint
    of the previous bar's high and low; None (the default) raises the TypeError backtrader raises."""
    params = (("fill_price", None), ("fill_vol", _NAN), ("fill_oi", _NAN))

    def __init__(self, data):
        self._last = None

    def __call__(self, data):
        cur = data.datetime.datetime(0)
        last, self._last = self._last, cur
        if last is None:
            return False
        gap = (cur.date() - last.date()).days
        if gap <= 1:
            return False
        price = self._price(data)
        for back in range(gap - 1, -1, -1):
            data._add2stack(_fill_bar(data, cur - _dt.timedelta(days=back), price, self.p.fill_vol, self.p.fill_oi))
        data._save2stack(erase=True)
        return True

    def _price(self, data):
        fp = self.p.fill_price
        if fp > 0:
            return fp
        if fp == -1:
            return (data.high[-1] + data.low[-1]) / 2.0
        return data.close[-1]


class Renko(MetaBase):
    """Renko bricks in place of the bars, at most one brick per bar; a bar without a new brick is dropped.

    Measured behaviour of backtrader 1.9.78.123, kept as it is: the start is the first bar's open (rounded to an
    integer with roundstart, then aligned: round(start / align) * align) and the first brick boundaries are
    start - size and start + size. A close (the high with hilo) at or above the upper boundary makes an up brick
    from it, one size high; a close (the low with hilo) at or below the lower boundary a down brick from it, one
    size low; the brick is then the new pair of boundaries. A brick bar has open = its start, close = its end, high =
    close and low = open (also on down bricks), volume and open interest 0. size None: int(price / autosize),
    which is 0 for prices below autosize (every bar then becomes a brick of height 0); dynamic recomputes it from
    the brick's end after each brick."""
    params = (("hilo", False), ("size", None), ("autosize", 20.0), ("dynamic", False), ("align", 1.0),
              ("roundstart", True))

    def __init__(self, data):
        self._lo = self._hi = None
        self._size = self.p.size

    def _autosize(self, price):
        return float(int(price / self.p.autosize))

    def __call__(self, data):
        if self._hi is None:
            start = data.open[0]
            if self._size is None:
                self._size = self._autosize(start)
            if self.p.roundstart:
                start = float(round(start))
            start = round(start / self.p.align) * self.p.align
            self._lo, self._hi = start - self._size, start + self._size
        up = data.high[0] if self.p.hilo else data.close[0]
        down = data.low[0] if self.p.hilo else data.close[0]
        if up >= self._hi:
            o, c = self._hi, self._hi + self._size
            self._lo, self._hi = o, c
        elif down <= self._lo:
            o, c = self._lo, self._lo - self._size
            self._lo, self._hi = c, o
        else:
            data.backwards()
            return True
        if self.p.dynamic and self.p.size is None:
            self._size = self._autosize(c)
        data.open[0], data.close[0], data.high[0], data.low[0] = o, c, c, o
        data.volume[0] = 0.0
        data.openinterest[0] = 0.0
        return False


class DayStepsFilter(_Filter):
    pass


class BarReplayer_Open(_Filter):
    pass


class DaySplitter_Close(_Filter):
    pass


class DataFilter(_Filter):
    pass


class DataFiller(_Filter):
    pass


from ..feed import AbstractDataBase  # noqa: E402,F401
from ..flt import Filter  # noqa: E402,F401
