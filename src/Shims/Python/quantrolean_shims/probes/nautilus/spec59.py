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
"""black-box probe, part 59: which order events append an account state before the strategy sees them: stop-limit
triggers, expiry, quote-quantity conversion, market-to-limit rests, refused modify/cancel, partial fills (argv[1] =
site)"""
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
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=at,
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
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=at,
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




class V(L):
    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted"):
            return
        acc = self.portfolio.account(BT.id.venue)
        print(f"    {name}: states={len(acc.events)} " + ", ".join(
            f"{c.code} total={b.total.as_double():g} locked={b.locked.as_double():g}"
            for c, b in sorted(acc.balances().items(), key=lambda x: x[0].code)))


def runv(title, makes, cancel_at=None, modify_at=None, at=AccountType.CASH):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=at,
                starting_balances=[Money(10000, USDT), Money(Decimal("1"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(BT)
    e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                for ts, b, a in ((60, 95000.0, 95010.0), (120, 94100.0, 94110.0), (180, 93900.0, 93910.0))])
    e.add_strategy(V(makes, cancel_at, modify_at))
    e.run()
    sys.stdout.flush()
    e.dispose()




class W(V):
    def __init__(self, makes, cancel_at=None, modify_at=None, extra=None):
        super().__init__(makes, cancel_at, modify_at)
        self.extra = extra

    def on_quote_tick(self, t):
        super().on_quote_tick(t)
        if self.extra is not None and self.n == 2:
            self.extra(self)


def runw(title, makes, ticks, extra=None, at=AccountType.CASH):
    print(title)
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=Venue("BINANCE"), oms_type=OmsType.NETTING, account_type=at,
                starting_balances=[Money(BAL, USDT), Money(Decimal("10"), BTC)], base_currency=None,
                bar_execution=False)
    e.add_instrument(BT)
    e.add_data([QuoteTick(BT.id, Price(b, 2), Price(a, 2), Quantity(5, 6), Quantity(5, 6), ts * NS, ts * NS)
                for ts, b, a in ticks])
    e.add_strategy(W(makes, extra=extra))
    e.run()
    sys.stdout.flush()
    e.dispose()


BAL = 1000000
T = [(60, 95000.0, 95010.0), (120, 95300.0, 95310.0), (180, 95100.0, 95110.0), (240, 95000.0, 95010.0)]
runw("S1 stop-limit buy t=95300 p=95200 triggers on tick 2, rests", [stl(BUY, "0.010000", "95200.00", "95300.00")], T)
runw("S2 GTD buy limit expires", [lambda f: f.limit(BT.id, BUY, Q("0.010000"), Price.from_str("94000.00"),
                                                    time_in_force=TimeInForce.GTD,
                                                    expire_time=__import__("pandas").Timestamp(90 * NS, tz="UTC"))], T)
runw("S3 quote-qty market buy 1000 USDT", [lambda f: f.market(BT.id, BUY, Q("1000.000000"), quote_quantity=True)], T)
runw("S4 market-to-limit buy 8 vs ask size 5", [lambda f: f.market_to_limit(BT.id, BUY, Q("8.000000"))], T)
runw("S5 modify a filled order", [lambda f: f.market(BT.id, BUY, Q("0.010000"))], T,
     extra=lambda s: s.modify_order(s.orders[0], quantity=Q("0.020000")))
runw("S6 cancel a filled order", [lambda f: f.market(BT.id, BUY, Q("0.010000"))], T,
     extra=lambda s: s.cancel_order(s.orders[0]))
runw("S7 limit buy 8 partial fills", [lim(BUY, "8.000000", "95015.00")],
     [(60, 95100.0, 95110.0), (120, 95000.0, 95010.0), (180, 95000.0, 95012.0), (240, 95000.0, 95010.0)])
runw("S8 quote-qty stop-market buy 1000 USDT t=95300", [lambda f: f.stop_market(
    BT.id, BUY, Q("1000.000000"), Price.from_str("95300.00"), quote_quantity=True)], T)
BAL = 10000000
runw("S9 limit buy 8 partial fill 5, then no more fills (10M USDT)", [lim(BUY, "8.000000", "95015.00")],
     [(60, 95100.0, 95110.0), (120, 95000.0, 95010.0), (180, 95100.0, 95110.0), (240, 95100.0, 95110.0)],
     extra=lambda s: s.submit_order(s.order_factory.limit(BT.id, BUY, Q("0.010000"), Price.from_str("90000.00"))))
