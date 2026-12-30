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
"""JoinQuant's names on china.py: what a strategy finds without an import (order, run_daily, attribute_history, g, log ...), jqdata, kuanke,
jqlib.technical_analysis and jqfactor; after JoinQuant's public documentation and the use the strategies make of it.

[FREQUENCY] A strategy runs on days or on minutes, as chosen on the site. Here on minutes when it speaks of minutes or of the hour outside of the
times it gives run_daily, else on days: handle_data once at 9:30.
[TODAY] history, attribute_history and get_bars(include_now=False) end with yesterday on days; get_price up to today gives today's bar so far.
[QUERY] get_fundamentals answers code, market value, shares and turnover (china.py [COMPANY-FIGURES]; in units of 100 million, a fifth of the
dollars, so that the smallest of these companies has the size of a small one there). A figure compared as greater than 0 is assumed, any
other stops the run.
[SUBPORTFOLIOS] There is one account; every sub-portfolio shows it."""
from __future__ import annotations

import collections
import datetime as dt
import enum
import re
import sys
import types
import zlib

import numpy as np
import pandas as pd

from quantrolean_shims import china
from quantrolean_shims.china import CLOSE, DAY, HIGH, LOW, OPEN, VOLUME, NoFigures
from quantrolean_shims.exchange import session
from quantrolean_shims.old_zipline import Panel

FIELDS = ("open", "close", "high", "low", "volume", "money")
COLUMNS = {"open": OPEN, "high": HIGH, "low": LOW, "close": CLOSE, "volume": VOLUME, "price": CLOSE, "total_turnover": -1, "vol": VOLUME}
RUN = [None]
HUNDRED_MILLIONS = 5e8


class Bag:
    """g: whatever the strategy puts there"""

    def __getstate__(self):
        return dict(self.__dict__)


class Log:
    def _line(self, *args, **kwargs):
        print(RUN[0].board.now if RUN[0] else "", *args)
    debug = info = warn = warning = error = critical = exception = _line

    def set_level(self, *args, **kwargs):
        """every line is kept"""

    def __call__(self, *args, **kwargs):
        self._line(*args)


class OrderStatus(enum.Enum):
    open, filled, canceled, rejected, held = 0, 1, 2, 3, 4

    def __str__(self):
        return self.name


STATES = {"new": OrderStatus.open, "held": OrderStatus.open, "filled": OrderStatus.held, "canceled": OrderStatus.canceled, "rejected": OrderStatus.rejected}


class Style:
    limit_price = None

    def __init__(self, price=None, *args, **kwargs):
        self.limit_price = price


class MarketOrderStyle(Style):
    """the price it may not pass is the platform's protection against the auction, no limit"""

    def __init__(self, *args, **kwargs):
        super().__init__(None)


class LimitOrderStyle(Style):
    pass


class OrderView:
    """an order as the strategy gets it"""

    def __init__(self, order):
        self._o = order

    order_id = property(lambda s: s._o.number)
    entrust_id = order_id
    security = property(lambda s: s._o.code.text)
    symbol = sid = security
    status = property(lambda s: STATES[s._o.status])
    amount = property(lambda s: abs(s._o.amount))
    filled = filled_amount = property(lambda s: s._o.filled)
    price = property(lambda s: s._o.price or s._o.limit or 0.0)
    avg_cost = price
    limit = property(lambda s: s._o.limit)
    is_buy = property(lambda s: s._o.buys)
    side = property(lambda s: s._o.side)
    action = property(lambda s: "open" if s._o.amount > 0 else "close")
    add_time = created = property(lambda s: s._o.at)
    finish_time = add_time
    commission = property(lambda s: s._o.fee)
    pindex = 0

    @property
    def style(self):
        return LimitOrderStyle(self._o.limit) if self._o.limit else MarketOrderStyle()

    def __repr__(self):
        return f"UserOrder({self.security} {'buy' if self.is_buy else 'sell'} {self.amount} {self.status})"


class PositionView:
    def __init__(self, board, code, side="long"):
        self._b, self._c, self.side, self._side = board, code, side, side

    def _p(self):
        return self._b.held(self._c, self._side)

    security = property(lambda s: s._c.text)
    sid = security
    price = property(lambda s: s._b.price(s._c))
    last_sale_price = last_price = price
    total_amount = property(lambda s: s._whole(s._p().total) if s._p() else 0)
    amount = total_amount
    closeable_amount = property(lambda s: s._whole(s._p().free) if s._p() else 0)
    sellable_amount = enable_amount = closeable_amount
    today_amount = property(lambda s: s._whole(s._p().today) if s._p() else 0)
    locked_amount = 0
    avg_cost = property(lambda s: s._p().cost if s._p() else 0.0)
    acc_avg_cost = hold_cost = cost_basis = avg_cost
    value = property(lambda s: s.price * s.total_amount * s._c.units if s._p() else 0.0)
    market_value = value
    init_time = property(lambda s: s._p().began if s._p() else None)
    transact_time = property(lambda s: s._p().last if s._p() else None)
    margin = property(lambda s: s.value * s._b.margin if s._c.kind == "future" else 0.0)
    pindex = 0

    @staticmethod
    def _whole(x):
        return int(x + 1e-6)

    def __repr__(self):
        return f"UserPosition({self.security} {self.total_amount} at {self.avg_cost:.3f})"


class Positions(dict):
    """the positions of this moment; a code without one has an empty position"""

    def __init__(self, board, side):
        super().__init__({p.code.text: PositionView(board, p.code, side) for p in board.positions.values() if p.side == side})
        self._b, self._side = board, side

    def __missing__(self, text):
        return PositionView(self._b, self._b.find(text), self._side)


class Portfolio:
    def __init__(self, board):
        self._b, self.type, self.pindex = board, "stock", 0

    total_value = property(lambda s: s._b.total)
    portfolio_value = net_value_total = total_value
    available_cash = property(lambda s: s._b.available)
    cash = transferable_cash = available_margin = available_cash
    locked_cash = property(lambda s: s._b.cash - s._b.available if s._b.pending else 0.0)
    margin = property(lambda s: s._b.locked)
    starting_cash = property(lambda s: s._b.first_cash)
    inout_cash = capital_base = starting_cash
    positions_value = property(lambda s: s._b.total - s._b.cash)
    capital_used = property(lambda s: s._b.first_cash - s._b.cash)
    returns = property(lambda s: s._b.total / s._b.first_cash - 1)
    pnl = property(lambda s: s._b.total - s._b.first_cash)
    unit_net_value = net_value = property(lambda s: s._b.total / s._b.first_cash)
    positions = long_positions = property(lambda s: Positions(s._b, "long"))
    short_positions = property(lambda s: Positions(s._b, "short"))
    total_liability = locked_amount = 0.0

    def is_dangerous(self, *args):
        return False


