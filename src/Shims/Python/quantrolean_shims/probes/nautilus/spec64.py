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
"""black-box probe, part 64: accounting.error classes (types, attributes, text) and what update_balances raises for a
negative total on cash and margin accounts (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.accounting import error as E  # noqa: E402
from nautilus_trader.accounting.accounts.cash import CashAccount  # noqa: E402
from nautilus_trader.accounting.accounts.margin import MarginAccount  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.enums import AccountType  # noqa: E402
from nautilus_trader.model.events import AccountState  # noqa: E402
from nautilus_trader.model.identifiers import AccountId, InstrumentId  # noqa: E402
from nautilus_trader.model.objects import AccountBalance, Money  # noqa: E402


def show(label, f):
    try:
        v = f()
        print(label, "->", type(v).__name__, repr(v)[:200], "|", str(v)[:200])
        return v
    except BaseException as ex:  # noqa: BLE001
        print(label, "!", type(ex).__name__, str(ex)[:200])


print("module names", sorted(n for n in dir(E) if not n.startswith("__")))
for args in ((-1.5, USDT), (Decimal("-1.5"), USDT), ("-1.5", USDT), (-1, USDT), (-1.5, "USDT"), (-1.5, None),
             (1e-05, USDT), (-1e16, USDT), (-0.00648647, BTC), (-460.45, USDT)):
    e = show(f"ABN{args!r:.60}", lambda: E.AccountBalanceNegative(*args))
    if e is not None:
        print("   balance", type(e.balance).__name__, repr(e.balance), "currency", type(e.currency).__name__,
              repr(e.currency)[:60], "args", e.args)
iid = InstrumentId.from_str("BTCUSDT.BINANCE")
for args in ((Decimal("1"), Decimal("2"), USDT, iid), (1.0, 2.0, USDT, iid), (1.0, 2.0, USDT), ()):
    e = show(f"AME{args!r:.80}", lambda: E.AccountMarginExceeded(*args))
    if e is not None:
        print("   attrs", [(a, repr(getattr(e, a))[:60]) for a in dir(e) if not a.startswith("_")], e.args)
show("AccountError()", lambda: E.AccountError())
show("AccountError('x')", lambda: E.AccountError("x"))
print("mro AME", [c.__name__ for c in E.AccountMarginExceeded.__mro__])


def state(kind, cur_amounts):
    bals = [AccountBalance(Money(t, c), Money(0, c), Money(t, c)) for t, c in cur_amounts]
    return AccountState(AccountId("BINANCE-001"), kind, None, True, bals, [], {}, UUID4(), 0, 0)


for kind, cls in ((AccountType.CASH, CashAccount), (AccountType.MARGIN, MarginAccount)):
    acc = cls(state(kind, [(10, USDT), (1, BTC)]))
    print(kind.name, "balances", {c.code: str(b.total) for c, b in acc.balances().items()})
    show(f"{kind.name} AccountBalance(-1)", lambda: AccountBalance(Money(-1, USDT), Money(0, USDT), Money(-1, USDT)))
    try:
        neg = AccountBalance(Money(-1, USDT), Money(0, USDT), Money(-1, USDT))
    except BaseException:  # noqa: BLE001
        neg = None
    if neg is not None:
        show(f"{kind.name} update_balances([BTC 2, USDT -1])",
             lambda: acc.update_balances([AccountBalance(Money(2, BTC), Money(0, BTC), Money(2, BTC)), neg]))
        print("   after", {c.code: str(b.total) for c, b in acc.balances().items()}, "events", len(acc.events))
        show(f"{kind.name} apply(state USDT -1)", lambda: acc.apply(state(kind, [(-1, USDT)])))
        print("   after", {c.code: str(b.total) for c, b in acc.balances().items()}, "events", len(acc.events))
    for borrow in (False, True):
        if kind == AccountType.CASH:
            a2 = show(f"CashAccount(allow_borrowing={borrow})",
                      lambda: CashAccount(state(kind, [(10, USDT)]), allow_borrowing=borrow))
            if a2 is not None and neg is not None:
                show("   update_balances([USDT -1])", lambda: a2.update_balances([neg]))
