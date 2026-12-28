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
"""The names of RiceQuant and its open engine rqalpha on china.py: init / handle_bar / before_trading / after_trading, the scheduler, the
orders, the bars and the lists. What it shares with JoinQuant is joinquant_names.py's.

[BAR-OF-THE-DAY] A run by days calls handle_bar at the day's close and fills there. Here it is called one minute before the close, with the day
as far as it has come, and its orders are filled then: the same rule at a price it could have had.
[TASKS] A task with a time runs at that minute, one without it before the day's handle_bar."""
from __future__ import annotations

import datetime as dt
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims import china
from quantrolean_shims import joinquant_names as jq
from quantrolean_shims.china import CLOSE, DAY, HIGH, LOW, MORNING, OPEN, VOLUME, NoFigures

BAR = DAY - 1       # [BAR-OF-THE-DAY]
FIELDS = ("datetime", "open", "high", "low", "close", "volume", "total_turnover")
INDEX_CODE = {"XSHG": "XSHG", "XSHE": "XSHE"}


class Word(str):
    """a member of the platform's lists of constants: its name, and with .name and .value"""
    name = value = property(lambda s: str(s))


def words(*names):
    return type("Words", (), {n: Word(n) for n in names})


SIDE = words("BUY", "SELL", "SELL_SHORT", "BUY_CLOSE")
POSITION_EFFECT = words("OPEN", "CLOSE", "CLOSE_TODAY", "EXERCISE", "MATCH")
POSITION_DIRECTION = words("LONG", "SHORT")
ORDER_TYPE = words("MARKET", "LIMIT", "ALGO")
ORDER_STATUS = words("PENDING_NEW", "ACTIVE", "FILLED", "REJECTED", "PENDING_CANCEL", "CANCELLED")
RUN_TYPE = words("BACKTEST", "PAPER_TRADING", "LIVE_TRADING")
INSTRUMENT_TYPE = words("CS", "FUTURE", "OPTION", "ETF", "LOF", "INDX", "FUND")
MATCHING_TYPE = words("CURRENT_BAR_CLOSE", "NEXT_BAR_OPEN", "VWAP")
EVENT = words("TRADE", "ORDER_CREATION_PASS", "ORDER_CREATION_REJECT", "ORDER_CANCELLATION_PASS", "ORDER_UNSOLICITED_UPDATE", "BAR", "PRE_BAR", "POST_BAR", "BEFORE_TRADING", "AFTER_TRADING", "TICK", "SETTLEMENT",
              "POST_SYSTEM_INIT", "POST_USER_INIT", "PRE_BEFORE_TRADING", "POST_BEFORE_TRADING", "POST_AFTER_TRADING", "PRE_SETTLEMENT", "POST_SETTLEMENT", "OPEN_AUCTION", "DO_PERSIST")
STATES = {"new": "ACTIVE", "held": "ACTIVE", "filled": "FILLED", "canceled": "CANCELLED", "rejected": "REJECTED"}


class MarketOrder(jq.MarketOrderStyle):
    pass


class LimitOrder(jq.Style):
    pass


class OrderView:
    def __init__(self, order):
        self._o = order

    order_id = property(lambda s: s._o.number)
    order_book_id = property(lambda s: s._o.code.text)
    datetime = trading_datetime = property(lambda s: s._o.at)
    side = property(lambda s: SIDE.BUY if s._o.buys else SIDE.SELL)
    position_effect = property(lambda s: POSITION_EFFECT.OPEN if s._o.amount > 0 else POSITION_EFFECT.CLOSE)
    quantity = property(lambda s: int(abs(s._o.amount)))
    filled_quantity = property(lambda s: int(s._o.filled))
    unfilled_quantity = property(lambda s: int(abs(s._o.amount) - s._o.filled))
    status = property(lambda s: getattr(ORDER_STATUS, STATES[s._o.status]))
    type = property(lambda s: ORDER_TYPE.LIMIT if s._o.limit else ORDER_TYPE.MARKET)
    price = property(lambda s: s._o.limit or 0.0)
    avg_price = property(lambda s: s._o.price or 0.0)
    transaction_cost = property(lambda s: s._o.fee)
    message = property(lambda s: getattr(s._o, "reason", ""))

    def is_final(self):
        return self._o.status in ("filled", "canceled", "rejected")

    def is_active(self):
        return not self.is_final()

    def is_rejected(self):
        return self._o.status == "rejected"