class Context:
    def __init__(self, run):
        b = self._run_board = run.board
        self.portfolio, self.universe = Portfolio(b), []
        self.subportfolios = self.portfolio.subportfolios = [Portfolio(b) for _ in range(5)]
        self.run_params = types.SimpleNamespace(start_date=b.dates[b.lead], end_date=b.dates[b.last - 1], type="full_backtest", frequency=run.frequency)

    current_dt = property(lambda s: s._run_board.now)
    previous_date = property(lambda s: s._run_board.dates[max(s._run_board.s - 1, 0)])


class SecurityData:
    """data[code]: the last bar of the run's unit"""

    def __init__(self, run, code):
        self._r, self._c = run, code

    def _bar(self):
        b = self._r.board
        if self._r.frequency == "minute" and b.k > 0:
            return b.minutes(self._c, 1)[1][-1]
        return b.days(self._c, b.s - 1, b.s)[1][-1] if b.s > self._c.paper.first else np.full(5, np.nan)

    security = property(lambda s: s._c.text)
    open = property(lambda s: float(s._bar()[OPEN]))
    high = property(lambda s: float(s._bar()[HIGH]))
    low = property(lambda s: float(s._bar()[LOW]))
    close = property(lambda s: float(s._bar()[CLOSE]))
    volume = property(lambda s: float(s._bar()[VOLUME]))
    price = avg = property(lambda s: float(s._bar()[[HIGH, LOW, CLOSE]].mean()))
    money = property(lambda s: s.price * s.volume)
    paused = property(lambda s: not s._r.board.listed(s._c))
    is_st, factor = False, 1.0
    pre_close = property(lambda s: before(s._r.board, s._c))
    high_limit = property(lambda s: float(limits(np.full(1, s.pre_close), s._now())[0][0]))
    low_limit = property(lambda s: float(limits(np.full(1, s.pre_close), s._now())[1][0]))

    def _now(self):
        px = self._r.board.price(self._c)
        return np.array([[px] * 5])

    returns = property(lambda s: s._last(2)[-1] / s._last(2)[0] - 1)

    def _last(self, days, field="close"):
        return attribute_history(self._c.text, int(days), "1d", (field,), df=False)[field]

    def isnan(self):
        return bool(np.isnan(self.close))

    def mavg(self, days, field="close"):
        return float(np.mean(self._last(days, field)))

    def vwap(self, days):
        h = attribute_history(self._c.text, int(days), "1d", ("money", "volume"), df=False)
        return float(h["money"].sum() / max(h["volume"].sum(), 1.0))

    def stddev(self, days):
        return float(np.std(self._last(days), ddof=1))


class CurrentData(SecurityData):
    """get_current_data()[code]"""
    last_price = property(lambda s: s._r.board.price(s._c))
    day_open = property(lambda s: s._r.board.price(s._c, None, 0) if s._r.board.k >= 0 else float("nan"))
    name = property(lambda s: name_of(s._c))
    industry_code = property(lambda s: industry_of(s._c))


class Lazy(dict):
    def __init__(self, run, kind):
        super().__init__()
        self._r, self._kind = run, kind

    def __missing__(self, text):
        self[text] = got = self._kind(self._r, self._r.board.find(text))
        return got


def before(b, c) -> float:
    return float(c.paper.day[max(b.s - 1, 0), CLOSE]) / c.scale


def name_of(c) -> str:
    return c.market.lower()        # small letters: strategies look for the ST of a company in trouble


def industry_of(c) -> str:
    return "ABCDEFGHIJKL"[zlib.crc32(c.market.encode()) % 12] + "10"


# prices
def day_of(x):
    """a day or moment the strategy names"""
    if x is None:
        return None
    if isinstance(x, (int, np.integer)):
        x = str(x)
    t = pd.Timestamp(x)
    return t.tz_localize(None) if t.tzinfo else t


