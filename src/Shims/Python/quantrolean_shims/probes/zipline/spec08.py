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
"""zipline probe 08: order types and amounts - limit / stop / stop-limit (keywords and styles), triggers that do
and do not happen, the target and percent orders with their rounding, fractional and zero amounts, open orders,
cancel_order, get_order."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import (cancel_order, get_open_orders, get_order, order, order_percent, order_target,  # noqa: E402
                         order_target_percent, order_target_value, order_value, symbol)
from zipline.finance.execution import LimitOrder, MarketOrder, StopLimitOrder, StopOrder  # noqa: E402

_zh.setup({1: "AAA", 2: "BBB"}, start="2024-01-02", end="2024-01-19", minute_sessions=2)


def case(label, steps, rows=None, freq="daily"):
    def initialize(context):
        context.a = symbol("AAA")
        context.b = symbol("BBB")
        context.n = 0
        context.ids = []

    def handle_data(context, data):
        context.n += 1
        for step in steps.get(context.n, ()):
            _zh.show(f"{label} {context.n} {step.__name__}", lambda: step(context, data))

    perf = _zh.guarded(lambda: _zh.run(initialize, handle_data, freq=freq))
    if perf is not None:
        _zh.show_ledger(perf if rows is None else perf.iloc[:rows], label)


def px(context, data):
    return _zh.fmt(data.current(context.a, "price"))


def lim_buy_low(c, d):
    return order(c.a, 10, limit_price=d.current(c.a, "price") - 1.234)


def lim_buy_high(c, d):
    return order(c.a, 10, limit_price=d.current(c.a, "price") + 5.0)


def stop_sell(c, d):
    return order(c.a, -10, stop_price=d.current(c.a, "price") - 0.5555)


def stop_buy(c, d):
    return order(c.a, 10, style=StopOrder(d.current(c.a, "price") + 0.3333))


def stoplim(c, d):
    p = d.current(c.a, "price")
    return order(c.a, 10, style=StopLimitOrder(limit_price=p + 2.0, stop_price=p + 0.25))


def lim_style(c, d):
    return order(c.a, -7, style=LimitOrder(d.current(c.a, "price") + 0.0049))


def mkt_style(c, d):
    return order(c.a, 3, style=MarketOrder())


def both_kw(c, d):
    return order(c.a, 5, limit_price=1.0, style=LimitOrder(2.0))


def frac(c, d):
    return [order(c.a, 10.7), order(c.a, -3.2), order(c.a, 0), order(c.a, 0.9999999999)]


def tgt(c, d):
    return order_target(c.a, 25)


def tgt_again(c, d):
    return order_target(c.a, 25)


def tpct(c, d):
    return [order_target_percent(c.a, 0.333), order_target_percent(c.b, -0.25)]


def pct(c, d):
    return order_percent(c.a, 0.1)


def val(c, d):
    return [order_value(c.a, 1234.56), order_value(c.b, -999.0)]


def tval(c, d):
    return order_target_value(c.a, 5000.0)


def opens(c, d):
    oo = get_open_orders()
    return {str(k): [(o.amount, o.filled, int(o.status)) for o in v] for k, v in oo.items()}


def opens_a(c, d):
    return [(o.amount, o.filled, int(o.status), type(o).__name__) for o in get_open_orders(c.a)]


def keep_id(c, d):
    oid = order(c.a, 10, limit_price=1.0)
    c.ids.append(oid)
    return type(oid).__name__


def show_order(c, d):
    o = get_order(c.ids[0])
    return (type(o).__name__, o.amount, o.filled, int(o.status), _zh.fmt(o.limit), o.open_amount,
            str(o.sid), o.dt, o.created, o.id == c.ids[0], o.direction, o.triggered, o.stop_reached, o.limit_reached)


def cancel(c, d):
    return cancel_order(c.ids[0])


def show_order_after(c, d):
    o = get_order(c.ids[0])
    return (o.amount, o.filled, int(o.status), o.open_amount)


case("limits", {1: [lim_buy_low, lim_buy_high, stop_sell, stop_buy, stoplim, lim_style, mkt_style, both_kw],
                2: [opens], 3: [opens_a]})
case("amounts", {1: [frac], 2: [tgt], 3: [tgt_again], 4: [tpct], 5: [pct], 6: [val], 7: [tval], 8: [opens]}, rows=10)
case("cancel", {1: [keep_id, opens], 2: [show_order, cancel, show_order_after, opens], 3: [opens]}, rows=4)
case("minute_limits", {1: [lim_buy_low, stop_buy, lim_buy_high], 2: [opens], 30: [opens]}, freq="minute")
