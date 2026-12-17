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
"""subprocess.run with a timeout that counts only the time the process runs [ACTIVE-TIMEOUT].

A corpus run often shares its machine: a load limiter or a debugger may suspend its processes for minutes, and the
machine may sleep. A wall-clock timeout then kills a bot that was merely held and records it as "timeout". Here the
timeout counts a check interval only while no process of the child's tree is suspended (psutil reports it
"stopped"), and a gap between two checks longer than two intervals counts as two intervals (this process itself was
held). On timeout the child and every process it started are killed, so no engine outlives its worker.
Without psutil the timeout still skips such gaps but cannot see a suspended child."""
from __future__ import annotations

import subprocess
import time

try:
    import psutil
except ImportError:  # the timeout then cannot see suspended children
    psutil = None

POLL = 5.0


def _tree(pid: int) -> list:
    if psutil is None:
        return []
    try:
        root = psutil.Process(pid)
        return [root, *root.children(recursive=True)]
    except psutil.Error:
        return []


def _held(pid: int) -> bool:
    """True when a process of the tree is suspended"""
    for p in _tree(pid):
        try:
            if p.status() == psutil.STATUS_STOPPED:
                return True
        except psutil.Error:
            pass
    return False


def _kill_tree(proc: subprocess.Popen) -> None:
    for p in reversed(_tree(proc.pid)):
        try:
            p.kill()
        except psutil.Error:
            pass
    proc.kill()


def run(cmd, timeout: float, input=None, capture_output: bool = False, poll: float = POLL, **popen_kw):
    """as subprocess.run(cmd, timeout=timeout, capture_output=..., **popen_kw), the timeout in running seconds;
    raises subprocess.TimeoutExpired after killing the process tree"""
    if capture_output:
        popen_kw["stdout"] = subprocess.PIPE
        popen_kw["stderr"] = subprocess.PIPE
    if input is not None:
        popen_kw["stdin"] = subprocess.PIPE
    with subprocess.Popen(cmd, **popen_kw) as proc:
        active, last = 0.0, time.monotonic()
        while True:
            try:
                out, err = proc.communicate(input, timeout=poll)
                return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                input = None  # communicate sends the input once
                now = time.monotonic()
                gap, last = min(now - last, 2 * poll), now
                if not _held(proc.pid):
                    active += gap
                if active > timeout:
                    _kill_tree(proc)
                    out, err = proc.communicate()
                    raise subprocess.TimeoutExpired(cmd, timeout, output=out, stderr=err)
