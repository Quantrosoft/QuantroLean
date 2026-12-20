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
"""black-box probe, part 80: option expiration: calls and puts, long and short, in, at and out of the money, with
resting orders, without a position, on cash and hedging venues (argv[1] = site)"""
import re
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.data import QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, AggressorSide, OmsType, OptionKind, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import TradeId  # noqa: E402
from nautilus_trader.model.instruments import OptionContract  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider as TIP  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

MIN = 60 * 10 ** 9


def out(text):
    print(re.sub("LEG-(EX|OTM)-[0-9a-f]{8}", "LEG-\\1-x", text))


class P(Strategy):
    def __init__(self, inst, side, resting):
        super().__init__()
        self.inst = inst
        self.side = side
        self.resting = resting
        self.n = 0

    def on_start(self):
        self.subscribe_quote_ticks(self.inst.id)

    def on_quote_tick(self, t):
        if t.instrument_id != self.inst.id:
            return
        self.n += 1
        if self.n == 1:
            if self.side is not None:
                self.submit_order(self.order_factory.market(self.inst.id, self.side, Quantity.from_int(2)))
            if self.resting:
                self.submit_order(self.order_factory.limit(self.inst.id, OrderSide.BUY, Quantity.from_int(1),
                                                           Price.from_str("0.10")))

    def on_event(self, e):
        name = type(e).__name__
        if name in ("OrderInitialized", "OrderSubmitted", "OrderAccepted"):
            return
        if name == "OrderFilled":
            out(f"    OrderFilled {e.instrument_id} {e.order_side.name} {e.last_qty}@{e.last_px} "
                  f"coid={e.client_order_id} voi={e.venue_order_id} liq={e.liquidity_side.name} "
                  f"comm={e.commission} pos={e.position_id} type={e.order_type.name} at {e.ts_event}")
        elif name.startswith("Position"):
            out(f"    {name} {e.instrument_id} {e.side.name} qty={e.quantity} pnl={e.realized_pnl} "
                  f"open={e.opening_order_id} close={getattr(e, 'closing_order_id', None)} at {e.ts_event}")
        else:
            out(f"    {name} at {e.ts_event}")
        sys.stdout.flush()


def option(kind):
    d = OptionContract.to_dict(TIP.aapl_option())
    if kind == OptionKind.PUT:
        d["option_kind"] = "PUT"
        d["id"] = d["id"].replace("C00150000", "P00150000")
        d["raw_symbol"] = d["raw_symbol"].replace("C00150000", "P00150000")
    return OptionContract.from_dict(d)


def run(label, kind, side, under_px, resting=False, acct=AccountType.MARGIN, oms=OmsType.NETTING):
    opt = option(kind)
    under = TIP.equity("AAPL", "OPRA")
    exp = opt.expiration_ns
    print(label)
    sys.stdout.flush()
    e = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    e.add_venue(venue=opt.id.venue, oms_type=oms, account_type=acct,
                starting_balances=[Money(1_000_000, opt.quote_currency)],
                base_currency=opt.quote_currency if acct == AccountType.MARGIN else None)
    e.add_instrument(opt)
    e.add_instrument(under)
    data = []
    for dt, b in ((-2, 3.0), (1, 3.5)):
        ts = exp + dt * MIN
        data.append(QuoteTick(opt.id, Price(b, 2), Price(b + 0.01, 2), Quantity.from_int(1000),
                              Quantity.from_int(1000), ts, ts))
    if under_px is not None:
        ts = exp - MIN
        data.append(TradeTick(under.id, Price(under_px, 2), Quantity.from_int(100), AggressorSide.BUYER,
                              TradeId("U1"), ts, ts))
    e.add_data(sorted(data, key=lambda d: d.ts_init))
    s = P(opt, side, resting)
    e.add_strategy(s)
    try:
        e.run()
    except Exception as ex:  # noqa: BLE001
        print("    run !", type(ex).__name__, str(ex)[:150])
    for p in s.cache.positions():
        out(f"    position {p.id} {p.instrument_id} {p.side.name} qty={p.quantity} open={p.is_open} "
              f"pnl={p.realized_pnl} avg={p.avg_px_open}")
    for o in s.cache.orders():
        out(f"    order {o.client_order_id} {o.instrument_id} {o.order_type.name} {o.side.name} {o.quantity} "
              f"{o.status.name} tif={o.time_in_force.name} ro={o.is_reduce_only} tags={o.tags} "
              f"events={[type(x).__name__ for x in o.events]} strat={o.strategy_id}")
    acc = s.cache.account_for_venue(opt.id.venue)
    print("    balances", [str(b.total) for b in acc.balances().values()], "events", len(acc.events))
    e.dispose()
    sys.stdout.flush()


C, PT = OptionKind.CALL, OptionKind.PUT
B, S = OrderSide.BUY, OrderSide.SELL
run("call long itm", C, B, 160.0)
run("call long otm", C, B, 140.0)
run("call long atm", C, B, 149.0)
run("call short itm", C, S, 160.0)
run("call short otm", C, S, 140.0)
run("put long itm", PT, B, 140.0)
run("put long otm", PT, B, 160.0)
run("put short itm", PT, S, 140.0)
run("call long itm with resting", C, B, 160.0, resting=True)
run("resting only, priced", C, None, 160.0, resting=True)
run("resting only, no price", C, None, None, resting=True)
run("nothing", C, None, None)
run("call long itm cash", C, B, 160.0, acct=AccountType.CASH)
run("call long itm hedging", C, B, 160.0, oms=OmsType.HEDGING)
