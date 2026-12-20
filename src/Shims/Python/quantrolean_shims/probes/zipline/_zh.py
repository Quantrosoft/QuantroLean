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
"""Shared helper of the zipline engine probes (spec05 on): a bundle of synthetic bars, written the way the corpus
worker run_zipline.py writes its bundle (XNYS, a lead of calendar days before the first bar, daily bars of the window,
minute bars of its last sessions), and a run_algorithm call with the worker's arguments.

A probe imports it after putting its own folder on sys.path:  sys.path.insert(0, os.path.dirname(__file__)).
argv: [probe, site of the engine, work folder]; env QL_ZIP_SITE [ZIP-SITE] goes after the engine's folder."""
import os
import sys

sys.path.insert(0, sys.argv[1])
if os.environ.get("QL_ZIP_SITE"):
    sys.path.insert(1, os.environ["QL_ZIP_SITE"])
WORK = sys.argv[2]
os.environ["ZIPLINE_ROOT"] = os.path.join(WORK, "zipline_root")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 60)
pd.set_option("display.max_rows", 400)

BUNDLE = "probe"
CAL = None
SESSIONS = []
MINUTE_FROM = 0


def lcg(seed: int):
    x = seed * 2654435761 % 4294967296 or 1
    while True:
        x = (1103515245 * x + 12345) % 2147483648
        yield x / 2147483648.0


def synthetic(sid: int, sessions, cal, minute_sessions: int, base: float = 100.0, vol_lo: int = 50,
              vol_hi: int = 4000, zero_every: int = 0):
    """(daily frame by session, minute frame by UTC minute end) of a deterministic walk on a 0.01 grid"""
    r = lcg(sid * 7919 + int(base * 100))
    px = base
    rows, parts = [], []
    first_minute = len(sessions) - minute_sessions
    for k, s in enumerate(sessions):
        o, c = cal.session_open(s), cal.session_close(s)
        mins = pd.date_range(o, c, freq="1min", inclusive="left")
        op, hi, lo, cl, vo = [], [], [], [], []
        for j, _ in enumerate(mins):
            a = round(px, 2)
            px = max(1.0, px + round((next(r) - 0.5) * base * 0.004, 2))
            b = round(px, 2)
            h = round(max(a, b) + round(next(r) * base * 0.001, 2), 2)
            lw = round(min(a, b) - round(next(r) * base * 0.001, 2), 2)
            v = 0 if zero_every and j % zero_every == zero_every - 1 else int(vol_lo + next(r) * (vol_hi - vol_lo))
            op.append(a), hi.append(h), lo.append(lw), cl.append(b), vo.append(v)
        rows.append((op[0], max(hi), min(lo), cl[-1], float(sum(vo))))
        if k >= first_minute:
            parts.append(pd.DataFrame({"open": op, "high": hi, "low": lo, "close": cl, "volume": [float(v) for v in vo]},
                                      index=mins + pd.Timedelta(minutes=1)))
    daily = pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"], index=pd.DatetimeIndex(sessions))
    minute = pd.concat(parts) if parts else pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    return daily, minute


def setup(assets=None, start="2024-01-02", end="2024-03-28", minute_sessions=5, lead_days=1100, calendar="XNYS",
          bases=None, zero_every=0, vol=(50, 4000), transform=None, lives=None):
    """ingest the probe bundle; assets {sid: symbol}; transform(sid, daily, minute) -> (daily, minute) edits the
    synthetic frames; lives {sid: (first, last)} session indexes of an asset that lives shorter than the window (its
    bars and its dates are cut to them); returns the list of sessions"""
    global CAL, SESSIONS, MINUTE_FROM
    from zipline.data import bundles
    from zipline.utils.calendar_utils import get_calendar
    assets = assets or {1: "AAA"}
    bases = bases or {}
    CAL = get_calendar(calendar)
    SESSIONS = list(CAL.sessions_in_range(pd.Timestamp(start), pd.Timestamp(end)))
    MINUTE_FROM = len(SESSIONS) - minute_sessions
    sessions = SESSIONS

    def ingest(environ, asset_db_writer, minute_bar_writer, daily_bar_writer, adjustment_writer, calendar,
               start_session, end_session, cache, show_progress, output_dir):
        data = {sid: synthetic(sid, sessions, CAL, minute_sessions, bases.get(sid, 100.0 + 10 * sid),
                               vol[0], vol[1], zero_every) for sid in assets}
        if transform is not None:
            data = {sid: transform(sid, *data[sid]) for sid in data}
        life = {sid: (sessions[a], sessions[b]) for sid, (a, b) in (lives or {}).items()}
        for sid, (a, b) in life.items():
            d, m = data[sid]
            data[sid] = (d.loc[a:b], m.loc[CAL.session_open(a):CAL.session_close(b) + pd.Timedelta(minutes=1)])
        sids = sorted(assets)
        first = [life.get(s, (sessions[0], sessions[-1]))[0] for s in sids]
        last = [life.get(s, (sessions[0], sessions[-1]))[1] for s in sids]
        eq = pd.DataFrame({"symbol": [assets[s] for s in sids], "asset_name": [assets[s] for s in sids],
                           "start_date": first, "end_date": last, "first_traded": first,
                           "auto_close_date": [x + pd.Timedelta(days=1) for x in last],
                           "exchange": ["NYSE"] * len(sids)}, index=sids)
        asset_db_writer.write(equities=eq, exchanges=pd.DataFrame(
            {"exchange": ["NYSE"], "canonical_name": ["NYSE"], "country_code": ["US"]}))
        daily_bar_writer.write(((s, data[s][0]) for s in sids), show_progress=False)
        minute_bar_writer.write(((s, data[s][1]) for s in sids if len(data[s][1])), show_progress=False)
        adjustment_writer.write()

    lead = CAL.sessions_in_range(sessions[0] - pd.Timedelta(days=lead_days), sessions[0])
    bundles.register(BUNDLE, ingest, calendar_name=calendar, start_session=lead[0], end_session=sessions[-1],
                     minutes_per_day=390)
    bundles.ingest(BUNDLE, show_progress=False)
    return sessions


