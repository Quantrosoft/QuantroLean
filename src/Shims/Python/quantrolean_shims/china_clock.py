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
"""[COMPUTER-CLOCK] The computer's clock for a strategy on china.py: datetime.now(), time.time(), time.localtime() ... give the moment of the board in
Shanghai, time.sleep() passes it inside the call; the next call of the platform sets it again. Times of the runner stay real."""
from __future__ import annotations

import calendar
import datetime as dt
import re

from quantrolean_shims import china, oneprocess, simclock  # noqa: F401 - oneprocess: loaded before the sandbox

ASKS = re.compile(r"\bnow\s*\(|\btoday\s*\(|\btime\s*\.\s*(?:time|localtime|strftime|sleep|ctime|monotonic)\b|\bfrom\s+time\s+import\b")
EAST = 28_800
CHECK = 500     # questions between two looks at the time limit


class BoardClock(simclock.Clock):
    def __init__(self, board):
        self.board, self.at, self.slept, self.questions = board, None, 0.0, 0
        super().__init__(0.0, float("inf"), lambda t: t, lambda t: None, lambda: None, east=EAST)
        self.start = self.now

    @property
    def now(self) -> float:
        b = self.board
        if self.at != (b.s, b.k):
            self.at, self.slept = (b.s, b.k), 0.0
        return calendar.timegm(b.now.timetuple()) - EAST + self.slept

    @now.setter
    def now(self, value) -> None:
        pass

    def sleep(self, seconds=0.0) -> None:
        self.slept += max(float(seconds or 0.0), 0.001)
        self.ask()
        simclock.REAL_SLEEP(0)

    def ask(self, question=None) -> float:
        self.questions += 1
        if self.questions % CHECK == 0 and self.board.stop_at():
            raise china.Halt()
        return self.now

    def thread_starts(self) -> None:
        pass

    thread_ends = thread_starts


def install(board, *texts) -> None:
    if any(ASKS.search(t) for t in texts):
        simclock.install(BoardClock(board))
        for own, real in ((dt.date, simclock.REAL_DATE), (dt.datetime, simclock.REAL_DATETIME)):      # [SAME-CLASS] type(day) == datetime.date
            type(own).__eq__ = lambda cls, other, own=own, real=real: other is own or other is real
            type(own).__hash__ = type.__hash__
