# MIT License
#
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
"""[PRICE-FILES] A price file a corpus script names but that is not here (its author's CSV, a download link to one) is
answered with corpus bars, as yfinance and ccxt are (quantrolean_shims/standins.py): the script then computes its own
signal columns, sizes and parameters on real prices instead of stopping at the file.

Which file: pandas' read_csv / read_table / read_parquet / read_feather / read_pickle of a path that does not exist or
of a link, when its name is one of prices: it names a symbol, a time frame or a word of prices (data, ohlcv, history,
candles ...) or at least no word of results (trades, report, params ...). os.path.exists / isfile and pathlib's
exists / is_file say yes to such a path, so that a script that looks before it reads goes on (not to a pickle: there
a script looks for its own cache, and loads the data without it).

Which bars: the symbol and the time frame of the file's name (XAUUSD_M15.csv, btc-1h.csv, data/5m/eurusd.csv); a name
without a symbol gets the run's first symbol that no other file has, the same name the same one - AES_4h.csv, AES_d.csv
and AES_w.csv, train.csv and test.csv, open.csv and close.csv are files of one instrument [ONE-INSTRUMENT]; without a
time frame the one the script names, else daily. The last max_bars bars. A symbol that is only a stand-in (a share, an ETF, an unknown name) has its
prices divided by a power of ten into 50 - 500, the range of share prices; one that the name states keeps its own.
A later file of the same time frame gets the time stamps of the first one ([ONE-CALENDAR]: prices of a missing stamp
are the last ones before it), as files of one market have.

Which columns: read_csv reads a real CSV that is written into the run folder, with the caller's own arguments, so
index_col, parse_dates, dtype, skiprows ... act as they do on the author's file. Its columns are, in this order of
preference, the names= of the call, the names the reading source assigns to .columns, the keys of its rename(columns=
{...}), usecols=, else the spelling of open / high / low / close and of the date column that the source uses most
(MetaTrader's <DATE> <TIME> <OPEN> ... when it names those). The date is written in the format the source parses
(format=, date_format=, unit="ms"), else as YYYY-MM-DD HH:MM:SS. A file read by other means (open(), numpy) is not
answered.

A frame made from such bars carries attrs["ql_standin"] = True."""
from __future__ import annotations

import os
import pathlib
import re
import sys

import numpy as np
import pandas as pd

from quantrolean_shims.bars import OTHER_NAMES
from quantrolean_shims.runner_common import FALLBACK_ORDER, SYMBOL_WORDS

EXTENSIONS = (".csv", ".txt", ".tsv", ".gz", ".zip", ".parquet", ".feather", ".pkl", ".pickle")
NOT_PRICES = re.compile(
    r"\b(results?|trades?|orders?|outputs?|params?|parameters?|config|settings|signals?|summary|reports?|logs?|metrics|"
    r"equity|perf|performance|optimi[sz]\w*|stats?|statistics|positions?|portfolios?|tickers|symbols?|universe|labels?|"
    r"news|sentiments?|fundamentals?|dividends?|weights?|models?|predictions?|preds?|forecasts?|leaderboard|backtests?|"
    r"watchlist|constituents|sectors?|calendar|events?|holidays|requirements|features?)\b")
PRICE_WORDS = re.compile(r"\b(data|prices?|ohlcv?|hist|history|historical|candles?|klines?|bars?|quotes?|stocks?|"
                         r"daily|day|hourly|hour|minutes?|min|weekly|ticks?)\b")
