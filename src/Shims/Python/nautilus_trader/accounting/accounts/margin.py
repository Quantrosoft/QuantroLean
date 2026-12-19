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
"""nautilus_trader.accounting.accounts.margin: a margin account.

[MARGIN] Measured on nautilus_trader 1.231.0 (backtest, default leverage 10): the initial margin of an instrument
is the sum over its open orders of qty x price x margin_init / leverage, the maintenance margin
qty x avg_px_open (at the price precision) x margin_maint / leverage of its open position; locked = min(total,
initial + maintenance), free = total - locked."""
from decimal import Decimal

from nautilus_trader.accounting.accounts.base import Account
from nautilus_trader.model.enums import AccountType
from nautilus_trader.model.objects import MarginBalance, Money


class MarginAccount(Account):
    def __init__(self, event, calculate_account_state: bool = False):
        if event.account_type != AccountType.MARGIN:
            raise ValueError(f"The 'event.account_type' was {event.account_type.name}, expected MARGIN")
        self._leverages = {}
        self._margins = {}
        self.default_leverage = Decimal(1)
        self._margin_model = None
        super().__init__(event, calculate_account_state)
        self.is_margin_account = True

    def _apply_margins(self, event) -> None:
        if event.margins:
            self._margins = {m.instrument_id: m for m in event.margins}

    # -- leverage
    def set_default_leverage(self, leverage) -> None:
        self.default_leverage = Decimal(leverage)

    def set_leverage(self, instrument_id, leverage) -> None:
        self._leverages[instrument_id] = Decimal(leverage)

    def set_margin_model(self, margin_model) -> None:
        self._margin_model = margin_model

    def leverage(self, instrument_id):
        return self._leverages.get(instrument_id)

    def leverages(self) -> dict:
        return dict(self._leverages)

    def _lev(self, instrument_id) -> Decimal:
        return self._leverages.get(instrument_id, self.default_leverage)

    def is_unleveraged(self, instrument_id) -> bool:
        return self._lev(instrument_id) == 1

    # -- margins
    def margins(self) -> dict:
        return dict(self._margins)

    def margins_init(self) -> dict:
        return {i: m.initial for i, m in self._margins.items()}

    def margins_maint(self) -> dict:
        return {i: m.maintenance for i, m in self._margins.items()}

    def margin(self, instrument_id):
        return self._margins.get(instrument_id)

    def margin_init(self, instrument_id):
        m = self._margins.get(instrument_id)
        return m.initial if m is not None else None

    def margin_maint(self, instrument_id):
        m = self._margins.get(instrument_id)
        return m.maintenance if m is not None else None

    def _set(self, instrument_id, initial=None, maintenance=None) -> None:
        old = self._margins.get(instrument_id)
        cur = (initial or maintenance).currency
        zero = Money(0, cur)
        ini = initial if initial is not None else (old.initial if old is not None else zero)
        mnt = maintenance if maintenance is not None else (old.maintenance if old is not None else zero)
        self._margins[instrument_id] = MarginBalance(ini, mnt, instrument_id)

    def update_margin_init(self, instrument_id, margin_init) -> None:
        self._set(instrument_id, initial=margin_init)

    def update_margin_maint(self, instrument_id, margin_maint) -> None:
        self._set(instrument_id, maintenance=margin_maint)

    def update_margin(self, margin) -> None:
        self._margins[margin.instrument_id] = margin

    def clear_margin_init(self, instrument_id) -> None:
        m = self._margins.get(instrument_id)
        if m is not None:
            self._set(instrument_id, initial=Money(0, m.initial.currency))
            self._drop_if_zero(instrument_id)

    def clear_margin_maint(self, instrument_id) -> None:
        m = self._margins.get(instrument_id)
        if m is not None:
            self._set(instrument_id, maintenance=Money(0, m.maintenance.currency))
            self._drop_if_zero(instrument_id)

    def _drop_if_zero(self, instrument_id) -> None:
        m = self._margins.get(instrument_id)
        if m is not None and m.initial.raw == 0 and m.maintenance.raw == 0:
            del self._margins[instrument_id]

    def clear_margin(self, instrument_id) -> None:
        self._margins.pop(instrument_id, None)

    def _sum(self, currency, which) -> Money:
        total = 0
        for m in self._margins.values():
            money = m.initial if which == "init" else m.maintenance
            if money.currency == currency:
                total += money.raw
        return Money.from_raw(total, currency)

    def total_margin_init(self, currency) -> Money:
        return self._sum(currency, "init")

    def total_margin_maint(self, currency) -> Money:
        return self._sum(currency, "maint")

    def margin_init_for_currency(self, currency):
        return self.total_margin_init(currency)

    def margin_maint_for_currency(self, currency):
        return self.total_margin_maint(currency)

    def margin_for_currency(self, currency):
        return Money.from_raw(self.total_margin_init(currency).raw + self.total_margin_maint(currency).raw, currency)

    def account_margins(self) -> dict:
        return {}

    def account_margins_init(self) -> dict:
        return {}

    def account_margins_maint(self) -> dict:
        return {}

    def clear_account_margin(self, currency) -> None:
        pass

    def _settle(self, instrument, use_quote_for_inverse):
        return instrument.base_currency if instrument.is_inverse and not use_quote_for_inverse \
            else instrument.quote_currency

    def calculate_margin_init(self, instrument, quantity, price, use_quote_for_inverse=False) -> Money:
        notional = instrument.notional_value(quantity, price, use_quote_for_inverse).as_decimal()
        amount = notional * Decimal(instrument.margin_init) / self._lev(instrument.id)
        return Money(amount, self._settle(instrument, use_quote_for_inverse))

    def calculate_margin_maint(self, instrument, side, quantity, price, use_quote_for_inverse=False) -> Money:
        notional = instrument.notional_value(quantity, price, use_quote_for_inverse).as_decimal()
        amount = notional * Decimal(instrument.margin_maint) / self._lev(instrument.id)
        return Money(amount, self._settle(instrument, use_quote_for_inverse))

    @staticmethod
    def to_dict(obj) -> dict:
        return {"type": "MarginAccount", "id": str(obj.id), "account_type": obj.type.name,
                "base_currency": obj.base_currency.code if obj.base_currency else None}

    @staticmethod
    def from_dict(values: dict):
        raise NotImplementedError("MarginAccount.from_dict is not part of QuantroLean")
