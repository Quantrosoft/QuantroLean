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
"""The names of MyQuant (gm.api) on china.py: init, schedule, subscribe and on_bar, the order functions, the account, history and the lists.
What it shares with JoinQuant is joinquant_names.py's.

[BAR-OF-THE-DAY] on_bar of a daily bar is called one minute before the close with the day as far as it has come, and its orders are filled then.
[BARS] on_bar of a shorter bar is called as each ends, for the codes subscribed to; bars of one moment come together. on_tick is called once a minute.
[EVENTS] on_order_status and on_execution_report are called after the function that sent the order."""
from __future__ import annotations

import datetime as dt
import logging
import os
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims import china
from quantrolean_shims import joinquant_names as jq
from quantrolean_shims.china import CLOSE, DAY, HIGH, LOW, MORNING, OPEN, VOLUME

BAR = DAY - 1
FIELDS = ("symbol", "eob", "bob", "open", "close", "high", "low", "volume", "amount", "pre_close", "position", "frequency")
CONSTANTS = dict(MODE_LIVE=1, MODE_BACKTEST=2, MODE_UNKNOWN=0, ADJUST_NONE=0, ADJUST_PREV=1, ADJUST_POST=2, OrderSide_Unknown=0, OrderSide_Buy=1, OrderSide_Sell=2, OrderType_Unknown=0, OrderType_Limit=1, OrderType_Market=2, OrderType_Stop=3,
                 PositionEffect_Unknown=0, PositionEffect_Open=1, PositionEffect_Close=2, PositionEffect_CloseToday=3, PositionEffect_CloseYesterday=4, PositionSide_Unknown=0, PositionSide_Long=1, PositionSide_Short=2,
                 OrderStatus_Unknown=0, OrderStatus_New=1, OrderStatus_PartiallyFilled=2, OrderStatus_Filled=3, OrderStatus_Canceled=5, OrderStatus_PendingCancel=6, OrderStatus_Rejected=8, OrderStatus_Suspended=9, OrderStatus_PendingNew=10,
                 OrderStatus_Expired=12, ExecType_Trade=15, ExecType_CancelRejected=19, OrderDuration_Unknown=0, OrderDuration_FAK=1, OrderDuration_FOK=2, OrderDuration_GFD=3, OrderQualifier_Unknown=0, OrderQualifier_BOC=1, OrderQualifier_BOP=2,
                 OrderQualifier_B5TC=3, OrderQualifier_B5TL=4, SEC_TYPE_STOCK=1, SEC_TYPE_FUND=2, SEC_TYPE_INDEX=3, SEC_TYPE_FUTURE=4, SEC_TYPE_OPTION=5, SEC_TYPE_CREDIT=6, SEC_TYPE_BOND=7, SEC_TYPE_BOND_CONVERTIBLE=8, SEC_TYPE_CONFUTURE=10,
                 PositionSrc_Unknown=0, OrderBusiness_NORMAL=0, CashPositionChangeReason_Trade=1)
STATES = {"new": 1, "held": 1, "filled": 3, "canceled": 5, "rejected": 8}


class Row(dict):
    """a row of the platform: a dict whose keys are attributes too"""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None


def own(code: str) -> str:
    """600000.XSHG as the platform writes it"""
    digits, _, place = code.partition(".")
    return {"XSHG": "SHSE.", "XSHE": "SZSE.", "CCFX": "CFFEX.", "XSGE": "SHFE.", "XDCE": "DCE.", "XZCE": "CZCE.", "XINE": "INE."}.get(place, "") + digits


def symbols_of(x) -> list:
    return [s.strip() for s in x.split(",") if s.strip()] if isinstance(x, str) else [str(getattr(s, "symbol", s)) for s in x]


def seconds_of(frequency) -> int:
    """0 = a day, -1 = every price"""
    low = str(frequency).lower()
    n = int(re.match(r"\d+", low)[0]) if re.match(r"\d+", low) else 1
    return -1 if "tick" in low else 0 if low.endswith("d") else n * {"s": 1, "m": 60, "h": 3600}.get(low[-1], 60)


