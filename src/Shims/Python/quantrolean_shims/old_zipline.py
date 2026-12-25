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
"""[OLD-API] The names zipline had before 1.0 and the ones Quantopian's page gave an algorithm without an import.

run_zipline.py installs them before the file runs, only on QuantroLean's engine; the result lists what the file took
from here (`old_api`).

- [SCRIPT-NAMES] A Quantopian algorithm is a page, not a module: schedule_function, order_target_percent, symbols, sid,
  record, log ... are simply there. Every public name of zipline.api and the ones below stand in the module before its first
  line runs; what the file imports or defines itself replaces them.
- data[asset]: price, open_price, high, low, close_price, volume, datetime / dt, and over the last n sessions with the
  current one mavg(n), stddev(n), vwap(n), returns(); an asset, a sid or a ticker selects. `for asset in data`,
  `asset in data`, len, keys, values, items go over the run's assets that have a price.
- history(bar_count, frequency, field) = data.history of all the run's assets; add_history does nothing.
- TradingAlgorithm(initialize=..., handle_data=...).run(prices), or a subclass with these methods: the runner runs them on the
  corpus bars; the prices passed in are left out. load_from_yahoo / load_bars_from_yahoo give daily closes of the corpus.
- zipline.transforms.ta: EMA, SMA, WMA, RSI, STDDEV ... of talib over the closes, one value per asset, None before the first.
- set_symbol_lookup_date does nothing: the corpus knows one share per ticker, and none before its first bar.
- quantopian.*: quantopian_names.py.
- [CFD-FUTURES] The corpus has no chains of contracts: future_symbol("ESH27"), continuous_future("ES", ...) and
  future_chain("ES") are the market that stands for the root, its current contract is itself and its multiplier is 1.
- [HARNESS] safe_history, BARS_PER_YEAR, trading_days_per_month, order_contracts, order_target_contracts, np, pd and math, which
  one repository's own runner gives its pages, daily ones; the point values in their INSTRUMENTS become 1 like the
  multiplier above.
- [OLD-PANEL] data.history(assets, fields, ...) is one table per field, as with the pandas Panel of that time, once a run
  failed on today's one table (dates and assets in the index).
- [OLD-NAMES] any other name a module of zipline lacks answers every use and decides nothing (quiet.py)."""
from __future__ import annotations

import functools
import inspect
import math
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims import quantopian_names
from quantrolean_shims.quiet import Quiet

USED = []
_ASSETS = []          # sids of the run
_REAL = None          # the engine's TradingAlgorithm
_RUN = None           # the runner's callback for TradingAlgorithm(...).run()
FIELDS = {"open_price": "open", "close_price": "close"}


def used(name):
    if name not in USED:
        USED.append(name)


def algo():
    from zipline.utils.algo_instance import get_algo_instance
    return get_algo_instance()


def asset_of(x):
    if isinstance(x, (int, np.integer)) and not isinstance(x, bool):
        return algo().sid(int(x))
    if isinstance(x, str):
        return algo().symbol(x)
    return x


def universe():
    a = algo()
    return [a.sid(s) for s in _ASSETS]


def now():
    return algo().trading_client.current_data


class OldBar:
    """data[asset]"""

    def __init__(self, data, asset):
        self._data, self.sid = data, asset

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        if name in ("dt", "datetime"):
            return algo().get_datetime()
        return self._data.current(self.sid, FIELDS.get(name, name))

    __getitem__ = __getattr__

    def _last(self, field, n):
        """the last n sessions, the current one as it stands: data.history without the table"""
        d = self._data
        return d.data_portal._daily_history(self.sid, d._history_dt(), int(n), field, d.data_frequency)[1]

    def mavg(self, days):
        return float(np.nanmean(self._last("price", days)))

    def stddev(self, days):
        return float(np.nanstd(self._last("price", days), ddof=1))

    def vwap(self, days):
        p, v = self._last("price", days), self._last("volume", days)
        total = np.nansum(v)
        return float(np.nansum(p * v) / total) if total else float("nan")

    def returns(self):
        p = self._last("price", 2)
        return float(p[-1] / p[0] - 1.0)

    def __float__(self):
        return float(self.price)


