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
library the sandbox cannot see).
[ASKED-FRAME] A call that names its own time frame (interval="1h", timeframe="15m") gets bars of that one; the one the
runner reads off the file's text serves the calls that name none.
[ASKED-RANGE] A call that asks for more history than --max-bars bars (since, start, period="2y", "1 year ago") gets it as
far as the corpus reaches, at most ASKED_BARS bars; a call that asks for less gets the --max-bars bars all the same -
except where a page of candles is asked for (ccxt: since with limit), because a script pages until a short page."""

from __future__ import annotations

import bisect
import importlib.machinery
import re
import sys
import types

import pandas as pd

from quantrolean_shims import quiet
from quantrolean_shims.bars import COINS, BarSource, tf_seconds


TF_WORDS = ((r"""(?:interval|timeframe|tf|freq|period|granularity)\s*[=:]\s*['"](\d+)\s*(m|min|h|d|wk|w)['"]""", None),
            (r"""['"](1|5|15|30)m['"]""", "m"), (r"""['"](1|4)h['"]""", "h"))


def timeframe_for(text: str, unnamed: str = "1d") -> str:
    """the corpus time frame closest to an interval the file names (yfinance / ccxt style), else `unnamed`"""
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
    return unnamed


ASKED_BARS = 50000      # [ASKED-RANGE]
UNIT_NAMES = {"min": "m", "minute": "m", "minutes": "m", "hour": "h", "hours": "h", "day": "d", "days": "d", "wk": "w",
              "week": "w", "weeks": "w", "mo": "M", "month": "M", "months": "M", "y": "y", "year": "y", "years": "y"}
AGO = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks", "M": "months", "y": "years"}


def _unit(word: str) -> str:
    return "M" if word == "M" else UNIT_NAMES.get(word.lower(), word.lower())


def corpus_tf(interval, default: str) -> str:
    """[ASKED-FRAME] the bars' name of an interval as yfinance, ccxt and vectorbt write it ("60m", "1wk", "1mo", "4h",
    "1 hour"); `default` for none and for one that cannot be read"""
    m = re.fullmatch(r"\s*(\d+)\s*([A-Za-z]+)\s*", str(interval)) if interval is not None else None
    if not m:
        return default
    n, unit = int(m.group(1)), _unit(m.group(2))
    if unit == "m" and n and n % 60 == 0:
        n, unit = n // 60, "h"
    if unit == "h" and n and n % 24 == 0:
        n, unit = n // 24, "d"
    if unit == "M":
        n = 1               # the bars know calendar months only one by one
    try:
        return f"{n}{unit}" if n and tf_seconds(f"{n}{unit}") >= 60 else default
    except ValueError:
        return default


def asked_since(start, period, last: pd.Timestamp):
    """[ASKED-RANGE] the first moment a call asks for: a start (a date, a time stamp, epoch milliseconds, "6 months ago UTC") or
    a period back from the last bar ("60d", "2y", "ytd", "max"); None when it names none that can be read"""
    if start is not None and str(start).strip():
        m = re.fullmatch(r"\s*(\d+)\s*([A-Za-z]+)\s+ago(\s+\w+)?\s*", str(start))
        if m and _unit(m.group(2)) in AGO:
            return last - pd.DateOffset(**{AGO[_unit(m.group(2))]: int(m.group(1))})
        try:
            t = pd.Timestamp(start, unit="ms") if isinstance(start, (int, float)) else pd.Timestamp(start)
        except (ValueError, TypeError, OverflowError):
            return None
        return None if t is pd.NaT else t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    word = str(period or "").strip().lower()
    if word == "max":
        return pd.Timestamp(0, tz="UTC")
    if word == "ytd":
        return pd.Timestamp(last.year, 1, 1, tz="UTC")
    m = re.fullmatch(r"(\d+)\s*([a-z]+)", word)
    if m and _unit(m.group(2)) in AGO:
        return last - pd.DateOffset(**{AGO[_unit(m.group(2))]: int(m.group(1))})
    return None


