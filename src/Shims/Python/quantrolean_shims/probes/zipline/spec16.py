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
"""zipline probe 16: prices whose x1000 is just below an integer (1.005, 1.015, 4.015 - rounding rule of the bar
writers), and history of every field over sessions / minutes with a missing close or open, in both modes."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import symbol  # noqa: E402

VALS = [1.005, 1.015, 4.015, 2.675, 0.285, 1.0045, 10.005, 1.255]


def transform(sid, daily, minute):
    d, m = daily.copy(), minute.copy()
    if sid == 1:
        for i, v in enumerate(VALS):
            d.iloc[i, :4] = v
            m.iloc[i, :4] = v
    else:
        d.iloc[2, d.columns.get_loc("close")] = float("nan")
        d.iloc[3, d.columns.get_loc("open")] = float("nan")
        d.iloc[4, d.columns.get_loc("close")] = 0.0
        d.iloc[4, d.columns.get_loc("volume")] = 0.0
        d.iloc[5, :4] = float("nan")
        m.iloc[2, m.columns.get_loc("close")] = float("nan")
        m.iloc[3, m.columns.get_loc("open")] = float("nan")
        m.iloc[4, m.columns.get_loc("volume")] = 0.0
        m.iloc[5, :4] = float("nan")
        m.iloc[6, :] = float("nan")
    return d, m


_zh.setup({1: "RND", 2: "GAP"}, start="2024-01-02", end="2024-01-12", minute_sessions=2, transform=transform)
N = {"d": 0, "m": 0}
FIELDS = ("open", "high", "low", "close", "price", "volume")


def initialize(context):
    context.r = symbol("RND")
    context.g = symbol("GAP")


def handle_data(context, data):
    N["d"] += 1
    if N["d"] <= len(VALS):
        print("rnd", N["d"], [repr(float(data.current(context.r, f))) for f in FIELDS])
    if N["d"] >= 7:
        for f in FIELDS:
            _zh.show(f"d{N['d']} hist {f}",
                     lambda: [repr(float(x)) for x in data.history(context.g, f, 7, "1d")])
        _zh.show(f"d{N['d']} cur", lambda: [repr(float(data.current(context.g, f))) for f in FIELDS])


def handle_minute(context, data):
    N["m"] += 1
    if N["m"] <= len(VALS):
        print("rndm", N["m"], [repr(float(data.current(context.r, f))) for f in FIELDS])
    if N["m"] in (8, 9, 392):
        for f in FIELDS:
            _zh.show(f"m{N['m']} hist1m {f}",
                     lambda: [repr(float(x)) for x in data.history(context.g, f, 9, "1m")])
            _zh.show(f"m{N['m']} hist1d {f}",
                     lambda: [repr(float(x)) for x in data.history(context.g, f, 3, "1d")])


_zh.guarded(lambda: _zh.run(initialize, handle_data))
_zh.guarded(lambda: _zh.run(initialize, handle_minute, freq="minute"))
