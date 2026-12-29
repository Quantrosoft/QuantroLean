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
"""The order simulation behind Portfolio.from_signals / from_orders / from_holding.

A group is one column, or several columns that share one cash balance (cash_sharing). Bars are processed in time
order, but only the bars where something can happen: a signal or order of a column of the group, or the bar where
a stop of an open position is hit (found with array searches over the bars in between). Within a bar the columns
of a group are processed in column order (call_seq 'reversed': the other way round, 'auto': sorted by order value,
sells first), each from the state before the bar's orders, as vectorbt does.

Every order goes through Book.execute, a port of vectorbt's execute_order_nb / buy_nb / sell_nb: size types,
"100 % short" for an infinite negative size, the cash limits (a buy by the cash, with lock_cash by the free cash; a
short sale of a given size unlimited, "everything short" by the free cash plus the long part), the tolerances of
vectorbt.utils.math_, fees = size x price x fees + fixed fees, or what is left of the cash when an order takes all of
it. Book keeping per group: cash (short sales add their proceeds), free cash (a short position ties up its entry
value twice) and per column the position (negative = short) and its debt. Prices: the order price (close by
default) moved against the trader by the slippage - a stop exit by default at the stop price without slippage, as
vectorbt's stop_exit_price StopLimit."""
from __future__ import annotations

import numpy as np

BUY, SELL = 0, 1
SIZE_TYPES = {"amount": 0, "value": 1, "percent": 2, "targetamount": 3, "targetvalue": 4, "targetpercent": 5}
LONGONLY, SHORTONLY, BOTH = 0, 1, 2  # vectorbt's Direction
_REL_TOL, _ABS_TOL = 1e-9, 1e-12  # vectorbt.utils.math_
_GRAN_REL_TOL = 4 * np.finfo(np.float64).eps


def _is_close(a, b) -> bool:
    """vectorbt's is_close_nb"""
    if a != a or b != b or np.isinf(a) or np.isinf(b):
        return False
    if a == b:
        return True
    return abs(a - b) <= max(_REL_TOL * max(abs(a), abs(b)), _ABS_TOL)


def _is_close_or_less(a, b) -> bool:
    return _is_close(a, b) or a < b


def _is_less(a, b) -> bool:
    return not _is_close(a, b) and a < b


def _add(a, b) -> float:
    """vectorbt's add_nb: a sum that is zero within the tolerance is 0.0"""
    if np.sign(a) != np.sign(b):
        if _is_close(abs(a), abs(b)):
            return 0.0
    elif _is_close(a + b, 0.0):
        return 0.0
    return a + b


def _floor_gran(size, gran) -> float:
    """vectorbt's floor_to_granularity_nb"""
    lots = size / gran
    nearest = np.floor(lots + 0.5)
    lots = nearest if abs(lots - nearest) <= _GRAN_REL_TOL * abs(nearest) else np.floor(lots)
    return min(lots * gran, size)


def direction_code(d) -> int:
    """'longonly' / 'shortonly' / 'both' (or vectorbt's Direction numbers) as Direction numbers"""
    if isinstance(d, str):
        return {"longonly": LONGONLY, "shortonly": SHORTONLY, "both": BOTH}[d.lower().replace("_", "")]
    return int(d)


