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
"""The names of PTrade (initialize, before_trading_start, handle_data(context, data), get_history, order_target_value, get_snapshot ...) on china.py,
after its public documentation. What it shares with JoinQuant is joinquant_names.py's.

[AT-THE-CLOSE] On days handle_data and every function given to run_daily are called once, at 15:00: data holds the whole day, get_history without
include ends with the day before, an order is filled at the close. On minutes handle_data is called from 9:31 to 15:00 and run_daily at its time.
[FREQUENCY] On minutes when the text asks for minutes, for the time of day, or for a call of live trading (get_snapshot, check_limit, run_interval).
[TWO-SHAPES] For a list of codes the platform's older Python gives one column per code (several fields: a Panel), its newer one a long table with the
column code. The newer shape is given to a text that reads that column, uses query() or is_dict.
[EITHER-SPELLING] A held code is found as 600570.SS and as 600570.XSHG.
[NOT-LIVE] is_trade() is False. get_snapshot and check_limit, which the platform has in live trading only, answer from today's minutes; the queue
shows the last price on both sides, a day at its limit has none on the side that is empty."""
from __future__ import annotations

import collections
import datetime as dt
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims import china
from quantrolean_shims import joinquant_names as jq
from quantrolean_shims.china import CLOSE, DAY, HIGH, LOW, MORNING, OPEN, VOLUME
from quantrolean_shims.old_zipline import Panel

FIELDS = ("open", "high", "low", "close", "volume", "money", "price")
SAME = {"preclose": "pre_close", "price": "close"}
STATES = {"new": "2", "held": "2", "filled": "8", "canceled": "6", "rejected": "9"}
LONG = re.compile(r"\[\s*['\"]code['\"]\s*\]|\.query\s*\(|is_dict\s*=\s*True")
ON_MINUTES = re.compile(r"['\"]1?m['\"]|['\"](?:5|15|30|60|120)m['\"]|(?:current_dt|now\(\))\s*\.\s*(?:hour|minute|time\b|strftime\([^)]*%[HM])|\bget_snapshot\b|\bcheck_limit\b|\brun_interval\b"
                        r"|\bget_gear_price\b|\bget_current_kline_count\b|run_daily\([^\n]*['\"]\d{1,2}:\d\d")


def own(code) -> str:
    return str(code).replace(".XSHG", ".SS").replace(".XSHE", ".SZ")


def many(codes) -> list:
    return [codes] if isinstance(codes, str) else [str(c) for c in codes]


class Key(str):
    """[EITHER-SPELLING]"""
    __hash__ = str.__hash__

    def __new__(cls, code):
        return super().__new__(cls, own(code))

    def __eq__(self, other):
        return isinstance(other, str) and str.__eq__(self, own(other))

    def __ne__(self, other):
        return not self == other


# ---------------------------------------------------------------- prices
def one_table(code, step, fields, count=None, start=None, end=None, now=False) -> tuple:
    """(stamps, a column for each field) of one code; without now the bar that runs, or ends with this moment, is left out"""
    b = jq.RUN[0].board
    minutes = jq.unit_of(step)[1] == "m"
    if not now:
        last = b.now - dt.timedelta(minutes=1) if minutes else dt.datetime.combine(b.dates[max(b.s - 1, 0)], dt.time())
        end = last if end is None else min(end, last)
    stamps, rows, prev = jq.bars_of(code, step, count=count, start=start, end=None if now else end, now=now)
    out = []
    for f in fields:
        out.append(np.ones(len(rows)) if f == "is_open" else np.zeros(len(rows)) if f == "unlimited" else jq.columns(rows, prev, [SAME.get(f, f)])[0])
    return stamps, out