def run(initialize, handle_data=None, before_trading_start=None, freq="daily", start=None, end=None,
        capital=100_000, analyze=None, **kw):
    import zipline
    start = start if start is not None else (SESSIONS[MINUTE_FROM] if freq == "minute" else SESSIONS[0])
    end = end if end is not None else SESSIONS[-1]
    return zipline.run_algorithm(start=start, end=end, initialize=initialize, capital_base=capital,
                                 handle_data=handle_data, before_trading_start=before_trading_start,
                                 analyze=analyze, data_frequency=freq, bundle=BUNDLE, trading_calendar=CAL,
                                 default_extension=False, extensions=(), **kw)


def show(label, fn):
    """print label -> value (or the exception's type and message)"""
    try:
        v = fn()
    except Exception as e:  # noqa: BLE001 - the outcome is the probe's subject
        v = f"! {type(e).__name__}: {str(e)[:300]}"
    print(label, "->", v if isinstance(v, str) else repr(v))


def guarded(fn):
    """fn() or None; an exception is printed as its type and message only (no traceback: the engine's source
    lines must not reach the output)"""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        print("! raised", type(e).__name__, str(e)[:300])
        return None


def fmt(v):
    """a stable text of a value: floats with 10 significant digits, timestamps as text"""
    if isinstance(v, (float, np.floating)):
        return "nan" if v != v else f"{float(v):.10g}"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(fmt(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {fmt(v[k])}" for k in sorted(v, key=str)) + "}"
    return str(v)


def show_perf(perf, columns=None, rows=None):
    """the performance frame: columns, index, and each column's values (orders / transactions / positions as dicts)"""
    print("perf columns:", sorted(perf.columns))
    print("perf index:", perf.index.dtype, perf.index.name, list(perf.index[:2]), len(perf.index))
    print("perf dtypes:", {c: str(perf[c].dtype) for c in sorted(perf.columns)})
    cols = columns or sorted(perf.columns)
    idx = list(range(len(perf))) if rows is None else rows
    for c in cols:
        if c not in perf:
            print("col", c, "absent")
            continue
        for i in idx:
            v = perf[c].iloc[i]
            if isinstance(v, list):
                v = [fmt(x) for x in v]
            print("col", c, i, fmt(v) if not isinstance(v, list) else v)


def show_ledger(perf, label=""):
    """per row: index, cash, portfolio value, positions, orders, transactions - compact"""
    for i in range(len(perf)):
        row = perf.iloc[i]
        pos = [(int(getattr(p["sid"], "sid", p["sid"])), p["amount"], fmt(p["cost_basis"]), fmt(p["last_sale_price"]))
               for p in row["positions"]]
        ords = [(o["amount"], o["filled"], fmt(o["commission"]), str(o["status"]), fmt(o["limit"]), fmt(o["stop"]),
                 o["limit_reached"], o["stop_reached"], str(o["dt"])[5:16], str(o["created"])[5:16], o["reason"])
                for o in row["orders"]]
        txs = [(x["amount"], fmt(x["price"]), str(x["dt"])[5:16], x["commission"]) for x in row["transactions"]]
        print(label, i, str(perf.index[i])[:16], "cash", fmt(row["ending_cash"]), "pv", fmt(row["portfolio_value"]),
              "pos", pos, "ord", ords, "tx", txs)
