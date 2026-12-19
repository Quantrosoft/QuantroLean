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
"""nautilus_trader.accounting.accounts.cash: a cash account (no leverage; the balance pays for what it buys)."""
from decimal import Decimal

from nautilus_trader.accounting.accounts.base import Account
from nautilus_trader.model.enums import AccountType, OrderSide
from nautilus_trader.model.objects import Money


class CashAccount(Account):
    ACCOUNT_TYPE = AccountType.CASH

    def __init__(self, event, calculate_account_state: bool = False, allow_borrowing: bool = False):
        if event.account_type != AccountType.CASH:
            raise ValueError(f"The 'event.account_type' was {event.account_type.name}, expected CASH")
        self.allow_borrowing = bool(allow_borrowing)
        self._locked = {}   # instrument id -> Money locked by its open orders
        super().__init__(event, calculate_account_state)
        self.is_cash_account = True

    def update_balance_locked(self, instrument_id, locked: Money) -> None:
        self._locked[instrument_id] = locked

    def clear_balance_locked(self, instrument_id) -> None:
        self._locked.pop(instrument_id, None)

    def calculate_balance_locked(self, instrument, side, quantity, price, use_quote_for_inverse=False) -> Money:
        """what an open order locks: the notional for a BUY (quote currency), the quantity for a SELL (base)"""
        if side == OrderSide.BUY:
            notional = instrument.notional_value(quantity, price, use_quote_for_inverse).as_decimal()
            fee = max(Decimal(instrument.maker_fee), Decimal(instrument.taker_fee), Decimal(0))
            return Money(notional + notional * fee, instrument.quote_currency)
        base = instrument.get_base_currency() or instrument.quote_currency
        if base == instrument.quote_currency:
            return Money(instrument.notional_value(quantity, price).as_decimal(), base)
        return Money(quantity.as_decimal(), base)

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "CashAccount", "id": str(obj.id), "account_type": obj.type.name,
                "base_currency": obj.base_currency.code if obj.base_currency else None}

    @staticmethod
    def from_dict(values: dict):
        raise NotImplementedError("CashAccount.from_dict is not part of QuantroLean")
