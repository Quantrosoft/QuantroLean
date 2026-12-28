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
"""The names of SuperMind (mindgo_api: init, before_trading, handle_bar, run_daily, history, order_target_percent ...) on china.py. What it shares with
RiceQuant and JoinQuant is ricequant_names.py's and joinquant_names.py's.

[OPEN-OF-THE-DAY] handle_bar of a day is called at the open: history of days ends with yesterday, a bar knows the open and the limits of the day and
yesterday's volume, orders are filled at the open. A strategy that looks at the time of day is called every minute.
[TURNOVER-RATE] a day's turnover in percent of the market value estimated from the turnover of the 63 sessions before it, as [COMPANY-FIGURES] has it.
[EVENTS] on_order and on_trade are called after the function that sent the order."""
from __future__ import annotations

import datetime as dt
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims import china
from quantrolean_shims import joinquant_names as jq
from quantrolean_shims import ricequant_names as rq
from quantrolean_shims.china import CLOSE, DAY, HIGH, LOW, MORNING, VOLUME
from quantrolean_shims.old_zipline import Panel

ORDER_STATUS = rq.words("NEW", "OPEN", "PARTIALLY_FILLED", "FILLED", "CANCELLED", "REJECTED")
STATES = {"new": "NEW", "held": "OPEN", "filled": "FILLED", "canceled": "CANCELLED", "rejected": "REJECTED"}
FIELDS = {"turnover": "money", "prev_close": "pre_close", "avg_price": "avg", "is_paused": "paused", "is_open": "open"}


def own(code: str) -> str:
    return code.replace(".XSHG", ".SH").replace(".XSHE", ".SZ")


def many(codes) -> list:
    return [codes] if isinstance(codes, str) else [str(c) for c in codes]


def values_of(c, stamps, rows, prev, fields) -> list:
    out, b = [], jq.RUN[0].board
    for f in fields:
        if f in ("quote_rate", "pct_change"):
            out.append((rows[:, CLOSE] / prev - 1) * 100)
        elif f == "amp_rate":
            out.append((rows[:, HIGH] - rows[:, LOW]) / prev * 100)
        elif f == "turnover_rate":      # [TURNOVER-RATE]
            at = np.searchsorted(b.stamps, stamps.astype("datetime64[D]").astype(b.stamps.dtype))
            cap = b.market_values(c, np.minimum(at, len(b.stamps) - 1))
            out.append(rows[:, CLOSE] * rows[:, VOLUME] / np.where(cap > 0, cap, np.nan) * 100)
        else:
            out.append(jq.columns(rows, prev, [FIELDS.get(f, f)])[0])
    return out


def tables(codes, fields, step, count=None, start=None, end=None, panel=False, now=False):
    b, some = jq.RUN[0].board, many(codes)
    names = [fields] if isinstance(fields, str) else list(fields or ("open", "high", "low", "close", "volume", "turnover"))
    out, indexes = {}, {}
    for code in some:
        c = b.find(code)
        stamps, rows, prev = jq.bars_of(c, step, count=None if count is None else int(count), start=start, end=end, now=now)
        key = (len(stamps), stamps[0], stamps[-1]) if len(stamps) else ()     # the shares of one list have the same days
        if key not in indexes:
            indexes[key] = pd.DatetimeIndex(stamps)
        columns = values_of(c, stamps, rows, prev, names)
        plain = len(stamps) and all(getattr(x, "dtype", None) == float for x in columns)
        out[code] = pd.DataFrame(np.column_stack(columns), index=indexes[key], columns=names) if plain else pd.DataFrame(dict(zip(names, columns)), index=indexes[key], columns=names)
    if isinstance(codes, str):
        return out[codes]
    return Panel({f: pd.DataFrame({c: t[f] for c, t in out.items()}) for f in names}) if panel else out