def unit_of(text) -> tuple:
    text = str(text).strip()
    m = re.match(r"(\d*)\s*([a-zA-Z]+)", text)
    n, word = int(m[1] or 1), m[2]
    if word == "M" or word.lower().startswith("mon"):
        return n, "M"
    low = word.lower()
    if low[0] == "m":
        return n, "m"
    if low[0] == "h":
        return n * 60, "m"
    if low[0] == "s":
        return max(n // 60, 1), "m"
    return n, "w" if low[0] == "w" else "d"


def limits(prev, rows) -> tuple:
    """[LIMIT-DAYS] the day's highest and lowest price allowed, 10 % from the close before; a day that went further counts as one that reached it"""
    top, floor = np.round(prev * 1.1, 2), np.round(prev * 0.9, 2)
    c, h, w = rows[:, CLOSE], rows[:, HIGH], rows[:, LOW]
    return np.where(c >= top, c, np.where(h > top, h, top)), np.where(c <= floor, c, np.where(w < floor, w, floor))


def columns(rows, prev, names) -> list:
    """the named fields of bars (n, 5); prev: the closes before each"""
    out = []
    for f in names:
        if f in ("open", "high", "low", "close", "volume", "price", "vol"):
            out.append(rows[:, COLUMNS[f]])
        elif f in ("avg", "vwap"):
            out.append(rows[:, [HIGH, LOW, CLOSE]].mean(1))
        elif f in ("money", "amount", "total_turnover", "turnover"):
            out.append(rows[:, [HIGH, LOW, CLOSE]].mean(1) * rows[:, VOLUME])
        elif f in ("pre_close", "preClose", "prev_close"):
            out.append(prev)
        elif f in ("high_limit", "limit_up", "highLimit"):
            out.append(limits(prev, rows)[0])
        elif f in ("low_limit", "limit_down", "lowLimit"):
            out.append(limits(prev, rows)[1])
        elif f in ("paused", "suspended", "is_st", "suspendFlag"):
            out.append(np.zeros(len(rows)))
        elif f == "factor":
            out.append(np.ones(len(rows)))
        elif f in ("open_interest", "position"):
            out.append(rows[:, VOLUME] * 0.0)
        else:
            raise unknown(f"price field {f}")
    return out


def bars_of(code, unit, count=None, start=None, end=None, now=False) -> tuple:
    """(stamps, bars, closes before them) of one code"""
    b, (n, kind) = RUN[0].board, unit_of(unit)
    RUN[0].asked += 1
    if not RUN[0].asked % 32 and b.stop_at():
        raise china.Halt()
    c = b.find(code)
    if end is not None and end.date() < b.dates[0]:
        raise NoFigures(f"prices before {b.dates[0]}")
    if kind == "m":
        until = None
        if end is not None and end < b.now:
            s = b.at(end.date())
            until = (s + 1) * DAY if s >= 0 and b.dates[s] < end.date() else max(s, 0) * DAY + min(max(china.minute_of(end.hour, end.minute), 0), DAY)
        stop = min(max(b.k, 0), DAY) + b.s * DAY if until is None else until
        if start is not None and count is None:
            count = max((stop - max(b.at(start.date()), 0) * DAY) // n, 0)
        at, rows = b.minutes(c, int(count or 1) + 1, n, now, until)
        prev = np.concatenate([[rows[0, OPEN]], rows[:-1, CLOSE]]) if len(rows) else np.empty(0)
        take = slice(-int(count), None) if count else slice(0, 0)
        stamps = b.moments(at[take])
        keep = slice(None) if start is None else stamps >= np.datetime64(start)
        return stamps[keep], rows[take][keep], prev[take][keep]
    last = b.s + 1 if end is None else b.at(end.date()) + 1
    now = now and last > b.s
    whole = n if kind == "d" else n * (5 if kind == "w" else 21)
    if start is not None and count is None:
        first = b.at(start.date() - dt.timedelta(1)) + 1
    else:
        first = min(last, b.s + (1 if now or b.k >= DAY else 0)) - int(count or 1) * whole - (whole if whole > 1 else 0)
        b.lacking, first = max(b.lacking, -first), max(first, 0)
    at, rows = b.days(c, max(first - 1, 0), last, now)
    prev = np.concatenate([[rows[0, OPEN]], rows[:-1, CLOSE]]) if len(rows) else np.empty(0)
    keep = at >= first
    at, rows, prev = at[keep], rows[keep], prev[keep]
    if whole > 1 and len(at):       # weeks, months, groups of days
        if kind == "d":
            group = (np.arange(len(at)) - len(at)) // n
        else:
            group = np.array([b.dates[i].isocalendar()[0] * 60 + b.dates[i].isocalendar()[1] if kind == "w" else b.dates[i].year * 12 + b.dates[i].month for i in at])
        cut = np.flatnonzero(np.r_[True, group[1:] != group[:-1]])
        ends = np.r_[cut[1:], len(at)]
        rows = np.array([[rows[i, OPEN], rows[i:j, HIGH].max(), rows[i:j, LOW].min(), rows[j - 1, CLOSE], rows[i:j, VOLUME].sum()] for i, j in zip(cut, ends)])
        prev, at = prev[cut], at[ends - 1]
        if count:
            rows, prev, at = rows[-int(count):], prev[-int(count):], at[-int(count):]
    return b.stamps[at], rows, prev


def listed_codes(x) -> list:
    if x is None:
        return list(RUN[0].context.universe)
    if isinstance(x, str):
        return [x]
    return [str(c) for c in x]


def aligned(codes, unit, fields, **how) -> dict:
    """{field: table of stamps x codes}"""
    parts = {c: bars_of(c, unit, **how) for c in codes}
    index = np.unique(np.concatenate([p[0] for p in parts.values()])) if parts else np.empty(0, "datetime64[ns]")
    out = {f: np.full((len(index), len(codes)), np.nan) for f in fields}
    for j, c in enumerate(codes):
        stamps, rows, prev = parts[c]
        at = np.searchsorted(index, stamps)
        for f, v in zip(fields, columns(rows, prev, fields)):
            out[f][at, j] = v
    return {f: pd.DataFrame(v, index=pd.DatetimeIndex(index), columns=list(codes)) for f, v in out.items()}


def history(count, unit="1d", field="avg", security_list=None, df=True, skip_paused=False, fq="pre", *args, **kwargs):
    codes = listed_codes(security_list)
    t = aligned(codes, unit, [field], count=int(count))[field]
    return t if df else {c: t[c].to_numpy() for c in codes}


def attribute_history(security, count, unit="1d", fields=FIELDS, skip_paused=True, df=True, fq="pre", *args, **kwargs):
    fields = [fields] if isinstance(fields, str) else list(fields)
    stamps, rows, prev = bars_of(security, unit, count=int(count))
    cols = dict(zip(fields, columns(rows, prev, fields)))
    return pd.DataFrame(cols, index=pd.DatetimeIndex(stamps), columns=fields) if df else cols


def get_price(security, start_date=None, end_date=None, frequency="daily", fields=None, skip_paused=False, fq="pre", count=None, panel=True, fill_paused=True, *args, **kwargs):
    one = isinstance(security, str)
    names = [fields] if isinstance(fields, str) else list(fields) if fields is not None else list(FIELDS)
    start, end = day_of(start_date), day_of(end_date)
    if count is None and start is None:
        start = pd.Timestamp("2015-01-01")
    how = dict(count=None if count is None else int(count), start=start if count is None else None, end=end, now=True)
    if one:
        stamps, rows, prev = bars_of(security, frequency, **how)
        return pd.DataFrame(dict(zip(names, columns(rows, prev, names))), index=pd.DatetimeIndex(stamps), columns=names)
    codes = listed_codes(security)
    t = aligned(codes, frequency, names, **how)
    if panel:
        return Panel(t)
    rows = []
    for c in codes:
        part = pd.DataFrame({f: t[f][c] for f in names})
        part.insert(0, "code", c)
        part.insert(0, "time", part.index)
        rows.append(part)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["time", "code", *names])


def get_bars(security, count, unit="1d", fields=("date", "open", "high", "low", "close"), include_now=False, end_dt=None, fq_ref_date=None, df=False, *args, **kwargs):
    fields = [fields] if isinstance(fields, str) else list(fields)

    def one(c):
        end = day_of(end_dt)
        stamps, rows, prev = bars_of(c, unit, count=int(count), end=end, now=include_now)
        values = [None if f == "date" else columns(rows, prev, [f])[0] for f in fields]
        when = stamps.astype("datetime64[us]").astype(object)
        if unit_of(unit)[1] != "m":
            when = np.array([x.date() for x in when], object)
        if df:
            return pd.DataFrame({f: when if v is None else v for f, v in zip(fields, values)}, columns=fields)
        out = np.empty(len(rows), dtype=[(f, "O" if f == "date" else "f8") for f in fields])
        for f, v in zip(fields, values):
            out[f] = when if v is None else v
        return out
    if isinstance(security, str):
        return one(security)
    got = {c: one(c) for c in security}
    return pd.concat(got) if df else got


def get_current_data(security_list=None):
    return Lazy(RUN[0], CurrentData)


def get_current_tick(security, dt=None, df=False):
    b = RUN[0].board

    def one(text):
        c = b.find(text)
        px, day = b.price(c), b.today(c)
        ladder = {f"{s}{i}_{w}": px if w == "p" else 100.0 for s in "ab" for i in range(1, 6) for w in "pv"}
        return types.SimpleNamespace(code=text, datetime=b.now, current=px, open=day[OPEN], high=day[HIGH], low=day[LOW], volume=day[VOLUME], money=day[VOLUME] * px, position=0.0, **ladder)
    return one(security) if isinstance(security, str) else {c: one(c) for c in security}


def get_call_auction(security, start_date=None, end_date=None, fields=None, *args, **kwargs):
    b, rows = RUN[0].board, []
    for text in listed_codes(security):
        c = b.find(text)
        if b.listed(c):
            m = c.paper.minutes()[b.s, 0]
            rows.append({"code": text, "time": b.now.replace(hour=9, minute=25), "current": b.price(c, None, 0), "volume": float(m[VOLUME]) * c.scale, "money": float(m[VOLUME] * m[OPEN])})
    out = pd.DataFrame(rows, columns=["code", "time", "current", "volume", "money"])
    return out[[f for f in out if f in ("code", *fields)]] if fields else out


# the lists
def share_codes(names, base, place) -> list:
    b = RUN[0].board
    return [b.number_of(n, base) + "." + place for n in names]


def all_codes(names) -> list:
    """[BOARDS] a tenth of the shares on the board of technology, two tenths on that of growth, three on Shenzhen's main board, the rest on Shanghai's"""
    homes = ((688000, "XSHG"), (300000, "XSHE"), (300000, "XSHE"), (0, "XSHE"), (0, "XSHE"), (0, "XSHE"), *[(600000, "XSHG")] * 4)
    return [share_codes([n], *homes[zlib.crc32(n.encode()) % 10])[0] for n in names]


def get_index_stocks(index_symbol, date=None):
    b, digits = RUN[0].board, re.sub(r"\D", "", str(index_symbol))
    s = b.s if date is None else max(min(b.at(day_of(date).date()), b.s), 0)
    r = b.ranked(max(s, 1))
    if digits in ("000300", "000016", "000903", "399330", "000010"):
        return share_codes(r[:{"000016": 50, "000903": 100, "399330": 100, "000010": 180}.get(digits, 300)], 600000, "XSHG")
    if digits in ("000905", "000852", "000906"):
        return share_codes({"000905": r[-500:], "000852": r[-300:], "000906": r}[digits], 0, "XSHE") if digits != "000906" else share_codes(r, 600000, "XSHG")
    if digits in ("399101", "399005", "399303", "932000"):
        return share_codes(r[-400:] if digits != "399005" else r[-300:-200], 2000, "XSHE")
    if digits in ("399006", "399102", "399673"):
        return share_codes(r[::5] if digits != "399673" else r[::10], 300000, "XSHE")
    if digits == "000688":
        return share_codes(r[2::10], 688000, "XSHG")
    if digits in ("000001", "000002", "000985", "399106", "399107", "399001", "399317"):
        return share_codes(r, 600000 if digits[0] == "0" else 0, "XSHG" if digits[0] == "0" else "XSHE")
    return share_codes([n for n in r if zlib.crc32((digits + n).encode()) % 10 == 0], 600000, "XSHG")


def get_index_weights(index_id, date=None):
    codes = get_index_stocks(index_id, date)
    b = RUN[0].board
    cap = np.array([b.market_value(b.find(c)) for c in codes])
    return pd.DataFrame({"weight": cap / cap.sum() * 100, "display_name": [name_of(b.find(c)) for c in codes], "date": b.dates[b.s]}, index=codes)


def grouped(word, date=None) -> list:
    """[an industry or a concept] a tenth of the shares, by name: the bar folder knows no industries"""
    RUN[0].assume("industries and concepts are parts of the shares by name")
    r = RUN[0].board.ranked()
    return share_codes([n for n in r if zlib.crc32((str(word) + n).encode()) % 12 == 0], 600000, "XSHG")


def get_industry(security, date=None, df=False):
    b = RUN[0].board
    one = lambda c: {k: {"industry_code": industry_of(b.find(c)), "industry_name": industry_of(b.find(c))} for k in ("sw_l1", "sw_l2", "sw_l3", "zjw", "jq_l1", "jq_l2")}  # noqa: E731
    return {c: one(c) for c in listed_codes(security)}


def get_industries(name="zjw", date=None):
    codes = [x + "10" for x in "ABCDEFGHIJKL"]
    return pd.DataFrame({"name": codes, "start_date": dt.date(2005, 1, 1)}, index=codes)


def info_of(text, date=None):
    b = RUN[0].board
    c = b.find(text)
    kind = {"stock": "stock", "fund": "etf", "index": "index", "future": "futures"}[c.kind]
    return types.SimpleNamespace(code=text, display_name=name_of(c), name=c.market, type=kind, subtype=kind, parent=None, end_date=dt.date(2200, 1, 1),
                                 start_date=b.dates[c.paper.first] if c.paper.first else dt.date(2005, 1, 4), concept_list=[], symbol=text,
                                 trade_unit=b.lot(c), round_lot=b.lot(c), listed_date=dt.datetime(2005, 1, 4), contract_multiplier=c.units)


def get_all_securities(types=(), date=None):
    b, some = RUN[0].board, [types] if isinstance(types, str) else list(types) or ["stock"]
    day = b.s if date is None else max(min(b.at(day_of(date).date()), b.s), 1)
    codes = []
    if "stock" in some:
        codes += all_codes(b.ranked(max(day, 1)))
    if {"etf", "fund", "lof", "fja", "fjb", "QDII_fund", "stock_fund"} & set(some):
        codes += [n + (".XSHG" if n[0] == "5" else ".XSHE") for n in first_funds()]
    if "index" in some:
        codes += [n + (".XSHE" if n[:3] == "399" else ".XSHG") for n in china.INDEXES]
    if "futures" in some:
        codes += [get_dominant_future(p) for p in ("IF", "IC", "AU", "AG", "CU", "SC", "RB", "M")]
    rows = [info_of(c) for c in codes]
    return pd.DataFrame({k: [getattr(r, k) for r in rows] for k in ("display_name", "name", "start_date", "end_date", "type")}, index=codes)


def first_funds() -> list:
    """one fund code for each market that stands for funds"""
    out = {}
    for number, market in china.FUNDS.items():
        out.setdefault(market, number)
    return list(out.values())


def calendar_days(first: dt.date, last: dt.date) -> list:
    out = []
    while first <= last:
        if session(first):
            out.append(first)
        first += dt.timedelta(1)
    return out


def get_all_trade_days():
    return np.array(calendar_days(dt.date(2010, 1, 4), RUN[0].board.dates[-1]), object)


def get_trade_day(security, query_dt=None):
    b = RUN[0].board
    t = b.now if query_dt is None else day_of(query_dt)
    s = b.at(t.date()) if hasattr(t, "date") else b.s
    return {c: b.dates[s] for c in listed_codes(security)}


def get_trade_days(start_date=None, end_date=None, count=None):
    end = day_of(end_date).date() if end_date is not None else RUN[0].board.dates[RUN[0].board.s]
    if count is not None:
        return np.array(calendar_days(end - dt.timedelta(int(count) * 2 + 20), end)[-int(count):], object)
    return np.array(calendar_days(day_of(start_date).date(), end), object)


def get_extras(info, security_list, start_date=None, end_date=None, df=True, count=None, *args, **kwargs):
    codes = listed_codes(security_list)
    t = aligned(codes, "1d", ["close"], count=None if count is None else int(count), start=None if count is not None else day_of(start_date or "2015-01-01"), end=day_of(end_date), now=True)["close"]
    if info == "is_st":
        t = pd.DataFrame(False, index=t.index, columns=t.columns)
    return t if df else {c: t[c].to_numpy() for c in codes}


def get_dominant_future(underlying_symbol, date=None, end_date=None):
    place = "CCFX" if underlying_symbol.upper() in ("IF", "IC", "IH", "IM", "T", "TF", "TS", "TL") else "XSGE" if underlying_symbol.upper() in ("AU", "AG", "CU", "AL", "ZN", "NI", "RB", "HC", "RU", "BU", "FU") else "XDCE"
    return f"{underlying_symbol.upper()}9999.{place}"


def get_future_contracts(security, date=None):
    """the contracts traded on a day: this month and the next, and the ends of the next two quarters"""
    b = RUN[0].board
    day = b.dates[b.s] if date is None else day_of(date).date()
    third = dt.date(day.year, day.month, 15 + (4 - dt.date(day.year, day.month, 15).weekday()) % 7)
    first = day.year * 12 + day.month - 1 + (day > third)
    months = [first, first + 1] + [m for m in range(first + 2, first + 10) if m % 3 == 2][:2]
    word = re.match("[A-Za-z]+", str(security))[0].upper()
    return [f"{word}{m // 12 % 100:02d}{m % 12 + 1:02d}." + get_dominant_future(word).split(".")[1] for m in months]


def filtered(security_list, search, test):
    """financial_data_filter_...: the wizard's choice by a company figure"""
    return list(get_fundamentals(query(figure("valuation", "code")).filter(figure("valuation", "code").in_(listed_codes(security_list)), test(search)))["code"])


# [QUERY]
class Term:
    """a figure, or something reckoned from figures"""

    def __init__(self, name, take):
        self.name, self.take = name, take

    def _with(self, other, sign, act):
        o = other if isinstance(other, Term) else Term(str(other), lambda codes, v=other: v)
        return Term(f"{self.name}{sign}{o.name}", lambda codes: act(self.take(codes), o.take(codes)))
    __add__ = __radd__ = lambda s, o: s._with(o, "+", np.add)
    __mul__ = __rmul__ = lambda s, o: s._with(o, "*", np.multiply)
    __sub__ = lambda s, o: s._with(o, "-", np.subtract)  # noqa: E731
    __truediv__ = __div__ = lambda s, o: s._with(o, "/", np.divide)
    __rtruediv__ = lambda s, o: Term(str(o), lambda codes: o)._with(s, "/", np.divide)  # noqa: E731
    __rsub__ = lambda s, o: Term(str(o), lambda codes: o)._with(s, "-", np.subtract)  # noqa: E731
    __neg__ = lambda s: s * -1  # noqa: E731

    def _test(self, other, sign, act):
        if isinstance(other, (int, float)) and (sign in (">", ">=", "!=") and other <= 0 or sign == "!=") and self._unknown():
            RUN[0].assume(f"{self.name} {sign} {other}")
            return Term("true", lambda codes: np.ones(len(codes), bool))
        return self._with(other, sign, act)
    __gt__ = lambda s, o: s._test(o, ">", np.greater)  # noqa: E731
    __ge__ = lambda s, o: s._test(o, ">=", np.greater_equal)  # noqa: E731
    __lt__ = lambda s, o: s._with(o, "<", np.less)  # noqa: E731
    __le__ = lambda s, o: s._with(o, "<=", np.less_equal)  # noqa: E731

    def __eq__(self, o):
        return self.in_([o]) if self.name == "code" and isinstance(o, str) else self._with(o, "==", np.equal)
    __ne__ = lambda s, o: s._test(o, "!=", np.not_equal)  # noqa: E731
    __and__ = lambda s, o: s._with(o, "&", np.logical_and)  # noqa: E731
    __or__ = lambda s, o: s._with(o, "|", np.logical_or)  # noqa: E731
    __invert__ = lambda s: Term("~" + s.name, lambda codes: ~s.take(codes))  # noqa: E731
    __hash__ = object.__hash__

    def _unknown(self) -> bool:
        count = RUN[0].unknown
        try:
            self.take([])
        except NoFigures:
            RUN[0].unknown = count
            return True
        return False

    def in_(self, some):
        keep = set(map(str, some))
        t = Term(self.name + " in", lambda codes: np.array([str(x) in keep for x in self.take(codes)], bool))
        if self.name == "code":
            t.codes = [str(x) for x in some]
        return t

    def notin_(self, some):
        keep = set(map(str, some))
        return Term(self.name + " not in", lambda codes: np.array([str(x) not in keep for x in self.take(codes)], bool))

    def between(self, a, b):
        return (self >= a) & (self <= b)

    def desc(self):
        return self, False

    def asc(self):
        return self, True

    def label(self, name):
        return Term(name, self.take)

    def like(self, pattern):
        rx = re.compile(re.escape(str(pattern)).replace("%", ".*") + "$")
        return Term(self.name + " like", lambda codes: np.array([bool(rx.match(str(x))) for x in self.take(codes)], bool))


def figure(table, name):
    """[COMPANY-FIGURES]"""
    def of(codes, what):
        b = RUN[0].board
        at = RUN[0].figures_at
        cap = np.array([b.market_value(b.find(c), at) for c in codes], float)
        if what == "cap":
            return cap / HUNDRED_MILLIONS
        px = np.array([b.price(b.find(c), at, -1) for c in codes], float)
        if what == "shares":
            return cap / px / 1e4
        rows = np.array([b.find(c).paper.day[max(at - 1, 0)] for c in codes], float).reshape(-1, 5)
        return rows[:, CLOSE] * rows[:, VOLUME] / np.where(cap > 0, cap, np.nan) * 100
    known = {"market_cap": "cap", "circulating_market_cap": "cap", "circulating_cap": "shares", "capitalization": "shares", "turnover_ratio": "turnover"}
    if name in ("code", "stockcode", "order_book_id"):
        return Term("code", lambda codes: np.array(codes, object))
    if name in ("day", "date", "statDate", "pubDate", "end_date"):
        return Term(name, lambda codes: np.array([RUN[0].board.dates[max(RUN[0].figures_at - 1, 0)]] * len(codes), object))
    if name in known:
        return Term(name, lambda codes: of(codes, known[name]))

    def none(codes):
        raise unknown(f"company figure {table}.{name}")
    return Term(name, none)


class Table:
    def __init__(self, name):
        self._name = name

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return figure(self._name, name)


WHOLE = ("code", "market_cap", "circulating_market_cap", "capitalization", "circulating_cap", "turnover_ratio")


class Query:
    def __init__(self, *what):
        self.what = [figure(*w.split(".")) if isinstance(w, str) and w.count(".") == 1 else w for w in what]
        self.tests, self.keys, self.most = [], [], None

    def filter(self, *tests):
        self.tests += tests
        return self
    filter_by = where = filter

    def order_by(self, *keys):
        self.keys += [k if isinstance(k, tuple) else (k, True) for k in keys]
        return self

    def limit(self, n):
        self.most = int(n)
        return self

    def offset(self, n):
        return self

    def group_by(self, *args):
        return self

    def answer(self) -> pd.DataFrame:
        run = RUN[0]
        given = [t.codes for t in self.tests if hasattr(t, "codes")]
        codes = [c for c in dict.fromkeys(given[0]) if run.board.find(c).kind == "stock" and run.board.listed(run.board.find(c), max(run.figures_at, 0))] if given else all_codes(run.board.ranked(max(run.figures_at, 1)))
        keep = np.ones(len(codes), bool)
        for t in self.tests:
            if isinstance(t, Term):
                keep &= np.broadcast_to(np.nan_to_num(np.asarray(t.take(codes)).astype(float)) > 0, keep.shape)
        codes = [c for c, k in zip(codes, keep) if k]
        for key, up in reversed(self.keys):
            v = np.asarray(key.take(codes))
            at = np.argsort(v.astype(str) if v.dtype.kind in "OU" else v.astype(float), kind="stable")
            codes = [codes[i] for i in (at if up else at[::-1])]
        codes = codes[: self.most]
        cols = {}
        for w in self.what:
            for t in [figure(w._name, n) for n in WHOLE] if isinstance(w, Table) else [w]:
                v = t.take(codes)
                cols.setdefault(t.name if t.name not in cols else t.name + "_1", v if np.ndim(v) else [v] * len(codes))
        return Answer(cols) if any(isinstance(w, Table) for w in self.what) else pd.DataFrame(cols)


class Answer(pd.DataFrame):
    """whole tables were asked for: a column that is not there is a company figure"""
    _constructor = property(lambda s: Answer)

    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except KeyError:
            lost = [k for k in ([key] if isinstance(key, str) else key if isinstance(key, (list, tuple)) else []) if isinstance(k, str) and k not in self.columns]
            if lost:
                raise unknown(f"company figure {lost[0]}") from None
            raise


def query(*what):
    return Query(*what)


def get_fundamentals(query_object, date=None, statDate=None, *args, **kwargs):
    run = RUN[0]
    run.figures_at = run.board.s if date is None else max(min(run.board.at(day_of(date).date()) + 1, run.board.s), 1)
    return query_object.answer()


def get_valuation(security_list, start_date=None, end_date=None, fields=None, count=None):
    b, rows = RUN[0].board, []
    last = b.s if end_date is None else min(b.at(day_of(end_date).date()) + 1, b.s)
    first = last - int(count or 1) if start_date is None else max(b.at(day_of(start_date).date()), 1)
    names = [f for f in ([fields] if isinstance(fields, str) else fields or WHOLE[1:]) if f not in ("code", "day")]
    codes = listed_codes(security_list)
    for s in range(max(first, 1), last):
        RUN[0].figures_at = s + 1
        rows.append(pd.DataFrame({"code": codes, "day": b.dates[s], **{f: figure("valuation", f).take(codes) for f in names}}))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["code", "day", *names])


