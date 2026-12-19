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
"""black-box probe, part 15: TestClock timers and alerts in detail (argv[1] = site)"""
import sys
import warnings
from datetime import timedelta

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
import pandas as pd  # noqa: E402
from nautilus_trader.common.component import TestClock  # noqa: E402


def attempt(label, fn):
    try:
        r = fn()
        print(label, "->", repr(r)[:500])
    except Exception as e:  # noqa: BLE001
        print(label, "-> !", type(e).__name__, str(e)[:300])


def run(label, setup, to):
    c = TestClock()
    c.set_time(1000)
    fired = []
    c.register_default_handler(lambda e: fired.append(("default", e.name, e.ts_event, e.ts_init)))
    try:
        setup(c, fired)
        hs = c.advance_time(to)
        for h in hs:
            h.handle()
        print(label, fired, "names", c.timer_names, "count", c.timer_count, "now", c.timestamp_ns())
    except Exception as e:  # noqa: BLE001
        print(label, "-> !", type(e).__name__, str(e)[:300], fired)


def cb(fired):
    return lambda e: fired.append((e.name, e.ts_event, e.ts_init))


run("basic", lambda c, f: (c.set_timer_ns("a", 300, 0, 0, cb(f)), c.set_time_alert_ns("b", 1500, cb(f))), 2000)
run("default handler", lambda c, f: c.set_timer_ns("a", 300, 0, 0), 2000)
run("past alert", lambda c, f: c.set_time_alert_ns("b", 500, cb(f)), 2000)
run("past alert no allow", lambda c, f: c.set_time_alert_ns("b", 500, cb(f), allow_past=False), 2000)
run("alert at now", lambda c, f: c.set_time_alert_ns("b", 1000, cb(f)), 2000)
run("stop time", lambda c, f: c.set_timer_ns("a", 300, 0, 1700, cb(f)), 2500)
run("stop time exact", lambda c, f: c.set_timer_ns("a", 300, 0, 1600, cb(f)), 2500)
run("start future", lambda c, f: c.set_timer_ns("a", 300, 1200, 0, cb(f)), 2000)
run("start past", lambda c, f: c.set_timer_ns("a", 300, 400, 0, cb(f)), 2000)
run("fire immediately", lambda c, f: c.set_timer_ns("a", 300, 0, 0, cb(f), fire_immediately=True), 2000)
run("same ts order alert first", lambda c, f: (c.set_time_alert_ns("z", 1600, cb(f)), c.set_timer_ns("a", 300, 0, 0, cb(f))), 2000)
run("same ts order timer first", lambda c, f: (c.set_timer_ns("a", 300, 0, 0, cb(f)), c.set_time_alert_ns("z", 1600, cb(f))), 2000)
run("two timers", lambda c, f: (c.set_timer_ns("b", 200, 0, 0, cb(f)), c.set_timer_ns("a", 300, 0, 0, cb(f))), 2000)
run("dup name", lambda c, f: (c.set_timer_ns("a", 300, 0, 0, cb(f)), c.set_timer_ns("a", 400, 0, 0, cb(f))), 2000)
run("dup alert name", lambda c, f: (c.set_time_alert_ns("a", 1500, cb(f)), c.set_time_alert_ns("a", 1700, cb(f))), 2000)
run("timedelta", lambda c, f: c.set_timer("a", timedelta(microseconds=0.3), callback=cb(f)), 2000)
run("zero interval", lambda c, f: c.set_timer_ns("a", 0, 0, 0, cb(f)), 2000)
run("alert a timer z", lambda c, f: (c.set_timer_ns("z", 300, 0, 0, cb(f)), c.set_time_alert_ns("a", 1600, cb(f))), 2000)
run("alert m timers z a", lambda c, f: (c.set_timer_ns("z", 300, 0, 0, cb(f)), c.set_time_alert_ns("m", 1600, cb(f)),
                                        c.set_timer_ns("a", 600, 0, 0, cb(f))), 2000)
run("advance equal", lambda c, f: c.set_time_alert_ns("b", 2000, cb(f)), 2000)


def adv_back():
    c = TestClock()
    c.set_time(1000)
    return c.advance_time(500)


attempt("advance backwards", adv_back)


def nxt():
    c = TestClock()
    c.set_time(1000)
    c.set_timer_ns("a", 300, 0, 0, lambda e: None)
    return c.next_time_ns("a")


attempt("next_time_ns", nxt)


def stepwise():
    c = TestClock()
    c.set_time(1000)
    fired = []
    c.set_timer_ns("a", 300, 0, 0, lambda e: fired.append(e.ts_event))
    for t in (1100, 1300, 1301, 1900, 2000):
        for h in c.advance_time(t):
            h.handle()
    return fired


attempt("stepwise", stepwise)


def no_set_time():
    c = TestClock()
    c.set_time(1000)
    fired = []
    c.set_timer_ns("a", 300, 0, 0, lambda e: fired.append(e.ts_event))
    hs = c.advance_time(2000, set_time=False)
    return [h.event.ts_event for h in hs], c.timestamp_ns()


attempt("advance no set_time", no_set_time)


def cancel_inside():
    c = TestClock()
    c.set_time(1000)
    fired = []

    def f(e):
        fired.append(e.ts_event)
        c.cancel_timer("a")
    c.set_timer_ns("a", 300, 0, 0, f)
    hs = c.advance_time(2000)
    for h in hs:
        h.handle()
    return fired, c.timer_count


attempt("cancel inside callback", cancel_inside)


def set_timer_dt():
    c = TestClock()
    c.set_time(pd.Timestamp("2024-01-02 10:00", tz="UTC").value)
    fired = []
    c.set_timer("m", timedelta(minutes=1), start_time=pd.Timestamp("2024-01-02 10:00:30", tz="UTC"),
                stop_time=pd.Timestamp("2024-01-02 10:03:00", tz="UTC"), callback=lambda e: fired.append(e.ts_event))
    for h in c.advance_time(pd.Timestamp("2024-01-02 10:10", tz="UTC").value):
        h.handle()
    return fired


attempt("set_timer datetimes", set_timer_dt)


def alert_dt():
    c = TestClock()
    c.set_time(pd.Timestamp("2024-01-02 10:00", tz="UTC").value)
    fired = []
    c.set_time_alert("x", pd.Timestamp("2024-01-02 10:05", tz="UTC"), callback=lambda e: fired.append(e.ts_event))
    c.set_time_alert("y", pd.Timestamp("2024-01-02 10:05", tz="UTC").to_pydatetime(), callback=lambda e: fired.append(e.ts_event))
    for h in c.advance_time(pd.Timestamp("2024-01-02 10:10", tz="UTC").value):
        h.handle()
    return fired


attempt("set_time_alert datetimes", alert_dt)


def naive_alert():
    c = TestClock()
    c.set_time(pd.Timestamp("2024-01-02 10:00", tz="UTC").value)
    c.set_time_alert("x", pd.Timestamp("2024-01-02 10:05"), callback=lambda e: None)
    return c.next_time_ns("x")


attempt("naive alert", naive_alert)


def no_callback_no_default():
    c = TestClock()
    c.set_time(1000)
    c.set_timer_ns("a", 300, 0, 0, None)
    return "ok"


c = TestClock()
attempt("utc_now type", lambda: (type(c.utc_now()).__name__, c.local_now()))
attempt("timer_names type", lambda: type(c.timer_names).__name__)
attempt("set_time_alert_ns overrides?", lambda: None)
