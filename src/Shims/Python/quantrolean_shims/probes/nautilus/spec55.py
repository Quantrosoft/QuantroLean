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
"""black-box probe, part 55: cash locks of open orders per order kind: limits, stops, stop-limits, if-touched,
trailing, cancels (argv[1] = site)"""
import sys
import warnings
from datetime import timedelta
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig, RiskEngineConfig  # noqa: E402
from nautilus_trader.model.currencies import BTC, USDT  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

NS = 10 ** 9
BUY, SELL = OrderSide.BUY, OrderSide.SELL
BT = TestInstrumentProvider.btcusdt_binance()


class P(Strategy):
    def __init__(self, plan, stop_cmds=False, timer=False):
        super().__init__()
        self.plan = plan
        self.stop_cmds = stop_cmds
        self.timer = timer
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(BT.id)
        if self.timer:
            self.clock.set_timer("T", timedelta(seconds=30), callback=self.on_t)

    def on_t(self, ev):
        print(f"    timer {ev.ts_event // NS}")

    def on_quote_tick(self, t):
        self.n += 1
        print(f"    tick {self.n} {t.ts_event // NS} {t.bid_price}/{t.ask_price}")
        for side, qty, price in self.plan.get(self.n, []):
            f = self.order_factory
            qq = Quantity.from_str(qty)
            o = f.market(BT.id, side, qq) if price is None else f.limit(BT.id, side, qq, Price.from_str(price))
            self.orders.append(o)
            self.submit_order(o)

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == getattr(e, "client_order_id", None)),
                   "-")
        extra = f" qty={e.last_qty} px={e.last_px}" if name == "OrderFilled" else ""
        print(f"    #{idx} {name}{extra}")

    def on_stop(self):
        print(f"    on_stop at {self.clock.timestamp_ns() // NS}")
        if self.stop_cmds:
            self.cancel_all_orders(BT.id)
            self.close_all_positions(BT.id)

    def on_dispose(self):
        print("    on_dispose")


def report(e, s):
    for i, o in enumerate(s.orders):
        print(f"    end #{i} {o.status.name} filled={o.filled_qty} events={[type(x).__name__ for x in o.events]}")
    for p in s.cache.positions():
        print(f"    position {p.side.name} qty={p.quantity} open={p.is_open}")
    acc = s.portfolio.account(BT.id.venue)
    print("    balances", sorted(f"{c.code}: total={b.total} locked={b.locked}"
                                 for c, b in acc.balances().items()), "states", len(acc.events))
    r = e.get_result()
    print(f"    result iterations={r.iterations} events={r.total_events} orders={r.total_orders} "
          f"positions={r.total_positions} end={r.backtest_end // NS if r.backtest_end else None}")
    print(f"    strategy state {s.state.name} trader {e.trader.state.name if hasattr(e.trader, 'state') else '?'}")


def run(title, ticks, plan, stop_cmds=False, timer=False, bypass=False, balances=None, second=None):
    print(title)
    cfg = BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR"),
                               risk_engine=RiskEngineConfig(bypass=bypass))
    e = BacktestEngine(cfg)
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances or [Money(10000, USDT), Money(Decimal("0.1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(BT)
    e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                for ts, b, a in ticks])
    s = P(plan, stop_cmds, timer)
    e.add_strategy(s)
    try:
        e.run()
        print("    run returned")
    except Exception as ex:  # noqa: BLE001
        print("    run ! ", type(ex).__name__, str(ex)[:160])
    sys.stdout.flush()
    report(e, s)
    if second is not None:
        e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                    for ts, b, a in second])
        try:
            e.run()
            print("    second run returned")
        except Exception as ex:  # noqa: BLE001
            print("    second run ! ", type(ex).__name__, str(ex)[:160])
        sys.stdout.flush()
        report(e, s)
    e.dispose()
    sys.stdout.flush()


from nautilus_trader.model.enums import TimeInForce, TriggerType, TrailingOffsetType  # noqa: E402


class L(Strategy):
    def __init__(self, makes, cancel_at=None, modify_at=None):
        super().__init__()
        self.makes = makes
        self.cancel_at = cancel_at
        self.modify_at = modify_at
        self.n = 0
        self.orders = []

    def on_start(self):
        self.subscribe_quote_ticks(BT.id)

    def show(self, tag):
        acc = self.portfolio.account(BT.id.venue)
        print(f"    {tag}: " + ", ".join(f"{c.code} total={b.total.as_double():g} locked={b.locked.as_double():g} "
                                         f"free={b.free.as_double():g}" for c, b in sorted(acc.balances().items(),
                                                                                         key=lambda x: x[0].code))
              + f" states={len(acc.events)} locked()={ {c.code: str(m) for c, m in (acc.balances_locked() or {}).items()} }")

    def on_quote_tick(self, t):
        self.n += 1
        if self.n == 1:
            for mk in self.makes:
                o = mk(self.order_factory)
                self.orders.append(o)
                self.submit_order(o)
        elif self.n == 2:
            self.show("tick 2")
            if self.modify_at is not None:
                o, q, p, tp = self.modify_at
                self.modify_order(self.orders[o], quantity=q, price=p, trigger_price=tp)
            if self.cancel_at is not None:
                self.cancel_order(self.orders[self.cancel_at])
        elif self.n == 3:
            self.show("tick 3")

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted"):
            return
        idx = next((i for i, o in enumerate(self.orders) if o.client_order_id == getattr(e, "client_order_id", None)),
                   "-")
        extra = f" qty={e.last_qty} px={e.last_px}" if name == "OrderFilled" else (
            f" {e.reason}" if hasattr(e, "reason") else "")
        print(f"    #{idx} {name}{extra}")


