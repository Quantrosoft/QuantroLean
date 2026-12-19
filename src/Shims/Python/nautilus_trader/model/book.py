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
"""nautilus_trader.model.book: OrderBook and BookLevel [ORDER-BOOK], measured on nautilus_trader 1.231 (spec37):
- L1_MBP keeps one level per side: add() raises "Invalid book operation: cannot add order for L1_MBP book"; update()
  and an ADD / UPDATE delta replace the side's level, delete() and a size 0 empty the side; update_quote_tick sets
  both sides (a zero size empties that side), update_trade_tick sets both sides to the trade's price and size; each
  of the two raises 1 to the sequence; apply_depth leaves the last level of each side
- L2_MBP keeps one order per price: add() and update() set the level's size (size 0: add does nothing, update removes
  the level), delete() removes the level at the order's price; the level's order carries an id made from the price
  (the original's id is a hash of the price this package does not reproduce: price.raw here)
- L3_MBO keeps the orders by id in arrival order: add() of a known id and update() change the order in place at the
  same price and move it to the end of the new level at another price; size 0 or delete() removes the id; an
  unknown id in update() is added
- every operation (each delta, a depth once, a clear) counts one update; sequence and ts_last only rise (max);
  ts_event / ts_init are ts_last; apply_depth replaces the whole book; reset() zeroes everything
- quotes and trades are refused by L2 / L3 ("cannot update with quote for L2_MBP book"), apply() takes deltas and
  depth only ("invalid order book data type, was <class ...>")
- best_*_size is the first order of the top level; spread / midpoint are doubles or None; check_integrity raises
  "Integrity error: orders in cross [bid ask]" when the best bid is above the best ask
- pprint(num_levels=3): five counter lines and a rounded table (bids | price | asks, asks from the highest of the
  shown levels down, sizes of the level's orders as lists); the table of an empty book has no bottom line; repr is
  "OrderBook <type>", instrument, sequence, ts_last, update_count and the pprint text"""

from ..core.data import Data as _Data
from .data import BookOrder as _BookOrder
from .data import OrderBookDelta as _OrderBookDelta
from .data import OrderBookDeltas as _OrderBookDeltas
from .data import OrderBookDepth10 as _OrderBookDepth10
from .data import QuoteTick as _QuoteTick
from .enums import BookAction as _BookAction
from .enums import BookType as _BookType
from .enums import OrderSide as _OrderSide
from .enums import TimeInForce as _TimeInForce
from .objects import Quantity as _Quantity

__all__ = ["BookLevel", "OrderBook", "py_should_handle_own_book_order"]

_MISSING = object()


def py_should_handle_own_book_order(order) -> bool:
    """[OWN-BOOK-ORDER] True for an order with a limit price (limit, stop limit, limit if touched) whose time in
    force is neither IOC nor FOK; market, stop market, market if touched and market to limit give False"""
    if order is None:
        raise AttributeError("'NoneType' object has no attribute 'has_price_c'")
    if not hasattr(order, "has_price"):
        raise TypeError("Argument 'order' has incorrect type (expected nautilus_trader.model.orders.base.Order, "
                        f"got {type(order).__name__})")
    return bool(order.has_price) and order.time_in_force not in (_TimeInForce.IOC, _TimeInForce.FOK)


class BookLevel:
    """a price level: price, side, orders() in arrival order, size() and exposure() as doubles"""

    def __init__(self, price, side, orders):
        self.price = price
        self.side = _OrderSide(side)
        self._orders = list(orders)

    def orders(self) -> list:
        return list(self._orders)

    def size(self) -> float:
        return float(sum(o.size.as_double() for o in self._orders))

    def exposure(self) -> float:
        return float(sum(o.exposure() for o in self._orders))

    def __repr__(self) -> str:
        return f"BookLevel(price={self.price}, orders=[{', '.join(repr(o) for o in self._orders)}])"


def _table(rows) -> str:
    head = ("bids", "price", "asks")
    widths = [max([len(head[i])] + [len(r[i]) for r in rows]) for i in range(3)]
    bar = [("─" * (w + 2)) for w in widths]
    lines = ["╭" + "┬".join(bar) + "╮",
             "│" + "│".join(f" {head[i].ljust(widths[i])} " for i in range(3)) + "│",
             "├" + "┼".join(bar) + "┤"]
    for r in rows:
        lines.append("│" + "│".join(f" {r[i].ljust(widths[i])} " for i in range(3)) + "│")
    if rows:
        lines.append("╰" + "┴".join(bar) + "╯")
    return "\n".join(lines)