def _priced(data, assets=None):
    out = []
    for a in universe() if assets is None else assets:
        try:
            p = data.current(a, "price")
        except Exception:   # noqa: BLE001 - an asset that has no bar yet is not in data
            continue
        if p == p:
            out.append(a)
    return out


def bar_data(cls):
    """the mapping BarData was before 1.0"""
    def get(self, key):
        used("data[]")
        return OldBar(self, asset_of(key))

    def over(name, f):
        def call(self, *a):
            used("data." + name)
            return f(self, *a)
        return call
    cls.__getitem__ = get
    cls.__contains__ = over("in", lambda self, k: bool(_priced(self, [asset_of(k)])))
    cls.__iter__ = over("iter", lambda self: iter(_priced(self)))
    cls.__len__ = over("len", lambda self: len(_priced(self)))
    cls.keys = over("keys", _priced)
    cls.values = over("values", lambda self: [OldBar(self, a) for a in _priced(self)])
    cls.items = cls.iteritems = over("items", lambda self: [(a, OldBar(self, a)) for a in _priced(self)])
    cls.has_key = cls.__contains__


def history(bar_count, frequency="1d", field="price", ffill=True):
    used("history")
    return now().history(universe(), FIELDS.get(field, field), int(bar_count), frequency)


class Panel(dict):
    """{field: table of dates x assets} with what the code of that time asks of a pandas Panel"""

    def __getattr__(self, name):
        if name in self:
            return self[name]
        raise AttributeError(name)

    items = property(lambda self: pd.Index(list(self.keys())))
    major_axis = property(lambda self: next(iter(self.values())).index)
    minor_axis = property(lambda self: next(iter(self.values())).columns)

    def minor_xs(self, asset):
        return pd.DataFrame({k: v[asset] for k, v in dict.items(self)})

    def major_xs(self, day):
        return pd.DataFrame({k: v.loc[day] for k, v in dict.items(self)})


def old_panel(cls):
    """[OLD-PANEL] from here on"""
    used("Panel")
    if getattr(cls, "_ql_panel", False):
        return
    real, cls._ql_panel = cls.history, True

    def history(self, assets, fields, bar_count, frequency):
        if isinstance(fields, str) or not hasattr(assets, "__iter__") or isinstance(assets, str):
            return real(self, assets, fields, bar_count, frequency)
        return Panel((f, real(self, list(assets), f, bar_count, frequency)) for f in fields)
    cls.history = history


def add_history(*args, **kwargs):
    used("add_history")


class Log:
    """Quantopian's log"""

    def _line(self, *args, **kwargs):
        print(*args)
    debug = info = warn = warning = error = critical = exception = notice = _line

    def set_level(self, *args, **kwargs):
        """every line is kept"""

    def __call__(self, *args, **kwargs):
        print(*args)


class TradingAlgorithm:
    """the algorithm object of a script before run_algorithm: its functions run on the corpus bars"""

    def __init__(self, *args, **kwargs):
        used("TradingAlgorithm")
        self.__dict__["_ql_call"] = (args, kwargs)

    def __getattr__(self, name):     # a subclass is its own context: self.order, self.portfolio ...
        if name.startswith("__") or name == "_ql_call":
            raise AttributeError(name)
        a = algo()
        if a is None:
            raise AttributeError(name)
        return getattr(a, name)

    def run(self, *args, **kwargs):
        a, k = self._ql_call
        cls = type(self)
        own = {n: getattr(cls, n, None) for n in ("initialize", "handle_data", "before_trading_start")}
        if own["initialize"] or own["handle_data"]:
            drop = {x: v for x, v in k.items() if x not in ("sim_params", "env", "capital_base", "identifiers", "data_frequency",
                                                            "namespace", "analyze", "benchmark")}
            init = (lambda context: self.initialize(*a, **drop)) if own["initialize"] else (lambda context: None)
            each = (lambda context, data: self.handle_data(data)) if own["handle_data"] else None
            before = (lambda context, data: self.before_trading_start(data)) if own["before_trading_start"] else None
            freq = k.get("data_frequency")
        else:
            names = dict(zip(("sim_params", "data_portal"), a))
            names.update(k)
            init, each, before = names.get("initialize"), names.get("handle_data"), names.get("before_trading_start")
            freq = names.get("data_frequency") or getattr(names.get("sim_params"), "data_frequency", None)
            script = names.get("script") or names.get("algoscript")
            if script and not init:
                space = dict(script_names())
                exec(compile(script, "<script>", "exec"), space)   # noqa: S102 - the algorithm's own text
                init, each, before = (space.get(n) for n in ("initialize", "handle_data", "before_trading_start"))
        return _RUN(init, each, before, freq if freq in ("daily", "minute") else "daily", {"class": cls.__name__})


