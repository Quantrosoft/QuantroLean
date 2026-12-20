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
"""black-box probe, part 45: the account's commissions after fills with and without a fee, on a normal and on a
frozen account (commissions, event count, balance); update_commissions with zero, positive and negative values;
Order.apply of OrderAccepted after a partial and after a full fill (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.accounting.accounts.margin import MarginAccount  # noqa: E402
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, LiquiditySide, OmsType, OrderSide, OrderType  # noqa: E402
from nautilus_trader.model.events import AccountState, OrderAccepted, OrderFilled, OrderSubmitted  # noqa: E402
from nautilus_trader.model.events import OrderUpdated  # noqa: E402
from nautilus_trader.model.identifiers import (AccountId, ClientOrderId, PositionId, StrategyId, TradeId,  # noqa: E402
                                                TraderId, Venue, VenueOrderId)
from nautilus_trader.model.objects import AccountBalance, Money, Price, Quantity  # noqa: E402
from nautilus_trader.model.orders import MarketToLimitOrder  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402


def run(fee, frozen):
    inst = TestInstrumentProvider.default_fx_ccy("EUR/USD")
    inst = inst.__class__.from_dict({**inst.__class__.to_dict(inst), "taker_fee": str(fee), "maker_fee": str(fee)})

    class P(Strategy):
        def on_start(self):
            self.subscribe_quote_ticks(inst.id)
            self.n = 0

        def on_quote_tick(self, t):
            self.n += 1
            if self.n == 1:
                self.submit_order(self.order_factory.market(inst.id, OrderSide.BUY, Quantity.from_int(10000)))
            if self.n == 2:
                self.submit_order(self.order_factory.market(inst.id, OrderSide.SELL, Quantity.from_int(10000)))

    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False, frozen_account=frozen)
    e.add_instrument(inst)
    e.add_data([QuoteTick(inst.id, Price(1.1 + i * 0.0002, 5), Price(1.1001 + i * 0.0002, 5),
                          Quantity.from_int(10 ** 6), Quantity.from_int(10 ** 6), 10 ** 18 + i * 10 ** 9,
                          10 ** 18 + i * 10 ** 9) for i in range(4)])
    e.add_strategy(P())
    e.run()
    a = e.portfolio.account(Venue("SIM"))
    print("fee", fee, "frozen", frozen, "commissions", repr(a.commissions()), "commission", repr(a.commission(USD)),
          "events", a.event_count, "balance", a.balance_total(), "free", a.balance_free(), "locked",
          a.balance_locked())
    e.dispose()


# the frozen venues first: measured in the original, once a venue with frozen_account=False was added in a process, a
# later venue with frozen_account=True behaves as not frozen (event count 3 and commissions instead of 1 and none)
for frozen in (True, False):
    for fee in (Decimal("0"), Decimal("0.00002")):
        run(fee, frozen)

st = AccountState(AccountId("SIM-001"), AccountType.MARGIN, USD, False,
                  [AccountBalance(Money(1000, USD), Money(0, USD), Money(1000, USD))], [], {}, UUID4(), 1, 1)
acc = MarginAccount(st, False)
for v in (0, 0.22, 0, -0.05, 0.22):
    acc.update_commissions(Money(v, USD))
    print("update_commissions", v, repr(acc.commissions()))

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
T, S, A = TraderId("T-001"), StrategyId("S-001"), AccountId("SIM-001")


def fill(o, qty, n):
    return OrderFilled(T, S, INST.id, o.client_order_id, VenueOrderId("V-1"), A, TradeId(f"T-{n}"), PositionId("P-1"),
                       OrderSide.BUY, OrderType.MARKET_TO_LIMIT, Quantity.from_int(qty), Price(1.1001, 5), USD,
                       Money(0.1, USD), LiquiditySide.TAKER, UUID4(), 3, 3)


def step(tag, o, ev):
    try:
        o.apply(ev)
        out = "ok"
    except Exception as e:  # noqa: BLE001
        out = f"!{type(e).__name__}: {e}"
    print(tag, out, "|", o.status_string(), o.price, o.venue_order_id, o.leaves_qty, o.ts_accepted, o.ts_last,
          [type(x).__name__ for x in o.events], o.is_open)


o = MarketToLimitOrder(T, S, INST.id, ClientOrderId("O-1"), OrderSide.BUY, Quantity.from_int(10000), UUID4(), 1)
step("submitted", o, OrderSubmitted(T, S, INST.id, o.client_order_id, A, UUID4(), 2, 2))
step("updated without venue id", o, OrderUpdated(T, S, INST.id, o.client_order_id, None, A, Quantity.from_int(10000),
                                                 Price(1.1001, 5), None, UUID4(), 3, 3))
step("partial fill", o, fill(o, 4000, 1))
step("accepted after partial", o, OrderAccepted(T, S, INST.id, o.client_order_id, VenueOrderId("V-1"), A, UUID4(), 4, 4))
step("second fill", o, fill(o, 6000, 2))
step("accepted after full", o, OrderAccepted(T, S, INST.id, o.client_order_id, VenueOrderId("V-1"), A, UUID4(), 5, 5))
