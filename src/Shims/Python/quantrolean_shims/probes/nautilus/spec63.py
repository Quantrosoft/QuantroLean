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
"""black-box probe, part 63: CashAccount.calculate_balance_locked and calculate_pnls for spot, FX, equity and a future
(argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.accounting.accounts.cash import CashAccount  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.currencies import BTC, USD, USDT  # noqa: E402
from nautilus_trader.model.enums import AccountType, OrderSide  # noqa: E402
from nautilus_trader.model.events import AccountState  # noqa: E402
from nautilus_trader.model.identifiers import AccountId  # noqa: E402
from nautilus_trader.model.objects import AccountBalance, Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402

acc = CashAccount(AccountState(AccountId("B-001"), AccountType.CASH, None, True,
                               [AccountBalance(Money(10, USDT), Money(0, USDT), Money(10, USDT)),
                                AccountBalance(Money(1, BTC), Money(0, BTC), Money(1, BTC)),
                                AccountBalance(Money(10, USD), Money(0, USD), Money(10, USD))], [], {}, UUID4(), 0, 0))
cases = [(TestInstrumentProvider.btcusdt_binance(), "0.010000", "94000.00"),
         (TestInstrumentProvider.default_fx_ccy("EUR/USD"), "1500", "1.00003"),
         (TestInstrumentProvider.equity("AAPL", "XNAS"), "10", "149.00"),
         (TestInstrumentProvider.es_future(2025, 3), "2", "5000.25"),
         (TestInstrumentProvider.aapl_option(), "3", "2.55")]
for inst, q, p in cases:
    print(type(inst).__name__, inst.id, "fees", inst.maker_fee, inst.taker_fee, "mult", inst.multiplier)
    for side in (OrderSide.BUY, OrderSide.SELL):
        for kw in ({}, {"use_quote_for_inverse": True}):
            try:
                r = acc.calculate_balance_locked(inst, side, Quantity.from_str(q), Price.from_str(p), **kw)
                print("   ", side.name, kw, "->", repr(r))
            except Exception as ex:  # noqa: BLE001
                print("   ", side.name, kw, "!", type(ex).__name__, str(ex)[:120])
