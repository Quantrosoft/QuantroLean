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
"""What a Python program with a backtest of its own held on each bar, read off its tables.

Such a program needs no engine: it loads prices into a table, writes a signal or a position into a column and multiplies it with the
returns, or walks over the rows and keeps a list of its trades. `held(frame, bars)` finds the position in a table, `listed(rows, bars)`
the trades in a list; both give the position held over each bar of the market, from its open on.

- [ROWS] A row belongs to the bar whose close it shows; a table without prices is matched by its time stamps, or by its length.
- [COARSER] A table of weeks or months the program made of its bars: a row belongs to the last bar before the next one; what is decided at its
  close is held until the close of the row that follows.
- [CHECKED] A column that is the program's position is known by its result: another column is that position times a return, of the same row or
  of a row before. The return may be close to close, open to open, of this bar or of the next one, as a part, a logarithm or in points: which
  one it is says over which bar the position was held. Open to close of one bar: bought at the open, sold at the close ("day"). Without such
  a column a table is read by the names of its columns ("named"): a state is held from the bar after the one that shows it.
- [LOOSE] position = signal.shift(1) outside of any table: series, arrays and lists of one length and one scope make a table (loose()).
- [EVENTS] A column that is mostly 0 with a few 1 and -1 is orders, not a state: each one holds until the next.
- [DIFFERENCE] signals["positions"] = signals["signal"].diff() is no position, the column it was made from is.
- [OWN-PRICE] A listed trade at the close of its bar is filled at the next open. One inside of its bar, at a level, keeps its price
  ("inside"); one outside of every bar near it is no trade of this market.

The caller decides whether a position held over a bar could be known at its open (run_plain.py, [CUT-TEST])."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PLACE = re.compile(r"(?i)pos(?:ition|itions|n)?(?![a-z])|signal|\bsig\b|hold|regime|side|direction|state|stance|invested|in_?market|in_?trade|exposure|weight|leverage|trade_?dir|long_?short|entry|entries|action|decision|"
                   r"buy|sell|crossover|predict|forecast|\bcall\b|trend")
NO_PLACE = re.compile(r"(?i)(?:^|[ _])(?:n|num|max|min|total|count|price|bb|bollinger|band|target|future|label|vol|volatility)_|macd_?signal|signal_?line|_line$")      # counts, places in a band, lines of an indicator
GAIN = re.compile(r"(?i)ret|pnl|p&l|profit|strat|perf|gain|p_l|system|algo")
CLOSE = re.compile(r"(?i)^price |^(?:adj[ _.]?)?close(?:[ _]?price)?$|^price$|^last$|^c$|adj_?close|close")
STATE = re.compile(r"(?i)pos(?:ition|itions)?(?![a-z])|hold|regime|stance|invested|in_?market|in_?trade|exposure|weight")
LEAST = 60


@dataclass
class Bars:
    """one market: the start of each bar (seconds), its prices; scale: what the program's prices were divided by"""
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    scale: float = 1.0


@dataclass
class Found:
    """a position: hold[k] units held from the open of bar k to the open of bar k + 1"""
    name: str
    hold: np.ndarray
    how: str
    lag: int = 1
    first: int = 0
    last: int = 0
    fills: list = field(default_factory=list)      # of a list of trades: (bar, signed units, price or nan = the open)


