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
"""nautilus_trader.accounting.error: the errors an account raises.

[ACCOUNT-ERRORS] Measured on nautilus_trader 1.231.0 (spec53): AccountBalanceNegative(balance, currency) and
AccountMarginExceeded(balance, margin, currency) are AccountError, an Exception; both keep their arguments as given
(any type), repr "AccountBalanceNegative()", args (), str "AccountBalanceNegative(balance=-1.5, currency=USDT)" and
"AccountMarginExceeded(balance=1.0, margin=2.0, free=-1.0, currency=USDT)" (free = balance - margin)."""
from decimal import Decimal

from nautilus_trader.model.objects import Currency

__all__ = ["AccountBalanceNegative", "AccountError", "AccountMarginExceeded", "Currency", "Decimal"]


class AccountError(Exception):
    """the base of the account errors"""


class AccountBalanceNegative(AccountError):
    def __init__(self, balance, currency):
        super().__init__()
        self.balance = balance
        self.currency = currency

    def __repr__(self) -> str:
        return "AccountBalanceNegative()"

    def __str__(self) -> str:
        return f"AccountBalanceNegative(balance={self.balance}, currency={self.currency})"


class AccountMarginExceeded(AccountError):
    def __init__(self, balance, margin, currency):
        super().__init__()
        self.balance = balance
        self.margin = margin
        self.currency = currency

    def __repr__(self) -> str:
        return "AccountMarginExceeded()"

    def __str__(self) -> str:
        return (f"AccountMarginExceeded(balance={self.balance}, margin={self.margin}, "
                f"free={self.balance - self.margin}, currency={self.currency})")