SHARES = re.compile(r"\b(spy|qqq|gld|aapl|msft|tsla|nvda|amzn|goog\w*|meta)\b")   # their prices are share prices
# [ONE-INSTRUMENT] the words of a file name that do not name its instrument: time frames, years and dates, parts of a data
# set, columns (six digits are a share's code, not a date)
NOT_NAMES = re.compile(
    r"(?<![a-z0-9])(m\d+|h\d+|d1|w1|mn1?|\d+ ?(?:minutes?|mins?|m|t|hours?|hrs?|h|days?|d|weeks?|wk|w|months?|mo|y[a-z]*)|"
    r"daily|day|hourly|hour|weekly|week|monthly|month|minutes?|min|(?:19|20)\d\d(?:\d{4})?|present|"
    r"train\w*|test\w*|valid\w*|val|sample|insample|outsample|oos|clean\w*|raw|full|merged|processed|adj\w*|"
    r"open|high|low|close|volume|data|dataset|ohlcv?|prices?|hist|history|historical|candles?|klines?|bars?|"
    r"(?<=[a-z0-9] )[dwhm]$)(?![a-z0-9])")
PAIR = re.compile(r"\b(?:(?:usd|eur|gbp|aud|nzd|cad|chf|jpy|sek|nok|cnh) ?){2}")
# [NAMED-FEED] the words by which a file name states the market itself (SYMBOL_WORDS also sends every coin to BTCUSD)
STATED = (("XAUUSD", re.compile(r"(?<![a-z0-9])(?:xau(?: ?usd[a-z]?)?|gold)(?![a-z])")),
          ("EURUSD", re.compile(r"(?<![a-z0-9])eur ?usd[a-z]?(?![a-z])")),
          ("GBPUSD", re.compile(r"(?<![a-z0-9])gbp ?usd[a-z]?(?![a-z])")),
          ("BTCUSD", re.compile(r"(?<![a-z0-9])(?:btc|xbt|bitcoin)(?: ?(?:usd[a-z]?|busd|eur))?(?![a-z])")),
          ("ETHUSD", re.compile(r"(?<![a-z0-9])(?:eth|ethereum)(?: ?(?:usd[a-z]?|busd|eur))?(?![a-z])")),
          ("NAS100", re.compile(r"(?<![a-z0-9])(?:nas ?100|us ?100|ustec|ndx|m?nq)(?![a-z])")),
          ("US500", re.compile(r"(?<![a-z0-9])(?:us ?500|sp ?500|spx(?: ?500)?|m?es)(?![a-z])")))
FUND = re.compile("SPY|VOO|IVV|QQQ|DIA|IWM|GLD|IAU|SLV|USO|UNG")
QUOTES =("USDT", "BUSD", "USDC", "USD")
# [SHARE-TICKERS] tickers that are words of file names as well: a share only where the name writes them in capitals (NOW_1d.csv)
SHARE_WORDS = frozenset("ARE BALL CAT COST DAY DOC DOW FAST GEN HAS ICE KEY KEYS LEN LIN LOW MAR MET NOW PEG POOL TAP TECH TEL WELL".split())
FUNDS = (("US2000", re.compile(r"iwm")), ("US30", re.compile(r"dia")), ("XAGUSD", re.compile(r"slv")),
         ("SPOTCRUDE", re.compile(r"uso")), ("NATGAS", re.compile(r"ung")),
         ("US500", re.compile(r"\b(ivv|voo|vti|vt|iwm|dia|efa|eem|acwi)\b")),
         ("XAUUSD", re.compile(r"\b(iau|gdx|slv)\b")))
CANON = {"open": "open", "o": "open", "openprice": "open", "high": "high", "h": "high", "highprice": "high",
         "max": "high", "low": "low", "l": "low", "lowprice": "low", "min": "low", "close": "close", "c": "close",
         "closeprice": "close", "last": "close", "price": "close", "adjclose": "close", "adjustedclose": "close",
         "closelast": "close", "volume": "volume", "vol": "volume", "v": "volume", "tickvol": "volume",
         "tickvolume": "volume", "realvolume": "volume", "basevolume": "volume", "volumebtc": "volume",
         "volumefrom": "volume", "amount": "value", "turnover": "value", "value": "value", "quotevolume": "value",
         "quoteassetvolume": "value", "volumeusdt": "value", "volumeusd": "value", "volumeto": "value",
         "vwap": "mean", "average": "mean", "avgprice": "mean", "openinterest": "zero", "oi": "zero",
         "dividends": "zero", "stocksplits": "zero", "ignore": "zero", "spread": "spread", "trades": "count",
         "numberoftrades": "count", "count": "count", "symbol": "name", "ticker": "name", "tic": "name", "code": "name",
         "date": "date", "datetime": "date", "timestamp": "date", "dt": "date", "ts": "date", "opentime": "date",
         "tradedate": "date", "gmttime": "date", "localtime": "date", "utc": "date", "closetime": "date",
         "dateutc": "date", "timeutc": "date", "unnamed0": "date", "unix": "date", "time": "time"}
