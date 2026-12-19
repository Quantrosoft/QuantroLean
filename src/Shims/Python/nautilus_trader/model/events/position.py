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
"""nautilus_trader.model.events.position: PositionOpened / PositionChanged / PositionClosed, a snapshot of the
position after the fill that caused them"""
from nautilus_trader.core.message import Event
from nautilus_trader.model.enums import OrderSide, PositionSide
from nautilus_trader.model.objects import Money


class PositionEvent(Event):
    def __init__(self, trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id,
                 closing_order_id, entry, side, signed_qty, quantity, peak_qty, last_qty, last_px, currency,
                 avg_px_open, avg_px_close, realized_return, realized_pnl, unrealized_pnl, event_id, ts_opened,
                 ts_closed, duration_ns, ts_event, ts_init):
        self.trader_id = trader_id
        self.strategy_id = strategy_id
        self.instrument_id = instrument_id
        self.position_id = position_id
        self.account_id = account_id
        self.opening_order_id = opening_order_id
        self.closing_order_id = closing_order_id
        self.entry = OrderSide(int(entry))
        self.side = PositionSide(int(side))
        self.signed_qty = float(signed_qty)
        self.quantity = quantity
        self.peak_qty = peak_qty
        self.last_qty = last_qty
        self.last_px = last_px
        self.currency = currency
        self.avg_px_open = float(avg_px_open)
        self.avg_px_close = float(avg_px_close)
        self.realized_return = float(realized_return)
        self.realized_pnl = realized_pnl
        self.unrealized_pnl = unrealized_pnl
        self._event_id = event_id
        self.ts_opened = int(ts_opened)
        self.ts_closed = int(ts_closed)
        self.duration_ns = int(duration_ns)
        self._ts_event = int(ts_event)
        self._ts_init = int(ts_init)

    @property
    def id(self):
        return self._event_id

    @property
    def ts_event(self) -> int:
        return self._ts_event

    @property
    def ts_init(self) -> int:
        return self._ts_init

    def __eq__(self, other):
        if not isinstance(other, Event):
            return False
        return int(self._event_id == other.id)

    def __hash__(self) -> int:
        return hash(self._event_id)

    def _body(self) -> str:
        return (f"instrument_id={self.instrument_id}, position_id={self.position_id}, account_id={self.account_id}, "
                f"opening_order_id={self.opening_order_id}, closing_order_id={self.closing_order_id}, "
                f"entry={self.entry.name}, side={self.side.name}, signed_qty={self.signed_qty}, "
                f"quantity={self.quantity.to_formatted_str()}, peak_qty={self.peak_qty.to_formatted_str()}, "
                f"currency={self.currency}, avg_px_open={self.avg_px_open}, avg_px_close={self.avg_px_close}, "
                f"realized_return={self.realized_return:.5f}, realized_pnl={self.realized_pnl.to_formatted_str()}, "
                f"unrealized_pnl={self.unrealized_pnl.to_formatted_str()}, ts_opened={self.ts_opened}, "
                f"ts_last={self._ts_event}, ts_closed={self.ts_closed}, duration_ns={self.duration_ns}")

    def __repr__(self) -> str:
        return (f"{type(self).__name__}(trader_id={self.trader_id}, strategy_id={self.strategy_id}, "
                f"{self._body()}, event_id={self._event_id})")

    def __str__(self) -> str:
        return f"{type(self).__name__}({self._body()})"

    # [EVENT-DICT] measured key order: the opened event has no close fields, the closed one no unrealized pnl
    _DICT_KEYS = ("closing_order_id entry side signed_qty quantity peak_qty last_qty last_px currency avg_px_open "
                  "avg_px_close realized_return realized_pnl unrealized_pnl event_id ts_opened ts_closed "
                  "duration_ns ts_event ts_init")

    @classmethod
    def to_dict(cls, obj) -> dict:
        d = {"type": type(obj).__name__, "trader_id": str(obj.trader_id), "strategy_id": str(obj.strategy_id),
             "instrument_id": str(obj.instrument_id), "position_id": str(obj.position_id),
             "account_id": str(obj.account_id), "opening_order_id": str(obj.opening_order_id)}
        values = {"closing_order_id": str(obj.closing_order_id) if obj.closing_order_id is not None else None,
                  "entry": obj.entry.name, "side": obj.side.name, "signed_qty": obj.signed_qty,
                  "quantity": str(obj.quantity), "peak_qty": str(obj.peak_qty), "last_qty": str(obj.last_qty),
                  "last_px": str(obj.last_px), "currency": str(obj.currency), "avg_px_open": obj.avg_px_open,
                  "avg_px_close": obj.avg_px_close, "realized_return": obj.realized_return,
                  "realized_pnl": str(obj.realized_pnl), "unrealized_pnl": str(obj.unrealized_pnl),
                  "event_id": str(obj.id), "ts_opened": obj.ts_opened, "ts_closed": obj.ts_closed,
                  "duration_ns": obj.duration_ns, "ts_event": obj.ts_event, "ts_init": obj.ts_init}
        for key in type(obj)._DICT_KEYS.split():
            d[key] = values[key]
        return d