class Bar(jq.SecurityData):
    """bar_dict[code]"""

    def _bar(self):
        b = self._r.board
        if b.k < 0:
            return b.days(self._c, b.s - 1, b.s)[1][-1] if b.s > self._c.paper.first else np.full(5, np.nan)
        if self._r.frequency == "minute" and b.k > 0:
            return b.minutes(self._c, 1)[1][-1]
        return b.today(self._c) if b.listed(self._c) else np.full(5, np.nan)

    last = property(lambda s: float(s._bar()[CLOSE]))
    order_book_id = property(lambda s: s._c.text)
    symbol = property(lambda s: s._c.market)
    datetime = property(lambda s: s._r.board.now)
    total_turnover = property(lambda s: float(s._bar()[[HIGH, LOW, CLOSE]].mean() * s._bar()[VOLUME]))
    prev_close = prev_settlement = settlement = property(lambda s: s.pre_close)
    limit_up = property(lambda s: s.high_limit)
    limit_down = property(lambda s: s.low_limit)
    is_trading = property(lambda s: s._r.board.listed(s._c))
    suspended = property(lambda s: not s._r.board.listed(s._c))
    open_interest = 0.0
    isnan = property(lambda s: bool(np.isnan(s._bar()[CLOSE])))

    def mavg(self, intervals, frequency="1d"):
        return float(np.mean(history_bars(self._c.text, intervals, frequency, "close")))

    def vwap(self, intervals, frequency="1d"):
        h = history_bars(self._c.text, intervals, frequency, ["close", "volume"])
        return float((h["close"] * h["volume"]).sum() / max(h["volume"].sum(), 1.0))

    def __getitem__(self, name):
        return getattr(self, name)


class PositionView:
    """a position; of a future both sides"""

    def __init__(self, board, code, side=None):
        self._b, self._c, self._side = board, code, side

    def _p(self, side=None):
        return self._b.held(self._c, side or self._side or ("short" if self._b.held(self._c, "short") else "long"))

    def _n(self, what, side=None):
        p = self._p(side)
        return int(getattr(p, what) + 1e-6) if p else 0

    order_book_id = property(lambda s: s._c.text)
    direction = property(lambda s: POSITION_DIRECTION.SHORT if s._p() and s._p().side == "short" else POSITION_DIRECTION.LONG)
    quantity = property(lambda s: s._n("total"))
    total_orders = quantity
    closable = sellable = property(lambda s: s._n("free"))
    today_closable = today_quantity = property(lambda s: s._n("today"))
    old_quantity = property(lambda s: s._n("total") - s._n("today"))
    avg_price = property(lambda s: s._p().cost if s._p() else 0.0)
    average_cost = avg_open_price = avg_price
    last_price = property(lambda s: s._b.price(s._c))
    market_value = property(lambda s: s.last_price * s.quantity * s._c.units)
    equity = market_value
    value_percent = property(lambda s: s.market_value / s._b.total if s._b.total else 0.0)
    pnl = property(lambda s: (s.last_price - s.avg_price) * s.quantity * s._c.units * (-1 if s._p() and s._p().side == "short" else 1))
    holding_pnl = position_pnl = daily_pnl = pnl
    buy_quantity = property(lambda s: s._n("total", "long"))
    sell_quantity = property(lambda s: s._n("total", "short"))
    closable_buy_quantity = property(lambda s: s._n("free", "long"))
    closable_sell_quantity = property(lambda s: s._n("free", "short"))
    buy_today_quantity = property(lambda s: s._n("today", "long"))
    sell_today_quantity = property(lambda s: s._n("today", "short"))
    buy_avg_open_price = buy_avg_holding_price = property(lambda s: s._p("long").cost if s._p("long") else 0.0)
    sell_avg_open_price = sell_avg_holding_price = property(lambda s: s._p("short").cost if s._p("short") else 0.0)
    margin = property(lambda s: s.market_value * s._b.margin if s._c.kind == "future" else 0.0)
    bought_quantity = property(lambda s: s._n("total"))
    sold_quantity = 0
    transaction_cost = 0.0