def shaped(codes, step, fields, is_dict, **how):
    """[TWO-SHAPES]"""
    names = [fields] if isinstance(fields, str) else list(fields or FIELDS)
    some = many(codes)
    parts = {c: one_table(c, step, names, **how) for c in some}
    if is_dict:
        form = "%Y%m%d%H%M" if jq.unit_of(step)[1] == "m" else "%Y%m%d"
        out = collections.OrderedDict()
        for c, (stamps, columns) in parts.items():
            a = np.zeros(len(stamps), [("datetime", "i8")] + [(f, "f8") for f in names])
            a["datetime"] = pd.DatetimeIndex(stamps).strftime(form).astype("int64") if len(stamps) else 0
            for f, v in zip(names, columns):
                a[f] = v
            out[c] = a
        return out
    tables = {c: pd.DataFrame(np.column_stack(columns), index=pd.DatetimeIndex(stamps), columns=names) for c, (stamps, columns) in parts.items()}
    if isinstance(codes, str):
        return tables[codes]
    if jq.RUN[0].long:
        some = [t.assign(code=c)[["code", *names]] for c, t in tables.items()]
        return pd.concat(some) if some else pd.DataFrame(columns=["code", *names])
    if len(names) == 1:
        return pd.DataFrame({c: t[names[0]] for c, t in tables.items()})
    return Panel({f: pd.DataFrame({c: t[f] for c, t in tables.items()}) for f in names})


def get_history(count, frequency="1d", field="close", security_list=None, fq=None, include=False, fill="nan", is_dict=False, *args, **kwargs):
    codes = jq.RUN[0].context.universe if security_list is None else security_list
    return shaped(codes, frequency, field, is_dict, count=int(count), now=bool(include))


def get_price(security, start_date=None, end_date=None, frequency="1d", fields=None, fq=None, count=None, is_dict=False, *args, **kwargs):
    start, end = (None if x is None else jq.day_of(x) for x in (start_date, end_date))
    if end is not None and jq.unit_of(frequency)[1] == "m" and end == end.normalize() and len(str(end_date)) <= 10:
        end += pd.Timedelta(hours=15)
    return shaped(security, frequency, fields, is_dict, count=None if count is None else int(count), start=start, end=end)


class Unit(jq.SecurityData):
    """data[code]: the bar of this minute, or of this day"""

    def _bar(self):
        b = self._r.board
        return b.minutes(self._c, 1)[1][-1] if self._r.frequency == "minute" and 0 < b.k <= DAY else b.today(self._c)

    sid = property(lambda s: Key(s._c.text))
    price = property(lambda s: s.close)
    dt = datetime = property(lambda s: s._r.board.now)
    preclose = property(lambda s: jq.before(s._r.board, s._c))
    is_open = property(lambda s: int(s._r.board.listed(s._c)))
    money = property(lambda s: float(s._bar()[[HIGH, LOW, CLOSE]].mean() * s._bar()[VOLUME]))

    def __getitem__(self, name):
        return getattr(self, name)


class Data(jq.Lazy):
    """the bars of the codes a strategy has subscribed to; any other it asks for is there too"""

    def __init__(self, run):
        super().__init__(run, Unit)
        for c in run.context.universe:
            self[c]

    def __contains__(self, code):
        return dict.__contains__(self, code) or self._r.board.listed(self._r.board.find(str(code)))

    def get(self, code, default=None):
        return self[code] if code in self else default


def day_so_far(c) -> np.ndarray:
    return jq.RUN[0].board.today(c)


def allowed(c) -> tuple:
    b = jq.RUN[0].board
    px = b.price(c)
    top, floor = jq.limits(np.full(1, jq.before(b, c)), np.array([[px] * 5]))
    return float(top[0]), float(floor[0])


def get_snapshot(security, *args, **kwargs):
    """[NOT-LIVE]"""
    b, out = jq.RUN[0].board, {}
    for code in many(security):
        c = b.find(code)
        bar, px, before, (top, floor) = day_so_far(c), b.price(c), jq.before(b, c), allowed(c)
        size = b.lot(c) * 1000
        cap = b.market_value(c)
        usual = b.days(c, max(b.s - 5, 0), b.s)[1][:, VOLUME]
        spent = max(min(b.k, DAY), 1) / DAY
        out[code] = {
            "last_px": px, "open_px": float(bar[OPEN]), "high_px": float(bar[HIGH]), "low_px": float(bar[LOW]), "preclose_px": before, "up_px": top, "down_px": floor,
            "wavg_px": float(bar[[HIGH, LOW, CLOSE]].mean()), "business_amount": int(bar[VOLUME]), "business_balance": float(bar[[HIGH, LOW, CLOSE]].mean() * bar[VOLUME]),
            "px_change_rate": (px / before - 1) * 100 if before else 0.0, "trade_status": "TRADE" if 0 <= b.k < DAY else "ENDTR" if b.k >= DAY else "PRETR", "amount": 0,
            "vol_ratio": float(bar[VOLUME] / spent / usual.mean()) if len(usual) and usual.mean() > 0 else 0.0,
            "turnover_ratio": float(bar[CLOSE] * bar[VOLUME] / cap) if cap else 0.0, "circulation_amount": int(cap / px) if px > 0 else 0, "entrust_rate": 0.0, "entrust_diff": 0.0,
            "bid_grp": {n: [0.0, 0, 0] if px <= floor else [px, size, 1] for n in range(1, 6)}, "offer_grp": {n: [0.0, 0, 0] if px >= top else [px, size, 1] for n in range(1, 6)},
            "total_bidqty": size * 5, "total_offerqty": size * 5, "hsTimeStamp": float(b.now.strftime("%Y%m%d%H%M%S")) * 1000}
    return out


