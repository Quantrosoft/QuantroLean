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
"""black-box probe, part 84: at which price an order fills when a BAR moves through its price - stop market, limit,
market-if-touched, stop limit, limit-if-touched, a bracket; the bar crossing the price inside its range, opening
beyond it; LAST, MID and BID + ASK bars, BID / ASK bars without their partner; bar_adaptive_high_low_ordering; sizes
above a bar point's size; the same moves as quote ticks and as trade ticks of each aggressor side; the bid / ask an
order is checked against on arrival after trades, alone and with quotes (CORE, MIX, SEQ, MX2: a stop "in the market"
prints them); the re-match of the resting orders after a command (RM); the order of a trail update and another fill
(TO); a bracket whose entry is rejected (N, BP). Prices sit on the instrument's 0.1 tick. Found on corpus file
b4b28d909594 (a stop SELL at 95, a LAST bar 100 / 101 / 94 / 100: the original fills at 95). (argv[1] = site)"""
import sys
import warnings
from decimal import Decimal

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
from nautilus_trader.backtest.engine import BacktestEngine  # noqa: E402
from nautilus_trader.config import BacktestEngineConfig, LoggingConfig  # noqa: E402
from nautilus_trader.model.currencies import USDT  # noqa: E402
from nautilus_trader.model.data import Bar, BarType, QuoteTick, TradeTick  # noqa: E402
from nautilus_trader.model.enums import (AccountType, AggressorSide, OmsType, OrderSide,  # noqa: E402
                                         OrderType, TrailingOffsetType)
from nautilus_trader.model.identifiers import TradeId  # noqa: E402
from nautilus_trader.model.objects import Money  # noqa: E402
from nautilus_trader.test_kit.providers import TestInstrumentProvider  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402

INST = TestInstrumentProvider.btcusdt_perp_binance()
IID = INST.id
MIN = 60 * 10 ** 9
T0 = 1_800_000_000 * 10 ** 9
B, S = OrderSide.BUY, OrderSide.SELL


def say(*a):
    print(*a, flush=True)


def bt(kind):
    return BarType.from_str(f"{IID}-1-MINUTE-{kind}-EXTERNAL")