class Book:
    """cash and positions of one group; records every filled order. The arithmetic of an order is vectorbt's
    (execute_order_nb, buy_nb, sell_nb): a buy is limited by the cash (by the free cash with lock_cash), a short
    sale of a given size is not limited (with lock_cash by the free cash plus what selling the long part brings),
    "everything short" (an infinite negative size, a percentage) uses the free cash plus the long part."""

    def __init__(self, cols, init_cash, close, price, fees, fixed_fees, slippage, min_size, max_size,
                 granularity, allow_partial, lock_cash=False):
        self.cols = cols
        self.cash = float(init_cash)
        self.free = float(init_cash)
        self.pos = {c: 0.0 for c in cols}
        self.debt = {c: 0.0 for c in cols}
        self.close, self.price = close, price
        self.fees, self.fixed, self.slip = fees, fixed_fees, slippage
        self.min_size, self.max_size, self.gran = min_size, max_size, granularity
        self.allow_partial, self.lock_cash = bool(allow_partial), bool(lock_cash)
        self.orders = []  # (col, idx, size, price, fees, side)

    def execute(self, i, c, size, size_type, direction, price=None, slip=True, val_price=np.nan,
                value=np.nan) -> bool:
        """one order as vectorbt's execute_order_nb: size as vectorbt's Order (for ShortOnly a positive size
        sells), size_type 0 Amount, 1 Value, 2 Percent, 3 TargetAmount, 4 TargetValue, 5 TargetPercent,
        direction 0 LongOnly, 1 ShortOnly, 2 Both; price None = the bar's order price; slip=False: no slippage
        (a stop exit at its stop price). val_price / value: valuation price of the column and value of the
        group for the value and target types. Returns whether the order was filled (and recorded)."""
        p = self.price[i, c] if price is None else price
        if size != size or p != p:  # Ignored: SizeNaN / PriceNaN
            return False
        cash = 0.0 if _is_close(self.cash, 0) else self.cash
        pos = 0.0 if _is_close(self.pos[c], 0) else self.pos[c]
        debt = 0.0 if _is_close(self.debt[c], 0) else self.debt[c]
        free = 0.0 if _is_close(self.free, 0) else self.free
        if not np.isfinite(p) or p <= 0:
            raise ValueError("order.price must be finite and greater than 0")
        if direction == LONGONLY and pos < 0:
            raise ValueError("position is negative but order.direction is Direction.LongOnly")
        if direction == SHORTONLY and pos > 0:
            raise ValueError("position is positive but order.direction is Direction.ShortOnly")
        s, st = float(size), int(size_type)
        if direction == SHORTONLY:
            s = -s
        if st == 5:  # TargetPercent: of the group value
            if value != value or value <= 0:
                return False
            s *= value
            st = 4
        if st in (1, 4):  # Value / TargetValue: at the valuation price
            if val_price != val_price:
                return False
            if np.isinf(val_price) or val_price <= 0:
                raise ValueError("val_price_now must be finite and greater than 0")
            s /= val_price
            st = 0 if st == 1 else 3
        if st == 3:
            s -= pos
            st = 0
        if st == 0 and direction in (SHORTONLY, BOTH) and s < 0 and np.isinf(s):
            s, st = -1.0, 2  # an infinite negative size: 100 % short
        percent = np.nan
        if st == 2:
            percent = abs(s)
            s = np.sign(s) * np.inf
        fees, fixed = self.fees[i, c], self.fixed[i, c]
        slippage = self.slip[i, c] if slip else 0.0
        mn, mx, gr = self.min_size[i, c], self.max_size[i, c], self.gran[i, c]
        if s > 0:
            r = self._buy(cash, pos, debt, free, s, p, direction, fees, fixed, slippage, mn, mx, gr, percent)
        else:
            r = self._sell(cash, pos, debt, free, -s, p, direction, fees, fixed, slippage, mn, mx, gr, percent)
        if r is None:
            return False
        self.cash, self.pos[c], self.debt[c], self.free, fsize, fprice, ffees, side = r
        self.orders.append((c, i, fsize, fprice, ffees, side))
        return True

    def _buy(self, cash, pos, debt, free, size, price, direction, fees, fixed, slippage, mn, mx, gr, percent):
        """vectorbt's buy_nb; None when the order is not filled"""
        adj = price * (1 + slippage)
        if self.lock_cash:
            if pos >= 0:
                cash_limit = free
            else:
                cover_req = abs(pos) * adj * (1 + fees) + fixed
                cover_free = _add(free + 2 * debt, -cover_req)
                if cover_free > 0:
                    cash_limit = free + 2 * debt
                elif cover_free < 0:
                    avg = debt / abs(pos)
                    max_short = (free - fixed) / (adj * (1 + fees) - 2 * avg)
                    cash_limit = max_short * adj * (1 + fees) + fixed
                else:
                    cash_limit = cash
        else:
            cash_limit = cash
        cash_limit = min(cash_limit, cash)
        if percent == percent:
            cash_limit = min(cash_limit, percent * cash_limit)
        if direction in (LONGONLY, BOTH):
            if cash_limit == 0:
                return None  # NoCashLong
            if np.isinf(size) and np.isinf(cash_limit):
                raise ValueError("Attempt to go in long direction infinitely")
        elif pos == 0:
            return None  # NoOpenPosition
        adj_size = min(-pos, size) if direction == SHORTONLY else size
        if adj_size == 0:
            return None
        if adj_size > mx:
            if not self.allow_partial:
                return None
            adj_size = mx
        if gr == gr:
            adj_size = _floor_gran(adj_size, gr)
        req_cash = adj_size * adj
        req_fees = req_cash * fees + fixed
        total_req = req_cash + req_fees
        if _is_close_or_less(total_req, cash_limit):
            final_size, fees_paid, final_req = adj_size, req_fees, total_req
        else:
            max_req = _add(cash_limit, -fixed) / (1 + fees)
            if max_req <= 0:
                return None  # CantCoverFees
            max_acq = max_req / adj
            if gr == gr:
                final_size = _floor_gran(max_acq, gr)
                new_req = final_size * adj
                fees_paid = new_req * fees + fixed
                final_req = new_req + fees_paid
            else:
                final_size = max_acq
                fees_paid = cash_limit - max_req
                final_req = cash_limit
        if _is_close(adj_size, 0):
            return None
        if _is_less(final_size, mn):
            return None  # MinSizeNotReached
        if np.isfinite(size) and _is_less(final_size, size) and not self.allow_partial:
            return None  # PartialFill
        new_cash = _add(cash, -final_req)
        new_pos = _add(pos, final_size)
        if pos < 0:
            short_size = final_size if new_pos < 0 else abs(pos)
            debt_diff = short_size * (debt / abs(pos))
            new_debt = _add(debt, -debt_diff)
            new_free = _add(free + 2 * debt_diff, -final_req)
        else:
            new_debt = debt
            new_free = _add(free, -final_req)
        return new_cash, new_pos, new_debt, new_free, final_size, adj, fees_paid, BUY

    def _sell(self, cash, pos, debt, free, size, price, direction, fees, fixed, slippage, mn, mx, gr, percent):
        """vectorbt's sell_nb; None when the order is not filled"""
        adj = price * (1 - slippage)
        if direction == LONGONLY:
            size_limit = min(pos, size)
        elif self.lock_cash or (np.isinf(size) and percent == percent):
            long_size = max(pos, 0.0)
            long_cash = long_size * adj * (1 - fees)
            total_free = _add(free, long_cash)
            if total_free <= 0:
                if pos <= 0:
                    return None  # NoCashShort
                max_limit = long_size
            else:
                max_short = _add(total_free, -fixed) / (adj * (1 + fees))
                max_limit = _add(long_size, max_short)
                if max_limit <= 0:
                    return None  # CantCoverFees
            if self.lock_cash:
                if np.isinf(size) and percent == percent:
                    size_limit = min(percent * max_limit, max_limit)
                    percent = np.nan
                elif percent == percent:
                    size_limit = min(percent * size, max_limit)
                    percent = np.nan
                else:
                    size_limit = min(size, max_limit)
            else:
                size_limit = max_limit
        else:
            size_limit = size
        if percent == percent:
            size_limit = percent * size_limit
        if size_limit > mx:
            if not self.allow_partial:
                return None
            size_limit = mx
        if direction in (SHORTONLY, BOTH):
            if np.isinf(size_limit):
                raise ValueError("Attempt to go in short direction infinitely")
        elif pos == 0:
            return None  # NoOpenPosition
        if gr == gr:
            size_limit = _floor_gran(size_limit, gr)
        if _is_close(size_limit, 0):
            return None  # SizeZero
        if _is_less(size_limit, mn):
            return None
        if np.isfinite(size) and _is_less(size_limit, size) and not self.allow_partial:
            return None
        acq = size_limit * adj
        fees_paid = acq * fees + fixed
        final_acq = _add(acq, -fees_paid)
        if final_acq < 0:
            return None  # CantCoverFees
        new_cash = cash + final_acq
        new_pos = _add(pos, -size_limit)
        if new_pos < 0:
            short_size = size_limit if pos < 0 else abs(new_pos)
            short_value = short_size * adj
            new_debt = debt + short_value
            new_free = _add(free, _add(final_acq, -2 * short_value))
        else:
            new_debt = debt
            new_free = free + final_acq
        return new_cash, new_pos, new_debt, new_free, size_limit, adj, fees_paid, SELL


