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
"""Records of a portfolio: orders, trades (exit trades, entry trades, positions) and drawdowns, each a table with
one row per record and a column number, plus the per-column reductions scripts read (count, win_rate, pnl ...)."""
from __future__ import annotations

import numpy as np
import pandas as pd


class MappedArray:
    """one value per record (pnl, returns, duration ...), reducible per column"""

    def __init__(self, owner, values, name=None):
        self.owner = owner
        self.values = np.asarray(values, dtype=float)
        self.name = name

    def _per_col(self, fn, default=np.nan):
        w = self.owner.out_wrapper
        col = self.owner._out_cols()
        out = np.full(len(w.columns), default, dtype=float)
        for k in range(len(w.columns)):
            v = self.values[col == k]
            if len(v):
                out[k] = fn(v)
        return w.wrap_reduced(out, name=self.name)

    def sum(self, *a, **k):
        return self._per_col(np.sum, 0.0)

    def mean(self, *a, **k):
        return self._per_col(np.mean)

    def median(self, *a, **k):
        return self._per_col(np.median)

    def std(self, ddof=1, *a, **k):
        return self._per_col(lambda v: np.std(v, ddof=ddof) if len(v) > ddof else np.nan)

    def max(self, *a, **k):
        return self._per_col(np.max)

    def min(self, *a, **k):
        return self._per_col(np.min)

    def count(self, *a, **k):
        """as vectorbt: whole numbers per column, named count"""
        w = self.owner.out_wrapper
        n = np.bincount(self.owner._out_cols(), minlength=len(w.columns)) if len(self.values) else np.zeros(
            len(w.columns), dtype=np.int64)
        return w.wrap_reduced(n.astype(np.int64), name="count")

    def to_pd(self, *a, **k):
        w = self.owner.wrapper
        out = np.full(w.shape_2d, np.nan)
        r = self.owner.records
        if len(r):
            idx = r[self.owner.idx_field].to_numpy()
            out[idx, r["col"].to_numpy()] = self.values
        return w.wrap(out)

    def __len__(self):
        return len(self.values)

    def __iter__(self):
        return iter(self.values)

    def __array__(self, dtype=None, copy=None):
        return self.values if dtype is None else self.values.astype(dtype)

    def describe(self, *a, **k):
        return pd.Series(self.values).describe()


class Records:
    """a table of records (DataFrame `records`) over the columns of a wrapper"""
    idx_field = "idx"
    readable_map: dict = {}

    def __init__(self, wrapper, records: pd.DataFrame, close=None, group_map=None, out_wrapper=None):
        self.wrapper = wrapper
        self.records = records.reset_index(drop=True)
        self.close = close
        # with column groups (cash sharing), reductions are per group: group_map[col] = group position
        self.group_map = None if group_map is None else np.asarray(group_map, dtype=int)
        self.out_wrapper = out_wrapper if out_wrapper is not None else wrapper

    def _out_cols(self):
        col = self.records["col"].to_numpy(dtype=int) if len(self.records) else np.zeros(0, int)
        return col if self.group_map is None else self.group_map[col]

    def _sub(self, mask):
        return type(self)(self.wrapper, self.records[mask], self.close, self.group_map, self.out_wrapper)

    def count(self, *a, **k):
        w = self.out_wrapper
        out = np.zeros(len(w.columns), dtype=np.int64)  # as vectorbt: whole numbers
        if len(self.records):
            out[:] = np.bincount(self._out_cols(), minlength=len(w.columns))
        return w.wrap_reduced(out, name="count")

    def __len__(self):
        return len(self.records)

    @property
    def values(self):
        return self.records.to_records(index=False)

    @property
    def records_arr(self):
        return self.values

    def _ts(self, idx):
        return self.wrapper.index[np.asarray(idx, dtype=int)]

    def _colname(self, col):
        cols = self.wrapper.columns.tolist()
        return [cols[int(c)] for c in col]

    def __getitem__(self, key):
        from .base import select_columns
        w2, pos = select_columns(self.wrapper, key)
        r = self.records[self.records["col"].isin(pos)].copy()
        remap = {p: i for i, p in enumerate(pos)}
        r["col"] = r["col"].map(remap)
        return type(self)(w2, r, self.close[:, pos] if self.close is not None else None)

    def plot(self, *a, **k):
        from .._plotting import empty_figure
        return empty_figure()

    def stats(self, *a, **k):
        return pd.Series({"Total Records": len(self.records)})