# time and calls
def schedule(schedule_func, date_rule="1d", time_rule="09:31:00", *args, **kwargs):
    h, m = (int(x) for x in str(time_rule).split(":")[:2])
    word = str(date_rule).lower()
    jq.RUN[0].tasks.append(types.SimpleNamespace(call=schedule_func, kind={"w": "week", "m": "month"}.get(word[-1], "day"), day=1, k=china.minute_of(h, m)))


def subscribe(symbols, frequency="1d", count=1, wait_group=False, wait_group_timeout="10s", unsubscribe_previous=False, *args, **kwargs):
    run = jq.RUN[0]
    if unsubscribe_previous:
        run.wanted.clear()
    for s in symbols_of(symbols):
        run.wanted[s, frequency] = True
        if s not in run.context.symbols:
            run.context.symbols.append(s)


def unsubscribe(symbols="*", frequency="60s", *args, **kwargs):
    run = jq.RUN[0]
    out = None if symbols == "*" else set(symbols_of(symbols))
    for key in [k for k in run.wanted if out is None or k[0] in out]:
        del run.wanted[key]
    run.context.symbols[:] = list(dict.fromkeys(k[0] for k in run.wanted))


# prices
def table(symbol, frequency, count=None, start=None, end=None, now=None) -> list:
    b, sec = jq.RUN[0].board, seconds_of(frequency)
    unit = "1d" if sec == 0 else f"{max(sec // 60, 1)}m"
    now = b.k > 0 if now is None else now
    stamps, rows, prev = jq.bars_of(symbol, unit, count=count, start=start, end=end, now=now and sec == 0)
    out = []
    for t, r, p in zip(stamps.astype("datetime64[s]").astype(object), rows, prev):
        first = t if sec == 0 else t - dt.timedelta(seconds=max(sec, 60))
        out.append(Row(symbol=symbol, eob=t.replace(hour=15) if sec == 0 else t, bob=first, open=float(r[OPEN]), close=float(r[CLOSE]), high=float(r[HIGH]), low=float(r[LOW]), volume=float(r[VOLUME]),
                       amount=float(r[[HIGH, LOW, CLOSE]].mean() * r[VOLUME]), pre_close=float(p), position=0, frequency=str(frequency)))
    return out


def shaped(rows, fields, df):
    names = [f.strip() for f in fields.split(",") if f.strip()] if isinstance(fields, str) and fields else list(fields) if fields else None
    if df:
        t = pd.DataFrame(rows)
        for n in names or ():
            if n not in t and len(rows):
                raise jq.unknown(f"price field {n}")
        return t[names] if names and len(t) else t if len(t) else pd.DataFrame(columns=names or FIELDS)
    return [Row({k: r[k] for k in names if k in r}) for r in rows] if names else rows


def history_n(symbol, frequency="1d", count=1, end_time=None, fields=None, skip_suspended=True, fill_missing=None, adjust=0, adjust_end_time="", df=False, *args, **kwargs):
    end = jq.day_of(end_time) if end_time not in (None, "") else None
    return shaped([r for s in symbols_of(symbol) for r in table(s, frequency, count=int(count), end=end)], fields, df)


def history(symbol, frequency="1d", start_time=None, end_time=None, fields=None, skip_suspended=True, fill_missing=None, adjust=0, adjust_end_time="", df=False, *args, **kwargs):
    end = jq.day_of(end_time) if end_time not in (None, "") else None
    return shaped([r for s in symbols_of(symbol) for r in table(s, frequency, start=jq.day_of(start_time or "2018-01-02"), end=end)], fields, df)


def tick(symbol) -> Row:
    b = jq.RUN[0].board
    c = b.find(symbol)
    row, px = b.today(c), b.price(c)
    return Row(symbol=symbol, price=px, open=float(row[OPEN]), high=float(row[HIGH]), low=float(row[LOW]), cum_volume=float(row[VOLUME]), cum_amount=float(row[VOLUME] * px), last_volume=100, last_amount=px * 100, cum_position=0, created_at=b.now,
               quotes=[Row(bid_p=px, bid_v=10 ** 5, ask_p=px, ask_v=10 ** 5) for _ in range(5)], trade_type=0, pre_close=jq.before(b, c))


