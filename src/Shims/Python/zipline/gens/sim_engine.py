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
"""zipline.gens.sim_engine: the simulation clock - session start, before_trading_start, bars, session end.

[ZIP-CLOCK] per session: SESSION_START at midnight UTC, BEFORE_TRADING_START_BAR at 08:45 New York time, then one
BAR per minute (minute runs, 14:31-21:00 UTC on a regular XNYS day) or one BAR at the close (daily runs), then
SESSION_END at the last bar (probe 09)."""
import pandas as pd

BAR = 0
SESSION_START = 1
SESSION_END = 2
MINUTE_END = 3
BEFORE_TRADING_START_BAR = 4


class MinuteSimulationClock:
    """yields (dt, event) for every session of the simulation"""

    def __init__(self, sessions, market_opens, market_closes, before_trading_start_minutes, minute_emission=False,
                 minutes_by_session=None):
        self.minute_emission = minute_emission
        self.sessions = sessions
        self.market_opens = market_opens
        self.market_closes = market_closes
        self.before_trading_start_minutes = before_trading_start_minutes
        if minutes_by_session is None:
            minutes_by_session = [pd.DatetimeIndex([c]) for c in market_closes]
        self.minutes_by_session = minutes_by_session

    def __iter__(self):
        minute_emission = self.minute_emission
        for idx, session in enumerate(self.sessions):
            midnight = pd.Timestamp(session)
            midnight = midnight.tz_localize("UTC") if midnight.tzinfo is None else midnight.tz_convert("UTC")
            yield midnight, SESSION_START
            bts_minute = self.before_trading_start_minutes[idx]
            minutes = self.minutes_by_session[idx]
            bts_done = False
            for minute in minutes:
                if not bts_done and minute >= bts_minute:
                    bts_done = True
                    yield bts_minute, BEFORE_TRADING_START_BAR
                yield minute, BAR
                if minute_emission:
                    yield minute, MINUTE_END
            if not bts_done:
                yield bts_minute, BEFORE_TRADING_START_BAR
            yield minutes[-1], SESSION_END
