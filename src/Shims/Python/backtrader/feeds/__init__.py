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
"""The data feeds a strategy script creates: pandas frames and the common CSV layouts. Online sources (Yahoo,
Quandl, brokers) are not reachable in QuantroLean; their classes exist so a script imports and the QuantroLean
runner gives them bars. InfluxDB needs the influxdb package, as in backtrader."""
from __future__ import annotations

import collections  # noqa: F401 - names scripts read here: backtrader's feeds modules import them, and the package takes all of them
import datetime as _dt
import io  # noqa: F401
import itertools  # noqa: F401
from datetime import date, datetime, time, timedelta  # noqa: F401

import numpy as np

from .. import feed  # noqa: F401
from ..dataseries import TimeFrame  # noqa: F401
from ..feed import (FIELDS, AbstractDataBase, CSVDataBase, CSVFeedBase, DataBase, DataClone, FeedBase,  # noqa: F401
                    dates_to_num)
from ..utils.date import date2num, num2date  # noqa: F401


def _frame_arrays(feed, df, datetime_spec, nocase=True, colpos_base=0):
    """the line arrays of a pandas frame for a feed whose params name the columns (-1 = find by line name,
    None = not there, int = position, str = name)"""
    import pandas as pd
    cols = list(df.columns)
    lower = {str(c).lower(): c for c in cols} if nocase else {str(c): c for c in cols}
    out = {}
    if datetime_spec is None:
        out["datetime"] = dates_to_num(df.index)
    else:
        col = _col(df, cols, lower, datetime_spec, "datetime", nocase)
        out["datetime"] = dates_to_num(pd.to_datetime(df[col])) if col is not None else dates_to_num(df.index)
    for name in feed._ql_lines:
        if name == "datetime":
            continue
        spec = getattr(feed.p, name, -1) if name in feed.p._getkeys() else -1
        col = _col(df, cols, lower, spec, name, nocase)
        if col is None:
            out[name] = np.full(len(df), np.nan)
        else:
            out[name] = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
    return out


def _col(df, cols, lower, spec, name, nocase):
    if spec is None:
        return None
    if isinstance(spec, str):
        key = spec.lower() if nocase else spec
        return lower.get(key, spec if spec in cols else None)
    if isinstance(spec, (int, np.integer)):
        if spec < 0:
            return lower.get(name.lower() if nocase else name)
        return cols[spec] if spec < len(cols) else None
    return None


