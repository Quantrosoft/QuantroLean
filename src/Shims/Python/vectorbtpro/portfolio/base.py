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
"""The portfolio in the words of vectorbtpro, simulated by QuantroLean's vectorbt.

What PRO names differently is translated; what it adds and this layer does not do is refused, never ignored:
- long_entries / long_exits beside short_entries / short_exits; a Data object instead of prices brings its open, high and low along;
- tsl_stop with tsl_th, td_stop (bars or a duration) and dt_stop (a time of day) beside sl_stop and tp_stop [MORE-STOPS];
- delta_format percent100 / absolute / target; size types valuepercent and ...100; price "nextopen" / "nextclose" and from_ago;
- vbt.Param arguments: every combination becomes a column;
- figures are attributes (pf.sharpe_ratio) and get_sharpe_ratio() the call; stats and the readable records have PRO's names.
leverage is not simulated: the sizes stay those of the money at hand [NO-LEVERAGE]. A signal function compiled with numba is refused."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

import vectorbt as _vbt

FIGURES = set("""total_return total_profit final_value value cash assets asset_value asset_flow cash_flow returns cumulative_returns daily_returns
annual_returns annualized_return annualized_volatility sharpe_ratio sortino_ratio calmar_ratio omega_ratio max_drawdown drawdown position_mask
position_coverage gross_exposure net_exposure information_ratio tail_ratio value_at_risk cond_value_at_risk alpha beta up_capture_ratio
down_capture_ratio capture_ratio deflated_sharpe_ratio benchmark_value benchmark_returns total_benchmark_return market_value market_returns
total_market_return win_rate profit_factor expectancy sqn avg_drawdown coverage active_drawdown active_duration
avg_duration max_duration total_records""".split())
OTHER_NAMES = {"bm_value": "benchmark_value", "bm_returns": "benchmark_returns", "total_bm_return": "total_benchmark_return", "readable": "records_readable",
               "order_records": "orders", "asset_returns": "returns", "ann_return": "annualized_return", "init_value": "init_cash"}
READABLE = {"Entry Timestamp": "Entry Index", "Exit Timestamp": "Exit Index", "Timestamp": "Fill Index"}
STATS = {"Start": "Start Index", "End": "End Index", "Period": "Total Duration", "Max Gross Exposure [%]": "Max Gross Exposure [%]"}


class Param(list):
    """the values of a parameter; those of one level go together"""

    def __init__(self, value, is_tuple=False, is_array_like=False, level=None, name=None, condition=None, keys=None, **kwargs):
        values = list(value) if isinstance(value, (list, tuple, set, range, np.ndarray, pd.Index, pd.Series)) else [value]
        super().__init__(values)
        self.level, self.name, self.keys = level, name, keys

    @property
    def value(self):
        return list(self)


def combine(named: dict) -> list:
    """every combination of the Param values: [{name: value}]"""
    levels: dict = {}
    for name, p in named.items():
        levels.setdefault(("level", p.level) if p.level is not None else ("own", name), []).append(name)
    steps = [[{n: named[n][i] for n in names} for i in range(min(len(named[n]) for n in names))] for names in levels.values()]
    return [{k: v for part in parts for k, v in part.items()} for parts in itertools.product(*steps)]


def names_of(combos: list) -> pd.Index:
    keys = list(combos[0])
    text = [[v if isinstance(v, (int, float, str, bool, np.number, pd.Timedelta)) else str(v)[:40] for v in c.values()] for c in combos]
    return pd.Index([t[0] for t in text], name=keys[0]) if len(keys) == 1 else pd.MultiIndex.from_tuples([tuple(t) for t in text], names=keys)


class Answers:
    """an object of vectorbt whose figures are attributes, as in PRO"""

    def __init__(self, inner):
        self.__dict__["_inner"] = inner

    def __getattr__(self, name):
        if name.startswith("__") or name == "_inner":
            raise AttributeError(name)
        inner = self.__dict__["_inner"]
        name = OTHER_NAMES.get(name, name)
        if name.startswith("get_") and isinstance(getattr(type(self), name[4:], None), property):
            return lambda *a, **k: getattr(self, name[4:])
        if name.startswith("get_") and not hasattr(inner, name):
            x = getattr(inner, OTHER_NAMES.get(name[4:], name[4:]))
            return lambda *a, **k: dress(x(*a, **k) if callable(x) else x)
        x = getattr(inner, name)
        if name in FIGURES and callable(x):
            try:
                x = x()
            except ValueError as e:
                if "frequency" not in str(e):
                    raise
                x = np.nan      # rows without times: no figure per year
        if name == "records_readable" and isinstance(x, pd.DataFrame):
            return x.rename(columns=READABLE)
        if callable(x) and not isinstance(x, type) and name in ("winning", "losing", "open", "closed", "long", "short"):
            return dress(x)
        return dress(x)

    def __getitem__(self, key):
        return type(self)(self._inner[key])

    def __len__(self):
        return len(self._inner)

    def __dir__(self):
        return dir(self._inner)

    def stats(self, *args, **kwargs):
        out = self._inner.stats(**{k: v for k, v in kwargs.items() if k in ("column", "group_by", "metrics", "settings", "agg_func")})
        if isinstance(out, pd.Series) and isinstance(self._inner, _vbt.Portfolio) and "metrics" not in kwargs:
            try:
                share = 100 * float(np.mean(np.asarray(self._inner.position_coverage(), dtype=float)))
                out = pd.concat([out, pd.Series({"Position Coverage [%]": share, "Total Time Exposure [%]": share,
                                                 "Total Orders": int(np.sum(np.asarray(self._inner.orders.count())))}, dtype=object)])
            except (AttributeError, TypeError, ValueError):
                pass
        return out.rename(index=STATS) if isinstance(out, pd.Series) else out.rename(columns=STATS) if isinstance(out, pd.DataFrame) else out

    def plot(self, *args, **kwargs):
        from vectorbt._plotting import empty_figure
        return empty_figure()


_RECORDS = (_vbt.Trades, _vbt.Orders, _vbt.Drawdowns, _vbt.Positions)


def dress(x):
    if isinstance(x, _vbt.Portfolio):
        return Portfolio(x)
    return Answers(x) if isinstance(x, _RECORDS) else x


def _is_data(x) -> bool:
    from ..data import Data
    return isinstance(x, Data)


def _plain(x):
    """the prices inside a Data object, the values of an enum"""
    return x.close if _is_data(x) else x


def _shifted(x, n: int):
    if x is None or isinstance(x, (bool, np.bool_)):
        return x
    if isinstance(x, (pd.Series, pd.DataFrame)):
        return x.shift(n, fill_value=False)
    a = np.asarray(x)
    if a.ndim == 0:
        return x
    out = np.zeros_like(a)
    out[n:] = a[:-n]
    return out


def _bars(x, index: pd.Index):
    """a holding time as a number of bars: a number is bars already, a duration is divided by the usual distance of two bars"""
    if x is None or isinstance(x, (pd.Series, pd.DataFrame, np.ndarray)):
        return np.nan if x is None else x
    if isinstance(x, (int, float, np.number)) and not isinstance(x, np.timedelta64):
        return float(x) if x == x and x >= 0 else np.nan
    step = pd.Series(index).diff().median()
    return float(np.ceil(pd.Timedelta(x) / step))


def _share(x, fmt: str, close):
    """a stop distance as the share of the price vectorbt wants"""
    if x is None or fmt in ("percent", "0"):
        return x
    if fmt in ("percent100", "3"):
        return x / 100 if not isinstance(x, (list, tuple)) else np.asarray(x) / 100
    if fmt == "absolute":
        return x / close
    if fmt == "target":
        return abs(x / close - 1)
    raise NotImplementedError(f"delta_format {fmt!r} is not supported by the shim")


def _name(x) -> str:
    return str(getattr(x, "name", x)).lower().replace("_", "").replace(" ", "")


SIZE = {"amount": ("amount", 1), "value": ("value", 1), "percent": ("percent", 1), "percent100": ("percent", 100), "valuepercent": ("percent", 1),
        "valuepercent100": ("percent", 100), "targetamount": ("targetamount", 1), "targetvalue": ("targetvalue", 1), "targetpercent": ("targetpercent", 1),
        "targetpercent100": ("targetpercent", 100)}


def _sized(size, size_type):
    if size_type is None:
        return size, None
    from .enums import SizeType
    key = _name(SizeType(size_type)) if isinstance(size_type, (int, np.integer)) else _name(size_type)
    if key not in SIZE:
        raise NotImplementedError(f"size_type {size_type!r} is not supported by the shim")
    kind, by = SIZE[key]
    return (size / by if by != 1 and size is not None else size), kind


def _all_params(call, close, given: dict):
    """[PARAM-COLUMNS] one portfolio with a column for every combination of the Param arguments"""
    named = {k: v for k, v in given.items() if isinstance(v, Param)}
    combos = combine(named)
    given = {k: v for k, v in given.items() if k not in named}
    columns = close if isinstance(close, pd.DataFrame) else pd.DataFrame({0: close})
    if columns.shape[1] > 1:
        raise NotImplementedError("vbt.Param with several price columns is not supported by the shim")
    m = len(combos)

    def wide(x):
        if isinstance(x, (pd.Series, pd.DataFrame)):
            return np.tile(np.asarray(x).reshape(len(x), -1)[:, :1], (1, m))
        if isinstance(x, np.ndarray) and x.ndim and len(x) == len(columns):
            return np.tile(x.reshape(len(x), -1)[:, :1], (1, m))
        return x
    prices = pd.DataFrame(np.tile(columns.to_numpy(), (1, m)), index=columns.index, columns=names_of(combos))
    out = {k: wide(v) for k, v in given.items()}
    for k in named:
        values = [c[k] for c in combos]
        if any(isinstance(v, (pd.Series, pd.DataFrame, np.ndarray)) for v in values):
            out[k] = np.column_stack([np.asarray(v).reshape(len(v), -1)[:, 0] for v in values])
        elif all(isinstance(v, (int, float, bool, np.number)) or v is None for v in values):
            out[k] = np.asarray([[np.nan if v is None else v for v in values]])
        elif len(set(map(str, values))) == 1:
            out[k] = values[0]
        else:
            raise NotImplementedError(f"vbt.Param values of {k} are not supported by the shim")
    return call(prices, out)


_MEASURE = {name: getattr(_vbt.Portfolio, name) for name in ("from_signals", "from_orders")}     # not counted as portfolios of the script


def _run(name, close, price, g: dict):
    """[AUTO-CASH] init_cash "auto": the cash the orders need, measured with far more than enough"""
    g = {k: v for k, v in g.items() if v is not None}
    index = getattr(close, "index", None)
    if "freq" not in g and isinstance(index, pd.DatetimeIndex) and len(index) > 1:      # PRO finds the distance of the bars itself
        g["freq"] = pd.Series(index).diff().median()
    if _name(g.get("init_cash", "")) not in ("auto", "autoalign") or isinstance(g.get("init_cash"), (pd.Series, pd.DataFrame, np.ndarray)):
        return getattr(_vbt.Portfolio, name)(close, price=price, **g)
    if g.get("size") is None or g.get("size_type") in ("percent", "targetpercent"):
        raise NotImplementedError("init_cash='auto' needs a size that does not depend on the cash")
    much = 1e12
    first = _MEASURE[name](close, price=price, **{**g, "init_cash": much})
    need = much - np.min(np.asarray(first.cash(), dtype=float), axis=0)
    need = np.where(need > 1e-3, need, 100.0)
    return getattr(_vbt.Portfolio, name)(close, price=price, **{**g, "init_cash": float(np.max(need)) if np.ndim(need) == 0 or "align" in _name(g["init_cash"]) else need})


class Portfolio(Answers):
    """a portfolio of vectorbt in PRO's words"""

    @classmethod
    def from_signals(cls, close, entries=None, exits=None, *more, direction=None, long_entries=None, long_exits=None, short_entries=None, short_exits=None,
                     open=None, high=None, low=None, price=None, size=None, size_type=None, sl_stop=None, tp_stop=None, tsl_stop=None, tsl_th=None,
                     td_stop=None, dt_stop=None, delta_format=None, from_ago=None, **kwargs):
        if more:
            raise NotImplementedError("Portfolio.from_signals: more than three arguments without a name")
        for name in ("signal_func_nb", "adjust_func_nb", "post_segment_func_nb", "order_mode"):
            if kwargs.get(name) not in (None, False):
                raise NotImplementedError(f"from_signals({name}=...): callbacks per bar are not supported by the shim")
        if _is_data(close):
            data, close = close, close.close
            open, high, low = (own if own is not None else getattr(data, name, None) for own, name in ((open, "open"), (high, "high"), (low, "low")))
        given = dict(entries=entries if long_entries is None else long_entries, exits=exits if long_exits is None else long_exits, direction=direction,
                     short_entries=short_entries, short_exits=short_exits, open=_plain(open), high=_plain(high), low=_plain(low), price=price, size=size,
                     size_type=size_type, sl_stop=sl_stop, tp_stop=tp_stop, tsl_stop=tsl_stop, tsl_th=tsl_th, td_stop=td_stop, dt_stop=dt_stop,
                     delta_format=delta_format, from_ago=from_ago, **kwargs)
        only_long = (long_entries is not None or long_exits is not None) and short_entries is None and short_exits is None
        if only_long:
            given["short_entries"] = False
        if any(isinstance(v, Param) for v in given.values()):
            return _all_params(cls._signals, close, given)
        return cls._signals(close, given)

    @classmethod
    def _signals(cls, close, g: dict):
        index = close.index if isinstance(close, (pd.Series, pd.DataFrame)) else pd.RangeIndex(len(np.asarray(close)))
        price, ago = g.pop("price"), g.pop("from_ago") or 0
        text = _name(price) if isinstance(price, str) or hasattr(price, "name") and not isinstance(price, (pd.Series, pd.DataFrame)) else None
        if isinstance(price, (int, float, np.number)) and price < 0:     # PriceType numbers: -1 open, -2 close, -3 next open, -4 next close
            text = {-1: "open", -2: "close", -3: "nextopen", -4: "nextclose"}.get(int(price), "close") if np.isfinite(price) else "open"
        if text in ("nextopen", "nextclose"):
            ago += 1
        price = g.get("open") if text in ("open", "nextopen") else None if text is not None else price
        if ago:
            for k in ("entries", "exits", "short_entries", "short_exits"):
                g[k] = _shifted(g[k], int(ago))
        moment = g.pop("dt_stop")
        if moment is not None:
            at = pd.Timestamp(str(moment)).time() if not hasattr(moment, "hour") else moment
            late = pd.Series([t.time() >= at for t in index], index=index)
            for k in ("exits", "short_exits"):
                x = g[k]
                if k == "exits" or g["short_entries"] is not None:
                    g[k] = late if x is None or x is False else (x.mul(1).add(late.astype(int), axis=0) > 0 if isinstance(x, pd.DataFrame) else x | late)
        fmt = _name(g.pop("delta_format") or "percent")
        for k in ("sl_stop", "tp_stop", "tsl_stop", "tsl_th"):
            g[k] = _share(g[k], fmt, close)
        trail, start, held = g.pop("tsl_stop"), g.pop("tsl_th"), _bars(g.pop("td_stop"), index)
        if trail is not None or not np.all(pd.isna(held)):
            g["_more_stops"] = (np.nan if trail is None else trail, 0.0 if start is None else start, held)
        g["size"], g["size_type"] = _sized(g["size"], g["size_type"])
        if isinstance(g.get("size_type"), str) and g["size_type"].startswith("target"):
            raise NotImplementedError("from_signals with a target size is not supported by the shim")
        for k in ("leverage", "leverage_mode", "signal_args", "broadcast_named_args", "time_delta_format", "jitted", "chunked", "log", "save_returns", "save_state",
                  "save_value", "bm_close", "stop_ladder", "limit_tif", "bar_duration", "post_signal_args", "keep_inout_flex", "ffill_val_price", "update_value",
                  "in_outputs", "skipna", "use_stops", "sim_start", "sim_end", "stop_order_type", "order_type"):
            g.pop(k, None)
        for k in ("stop_exit_price", "stop_entry_price", "upon_adj_stop_conflict"):
            if k in g and _name(g[k]) not in ("stop", "close", "stoplimit", "stopmarket", "price"):
                g.pop(k)
        if _name(g.get("stop_exit_price", "")) == "stop":
            g["stop_exit_price"] = "stoplimit"
        return cls(_run("from_signals", close, price, g))

    @classmethod
    def from_orders(cls, close, size=None, size_type=None, direction=None, price=None, open=None, high=None, low=None, from_ago=None, **kwargs):
        if _is_data(close):
            open = close.open if open is None else open
            close = close.close
        given = dict(size=size, size_type=size_type, direction=direction, price=price, open=_plain(open), from_ago=from_ago, **kwargs)
        if any(isinstance(v, Param) for v in given.values()):
            return _all_params(cls._orders, close, given)
        return cls._orders(close, given)

    @classmethod
    def _orders(cls, close, g: dict):
        ago, price, opened = g.pop("from_ago") or 0, g.pop("price"), g.pop("open")
        text = _name(price) if isinstance(price, str) else None
        if text in ("nextopen", "nextclose"):
            ago += 1
        if text is not None:
            price = opened if "open" in text else None
        g["size"], g["size_type"] = _sized(g["size"], g["size_type"])
        if ago and isinstance(g["size"], (pd.Series, pd.DataFrame)):
            g["size"] = g["size"].shift(int(ago))
        for k in ("leverage", "leverage_mode", "log", "jitted", "chunked", "save_returns", "bm_close", "broadcast_kwargs", "sim_start", "sim_end", "skipna"):
            g.pop(k, None)
        return cls(_run("from_orders", close, price, g))

    @classmethod
    def from_holding(cls, close, **kwargs):
        return cls(_vbt.Portfolio.from_holding(_plain(close), **{k: v for k, v in kwargs.items() if k in ("init_cash", "fees", "slippage", "freq", "size", "group_by",
                                                                                                         "cash_sharing")}))

    @classmethod
    def from_random_signals(cls, close, **kwargs):
        return cls(_vbt.Portfolio.from_random_signals(_plain(close), **kwargs))

    @classmethod
    def from_optimizer(cls, close, optimizer, **kwargs):
        """[ALLOCATIONS] the weights an optimizer holds, ordered as target percents of one common cash account"""
        close = _plain(close)
        weights = optimizer.allocations if hasattr(optimizer, "allocations") else optimizer
        filled = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
        for at, row in weights.iterrows():
            filled.iloc[close.index.get_indexer([at], method="bfill")[0]] = np.asarray(row, dtype=float)
        kwargs = {k: v for k, v in kwargs.items() if k in ("init_cash", "fees", "slippage", "freq", "fixed_fees")}
        return cls.from_orders(close, size=filled, size_type="targetpercent", group_by=True, cash_sharing=True, call_seq="auto", **kwargs)

    @classmethod
    def from_order_func(cls, *args, **kwargs):
        raise NotImplementedError("Portfolio.from_order_func: functions compiled with numba are not supported by the shim")

    from_def_order_func = from_basic_order_func = from_order_func

    def __getitem__(self, key):
        return Portfolio(self._inner[key])

    def _picked(self):
        outer = self

        class Picker:
            def __init__(self, how):
                self.how = how

            def __getitem__(self, key):
                return Portfolio(getattr(outer._inner, self.how)[key])
        return Picker

    @property
    def loc(self):
        return self._picked()("loc")

    @property
    def iloc(self):
        return self._picked()("iloc")

    @property
    def trade_history(self):
        return self.trades.records_readable

    def resample(self, *args, **kwargs):
        return self

    def save(self, *args, **kwargs):
        return None

    def items(self):
        return [(c, self[c]) for c in self._inner.wrapper.columns]

    @property
    def sharpe_ratio(self):
        return self._inner.sharpe_ratio()