def _val_prices(val_price, price, close_raw, ffill=True):
    """vectorbt's valuation price per bar: np.inf = the order price, -np.inf = the previous close, NaN carried
    forward from the last valid one (ffill_val_price)"""
    vp = np.array(np.broadcast_to(np.asarray(val_price, dtype=float), price.shape), dtype=float)
    up = np.isinf(vp) & (vp > 0)
    down = np.isinf(vp) & (vp < 0)
    vp[up] = price[up]
    prev = np.vstack([np.full((1, price.shape[1]), np.nan), close_raw[:-1]])
    vp[down] = prev[down]
    if ffill:
        idx = np.where(~np.isnan(vp), np.arange(vp.shape[0])[:, None], 0)
        np.maximum.accumulate(idx, axis=0, out=idx)
        filled = vp[idx, np.arange(vp.shape[1])[None, :]]
        vp = np.where(np.isnan(vp) & ~np.isnan(filled), filled, vp)
    return vp


def _approx_order_value(size, size_type, direction, cash, pos, free, vp, value):
    """vectorbt's approx_order_value_nb (call_seq='auto' sorts by it, sells first)"""
    if direction == SHORTONLY:
        size = -size
    asset = pos * vp
    if size_type == 0:
        return size * vp
    if size_type == 1:
        return size
    if size_type == 2:
        if size >= 0:
            return size * cash
        if direction == LONGONLY:
            return size * asset
        return size * (2 * max(asset, 0) + max(free, 0))
    if size_type == 3:
        return size * vp - asset
    if size_type == 4:
        return size - asset
    if size_type == 5:
        return size * value - asset
    return np.nan


