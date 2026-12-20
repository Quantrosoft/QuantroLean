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
"""zipline probe 03: us_futures, CMES / CME, 24/7, 24/5 and the aliases over their whole range - bounds, closed
weekdays per year, every session whose hours differ from the most common ones."""
import os
import sys

sys.path.insert(0, sys.argv[1])
if os.environ.get("QL_ZIP_SITE"):
    sys.path.insert(1, os.environ["QL_ZIP_SITE"])   # [ZIP-SITE]
import pandas as pd  # noqa: E402
from zipline.utils.calendar_utils import get_calendar  # noqa: E402

for name in ("NYSE", "XNYS", "us_futures", "CMES", "CME", "24/7", "24/5"):
    cal = get_calendar(name)
    print("==", name, cal.name, cal.first_session, cal.last_session, "same as XNYS" if cal is get_calendar("XNYS")
          else "")
for name in ("us_futures", "CMES", "CME", "24/7", "24/5"):
    cal = get_calendar(name)
    ss = cal.sessions_in_range(cal.first_session, cal.sessions[cal.sessions <= pd.Timestamp("2027-12-17")][-1])
    print("==", name, len(ss))
    days = pd.date_range(ss[0], ss[-1], freq="D")
    sset = set(ss)
    for y in range(ss[0].year, ss[-1].year + 1):
        print(y, "closed", [d.strftime("%m-%d") for d in days if d.year == y and d.weekday() < 5 and d not in sset],
              "weekend", sum(1 for d in ss if d.year == y and d.weekday() >= 5))
    hours = {}
    for s in ss:
        o, c = cal.session_open(s), cal.session_close(s)
        key = (o.tz_convert(cal.tz).strftime("%H:%M"), (o.tz_convert(cal.tz).normalize() - s.tz_localize(cal.tz)).days,
               c.tz_convert(cal.tz).strftime("%H:%M"), (c.tz_convert(cal.tz).normalize() - s.tz_localize(cal.tz)).days)
        hours.setdefault(key, []).append(s.strftime("%Y-%m-%d"))
    common = max(hours, key=lambda k: len(hours[k]))
    print("common", common, len(hours[common]))
    for k, v in sorted(hours.items()):
        if k != common:
            print("hours", k, len(v), v)