def unknown(name) -> NoFigures:
    run = RUN[0]
    run.unknown, run.last_unknown = run.unknown + 1, name
    return NoFigures(name)


def no_figures(name):
    def ask(*args, **kwargs):
        raise unknown(name)
    ask.__name__ = name
    return ask


class NoTable:
    """finance, macro, opt ...: tables of figures the bar folder does not hold"""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "run_query":
            return no_figures(self._name + ".run_query")
        return Table(self._name + "." + name)


# orders
def limit_of(style):
    return getattr(style, "limit_price", None) if style is not None and not isinstance(style, (int, float)) else style


def sent(code, amount, style=None, side="long"):
    run = RUN[0]
    o = run.board.send(code, amount, side, limit_of(style))
    return OrderView(o) if o is not None else None


def order(security, amount, style=None, side="long", pindex=0, close_today=False, **kwargs):
    return sent(RUN[0].board.find(security), amount, style, side)


def _has(code, side):
    p = RUN[0].board.held(code, side)
    return p.total if p else 0.0


def order_target(security, amount, style=None, side="long", pindex=0, close_today=False, **kwargs):
    c = RUN[0].board.find(security)
    return sent(c, amount - _has(c, side), style, side)


def _price(code, style=None):
    px = limit_of(style) or RUN[0].board.price(code)
    return px * (code.units * RUN[0].board.margin if code.kind == "future" else 1.0)