def current(symbols, fields="", *args, **kwargs):
    return shaped([tick(s) for s in symbols_of(symbols)], fields, False)


# the account
class Position(Row):
    pass


def positions_of(symbol=None, side=None) -> list:
    b, out = jq.RUN[0].board, []
    for p in b.positions.values():
        if symbol is not None and p.code is not b.find(symbol) and p.code.text != symbol or side and p.side != ("long" if side == 1 else "short"):
            continue
        px, sign = b.price(p.code), 1 if p.side == "long" else -1
        out.append(Position(symbol=p.code.text, side=1 if p.side == "long" else 2, volume=int(p.total + 1e-6), volume_today=int(p.today + 1e-6), vwap=p.cost, vwap_diluted=p.cost, vwap_open=p.cost, cost=p.cost * p.total * p.code.units,
                            amount=p.cost * p.total * p.code.units, price=px, fpnl=(px - p.cost) * p.total * p.code.units * sign, available=int(p.free + 1e-6), available_now=int(p.free + 1e-6), available_today=int(p.today + 1e-6),
                            order_frozen=0, order_frozen_today=0, created_at=p.began, updated_at=p.last, market_value=px * p.total * p.code.units, account_id="", last_price=px, last_volume=0, change_reason=1))
    return out


class Account:
    id = name = "demo"

    @property
    def cash(self):
        b = jq.RUN[0].board
        return Row(nav=b.total, available=b.available, pnl=b.total - b.first_cash, fpnl=sum(p.fpnl for p in positions_of()), frozen=b.locked, order_frozen=0.0, balance=b.total, cum_inout=b.first_cash, market_value=b.total - b.cash, cum_trade=0.0,
                   cum_pnl=b.total - b.first_cash, cum_commission=sum(o.fee for o in b.orders), last_trade=0.0, last_pnl=0.0, enable_bail=b.available, currency="CNY", account_id="")

    def positions(self, symbol="", side=0):
        return positions_of(symbol or None, side)

    def position(self, symbol, side=1):
        return next(iter(positions_of(symbol, side)), None)


class Context:
    def __init__(self, run):
        self._run_board, self.symbols, self.mode, self.strategy_id, self.token = run.board, [], 2, "s", ""
        b = run.board
        self.backtest_start_time, self.backtest_end_time = f"{b.dates[b.lead]} 08:00:00", f"{b.dates[b.last - 1]} 16:00:00"
        self.parameters = {}

    now = property(lambda s: s._run_board.now)

    def account(self, account_id=None):
        return Account()

    def data(self, symbol, frequency="1d", count=1, fields=None, format="df", *args, **kwargs):  # noqa: A002 - its name there
        return shaped([r for s in symbols_of(symbol) for r in table(s, frequency, count=int(count))], fields, format != "row")


# orders
def order_row(o) -> Row:
    opens = o.amount > 0
    return Row(cl_ord_id=str(o.number), order_id=str(o.number), symbol=o.code.text, side=1 if o.buys else 2, position_effect=1 if opens else 2, position_side=1 if o.side == "long" else 2, order_type=1 if o.limit else 2, status=STATES[o.status],
               volume=int(abs(o.amount)), filled_volume=int(o.filled), price=o.limit or o.price or 0.0, filled_vwap=o.price or 0.0, filled_amount=(o.price or 0.0) * o.filled, value=0.0, percent=0.0, target_volume=0, target_value=0.0, target_percent=0.0,
               created_at=o.at, updated_at=o.at, ord_rej_reason=0, ord_rej_reason_detail=getattr(o, "reason", "") or "", filled_commission=o.fee, account_id="", strategy_id="s", exec_type=15, exec_id=str(o.number), commission=o.fee)


def sent(symbol, amount, side="long", order_type=2, price=0, *args, **kwargs):
    run = jq.RUN[0]
    o = run.board.send(run.board.find(symbol), amount, side, float(price) if price and order_type == 1 else None)
    if o is None:
        return []
    run.events.append(o)
    return [order_row(o)]


def _way(side, position_effect):
    """(which side, more or less of it)"""
    opens = position_effect in (0, 1)
    return ("long" if (side == 1) == opens else "short"), 1 if opens else -1