DATE_WORDS = ("datetime", "Datetime", "DateTime", "Date", "date", "DATE", "timestamp", "Timestamp", "time", "Time",
              "open_time", "Open time", "Open Time", "opentime", "trade_date", "Gmt time", "Local time", "dt", "ts",
              "Unnamed: 0", "unix", "\u65e5\u671f")
EXTRA_WORDS = ("Adj Close", "Adj_Close", "adj_close", "AdjClose", "adjclose", "openinterest", "OpenInterest",
               "open_interest", "spread", "tick_volume", "real_volume", "amount", "turnover", "quote_volume", "vwap",
               "symbol", "ticker", "Symbol", "Ticker", "tic")
MT5_HEADER = ["<DATE>", "<TIME>", "<OPEN>", "<HIGH>", "<LOW>", "<CLOSE>", "<TICKVOL>", "<VOL>", "<SPREAD>"]
SPREAD_POINTS = 20    # the spread column of a MetaTrader export, in points: a round number, not a measured spread


# the same in Chinese (date, time, open, high, low, close, volume, value), as the data vendors there name them
CHINESE = {"\u65e5\u671f": "date", "\u4ea4\u6613\u65e5\u671f": "date", "\u65f6\u95f4": "time",
           "\u5f00\u76d8": "open", "\u6700\u9ad8": "high", "\u6700\u4f4e": "low", "\u6536\u76d8": "close",
           "\u6210\u4ea4\u91cf": "volume", "\u6210\u4ea4\u989d": "value"}


def canon(name) -> str:
    """what a column name stands for: open high low close volume value mean zero spread count name date time, or "" """
    name = str(name).strip()
    if name[:1] > "\u2e80":
        return CHINESE.get(name.removesuffix("\u4ef7"), "")      # with or without the word for price behind it
    return CANON.get(re.sub(r"[^a-z0-9]", "", str(name).lower()), "")


def _written(path: str) -> str:
    """a file name as words, letters as written: XAUUSD_M15.csv -> 'XAUUSD M15'"""
    stem = os.path.basename(str(path).split("?")[0].replace("\\", "/").rstrip("/"))
    for ext in EXTENSIONS + EXTENSIONS:
        if stem.lower().endswith(ext):
            stem = stem[:-len(ext)]
    return re.sub(r"[^A-Za-z0-9]+", " ", stem).strip()


def _words(path: str) -> str:
    return _written(path).lower()


