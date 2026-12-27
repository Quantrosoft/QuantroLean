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
"""[OWN-MACHINE] The computer a program sees holds the program alone.

Many programs look after their computer: they end every process whose command line holds "main.py", "bot" or "terminal64" before they start, ask
a process number from a file whether an older copy still runs, raise their own priority, press keys. psutil and pywin32 do that without any
event the sandbox's audit hook could see, so what they reached was this computer. Now a program finds its own process and, where its worker
says so, the programs its author had beside it (the MetaTrader terminal):

* psutil.process_iter, pids, pid_exists and Process know those and no other; children, parents and connections are none;
* ending the own process ends the program (SystemExit); the terminal ends for the program only, and is there again once it connects;
* its priority and its processors stay what the runner gave it;
* os.kill does the same: signal 0 asks, any other goes to the program's own handler or ends it; no other process exists;
* [LEAVES] os._exit, os.abort and signal.raise_signal took the worker with them, and no result was written: they end the program (SystemExit;
  from a thread beside the main one the worker's own end, ENDS[0], where it has one);
* the libraries that reach other windows, the keyboard, the mouse or COM (HANDS) are not given to it, installed or not: see runner_common.py.

    install(active)      replaces the functions once per process; while active() is False they are the real ones
    beside(name, exe)    one more program on the computer
    leave(code)          the worker's own way out
"""
from __future__ import annotations

import errno
import os
import signal
import sys
import threading
import time

HANDS = frozenset({
    "pyautogui", "pywinauto", "pynput", "keyboard", "mouse", "pygetwindow", "pyscreeze", "pymsgbox", "pytweening", "mouseinfo", "uiautomation", "autoit", "ahk", "pyperclip", "win32api",
    "win32gui", "win32process", "win32com", "win32event", "win32file", "win32pipe", "win32service", "win32serviceutil", "win32security", "win32job", "win32console", "win32clipboard",
    "win32print", "win32ui", "win32pdh", "win32pdhutil", "win32evtlog", "win32net", "win32ts", "win32profile", "win32cred", "_win32sysloader", "servicemanager", "pythoncom", "pythonwin", "comtypes", "wmi"})
OTHERS: list = []
ENDS: list = [None]
_state = {"active": lambda: False}
_real: dict = {}


def is_hand(name: str) -> bool:
    return name.split(".")[0] in HANDS


def _ends(*args, **kwargs):
    raise SystemExit("the program ended itself")


class Beside:
    """a program beside the program: it answers like a psutil.Process and nothing of it is real"""

    def __init__(self, name: str, exe: str, pid: int):
        self.pid, self._name, self._exe, self.gone, self.info = pid, name, exe, False, {}

    def __eq__(self, other):
        return getattr(other, "pid", None) == self.pid

    def __hash__(self):
        return hash(self.pid)

    def __repr__(self):
        return f"psutil.Process(pid={self.pid}, name={self._name!r})"

    def name(self):
        return self._name

    def exe(self):
        return self._exe

    def cmdline(self):
        return [self._exe]

    def cwd(self):
        return os.path.dirname(self._exe)

    def username(self):
        return "user"

    def status(self):
        return "running"

    def ppid(self):
        return 0

    def create_time(self):
        return time.time() - 3600.0

    def is_running(self):
        return not self.gone

    def parent(self):
        return None

    def _none(self, *args, **kwargs):
        return []
    parents = children = connections = net_connections = open_files = threads = memory_maps = _none

    def end(self, *args, **kwargs):
        self.gone = True
    kill = terminate = send_signal = end

    def _nothing(self, *args, **kwargs):
        return None
    wait = suspend = resume = _nothing

    def oneshot(self):
        import contextlib
        return contextlib.nullcontext()

    def __getattr__(self, name):
        """numbers of a process (memory, processor time, handles): those of the program itself"""
        if name.startswith("_") or not _real:
            raise AttributeError(name)
        return getattr(_real["own"](), name)

    def as_dict(self, attrs=None, ad_value=None):
        return {name: getattr(self, name)() if name != "pid" else self.pid for name in _names(attrs)}


def _names(attrs) -> list:
    known = _real["psutil"].Process._ql_names
    wrong = set(attrs or ()) - known
    if wrong:
        raise ValueError(f"invalid attr name{'s' if len(wrong) > 1 else ''} {', '.join(sorted(repr(w) for w in wrong))}")
    return list(attrs or sorted(known))


def beside(name: str, exe: str) -> Beside:
    OTHERS.append(Beside(name, exe, 4000 + 4 * len(OTHERS)))
    return OTHERS[-1]


def _there(pid):
    return next((o for o in OTHERS if o.pid == pid and not o.gone), None)