def order_volume(symbol, volume, side=1, order_type=2, position_effect=1, price=0, *args, **kwargs):
    which, sign = _way(side, position_effect if side == 1 or jq.RUN[0].board.find(symbol).kind == "future" else 2)
    return sent(symbol, sign * abs(volume), which, order_type, price)


def order_value(symbol, value, side=1, order_type=2, position_effect=1, price=0, *args, **kwargs):
    each = jq._price(jq.RUN[0].board.find(symbol), price if price and order_type == 1 else None)
    return order_volume(symbol, value / each, side, order_type, position_effect, price) if each > 0 else []


def order_percent(symbol, percent, side=1, order_type=2, position_effect=1, price=0, *args, **kwargs):
    return order_value(symbol, percent * jq.RUN[0].board.total, side, order_type, position_effect, price)


def order_target_volume(symbol, volume, position_side=1, order_type=2, price=0, *args, **kwargs):
    which = "short" if position_side == 2 else "long"
    return sent(symbol, volume - jq._has(jq.RUN[0].board.find(symbol), which), which, order_type, price)


def order_target_value(symbol, value, position_side=1, order_type=2, price=0, *args, **kwargs):
    each = jq._price(jq.RUN[0].board.find(symbol), price if price and order_type == 1 else None)
    return order_target_volume(symbol, value / each if value > 0 else 0, position_side, order_type, price) if each > 0 else []


def order_target_percent(symbol, percent, position_side=1, order_type=2, price=0, *args, **kwargs):
    return order_target_value(symbol, percent * jq.RUN[0].board.total, position_side, order_type, price)


def order_batch(orders, combine=False, account="", *args, **kwargs):
    return [x for o in orders for x in order_volume(o["symbol"], o.get("volume", 0), o.get("side", 1), o.get("order_type", 2), o.get("position_effect", 1), o.get("price", 0))]


def order_close_all(*args, **kwargs):
    return [x for p in positions_of() for x in sent(p.symbol, -p.available, "long" if p.side == 1 else "short")]


def order_cancel(wait_cancel_orders, *args, **kwargs):
    some = [wait_cancel_orders] if isinstance(wait_cancel_orders, dict) else list(wait_cancel_orders)
    numbers = {str(o.get("cl_ord_id")) for o in some}
    for o in list(jq.RUN[0].board.pending):
        if str(o.number) in numbers:
            jq.RUN[0].board.cancel(o)


def order_cancel_all(*args, **kwargs):
    for o in list(jq.RUN[0].board.pending):
        jq.RUN[0].board.cancel(o)


def get_unfinished_orders(*args, **kwargs):
    return [order_row(o) for o in jq.RUN[0].board.pending]


def get_orders(*args, **kwargs):
    b = jq.RUN[0].board
    return [order_row(o) for o in b.orders if o.at.date() == b.now.date()]


def get_execution_reports(*args, **kwargs):
    return [r for r in get_orders() if r.filled_volume]


# lists
def get_constituents(index, fields=None, df=False, *args, **kwargs):
    codes = [own(c) for c in jq.get_index_stocks(index)]
    if not fields and not df:
        return codes
    rows = [Row(symbol=c, weight=1.0 / len(codes)) for c in codes]
    return pd.DataFrame(rows) if df else rows


def get_history_constituents(index, start_date=None, end_date=None, *args, **kwargs):
    b = jq.RUN[0].board
    codes = [own(c) for c in jq.get_index_stocks(index, start_date)]
    return [Row(trade_date=jq.day_of(start_date).to_pydatetime() if start_date is not None else b.now, constituents={c: 100.0 / len(codes) for c in codes})]


def stk_get_index_constituents(index, trade_date=None, *args, **kwargs):
    codes = [own(c) for c in jq.get_index_stocks(index, trade_date)]
    return pd.DataFrame({"index": index, "symbol": codes, "weight": 100.0 / max(len(codes), 1), "trade_date": str(jq.RUN[0].board.now.date())})


