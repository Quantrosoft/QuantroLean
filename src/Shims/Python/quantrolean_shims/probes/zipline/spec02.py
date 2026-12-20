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
"""zipline probe 02: the other calendars the corpus asks for (us_futures, CMES / CME, XNSE, XLON, XTKS, 24/7)."""
import os
import sys

sys.path.insert(0, sys.argv[1])
if os.environ.get("QL_ZIP_SITE"):
    sys.path.insert(1, os.environ["QL_ZIP_SITE"])   # [ZIP-SITE]
import pandas as pd  # noqa: E402
from zipline.utils.calendar_utils import get_calendar  # noqa: E402


def show(label, fn):
    try:
        v = fn()
    except Exception as e:  # noqa: BLE001
        v = f"! {type(e).__name__} {str(e)[:160]}"
    print(label, "->", repr(v) if not isinstance(v, str) else v)


for name in ("us_futures", "CMES", "CME", "XNSE", "XLON", "XTKS", "24/7", "24/5", "always_open", "XFRA", "XETR"):
    try:
        cal = get_calendar(name)
    except Exception as e:  # noqa: BLE001
        print(name, "! ", type(e).__name__, str(e)[:120])
        continue
    print("==", name, cal.name, str(cal.tz), cal.first_session, cal.last_session, type(cal).__name__)
    a = max(cal.first_session, pd.Timestamp("2024-01-02"))
    b = min(cal.last_session, pd.Timestamp("2026-12-31"))
    ss = cal.sessions_in_range(a, b)
    print("  sessions", len(ss), ss[0], ss[-1])
    days = pd.date_range(a, b, freq="D")
    missing_wd = [d.strftime("%Y-%m-%d") for d in days if d.weekday() < 5 and d not in ss]
    weekend = [d.strftime("%Y-%m-%d") for d in ss if d.weekday() >= 5]
    print("  closed weekdays", missing_wd)
    print("  weekend sessions", len(weekend), weekend[:6])
    hours = {}
    for s in ss:
        o, c = cal.session_open(s), cal.session_close(s)
        key = (o.tz_convert(cal.tz).strftime("%H:%M"), c.tz_convert(cal.tz).strftime("%H:%M"), (c - o).days)
        hours.setdefault(key, []).append(s.strftime("%Y-%m-%d"))
    for k, v in sorted(hours.items(), key=lambda kv: -len(kv[1])):
        print("  hours", k, len(v), v[:8])
    s = ss[len(ss) // 2]
    show("  session_open", lambda: cal.session_open(s))
    show("  session_close", lambda: cal.session_close(s))
    show("  minutes", lambda: (len(cal.session_minutes(s)), cal.session_minutes(s)[0], cal.session_minutes(s)[-1]))
    show("  break", lambda: (cal.session_break_start(s), cal.session_break_end(s)))
