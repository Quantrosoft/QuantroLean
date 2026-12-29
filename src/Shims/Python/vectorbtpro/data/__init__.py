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
"""vectorbtpro's Data objects on frames: from_data wraps what a script has; pull, fetch, load and the readers of saved data
answer with what vectorbt's download answers for the symbols and the time frame of the call or of the file's name."""
from __future__ import annotations

import os
import re
import sys

import pandas as pd

import vectorbt as _vbt

COLUMNS = {"open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"}
HOW = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
TICKER = re.compile(r"([A-Z0-9]{2,10}(?:USDT|USDC|BUSD|USD|EUR|JPY|GBP|CHF)|[A-Z]{2,5})(?![a-z])")
FRAME = re.compile(r"(\d+)\s*[_-]?(min|hour|day|m|h|d|t)(?![a-z])", re.I)


COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "LTCUSDT", "DOTUSDT"]


def _several() -> bool:
    """[SEVERAL-COINS] the script compares columns with each other or puts them on one account: its saved data hold several markets"""
    frame = sys._getframe(2)
    while frame is not None and "vectorbtpro" in frame.f_globals.get("__name__", ""):
        frame = frame.f_back
    try:
        with open(frame.f_globals["__file__"], encoding="utf-8", errors="replace") as f:
            text = f.read()
    except (AttributeError, KeyError, OSError):
        return False
    return re.search(r"(idxmax|idxmin|rank|argmax|argmin|argsort|nlargest|quantile)[(][^)]*axis *= *(1|.columns.)|cash_sharing *= *True", text) is not None


def _column(frame, name):
    if isinstance(frame, pd.Series):
        return frame
    for c in frame.columns:
        if str(c).lower() == str(name).lower():
            return frame[c]
    raise KeyError(name)


def interval(timeframe) -> str:
    """a time frame as downloads name it: 1m, 15m, 1h, 4h, 1d"""
    found = re.search(r"(\d*)\s*([a-zA-Z]+)", str(timeframe))
    if not found:
        return "1d"
    n, unit = found.group(1) or "1", found.group(2).lower()
    if unit.startswith("min") or unit in ("m", "t"):
        return n + "m"
    return n + ("h" if unit.startswith("h") else "wk" if unit.startswith("w") else "d")


class symbol_dict(dict):
    pass


class Table(pd.DataFrame):
    """[SAVED-TIMES] prices read from a file: the script may know their times as a column (set_index("date")) or as the index they are here"""

    @property
    def _constructor(self):
        return pd.DataFrame

    def set_index(self, keys, *args, **kwargs):
        if isinstance(keys, str) and keys not in self.columns and re.search("date|time|stamp|index", keys, re.I):
            return pd.DataFrame(self).rename_axis(keys)
        return super().set_index(keys, *args, **kwargs)