class Orders(Records):
    idx_field = "idx"

    @property
    def records_readable(self):
        r = self.records
        return pd.DataFrame({"Order Id": r["id"].to_numpy(), "Column": self._colname(r["col"]),
                             "Timestamp": self._ts(r["idx"]), "Size": r["size"].to_numpy(),
                             "Price": r["price"].to_numpy(), "Fees": r["fees"].to_numpy(),
                             "Side": np.where(r["side"].to_numpy() == 0, "Buy", "Sell")})

    @property
    def size(self):
        return MappedArray(self, self.records["size"], "size")

    @property
    def price(self):
        return MappedArray(self, self.records["price"], "price")

    @property
    def fees(self):
        return MappedArray(self, self.records["fees"], "fees")

    @property
    def buy(self):
        return self._sub(self.records["side"] == 0)

    @property
    def sell(self):
        return self._sub(self.records["side"] == 1)


class Trades(Records):
    idx_field = "exit_idx"

    @property
    def records_readable(self):
        r = self.records
        return pd.DataFrame({"Exit Trade Id": r["id"].to_numpy(), "Column": self._colname(r["col"]),
                             "Size": r["size"].to_numpy(), "Entry Timestamp": self._ts(r["entry_idx"]),
                             "Avg Entry Price": r["entry_price"].to_numpy(), "Entry Fees": r["entry_fees"].to_numpy(),
                             "Exit Timestamp": self._ts(r["exit_idx"]), "Avg Exit Price": r["exit_price"].to_numpy(),
                             "Exit Fees": r["exit_fees"].to_numpy(), "PnL": r["pnl"].to_numpy(),
                             "Return": r["return"].to_numpy(),
                             "Direction": np.where(r["direction"].to_numpy() == 0, "Long", "Short"),
                             "Status": np.where(r["status"].to_numpy() == 0, "Open", "Closed"),
                             "Position Id": r["parent_id"].to_numpy()})

    @property
    def pnl(self):
        return MappedArray(self, self.records["pnl"], "pnl")

    @property
    def returns(self):
        return MappedArray(self, self.records["return"], "return")

    @property
    def duration(self):
        return MappedArray(self, self.records["exit_idx"] - self.records["entry_idx"], "duration")

    @property
    def size(self):
        return MappedArray(self, self.records["size"], "size")

    @property
    def entry_price(self):
        return MappedArray(self, self.records["entry_price"], "entry_price")

    @property
    def exit_price(self):
        return MappedArray(self, self.records["exit_price"], "exit_price")

    @property
    def entry_idx(self):
        return MappedArray(self, self.records["entry_idx"], "entry_idx")

    @property
    def exit_idx(self):
        return MappedArray(self, self.records["exit_idx"], "exit_idx")

    @property
    def closed(self):
        return self._sub(self.records["status"] == 1)

    @property
    def open(self):
        return self._sub(self.records["status"] == 0)

    @property
    def winning(self):
        return self._sub(self.records["pnl"] > 0)

    @property
    def losing(self):
        return self._sub(self.records["pnl"] < 0)

    @property
    def long(self):
        return self._sub(self.records["direction"] == 0)

    @property
    def short(self):
        return self._sub(self.records["direction"] == 1)

    def _reduce(self, fn, default=np.nan, closed_only=False):
        r = self.records
        oc = self._out_cols()
        if closed_only and len(r):
            keep = (r["status"] == 1).to_numpy()
            r, oc = r[keep], oc[keep]
        out = np.full(len(self.out_wrapper.columns), default, dtype=float)
        for k in range(len(out)):
            sub = r[oc == k] if len(r) else r
            if len(sub):
                out[k] = fn(sub)
        return out

    def win_rate(self, *a, **k):
        return self.out_wrapper.wrap_reduced(self._reduce(lambda s: np.mean(s["pnl"].to_numpy() > 0)), name="win_rate")

    def profit_factor(self, *a, **k):
        def pf(s):
            p = s["pnl"].to_numpy()
            win, loss = p[p > 0].sum(), -p[p < 0].sum()
            return np.inf if loss == 0 and win > 0 else (np.nan if loss == 0 else win / loss)
        return self.out_wrapper.wrap_reduced(self._reduce(pf), name="profit_factor")

    def expectancy(self, *a, **k):
        return self.out_wrapper.wrap_reduced(self._reduce(lambda s: s["pnl"].mean()), name="expectancy")

    def sqn(self, *a, **k):
        def f(s):
            p = s["pnl"].to_numpy()
            return np.sqrt(len(p)) * p.mean() / p.std(ddof=1) if len(p) > 1 and p.std(ddof=1) else np.nan
        return self.out_wrapper.wrap_reduced(self._reduce(f), name="sqn")

    def winning_streak(self):
        return MappedArray(self, np.zeros(len(self.records)))

    def losing_streak(self):
        return MappedArray(self, np.zeros(len(self.records)))