def numbers(col) -> np.ndarray | None:
    """a column as numbers; words of buying and selling as 1 and -1"""
    try:
        if col.dtype == bool or col.dtype.kind in "iufb":
            return col.to_numpy(dtype=float, na_value=np.nan)
        if isinstance(col.dtype, pd.CategoricalDtype) or col.dtype == object or str(col.dtype).startswith(("str", "boolean", "Int", "Float")):
            told = col.dropna()
            if not len(told):
                return None
            if all(isinstance(x, (bool, np.bool_, int, float, np.integer, np.floating)) for x in told.iloc[:200]):
                return pd.to_numeric(col, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
            words = told.astype(str).str.strip().str.lower()
            if len(words.unique()) > 8:
                return None
            out = col.map(lambda x: side_of(x) if isinstance(x, str) else 0.0 if x is None or x != x else float(x) if isinstance(x, (int, float)) else np.nan)
            out = out.to_numpy(dtype=float, na_value=np.nan)
            return out if np.nansum(np.abs(out)) else None
    except (TypeError, ValueError):
        return None
    return None


def side_of(word) -> float:
    w = str(word).strip().lower()
    if re.search(r"cover|exit[ _]?short|close[ _]?short", w):
        return 1.0
    if re.search(r"exit|close|flat|hold|none|neutral|no[ _]|wait|cash", w):
        return 0.0
    if re.search(r"short|sell|bear|down|put", w):
        return -1.0
    if re.search(r"long|buy|bull|up|call", w):
        return 1.0
    return 0.0


def times(index) -> np.ndarray | None:
    """time stamps in seconds, or None"""
    try:
        d = pd.DatetimeIndex(index if isinstance(index, pd.DatetimeIndex) else pd.to_datetime(index, errors="raise", utc=True))
    except (TypeError, ValueError, OverflowError):
        return None
    if d.isna().any():
        return None
    if d.tz is not None:
        d = d.tz_convert("UTC").tz_localize(None)
    return d.as_unit("s").asi8


def flat_name(c) -> str:
    return " ".join(str(x) for x in c if str(x)) if isinstance(c, tuple) else str(c)


def rows(frame: pd.DataFrame, b: Bars, sure: bool = False) -> np.ndarray | None:
    """[ROWS] the bar of each row, or None; sure: only by its prices (a program with several tickers)"""
    n = len(frame)
    if n < LEAST or n > len(b.c) * 1.5 + 5:
        return None
    stamps = times(frame.index) if isinstance(frame.index, pd.DatetimeIndex) else None
    timed = by_time(stamps, b, 0.85) if stamps is not None else None
    for x in _prices(frame):
        at = _by_close(x, b)
        if at is not None:
            return at
        if timed is not None:         # every weekday of a calendar, holidays filled up
            ok = (timed >= 0) & np.isfinite(x)
            if ok.sum() >= LEAST and np.isclose(b.c[timed[ok]] / b.scale, x[ok], rtol=1e-6, atol=0).mean() > 0.97:
                return timed
    if sure:
        return None
    if stamps is None:
        for name in frame.columns:
            if re.search(r"(?i)^(?:date|time|datetime|timestamp|open_?time|ts|index|day)$", flat_name(name)) and isinstance(frame[name], pd.Series):
                col = frame[name]
                if col.dtype.kind == "M" or col.dtype == object or str(col.dtype).startswith("datetime"):
                    stamps = times(col)
                    break
    if stamps is not None:
        return by_time(stamps, b)
    if n == len(b.c):
        return np.arange(n)
    if frame.index.dtype.kind == "i" and frame.index.is_monotonic_increasing and frame.index.is_unique and frame.index[0] >= 0 and frame.index[-1] == len(b.c) - 1:
        return frame.index.to_numpy()                       # dropna() left the numbers of the rows
    return None


def _prices(frame) -> list:
    """the columns that may be the close: those with the name of one first, then all others that are no counts and no rates"""
    named, more = [], []
    for name in list(frame.columns)[:80]:
        if isinstance(frame[name], pd.Series) and frame[name].dtype.kind == "f":
            x = frame[name].to_numpy()
            (named if CLOSE.search(flat_name(name).split(" ")[0]) or CLOSE.search(flat_name(name)) else more).append(x)
    return named + more


def coarser(frame: pd.DataFrame, b: Bars) -> np.ndarray | None:
    """[COARSER] the last bar of each row of a table of longer periods, or None"""
    stamps = times(frame.index) if isinstance(frame.index, pd.DatetimeIndex) else None
    if stamps is None or not 24 <= len(stamps) < len(b.c) / 2.5:
        return None
    far = np.diff(stamps)
    if (far <= 0).any() or np.mean(np.abs(far / np.median(far) - 1) > 0.6) > 0.1:            # rows picked out: only the days of a signal
        return None
    for k in (np.searchsorted(b.t, stamps + 86399, "right") - 1, np.searchsorted(b.t, np.r_[stamps[1:], b.t[-1] + 1], "left") - 1, np.searchsorted(b.t, stamps, "left")):
        k = np.clip(k, 0, len(b.t) - 1)
        if (np.diff(k) <= 0).mean() > 0.05:
            continue
        for x in _prices(frame):
            ok = np.isfinite(x)
            if ok.sum() >= 24 and np.isclose(b.c[k[ok]] / b.scale, x[ok], rtol=1e-6, atol=0).mean() > 0.95:
                return k
    return None


def by_time(stamps: np.ndarray, b: Bars, most: float = 0.97) -> np.ndarray | None:
    """rows by their time stamps, also where the program wrote them in another zone"""
    if len(stamps) < 2 or (np.diff(stamps) <= 0).any() or len(stamps) < 0.7 * np.count_nonzero((b.t >= stamps[0]) & (b.t <= stamps[-1])):
        return None
    for off in (0, 14400, 18000, -3600, -7200, 28800, -28800, 19800, -19800):
        k = np.searchsorted(b.t, stamps + off)
        ok = (k < len(b.t)) & (b.t[np.minimum(k, len(b.t) - 1)] == stamps + off)
        if len(ok) and ok.mean() > most:
            return np.where(ok, k, -1)
    return None


def _by_close(x, b: Bars) -> np.ndarray | None:
    if x is None:
        return None
    n, c = len(x), b.c / b.scale
    good = np.flatnonzero(np.isfinite(x))
    if len(good) < LEAST:
        return None
    i0 = good[0]
    for k in np.flatnonzero(np.isclose(c, x[i0], rtol=1e-6, atol=0))[:50]:
        at = np.arange(n) + (k - i0)
        inside = (at >= 0) & (at < len(c))
        if inside.mean() > 0.9:
            d = np.isclose(c[np.clip(at, 0, len(c) - 1)], x, rtol=1e-6, atol=0) & inside
            if d[good].mean() > 0.97:
                return np.where(inside, at, -1)
    return None


def is_state(p) -> bool:
    """a state keeps its value for a while; orders come one bar at a time"""
    v = np.nan_to_num(p)
    on = v != 0
    if not on.any():
        return False
    runs = np.count_nonzero(np.diff(np.r_[0, on.astype(int)]) == 1)
    return on.sum() / max(runs, 1) >= 1.6 or on.mean() > 0.5


def events(p, short=True) -> np.ndarray:
    """[EVENTS] orders into the state they make; in a program that never goes short a -1 only closes"""
    v = np.nan_to_num(p)
    s = pd.Series(np.where(v != 0, np.sign(v), np.nan)).ffill().fillna(0.0).to_numpy()
    return s if short else np.maximum(s, 0.0)


def held(frame: pd.DataFrame, b: Bars, short: bool = True, sure: bool = False) -> Found | None:
    """the position of a table, or None"""
    if not isinstance(frame.columns, (pd.Index, pd.MultiIndex)) or not frame.columns.is_unique or len(frame.columns) > 400:
        return None
    cols = {}
    for c in frame.columns:
        name = flat_name(c)
        if PLACE.search(name) or GAIN.search(name):
            v = numbers(frame[c])
            if v is not None and np.isfinite(v).sum() >= LEAST // 2:
                cols[name] = v
    places = {k: v for k, v in cols.items() if PLACE.search(k) and _small(v)}
    if not places:
        return None
    at, last = rows(frame, b, sure), None
    if at is None:
        last = coarser(frame, b)
        if last is None:
            return None
        at, own = np.arange(len(last)), b
        b = Bars(b.t[last], np.r_[b.o[:1], b.c[last[:-1]]], b.h[last], b.l[last], b.c[last], b.scale)       # a bar of the table: from close to close
    ok = at >= 0
    if not ok.any() or ok.sum() < 0.7 * (at[ok].max() - at[ok].min() + 1):
        return None
    f = _position(places, cols, at, ok, b, short)
    if f is None:
        return None
    if last is not None:
        long = Found(f.name, np.zeros(len(own.c)), f.how.replace(" day", ""), f.lag)
        for i, k in enumerate(last):
            long.hold[(last[i - 1] if i else -1) + 1:k + 1] = f.hold[i]
        long.first, long.last = int(last[0]), int(last[-1])
        return long
    return f


def _position(places, cols, at, ok, b, short) -> Found | None:
    for q, d in ((q, w - np.r_[np.nan, w[:-1]]) for q, w in list(places.items())):     # [DIFFERENCE]
        for k in list(places):
            if k != q and len(places) > 1 and np.mean(np.isclose(np.nan_to_num(places[k]), np.nan_to_num(d))) > 0.995 and np.nansum(np.abs(d)) > 0:
                places.pop(k)
    best = _checked(places, {k: v for k, v in cols.items() if GAIN.search(k)}, returns(at, ok, b))
    if best:
        name, lag, day = best
        f = _hold(name, places[name], lag, at, ok, len(b.c), "checked")
        return by_day(f, b) if day else f
    places = {k: v for k, v in places.items() if not NO_PLACE.search(k) and len(u := np.unique(v[np.isfinite(v)])) <= 5 and (u == np.round(u)).all()}
    if not places:
        return None
    order = sorted(places, key=lambda k: (not STATE.search(k), bool(re.search(r"(?i)buy|sell|entry|entries", k)), -list(places).index(k)))
    pair = _pair(places, short)
    name = order[0]
    if pair is not None and not STATE.search(name):
        return _hold(pair[0], pair[1], 1, at, ok, len(b.c), "named")
    v = places[name]
    if not is_state(v):
        v = events(v, short)
    shifted = any(np.mean(np.isclose(np.nan_to_num(v[1:]), np.nan_to_num(w[:-1]))) > 0.998 for k, w in places.items() if k != name)
    return _hold(name, v, 0 if shifted else 1, at, ok, len(b.c), "named")


def _small(v) -> bool:
    """values of a position: few and small, or weights"""
    x = v[np.isfinite(v)]
    if not len(x) or not np.abs(x).max() > 0:
        return False
    u = np.unique(x)
    return len(u) <= 12 and np.abs(u).max() <= 10 or np.abs(x).max() <= 5 and np.abs(x).mean() > 0.02


def _pair(places, short) -> tuple | None:
    """a column of buys and one of sells"""
    b = next((k for k in places if re.search(r"(?i)buy|long|entry|entries|bull", k) and not re.search(r"(?i)sell|short|exit", k)), None)
    s = next((k for k in places if re.search(r"(?i)sell|short|exit|bear", k) and not re.search(r"(?i)buy|long", k)), None)
    if b is None or s is None:
        return None
    up, dn = np.nan_to_num(places[b]) > 0, np.nan_to_num(places[s]) != 0
    if not up.any() or not dn.any():
        return None
    v = np.where(up, 1.0, np.where(dn, -1.0, np.nan))
    v = pd.Series(v).ffill().fillna(0.0).to_numpy()
    return b + "/" + s, v if short else np.maximum(v, 0.0)


def returns(at, ok, b: Bars) -> list:
    """[(the return of each row, how many bars after the row's own it was earned, only from the open to the close)]"""
    n, out = len(b.c), []
    o, c = b.o / b.scale, b.c / b.scale
    before, after = np.maximum(np.arange(n) - 1, 0), np.minimum(np.arange(n) + 1, n - 1)
    for x, y, late, day in ((c[before], c, 0, False), (c, c[after], 1, False), (o, o[after], 0, False), (o[before], o, -1, False), (o, c, 0, True)):
        for r in (y / x - 1, np.log(y / x), y - x):
            q = np.full(len(at), np.nan)
            q[ok] = np.where(x == y, np.nan, r)[at[ok]]
            out.append((q, late, day))
    return out


def _checked(places, gains, kinds) -> tuple | None:
    """[CHECKED] (name, bars before, day) of the position whose product with a return is one of the results. Where a position stays the same
    the product says that it is the position; the rows on which it changes, where costs may come off, say of which row it was."""
    top = None
    for g in gains.values():
        for k, p in places.items():
            if np.nanstd(p) == 0:
                continue
            q = [p, np.r_[np.nan, p[:-1]], np.r_[np.nan, np.nan, p[:-2]]]
            still = (q[0] == q[1]) & (q[1] == q[2])
            for r, late, day in kinds:
                fine = np.isfinite(g) & np.isfinite(r) & (r != 0)
                ok, none = fine & still & (p != 0), fine & still & (p == 0)
                if ok.sum() < (5 if len(p) < 200 else 10):
                    continue
                size = np.median(g[ok] / (p[ok] * r[ok]))                       # in percent, of 10000 ...
                if not size > 0:
                    continue
                part = np.abs(size * r) * 2e-3 + 1e-9
                if none.sum() > 9 and np.mean(np.abs(g[none]) <= part[none]) < 0.9:      # the return of the market itself
                    continue
                same = np.mean(np.abs(g[ok] - size * p[ok] * r[ok]) <= part[ok])
                if same < 0.95 or top is not None and same <= top[3]:
                    continue
                moves = fine & ~still & np.isfinite(q[2])
                off = [np.mean(np.abs(g[moves] - size * x[moves] * r[moves])) if moves.any() else 0.0 for x in q]
                top = (k, (int(np.argmin(off)) if moves.any() else 1) + late, day, same)
    return top[:3] if top else None


def by_day(f: Found, b: Bars) -> Found:
    """held from the open to the close of each bar, not over the night"""
    f.fills = [x for k in np.flatnonzero(f.hold) for x in ((int(k), f.hold[k], np.nan), (int(k), -f.hold[k], b.c[k]))]
    f.how = "checked day"
    return f


def loose(names: dict) -> list:
    """[LOOSE] tables of the series, arrays and lists of a scope that say a position or a result, with its table of prices or its closes"""
    said = {k: v for k, v in names.items() if (PLACE.search(k) or GAIN.search(k)) and isinstance(v, (pd.Series, np.ndarray, list)) and len(v) >= LEAST and getattr(v, "ndim", 1) == 1}
    if not any(PLACE.search(k) for k in said):
        return []
    out = []
    for n in sorted({len(v) for v in said.values()}):
        own = {}
        for k, v in said.items():
            if len(v) == n and not (isinstance(v, list) and any(isinstance(x, (dict, list, tuple)) for x in v[:3])):
                v = pd.Series(v)
                if v.dtype.kind in "iufb":
                    own["its " + k] = v.to_numpy(dtype=float)
        if not any(PLACE.search(k) for k in own):
            continue
        for base in [v for v in names.values() if isinstance(v, pd.DataFrame) and len(v) == n][:4] or [None]:
            index = base.index if base is not None else next((v.index for v in names.values() if isinstance(v, pd.Series) and len(v) == n), pd.RangeIndex(n))
            if not index.is_unique:
                continue
            made = {flat_name(c): base[c].to_numpy() for c in base.columns[:60] if isinstance(base[c], pd.Series)} if base is not None else {}
            for k, v in list(names.items())[:200]:                  # whatever it is called: rows() compares it with the closes
                if isinstance(v, pd.Series) and len(v) == n and v.dtype.kind == "f" and k not in said and len(made) < 80 and v.index.equals(index):
                    made["price " + k] = v.to_numpy()
            out.append(pd.DataFrame(made | own, index=index))
    return out


def _hold(name, v, lag, at, ok, n, how) -> Found:
    x = np.nan_to_num(v)
    if len(np.unique(x)) > 12:
        x = np.round(x * 4) / 4                                        # weights in quarters: not a trade for every hair
    k = at[ok]
    h = np.full(n, np.nan)
    h[k] = x[ok]
    h = pd.Series(h).ffill().fillna(0.0).to_numpy()                     # a row the table left out changes nothing
    if len(k) and k[-1] + 1 < n:
        h[k[-1] + 1:] = 0
    if lag > 0:
        h = np.r_[np.zeros(lag), h[:-lag]]
    elif lag < 0:
        h = np.r_[h[-lag:], np.zeros(-lag)]
    return Found(name, h, how, lag, int(k[0]) if len(k) else 0, int(k[-1]) if len(k) else 0)


# ------------------------------------------------------------------------------------------------ lists of trades

IN_TIME = re.compile(r"(?i)^(?:entry|buy|open|start|in|enter|opened|bought)_?(?:date|time|datetime|timestamp|idx|index|bar|day|at|dt|i)?$|entry[ _]?(?:date|time|idx|index|bar|dt)|buy[ _]?(?:date|time)|date[ _]?(?:entry|in|open|buy)|open[ _]?(?:date|time)")
OUT_TIME = re.compile(r"(?i)^(?:exit|sell|close|end|out|closed|sold)_?(?:date|time|datetime|timestamp|idx|index|bar|day|at|dt|i)?$|exit[ _]?(?:date|time|idx|index|bar|dt)|sell[ _]?(?:date|time)|date[ _]?(?:exit|out|close|sell)|close[ _]?(?:date|time)")
IN_PRICE = re.compile(r"(?i)entry[ _]?(?:price|px)|buy[ _]?price|open[ _]?price|price[ _]?(?:in|entry|open|buy)|^entry$|^buy$")
OUT_PRICE = re.compile(r"(?i)exit[ _]?(?:price|px)|sell[ _]?price|close[ _]?price|price[ _]?(?:out|exit|close|sell)|^exit$|^sell$")
SIDE = re.compile(r"(?i)^(?:side|type|direction|position|signal|dir|trade_?type|action|pos|long_?short|kind)$|side|direction")
RESULT = re.compile(r"(?i)pnl|profit|return|ret|gain|p&l|pl")


def table_of(rows_) -> pd.DataFrame | None:
    """a list of dicts, of tuples or of small objects as a table"""
    if isinstance(rows_, pd.DataFrame):
        return rows_
    if not isinstance(rows_, (list, tuple)) or len(rows_) < 8:
        return None
    one = rows_[0]
    if isinstance(one, dict):
        if not all(isinstance(x, dict) for x in rows_[:50]):
            return None
        return pd.DataFrame([{str(k): v for k, v in x.items()} for x in rows_ if isinstance(x, dict)])
    if hasattr(one, "__dict__") and not isinstance(one, (type, pd.Series)) and len(vars(one)) >= 3:
        return pd.DataFrame([dict(vars(x)) for x in rows_ if hasattr(x, "__dict__")])
    if isinstance(one, (tuple, list)) and 2 <= len(one) <= 12 and all(isinstance(x, (tuple, list)) and len(x) == len(one) for x in rows_[:50]):
        return pd.DataFrame([list(x) for x in rows_], columns=[f"c{i}" for i in range(len(one))])
    return None


def _bar(col, b: Bars) -> np.ndarray | None:
    """the bar of each time stamp or number of a row; -1: none"""
    x = col
    if x.dtype.kind in "iu" or x.dtype.kind == "f" and np.nanmax(np.abs(pd.to_numeric(x, errors="coerce").to_numpy(float)), initial=0) < len(b.t):
        k = pd.to_numeric(x, errors="coerce").fillna(-1).to_numpy(float).astype(int)
        return np.where((k >= 0) & (k < len(b.t)), k, -1) if k.max(initial=-1) < len(b.t) else None
    d = pd.to_datetime(x, errors="coerce", utc=True)
    if d.isna().mean() > 0.3:
        return None
    s = d.dt.tz_localize(None).astype("datetime64[s]").astype("int64").to_numpy() if hasattr(d, "dt") else None
    if s is None:
        return None
    k = np.searchsorted(b.t, s, "right") - 1
    return np.where(d.isna().to_numpy() | (k < 0), -1, k)


def _find(cols, rx, *not_):
    return next((c for c in cols if rx.search(str(c)) and c not in not_), None)


def listed(rows_, b: Bars, sure: bool = False) -> Found | None:
    """the trades of a list, or None; sure: at least a third of its prices are the open or the close of their bar"""
    d = table_of(rows_)
    if d is None or len(d) < 8 or len(d) > len(b.t) or not d.columns.is_unique:
        return None
    d.columns = [flat_name(c) for c in d.columns]
    a = _find(d.columns, IN_TIME, None)
    z = _find(d.columns, OUT_TIME, a)
    pa = _find(d.columns, IN_PRICE, a, z)
    pz = _find(d.columns, OUT_PRICE, a, z, pa)
    if a is None or z is None or pa is None or pz is None:
        return _surely(_orders(d, b), sure)
    ka, kz = _bar(d[a], b), _bar(d[z], b)
    x, y = (pd.to_numeric(d[q], errors="coerce").to_numpy(float) for q in (pa, pz))
    if ka is None or kz is None:
        return None
    s = _find(d.columns, SIDE, a, z, pa, pz)
    side = d[s].map(lambda q: side_of(q) if isinstance(q, str) else np.sign(q) if isinstance(q, (int, float, np.integer, np.floating)) else np.nan).to_numpy(float) if s is not None else np.full(len(d), np.nan)
    g = _find(d.columns, RESULT, a, z, pa, pz, s)
    if g is not None and (~np.isfinite(side) | (side == 0)).mean() > 0.5:
        won = pd.to_numeric(d[g], errors="coerce").to_numpy(float)
        side = np.where(np.sign(won) * np.sign(y - x) < 0, -1.0, 1.0)
    side = np.where(np.isfinite(side) & (side != 0), side, 1.0)
    fills, out = [], 0
    for i in np.argsort(ka, kind="stable"):
        if ka[i] < 0 or kz[i] < ka[i] or not (np.isfinite(x[i]) and np.isfinite(y[i])):
            continue
        e, f = _price(ka[i], x[i], b), _price(kz[i], y[i], b)
        if e is None or f is None:
            out += 1
            continue
        fills += [(e[0], side[i], e[1]), (max(f[0], e[0]), -side[i], f[1])]
    return _surely(_from_fills(fills, out, "list " + str(a), b), sure)


def _surely(f, sure):
    return None if f is None or sure and np.mean([p != p for _, _, p in f.fills]) < 0.33 else f


def _orders(d, b: Bars) -> Found | None:
    """a list of single orders: when, buy or sell, price"""
    when = kind = price = None
    for c in d.columns:
        col = d[c]
        if kind is None and col.dtype == object or str(col.dtype).startswith("str"):
            w = col.dropna().astype(str)
            if len(w) and w.str.contains(r"(?i)buy|sell|long|short|cover|exit").mean() > 0.95 and len(w.unique()) < 12:
                kind = c
                continue
        if when is None:
            k = _bar(col, b) if col.dtype.kind in "MO" or str(col.dtype).startswith("datetime") or re.search(r"(?i)date|time|idx|index|bar|^i$", c) else None
            if k is not None and (k >= 0).mean() > 0.9 and (np.diff(k) >= 0).all() and k.max() > k.min():
                when = (c, k)
                continue
        if price is None and col.dtype.kind == "f" and (re.search(r"(?i)price|px|close", c) or re.fullmatch(r"c\d+", c)):
            price = c
    if when is None or kind is None or price is None:
        return None
    x = pd.to_numeric(d[price], errors="coerce").to_numpy(float)
    words, fills, out, have = d[kind].astype(str), [], 0, 0.0
    short = words.str.contains(r"(?i)short|cover").any()
    for k, w, p in zip(when[1], words, x):
        s = side_of(w)
        if re.search(r"(?i)exit|close", w):
            s = -have
        elif not short and s < 0 and have <= 0:
            continue
        q = s - have if short and not re.search(r"(?i)cover|exit", w) else -have if s * have < 0 else 0.0 if have else s
        if not q or k < 0 or not np.isfinite(p):
            continue
        e = _price(k, p, b)
        if e is None:
            out += 1
            continue
        fills.append((e[0], q, e[1]))
        have += q
    return _from_fills(fills, out, "orders " + str(kind), b)


def _price(k: int, p: float, b: Bars) -> tuple | None:
    """[OWN-PRICE] (bar, price; nan: its open) of a fill the program says it had in bar k"""
    p *= b.scale
    for j in (k, k + 1, k - 1):
        if 0 <= j < len(b.c):
            if abs(p / b.o[j] - 1) < 1e-6:
                return j, np.nan
            if abs(p / b.c[j] - 1) < 1e-6:
                return (j + 1, np.nan) if j + 1 < len(b.c) else None
    if b.l[k] * (1 - 3e-3) <= p <= b.h[k] * (1 + 3e-3):            # a level, or a price with slippage
        return k, min(max(p, b.l[k]), b.h[k])
    return None


def _from_fills(fills, out, name, b: Bars) -> Found | None:
    if len(fills) < 16 or out > len(fills) / 4:
        return None
    fills.sort(key=lambda q: q[0])
    h = np.zeros(len(b.c))
    for k, q, _ in fills:
        h[k] += q
    return Found(name, np.cumsum(h), "listed", 0, fills[0][0], fills[-1][0], fills)


# ------------------------------------------------------------------------------------------------ what it earned

def orders_of(f: Found, b: Bars, money: float) -> list:
    """(time, signed units, price, 0) of a position: an entry buys `money` worth of the market per unit of the position, at the open"""
    if f.fills:
        out, have, unit = [], 0.0, 0.0
        for k, q, p in f.fills:
            px = b.o[k] if p != p else p
            if abs(have) < 1e-9:
                unit = money / px
            out.append((int(b.t[k]), q * unit, px, 0.0))
            have += q
        return out
    h, out, have, unit = f.hold, [], 0.0, 0.0
    for k in np.flatnonzero(np.diff(np.r_[0.0, h])):
        if have == 0 or h[k] * have < 0:
            if have:
                out.append((int(b.t[k]), -have * unit, b.o[k], 0.0))
            unit, have = money / b.o[k], 0.0
        out.append((int(b.t[k]), (h[k] - have) * unit, b.o[k], 0.0))
        have = h[k]
    return out


def fall(orders, b: Bars) -> float:
    """the largest fall of the equity, marked at every close"""
    if not orders:
        return 0.0
    k = np.searchsorted(b.t, [q[0] for q in orders])
    q, px = np.array([x[1] for x in orders]), np.array([x[2] for x in orders])
    units, paid = np.zeros(len(b.t)), np.zeros(len(b.t))
    np.add.at(units, k, q)
    np.add.at(paid, k, q * px)
    worth = np.cumsum(units) * b.c - np.cumsum(paid)
    return float((np.maximum.accumulate(np.maximum(worth, 0)) - worth).max())
