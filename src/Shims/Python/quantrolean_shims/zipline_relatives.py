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
"""[RELATIVES] Platforms whose algorithms are zipline algorithms under another package name, for run_zipline.py: Blueshift,
pylivetrader, RustyBT and pipeline_live (Quantopian's pipeline for pylivetrader).

- <platform>.<module> is zipline.<module> wherever QuantroLean's zipline has that module, with the few names the platform
  adds (blueshift_api). A module only the repository holds (blueshift/library/...) comes from there; blueshift_library is that
  library's older name, and a package of it answers with the names of all its modules (the platform's own copy does).
- A name neither has answers every use and decides nothing (result.json old_api lists it); a function that places or times
  an order and is not built (NOT_BUILT) stops the run with its name.
- Blueshift: runs on minutes; stops, targets and calls put off or tied to data and trades work every minute [EVERY-MINUTE];
  bars without gaps, "close" is the last there is [NO-GAPS]; the bars of an asset first; an order's words for its broker are
  left out; market_open(5) counts minutes; context.orders, open_orders, mode, broker and position.quantity.
- pipeline_live's price, factor and filter modules are the pipeline's own; its company tables are quantopian_names.Group.
- [CALENDARS] trading_calendars and exchange_calendars, zipline's calendars as packages of their own, hand out those of
  QuantroLean's zipline (zipline.utils.calendar_utils) where the package itself is not installed."""
from __future__ import annotations

import functools
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import os
import re
import sys
import types

from quantrolean_shims import old_zipline, quantopian_names
from quantrolean_shims.quiet import Quiet
from quantrolean_shims.runner_common import repo_sources

TOPS = ("blueshift", "pylivetrader", "rustybt", "pipeline_live")
LIBRARY = "blueshift_library"
NOT_BUILT = frozenset({"order_with_stoploss", "order_with_takeprofit"})
UNUSED = ("product_type", "order_validity", "remark", "ioc")       # an Indian broker's words for an order


def open_orders(asset=None):
    """Blueshift's get_open_orders: {order id: order}"""
    import zipline.api as api
    got = api.get_open_orders()
    return {o.id: o for a, orders in got.items() for o in orders if asset is None or a == asset}


def cancel_all_open_orders(*args, **kwargs):
    import zipline.api as api
    for i in open_orders():
        api.cancel_order(i)


def square_off(assets=None, *args, **kwargs):
    """close the positions in these assets, or every position"""
    import zipline.api as api
    held = [a for a, p in old_zipline.algo().portfolio.positions.items() if p.amount]
    if assets is not None and not hasattr(assets, "portfolio"):
        want = set(assets) if isinstance(assets, (list, tuple, set)) else {assets}
        held = [a for a in held if a in want]
    for a in held:
        for i in open_orders(a):
            api.cancel_order(i)
        api.order_target(a, 0)


class LiveFigures(quantopian_names.Group):
    """IEXKeyStats, IEXCompany, PolygonCompany: their own words for the company figures"""

    def __getattr__(self, name):
        return super().__getattr__({"marketcap": "market_cap", "sharesOutstanding": "shares_outstanding", "companyName": "legal_name"}.get(name, name))


def _nothing(*args, **kwargs):
    return None


def _live(leaf):
    """a module of pipeline_live.data.<source>"""
    import zipline.pipeline.data as data
    import zipline.pipeline.factors as factors
    if leaf == "pricing":
        return {"USEquityPricing": data.USEquityPricing}
    if leaf == "factors":
        return old_zipline._public(factors)
    if leaf == "filters":
        return {"IsPrimaryShareEmulation": quantopian_names.every_share, "IsPrimaryShare": quantopian_names.every_share}
    if leaf == "fundamentals":
        figures = LiveFigures()
        return {"IEXKeyStats": figures, "IEXCompany": figures, "PolygonCompany": figures}
    return {}


def every_nth(minutes):
    """Blueshift's time_rules.every_nth_minute(n), every_nth_hour(n), every_minute(): at each such minute since the open"""
    import pandas as pd
    from zipline.utils.events import StatelessRule, _session_index

    class Rule(StatelessRule):
        many = True

        def should_trigger(self, dt):
            i = _session_index(self.cal, dt)
            since = (pd.Timestamp(dt).value - int(self.cal._open_ns[i])) // 60_000_000_000 if i >= 0 else 0
            return since > 0 and since % step == 0
    step = max(1, int(minutes))
    return Rule()