def history(symbol_list, fields=None, bar_count=1, fre_step="1d", skip_paused=False, fq=None, df=True, is_panel=False, *args, **kwargs):
    """[OPEN-OF-THE-DAY]"""
    if isinstance(symbol_list, (list, tuple)) and fields is not None and not isinstance(fields, (str, list, tuple)):
        raise TypeError("history(symbol_list, fields, bar_count, fre_step)")
    return tables(symbol_list, fields, fre_step, count=bar_count, panel=is_panel, now=jq.unit_of(fre_step)[1] == "m")


def get_price(security_list=None, start_date=None, end_date=None, fre_step="1d", fields=None, skip_paused=False, fq=None, bar_count=None, is_panel=False, *args, securities=None, **kwargs):
    b = jq.RUN[0].board
    start, end = (None if x is None else jq.day_of(x) for x in (start_date, end_date))
    today = end is None or end.date() >= b.now.date()
    return tables(security_list if security_list is not None else securities, fields, fre_step, None if start is not None and bar_count is None else bar_count or 1, start if bar_count is None else None,
                  None if today else end, is_panel, now=today and b.k > 0)


def get_candle_stick(security_list, end_date=None, fre_step="1d", fields=None, skip_paused=False, fq=None, bar_count=1, is_panel=False, *args, **kwargs):
    return get_price(security_list, None, end_date, fre_step, fields, skip_paused, fq, bar_count, is_panel)


# ---------------------------------------------------------------- what is held
class Position(rq.PositionView):
    amount = total_amount = property(lambda s: s._n("total"))
    available_amount = property(lambda s: s._n("free"))
    today_amount = property(lambda s: s._n("today"))
    cost_basis = property(lambda s: s._p().cost if s._p() else 0.0)
    symbol = property(lambda s: s._c.text)
    name = property(lambda s: s._c.market.lower())
    profit_rate = property(lambda s: s.last_price / s.cost_basis - 1 if s.cost_basis else 0.0)
    short_amount = property(lambda s: s._n("total", "short"))

    @property
    def position_days(self) -> int:
        p = self._p()
        return self._b.s - self._b.at(p.began.date()) if p else 0


class Positions(dict):
    def __init__(self, board, kinds=None):
        super().__init__({p.code.text: Position(board, p.code) for p in board.positions.values() if kinds is None or p.code.kind in kinds})
        self._b = board

    def _text(self, text):
        """a position is found under each spelling of its code"""
        if dict.__contains__(self, text):
            return text
        c = self._b.find(text)
        return next((k for k in self if self._b.find(k).market == c.market and self._b.find(k).kind == c.kind and self._b.find(k).digits == c.digits), text)

    def __contains__(self, text):
        return dict.__contains__(self, self._text(text))

    def __getitem__(self, text):
        return dict.__getitem__(self, self._text(text)) if text in self else Position(self._b, self._b.find(text))

    def get(self, text, default=None):
        return self[text] if text in self else default


class Account(rq.Account):
    positions = property(lambda s: Positions(s._b, s._kinds))
    positions_value = property(lambda s: s.market_value)
    returns = property(lambda s: s.total_returns)
    frozen_cash = property(lambda s: max(s._b.cash - s._b.available, 0.0))
    datetime = property(lambda s: s._b.now)


class Portfolio(Account):
    stock_account = property(lambda s: Account(s._b, ("stock", "fund", "index")))
    future_account = property(lambda s: Account(s._b, ("future",)))


class Context:
    def __init__(self, run):
        self._run, self.universe, self.iwencai_securities = run, [], []
        self.portfolio = Portfolio(run.board)
        self.run_info = types.SimpleNamespace(run_type="BACKTEST", start_date=run.board.dates[run.board.lead], end_date=run.board.dates[run.board.last - 1], frequency=run.frequency)

    now = current_dt = property(lambda s: s._run.board.now)
    previous_date = property(lambda s: s._run.board.dates[max(s._run.board.s - 1, 0)])


