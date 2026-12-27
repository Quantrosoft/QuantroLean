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
"""Worker: run the zipline algorithm of ONE file on the corpus bars and write a result JSON.

  python -I -B run_zipline.py --file <script.py> --run-dir <empty folder>   (writes <run-dir>/result.json)
                              [--bars <folder>] [--max-runs 4] [--minute-sessions 63] [--trades] [--equity]
                              [--modules <folder>] [--libs <folder>]

The same worker drives both engines: with QL_ZIP_REFERENCE set to the site folder of an original zipline install
(zipline-reloaded 3.2.1 needs Python 3.11 on Windows: bcolz-zipline has no newer wheel) that package is imported and
the result names the engine "reference"; without it QuantroLean's zipline package (with QL_ZIP_SITE [ZIP-SITE] on the
reference's interpreter and its other packages, so that the two runs differ in zipline only). Everything below goes through the
engine's own public API (zipline.data.bundles.register / ingest, zipline.run_algorithm,
zipline.utils.calendar_utils.get_calendar), so both engines get the same data the same way.

- Assets [ZIP-ASSETS]: every ticker the file writes as a string literal in symbol(...) / symbols(...) /
  set_benchmark(symbol(...)), then the quoted upper-case words of its list and tuple literals (a ticker list it
  passes on: ['AAPL', 'MSFT']) that are no common word (STOP_WORDS), at most MAX_ASSETS, and every number it passes to
  sid(...). A ticker gets the sid of KNOWN_SIDS (SPY 8554, AAPL 24) or the next of 100000, 100001, ...; a sid(N) the
  file names is an asset "SID<N>" unless a known ticker has that sid. Each asset's prices come from the corpus symbol
  its name points to (index roots SPY / ES / QQQ / NDX ... -> US500 / NAS100, GLD / GC / XAU -> XAUUSD, BTC / ETH /
  EURUSD / GBPUSD ...), else from the file's main corpus symbol (runner_common.symbols_for), listed as substituted.
  A file that names no ticker gets the asset SPY.
- Bars [ZIP-BARS]: calendar XNYS of the engine. Each session's minute bars are the corpus 1-minute bars that open
  in [session open, session close) - the corpus bars are labelled by their open, zipline's by their end, so each is
  stamped one minute later - and its daily bar is their aggregate (first open, highest high, lowest low, last
  close, summed volume). A session the corpus has no minute of [GAP-FILL] gets a daily bar at the previous close,
  volume 0, and no minute bars. The window is every session from the first with corpus minutes of the main symbol to
  its last; the minute bars of the last --minute-sessions sessions only. One bundle "quantrolean" (daily bars of the
  whole window, minute bars of its end) is written once, at the first run, under ZIPLINE_ROOT in the run folder.
- [THEIR-DAY] A file whose assets are all currency pairs (or metals) has their day instead of the exchange's: Sunday to Friday,
  17:00 to 17:00 New York; one with coins alone every day of the week from midnight to midnight UTC. before_trading_start
  runs before the first minute then. result.json: calendar.
- Runs [ZIP-RUNS]: the file runs as __main__ under the sandbox (quantrolean_shims.sandbox) with an empty argv and
  stdin. Before it runs, zipline.run_algorithm (and zipline.utils.run_algo.run_algorithm) is replaced: a call of the
  file runs its initialize / handle_data / before_trading_start with this worker's frame instead of its own - the
  bundle above, the whole window (daily) or its minute part (data_frequency "minute"), capital_base CAPITAL, the XNYS
  calendar, no benchmark, no analyze, no extensions - and returns the engine's performance frame to the file, so its
  own code after the run goes on. At most --max-runs calls run; later ones get an empty frame. A file that ran no
  algorithm but defines initialize at module level runs that once ("own" mode; data_frequency "minute" when the file
  writes data_frequency='minute' or "minute" bundles, else "daily").
- Trades and equity [ZIP-FILLS]: from the performance frame, the same way for both engines. Fills are the
  transactions; an order's commission (its last state in the frame) is spread over its fills by their size. Per
  asset a signed position; a trade opens when it leaves 0 and closes when it returns to 0 (a fill through 0 closes
  and opens). Row: open, close, asset, average entry price, net pnl (commissions of the trade's fills deducted),
  sessions held, direction, largest size, average exit price, commission, units in. Equity = portfolio_value at each
  session's close; net = its last value - capital_base.

Modules the file imports that this environment lacks become placeholders (runner_common), as in the other runners; its price
files and price clients are answered with corpus bars ([PRICE-FILES], [PRICE-CLIENTS]).

[OLD-API] The names from before zipline 1.0 and those of Quantopian's page are there on QuantroLean's engine (old_zipline.py).
[BY-STATEMENT] A file whose own start fails (a price server, a chart package, another platform's module) before anything ran
is executed again one top-level statement at a time; what fails is left out and listed (`left_out_statements`), and its
initialize / handle_data run as if the start had worked.
[NAMED-SHARES] Every ticker the file or a module of its repository writes in quotes is an asset of the run when the corpus holds
it. [ASKED-SHARES] One it builds in another way is added when the algorithm asks for it, and the run starts again.
[CLASS-RUNS] A file without functions of its own whose class has initialize and handle_data runs that class.
[SHARE-UNIVERSE] An algorithm that picks from the whole market (a pipeline without named assets, Q500US, get_fundamentals ...) runs
on the corpus shares with the most dollar volume in the first 60 sessions, SHARE_UNIVERSE of them, funds left out (funds.txt
in the bar folder), on daily bars.
[DAILY-FILE] --prepare-daily <npz> writes the session bars of every market once, --daily <npz> reads them (17 s less a file).
[QUANTOPIAN-MINUTES] Quantopian called an algorithm every minute: a file without a run of its own that imports quantopian, imports
nothing of zipline, or something of Blueshift (a minute platform), or asks for minute history runs on minutes, up to
MINUTE_ASSETS assets.
[PAGE-PYTHON2] The file runs with the lists and, where it was written for them, the whole-number divisions of Python 2 (python2.py).
[START-LATER] An algorithm that asks for more past sessions than the corpus holds before the first one starts as many sessions
later (`start_moved`), as its author would have to; one with a pipeline after the longest window of it."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import inspect
import io
import json
import os
import re
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
REFERENCE = os.environ.get("QL_ZIP_REFERENCE") or ""
# [ZIP-SITE] QL_ZIP_SITE: a site folder whose packages a shim run takes AFTER the shim - set to the reference's site,
# the shim run gets the reference's interpreter and packages (pandas, numpy, scipy ...) with only zipline its own
SITE = "" if REFERENCE else (os.environ.get("QL_ZIP_SITE") or "")
if REFERENCE:
    sys.path.insert(0, REFERENCE)
elif SITE:
    sys.path.insert(1, SITE)
sys.dont_write_bytecode = True
os.environ["MPLBACKEND"] = "Agg"
os.environ.setdefault("NUMEXPR_MAX_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import clients, old_zipline, oneprocess, python2, quantopian_names, sandbox, zipline_relatives  # noqa: E402
from quantrolean_shims.bars import COINS, BarSource, default_folder  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, add_libs, add_repo_modules, flush_equity,  # noqa: E402
                                             install_missing_finder, own_package, preload, relative_levels,
                                             repo_modules, repo_sources, seed_draws, source_spec, symbols_for,
                                             utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, timeframe_for, yfinance_module  # noqa: E402

OWN_PACKAGES = ("zipline", "quantrolean_shims", "yfinance", "ccxt", *zipline_relatives.TOPS, zipline_relatives.LIBRARY)
CAPITAL = 100_000
BUNDLE = "quantrolean"
CALENDAR = "XNYS"
CURRENCIES = {"EUR", "USD", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "SGD", "HKD", "XAU", "XAG"}
LEAD_DAYS = 1100   # [ZIP-LEAD] the bundle's calendar starts this many days before its first bar
MAX_ASSETS = 120
MAX_TRIES = 40      # starts of one run: [START-LATER], [ASKED-SHARES], [OLD-PANEL]
PANEL_RX = re.compile(r"Too many indexers|has no attribute '(?:minor_xs|major_xs|minor_axis|major_axis|to_frame)'")
FIRST_SID = 100_000
KNOWN_SIDS = {t: n for n, t in quantopian_names.SIDS.items()}
MINUTE_ASSETS = 40
SHARE_UNIVERSE = 400
INDEX_ROOTS = {"US500": {"ES", "MES", "SPY", "SPX", "SPXUSD", "US500", "SP500", "VOO", "IVV", "SPXM", "^GSPC", "GSPC"},
               "NAS100": {"NQ", "MNQ", "QQQ", "NDX", "NAS100", "US100", "USTEC", "TQQQ", "^NDX"}}
OTHER_ROOTS = {"XAUUSD": {"GLD", "IAU", "GC", "MGC", "XAU", "XAUUSD", "GOLD"},
               "BTCUSD": {"BTC", "XBT", "BTCUSD", "BTCUSDT", "GBTC", "IBIT"},
               "ETHUSD": {"ETH", "ETHUSD", "ETHUSDT", "ETHE"},
               "EURUSD": {"EURUSD", "FXE", "EUR", "6E"}, "GBPUSD": {"GBPUSD", "FXB", "GBP", "6B"}}
STOP_WORDS = {"USD", "UTC", "EST", "EDT", "NYSE", "XNYS", "NASDAQ", "OPEN", "CLOSE", "HIGH", "LOW", "VOLUME", "PRICE",
              "BUY", "SELL", "LONG", "SHORT", "DAILY", "MINUTE", "NONE", "TRUE", "FALSE", "CSV", "ID", "SID", "DATE",
              "TIME", "US", "OK", "NA", "NAN", "INFO", "DEBUG", "ERROR", "WARN", "WARNING", "API", "KEY", "URL",
              "JSON", "SQL", "PNG", "PDF", "HTML", "TEST", "AND", "OR", "NOT", "IF", "THE", "A", "I", "X", "Y",
              "SMA", "EMA", "RSI", "MACD", "ATR", "ADX", "BB", "VWAP", "OHLC", "OHLCV", "PNL", "ROI", "CAGR", "MA",
              "AM", "PM", "ET", "UP", "DOWN", "LEFT", "RIGHT", "MAX", "MIN", "SUM", "AVG", "STD", "VAR", "N", "M",
              "D", "W", "H", "T", "S", "B", "C", "E", "F", "G", "K", "L", "P", "Q", "R", "V", "Z", "LOG", "DATA"}
SYMBOL_CALL_RX = re.compile(r"""\b(?:symbol|set_benchmark\s*\(\s*symbol)\s*\(\s*['"]([^'"\s]{1,24})['"]""")
SYMBOLS_CALL_RX = re.compile(r"\bsymbols\s*\(([^)]*)\)")
SID_CALL_RX = re.compile(r"\bsid\s*\(\s*(\d{1,7})\s*\)")
QUOTED_RX = re.compile(r"""['"]([^'"\s]{1,24})['"]""")
LIST_RX = re.compile(r"[\[(]\s*(['\"][A-Z][A-Z0-9.]{0,5}['\"](?:\s*,\s*['\"][A-Z][A-Z0-9.]{0,5}['\"])+)\s*,?\s*[\])]")
MINUTE_RX = re.compile(r"""data_frequency\s*=\s*['"]minute['"]|--data-frequency\s+minute|['"]minute['"]""")
RUN_PARAMS = ("start", "end", "initialize", "capital_base", "handle_data", "before_trading_start", "analyze",
              "data_frequency", "bundle", "bundle_timestamp", "trading_calendar", "metrics_set", "benchmark_returns",
              "default_extension", "extensions", "strict_extensions", "environ", "custom_loader", "blotter")


def describe_exc(e: BaseException) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    inner = tb[-1] if tb else None
    own = next((f for f in reversed(tb) if f.filename.replace("\\", "/") == ARGS.file.replace("\\", "/")), None)
    return {"type": type(e).__name__, "msg": str(e)[:600],
            "line": f"{Path(inner.filename).name}:{inner.lineno}" if inner else "",
            "file_line": own.lineno if own else None}


# ---------------------------------------------------------------- assets [ZIP-ASSETS]

def corpus_of(ticker: str, main: str, available: set) -> tuple:
    """(corpus symbol, substituted?) of a ticker"""
    t = ticker.upper().rpartition(":")[2].replace("-", "").replace("/", "").replace("_", "")
    for sym, roots in list(INDEX_ROOTS.items()) + list(OTHER_ROOTS.items()):
        if t in roots or ticker.upper() in roots:
            if sym in available:
                return sym, False
    if t in available:
        return t, False
    return main, True


def file_assets(text: str, main: str, available: set, more: str = "") -> tuple:
    """(assets: {sid: (symbol, corpus symbol)}, substituted: {name: corpus symbol}, ticker sids: {ticker: sid})"""
    tickers = []

    def add(t):
        t = t.strip()
        if t and t not in tickers and len(tickers) < MAX_ASSETS:
            tickers.append(t)

    for t in SYMBOL_CALL_RX.findall(text):
        add(t)
    for body in SYMBOLS_CALL_RX.findall(text):
        for t in QUOTED_RX.findall(body):
            add(t)
    for body in LIST_RX.findall(text):
        for t in QUOTED_RX.findall(body):
            if t.upper() == t and t not in STOP_WORDS:
                add(t)
    named = [t for t in QUOTED_RX.findall(text + "\n" + more) if t.upper() == t and t not in STOP_WORDS and
             (t in available or not corpus_of(t, main, available)[1])]      # [NAMED-SHARES]
    letters = len({t for t in named if len(t) > 1}) > 4      # 'D', 'M', 'W' alone are pandas frequencies
    for t in named:
        if letters or len(t) > 1:
            add(t)
    sids = sorted({int(n) for n in SID_CALL_RX.findall(text)})
    if not tickers and not sids:
        tickers = ["SPY"]
    assets, subst, by_ticker = {}, {}, {}
    nxt = FIRST_SID
    for t in tickers:
        sid = KNOWN_SIDS.get(t.upper())
        if sid is None or sid in assets:
            while nxt in assets or nxt in sids:
                nxt += 1
            sid = nxt
            nxt += 1
        sym, sub = corpus_of(t, main, available)
        assets[sid] = (t, sym)
        by_ticker[t] = sid
        if sub:
            subst[t] = sym
    known = {v: k for k, v in KNOWN_SIDS.items()}
    for n in sids:
        if n in assets:
            continue
        name = known.get(n, f"SID{n}")
        sym, sub = corpus_of(name, main, available)
        assets[n] = (name, sym)
        if sub:
            subst[name] = sym
    return assets, subst, by_ticker


UNIVERSE_RX = re.compile(r"\b(?:attach_pipeline\s*\(|get_fundamentals|DollarVolumeUniverse|Q500US|Q1500US|Q3000US|QTradableStocksUS)(?:\b|(?<=\())")
OWN_UNIVERSE_RX = re.compile(r"\bStatic(?:Assets|Sids)\b")


def shares_of(folder: Path, available: set) -> list:
    """[SHARE-UNIVERSE] the corpus shares by dollar volume of their first 60 sessions"""
    funds = folder / "funds.txt"
    out = funds.read_text(encoding="utf-8").split() if funds.exists() else []
    got = []
    for sym in sorted(available - set(out)):
        side = folder / f"{sym}_1d.csv.json"
        if not side.exists() or not str(json.loads(side.read_text(encoding="utf-8")).get("lean", "")).startswith("equity/usa/"):
            continue
        z = np.load(folder / f"{sym}_1d.npz")
        got.append((float(np.median(z["c"][:60] * z["v"][:60])), int(z["time"][0]), sym))
    first = min((t for _, t, _ in got), default=0) + 40 * 86400
    return [s for _, t, s in sorted(got, reverse=True) if t <= first][:SHARE_UNIVERSE]


# ---------------------------------------------------------------- bars [ZIP-BARS]

class CorpusMinutes:
    def __init__(self, folder: Path):
        self.folder = folder
        self._cache = {}

    def arrays(self, sym: str):
        if sym not in self._cache:
            z = np.load(self.folder / f"{sym}_1m.npz")
            self._cache[sym] = (z["time"].astype(np.int64), z["o"], z["h"], z["l"], z["c"], z["v"])
        return self._cache[sym]


def session_bounds(cal, sessions) -> list:
    """[(session, open epoch s, close epoch s)] of the engine's calendar"""
    out = []
    for s in sessions:
        o, c = cal.session_open(s), cal.session_close(s)
        out.append((s, int(pd.Timestamp(o).timestamp()), int(pd.Timestamp(c).timestamp())))
    return out


def own_calendar(symbols: list):
    """[THEIR-DAY] the calendar of these corpus symbols"""
    import datetime
    from zipline.utils import calendar_utils as cu
    name = CALENDAR
    if symbols and all(s in COINS for s in symbols):
        name = "coins"
        if name not in cu.get_calendar_names():
            cu.register_calendar(name, type("CoinCalendar", (cu.AlwaysOpenCalendar,), {"name": name, "BEFORE_OPEN": True}))
    elif symbols and all(len(s) == 6 and s[:3] in CURRENCIES and s[3:] in CURRENCIES for s in symbols):
        name = "currencies"
        if name not in cu.get_calendar_names():
            holidays = lambda self, year: {datetime.date(year, 1, 1), datetime.date(year, 12, 25)}      # noqa: E731
            cu.register_calendar(name, type("CurrencyCalendar", (cu.QuantopianUSFuturesCalendar,), {
                "name": name, "BEFORE_OPEN": True, "OPEN": (datetime.time(17, 0), -1), "CLOSE": (datetime.time(17, 0), 0), "closed_days": holidays}))
    return cu.get_calendar(name)


def window(cal, minutes: CorpusMinutes, main: str) -> list:
    t = minutes.arrays(main)[0]
    first = pd.Timestamp(int(t[0]), unit="s").normalize()
    last = pd.Timestamp(int(t[-1]), unit="s").normalize()
    sessions = cal.sessions_in_range(first, last)
    bounds = session_bounds(cal, sessions)
    i0 = 0
    while i0 < len(bounds):   # the window starts at the first session with corpus minutes
        _, o, c = bounds[i0]
        a, b = np.searchsorted(t, [o, c])
        if b > a:
            break
        i0 += 1
    return bounds[i0:]


def bars_of(minutes: CorpusMinutes, sym: str, bounds: list, minute_from: int, forget: bool = False) -> tuple:
    """(daily frame indexed by session, minute frame indexed by UTC minute end) of one corpus symbol"""
    t, o, h, lo, c, v = minutes.arrays(sym)
    if forget:
        minutes._cache.pop(sym)
    rows, idx, parts = [], [], []
    prev = None
    for k, (s, so, sc) in enumerate(bounds):
        a, b = np.searchsorted(t, [so, sc])
        if b > a:
            rows.append((o[a], h[a:b].max(), lo[a:b].min(), c[b - 1], v[a:b].sum()))
            prev = c[b - 1]
            if k >= minute_from:
                parts.append(pd.DataFrame({"open": o[a:b], "high": h[a:b], "low": lo[a:b], "close": c[a:b],
                                           "volume": v[a:b]},
                                          index=pd.to_datetime(t[a:b] + 60, unit="s", utc=True)))
        elif prev is not None:   # [GAP-FILL]
            rows.append((prev, prev, prev, prev, 0.0))
        else:
            rows.append((np.nan,) * 4 + (0.0,))
        idx.append(s)
    daily = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(idx))
    daily = daily.bfill()
    minute = pd.concat(parts) if parts else pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    return daily, minute


def prepare_daily(bars_folder: Path, out: str) -> None:
    """[DAILY-FILE] the session bars bars_of() makes from the minutes of every corpus market, one npz for --daily"""
    from zipline.utils.calendar_utils import get_calendar
    cal, minutes = get_calendar(CALENDAR), CorpusMinutes(bars_folder)
    bounds = window(cal, minutes, "US500")
    got = {"_sessions": np.array([b[0].value for b in bounds])}
    for p in sorted(bars_folder.glob("*_1m.npz")):
        sym = p.stem.rsplit("_", 1)[0]
        got[sym] = bars_of(minutes, sym, bounds, len(bounds), True)[0].to_numpy()
    with open(out + ".part", "wb") as f:
        np.savez_compressed(f, **got)
    os.replace(out + ".part", out)
    print(f"{len(got) - 1} markets, {len(bounds)} sessions -> {out}")


class Frame:
    """the run frame: calendar, window, bundle"""

    def __init__(self, text: str, main: str, bars_folder: Path, more: str = ""):
        self.minutes = CorpusMinutes(bars_folder)
        self.available = available = {p.stem.rsplit("_", 1)[0] for p in bars_folder.glob("*_1m.npz")}
        self.main = main if main in available else "US500"
        self.assets, self.substituted, self.by_ticker = file_assets(text, self.main, available, more)
        self.cal = own_calendar([sym for name, sym in self.assets.values() if name not in self.substituted] if not REFERENCE else [])
        self.bounds = window(self.cal, self.minutes, self.main)
        self.minute_from = max(0, len(self.bounds) - ARGS.minute_sessions)
        self.ingested, self.shares, self.daily = False, [], None
        if ARGS.daily:      # [DAILY-FILE]
            self.daily = np.load(ARGS.daily)
            if self.daily["_sessions"].tolist() != [b[0].value for b in self.bounds]:
                self.daily = None      # another main market, another window
        if not REFERENCE and UNIVERSE_RX.search(text) and not OWN_UNIVERSE_RX.search(text):
            sids = {t: n for n, t in quantopian_names.SIDS.items()}
            by_name = {v[1]: k for k, v in self.assets.items() if v[0] == v[1]}
            for sym in shares_of(bars_folder, available):
                sid = by_name.get(sym) or sids.get(sym)
                if sid is None or (sid in self.assets and sym not in by_name):
                    sid = max([FIRST_SID, *self.assets]) + 1
                self.assets[sid], self.by_ticker[sym] = (sym, sym), sid
                self.shares.append(sid)

    def first(self, minute: bool, later: int = 0):
        return self.bounds[max(self.minute_from if minute else 0, later)][0]

    def missing(self, e: BaseException) -> int:
        """[START-LATER] sessions the corpus lacks in front of its first one for the history an algorithm asked for"""
        m = re.match(r"(\d{4}-\d\d-\d\d) 00:00:00 is not in DatetimeIndex", str(e))
        if hasattr(e, "sessions"):
            return e.sessions
        first = self.bounds[0][0]
        if not m or pd.Timestamp(m[1]) >= first:
            return 0
        return len(self.cal.sessions_in_range(pd.Timestamp(m[1]), first)) - 1

    def last(self):
        return self.bounds[-1][0]

    def find(self, x):
        """[PAGE-ASSETS] the asset of a ticker or number before any run"""
        from zipline.data import bundles
        from zipline.errors import SidsNotFound, SymbolNotFound
        name = f"SID{x}" if isinstance(x, int) else str(x)
        if not (x in self.assets if isinstance(x, int) else name in self.by_ticker):
            self.ask(SidsNotFound(sids=[x]) if isinstance(x, int) else SymbolNotFound(symbol=name))
        self.ingest(False)
        return bundles.load(BUNDLE).asset_finder.retrieve_asset(x if isinstance(x, int) else self.by_ticker[name])

    def ask(self, e: BaseException) -> bool:
        """[ASKED-SHARES] an asset the algorithm asked for and the run lacks: added, substituted where the corpus lacks it too"""
        asked = getattr(e, "kwargs", {})
        names = [str(asked["symbol"])] if "symbol" in asked else [f"SID{int(n)}" for n in asked.get("sids", ())]
        new = [n for n in names if n not in self.by_ticker]
        if not new or len(self.assets) + len(new) > MAX_ASSETS:
            return False
        for n in new:
            sid = int(n[3:]) if "sids" in asked else max([FIRST_SID, *self.assets]) + 1
            sym, sub = corpus_of(n, self.main, self.available)
            self.assets[sid], self.by_ticker[n] = (n, sym), sid
            if sub:
                self.substituted[n] = sym
        self.ingested = False
        return True

    def ingest(self, minutes: bool = True):
        if self.ingested and (self.ingested == "minute" or not minutes):
            return
        from zipline.data import bundles
        frame = self
        sessions = [b[0] for b in self.bounds]

        def ingest(environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
                   start_session, end_session, cache, show_progress, output_dir):
            daily, minute = {}, {}
            for sid, (_, sym) in frame.assets.items():
                if sym not in daily:
                    if not minutes and frame.daily is not None and sym in frame.daily.files:
                        daily[sym] = pd.DataFrame(frame.daily[sym], columns=["open", "high", "low", "close", "volume"],
                                                  index=pd.DatetimeIndex(sessions))
                        minute[sym] = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
                        continue
                    daily[sym], minute[sym] = bars_of(frame.minutes, sym, frame.bounds,
                                                      frame.minute_from if minutes else len(frame.bounds), len(frame.assets) > 60)
            sids = sorted(frame.assets)
            eq = pd.DataFrame({"symbol": [frame.assets[s][0] for s in sids],
                               "asset_name": [frame.assets[s][0] for s in sids],
                               "start_date": [sessions[0]] * len(sids), "end_date": [sessions[-1]] * len(sids),
                               "first_traded": [sessions[0]] * len(sids),
                               "auto_close_date": [sessions[-1] + pd.Timedelta(days=1)] * len(sids),
                               "exchange": ["NYSE"] * len(sids)}, index=sids)
            asset_db_writer.write(equities=eq, exchanges=pd.DataFrame(
                {"exchange": ["NYSE"], "canonical_name": ["NYSE"], "country_code": ["US"]}))
            daily_bar_writer.write(((s, daily[frame.assets[s][1]]) for s in sids), show_progress=False)
            minute_bar_writer.write(((s, minute[frame.assets[s][1]]) for s in sids), show_progress=False)
            adjustment_writer.write()

        lead = self.cal.sessions_in_range(sessions[0] - pd.Timedelta(days=LEAD_DAYS), sessions[0])
        bundles.register(BUNDLE, ingest, calendar_name=self.cal.name, start_session=lead[0],
                         end_session=sessions[-1], minutes_per_day=390 if self.cal.name == CALENDAR else 1440)
        bundles.ingest(BUNDLE, show_progress=False)
        self.ingested = "minute" if minutes else "daily"


# ---------------------------------------------------------------- trades and equity [ZIP-FILLS]

def fills_of(perf) -> list:
    """[(dt UTC Timestamp, sid, symbol, amount, price, commission)] of a performance frame"""
    comm, filled = {}, Counter()
    for day in perf["orders"] if "orders" in perf else []:
        for o in day or []:
            comm[o["id"]] = float(o.get("commission") or 0.0)
    txs = [x for day in (perf["transactions"] if "transactions" in perf else []) for x in (day or [])]
    for x in txs:
        filled[x["order_id"]] += abs(int(x["amount"]))
    out = []
    for x in txs:
        a = x["sid"]
        n = abs(int(x["amount"]))
        share = comm.get(x["order_id"], 0.0) * n / filled[x["order_id"]] if filled[x["order_id"]] else 0.0
        out.append((pd.Timestamp(x["dt"]), int(getattr(a, "sid", a)), str(getattr(a, "symbol", a)),
                    int(x["amount"]), float(x["price"]), share))
    out.sort(key=lambda f: f[0])
    return out


def trades_from_fills(fills: list) -> tuple:
    closed, cur = [], {}
    for dt, sid, sym, amount, price, comm in fills:
        left = amount
        while left != 0:
            t = cur.get(sid)
            if t is None:
                t = cur[sid] = {"open": dt, "asset": sym, "dir": 1 if left > 0 else -1, "pos": 0, "in_qty": 0,
                                "in_cost": 0.0, "out_qty": 0, "out_cost": 0.0, "comm": 0.0, "largest": 0, "cash": 0.0}
            same = (left > 0) == (t["dir"] > 0)
            step = left if same else (max(left, -t["pos"]) if left < 0 else min(left, -t["pos"]))
            part = abs(step) / abs(amount)
            t["comm"] += comm * part
            t["cash"] -= step * price
            t["pos"] += step
            if same:
                t["in_qty"] += abs(step)
                t["in_cost"] += abs(step) * price
            else:
                t["out_qty"] += abs(step)
                t["out_cost"] += abs(step) * price
            t["largest"] = max(t["largest"], abs(t["pos"]))
            left -= step
            if t["pos"] == 0:
                closed.append({"open": t["open"], "close": dt, "asset": sym, "dir": t["dir"],
                               "entry": t["in_cost"] / t["in_qty"], "exit": t["out_cost"] / t["out_qty"],
                               "net": t["cash"] - t["comm"], "comm": t["comm"], "largest": t["largest"],
                               "units": t["in_qty"]})
                del cur[sid]
    return closed, {k: v for k, v in cur.items() if v["pos"] != 0}


def collect(perf, res: dict) -> None:
    fills = fills_of(perf)
    closed, open_pos = trades_from_fills(fills)
    pv = perf["portfolio_value"].astype(float) if "portfolio_value" in perf else pd.Series(dtype=float)
    steps = pd.DatetimeIndex(perf.index)
    eq = pv.to_numpy()
    peak = np.maximum.accumulate(eq) if len(eq) else eq
    dd = peak - eq
    i = int(np.argmax(dd)) if len(dd) else 0
    statuses = {}
    for day in perf["orders"] if "orders" in perf else []:
        for o in day or []:
            statuses[o["id"]] = str(getattr(o.get("status"), "name", o.get("status")))
    res.update({
        "status": "ok", "trades": len(closed), "wins": sum(1 for t in closed if t["net"] > 0),
        "net": round(float(eq[-1]) - CAPITAL, 2) if len(eq) else 0.0,
        "closed_pnl": round(sum(t["net"] for t in closed), 2), "start_value": CAPITAL, "currency": "USD",
        "equity_dd": round(float(dd[i]), 2) if len(dd) else 0.0,
        "equity_dd_pct_start": round(float(dd[i]) / CAPITAL * 100, 2) if len(dd) else 0.0,
        "dd_at": str(steps[i]) if len(dd) else "", "steps": len(eq),
        "orders": dict(Counter(statuses.values())), "fills": len(fills),
        "open_at_end": len(open_pos)})
    if ARGS.equity and len(eq):
        res["_equity"] = (list(steps.tz_convert("UTC").tz_localize(None).to_pydatetime())
                          if steps.tz is not None else list(steps.to_pydatetime()), [float(x) for x in eq])
    if ARGS.trades:
        days = steps.tz_convert("UTC").tz_localize(None) if steps.tz is not None else steps
        day_of = lambda ts: int(days.searchsorted(ts.tz_convert("UTC").tz_localize(None).normalize()  # noqa: E731
                                                  if ts.tzinfo else ts.normalize()))
        ts = lambda x: str(x.tz_convert("UTC").tz_localize(None) if x.tzinfo else x)  # noqa: E731
        res["trade_list"] = [[ts(t["open"]), ts(t["close"]), t["asset"], round(t["entry"], 8), round(t["net"], 4),
                              day_of(t["close"]) - day_of(t["open"]), "long" if t["dir"] > 0 else "short",
                              int(t["largest"]), round(t["exit"], 8), round(t["comm"], 6), int(t["units"])]
                             for t in closed]


# ---------------------------------------------------------------- runs [ZIP-RUNS]

class Runner:
    def __init__(self, frame: Frame, real):
        self.frame = frame
        self.real = real
        self.results = []
        self.skipped = 0

    def run(self, mode: str, initialize, handle_data=None, before_trading_start=None, freq="daily", call=None):
        res = {"mode": mode, "status": "error", "data_frequency": freq}
        if call:
            res["file_call"] = call
        self.results.append(res)
        stage = "ingest"
        import zipline._protocol as protocol
        from zipline.errors import SidsNotFound, SymbolNotFound
        try:
            minute = freq == "minute"
            self.frame.ingest(minute)
            old_zipline.assets_are(sorted(self.frame.assets), self.frame.shares)
            stage = "run"
            seed_draws()
            later = self.frame.minute_from if minute else 0
            if not REFERENCE:
                before_trading_start, initialize = old_zipline.with_data(before_trading_start), old_zipline.with_context(initialize)
            for tries in range(MAX_TRIES):
                try:
                    with old_zipline.engine():
                        perf = self.real(start=self.frame.first(minute, later), end=self.frame.last(), initialize=initialize,
                                         capital_base=CAPITAL, handle_data=handle_data,
                                         before_trading_start=before_trading_start, analyze=None, data_frequency=freq,
                                         bundle=BUNDLE, trading_calendar=self.frame.cal, default_extension=False, extensions=())
                    break
                except LookupError as e:
                    short = self.frame.missing(e)
                    if not short or tries == MAX_TRIES - 1 or later + short > len(self.frame.bounds) - 20:
                        raise
                    later += short
                    res["start_moved"] = later
                except (SymbolNotFound, SidsNotFound) as e:
                    if REFERENCE or tries == MAX_TRIES - 1 or not self.frame.ask(e):
                        raise
                    self.frame.ingest(minute)
                    old_zipline.assets_are(sorted(self.frame.assets), self.frame.shares)
                except (pd.errors.IndexingError, AttributeError, KeyError) as e:
                    if REFERENCE or "Panel" in old_zipline.USED or not PANEL_RX.search(f"{type(e).__name__}: {e}"):
                        raise
                    old_zipline.old_panel(protocol.BarData)
            stage = "collect"
            collect(perf, res)
            return perf
        except BaseException as e:  # noqa: BLE001 - an algorithm may fail anywhere; the result says where
            if isinstance(e, KeyboardInterrupt):
                raise
            res.update(stage=stage, error=describe_exc(e))
            raise

    def wrapper(self):
        runner = self

        def run_algorithm(*args, **kwargs):
            bound = dict(zip(RUN_PARAMS, args))
            bound.update(kwargs)
            if len(runner.results) >= ARGS.max_runs:
                runner.skipped += 1
                return pd.DataFrame()
            freq = bound.get("data_frequency") or "daily"
            freq = freq if freq in ("daily", "minute") else "daily"
            call = {k: (v.__name__ if callable(v) and hasattr(v, "__name__") else str(v)[:80])
                    for k, v in bound.items() if k not in ("environ",)}
            return runner.run("main", bound.get("initialize"), bound.get("handle_data"),
                              bound.get("before_trading_start"), freq, call)

        run_algorithm.__signature__ = inspect.signature(self.real)
        return run_algorithm


def page_frequency(text: str, frame: Frame) -> str:
    """the calls of an algorithm nothing in the file runs"""
    if "safe_history(" in text and "def safe_history" not in text:
        return "daily"      # old_zipline.py [HARNESS]
    if MINUTE_RX.search(text):
        return "minute"
    page = "quantopian" in text or re.search("^ *(?:from|import) +blueshift", text, re.M)
    page = page or not re.search(r"^\s*(?:from|import)\s+zipline", text, re.M) or re.search(r"""['"]1m['"]""", text)
    return "minute" if page and not REFERENCE and len(frame.assets) <= MINUTE_ASSETS else "daily"


def by_statement(mod, names: dict, tree) -> list:
    """[BY-STATEMENT] the file again, one top-level statement at a time; [line, error] of each that failed"""
    space, lost = mod.__dict__, []
    space.update(names)

    def do(node):
        exec(compile(ast.Module([node], []), ARGS.file, "exec"), space)   # noqa: S102 - the file's own statement
    for node in tree.body:
        try:
            do(node)
        except BaseException as e:  # noqa: BLE001 - listed, the rest goes on
            if isinstance(e, KeyboardInterrupt):
                raise
            lost.append([node.lineno, f"{type(e).__name__}: {str(e)[:120]}"])
            if isinstance(node, (ast.Import, ast.ImportFrom)) and len(node.names) > 1:   # the names that are there
                for a in node.names:
                    one = ast.Import([a]) if isinstance(node, ast.Import) else ast.ImportFrom(node.module, [a], node.level)
                    try:
                        do(ast.copy_location(one, node))
                    except BaseException as e2:  # noqa: BLE001
                        if isinstance(e2, KeyboardInterrupt):
                            raise
    return lost


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir)  # [READABLE-SOURCE]
    if steps:
        out["source_steps"] = steps
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    os.environ["ZIPLINE_ROOT"] = os.path.join(run_dir, "zipline_root")
    text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
    main_sym = symbols_for(text)[0]
    bars_folder = Path(ARGS.bars)
    os.chdir(run_dir)
    from quantrolean_shims import compat
    compat.install(text)  # numpy 1 / pandas 1 names the algorithm may still use
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    import zipline
    out["zipline"] = getattr(zipline, "__version__", "")
    frame = Frame(text, main_sym, bars_folder, "\n".join(zipline_relatives.sources(modules)))
    out["assets"] = {str(k): v[0] for k, v in sorted(frame.assets.items())}
    out["corpus"] = {v[0]: v[1] for v in frame.assets.values()}
    out["calendar"] = frame.cal.name
    out["window"] = [str(frame.first(False)), str(frame.last()), len(frame.bounds), str(frame.first(True))]
    runner = Runner(frame, zipline.run_algorithm)
    wrapped = runner.wrapper()
    zipline.run_algorithm = wrapped
    try:
        import zipline.utils.run_algo as run_algo
        run_algo.run_algorithm = wrapped
    except ImportError:
        pass
    prices = Prices(BarSource(bars_folder, frame.main), timeframe_for(text), 20000, share_prices=not REFERENCE)
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)
    names = {}
    if not REFERENCE:
        old_zipline.install(lambda init, each, before, freq, call: wrapped(
            initialize=init, handle_data=each, before_trading_start=before, data_frequency=freq, algorithm=call["class"]), frame.find)
        names = {**old_zipline.script_names(), **python2.names()}
        zipline_relatives.install()
        PriceFiles(prices, [frame.main], run_dir, text).install()  # [PRICE-FILES]
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file, None)
    out["repo_modules"] = add_repo_modules(modules, finder)
    if ARGS.libs and not REFERENCE:      # a platform's library beside the algorithm imports like one of its own modules
        finder.roots.append(os.path.normcase(os.path.abspath(ARGS.libs)) + os.sep)
    if not REFERENCE:
        out["price_clients"] = clients.install(prices, text, *repo_sources(modules))
        oneprocess.install()
    real_stdout = sys.stdout
    sys.stdout = Captured(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = own_package(modules, relative_levels(text))
    mod.__dict__.update(names)  # [SCRIPT-NAMES]
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        seed_draws()
        if REFERENCE:
            spec.loader.exec_module(mod)
        else:
            exec(compile(python2.tree(text, "python2" in steps), ARGS.file, "exec"), mod.__dict__)   # noqa: S102 [PAGE-PYTHON2]
    except BaseException as e:  # noqa: BLE001 - the file's own main may fail; its algorithm may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
        if not REFERENCE and not runner.results and not isinstance(e, SyntaxError):
            mod = importlib.util.module_from_spec(spec)
            mod.__package__ = own_package(modules, relative_levels(text))
            sys.modules["__main__"] = mod
            out["left_out_statements"] = by_statement(mod, names, python2.tree(text, "python2" in steps))
    finally:
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    if not REFERENCE:
        old_zipline.loaded(mod.__dict__)
    init = getattr(mod, "initialize", None)
    if not runner.results and callable(init) and not isinstance(init, type):
        freq = page_frequency(text, frame)
        try:
            runner.run("own", init, getattr(mod, "handle_data", None), getattr(mod, "before_trading_start", None),
                       freq)
        except BaseException as e:  # noqa: BLE001 - recorded on its result
            if isinstance(e, KeyboardInterrupt):
                raise
    if not REFERENCE and not runner.results:      # [CLASS-RUNS]
        for cls in [c for c in vars(mod).values() if inspect.isclass(c) and c.__module__ == "__main__" and
                    callable(getattr(c, "initialize", None)) and callable(getattr(c, "handle_data", None))][:ARGS.max_runs]:
            try:
                own = cls()
                before = getattr(own, "before_trading_start", None)
                runner.run("class", own.initialize, own.handle_data, before if callable(before) else None,
                           page_frequency(text, frame), {"class": cls.__name__})
            except BaseException as e:  # noqa: BLE001 - recorded on its result, or as the reason nothing ran
                if isinstance(e, KeyboardInterrupt):
                    raise
                out.setdefault("class_errors", {})[cls.__name__] = describe_exc(e)
    out["placeholder_modules"], out["quiet_modules"] = finder.used, finder.quiet
    if old_zipline.USED:
        out["old_api"] = old_zipline.USED
    out["symbol"] = frame.main
    if runner.results:
        out["mode"] = runner.results[0]["mode"]
        out["results"] = runner.results
        out["status"] = "ok" if any(r["status"] == "ok" for r in runner.results) else "error"
        if runner.skipped:
            out["runs_skipped"] = runner.skipped
    elif "main_error" in out:
        out["stage"] = "import"
        out["error"] = out["main_error"]
    else:
        out["status"] = "no_strategy"
    if frame.substituted:
        out["substituted"] = frame.substituted
    out["sandbox"] = sandbox.events()
    out["stdout_dropped"] = getattr(sys.stdout, "dropped", 0)
    sys.stdout.flush()
    sys.stdout = real_stdout
    out["seconds"] = round(time.time() - t0, 2)
    flush_equity(run_dir, out.get("results"))
    Path(run_dir, "result.json").write_text(json.dumps(out, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--run-dir")
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-runs", type=int, default=4)
    ap.add_argument("--minute-sessions", type=int, default=63)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ap.add_argument("--daily", default=None, help="[DAILY-FILE] session bars made once by --prepare-daily")
    ap.add_argument("--prepare-daily", default=None)
    ARGS = ap.parse_args()
    if ARGS.prepare_daily:
        prepare_daily(Path(ARGS.bars), ARGS.prepare_daily)
    else:
        main()
