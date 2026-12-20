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
"""zipline probe 10: minute runs - '1m' and '1d' history in a minute run (across the session start, the partial
day), current / can_trade / is_stale on zero-volume minutes, fills minute by minute under the volume limit, history
shapes for several assets and fields, the daily performance frame of a minute run."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import get_datetime, order, record, symbol  # noqa: E402

_zh.setup({1: "AAA", 2: "BBB"}, start="2024-01-02", end="2024-01-12", minute_sessions=3, zero_every=7, vol=(5, 60))
N = {"m": 0}


def initialize(context):
    context.a = symbol("AAA")
    context.b = symbol("BBB")


def ser(s):
    return [(str(i)[5:16], _zh.fmt(v)) for i, v in s.items()]


def handle_data(context, data):
    N["m"] += 1
    m = N["m"]
    a = context.a
    if m in (1, 2, 6, 7, 8, 391, 392, 780):
        print("min", m, get_datetime(), [(f, _zh.fmt(data.current(a, f))) for f in
                                         ("open", "high", "low", "close", "price", "volume")],
              data.current(a, "last_traded"), data.can_trade(a), data.is_stale(a))
        _zh.show("  h1m", lambda: ser(data.history(a, "close", 3, "1m")))
        _zh.show("  h1m_vol", lambda: ser(data.history(a, "volume", 3, "1m")))
        _zh.show("  h1d", lambda: [ser(data.history(a, f, 2, "1d")) for f in ("open", "high", "low", "close",
                                                                             "volume", "price")])
    if m == 2:
        _zh.show("  shape_assets", lambda: repr(data.history([a, context.b], "close", 2, "1m")))
        _zh.show("  shape_fields", lambda: repr(data.history(a, ["open", "close"], 2, "1m")))
        _zh.show("  shape_both", lambda: repr(data.history([a, context.b], ["open", "close"], 2, "1m")))
        _zh.show("  cur_multi", lambda: repr(data.current([a, context.b], ["price", "volume"])))
        _zh.show("  cur_assets", lambda: repr(data.current([a, context.b], "price")))
        _zh.show("  cur_fields", lambda: repr(data.current(a, ["price", "volume"])))
        _zh.show("  h1d_shape", lambda: repr(data.history([a, context.b], "close", 2, "1d")))
        order(a, 300)
    record(m=m)


perf = _zh.guarded(lambda: _zh.run(initialize, handle_data, freq="minute"))
if perf is not None:
    _zh.show_ledger(perf, "minute")
    print("columns", sorted(perf.columns))
    print("index", list(perf.index))