# ---------------------------------------------------------------------------------------------------- signals
class _Stop:
    """the stops of one open position"""
    __slots__ = ("long", "entry", "base", "sl", "tp", "trail", "from_bar", "tsl", "start", "peak", "until")

    def __init__(self, long, entry, sl, tp, trail, from_bar, tsl=np.nan, start=0.0, until=None):
        self.long, self.entry, self.base = long, entry, entry
        self.sl, self.tp, self.trail, self.from_bar = sl, tp, trail, from_bar
        self.tsl, self.start, self.peak, self.until = tsl, start, entry, until      # [MORE-STOPS]

    def active(self):
        return self.sl == self.sl or self.tp == self.tp or self.tsl == self.tsl or self.until is not None


def _ohlc(o, h, lo, c, a, b, col):
    cc = c[a:b + 1, col]
    oo = o[a:b + 1, col]
    oo = np.where(np.isnan(oo), cc, oo)
    hh = h[a:b + 1, col]
    hh = np.where(np.isnan(hh), np.maximum(oo, cc), hh)
    ll = lo[a:b + 1, col]
    ll = np.where(np.isnan(ll), np.minimum(oo, cc), ll)
    return oo, hh, ll


def _trailing(st: _Stop, oo, hh, ll):
    """[MORE-STOPS] the trailing stop beside a fixed one: it follows the best price by the share tsl once that price is the share start
    beyond the entry"""
    if st.long:
        best = np.maximum(st.peak, np.concatenate(([st.peak], np.maximum.accumulate(hh)[:-1])))
        lvl = best * (1.0 - st.tsl)
        k = np.flatnonzero((best >= st.entry * (1.0 + st.start)) & ((oo <= lvl) | ((ll <= lvl) & (lvl <= hh))))
        return (k[0], min(oo[k[0]], lvl[k[0]])) if len(k) else None
    best = np.minimum(st.peak, np.concatenate(([st.peak], np.minimum.accumulate(ll)[:-1])))
    lvl = best * (1.0 + st.tsl)
    k = np.flatnonzero((best <= st.entry * (1.0 - st.start)) & ((oo >= lvl) | ((ll <= lvl) & (lvl <= hh))))
    return (k[0], max(oo[k[0]], lvl[k[0]])) if len(k) else None