class Bar(rq.Bar):
    """bar_dict[code] [OPEN-OF-THE-DAY]"""
    symbol = property(lambda s: s._c.text)
    is_paused = property(lambda s: not s._r.board.listed(s._c))
    quote_rate = property(lambda s: (s.close / s.prev_close - 1) * 100 if s.prev_close else 0.0)
    turnover = property(lambda s: s.close * s.volume)
    avg_price = property(lambda s: s.close)

    @property
    def volume(self) -> float:
        b = self._r.board
        if b.k > 0:
            return float(self._bar()[VOLUME])
        return float(b.days(self._c, b.s - 1, b.s)[1][-1, VOLUME]) if b.s > self._c.paper.first else 0.0


# ---------------------------------------------------------------- orders
class OrderRow:
    def __init__(self, o):
        self._o = o

    order_id = id = property(lambda s: str(s._o.number))
    symbol = order_book_id = property(lambda s: s._o.code.text)
    status = property(lambda s: getattr(ORDER_STATUS, STATES.get(s._o.status, "NEW")))
    amount = volume = quantity = property(lambda s: int(s._o.amount))
    filled_amount = filled_quantity = property(lambda s: int(s._o.filled))
    unfilled_amount = property(lambda s: int(abs(s._o.amount) - s._o.filled))
    avg_price = property(lambda s: float(s._o.price or 0.0))
    limit_price = price = property(lambda s: float(s._o.limit or 0.0))
    side = property(lambda s: "BUY" if s._o.buys else "SELL")
    order_type = property(lambda s: "LIMIT" if s._o.limit else "MARKET")
    created = datetime = property(lambda s: s._o.at)
    tax = 0.0
    commission = property(lambda s: s._o.fee)
    last_quantity, last_price, exec_id = filled_amount, avg_price, order_id


def told(o):
    """the number of an order; its state is told after the function that sent it"""
    if o is None:
        return None
    o = getattr(o, "_o", o)
    jq.RUN[0].events.append(o)
    return str(o.number)


def number(price):
    return price if isinstance(price, (int, float)) and price else None


def order(symbol, amount, price=None, *args, **kwargs):
    b = jq.RUN[0].board
    return told(rq.sent(b.find(symbol), int(amount), number(price)))


def order_target(symbol, amount, price=None, *args, **kwargs):
    c = jq.RUN[0].board.find(symbol)
    more = int(amount) - jq._has(c, "long")
    return order(symbol, more, price) if more else None


def _by(name):
    def send(symbol, value, price=None, *args, **kwargs):
        return told(getattr(rq, name)(symbol, float(value), number(price)))
    send.__name__ = name
    return send


order_value, order_percent, order_target_value, order_target_percent = (_by(n) for n in ("order_value", "order_percent", "order_target_value", "order_target_percent"))


def get_order(order_id, *args, **kwargs):
    return next((OrderRow(o) for o in jq.RUN[0].board.orders if str(o.number) == str(order_id)), None)


def get_open_orders(symbol=None, *args, **kwargs):
    b = jq.RUN[0].board
    return [OrderRow(o) for o in b.orders if o.status in ("new", "held") and (symbol is None or o.code.market == b.find(symbol).market)]


def get_orders(*args, **kwargs):
    b = jq.RUN[0].board
    return [OrderRow(o) for o in b.orders if o.at.date() == b.now.date()]


def cancel_order(order_id, *args, **kwargs):
    o = getattr(order_id, "_o", None) or next((o for o in jq.RUN[0].board.orders if str(o.number) == str(order_id)), None)
    if o is not None and o.status in ("new", "held"):
        jq.RUN[0].board.cancel(o)
        jq.RUN[0].events.append(o)


def cancel_order_all(*args, **kwargs):
    for o in get_open_orders():
        cancel_order(o)


# ---------------------------------------------------------------- lists and figures
def get_datetime():
    return jq.RUN[0].board.now


def get_last_datetime():
    b = jq.RUN[0].board
    return dt.datetime.combine(b.dates[max(b.s - 1, 0)], dt.time(15, 0))


