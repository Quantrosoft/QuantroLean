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
"""QuantroLean's pandas_ta: the pandas-ta 0.3.14b0 interface for Python strategies (freqtrade and others) on
QuantroLean. Own code under the MIT license, written from the library's documented behaviour.

Where the library takes TA-Lib's function (it does whenever TA-Lib is importable), the QuantroLean TA-Lib shim runs
it on Lean's indicators; full rolling windows go through Lean as well (quantrolean_shims.rolling). The rest follows
the library's pandas / numpy arithmetic, so a strategy sees the numbers it was written against.

Importing pandas_ta registers the DataFrame accessor `df.ta`."""
from importlib.util import find_spec

name = "pandas_ta"
version = __version__ = "0.3.14b0"

Imports = {
    "alphaVantage-api": find_spec("alphaVantageAPI") is not None,
    "matplotlib": find_spec("matplotlib") is not None,
    "mplfinance": find_spec("mplfinance") is not None,
    "numba": find_spec("numba") is not None,
    "yaml": find_spec("yaml") is not None,
    "scipy": find_spec("scipy") is not None,
    "sklearn": find_spec("sklearn") is not None,
    "statsmodels": find_spec("statsmodels") is not None,
    "stochastic": find_spec("stochastic") is not None,
    "talib": find_spec("talib") is not None,
    "tqdm": find_spec("tqdm") is not None,
    "vectorbt": find_spec("vectorbt") is not None,
    "yfinance": find_spec("yfinance") is not None,
}

Category = {
    "candles": ["cdl_pattern", "cdl_z", "ha"],
    "cycles": ["ebsw"],
    "momentum": ["ao", "apo", "bias", "bop", "brar", "cci", "cfo", "cg", "cmo", "coppock", "cti", "er", "eri",
                 "fisher", "inertia", "kdj", "kst", "macd", "mom", "pgo", "ppo", "psl", "pvo", "qqe", "roc", "rsi",
                 "rsx", "rvgi", "slope", "smi", "squeeze", "squeeze_pro", "stc", "stoch", "stochrsi", "td_seq",
                 "trix", "tsi", "uo", "willr"],
    "overlap": ["alma", "dema", "ema", "fwma", "hilo", "hl2", "hlc3", "hma", "ichimoku", "jma", "kama", "linreg",
                "mcgd", "midpoint", "midprice", "ohlc4", "pwma", "rma", "sinwma", "sma", "ssf", "supertrend",
                "swma", "t3", "tema", "trima", "vidya", "vwap", "vwma", "wcp", "wma", "zlma"],
    "performance": ["log_return", "percent_return"],
    "statistics": ["entropy", "kurtosis", "mad", "median", "quantile", "skew", "stdev", "tos_stdevall", "variance",
                   "zscore"],
    "trend": ["adx", "amat", "aroon", "chop", "cksp", "decay", "decreasing", "dpo", "increasing", "long_run",
              "psar", "qstick", "short_run", "tsignals", "ttm_trend", "vhf", "vortex", "xsignals"],
    "volatility": ["aberration", "accbands", "atr", "bbands", "donchian", "hwc", "kc", "massi", "natr", "pdist",
                   "rvi", "thermo", "true_range", "ui"],
    "volume": ["ad", "adosc", "aobv", "cmf", "efi", "eom", "kvo", "mfi", "nvi", "obv", "pvi", "pvol", "pvr", "pvt"],
}

CANGLE_AGG = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}

EXCHANGE_TZ = {"NZSX": 12, "ASX": 11, "TSE": 9, "HKE": 8, "SSE": 8, "SGX": 8, "NSE": 5.5, "DIFX": 4, "RTS": 3,
               "JSE": 2, "FWB": 1, "LSE": 1, "BMF": -2, "NYSE": -4, "TSX": -4}

RATE = {"DAYS_PER_MONTH": 21, "MINUTES_PER_HOUR": 60, "MONTHS_PER_YEAR": 12, "QUARTERS_PER_YEAR": 4,
        "TRADING_DAYS_PER_YEAR": 252, "TRADING_HOURS_PER_DAY": 6.5, "WEEKS_PER_YEAR": 52, "YEARLY": 1}

from pandas_ta.core import *  # noqa: E402,F401,F403


def _register_submodules():
    """The library keeps one module per indicator (pandas_ta/overlap/zlma.py ...); strategies import from them
    (`from pandas_ta.overlap.zlma import zlma`). Each indicator gets such a module here, holding its function."""
    import sys
    import types
    from pandas_ta.candles import ALL_PATTERNS, cdl, cdl_doji, cdl_inside
    from pandas_ta.core import _function
    extra = {"candles": {"cdl_doji": ["cdl_doji"], "cdl_inside": ["cdl_inside"]},
             "momentum": {"dm": ["dm"]}}
    for cat, names in Category.items():
        groups = {n: [n] for n in names}
        groups.update(extra.get(cat, {}))
        for mod, fns in groups.items():
            full = f"pandas_ta.{cat}.{mod}"
            if full in sys.modules:
                continue
            m = types.ModuleType(full)
            for fn in fns:
                setattr(m, fn, _function(fn))
            sys.modules[full] = m
    sys.modules["pandas_ta.candles.cdl_pattern"].ALL_PATTERNS = ALL_PATTERNS
    sys.modules["pandas_ta.candles.cdl_pattern"].cdl = cdl
    sys.modules["pandas_ta.candles.cdl_pattern"].cdl_doji = cdl_doji
    sys.modules["pandas_ta.candles.cdl_pattern"].cdl_inside = cdl_inside
    # pandas-ta 0.4 moved the constants to pandas_ta.maps
    maps = types.ModuleType("pandas_ta.maps")
    for k in ("Imports", "Category", "CANGLE_AGG", "EXCHANGE_TZ", "RATE"):
        setattr(maps, k, globals()[k])
    sys.modules.setdefault("pandas_ta.maps", maps)


_register_submodules()
del _register_submodules


def __getattr__(name):
    from quantrolean_shims import slips     # [AUTHOR-SLIPS]
    return slips.function("pandas_ta", slips.PANDAS_TA, name)