def info(symbol) -> Row:
    b = jq.RUN[0].board
    c, i = b.find(symbol), jq.info_of(symbol)
    kind = {"stock": 1, "fund": 2, "index": 3, "future": 4}[c.kind]
    return Row(symbol=symbol, sec_type=kind, sec_type1={1: 1010, 2: 1020, 3: 1060, 4: 1040}[kind], sec_id=c.digits, sec_name=jq.name_of(c), sec_abbr=jq.name_of(c), exchange=symbol.split(".")[0], price_tick=0.01, multiplier=c.units, margin_ratio=b.margin,
               listed_date=dt.datetime.combine(i.start_date, dt.time()), delisted_date=dt.datetime(2038, 1, 1), is_suspended=0, is_st=0, sec_level=1, trade_date=b.now, pre_close=jq.before(b, c), upper_limit=round(jq.before(b, c) * 1.1, 2),
               lower_limit=round(jq.before(b, c) * 0.9, 2), adj_factor=1.0, settle_price=jq.before(b, c), trade_n=0 if c.at_once else 1, board=10100101)


def get_instruments(symbols=None, exchanges=None, sec_types=None, names=None, skip_suspended=True, skip_st=True, fields=None, df=False, *args, **kwargs):
    if symbols:
        codes = symbols_of(symbols)
    else:
        kinds = [sec_types] if isinstance(sec_types, int) else list(sec_types or [1])
        codes = [own(c) for c in jq.get_all_securities([{1: "stock", 2: "etf", 3: "index", 4: "futures"}.get(k, "stock") for k in kinds]).index]
        places = symbols_of(exchanges) if exchanges else None
        codes = [c for c in codes if places is None or c.split(".")[0] in places]
    return shaped([info(c) for c in codes], fields, df)


def get_symbols(sec_type1=1010, sec_type2=None, exchanges=None, symbols=None, skip_suspended=True, skip_st=True, trade_date="", df=False, *args, **kwargs):
    return get_instruments(symbols, exchanges, {1010: 1, 1020: 2, 1060: 3, 1040: 4}.get(sec_type1, 1), df=df)


def get_trading_dates(exchange=None, start_date=None, end_date=None, *args, **kwargs):
    return [str(d) for d in jq.get_trade_days(start_date, end_date)]


def get_previous_trading_date(exchange=None, date=None, *args, **kwargs):
    return str(jq.get_trade_days(end_date=jq.day_of(date) - pd.Timedelta(days=1), count=1)[0])


def get_next_trading_date(exchange=None, date=None, *args, **kwargs):
    day = jq.day_of(date).date()
    return str(jq.calendar_days(day + dt.timedelta(1), day + dt.timedelta(12))[0])


def get_next_n_trading_dates(exchange=None, date=None, n=1, *args, **kwargs):
    day = jq.day_of(date).date() + dt.timedelta(1) if date is not None else jq.RUN[0].board.now.date() + dt.timedelta(1)
    return [str(d) for d in jq.calendar_days(day, day + dt.timedelta(int(n) * 2 + 20))[:int(n)]]


def get_previous_n_trading_dates(exchange=None, date=None, n=1, *args, **kwargs):
    return [str(d) for d in jq.get_trade_days(end_date=jq.day_of(date) - pd.Timedelta(days=1), count=int(n))]


def get_continuous_contracts(csymbol, start_date=None, end_date=None, *args, **kwargs):
    place, _, word = str(csymbol).partition(".")
    b = jq.RUN[0].board
    day = (jq.day_of(start_date) or pd.Timestamp(b.now)).to_pydatetime()
    return [Row(symbol=f"{place}.{re.match('[A-Za-z]+', word)[0]}9999", trade_date=day)]


MONEY = {"TOTMKTCAP": "market_cap", "NEGOTIABLEMV": "circulating_market_cap", "TOT_MV": "market_cap", "A_MV": "circulating_market_cap", "A_MV_EX_LTD": "circulating_market_cap", "TURNRATE": "turnover_ratio"}


def figure(table_name, name):
    """[COMPANY-FIGURES] market values in money"""
    known = MONEY.get(name.upper())
    t = jq.figure("valuation" if known else table_name, known or name)
    return t * 1e8 if known and "cap" in known else t


