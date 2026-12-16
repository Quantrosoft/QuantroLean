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
"""Stand-ins for the data packages scripts download prices with - yfinance (download, Ticker.history) and ccxt
exchanges (fetch_ohlcv) - answered with corpus bars (quantrolean_shims/bars.py), the last --max-bars bars of
the time frame the file names. The runners put them into sys.modules before the strategy file runs, so a
script gets the same prices on every engine and never reaches the network (yfinance fetches through a native
library the sandbox cannot see)."""

from __future__ import annotations

import importlib.machinery
import re
import types

import pandas as pd

from quantrolean_shims.bars import BarSource


TF_WORDS = ((r"""(?:interval|timeframe|tf|freq|period|granularity)\s*[=:]\s*['"](\d+)\s*(m|min|h|d|wk|w)['"]""", None),
            (r"""['"](1|5|15|30)m['"]""", "m"), (r"""['"](1|4)h['"]""", "h"))


def timeframe_for(text: str) -> str:
    """the corpus time frame closest to an interval the file names (yfinance / ccxt style), else daily"""
    low = text.lower()
    for rx, unit in TF_WORDS:
        m = re.search(rx, low)
        if not m:
            continue
        n, u = int(m.group(1)), unit or m.group(2)
        if u in ("m", "min"):
            return "1m" if n < 5 else "5m" if n < 15 else "15m" if n < 30 else "30m" if n < 60 else "1h"
        if u == "h":
            return "1h" if n < 4 else "4h"
        if u in ("wk", "w"):
            return "1w"
        return "1d"
    return "1d"


class Prices:
    """the corpus bars the stand-ins hand out: one OHLCV frame per requested ticker (columns Open High Low Close
    Volume, a UTC DatetimeIndex), the last --max-bars bars of the file's time frame"""

    def __init__(self, bars: BarSource, tf: str, max_bars: int):
        self.bars, self.tf, self.max_bars = bars, tf, max_bars
        self.used: dict = {}

    def frame(self, ticker) -> pd.DataFrame:
        sym = self.bars.symbol_of(str(ticker))
        df = self.bars.frame(sym, self.tf).tail(self.max_bars)
        self.used[str(ticker)] = sym
        return pd.DataFrame({"Open": df["open"].values, "High": df["high"].values, "Low": df["low"].values,
                             "Close": df["close"].values, "Volume": df["volume"].values.astype(float)},
                            index=pd.DatetimeIndex(pd.to_datetime(df["date"]).values, name="Date").tz_localize("UTC"))


def ticker_list(symbols) -> list:
    if isinstance(symbols, str):
        return [s for s in re.split(r"[\s,]+", symbols) if s] or [symbols]
    return [str(s) for s in symbols]


def yfinance_module(prices: Prices) -> types.ModuleType:
    """yfinance as far as scripts fetch prices with it"""
    m = types.ModuleType("yfinance")
    m.__spec__ = importlib.machinery.ModuleSpec("yfinance", None)  # find_spec("yfinance") must find it

    def download(tickers=None, start=None, end=None, interval="1d", period=None, *args, **kwargs):
        names = ticker_list(tickers or "SPY")
        frames = {t: prices.frame(t).tz_localize(None).assign(**{"Adj Close": lambda d: d["Close"]})
                  [["Open", "High", "Low", "Close", "Adj Close", "Volume"]] for t in names}
        if len(names) == 1 and not kwargs.get("multi_level_index", False):
            return frames[names[0]]
        out = pd.concat(frames, axis=1)  # (ticker, field)
        if kwargs.get("group_by", "column") != "ticker":
            out = out.swaplevel(0, 1, axis=1).sort_index(axis=1, level=0, sort_remaining=False)
        return out

    class Ticker:
        def __init__(self, ticker, *args, **kwargs):
            self.ticker = ticker
            self.info = {"symbol": ticker}

        def history(self, *args, **kwargs):
            df = prices.frame(self.ticker).tz_convert("America/New_York")
            df["Dividends"] = 0.0
            df["Stock Splits"] = 0.0
            return df

    m.download, m.Ticker = download, Ticker
    m.Tickers = lambda names, *a, **k: types.SimpleNamespace(tickers={t: Ticker(t) for t in ticker_list(names)})
    return m


def ccxt_module(prices: Prices) -> types.ModuleType:
    """ccxt exchanges as far as scripts fetch candles with them"""
    m = types.ModuleType("ccxt")
    m.__spec__ = importlib.machinery.ModuleSpec("ccxt", None)  # find_spec("ccxt") must find it

    class Exchange:
        def __init__(self, config=None, *args, **kwargs):
            self.markets, self.symbols, self.timeframes = {}, [], {"1m": "1m", "1h": "1h", "1d": "1d"}
            self.rateLimit = 0

        def load_markets(self, *args, **kwargs):
            return self.markets

        def fetch_ohlcv(self, symbol, timeframe="1m", since=None, limit=None, params=None):
            df = prices.frame(symbol)
            ms = (df.index.asi8 // 1_000_000).tolist()
            rows = [[t, o, h, low, c, v] for t, o, h, low, c, v in
                    zip(ms, df.Open, df.High, df.Low, df.Close, df.Volume)]
            if since is not None:
                rows = [r for r in rows if r[0] >= since]
            return rows[:limit] if limit else rows

        def parse8601(self, s):
            return int(pd.Timestamp(s).tz_localize(None).value // 1_000_000) if s else None

        def milliseconds(self):
            return int(prices.frame("BTC/USDT").index[-1].value // 1_000_000)

        def fetch_ticker(self, symbol, *args, **kwargs):
            df = prices.frame(symbol)
            return {"symbol": symbol, "last": float(df.Close.iloc[-1]), "close": float(df.Close.iloc[-1])}

    def __getattr__(name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exchange,), {})

    m.Exchange, m.__getattr__ = Exchange, __getattr__
    m.exchanges = ["binance", "bybit", "kraken", "coinbase", "okx"]
    return m
