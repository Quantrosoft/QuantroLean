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
"""QuantroLean's vectorbt: the API of the vectorbt package as vectorbt scripts use it (Portfolio.from_signals /
from_orders / from_holding with their records and ratios, the built-in indicators and IndicatorFactory, the .vbt
accessor, vbt.settings, the Data classes), implemented anew from its documented behaviour (no code of the
original). Simulation in plain numpy, event by event; no numba. Plots are not drawn."""
from . import accessors as _accessors
from . import data, indicators, portfolio, signals  # noqa: F401
from ._plotting import empty_figure as _empty_figure
from ._settings import settings
from .data import AlpacaData, BinanceData, CCXTData, Data, GBMData, SyntheticData, YahooData, YFData  # noqa: F401
from .indicators import ATR, BBANDS, MA, MACD, MSTD, OBV, RSI, STOCH, IndicatorFactory  # noqa: F401
from .portfolio import Portfolio  # noqa: F401
from .signals import RAND, RANDNX, RANDX, RPROB, RPROBNX, RPROBX  # noqa: F401
from .portfolio.records import Drawdowns, Orders, Positions, Trades  # noqa: F401
from . import _plotting as plotting  # noqa: F401
from . import utils  # noqa: F401
from .utils import atomic_dict, merge_dicts, save_animation, set_seed  # noqa: F401

__version__ = "1.2.2"  # the vectorbt API level this shim follows

_accessors.register()


def cached_method(func=None, **kwargs):
    """vectorbt's caching decorator: QuantroLean caches nothing, the method runs as written"""
    if func is None:
        return lambda f: f
    return func


cached_property = property


def talib(func_name, **kwargs):
    return IndicatorFactory.from_talib(func_name, **kwargs)


def pandas_ta(func_name, **kwargs):
    return IndicatorFactory.from_pandas_ta(func_name, **kwargs)


def ta(cls_name, **kwargs):
    return IndicatorFactory.from_ta(cls_name, **kwargs)


def make_subplots(*args, **kwargs):
    try:
        from plotly.subplots import make_subplots as ms
        return ms(*args, **kwargs)
    except ImportError:
        return _empty_figure()


class Rep:
    def __init__(self, key, mapping=None):
        self.key, self.mapping = key, mapping or {}


class RepEval(Rep):
    pass


class RepFunc(Rep):
    pass


class Sub(Rep):
    pass
