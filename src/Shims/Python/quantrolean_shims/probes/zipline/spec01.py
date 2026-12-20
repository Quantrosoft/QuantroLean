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
"""zipline probe 01: the XNYS calendar - bounds, holidays, early closes, the methods algorithms call."""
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


cal = get_calendar("XNYS")
show("name", lambda: cal.name)
show("tz", lambda: str(cal.tz))
show("first_session", lambda: cal.first_session)
show("last_session", lambda: cal.last_session)
show("same object", lambda: get_calendar("XNYS") is cal)
show("NYSE alias", lambda: get_calendar("NYSE").name)
show("unknown", lambda: get_calendar("NOPE"))
sessions = cal.sessions_in_range(pd.Timestamp("1990-01-02"), pd.Timestamp("2027-12-17"))
show("sessions 1990-2027-12-17", lambda: len(sessions))
show("sessions dtype tz", lambda: (str(sessions.dtype), sessions.tz, sessions.freq))
weekdays = pd.bdate_range("1990-01-02", "2027-12-17")
holidays = [d for d in weekdays if d not in sessions]
for y in range(1990, 2028):
    print(y, "closed", [d.strftime("%m-%d") for d in holidays if d.year == y])
for s in sessions:
    o, c = cal.session_open(s), cal.session_close(s)
    ol, cl = o.tz_convert("America/New_York"), c.tz_convert("America/New_York")
    if (ol.hour, ol.minute) != (9, 30) or (cl.hour, cl.minute) != (16, 0):
        print("special", s.date(), ol.strftime("%H:%M"), cl.strftime("%H:%M"))
s = pd.Timestamp("2025-07-03")
show("session_open", lambda: cal.session_open(s))
show("session_close", lambda: cal.session_close(s))
show("is_session sat", lambda: cal.is_session(pd.Timestamp("2025-07-05")))
show("is_session", lambda: cal.is_session(s))
show("next_session", lambda: cal.next_session(s))
show("previous_session", lambda: cal.previous_session(s))
show("session_minutes", lambda: (len(cal.session_minutes(s)), cal.session_minutes(s)[0], cal.session_minutes(s)[-1]))
show("minute_to_session", lambda: cal.minute_to_session(pd.Timestamp("2025-07-03 15:00", tz="UTC")))
show("minute_to_session after", lambda: cal.minute_to_session(pd.Timestamp("2025-07-03 21:00", tz="UTC")))
show("is_open_on_minute", lambda: cal.is_open_on_minute(pd.Timestamp("2025-07-03 15:00", tz="UTC")))
show("sessions_distance", lambda: cal.sessions_distance(pd.Timestamp("2025-07-01"), pd.Timestamp("2025-07-10")))
show("sessions_window", lambda: list(cal.sessions_window(s, 3)))
show("sessions_window neg", lambda: list(cal.sessions_window(s, -3)))
show("opens type", lambda: (type(cal.opens).__name__, str(cal.opens.dtype), cal.opens.index.dtype))
show("closes 2025-07-03", lambda: cal.closes[s])
show("early_closes 2025", lambda: [str(d.date()) for d in cal.early_closes if d.year == 2025])
show("date_to_session", lambda: cal.date_to_session(pd.Timestamp("2025-07-05"), direction="next"))
show("minutes_in_range", lambda: len(cal.minutes_in_range(pd.Timestamp("2025-07-02 13:30", tz="UTC"),
                                                         pd.Timestamp("2025-07-03 17:00", tz="UTC"))))
show("session_open tz-aware arg", lambda: cal.session_open(pd.Timestamp("2025-07-03", tz="UTC")))
show("not a session", lambda: cal.session_open(pd.Timestamp("2025-07-04")))
show("trading_calendars alias", lambda: __import__("zipline.utils.calendar_utils", fromlist=["x"]).get_calendar(
    "us_futures").name)
