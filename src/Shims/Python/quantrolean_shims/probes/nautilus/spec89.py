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
"""black-box probe, part 89: the portfolio analyzer after a run - realized returns of the positions, the returns
series, the returns / pnl / general statistics and the result's stats, for no position, one, several over some
days (winners and losers, two on one day) and losers only (argv[1] = site)"""
import math
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USD  # noqa: E402
from nautilus_trader.model.data import QuoteTick  # noqa: E402
from nautilus_trader.model.enums import AccountType, OmsType, OrderSide  # noqa: E402
from nautilus_trader.model.identifiers import Venue  # noqa: E402
from nautilus_trader.model.objects import Money, Price, Quantity  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.default_fx_ccy("EUR/USD")
DAY = 86_400_000_000_000
T0 = 1_700_006_400_000_000_000   # a midnight (UTC)


def show(x):
    # floats to 12 significant digits: the expectancy's summation order in the original is not known to the last bit
    # (the shim's portfolio analyzer notes 11 of 13 runs equal to the last bit, the rest about 1e-14 apart)
    if isinstance(x, float):
        return "nan" if math.isnan(x) else repr(float(f"{x:.12g}"))
    if isinstance(x, dict):
        return "{" + ", ".join(f"{k!r}: {show(v)}" for k, v in x.items()) + "}"
    return repr(x)


class Probe(Strategy):
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.n = 0

    def on_start(self):
        self.subscribe_quote_ticks(INST.id)

    def on_quote_tick(self, tick):
        self.n += 1
        side = self.plan.get(self.n)
        if side == "close":
            self.close_all_positions(INST.id)
        elif side is not None:
            self.submit_order(self.order_factory.market(INST.id, side, Quantity.from_int(100000)))


def run(label, quotes, plan):
    """quotes: (day, hour, bid); plan: tick number -> BUY / SELL / close"""
    print("=====", label)
    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    engine.add_venue(venue=Venue("SIM"), oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                     starting_balances=[Money(10000, USD)], base_currency=USD, bar_execution=False)
    engine.add_instrument(INST)
    data = []
    for day, hour, bid in quotes:
        ts = T0 + day * DAY + hour * 3_600_000_000_000
        data.append(QuoteTick(INST.id, Price(bid, 5), Price(bid + 0.0001, 5), Quantity.from_int(10 ** 7),
                              Quantity.from_int(10 ** 7), ts, ts))
    engine.add_data(data)
    engine.add_strategy(Probe(plan))
    engine.run()
    positions = engine.cache.positions() + engine.cache.position_snapshots()
    print("realized returns", [show(p.realized_return) for p in engine.cache.positions()])
    print("realized pnls", [str(p.realized_pnl) for p in engine.cache.positions()])
    an = engine.portfolio.analyzer
    print("returns before", show(dict(an.returns())))
    r = engine.get_result()
    print("result stats_returns", show(r.stats_returns))
    print("result stats_pnls", show(r.stats_pnls))
    print("returns after", show({str(k): v for k, v in an.returns().items()}))
    ser = an.returns()
    print("returns series", type(ser).__name__, ser.dtype, ser.name, type(ser.index).__name__,
          getattr(ser.index, "freq", None), getattr(ser.index, "tz", None))
    print("general", show(an.get_performance_stats_general()))
    print("n positions", len(positions), "snapshot types", sorted({type(p).__name__ for p in
                                                                  engine.cache.position_snapshots()}))
    engine.dispose()


B, S = OrderSide.BUY, OrderSide.SELL
run("no position", [(0, 1, 1.1), (0, 2, 1.1)], {})
run("one winner", [(0, 1, 1.1), (0, 2, 1.1010), (0, 3, 1.1)], {1: B, 2: "close"})
run("five over three days", [(0, 1, 1.1000), (0, 2, 1.1020), (0, 3, 1.1010), (0, 4, 1.0990), (1, 1, 1.0990),
                             (1, 2, 1.0950), (1, 3, 1.0960), (1, 4, 1.0990), (2, 1, 1.1000), (2, 2, 1.1030),
                             (2, 3, 1.1030)],
    {1: B, 2: "close", 3: S, 4: "close", 5: B, 6: "close", 7: B, 8: "close", 9: S, 10: "close"})
run("losers only", [(0, 1, 1.1000), (0, 2, 1.0990), (1, 1, 1.0990), (1, 2, 1.0980), (1, 3, 1.0980)],
    {1: B, 2: "close", 3: B, 4: "close"})
run("two on one day", [(0, 1, 1.1000), (0, 2, 1.1020), (0, 3, 1.1010), (0, 4, 1.0990)],
    {1: B, 2: "close", 3: S, 4: "close"})
run("gap day without ticks", [(0, 1, 1.1000), (0, 2, 1.1020), (2, 1, 1.1010), (2, 2, 1.0990), (2, 3, 1.0990)],
    {1: B, 2: "close", 3: S, 4: "close"})
run("quiet day with ticks", [(0, 1, 1.1000), (0, 2, 1.1020), (1, 1, 1.1020), (1, 2, 1.1020), (2, 1, 1.1010),
                             (2, 2, 1.0990)],
    {1: B, 2: "close", 5: S, 6: "close"})
run("held over night", [(0, 22, 1.1000), (1, 3, 1.1020), (1, 4, 1.1020)], {1: B, 2: "close"})
run("open at the end", [(0, 1, 1.1000), (0, 2, 1.1020), (1, 1, 1.1010), (2, 2, 1.1030)], {1: B, 2: "close", 3: B})
run("one long of three", [(0, 1, 1.1000), (0, 2, 1.1020), (1, 1, 1.1010), (1, 2, 1.1000), (2, 1, 1.1000),
                          (2, 2, 1.0990), (2, 3, 1.0990)],
    {1: B, 2: "close", 3: S, 4: "close", 5: S, 6: "close"})
run("winners over two days", [(0, 1, 1.1000), (0, 2, 1.1020), (1, 1, 1.1010), (1, 2, 1.1040), (1, 3, 1.1040)],
    {1: B, 2: "close", 3: B, 4: "close"})
run("big loser then small winner, one day", [(0, 1, 1.1000), (0, 2, 1.0950), (0, 3, 1.0960), (0, 4, 1.0970)],
    {1: B, 2: "close", 3: B, 4: "close"})
run("small winner then big loser, one day", [(0, 1, 1.1000), (0, 2, 1.1010), (0, 3, 1.1010), (0, 4, 1.0950)],
    {1: B, 2: "close", 3: B, 4: "close"})
run("first trade next day", [(0, 23, 1.1000), (1, 1, 1.1000), (1, 2, 1.1020), (1, 3, 1.1020)],
    {2: B, 3: "close"})
run("up, up, down", [(0, 1, 1.1000), (0, 2, 1.1020), (1, 1, 1.1010), (1, 2, 1.1040), (2, 1, 1.1040),
                     (2, 2, 1.1000), (2, 3, 1.1000)],
    {1: B, 2: "close", 3: B, 4: "close", 5: B, 6: "close"})