class Positions(Trades):
    pass


class Drawdowns(Records):
    idx_field = "valley_idx"

    @property
    def records_readable(self):
        r = self.records
        return pd.DataFrame({"Drawdown Id": r["id"].to_numpy(), "Column": self._colname(r["col"]),
                             "Peak Timestamp": self._ts(r["peak_idx"]), "Start Timestamp": self._ts(r["start_idx"]),
                             "Valley Timestamp": self._ts(r["valley_idx"]), "End Timestamp": self._ts(r["end_idx"]),
                             "Peak Value": r["peak_val"].to_numpy(), "Valley Value": r["valley_val"].to_numpy(),
                             "End Value": r["end_val"].to_numpy(),
                             "Status": np.where(r["status"].to_numpy() == 0, "Active", "Recovered")})

    @property
    def drawdown(self):
        r = self.records
        return MappedArray(self, (r["valley_val"] - r["peak_val"]) / r["peak_val"], "drawdown")

    @property
    def duration(self):
        r = self.records
        # from the first bar below the peak to the recovery bar; an active one counts its last bar too
        return MappedArray(self, r["end_idx"] - r["start_idx"] + (r["status"] == 0).astype(int), "duration")

    def max_drawdown(self, *a, **k):
        return self.drawdown.min()

    def avg_drawdown(self, *a, **k):
        return self.drawdown.mean()

    def max_duration(self, *a, **k):
        return self.duration.max()

    @property
    def active(self):
        return self._sub(self.records["status"] == 0)

    @property
    def recovered(self):
        return self._sub(self.records["status"] == 1)


TRADE_COLS = ["id", "col", "size", "entry_idx", "entry_price", "entry_fees", "exit_idx", "exit_price", "exit_fees",
              "pnl", "return", "direction", "status", "parent_id"]


