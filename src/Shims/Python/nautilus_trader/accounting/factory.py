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
"""nautilus_trader.accounting.factory: builds the account an AccountState describes."""
from nautilus_trader.accounting.accounts.cash import CashAccount
from nautilus_trader.accounting.accounts.margin import MarginAccount
from nautilus_trader.model.enums import AccountType


class AccountFactory:
    _ISSUER_CASH_BORROWING = {}

    @staticmethod
    def register_cash_borrowing(issuer: str) -> None:
        AccountFactory._ISSUER_CASH_BORROWING[issuer] = True

    @staticmethod
    def create(event):
        if event.account_type == AccountType.CASH:
            allow = AccountFactory._ISSUER_CASH_BORROWING.get(event.account_id.get_issuer(), False)
            return CashAccount(event, calculate_account_state=True, allow_borrowing=allow)
        if event.account_type == AccountType.MARGIN:
            return MarginAccount(event, calculate_account_state=True)
        raise ValueError(f"unsupported account type {event.account_type.name}")
