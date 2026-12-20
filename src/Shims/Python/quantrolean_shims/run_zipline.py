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

Modules the file imports that this environment lacks become placeholders (runner_common), as in the other runners."""
from __future__ import annotations

import argparse
import importlib.util
import inspect
import io
import json
import os
import re
import sys
import time
import traceback
import types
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

from quantrolean_shims import sandbox  # noqa: E402
from quantrolean_shims.bars import BarSource, default_folder  # noqa: E402
from quantrolean_shims.runner_common import (add_libs, add_repo_modules, flush_equity, install_missing_finder,  # noqa: E402
                                             preload, repo_modules, repo_sources, seed_draws, source_spec,
                                             symbols_for, utf8_output)
from quantrolean_shims.standins import Prices, ccxt_module, timeframe_for, yfinance_module  # noqa: E402

OWN_PACKAGES = ("zipline", "quantrolean_shims", "yfinance", "ccxt")
CAPITAL = 100_000
BUNDLE = "quantrolean"
CALENDAR = "XNYS"
LEAD_DAYS = 1100   # [ZIP-LEAD] the bundle's calendar starts this many days before its first bar
MAX_ASSETS = 16
FIRST_SID = 100_000
KNOWN_SIDS = {"SPY": 8554, "AAPL": 24}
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
    t = ticker.upper().replace("-", "").replace("/", "").replace("_", "")
    for sym, roots in list(INDEX_ROOTS.items()) + list(OTHER_ROOTS.items()):
        if t in roots or ticker.upper() in roots:
            if sym in available:
                return sym, False
    if t in available:
        return t, False
    return main, True


def file_assets(text: str, main: str, available: set) -> tuple:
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


def bars_of(minutes: CorpusMinutes, sym: str, bounds: list, minute_from: int) -> tuple:
    """(daily frame indexed by session, minute frame indexed by UTC minute end) of one corpus symbol"""
    t, o, h, lo, c, v = minutes.arrays(sym)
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


class Frame:
    """the run frame: calendar, window, bundle"""

    def __init__(self, text: str, main: str, bars_folder: Path):
        from zipline.utils.calendar_utils import get_calendar
        self.cal = get_calendar(CALENDAR)
        self.minutes = CorpusMinutes(bars_folder)
        available = {p.stem.rsplit("_", 1)[0] for p in bars_folder.glob("*_1m.npz")}
        self.main = main if main in available else "US500"
        self.assets, self.substituted, self.by_ticker = file_assets(text, self.main, available)
        self.bounds = window(self.cal, self.minutes, self.main)
        self.minute_from = max(0, len(self.bounds) - ARGS.minute_sessions)
        self.ingested = False

    def first(self, minute: bool):
        return self.bounds[self.minute_from if minute else 0][0]

    def last(self):
        return self.bounds[-1][0]

    def ingest(self):
        if self.ingested:
            return
        from zipline.data import bundles
        frame = self
        sessions = [b[0] for b in self.bounds]

        def ingest(environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
                   start_session, end_session, cache, show_progress, output_dir):
            daily, minute = {}, {}
            for sid, (_, sym) in frame.assets.items():
                if sym not in daily:
                    daily[sym], minute[sym] = bars_of(frame.minutes, sym, frame.bounds, frame.minute_from)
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
        bundles.register(BUNDLE, ingest, calendar_name=CALENDAR, start_session=lead[0],
                         end_session=sessions[-1], minutes_per_day=390)
        bundles.ingest(BUNDLE, show_progress=False)
        self.ingested = True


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
        try:
            self.frame.ingest()
            stage = "run"
            minute = freq == "minute"
            seed_draws()
            perf = self.real(start=self.frame.first(minute), end=self.frame.last(), initialize=initialize,
                             capital_base=CAPITAL, handle_data=handle_data, before_trading_start=before_trading_start,
                             analyze=None, data_frequency=freq, bundle=BUNDLE, trading_calendar=self.frame.cal,
                             default_extension=False, extensions=())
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


class _Capped(io.TextIOBase):
    """stdout into a file, at most `cap` characters (the rest counted)"""

    def __init__(self, path: Path, cap: int):
        self.f = open(path, "w", encoding="utf-8", errors="replace")
        self.cap, self.n, self.dropped = cap, 0, 0

    def write(self, s):
        if self.n < self.cap:
            self.f.write(s[: self.cap - self.n])
        self.dropped += max(0, len(s) - max(0, self.cap - self.n))
        self.n += len(s)
        return len(s)

    def flush(self):
        self.f.flush()


def own_package(folder: str | None) -> str:
    """three nested synthetic packages for the file's relative imports (as run_nautilus [RELATIVE-IMPORTS])"""
    names = ["_ql_file0", "_ql_file0._ql_file1", "_ql_file0._ql_file1._ql_file2"]
    for i, name in enumerate(names):
        pkg = types.ModuleType(name)
        pkg.__path__ = [folder] if folder and i == len(names) - 1 else []
        pkg.__package__ = name
        sys.modules[name] = pkg
    return names[-1]


