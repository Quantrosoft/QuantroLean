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
"""black-box probe, part 77: a futures contract before its activation, at it and around its expiration: orders
submitted, resting orders and open positions when the data or the run end cross the expiration, the close order and
its handlers (argv[1] = site)"""
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
import pandas as pd  # noqa: E402

from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

ES = TestInstrumentProvider.es_future(2025, 3)
BUY, SELL = OrderSide.BUY, OrderSide.SELL
print("es", ES.id, ES.activation_ns, ES.expiration_ns, ES.activation_utc, ES.expiration_utc)


def ns(s):
    t = pd.Timestamp(s)
    return (t if t.tzinfo is not None else t.tz_localize("UTC")).value


class P(Strategy):
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(ES.id)

    def on_quote_tick(self, t):
        self.n += 1
        print(f"    tick {self.n} {pd.Timestamp(t.ts_event, tz='UTC')} {t.bid_price}/{t.ask_price}")
        for kind, side, px in self.plan.get(self.n, []):
            f = self.order_factory
            q = Quantity.from_int(1)
            if kind == "market":
                o = f.market(ES.id, side, q)
            elif kind == "limit":
                o = f.limit(ES.id, side, q, Price.from_str(px))
            else:
                o = f.stop_market(ES.id, side, q, Price.from_str(px))
            self.orders.append(o)
            self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == getattr(e, "client_order_id", None)),
                   "-")
        extra = ""
        if name == "OrderFilled":
            extra = f" qty={e.last_qty} px={e.last_px}"
            if idx == "-":
                extra += (f" coid={e.client_order_id} voi={e.venue_order_id}"
                          f" type={e.order_type.name} side={e.order_side.name} liq={e.liquidity_side.name}"
                          f" comm={e.commission} strat={e.strategy_id} pos={e.position_id}"
                          f" init={pd.Timestamp(e.ts_init, tz='UTC')}")
        elif name.startswith("Position"):
            extra = f" side={e.side.name} qty={e.quantity} realized={e.realized_pnl}"
        elif hasattr(e, "reason"):
            extra = f" reason={e.reason}"
        print(f"    #{idx} {name}{extra} at {pd.Timestamp(e.ts_event, tz='UTC')}")


def run(title, ticks, plan, end=None):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("GLBX"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                starting_balances=[Money(1_000_000, USD)], base_currency=USD)
    e.add_instrument(ES)
    e.add_data([QuoteTick(ES.id, Price.from_str(b), Price.from_str(a), Quantity.from_int(10), Quantity.from_int(10),
                          ns(t), ns(t)) for t, b, a in ticks])
    s = P(plan)
    e.add_strategy(s)
    try:
        e.run(end=end)
        print("    run returned")
    except Exception as ex:  # noqa: BLE001
        print("    run ! ", type(ex).__name__, str(ex)[:200])
    sys.stdout.flush()
    for i, o in enumerate(s.orders):
        print(f"    end #{i} {o.status.name} filled={o.filled_qty}")
    for o in s.cache.orders():
        if o not in s.orders:
            print(f"    cache order {o.client_order_id} filled={o.filled_qty} closed={o.is_closed} {o.order_type.name} {o.side.name} {o.quantity} "
                  f"{o.status.name} tif={o.time_in_force.name} ro={o.is_reduce_only} tags={o.tags} "
                  f"events={[type(x).__name__ for x in o.events]} strat={o.strategy_id} "
                  f"open={s.cache.is_order_open(o.client_order_id)}")
    for p in s.cache.positions():
        print(f"    position {p.side.name} qty={p.quantity} open={p.is_open} realized={p.realized_pnl}")
    acc = s.portfolio.account(Venue("GLBX"))
    print("    balance", acc.balance_total(USD), "states", len(acc.events),
          [(pd.Timestamp(x.ts_event, tz="UTC").strftime("%H:%M:%S"), str(x.balances[0].total),
            str(x.balances[0].locked)) for x in acc.events])
    print("    result", e.get_result().total_orders, e.get_result().total_events, e.cache.orders_total_count())
    e.dispose()
    sys.stdout.flush()


ACT = str(ES.activation_utc)
EXP = str(ES.expiration_utc)
pre = pd.Timestamp(ACT) - pd.Timedelta(minutes=1)
post_act = pd.Timestamp(ACT) + pd.Timedelta(minutes=1)
pre_exp = pd.Timestamp(EXP) - pd.Timedelta(minutes=2)
pre_exp1 = pd.Timestamp(EXP) - pd.Timedelta(minutes=1)
post_exp = pd.Timestamp(EXP) + pd.Timedelta(minutes=1)
post_exp2 = pd.Timestamp(EXP) + pd.Timedelta(minutes=2)
Q = ("5000.00", "5000.25")
run("F1 market before activation, then after", [(pre, *Q), (post_act, *Q)],
    {1: [("market", BUY, None)], 2: [("market", BUY, None)]})
run("F2 market exactly at activation", [(ACT, *Q), (post_act, *Q)], {1: [("market", BUY, None)]})
run("F3 limit before activation", [(pre, *Q), (post_act, *Q)], {1: [("limit", BUY, "4999.00")]})
run("F4 market after expiration", [(pre_exp, *Q), (post_exp, *Q)], {2: [("market", BUY, None)]})
run("F5 market exactly at expiration", [(pre_exp, *Q), (EXP, *Q), (post_exp, *Q)], {2: [("market", BUY, None)]})
run("F6 open position and resting orders across the expiration",
    [(pre_exp, *Q), (pre_exp1, "5001.00", "5001.25"), (post_exp, "5002.00", "5002.25"),
     (post_exp2, "5003.00", "5003.25")],
    {1: [("market", BUY, None), ("limit", BUY, "4990.00"), ("stop", SELL, "4980.00")]})
run("F7 limit before expiration fills after it", [(pre_exp, *Q), (post_exp, "4990.00", "4990.25")],
    {1: [("limit", BUY, "4995.00")]})
run("F8 short position across the expiration, no quote after it",
    [(pre_exp, *Q), (pre_exp1, "4999.00", "4999.25")], {1: [("market", SELL, None)]})
run("F9 two buys then expiration, ticks only before", [(pre_exp, *Q), (pre_exp1, "5001.00", "5001.25")],
    {1: [("market", BUY, None)], 2: [("market", BUY, None)]})
run("F10 nothing open at the expiration", [(pre_exp, *Q), (post_exp, *Q)], {})


class P2(P):
    def on_order_filled(self, e):
        print(f"    on_order_filled {e.client_order_id} {e.order_side.name}")

    def on_position_closed(self, e):
        print(f"    on_position_closed closing={e.closing_order_id} opening={e.opening_order_id} "
              f"events={e.event_count if hasattr(e, 'event_count') else '?'}")


_P = P
P = P2
run("F11 handlers on the expiration close", [(pre_exp, *Q), (pre_exp1, "5001.00", "5001.25"), (post_exp, *Q)],
    {1: [("market", BUY, None)]})
run("F12 short across the expiration", [(pre_exp, *Q), (pre_exp1, "4999.00", "4999.25"), (post_exp, *Q)],
    {1: [("market", SELL, None)]})
P = _P
run("F13 long, data only before the expiration, run end after it", [(pre_exp, *Q), (pre_exp1, "5001.00", "5001.25")],
    {1: [("market", BUY, None)]}, end=post_exp2)
run("F14 long, data only before the expiration, run end at it", [(pre_exp, *Q), (pre_exp1, "5001.00", "5001.25")],
    {1: [("market", BUY, None)]}, end=EXP)
