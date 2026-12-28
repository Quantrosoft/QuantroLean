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
"""The package stockstats after its public description: a table of prices that computes a column when it is first asked for by its name -
`close_20_sma`, `rsi_6`, `macdh`, `boll_ub`, `close_10_sma_xu_close_50_sma`. A name it does not know raises KeyError.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

WINDOWS = {"rsi": 14, "stochrsi": 14, "atr": 14, "cci": 14, "wr": 14, "kdjk": 9, "kdjd": 9, "kdjj": 9, "rsv": 9, "boll": 20, "boll_ub": 20, "boll_lb": 20, "pdi": 14, "mdi": 14, "ndi": 14,
           "supertrend": 14, "supertrend_ub": 14, "supertrend_lb": 14, "vr": 26, "mfi": 14, "vwma": 14, "tema": 5, "trix": 12, "wma": 10, "hma": 16, "cmo": 14, "aroon": 25, "chop": 14,
           "ker": 10, "pgo": 14, "eribull": 13, "eribear": 13, "psl": 12, "macd": (12, 26, 9), "ppo": (12, 26, 9), "pvo": (12, 26, 9), "ao": (5, 34), "dma": (10, 50), "ichimoku": (9, 26, 52)}
COMPARE = {"le": "__le__", "ge": "__ge__", "lt": "__lt__", "gt": "__gt__", "eq": "__eq__", "ne": "__ne__"}


def set_dft_window(name, windows):
    old, WINDOWS[name] = WINDOWS.get(name), windows
    return old


def ema(x, n):
    return x.ewm(span=n, min_periods=0, adjust=True).mean()


def smma(x, n):
    return x.ewm(alpha=1.0 / n, min_periods=0, adjust=True).mean()


def rolling(x, n):
    return x.rolling(int(n), min_periods=1)


def wma(x, n):
    n = int(n)
    return sum(x.shift(k) * (n - k) for k in range(n)) / (n * (n + 1) / 2)


def loop(rsv, start=50.0):
    """KDJ's smoothing: two thirds of the last value, one of the new"""
    out, last = np.empty(len(rsv)), start
    for i, v in enumerate(np.nan_to_num(np.asarray(rsv, float))):
        out[i] = last = last * 2.0 / 3.0 + v / 3.0
    return out


