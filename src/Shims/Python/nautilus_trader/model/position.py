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
"""nautilus_trader.model.position: a position built from its fills.

[POSITION] measured on the original: every fill's commission is taken off realized_pnl in full; a closing fill adds
(close - open) * qty * multiplier (short: open - close) to realized_pnl; avg_px_open is the quantity weighted entry
price, avg_px_close the quantity weighted exit price; realized_return = (avg close - avg open) / avg open (short:
the other way round). A fill that crosses zero flips the side and keeps avg_px_open, ts_closed and the closing
order (the engine splits such a fill itself, so it never reaches apply())."""
from decimal import Decimal

from nautilus_trader.model.enums import OrderSide, PositionSide
from nautilus_trader.model.objects import Money, Quantity


class Position:
    def __init__(self, instrument, fill):
        self.trader_id = fill.trader_id
        self.strategy_id = fill.strategy_id
        self.instrument_id = fill.instrument_id
        self.id = fill.position_id
        self.account_id = fill.account_id
        self.opening_order_id = fill.client_order_id
        self.closing_order_id = None
        self.entry = fill.order_side
        self.side = PositionSide.FLAT
        self.signed_qty = 0.0
        self.quantity = Quantity.zero(instrument.size_precision)
        self.peak_qty = Quantity.zero(instrument.size_precision)
        self.price_precision = instrument.price_precision
        self.size_precision = instrument.size_precision
        self.multiplier = instrument.multiplier
        self.is_inverse = bool(getattr(instrument, "is_inverse", False))
        self.instrument_class = getattr(instrument, "instrument_class", None)
        self.quote_currency = instrument.quote_currency
        self.base_currency = getattr(instrument, "base_currency", None)
        self.settlement_currency = instrument.get_settlement_currency() if hasattr(
            instrument, "get_settlement_currency") else instrument.quote_currency
        self.is_spot_currency = self.base_currency is not None and getattr(instrument, "is_spot", True)
        self.avg_px_open = 0.0
        self.avg_px_close = 0.0
        self.realized_return = 0.0
        self.realized_pnl = Money(0, self.settlement_currency)
        self.ts_init = fill.ts_init
        self.ts_opened = fill.ts_event
        self.ts_last = fill.ts_event
        self.ts_closed = 0
        self.duration_ns = 0
        self._events = []
        self._trade_ids = []
        self._commissions = {}
        self._buy_qty = 0.0
        self._sell_qty = 0.0
        self._closed_qty = 0.0
        self.adjustments = []
        self.apply(fill)

    # ------------------------------------------------------------------ views

    @property
    def symbol(self):
        return self.instrument_id.symbol

    @property
    def venue(self):
        return self.instrument_id.venue

    @property
    def client_order_ids(self) -> list:
        return sorted({e.client_order_id for e in self._events}, key=str)

    @property
    def venue_order_ids(self) -> list:
        return sorted({e.venue_order_id for e in self._events}, key=str)

    @property
    def trade_ids(self) -> list:
        return list(self._trade_ids)

    @property
    def events(self) -> list:
        return list(self._events)

    @property
    def last_event(self):
        return self._events[-1]

    @property
    def last_trade_id(self):
        return self._trade_ids[-1] if self._trade_ids else None

    @property
    def event_count(self) -> int:
        return len(self._events)

    @property
    def is_long(self) -> bool:
        return self.side == PositionSide.LONG

    @property
    def is_short(self) -> bool:
        return self.side == PositionSide.SHORT

    @property
    def is_open(self) -> bool:
        return self.side != PositionSide.FLAT

    @property
    def is_closed(self) -> bool:
        return self.side == PositionSide.FLAT

    def commissions(self) -> list:
        return list(self._commissions.values())

    def signed_decimal_qty(self) -> Decimal:
        q = self.quantity.as_decimal()
        return -q if self.side == PositionSide.SHORT else q

    def is_opposite_side(self, side) -> bool:
        return self.entry != side

    def closing_order_side(self):
        if self.side == PositionSide.LONG:
            return OrderSide.SELL
        if self.side == PositionSide.SHORT:
            return OrderSide.BUY
        return OrderSide.NO_ORDER_SIDE

    @staticmethod
    def side_from_order_side(side):
        if side == OrderSide.BUY:
            return PositionSide.LONG
        if side == OrderSide.SELL:
            return PositionSide.SHORT
        raise ValueError(f"invalid `OrderSide`, was {side}")

    def info(self) -> str:
        if self.side == PositionSide.FLAT:
            return f"FLAT {self.instrument_id}"
        return f"{self.side.name} {self.quantity.to_formatted_str()} {self.instrument_id}"

    def __repr__(self) -> str:
        return f"Position({self.info()}, id={self.id})"

    __str__ = __repr__

    def __eq__(self, other) -> bool:
        return isinstance(other, Position) and self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    # ------------------------------------------------------------------ pnl

    def _pnl_float(self, avg_px_open: float, avg_px_close: float, quantity: float) -> float:
        diff = avg_px_close - avg_px_open if self.side != PositionSide.SHORT else avg_px_open - avg_px_close
        return diff * quantity * float(self.multiplier)

    def calculate_pnl(self, avg_px_open, avg_px_close, quantity) -> Money:
        return Money(self._pnl_float(float(avg_px_open), float(avg_px_close), float(quantity)),
                     self.settlement_currency)

    def unrealized_pnl(self, price) -> Money:
        if self.side == PositionSide.FLAT:
            return Money(0, self.settlement_currency)
        return self.calculate_pnl(self.avg_px_open, float(price), float(self.quantity))

    def total_pnl(self, price) -> Money:
        return Money(self.realized_pnl.as_double() + self.unrealized_pnl(price).as_double(),
                     self.settlement_currency)

    def notional_value(self, price, target_currency=None, conversion_price=None) -> Money:
        cur = target_currency or self.quote_currency
        value = float(self.quantity) * float(self.multiplier) * float(price)
        if conversion_price is not None:
            value *= float(conversion_price)
        return Money(value, cur)

    def cross_notional_value(self, price, quote_price, base_price, target_currency) -> Money:
        return Money(float(self.quantity) * float(self.multiplier) * float(price), target_currency)

    # ------------------------------------------------------------------ fills

    def apply(self, fill):
        if fill.trade_id in self._trade_ids:
            raise KeyError(f"'fill.trade_id' {fill.trade_id} already contained in '_trade_ids' collection")
        self._events.append(fill)
        self._trade_ids.append(fill.trade_id)
        if fill.commission is not None:
            cur = fill.commission.currency
            prev = self._commissions.get(cur)
            self._commissions[cur] = fill.commission if prev is None else prev + fill.commission
        qty = float(fill.last_qty)
        px = float(fill.last_px)
        pnl = 0.0
        if fill.order_side == OrderSide.BUY:
            if self.signed_qty < 0:
                pnl = self._close(px, min(qty, -self.signed_qty))
            else:
                self._open(px, qty)
            self._buy_qty += qty
            self.signed_qty = round(self.signed_qty + qty, self.size_precision)
        else:
            if self.signed_qty > 0:
                pnl = self._close(px, min(qty, self.signed_qty))
            else:
                self._open(px, qty)
            self._sell_qty += qty
            self.signed_qty = round(self.signed_qty - qty, self.size_precision)
        comm = fill.commission.as_double() if (
            fill.commission is not None and fill.commission.currency == self.settlement_currency) else 0.0
        self.realized_pnl = Money(self.realized_pnl.as_double() + pnl - comm, self.settlement_currency)
        self.quantity = Quantity(abs(self.signed_qty), self.size_precision)
        if self.quantity > self.peak_qty:
            self.peak_qty = self.quantity
        self.ts_last = fill.ts_event
        if self.signed_qty > 0:
            self.side = PositionSide.LONG
        elif self.signed_qty < 0:
            self.side = PositionSide.SHORT
        else:
            self.side = PositionSide.FLAT
            self.closing_order_id = fill.client_order_id
            self.ts_closed = fill.ts_event
            self.duration_ns = self.ts_closed - self.ts_opened

    def _open(self, px: float, qty: float):
        held = abs(self.signed_qty)
        self.avg_px_open = px if held == 0 else (self.avg_px_open * held + px * qty) / (held + qty)

    def _close(self, px: float, qty: float) -> float:
        prev = self._closed_qty
        self.avg_px_close = px if prev == 0 else (self.avg_px_close * prev + px * qty) / (prev + qty)
        self._closed_qty = prev + qty
        if self.avg_px_open:
            if self.signed_qty > 0:
                self.realized_return = (self.avg_px_close - self.avg_px_open) / self.avg_px_open
            else:
                self.realized_return = (self.avg_px_open - self.avg_px_close) / self.avg_px_open
        side = self.side
        self.side = PositionSide.LONG if self.signed_qty > 0 else PositionSide.SHORT
        out = self._pnl_float(self.avg_px_open, px, qty)
        self.side = side
        return out

    def purge_events_for_order(self, client_order_id) -> None:
        keep = [e for e in self._events if e.client_order_id != client_order_id]
        self._events = keep
        self._trade_ids = [e.trade_id for e in keep]

    def apply_adjustment(self, adjustment):
        self.adjustments.append(adjustment)

    def to_dict(self) -> dict:
        return {"position_id": str(self.id), "trader_id": str(self.trader_id), "strategy_id": str(self.strategy_id),
                "instrument_id": str(self.instrument_id), "account_id": str(self.account_id),
                "opening_order_id": str(self.opening_order_id),
                "closing_order_id": str(self.closing_order_id) if self.closing_order_id is not None else None,
                "entry": self.entry.name, "side": self.side.name, "signed_qty": self.signed_qty,
                "quantity": str(self.quantity), "peak_qty": str(self.peak_qty), "ts_init": self.ts_init,
                "ts_opened": self.ts_opened, "ts_last": self.ts_last,
                "ts_closed": self.ts_closed if self.ts_closed else None, "duration_ns": self.duration_ns or None,
                "avg_px_open": self.avg_px_open, "avg_px_close": self.avg_px_close or None,
                "quote_currency": str(self.quote_currency),
                "base_currency": str(self.base_currency) if self.base_currency is not None else None,
                "settlement_currency": str(self.settlement_currency),
                "commissions": sorted(str(c) for c in self._commissions.values()) or None,
                "realized_return": round(self.realized_return, 5), "realized_pnl": str(self.realized_pnl)}


__all__ = ["Position"]
