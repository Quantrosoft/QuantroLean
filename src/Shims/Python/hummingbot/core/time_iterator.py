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
"""TimeIterator: something the clock starts, ticks and stops; it knows the current timestamp and its clock."""
from typing import Optional

from hummingbot.core.pubsub import PubSub

NaN = float("nan")


class TimeIterator(PubSub):
    def __init__(self):
        super().__init__()
        self._current_timestamp = NaN
        self._clock = None

    def c_start(self, clock, timestamp: float):
        self._clock = clock
        self._current_timestamp = float(timestamp)

    def c_stop(self, clock):
        self._current_timestamp = NaN
        self._clock = None

    def c_tick(self, timestamp: float):
        self._current_timestamp = float(timestamp)

    def tick(self, timestamp: float):
        self.c_tick(timestamp)

    @property
    def current_timestamp(self) -> float:
        return self._current_timestamp

    @property
    def clock(self) -> Optional[object]:
        return self._clock

    def start(self, clock):
        self.c_start(clock, clock.current_timestamp)

    def stop(self, clock):
        self.c_stop(clock)

    def _set_current_timestamp(self, timestamp: float):
        self._current_timestamp = timestamp
