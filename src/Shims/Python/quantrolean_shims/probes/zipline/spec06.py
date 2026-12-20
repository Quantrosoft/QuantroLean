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
"""zipline probe 06: how bars come back from the bundle - prices with many decimals, very large and very small
prices, fractional volumes, zero-volume minutes; daily and minute reads, full float precision."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import symbol  # noqa: E402

SCALE = {1: 0.0098765431, 2: 911.2345678, 3: 0.000123456, 4: 1.0}


def transform(sid, daily, minute):
    d, m = daily.copy(), minute.copy()
    for f in ("open", "high", "low", "close"):
        d[f] = d[f] * SCALE[sid]
        m[f] = m[f] * SCALE[sid]
    d["volume"] = d["volume"] * 0.37 + 0.6
    m["volume"] = m["volume"] * 0.37 + 0.6
    if sid == 4:
        m.iloc[3:6, m.columns.get_loc("volume")] = 0.0
        m.iloc[7, m.columns.get_loc("close")] = float("nan")
    return d, m


_zh.setup({1: "DEC", 2: "BIG", 3: "SML", 4: "ZER"}, start="2024-01-02", end="2024-01-10", minute_sessions=2,
          transform=transform)
N = {"d": 0, "m": 0}


def initialize(context):
    context.assets = [symbol(s) for s in ("DEC", "BIG", "SML", "ZER")]


def handle_data(context, data):
    N["d"] += 1
    if N["d"] > 3:
        return
    for a in context.assets:
        vals = [data.current(a, f) for f in ("open", "high", "low", "close", "price", "volume")]
        print("daily", N["d"], a.symbol, [repr(float(v)) for v in vals])
        _zh.show("   hist", lambda: [repr(float(x)) for x in data.history(a, "close", 1, "1d")])


def handle_minute(context, data):
    N["m"] += 1
    if N["m"] > 10 and N["m"] not in (390, 391, 392):
        return
    for a in context.assets:
        vals = [data.current(a, f) for f in ("open", "high", "low", "close", "price", "volume")]
        print("minute", N["m"], _zh.CAL is not None and str(data.current_dt)[5:16], a.symbol,
              [repr(float(v)) for v in vals], data.current(a, "last_traded"))


_zh.guarded(lambda: _zh.run(initialize, handle_data))
_zh.guarded(lambda: _zh.run(initialize, handle_minute, freq="minute"))