class Prices:
    """the corpus bars the stand-ins hand out: one OHLCV frame per requested ticker (columns Open High Low Close
    Volume, a UTC DatetimeIndex), the last --max-bars bars of the file's time frame. share_prices: a ticker without
    bars of its own (a share, an ETF) gets the main symbol's prices divided by a power of ten into 50 - 500, for the
    engines that trade whole units (a position of a few index points' worth is otherwise refused for margin).
    handed: every set of bars given out, by which a worker knows a frame the script made from them
    (pricefiles.origin)"""

    def __init__(self, bars: BarSource, tf: str, max_bars: int, share_prices: bool = False):
        self.bars, self.tf, self.max_bars, self.share_prices = bars, tf, max_bars, share_prices
        self.used: dict = {}
        self.handed: list = []

    def window(self, symbol: str) -> tuple:
        """the first and the last stamp of the bars a ticker of this corpus symbol gets"""
        date = self.bars.frame(symbol, self.tf)["date"].tail(self.max_bars)
        return date.iloc[0], date.iloc[-1]

    def frame(self, ticker, interval=None, start=None, period=None) -> pd.DataFrame:
        """the bars of a ticker: of the interval a call names [ASKED-FRAME], back to where it asks for them [ASKED-RANGE]"""
        sym, tf = self.bars.symbol_of(str(ticker)), corpus_tf(interval, self.tf)
        try:
            df = self.bars.frame(sym, tf)
        except ValueError:      # bars that cannot be built from the corpus time frames
            tf = self.tf
            df = self.bars.frame(sym, tf)
        n = self.max_bars
        since = asked_since(start, period, df["date"].iloc[-1]) if len(df) > n else None
        if since is not None:
            n = max(n, min(int((df["date"] >= since).sum()), ASKED_BARS))
        df = df.tail(n)
        self.used[str(ticker)] = sym
        scale = 1.0
        while self.share_prices and str(ticker) in self.bars.substituted and float(df["close"].iloc[0]) / scale >= 500.0:
            scale *= 10.0
        self.handed.append({"symbol": sym, "tf": tf, "price_scale": scale,
                            "close": df["close"].to_numpy(float) / scale})
        return pd.DataFrame({"Open": df["open"].values / scale, "High": df["high"].values / scale,
                             "Low": df["low"].values / scale, "Close": df["close"].values / scale,
                             "Volume": df["volume"].values.astype(float)},
                            index=pd.DatetimeIndex(pd.to_datetime(df["date"]).values, name="Date").tz_localize("UTC"))


def ticker_list(symbols) -> list:
    if isinstance(symbols, str):
        return [s for s in re.split(r"[\s,]+", symbols) if s] or [symbols]
    return [str(s) for s in symbols]


def yfinance_module(prices: Prices, two_levels: bool = False) -> types.ModuleType:
    """yfinance as far as scripts fetch prices with it; two_levels (also of the module): columns (field, ticker) also for one ticker, as its later versions have them"""
    m = types.ModuleType("yfinance")
    m.two_levels = two_levels
    m.__spec__ = importlib.machinery.ModuleSpec("yfinance", None)  # find_spec("yfinance") must find it

    def download(tickers=None, start=None, end=None, interval="1d", period=None, *args, **kwargs):
        names = ticker_list(tickers or "SPY")
        frames = {t: prices.frame(t, interval, start, period).tz_localize(None).assign(**{"Adj Close": lambda d: d["Close"]})
                  [["Open", "High", "Low", "Close", "Adj Close", "Volume"]] for t in names}
        if len(names) == 1 and not kwargs.get("multi_level_index", m.two_levels):
            return frames[names[0]]
        out = pd.concat(frames, axis=1, names=["Ticker", "Price"])  # (ticker, field)
        if kwargs.get("group_by", "column") != "ticker":
            out = out.swaplevel(0, 1, axis=1).sort_index(axis=1, level=0, sort_remaining=False)
        return out

    class Ticker:
        def __init__(self, ticker, *args, **kwargs):
            self.ticker = ticker
            self.info = self.basic_info = self.fast_info = {"symbol": ticker}

        def history(self, period=None, interval="1d", start=None, end=None, *args, **kwargs):
            df = prices.frame(self.ticker, interval, start, period).tz_convert("America/New_York")
            df["Dividends"] = 0.0
            df["Stock Splits"] = 0.0
            return df

    m.download, m.Ticker = download, Ticker
    m.pdr_override = lambda: None
    m.set_tz_cache_location = m.enable_debug_mode = m.set_config = lambda *a, **k: None
    m.Tickers = lambda names, *a, **k: types.SimpleNamespace(tickers={t: Ticker(t) for t in ticker_list(names)})
    m.__path__ = []
    m.exceptions = sys.modules["yfinance.exceptions"] = quiet.module("yfinance.exceptions")     # its classes, to be named behind except
    return m