class Positions(dict):
    def __init__(self, board, kinds=None):
        super().__init__({p.code.text: PositionView(board, p.code) for p in board.positions.values() if kinds is None or p.code.kind in kinds})
        self._b = board

    def __missing__(self, text):
        return PositionView(self._b, self._b.find(text))


class Account:
    def __init__(self, board, kinds=None):
        self._b, self._kinds = board, kinds

    total_value = portfolio_value = property(lambda s: s._b.total)
    cash = available_cash = property(lambda s: s._b.available)
    frozen_cash = 0.0
    positions = property(lambda s: Positions(s._b, s._kinds))
    market_value = property(lambda s: s._b.total - s._b.cash)
    margin = buy_margin = property(lambda s: s._b.locked)
    starting_cash = property(lambda s: s._b.first_cash)
    pnl = property(lambda s: s._b.total - s._b.first_cash)
    total_returns = property(lambda s: s._b.total / s._b.first_cash - 1)
    unit_net_value = static_unit_net_value = property(lambda s: s._b.total / s._b.first_cash)
    units = property(lambda s: s._b.first_cash)
    _before = property(lambda s: s._b.values[-1][1] if s._b.values else s._b.first_cash)
    daily_pnl = property(lambda s: s._b.total - s._before)
    daily_returns = property(lambda s: s._b.total / s._before - 1)
    annualized_returns = property(lambda s: (s._b.total / s._b.first_cash) ** (252 / max(len(s._b.values), 1)) - 1)
    start_date = property(lambda s: s._b.dates[s._b.lead])
    transaction_cost = property(lambda s: sum(o.fee for o in s._b.orders))
    type = "STOCK"

    @property
    def accounts(self):
        return {"STOCK": Account(self._b, ("stock", "fund", "index")), "FUTURE": Account(self._b, ("future",))}

    def get_position(self, order_book_id, direction=None):
        return PositionView(self._b, self._b.find(order_book_id), str(direction).lower() if direction else None)

    def get_positions(self):
        return list(self.positions.values())


class Context:
    def __init__(self, run):
        b = self._run_board = run.board
        self.portfolio, self.universe = Account(b), []
        self.stock_account, self.future_account = Account(b, ("stock", "fund", "index")), Account(b, ("future",))
        self.run_info = types.SimpleNamespace(start_date=b.dates[b.lead], end_date=b.dates[b.last - 1], frequency="1m" if run.frequency == "minute" else "1d", stock_starting_cash=b.first_cash, starting_cash=b.first_cash,
                                              future_starting_cash=0.0, slippage=0.0, run_id=1, run_type=RUN_TYPE.BACKTEST, matching_type=MATCHING_TYPE.CURRENT_BAR_CLOSE, benchmark="000300.XSHG", margin_multiplier=1.0)
        self.config = types.SimpleNamespace(base=self.run_info, extra=types.SimpleNamespace(), mod=types.SimpleNamespace())
        self.run_id = 1

    now = property(lambda s: s._run_board.now)
    benchmark = "000300.XSHG"


# time
class market_open:  # noqa: N801 - the platform's name
    def __init__(self, hour=0, minute=0):
        self.k = int(hour) * 60 + int(minute)


class market_close:  # noqa: N801
    def __init__(self, hour=0, minute=0):
        self.k = DAY - int(hour) * 60 - int(minute)


def physical_time(hour=0, minute=0):
    return types.SimpleNamespace(k=china.minute_of(int(hour), int(minute)))


class Scheduler:
    """[TASKS]"""

    def run_daily(self, function, time_rule=None, **kwargs):
        self._add(function, "day", None, time_rule)

    def run_weekly(self, function, weekday=None, tradingday=None, time_rule=None, **kwargs):
        self._add(function, "weekday" if weekday is not None else "week", weekday if weekday is not None else tradingday or 1, time_rule)

    def run_monthly(self, function, tradingday=None, time_rule=None, **kwargs):
        self._add(function, "month", kwargs.get("monthday", tradingday) or 1, time_rule)

    @staticmethod
    def _add(function, kind, day, time_rule):
        jq.RUN[0].tasks.append(types.SimpleNamespace(call=function, kind=kind, day=day, time=time_rule))


