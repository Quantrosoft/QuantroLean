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
"""zipline probe 09: the order of events - before_trading_start, handle_data and scheduled functions with date and
time rules, daily and minute runs; what each sees (time, price, history end)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402

from zipline.api import date_rules, get_datetime, schedule_function, symbol, time_rules  # noqa: E402

_zh.setup({1: "AAA"}, start="2024-01-25", end="2024-03-06", minute_sessions=3)
STATE = {"hd": 0, "day": None}


def log(tag, context, data):
    h = data.history(context.a, "close", 1, "1d")
    print(tag, get_datetime(), "price", _zh.fmt(data.current(context.a, "price")), "hist_end", str(h.index[-1])[:10],
          _zh.fmt(h.iloc[-1]))


def make(tag):
    def f(context, data):
        log(tag, context, data)
    f.__name__ = tag
    return f


RULES = [("every_open", date_rules.every_day(), time_rules.market_open()),
         ("every_close", date_rules.every_day(), time_rules.market_close()),
         ("open30", date_rules.every_day(), time_rules.market_open(minutes=30)),
         ("close65", date_rules.every_day(), time_rules.market_close(hours=1, minutes=5)),
         ("week_start", date_rules.week_start(), time_rules.market_open()),
         ("week_start1", date_rules.week_start(days_offset=1), time_rules.market_open()),
         ("week_end", date_rules.week_end(), time_rules.market_close()),
         ("month_start", date_rules.month_start(), time_rules.market_open()),
         ("month_start2", date_rules.month_start(days_offset=2), time_rules.market_open(minutes=1)),
         ("month_end", date_rules.month_end(), time_rules.market_close()),
         ("default_rules", None, None)]


def initialize(context):
    context.a = symbol("AAA")
    for tag, dr, tr in RULES:
        if dr is None:
            schedule_function(make(tag))
        else:
            schedule_function(make(tag), dr, tr)
    _zh.show("rule repr", lambda: (repr(date_rules.every_day())[:40], type(time_rules.market_open()).__name__))


def handle_data(context, data):
    STATE["hd"] += 1
    day = get_datetime().date()
    if STATE["day"] != day or get_datetime().minute in (0, 59):
        log("handle_data", context, data)
    STATE["day"] = day


def bts(context, data):
    log("bts", context, data)


_zh.guarded(lambda: _zh.run(initialize, handle_data, bts))
print("daily handle_data calls", STATE["hd"])
STATE["hd"] = 0
_zh.guarded(lambda: _zh.run(initialize, handle_data, bts, freq="minute"))
print("minute handle_data calls", STATE["hd"])