def get_fundamentals(table, symbols=None, start_date=None, end_date=None, fields=None, filter=None, order_by=None, limit=1000, df=False, *args, **kwargs):  # noqa: A002 - its name there
    b = jq.RUN[0].board
    jq.RUN[0].figures_at = b.s if end_date is None else max(min(b.at(jq.day_of(end_date).date()) + 1, b.s), 1)
    codes = symbols_of(symbols) if symbols is not None else [own(c) for c in jq.get_index_stocks("000001")]
    codes = [c for c in codes if b.listed(b.find(c), max(jq.RUN[0].figures_at, 0))]
    for part in re.split(r"\band\b", str(filter or ""), flags=re.I):
        m = re.match(r"\s*\(?\s*(\w+)\s*(>=|<=|>|<|==?)\s*(-?[\d.eE+]+)\s*\)?\s*$", part)
        if part.strip() and not m:
            raise jq.unknown(f"company figures by {part.strip()!r}")
        if m:
            t, x = figure(table, m[1]), float(m[3])
            keep = {">": t > x, ">=": t >= x, "<": t < x, "<=": t <= x}.get(m[2], t == x).take(codes)
            codes = [c for c, k in zip(codes, np.broadcast_to(keep, len(codes))) if k]
    names = [f.strip() for f in fields.split(",") if f.strip()] if isinstance(fields, str) else list(fields or ())
    for key in reversed([k.strip() for k in str(order_by or "").split(",") if k.strip()]):
        v = np.asarray(figure(table, key.lstrip("-")).take(codes), float)
        codes = [codes[i] for i in np.argsort(-v if key[0] == "-" else v, kind="stable")]
    codes = codes[: int(limit or 1000)]
    cols = {n: figure(table, n).take(codes) for n in names if n not in ("symbol", "pub_date", "end_date")}
    day = dt.datetime.combine(b.dates[max(jq.RUN[0].figures_at - 1, 0)], dt.time())
    rows = [Row(symbol=c, pub_date=day, end_date=day, **{n: v[i] for n, v in cols.items()}) for i, c in enumerate(codes)]
    return pd.DataFrame(rows, columns=["symbol", "pub_date", "end_date", *cols]) if df else rows


def get_fundamentals_n(table, symbols=None, end_date=None, fields=None, filter=None, order_by=None, count=1, df=False, *args, **kwargs):  # noqa: A002
    return get_fundamentals(table, symbols, None, end_date, fields, filter, order_by, 10 ** 6, df)


def stk_get_daily_mktvalue_pt(symbols, fields="tot_mv", trade_date=None, df=True, *args, **kwargs):
    t = get_fundamentals("mktvalue", symbols, None, trade_date or None, fields, None, None, 10 ** 6, True)
    return t if df else [Row(r) for r in t.to_dict("records")]


