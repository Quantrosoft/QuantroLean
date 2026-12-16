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
"""The DataFrame accessor `df.ta` and the Strategy helper of pandas_ta.

Each accessor method looks up its input columns in the frame (a kwarg such as close="hl2" picks another column or a
Series), calls the indicator function and then applies prefix / suffix / col_numbers and, with append=True, writes the
result into the frame. As in the library, an explicit method parameter that is also a column name (ebsw's close,
vwma's and pvol's volume) is swallowed: the column comes from the kwargs only. Strategies run sequentially; the
library's worker pool gives the same columns."""
from __future__ import annotations

from dataclasses import dataclass, field
from multiprocessing import cpu_count
from time import perf_counter
from typing import List
from warnings import simplefilter

import numpy as np
import pandas as pd

from pandas_ta import Category, EXCHANGE_TZ, Imports, version
from pandas_ta.candles import *  # noqa: F401,F403
from pandas_ta.candles import ALL_PATTERNS
from pandas_ta.cycles import *  # noqa: F401,F403
from pandas_ta.momentum import *  # noqa: F401,F403
from pandas_ta.overlap import *  # noqa: F401,F403
from pandas_ta.performance import *  # noqa: F401,F403
from pandas_ta.statistics import *  # noqa: F401,F403
from pandas_ta.trend import *  # noqa: F401,F403
from pandas_ta.volatility import *  # noqa: F401,F403
from pandas_ta.volume import *  # noqa: F401,F403
from pandas_ta.utils import *  # noqa: F401,F403
from pandas_ta.utils import final_time, get_time, is_datetime_ordered, total_time
from pandas_ta.utils import to_utc as _to_utc
from pandas_ta.utils.data import yf as _yf

import pandas_ta.candles as _m_candles
import pandas_ta.cycles as _m_cycles
import pandas_ta.momentum as _m_momentum
import pandas_ta.overlap as _m_overlap
import pandas_ta.performance as _m_performance
import pandas_ta.statistics as _m_statistics
import pandas_ta.trend as _m_trend
import pandas_ta.volatility as _m_volatility
import pandas_ta.volume as _m_volume
import pandas_ta.utils._signals as _m_signals

df = pd.DataFrame()


@dataclass
class Strategy:
    name: str
    ta: List = field(default_factory=list)
    description: str = "TA Description"
    created: str = get_time(to_string=True)

    def __post_init__(self):
        msgs = ["[X] Strategy requires the following argument(s):"]
        if self.name is None or not isinstance(self.name, str):
            msgs.append(' - name. Must be a string. Example: "My TA". Note: "all" is reserved.')
        if self.ta is None:
            pass
        elif isinstance(self.ta, list) and self.total_ta() > 0:
            pass
        else:
            msgs.append(" - ta. Format is a list of dicts. Example: [{'kind': 'sma', 'length': 10}]\n"
                        "       Check the indicator for the correct arguments if you receive this error.")
        if len(msgs) > 1:
            for m in msgs:
                print(m)

    def total_ta(self):
        return len(self.ta) if self.ta is not None else 0


AllStrategy = Strategy(name="All", description="All the indicators with their default settings. Pandas TA default.",
                       ta=None)
CommonStrategy = Strategy(
    name="Common Price and Volume SMAs", description="Common Price SMAs: 10, 20, 50, 200 and Volume SMA: 20.",
    ta=[{"kind": "sma", "length": 10}, {"kind": "sma", "length": 20}, {"kind": "sma", "length": 50},
        {"kind": "sma", "length": 200}, {"kind": "sma", "close": "volume", "length": 20, "prefix": "VOL"}])

