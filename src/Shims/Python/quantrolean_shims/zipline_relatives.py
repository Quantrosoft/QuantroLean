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
- pipeline_live's price, factor and filter modules are the pipeline's own; its company tables are quantopian_names.Group."""
from __future__ import annotations

import importlib
import importlib.abc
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
NOT_BUILT = frozenset({"set_stoploss", "set_takeprofit", "remove_stoploss", "remove_takeprofit", "schedule_once", "schedule_later",
                       "order_with_stoploss", "order_with_takeprofit"})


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
    """time_rules.at("15:00"): that minute on the exchange's clock"""
    import pandas as pd
    from zipline.utils.events import StatelessRule

    class Rule(StatelessRule):
        def should_trigger(self, dt):
            ts = pd.Timestamp(dt)
            ts = (ts if ts.tzinfo else ts.tz_localize("UTC")).tz_convert(self.cal.tz)
            return (ts.hour, ts.minute) == want
    want = (clock.hour, clock.minute) if hasattr(clock, "minute") else tuple(int(x) for x in str(clock).split(":")[:2])
    return Rule()


def blueshift_api():
    """[BLUESHIFT] what blueshift.api has beside zipline's names, or in another form"""
    import zipline.utils.events as events

    class time_rules(events.time_rules):
        every_nth_minute = staticmethod(every_nth)
        every_minute = staticmethod(lambda: every_nth(1))
        every_nth_hour = staticmethod(lambda n=1: every_nth(60 * int(n)))

    class date_rules(events.date_rules):
        everyday = events.date_rules.every_day

    def schedule_function(func, date_rule=None, time_rule=None, *args, **kwargs):
        run = old_zipline.algo()
        many = getattr(time_rule, "many", False)
        if not many or run.sim_params.data_frequency != "minute":
            return run.schedule_function(func, date_rule, None if many else time_rule)
        rule = (date_rule or date_rules.every_day()) & time_rule
        rule.cal = run.trading_calendar
        return run.add_event(rule, func)

    time_rules.at = staticmethod(at)
    return {"get_open_orders": open_orders, "cancel_all_open_orders": cancel_all_open_orders, "square_off": square_off,
            "set_account_currency": _nothing, "time_rules": time_rules, "date_rules": date_rules,
            "schedule_function": schedule_function}


FREQUENCY = re.compile(r"^\s*(\d*)\s*(m|min|minute|[tT]|[hH]|hour|[dD]|day)s?\s*$")
MINUTES = {"m": 1, "t": 1, "h": 60, "d": 1440}
HOW = {"open": "first", "high": "max", "low": "min", "close": "last", "price": "last", "volume": "sum"}
TABLES = {"asset first": False}


def bar_history(cls):
    """[MORE-FREQUENCIES] data.history(..., "30T"), "5min", "1h", "1D": bars of whole clock steps made from the minutes, each
    with the stamp of its last minute, the running one last. Blueshift lists several assets with several fields asset first
    (prices.xs(asset)), one asset with several fields as a plain table"""
    real = cls.history

    def bars(self, assets, field, count, minutes):
        import pandas as pd
        table = real(self, assets, field, count * minutes, "1m")
        steps = (table.index - pd.Timedelta(minutes=1)).floor(f"{minutes}min")
        out = table.groupby(steps).agg(HOW[field])
        out.index = pd.DatetimeIndex(pd.Series(table.index, index=steps).groupby(level=0).last())
        return out.iloc[-count:]

    def history(self, assets, fields, bar_count, frequency):
        import pandas as pd
        got = FREQUENCY.match(str(frequency))
        minutes = int(got[1] or 1) * MINUTES[got[2][0].lower()] if got else 0
        many = isinstance(fields, (list, tuple))
        single = not isinstance(assets, (list, tuple, set, pd.Index, dict))
        if minutes in (0, 1, 1440):
            out = real(self, assets, fields, int(bar_count), {0: frequency, 1: "1m", 1440: "1d"}[minutes])
        elif minutes > 1440:
            raise NotImplementedError(f"data.history(..., {frequency!r})")
        else:
            old_zipline.used("history " + str(frequency))
            names = [assets] if single else list(assets)
            tables = {f: bars(self, names, f, int(bar_count), minutes) for f in (fields if many else [fields])}
            if many:
                out = pd.DataFrame({f: t.stack(future_stack=True) for f, t in tables.items()})
            else:
                out = tables[fields][assets] if single else tables[fields]
        if many and TABLES["asset first"] and isinstance(out, pd.DataFrame) and isinstance(out.index, pd.MultiIndex):
            out = out.droplevel(1) if single else out.swaplevel().sort_index(level=0, sort_remaining=True)
        return out
    cls.history = history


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


FORMS = {"atr": _last("ATR"), "adx": _last("ADX"), "macd": macd}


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


def install():
    if not any(isinstance(f, Relatives) for f in sys.meta_path):
        sys.meta_path.insert(0, Relatives())
        from zipline._protocol import BarData
        bar_history(BarData)