def _snapshot(position, fill):
    return (position.trader_id, position.strategy_id, position.instrument_id, position.id, position.account_id,
            position.opening_order_id)


class PositionOpened(PositionEvent):
    _DICT_KEYS = ("entry side signed_qty quantity peak_qty last_qty last_px currency avg_px_open realized_pnl "
                  "duration_ns event_id ts_event ts_init")

    def __init__(self, trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id, entry,
                 side, signed_qty, quantity, peak_qty, last_qty, last_px, currency, avg_px_open, realized_pnl,
                 event_id, ts_event, ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id, None,
                         entry, side, signed_qty, quantity, peak_qty, last_qty, last_px, currency, avg_px_open, 0.0,
                         0.0, realized_pnl, Money(0, realized_pnl.currency), event_id, ts_event, 0, 0, ts_event,
                         ts_init)

    @staticmethod
    def create(position, fill, event_id, ts_init):
        return PositionOpened(*_snapshot(position, fill), position.entry, position.side, position.signed_qty,
                              position.quantity, position.peak_qty, fill.last_qty, fill.last_px,
                              position.settlement_currency, position.avg_px_open, position.realized_pnl, event_id,
                              position.ts_opened, ts_init)


class PositionChanged(PositionEvent):
    _DICT_KEYS = ("entry side signed_qty quantity peak_qty last_qty last_px currency avg_px_open avg_px_close "
                  "realized_return realized_pnl unrealized_pnl event_id ts_opened ts_event ts_init")

    def __init__(self, trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id, entry,
                 side, signed_qty, quantity, peak_qty, last_qty, last_px, currency, avg_px_open, avg_px_close,
                 realized_return, realized_pnl, unrealized_pnl, event_id, ts_opened, ts_event, ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id, None,
                         entry, side, signed_qty, quantity, peak_qty, last_qty, last_px, currency, avg_px_open,
                         avg_px_close, realized_return, realized_pnl, unrealized_pnl, event_id, ts_opened, 0, 0,
                         ts_event, ts_init)

    @staticmethod
    def create(position, fill, event_id, ts_init):
        return PositionChanged(*_snapshot(position, fill), position.entry, position.side, position.signed_qty,
                               position.quantity, position.peak_qty, fill.last_qty, fill.last_px,
                               position.settlement_currency, position.avg_px_open, position.avg_px_close or 0.0,
                               position.realized_return, position.realized_pnl,
                               position.unrealized_pnl(fill.last_px), event_id, position.ts_opened,
                               position.ts_last, ts_init)


class PositionClosed(PositionEvent):
    _DICT_KEYS = ("closing_order_id entry side signed_qty quantity peak_qty last_qty last_px currency avg_px_open "
                  "avg_px_close realized_return realized_pnl event_id ts_opened ts_closed duration_ns ts_init")

    def __init__(self, trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id,
                 closing_order_id, entry, side, signed_qty, quantity, peak_qty, last_qty, last_px, currency,
                 avg_px_open, avg_px_close, realized_return, realized_pnl, event_id, ts_opened, ts_closed,
                 duration_ns, ts_init):
        super().__init__(trader_id, strategy_id, instrument_id, position_id, account_id, opening_order_id,
                         closing_order_id, entry, side, signed_qty, quantity, peak_qty, last_qty, last_px, currency,
                         avg_px_open, avg_px_close, realized_return, realized_pnl, Money(0, realized_pnl.currency),
                         event_id, ts_opened, ts_closed, duration_ns, ts_closed, ts_init)

    @staticmethod
    def create(position, fill, event_id, ts_init):
        return PositionClosed(*_snapshot(position, fill), position.closing_order_id, position.entry, position.side,
                              position.signed_qty, position.quantity, position.peak_qty, fill.last_qty, fill.last_px,
                              position.settlement_currency, position.avg_px_open, position.avg_px_close or 0.0,
                              position.realized_return, position.realized_pnl, event_id, position.ts_opened,
                              position.ts_closed, position.duration_ns, ts_init)


__all__ = ["PositionEvent", "PositionOpened", "PositionChanged", "PositionClosed"]
