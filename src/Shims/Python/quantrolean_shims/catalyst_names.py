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
"""The names of Catalyst (Enigma's zipline for coins) that its algorithms use, on corpus bars. Written after its public documentation;
used by run_catalyst.py.

[ROUND-THE-CLOCK] Minutes come from one-minute bars around the clock, days are UTC days. In minute mode handle_data runs at every minute the
first pair has a bar of, in daily mode once a day at its last minute; data.current gives the bar that has just closed.
[NEXT-BAR] An order is worked on at the next bar: a market order fills at its close, a limit order when that close is not worse than the
limit (at the close), a stop order when the close has reached the stop. No fee, no slippage: the run's trades are priced later at
bid and ask.
[PART-BAR] data.history gives bars on the clock (30T: at :00 and :30), the last one the bar so far.
[DAYS-BEFORE] In daily mode the first 200 days of the bars (at most a quarter of them) are only there for data.history.
[DOLLAR-PAIR] A pair against a dollar coin is the coin's dollar market; a pair against another coin (eth_btc) is played as the dollar market
of its first coin, and one whose coin has no bars as a market no other pair of the run has: both are listed as substituted."""
from __future__ import annotations

import re
import sys
import types
from collections import OrderedDict

import numpy as np
import pandas as pd

DOLLARS = ("usd", "usdt", "usdc", "tusd", "busd", "dai", "eur", "gbp", "krw", "jpy")
FIELDS = {"price": "c", "close": "c", "open": "o", "open_price": "o", "high": "h", "low": "l", "volume": "v"}
MINUTE, HOUR, DAY = 60, 3600, 86400
UNITS = {"t": MINUTE, "min": MINUTE, "m": MINUTE, "minute": MINUTE, "h": HOUR, "hour": HOUR, "d": DAY, "day": DAY, "w": 7 * DAY}


class TradingPair:
    def __init__(self, name: str, sid: int, market, exchange: str = "poloniex"):
        self.symbol = self.asset_name = name
        self.sid, self.exchange, self._m = sid, exchange, market
        first, _, second = name.partition("_")
        self.market_currency = first
        self.quote_currency = self.base_currency = second or "usd"
        self.leverage, self.decimals = 1.0, 8
        self.min_trade_size, self.maker, self.taker, self.lot = 1e-8, 0.0, 0.0, 1e-8
        self.start_date = pd.Timestamp(int(market.t[0]), unit="s", tz="UTC")
        self.end_daily = self.end_minute = self.end_date = pd.Timestamp(int(market.t[-1]), unit="s", tz="UTC")
        self.trading_state = 1

    def __repr__(self):
        return f"TradingPair({self.sid} [{self.symbol}])"

    __str__ = __repr__

    def __hash__(self):
        return self.sid

    def __int__(self):
        return self.sid

    def __eq__(self, other):
        return isinstance(other, TradingPair) and other.sid == self.sid

    def __lt__(self, other):
        return self.sid < other.sid


class Bins:
    """the bars of n seconds of one market, from its first minute on; one without a minute repeats the last close"""

    def __init__(self, m, n: int):
        k = m.t // n
        self.first, count = int(k[0]), int(k[-1] - k[0]) + 1
        cut = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
        at = (k[cut] - self.first).astype(int)
        last = np.r_[cut[1:], len(k)] - 1
        full = np.zeros(count, bool)
        full[at] = True
        seat = np.maximum.accumulate(np.where(full, np.arange(count), 0))
        c = np.empty(count)
        c[at] = m.c[last]
        c = c[seat]
        o, h, l, v = c.copy(), c.copy(), c.copy(), np.zeros(count)
        o[at], h[at], l[at], v[at] = m.o[cut], np.maximum.reduceat(m.h, cut), np.minimum.reduceat(m.l, cut), np.add.reduceat(m.v, cut)
        self.n, self.o, self.h, self.l, self.c, self.v = n, o, h, l, c, v
        self.start = np.full(count, -1)     # the first minute of the bar
        self.start[at] = cut


