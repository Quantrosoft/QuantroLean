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
"""black-box probe, part 26: cache and portfolio queries inside a run - list orders, counts, latest data, prices,
position and account views (argv[1] = site)"""
import re
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import BarType, QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide, PriceType  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
MIN = 60_000_000_000
T0 = 1_700_000_000_000_000_000 - (1_700_000_000_000_000_000 % MIN)
BT = BarType.from_str("EUR/USD.SIM-1-MINUTE-BID-INTERNAL")


def clean(s):
    s = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "U", str(s))
    s = re.sub(r"O-2023\d+-\d+-\d+-\d+-(\d+)", r"O-\1", s)
    return s


def say(what, obj=""):
    print(f"{what}: {clean(obj)[:700]}")


def short(xs):
    return [clean(x)[-6:] for x in xs]


class Probe(Strategy):
    def __init__(self):
        super().__init__()
        self.n = 0

    def on_start(self):
        say("ids", (str(self.id), self.order_id_tag, str(self.trader_id), repr(self), str(self), self.oms_type))
        say("strategy_ids", sorted(str(x) for x in self.cache.strategy_ids()))
        self.subscribe_quote_ticks(INST.id)
        self.subscribe_bars(BT)
        say("instrument same", self.cache.instrument(INST.id) is INST)
        say("instruments", [str(i.id) for i in self.cache.instruments()])
        say("instrument_ids", [str(i) for i in self.cache.instrument_ids()])
        a = self.cache.account_for_venue(Venue("SIM"))
        say("account", (str(a.id), a.type, repr(a), str(a)))
        say("price none", self.cache.price(INST.id, PriceType.BID))
        say("quote none", self.cache.quote_tick(INST.id))

    def on_bar(self, bar):
        say("bar", (repr(bar), self.cache.bar_count(BT), [str(b.ts_event)[-12:] for b in self.cache.bars(BT)],
                    str(self.cache.bar(BT).ts_event)[-12:], self.cache.bar(BT, 5)))

    def on_quote_tick(self, tick):
        self.n += 1
        c = self.cache
        if self.n == 1:
            say("prices", [str(c.price(INST.id, pt)) for pt in (PriceType.BID, PriceType.ASK, PriceType.MID,
                                                                 PriceType.LAST)])
            for i in range(12):
                o = self.order_factory.limit(INST.id, OrderSide.BUY, Quantity.from_int(1000), Price(1.0 + i / 1000, 5))
                self.submit_order(o)
            say("orders n1", short(o.client_order_id for o in c.orders()))
        if self.n == 2:
            say("orders", short(o.client_order_id for o in c.orders()))
            say("orders_open", short(o.client_order_id for o in c.orders_open()))
            say("client_order_ids", short(sorted(c.client_order_ids())))
            say("counts", (c.orders_total_count(), c.orders_open_count(), c.orders_closed_count(),
                           c.orders_inflight_count(), c.orders_emulated_count()))
            say("quote ticks", (c.quote_tick_count(INST.id), [str(t.bid_price) for t in c.quote_ticks(INST.id)],
                                str(c.quote_tick(INST.id).bid_price), str(c.quote_tick(INST.id, 1).bid_price),
                                c.quote_tick(INST.id, 7)))
            say("prices", [str(c.price(INST.id, pt)) for pt in (PriceType.BID, PriceType.ASK, PriceType.MID,
                                                                 PriceType.LAST)])
            self.cancel_order(c.orders()[3])
            self.submit_order(self.order_factory.market(INST.id, OrderSide.BUY, Quantity.from_int(10000)))
        if self.n == 3:
            say("after cancel", (c.orders_open_count(), c.orders_closed_count(),
                                 short(o.client_order_id for o in c.orders_closed())))
            pos = c.positions_open()
            say("positions_open", [repr(p) for p in pos])
            say("position ids", ([str(x) for x in c.position_ids()], [str(x) for x in c.position_open_ids()],
                                 c.positions_total_count(), c.positions_open_count(), c.positions_closed_count()))
            pf = self.portfolio
            say("net_position", (repr(pf.net_position(INST.id)), type(pf.net_position(INST.id)).__name__))
            say("flags", (pf.is_flat(INST.id), pf.is_net_long(INST.id), pf.is_net_short(INST.id),
                          pf.is_completely_flat()))
            say("unrealized", (repr(pf.unrealized_pnl(INST.id)), repr(pf.unrealized_pnls(Venue("SIM"))),
                               repr(pf.realized_pnl(INST.id)), repr(pf.total_pnl(INST.id))))
            say("exposure", (repr(pf.net_exposure(INST.id)), repr(pf.net_exposures(Venue("SIM")))))
            say("margins", (repr(pf.margins_init(Venue("SIM"))), repr(pf.margins_maint(Venue("SIM"))),
                            repr(pf.balances_locked(Venue("SIM")))))
            say("equity", repr(pf.equity(Venue("SIM"))))
            say("mark_values", repr(pf.mark_values(Venue("SIM"))))
            say("account pf", repr(pf.account(Venue("SIM"))))
            p0 = pos[0]
            say("position for order", (str(c.position_id(p0.opening_order_id)),
                                       repr(c.position_for_order(p0.opening_order_id)),
                                       str(c.strategy_id_for_position(p0.id)), c.is_position_open(p0.id)))
            say("calc unrealized", repr(c.calculate_unrealized_pnl(p0)))
            say("orders_for_position", short(o.client_order_id for o in c.orders_for_position(p0.id)))
            say("positions side", (len(c.positions(side=1)), len(c.positions(side=2)), len(c.positions_open(side=2))))
            say("orders side", (len(c.orders(side=OrderSide.BUY)), len(c.orders(side=OrderSide.SELL))))
            self.close_all_positions(INST.id)
            self.cancel_all_orders(INST.id)
        if self.n == 5:
            say("closed", (c.positions_open_count(), c.positions_closed_count(),
                           [repr(p) for p in c.positions_closed()], c.orders_open_count()))
            pf = self.portfolio
            say("flat flags", (pf.is_flat(INST.id), repr(pf.net_position(INST.id)), repr(pf.unrealized_pnl(INST.id)),
                               repr(pf.realized_pnl(INST.id)), repr(pf.realized_pnls(Venue("SIM")))))
            a = pf.account(Venue("SIM"))
            say("account end", (repr(a.balance_total()), repr(a.balance_free()), repr(a.balances()),
                                repr(a.commissions()), repr(a.commission(USD)), a.event_count, repr(a.last_event)))
            say("starting", repr(a.starting_balances()))
            say("currencies", repr(a.currencies()))


