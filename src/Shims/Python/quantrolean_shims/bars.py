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
`BTCUSD`), and the names a market has at the usual price sources map to it (`EURUSD=X`, `^GSPC`, `CL=F`, `SLV`)
[MARKET-NAMES]; a name whose market has no bars here falls back to the run's main symbol. Both the fund of an index or a
metal (another price level) and a fallback are reported as substituted.

[OTHER-FUTURE] With `BarSource.other_future` set (a runner's --other-future, epoch seconds) every bar that ends after that
moment has another price: mirrored at the open of the first of them, log returns with the sign turned, high and low
changing places. What may be known at the moment stays as it is - the bars that ended and the open of the running one, in
every timeframe. A rule that knows only the past does there what it did before."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

BASE_TF_S = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400}
UNIT_S = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
QUOTES = ("USDT", "BUSD", "USDC", "TUSD", "FDUSD", "USD", "EUR", "BTC", "ETH", "BNB")
# [MARKET-NAMES] the names of a corpus market at Yahoo, at a futures exchange, as an exchange-traded fund
MARKET_NAMES = {
    "US500": "^GSPC GSPC SPX ^SPX SP500 ES ES=F MES MES=F SPY VOO IVV", "NAS100": "^NDX NDX ^IXIC IXIC US100 USTEC NQ NQ=F MNQ MNQ=F QQQ",
    "US30": "^DJI DJI DJIA YM YM=F MYM=F DIA", "US2000": "^RUT RUT RTY RTY=F M2K=F IWM", "GER40": "^GDAXI GDAXI DAX DE40 DAX40",
    "UK100": "^FTSE FTSE", "JPN225": "^N225 N225 NIKKEI", "AUS200": "^AXJO AXJO",
    "XAUUSD": "GC GC=F MGC=F GOLD GLD IAU", "XAGUSD": "SI SI=F SILVER SLV", "SPOTCRUDE": "CL CL=F MCL=F WTI USOIL USO XTIUSD",
    "SPOTBRENT": "BZ=F BRENT UKOIL XBRUSD", "NATGAS": "NG NG=F XNGUSD UNG", "META": "FB"}
# [FORMER-NAMES] a share under the ticker it had before: asked of a price source, not looked for in the name of a file
FORMER_NAMES = dict(x.split("=") for x in ("AAXN=AXON BLL=BALL PCLN=BKNG BHGE=BKR CBG=CBRE ABC=COR FLT=CPAY DWDP=DD HCP=DOC PEAK=DOC RE=EG ANTM=ELV FI=FISV SYMC=GEN "
                                           "NLOK=GEN TMK=GL ARNC=HWM GDI=IR JEC=J HRS=LHX CBS=PARA VIAC=PARA UTX=RTX PKI=RVTY BBT=TFC HCN=WELL WLTW=WTW SQ=XYZ").split())
COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "LTCUSD", "DOGEUSD", "DOTUSD", "AVAXUSD", "BCHUSD", "BNBUSD", "ADAUSD", "LINKUSD")
OTHER_NAMES = {name: sym for sym, names in MARKET_NAMES.items() for name in names.split()}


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


def market_name(name: str, available) -> str | None:
    """[MARKET-NAMES] the market with bars here that a price source's name means: EURUSD=X, JPY=X (US dollar against it),
    ^GSPC, CL=F, SLV"""
    up = name.strip().upper()
    if up.endswith("=X"):
        up = up[:-2] if len(up) > 5 else "USD" + up[:-2]
    sym = OTHER_NAMES.get(up) or (up if up in available else FORMER_NAMES.get(up, up))
    return sym if sym in available else None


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
    other_future = None   # [OTHER-FUTURE]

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
        known = market_name(pair, self.available)
        if known is not None:       # [MARKET-NAMES] another price level than the name's (SPY is a tenth of the index)
            if not pair.upper().endswith("=X"):
                self.substituted[pair] = known
            return known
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
            o, h, lo, c = z["o"], z["h"], z["l"], z["c"]
            if self.other_future is not None:
                i = int(np.searchsorted(t + BASE_TF_S[tf], self.other_future, side="right"))
                if i < len(t):
                    k = float(o[i]) ** 2
                    o, h, lo, c = (np.concatenate((a[:i], k / b[i:])) for a, b in ((o, o), (h, lo), (lo, h), (c, c)))
            self._cache[key] = pd.DataFrame({"date": pd.to_datetime(t[m], unit="s", utc=True), "open": o[m],
                                             "high": h[m], "low": lo[m], "close": c[m],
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