class StockDataFrame(pd.DataFrame):
    BOLL_STD_TIMES, SUPERTREND_MUL, DX_SMMA, ADX_EMA, ADXR_EMA = 2, 3, 14, 6, 6

    @property
    def _constructor(self):
        return StockDataFrame

    @staticmethod
    def retype(value, index_column=None):
        if isinstance(value, StockDataFrame):
            return value
        value = value.rename(columns=lambda c: c.lower() if isinstance(c, str) else c)
        index = index_column or "date"
        if index in value.columns:
            value = value.set_index(index)
        return StockDataFrame(value)

    def init_all(self):
        for name in ("change", "rsi", "stochrsi", "macd", "kdjk", "boll", "cci", "atr", "wr", "dma", "adx", "adxr", "trix", "tema", "vr", "mfi", "vwma", "supertrend"):
            self.get(name)

    # ---- the names
    def __getitem__(self, key):
        for name in [key] if isinstance(key, str) else key if isinstance(key, list) else []:
            if isinstance(name, str) and name not in self.columns:
                self._make(name)
        return super().__getitem__(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def _col(self, name) -> pd.Series:
        return pd.Series(np.asarray(self[name], dtype=float), index=self.index)

    def _put(self, **columns):
        for name, x in columns.items():
            super().__setitem__(name, np.asarray(x))

    def _make(self, name) -> None:
        lower = name.lower()
        cross = re.fullmatch(r"(.+?)_(xu|xd|x)_(.+)", lower)
        if cross:
            a, b = self._col(cross[1]), self._col(cross[3])
            above = a > b
            before = above.shift(1, fill_value=bool(len(above) and above.iloc[0]))
            return self._put(**{name: {"xu": above & ~before, "xd": ~above & before, "x": above != before}[cross[2]]})
        test = re.fullmatch(r"(.+?)_(le|ge|lt|gt|eq|ne)_(?:num_)?(.+)", lower)
        if test:
            b = float(test[3]) if re.fullmatch(r"-?[\d.]+", test[3]) else self._col(test[3])
            return self._put(**{name: getattr(self._col(test[1]), COMPARE[test[2]])(b)})
        whole = re.fullmatch(r"([a-z][a-z-]*(?:_(?:ub|lb))?)(?:_([\d,.]+))?", lower)
        if whole and hasattr(self, "_do_" + re.sub(r"_(ub|lb)$", "", whole[1])):
            family = whole[1]
            given = whole[2]
            windows = tuple(int(float(x)) for x in given.split(",")) if given else WINDOWS.get(family, ())
            windows = windows if isinstance(windows, tuple) else (windows,)
            got = getattr(self, "_do_" + re.sub(r"_(ub|lb)$", "", family))(*windows)
            for part, x in got.items():
                self._put(**{part + ("_" + given if given else ""): x})
            if name not in self.columns:
                self._put(**{name: got[family]})
            return None
        part = re.fullmatch(r"(.+)_(-?[\d,.~]+)_([a-z]+)", lower)
        if part and hasattr(self, "_on_" + part[3]):
            return self._put(**{name: getattr(self, "_on_" + part[3])(self._col(part[1]), part[2])})
        raise KeyError(name)

    # ---- <column>_<window>_<kind>
    def _on_sma(self, x, n): return rolling(x, n).mean()
    def _on_ema(self, x, n): return ema(x, int(n))
    def _on_smma(self, x, n): return smma(x, int(n))
    def _on_wma(self, x, n): return wma(x, n)
    def _on_hma(self, x, n): return wma(2 * wma(x, max(int(n) // 2, 1)) - wma(x, n), max(int(int(n) ** 0.5), 1))
    def _on_mstd(self, x, n): return rolling(x, n).std()
    def _on_mvar(self, x, n): return rolling(x, n).var()
    def _on_max(self, x, n): return rolling(x, n).max()
    def _on_min(self, x, n): return rolling(x, n).min()
    def _on_mad(self, x, n): return (x - rolling(x, n).mean()).abs().rolling(int(n), min_periods=1).mean()
    def _on_z(self, x, n): return (x - rolling(x, n).mean()) / rolling(x, n).std()
    def _on_s(self, x, n): return x.shift(-int(n))
    def _on_c(self, x, n): return rolling((x != 0).astype(float), n).sum()
    def _on_d(self, x, n): return x - x.shift(-int(n))
    def _on_delta(self, x, n): return x - x.shift(-int(n))
    def _on_r(self, x, n): return (x / x.shift(-int(n)) - 1.0) * 100.0
    def _on_roc(self, x, n): return (x / x.shift(int(n)) - 1.0) * 100.0

    def _on_tema(self, x, n):
        one = ema(x, int(n))
        two = ema(one, int(n))
        return 3 * one - 3 * two + ema(two, int(n))

    def _on_trix(self, x, n):
        three = ema(ema(ema(x, int(n)), int(n)), int(n))
        return three.pct_change() * 100.0

    # ---- <indicator>[_<window>]
    def _do_middle(self): return {"middle": (self._col("high") + self._col("low") + self._col("close")) / 3.0}
    def _do_typical(self): return {"typical": (self._col("high") + self._col("low") + self._col("close")) / 3.0}
    def _do_change(self): return {"change": self._col("close").pct_change() * 100.0}
    def _do_tema(self, n): return {"tema": self._on_tema(self._col("close"), n)}
    def _do_trix(self, n): return {"trix": self._on_trix(self._col("close"), n)}
    def _do_wma(self, n): return {"wma": wma(self._col("close"), n)}
    def _do_hma(self, n): return {"hma": self._on_hma(self._col("close"), n)}
    def _do_dma(self, a, b): return {"dma": rolling(self._col("close"), a).mean() - rolling(self._col("close"), b).mean()}

    def _do_tr(self):
        c = self._col("close").shift(1)
        h, low = self._col("high"), self._col("low")
        return {"tr": pd.concat([h - low, (h - c).abs(), (low - c).abs()], axis=1).max(axis=1)}

    def _do_atr(self, n): return {"atr": smma(self._do_tr()["tr"], n)}

    def _do_rsi(self, n):
        d = self._col("close").diff()
        up, down = smma(d.clip(lower=0).fillna(0.0), n), smma((-d).clip(lower=0).fillna(0.0), n)
        with np.errstate(divide="ignore", invalid="ignore"):
            return {"rsi": 100.0 - 100.0 / (1.0 + up / down)}

    def _do_stochrsi(self, n):
        r = self._do_rsi(n)["rsi"]
        low = rolling(r, n).min()
        return {"stochrsi": (r - low) / (rolling(r, n).max() - low) * 100.0}

    def _lines(self, name, x, a, b, c, percent):
        slow = ema(x, b)
        line = ema(x, a) - slow
        line = line / slow * 100.0 if percent else line
        signal = ema(line, c)
        return {name: line, name + "s": signal, name + "h": line - signal}

    def _do_macd(self, a=12, b=26, c=9): return self._lines("macd", self._col("close"), a, b, c, False)
    def _do_ppo(self, a=12, b=26, c=9): return self._lines("ppo", self._col("close"), a, b, c, True)
    def _do_pvo(self, a=12, b=26, c=9): return self._lines("pvo", self._col("volume"), a, b, c, True)
    _do_macds = _do_macdh = _do_macd
    _do_ppos = _do_ppoh = _do_ppo
    _do_pvos = _do_pvoh = _do_pvo

    def _do_boll(self, n):
        x = self._col("close")
        mid, wide = rolling(x, n).mean(), rolling(x, n).std() * self.BOLL_STD_TIMES
        return {"boll": mid, "boll_ub": mid + wide, "boll_lb": mid - wide}

    def _do_rsv(self, n):
        low, high = rolling(self._col("low"), n).min(), rolling(self._col("high"), n).max()
        return {"rsv": ((self._col("close") - low) / (high - low) * 100.0).fillna(0.0)}

    def _do_kdjk(self, n):
        k = loop(self._do_rsv(n)["rsv"])
        d = loop(k)
        return {"kdjk": k, "kdjd": d, "kdjj": 3 * k - 2 * d}
    _do_kdjd = _do_kdjj = _do_kdjk

    def _do_cci(self, n):
        x = self._do_middle()["middle"]
        mean = rolling(x, n).mean()
        away = rolling(x, n).apply(lambda w: np.abs(w - w.mean()).mean(), raw=True)
        return {"cci": (x - mean) / (0.015 * away)}

    def _do_wr(self, n):
        low, high = rolling(self._col("low"), n).min(), rolling(self._col("high"), n).max()
        return {"wr": (high - self._col("close")) / (high - low) * -100.0}

    def _do_pdi(self, n=14):
        up, down = self._col("high").diff(), -self._col("low").diff()
        atr = smma(self._do_tr()["tr"], n)
        p = smma(up.where((up > down) & (up > 0), 0.0), n) / atr * 100.0
        m = smma(down.where((down > up) & (down > 0), 0.0), n) / atr * 100.0
        dx = ((p - m).abs() / (p + m) * 100.0).fillna(0.0)
        adx = ema(dx, self.ADX_EMA)
        return {"pdi": p, "mdi": m, "ndi": m, "dx": dx, "adx": adx, "adxr": ema(adx, self.ADXR_EMA)}
    _do_mdi = _do_ndi = _do_dx = _do_adx = _do_adxr = _do_pdi

    def _do_vwma(self, n):
        v = self._col("volume")
        return {"vwma": rolling(self._do_middle()["middle"] * v, n).sum() / rolling(v, n).sum()}

    def _do_mfi(self, n):
        x = self._do_middle()["middle"]
        flow, d = x * self._col("volume"), x.diff()
        up, down = rolling(flow.where(d > 0, 0.0), n).sum(), rolling(flow.where(d < 0, 0.0), n).sum()
        return {"mfi": (100.0 - 100.0 / (1.0 + up / down)).fillna(50.0)}

    def _do_vr(self, n):
        v, d = self._col("volume"), self._col("close").diff()
        up, down, same = (rolling(v.where(w, 0.0), n).sum() for w in (d > 0, d < 0, d == 0))
        return {"vr": (up + same / 2) / (down + same / 2) * 100.0}

    def _do_obv(self):
        return {"obv": (np.sign(self._col("close").diff()).fillna(0.0) * self._col("volume")).cumsum()}

    def _do_cmo(self, n):
        d = self._col("close").diff()
        up, down = rolling(d.clip(lower=0), n).sum(), rolling((-d).clip(lower=0), n).sum()
        return {"cmo": (up - down) / (up + down) * 100.0}

    def _do_ao(self, a, b):
        x = (self._col("high") + self._col("low")) / 2.0
        return {"ao": rolling(x, a).mean() - rolling(x, b).mean()}

    def _do_aroon(self, n):
        up = rolling(self._col("high"), n).apply(lambda w: (len(w) - 1 - np.argmax(w[::-1])) / max(n - 1, 1), raw=True)
        down = rolling(self._col("low"), n).apply(lambda w: (len(w) - 1 - np.argmin(w[::-1])) / max(n - 1, 1), raw=True)
        return {"aroon": (up - down) * 100.0}

    def _do_ichimoku(self, a, b, c):
        mid = lambda n: (rolling(self._col("high"), n).max() + rolling(self._col("low"), n).min()) / 2.0        # noqa: E731
        return {"ichimoku": ((mid(a) + mid(b)) / 2.0 - mid(c)).shift(b)}

    def _do_ker(self, n):
        x = self._col("close")
        return {"ker": (x - x.shift(n)).abs() / rolling(x.diff().abs(), n).sum()}

    def _do_chop(self, n):
        wide = rolling(self._col("high"), n).max() - rolling(self._col("low"), n).min()
        return {"chop": 100.0 * np.log10(rolling(self._do_tr()["tr"], n).sum() / wide) / np.log10(n)}

    def _do_pgo(self, n):
        x = self._col("close")
        return {"pgo": (x - rolling(x, n).mean()) / ema(self._do_tr()["tr"], n)}

    def _do_psl(self, n): return {"psl": rolling((self._col("close").diff() > 0).astype(float), n).mean() * 100.0}

    def _do_eribull(self, n):
        mid = ema(self._col("close"), n)
        return {"eribull": self._col("high") - mid, "eribear": self._col("low") - mid}
    _do_eribear = _do_eribull

    def _do_supertrend(self, n):
        h, low, c = (self._col(x).to_numpy() for x in ("high", "low", "close"))
        wide = self.SUPERTREND_MUL * smma(self._do_tr()["tr"], n).to_numpy()
        top, bottom = (h + low) / 2.0 + wide, (h + low) / 2.0 - wide
        ub, lb, line = top.copy(), bottom.copy(), np.empty(len(c))
        for i in range(len(c)):
            if i:
                ub[i] = top[i] if top[i] < ub[i - 1] or c[i - 1] > ub[i - 1] else ub[i - 1]
                lb[i] = bottom[i] if bottom[i] > lb[i - 1] or c[i - 1] < lb[i - 1] else lb[i - 1]
                falls = line[i - 1] == ub[i - 1]
                line[i] = (lb[i] if c[i] > ub[i] else ub[i]) if falls else (ub[i] if c[i] < lb[i] else lb[i])
            else:
                line[0] = ub[0]
        return {"supertrend": line, "supertrend_ub": ub, "supertrend_lb": lb}


def wrap(df, index_column=None) -> StockDataFrame:
    return StockDataFrame.retype(df, index_column)


def unwrap(sdf) -> pd.DataFrame:
    return pd.DataFrame(sdf)