def order_value(security, value, style=None, side="long", pindex=0, close_today=False, **kwargs):
    c = RUN[0].board.find(security)
    px = _price(c, style)
    return sent(c, value / px, style, side) if px > 0 else None


def order_target_value(security, value, style=None, side="long", pindex=0, close_today=False, **kwargs):
    c = RUN[0].board.find(security)
    px = _price(c, style)
    if not px > 0:
        return None
    return sent(c, value / px - _has(c, side) if value > 0 else -_has(c, side), style, side)


def order_percent(security, percent, style=None, **kwargs):
    return order_value(security, percent * RUN[0].board.total, style)


def order_target_percent(security, percent, style=None, **kwargs):
    return order_target_value(security, percent * RUN[0].board.total, style)


def get_open_orders(*args, **kwargs):
    return {o.number: OrderView(o) for o in RUN[0].board.pending}


def get_orders(order_id=None, security=None, status=None, *args, **kwargs):
    b = RUN[0].board
    some = [o for o in b.orders if o.at.date() == b.now.date() and (order_id is None or o.number == order_id) and (security is None or o.code.text == security) and (status is None or STATES[o.status] == status)]
    return {o.number: OrderView(o) for o in some}


def get_trades(order_id=None, *args, **kwargs):
    b = RUN[0].board
    return {o.number: types.SimpleNamespace(time=o.at, security=o.code.text, amount=o.filled, price=o.price, trade_id=o.number, order_id=o.number) for o in b.orders
            if o.filled and o.at.date() == b.now.date() and (order_id is None or o.number == order_id)}