# prices
def history_bars(order_book_id, bar_count, frequency, fields=None, skip_suspended=True, include_now=False, *args, **kwargs):
    run = jq.RUN[0]
    b = run.board
    daily = jq.unit_of(frequency)[1] != "m"
    now = b.k > 0 and (run.frequency == "day" or bool(include_now)) if daily else bool(include_now)
    stamps, rows, prev = jq.bars_of(order_book_id, frequency, count=int(bar_count), now=now)
    one = isinstance(fields, str)
    names = [fields] if one else [f for f in (fields or FIELDS)]
    whole = stamps.astype("datetime64[s]").astype(object)
    value = {n: np.array([int(t.strftime("%Y%m%d%H%M%S")) for t in whole], "int64") if n == "datetime" else jq.columns(rows, prev, [n])[0] for n in names}
    if one:
        return np.asarray(value[fields])
    out = np.empty(len(rows), dtype=[(n, "i8" if n == "datetime" else "f8") for n in names])
    for n in names:
        out[n] = value[n]
    return out


def history(bar_count, frequency, field):
    """of the universe, a table of days x codes"""
    codes = list(jq.RUN[0].context.universe)
    return jq.aligned(codes, frequency, [field], count=int(bar_count), now=jq.RUN[0].board.k > 0 and jq.RUN[0].frequency == "day")[field]


def get_price(order_book_ids, start_date=None, end_date=None, frequency="1d", fields=None, adjust_type="pre", skip_suspended=False, expect_df=None, *args, **kwargs):
    names = [fields] if isinstance(fields, str) else list(fields) if fields is not None else ["open", "close", "high", "low", "limit_up", "limit_down", "total_turnover", "volume", "prev_close"]
    b = jq.RUN[0].board
    end = end_date if end_date is not None else b.dates[max(b.s - 1, 0)]
    if isinstance(order_book_ids, str) or len(order_book_ids) == 1 and expect_df is None:
        code = order_book_ids if isinstance(order_book_ids, str) else order_book_ids[0]
        t = jq.get_price(code, start_date or "2018-01-02", end, frequency, names)
        return t[fields] if isinstance(fields, str) else t
    p = jq.get_price(list(order_book_ids), start_date or "2018-01-02", end, frequency, names)
    if expect_df:
        t = pd.DataFrame({n: p[n].stack() for n in names}).swaplevel().sort_index()
        t.index.names = ["order_book_id", "date"]
        return t
    return p[fields] if isinstance(fields, str) else p


def current_snapshot(id_or_symbol):
    b = jq.RUN[0].board

    def one(text):
        c = b.find(text)
        d = Bar(jq.RUN[0], c)
        row = b.today(c)
        return types.SimpleNamespace(order_book_id=text, datetime=b.now, last=b.price(c), open=row[OPEN], high=row[HIGH], low=row[LOW], volume=row[VOLUME], total_turnover=row[VOLUME] * b.price(c), prev_close=d.pre_close, limit_up=d.high_limit,
                                     limit_down=d.low_limit, bids=[b.price(c)] * 5, asks=[b.price(c)] * 5, bid_vols=[1e6] * 5, ask_vols=[1e6] * 5)
    return one(id_or_symbol) if isinstance(id_or_symbol, str) else [one(c) for c in id_or_symbol]


def get_price_change_rate(id_or_symbols, count=1, include_now=False, *args, **kwargs):
    codes = jq.listed_codes(id_or_symbols)
    t = jq.aligned(codes, "1d", ["close"], count=int(count) + 1)["close"].pct_change().iloc[1:]
    return t[codes[0]] if isinstance(id_or_symbols, str) else t


