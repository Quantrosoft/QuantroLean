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
"""Clock: ticks its iterators (connectors, strategies) in the order they were added.

Backtest mode: backtest_til(t) starts every iterator at start_time the first time, then advances by tick_size until
the clock has reached t, ticking each iterator per step. An exception of an iterator is logged ("Unexpected error
running clock tick.", with the traceback) and the next iterator ticks; StopIteration ends the run. When
backtest_til returns, every iterator's clock reference is cleared (hummingbot does this in a finally block), so
`iterator.clock` is None between two calls.

Real-time mode (run / run_til) sleeps to the next multiple of tick_size of the event loop's wall time; it needs a
`with clock:` block."""
import asyncio
import logging
import time
from typing import List

from hummingbot.core.clock_mode import ClockMode

s_logger = None


class Clock:
    @classmethod
    def logger(cls):
        global s_logger
        if s_logger is None:
            s_logger = logging.getLogger(__name__)
        return s_logger

    def __init__(self, clock_mode: ClockMode, tick_size: float = 1.0, start_time: float = 0.0,
                 end_time: float = 0.0):
        self._clock_mode = clock_mode
        self._tick_size = float(tick_size)
        if clock_mode is ClockMode.BACKTEST:
            self._start_time = float(start_time)
        else:
            self._start_time = (time.time() // self._tick_size) * self._tick_size
        self._end_time = float(end_time)
        self._current_tick = self._start_time
        self._child_iterators = []
        self._current_context = None
        self._started = False

    @property
    def clock_mode(self) -> ClockMode:
        return self._clock_mode

    @property
    def start_time(self) -> float:
        return self._start_time

    @property
    def tick_size(self) -> float:
        return self._tick_size

    @property
    def child_iterators(self) -> List:
        return self._child_iterators

    @property
    def current_timestamp(self) -> float:
        return self._current_tick

    def __enter__(self) -> "Clock":
        if self._current_context is not None:
            raise EnvironmentError("Clock context is not re-entrant.")
        self._current_context = list(self._child_iterators)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._current_context is not None:
            for it in self._current_context:
                it.c_stop(self)
        self._current_context = None

    def add_iterator(self, iterator):
        if self._current_context is not None:
            self._current_context.append(iterator)
        if self._started:
            iterator.c_start(self, self._current_tick)
        self._child_iterators.append(iterator)

    def remove_iterator(self, iterator):
        if self._current_context is not None and iterator in self._current_context:
            iterator.c_stop(self)
            self._current_context.remove(iterator)
        self._child_iterators.remove(iterator)

    async def run(self):
        await self.run_til(float("nan"))

    async def run_til(self, timestamp: float):
        if self._current_context is None:
            raise EnvironmentError("run() and run_til() can only be used within the context of a `with...` statement.")
        now = time.time()
        self._current_tick = (now // self._tick_size) * self._tick_size
        if not self._started:
            for it in self._current_context:
                it.c_start(self, self._current_tick)
            self._started = True
        try:
            while True:
                now = time.time()
                if now >= timestamp:
                    return
                next_tick = ((now // self._tick_size) + 1) * self._tick_size
                await asyncio.sleep(next_tick - now)
                self._current_tick = next_tick
                for it in self._current_context:
                    try:
                        it.c_tick(self._current_tick)
                    except StopIteration:
                        self.logger().error("Stop iteration triggered in real time mode. This is not expected.")
                        return
                    except Exception:
                        self.logger().error("Unexpected error running clock tick.", exc_info=True)
        finally:
            for it in self._current_context:
                it._clock = None

    def backtest_til(self, timestamp: float):
        if not self._started:
            for it in self._child_iterators:
                it.c_start(self, self._start_time)
            self._started = True
        try:
            while not (self._current_tick >= timestamp):
                self._current_tick += self._tick_size
                for it in self._child_iterators:
                    try:
                        it.c_tick(self._current_tick)
                    except StopIteration:
                        raise
                    except Exception:
                        self.logger().error("Unexpected error running clock tick.", exc_info=True)
        except StopIteration:
            return
        finally:
            for it in self._child_iterators:
                it._clock = None

    def backtest(self):
        self.backtest_til(self._end_time)