# ccxt's exceptions, name -> parent, as its manual lists them (docs.ccxt.com, "Error Handling")
CCXT_ERRORS = {
    "BaseError": Exception, "ExchangeError": "BaseError", "AuthenticationError": "ExchangeError",
    "PermissionDenied": "AuthenticationError", "AccountNotEnabled": "PermissionDenied",
    "AccountSuspended": "AuthenticationError", "ArgumentsRequired": "ExchangeError", "BadRequest": "ExchangeError",
    "BadSymbol": "BadRequest", "OperationRejected": "ExchangeError", "NoChange": "OperationRejected",
    "MarginModeAlreadySet": "NoChange", "MarketClosed": "OperationRejected", "BadResponse": "ExchangeError",
    "NullResponse": "BadResponse", "InsufficientFunds": "ExchangeError", "InvalidAddress": "ExchangeError",
    "AddressPending": "InvalidAddress", "InvalidOrder": "ExchangeError", "OrderNotFound": "InvalidOrder",
    "OrderNotCached": "InvalidOrder", "CancelPending": "InvalidOrder", "OrderImmediatelyFillable": "InvalidOrder",
    "OrderNotFillable": "InvalidOrder", "DuplicateOrderId": "InvalidOrder", "ContractUnavailable": "InvalidOrder",
    "NotSupported": "ExchangeError", "OperationFailed": "BaseError", "NetworkError": "OperationFailed",
    "DDoSProtection": "NetworkError", "RateLimitExceeded": "NetworkError", "ExchangeNotAvailable": "NetworkError",
    "OnMaintenance": "ExchangeNotAvailable", "InvalidNonce": "NetworkError", "RequestTimeout": "NetworkError",
}


