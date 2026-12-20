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
"""zipline probe 15: date rules across year and month ends (which sessions count as the first / last of a week or
month), and the bundle registry (registered names, unknown and not-ingested bundles)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import date_rules, get_datetime, schedule_function, symbol, time_rules  # noqa: E402

RULES = [("ws", date_rules.week_start()), ("ws1", date_rules.week_start(days_offset=1)),
         ("we", date_rules.week_end()), ("we1", date_rules.week_end(days_offset=1)),
         ("ms", date_rules.month_start()), ("ms1", date_rules.month_start(days_offset=1)),
         ("me", date_rules.month_end()), ("me1", date_rules.month_end(days_offset=1))]
HITS = []


def make(tag):
    def f(context, data):
        HITS.append((tag, str(get_datetime().date())))
    return f


def initialize(context):
    context.a = symbol("AAA")
    for tag, rule in RULES:
        schedule_function(make(tag), rule, time_rules.market_open())


for start, end in (("2024-12-02", "2025-01-31"), ("2025-12-01", "2026-01-30"), ("2026-03-02", "2026-04-30")):
    HITS.clear()
    _zh.setup(start=start, end=end, minute_sessions=2)
    _zh.guarded(lambda: _zh.run(initialize, start=_zh.SESSIONS[5]))
    for tag, _ in RULES:
        print(start, tag, [d[5:] for t, d in HITS if t == tag])

from zipline.data import bundles  # noqa: E402

print("registered", sorted(bundles.bundles))
_zh.show("load nope", lambda: bundles.load("nope"))
_zh.show("ingest nope", lambda: bundles.ingest("nope", show_progress=False))
_zh.show("load quandl", lambda: type(bundles.load("quandl")).__name__)
_zh.show("load probe", lambda: type(bundles.load(_zh.BUNDLE)).__name__)
_zh.show("load probe fields", lambda: bundles.load(_zh.BUNDLE)._fields)
_zh.show("unknown type", lambda: [c.__name__ for c in type(_zh.guarded(lambda: None) or 0).__mro__][:1])
try:
    bundles.load("nope")
except Exception as e:  # noqa: BLE001
    print("load nope mro", [c.__name__ for c in type(e).__mro__])