def get_gear_price(security, *args, **kwargs):
    some = {c: {k: v[k] for k in ("bid_grp", "offer_grp")} for c, v in get_snapshot(security).items()}
    return some[security] if isinstance(security, str) else some


def check_limit(security, *args, **kwargs):
    b, out = jq.RUN[0].board, {}
    for code in many(security):
        c = b.find(code)
        px, (top, floor) = b.price(c), allowed(c)
        out[code] = 1 if px >= top else -1 if px <= floor else 0
    return out


# ---------------------------------------------------------------- what is held
class Position(jq.PositionView):
    sid = property(lambda s: Key(s._c.text))
    security = symbol = sid
    business_type = property(lambda s: "stock" if s._c.kind == "stock" else "etf" if s._c.kind == "fund" else s._c.kind)
    long_amount = short_amount = today_long_amount = today_short_amount = long_pnl = short_pnl = 0
    margin_rate = contract_multiplier = 1
    delivery_date = None

    def __repr__(self):
        return f"<Position {{'sid': '{self.sid}', 'amount': {self.amount}, 'enable_amount': {self.enable_amount}, 'last_sale_price': {self.last_sale_price}, 'cost_basis': {self.cost_basis}}}>"

    def __getitem__(self, name):
        return getattr(self, name)


class Positions(dict):
    def __init__(self, board, codes=None):
        super().__init__({Key(p.code.text): Position(board, p.code) for p in board.positions.values()})
        self._b = board
        if codes is not None:
            keep = {own(c) for c in codes}
            for k in [k for k in self if str(k) not in keep]:
                del self[k]

    def __contains__(self, code):
        return isinstance(code, str) and dict.__contains__(self, Key(code))

    def __getitem__(self, code):
        return dict.__getitem__(self, Key(code)) if code in self else Position(self._b, self._b.find(code))

    def get(self, code, default=None):
        return self[code] if code in self else default


class Portfolio(jq.Portfolio):
    positions = property(lambda s: Positions(s._b))
    total_assets = jq.Portfolio.total_value
    start_date = property(lambda s: s._b.dates[s._b.lead])


class Context:
    def __init__(self, run):
        b = self._run_board = run.board
        self.portfolio, self.universe, self.initialized, self.recorded_vars = Portfolio(b), [], True, {}
        self.capital_base = b.first_cash
        self.sim_params = types.SimpleNamespace(capital_base=b.first_cash, data_frequency=run.frequency)
        self.commission = types.SimpleNamespace(tax=0.001, cost=0.0003, min_trade_cost=5.0)
        self.slippage = types.SimpleNamespace(volume_limit=0.25, price_impact=0.1)
        self.blotter = Blotter(b)

    current_dt = property(lambda s: s._run_board.now)
    previous_date = property(lambda s: s._run_board.dates[max(s._run_board.s - 1, 0)])


class Blotter:
    def __init__(self, board):
        self._b = board

    current_dt = property(lambda s: s._b.now)
    open_orders = property(lambda s: get_open_orders())


def get_position(security, *args, **kwargs):
    b = jq.RUN[0].board
    return Position(b, b.find(security))


def get_positions(security=None, *args, **kwargs):
    b = jq.RUN[0].board
    return Positions(b) if security is None else {Key(c): Position(b, b.find(c)) for c in many(security)}