def _closes(stocks=None, indexes=None, start=None, end=None, adjusted=True, **kwargs):
    used("load_from_yahoo")
    names = [stocks] if isinstance(stocks, str) else list(stocks or []) + list((indexes or {}).keys())
    yf, out = sys.modules["yfinance"], {}
    for n in names:
        try:
            df = yf.Ticker(n).history(start=start, end=end)
        except Exception:   # noqa: BLE001 - a name the corpus cannot answer is a column less
            continue
        if len(df):
            out[n] = df["Close"]
    df = pd.DataFrame(out)
    if len(df) and getattr(df.index, "tz", None) is None:
        df.index = pd.DatetimeIndex(df.index).tz_localize("UTC")
    return df


def _load_data(stockList=None, start=None, end=None, **kwargs):
    return _closes(stocks=stockList or kwargs.get("stocks"), start=start, end=end)


class _Talib:
    """zipline.transforms.ta.<NAME>(timeperiod=n, ...): handle_data(data) -> one value per asset"""

    def __init__(self, name, *args, **kwargs):
        used("transforms.ta." + name)
        self.name, self.kwargs, self.closes = name, {k: v for k, v in kwargs.items() if k != "bars"}, {}
        if args:
            self.kwargs["timeperiod"] = args[0]

    def handle_data(self, data):
        import talib
        f, out = getattr(talib, self.name), {}
        for a in _priced(data):
            c = self.closes.setdefault(a, [])
            c.append(float(data.current(a, "price")))
            r = f(np.array(c, dtype=float), **self.kwargs)
            r = [x[-1] for x in r] if isinstance(r, tuple) else r[-1]
            if np.all(np.isfinite(r)):
                out[a] = r
        return pd.Series(out) if out else None


def with_data(f):
    """a before_trading_start(context) of the first years, called with (context, data)"""
    try:
        p = list(inspect.signature(f).parameters.values())
    except (TypeError, ValueError):
        return f
    if len(p) == 1 and p[0].kind in (p[0].POSITIONAL_ONLY, p[0].POSITIONAL_OR_KEYWORD):
        return lambda context, data: f(context)
    return f


def with_context(f):
    """an initialize(context, data), called with the context"""
    try:
        p = [x for x in inspect.signature(f).parameters.values() if x.default is x.empty and x.kind in (x.POSITIONAL_ONLY, x.POSITIONAL_OR_KEYWORD)]
    except (TypeError, ValueError):
        return f
    return (lambda context: f(context, None)) if len(p) == 2 and p[1].name == "data" else f


CONTRACT = re.compile(r"([A-Z0-9]{1,3}?)[FGHJKMNQUVXZ][0-9]{1,2}")
ROOTS = {"YM": "US30", "MYM": "US30", "RTY": "US2000", "M2K": "US2000", "TF": "US2000", "ER": "US2000", "CL": "SPOTCRUDE", "QM": "SPOTCRUDE",
         "NG": "NATGAS", "HG": "COPPER", "SI": "XAGUSD", "ZN": "IEF", "TY": "IEF", "ZB": "TLT", "US": "TLT", "EC": "EURUSD", "BP": "GBPUSD",
         "AD": "AUDUSD", "6A": "AUDUSD", "NE": "NZDUSD", "6N": "NZDUSD", "VX": "VIX"}