def at(clock):
    """time_rules.at("15:00"): that minute on the exchange's clock; one before the open (an algorithm for Mumbai, 09:15) is the first of the day"""
    import pandas as pd
    from zipline.utils.events import StatelessRule, _session_index

    class Rule(StatelessRule):
        def should_trigger(self, dt):
            ts = pd.Timestamp(dt)
            ts = (ts if ts.tzinfo else ts.tz_localize("UTC")).tz_convert(self.cal.tz)
            if (ts.hour, ts.minute) == want:
                return True
            i = _session_index(self.cal, dt)
            if i < 0 or ts.value != int(self.cal._open_ns[i]) + 60_000_000_000:
                return False
            return want < (ts.hour, ts.minute) and int(self.cal._close_ns[i] - self.cal._open_ns[i]) < 86_400_000_000_000
    want = (clock.hour, clock.minute) if hasattr(clock, "minute") else tuple(int(x) for x in str(clock).split(":")[:2])
    return Rule()


class Minutely:
    """[EVERY-MINUTE] what the platform does for an algorithm at each minute: the stops and targets it set, the calls it put off.
    A stop is read at the minute's price: PERCENT the share of the entry price, PRICE a price, PNL money; trailing: from the best
    price since; the position is closed at the market and on_stoploss(context, asset) is called"""

    def __init__(self):
        self.run, self.lines, self.calls, self.told, self.held = None, {}, [], {"data": [], "trade": []}, {}

    def start(self):
        run = old_zipline.algo()
        if run is not self.run:
            self.run, self.lines, self.calls, self.told, self.held = run, {}, [], {"data": [], "trade": []}, {}
            rule = every_nth(1)
            rule.cal = run.trading_calendar
            run.add_event(rule, self.minute)
        return run

    def line(self, kind):
        def put(asset, method="PERCENT", target=0.0, on=None, trailing=False, **more):
            self.start()
            on = on or more.get("on_stoploss") or more.get("on_takeprofit")
            self.lines[asset, kind] = [str(getattr(method, "name", method)).upper(), float(target), on, bool(trailing), None, False]
        return put

    def off(self, kind):
        def drop(asset, *args, **kwargs):
            self.lines.pop((asset, kind), None)
        return drop

    def later(self, func, delay=0):
        import pandas as pd
        run = self.start()
        self.calls.append((run.get_datetime() + pd.Timedelta(minutes=float(delay or 1)), func))

    def on(self, what):
        """on_data(f): f(context, data) every minute; on_trade(f): after a minute in which a position changed"""
        def add(func):
            self.start()
            self.told[what].append(func)
        return add

    def silent(self, what):
        return lambda *args: self.told[what].clear()

    def minute(self, context, data):
        import zipline.api as api
        now = self.run.get_datetime()
        due = [c for c in self.calls if c[0] <= now]
        self.calls = [c for c in self.calls if c[0] > now]
        for _when, func in due:
            func(context, data)
        held = {a: p.amount for a, p in self.run.portfolio.positions.items()}
        changed, self.held = held != self.held, held
        for func in self.told["data"] + (self.told["trade"] if changed else []):
            func(context, data)
        for (asset, kind), line in list(self.lines.items()):
            method, target, on, trailing, best, held = line
            p = self.run.portfolio.positions.get(asset)
            if not p or not p.amount:
                if held:
                    self.lines.pop((asset, kind), None)     # the position it was for is closed
                continue
            price, side = float(data.current(asset, "price")), 1 if p.amount > 0 else -1
            if price != price:
                continue
            gain = {"PRICE": side * (price - target), "PNL": p.amount * (price - p.cost_basis)}.get(method, side * (price / p.cost_basis - 1))
            line[4], line[5] = gain if best is None else max(best, gain), True
            level = 0.0 if method == "PRICE" else target if kind == "target" else (line[4] if trailing else 0.0) - target
            if gain >= level if kind == "target" else gain <= level:
                for k in ("stop", "target"):
                    self.lines.pop((asset, k), None)
                for i in open_orders(asset):
                    api.cancel_order(i)
                api.order_target(asset, 0)
                if on:
                    on(context, asset)


MINUTELY = Minutely()