# lists
class Instrument:
    def __init__(self, text):
        i = jq.info_of(text)
        c = jq.RUN[0].board.find(text)
        self.__dict__.update(order_book_id=text, symbol=c.market, abbrev_symbol=c.market, type={"stock": "CS", "etf": "ETF", "index": "INDX", "futures": "Future"}[i.type], round_lot=i.trade_unit, listed_date=dt.datetime.combine(i.start_date, dt.time()),
                             de_listed_date=dt.datetime(2999, 12, 31), exchange="XSHG" if c.place == "SH" else "XSHE", sector_code=jq.industry_of(c)[0], sector_code_name=jq.industry_of(c)[0], industry_code=jq.industry_of(c), industry_name=jq.industry_of(c),
                             board_type="MainBoard", status="Active", special_type="Normal", concept_names="null", contract_multiplier=c.units, margin_rate=jq.RUN[0].board.margin, underlying_symbol=c.product, underlying_order_book_id="null",
                             maturity_date=dt.datetime(2999, 12, 31), settlement_method="CashSettlementRequired", trading_hours="09:31-11:30,13:01-15:00", market_tplus=0 if c.at_once else 1)

    def days_from_listed(self, date=None):
        return (jq.RUN[0].board.now - self.listed_date).days

    def days_to_expire(self, date=None):
        return 30

    def tick_size(self):
        return 0.01

    def __getitem__(self, name):
        return getattr(self, name)


def instruments(id_or_symbols):
    return Instrument(id_or_symbols) if isinstance(id_or_symbols, str) else [Instrument(c) for c in id_or_symbols]


def all_instruments(type=None, date=None, *args, **kwargs):  # noqa: A002 - its name there
    kinds = [type] if isinstance(type, str) else list(type) if type else ["CS"]
    some = [{"CS": "stock", "Stock": "stock", "ETF": "etf", "LOF": "lof", "Fund": "fund", "INDX": "index", "FUND": "etf"}.get(k, "futures") for k in kinds]
    codes = list(jq.get_all_securities(some, date).index)
    rows = [Instrument(c) for c in codes]
    names = ("order_book_id", "symbol", "abbrev_symbol", "type", "round_lot", "listed_date", "de_listed_date", "sector_code", "industry_code", "industry_name", "board_type", "status", "special_type", "exchange")
    return pd.DataFrame({n: [getattr(r, n) for r in rows] for n in names})


def index_components(order_book_id, date=None, *args, **kwargs):
    return jq.get_index_stocks(order_book_id, date)


def index_weights(order_book_id, date=None, *args, **kwargs):
    return jq.get_index_weights(order_book_id, date)["weight"] / 100


def is_suspended(order_book_id, count=1, *args, **kwargs):
    b = jq.RUN[0].board
    return not b.listed(b.find(order_book_id)) if int(count) == 1 and isinstance(order_book_id, str) else marks(order_book_id, count)


def is_st_stock(order_book_id, count=1, *args, **kwargs):
    return False if int(count) == 1 and isinstance(order_book_id, str) else marks(order_book_id, count)


def marks(codes, count):
    codes = jq.listed_codes(codes)
    return pd.DataFrame(False, index=jq.aligned(codes, "1d", ["close"], count=int(count))["close"].index, columns=codes)


def get_previous_trading_date(date, n=1, *args, **kwargs):
    return pd.Timestamp(jq.get_trade_days(end_date=pd.Timestamp(date) - pd.Timedelta(days=1), count=int(n))[0])


def get_next_trading_date(date, n=1, *args, **kwargs):
    day = pd.Timestamp(date).date()
    return pd.Timestamp(jq.calendar_days(day + dt.timedelta(1), day + dt.timedelta(20 + 2 * int(n)))[int(n) - 1])


def get_trading_dates(start_date, end_date, *args, **kwargs):
    return [pd.Timestamp(d) for d in jq.get_trade_days(start_date, end_date)]


def update_universe(id_or_symbols):
    jq.RUN[0].context.universe = [str(c) for c in ([id_or_symbols] if isinstance(id_or_symbols, str) else id_or_symbols)]


def subscribe(id_or_symbols, *args, **kwargs):
    u = jq.RUN[0].context.universe
    u += [c for c in jq.listed_codes(id_or_symbols) if c not in u]