class OrderBook(_Data):
    def __init__(self, instrument_id=_MISSING, book_type=_MISSING):
        given = sum(x is not _MISSING for x in (instrument_id, book_type))
        if given < 2:
            raise TypeError(f"__init__() takes exactly 2 positional arguments ({given} given)")
        self.instrument_id = instrument_id
        self.book_type = _BookType(book_type)
        self._sides = {_OrderSide.BUY: {}, _OrderSide.SELL: {}}
        self._ids = {}
        self.sequence = 0
        self.ts_last = 0
        self.update_count = 0

    # --- state ---------------------------------------------------------------------------------------------------
    @property
    def ts_event(self) -> int:
        return self.ts_last

    @property
    def ts_init(self) -> int:
        return self.ts_last

    def _touch(self, ts_event: int, sequence: int) -> None:
        self.update_count += 1
        if sequence > self.sequence:
            self.sequence = int(sequence)
        if ts_event > self.ts_last:
            self.ts_last = int(ts_event)

    def _name(self) -> str:
        return self.book_type.name

    def _levels(self, side) -> list:
        book = self._sides[side]
        keys = sorted(book, reverse=(side == _OrderSide.BUY))
        return [BookLevel(book[k][0].price, side, book[k]) for k in keys]

    def _top(self, side):
        book = self._sides[side]
        if not book:
            return None
        k = max(book) if side == _OrderSide.BUY else min(book)
        return book[k]

    # --- changes -------------------------------------------------------------------------------------------------
    def _set_level(self, order) -> None:
        side = self._sides[order.side]
        if self.book_type == _BookType.L1_MBP:
            side.clear()
        if order.size.raw <= 0:
            side.pop(order.price.raw, None)
            return
        side[order.price.raw] = [_BookOrder(order.side, order.price, order.size, order.price.raw)]

    def _remove_id(self, order_id) -> None:
        where = self._ids.pop(order_id, None)
        if where is None:
            return
        side, raw = where
        level = self._sides[side].get(raw)
        if level is None:
            return
        level[:] = [o for o in level if o.order_id != order_id]
        if not level:
            del self._sides[side][raw]

    def _upsert_l3(self, order) -> None:
        if order.size.raw <= 0:
            self._remove_id(order.order_id)
            return
        where = self._ids.get(order.order_id)
        if where == (order.side, order.price.raw):
            level = self._sides[order.side][order.price.raw]
            for i, o in enumerate(level):
                if o.order_id == order.order_id:
                    level[i] = order
                    return
        if where is not None:
            self._remove_id(order.order_id)
        self._sides[order.side].setdefault(order.price.raw, []).append(order)
        self._ids[order.order_id] = (order.side, order.price.raw)

    def _add(self, order) -> None:
        if self.book_type == _BookType.L3_MBO:
            self._upsert_l3(order)
        elif order.size.raw > 0:
            self._set_level(order)

    def _update(self, order) -> None:
        if self.book_type == _BookType.L3_MBO:
            self._upsert_l3(order)
        else:
            self._set_level(order)

    def _delete(self, order) -> None:
        if self.book_type == _BookType.L3_MBO:
            self._remove_id(order.order_id)
        elif self.book_type == _BookType.L1_MBP:
            if order.side in self._sides:
                self._sides[order.side].clear()
        elif order.side in self._sides:
            self._sides[order.side].pop(order.price.raw, None)

    def _clear_side(self, side) -> None:
        self._sides[side].clear()
        self._ids = {k: v for k, v in self._ids.items() if v[0] != side}

    def add(self, order, ts_event: int, flags: int = 0, sequence: int = 0) -> None:
        if self.book_type == _BookType.L1_MBP:
            raise RuntimeError(f"Invalid book operation: cannot add order for {self._name()} book")
        self._add(order)
        self._touch(ts_event, sequence)

    def update(self, order, ts_event: int, flags: int = 0, sequence: int = 0) -> None:
        self._update(order)
        self._touch(ts_event, sequence)

    def delete(self, order, ts_event: int, flags: int = 0, sequence: int = 0) -> None:
        self._delete(order)
        self._touch(ts_event, sequence)

    def clear(self, ts_event: int, sequence: int = 0) -> None:
        self._clear_side(_OrderSide.BUY)
        self._clear_side(_OrderSide.SELL)
        self._touch(ts_event, sequence)

    def clear_bids(self, ts_event: int, sequence: int = 0) -> None:
        self._clear_side(_OrderSide.BUY)
        self._touch(ts_event, sequence)

    def clear_asks(self, ts_event: int, sequence: int = 0) -> None:
        self._clear_side(_OrderSide.SELL)
        self._touch(ts_event, sequence)

    def apply_delta(self, delta) -> None:
        action, order = delta.action, delta.order
        if action == _BookAction.ADD:
            if self.book_type == _BookType.L1_MBP:
                self._update(order)
            else:
                self._add(order)
        elif action == _BookAction.UPDATE:
            self._update(order)
        elif action == _BookAction.DELETE:
            self._delete(order)
        elif action == _BookAction.CLEAR:
            self._clear_side(_OrderSide.BUY)
            self._clear_side(_OrderSide.SELL)
        self._touch(delta.ts_event, delta.sequence)

    def apply_deltas(self, deltas) -> None:
        for delta in deltas.deltas:
            self.apply_delta(delta)

    def apply_depth(self, depth) -> None:
        orders = [o for o in list(depth.bids) + list(depth.asks)
                  if o.side in (_OrderSide.BUY, _OrderSide.SELL) and o.size.raw > 0]
        if self.book_type != _BookType.L1_MBP:
            self._clear_side(_OrderSide.BUY)
            self._clear_side(_OrderSide.SELL)
        for o in orders:
            self._set_level(o)
        self._touch(depth.ts_event, depth.sequence)

    def apply(self, data) -> None:
        if isinstance(data, _OrderBookDelta):
            self.apply_delta(data)
        elif isinstance(data, _OrderBookDeltas):
            self.apply_deltas(data)
        elif isinstance(data, _OrderBookDepth10):
            self.apply_depth(data)
        else:
            raise RuntimeError(f"invalid order book data type, was {type(data)}")

    def update_quote_tick(self, tick) -> None:
        if self.book_type != _BookType.L1_MBP:
            raise RuntimeError(f"Invalid book operation: cannot update with quote for {self._name()} book")
        self._set_level(_BookOrder(_OrderSide.BUY, tick.bid_price, tick.bid_size, 0))
        self._set_level(_BookOrder(_OrderSide.SELL, tick.ask_price, tick.ask_size, 0))
        self._touch(tick.ts_event, self.sequence + 1)

    def update_trade_tick(self, tick) -> None:
        if self.book_type != _BookType.L1_MBP:
            raise RuntimeError(f"Invalid book operation: cannot update with trade for {self._name()} book")
        self._set_level(_BookOrder(_OrderSide.BUY, tick.price, tick.size, 0))
        self._set_level(_BookOrder(_OrderSide.SELL, tick.price, tick.size, 0))
        self._touch(tick.ts_event, self.sequence + 1)

    def reset(self) -> None:
        self._sides = {_OrderSide.BUY: {}, _OrderSide.SELL: {}}
        self._ids = {}
        self.sequence = 0
        self.ts_last = 0
        self.update_count = 0

    # --- queries -------------------------------------------------------------------------------------------------
    def bids(self) -> list:
        return self._levels(_OrderSide.BUY)

    def asks(self) -> list:
        return self._levels(_OrderSide.SELL)

    def best_bid_price(self):
        top = self._top(_OrderSide.BUY)
        return top[0].price if top else None

    def best_ask_price(self):
        top = self._top(_OrderSide.SELL)
        return top[0].price if top else None

    def best_bid_size(self):
        top = self._top(_OrderSide.BUY)
        return top[0].size if top else None

    def best_ask_size(self):
        top = self._top(_OrderSide.SELL)
        return top[0].size if top else None

    def spread(self):
        bid, ask = self.best_bid_price(), self.best_ask_price()
        if bid is None or ask is None:
            return None
        return ask.as_double() - bid.as_double()

    def midpoint(self):
        bid, ask = self.best_bid_price(), self.best_ask_price()
        if bid is None or ask is None:
            return None
        return (ask.as_double() + bid.as_double()) / 2.0

    def _against(self, order_side) -> list:
        return self.asks() if _OrderSide(order_side) == _OrderSide.BUY else self.bids()

    def get_avg_px_for_quantity(self, quantity, order_side) -> float:
        target = quantity.as_double()
        filled = cost = 0.0
        for level in self._against(order_side):
            take = min(level.size(), target - filled)
            cost += take * level.price.as_double()
            filled += take
            if filled >= target:
                break
        return cost / filled if filled > 0 else 0.0

    def get_worst_px_for_quantity(self, quantity, order_side):
        target = quantity.as_double()
        filled = 0.0
        worst = None
        for level in self._against(order_side):
            worst = level.price
            filled += level.size()
            if filled >= target:
                break
        return worst

    def get_quantity_for_price(self, price, order_side) -> float:
        p = price.as_double()
        if _OrderSide(order_side) == _OrderSide.BUY:
            return float(sum(lv.size() for lv in self.asks() if lv.price.as_double() <= p))
        return float(sum(lv.size() for lv in self.bids() if lv.price.as_double() >= p))

    def get_quantity_at_level(self, price, order_side, size_precision: int):
        side = _OrderSide.SELL if _OrderSide(order_side) == _OrderSide.BUY else _OrderSide.BUY
        level = self._sides[side].get(price.raw)
        size = sum(o.size.as_double() for o in level) if level else 0.0
        return _Quantity(size, size_precision)

    def get_all_crossed_levels(self, order_side, price, size_prec: int) -> list:
        p = price.as_double()
        if _OrderSide(order_side) == _OrderSide.BUY:
            levels = [lv for lv in self.asks() if lv.price.as_double() <= p]
        else:
            levels = [lv for lv in self.bids() if lv.price.as_double() >= p]
        return [(lv.price, _Quantity(lv.size(), size_prec)) for lv in levels]

    def simulate_fills(self, order, price_prec: int, size_prec: int, is_aggressive: bool) -> list:
        """the levels an order would take, best first, up to its leaves quantity and its limit price (not measured
        against the original; the backtest venue of this package does its own matching)"""
        limit = getattr(order, "price", None)
        left = order.leaves_qty.as_double()
        fills = []
        for level in self._against(order.side):
            if limit is not None and order.side == _OrderSide.BUY and level.price > limit:
                break
            if limit is not None and order.side == _OrderSide.SELL and level.price < limit:
                break
            take = min(level.size(), left)
            if take <= 0:
                break
            fills.append((level.price, _Quantity(take, size_prec)))
            left -= take
        return fills

    def check_integrity(self) -> None:
        bid, ask = self.best_bid_price(), self.best_ask_price()
        if bid is not None and ask is not None and bid > ask:
            raise RuntimeError(f"Integrity error: orders in cross [{bid} {ask}]")

    def to_quote_tick(self):
        bid, ask = self._top(_OrderSide.BUY), self._top(_OrderSide.SELL)
        if not bid or not ask:
            return None
        return _QuoteTick(self.instrument_id, bid[0].price, ask[0].price, bid[0].size, ask[0].size, self.ts_last,
                         self.ts_last)

    # --- text ----------------------------------------------------------------------------------------------------
    def pprint(self, num_levels: int = 3) -> str:
        asks, bids = self.asks(), self.bids()
        rows = []
        for level in reversed(asks[:num_levels]):
            rows.append(("", str(level.price), "[" + ", ".join(str(o.size) for o in level.orders()) + "]"))
        for level in bids[:num_levels]:
            rows.append(("[" + ", ".join(str(o.size) for o in level.orders()) + "]", str(level.price), ""))
        head = (f"bid_levels: {len(bids)}\nask_levels: {len(asks)}\nsequence: {self.sequence}\n"
                f"update_count: {self.update_count}\nts_last: {self.ts_last}\n")
        return head + _table(rows)

    def __repr__(self) -> str:
        return (f"OrderBook {self._name()}\ninstrument: {self.instrument_id}\nsequence: {self.sequence}\n"
                f"ts_last: {self.ts_last}\nupdate_count: {self.update_count}\n{self.pprint()}")