# ---------------------------------------------------------------- orders
class OrderRow:
    def __init__(self, o):
        self._o = o

    id = order_id = entrust_no = property(lambda s: str(s._o.number))
    symbol = property(lambda s: own(s._o.code.text).replace(".SS", ".XSHG").replace(".SZ", ".XSHE"))
    sid = security = property(lambda s: Key(s._o.code.text))
    status = property(lambda s: STATES[s._o.status])
    amount = property(lambda s: int(s._o.amount))
    filled = filled_amount = property(lambda s: int(s._o.filled) * (1 if s._o.amount > 0 else -1))
    limit = price = property(lambda s: float(s._o.limit or s._o.price or 0.0))
    dt = created = property(lambda s: s._o.at)
    priceGear = 0

    def __getitem__(self, name):
        return getattr(self, name)


def told(o):
    return None if o is None else str(o._o.number)


def limit_of(price):
    return jq.LimitOrderStyle(float(price)) if isinstance(price, (int, float, np.number)) and price else None


def _by(name, kind):
    ask = getattr(jq, name)

    def send(security, value, limit_price=None, *args, **kwargs):
        return told(ask(security, kind(value), limit_of(limit_price)))
    send.__name__ = name
    return send


order, order_target = _by("order", int), _by("order_target", int)
order_value, order_target_value, order_percent, order_target_percent = (_by(n, float) for n in ("order_value", "order_target_value", "order_percent", "order_target_percent"))


def order_market(security, amount, market_type=None, limit_price=None, *args, **kwargs):
    return order(security, amount)


def get_order(order_id, *args, **kwargs):
    return [OrderRow(o) for o in jq.RUN[0].board.orders if str(o.number) == str(order_id)]


def get_orders(security=None, *args, **kwargs):
    b = jq.RUN[0].board
    return [OrderRow(o) for o in b.orders if o.at.date() == b.now.date() and (security is None or own(o.code.text) == own(security))]


def get_open_orders(security=None, *args, **kwargs):
    return [OrderRow(o) for o in jq.RUN[0].board.pending if security is None or own(o.code.text) == own(security)]


def get_all_orders(security=None, *args, **kwargs):
    return [{"symbol": str(o.sid), "entrust_no": o.id, "order_id": o.id, "amount": o.amount, "entrust_bs": 1 if o.amount > 0 else 2, "price": o.price, "status": o.status, "filled_amount": abs(o.filled)} for o in get_orders(security)]


def get_trades(*args, **kwargs):
    b = jq.RUN[0].board
    return {str(o.number): [[o.number, o.number, OrderRow(o).symbol, "\u4e70" if o.amount > 0 else "\u5356", o.filled, o.price, o.filled * o.price, o.at]] for o in b.orders if o.filled and o.at.date() == b.now.date()}


def cancel_order(order_param, *args, **kwargs):
    number = getattr(order_param, "id", order_param)
    number = number.get("entrust_no") if isinstance(number, dict) else number
    o = next((o for o in jq.RUN[0].board.pending if str(o.number) == str(number)), None)
    if o is not None:
        jq.RUN[0].board.cancel(o)


# ---------------------------------------------------------------- days, lists and figures
def _day(shift, day=None):
    b = jq.RUN[0].board
    day = b.now.date() if day is None else jq.day_of(day).date()
    near = jq.calendar_days(day - dt.timedelta(max(-shift, 0) * 2 + 15), day + dt.timedelta(max(shift, 0) * 2 + 15))
    at = next(i for i, d in enumerate(near) if d >= day)
    return near[at + shift]


def get_trading_day(day=0, *args, **kwargs):
    return _day(int(day))


def get_trading_day_by_date(query_date, day=0, *args, **kwargs):
    return _day(int(day), query_date).strftime("%Y-%m-%d")


def get_trade_days(start_date=None, end_date=None, count=None, *args, **kwargs):
    return np.array([d.strftime("%Y-%m-%d") for d in jq.get_trade_days(start_date, end_date, count)])


def get_all_trades_days(date=None, *args, **kwargs):
    b = jq.RUN[0].board
    return get_trade_days("2010-01-04", b.now if date is None else date)


def get_index_stocks(index_code, date=None, *args, **kwargs):
    return [own(c) for c in jq.get_index_stocks(index_code, date)]


def get_industry_stocks(industry_code, *args, **kwargs):
    return [own(c) for c in jq.grouped(industry_code)]