def future(name, *args, **kwargs):
    """[CFD-FUTURES]"""
    if not isinstance(name, str):
        raise TypeError(f"a future is asked for by its name, not {type(name).__name__}")
    used("futures")
    m = CONTRACT.fullmatch(name.upper())
    root = m[1] if m else name.upper()
    import zipline.api as api
    return api.symbol(ROOTS.get(root, root))


def future_assets(bar_data, equity):
    real = bar_data.current

    def current(self, assets, fields):
        if isinstance(fields, str) and fields == "contract":
            return assets if not hasattr(assets, "__iter__") else pd.Series(list(assets), index=list(assets))
        return real(self, assets, fields)
    bar_data.current = current
    bar_data.current_chain = lambda self, asset: [asset]
    for name, value in (("multiplier", 1.0), ("price_multiplier", 1.0), ("root_symbol", property(lambda self: self.symbol)),
                        ("expiration_date", None)):
        if not hasattr(equity, name):
            setattr(equity, name, value)


def safe_history(asset, bar_count, frequency, field="close"):
    used("safe_history")
    return now().history(asset, field, int(bar_count), frequency)


class MonthDays(dict):
    """[HARNESS] (year, month) -> sessions of the New York calendar in that month"""

    def get(self, key, default=None):
        from zipline.utils.calendar_utils import get_calendar
        first = pd.Timestamp(year=int(key[0]), month=int(key[1]), day=1)
        return len(get_calendar("XNYS").sessions_in_range(first, first + pd.offsets.MonthEnd(1)))
    __getitem__ = get
    __contains__ = lambda self, key: True      # noqa: E731


def loaded(space):
    """the page has run: [HARNESS]"""
    points = space.get("INSTRUMENTS")
    if isinstance(points, dict) and "safe_history" in space and space["safe_history"] is safe_history and \
            all(isinstance(v, (int, float)) for v in points.values()):
        for k in points:
            points[k] = 1.0


class NeedsHistory(LookupError):
    """[PIPELINE-LEAD] a pipeline attached before the corpus holds its windows: start this many sessions later"""

    def __init__(self, sessions):
        super().__init__(f"the pipeline reads {sessions} sessions more than the corpus holds before the start")
        self.sessions = sessions


def pipeline_lead(cls):
    from zipline.pipeline.engine import _day_engine, _walk
    real = cls.attach_pipeline

    @functools.wraps(real)
    def attach_pipeline(self, pipeline, *args, **kwargs):
        out = real(self, pipeline, *args, **kwargs)
        nodes, seen = [], set()
        for term in list(pipeline.columns.values()) + ([pipeline.screen] if pipeline.screen is not None else []):
            _walk(term, 0, seen, nodes)
        need = max([extra + (t.window_length if isinstance(t.window_length, int) else 0) for t, extra in nodes], default=0) + 1
        day = _day_engine(self).day_index(self.sim_params.start_session)
        if day < need:
            raise NeedsHistory(need - day)
        return out
    cls.attach_pipeline = attach_pipeline


def script_names():
    import zipline.api as api
    out = {n: getattr(api, n) for n in api.__all__ if hasattr(api, n)}
    out.update(history=history, add_history=add_history, log=Log(), safe_history=safe_history, BARS_PER_YEAR=252,
               trading_days_per_month=MonthDays(), order_contracts=api.order, order_target_contracts=api.order_target, np=np, pd=pd,
               math=math, **quantopian_names.page_names())
    return out


def _module(name, **names):
    m = types.ModuleType(name)
    m.__path__ = []
    m.__dict__.update(names)
    sys.modules[name] = m
    parent, _, leaf = name.rpartition(".")
    if parent in sys.modules:
        setattr(sys.modules[parent], leaf, m)
    return m


def _public(module, **more):
    out = {n: v for n, v in vars(module).items() if not n.startswith("_")}
    out.update(more)
    out["__all__"] = [n for n in out if not n.startswith("_")]
    return out