def first_stop(st: _Stop, o, h, lo, c, a, b, col):
    """the first bar in a..b where a stop of the position is hit: (bar, exit price) or None; the trailing base is
    not changed here. Hit as vectorbt's get_stop_price_nb: the open already beyond the level (exit at the open), or
    the level inside the bar's low..high - a level outside a bar whose open lies outside its high/low is no hit"""
    if a > b:
        return None
    oo, hh, ll = _ohlc(o, h, lo, c, a, b, col)
    hit_sl = hit_tp = None
    if st.long:
        if st.sl == st.sl:
            if st.trail:
                run = np.maximum.accumulate(hh)
                base = np.maximum(st.base, np.concatenate(([st.base], run[:-1])))
            else:
                base = np.full(len(hh), st.base)
            lvl = base * (1.0 - st.sl)
            k = np.flatnonzero((oo <= lvl) | ((ll <= lvl) & (lvl <= hh)))
            if len(k):
                j = k[0]
                hit_sl = (j, oo[j] if oo[j] <= lvl[j] else lvl[j])
        if st.tp == st.tp:
            lvl = st.entry * (1.0 + st.tp)
            k = np.flatnonzero((oo >= lvl) | ((ll <= lvl) & (lvl <= hh)))
            if len(k):
                j = k[0]
                hit_tp = (j, oo[j] if oo[j] >= lvl else lvl)
    else:
        if st.sl == st.sl:
            if st.trail:
                run = np.minimum.accumulate(ll)
                base = np.minimum(st.base, np.concatenate(([st.base], run[:-1])))
            else:
                base = np.full(len(ll), st.base)
            lvl = base * (1.0 + st.sl)
            k = np.flatnonzero((oo >= lvl) | ((ll <= lvl) & (lvl <= hh)))
            if len(k):
                j = k[0]
                hit_sl = (j, oo[j] if oo[j] >= lvl[j] else lvl[j])
        if st.tp == st.tp:
            lvl = st.entry * (1.0 - st.tp)
            k = np.flatnonzero((oo <= lvl) | ((ll <= lvl) & (lvl <= hh)))
            if len(k):
                j = k[0]
                hit_tp = (j, oo[j] if oo[j] <= lvl else lvl)
    best = None
    hit_tsl = _trailing(st, oo, hh, ll) if st.tsl == st.tsl else None
    hit_time = (st.until - a, c[st.until, col]) if st.until is not None and a <= st.until <= b else None
    for hit in (hit_sl, hit_tsl, hit_tp, hit_time):
        if hit is not None and (best is None or hit[0] < best[0]):
            best = hit
    if best is None:
        return None
    return a + best[0], float(best[1])


def advance_trail(st: _Stop, h, lo, c, o, a, b, col):
    """the trailing base after bars a..b"""
    if st.trail and a <= b:
        oo, hh, ll = _ohlc(o, h, lo, c, a, b, col)
        st.base = max(st.base, float(hh.max())) if st.long else min(st.base, float(ll.min()))
    if st.tsl == st.tsl and a <= b:
        oo, hh, ll = _ohlc(o, h, lo, c, a, b, col)
        st.peak = max(st.peak, float(hh.max())) if st.long else min(st.peak, float(ll.min()))
    st.from_bar = max(st.from_bar, b + 1)


CONFLICT = {"ignore": 0, "entry": 1, "exit": 2, "adjacent": 3, "opposite": 4}  # ConflictMode
DIR_CONFLICT = {"ignore": 0, "long": 1, "short": 2, "adjacent": 3, "opposite": 4}  # DirectionConflictMode
OPPOSITE = {"ignore": 0, "close": 1, "closereduce": 2, "reverse": 3, "reversereduce": 4}  # OppositeEntryMode
ACCUMULATE = {"disabled": 0, "both": 1, "addonly": 2, "removeonly": 3}  # AccumulationMode


def mode_code(v, names, default=0) -> int:
    """a mode given as its name (any case, '_' ignored), its number or a bool (accumulate: True = Both)"""
    if v is None:
        return default
    if isinstance(v, (bool, np.bool_)):
        return int(bool(v))
    if isinstance(v, str):
        return names[v.lower().replace("_", "")]
    return int(v)


def _signal_conflict(pos, entry, exit_, direction, mode):
    """vectorbt's resolve_signal_conflict_nb"""
    if entry and exit_:
        if mode == 1:
            exit_ = False
        elif mode == 2:
            entry = False
        elif mode == 3:  # Adjacent
            if pos == 0:
                entry = exit_ = False
            elif direction == BOTH:
                if pos > 0:
                    exit_ = False
                elif pos < 0:
                    entry = False
            else:
                exit_ = False
        elif mode == 4:  # Opposite
            if pos == 0:
                entry = exit_ = False
            elif direction == BOTH:
                if pos > 0:
                    entry = False
                elif pos < 0:
                    exit_ = False
            else:
                entry = False
        else:
            entry = exit_ = False
    return entry, exit_