def get_Ashares(date=None, *args, **kwargs):  # noqa: N802
    return [own(c) for c in jq.get_all_securities(["stock"], date).index]


def get_etf_list(*args, **kwargs):
    return [n + (".SS" if n[0] == "5" else ".SZ") for n in jq.first_funds()]


def get_stock_status(stocks, query_type="ST", query_date=None, *args, **kwargs):
    b = jq.RUN[0].board
    return {c: query_type == "HALT" and not b.listed(b.find(c)) for c in many(stocks)}


def filter_stock_by_status(stocks, filter_type=("ST", "HALT", "DELISTING"), query_date=None, *args, **kwargs):
    b = jq.RUN[0].board
    return [c for c in many(stocks) if b.listed(b.find(c))]


def get_stock_info(stocks, field=None, *args, **kwargs):
    out = {}
    for c in many(stocks):
        i = jq.info_of(c)
        known = {"stock_name": i.display_name, "listed_date": str(i.start_date), "de_listed_date": "2900-01-01"}
        out[c] = {f: known.get(f) for f in many(field or "stock_name")}
    return out


def get_stock_name(stocks, *args, **kwargs):
    return {c: jq.info_of(c).display_name for c in many(stocks)}


def get_stock_blocks(stock_code, *args, **kwargs):
    jq.RUN[0].assume("industries and concepts are parts of the shares by name")
    b = jq.RUN[0].board
    word = jq.industry_of(b.find(stock_code))
    return {"HY": [[word + ".XBHS", word]], "ZJHHY": [[word + ".XBHS", word]], "GN": [], "DY": []}


FIGURES = {"total_value": ("market_cap", 1e8), "float_value": ("circulating_market_cap", 1e8), "a_floats": ("circulating_cap", 1e4), "a_shares": ("capitalization", 1e4), "total_shares": ("capitalization", 1e4),
           "turnover_rate": ("turnover_ratio", 1.0)}


def get_fundamentals(security, table, fields=None, date=None, *args, **kwargs):
    """[COMPANY-FIGURES]"""
    b, run, codes = jq.RUN[0].board, jq.RUN[0], many(security)
    run.figures_at = b.s if date is None else max(min(b.at(jq.day_of(date).date()), b.s), 1)
    out = pd.DataFrame(index=pd.Index(codes, name="secu_code"))
    for f in many(fields or ("total_value", "float_value", "turnover_rate")):
        if f in ("secu_code", "secu_abbr"):
            out[f] = codes
        elif f in ("trading_day", "end_date", "publ_date"):
            out[f] = str(b.dates[max(run.figures_at - 1, 0)])
        elif table == "valuation" and f in FIGURES:
            name, times = FIGURES[f]
            out[f] = np.asarray(jq.figure("valuation", name).take(codes), float) * times
        else:
            raise jq.unknown(f"company figure {table}.{f}")
    return out


def get_rsi(close, n=6, *args, **kwargs):
    import talib
    return talib.RSI(np.asarray(close, float), int(n))


# ---------------------------------------------------------------- the day
def run_daily(context, func, time="9:31", *args, **kwargs):
    h, m = (int(x) for x in str(time).split(":")[:2])
    jq.RUN[0].tasks.append((china.minute_of(h, m), func))