class Position:
    __slots__ = ("asset", "sid", "amount", "cost_basis", "last_sale_price", "last_sale_date")

    def __init__(self, asset):
        self.asset = self.sid = asset
        self.amount = self.cost_basis = self.last_sale_price = 0.0
        self.last_sale_date = None

    def __repr__(self):
        return f"Position({{'asset': {self.asset}, 'amount': {self.amount}, 'cost_basis': {self.cost_basis}, 'last_sale_price': {self.last_sale_price}}})"


class Positions(dict):
    """asset -> Position; one that is not held reads as an empty position and stays out"""

    def __missing__(self, asset):
        return Position(asset)


class Order:
    def __init__(self, number, asset, amount, limit, stop, dt):
        self.id, self.asset, self.sid, self.amount, self.limit, self.stop, self.dt, self.created = f"{number:032x}", asset, asset, amount, limit, stop, dt, dt
        self.filled, self.status, self.commission, self.reason, self.executed_price, self.stop_reached = 0.0, 0, 0.0, None, None, False

    open = property(lambda self: self.status == 0)
    open_amount = property(lambda self: self.amount - self.filled)
    direction = property(lambda self: 1 if self.amount > 0 else -1)

    def __getitem__(self, name):
        return getattr(self, name)


class LimitOrder:
    def __init__(self, limit_price=None, stop_price=None, exchange=None):
        self.limit_price, self.stop_price = limit_price, stop_price


class StopLimitOrder(LimitOrder):
    pass


class MarketOrder(LimitOrder):
    def __init__(self, exchange=None):
        super().__init__()


class StopOrder(LimitOrder):
    def __init__(self, stop_price=None, exchange=None):
        super().__init__(None, stop_price)


class Portfolio:
    def __init__(self, engine):
        self._e = engine
        self.positions = Positions()
        self.start_date = None

    starting_cash = property(lambda self: self._e.capital)
    cash = property(lambda self: self._e.cash)
    positions_value = property(lambda self: self._e.held())
    positions_exposure = positions_value
    portfolio_value = property(lambda self: self._e.cash + self._e.held())
    pnl = property(lambda self: self.portfolio_value - self._e.capital)
    returns = property(lambda self: self.portfolio_value / self._e.capital - 1)
    capital_used = property(lambda self: self._e.cash - self._e.capital)


class Account:
    def __init__(self, engine):
        self._e = engine

    @property
    def leverage(self):
        whole = self._e.cash + self._e.held()
        return sum(abs(p.amount) * self._e.last(a) for a, p in self._e.portfolio.positions.items()) / whole if whole else 0.0

    gross_leverage = leverage
    net_leverage = property(lambda self: self._e.held() / ((self._e.cash + self._e.held()) or 1.0))
    settled_cash = property(lambda self: self._e.cash)
    available_funds = buying_power = settled_cash
    equity_with_loan = property(lambda self: self._e.cash + self._e.held())
    net_liquidation = equity_with_loan


class Exchange:
    def __init__(self, name, quote):
        self.name, self.quote_currency, self.base_currency, self.algo_namespace = name, quote, quote, "corpus"

    def get_candles(self, *args, **kwargs):
        raise NotImplementedError("the exchange itself is not reached")

    get_order = get_balances = tickers = get_orderbook = get_candles


class Exchanges(OrderedDict):
    """name -> Exchange; one the run was not given is there all the same (all have the same prices)"""

    def __missing__(self, name):
        self[name] = Exchange(name, next(iter(self.values())).quote_currency)
        return self[name]


class Blotter:
    def __init__(self, engine):
        self._e = engine

    open_orders = property(lambda self: self._e.waiting())
    orders = property(lambda self: {o.id: o for o in self._e.orders})