def timeframe_of(words: str) -> str | None:
    """the time frame a file name states (m15, 15m, 15min, h1, 1h, 60, d1, 1d, daily ...), None without one"""
    m = re.search(r"(?<![a-z0-9])(m(?:1|2|3|5|10|15|20|30)|h(?:1|2|4|6|8|12)|d1|w1)(?![a-z0-9])", words)
    if m:
        return m.group(1)[1:] + m.group(1)[0]
    m = re.search(r"(?<![a-z0-9])min 0(\d\d)$", words)        # 2006-min-005.txt, backtrader's sample data
    if m:
        return f"{int(m.group(1))}m"
    m = re.match(r"(?:[a-z]{6}|gold|us\d+|nas\d+)(1|5|15|30|60|240|1440)$", words)   # a MetaTrader 4 export
    if m:
        return {"60": "1h", "240": "4h", "1440": "1d"}.get(m.group(1), m.group(1) + "m")
    m = re.search(r"(?<![a-z0-9])(\d{1,4}) ?(minutes?|mins?|m|t|hours?|hr|h|days?|d|weeks?|wk|w)(?![a-z0-9])", words)
    if m:
        n, u = int(m.group(1)), m.group(2)[0]
        n, u = (n, "m") if u == "t" else (n, u)
        if u == "m" and n >= 60 and n % 60 == 0:
            n, u = n // 60, "h"
        if u == "h" and n >= 24 and n % 24 == 0:
            n, u = n // 24, "d"
        if 0 < n < 60:      # not the year of 2006-week-001.txt
            return f"{n}{u}"
    if re.search(r"\b(daily|day)\b", words):
        return "1d"
    if re.search(r"\b(hourly|hour)\b", words):
        return "1h"
    if re.search(r"\b(minutes?|min)\b", words):
        return "1m"
    if re.search(r"\b(weekly|week)\b", words):
        return "1w"
    m = re.search(r"[a-z0-9] ([dwh])$", words)       # AES_d.csv, AES_w.csv
    return "1" + m.group(1) if m else None


def market_in(written: str, available) -> str | None:
    """[NAMED-FEED] the market a file name (_written) states itself, when its bars are here: a corpus market by its usual words,
    any symbol of the bars folder by its own name (USDJPY, 'usd jpy', AAPL, SOLUSDT and 'DOGE USDT' [QUOTE-WORD] -> SOLUSD,
    DOGEUSD). A ticker of two letters or one of SHARE_WORDS counts in capitals only, "ALL" never"""
    words = written.lower()
    parts = words.upper().split()
    pairs = [a + b for a, b in zip(parts, parts[1:]) if len(a) == len(b) == 3 or b in QUOTES]
    for name in parts + pairs:
        coin = next((name[:-len(q)] + "USD" for q in ("USDT", "BUSD", "USDC") if name.endswith(q)), name)
        if coin in available and name != "ALL" and (len(name) > 2 and name not in SHARE_WORDS
                                                    or len(name) > 1 and name in written.split() and name not in OTHER_NAMES):
            return coin
    for name in written.split():        # another name of a market, in capitals: DAX, GC, CL (a fund's price is a share's: _next_symbol)
        if OTHER_NAMES.get(name) in available and not FUND.fullmatch(name):
            return OTHER_NAMES[name]
    sym = next((s for s, rx in STATED if rx.search(words)), None)
    return sym if sym in available and not SHARES.search(words) else None


def stated(path, available) -> tuple:
    """[NAMED-FEED] (symbol, time frame) as a price file's name states them, None for what it leaves open: a symbol only
    when it names the market itself and its bars are here, a time frame only of a file (a ticker has none)"""
    words = _words(path)
    is_file = str(path).split("?")[0].lower().endswith(EXTENSIONS)
    return market_in(_written(path), available), (timeframe_of(words) if is_file else None)