def get_all_securities(ty="stock", date=None, *args, **kwargs):
    t = jq.get_all_securities(many(ty), date)
    t.index = [own(c) for c in t.index]
    first, last = pd.to_datetime(t["start_date"]), pd.to_datetime(t["end_date"])
    return t.assign(start_date=first, end_date=last, listed_date=first, de_listed_date=last)


def get_security_info(symbol, *args, **kwargs):
    i = jq.info_of(symbol)
    first, last = pd.Timestamp(i.start_date), pd.Timestamp(i.end_date)
    return types.SimpleNamespace(symbol=symbol, display_name=i.display_name, name=i.name, start_date=first, end_date=last, listed_date=first, de_listed_date=last, type=i.type)


def get_index_stocks(symbol, date=None, *args, **kwargs):
    return [own(c) for c in jq.get_index_stocks(symbol, date)]


def get_industry_stocks(industry, date=None, *args, **kwargs):
    return [own(c) for c in jq.grouped(industry, date)]


def get_trade_days(start_date=None, end_date=None, count=None, *args, **kwargs):
    return pd.DatetimeIndex(jq.get_trade_days(start_date=start_date, end_date=end_date, count=count))


def get_iwencai(query, name=None, *args, **kwargs):
    """a question in words: only a list of an index is known"""
    b = jq.RUN[0].board
    index = next((v for k, v in {"300": "000300.SH", "500": "000905.SH", "50": "000016.SH"}.items() if re.fullmatch(rf"\D{{0,4}}{k}\D{{0,4}}", str(query))), None)
    if index is None:
        raise jq.unknown("get_iwencai: a question in words")
    some = get_index_stocks(index)
    setattr(jq.RUN[0].context, name or "iwencai_securities", some)
    return [c for c in some if b.listed(b.find(c))]


class Figures(jq.Table):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        plain = {"symbol": "code", "current_market_cap": "circulating_market_cap", "circulating_market_value": "circulating_market_cap", "turnover_rate": "turnover_ratio"}.get(name, name)
        t = jq.figure("valuation" if plain in ("code", "market_cap", "circulating_market_cap", "turnover_ratio") else self._name, plain)
        t = (t * 1e8).label(plain) if "market_cap" in plain else t
        t.column = f"{self._name}_{name}"
        return t


def get_fundamentals(query, date=None, statDate=None, *args, **kwargs):
    t = jq.get_fundamentals(query, date)
    if len(query.what) == len(t.columns):
        t.columns = [getattr(w, "column", c) for w, c in zip(query.what, t.columns)]
    for c in t.columns:
        if c.endswith("_symbol"):
            t[c] = [own(str(x)) for x in t[c]]
    return t


def _add(kind, call, day, time_rule, hours, minutes):
    word, m = str(time_rule), int(hours or 0) * 60 + int(minutes or 0)
    k = "every_bar" if word == "every_bar" else -30 if word in ("before_open", "before_trading") else DAY - max(m, 1) if word == "before_close" else DAY if word == "after_close" else min(m, DAY - 1)
    jq.RUN[0].tasks.append(jq.Task(call, kind, day, k))


def run_daily(func, time_rule="after_open", hours=0, minutes=0, reference_security=None, *args, **kwargs):
    _add("day", func, 1, time_rule, hours, minutes)


def run_weekly(func, date_rule=1, time_rule="after_open", hours=0, minutes=0, reference_security=None, *args, **kwargs):
    _add("week", func, date_rule, time_rule, hours, minutes)


def run_monthly(func, date_rule=1, time_rule="after_open", hours=0, minutes=0, reference_security=None, *args, **kwargs):
    _add("month", func, date_rule, time_rule, hours, minutes)