def _kill(pid, sig):
    if not _state["active"]():
        return _real["kill"](pid, sig)
    own, other = pid in (os.getpid(), 0, -1), _there(pid)
    if not own and other is None:
        raise ProcessLookupError(errno.ESRCH, "No such process")
    if sig == 0:
        return None
    if other is not None:
        return other.end()
    handler = signal.getsignal(sig) if sig in {s.value for s in signal.Signals} else None
    if callable(handler) and handler is not signal.default_int_handler:
        return handler(sig, None)
    if sig == signal.SIGINT:
        raise KeyboardInterrupt
    raise SystemExit(f"the program ended itself (signal {int(sig)})")


def _leave(code=0, *more):
    if not _state["active"]():
        return _real["exit"](code)
    if ENDS[0] and threading.current_thread() is not threading.main_thread():
        ENDS[0]()
    raise SystemExit(code)


def leave(code: int = 0):
    """the worker itself goes, whatever threads the program left"""
    _real.get("exit", os._exit)(code)


def _raise_signal(sig):
    return _kill(os.getpid(), sig) if _state["active"]() else _real["raise"](sig)


def install(active) -> None:
    """[OWN-MACHINE] on while active() holds"""
    _state["active"] = active
    if _real:
        return
    _real.update(kill=os.kill, exit=os._exit)
    _real["raise"] = signal.raise_signal
    os.kill, os._exit, os.abort, signal.raise_signal = _kill, _leave, lambda: _leave(3), _raise_signal
    try:
        import psutil
    except ImportError:         # not installed here: a program that wants it gets a placeholder
        return
    plain, on = psutil.Process, lambda: _state["active"]()

    class Process(plain):
        _ql_names = frozenset(n for n in dir(plain) if n[0] != "_" and n not in (
            "as_dict", "children", "cpu_affinity_set", "is_running", "kill", "oneshot", "parent", "parents", "resume", "send_signal", "suspend", "terminate", "wait"))

        def __new__(cls, pid=None):
            return (_there(pid) if on() and pid is not None else None) or super().__new__(cls)

        def __init__(self, pid=None):
            if on() and pid is not None and pid != os.getpid():
                raise psutil.NoSuchProcess(pid)
            super().__init__(pid)

        def cmdline(self):
            return [sys.executable, *map(str, sys.argv)] if on() else super().cmdline()

        def children(self, recursive=False):
            return [] if on() else super().children(recursive)

        def parent(self):
            return None if on() else super().parent()

        def parents(self):
            return [] if on() else super().parents()

        def net_connections(self, kind="inet"):
            return [] if on() else super().net_connections(kind)

        def connections(self, kind="inet"):
            return self.net_connections(kind)

        def send_signal(self, sig):
            return _kill(self.pid, sig) if on() else super().send_signal(sig)

        def suspend(self):
            return None if on() else super().suspend()

        def resume(self):
            return None if on() else super().resume()

        def kill(self):
            return _ends() if on() else super().kill()

        def terminate(self):
            return _kill(self.pid, signal.SIGTERM) if on() else super().terminate()
    for name in ("nice", "ionice", "cpu_affinity"):     # asked: the real value; set: it stays

        def held(self, *args, _name=name, **kwargs):
            return None if on() and any(a is not None for a in (*args, *kwargs.values())) else getattr(plain, _name)(self, *args, **kwargs)
        if hasattr(plain, name):
            setattr(Process, name, held)
    Process.__name__ = Process.__qualname__ = "Process"
    Process.__module__ = "psutil"
    _real.update(psutil=psutil, own=lambda: Process(), iter=psutil.process_iter, pids=psutil.pids, there=psutil.pid_exists, connections=psutil.net_connections)

    def process_iter(attrs=None, ad_value=None):
        if not on():
            yield from _real["iter"](attrs, ad_value)
            return
        for p in [Process(), *(o for o in OTHERS if not o.gone)]:
            if attrs is not None:
                p.info = p.as_dict(attrs, ad_value)
            yield p
    process_iter.cache_clear = lambda: None
    psutil.Process, psutil.process_iter = Process, process_iter
    psutil.pids = lambda: [os.getpid(), *(o.pid for o in OTHERS if not o.gone)] if on() else _real["pids"]()
    psutil.pid_exists = lambda pid: pid == os.getpid() or _there(pid) is not None if on() else _real["there"](pid)
    psutil.net_connections = lambda kind="inet": [] if on() else _real["connections"](kind)
    for name in ("win_service_iter", "win_service_get"):
        if hasattr(psutil, name):
            real = getattr(psutil, name)

            def services(*args, _real_one=real, _iter=name.endswith("iter")):
                if not on():
                    return _real_one(*args)
                if _iter:
                    return iter(())
                raise psutil.NoSuchProcess(None, args[0] if args else None)
            setattr(psutil, name, services)