def _dir_conflict(pos, le, se, mode):
    """vectorbt's resolve_dir_conflict_nb"""
    if le and se:
        if mode == 1:
            se = False
        elif mode == 2:
            le = False
        elif mode == 3:
            if pos > 0:
                se = False
            elif pos < 0:
                le = False
            else:
                le = se = False
        elif mode == 4:
            if pos > 0:
                le = False
            elif pos < 0:
                se = False
            else:
                le = se = False
        else:
            le = se = False
    return le, se


def _opposite_entry(pos, le, lx, se, sx, mode, acc):
    """vectorbt's resolve_opposite_entry_nb"""
    if pos > 0 and se:
        if mode == 0:
            se = False
        elif mode in (1, 2):
            se, lx = False, True
            acc = 0 if mode == 1 else acc
        elif mode == 3:
            acc = 0
    if pos < 0 and le:
        if mode == 0:
            le = False
        elif mode in (1, 2):
            le, sx = False, True
            acc = 0 if mode == 1 else acc
        elif mode == 3:
            acc = 0
    return le, lx, se, sx, acc


def _signals_to_size(pos, le, lx, se, sx, size, size_type, acc, val_price):
    """vectorbt's signals_to_size_nb: (order size, size type, direction)"""
    if size_type not in (0, 1, 2):
        raise ValueError("Only SizeType.Amount, SizeType.Value, and SizeType.Percent are supported")
    if _is_less(size, 0):
        raise ValueError("Negative size is not allowed. You must express direction using signals.")
    order_size, direction, ap = 0.0, BOTH, abs(pos)
    if pos > 0:
        if se:
            if acc in (1, 3):
                order_size = -size
            else:
                order_size = -ap
                if size == size:
                    if size_type == 2:
                        raise ValueError("SizeType.Percent does not support position reversal using signals")
                    order_size -= size / val_price if size_type == 1 else size
                size_type = 0
        elif lx:
            direction = LONGONLY
            if acc in (1, 3):
                order_size = -size
            else:
                order_size, size_type = -ap, 0
        elif le:
            direction = LONGONLY
            if acc in (1, 2):
                order_size = size
    elif pos < 0:
        if le:
            if acc in (1, 3):
                order_size = size
            else:
                order_size = ap
                if size == size:
                    if size_type == 2:
                        raise ValueError("SizeType.Percent does not support position reversal using signals")
                    order_size += size / val_price if size_type == 1 else size
                size_type = 0
        elif sx:
            direction = SHORTONLY
            if acc in (1, 3):
                order_size = size
            else:
                order_size, size_type = ap, 0
        elif se:
            direction = SHORTONLY
            if acc in (1, 2):
                order_size = -size
    else:
        if le:
            order_size = size
        elif se:
            order_size = -size
    return order_size, size_type, direction


def _signal_order_value(size, size_type, direction, cash, pos, free, vp):
    """the order value simulate_from_signals_nb sorts call_seq='auto' by (size before the ShortOnly flip)"""
    if size == 0:
        return 0.0
    if size_type == 0:
        return size * vp
    if size_type == 1:
        return size
    if size >= 0:
        return size * cash
    asset = pos * vp
    if direction == LONGONLY:
        return size * asset
    return size * (2 * max(asset, 0) + max(free, 0))