class Probe(Strategy):
    def __init__(self, case, orders, feeds, at=0):
        super().__init__()
        self.case, self.orders, self.feeds, self.sent, self.at, self.n = case, orders, feeds, False, at, -1
        self.mine = {}

    def on_start(self):
        for f in self.feeds:
            if f == "quote":
                self.subscribe_quote_ticks(IID)
            elif f == "trade":
                self.subscribe_trade_ticks(IID)
            else:
                self.subscribe_bars(bt(f))

    def _send(self, label=""):
        f = self.order_factory
        if self.orders and self.orders[0][0] == "each":   # a market BUY and SELL after every data point: bid / ask
            say(self.case, "after", label)
            self.submit_order(f.market(IID, B, INST.make_qty(1)))
            self.submit_order(f.market(IID, S, INST.make_qty(1)))
            return
        self.n += 1
        if self.sent is False:
            self.sent = set()
        for i, (kind, side, a, b, *at) in enumerate(self.orders):
            if i in self.sent or self.n < (at[0] if at else self.at):   # at: the data point the order goes out on
                continue
            self.sent.add(i)
            q = INST.make_qty(1)
            if kind.endswith("50"):   # quantity 50 on bars of volume 100: more than a bar point's size of 25
                kind, q = kind[:-2], INST.make_qty(50)
            if kind == "cancel":   # a: the index of the order to cancel
                self.cancel_order(self.mine[a])
                continue
            if kind == "modify":   # a: the index of the order, b: its new price
                self.modify_order(self.mine[a], price=INST.make_price(b))
                continue
            if kind == "bracketpo":   # a post-only LIMIT entry at a, stop loss / take profit b = (sl, tp)
                ol = f.bracket(IID, side, q, entry_order_type=OrderType.LIMIT, entry_price=INST.make_price(a),
                               entry_post_only=True, sl_trigger_price=INST.make_price(b[0]),
                               tp_price=INST.make_price(b[1]))
                self.submit_order_list(ol)
                continue
            if kind == "market":
                o = f.market(IID, side, q)
            elif kind == "trail":
                o = f.trailing_stop_market(IID, side, q, trailing_offset=Decimal(str(a)),
                                           trailing_offset_type=TrailingOffsetType.PRICE)
            elif kind == "stop":
                o = f.stop_market(IID, side, q, trigger_price=INST.make_price(a))
            elif kind == "limit":
                o = f.limit(IID, side, q, INST.make_price(a))
            elif kind == "mit":
                o = f.market_if_touched(IID, side, q, trigger_price=INST.make_price(a))
            elif kind == "stoplimit":
                o = f.stop_limit(IID, side, q, price=INST.make_price(b), trigger_price=INST.make_price(a))
            elif kind == "lit":
                o = f.limit_if_touched(IID, side, q, price=INST.make_price(b), trigger_price=INST.make_price(a))
            elif kind == "bracket":
                ol = f.bracket(IID, side, q, sl_trigger_price=INST.make_price(a), tp_price=INST.make_price(b))
                self.submit_order_list(ol)
                continue
            else:
                raise ValueError(kind)
            self.mine[i] = o
            self.submit_order(o)

    def on_bar(self, bar):
        self._send(f"{bar.bar_type.spec.price_type.name} bar {(bar.ts_event - T0) // MIN}")

    def on_quote_tick(self, tick):
        self._send(f"quote {(tick.ts_event - T0) // MIN}")

    def on_trade_tick(self, tick):
        self._send(f"trade {tick.price} {tick.aggressor_side.name}")

    def on_order_updated(self, e):
        say(self.case, "updated", self.cache.order(e.client_order_id).order_type.name, "trigger", e.trigger_price,
            "at", (e.ts_event - T0) // MIN)

    def on_order_triggered(self, e):
        say(self.case, "triggered", self.cache.order(e.client_order_id).order_type.name, "at", (e.ts_event - T0) // MIN)

    def on_order_rejected(self, e):
        say(self.case, "rejected", self.cache.order(e.client_order_id).order_type.name, e.reason)

    def on_order_filled(self, e):
        say(self.case, "fill", self.cache.order(e.client_order_id).order_type.name, e.order_side.name, e.last_px,
            e.liquidity_side.name, "at", (e.ts_event - T0) // MIN)


def bars(kind, rows):
    out = []
    for i, (o, h, lo, c) in enumerate(rows):
        ts = T0 + i * MIN
        p = INST.make_price
        out.append(Bar(bt(kind), p(o), p(h), p(lo), p(c), INST.make_qty(100), ts, ts))
    return out


def bidask(rows, spread=0.1):
    out = []
    for i, (o, h, lo, c) in enumerate(rows):
        ts = T0 + i * MIN
        p = INST.make_price
        out.append(Bar(bt("BID"), p(o), p(h), p(lo), p(c), INST.make_qty(100), ts, ts))
        out.append(Bar(bt("ASK"), p(o + spread), p(h + spread), p(lo + spread), p(c + spread), INST.make_qty(100),
                       ts, ts))
    return out


def quotes(path, spread=0.1):
    out = []
    for i, px in enumerate(path):
        ts = T0 + i * MIN
        out.append(QuoteTick(IID, INST.make_price(px), INST.make_price(px + spread), INST.make_qty(10),
                             INST.make_qty(10), ts, ts))
    return out


def trades(path, side=AggressorSide.BUYER):
    out = []
    for i, px in enumerate(path):
        ts = T0 + i * MIN
        sd = side if not isinstance(side, list) else side[i]
        out.append(TradeTick(IID, INST.make_price(px), INST.make_qty(10), sd, TradeId(f"T{i}"), ts, ts))
    return out


def mixed(rows):
    """("q", bid, ask) quote ticks and ("t", price, aggressor side) trade ticks, one a minute"""
    out = []
    for i, r in enumerate(rows):
        ts = T0 + i * MIN
        if r[0] == "q":
            out.append(QuoteTick(IID, INST.make_price(r[1]), INST.make_price(r[2]), INST.make_qty(10),
                                 INST.make_qty(10), ts, ts))
        else:
            out.append(TradeTick(IID, INST.make_price(r[1]), INST.make_qty(10), r[2], TradeId(f"T{i}"), ts, ts))
    return out


def run(case, orders, data, feeds, adaptive=False, at=0):
    eng = BacktestEngine(config=BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    eng.add_venue(venue=IID.venue, oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
                  starting_balances=[Money(1_000_000, USDT)], base_currency=USDT, default_leverage=Decimal(10),
                  bar_adaptive_high_low_ordering=adaptive)
    eng.add_instrument(INST)
    eng.add_data(data)
    eng.add_strategy(Probe(case, orders, feeds, at))
    try:
        eng.run()
    except Exception as e:  # noqa: BLE001
        say(case, "run raised", type(e).__name__, str(e)[:160])
    eng.dispose()
    say(case, "done")


FLAT = (100, 100, 100, 100)
CASES = [
    ("A stop sell, low through", [("stop", S, 95, None)], [FLAT, (100, 101, 94, 100), FLAT]),
    ("B stop sell, opens below", [("stop", S, 95, None)], [FLAT, (93, 96, 92, 94), FLAT]),
    ("C stop sell, low half a point through", [("stop", S, 95, None)], [FLAT, (100, 101, 94.5, 95.5), FLAT]),
    ("D stop buy, high through", [("stop", B, 105, None)], [FLAT, (100, 107, 99, 101), FLAT]),
    ("E stop buy, opens above", [("stop", B, 105, None)], [FLAT, (106, 107, 104, 105), FLAT]),
    ("F limit buy, low through", [("limit", B, 96, None)], [FLAT, (100, 101, 94, 100), FLAT]),
    ("G limit buy, opens below", [("limit", B, 96, None)], [FLAT, (93, 97, 92, 95), FLAT]),
    ("H limit sell, high through", [("limit", S, 104, None)], [FLAT, (100, 106, 99, 100), FLAT]),
    ("I mit sell, high through", [("mit", S, 104, None)], [FLAT, (100, 106, 99, 100), FLAT]),
    ("I2 mit buy, opens below", [("mit", B, 96, None)], [FLAT, (93, 97, 92, 95), FLAT]),
    ("J stoplimit sell, low through", [("stoplimit", S, 95, 94.5)], [FLAT, (100, 101, 94, 100), FLAT]),
    ("J2 stoplimit sell, low through, limit below low", [("stoplimit", S, 95, 93)], [FLAT, (100, 101, 94, 100), FLAT]),
    ("K lit buy, low through", [("lit", B, 96, 96.5)], [FLAT, (100, 101, 94, 100), FLAT]),
    ("L two stops, both through", [("stop", S, 95, None), ("stop", B, 105, None)], [FLAT, (100, 106, 94, 100), FLAT]),
    ("N bracket buy, both legs through", [("bracket", B, 95, 105)], [FLAT, (100, 106, 94, 100), FLAT]),
    ("N2 bracket buy, sl only", [("bracket", B, 95, 105)], [FLAT, (100, 101, 94, 100), FLAT]),
    ("P stop sell, exactly at trigger", [("stop", S, 95, None)], [FLAT, (100, 101, 95, 100), FLAT]),
    ("Q stop sell, next bar opens below", [("stop", S, 95, None)], [FLAT, (100, 101, 96, 96), (93, 94, 92, 93)]),
]

for name, orders, rows in CASES:
    run(name + " / LAST", orders, bars("LAST", rows), ["LAST"])
for name, orders, rows in CASES[:5] + CASES[5:6] + CASES[13:15]:
    run(name + " / MID", orders, bars("MID", rows), ["MID"])
    run(name + " / BID+ASK", orders, bidask(rows), ["BID", "ASK"])

# bar_adaptive_high_low_ordering: high nearer the open / low nearer the open
ADAPT = [
    ("R high nearer", [("stop", S, 95, None), ("stop", B, 102, None)], [FLAT, (100, 103, 94, 100), FLAT]),
    ("S low nearer", [("stop", S, 97, None), ("stop", B, 105, None)], [FLAT, (100, 106, 97, 100), FLAT]),
    ("T equal", [("stop", S, 95, None), ("stop", B, 105, None)], [FLAT, (100, 106, 94, 100), FLAT]),
    ("U bracket low nearer", [("bracket", B, 98, 105)], [FLAT, (100, 106, 97, 100), FLAT]),
]
for name, orders, rows in ADAPT:
    run(name + " / LAST / adaptive", orders, bars("LAST", rows), ["LAST"], adaptive=True)
    run(name + " / LAST / fixed", orders, bars("LAST", rows), ["LAST"], adaptive=False)

# the same paths as single prices: quote ticks (bid = px) and trade ticks
PATHS = [
    ("V stop sell, jump through", [("stop", S, 95, None)], [100, 101, 94, 100]),
    ("W limit buy, jump through", [("limit", B, 96, None)], [100, 101, 94, 100]),
    ("X stop buy, jump through", [("stop", B, 105, None)], [100, 99, 107, 100]),
]
for name, orders, path in PATHS:
    run(name + " / quotes", orders, quotes(path), ["quote"])
    run(name + " / trades", orders, trades(path), ["trade"])

# BID + ASK bars: processed as pairs or one after the other? (a SELL on the bid's high, a BUY on the ask's low)
L3 = [("limit", S, 104, None), ("limit", B, 96, None)]
run("L3 limit sell high + limit buy low / BID+ASK", L3, bidask([FLAT, (100, 106, 94, 100), FLAT]), ["BID", "ASK"])
run("L3 limit sell high + limit buy low / LAST", L3, bars("LAST", [FLAT, (100, 106, 94, 100), FLAT]), ["LAST"])
# the bid and the ask after every bar: a market BUY (fills at the ask) and SELL (at the bid)
ROWS = [FLAT, (100, 106, 94, 101), (102, 103, 98, 99)]
run("Y market each / BID+ASK", [("each", None, None, None)], bidask(ROWS), ["BID", "ASK"])
run("Y market each / LAST", [("each", None, None, None)], bars("LAST", ROWS), ["LAST"])
# a trailing stop inside a bar: high first raises nothing for a SELL, the low crosses it
run("Z trailing sell / LAST", [("trail", S, 2, None)], bars("LAST", [FLAT, (100, 104, 94, 100), FLAT]), ["LAST"])
run("Z2 trailing buy / LAST", [("trail", B, 2, None)], bars("LAST", [FLAT, (100, 106, 96, 100), FLAT]), ["LAST"])

# the bid and the ask a trade tick leaves, by aggressor side
EACH = [("each", None, None, None)]
TPATH = [100, 101, 94, 100, 103]
for sd in (AggressorSide.BUYER, AggressorSide.SELLER, AggressorSide.NO_AGGRESSOR):
    run(f"TT market each / {sd.name}", EACH, trades(TPATH, sd), ["trade"])
MIXED = [AggressorSide.BUYER, AggressorSide.SELLER, AggressorSide.BUYER, AggressorSide.SELLER, AggressorSide.BUYER]
run("TT market each / mixed", EACH, trades(TPATH, MIXED), ["trade"])
run("TT stop sell 95 / SELLER", [("stop", S, 95, None)], trades(TPATH, AggressorSide.SELLER), ["trade"])
run("TT limit buy 96 / SELLER", [("limit", B, 96, None)], trades(TPATH, AggressorSide.SELLER), ["trade"])
run("TT stop sell 95 / NO_AGGRESSOR", [("stop", S, 95, None)], trades(TPATH, AggressorSide.NO_AGGRESSOR), ["trade"])
run("TT limit buy 96 / mixed", [("limit", B, 96, None)], trades(TPATH, MIXED), ["trade"])
UP = [100, 101, 106, 100, 103]
for sd in (AggressorSide.BUYER, AggressorSide.SELLER):
    run(f"TT limit sell 104 / {sd.name}", [("limit", S, 104, None)], trades(UP, sd), ["trade"])
    run(f"TT stop buy 105 / {sd.name}", [("stop", B, 105, None)], trades(UP, sd), ["trade"])
    run(f"TT mit sell 104 / {sd.name}", [("mit", S, 104, None)], trades(UP, sd), ["trade"])
    run(f"TT mit buy 96 / {sd.name}", [("mit", B, 96, None)], trades(TPATH, sd), ["trade"])
    run(f"TT stoplimit sell 95 94 / {sd.name}", [("stoplimit", S, 95, 94)], trades(TPATH, sd), ["trade"])
    run(f"TT trailing sell 2 / {sd.name}", [("trail", S, 2, None)], trades(UP + [95], sd), ["trade"])
# orders sent right after a trade against the aggressor's direction: marketable on submit?
run("TT submit limit buy 96 after BUYER 94", [("limit", B, 96, None)], trades(TPATH, AggressorSide.BUYER), ["trade"],
    at=2)
run("TT submit stop sell 95 after BUYER 94", [("stop", S, 95, None)], trades(TPATH, AggressorSide.BUYER), ["trade"],
    at=2)
run("TT submit limit sell 104 after SELLER 106", [("limit", S, 104, None)], trades(UP, AggressorSide.SELLER),
    ["trade"], at=2)
# the prices an order is checked against on arrival after trades: a stop "in the market" prints them
NA = AggressorSide.NO_AGGRESSOR
for nm, path, sd in (("BUYER", TPATH, AggressorSide.BUYER), ("SELLER", TPATH, AggressorSide.SELLER),
                     ("NO_AGGRESSOR", TPATH, NA), ("BUYER up", UP, AggressorSide.BUYER),
                     ("SELLER up", UP, AggressorSide.SELLER),
                     ("mixed B S B S B", TPATH, [AggressorSide.BUYER, AggressorSide.SELLER] * 2 + [AggressorSide.BUYER]),
                     ("mixed S B S B S", TPATH, [AggressorSide.SELLER, AggressorSide.BUYER] * 2 + [AggressorSide.SELLER])):
    for k in range(5):
        run(f"CORE {nm} at {k}", [("stop", B, 1, None, k), ("stop", S, 1000, None, k)], trades(path, sd), ["trade"])
# quantity 50 against a bar point's size of 25: one fill at the trigger, or chunks?
BIG = [FLAT, (100, 107, 94, 100), FLAT]
for k in ("stop50", "market50", "limit50", "mit50"):
    a = {"stop50": 95, "market50": None, "limit50": 96, "mit50": 104}[k]
    sd = B if k == "limit50" else S
    run(f"QTY {k} / LAST", [(k, sd, a, None, 0 if k != "market50" else 1)], bars("LAST", BIG), ["LAST"])
    run(f"QTY {k} / BID+ASK", [(k, sd, a, None, 0 if k != "market50" else 1)], bidask(BIG), ["BID", "ASK"])
# does a submit after BUYER 94 also match the orders resting from before?
run("TT resting stop sell 95, then limit buy 90 after BUYER 94", [("stop", S, 95, None, 0), ("limit", B, 90, None, 2)],
    trades(TPATH, AggressorSide.BUYER), ["trade"])
run("TT resting limit buy 96, then stop buy 120 after BUYER 94", [("limit", B, 96, None, 0), ("stop", B, 120, None, 2)],
    trades(TPATH, AggressorSide.BUYER), ["trade"])
run("TT resting stop sell 95, then market buy after BUYER 94", [("stop", S, 95, None, 0), ("market", B, None, None, 2)],
    trades(TPATH, AggressorSide.BUYER), ["trade"])
run("TT resting stop sell 95, then mit sell 120 after BUYER 94",
    [("stop", S, 95, None, 0), ("mit", S, 120, None, 2)], trades(TPATH, AggressorSide.BUYER), ["trade"])
run("TT resting stop sell 95, then trailing buy 3 after BUYER 94",
    [("stop", S, 95, None, 0), ("trail", B, 3, None, 2)], trades(TPATH, AggressorSide.BUYER), ["trade"])
# the same submit cases on a quote book and on a bar book (marketable on submit there?)
run("QQ submit limit buy 96 after bid 94", [("limit", B, 96, None)], quotes(TPATH), ["quote"], at=2)
run("QQ submit stop sell 95 after bid 94", [("stop", S, 95, None)], quotes(TPATH), ["quote"], at=2)
run("BB submit limit buy 96 after close 94", [("limit", B, 96, None)],
    bars("LAST", [FLAT, (100, 101, 99, 101), (101, 101, 94, 94), FLAT]), ["LAST"], at=2)
run("BB submit stop sell 95 after close 94", [("stop", S, 95, None)],
    bars("LAST", [FLAT, (100, 101, 99, 101), (101, 101, 94, 94), FLAT]), ["LAST"], at=2)

# adaptive ordering on BID + ASK pairs: the bid bar's low is nearer, the ask bar's high is nearer
ADBA = []
for i, (o, h, lo, c) in enumerate([FLAT, (100, 106, 97, 100), FLAT]):
    ts = T0 + i * MIN
    p = INST.make_price
    ADBA.append(Bar(bt("BID"), p(o), p(h), p(lo), p(c), INST.make_qty(100), ts, ts))
    ah, al = (h, lo) if i != 1 else (101.1, 90.1)
    ADBA.append(Bar(bt("ASK"), p(o + 0.1), p(ah + 0.1 if i != 1 else ah), p(al + 0.1 if i != 1 else al),
                    p(c + 0.1), INST.make_qty(100), ts, ts))
run("AD two stops / BID+ASK / adaptive", [("stop", S, 97.5, None), ("stop", B, 101, None)], ADBA, ["BID", "ASK"],
    adaptive=True)
run("AD two stops / BID+ASK / fixed", [("stop", S, 97.5, None), ("stop", B, 101, None)], ADBA, ["BID", "ASK"])

# what makes the resting orders match against the trade price after a command: a cancel, a modify?
BT = trades(TPATH, AggressorSide.BUYER)
run("RM cancel after BUYER 94", [("stop", S, 95, None, 0), ("limit", B, 50, None, 0), ("cancel", None, 1, None, 2)],
    BT, ["trade"])
run("RM modify after BUYER 94", [("stop", S, 95, None, 0), ("limit", B, 50, None, 0), ("modify", None, 1, 51, 2)],
    BT, ["trade"])
run("RM core after it", [("limit", B, 50, None, 0), ("cancel", None, 0, None, 2), ("stop", B, 1, None, 3),
                         ("stop", S, 1000, None, 3)], BT, ["trade"])
run("RM core after it at 2", [("limit", B, 50, None, 0), ("cancel", None, 0, None, 2), ("stop", B, 1, None, 2),
                              ("stop", S, 1000, None, 2)], BT, ["trade"])
# quotes and trades together: which side a trade moves, what the market orders take
MIX = mixed([("q", 99.9, 100.1), ("t", 100.5, AggressorSide.BUYER), ("t", 99.5, AggressorSide.SELLER),
             ("t", 100.0, AggressorSide.BUYER), ("t", 100.0, AggressorSide.NO_AGGRESSOR), ("q", 99.8, 100.2),
             ("t", 99.0, AggressorSide.BUYER), ("t", 101.0, AggressorSide.SELLER)])
for k in range(8):
    run(f"MIX core at {k}", [("stop", B, 1, None, k), ("stop", S, 1000, None, k)], MIX, ["quote", "trade"])
run("MIX market each", [("each", None, None, None)], MIX, ["quote", "trade"])
for nm, o in (("limit buy 100", ("limit", B, 100, None)), ("limit sell 100.3", ("limit", S, 100.3, None)),
              ("stop sell 99.7", ("stop", S, 99.7, None)), ("stop buy 100.4", ("stop", B, 100.4, None))):
    run(f"MIX resting {nm}", [o], MIX, ["quote", "trade"])
# the trail update and another fill on the same quote: which event first?
run("TO trailing sell 2 and limit sell 104", [("trail", S, 2, None), ("limit", S, 104, None)],
    quotes([100, 105, 105]), ["quote"])
run("TO limit sell 104 and trailing sell 2", [("limit", S, 104, None), ("trail", S, 2, None)],
    quotes([100, 105, 105]), ["quote"])
run("TO trailing buy 2 and limit buy 96", [("trail", B, 2, None), ("limit", B, 96, None)],
    quotes([100, 95, 95]), ["quote"])
# a bracket whose post-only LIMIT entry is rejected: what happens to its stop loss and take profit?
run("BP bracket post-only entry rejected", [("bracketpo", B, 101, (95, 105))], quotes([100, 100, 100]), ["quote"])
run("BP bracket post-only entry rests", [("bracketpo", B, 99, (95, 105))], quotes([100, 100, 100]), ["quote"])

# longer sequences for the prices an order is checked against: quotes and trades of all aggressor sides
BU, SE = AggressorSide.BUYER, AggressorSide.SELLER
SEQS = {
    "E1": [("q", 99.9, 100.1), ("t", 100.5, BU), ("t", 100.3, BU), ("t", 99.5, SE), ("t", 99.7, SE), ("t", 100.0, NA),
           ("t", 100.6, BU), ("t", 99.4, SE), ("q", 99.8, 100.2), ("t", 101.0, BU), ("t", 100.1, BU), ("t", 99.0, SE),
           ("t", 99.9, SE)],
    "E2": [("t", 100.0, NA), ("t", 101.0, BU), ("t", 100.5, SE), ("t", 100.7, BU), ("t", 99.0, SE), ("t", 98.0, NA),
           ("t", 97.0, BU), ("t", 99.0, SE)],
    "E4": [("t", 100.0, NA), ("t", 101.0, BU), ("q", 99.0, 99.2), ("t", 99.1, BU), ("t", 99.3, SE), ("t", 98.0, SE),
           ("t", 99.6, BU)],
}
for nm, rows in SEQS.items():
    for k in range(len(rows)):
        run(f"SEQ {nm} core at {k}", [("stop", B, 1, None, k), ("stop", S, 1000, None, k)], mixed(rows),
            ["quote", "trade"])
run("SEQ E6 crossed", [("stop", B, 1, None, 3), ("stop", S, 1000, None, 3)],
    mixed([("q", 99.9, 100.1), ("t", 99.0, NA), ("t", 99.2, BU), ("t", 100.5, SE)]), ["quote", "trade"])
run("SEQ E6 crossed at 2", [("stop", B, 1, None, 2), ("stop", S, 1000, None, 2)],
    mixed([("q", 99.9, 100.1), ("t", 99.0, NA), ("t", 99.2, BU), ("t", 100.5, SE)]), ["quote", "trade"])
# after the re-match a command triggers: does a later trade fall back to the quote, or to the re-matched book?
run("SEQ E5 rematch", [("limit", B, 50, None, 0), ("cancel", None, 0, None, 1), ("stop", B, 1, None, 2),
                       ("stop", S, 1000, None, 2)],
    mixed([("q", 99.9, 100.1), ("t", 100.5, BU), ("t", 99.5, SE)]), ["quote", "trade"])
run("SEQ E5b rematch", [("limit", B, 50, None, 0), ("cancel", None, 0, None, 1), ("stop", B, 1, None, 2),
                        ("stop", S, 1000, None, 2)],
    mixed([("q", 99.9, 100.1), ("t", 100.5, BU), ("t", 100.7, BU)]), ["quote", "trade"])


# BID / ASK bars without their partner
def onebar(kind, i, row, dt=0):
    ts = T0 + i * MIN + dt
    p = INST.make_price
    return Bar(bt(kind), p(row[0]), p(row[1]), p(row[2]), p(row[3]), INST.make_qty(100), ts, ts)


R0, R1 = (100, 100, 100, 100), (100, 106, 94, 100)
for nm, data, feeds in (
        ("ASK only", [onebar("ASK", 0, R0), onebar("ASK", 1, R1), onebar("ASK", 2, R0)], ["ASK"]),
        ("ASK before BID", [onebar("ASK", 0, (100.1,) * 4), onebar("BID", 0, R0, 1), onebar("ASK", 1, (100.1, 106.1, 94.1,
                                                                                                       100.1), 0),
                            onebar("BID", 1, R1, 1), onebar("ASK", 2, (100.1,) * 4), onebar("BID", 2, R0, 1)],
         ["BID", "ASK"]),
        ("BID BID ASK", [onebar("BID", 0, R0), onebar("ASK", 0, (100.1,) * 4), onebar("BID", 1, (100, 103, 97, 100)),
                         onebar("BID", 2, R1), onebar("ASK", 2, (100.1, 106.1, 94.1, 100.1)), onebar("BID", 3, R0),
                         onebar("ASK", 3, (100.1,) * 4)], ["BID", "ASK"]),
        ("BID then ASK 30 s later", [onebar("BID", 0, R0), onebar("ASK", 0, (100.1,) * 4, 30 * 10 ** 9),
                                     onebar("BID", 1, R1), onebar("ASK", 1, (100.1, 106.1, 94.1, 100.1), 30 * 10 ** 9),
                                     onebar("BID", 2, R0), onebar("ASK", 2, (100.1,) * 4, 30 * 10 ** 9)],
         ["BID", "ASK"])):
    run(f"PAIR {nm} market each", [("each", None, None, None)], data, feeds)
    run(f"PAIR {nm} two stops", [("stop", S, 95, None), ("stop", B, 105, None)], data, feeds)
    run(f"PAIR {nm} two limits", [("limit", S, 104, None), ("limit", B, 96, None)], data, feeds)
ASKFIRST = [onebar("ASK", 0, (100.1,) * 4), onebar("BID", 0, R0), onebar("ASK", 1, (100.1, 106.1, 94.1, 100.1)),
            onebar("BID", 1, R1), onebar("ASK", 2, (100.1,) * 4), onebar("BID", 2, R0)]
run("PAIR ASK before BID same ts market each", [("each", None, None, None)], ASKFIRST, ["BID", "ASK"])
run("PAIR ASK before BID same ts two stops", [("stop", S, 95, None), ("stop", B, 105, None)], ASKFIRST, ["BID", "ASK"])
p_ = INST.make_price
TSI = []
for i, (bid, ask) in enumerate([((100,) * 4, (100.1,) * 4), (R1, (100.1, 106.1, 94.1, 100.1)), ((100,) * 4, (100.1,) * 4)]):
    ts = T0 + i * MIN
    TSI.append(Bar(bt("BID"), *[p_(x) for x in bid], INST.make_qty(100), ts, ts))
    TSI.append(Bar(bt("ASK"), *[p_(x) for x in ask], INST.make_qty(100), ts, ts + 1))
run("PAIR same ts_event, ts_init 1 ns apart two stops", [("stop", S, 95, None), ("stop", B, 105, None)], TSI,
    ["BID", "ASK"])

# with a quote: does a trade match the resting orders with both sides at the moved price, or only limits specially?
Q0 = ("q", 99.9, 100.1)
for nm, rows, o in (
        ("mit sell 100.3 / BUYER 100.5", [Q0, ("t", 100.5, BU), Q0], ("mit", S, 100.3, None)),
        ("mit buy 99.7 / SELLER 99.5", [Q0, ("t", 99.5, SE), Q0], ("mit", B, 99.7, None)),
        ("limit sell 100.0 inside the spread / BUYER 100.0", [Q0, ("t", 100.0, BU), Q0], ("limit", S, 100.0, None)),
        ("limit buy 100.0 inside the spread / SELLER 100.0", [Q0, ("t", 100.0, SE), Q0], ("limit", B, 100.0, None)),
        ("limit sell 100.0 / BUYER 99.9", [Q0, ("t", 99.9, BU), Q0], ("limit", S, 100.0, None)),
        ("trailing sell 0.5 / BUYER 100.5", [Q0, ("t", 100.5, BU), Q0, ("t", 99.0, SE)], ("trail", S, 0.5, None)),
        ("trailing buy 0.5 / SELLER 99.5", [Q0, ("t", 99.5, SE), Q0, ("t", 101.0, BU)], ("trail", B, 0.5, None)),
        ("stoplimit buy 100.3 100.6 / BUYER 100.5", [Q0, ("t", 100.5, BU), Q0], ("stoplimit", B, 100.3, 100.6)),
        ("lit sell 100.3 100.2 / BUYER 100.5", [Q0, ("t", 100.5, BU), Q0], ("lit", S, 100.3, 100.2))):
    run(f"MX2 {nm}", [o], mixed(rows), ["quote", "trade"])
# the bid a BUYER trade matches with: the quote's or the one the last SELLER trade left (all prices on the 0.1 tick)
run("MX2 mit sell 99.8 placed after SELLER 99.5, then BUYER 99.7", [("mit", S, 99.8, None, 1)],
    mixed([Q0, ("t", 99.5, SE), ("t", 99.7, BU), Q0]), ["quote", "trade"])
run("MX2 mit buy 100.2 placed after BUYER 100.5, then SELLER 100.3", [("mit", B, 100.2, None, 1)],
    mixed([Q0, ("t", 100.5, BU), ("t", 100.3, SE), Q0]), ["quote", "trade"])
run("MX2 stop sell 99.8 / BUYER 99.7 below the quote bid", [("stop", S, 99.8, None)],
    mixed([Q0, ("t", 99.7, BU), Q0]), ["quote", "trade"])
