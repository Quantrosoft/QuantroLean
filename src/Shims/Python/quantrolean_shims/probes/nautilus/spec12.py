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
"""black-box probe, part 12: common enums, core.datetime, clock / timer API, logger, lifecycle states, signatures of
the order factory and of Strategy / Actor methods (argv[1] = site)"""
import enum
import inspect
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, sys.argv[1])
import pandas as pd  # noqa: E402

import nautilus_trader.common.enums as CE  # noqa: E402
import nautilus_trader.core.datetime as DT  # noqa: E402
from nautilus_trader.common.component import TestClock, LiveClock, Logger, TimeEvent  # noqa: E402
from nautilus_trader.common.factories import OrderFactory  # noqa: E402
from nautilus_trader.trading.strategy import Strategy  # noqa: E402
from nautilus_trader.common.actor import Actor  # noqa: E402
from nautilus_trader.core.uuid import UUID4  # noqa: E402
from nautilus_trader.core.message import Event, Command  # noqa: E402

for name in dir(CE):
    v = getattr(CE, name)
    if inspect.isclass(v) and issubclass(v, enum.Enum):
        print(name, ":", ", ".join(f"{m.name}={m.value}" for m in v))
T = 1_700_000_000_123_456_789
for expr in ["DT.unix_nanos_to_dt(T)", "DT.unix_nanos_to_iso8601(T)", "DT.unix_nanos_to_iso8601(T, nanos_precision=False)",
             "DT.format_iso8601(pd.Timestamp(T, tz='UTC'))", "DT.dt_to_unix_nanos(pd.Timestamp(T, tz='UTC'))",
             "DT.dt_to_unix_nanos(pd.Timestamp('2024-01-02'))", "DT.dt_to_unix_nanos('2024-01-02')",
             "DT.dt_to_unix_nanos(__import__('datetime').datetime(2024, 1, 2))", "DT.millis_to_nanos(1.5)",
             "DT.nanos_to_millis(T)", "DT.secs_to_nanos(1.5)", "DT.nanos_to_secs(T)", "DT.micros_to_nanos(3)",
             "DT.nanos_to_micros(T)", "DT.time_object_to_dt(pd.Timestamp('2024-01-02'))", "DT.time_object_to_dt(None)",
             "DT.time_object_to_dt('2024-01-02 10:00')", "DT.maybe_unix_nanos_to_dt(None)", "DT.maybe_dt_to_unix_nanos(None)",
             "[n for n in dir(DT) if not n.startswith('_')]", "UUID4()", "str(UUID4())[:3]", "UUID4('2d89666b-1a1e-4a75-b193-4eb3b454c757')",
             "[n for n in dir(TestClock()) if not n.startswith('_')]", "TestClock().timestamp_ns()", "TestClock().utc_now()",
             "TestClock().timestamp()", "TestClock().timestamp_ms()", "TestClock().timestamp_us()",
             "[n for n in dir(Logger('x')) if not n.startswith('_')]", "Logger('x').name",
             "[n for n in dir(TimeEvent) if not n.startswith('_')]",
             "TimeEvent('t', UUID4('2d89666b-1a1e-4a75-b193-4eb3b454c757'), 5, 6)",
             "[n for n in dir(Event) if not n.startswith('_')]", "[n for n in dir(Command) if not n.startswith('_')]",
             "Strategy().state", "Strategy().is_initialized", "Strategy().is_running",
             "[n for n in dir(OrderFactory) if not n.startswith('_')]"]:
    try:
        print(expr, "->", repr(eval(expr)))
    except Exception as e:  # noqa: BLE001
        print(expr, "-> !", type(e).__name__, e)
for meth in ("market", "limit", "stop_market", "stop_limit", "market_to_limit", "market_if_touched", "limit_if_touched",
             "trailing_stop_market", "trailing_stop_limit", "bracket", "create_list"):
    f = getattr(OrderFactory, meth)
    print("OrderFactory." + meth, (f.__doc__ or "").strip().splitlines()[:1], end=" ")
    try:
        print(inspect.signature(f))
    except Exception as e:  # noqa: BLE001
        print("sig?", e)
for cls in (Actor, Strategy):
    for meth in sorted(n for n in dir(cls) if not n.startswith("_")):
        f = getattr(cls, meth)
        if callable(f):
            try:
                sig = str(inspect.signature(f))
            except Exception:  # noqa: BLE001
                doc = (f.__doc__ or "").strip().splitlines()
                sig = "doc: " + (doc[0] if doc else "")
            print(f"{cls.__name__}.{meth}{sig}"[:400])
c = TestClock()
c.set_time(1000)
fired = []
c.set_timer("a", pd.Timedelta(nanoseconds=300), callback=lambda e: fired.append(("a", e.ts_event, e.ts_init)))
c.set_time_alert_ns("b", 1500, callback=lambda e: fired.append(("b", e.ts_event, e.ts_init)))
print("timer_names", c.timer_names, c.timer_count, c.next_time_ns("a"))
evs = c.advance_time(2000)
print("advance ->", [(type(h).__name__, getattr(h, "event", None)) for h in evs][:3])
for h in evs:
    h.handle()
print("fired", fired, "timer_count", c.timer_count)