def run_interval(context, func, seconds=10, *args, **kwargs):
    jq.RUN[0].every.append((max(int(seconds) // 60, 1), func))


def set_commission(commission_ratio=0.0003, min_commission=5.0, type="STOCK", *args, **kwargs):  # noqa: A002
    """a bought and a sold share pay it, a sold one the tax too"""
    b = jq.RUN[0].board
    if isinstance(commission_ratio, (int, float)):
        kind = "fund" if str(type).upper() in ("ETF", "LOF") else "stock"
        b.fees[kind] = (float(commission_ratio), float(commission_ratio), 0.001 if kind == "stock" else 0.0, float(min_commission))


class Run(jq.Run):
    def __init__(self, board, text):
        super().__init__(board, text)
        self.frequency = "minute" if ON_MINUTES.search(text) else "day"     # [FREQUENCY]
        self.long, self.every, self.context = LONG.search(text) is not None, [], Context(self)

    def go(self, own_calls):
        """[AT-THE-CLOSE]"""
        b, handle = self.board, own_calls.get("handle_data")
        b.move(b.lead, 8, 30)
        jq.given(own_calls["initialize"], self.context)
        for s in range(b.lead, b.last):
            b.move(s, 8, 30)
            if own_calls.get("before_trading_start"):
                jq.given(own_calls["before_trading_start"], self.context, Data(self))
            for k, call, data in self.plan(handle):
                if k != b.k:
                    b.move(s, *((570 + k) // 60, (570 + k) % 60) if k < 0 else china.clock_of(k, k > MORNING) if k <= DAY else ((660 + k) // 60, (660 + k) % 60))
                jq.given(call, self.context, *([Data(self)] if data else []), loose=1 + data)
            b.move(s, 15, 0)
            if own_calls.get("after_trading_end"):
                b.move(s, 15, 30)
                jq.given(own_calls["after_trading_end"], self.context, Data(self))
            b.end_of_day()
            self.in_vain()

    def plan(self, handle) -> list:
        """[(minute, function, with data)] of a day"""
        if self.frequency == "day":
            return [(DAY, call, False) for _, call in self.tasks] + ([(DAY, handle, True)] if handle else [])
        some = [(k, 0, i, call, False) for i, (k, call) in enumerate(self.tasks)]
        some += [(k, 1, i, call, False) for i, (step, call) in enumerate(self.every) for k in range(step, DAY + 1, step)]
        some += [(k, 2, 0, handle, True) for k in range(1, DAY + 1)] if handle else []
        return [(k, call, data) for k, _, _, call, data in sorted(some, key=lambda x: x[:3])]


def ready(own_calls, module):
    return own_calls if "initialize" in own_calls else None


NAMES = {n: v for n, v in list(globals().items()) if n in (
    "get_history get_price get_snapshot get_gear_price check_limit get_position get_positions order order_target order_value order_target_value order_percent order_target_percent order_market get_order get_orders "
    "get_open_orders get_all_orders get_trades cancel_order get_trading_day get_trading_day_by_date get_trade_days get_all_trades_days get_index_stocks get_industry_stocks get_Ashares get_etf_list get_stock_status "
    "filter_stock_by_status get_stock_info get_stock_name get_stock_blocks get_fundamentals run_daily run_interval set_commission").split()}
NAMES.update(is_trade=lambda *a, **k: False, get_all_positions=lambda *a, **k: [], get_user_name=lambda *a, **k: "0", get_trade_name=lambda *a, **k: "backtest", permission_test=lambda *a, **k: True, get_research_path=lambda *a, **k: "./",
             get_RSI=get_rsi, get_current_kline_count=lambda *a, **k: max(min(jq.RUN[0].board.k, DAY), 0), cancel_order_ex=cancel_order, write_file=jq.write_file, read_file=jq.read_file, set_universe=jq.set_universe, log=jq.Log(),
             get_trend_data=jq.no_figures("get_trend_data"), get_cb_list=jq.no_figures("get_cb_list"), get_etf_info=jq.no_figures("get_etf_info"), get_individual_transaction=jq.no_figures("get_individual_transaction"),
             **{n: jq.nothing for n in ("set_benchmark set_slippage set_fixed_slippage set_volume_ratio set_limit_mode set_yesterday_position set_parameters set_email_info send_email send_qywx create_dir set_option record").split()})


def make_dir(path=None, *args, **kwargs):
    import os
    os.makedirs(os.path.join(".", str(path or "").lstrip("/")), exist_ok=True)


NAMES["create_dir"] = make_dir


def install(text: str, board) -> Run:
    import builtins
    run = Run(board, text)
    board.fees.update(stock=(0.0003, 0.0003, 0.001, 5.0), fund=(0.0003, 0.0003, 0.0, 5.0))
    names = dict(NAMES, context=run.context, g=run.g)
    for n, v in {**names, "np": np, "pd": pd, "datetime": dt, "talib": __import__("talib")}.items():
        if not hasattr(builtins, n):
            setattr(builtins, n, v)
    for name in ("ptrade", "ptrade.api", "ptradeAPI"):
        m = types.ModuleType(name)
        m.__dict__.update({k: v for k, v in names.items() if k != "context"}, __path__=[])
        sys.modules[name] = m
        if "." in name:
            setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)
    return run