def main():
    out = {"file": ARGS.file, "status": "error", "engine": "reference" if REFERENCE else "shim"}
    run_dir = os.path.abspath(ARGS.run_dir)
    os.makedirs(run_dir, exist_ok=True)
    utf8_output()
    os.environ["TEMP"] = os.environ["TMP"] = run_dir
    os.environ["ZIPLINE_ROOT"] = os.path.join(run_dir, "zipline_root")
    text = Path(ARGS.file).read_text(encoding="utf-8", errors="replace")
    main_sym = symbols_for(text)[0]
    bars_folder = Path(ARGS.bars)
    os.chdir(run_dir)
    add_libs(ARGS.libs)
    preload(text, OWN_PACKAGES)
    modules = repo_modules(ARGS.modules, ARGS.file)
    for source in repo_sources(modules):
        preload(source, OWN_PACKAGES)
    import zipline
    out["zipline"] = getattr(zipline, "__version__", "")
    frame = Frame(text, main_sym, bars_folder)
    out["assets"] = {str(k): v[0] for k, v in sorted(frame.assets.items())}
    out["corpus"] = {v[0]: v[1] for v in frame.assets.values()}
    out["window"] = [str(frame.first(False)), str(frame.last()), len(frame.bounds), str(frame.first(True))]
    runner = Runner(frame, zipline.run_algorithm)
    wrapped = runner.wrapper()
    zipline.run_algorithm = wrapped
    try:
        import zipline.utils.run_algo as run_algo
        run_algo.run_algorithm = wrapped
    except ImportError:
        pass
    prices = Prices(BarSource(bars_folder, frame.main), timeframe_for(text), 20000)
    sys.modules["yfinance"] = yfinance_module(prices)
    sys.modules["ccxt"] = ccxt_module(prices)
    sandbox.install(run_dir)
    finder = install_missing_finder(ARGS.file, None)
    out["repo_modules"] = add_repo_modules(modules, finder)
    real_stdout = sys.stdout
    sys.stdout = _Capped(Path(run_dir) / "stdout.txt", 2_000_000)
    sys.stdin = io.StringIO("")
    t0 = time.time()
    spec = source_spec("__main__", ARGS.file)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = own_package(modules)
    argv, worker_main = sys.argv, sys.modules["__main__"]
    sys.argv = [ARGS.file]
    sys.modules["__main__"] = mod
    try:
        seed_draws()
        spec.loader.exec_module(mod)
    except BaseException as e:  # noqa: BLE001 - the file's own main may fail; its algorithm may still run
        if isinstance(e, KeyboardInterrupt):
            raise
        out["main_error"] = describe_exc(e)
    finally:
        sys.argv = argv
        sys.modules["__main__"] = worker_main
    init = getattr(mod, "initialize", None)
    if not runner.results and callable(init) and not isinstance(init, type):
        freq = "minute" if MINUTE_RX.search(text) else "daily"
        try:
            runner.run("own", init, getattr(mod, "handle_data", None), getattr(mod, "before_trading_start", None),
                       freq)
        except BaseException as e:  # noqa: BLE001 - recorded on its result
            if isinstance(e, KeyboardInterrupt):
                raise
    out["placeholder_modules"] = finder.used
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
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--max-runs", type=int, default=4)
    ap.add_argument("--minute-sessions", type=int, default=63)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--libs", default=None)
    ARGS = ap.parse_args()
    main()