def blueshift_context():
    """what Blueshift's context, account and positions have beside zipline's: context.orders and open_orders by order id, mode,
    broker, account.net_exposure, position.quantity and get_exposure()"""
    from zipline.algorithm import TradingAlgorithm
    from zipline.protocol import Account, Position
    for owner, more in ((old_zipline._REAL or TradingAlgorithm, {"mode": "BACKTEST", "broker": types.SimpleNamespace(name="regT"),
                                            "orders": property(lambda self: dict(self.blotter.orders)), "open_orders": property(lambda self: open_orders())}),
                        (Account, {"net_exposure": property(lambda self: self.total_positions_exposure)}),
                        (Position, {"quantity": property(lambda self: self.amount),
                                    "get_exposure": lambda self: self.amount * self.last_sale_price})):
        for n, value in more.items():
            if n not in vars(owner):
                setattr(owner, n, value)


def _without(func):
    """a function of zipline's that takes and leaves out UNUSED"""
    @functools.wraps(func)
    def call(*args, **kwargs):
        return func(*args, **{k: v for k, v in kwargs.items() if k not in UNUSED})
    return call


def blueshift_api():
    """[BLUESHIFT] what blueshift.api has beside zipline's names, or in another form"""
    import zipline.utils.events as events

    class time_rules(events.time_rules):
        every_nth_minute = staticmethod(every_nth)
        every_minute = staticmethod(lambda: every_nth(1))
        every_nth_hour = staticmethod(lambda n=1: every_nth(60 * int(n)))

    class date_rules(events.date_rules):
        everyday = events.date_rules.every_day

    for name in ("market_open", "market_close"):                # market_open(5): minutes
        real = getattr(events.time_rules, name)
        setattr(time_rules, name, staticmethod(lambda offset=None, *a, _real=real, **k: _real(minutes=offset) if isinstance(offset, (int, float)) and offset
                                               else _real(None if isinstance(offset, (int, float)) else offset, *a, **k)))

    def schedule_function(func, date_rule=None, time_rule=None, *args, **kwargs):
        run = old_zipline.algo()
        many = getattr(time_rule, "many", False)
        if not many or run.sim_params.data_frequency != "minute":
            return run.schedule_function(func, date_rule, None if many else time_rule)
        rule = (date_rule or date_rules.every_day()) & time_rule
        rule.cal = run.trading_calendar
        return run.add_event(rule, func)

    time_rules.at = staticmethod(at)
    import zipline.api as api
    more = {n: _without(f) for n, f in vars(api).items() if callable(f) and (n in ("symbol", "symbols") or n.startswith("order"))}
    more |= {"set_stoploss": MINUTELY.line("stop"), "set_takeprofit": MINUTELY.line("target"), "remove_stoploss": MINUTELY.off("stop"),
             "remove_takeprofit": MINUTELY.off("target"), "schedule_once": MINUTELY.later, "schedule_later": MINUTELY.later,
             "on_data": MINUTELY.on("data"), "on_trade": MINUTELY.on("trade"), "off_data": MINUTELY.silent("data"),
             "off_trade": MINUTELY.silent("trade"), "log_info": _nothing, "get_context": old_zipline.algo,
             "set_algo_parameters": _nothing, "set_cooloff_period": _nothing}
    return more | {"get_open_orders": open_orders, "cancel_all_open_orders": cancel_all_open_orders, "square_off": square_off,
            "set_account_currency": _nothing, "time_rules": time_rules, "date_rules": date_rules,
            "schedule_function": schedule_function}


FREQUENCY = re.compile(r"^\s*(\d*)\s*(m|min|minute|[tT]|[hH]|hour|[dD]|day)s?\s*$")
MINUTES = {"m": 1, "t": 1, "h": 60, "d": 1440}
HOW = {"open": "first", "high": "max", "low": "min", "close": "last", "price": "last", "volume": "sum"}
TABLES = {"asset first": False}


