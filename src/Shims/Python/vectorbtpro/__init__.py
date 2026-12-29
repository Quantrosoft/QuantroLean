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
"""QuantroLean's vectorbtpro: scripts written for vectorbt PRO on QuantroLean's vectorbt [PRO-WORDS].

Written after the way public scripts call the package; its own code and its documentation are not public and were not read. Portfolios
(portfolio/base.py), data objects (data.py), indicators (indicators/factory.py), time frames and parameters (_more.py) are PRO's words for
vectorbt's simulation; every other name is vectorbt's. What this layer does not know raises AttributeError or NotImplementedError."""
import sys as _sys
import types as _types
from itertools import combinations, product  # noqa: F401

import numpy as np
import pandas as pd

import vectorbt as _vbt
from vectorbt import Rep, RepFunc, Sub, make_subplots, merge_dicts, settings, pandas_ta, ta  # noqa: F401

from . import _typing as tp  # noqa: F401
from . import data, generic, indicators, nb, portfolio, utils  # noqa: F401
from ._more import (ArrayWrapper, Default, ProgressBar, prettify, utc_timestamp, Resampler, Timer, date_range, indicator, load, offset, parameterized, quiet, run_arg_dict, run_func_dict,  # noqa: F401
                    symbol_dict, timedelta, timestamp, to_1d_array, to_2d_array)
from .data import (AlpacaData, AVData, BinanceData, CCXTData, CSVData, Data, DuckDBData, FeatherData, GBMData, GBMOHLCData, HDFData,  # noqa: F401
                   NDLData, ParquetData, PolygonData, RandomData, RandomOHLCData, SQLData, SyntheticData, TVData, YFData)
from .indicators.factory import ADX, ATR, BBANDS, MA, MACD, OBV, RSI, PIVOTINFO, STOCH, SUPERTREND, VWAP, IndicatorFactory, talib  # noqa: F401
from .nb import dt_nb, ret_nb  # noqa: F401
from .portfolio import enums as pf_enums  # noqa: F401
from .portfolio.base import Optimizer as PortfolioOptimizer  # noqa: F401
from .portfolio.base import Param, Portfolio  # noqa: F401
from .splitter import RelRange, SKLSplitter, Splitter, SplitterCV, Takeable  # noqa: F401
from .utils.config import Config, FrozenConfig, HybridConfig, ReadonlyConfig  # noqa: F401

__version__ = "2024.12.15"
IF, PF, PFO = IndicatorFactory, Portfolio, PortfolioOptimizer
enums = pf_enums
format_func = prettify


class RepEval(Rep):
    def __init__(self, expression, context=None, **kwargs):
        super().__init__(expression, context)


phelp = pprint = clear_cache = flush = print_cache_stats = make_dir = remove_file = save = pdir = open_api_ref = check_installed = quiet
Timestamp, Timedelta = pd.Timestamp, pd.Timedelta


def _set(self, path, value, **kwargs):
    """settings.set("plotting.pre_show_func", f)"""
    *parts, last = str(path).split(".")
    for part in parts:
        self = self.setdefault(part, Config())
    self[last] = value


type(settings).set = _set
settings["wrapping"] = settings["array_wrapper"]
settings["pbar"] = Config(disable=True)
for _name in ("execution", "params", "knowledge", "chunking", "jitting", "resampling", "splitter", "data_saver", "notebook", "ohlcv", "drawings"):
    settings.setdefault(_name, Config())
try:
    from numba import njit, prange  # noqa: F401
except ImportError:
    prange = range

    def njit(*args, **kwargs):
        return args[0] if args and callable(args[0]) else (lambda f: f)
vbt = _sys.modules[__name__]
__all__ = ["vbt", "np", "pd", "njit", "prange", "product", "combinations"]
dt = _types.SimpleNamespace(to_ns=lambda x: np.asarray(x).astype("datetime64[ns]").astype("int64"), to_timestamp=timestamp, to_freq=offset)


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    if hasattr(_vbt, name):
        return getattr(_vbt, name)
    raise AttributeError(f"vectorbtpro.{name} is not supported by the shim")