def main():
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    quotes = [(1.1000, 1.1002), (1.1004, 1.1006), (1.1010, 1.1012), (1.1015, 1.1017), (1.1020, 1.1022),
              (1.1018, 1.1020), (1.1030, 1.1032)]
    for i, (b, a) in enumerate(quotes):
        ts = T0 + i * 20_000_000_000 + 1_000_000_000
        data.append(QuoteTick(INST.id, Price(b, 5), Price(a, 5), Quantity.from_int(1000000),
                              Quantity.from_int(1000000), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe())
    engine.run()
    say("end orders", short(o.client_order_id for o in engine.cache.orders()))
    say("trader", (repr(engine.trader), [str(s.id) for s in engine.trader.strategies()],
                   str(engine.trader_id), engine.iteration))
    say("result", re.sub(r"run_started=\d+, run_finished=\d+", "run_started=<wall clock>, run_finished=<wall clock>",
                         repr(engine.get_result()))[:600])
    # every field of the result, the wall-clock stamps and the host name masked
    res = engine.get_result()
    for name in sorted(n for n in dir(res) if not n.startswith("_")):
        v = getattr(res, name)
        if callable(v):
            continue
        if name in ("run_started", "run_finished", "machine_id"):
            v = type(v).__name__
        print("  result field", name, "=", repr(v)[:1500])


main()