def in_steps(table, field, minutes):
    """bars of whole clock steps of a table of minutes (time by asset), each with the stamp of its last minute; what is
    missing is left out of a bar as pandas' first, max, min, last and sum do"""
    import numpy as np
    import pandas as pd
    if not len(table):
        return table
    ns = table.index.asi8 - 60_000_000_000 if table.index.unit == "ns" else table.index.as_unit("ns").asi8 - 60_000_000_000
    step = ns // (minutes * 60_000_000_000)
    first = np.flatnonzero(np.r_[True, step[1:] != step[:-1]])
    last = np.r_[first[1:], len(step)] - 1
    how, x = HOW[field], table.to_numpy(dtype=float)
    seen, at = ~np.isnan(x), np.arange(len(x))[:, None]
    if how == "sum":
        out = np.add.reduceat(np.where(seen, x, 0.0), first, axis=0)
    elif how in ("max", "min"):
        out = (np.fmax if how == "max" else np.fmin).reduceat(x, first, axis=0)
    else:
        none = -1 if how == "last" else len(x)
        k = (np.maximum if how == "last" else np.minimum).reduceat(np.where(seen, at, none), first, axis=0)
        out = np.where(k == none, np.nan, np.take_along_axis(x, np.clip(k, 0, len(x) - 1), axis=0))
    return pd.DataFrame(out, index=table.index[last], columns=table.columns)


def no_gaps(tables, read):
    """[NO-GAPS] Blueshift hands out the bars an asset has, zipline a line of nothing for a minute without a trade: such a minute
    gets the last close and no volume here, as every table keeps one row for all its assets"""
    price, out = None, {}
    for f, t in tables.items():
        missing = t.isna()
        if f == "volume":
            t = t.fillna(0.0)
        elif missing.to_numpy().any():
            if price is None:
                price = (tables["close"] if "close" in tables else read("close")).ffill().bfill()
            t = t.where(~missing, price)
        out[f] = t
    return out


def bar_history(cls):
    """[MORE-FREQUENCIES] data.history(..., "30T"), "5min", "1h", "1D": bars of whole clock steps made from the minutes, each
    with the stamp of its last minute, the running one last. Blueshift lists several assets with several fields asset first
    (prices.xs(asset)), one asset with several fields as a plain table"""
    from zipline._protocol import stacked
    real = cls.history

    def bars(self, assets, field, count, minutes):
        import pandas as pd
        table = real(self, assets, field, count * minutes, "1m")
        return in_steps(table, field, minutes).iloc[-count:]

    def history(self, assets, fields, bar_count, frequency):
        import pandas as pd
        got = FREQUENCY.match(str(frequency))
        minutes = int(got[1] or 1) * MINUTES[got[2][0].lower()] if got else 0
        many = isinstance(fields, (list, tuple))
        single = not isinstance(assets, (list, tuple, set, pd.Index, dict))
        plain = {0: frequency, 1: "1m", 1440: "1d"}.get(minutes)
        if plain and not TABLES["asset first"]:
            out = real(self, assets, fields, int(bar_count), plain)
        elif minutes > 1440:
            raise NotImplementedError(f"data.history(..., {frequency!r})")
        else:
            if not plain:
                old_zipline.used("history " + str(frequency))
            names = [assets] if single else list(assets)
            names_of = list(fields) if many else [fields]
            read = (lambda f: real(self, names, f, int(bar_count), plain)) if plain else lambda f: bars(self, names, f, int(bar_count), minutes)
            tables = {f: read(f) for f in names_of}
            if TABLES["asset first"]:
                tables = no_gaps(tables, read)
            if many:
                out = stacked(tables, names_of)
            else:
                out = tables[fields][assets] if single else tables[fields]
        if many and TABLES["asset first"] and isinstance(out, pd.DataFrame) and isinstance(out.index, pd.MultiIndex):
            out = out.droplevel(1) if single else out.swaplevel().sort_index(level=0, sort_remaining=True)
        return out

    def named(real):
        """data.current(asset, columns="close"), data.history(asset, columns=..., nbars=...)"""
        def call(self, assets, *args, **kwargs):
            for new, old in (("columns", "fields"), ("nbars", "bar_count")):
                if new in kwargs:
                    kwargs[old] = kwargs.pop(new)
            return real(self, assets, *args, **kwargs)
        return call
    cls.history = named(history)
    if hasattr(cls, "current"):
        now = cls.current

        def current(self, assets, fields):
            """Blueshift's close is the last there is"""
            if not TABLES["asset first"] or fields != "close" and (isinstance(fields, str) or "close" not in fields):
                return now(self, assets, fields)
            if fields == "close":
                return now(self, assets, "price")
            out = now(self, assets, fields)
            out["close"] = now(self, assets, "price")
            return out
        cls.current = named(current)