def exit_trades(orders: pd.DataFrame, close: np.ndarray, ncols: int, positions=False) -> pd.DataFrame:
    """one trade per exit order (or one per position with positions=True); an open position at the end is an open
    trade valued at the close of the last bar"""
    rows = []
    n = close.shape[0]
    pid = -1  # position ids count on across columns
    for col in range(ncols):
        sub = orders[orders["col"] == col] if len(orders) else orders
        pos = 0.0
        entry_val = entry_fees = 0.0  # of the open position: size x avg price, fees still unallocated
        entry_idx = -1
        agg = None  # for positions=True
        for o in sub.itertuples(index=False):
            size = o.size if o.side == 0 else -o.size
            rem = size
            if pos != 0 and np.sign(rem) != np.sign(pos):
                closed = min(abs(rem), abs(pos))
                avg = entry_val / abs(pos)
                ef = entry_fees * closed / abs(pos)
                xf = o.fees * closed / o.size
                d = 1.0 if pos > 0 else -1.0
                pnl = d * (o.price - avg) * closed - ef - xf
                ret = pnl / (avg * closed) if avg * closed else np.nan
                if positions:
                    agg["size"] += 0  # size of a position is its entry size
                    agg["exit_val"] += o.price * closed
                    agg["exit_fees"] += xf
                    agg["closed"] += closed
                    agg["exit_idx"] = o.idx
                else:
                    rows.append([col, closed, entry_idx, avg, ef, o.idx, o.price, xf, pnl, ret, 0 if pos > 0 else 1,
                                 1, pid])
                entry_val -= avg * closed
                entry_fees -= ef
                pos += d * -closed
                rem += d * closed
                if abs(pos) < 1e-12:
                    pos = 0.0
                    entry_val = entry_fees = 0.0
                    if positions and agg is not None:
                        rows.append(_pos_row(col, agg, 1, pid))
                        agg = None
                if rem == 0:
                    continue
                fee_open = o.fees * abs(rem) / o.size
            else:
                fee_open = o.fees * abs(rem) / o.size if o.size else 0.0
            if pos == 0:
                pid += 1
                entry_idx = o.idx
                if positions:
                    agg = {"size": 0.0, "entry_val": 0.0, "entry_fees": 0.0, "exit_val": 0.0, "exit_fees": 0.0,
                           "closed": 0.0, "entry_idx": o.idx, "exit_idx": -1, "dir": 0 if rem > 0 else 1}
            pos += rem
            entry_val += abs(rem) * o.price
            entry_fees += fee_open
            if positions:
                agg["size"] += abs(rem)
                agg["entry_val"] += abs(rem) * o.price
                agg["entry_fees"] += fee_open
        if pos != 0:
            last = n - 1
            px = float(close[last, col])  # vectorbt: the close of the last bar as given (NaN stays NaN)
            avg = entry_val / abs(pos)
            d = 1.0 if pos > 0 else -1.0
            if positions:
                agg["exit_val"] += px * abs(pos)
                agg["closed"] += abs(pos)
                agg["exit_idx"] = last
                rows.append(_pos_row(col, agg, 0, pid))
            else:
                pnl = d * (px - avg) * abs(pos) - entry_fees
                ret = pnl / (avg * abs(pos)) if avg * abs(pos) else np.nan
                rows.append([col, abs(pos), entry_idx, avg, entry_fees, last, px, 0.0, pnl, ret,
                             0 if pos > 0 else 1, 0, pid])
    df = pd.DataFrame(rows, columns=TRADE_COLS[1:])
    df.insert(0, "id", np.arange(len(df)))
    if len(df):
        df = df.astype({"col": int, "entry_idx": int, "exit_idx": int, "direction": int, "status": int,
                        "parent_id": int})
    return df


def _pos_row(col, agg, status, pid):
    size = agg["size"]
    ep = agg["entry_val"] / size if size else np.nan
    xp = agg["exit_val"] / agg["closed"] if agg["closed"] else np.nan
    d = 1.0 if agg["dir"] == 0 else -1.0
    pnl = d * (xp - ep) * size - agg["entry_fees"] - agg["exit_fees"]
    ret = pnl / (ep * size) if ep * size else np.nan
    return [col, size, agg["entry_idx"], ep, agg["entry_fees"], agg["exit_idx"], xp, agg["exit_fees"], pnl, ret,
            agg["dir"], status, pid]


def drawdown_records(value: np.ndarray) -> pd.DataFrame:
    """peak -> valley -> recovery of each column's value; an unrecovered one is active up to the last valid bar.
    start_idx is the bar after the peak; the recovery bar is the next peak."""
    rows = []
    n, m = value.shape
    for col in range(m):
        v = value[:, col]
        valid = np.flatnonzero(~np.isnan(v))
        if not len(valid):
            continue
        last = valid[-1]
        peak_i, peak_v = -1, np.nan
        in_dd = False
        valley_i, valley_v = -1, np.nan
        for i in valid:
            x = v[i]
            done = None
            if peak_v != peak_v or x >= peak_v:
                if not in_dd:
                    peak_i, peak_v = i, x
                else:
                    in_dd, done = False, 1
            elif not in_dd:
                in_dd, valley_i, valley_v = True, i, x
            elif x < valley_v:
                valley_i, valley_v = i, x
            if i == last and in_dd:
                in_dd, done = False, 0
            if done is not None:
                rows.append([col, peak_i, peak_i + 1, valley_i, i, peak_v, valley_v, x, done])
                peak_i, peak_v, valley_i, valley_v = i, x, i, x
    df = pd.DataFrame(rows, columns=["col", "peak_idx", "start_idx", "valley_idx", "end_idx", "peak_val",
                                     "valley_val", "end_val", "status"])
    df.insert(0, "id", np.arange(len(df)))
    return df
