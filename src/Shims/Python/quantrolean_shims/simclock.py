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
"""A clock of its own for programs that trade live: they wait with time.sleep, ask datetime.now and never end.

Clock holds the simulated moment (epoch seconds, UTC). A program that waits moves it: Clock.sleep(s) goes s seconds on and
then to the next moment `forward` knows a new price for (a market that is shut, a wait shorter than the bars are long), calls
`advance(moment)` - the terminal fills what the prices reached - and returns at once. At `end` the program is stopped the way
its author stops it, with KeyboardInterrupt; one that catches it and goes on waiting gets SystemExit, and at last `finish`
is called from inside the wait. A program that waits by asking again and again (what time is it, what is the price) without
a sleep moves the clock too: after ASKS answers at one moment, or SAME answers to one question, it goes to the next.

install(clock) puts the clock behind time.time / time_ns / sleep / monotonic / perf_counter / localtime / gmtime / strftime /
ctime, datetime.datetime.now / utcnow / today and datetime.date.today, asyncio's loops, threading and queue waits.

The clock counts in the terminal's time: a MetaTrader server stamps its bars and ticks with the hour on its own wall as if
that were UTC, and programs compare those stamps with time.time() and datetime.now(). Here all of them agree. Only a
program that names a zone of the world (New York, London) gets that zone's true hour: `ahead(moment)` says how many
seconds the terminal's clock is ahead of UTC.

Threads: only one of them runs between two moments. A thread that waits hands over; when all of them wait, the clock goes to
the earliest of their moments. concurrent.futures.ThreadPoolExecutor runs its work at once, in the thread that hands it in."""
from __future__ import annotations

import asyncio
import calendar
import concurrent.futures
import concurrent.futures.thread
import datetime as dt
import heapq
import queue
import selectors
import sys
import threading
import time

ASKS, SAME = 500, 60
REAL_TIME, REAL_SLEEP, REAL_PERF = time.time, time.sleep, time.perf_counter
REAL_DATETIME, REAL_DATE = dt.datetime, dt.date
UTC = dt.timezone.utc


