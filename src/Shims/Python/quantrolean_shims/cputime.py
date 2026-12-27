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
"""[CPU-LIMIT] A worker's own time limit counts the processor time its program has used, not the time on the wall.

A corpus runs many programs at once at the lowest priority, and a load limiter may hold some of them for minutes. By the
clock on the wall such a run was cut wherever it happened to be: of 1472 results of one platform 652 ended at the limit of
150 s, a quarter of them within the first four of 23 months, another set in every run.

spent()  seconds of processor time this process has used (read before a simulated clock takes the place of `time`)
run()    subprocess.run for a program that gets so many seconds of processor time; one that uses none at all for QUIET
         checks, one a second, is ended as well - checks at which it is held do not count
Without psutil run() cannot see the processor time of its child and allows four times as much on the wall."""
from __future__ import annotations

import subprocess
import time

CPU, WALL = time.process_time, time.monotonic
QUIET = 120


def spent() -> float:
    return CPU()


def _meter(pid: int):
    """(asked since: seconds) -> (seconds used or None, is it held); the second answer costs a list of all processes, so it is only looked for in one that did nothing"""
    try:
        import psutil
        child = psutil.Process(pid)
    except Exception:       # noqa: BLE001 - not installed, or the child has ended already
        return lambda last: (None, False)

    def ask(last):
        try:
            t = child.cpu_times()
            used = t.user + t.system
            return used, used <= last and child.status() == psutil.STATUS_STOPPED
        except psutil.Error:
            return None, False
    return ask


def run(command, limit: float, capture=False, **more):
    """raises subprocess.TimeoutExpired once the child has had `limit` seconds of processor time or does nothing any more"""
    if capture:
        more |= {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, "encoding": "utf-8", "errors": "replace"}
    with subprocess.Popen(command, **more) as p:
        ask, start, last, quiet = _meter(p.pid), WALL(), 0.0, 0
        while True:
            try:
                out, err = p.communicate(timeout=1.0)
                return subprocess.CompletedProcess(command, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                used, held = ask(last)
                if used is None:
                    used = (WALL() - start) / 4
                quiet = quiet + 1 if used <= last and not held else 0
                last = max(last, used)
                if used > limit or quiet >= QUIET:
                    p.kill()
                    out, err = p.communicate()
                    raise subprocess.TimeoutExpired(command, limit, out, err) from None
            except BaseException:
                p.kill()
                raise