def cancel_order(o):
    number = getattr(o, "order_id", o)
    found = next((x for x in RUN[0].board.pending if x.number == number), None)
    return OrderView(found) if found is not None and RUN[0].board.cancel(found) else None


# settings
def set_order_cost(cost, type="stock", ref=None):
    kind = {"stock": "stock", "fund": "fund", "etf": "fund", "mmf": "fund", "index_futures": "future", "futures": "future"}.get(type)
    if kind:
        RUN[0].board.fees[kind] = (float(cost.open_commission), float(cost.close_commission), float(cost.close_tax), float(cost.min_commission))


def OrderCost(open_tax=0, close_tax=0, open_commission=0, close_commission=0, close_today_commission=0, min_commission=0, **kwargs):  # noqa: N802
    return types.SimpleNamespace(open_tax=open_tax, close_tax=close_tax, open_commission=open_commission, close_commission=close_commission, min_commission=min_commission)


def PerTrade(buy_cost=0.0003, sell_cost=0.0013, min_cost=5):  # noqa: N802
    return types.SimpleNamespace(open_commission=buy_cost, close_commission=sell_cost, close_tax=0.0, min_commission=min_cost)


def set_commission(cost=None, *args, **kwargs):
    if hasattr(cost, "open_commission"):
        set_order_cost(cost)
        set_order_cost(cost, "fund")