class Clock:
    def __init__(self, start: float, end: float, forward, advance, finish, ahead=lambda t: 0, east=0):
        self.east = east            # seconds the wall clock of the program's machine is ahead of time.time()
        self.start, self.now, self.end = float(start), float(start), float(end)
        self.forward, self.advance, self.finish, self.ahead = forward, advance, finish, ahead
        self.lock = threading.Condition(threading.RLock())
        self.waiting: list = []     # (moment, number, thread id)
        self.running = 1            # threads that do not wait
        self.count = 0
        self.stops = 0
        self.steps = 0
        self.asks = 0
        self.asked: dict = {}
        self.grain = 0              # [COARSE] no step is shorter than this, a few seconds into every such span
        self.moved_at = REAL_PERF()
        self.writer = None          # the thread that writes the result: for it the clock stands and nothing is waited for

    def sleep(self, seconds=0.0) -> None:
        if self.writer == threading.get_ident():
            return
        seconds = max(float(seconds or 0.0), 0.0)
        with self.lock:
            if self.now >= self.end:
                self._stop()
            wake = self.now + max(seconds, 0.001)
            if self.running <= 1 and not self.waiting:
                self._move(wake)
                return
            self.count += 1
            me = (wake, self.count, threading.get_ident())
            heapq.heappush(self.waiting, me)
            self.running -= 1
            self._hand_over()
            while me in self.waiting:
                if not self.lock.wait(300):
                    raise SystemExit("the simulated clock stands still")
            if self.now >= self.end:
                self._stop()

    def ask(self, question=None) -> float:
        """the moment, for a program that wants to know it (or something that depends on it)"""
        self.asks += 1
        if question is not None:
            try:
                n = self.asked[question] = self.asked.get(question, 0) + 1
            except TypeError:       # a dictionary, an array
                n = 0
        if self.asks > ASKS or question is not None and n > SAME:
            self.sleep(0.001)
        return self.now

    def _hand_over(self) -> None:
        """the clock to the first of those who wait, once nobody runs"""
        if self.running <= 0 and self.waiting:
            wake, _, _ = self.waiting[0]
            if wake > self.now and self.now < self.end:
                self._move(wake)
            heapq.heappop(self.waiting)
            self.running += 1
            self.lock.notify_all()

    def _move(self, wake: float) -> None:
        if self.grain:
            wake = max(wake, (self.now // self.grain + 1) * self.grain + 5)
        t = min(max(self.forward(wake), wake), self.end)
        self.now = t
        self.steps += 1
        self.asks = 0
        self.asked.clear()
        self.moved_at = REAL_PERF()
        self.advance(t)

    def _stop(self) -> None:
        self.stops += 1
        if self.stops > 20:
            self.finish()
        if self.stops > 3 or threading.current_thread() is not threading.main_thread():
            raise SystemExit(0)
        raise KeyboardInterrupt

    def thread_starts(self) -> None:
        with self.lock:
            self.running += 1

    def thread_ends(self) -> None:
        with self.lock:
            self.running -= 1
            self._hand_over()


def _wait_until(clock: Clock, ready, timeout, step=1.0) -> bool:
    end = None if timeout is None else clock.now + max(float(timeout), 0.0)
    while not ready():
        if end is not None and clock.now >= end:
            return ready()
        clock.sleep(step if end is None else min(step, max(end - clock.now, 0.001)))
    return True


def install(clock: Clock) -> None:
    import pandas  # noqa: F401 - native code that takes the datetime type at its import must have found the real one

    class _Moments(type):
        def __instancecheck__(cls, obj):
            return isinstance(obj, REAL_DATETIME)

        def __subclasscheck__(cls, sub):
            return issubclass(sub, REAL_DATETIME)

    class datetime(REAL_DATETIME, metaclass=_Moments):       # noqa: N801 - the name programs know
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return cls.utcfromtimestamp(clock.ask() + clock.east)
            here = super().fromtimestamp(clock.now, tz)
            return here if not here.utcoffset() else super().fromtimestamp(clock.now - clock.ahead(clock.now), tz)

        @classmethod
        def utcnow(cls):
            return cls.utcfromtimestamp(clock.ask())

        @classmethod
        def today(cls):
            return cls.now()

        @classmethod
        def utcfromtimestamp(cls, stamp):
            return super().fromtimestamp(stamp, UTC).replace(tzinfo=None)

        @classmethod
        def fromtimestamp(cls, stamp, tz=None):
            return super().fromtimestamp(stamp + clock.east, UTC).replace(tzinfo=None) if tz is None else super().fromtimestamp(stamp, tz)

        def timestamp(self):
            return calendar.timegm(self.timetuple()) - clock.east + self.microsecond / 1e6 if self.tzinfo is None else super().timestamp()

        def astimezone(self, tz=None):
            here = self if self.tzinfo is not None else (self - dt.timedelta(seconds=clock.east)).replace(tzinfo=UTC)
            there = super(datetime, here).astimezone(tz or UTC)
            if not here.utcoffset() and there.utcoffset() and abs(here.timestamp() - clock.now) < 86400:    # the hour it is now, in a zone of the world
                there -= dt.timedelta(seconds=clock.ahead(clock.now))
            return there

    class _Days(type):
        def __instancecheck__(cls, obj):
            return isinstance(obj, REAL_DATE)

        def __subclasscheck__(cls, sub):
            return issubclass(sub, REAL_DATE)

    class date(REAL_DATE, metaclass=_Days):                   # noqa: N801
        @classmethod
        def today(cls):
            d = datetime.now()
            return cls(d.year, d.month, d.day)

    datetime.__qualname__, date.__qualname__ = "datetime", "date"
    datetime.__module__ = date.__module__ = "datetime"
    dt.datetime, dt.date = datetime, date

    gmtime, strftime, asctime = time.gmtime, time.strftime, time.asctime

    def here(s=None):
        return gmtime((clock.now if s is None else s) + clock.east)

    time.time = clock.ask
    time.time_ns = lambda: int(clock.now * 1e9)
    time.monotonic = time.perf_counter = lambda: clock.ask() - clock.start + 1000.0
    time.monotonic_ns = time.perf_counter_ns = lambda: int((clock.now - clock.start + 1000.0) * 1e9)
    time.sleep = clock.sleep
    time.localtime = here
    time.gmtime = lambda s=None: gmtime(clock.now if s is None else s)
    time.strftime = lambda form, t=None: strftime(form, here() if t is None else t)
    time.asctime = lambda t=None: asctime(here() if t is None else t)
    time.ctime = lambda s=None: asctime(here(s))

    start = threading.Thread.start

    def begin(self):
        if getattr(self, "_ql_mine", True):
            real = self.run

            def counted():
                try:
                    real()
                except (SystemExit, KeyboardInterrupt):
                    pass
                finally:
                    clock.thread_ends()

            self.run = counted
            self.daemon = True      # one that never ends does not hold the run
            clock.thread_starts()
        self._started.ql_real = True    # its start is a moment of the real world
        start(self)

    wait = threading.Event.wait

    def until_set(self, timeout=None):
        return wait(self, timeout) if getattr(self, "ql_real", False) else wait(self, 0) or _wait_until(clock, self.is_set, timeout)

    threading.Thread.start = begin
    threading.Thread.join = lambda self, timeout=None: (_wait_until(clock, lambda: not self.is_alive(), timeout), None)[1]
    threading.Event.wait = until_set
    get = queue.Queue.get

    def take(self, block=True, timeout=None):
        if block and not _wait_until(clock, lambda: not self.empty(), timeout):
            raise queue.Empty
        return get(self, False)

    queue.Queue.get = take
    queue.Queue.join = lambda self: (_wait_until(clock, lambda: not self.unfinished_tasks, None), None)[1]

    from quantrolean_shims.oneprocess import SerialExecutor
    concurrent.futures.ThreadPoolExecutor = concurrent.futures.thread.ThreadPoolExecutor = SerialExecutor

    class Selector(selectors.SelectSelector):
        def select(self, timeout=None):
            events = super().select(0)
            if not events and timeout != 0:
                clock.sleep(1.0 if timeout is None else timeout)
                events = super().select(0)
            return events

    class Loop(asyncio.SelectorEventLoop):
        def __init__(self, selector=None):
            super().__init__(selector or Selector())

        def run_in_executor(self, executor, func, *args):
            done = self.create_future()
            try:
                done.set_result(func(*args))
            except Exception as e:  # noqa: BLE001 - handed on to whoever awaits it
                done.set_exception(e)
            return done

    class Policy(asyncio.DefaultEventLoopPolicy):
        _loop_factory = Loop

    asyncio.set_event_loop_policy(Policy())
    asyncio.SelectorEventLoop = Loop
    asyncio.set_event_loop_policy = lambda policy: None
    asyncio.WindowsSelectorEventLoopPolicy = asyncio.WindowsProactorEventLoopPolicy = Policy
    for name, module in list(sys.modules.items()):      # modules loaded before that keep a name of their own
        if name.split(".")[0] in ("schedule", "logging"):
            for key, new in (("datetime", dt), ("time", time)):
                if hasattr(module, key) and not callable(getattr(module, key)):
                    setattr(module, key, new)