def ccxt_module(prices: Prices) -> types.ModuleType:
    """ccxt exchanges as far as scripts fetch candles with them: every exchange has the corpus' crypto pairs. The modules
    ccxt.base.errors, ccxt.base.exchange, ccxt.async_support and ccxt.pro are registered with it (the exchanges of the
    last two answer with awaitables)"""
    m = types.ModuleType("ccxt")
    m.__spec__ = importlib.machinery.ModuleSpec("ccxt", None, is_package=True)  # find_spec("ccxt") must find it
    m.__path__ = []
    errors = {}
    for name, parent in CCXT_ERRORS.items():
        errors[name] = type(name, (errors.get(parent, parent),), {"__module__": "ccxt.base.errors"})
    pages = {}      # (symbol, time frame) -> (stamps, rows) of the first call: a script pages through them

    class Exchange:
        id = "exchange"

        def __init__(self, config=None, *args, **kwargs):
            config = config if isinstance(config, dict) else {}
            self.options = dict(config.get("options") or {})
            self.apiKey, self.secret = config.get("apiKey"), config.get("secret")
            self.name, self.rateLimit, self.enableRateLimit = self.id, 0, True
            self.has = {"fetchOHLCV": True, "fetchTicker": True, "fetchMarkets": True}
            self.timeframes = {t: t for t in ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d",
                                              "1w", "1M")}
            self.markets = {}
            for sym in sorted(prices.bars.available):
                if sym in COINS:
                    pair = sym[:-3] + "/USDT"
                    self.markets[pair] = {"id": sym[:-3] + "USDT", "symbol": pair, "base": sym[:-3], "quote": "USDT",
                                          "active": True, "type": "spot", "spot": True, "swap": False, "future": False,
                                          "precision": {"amount": 1e-05, "price": 0.01},
                                          "limits": {"amount": {"min": 1e-05, "max": None}, "cost": {"min": 5.0, "max": None}}}
            self.symbols = list(self.markets)

        def load_markets(self, *args, **kwargs):
            return self.markets

        def fetch_markets(self, *args, **kwargs):
            return list(self.markets.values())

        def market(self, symbol):
            return self.markets.get(symbol) or {"id": str(symbol).replace("/", ""), "symbol": symbol}

        def fetch_ohlcv(self, symbol, timeframe="1m", since=None, limit=None, params=None):
            key = str(symbol), corpus_tf(timeframe, prices.tf)
            if key not in pages or (since is not None and not pages[key][2]):
                df = prices.frame(symbol, timeframe, since)
                ms = [int(t.timestamp() * 1000) for t in df.index]
                rows = [[t, o, h, low, c, v] for t, o, h, low, c, v in
                        zip(ms, df.Open.tolist(), df.High.tolist(), df.Low.tolist(), df.Close.tolist(), df.Volume.tolist())]
                pages[key] = ms, rows, since is not None
            ms, rows, _ = pages[key]
            if since is None:
                return [list(r) for r in rows]
            first = bisect.bisect_left(ms, since)
            return [list(r) for r in rows[first:first + int(limit) if limit else None]]

        def fetch_ticker(self, symbol, *args, **kwargs):
            df = prices.frame(symbol)
            last = float(df.Close.iloc[-1])
            return {"symbol": symbol, "last": last, "close": last, "timestamp": int(df.index[-1].timestamp() * 1000)}

        def fetch_tickers(self, symbols=None, *args, **kwargs):
            return {s: self.fetch_ticker(s) for s in symbols or self.symbols}

        def set_sandbox_mode(self, enabled=True):
            pass

        def close(self):
            pass

        @staticmethod
        def parse_timeframe(timeframe):
            """seconds of a time frame, as ccxt gives them"""
            return int(timeframe[:-1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000, "y": 31536000}[timeframe[-1]]

        @staticmethod
        def parse8601(s):
            return int(pd.Timestamp(s).tz_localize(None).value // 1_000_000) if s else None

        @staticmethod
        def iso8601(ms):
            return pd.Timestamp(int(ms), unit="ms").isoformat(timespec="milliseconds") + "Z" if ms is not None else None

        @staticmethod
        def parse_timeframe(timeframe):
            return tf_seconds(timeframe)

        @staticmethod
        def milliseconds():
            return int(prices.bars.frame(prices.bars.symbol_of("BTC/USDT"), prices.tf)["date"].iloc[-1].timestamp() * 1000)

    AWAITED = ("load_markets", "fetch_markets", "fetch_ohlcv", "fetch_ticker", "fetch_tickers", "close")

    def awaitable(name):
        async def call(self, *args, **kwargs):
            return getattr(Exchange, name)(self, *args, **kwargs)
        return call

    async_exchange = type("Exchange", (Exchange,), {n: awaitable(n) for n in AWAITED})

    def fill(mod, base):
        made = {}

        def __getattr__(name):
            if name.startswith("__"):
                raise AttributeError(name)
            return made.setdefault(name, type(name, (base,), {"id": name}))

        mod.__dict__.update(errors)
        mod.Exchange, mod.__getattr__ = base, __getattr__
        mod.exchanges = ["binance", "bybit", "kraken", "coinbase", "okx"]
        return mod

    def part(name, **names):
        mod = types.ModuleType("ccxt." + name)
        mod.__spec__ = importlib.machinery.ModuleSpec("ccxt." + name, None, is_package=True)
        mod.__path__ = []
        mod.__dict__.update(names)
        sys.modules["ccxt." + name] = mod
        return mod

    m.base = part("base")
    m.base.errors = part("base.errors", **errors)
    m.base.exchange = part("base.exchange", Exchange=Exchange)
    m.async_support = fill(part("async_support"), async_exchange)
    m.pro = fill(part("pro"), async_exchange)
    return fill(m, Exchange)