class Tables(dict):
    """several fields of several assets, field -> table of times x assets: what the programs ask of the pandas Panel they got"""

    def __getattr__(self, name):
        if name in self:
            return self[name]
        raise AttributeError(name)

    items = property(lambda self: pd.Index(list(self.keys())))
    major_axis = property(lambda self: next(iter(self.values())).index)
    minor_axis = property(lambda self: next(iter(self.values())).columns)
    iloc = property(lambda self: list(self.values()))

    def swapaxes(self, a, b):
        """items and minor axis changed over: asset -> table of times x fields"""
        if {a, b} not in ({0, 2}, {"items", "minor"}, {"items", "minor_axis"}):
            raise NotImplementedError(f"axes {a}, {b} of a panel")
        return Tables({x: pd.DataFrame({k: v[x] for k, v in dict.items(self)}) for x in self.minor_axis})

    def minor_xs(self, asset):
        return self.swapaxes(0, 2)[asset]

    def major_xs(self, day):
        return pd.DataFrame({k: v.loc[day] for k, v in dict.items(self)})


class BarData:
    """what handle_data sees"""

    def __init__(self, engine):
        self._e = engine

    current_dt = property(lambda self: self._e.stamp())
    current_session = property(lambda self: self._e.stamp().normalize())

    def _one(self, asset, field):
        m, i = asset._m, self._e.at(asset)
        if field == "last_traded":
            return pd.Timestamp(int(m.t[i]), unit="s", tz="UTC") if i >= 0 else pd.NaT
        if i < 0:
            return float("nan")
        if self._e.daily and field not in ("price", "close"):
            b = self._e.bins(asset, DAY)
            return float(getattr(b, FIELDS[field])[min(int(self._e.now // DAY) - b.first, len(b.c) - 1)])
        return float(getattr(m, FIELDS[field])[i])

    def current(self, assets, fields="price"):
        one, single = isinstance(assets, TradingPair), isinstance(fields, str)
        if one and single:
            return self._one(assets, fields)
        if one:
            return pd.Series({f: self._one(assets, f) for f in fields})
        if single:
            return pd.Series({a: self._one(a, fields) for a in assets})
        return pd.DataFrame({f: {a: self._one(a, f) for a in assets} for f in fields})

    def can_trade(self, assets):
        return self._e.at(assets) >= 0 if isinstance(assets, TradingPair) else pd.Series({a: self._e.at(a) >= 0 for a in assets})

    def is_stale(self, assets):
        return False if isinstance(assets, TradingPair) else pd.Series({a: False for a in assets})

    def history(self, assets, fields="price", bar_count=1, frequency="1d"):
        one, single = isinstance(assets, TradingPair), isinstance(fields, str)
        names = [fields] if single else list(fields)
        got = {a: self._e.history(a, names, int(bar_count), str(frequency)) for a in ([assets] if one else assets)}
        if one:
            index, values = got[assets]
            return pd.Series(values[0], index=index, name=assets) if single else pd.DataFrame(dict(zip(names, values)), index=index)
        tables = {f: pd.DataFrame({a: pd.Series(v[k], index=i) for a, (i, v) in got.items()}) for k, f in enumerate(names)}
        return tables[fields] if single else Tables(tables)


class Rule:
    """a day or time rule of schedule_function"""

    def __init__(self, kind, days=0, seconds=0):
        self.kind, self.days, self.seconds = kind, days, seconds


def _offset(offset=None, hours=None, minutes=None):
    return int(offset.total_seconds()) if offset is not None else (hours or 0) * HOUR + (minutes or 0) * MINUTE


class date_rules:
    every_day = staticmethod(lambda: Rule("day"))
    month_start = staticmethod(lambda days_offset=0: Rule("month", days_offset))
    month_end = staticmethod(lambda days_offset=0: Rule("month end", days_offset))
    week_start = staticmethod(lambda days_offset=0: Rule("week", days_offset))
    week_end = staticmethod(lambda days_offset=0: Rule("week", 6 - days_offset))


class time_rules:
    every_minute = staticmethod(lambda: Rule("minute"))
    market_open = staticmethod(lambda offset=None, hours=None, minutes=None, **_: Rule("time", seconds=_offset(offset, hours, minutes)))
    market_close = staticmethod(lambda offset=None, hours=None, minutes=None, **_: Rule("time", seconds=DAY - MINUTE - _offset(offset, hours, minutes)))


class Context:
    """the algorithm's own names; the platform's functions are there as methods too"""

    def __init__(self, engine):
        self.portfolio, self.account, self.blotter = engine.portfolio, Account(engine), Blotter(engine)
        self.exchanges = Exchanges((n.strip(), Exchange(n.strip(), engine.quote)) for n in engine.exchange.split(","))
        self.recorded_vars = engine.recorded
        self.live, self.simulate_orders, self.algo_namespace = False, True, "corpus"
        self.data_frequency, self.capital_base = "daily" if engine.daily else "minute", engine.capital
        self.sim_params = types.SimpleNamespace(data_frequency=self.data_frequency, capital_base=engine.capital)
        for name in API:
            setattr(self, name, globals()[name])


class Engine:
    current, stopped = None, False

    def __init__(self, world, initialize, handle_data=None, before=None, capital=None, daily=False, exchange=None, quote=None):
        self.world, self.initialize, self.handle, self.before = world, initialize, handle_data, before
        self.capital, self.daily, self.exchange, self.quote = float(capital or 100000.0), daily, str(exchange or "poloniex"), str(quote or "usd")
        self.cash, self.now, self.portfolio = self.capital, 0, Portfolio(self)
        self.assets, self.orders, self.live, self.fills, self.recorded, self.rules, self.rows = {}, [], [], [], {}, [], []
        self._bins, self._seat, self.steps, self.i = {}, {}, None, 0

    # ---- the markets
    def asset(self, name):
        name = str(name).lower().replace("/", "_").replace("-", "_")
        first, _, second = name.partition("_")
        if first in DOLLARS + ("btc",) and second and second not in DOLLARS:       # usdt_btc, btc_eth: as Poloniex wrote them
            name = f"{second}_{first}"
        if name not in self.assets:
            pair = self.assets[name] = TradingPair(name, len(self.assets) + 1, self.world.market(name), self.exchange.split(",")[0])
            if self.steps is not None:
                self._seat[pair] = np.searchsorted(pair._m.t, self.steps, "right") - 1
        return self.assets[name]

    def at(self, asset) -> int:
        """the asset's newest minute"""
        return int(np.searchsorted(asset._m.t, self.now, "right")) - 1 if self.steps is None else int(self._seat[asset][self.i])

    def last(self, asset) -> float:
        i = self.at(asset)
        return float(asset._m.c[i]) if i >= 0 else float("nan")

    def held(self) -> float:
        return sum(p.amount * self.last(a) for a, p in self.portfolio.positions.items())

    def stamp(self):
        return pd.Timestamp(int(self.now), unit="s", tz="UTC")

    def bins(self, asset, n) -> Bins:
        if (asset, n) not in self._bins:
            self._bins[asset, n] = Bins(asset._m, n)
        return self._bins[asset, n]

    def history(self, asset, names, count, frequency):
        """(times, [values of each field]) of the last count bars, the newest one so far [PART-BAR]"""
        m = re.fullmatch(r"(\d*)\s*([A-Za-z]+)", frequency.strip())
        if not m or m[2].lower() not in UNITS:
            raise ValueError(f"history frequency {frequency}")
        n = int(m[1] or 1) * UNITS[m[2].lower()]
        b, i = self.bins(asset, n), self.at(asset)
        k = int(self.now // n) - b.first
        if i < 0 or k < 0:
            raise ValueError(f"no bars of {asset.symbol} yet")
        lo, whole = max(0, k - count + 1), min(k, len(b.c))
        head, mk, out = b.start[k] if k < len(b.c) else -1, asset._m, []
        for f in (FIELDS[x] for x in names):
            if head < 0 or head > i:                                    # no minute of it yet
                x = 0.0 if f == "v" else mk.c[i]
            else:
                x = mk.c[i] if f == "c" else mk.o[head] if f == "o" else mk.h[head:i + 1].max() if f == "h" else mk.l[head:i + 1].min() if f == "l" else mk.v[head:i + 1].sum()
            v = getattr(b, f)[lo:whole].tolist()
            out.append(v + [float(x)] * (k + 1 - lo - len(v)))
        return pd.to_datetime((np.arange(lo, k + 1) + b.first) * n, unit="s", utc=True), out

    # ---- the orders
    def order(self, asset, amount, limit=None, stop=None, style=None):
        if style is not None:
            limit, stop = limit or style.limit_price, stop or style.stop_price
        amount = float(amount)
        if not np.isfinite(amount) or abs(amount) < 1e-8:
            return None
        o = Order(len(self.orders) + 1, asset, amount, float(limit) if limit else None, float(stop) if stop else None, self.stamp())
        self.orders.append(o)
        self.live.append(o)
        return o.id

    def waiting(self, asset=None):
        out = {}
        for o in self.live:
            out.setdefault(o.asset, []).append(o)
        return out if asset is None else out.get(asset, [])

    def cancel(self, order):
        for o in list(self.live):
            if o.id == getattr(order, "id", order):
                o.status = 2
                self.live.remove(o)

    def work(self):
        """[NEXT-BAR]"""
        for o in list(self.live):
            px, up = self.last(o.asset), o.amount > 0
            if not px > 0:
                continue
            if o.stop is not None and not o.stop_reached:
                if not (px >= o.stop if up else px <= o.stop):
                    continue
                o.stop_reached = True
            if o.limit is not None and not (px <= o.limit if up else px >= o.limit):
                continue
            self.live.remove(o)
            o.filled, o.status, o.executed_price = o.amount, 1, px
            self.fill(o.asset, o.amount, px)

    def fill(self, asset, q, px):
        book = self.portfolio.positions
        p = book.get(asset) or Position(asset)
        after = p.amount + q
        if p.amount * q >= 0:
            p.cost_basis = (p.cost_basis * p.amount + px * q) / after
        elif p.amount * after < 0:
            p.cost_basis = px
        p.amount, p.last_sale_price, p.last_sale_date = after, px, self.stamp()
        if abs(after) < 1e-9:
            book.pop(asset, None)
        else:
            book[asset] = p
        self.cash -= q * px
        self.fills.append((int(self.now) + MINUTE, asset, q, px))

    # ---- the run
    def due(self, day_rule, time_rule, new_day) -> bool:
        if time_rule is None or self.daily:
            if not new_day:
                return False
        elif time_rule.kind == "time" and self.now % DAY // MINUTE != time_rule.seconds // MINUTE:
            return False
        when = self.stamp()
        kind, days = (day_rule.kind, day_rule.days) if day_rule else ("day", 0)
        return kind == "day" or when.weekday() == days if kind in ("day", "week") else when.day == 1 + days if kind == "month" else when.days_in_month - when.day == days

    def run(self, over=lambda: False) -> pd.DataFrame:
        before, Engine.current = Engine.current, self
        try:
            self.now = self.world.first(self.daily)
            context, data = Context(self), BarData(self)
            self.initialize(context)
            lead = next(iter(self.assets.values()), None) or self.asset("btc_usdt")
            steps = self.world.steps(lead._m, self.daily)
            self._seat = {a: np.searchsorted(a._m.t, steps, "right") - 1 for a in self.assets.values()}
            self.steps, day = steps, -1
            for i, now in enumerate(steps.tolist()):
                self.i, self.now = i, now
                if self.live:
                    self.work()
                new, day = now // DAY != day, now // DAY
                if new:
                    if over():
                        self.stopped = True
                        break
                    if self.before is not None:
                        self.before(context, data)
                for f, d, t in self.rules:
                    if self.due(d, t, new):
                        f(context, data)
                if self.handle is not None:
                    self.handle(context, data)
                if i + 1 == len(steps) or steps[i + 1] // DAY != day:
                    held = self.held()
                    self.rows.append({"date": now, "portfolio_value": self.cash + held, "cash": self.cash, "positions_value": held, **self.recorded})
        finally:
            Engine.current = before
        return self.table()

    def table(self) -> pd.DataFrame:
        """the performance table run_algorithm returns, a row a day"""
        t = pd.DataFrame(self.rows or [{"date": self.now, "portfolio_value": self.capital, "cash": self.capital, "positions_value": 0.0}])
        t.index = pd.to_datetime(t.pop("date"), unit="s", utc=True).rename(None)
        v = t["portfolio_value"]
        t["ending_cash"], t["starting_cash"], t["pnl"] = t["cash"], t["cash"].shift(1, fill_value=self.capital), v.diff().fillna(v.iloc[0] - self.capital)
        t["returns"], t["algorithm_period_return"], t["max_drawdown"] = v.pct_change().fillna(v.iloc[0] / self.capital - 1), v / self.capital - 1, (v / v.cummax() - 1).cummin()
        for name in ("benchmark_period_return", "alpha", "beta", "sharpe", "sortino", "leverage"):
            if name not in t:
                t[name] = 0.0
        days = {}
        for at, a, q, px in self.fills:
            days.setdefault((at - MINUTE) // DAY, []).append({"sid": a, "amount": q, "price": px, "commission": None, "dt": pd.Timestamp(at, unit="s", tz="UTC")})
        t["transactions"] = [days.get(int(x.timestamp()) // DAY, []) for x in t.index]
        t["orders"], t["positions"] = [[] for _ in t.index], [[] for _ in t.index]
        return t


def _now() -> Engine:
    if Engine.current is None:
        raise RuntimeError("called outside of an algorithm")
    return Engine.current


def symbol(name, exchange_name=None, **_):
    return _now().asset(name)


def symbols(*names, **_):
    return [symbol(n) for n in names]


def sid(number):
    return next((a for a in _now().assets.values() if a.sid == number), None) or symbol("btc_usdt")


def order(asset, amount, limit_price=None, stop_price=None, style=None):
    return _now().order(asset, amount, limit_price, stop_price, style)


def order_value(asset, value, limit_price=None, stop_price=None, style=None):
    return order(asset, value / _now().last(asset), limit_price, stop_price, style)


def order_percent(asset, percent, limit_price=None, stop_price=None, style=None):
    return order_value(asset, percent * _now().portfolio.portfolio_value, limit_price, stop_price, style)


def order_target(asset, target, limit_price=None, stop_price=None, style=None):
    return order(asset, target - _now().portfolio.positions[asset].amount, limit_price, stop_price, style)


def order_target_value(asset, target, limit_price=None, stop_price=None, style=None):
    return order_target(asset, target / _now().last(asset), limit_price, stop_price, style)


def order_target_percent(asset, target, limit_price=None, stop_price=None, style=None):
    return order_target_value(asset, target * _now().portfolio.portfolio_value, limit_price, stop_price, style)


def get_open_orders(asset=None):
    return _now().waiting(asset)


def get_order(order_id, asset_or_symbol=None, return_price=False, **_):
    o = next((o for o in _now().orders if o.id == getattr(order_id, "id", order_id)), None)
    return (o, o.executed_price if o else None) if return_price else o


def cancel_order(order_param, *_, **__):
    _now().cancel(order_param)


def record(*args, **kwargs):
    _now().recorded.update(zip(args[::2], args[1::2]))
    _now().recorded.update(kwargs)


def get_datetime(tz=None):
    return _now().stamp() if tz is None else _now().stamp().tz_convert(tz)


def schedule_function(func, date_rule=None, time_rule=None, half_days=True, calendar=None, date_rules=None, time_rules=None):
    _now().rules.append((func, date_rule or date_rules, time_rule or time_rules))


def get_environment(field="platform"):
    return {"platform": "catalyst", "arena": "backtest", "data_frequency": "daily" if _now().daily else "minute", "capital_base": _now().capital}.get(field)


def _quiet(*args, **kwargs):
    return None


set_benchmark = set_commission = set_slippage = set_max_leverage = set_long_only = set_max_position_size = set_max_order_size = set_max_order_count = _quiet
set_do_not_order_list = set_symbol_lookup_date = set_cancel_policy = _quiet


def attach_pipeline(*args, **kwargs):
    raise NotImplementedError("a pipeline over the coins of an exchange")


pipeline_output = get_dataset = fetch_csv = attach_pipeline

API = ("symbol symbols sid order order_value order_percent order_target order_target_value order_target_percent get_open_orders get_order cancel_order record get_datetime "
       "schedule_function get_environment set_benchmark set_commission set_slippage set_max_leverage set_long_only set_max_position_size set_max_order_size "
       "set_max_order_count set_do_not_order_list set_symbol_lookup_date set_cancel_policy attach_pipeline pipeline_output get_dataset fetch_csv").split()


def extract_transactions(perf):
    rows = [x for day in perf["transactions"] for x in day] if "transactions" in perf else []
    return pd.DataFrame(rows).set_index("dt") if rows else pd.DataFrame(columns=["sid", "amount", "price", "commission"])


def exchange_symbols(*_, **__):
    return {n: {"symbol": n, "start_date": "2015-01-01"} for n in ("btc_usdt", "eth_usdt", "ltc_usdt", "xrp_usdt", "bch_usdt")}


def modules(run_algorithm, trading_algorithm) -> dict:
    """the modules an algorithm imports from"""
    def module(name, **names):
        m = types.ModuleType(name)
        m.__path__ = []
        m.__dict__.update(names)
        return m

    def kinds(base, names, body=None):
        return {n: type(n, base, dict(body or {})) for n in names.split()}
    api = {n: globals()[n] for n in API} | {"date_rules": date_rules, "time_rules": time_rules}
    stats = dict(extract_transactions=extract_transactions, get_pretty_stats=lambda *a, **k: "", set_print_settings=_quiet)
    paths = dict(ensure_directory=_quiet, data_path=lambda *a, **k: "data", data_root=lambda *a, **k: "data", catalyst_root=lambda *a, **k: "data")
    costs = kinds((), "PerShare PerTrade PerDollar VolumeShareSlippage FixedSlippage TradingPairFeeSchedule TradingPairFixedSlippage", {"__init__": lambda self, *a, **k: None})
    errors = kinds((Exception,), "UnsupportedOrderParameters SymbolNotFound SymbolNotFoundOnExchange NoDataAvailableOnExchange ExchangeRequestError PricingDataNotLoadedError "
                                 "OrphanOrderError ExchangeSymbolsNotFound")
    pair = dict(TradingPair=TradingPair, Asset=TradingPair)
    out = {"catalyst": module("catalyst", run_algorithm=run_algorithm, TradingAlgorithm=trading_algorithm, __version__="0.5")}
    for name, names in {
            "api": api, "algorithm": dict(TradingAlgorithm=trading_algorithm), "assets": pair, "assets._assets": pair, "errors": errors, "finance": {},
            "finance.execution": dict(MarketOrder=MarketOrder, LimitOrder=LimitOrder, StopOrder=StopOrder, StopLimitOrder=StopLimitOrder),
            "finance.commission": costs, "finance.slippage": costs, "exchange": {}, "exchange.utils": {}, "exchange.exchange_errors": errors,
            "exchange.stats_utils": stats, "exchange.utils.stats_utils": stats, "exchange.exchange_utils": dict(get_exchange_symbols=exchange_symbols),
            "exchange.utils.exchange_utils": dict(get_exchange_symbols=exchange_symbols), "protocol": dict(Portfolio=Portfolio, Positions=Positions, Position=Position, BarData=BarData),
            "utils": {}, "utils.run_algo": dict(run_algorithm=run_algorithm), "utils.paths": paths, "utils.events": dict(date_rules=date_rules, time_rules=time_rules)}.items():
        m = out["catalyst." + name] = module("catalyst." + name, **names)
        parent, _, own = ("catalyst." + name).rpartition(".")
        setattr(out[parent], own, m)
    return out


def install(run_algorithm, trading_algorithm) -> None:
    sys.modules.update(modules(run_algorithm, trading_algorithm))