def sources(folder):
    """the repository's texts that may name the strategy's assets: of a platform package only its library, not its examples"""
    if not folder or not any(os.path.isdir(os.path.join(folder, t)) for t in TOPS):
        return repo_sources(folder)
    out = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if os.path.isdir(path):
            out += repo_sources(os.path.join(path, "library") if name in TOPS else path)
    return out


def model(name):
    """the zipline module that stands for <platform>[.<module>], None: there is none"""
    full = "zipline" + name[name.index("."):] if "." in name else "zipline"
    try:
        return importlib.import_module(full) if importlib.util.find_spec(full) is not None else None
    except ImportError:
        return None


class Relatives(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        top = fullname.partition(".")[0]
        if top != LIBRARY and top not in TOPS:
            return None
        if top == LIBRARY or "." not in fullname or top == "pipeline_live" or shelf(fullname) or model(fullname) is not None:
            return importlib.util.spec_from_loader(fullname, self, is_package=True)
        return None         # the repository's own, else the finder of missing modules

    def create_module(self, spec):
        if spec.name.partition(".")[0] == LIBRARY:
            return importlib.import_module("blueshift.library" + spec.name[len(LIBRARY):])
        return types.ModuleType(spec.name)

    def exec_module(self, m):
        name = m.__spec__.name
        if name.partition(".")[0] == LIBRARY:
            return
        parts = name.split(".")
        m.__path__ = [f for f in (os.path.join(p, *parts) for p in sys.path) if os.path.isdir(f)]
        if parts[:2] == ["blueshift", "library"]:
            m.__getattr__ = _on_the_shelf
            return
        if parts[0] == "pipeline_live":
            m.__dict__.update(_live(parts[-1]))
        else:
            m.__dict__.update(old_zipline._public(model(name)))
        extra = blueshift_api() if name == "blueshift.api" else {}
        if name == "blueshift.api":
            blueshift_context()
        TABLES["asset first"] = TABLES["asset first"] or parts[0] == "blueshift"
        if parts[1:] == ["api"]:
            for n in NOT_BUILT - set(vars(m)):
                extra[n] = _not_built(f"{name}.{n}")
        if name.endswith("finance"):
            extra.update({n: importlib.import_module(f"{name}.{n}") for n in ("commission", "slippage")})
        m.__dict__.update(extra)
        m.__all__ = [n for n in vars(m) if not n.startswith("_")]
        _others(m)


def shelf(name):
    """is it blueshift.library or a part of it, and is there a library"""
    return name.split(".")[:2] == ["blueshift", "library"] and bool(_shelves())


def _shelves():
    return [f for f in (os.path.join(p, "blueshift", "library") for p in sys.path) if os.path.isdir(f)]


def _on_the_shelf(leaf):
    """a name of any module of the library; atr, macd and adx in the argument forms of its later editions"""
    if leaf.startswith("__"):
        raise AttributeError(leaf)
    if leaf in FORMS:
        return FORMS[leaf]
    for folder in _shelves():
        for base, _dirs, files in sorted(os.walk(folder)):
            for f in sorted(files):
                path = os.path.join(base, f)
                with open(path, encoding="utf-8", errors="replace") as h:
                    if not f.endswith(".py") or not re.search(rf"^(?:def|class) {re.escape(leaf)}\b", h.read(), re.M):
                        continue
                name = "_ql_shelf_" + re.sub(r"\W", "_", os.path.relpath(path, folder)[:-3])
                if name not in sys.modules:
                    spec = importlib.util.spec_from_file_location(name, path)
                    sys.modules[name] = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(sys.modules[name])
                return getattr(sys.modules[name], leaf)
    if leaf in ("square_off", "cancel_all_open_orders"):        # of an edition that wrapped the platform's own
        return {"square_off": square_off, "cancel_all_open_orders": cancel_all_open_orders}[leaf]
    raise AttributeError(leaf)


def _prices(px, count):
    """(high, low, close) of a table, or the arrays themselves"""
    import numpy as np
    if len(px) == 1 and hasattr(px[0], "columns"):
        return [np.asarray(px[0][n], dtype=float) for n in ("high", "low", "close")]
    return [np.asarray(x, dtype=float) for x in px[:count]]


def _last(name):
    """atr(table, n) or atr(high, low, close, n); adx likewise"""
    def call(*args):
        import talib
        n = int(args[-1]) if not hasattr(args[-1], "__len__") else 14
        px = [x for x in args if hasattr(x, "__len__")]
        return getattr(talib, name)(*_prices(px, 3), timeperiod=n)[-1]
    return call


def macd(px, *lengths):
    """macd(prices, lookback) with the usual lengths, macd(prices, fast, slow, signal) with these"""
    import numpy as np
    import talib
    fast, slow, signal = (int(x) for x in lengths) if len(lengths) == 3 else (12, 26, 9)
    return tuple(x[-1] for x in talib.MACD(np.asarray(px, dtype=float), fast, slow, signal))


def bbands(px, lookback, *devs):
    """(upper, middle, lower) band of the last bar"""
    import numpy as np
    import talib
    return tuple(x[-1] for x in talib.BBANDS(np.asarray(px, dtype=float), int(lookback), *(devs or (2, 2))))


def obv(px, volume=None):
    import numpy as np
    import talib
    close, volume = (px["close"], px["volume"]) if volume is None else (px, volume)
    return talib.OBV(np.asarray(close, dtype=float), np.asarray(volume, dtype=float))[-1]


def period_returns(lookback, offset=0):
    """the return over lookback days, without the last offset days"""
    from blueshift.pipeline import CustomFactor
    from blueshift.pipeline.data import EquityPricing

    class PeriodReturns(CustomFactor):
        inputs = [EquityPricing.close]

        def compute(self, today, assets, out, close):
            out[:] = close[-1 - int(offset)] / close[0] - 1
    return PeriodReturns(window_length=int(lookback))


FORMS = {"atr": _last("ATR"), "adx": _last("ADX"), "macd": macd, "bbands": bbands, "obv": obv, "period_returns": period_returns}


def _not_built(name):
    def call(*args, **kwargs):
        raise NotImplementedError(name)
    return call


def _others(m):
    """a name of the platform zipline lacks: a module of the repository, an exception class, or one that answers every use"""
    def get(leaf):
        if leaf.startswith("__"):
            raise AttributeError(f"module '{m.__name__}' has no attribute '{leaf}'")
        full = f"{m.__name__}.{leaf}"
        if any(os.path.exists(os.path.join(p, leaf)) or os.path.exists(os.path.join(p, leaf + ".py")) for p in m.__path__):
            return importlib.import_module(full)
        old_zipline.used(full)
        if leaf.endswith(("Error", "Exception")):
            return type(leaf, (Exception,), {})
        return Quiet(leaf)
    m.__getattr__ = get


def days_at_time(days, t, tz, day_offset=0):
    """a time of the day in a zone on each of the days, in UTC"""
    import pandas as pd
    days = pd.DatetimeIndex(days)
    days = days.tz_localize(None) if days.tz is not None else days
    return (days + pd.Timedelta(days=day_offset) + pd.Timedelta(hours=t.hour, minutes=t.minute, seconds=t.second)).tz_localize(tz).tz_convert("UTC")


def calendars() -> None:
    """[CALENDARS]"""
    from zipline.utils import calendar_utils as own
    names = {k: getattr(own, k) for k in dir(own) if not k.startswith("_") and (k.endswith("Calendar") or "calendar" in k)}
    kind = own.ExchangeCalendar
    parts = {"": {**names, "TradingCalendar": kind}, "errors": {"InvalidCalendarName": own.InvalidCalendarName}, "calendar_utils": names, "always_open": {"AlwaysOpenCalendar": own.AlwaysOpenCalendar},
             "trading_calendar": {"TradingCalendar": kind}, "exchange_calendar": {"ExchangeCalendar": kind}, "exchange_calendar_xnys": {"XNYSExchangeCalendar": own.XNYSExchangeCalendar},
             "utils": {}, "utils.pandas_utils": {"days_at_time": days_at_time}}
    for package in ("trading_calendars", "exchange_calendars"):
        if package in sys.modules or importlib.util.find_spec(package) is not None:
            continue
        for part, have in parts.items():
            m = types.ModuleType(f"{package}.{part}" if part else package)
            m.__spec__, m.__path__ = importlib.machinery.ModuleSpec(m.__name__, None, is_package=True), []
            m.__dict__.update(have)
            sys.modules[m.__name__] = m
            if part:
                setattr(sys.modules[m.__name__.rpartition(".")[0]], part.rpartition(".")[2], m)


def install():
    calendars()
    if not any(isinstance(f, Relatives) for f in sys.meta_path):
        sys.meta_path.insert(0, Relatives())
        from zipline._protocol import BarData
        bar_history(BarData)