def set_option(name, value=None, *args, **kwargs):
    RUN[0].options[name] = value
    if name == "futures_margin_rate":
        RUN[0].board.margin = float(value)


def nothing(*args, **kwargs):
    return None


def set_universe(codes, *args, **kwargs):
    RUN[0].context.universe = listed_codes(codes)


def set_benchmark(code, *args, **kwargs):
    RUN[0].benchmark = code


def set_subportfolios(some, *args, **kwargs):
    """[SUBPORTFOLIOS]"""
    RUN[0].context.subportfolios = [Portfolio(RUN[0].board) for _ in some]


def record(*args, **kwargs):
    RUN[0].records += 1


def normalize_code(code):
    one = lambda t: re.sub(r"\D", "", str(t)).zfill(6) + (".XSHG" if re.sub(r"\D", "", str(t)).zfill(6)[0] in "569" else ".XSHE")  # noqa: E731
    return one(code) if isinstance(code, (str, int)) else [one(c) for c in code]


def write_file(path, content, append=False):
    with open(path, ("a" if append else "w") + ("b" if isinstance(content, bytes) else "")) as f:
        f.write(content)
    return len(content)


def read_file(path):
    with open(path, "rb") as f:
        return f.read()


# the plan
Task = collections.namedtuple("Task", "call kind day time")


def run_daily(func, time="9:30", reference_security=None, *args, **kwargs):
    RUN[0].tasks.append(Task(func, "day", None, time))


def run_weekly(func, weekday=1, time="9:30", reference_security=None, force=False, *args, **kwargs):
    RUN[0].tasks.append(Task(func, "week", weekday, time))


def run_monthly(func, monthday=1, time="9:30", reference_security=None, force=False, *args, **kwargs):
    RUN[0].tasks.append(Task(func, "month", monthday, time))


def run_quarterly(func, monthday=1, time="9:30", reference_security=None, force=False, *args, **kwargs):
    """as run_monthly, counted in the quarter [MEANT]"""
    RUN[0].assume("run_quarterly: the n-th session of the quarter")
    RUN[0].tasks.append(Task(func, "quarter", monthday, time))


def unschedule_all():
    RUN[0].tasks.clear()


def minutes_of(time) -> list:
    """the (hour, minute)s of a day a task runs at"""
    run, low = RUN[0], str(time).strip().lower()
    if low in ("every_bar", "every_minute"):
        return [china.clock_of(k, k >= china.MORNING) for k in range(DAY)] if run.frequency == "minute" else [(9, 30)]
    if low.startswith("before"):
        return [(9, 0)]
    if low.startswith("after"):
        return [(15, 30)]
    m = re.match(r"(open|close)?\s*([+-]\s*\d+)?\s*(m|h|$)", low)
    if low.startswith(("open", "close")):
        k = (0 if m[1] == "open" else DAY) + int((m[2] or "0").replace(" ", "")) * (60 if m[3] == "h" else 1)
        return [china.clock_of(k, k >= china.MORNING)]
    h = re.match(r"(\d{1,2}):(\d{1,2})", low)
    if not h:
        raise ValueError(f"run_daily at {time!r}")
    return [(int(h[1]), int(h[2]))]


class Run:
    """one strategy on the board"""

    def __init__(self, board, text: str):
        RUN[0] = self
        self.asked = self.unknown = 0
        self.board, self.tasks, self.options, self.records, self.benchmark, self.assumed, self.figures_at = board, [], {}, 0, None, {}, board.s
        told = re.sub(r"run_(?:daily|weekly|monthly|quarterly)\s*\([^\n]*", "", text)
        minutes = re.search(r"current_dt\s*\.\s*(?:hour|minute|time\b|strftime\([^)]*%[HMX])|every_minute|['\"]\d{1,2}:\d\d(?::\d\d)?['\"]", told) and re.search(r"def\s+handle_data\b|every_bar", text)
        self.frequency = "minute" if minutes else "day"     # [FREQUENCY]
        self.context, self.g = Context(self), Bag()

    def assume(self, what: str) -> None:
        self.assumed[what] = self.assumed.get(what, 0) + 1

    def in_vain(self) -> None:
        """[ASKS-IN-VAIN] it goes on after each refusal and never trades"""
        if self.unknown >= 10 and self.board.s >= self.board.lead + 40 and not self.board.orders:
            raise NoFigures(self.last_unknown)

    def today(self, own) -> list:
        """[(hour, minute, place in the order, call)] of the board's session"""
        b, plan = self.board, []
        s = b.s
        data = Lazy(self, SecurityData)
        if own.get("before_trading_start"):
            plan.append((9, 0, -1, lambda: given(own["before_trading_start"], self.context, data)))
        for i, t in enumerate(self.tasks):
            if t.kind != "day":
                front, back = b.place[t.kind][s]
                if int(t.day) not in (front, back):
                    continue
            plan += [(h, m, i, lambda f=t.call: given(f, self.context, data, loose=1)) for h, m in minutes_of(t.time)]
        if own.get("handle_data"):
            plan += [(h, m, 10 ** 6, lambda: given(own["handle_data"], self.context, Lazy(self, SecurityData))) for h, m in minutes_of("every_bar")]
        if own.get("after_trading_end"):
            plan.append((15, 30, 10 ** 6 + 1, lambda: given(own["after_trading_end"], self.context, data)))
        return sorted(plan, key=lambda x: x[:3])

    def go(self, own: dict) -> None:
        """every session from the lead on; an error of the strategy ends the run, as on the site"""
        b = self.board
        b.move(b.lead, 9, 0)
        for name in ("initialize", "after_code_changed", "process_initialize"):
            if own.get(name):
                given(own[name], self.context)
        for s in range(b.lead, b.last):
            b.move(s, 9, 0)
            for h, m, _, call in self.today(own):
                b.move(s, h, m)
                call()
            b.move(s, 15, 0)
            b.end_of_day()
            self.in_vain()
        if own.get("on_strategy_end"):
            given(own["on_strategy_end"], self.context)


