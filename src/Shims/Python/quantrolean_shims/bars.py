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
"""Bars for the shim engines.

A bar folder holds `<SYMBOL>_<tf>.csv` (time = candle open in UTC epoch seconds, open, high, low, close, volume) with a
`.json` sidecar, for base timeframes 1m 5m 15m 30m 1h 4h 1d; `prepare()` writes a `.npz` copy of each for fast loading
(workers only read). Other timeframes are resampled from the largest base timeframe that divides them (candle open
time label, left-closed). Pairs map to symbols by their base currency (`BTC/USDT`, `BTC/USDT:USDT`, `BTCUSDT` ->
`BTCUSD`); a pair without bars falls back to the run's main symbol and is reported as substituted."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

BASE_TF_S = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400}
UNIT_S = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
QUOTES = ("USDT", "BUSD", "USDC", "TUSD", "FDUSD", "USD", "EUR", "BTC", "ETH", "BNB")


class TimeframeError(ValueError):
    """a timeframe that is not <number><unit> (s m h d w M), as the exchange would reject it: the caller's error"""
    ql_caller_error = True


def tf_seconds(tf: str) -> int:
    text = str(tf).strip()
    count, unit = text[:-1], text[-1:]
    if unit not in UNIT_S and unit != "M" or not (count == "" or count.isdigit()):
        raise TimeframeError(f"timeframe {text!r} is not a valid timeframe (a number and one of s m h d w M)")
    if unit == "M":
        return 30 * 86400 * int(count or 1)
    return int(count or 1) * UNIT_S[unit]


def default_folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", ".")) / "Quantrosoft" / "BotCorpus" / "bars"


def prepare(folder: Path) -> list:
    """write <name>.npz next to every bar CSV that has none or an older one; returns the symbols with bars"""
    syms = set()
    for csv in sorted(folder.glob("*.csv")):
        npz = csv.with_suffix(".npz")
        syms.add(csv.stem.rsplit("_", 1)[0])
        if npz.exists() and npz.stat().st_mtime >= csv.stat().st_mtime:
            continue
        df = pd.read_csv(csv)
        tmp = npz.with_name(npz.stem + ".tmp.npz")
        np.savez(tmp, time=df["time"].to_numpy(np.int64), o=df["open"].to_numpy(float), h=df["high"].to_numpy(float),
                 l=df["low"].to_numpy(float), c=df["close"].to_numpy(float), v=df["volume"].to_numpy(float))
        os.replace(tmp, npz)
    return sorted(syms)


class BarSource:
    def __init__(self, folder: Path, main_symbol: str, start_ts: int | None = None, end_ts: int | None = None):
        self.folder = Path(folder)
        self.main = main_symbol
        self.start_ts, self.end_ts = start_ts, end_ts
        self.substituted: dict = {}
        self._cache: dict = {}
        self.available = {p.stem.rsplit("_", 1)[0] for p in self.folder.glob("*.npz")}

    def symbol_of(self, pair: str) -> str:
        if pair.upper() in self.available:  # a corpus symbol itself (US500, NAS100, EURUSD ...)
            return pair.upper()
        p = pair.split(":")[0].upper().replace("-", "/").replace("_", "/")
        base = p.split("/")[0] if "/" in p else next((p[:-len(q)] for q in QUOTES if p.endswith(q) and len(p) > len(q)), p)
        sym = base + "USD"
        if sym in self.available:
            return sym
        self.substituted[pair] = self.main
        return self.main

    def _base(self, sym: str, tf: str) -> pd.DataFrame:
        key = (sym, tf)
        if key not in self._cache:
            z = np.load(self.folder / f"{sym}_{tf}.npz")
            t = z["time"]
            m = np.ones(len(t), bool)
            if self.start_ts is not None:
                m &= t >= self.start_ts
            if self.end_ts is not None:
                m &= t < self.end_ts
            self._cache[key] = pd.DataFrame({"date": pd.to_datetime(t[m], unit="s", utc=True), "open": z["o"][m],
                                             "high": z["h"][m], "low": z["l"][m], "close": z["c"][m],
                                             "volume": z["v"][m]})
        return self._cache[key]

    def frame(self, pair: str, tf: str) -> pd.DataFrame:
        """the candles of `pair` in timeframe `tf` (a copy)"""
        sym = self.symbol_of(pair)
        if tf in BASE_TF_S:
            return self._base(sym, tf).copy()
        s = tf_seconds(tf)
        src = max((b for b, bs in BASE_TF_S.items() if s % bs == 0 and bs < s), key=lambda b: BASE_TF_S[b], default=None)
        if src is None:
            raise ValueError(f"timeframe {tf} cannot be built from the base timeframes {list(BASE_TF_S)}")
        df = self._base(sym, src)
        rule = f"{s // 86400}D" if s % 86400 == 0 and s < 604800 else (
            f"{s // 604800}W-MON" if s % 604800 == 0 else f"{s // 60}min")
        if tf.endswith("M"):
            rule = "MS"
        g = df.set_index("date").resample(rule, label="left", closed="left",
                                          origin="epoch" if "W" not in rule and rule != "MS" else "start_day")
        out = g.agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
        return out.reset_index()

    def describe(self, sym: str) -> dict:
        p = self.folder / f"{sym}_1h.csv.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
