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
"""nautilus_trader.accounting.accounts.base: the account every venue keeps for the trader.

[ACCOUNT] The account holds one AccountBalance per currency (total, locked, free) and the commissions paid; every
AccountState event replaces the balances it reports. Measured on nautilus_trader 1.231.0: repr
"MarginAccount(id=SIM-001, type=MARGIN, base=USD)" (str the same), the starting balances are those of the first
event, event_count counts every AccountState applied."""
from decimal import Decimal

from nautilus_trader.accounting.error import AccountBalanceNegative
from nautilus_trader.model.enums import LiquiditySide, OrderSide
from nautilus_trader.model.objects import AccountBalance, Money


def _plain_decimal(d: Decimal) -> Decimal:
    """the value without trailing zeros and without a positive exponent (-100.00 -> -100, not -1E+2)"""
    d = d.normalize()
    return d.quantize(Decimal(1)) if d.as_tuple().exponent > 0 else d


class Account:
    """The abstract base of all accounts."""

    def __init__(self, event, calculate_account_state: bool = False):
        self.id = event.account_id
        self.type = event.account_type
        self.base_currency = event.base_currency
        self.is_cash_account = False
        self.is_margin_account = False
        self.calculate_account_state = bool(calculate_account_state)
        self._events = []
        self._commissions = {}
        self._balances = {}
        self._balances_starting = {b.currency: b.total for b in event.balances}
        self.apply(event)

    # -- text
    def __repr__(self) -> str:
        base = self.base_currency.code if self.base_currency is not None else None
        return f"{type(self).__name__}(id={self.id}, type={self.type.name}, base={base})"

    __str__ = __repr__

    def __eq__(self, other) -> bool:
        return isinstance(other, Account) and self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)

    # -- events
    @property
    def events(self) -> list:
        return list(self._events)

    @property
    def last_event(self):
        return self._events[-1] if self._events else None

    @property
    def event_count(self) -> int:
        return len(self._events)

    def apply(self, event) -> None:
        if event.base_currency is not None and self.base_currency is not None \
                and event.base_currency != self.base_currency:
            raise ValueError(f"event.base_currency {event.base_currency} != base_currency {self.base_currency}")
        self._events.append(event)   # measured (spec53): the event is kept even when its balances then raise
        self.update_balances(event.balances)
        self._apply_margins(event)

    def _apply_margins(self, event) -> None:
        pass

    def purge_account_events(self, ts_now: int, lookback_secs: int = 0) -> None:
        cutoff = int(ts_now) - int(lookback_secs) * 1_000_000_000
        keep = [e for e in self._events if e.ts_event >= cutoff]
        if self._events and (not keep or keep[-1] is not self._events[-1]):
            keep.append(self._events[-1])
        self._events = keep

    # -- balances
    def update_balances(self, balances) -> None:
        """[BALANCE-NEGATIVE] measured (spec53): in list order; a cash account without borrowing raises
        AccountBalanceNegative at the first total below zero (a free below zero passes), the balances before it stay
        set; the balance it carries is the total as a Decimal without trailing zeros (-100, -5.047052, -1E-8)"""
        for b in balances:
            if b.total.as_decimal() < 0 and not getattr(self, "allow_borrowing", True) and self.is_cash_account:
                raise AccountBalanceNegative(_plain_decimal(b.total.as_decimal()), b.currency)
            self._balances[b.currency] = b

    def update_commissions(self, commission: Money) -> None:
        if commission is None or commission.raw == 0:   # measured: a zero commission makes no entry
            return
        cur = commission.currency
        old = self._commissions.get(cur)
        self._commissions[cur] = commission if old is None else Money.from_raw(old.raw + commission.raw, cur)

    def currencies(self) -> list:
        return list(self._balances)

    def starting_balances(self) -> dict:
        return dict(self._balances_starting)

    def balances(self) -> dict:
        return dict(self._balances)

    def balances_total(self) -> dict:
        return {c: b.total for c, b in self._balances.items()}

    def balances_free(self) -> dict:
        return {c: b.free for c, b in self._balances.items()}

    def balances_locked(self) -> dict:
        return {c: b.locked for c, b in self._balances.items()}

    def commissions(self) -> dict:
        return dict(self._commissions)

    def commission(self, currency):
        return self._commissions.get(currency)

    def _cur(self, currency):
        if currency is None:
            if self.base_currency is None:
                raise ValueError("currency was None and the account has no base currency")
            return self.base_currency
        return currency

    def balance(self, currency=None):
        return self._balances.get(self._cur(currency))

    def balance_total(self, currency=None):
        b = self._balances.get(self._cur(currency))
        return b.total if b is not None else None

    def balance_free(self, currency=None):
        b = self._balances.get(self._cur(currency))
        return b.free if b is not None else None

    def balance_locked(self, currency=None):
        b = self._balances.get(self._cur(currency))
        return b.locked if b is not None else None

    # -- calculations
    def is_unleveraged(self, instrument_id) -> bool:
        return True

    def calculate_commission(self, instrument, last_qty, last_px, liquidity_side, use_quote_for_inverse=False):
        """notional x the maker or taker fee of the instrument, in its settlement currency"""
        if liquidity_side == LiquiditySide.NO_LIQUIDITY_SIDE:
            raise ValueError("liquidity_side was NO_LIQUIDITY_SIDE")
        notional = instrument.notional_value(last_qty, last_px, use_quote_for_inverse).as_decimal()
        fee = instrument.maker_fee if liquidity_side == LiquiditySide.MAKER else instrument.taker_fee
        amount = notional * Decimal(fee)
        cur = instrument.base_currency if instrument.is_inverse and not use_quote_for_inverse \
            else instrument.quote_currency
        return Money(amount, cur)

    def calculate_pnls(self, instrument, fill, position=None) -> list:
        """the realized pnl of the fill against the position (empty when the fill only adds)"""
        if position is None or position.is_closed or position.side.name == "FLAT":
            return []
        closing = (position.is_long and fill.order_side == OrderSide.SELL) or \
                  (position.is_short and fill.order_side == OrderSide.BUY)
        if not closing:
            return []
        qty = min(float(fill.last_qty), float(position.quantity))
        pnl = position.calculate_pnl(position.avg_px_open, float(fill.last_px), qty)
        return [pnl]

    def balance_impact(self, instrument, quantity, price, order_side):
        notional = instrument.notional_value(quantity, price)
        return -notional if order_side == OrderSide.BUY else notional
