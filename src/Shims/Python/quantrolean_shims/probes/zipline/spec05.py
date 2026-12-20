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
"""zipline probe 05: one daily run - what handle_data sees (time, current, history, portfolio) and the whole
performance frame of a few market orders."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import get_datetime, order, order_target, record, symbol  # noqa: E402

_zh.setup({1: "AAA"}, start="2024-01-02", end="2024-01-19", minute_sessions=2)
LOG = []


def initialize(context):
    context.a = symbol("AAA")
    context.n = 0
    _zh.show("init get_datetime", get_datetime)
    print("init portfolio", context.portfolio.cash, context.portfolio.portfolio_value)


def handle_data(context, data):
    a = context.a
    context.n += 1
    n = context.n
    print("hd", n, get_datetime(), "price", _zh.fmt(data.current(a, "price")), "close",
          _zh.fmt(data.current(a, "close")), "open", _zh.fmt(data.current(a, "open")),
          "volume", _zh.fmt(data.current(a, "volume")), "last_traded", data.current(a, "last_traded"))
    for k in (1, 2, 3):
        _zh.show(f"   hist{k}", lambda: [(str(i), _zh.fmt(x)) for i, x in data.history(a, "close", k, "1d").items()])
    p = context.portfolio
    pos = p.positions[a] if a in p.positions else None
    print("   pf cash", _zh.fmt(p.cash), "value", _zh.fmt(p.portfolio_value), "pv", _zh.fmt(p.positions_value),
          "pos", None if pos is None else (pos.amount, _zh.fmt(pos.cost_basis), _zh.fmt(pos.last_sale_price),
                                           pos.last_sale_date))
    if n == 2:
        print("   order ->", type(order(a, 10)).__name__)
    if n == 5:
        order(a, -4)
    if n == 7:
        order_target(a, 0)
    record(n=n, px=data.current(a, "price"))


perf = _zh.guarded(lambda: _zh.run(initialize, handle_data))
if perf is not None:
    _zh.show_perf(perf)