def simulate_signals(groups, init_cash, cash_sharing, close, price, o, h, lo, le, lx, se, sx, size, size_type,
                     fees, fixed_fees, slippage, min_size, max_size, gran, sl_stop, tp_stop, sl_trail,
                     accumulate, conflicts, opposite, allow_partial, stop_exit=None, close_raw=None,
                     val_price=np.inf, lock_cash=False, call_seq=0, more_stops=None):
    """all groups; returns the list of filled orders (col, idx, size, price, fees, side) in fill order per group.
    more_stops [MORE-STOPS]: (trailing distance, start of the trailing, most bars held), each per element, or None.
    Per bar and column as vectorbt's simulate_from_signals_nb: a stop hit comes first (an exit at the stop
    price), otherwise the signals with their conflicts resolved (conflicts: upon_long_conflict,
    upon_short_conflict, upon_dir_conflict; opposite: upon_opposite_entry; accumulate), converted to an order
    by signals_to_size_nb and executed by Book.execute. With call_seq='auto' (auto_call_seq) and cash sharing the
    orders of a bar run sorted by their value, sells first.
    stop_exit (per element, vectorbt's StopExitPrice): 0 StopLimit - the stop price without slippage (the default),
    1 StopMarket - the stop price with slippage, 2 Price - the bar's order price, 3 Close - the bar's close, both
    with slippage. close values the positions (forward-filled); close_raw (as given, NaN kept) is the close of the
    stops - their entry price and the bar fallbacks - as in vectorbt's simulation"""
    cr = close if close_raw is None else close_raw
    n = close.shape[0]
    orders = []
    any_sig = le | lx | se | sx
    stops_on = bool(np.any(~np.isnan(sl_stop)) or np.any(~np.isnan(tp_stop)) or more_stops is not None)
    lc, sc, dc = (mode_code(conflicts[0], CONFLICT), mode_code(conflicts[1], CONFLICT),
                  mode_code(conflicts[2], DIR_CONFLICT))
    opp = mode_code(opposite, OPPOSITE, 4)
    acc0 = mode_code(accumulate, ACCUMULATE)
    vp_all = _val_prices(val_price, price, cr)
    for g, cols in enumerate(groups):
        book = Book(cols, init_cash[g], close, price, fees, fixed_fees, slippage, min_size, max_size, gran,
                    allow_partial, lock_cash)
        stops = {}
        if len(cols) == 1:
            bars = np.flatnonzero(any_sig[:, cols[0]])
        else:
            bars = np.flatnonzero(any_sig[:, cols].any(axis=1))
        ptr, last = 0, -1
        while True:
            nxt = bars[ptr] if ptr < len(bars) else n
            hits = {}
            if stops_on and stops:
                upto = min(nxt, n - 1)
                for c, st in stops.items():
                    r = first_stop(st, o, h, lo, cr, max(st.from_bar, last + 1), upto, c)
                    if r is not None:
                        hits[c] = r
            k = min([r[0] for r in hits.values()], default=n)
            bar = min(k, nxt)
            if bar >= n:
                break
            plan = []  # (col, order size, size type, direction, price, slippage on, order value)
            for c in cols:
                pos = book.pos[c]
                vp = vp_all[bar, c]
                st = stops.get(c)
                if st is not None and c in hits and hits[c][0] == bar:
                    mode = 0 if stop_exit is None else int(stop_exit[bar, c])
                    px = cr[bar, c] if mode == 3 else (price[bar, c] if mode == 2 else hits[c][1])
                    # the stop's exit (upon_stop_exit Close): the whole position, accumulation off
                    sz_o, st_o, d_o = _signals_to_size(pos, False, pos > 0, False, pos < 0, np.inf, 0, 0, vp)
                    plan.append((c, sz_o, st_o, d_o, px, mode != 0, "stop"))
                    continue
                if st is not None:
                    advance_trail(st, h, lo, cr, o, max(st.from_bar, last + 1), bar, c)
                if bar != nxt or not any_sig[bar, c]:
                    continue
                a, b2, s1, s2 = bool(le[bar, c]), bool(lx[bar, c]), bool(se[bar, c]), bool(sx[bar, c])
                acc = acc0
                if a or s1:
                    a, b2 = _signal_conflict(pos, a, b2, LONGONLY, lc)
                    s1, s2 = _signal_conflict(pos, s1, s2, SHORTONLY, sc)
                    a, s1 = _dir_conflict(pos, a, s1, dc)
                    a, b2, s1, s2, acc = _opposite_entry(pos, a, b2, s1, s2, opp, acc)
                sz_o, st_o, d_o = _signals_to_size(pos, a, b2, s1, s2, float(size[bar, c]), size_type, acc, vp)
                if sz_o != 0:
                    plan.append((c, sz_o, st_o, d_o, None, True, "signal"))
            if cash_sharing and call_seq == 1:
                plan = plan[::-1]
            elif cash_sharing and call_seq == 3 and len(plan) > 1:
                vals = [_signal_order_value(p[1], p[2], p[3], book.cash, book.pos[p[0]], book.free,
                                            vp_all[bar, p[0]]) for p in plan]
                plan = [plan[j] for j in np.argsort(np.asarray(vals, dtype=float), kind="stable")]
            for c, sz_o, st_o, d_o, px, slip_on, kind in plan:
                before = book.pos[c]
                if d_o == SHORTONLY:
                    sz_o = -sz_o  # as simulate_from_signals_nb: execute flips it back
                filled = book.execute(bar, c, sz_o, st_o, d_o, price=px, slip=slip_on, val_price=vp_all[bar, c])
                after = book.pos[c]
                if after == 0:
                    stops.pop(c, None)
                elif filled and stops_on and kind == "signal":
                    opened = before == 0 or np.sign(after) != np.sign(before)
                    if opened or abs(after) > abs(before):  # opened, reversed or added to (upon_stop_update)
                        stp = _Stop(after > 0, float(cr[bar, c]), float(sl_stop[bar, c]), float(tp_stop[bar, c]),
                                    bool(sl_trail[bar, c]), bar + 1)
                        if more_stops is not None:
                            stp.tsl, stp.start = float(more_stops[0][bar, c]), float(more_stops[1][bar, c])
                            stp.until = bar + max(1, int(more_stops[2][bar, c])) if more_stops[2][bar, c] == more_stops[2][bar, c] else None
                        if stp.active():
                            stops[c] = stp
                        elif opened:
                            stops.pop(c, None)
            last = bar
            if bar == nxt:
                ptr += 1
        orders.extend(book.orders)
    return orders