# Accessor methods: name -> (input columns "var:kwarg:default", explicit parameters with their defaults).
_SPEC = {
    "cdl_pattern": ("open_:open:open high:high:high low:low:low close:close:close", "name='all', offset=None"),
    "cdl_z": ("open_:open:open high:high:high low:low:low close:close:close", "full=None, offset=None"),
    "ha": ("open_:open:open high:high:high low:low:low close:close:close", "offset=None"),
    "ebsw": ("close:close:close", "close=None, length=None, bars=None, offset=None"),
    "ao": ("high:high:high low:low:low", "fast=None, slow=None, offset=None"),
    "apo": ("close:close:close", "fast=None, slow=None, mamode=None, offset=None"),
    "bias": ("close:close:close", "length=None, mamode=None, offset=None"),
    "bop": ("open_:open:open high:high:high low:low:low close:close:close", "percentage=False, offset=None"),
    "brar": ("open_:open:open high:high:high low:low:low close:close:close",
             "length=None, scalar=None, drift=None, offset=None"),
    "cci": ("high:high:high low:low:low close:close:close", "length=None, c=None, offset=None"),
    "cfo": ("close:close:close", "length=None, offset=None"),
    "cg": ("close:close:close", "length=None, offset=None"),
    "cmo": ("close:close:close", "length=None, scalar=None, drift=None, offset=None"),
    "coppock": ("close:close:close", "length=None, fast=None, slow=None, offset=None"),
    "cti": ("close:close:close", "length=None, offset=None"),
    "dm": ("high:high:high low:low:low", "drift=None, offset=None, mamode=None"),
    "er": ("close:close:close", "length=None, drift=None, offset=None"),
    "eri": ("high:high:high low:low:low close:close:close", "length=None, offset=None"),
    "fisher": ("high:high:high low:low:low", "length=None, signal=None, offset=None"),
    "kdj": ("high:high:high low:low:low close:close:close", "length=None, signal=None, offset=None"),
    "kst": ("close:close:close", "roc1=None, roc2=None, roc3=None, roc4=None, sma1=None, sma2=None, sma3=None, "
                                 "sma4=None, signal=None, offset=None"),
    "macd": ("close:close:close", "fast=None, slow=None, signal=None, offset=None"),
    "mom": ("close:close:close", "length=None, offset=None"),
    "pgo": ("high:high:high low:low:low close:close:close", "length=None, offset=None"),
    "ppo": ("close:close:close", "fast=None, slow=None, scalar=None, mamode=None, offset=None"),
    "pvo": ("volume:volume:volume", "fast=None, slow=None, signal=None, scalar=None, offset=None"),
    "qqe": ("close:close:close", "length=None, smooth=None, factor=None, mamode=None, offset=None"),
    "roc": ("close:close:close", "length=None, offset=None"),
    "rsi": ("close:close:close", "length=None, scalar=None, drift=None, offset=None"),
    "rsx": ("close:close:close", "length=None, drift=None, offset=None"),
    "rvgi": ("open_:open:open high:high:high low:low:low close:close:close",
             "length=None, swma_length=None, offset=None"),
    "slope": ("close:close:close", "length=None, offset=None"),
    "smi": ("close:close:close", "fast=None, slow=None, signal=None, scalar=None, offset=None"),
    "squeeze": ("high:high:high low:low:low close:close:close",
                "bb_length=None, bb_std=None, kc_length=None, kc_scalar=None, mom_length=None, mom_smooth=None, "
                "use_tr=None, mamode=None, offset=None"),
    "squeeze_pro": ("high:high:high low:low:low close:close:close",
                    "bb_length=None, bb_std=None, kc_length=None, kc_scalar_wide=None, kc_scalar_normal=None, "
                    "kc_scalar_narrow=None, mom_length=None, mom_smooth=None, use_tr=None, mamode=None, "
                    "offset=None"),
    "stc": ("close:close:close", "ma1=None, ma2=None, osc=None, tclength=None, fast=None, slow=None, factor=None, "
                                 "offset=None"),
    "stoch": ("high:high:high low:low:low close:close:close",
              "fast_k=None, slow_k=None, slow_d=None, mamode=None, offset=None"),
    "stochrsi": ("high:high:high low:low:low close:close:close",
                 "length=None, rsi_length=None, k=None, d=None, mamode=None, offset=None"),
    "td_seq": ("close:close:close", "asint=None, offset=None, show_all=None"),
    "trix": ("close:close:close", "length=None, signal=None, scalar=None, drift=None, offset=None"),
    "tsi": ("close:close:close", "fast=None, slow=None, drift=None, mamode=None, offset=None"),
    "uo": ("high:high:high low:low:low close:close:close",
           "fast=None, medium=None, slow=None, fast_w=None, medium_w=None, slow_w=None, drift=None, offset=None"),
    "willr": ("high:high:high low:low:low close:close:close", "length=None, percentage=True, offset=None"),
    "alma": ("close:close:close", "length=None, sigma=None, distribution_offset=None, offset=None"),
    "dema": ("close:close:close", "length=None, offset=None"),
    "ema": ("close:close:close", "length=None, offset=None"),
    "fwma": ("close:close:close", "length=None, offset=None"),
    "hilo": ("high:high:high low:low:low close:close:close",
             "high_length=None, low_length=None, mamode=None, offset=None"),
    "hl2": ("high:high:high low:low:low", "offset=None"),
    "hlc3": ("high:high:high low:low:low close:close:close", "offset=None"),
    "hma": ("close:close:close", "length=None, offset=None"),
    "hwma": ("close:close:close", "na=None, nb=None, nc=None, offset=None"),
    "jma": ("close:close:close", "length=None, phase=None, offset=None"),
    "kama": ("close:close:close", "length=None, fast=None, slow=None, offset=None"),
    "linreg": ("close:close:close", "length=None, offset=None, adjust=None"),
    "mcgd": ("close:close:close", "length=None, offset=None"),
    "midpoint": ("close:close:close", "length=None, offset=None"),
    "midprice": ("high:high:high low:low:low", "length=None, offset=None"),
    "ohlc4": ("open_:open:open high:high:high low:low:low close:close:close", "offset=None"),
    "pwma": ("close:close:close", "length=None, offset=None"),
    "rma": ("close:close:close", "length=None, offset=None"),
    "sinwma": ("close:close:close", "length=None, offset=None"),
    "sma": ("close:close:close", "length=None, offset=None"),
    "ssf": ("close:close:close", "length=None, poles=None, offset=None"),
    "supertrend": ("high:high:high low:low:low close:close:close",
                   "period=None, multiplier=None, mamode=None, drift=None, offset=None"),
    "swma": ("close:close:close", "length=None, offset=None"),
    "t3": ("close:close:close", "length=None, a=None, offset=None"),
    "tema": ("close:close:close", "length=None, offset=None"),
    "trima": ("close:close:close", "length=None, offset=None"),
    "vidya": ("close:close:close", "length=None, offset=None"),
    "vwma": ("close:close:close volume:volume:volume", "volume=None, length=None, offset=None"),
    "wcp": ("high:high:high low:low:low close:close:close", "offset=None"),
    "wma": ("close:close:close", "length=None, offset=None"),
    "zlma": ("close:close:close", "length=None, mamode=None, offset=None"),
    "log_return": ("close:close:close", "length=None, cumulative=False, percent=False, offset=None"),
    "percent_return": ("close:close:close", "length=None, cumulative=False, percent=False, offset=None"),
    "entropy": ("close:close:close", "length=None, base=None, offset=None"),
    "kurtosis": ("close:close:close", "length=None, offset=None"),
    "mad": ("close:close:close", "length=None, offset=None"),
    "median": ("close:close:close", "length=None, offset=None"),
    "quantile": ("close:close:close", "length=None, q=None, offset=None"),
    "skew": ("close:close:close", "length=None, offset=None"),
    "stdev": ("close:close:close", "length=None, offset=None"),
    "tos_stdevall": ("close:close:close", "length=None, stds=None, offset=None"),
    "variance": ("close:close:close", "length=None, offset=None"),
    "zscore": ("close:close:close", "length=None, std=None, offset=None"),
    "adx": ("high:high:high low:low:low close:close:close",
            "length=None, lensig=None, mamode=None, scalar=None, drift=None, offset=None"),
    "amat": ("close:close:close", "fast=None, slow=None, mamode=None, lookback=None, offset=None"),
    "aroon": ("high:high:high low:low:low", "length=None, scalar=None, offset=None"),
    "chop": ("high:high:high low:low:low close:close:close",
             "length=None, atr_length=None, scalar=None, drift=None, offset=None"),
    "cksp": ("high:high:high low:low:low close:close:close", "p=None, x=None, q=None, mamode=None, offset=None"),
    "decay": ("close:close:close", "length=None, mode=None, offset=None"),
    "decreasing": ("close:close:close", "length=None, strict=None, asint=None, offset=None"),
    "dpo": ("close:close:close", "length=None, centered=True, offset=None"),
    "increasing": ("close:close:close", "length=None, strict=None, asint=None, offset=None"),
    "psar": ("high:high:high low:low:low close:close:None", "af0=None, af=None, max_af=None, offset=None"),
    "qstick": ("open_:open:open close:close:close", "length=None, offset=None"),
    "ttm_trend": ("high:high:high low:low:low close:close:close", "length=None, offset=None"),
    "vhf": ("close:close:close", "length=None, drift=None, offset=None"),
    "vortex": ("high:high:high low:low:low close:close:close", "drift=None, offset=None"),
    "above": ("a:close:a b:close:b", "asint=True, offset=None"),
    "above_value": ("a:close:a", "value=None, asint=True, offset=None"),
    "below": ("a:close:a b:close:b", "asint=True, offset=None"),
    "below_value": ("a:close:a", "value=None, asint=True, offset=None"),
    "cross": ("a:close:a b:close:b", "above=True, asint=True, offset=None"),
    "cross_value": ("a:close:a", "value=None, above=True, asint=True, offset=None"),
    "aberration": ("high:high:high low:low:low close:close:close", "length=None, atr_length=None, offset=None"),
    "accbands": ("high:high:high low:low:low close:close:close", "length=None, c=None, mamode=None, offset=None"),
    "atr": ("high:high:high low:low:low close:close:close", "length=None, mamode=None, offset=None"),
    "bbands": ("close:close:close", "length=None, std=None, mamode=None, offset=None"),
    "donchian": ("high:high:high low:low:low", "lower_length=None, upper_length=None, offset=None"),
    "hwc": ("close:close:close", "na=None, nb=None, nc=None, nd=None, scalar=None, offset=None"),
    "kc": ("high:high:high low:low:low close:close:close", "length=None, scalar=None, mamode=None, offset=None"),
    "massi": ("high:high:high low:low:low", "fast=None, slow=None, offset=None"),
    "natr": ("high:high:high low:low:low close:close:close", "length=None, mamode=None, scalar=None, offset=None"),
    "pdist": ("open_:open:open high:high:high low:low:low close:close:close", "drift=None, offset=None"),
    "rvi": ("high:high:high low:low:low close:close:close",
            "length=None, scalar=None, refined=None, thirds=None, mamode=None, drift=None, offset=None"),
    "thermo": ("high:high:high low:low:low",
               "long=None, short=None, length=None, mamode=None, drift=None, offset=None"),
    "true_range": ("high:high:high low:low:low close:close:close", "drift=None, offset=None"),
    "ui": ("close:close:close", "length=None, scalar=None, offset=None"),
    "aobv": ("close:close:close volume:volume:volume",
             "fast=None, slow=None, mamode=None, max_lookback=None, min_lookback=None, offset=None"),
    "efi": ("close:close:close volume:volume:volume", "length=None, mamode=None, offset=None, drift=None"),
    "eom": ("high:high:high low:low:low close:close:close volume:volume:volume",
            "length=None, divisor=None, offset=None, drift=None"),
    "kvo": ("high:high:high low:low:low close:close:close volume:volume:volume",
            "fast=None, slow=None, length_sig=None, mamode=None, offset=None, drift=None"),
    "mfi": ("high:high:high low:low:low close:close:close volume:volume:volume",
            "length=None, drift=None, offset=None"),
    "nvi": ("close:close:close volume:volume:volume", "length=None, initial=None, signed=True, offset=None"),
    "obv": ("close:close:close volume:volume:volume", "offset=None"),
    "pvi": ("close:close:close volume:volume:volume", "length=None, initial=None, signed=True, offset=None"),
    "pvol": ("close:close:close volume:volume:volume", "volume=None, offset=None"),
    "pvt": ("close:close:close volume:volume:volume", "offset=None"),
    "vp": ("close:close:close volume:volume:volume", "width=None, percent=None"),
}