def unsubscribe(id_or_symbols, *args, **kwargs):
    out = set(jq.listed_codes(id_or_symbols))
    jq.RUN[0].context.universe = [c for c in jq.RUN[0].context.universe if c not in out]


class Fundamentals:
    """fundamentals.<table>.<figure>"""
    stockcode = property(lambda s: jq.figure("valuation", "code"))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Figures(name)


class Figures(jq.Table):
    """market values in money, not in hundreds of millions as JoinQuant's"""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        plain = {"stockcode": "code", "a_share_market_val": "circulating_market_cap", "a_share_market_val_2": "circulating_market_cap", "market_cap_2": "market_cap", "a_share_market_val_in_circulation": "circulating_market_cap"}.get(name, name)
        t = jq.figure("valuation" if plain in ("code", "market_cap", "circulating_market_cap") else self._name, plain)
        return (t * 1e8).label(name) if "market_cap" in plain else t


def get_fundamentals(query, entry_date=None, interval=None, report_quarter=None, *args, **kwargs):
    """a table of figures x codes, as the sorted choice of the query"""
    b = jq.RUN[0].board
    jq.RUN[0].figures_at = b.s if entry_date is None else max(min(b.at(jq.day_of(entry_date).date()) + 1, b.s), 1)
    asked = list(query.what)
    query.what = [jq.figure("valuation", "code").label("_code"), *asked]
    t = query.answer()
    query.what = asked
    return t.set_index("_code").rename_axis(None).T


def get_factor(order_book_ids, factor, start_date=None, end_date=None, *args, **kwargs):
    names = [factor] if isinstance(factor, str) else list(factor)
    codes = jq.listed_codes(order_book_ids)
    jq.RUN[0].figures_at = jq.RUN[0].board.s
    t = pd.DataFrame({n: Figures("eod_derivative_indicator").__getattr__(n).take(codes) for n in names}, index=codes)
    t.index.name = "order_book_id"
    return t[factor] if isinstance(factor, str) else t


# orders
def style_of(price, style):
    given = price if price is not None else style
    return given if not isinstance(given, (int, float)) or given else None


def sent(code, amount, style=None, side="long"):
    o = jq.sent(code, amount, style, side)
    return OrderView(o._o) if o is not None else None


def view(o):
    return OrderView(o._o) if o is not None else None


def order_shares(id_or_ins, amount, price_or_style=None, price=None, style=None, **kwargs):
    return sent(find(id_or_ins), amount, style_of(price, price_or_style if price_or_style is not None else style))


def order_lots(id_or_ins, amount, price_or_style=None, price=None, style=None, **kwargs):
    c = find(id_or_ins)
    return sent(c, amount * jq.RUN[0].board.lot(c), style_of(price, price_or_style if price_or_style is not None else style))


def find(x):
    return jq.RUN[0].board.find(getattr(x, "order_book_id", x))


def order_value(id_or_ins, cash_amount, price_or_style=None, price=None, style=None, **kwargs):
    return view(jq.order_value(find(id_or_ins).text, cash_amount, style_of(price, price_or_style if price_or_style is not None else style)))


def order_percent(id_or_ins, percent, price_or_style=None, price=None, style=None, **kwargs):
    return order_value(id_or_ins, percent * jq.RUN[0].board.total, price_or_style, price, style)


def order_target_value(id_or_ins, cash_amount, price_or_style=None, price=None, style=None, **kwargs):
    return view(jq.order_target_value(find(id_or_ins).text, cash_amount, style_of(price, price_or_style if price_or_style is not None else style)))


def order_target_percent(id_or_ins, percent, price_or_style=None, price=None, style=None, **kwargs):
    return order_target_value(id_or_ins, percent * jq.RUN[0].board.total, price_or_style, price, style)


def order_target_portfolio(target_portfolio, price_or_styles=None, *args, **kwargs):
    b, want = jq.RUN[0].board, {find(k).text: v for k, v in dict(target_portfolio).items()}
    held = [p.code.text for p in b.positions.values() if p.code.kind != "future"]
    total = b.total
    moves = {c: want.get(c, 0.0) * total - b.price(b.find(c)) * (b.held(b.find(c)).total if b.held(b.find(c)) else 0.0) for c in dict.fromkeys([*held, *want])}
    return [o for o in (order_target_value(c, want.get(c, 0.0) * total) for c in sorted(moves, key=moves.get)) if o is not None]