class Run(jq.Run):
    def __init__(self, board, text):
        super().__init__(board, text)
        self.wanted, self.events, self.context = {}, [], Context(self)
        self.context.universe = []

    def call(self, function, *args):
        """[EVENTS]"""
        if function is None:
            return
        jq.given(function, *args)
        for _ in range(20):
            if not self.events:
                break
            some, self.events = self.events, []
            for o in some:
                if self.own.get("on_order_status"):
                    jq.given(self.own["on_order_status"], self.context, order_row(o))
                if self.own.get("on_execution_report") and o.filled:
                    jq.given(self.own["on_execution_report"], self.context, order_row(o))

    def go(self, own_functions):
        self.own = own = own_functions
        b, c = self.board, self.context
        b.move(b.lead, 8, 0)
        self.call(own.get("init"), c)
        for s in range(b.lead, b.last):
            b.move(s, 8, 30)
            for k in sorted(self.minutes()):
                if k != b.k:
                    b.move(s, *(china.clock_of(k, k >= MORNING and k != MORNING) if k >= 0 else (9, 0)))
                for t in list(self.tasks):
                    if t.k == k and (t.kind == "day" or b.place[t.kind][s][0] == 1):
                        self.call(t.call, c)
                self.bars(own, k)
            b.move(s, 15, 0)
            b.end_of_day()
            self.in_vain()
        if own.get("on_backtest_finished"):
            self.call(own["on_backtest_finished"], c, Row(pnl_ratio=b.total / b.first_cash - 1, sharp_ratio=0.0, max_drawdown=0.0))

    def minutes(self) -> set:
        """the minutes of a day at which something is called"""
        out = {t.k for t in self.tasks}
        for (_, f) in self.wanted:
            sec = seconds_of(f)
            out |= {BAR} if sec == 0 else set(range(1, DAY)) if sec < 0 else {k for k in range(max(sec // 60, 1), DAY + 1, max(sec // 60, 1))} - {DAY}
        return out

    def bars(self, own, k):
        """[BARS]"""
        sizes: dict = {}
        for s, f in self.wanted:
            sizes.setdefault(f, []).append(s)
        for f, some in sizes.items():
            sec = seconds_of(f)
            if sec < 0:
                for s in some:
                    if own.get("on_tick") and k > 0:
                        self.call(own["on_tick"], self.context, tick(s))
            elif own.get("on_bar") and (k == BAR if sec == 0 else k > 0 and k % max(sec // 60, 1) == 0):
                rows = [r for s in some for r in table(s, f, count=1)[-1:]]
                if rows:
                    self.call(own["on_bar"], self.context, rows)


def ready(own_functions, module):
    return own_functions if "init" in own_functions else None


NAMES = {n: v for n, v in list(globals().items()) if n in (
    "schedule subscribe unsubscribe history history_n current order_volume order_value order_percent order_target_volume order_target_value order_target_percent order_batch order_close_all order_cancel order_cancel_all get_unfinished_orders get_orders "
    "get_execution_reports get_constituents get_history_constituents stk_get_index_constituents get_instruments get_symbols get_trading_dates get_previous_trading_date get_next_trading_date get_next_n_trading_dates get_previous_n_trading_dates get_continuous_contracts "
    "get_fundamentals get_fundamentals_n stk_get_daily_mktvalue_pt").split()}
NAMES.update(CONSTANTS, get_instrumentinfos=get_instruments, get_symbol_infos=get_symbols, get_history_instruments=get_instruments, get_history_symbol=get_instruments, fut_get_continuous_contracts=get_continuous_contracts, get_trading_dates_by_year=get_trading_dates,
             add_parameter=jq.nothing, set_parameter=jq.nothing, set_token=jq.nothing, set_serv_addr=jq.nothing, get_strerror=jq.nothing, get_version=lambda: "3.0.160", log=lambda level="info", msg="", source="": print(jq.RUN[0].board.now, msg), run=jq.nothing, stop=jq.nothing, set_account_id=jq.nothing, account=jq.nothing,
             last_tick=current, get_cash=lambda *a: Account().cash, get_position=lambda *a: positions_of(), get_industry=lambda code, *a: [own(c) for c in jq.grouped(code)], get_concept=lambda code, *a: [own(c) for c in jq.grouped(code)],
             **{n: jq.no_figures(n) for n in ("get_dividend get_dividends stk_get_daily_valuation_pt stk_get_daily_basic_pt stk_get_fundamentals_income_pt stk_get_fundamentals_balance_pt stk_get_fundamentals_cashflow_pt stk_get_finance_prime_pt "
                                              "stk_get_finance_deriv_pt stk_get_finance_deriv stk_get_finance_prime stk_get_daily_valuation stk_get_daily_basic get_variety_infos stk_get_dividend option_get_symbols_by_exchange").split()})


def install(text: str, board) -> Run:
    import builtins
    run = Run(board, text)
    board.fees.update(stock=(0.0001, 0.0001, 0.0005, 5.0))
    for n, v in {**NAMES, "context": run.context, "os": os, "logging": logging}.items():
        if not hasattr(builtins, n) and n not in ("log", "run", "stop", "account"):
            setattr(builtins, n, v)
    for name in ("gm", "gm.api", "gm.enum", "gm.model", "gm.model.storage", "gm.csdk", "gm.csdk.c_sdk", "gm.utils", "gm.constant", "gmsdk"):
        m = types.ModuleType(name)
        m.__dict__.update(NAMES)
        m.__path__, m.__version__ = [], "3.0.160"
        m.context = run.context
        sys.modules[name] = m
        if "." in name:
            setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)
    return run