def runl(title, makes, ticks=None, cancel_at=None, modify_at=None, balances=None):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=AccountType.CASH,
                starting_balances=balances or [Money(10000, USDT), Money(Decimal("1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(BT)
    ticks = ticks or [(60, 95000.0, 95010.0), (120, 95100.0, 95110.0), (180, 95200.0, 95210.0)]
    e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                for ts, b, a in ticks])
    s = L(makes, cancel_at, modify_at)
    e.add_strategy(s)
    e.run()
    sys.stdout.flush()
    e.dispose()


Q = Quantity.from_str


def lim(side, q, p, **kw):
    return lambda f: f.limit(BT.id, side, Q(q), Price.from_str(p), **kw)


def stp(side, q, t):
    return lambda f: f.stop_market(BT.id, side, Q(q), Price.from_str(t))


def stl(side, q, p, t):
    return lambda f: f.stop_limit(BT.id, side, Q(q), Price.from_str(p), Price.from_str(t))


def mit(side, q, t):
    return lambda f: f.market_if_touched(BT.id, side, Q(q), Price.from_str(t))


def lit(side, q, p, t):
    return lambda f: f.limit_if_touched(BT.id, side, Q(q), Price.from_str(p), Price.from_str(t))


def trl(side, q, off):
    return lambda f: f.trailing_stop_market(BT.id, side, Q(q), trailing_offset=Decimal(off),
                                            trailing_offset_type=TrailingOffsetType.PRICE,
                                            trigger_type=TriggerType.BID_ASK)


runl("L1 buy limit 0.01 @94000", [lim(BUY, "0.010000", "94000.00")])
runl("L2 sell limit 0.01 @96000", [lim(SELL, "0.010000", "96000.00")])
runl("L3 two buy limits 0.01 @94000 + 0.02 @93000", [lim(BUY, "0.010000", "94000.00"), lim(BUY, "0.020000", "93000.00")])
runl("L4 buy + sell limits", [lim(BUY, "0.010000", "94000.00"), lim(SELL, "0.020000", "96000.00")])
runl("L5 buy stop 0.01 @96000", [stp(BUY, "0.010000", "96000.00")])
runl("L6 sell stop 0.01 @94000", [stp(SELL, "0.010000", "94000.00")])
runl("L7 buy stop-limit 0.01 p=96100 t=96000", [stl(BUY, "0.010000", "96100.00", "96000.00")])
runl("L8 buy MIT 0.01 @94000", [mit(BUY, "0.010000", "94000.00")])
runl("L9 buy LIT 0.01 p=93900 t=94000", [lit(BUY, "0.010000", "93900.00", "94000.00")])
runl("L10 buy trailing 0.01 off 500", [trl(BUY, "0.010000", "500")])
runl("L11 sell trailing 0.01 off 500", [trl(SELL, "0.010000", "500")])
runl("L12 cancel buy limit on tick 2", [lim(BUY, "0.010000", "94000.00")], cancel_at=0)
runl("L13 modify buy limit to 0.02 @93000 on tick 2", [lim(BUY, "0.010000", "94000.00")],
     modify_at=(0, Q("0.020000"), Price.from_str("93000.00"), None))
runl("L14 partial fill: buy limit 8 @95005 vs ask size 5", [lim(BUY, "8.000000", "95005.00")],
     balances=[Money(1000000, USDT), Money(Decimal("1"), BTC)],
     ticks=[(60, 95100.0, 95110.0), (120, 95000.0, 95004.0), (180, 95200.0, 95210.0)])
runl("L15 buy limit 0.01 @94000.5 (odd notional)", [lim(BUY, "0.010000", "94000.50")])
runl("L16 buy limit 0.000123 @94000.37", [lim(BUY, "0.000123", "94000.37")])
runl("L17 quote-qty buy limit 1000 USDT @94000", [lambda f: f.limit(BT.id, BUY, Q("1000.000000"),
                                                                    Price.from_str("94000.00"), quote_quantity=True)])
runl("L18 sell limit 0.01 @96000 with only USDT", [lim(SELL, "0.010000", "96000.00")],
     balances=[Money(10000, USDT)])
runl("L19 buy limit 0.01 @94000 with only BTC", [lim(BUY, "0.010000", "94000.00")], balances=[Money(1, BTC)])