class PriceFiles:
    def __init__(self, prices, symbols: list, run_dir: str, text: str):
        self.prices, self.symbols, self.run_dir, self.text = prices, symbols, os.path.abspath(run_dir), text
        self.answered = []       # one entry per file name: {"file", "symbol", "tf", "bars", "price_scale", "columns"}
        self._by_name = {}       # words of the name without its time frame -> symbol
        self._scale = {}         # symbol -> price divisor of its first file: one for all its time frames
        self._calendar = {}      # time frame -> time stamps of the first file [ONE-CALENDAR]
        self._real = {}

    # -- which paths
    def is_price_file(self, path) -> bool:
        if isinstance(path, os.PathLike):
            path = os.fspath(path)
        if not isinstance(path, str) or not path or "\n" in path:
            return False
        link = re.match(r"https?://", path, re.I) is not None
        if not link:
            if not path.lower().endswith(EXTENSIONS) or self._real["exists"](path):
                return False
        words = _words(path)
        if timeframe_of(words) or any(re.search(rx, words) for _, rx in SYMBOL_WORDS):
            return not (NOT_PRICES.search(words) and not timeframe_of(words))
        return not NOT_PRICES.search(words) or (link and bool(PRICE_WORDS.search(words)))

    # -- which bars
    def bars(self, path) -> tuple:
        """(symbol, time frame, price divisor, frame with date open high low close volume) for a file name"""
        words = _words(path)
        folder = re.sub(r"[^A-Za-z0-9]+", " ", os.path.basename(os.path.dirname(str(path).replace("\\", "/")))).lower()
        tf = timeframe_of(words) or timeframe_of(folder) or self.prices.tf
        named = market_in(_written(path), self.prices.bars.available)
        own = named is not None
        if named is None:
            named = next((sym for sym, rx in SYMBOL_WORDS if re.search(rx, words)), None)
            own = named is not None and named in self.prices.bars.available and not SHARES.search(words)
        if named is None or named not in self.prices.bars.available:
            key = " ".join(NOT_NAMES.sub(" ", words).split())      # [ONE-INSTRUMENT]
            if key not in self._by_name:
                self._by_name[key] = self._next_symbol(words)
            named = self._by_name[key]
        try:
            df = self.prices.bars.frame(named, tf)
        except ValueError:
            tf = self.prices.tf
            df = self.prices.bars.frame(named, tf)
        df = df.tail(self.prices.max_bars).reset_index(drop=True)
        df["date"] = pd.DatetimeIndex(df["date"]).tz_localize(None)
        first = self._calendar.setdefault(tf, df["date"])
        if first is not df["date"] and not first.equals(df["date"]):   # [ONE-CALENDAR]
            full = self.prices.bars.frame(named, tf)
            full.index = pd.DatetimeIndex(full.pop("date")).tz_localize(None)
            have = full.index.isin(first)
            df = full.reindex(pd.DatetimeIndex(first), method="ffill").bfill()
            missing = ~df.index.isin(full.index[have])
            for col in ("open", "high", "low"):
                df.loc[missing, col] = df.loc[missing, "close"]
            df.loc[missing, "volume"] = 0.0
            df = df.rename_axis("date").reset_index()
        scale = 1.0
        while not own and len(df) and float(df["close"].iloc[0]) / scale >= 500.0:
            scale *= 10.0
        scale = 1.0 if own else self._scale.setdefault(named, scale)
        for col in ("open", "high", "low", "close"):
            df[col] = df[col] / scale
        return named, tf, scale, df

    def _next_symbol(self, words: str) -> str:
        """the corpus symbol for a name that states none: a known fund's, a currency pair for a currency pair, else the
        run's first one no file has yet"""
        have = self.prices.bars.available
        order = self.symbols + [s for s in FALLBACK_ORDER if s in have and s not in self.symbols]
        for sym, rx in FUNDS:
            if re.search(rx, words) and sym in have:
                return sym
        taken = {x["symbol"] for x in self.answered} | set(self._by_name.values())
        if PAIR.search(words):
            order = [s for s in ("EURUSD", "GBPUSD") if s in have] or order
        return next((s for s in order if s not in taken), order[len(self._by_name) % len(order)])

    # -- which columns
    def _source(self) -> str:
        """the text of the file that reads: the first caller outside pandas, the shims and Python's own library"""
        lib = os.path.dirname(os.path.abspath(os.__file__))
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        f = sys._getframe(2)
        while f is not None:
            name = os.path.abspath(f.f_code.co_filename)
            if not name.startswith((lib, here)) and self._real["isfile"](name):
                try:
                    with open(name, encoding="utf-8-sig", errors="replace") as s:
                        return s.read()
                except OSError:
                    break
            f = f.f_back
        return self.text

    @staticmethod
    def _strings(body: str) -> list:
        return [a or b for a, b in re.findall(r"'([^'\n]*)'|\"([^\"\n]*)\"", body)]

    def columns(self, text: str, kwargs: dict) -> tuple:
        """(column names of the file, whether it has a header line) for the reading source and the call's arguments"""
        def prices_in(names):
            return {"open", "high", "low", "close"} <= {canon(n) for n in names}

        names = kwargs.get("names")
        if names is not None:
            return [str(n) for n in names], kwargs.get("header", None) is not None
        index = kwargs.get("index_col")
        index = [index] if isinstance(index, str) else [x for x in index if isinstance(x, str)] if isinstance(
            index, (list, tuple)) else []
        for m in re.finditer(r"\.columns\s*=\s*\[([^\]]*)\]", text):
            given = self._strings(m.group(1))
            if prices_in(given):
                if kwargs.get("index_col") is not None and not any(canon(n) == "date" for n in given):
                    given = (index or ["Date"]) + given
                return given, kwargs.get("header", 0) is not None
        for m in re.finditer(r"rename\(\s*(?:columns\s*=\s*)?\{([^}]*)\}", text):
            keys = [a or b for a, b in re.findall(r"(?:'([^'\n]*)'|\"([^\"\n]*)\")\s*:", m.group(1))]
            if prices_in(keys):
                date = [n for n in keys if canon(n) in ("date", "time")]
                rest = [n for n in keys if n not in date]
                return self._dates(text, kwargs, index, date, rest[0][:1].isupper()) + rest + self._extras(text, rest), True
        use = kwargs.get("usecols")
        if isinstance(use, (list, tuple)) and all(isinstance(n, str) for n in use) and prices_in(use):
            return list(use), True
        if "<CLOSE>" in text or "<DATE>" in text:
            return list(MT5_HEADER), True
        chinese = [n for n in dict.fromkeys(self._strings(text)) if n[:1] > "\u2e80" and canon(n)]
        if prices_in(chinese):
            kinds = dict.fromkeys(canon(n) for n in chinese)      # one spelling of each, dates first
            pick = [next(n for n in chinese if canon(n) == k) for k in kinds]
            date = [n for n in pick if canon(n) in ("date", "time")]
            return self._dates(text, kwargs, index, date, False) + [n for n in pick if n not in date], True
        votes = {}
        for style, words in (("Title", "Open|High|Low|Close"), ("lower", "open|high|low|close"),
                             ("UPPER", "OPEN|HIGH|LOW|CLOSE")):
            votes[style] = len(re.findall(r"""['"](?:%s)['"]|\w\.(?:%s)\b(?!\s*\()""" % (words, words), text))
        style = max(votes, key=lambda k: votes[k]) if any(votes.values()) else "Title"
        cast = {"Title": str.title, "lower": str.lower, "UPPER": str.upper}[style]
        rest = [cast(n) for n in ("open", "high", "low", "close", "volume")]
        return self._dates(text, kwargs, index, [], style == "Title") + rest + self._extras(text, rest), True

    def _extras(self, text: str, have: list) -> list:
        text = text if re.search("(?i)close", text) else self.text        # a reader that names no price hands the table on to one that does
        return [w for w in EXTRA_WORDS if w not in have and re.search(r"""['"]%s['"]""" % re.escape(w), text)]

    def _dates(self, text, kwargs, index, given, title) -> list:
        """the date column(s) of the file: one, or a date and a time that the source joins"""
        if given:
            return given
        joined = re.search(r"""\[['"](\w+)['"]\](?:\.astype\(\w+\))?\s*\+\s*['"]\s['"]\s*\+\s*\w+\[['"](\w+)['"]\]""", text)
        if joined and canon(joined.group(1)) == "date" and canon(joined.group(2)) == "time":
            return [joined.group(1), joined.group(2)]
        parse = kwargs.get("parse_dates")
        if isinstance(parse, dict):
            parse = next(iter(parse.values()), None)
        if isinstance(parse, (list, tuple)):
            flat = [x for p in parse for x in (p if isinstance(p, (list, tuple)) else [p]) if isinstance(x, str)]
            if flat:
                return flat[:2] if len(flat) > 1 and canon(flat[1]) == "time" else flat[:1]
        if index:
            return index[:1]
        # a column the script makes itself out of another one (df["date"] = pd.to_datetime(df["timestamp"])) is not in the file
        made = {m.group(1) for m in re.finditer(r"""\[['"](\w+)['"]\]\s*=(?!=)([^\n]*)""", text)
                if m.group(1) not in re.split("[^A-Za-z0-9_]+", m.group(2))}
        counts = {w: 0 if w in made else len(re.findall(r"""['"]%s['"]""" % re.escape(w), text)) for w in DATE_WORDS}
        best = max(DATE_WORDS, key=lambda w: counts[w])
        return [best if counts[best] else "Date" if title else "date"]

    def _date_text(self, text: str, kwargs: dict, stamps: pd.DatetimeIndex, split: bool) -> list:
        unit = re.search(r"""unit\s*=\s*['"](ms|s)['"]""", text)
        if unit and not split:
            return (stamps.astype("datetime64[ns]").asi8 // (1_000_000 if unit.group(1) == "ms" else 1_000_000_000)).tolist()
        fmt = kwargs.get("date_format")
        if not isinstance(fmt, str):
            m = re.search(r"""format\s*=\s*['"](%[^'"]+)['"]""", text)
            fmt = m.group(1) if m else None
        if fmt and "%d" in fmt and ("%Y" in fmt or "%y" in fmt):
            if split:
                fmt = fmt.split(" ")[0]
            return list(stamps.strftime(fmt))
        return list(stamps.strftime("%Y-%m-%d" if split else "%Y-%m-%d %H:%M:%S"))

    def table(self, text: str, kwargs: dict, path, columns: list, dates_as_text: bool) -> pd.DataFrame:
        """the frame with these column names; reported in self.answered"""
        sym, tf, scale, df = self.bars(path)
        stamps = pd.DatetimeIndex(df["date"])
        kinds = [canon(c) for c in columns]
        if "date" not in kinds and "time" in kinds:      # "time" alone is the full stamp
            kinds[kinds.index("time")] = "date"
        split = "date" in kinds and "time" in kinds
        mt5 = columns[:1] == ["<DATE>"]
        out = {}
        for i, kind in enumerate(kinds):
            if kind == "date":
                out[i] = (list(stamps.strftime("%Y.%m.%d")) if mt5 else
                          self._date_text(text, kwargs, stamps, split) if dates_as_text else stamps)
            elif kind == "time":
                out[i] = list(stamps.strftime("%H:%M:%S"))
            elif kind in ("open", "high", "low", "close", "volume"):
                out[i] = df[kind].to_numpy(dtype=float)
            elif kind == "value":
                out[i] = (df["volume"] * df["close"]).to_numpy(dtype=float)
            elif kind == "mean":
                out[i] = ((df["high"] + df["low"] + df["close"]) / 3.0).to_numpy(dtype=float)
            elif kind == "spread":
                out[i] = np.full(len(df), SPREAD_POINTS)
            elif kind == "count":
                out[i] = df["volume"].to_numpy(dtype=float).astype(np.int64)
            elif kind == "name":
                out[i] = [os.path.basename(str(path)).split(".")[0]] * len(df)
            else:
                out[i] = np.zeros(len(df))
        frame = pd.DataFrame(out)
        frame.columns = columns
        entry = {"file": os.path.basename(str(path))[:80], "symbol": sym, "tf": tf, "bars": len(df), "price_scale": scale,
                 "columns": [str(c) for c in columns]}
        if entry not in self.answered:
            self.answered.append(entry)
        self.prices.handed.append({"symbol": sym, "tf": tf, "price_scale": scale,
                                   "close": df["close"].to_numpy(dtype=float)})
        return frame

    # -- the patched readers
    def read_csv(self, real, path, args, kwargs):
        text = self._source()
        columns, header = self.columns(text, kwargs)
        frame = self.table(text, kwargs, path, columns, True)
        sep = kwargs.get("sep", kwargs.get("delimiter")) or (args[0] if args else None)
        if not (isinstance(sep, str) and len(sep) == 1):
            sep = "\t" if sep is not None or real is self._real["read_table"] else ","
        name = os.path.join(self.run_dir, f"_price_{len(self.answered)}.csv")
        skip = kwargs.get("skiprows")
        with open(name, "w", encoding="utf-8", newline="") as f:
            f.write("#\n" * (skip if isinstance(skip, int) else 0))
            frame.to_csv(f, sep=sep, index=False, header=header, lineterminator="\n")
        kwargs = {k: v for k, v in kwargs.items()
                  if k not in ("encoding", "compression", "encoding_errors", "storage_options")}
        out = real(name, *args, **kwargs)
        return _mark(out)

    def read_frame(self, path, kwargs):
        text = self._source()
        columns, _ = self.columns(text, {})
        frame = self.table(text, {}, path, [c for c in columns if canon(c) != "time" or c == columns[0]], False)
        date = frame.columns[0]
        used = r"""\[['"]%s['"]\]|set_index\(\s*['"]%s['"]|on\s*=\s*['"]%s['"]""" % ((re.escape(str(date)),) * 3)
        if not re.search(used, text):
            frame = frame.set_index(date)
        return _mark(frame)

    def install(self) -> None:
        self._real = {"exists": os.path.exists, "isfile": os.path.isfile, "read_table": pd.read_table}

        def yes(real):
            return lambda p, *a, **k: real(p, *a, **k) or (
                self.is_price_file(p) and not str(p).lower().endswith((".pkl", ".pickle")))

        os.path.exists, os.path.isfile = yes(os.path.exists), yes(os.path.isfile)
        pathlib.Path.exists, pathlib.Path.is_file = yes(pathlib.Path.exists), yes(pathlib.Path.is_file)

        def csv_reader(real):
            def reader(path=None, *args, **kwargs):
                path = kwargs.pop("filepath_or_buffer") if "filepath_or_buffer" in kwargs else path
                if self.is_price_file(path):
                    return self.read_csv(real, path, args, kwargs)
                return real(path, *args, **kwargs)
            return reader

        def frame_reader(real):
            def reader(path=None, *args, **kwargs):
                path = kwargs.pop("path") if "path" in kwargs else path
                if self.is_price_file(path):
                    return self.read_frame(path, kwargs)
                return real(path, *args, **kwargs)
            return reader

        for name in ("read_csv", "read_table"):
            setattr(pd, name, csv_reader(getattr(pd, name)))
        for name in ("read_parquet", "read_feather", "read_pickle"):
            setattr(pd, name, frame_reader(getattr(pd, name)))


def _mark(out):
    if isinstance(out, pd.DataFrame):
        out.attrs["ql_standin"] = True
    return out


def origin(handed: list, closes) -> dict | None:
    """[OWN-FRAME] the stand-in bars a frame of the script was made from: the last ones handed out that hold at least
    nine of ten of its closes (values, not stamps: a script shifts, resamples and cuts its bars); None for prices that
    came from elsewhere (numbers the script draws itself)"""
    v = pd.to_numeric(pd.Series(np.asarray(closes).ravel()), errors="coerce").dropna().to_numpy(dtype=float)
    if len(v) < 10:
        return None
    pick = np.unique(np.linspace(0, len(v) - 1, 200).astype(int))
    v = v[pick]
    for h in reversed(handed):
        known = np.sort(h["close"])
        i = np.clip(np.searchsorted(known, v), 1, len(known) - 1)
        gap = np.minimum(np.abs(known[i] - v), np.abs(known[i - 1] - v))
        if float(np.mean(gap <= 1e-6 * np.abs(v))) >= 0.9:
            return h
    return None