class PandasData(DataBase):
    params = (("nocase", True), ("datetime", None), ("open", -1), ("high", -1), ("low", -1), ("close", -1),
              ("volume", -1), ("openinterest", -1))
    datafields = ["datetime", "open", "high", "low", "close", "volume", "openinterest"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # backtrader reads the frame's column names when the feed is made: anything without them (another feed given
        # as dataname) is an AttributeError there and then
        list(self.p.dataname.columns.values)

    def _ql_load(self):
        df = self.p.dataname
        return _frame_arrays(self, df, self.p.datetime, self.p.nocase)


class PandasDirectData(DataBase):
    params = (("datetime", 0), ("open", 1), ("high", 2), ("low", 3), ("close", 4), ("volume", 5),
              ("openinterest", 6))
    datafields = ["datetime", "open", "high", "low", "close", "volume", "openinterest"]

    def _ql_load(self):
        df = self.p.dataname.reset_index()
        return _frame_arrays(self, df, self.p.datetime, False)


class GenericCSVData(CSVDataBase):
    params = (("nullvalue", float("nan")), ("dtformat", "%Y-%m-%d %H:%M:%S"), ("tmformat", "%H:%M:%S"),
              ("datetime", 0), ("time", -1), ("open", 1), ("high", 2), ("low", 3), ("close", 4), ("volume", 5),
              ("openinterest", 6))

    def _ql_load(self):
        import pandas as pd
        df = pd.read_csv(self.p.dataname, sep=self.p.separator, header=0 if self.p.headers else None, dtype=str)
        cols = list(df.columns)
        dt_raw = df[cols[self.p.datetime]] if isinstance(self.p.datetime, int) else df[self.p.datetime]
        if isinstance(self.p.time, int) and self.p.time >= 0:
            dt_raw = dt_raw + " " + df[cols[self.p.time]]
            fmt = f"{self.p.dtformat} {self.p.tmformat}" if isinstance(self.p.dtformat, str) else None
        else:
            fmt = self.p.dtformat if isinstance(self.p.dtformat, str) else None
        if callable(self.p.dtformat):
            dts = [self.p.dtformat(x) for x in dt_raw]
        elif isinstance(self.p.dtformat, int):
            unit = "s" if self.p.dtformat == 1 else "ms"
            dts = pd.to_datetime(pd.to_numeric(dt_raw), unit=unit)
        else:
            dts = pd.to_datetime(dt_raw, format=fmt, errors="coerce")
        out = {"datetime": dates_to_num(dts)}
        for name in self._ql_lines:
            if name == "datetime":
                continue
            spec = getattr(self.p, name, -1) if name in self.p._getkeys() else -1
            if isinstance(spec, int) and 0 <= spec < len(cols):
                out[name] = pd.to_numeric(df[cols[spec]], errors="coerce").to_numpy(dtype=float)
            else:
                out[name] = np.full(len(df), np.nan)
        return out


class BacktraderCSVData(GenericCSVData):
    params = (("dtformat", "%Y-%m-%d"),)


class MT4CSVData(GenericCSVData):
    params = (("dtformat", "%Y.%m.%d"), ("tmformat", "%H:%M"), ("datetime", 0), ("time", 1), ("open", 2),
              ("high", 3), ("low", 4), ("close", 5), ("volume", 6), ("openinterest", -1))


class SierraChartCSVData(GenericCSVData):
    params = (("dtformat", "%Y/%m/%d"),)


class YahooFinanceCSVData(GenericCSVData):
    lines = ("adjclose",)
    params = (("reverse", False), ("adjclose", True), ("adjvolume", True), ("round", True), ("decimals", 2),
              ("roundvolume", False), ("swapcloses", False), ("dtformat", "%Y-%m-%d"), ("open", 1), ("high", 2),
              ("low", 3), ("close", 4), ("volume", 6), ("openinterest", -1))


class YahooFinanceData(YahooFinanceCSVData):
    params = (("proxies", {}), ("period", "d"), ("urlhist", ""), ("urldown", ""), ("retries", 3))


class YahooLegacyCSV(YahooFinanceCSVData):
    params = (("version", ""),)


class VChartCSVData(GenericCSVData):
    pass


class VChartData(DataBase):
    pass


class VChartFile(DataBase):
    pass


class Quandl(DataBase):
    params = (("headers", True), ("separator", ","), ("reverse", True), ("adjclose", True), ("round", False),
              ("decimals", 2), ("baseurl", ""), ("proxies", {}), ("buffered", True), ("apikey", None),
              ("dataset", "WIKI"))


class QuandlCSV(GenericCSVData):
    params = (("reverse", False), ("adjclose", True), ("round", False), ("decimals", 2))


class InfluxDB(DataBase):
    # as in backtrader: making one imports the influxdb client package (a ModuleNotFoundError without it)
    frompackages = (("influxdb", [("InfluxDBClient", "idbclient")]), ("influxdb.exceptions", "InfluxDBClientError"))
    params = (("host", "127.0.0.1"), ("port", "8086"), ("username", None), ("password", None), ("database", None),
              ("startdate", None), ("high", "high_p"), ("low", "low_p"), ("open", "open_p"), ("close", "close_p"),
              ("volume", "volume"), ("ointerest", "oi"))


class RollOver(DataBase):
    params = (("checkdate", None), ("checkcondition", None))

    def __init__(self, *args, **kwargs):
        super().__init__()
        self._rolls = args

    def _ql_load(self):
        first = self._rolls[0]
        first._ql_start()
        return {n: first.lines.__getattr__(n).arr for n in FIELDS}


class Chainer(DataBase):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self._args = args

    def _ql_load(self):
        parts = []
        for d in self._args:
            d._ql_start()
            parts.append({n: d.lines.__getattr__(n).arr for n in FIELDS})
        out = {n: np.concatenate([p[n] for p in parts]) if parts else np.array([]) for n in FIELDS}
        order = np.argsort(out["datetime"], kind="stable")
        return {n: v[order] for n, v in out.items()}


class VCData(DataBase):
    params = (("historical", False), ("millisecond", True), ("tradename", None), ("usetimezones", True))


# IBData and OandaData are missing, as in backtrader without ibpy and oandapy


def _bt_epoch():
    return _dt.datetime(1, 1, 1)


# feed classes (FeedBase: getdata(dataname) makes a data of DataCls), as backtrader names them
from ..feed import CSVFeedBase as _CSVFeedBase  # noqa: E402


class GenericCSV(_CSVFeedBase):
    DataCls = GenericCSVData


class BacktraderCSV(_CSVFeedBase):
    DataCls = BacktraderCSVData


class VChartCSV(_CSVFeedBase):
    DataCls = VChartCSVData


class YahooFinanceCSV(_CSVFeedBase):
    DataCls = YahooFinanceCSVData


class YahooFinance(_CSVFeedBase):
    DataCls = YahooFinanceData


class VChartFeed(_CSVFeedBase):
    DataCls = VChartFile