class Run(rq.Run):
    def __init__(self, board, text):
        super().__init__(board, text)
        clock = r"get_datetime\(\)\s*\.\s*(?:hour|minute|time\b)|(?:strftime\(\s*['\"]|['\"])%H|\.\s*(?:hour|minute)\s*[=<>!]|['\"](?:09|1[0-5]):[0-5]\d(?::\d\d)?['\"]"
        self.frequency = "minute" if re.search(clock, text) else "day"
        self.context, self.events = Context(self), []

    def call(self, function, *args):
        """[EVENTS]"""
        if function is None:
            return
        self.given(function, self.context, *args, loose=2 if args else None)
        for _ in range(20):
            if not self.events:
                break
            some, self.events = self.events, []
            for o in some:
                if self.own.get("on_order"):
                    self.given(self.own["on_order"], self.context, OrderRow(o))
                if self.own.get("on_trade") and o.filled:
                    self.given(self.own["on_trade"], self.context, OrderRow(o))

    def go(self, own):
        self.own, b = own, self.board
        b.move(b.lead, 8, 30)
        self.call(own.get("init") or own.get("initialize"))
        for s in range(b.lead, b.last):
            b.move(s, 9, 0)
            self.call(own.get("before_trading"))
            for k, call in self.plan(own):
                if k != b.k:
                    b.move(s, *(china.clock_of(k, k >= MORNING) if k >= 0 else (9, 0)))
                self.call(call, jq.Lazy(self, Bar))
            b.move(s, 15, 0)
            if own.get("after_trading"):
                b.move(s, 15, 30)
                self.call(own["after_trading"])
            b.end_of_day()
            self.in_vain()

    def plan(self, own):
        """[(minute, call)] of today"""
        b, some = self.board, []
        minutes = [0] if self.frequency == "day" else range(DAY)
        for i, t in enumerate(self.tasks):
            if t.kind == "day" or int(t.day) in b.place[t.kind][b.s]:
                some += [(k, i, t.call) for k in (minutes if t.time == "every_bar" else [t.time])]
        if own.get("open_auction"):
            some.append((0, -1, own["open_auction"]))
        if own.get("handle_bar"):
            some += [(k, 10 ** 6, own["handle_bar"]) for k in minutes]
        return [(k, call) for k, _, call in sorted(some, key=lambda x: x[:2])]


def ready(own, module):
    return own if any(k in own for k in ("init", "handle_bar", "initialize")) else None


NAMES = {n: v for n, v in list(globals().items()) if n in (
    "ORDER_STATUS history get_price get_candle_stick order order_target order_value order_percent order_target_value order_target_percent get_order get_open_orders get_orders cancel_order cancel_order_all get_datetime get_last_datetime "
    "get_all_securities get_security_info get_index_stocks get_industry_stocks get_trade_days get_iwencai get_fundamentals run_daily run_weekly run_monthly").split()}
NAMES.update(query=jq.query, get_factors=get_fundamentals, log=jq.Log(), get_tick=jq.no_figures("get_tick"), get_is_st=lambda symbols, *a, **k: {c: False for c in many(symbols)}, **{n: Figures(n) for n in (
    "valuation income balance cashflow profit growth operating debtrepay asharevalue ashareprofit profit_report factor profitability").split()},
             **{n: jq.nothing for n in ("set_benchmark set_commission set_slippage set_volume_limit set_execution set_option set_order_cost set_universe set_holding_stocks enable_open_bar subscribe unsubscribe record PerShare PerTrade PriceSlippage "
                                        "FixedSlippage PriceRelatedSlippage OrderCost set_params set_log_level reg_indicator").split()})


def install(text: str, board) -> Run:
    import builtins
    run = Run(board, text)
    board.fees.update(stock=(0.0003, 0.0003, 0.0005, 5.0), fund=(0.0003, 0.0003, 0.0, 5.0))
    names = dict(NAMES, context=run.context, g=types.SimpleNamespace())
    for n, v in {**names, "np": np, "pd": pd, "datetime": dt, "talib": __import__("talib")}.items():
        if not hasattr(builtins, n):
            setattr(builtins, n, v)
    for name in ("mindgo_api", "supermind", "supermind.api"):
        m = types.ModuleType(name)
        m.__dict__.update({k: v for k, v in names.items() if k != "context"}, __path__=[])
        sys.modules[name] = m
        if "." in name:
            setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)
    return run