def order(order_book_id, quantity, price_or_style=None, price=None, style=None, **kwargs):
    c, st = find(order_book_id), style_of(price, price_or_style if price_or_style is not None else style)
    if c.kind != "future":
        return [o for o in [sent(c, quantity, st)] if o]
    other = "short" if quantity > 0 else "long"
    closing = min(jq._has(c, other), abs(quantity))
    out = [sent(c, -closing, st, other)] if closing else []
    if abs(quantity) > closing:
        out.append(sent(c, abs(quantity) - closing, st, "long" if quantity > 0 else "short"))
    return [o for o in out if o]


def order_to(order_book_id, quantity, price_or_style=None, price=None, style=None, **kwargs):
    c = find(order_book_id)
    return order(order_book_id, quantity - jq._has(c, "long") + jq._has(c, "short"), price_or_style, price, style)


def dealt(sign, side):
    def send(id_or_ins, amount, price_or_style=None, price=None, style=None, close_today=False, **kwargs):
        return sent(find(id_or_ins), sign * abs(amount), style_of(price, price_or_style if price_or_style is not None else style), side)
    return send


buy_open, sell_close, sell_open, buy_close = dealt(1, "long"), dealt(-1, "long"), dealt(1, "short"), dealt(-1, "short")


def cancel_order(order):
    return order if jq.RUN[0].board.cancel(order._o) else None


def get_open_orders(*args, **kwargs):
    return [OrderView(o) for o in jq.RUN[0].board.pending]


def get_position(order_book_id, direction=None):
    b = jq.RUN[0].board
    return PositionView(b, b.find(order_book_id), str(direction).lower() if direction else None)


def get_positions():
    return Account(jq.RUN[0].board).get_positions()


class Run(jq.Run):
    def __init__(self, board, text):
        super().__init__(board, text)
        told = re.search(r"['\"]?frequency['\"]?\s*[:=]\s*['\"](1[dm]|tick)", text)
        self.frequency = ("minute" if told[1] != "1d" else "day") if told else "minute" if re.search(r"context\s*\.\s*now\s*\.\s*(?:hour|minute|time\b)|['\"]\d{1,2}:\d\d(?::\d\d)?['\"]", text) and re.search(r"def\s+handle_bar\b", text) else "day"
        self.context, self.handed = Context(self), {}

    def go(self, own):
        own = {**own, **self.handed}
        b = self.board
        b.move(b.lead, 8, 30)
        self.given(own.get("init") or own.get("initialize"), self.context)
        for s in range(b.lead, b.last):
            b.move(s, 8, 30)
            self.given(own.get("before_trading"), self.context, jq.Lazy(self, Bar))
            for k, call in self.plan(own):
                if k != b.k:
                    b.move(s, *(china.clock_of(k, k >= MORNING) if k >= 0 else (9, 0)))
                self.given(call, self.context, jq.Lazy(self, Bar), loose=2)
            b.move(s, 15, 0)
            if own.get("after_trading"):
                b.move(s, 15, 30)
                self.given(own["after_trading"], self.context)
            b.end_of_day()
            self.in_vain()

    def plan(self, own):
        """[(minute, call)] of today"""
        b, some, last = self.board, [], BAR if self.frequency == "day" else None
        for i, t in enumerate(self.tasks):
            if t.kind == "weekday":
                if b.dates[b.s].isoweekday() != int(t.day):
                    continue
            elif t.kind != "day" and int(t.day) not in b.place[t.kind][b.s]:
                continue
            k = -30 if t.time == "before_trading" else getattr(t.time, "k", None)
            some.append((min(k, BAR) if k is not None else last if last is not None else 1, i, t.call))
        if own.get("open_auction"):
            some.append((0, -1, own["open_auction"]))
        if own.get("handle_bar"):
            some += [(k, 10 ** 6, own["handle_bar"]) for k in ([BAR] if last is not None else range(1, DAY))]
        return [(k, call) for k, _, call in sorted(some, key=lambda x: x[:2])]

    @staticmethod
    def given(call, *args, loose=None):
        return jq.given(call, *args, loose=loose) if call is not None else None