_MODULES = (_m_candles, _m_cycles, _m_momentum, _m_overlap, _m_performance, _m_statistics, _m_trend, _m_volatility,
            _m_volume, _m_signals)
_ARG_NAME = {"a": "series_a", "b": "series_b"}


def _function(name):
    for m in _MODULES:
        f = m.__dict__.get(name)
        if callable(f) and getattr(f, "__module__", "") == m.__name__:
            return f
    raise AttributeError(f"pandas_ta has no indicator '{name}'")


def _parse_params(text):
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        k, v = part.split("=", 1)
        out.append((k.strip(), eval(v, {}, {})))  # literals only (None, True, False, 'all')
    return out


def _parse_cols(text):
    out = []
    for tok in text.split():
        var, key, dflt = tok.split(":")
        out.append((var, key, None if dflt == "None" else dflt))
    return out


def _make_method(name, cols_text, params_text):
    cols, params = _parse_cols(cols_text), _parse_params(params_text)
    pnames = [p for p, _ in params]
    colvars = {var for var, _, _ in cols}

    def method(self, *args, **kwargs):
        if len(args) > len(pnames):
            raise TypeError(f"{name}() takes {len(pnames)} positional arguments but {len(args)} were given")
        bound = dict(params)
        for p, v in zip(pnames, args):
            bound[p] = v
        for p in pnames:
            if p in kwargs:
                bound[p] = kwargs.pop(p)
        call = {}
        for var, key, dflt in cols:
            call[_ARG_NAME.get(var, var)] = self._get_column(kwargs.pop(key, dflt))
        for p, v in bound.items():
            if p not in colvars:
                call[p] = v
        result = _function(name)(**call, **kwargs)
        return self._post_process(result, **kwargs)

    method.__name__ = name
    method.__qualname__ = f"AnalysisIndicators.{name}"
    return method


