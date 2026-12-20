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
"""zipline probe 13: crafted bars - how written prices and volumes come back (rounding, tiny, nan, zero), when
limit / stop orders trigger and at what price, the rounding of limit and stop prices, amounts near integers,
position flips, partial fills under commissions, slippage with limits, order_target with an open order, missing
positions, history before the data."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

import numpy as np  # noqa: E402
from zipline.api import (get_order, order, order_target, set_commission, set_slippage, symbol)  # noqa: E402
from zipline.finance import commission, slippage  # noqa: E402

NAN = float("nan")
# daily rows of VAL: (open, high, low, close, volume) - values around the 3rd decimal
VAL = [(1.0005, 1.0015, 1.0025, 1.0035, 0.4), (2.00049999, 2.0005000001, 0.0004, 0.0005, 0.5),
       (0.0006, 0.0014, 123.4565, 123.4575, 0.6), (99999.9995, 1e-9, 0.00049, 0.00051, 1.5),
       (5.5555, 6.6665, 7.7775, 8.8885, 2.5), (10.1234567, 10.9876543, 10.0000001, 10.0009999, 3.49999),
       (3.0, 3.1, 2.9, NAN, 1000.0), (3.0, 3.1, 2.9, 3.05, 0.0), (3.0, 3.1, 2.9, 0.0, 1000.0),
       (NAN, NAN, NAN, NAN, NAN), (3.0, 3.1, 2.9, 3.0, 1000.0)]
# daily rows of TRG: the trigger tests
TRG = [(100, 100, 100, 100, 1e6), (100, 106, 94, 100, 1e6), (100, 100.5, 99.5, 100, 1e6), (90, 91, 89, 90.5, 1e6),
       (95, 96, 94, 95, 1e6), (110, 112, 108, 111, 1e6), (100, 100, 99, 100, 1e6), (100, 100, 99, 99.99, 1e6),
       (100, 101, 99, 100, 1e6), (100, 101, 99, 100, 0.0), (100, 101, 99, 100, 1e6)]
# LOW: little volume, partial fills; IMP: impact against a limit
LOW = [(50, 51, 49, 50, 1000.0)] * 11
IMP = [(100, 100, 100, 100, 1000.0)] * 11
ROWS = {1: VAL, 2: TRG, 3: LOW, 4: IMP}


def transform(sid, daily, minute):
    d = daily.copy()
    rows = ROWS[sid]
    for i in range(len(d)):
        o, h, lw, c, v = rows[min(i, len(rows) - 1)]
        d.iloc[i] = [o, h, lw, c, v]
    m = minute.copy()
    if sid == 1:
        k = len(m) - 390
        for j, (o, h, lw, c, v) in enumerate(VAL):
            m.iloc[k + j] = [o, h, lw, c, v]
    return d, m


_zh.setup({1: "VAL", 2: "TRG", 3: "LOW", 4: "IMP"}, start="2024-01-02", end="2024-01-17", minute_sessions=1,
          transform=transform)


def values():
    def initialize(context):
        context.a = symbol("VAL")
        context.n = 0

    def handle_data(context, data):
        a = context.a
        print("val", context.n, [repr(float(data.current(a, f))) for f in ("open", "high", "low", "close", "price",
                                                                           "volume")],
              data.current(a, "last_traded"), data.can_trade(a), data.is_stale(a))
        if context.n == 0:
            for k in (1, 2, 3):
                _zh.show(f"  hist{k}", lambda: [repr(float(x)) for x in data.history(a, "close", k, "1d")])
            _zh.show("  hist1m", lambda: data.history(a, "close", 2, "1m"))
        context.n += 1

    def minute_data(context, data):
        if context.n < 12:
            a = context.a
            print("valm", context.n, [repr(float(data.current(a, f))) for f in ("open", "high", "low", "close",
                                                                                "price", "volume")],
                  data.current(a, "last_traded"), data.is_stale(a))
        context.n += 1

    _zh.guarded(lambda: _zh.run(initialize, handle_data))
    _zh.guarded(lambda: _zh.run(initialize, minute_data, freq="minute"))


def triggers():
    def initialize(context):
        context.t = symbol("TRG")
        context.n = 0

    def handle_data(context, data):
        t = context.t
        if context.n == 0:
            for kw in ({"limit_price": 96}, {"stop_price": 105}, {"limit_price": 104, "amount": -1},
                       {"stop_price": 95, "amount": -1}, {"stop_price": 103, "limit_price": 101}):
                amount = kw.pop("amount", 1)
                _zh.show(f"  trg {amount} {kw}", lambda: order(t, amount, **kw))
        if context.n == 6:
            _zh.show("  lim100", lambda: order(t, 1, limit_price=100))
        if context.n == 8:
            _zh.show("  mkt before zero volume", lambda: order(t, 1))
        context.n += 1

    perf = _zh.guarded(lambda: _zh.run(initialize, handle_data))
    if perf is not None:
        _zh.show_ledger(perf, "trg")


def rounding():
    offsets = (0.0, 0.001, 0.004, 0.0044, 0.0045, 0.0046, 0.005, 0.0054, 0.0055, 0.0056, 0.009, 0.0094, 0.0095,
               0.0096, 0.0099)

    def initialize(context):
        context.t = symbol("TRG")
        context.n = 0

    def handle_data(context, data):
        if context.n == 0:
            t = context.t
            for base in (50.0, 0.5, 12345.67):
                for d in offsets:
                    for label, amount, kw in (("buy_lim", 1, {"limit_price": base + d}),
                                              ("sell_lim", -1, {"limit_price": base * 10 + d}),
                                              ("buy_stop", 1, {"stop_price": base * 10 + d}),
                                              ("sell_stop", -1, {"stop_price": base + d})):
                        def one():
                            o = get_order(order(t, amount, **kw))
                            return (repr(o.limit), repr(o.stop))
                        _zh.show(f"  rnd {label} {base} {d}", one)
            for x in (0.9999, 0.99990001, 0.99989999, 1.0001, 1.00009, 1.00011, -0.99995, -0.9998, 2.5, -2.5,
                      1e-5, 2.99995, np.float64(3.7), np.int64(4), True):
                def amt():
                    oid = order(t, x, limit_price=1.0)
                    return None if oid is None else get_order(oid).amount
                _zh.show(f"  amt {x!r}", amt)
        context.n += 1

    _zh.guarded(lambda: _zh.run(initialize, handle_data, end=_zh.SESSIONS[1]))


def ledger(label, steps, comm=None, slip=None):
    def initialize(context):
        context.t = symbol("TRG")
        context.low = symbol("LOW")
        context.imp = symbol("IMP")
        context.n = 0
        if comm is not None:
            set_commission(comm)
        if slip is not None:
            set_slippage(slip)

    def handle_data(context, data):
        for f in steps.get(context.n, ()):
            _zh.show(f"  {label} {context.n} {f.__name__}", lambda: f(context, data))
        context.n += 1

    perf = _zh.guarded(lambda: _zh.run(initialize, handle_data))
    if perf is not None:
        _zh.show_ledger(perf, label)


def buy10(c, d):
    return order(c.t, 10)


def sell25(c, d):
    return order(c.t, -25)


def buy30(c, d):
    return order(c.t, 30)


def tgt10(c, d):
    return [order_target(c.t, 10), order_target(c.t, 10)]


def missing(c, d):
    p = c.portfolio.positions[c.imp]
    return (type(p).__name__, p.amount, p.cost_basis, p.last_sale_price, p.last_sale_date, c.imp in
            c.portfolio.positions, len(c.portfolio.positions))


def low250(c, d):
    return order(c.low, 250)


def low_sell(c, d):
    return order(c.low, -120)


def imp_lim(c, d):
    return [order(c.imp, 10, limit_price=100.01), order(c.imp, 100, limit_price=100.01),
            order(c.imp, -100, limit_price=99.99)]


values()
triggers()
rounding()
ledger("flip", {0: [buy10, missing], 1: [sell25, missing], 3: [buy30], 5: [tgt10]})
ledger("pershare_min", {0: [low250], 4: [low_sell]}, commission.PerShare(cost=0.01, min_trade_cost=5))
ledger("pertrade", {0: [low250], 4: [low_sell]}, commission.PerTrade(cost=3))
ledger("perdollar_part", {0: [low250]}, commission.PerDollar(cost=0.01))
ledger("fixedslip_vol", {0: [low250]}, slip=slippage.FixedSlippage(spread=0.2))
ledger("noslip_vol", {0: [low250]}, slip=slippage.NoSlippage())
ledger("volshare_lim", {0: [imp_lim]}, slip=slippage.VolumeShareSlippage(volume_limit=0.5, price_impact=0.5))
ledger("fixedbp_lim", {0: [imp_lim]}, slip=slippage.FixedBasisPointsSlippage(basis_points=50, volume_limit=0.5))