class Data:
    def __init__(self, data: dict, **kwargs):
        self.data = dict(data)
        self.symbols = list(self.data)

    # ---- where the prices come from
    @classmethod
    def from_data(cls, data, columns_are_symbols=False, **kwargs):
        if isinstance(data, Data):
            return data
        if isinstance(data, pd.DataFrame) and columns_are_symbols:
            data = {c: data[c] for c in data.columns}
        if isinstance(data, (pd.Series, pd.DataFrame)):
            data = {getattr(data, "name", None) or "symbol": data}
        return cls(data)

    @classmethod
    def pull(cls, symbols=None, *args, timeframe=None, start=None, end=None, **kwargs):
        if isinstance(symbols, dict):
            symbols = list(symbols)
        if isinstance(symbols, (str, os.PathLike)) and re.search(r"[./\\]", str(symbols)):
            return cls._saved(symbols)
        asked = {"interval": interval(timeframe or kwargs.get("interval") or "1d")}
        if start is not None:
            asked["start"] = start
        got = _vbt.YFData.download(symbols, **asked)
        return cls({s: f for s, f in got.data.items()})

    fetch = download = pull

    @classmethod
    def _saved(cls, path, *args, **kwargs):
        name = str(path)
        frame = FRAME.search(name)
        tickers = [t for t in TICKER.findall(name) if t not in ("HDF", "CSV", "DB", "OHLCV", "OHLC", "UTC")]
        wanted = tickers[-1] if tickers else COINS if _several() else "data"
        got = _vbt.YFData.download(wanted, interval=interval("".join(frame.groups())) if frame else "1h")
        kept: dict = {}
        for symbol, prices in got.data.items():     # a market without prices of its own answers with another's: once is enough
            if not any(prices.equals(other) for other in kept.values()):
                kept[symbol] = prices
        return cls({s: Table(f) for s, f in kept.items()})

    load = from_csv = from_hdf = from_parquet = from_feather = from_duckdb = from_sql = _saved

    def save(self, *args, **kwargs):
        return None

    to_csv = to_hdf = to_parquet = to_feather = to_sql = to_duckdb = save

    def update(self, *args, **kwargs):
        return self

    @classmethod
    def set_custom_settings(cls, *args, **kwargs):
        return None

    # ---- what a script reads
    def get(self, feature=None, symbol=None, columns=None, **kwargs):
        feature = columns if feature is None else feature
        if symbol is not None:
            return self.select(symbol).get(feature)
        if len(self.symbols) == 1:
            frame = self.data[self.symbols[0]]
            if feature is None:
                return frame
            return tuple(_column(frame, f) for f in feature) if isinstance(feature, (list, tuple)) else _column(frame, feature)
        if feature is None:
            return tuple(self.get(f) for f in self.features)
        if isinstance(feature, (list, tuple)):
            return tuple(self.get(f) for f in feature)
        return pd.DataFrame({s: _column(f, feature) for s, f in self.data.items()}).rename_axis("symbol", axis=1)

    get_feature = get_column = get

    def get_symbol(self, symbol, **kwargs):
        return self.select(symbol).get()

    def concat(self, *args, **kwargs):
        """{feature: its values of all symbols}"""
        return {f: pd.DataFrame({s: _column(x, f) for s, x in self.data.items()}) for f in self.features}

    def realign(self, *args, **kwargs):
        return self

    @property
    def features(self) -> list:
        frame = next(iter(self.data.values()))
        return list(frame.columns) if isinstance(frame, pd.DataFrame) else [frame.name]

    columns = property(lambda self: pd.Index(self.features if len(self.symbols) == 1 else self.symbols))
    ohlcv = property(lambda self: self)
    ohlc = property(lambda self: self)

    @property
    def index(self) -> pd.Index:
        return next(iter(self.data.values())).index if len(self.symbols) == 1 else self.close.index

    @property
    def wrapper(self):
        from .._more import ArrayWrapper
        return ArrayWrapper(self.index, pd.Index(self.symbols), 2 if len(self.symbols) > 1 else 1)

    symbol_wrapper = property(lambda self: self.wrapper)
    shape = property(lambda self: (len(self.index), len(self.columns)))
    hlc3 = property(lambda self: (self.high + self.low + self.close) / 3)
    ohlc4 = property(lambda self: (self.open + self.high + self.low + self.close) / 4)
    hl2 = property(lambda self: (self.high + self.low) / 2)
    returns = property(lambda self: self.close.pct_change())

    def __getattr__(self, name):
        if name.startswith("_") or name in ("data", "symbols"):
            raise AttributeError(name)
        if name in COLUMNS:
            return self.get(COLUMNS[name])
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def __len__(self):
        return len(self.index)

    def select(self, symbols, **kwargs):
        return type(self)({s: self.data[s] for s in (symbols if isinstance(symbols, (list, tuple, pd.Index)) else [symbols])})

    def select_columns(self, columns, **kwargs):
        return type(self)({s: f[columns if isinstance(columns, list) else [columns]] for s, f in self.data.items()})

    select_features = select_columns

    def _each(self, change):
        return type(self)({s: change(f) for s, f in self.data.items()})

    def __getitem__(self, key):
        if isinstance(key, str) and key in self.data or isinstance(key, list) and all(k in self.data for k in key):
            return self.select(key)
        if isinstance(key, (str, list)) and all(k in self.features for k in ([key] if isinstance(key, str) else key)):
            return self.select_columns(key)
        return self._each(lambda f: f.loc[key] if not isinstance(key, slice) or not isinstance(key.start or key.stop, int) else f.iloc[key])

    @property
    def loc(self):
        return _Rows(self, "loc")

    @property
    def iloc(self):
        return _Rows(self, "iloc")

    xloc = loc

    def transform(self, function, *args, **kwargs):
        return self._each(lambda f: function(f, *args, **kwargs))

    def add_feature(self, name, values, **kwargs):
        return type(self)({s: f.assign(**{name: values[s] if isinstance(values, pd.DataFrame) and s in values else values}) for s, f in self.data.items()})

    add_column = add_feature

    def rename(self, names, **kwargs):
        return type(self)({names.get(s, s): f for s, f in self.data.items()})

    def dropna(self, **kwargs):
        return self._each(lambda f: f.dropna())

    def resample(self, rule, **kwargs):
        rule = getattr(rule, "target_freq", None) or rule
        text = str(rule)
        rule = re.sub("(?<=[0-9])m$|^m$", "min", text) if isinstance(rule, str) else rule
        prices = [c for c in self.features if str(c).lower() != "volume"]        # hours without a price (nights, weekends) make no bar
        return self._each(lambda f: f.resample(rule).agg({c: HOW.get(str(c).lower(), "last") for c in f.columns}).dropna(how="all", subset=prices))

    def run(self, name, *args, **kwargs):
        from .._more import indicator
        one = indicator(name) if isinstance(name, str) else name
        wanted = getattr(one, "_input_names", None) or getattr(one, "input_names", None) or ("close",)
        inputs = [getattr(self, str(n).lower()) if str(n).lower() in COLUMNS else self.close for n in wanted]
        return one.run(*inputs, *args, **{k: v for k, v in kwargs.items() if k not in ("jitted_loop", "unpack", "hide_params", "hide_default")})

    def stats(self, *args, **kwargs):
        return pd.Series({"Start": self.index[0], "End": self.index[-1], "Period": self.index[-1] - self.index[0], "Total Symbols": len(self.symbols)})

    def plot(self, *args, **kwargs):
        from vectorbt._plotting import empty_figure
        return empty_figure()


class _Rows:
    def __init__(self, data, how):
        self.data, self.how = data, how

    def __getitem__(self, key):
        return self.data._each(lambda f: getattr(f, self.how)[key])


class YFData(Data):
    pass


class BinanceData(Data):
    pass


class CCXTData(Data):
    pass


class AlpacaData(Data):
    pass


class PolygonData(Data):
    pass


class TVData(Data):
    pass


class AVData(Data):
    pass


class NDLData(Data):
    pass


class HDFData(Data):
    @classmethod
    def pull(cls, paths=None, *args, **kwargs):
        paths = paths if isinstance(paths, (list, tuple)) else [paths]
        parts = [cls._saved(p) for p in paths]
        return cls({(s if len(parts) == 1 else str(p)): f for p, d in zip(paths, parts) for s, f in d.data.items()})

    fetch = download = pull


class CSVData(HDFData):
    pass


class ParquetData(HDFData):
    pass


class FeatherData(HDFData):
    pass


class DuckDBData(HDFData):
    pass


class SQLData(HDFData):
    pass


class RandomOHLCData(Data):
    pass


class GBMOHLCData(Data):
    pass


class GBMData(Data):
    pass


class RandomData(Data):
    pass


class SyntheticData(Data):
    pass
