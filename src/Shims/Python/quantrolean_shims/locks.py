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
"""[HELD-LOCK] A thread that waits for a lock, a condition or a semaphore waits on the clock.

A program often sleeps while it holds a lock (a pause between two questions to an exchange). A second thread that asks for the lock then waits in
the real world: the clock counts it as one that works, no moment passes, and the first thread never wakes. Here the second thread sleeps until
the next moment at which any other thread wakes, and looks again. Locks the standard library makes for itself stay as they are."""
import sys
import threading

from quantrolean_shims import simclock

REAL, AGAIN, CONDITION = threading.Lock, threading.RLock, threading.Condition
CLOCK: list = [None]
LOOKING: set = set()        # threads that wait here


def until(ready, timeout=None) -> bool:
    clock, me = CLOCK[0], threading.get_ident()
    end = None if timeout is None else clock.now + max(float(timeout), 0.0)
    LOOKING.add(me)
    try:
        while not ready():
            if end is not None and clock.now >= end or clock.writer == me:
                return False
            others = [wake for wake, _, who in list(clock.waiting) if who not in LOOKING]
            step = 0.001 if clock.running > 1 else max(min(others, default=clock.now + 3600) - clock.now, 0.001)        # one that works now may be done with it at once
            clock.sleep(step if end is None else min(step, max(end - clock.now, 0.001)))
        return True
    finally:
        LOOKING.discard(me)


def own() -> bool:
    """does the standard library ask"""
    return sys._getframe(2).f_globals.get("__name__", "").partition(".")[0] in sys.stdlib_module_names


class Lock:
    __slots__ = ("real", "release", "__weakref__")
    kind = staticmethod(REAL)

    def __new__(cls):
        if own():
            return cls.kind()
        self = object.__new__(cls)
        self.real = cls.kind()
        self.release = self.real.release
        return self

    def acquire(self, blocking=True, timeout=-1):
        return self.real.acquire(False) or bool(blocking) and until(lambda: self.real.acquire(False), None if timeout is None or timeout < 0 else timeout)

    def __enter__(self):
        return self.real.acquire(False) or self.acquire()

    def __exit__(self, *exc):
        self.release()

    def locked(self):
        if self.real.acquire(False):
            self.release()
            return False
        return True


class RLock(Lock):
    __slots__ = ()
    kind = staticmethod(AGAIN)

    def _is_owned(self):
        return self.real._is_owned()

    def _release_save(self):
        return self.real._release_save()

    def _acquire_restore(self, state):
        self.acquire()
        self.release()
        self.real._acquire_restore(state)


class Condition(CONDITION):
    def __new__(cls, *args, **options):
        return CONDITION(*args, **options) if own() else object.__new__(cls)

    def __init__(self, lock=None):
        super().__init__(RLock() if lock is None else lock)
        self._heard: list = []

    def wait(self, timeout=None):
        if not self._is_owned():
            raise RuntimeError("cannot wait on un-acquired lock")
        told: list = []
        self._heard.append(told)
        state = self._release_save()
        try:
            return until(lambda: told, timeout)
        finally:
            self._acquire_restore(state)
            self._heard = [x for x in self._heard if x is not told]

    def wait_for(self, predicate, timeout=None):
        end = None if timeout is None else CLOCK[0].now + timeout
        fine = predicate()
        while not fine and (end is None or CLOCK[0].now < end):
            self.wait(None if end is None else end - CLOCK[0].now)
            fine = predicate()
        return fine

    def notify(self, n=1):
        if not self._is_owned():
            raise RuntimeError("cannot notify on un-acquired lock")
        for told in self._heard[:n]:
            told.append(True)
        del self._heard[:n]

    def notify_all(self):
        self.notify(len(self._heard))

    notifyAll = notify_all


def install(clock: simclock.Clock) -> None:
    CLOCK[0] = clock
    take = threading.Semaphore.acquire

    def acquire(self, blocking=True, timeout=None):
        return take(self, False) or bool(blocking) and until(lambda: take(self, False), timeout)
    threading.Semaphore.acquire = threading.Semaphore.__enter__ = acquire
    threading.Lock, threading.RLock, threading.Condition = Lock, RLock, Condition