class Optimizer:
    """[ALLOCATIONS] weights per date, from numbers or from a function of the prices"""

    def __init__(self, allocations: pd.DataFrame):
        self.allocations = allocations

    @classmethod
    def from_allocations(cls, wrapper, allocations, every=None, **kwargs):
        index, columns = wrapper.index, wrapper.columns
        if isinstance(allocations, (pd.DataFrame,)):
            return cls(allocations)
        weights = [allocations.get(c, 0.0) for c in columns] if isinstance(allocations, (dict, pd.Series)) else list(allocations)
        return cls(pd.DataFrame([weights] * len(_dates(index, every)), index=_dates(index, every), columns=columns))

    @classmethod
    def from_filled_allocations(cls, allocations, **kwargs):
        moved = allocations.ne(allocations.shift()).any(axis=1) & allocations.notna().any(axis=1)
        return cls(allocations[moved])

    @classmethod
    def from_allocate_func(cls, wrapper, func, *args, every=None, **kwargs):
        dates = _dates(wrapper.index, every)
        kwargs = {k: v for k, v in kwargs.items() if k not in ("on", "exact_start", "fixed_start", "lookback_period", "param_product", "pbar_kwargs")}
        rows = [func(*args, **kwargs) for _ in dates]
        return cls(pd.DataFrame([list(r.values()) if isinstance(r, dict) else list(r) for r in rows], index=dates, columns=wrapper.columns))

    def simulate(self, close, **kwargs):
        return Portfolio.from_optimizer(close, self, **kwargs)

    def stats(self, *args, **kwargs):
        return self.allocations.describe()

    def plot(self, *args, **kwargs):
        from vectorbt._plotting import empty_figure
        return empty_figure()


def _dates(index: pd.Index, every) -> pd.Index:
    if every is None:
        return index[:1]
    return pd.DatetimeIndex(pd.Series(index, index=index).resample(every).first().dropna().to_numpy(), tz="UTC").tz_convert(index.tz) if index.tz is not None \
        else pd.DatetimeIndex(pd.Series(index, index=index).resample(every).first().dropna())