class BasePandasObject(pd.core.base.PandasObject):
    def __init__(self, df, **kwargs):
        if df.empty:
            return
        if len(df.columns) > 0:
            common = {"Date": "date", "Time": "time", "Timestamp": "timestamp", "Datetime": "datetime",
                      "Open": "open", "High": "high", "Low": "low", "Close": "close", "Adj Close": "adj_close",
                      "Volume": "volume", "Dividends": "dividends", "Stock Splits": "split"}
            df.rename(columns=common, errors="ignore", inplace=True)
            if df.index.name is not None:
                df.index.rename(df.index.name.lower(), inplace=True)
            self._df = df
        else:
            raise AttributeError("[X] No columns!")

    def __call__(self, kind, *args, **kwargs):
        raise NotImplementedError()


@pd.api.extensions.register_dataframe_accessor("ta")
class AnalysisIndicators(BasePandasObject):
    _adjusted = None
    _cores = cpu_count()
    _df = pd.DataFrame()
    _exchange = "NYSE"
    _time_range = "years"
    _last_run = get_time(_exchange, to_string=True)

    def __init__(self, pandas_obj):
        self._validate(pandas_obj)
        self._df = pandas_obj
        self._last_run = get_time(self._exchange, to_string=True)

    @staticmethod
    def _validate(obj):
        if not isinstance(obj, (pd.DataFrame, pd.Series)):
            raise AttributeError("[X] Must be either a Pandas Series or DataFrame.")

    def __call__(self, kind=None, timed=False, version=False, **kwargs):
        if version:
            print(f"Pandas TA - Technical Analysis Indicators - v{self.version}")
        try:
            if isinstance(kind, str):
                kind = kind.lower()
                fn = getattr(self, kind)
                stime = perf_counter() if timed else None
                result = fn(**kwargs)
                self._last_run = get_time(self.exchange, to_string=True)
                if timed:
                    result.timed = final_time(stime)
                    print(f"[+] {kind}: {result.timed}")
                return result
            self.help()
        except BaseException:  # the library swallows every error here
            pass
        return None

    # ---- properties
    @property
    def adjusted(self):
        return self._adjusted

    @adjusted.setter
    def adjusted(self, value):
        self._adjusted = value if value is not None and isinstance(value, str) else None

    @property
    def cores(self):
        return self._cores

    @cores.setter
    def cores(self, value):
        cpus = cpu_count()
        if value is not None and isinstance(value, int):
            self._cores = int(value) if 0 <= value <= cpus else cpus
        else:
            self._cores = cpus

    @property
    def exchange(self):
        return self._exchange

    @exchange.setter
    def exchange(self, value):
        if value is not None and isinstance(value, str) and value in EXCHANGE_TZ:
            self._exchange = value

    @property
    def last_run(self):
        return self._last_run

    @property
    def categories(self):
        return list(Category.keys())

    @property
    def datetime_ordered(self):
        if hasattr(self, "_df"):
            return is_datetime_ordered(self._df)
        return False

    @property
    def reverse(self):
        return self._df.iloc[::-1]

    @property
    def time_range(self):
        return total_time(self._df, self._time_range)

    @time_range.setter
    def time_range(self, value):
        self._time_range = value if value is not None and isinstance(value, str) else "years"

    @property
    def to_utc(self):
        self._df = _to_utc(self._df)

    @property
    def version(self):
        return version

    # ---- result handling
    def _add_prefix_suffix(self, result=None, **kwargs):
        if result is None:
            return
        prefix = suffix = ""
        delimiter = kwargs.setdefault("delimiter", "_")
        if "prefix" in kwargs:
            prefix = f"{kwargs['prefix']}{delimiter}"
        if "suffix" in kwargs:
            suffix = f"{delimiter}{kwargs['suffix']}"
        if isinstance(result, pd.Series):
            result.name = prefix + result.name + suffix
        else:
            result.columns = [prefix + c + suffix for c in result.columns]

    def _append(self, result=None, **kwargs):
        if not kwargs.get("append"):
            return
        d = self._df
        if d is None or result is None:
            return
        simplefilter(action="ignore", category=pd.errors.PerformanceWarning)
        if "col_names" in kwargs and not isinstance(kwargs["col_names"], tuple):
            kwargs["col_names"] = (kwargs["col_names"],)
        if isinstance(result, pd.DataFrame):
            if "col_names" in kwargs and isinstance(kwargs["col_names"], tuple):
                if len(kwargs["col_names"]) >= len(result.columns):
                    for col, ind_name in zip(result.columns, kwargs["col_names"]):
                        d[ind_name] = result.loc[:, col]
                else:
                    print(f"Not enough col_names were specified : got {len(kwargs['col_names'])}, "
                          f"expected {len(result.columns)}.")
                    return
            else:
                for i, column in enumerate(result.columns):
                    d[column] = result.iloc[:, i]
        else:
            name = kwargs["col_names"][0] if "col_names" in kwargs and isinstance(kwargs["col_names"], tuple) \
                else result.name
            d[name] = result

    def _check_na_columns(self, stdout=True):
        return [x for x in self._df.columns if all(self._df[x].isna())]

    def _get_column(self, series):
        d = self._df
        if d is None:
            return None
        if isinstance(series, pd.Series):
            return series
        if series is None:
            return d[self.adjusted] if self.adjusted is not None else None
        if isinstance(series, str):
            if series in d.columns:
                return d[series]
            matches = d.columns.str.match(series, case=False)
            match = [i for i, x in enumerate(matches) if x]
            if len(match):
                return d.iloc[:, match[0]]
            cols = ", ".join(list(d.columns))
            print(f"[X] Ooops!!! It's {series not in d.columns}, the series '{series}' was not found in {cols}")
        return None

    def _indicators_by_category(self, name):
        return list(Category[name]) if name in self.categories else None

    def _post_process(self, result, **kwargs):
        verbose = kwargs.pop("verbose", False)
        if not isinstance(result, (pd.Series, pd.DataFrame)):
            if verbose:
                print("[X] Oops! The result was not a Series or DataFrame.")
            return self._df
        if isinstance(result, pd.DataFrame) and kwargs.get("col_numbers") is not None:
            result = result.iloc[:, [int(n) for n in kwargs["col_numbers"]]]
        self._add_prefix_suffix(result=result, **kwargs)
        self._append(result=result, **kwargs)
        return result

    def _strategy_mode(self, *args):
        name = "All"
        mode = {"all": False, "category": False, "custom": False}
        if len(args) == 0:
            mode["all"] = True
        else:
            if isinstance(args[0], str):
                if args[0].lower() == "all":
                    mode["all"] = True
                if args[0].lower() in self.categories:
                    name, mode["category"] = args[0], True
            if isinstance(args[0], Strategy):
                s = args[0]
                if s.ta is None or s.name.lower() == "all":
                    mode["all"] = True
                elif s.name.lower() in self.categories:
                    name, mode["category"] = s.name, True
                else:
                    name, mode["custom"] = s.name, True
        return name, mode

    # ---- helpers
    def constants(self, append, values):
        if isinstance(values, (np.ndarray, list)):
            if append:
                for x in values:
                    self._df[f"{x}"] = x
                return self._df[self._df.columns[-len(values):]]
            for x in values:
                del self._df[f"{x}"]
        return None

    def indicators(self, **kwargs):
        as_list = kwargs.setdefault("as_list", False)
        helpers = ["constants", "indicators", "strategy"]
        props = ["adjusted", "categories", "cores", "datetime_ordered", "exchange", "last_run", "reverse", "ticker",
                 "time_range", "to_utc", "version"]
        names = [x for x in dir(AnalysisIndicators) if not x.startswith("_") and not x.endswith("_")]
        removed = helpers + props
        excl = kwargs.setdefault("exclude", [])
        if isinstance(excl, list) and len(excl) > 0:
            removed += excl
        for x in removed:
            names.remove(x)
        if as_list:
            return names
        header = f"Pandas TA - Technical Analysis Indicators - v{self.version}"
        s = f"{header}\nTotal Indicators & Utilities: {len(names) + len(ALL_PATTERNS)}\n"
        if names:
            print(f"{s}Abbreviations:\n    {', '.join(names)}\n\nCandle Patterns:\n    {', '.join(ALL_PATTERNS)}")
        else:
            print(s)
        return None

    def strategy(self, *args, **kwargs):
        returns = kwargs.pop("returns", False)
        kwargs["append"] = True
        kwargs.pop("ordered", True)
        kwargs.pop("chunksize", None)
        initial = len(self._df.columns)
        excluded = ["above", "above_value", "below", "below_value", "cross", "cross_value", "long_run", "short_run",
                    "td_seq", "tsignals", "vp", "xsignals"]
        name, mode = self._strategy_mode(*args)
        user_excluded = kwargs.pop("exclude", [])
        if mode["all"] or mode["category"]:
            excluded += user_excluded
        if mode["category"]:
            ta = self._indicators_by_category(name.lower())
            for x in excluded:
                if x in ta:
                    ta.remove(x)
        elif mode["custom"]:
            ta = args[0].ta
            for kwds in ta:
                kwds["append"] = True
        elif mode["all"]:
            ta = self.indicators(as_list=True, exclude=excluded)
        else:
            print("[X] Not an available strategy.")
            return None
        ta = [k for k in ta if not (isinstance(k, dict) and "length" in k and k["length"] > self._df.shape[0])]
        verbose = kwargs.pop("verbose", False)
        if verbose:
            print(f"[+] Strategy: {name}\n[i] Indicator arguments: {kwargs}")
            if mode["all"] or mode["category"]:
                print(f"[i] Excluded[{len(excluded)}]: {', '.join(excluded)}")
        timed = kwargs.pop("timed", False)
        stime = perf_counter() if timed else None
        if mode["custom"]:
            for ind in ta:
                params = ind["params"] if "params" in ind and isinstance(ind["params"], tuple) else tuple()
                getattr(self, ind["kind"])(*params, **{**ind, **kwargs})
        else:
            for ind in ta:
                getattr(self, ind)(**kwargs)
        self._last_run = get_time(self.exchange, to_string=True)
        if verbose:
            print(f"[i] Total indicators: {len(ta)}")
            print(f"[i] Columns added: {len(self._df.columns) - initial}")
            print(f"[i] Last Run: {self._last_run}")
        if timed:
            print(f"[i] Runtime: {final_time(stime)}")
        return self._df if returns else None

    def ticker(self, ticker, **kwargs):
        kwargs.pop("ds", "yahoo")
        strategy = kwargs.pop("strategy", None)
        d = _yf(ticker, **kwargs)
        if d is None:
            return None
        if d.empty:
            print(f"[X] DataFrame is empty: {d.shape}")
            return None
        if kwargs.pop("lc_cols", False):
            d.index.name = d.index.name.lower()
            d.columns = d.columns.str.lower()
        self._df = d
        if strategy is not None:
            self.strategy(strategy, **kwargs)
        return d

    # ---- methods with their own column handling
    def ichimoku(self, tenkan=None, kijun=None, senkou=None, include_chikou=True, offset=None, **kwargs):
        high = self._get_column(kwargs.pop("high", "high"))
        low = self._get_column(kwargs.pop("low", "low"))
        close = self._get_column(kwargs.pop("close", "close"))
        result, span = _function("ichimoku")(high=high, low=low, close=close, tenkan=tenkan, kijun=kijun,
                                              senkou=senkou, include_chikou=include_chikou, offset=offset, **kwargs)
        self._add_prefix_suffix(result, **kwargs)
        self._add_prefix_suffix(span, **kwargs)
        self._append(result, **kwargs)
        return result, span

    def inertia(self, length=None, rvi_length=None, scalar=None, refined=None, thirds=None, mamode=None, drift=None,
                offset=None, **kwargs):
        close = self._get_column(kwargs.pop("close", "close"))
        f = _function("inertia")
        if refined is not None or thirds is not None:
            high = self._get_column(kwargs.pop("high", "high"))
            low = self._get_column(kwargs.pop("low", "low"))
            result = f(close=close, high=high, low=low, length=length, rvi_length=rvi_length, scalar=scalar,
                       refined=refined, thirds=thirds, mamode=mamode, drift=drift, offset=offset, **kwargs)
        else:
            result = f(close=close, length=length, rvi_length=rvi_length, scalar=scalar, refined=refined,
                       thirds=thirds, mamode=mamode, drift=drift, offset=offset, **kwargs)
        return self._post_process(result, **kwargs)

    def psl(self, open_=None, length=None, scalar=None, drift=None, offset=None, **kwargs):
        if open_ is not None:
            open_ = self._get_column(kwargs.pop("open", "open"))
        close = self._get_column(kwargs.pop("close", "close"))
        result = _function("psl")(close=close, open_=open_, length=length, scalar=scalar, drift=drift, offset=offset,
                                  **kwargs)
        return self._post_process(result, **kwargs)

    def _hlcv_open(self, fname, open_, kwargs, **params):
        if open_ is not None:
            open_ = self._get_column(kwargs.pop("open", "open"))
        high = self._get_column(kwargs.pop("high", "high"))
        low = self._get_column(kwargs.pop("low", "low"))
        close = self._get_column(kwargs.pop("close", "close"))
        volume = self._get_column(kwargs.pop("volume", "volume"))
        result = _function(fname)(high=high, low=low, close=close, volume=volume, open_=open_, **params, **kwargs)
        return self._post_process(result, **kwargs)

    def ad(self, open_=None, signed=True, offset=None, **kwargs):
        return self._hlcv_open("ad", open_, kwargs, signed=signed, offset=offset)

    def adosc(self, open_=None, fast=None, slow=None, signed=True, offset=None, **kwargs):
        return self._hlcv_open("adosc", open_, kwargs, fast=fast, slow=slow, signed=signed, offset=offset)

    def cmf(self, open_=None, length=None, offset=None, **kwargs):
        return self._hlcv_open("cmf", open_, kwargs, length=length, offset=offset)

    def long_run(self, fast=None, slow=None, length=None, offset=None, **kwargs):
        if fast is None and slow is None:
            return self._df
        result = _function("long_run")(fast=fast, slow=slow, length=length, offset=offset, **kwargs)
        return self._post_process(result, **kwargs)

    def short_run(self, fast=None, slow=None, length=None, offset=None, **kwargs):
        if fast is None and slow is None:
            return self._df
        result = _function("short_run")(fast=fast, slow=slow, length=length, offset=offset, **kwargs)
        return self._post_process(result, **kwargs)

    def tsignals(self, trend=None, asbool=None, trend_reset=None, trend_offset=None, offset=None, **kwargs):
        if trend is None:
            return self._df
        result = _function("tsignals")(trend, asbool=asbool, trend_offset=trend_offset, trend_reset=trend_reset,
                                       offset=offset, **kwargs)
        return self._post_process(result, **kwargs)

    def xsignals(self, signal=None, xa=None, xb=None, above=None, long=None, asbool=None, trend_reset=None,
                 trend_offset=None, offset=None, **kwargs):
        if signal is None:
            return self._df
        result = _function("xsignals")(signal=signal, xa=xa, xb=xb, above=above, long=long, asbool=asbool,
                                       trend_offset=trend_offset, trend_reset=trend_reset, offset=offset, **kwargs)
        return self._post_process(result, **kwargs)

    def vwap(self, anchor=None, offset=None, **kwargs):
        high = self._get_column(kwargs.pop("high", "high"))
        low = self._get_column(kwargs.pop("low", "low"))
        close = self._get_column(kwargs.pop("close", "close"))
        volume = self._get_column(kwargs.pop("volume", "volume"))
        if not self.datetime_ordered:
            volume.index = self._df.index
        result = _function("vwap")(high=high, low=low, close=close, volume=volume, anchor=anchor, offset=offset,
                                   **kwargs)
        return self._post_process(result, **kwargs)

    def pvr(self, **kwargs):
        close = self._get_column(kwargs.pop("close", "close"))
        volume = self._get_column(kwargs.pop("volume", "volume"))
        return self._post_process(_function("pvr")(close=close, volume=volume), **kwargs)


for _name, (_cols, _params) in _SPEC.items():
    setattr(AnalysisIndicators, _name, _make_method(_name, _cols, _params))
del _name, _cols, _params