def ready(own, module):
    run = jq.RUN[0]
    return own if any(k in own or k in run.handed for k in ("init", "handle_bar", "initialize")) else None


def run_func(config=None, **functions):
    """the file runs its own strategy: the worker does it, once the file is read"""
    jq.RUN[0].handed.update({k: v for k, v in functions.items() if callable(v)})
    return {"sys_analyser": {"summary": {}, "trades": pd.DataFrame(), "portfolio": pd.DataFrame()}}


def run_other(*args, **kwargs):
    raise NoFigures("a strategy in another file")


NAMES = {n: v for n, v in list(globals().items()) if n in (
    "SIDE POSITION_EFFECT POSITION_DIRECTION ORDER_TYPE ORDER_STATUS RUN_TYPE INSTRUMENT_TYPE MATCHING_TYPE EVENT MarketOrder LimitOrder market_open market_close physical_time history_bars history get_price current_snapshot get_price_change_rate "
    "instruments all_instruments index_components index_weights is_suspended is_st_stock get_previous_trading_date get_next_trading_date get_trading_dates update_universe subscribe unsubscribe get_fundamentals get_factor order_shares order_lots "
    "order_value order_percent order_target_value order_target_percent order_target_portfolio order order_to buy_open sell_close sell_open buy_close cancel_order get_open_orders get_position get_positions").split()}
NAMES.update(query=jq.query, fundamentals=Fundamentals(), financials=Fundamentals(), scheduler=Scheduler(), logger=jq.Log(), user_log=jq.Log(), system_log=jq.Log(), plot=jq.nothing, subscribe_event=jq.nothing, current_performance=jq.nothing, export_as_api=lambda f, **k: f,
             get_dominant_future=jq.get_dominant_future, get_future_contracts=jq.get_future_contracts, sector=lambda code, *a: jq.grouped(code), industry=lambda code, *a: jq.grouped(code), concept=lambda *names: [c for n in names for c in jq.grouped(n)],
             futures=types.SimpleNamespace(get_dominant=lambda symbol, *a, **k: jq.get_dominant_future(symbol), get_contracts=jq.get_future_contracts), withdraw=jq.nothing, deposit=jq.nothing,
             get_yield_curve=jq.no_figures("get_yield_curve"), get_dividend=jq.nothing, get_split=jq.nothing, **{n: jq.no_figures(n) for n in (
                 "get_securities_margin get_shares get_turnover_rate get_stock_connect get_money_flow get_capital_flow get_pit_financials_ex get_financials get_block_trade get_announcement econ get_holder_number get_all_factor_names").split()})


def install(text: str, board) -> Run:
    import builtins
    run = Run(board, text)
    board.fees.update(stock=(0.0008, 0.0008, 0.001, 5.0), fund=(0.0008, 0.0008, 0.0, 5.0))
    names = dict(NAMES, context=run.context)
    for n, v in {**names, "np": np, "pd": pd, "datetime": dt, "talib": __import__("talib")}.items():
        if not hasattr(builtins, n):
            setattr(builtins, n, v)

    def module(name, **some):
        m = types.ModuleType(name)
        m.__dict__.update(some)
        m.__path__ = []
        sys.modules[name] = m
        if "." in name:
            setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)
        return m
    public = {k: v for k, v in names.items() if k != "context"}
    module("rqalpha", run_func=run_func, run_code=run_other, run_file=run_other, run=run_func, __version__="4.2.0", **{k: v for k, v in public.items() if k in ("subscribe_event", "export_as_api")})
    for n in ("rqalpha.api", "rqalpha.apis", "rqalpha.apis.api_base", "rqalpha.apis.names", "rqalpha.mod", "rqalpha.utils", "rqalpha.const", "rqalpha.model", "rqalpha.model.order", "rqalpha.utils.logger", "rqalpha.core", "rqalpha.core.events"):
        module(n, **public)
    module("rqdatac", **public, init=jq.nothing)
    module("rqdata", **public, init=jq.nothing)
    return run