def given(call, *args, loose=None):
    """a function of the strategy with as many arguments as it takes; one that takes any gets loose of them, and with loose
    an argument that has a value of its own keeps it: check(context, index="000300.XSHG") on the plan is not asked with the data for its index"""
    code = getattr(getattr(call, "__func__", call), "__code__", None)
    if code is not None and code.co_flags & 4:
        args = args[:loose]
    elif code is not None:
        takes = max(code.co_argcount - (1 if hasattr(call, "__self__") else 0), 0)
        own = len(getattr(getattr(call, "__func__", call), "__defaults__", None) or ())
        args = args[: takes if loose is None else min(takes, max(takes - own, loose))]
    return call(*args)


NUMPY = ("array arange zeros ones linspace nan inf mean std median var log log10 log2 exp sign diff where concatenate argsort argmax argmin dot corrcoef polyfit polyval cumsum cumprod isnan isfinite isinf floor ceil sqrt "
         "nanmean nanstd nanmax nanmin nansum percentile vstack hstack column_stack append unique prod maximum minimum full zeros_like ones_like transpose reshape random matrix").split()
NOT_HERE = ("get_money_flow get_billboard_list get_locked_shares get_margincash_stocks get_marginsec_stocks get_mtss get_factor_values get_history_fundamentals get_fundamentals_continuously get_ticks "
            "get_concept neutralize get_all_factors get_factor_kanban_values get_index_style_exposure get_barra get_fund_info get_financial_info get_all_alpha_101 marginsec_open marginsec_close margincash_open margincash_close").split()
NAMES = {n: v for n, v in list(globals().items()) if n in (
    "history attribute_history get_price get_bars get_current_data get_current_tick get_call_auction get_index_stocks get_index_weights get_industry get_industries get_all_securities get_all_trade_days get_trade_days get_trade_day "
    "get_extras get_dominant_future get_future_contracts query get_fundamentals get_valuation order order_target order_value order_target_value order_percent order_target_percent get_open_orders get_orders get_trades cancel_order set_order_cost "
    "OrderCost PerTrade set_commission set_option set_universe set_benchmark set_subportfolios record normalize_code write_file read_file run_daily run_weekly run_monthly run_quarterly unschedule_all OrderStatus MarketOrderStyle LimitOrderStyle").split()}
NAMES.update({n: no_figures(n) for n in NOT_HERE}, financial_data_filter_dayu=lambda some, search, value: filtered(some, search, lambda f: f > value),
             financial_data_filter_xiaoyu=lambda some, search, value: filtered(some, search, lambda f: f < value), financial_data_filter_qujian=lambda some, search, value: filtered(some, search, lambda f: f.between(*value)), get_security_info=info_of, get_industry_stocks=grouped, get_concept_stocks=grouped, get_concepts=lambda: pd.DataFrame({"name": ["-"]}, index=["GN001"]), set_slippage=nothing,
             FixedSlippage=nothing, PriceRelatedSlippage=nothing, StepRelatedSlippage=nothing, send_message=nothing, enable_profile=nothing, disable_cache=nothing, StopMarketOrderStyle=MarketOrderStyle, transfer_cash=nothing, subscribe=nothing, unsubscribe=nothing, unsubscribe_all=nothing, set_redeem_latency=nothing,
             SubPortfolioConfig=lambda cash=0, type="stock": types.SimpleNamespace(cash=cash, type=type), log=Log(), UserOrder=OrderView, set_data_provider=nothing,
             **{t: Table(t) for t in ("valuation", "balance", "income", "cash_flow", "indicator", "bank_indicator", "security_indicator", "insurance_indicator")}, **{t: NoTable(t) for t in ("finance", "macro", "jy", "opt", "gta", "sup", "bond")})


def install(text: str, board) -> Run:
    """the run, its names in builtins and as modules"""
    import builtins
    from importlib.machinery import PathFinder

    from quantrolean_shims import china_studies, mytt, wizard_names
    run = Run(board, text)
    names = dict(NAMES, g=run.g, context=run.context)
    math = __import__("math")
    get_loc = pd.DatetimeIndex.get_loc     # a date is a label of a row of days, as in the pandas of the platform

    def by_date(self, key, *args, **kwargs):
        return get_loc(self, pd.Timestamp(key) if type(key) is dt.date else key, *args, **kwargs)
    pd.DatetimeIndex.get_loc = by_date
    extra = {n: getattr(np, n) for n in NUMPY if n not in names}      # the platform hands a strategy numpy's names too
    extra.update(np=np, pd=pd, datetime=dt, math=math, timedelta=dt.timedelta, isnan=math.isnan, sqrt=math.sqrt, talib=__import__("talib"))
    for n, v in {**extra, **names}.items():
        if not hasattr(builtins, n):
            setattr(builtins, n, v)
    whole = builtins.sum    # the platform's own sum is numpy's: of a table it is one number per column

    def add(x, *start):
        return x.sum() if isinstance(x, pd.DataFrame) and not start else whole(x, *start)
    builtins.sum = add

    def module(name, **some):
        m = types.ModuleType(name)
        m.__dict__.update(some)
        m.__path__ = []
        sys.modules[name] = m
        return m
    public = {k: v for k, v in names.items() if k != "context"}
    jq = module("jqdata", **public, **extra)
    jq.jqdata = jq
    module("jqdata.apis", **public)
    jq.apis = sys.modules["jqdata.apis"]
    module("jqdatasdk", **public, auth=nothing, logout=nothing, get_query_count=lambda *a: {"total": 10 ** 6, "spare": 10 ** 6}, is_auth=lambda: True)
    for n in ("kuanke", "kuanke.wizard", "kuanke.user_space_api", "kuanke.user_space_utils"):
        module(n, **{**extra, **wizard_names.NAMES, **public})
    studies = {k: v for k, v in vars(china_studies).items() if getattr(v, "study", False)}
    if PathFinder.find_spec("MyTT") is None:       # a copy beside the strategy goes first
        module("MyTT", **mytt.NAMES)
    module("jqlib")
    module("jqlib.technical_analysis", **studies)
    module("jqlib.alpha101")
    module("jqlib.optimizer", **wizard_names.OPTIMIZER)
    module("jqfactor", **china_studies.CLEANERS, **{n: v for n, v in public.items() if n in ("get_factor_values", "neutralize", "get_all_factors")}, Factor=china_studies.Factor, calc_factors=china_studies.calc_factors)
    return run