def simulate_orders(groups, init_cash, close, price, size, size_type, direction, fees, fixed_fees, slippage,
                    min_size, max_size, gran, allow_partial, cash_sharing=False, val_price=np.inf, close_raw=None,
                    lock_cash=False, call_seq=0):
    """from_orders as vectorbt's simulate_from_orders_nb: an order wherever size is not NaN, size and size_type
    as vectorbt's Order (direction per element, 'longonly' / 'shortonly' / 'both'; for 'shortonly' a positive
    size sells), executed by Book.execute; the target types value the group at the valuation price (val_price,
    np.inf = the order price) of the bar, before its orders. With call_seq='auto' and cash sharing the orders of a
    bar run sorted by their approximate value, sells first."""
    orders = []
    cr = close if close_raw is None else close_raw
    has = ~np.isnan(size)
    vp_all = _val_prices(val_price, price, cr)
    st_arr = isinstance(size_type, np.ndarray)
    dir_arr = isinstance(direction, np.ndarray)
    dcode = np.vectorize(direction_code)(direction) if dir_arr else direction_code(direction)
    for g, cols in enumerate(groups):
        book = Book(cols, init_cash[g], close, price, fees, fixed_fees, slippage, min_size, max_size, gran,
                    allow_partial, lock_cash)
        bars = np.flatnonzero(has[:, cols].any(axis=1)) if len(cols) > 1 else np.flatnonzero(has[:, cols[0]])
        for i in bars:
            value = book.cash
            for c in cols:
                if book.pos[c] != 0:
                    value += book.pos[c] * vp_all[i, c]
            seq = list(cols)[::-1] if cash_sharing and call_seq == 1 else list(cols)
            if cash_sharing and call_seq == 3 and len(cols) > 1:
                vals = [_approx_order_value(size[i, c], int(size_type[i, c]) if st_arr else int(size_type),
                                            int(dcode[i, c]) if dir_arr else dcode, book.cash, book.pos[c],
                                            book.free, vp_all[i, c], value) for c in cols]
                seq = [cols[j] for j in np.argsort(np.asarray(vals, dtype=float), kind="stable")]
            for c in seq:
                s = size[i, c]
                if s != s:
                    continue
                if not cash_sharing:
                    value = book.cash + (book.pos[c] * vp_all[i, c] if book.pos[c] != 0 else 0.0)
                book.execute(i, c, s, int(size_type[i, c]) if st_arr else int(size_type),
                             int(dcode[i, c]) if dir_arr else dcode, val_price=vp_all[i, c], value=value)
        orders.extend(book.orders)
    return orders
