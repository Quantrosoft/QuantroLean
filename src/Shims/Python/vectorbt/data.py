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
"""vbt.Data and its download classes (YFData, BinanceData, CCXTData, AlpacaData). QuantroLean does not fetch
prices over the network: download() raises unless a runner has given the classes a data source (the corpus runner
answers with local bars). Data.from_data wraps frames the script already has."""
from __future__ import annotations

import pandas as pd


class Data:
    def __init__(self, data: dict, **kwargs):
        self.data = dict(data)
        self.symbols = list(self.data)

    @classmethod
    def from_data(cls, data, **kwargs):
        if isinstance(data, (pd.Series, pd.DataFrame)):
            data = {getattr(data, "name", None) or 0: data}
        return cls(data)

    @classmethod
    def download(cls, symbols=None, **kwargs):
        raise ConnectionError(f"{cls.__name__}.download: QuantroLean fetches no prices over the network; "
                              "give the script local data (vbt.Data.from_data)")

    @classmethod
    def load(cls, *a, **k):
        raise FileNotFoundError("Data.load: no saved data in this run")

    def save(self, *a, **k):
        return None

    def update(self, *args, **kwargs):
        return self

    def get(self, column=None, **kwargs):
        def col(df, c):
            if isinstance(df, pd.Series):
                return df
            for name in df.columns:
                if str(name).lower() == str(c).lower():
                    return df[name]
            return df[c]
        if len(self.symbols) == 1:
            df = self.data[self.symbols[0]]
            if column is None:
                return df
            if isinstance(column, (list, tuple)):
                return tuple(col(df, c) for c in column)
            return col(df, column)
        if column is None:
            return dict(self.data)
        cols = [column] if isinstance(column, str) else list(column)
        frames = tuple(pd.DataFrame({s: col(df, c) for s, df in self.data.items()}).rename_axis("symbol", axis=1)
                       for c in cols)
        return frames[0] if len(frames) == 1 else frames

    def concat(self, **kwargs):
        cols = next(iter(self.data.values())).columns
        return {c: self.get(c) for c in cols}

    @property
    def wrapper(self):
        from ._wrap import Wrapper
        df = next(iter(self.data.values()))
        return Wrapper(df.index, pd.Index(self.symbols), 2 if len(self.symbols) > 1 else 1)

    def __getattr__(self, name):
        if name.startswith("_") or name in ("data", "symbols"):
            raise AttributeError(name)
        lowered = {"close": "Close", "open": "Open", "high": "High", "low": "Low", "volume": "Volume"}
        if name in lowered:
            return self.get(lowered[name])
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def plot(self, *a, **k):
        from ._plotting import empty_figure
        return empty_figure()

    def stats(self, *a, **k):
        return pd.Series({"Symbols": len(self.symbols)})


class YFData(Data):
    pass


class BinanceData(Data):
    pass


class CCXTData(Data):
    pass


class AlpacaData(Data):
    pass


class YahooData(Data):
    pass


class SyntheticData(Data):
    pass


class GBMData(Data):
    pass
