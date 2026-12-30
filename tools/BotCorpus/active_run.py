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
"""subprocess.run with a timeout that counts only the time the process computes [ACTIVE-TIMEOUT].

A corpus run often shares its machine: a load limiter or a debugger may suspend its processes for minutes, and the
machine may sleep. A wall-clock timeout then kills a bot that was merely held and records it as "timeout". Here the
timeout counts the processor time the child's tree used, at most the time on the wall: a run at the lowest priority on a
full machine gets a small share of a core, and by the wall clock it was killed with its result unwritten [CPU-LIMIT].
A tree that uses none for `timeout` seconds (IDLE at most) without being suspended (psutil: "stopped") is killed too; a
gap between two checks longer than two intervals counts as two intervals (this process itself was held).
A program that waits for a server which does not answer wakes up again and again and so uses a little: one below a hundredth
of a core for WAITING seconds on end is killed as well - 11 seconds in two hours kept a whole list waiting for the last of
its programs [WAITING].
On timeout the child and every process it started are killed, so no engine outlives its worker.
Without psutil the timeout counts the time on the wall without such gaps and cannot see a suspended child.

[MEMORY-LIMIT] With memory_gb a child whose tree has reserved more than that is killed as well, also while it is held:
one program that asked for 196 GB and was then suspended kept that memory from every other program of the machine.

[WRITE-LIMIT] With write_gb a child whose tree has written more than that to files is killed as well: a program that saves its whole table
at every bar mostly waits for the disk, uses hardly any processor time and wrote for twelve hours before the timeout came near."""
from __future__ import annotations

import subprocess
import time

try:
    import psutil
except ImportError:  # the timeout then cannot see suspended children
    psutil = None

POLL = 5.0
IDLE = 600.0
WAITING, LITTLE = 1800.0, 0.01


def _tree(pid: int) -> list:
    if psutil is None:
        return []
    try:
        root = psutil.Process(pid)
        return [root, *root.children(recursive=True)]
    except psutil.Error:
        return []


class OverMemory(subprocess.TimeoutExpired):
    """the child was killed because its process tree reserved more memory than allowed"""


class OverWritten(subprocess.TimeoutExpired):
    """the child was killed because its process tree wrote more than allowed"""


def _written_gb(pid: int, seen: dict) -> float:
    """what the processes of the tree have written, those that have ended by now too; seen: what each had written by the last call"""
    for p in _tree(pid):
        try:
            seen[(p.pid, p.create_time())] = p.io_counters().write_bytes
        except (psutil.Error, AttributeError):       # macOS has no such counter
            pass
    return sum(seen.values()) / 2**30


def _reserved_gb(pid: int) -> float:
    """the memory the processes of the tree have reserved (Windows: private bytes, used or not; else resident)"""
    total = 0
    for p in _tree(pid):
        try:
            m = p.memory_info()
            total += getattr(m, "private", m.rss)
        except psutil.Error:
            pass
    return total / 2**30


def _used(pid: int, seen: dict):
    """processor seconds of the tree since the last call (None: not known); seen: what each process had used by then"""
    tree = _tree(pid)
    if not tree:
        return None
    new = 0.0
    for p in tree:
        try:
            key, t = (p.pid, p.create_time()), p.cpu_times()
        except psutil.Error:
            continue
        new += max(t.user + t.system - seen.get(key, 0.0), 0.0)
        seen[key] = t.user + t.system
    return new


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


def run(cmd, timeout: float, input=None, capture_output: bool = False, poll: float = POLL, memory_gb: float = 0,
        write_gb: float = 0, **popen_kw):
    """as subprocess.run(cmd, timeout=timeout, capture_output=..., **popen_kw), the timeout in seconds of processor time;
    raises subprocess.TimeoutExpired after killing the process tree, OverMemory (a TimeoutExpired) when the tree has
    reserved more than memory_gb, OverWritten (one too) when it has written more than write_gb (0: no limit)"""
    if capture_output:
        popen_kw["stdout"] = subprocess.PIPE
        popen_kw["stderr"] = subprocess.PIPE
    if input is not None:
        popen_kw["stdin"] = subprocess.PIPE
    with subprocess.Popen(cmd, **popen_kw) as proc:
        active, idle, little, last, seen, files = 0.0, 0.0, 0.0, time.monotonic(), {}, {}
        while True:
            try:
                out, err = proc.communicate(input, timeout=poll)
                return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
            except subprocess.TimeoutExpired:
                input = None  # communicate sends the input once
                now = time.monotonic()
                gap, last = min(now - last, 2 * poll), now
                used = _used(proc.pid, seen)
                active += gap if used is None else min(gap, used)
                if used is None or used >= LITTLE * gap:
                    idle = little = 0.0
                elif not _held(proc.pid):
                    idle, little = 0.0 if used else idle + gap, little + gap
                over = memory_gb and _reserved_gb(proc.pid) > memory_gb
                much = write_gb and _written_gb(proc.pid, files) > write_gb
                if over or much or active > timeout or idle > min(timeout, IDLE) or little > min(timeout, WAITING):
                    _kill_tree(proc)
                    out, err = proc.communicate()
                    raise (OverMemory if over else OverWritten if much else subprocess.TimeoutExpired)(cmd, timeout, output=out, stderr=err)
