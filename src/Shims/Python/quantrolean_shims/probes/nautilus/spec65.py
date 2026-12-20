# MIT License
#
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
"""black-box probe, part 65: the balance AccountBalanceNegative carries from update_balances (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.accounting.accounts.cash import CashAccount  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.currencies import BTC, JPY, USD, USDT  # noqa: E402
from nautilus_trader.model.enums import AccountType  # noqa: E402
from nautilus_trader.model.events import AccountState  # noqa: E402
from nautilus_trader.model.identifiers import AccountId  # noqa: E402
from nautilus_trader.model.objects import AccountBalance, Money  # noqa: E402

for cur, vals in ((USDT, ["-100", "-0.00001", "-1234567.5", "-0.1", "-1000000000", "-0.00000001", "-12345678.12345678"]),
                  (USD, ["-100", "-0.01", "-2.5"]), (JPY, ["-100", "-1"]), (BTC, ["-0.3", "-1e-8"])):
    for v in vals:
        acc = CashAccount(AccountState(AccountId("B-001"), AccountType.CASH, None, True,
                                       [AccountBalance(Money(10, cur), Money(0, cur), Money(10, cur))], [], {},
                                       UUID4(), 0, 0))
        m = Money(v, cur)
        try:
            acc.update_balances([AccountBalance(m, Money(0, cur), m)])
            print(cur.code, v, "no raise")
        except Exception as ex:  # noqa: BLE001
            print(cur.code, v, str(ex), type(ex.balance).__name__, repr(ex.balance))
    acc = CashAccount(AccountState(AccountId("B-001"), AccountType.CASH, None, True,
                                   [AccountBalance(Money(10, cur), Money(0, cur), Money(10, cur))], [], {},
                                   UUID4(), 0, 0))
    try:
        acc.update_balances([AccountBalance(Money(1, cur), Money(2, cur), Money(-1, cur))])
        print(cur.code, "total 1 locked 2 free -1: no raise", acc.balance(cur))
    except Exception as ex:  # noqa: BLE001
        print(cur.code, "total 1 locked 2 free -1:", type(ex).__name__, str(ex))
