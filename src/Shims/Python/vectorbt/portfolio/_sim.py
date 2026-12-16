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
of a group are processed in column order.

Book keeping per group: cash (short sales add their proceeds), free cash (what new positions may use: a short
position ties up its entry value twice, like vectorbt) and per column the position (negative = short) and the
entry value of a short position (its debt). Every order: price = order price (close by default) moved against the
trader by the slippage - a stop exit by default at the stop price without slippage, as vectorbt's
stop_exit_price StopLimit; fees = size x price x fees + fixed fees."""
from __future__ import annotations

import numpy as np

BUY, SELL = 0, 1
SIZE_TYPES = {"amount": 0, "value": 1, "percent": 2, "targetamount": 3, "targetvalue": 4, "targetpercent": 5}


class Book:
    """cash and positions of one group; records every filled order"""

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
        self.allow_partial, self.lock_cash = allow_partial, lock_cash
        self.orders = []  # (col, idx, size, price, fees, side)

    def value(self, i) -> float:
        """group value at bar i (positions at the close of bar i)"""
        v = self.cash
        for c in self.cols:
            p = self.pos[c]
            if p:
                v += p * self.close[i, c]
        return v

    def _adj(self, i, c, side, price=None, slip=True):
        p = self.price[i, c] if price is None else price
        s = self.slip[i, c] if slip else 0.0
        return p * (1.0 + s) if side == BUY else p * (1.0 - s)

    def _round(self, size, i, c):
        g = self.gran[i, c]
        if g == g and g > 0:
            size = np.floor(size / g + 1e-9) * g
        return size

    def affordable(self, i, c, adj_price, free=None) -> float:
        """the largest size a new position can have with the free cash"""
        f = self.fees[i, c]
        fc = self.free if free is None else free
        fc -= self.fixed[i, c]
        if fc <= 0 or adj_price <= 0:
            return 0.0
        return fc / (adj_price * (1.0 + f))

    def order(self, i, c, size, side, price=None, slip=True) -> bool:
        """fill `size` (> 0) at bar i on side BUY/SELL; a size above what free cash allows is cut (allow_partial)
        or refused. Closing (part of) an opposite position needs no cash. Returns whether an order was filled.
        slip=False: the price as it is (a stop exit as a limit order)."""
        if not size > 0 or size != size:
            return False
        adj = self._adj(i, c, side, price, slip)
        if not adj > 0:
            return False
        pos = self.pos[c]
        closing = min(size, -pos) if side == BUY and pos < 0 else (min(size, pos) if side == SELL and pos > 0 else 0.0)
        opening = size - closing
        if opening > 0:
            mx = self.max_size[i, c]
            if mx == mx and opening > mx:
                opening = mx
            # cash after the closing part: an opening part may use it
            f = self.fees[i, c]
            free_after = self.free
            if closing > 0:
                if side == BUY:  # covering a short frees twice its debt share minus its cost
                    share = self.debt[c] * closing / -pos
                    free_after += 2 * share - closing * adj * (1 + f)
                else:
                    free_after += closing * adj * (1 - f)
                fixed_part = 0.0
            else:
                fixed_part = self.fixed[i, c]
            avail = (free_after - fixed_part) / (adj * (1 + f)) if adj > 0 else 0.0
            if opening > avail * (1 + 1e-12):
                if not self.allow_partial:
                    opening = 0.0
                else:
                    opening = max(avail, 0.0)
        size = closing + opening
        size = self._round(size, i, c) if self.gran[i, c] == self.gran[i, c] else size
        if size < self.min_size[i, c] or not size > 0:
            return False
        closing = min(closing, size)
        opening = size - closing
        fees = size * adj * self.fees[i, c] + self.fixed[i, c]
        fc_close = fees * (closing / size)
        fc_open = fees - fc_close
        if side == BUY:
            if closing > 0:  # cover
                share = self.debt[c] * closing / -pos
                self.cash -= closing * adj + fc_close
                self.free += 2 * share - closing * adj - fc_close
                self.debt[c] -= share
                self.pos[c] += closing
            if opening > 0:
                self.cash -= opening * adj + fc_open
                self.free -= opening * adj + fc_open
                self.pos[c] += opening
        else:
            if closing > 0:
                self.cash += closing * adj - fc_close
                self.free += closing * adj - fc_close
                self.pos[c] -= closing
            if opening > 0:  # short sale
                self.cash += opening * adj - fc_open
                self.free -= opening * adj + fc_open
                self.debt[c] += opening * adj
                self.pos[c] -= opening
        if abs(self.pos[c]) < 1e-12:
            self.pos[c] = 0.0
            self.debt[c] = 0.0
        self.orders.append((c, i, size, adj, fees, side))
        return True


# ---------------------------------------------------------------------------------------------------- signals
class _Stop:
    """the stops of one open position"""
    __slots__ = ("long", "entry", "base", "sl", "tp", "trail", "from_bar")

    def __init__(self, long, entry, sl, tp, trail, from_bar):
        self.long, self.entry, self.base = long, entry, entry
        self.sl, self.tp, self.trail, self.from_bar = sl, tp, trail, from_bar

    def active(self):
        return self.sl == self.sl or self.tp == self.tp


def _ohlc(o, h, lo, c, a, b, col):
    cc = c[a:b + 1, col]
    oo = o[a:b + 1, col]
    oo = np.where(np.isnan(oo), cc, oo)
    hh = h[a:b + 1, col]
    hh = np.where(np.isnan(hh), np.maximum(oo, cc), hh)
    ll = lo[a:b + 1, col]
    ll = np.where(np.isnan(ll), np.minimum(oo, cc), ll)
    return oo, hh, ll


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
    for hit in (hit_sl, hit_tp):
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
    st.from_bar = max(st.from_bar, b + 1)


def _resolve(le, lx, se, sx, pos, mode):
    """conflicting signals of one bar (upon_long_conflict, upon_short_conflict, upon_dir_conflict)"""
    lc, sc, dc = mode
    if le and lx:
        if lc == "entry":
            lx = False
        elif lc == "exit":
            le = False
        elif lc == "adjacent":
            le, lx = (pos > 0, pos <= 0) if pos else (False, False)
        elif lc == "opposite":
            le, lx = (pos <= 0, pos > 0) if pos else (False, False)
        else:
            le = lx = False
    if se and sx:
        if sc == "entry":
            sx = False
        elif sc == "exit":
            se = False
        elif sc == "adjacent":
            se, sx = (pos < 0, pos >= 0) if pos else (False, False)
        elif sc == "opposite":
            se, sx = (pos >= 0, pos < 0) if pos else (False, False)
        else:
            se = sx = False
    if le and se:
        if dc == "long":
            se = False
        elif dc == "short":
            le = False
        elif dc == "adjacent":
            le, se = (pos > 0, pos < 0)
        elif dc == "opposite":
            le, se = (pos < 0, pos > 0)
        else:
            le = se = False
    return le, lx, se, sx


def _entry_size(book: Book, i, c, size, stype, side, free=None):
    """the size of a new position (or an addition) for size and size_type"""
    adj = book._adj(i, c, side)
    if stype == 0:
        s = size
    elif stype == 1:
        s = size / adj if adj > 0 else 0.0
    elif stype == 2:
        avail = book.affordable(i, c, adj, free)
        return avail * size
    else:
        s = size
    if s == np.inf:
        return book.affordable(i, c, adj, free)
    return abs(s)


def simulate_signals(groups, init_cash, cash_sharing, close, price, o, h, lo, le, lx, se, sx, size, size_type,
                     fees, fixed_fees, slippage, min_size, max_size, gran, sl_stop, tp_stop, sl_trail,
                     accumulate, conflicts, opposite, allow_partial, stop_exit=None, close_raw=None):
    """all groups; returns the list of filled orders (col, idx, size, price, fees, side) in fill order per group.
    stop_exit (per element, vectorbt's StopExitPrice): 0 StopLimit - the stop price without slippage (the default),
    1 StopMarket - the stop price with slippage, 2 Price - the bar's order price, 3 Close - the bar's close, both
    with slippage. close values the positions (forward-filled); close_raw (as given, NaN kept) is the close of the
    stops - their entry price and the bar fallbacks - as in vectorbt's simulation"""
    cr = close if close_raw is None else close_raw
    n = close.shape[0]
    orders = []
    any_sig = le | lx | se | sx
    stops_on = bool(np.any(~np.isnan(sl_stop)) or np.any(~np.isnan(tp_stop)))
    for g, cols in enumerate(groups):
        book = Book(cols, init_cash[g], close, price, fees, fixed_fees, slippage, min_size, max_size, gran,
                    allow_partial)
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
            for c in cols:
                st = stops.get(c)
                if st is not None and c in hits and hits[c][0] == bar:
                    pos = book.pos[c]
                    side = SELL if pos > 0 else BUY
                    mode = 0 if stop_exit is None else int(stop_exit[bar, c])
                    px = cr[bar, c] if mode == 3 else (price[bar, c] if mode == 2 else hits[c][1])
                    book.order(bar, c, abs(pos), side, price=px, slip=mode != 0)
                    del stops[c]
                    continue
                if st is not None:
                    advance_trail(st, h, lo, cr, o, max(st.from_bar, last + 1), bar, c)
                if bar != nxt or not any_sig[bar, c]:
                    continue
                pos = book.pos[c]
                a, b2, s1, s2 = _resolve(le[bar, c], lx[bar, c], se[bar, c], sx[bar, c], pos, conflicts)
                if not (a or b2 or s1 or s2):
                    continue
                sz, stp = size[bar, c], size_type
                acc = accumulate
                opened = None
                if pos == 0:
                    if a:
                        if book.order(bar, c, _entry_size(book, bar, c, sz, stp, BUY), BUY):
                            opened = True
                    elif s1:
                        if book.order(bar, c, _entry_size(book, bar, c, sz, stp, SELL), SELL):
                            opened = False
                elif pos > 0:
                    if s1 and opposite != "ignore":
                        if opposite in ("close", "closereduce"):
                            book.order(bar, c, pos, SELL)
                        else:
                            free = book.free + pos * book._adj(bar, c, SELL) * (1 - fees[bar, c])
                            extra = _entry_size(book, bar, c, sz, stp, SELL, free)
                            if book.order(bar, c, pos + extra, SELL) and book.pos[c] < 0:
                                opened = False
                            stops.pop(c, None)
                    elif b2:
                        if acc in (True, "both", "removeonly") and stp == 0 and sz != np.inf:
                            book.order(bar, c, min(abs(sz), pos), SELL)
                        else:
                            book.order(bar, c, pos, SELL)
                    elif a and acc in (True, "both", "addonly"):
                        if book.order(bar, c, _entry_size(book, bar, c, sz, stp, BUY), BUY):
                            opened = True
                else:
                    if a and opposite != "ignore":
                        if opposite in ("close", "closereduce"):
                            book.order(bar, c, -pos, BUY)
                        else:
                            share = book.debt[c]
                            free = book.free + 2 * share - (-pos) * book._adj(bar, c, BUY) * (1 + fees[bar, c])
                            extra = _entry_size(book, bar, c, sz, stp, BUY, free)
                            if book.order(bar, c, -pos + extra, BUY) and book.pos[c] > 0:
                                opened = True
                            stops.pop(c, None)
                    elif s2:
                        if acc in (True, "both", "removeonly") and stp == 0 and sz != np.inf:
                            book.order(bar, c, min(abs(sz), -pos), BUY)
                        else:
                            book.order(bar, c, -pos, BUY)
                    elif s1 and acc in (True, "both", "addonly"):
                        if book.order(bar, c, _entry_size(book, bar, c, sz, stp, SELL), SELL):
                            opened = False
                if book.pos[c] == 0:
                    stops.pop(c, None)
                elif opened is not None and stops_on:
                    st = _Stop(opened, float(cr[bar, c]), float(sl_stop[bar, c]), float(tp_stop[bar, c]),
                               bool(sl_trail[bar, c]), bar + 1)
                    if st.active():
                        stops[c] = st
            last = bar
            if bar == nxt:
                ptr += 1
        orders.extend(book.orders)
    return orders


def simulate_orders(groups, init_cash, close, price, size, size_type, direction, fees, fixed_fees, slippage,
                    min_size, max_size, gran, allow_partial):
    """from_orders: an order wherever size is not NaN (positive = buy, negative = sell; target types set the
    position); direction 'longonly' / 'shortonly' limits where the position may go"""
    orders = []
    has = ~np.isnan(size)
    for g, cols in enumerate(groups):
        book = Book(cols, init_cash[g], close, price, fees, fixed_fees, slippage, min_size, max_size, gran,
                    allow_partial)
        bars = np.flatnonzero(has[:, cols].any(axis=1)) if len(cols) > 1 else np.flatnonzero(has[:, cols[0]])
        for i in bars:
            for c in cols:
                s = size[i, c]
                if s != s:
                    continue
                st = size_type[i, c] if isinstance(size_type, np.ndarray) else size_type
                pos = book.pos[c]
                p = book.price[i, c]
                if st == 0:
                    delta = s
                elif st == 1:
                    delta = s / p if p > 0 else 0.0
                elif st == 2:
                    side = BUY if s > 0 else SELL
                    if (side == BUY and pos >= 0) or (side == SELL and pos <= 0):
                        delta = np.sign(s) * book.affordable(i, c, book._adj(i, c, side)) * abs(s)
                    else:
                        delta = s * abs(pos)
                elif st == 3:
                    delta = s - pos
                elif st == 4:
                    delta = s / p - pos if p > 0 else 0.0
                else:
                    delta = s * book.value(i) / p - pos if p > 0 else 0.0
                d = direction[i, c] if isinstance(direction, np.ndarray) else direction
                if d == "longonly" and pos + delta < 0:
                    delta = -pos
                elif d == "shortonly" and pos + delta > 0:
                    delta = -pos
                if delta == np.inf:
                    delta = book.affordable(i, c, book._adj(i, c, BUY)) - max(pos, 0)
                elif delta == -np.inf:
                    delta = -(max(pos, 0) + book.affordable(i, c, book._adj(i, c, SELL)))
                if delta > 0:
                    book.order(i, c, delta, BUY)
                elif delta < 0:
                    book.order(i, c, -delta, SELL)
        orders.extend(book.orders)
    return orders