def _missing(module):
    """[OLD-NAMES] names the module lacks answer every use and decide nothing"""
    def get(name):
        if name.startswith("__"):
            raise AttributeError(f"module '{module.__name__}' has no attribute '{name}'")
        used(f"{module.__name__}.{name}")
        if name.endswith(("Error", "Exception")):
            return type(name, (Exception,), {})
        return Quiet(name)
    if "__getattr__" not in vars(module):
        module.__getattr__ = get


def before_the_run(api, find):
    """[PAGE-ASSETS] symbol, symbols and sid at the top of a page, before a run: find(ticker or number) -> asset"""
    def both(name, one):
        real = getattr(api, name)

        def call(*args, **kwargs):
            return real(*args, **kwargs) if algo() is not None else one(*args)
        setattr(api, name, call)
    both("symbol", lambda x, *a: find(x))
    both("sid", lambda x: find(int(x)))
    both("symbols", lambda *xs: [find(x) for x in xs])


def assets_are(assets, shares=()):
    _ASSETS[:] = list(assets)
    quantopian_names.SHARES[:] = list(shares)


def _costs(real, *args, **kwargs):
    known = {k: v for k, v in kwargs.items() if k in ("us_equities", "us_futures", "equities")}
    if any(isinstance(x, Quiet) for x in (*args, *known.values())) or kwargs and not known:      # set_slippage(fx=...)
        return None
    return real(*args, **known)


def install(run, find):
    """run(initialize, handle_data, before_trading_start, frequency, call) -> performance frame"""
    global _RUN, _REAL
    _RUN, USED[:] = run, []
    import zipline
    import zipline._protocol as protocol
    import zipline.algorithm as algorithm
    import zipline.api as api
    import zipline.data.loader as loader
    import zipline.finance.commission as commission
    import zipline.finance.slippage as slippage
    import zipline.finance.trading as trading
    import zipline.utils.factory as factory
    bar_data(protocol.BarData)
    _REAL = algorithm.TradingAlgorithm
    pipeline_lead(_REAL)
    _REAL.__contains__ = lambda self, name: hasattr(self, name)      # if "count" not in context
    api.history, api.add_history, api.log = history, add_history, Log()
    api.set_symbol_lookup_date = lambda dt: None
    api.future_symbol = api.continuous_future = future
    api.future_chain = lambda *args, **kwargs: [future(*args, **kwargs)]
    from zipline.assets import Equity
    future_assets(protocol.BarData, Equity)
    clock = api.get_datetime

    def get_datetime(tz=None):
        """in initialize the first session, as the page gave it"""
        if algo() is None or getattr(algo().datetime, "tzinfo", None) is not None:
            return clock(tz) if tz is not None else clock()
        first = pd.Timestamp(algo().sim_params.start_session)
        return first.tz_localize("UTC") if tz is None else first.tz_localize("UTC").tz_convert(tz)
    api.get_datetime = get_datetime
    before_the_run(api, find)
    algorithm.TradingAlgorithm = zipline.TradingAlgorithm = TradingAlgorithm
    for m in (factory, loader):
        m.load_from_yahoo = m.load_bars_from_yahoo = _closes
        m.load_data = _load_data
    for name in ("set_commission", "set_slippage"):      # a cost model of a fork: the engine's own stays
        real = getattr(api, name)
        setattr(api, name, functools.partial(_costs, real))
    _module("zipline.transforms")
    ta = _module("zipline.transforms.ta")
    ta.__getattr__ = lambda name: (lambda *a, **k: _Talib(name, *a, **k)) if name.isupper() or name[:1].isupper() else _no(name)
    import zipline.errors as errors
    for m in (zipline, api, algorithm, loader, commission, slippage, trading, factory, errors):
        _missing(m)
    quantopian_names.install(_module, _public, _missing, script_names())


def _no(name):
    raise AttributeError(name)


class engine:
    """the engine's own TradingAlgorithm for the length of a run"""

    def __enter__(self):
        import zipline.algorithm as algorithm
        self.old, algorithm.TradingAlgorithm = algorithm.TradingAlgorithm, _REAL or algorithm.TradingAlgorithm

    def __exit__(self, *exc):
        import zipline.algorithm as algorithm
        algorithm.TradingAlgorithm = self.old
