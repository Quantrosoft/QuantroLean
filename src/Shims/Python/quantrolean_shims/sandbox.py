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
"""A sandbox for untrusted strategy code: an audit hook that refuses network access, new processes, native library
loading and file changes outside the run folder. Installed after the engine has loaded its own modules; it cannot
be removed again in the same process (audit hooks are permanent), so every strategy runs in its own worker process.

Folders and files a strategy makes outside the run folder are made inside it instead (owndisk.py [OWN-DISK]).

[LOOP-SOCKETS] An asyncio event loop wakes itself through a pair of sockets; on Windows socket.socketpair() makes them
with a bind and a connect on the loopback address. Those two calls, made by that function, are allowed.

[NO-SHELL] os.system() runs nothing and returns 1, the exit code of a command that failed: scripts clear the screen with
it and do not look at the result.

[OWN-MACHINE] A program finds itself on its computer and no other process: what it asks psutil or os.kill to end is nothing of this
computer (machine.py).

A refused action raises SandboxViolation (a PermissionError) inside the strategy; the worker reports it."""
from __future__ import annotations

import os
import sys

from . import machine, owndisk

BLOCKED = {"socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto",
           "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile", "os.fork",
           "os.forkpty", "ctypes.dlopen", "ctypes.dlsym", "ctypes.cdata", "_winapi.CreateProcess", "pty.spawn",
           "webbrowser.open", "urllib.Request", "http.client.connect", "ftplib.connect", "smtplib.connect",
           "winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey", "msvcrt.open_osfhandle", "os.kill", "os.killpg",
           "_winapi.TerminateProcess"}
FILE_CHANGES = {"os.remove", "os.rmdir", "os.rename", "os.replace", "os.mkdir", "os.chmod", "os.truncate",
                "shutil.rmtree", "shutil.move", "os.link", "os.symlink", "os.utime"}
COPIES = {"shutil.copyfile", "_winapi.CopyFile2"}   # (source, target, ...): only the target changes


class SandboxViolation(PermissionError):
    pass


NATIVE_CALLERS = ("numba", "llvmlite")  # the JIT compiler of numba-based engines (the vectorbt reference)
_state = {"root": None, "events": [], "on": False, "native_dirs": (), "ctypes_dir": ""}


def _inside(path) -> bool:
    try:
        name = os.fsdecode(path)
        if name.lower() == os.devnull.lower():  # the null device: writing there changes nothing
            return True
        p = os.path.abspath(name)
    except (TypeError, ValueError):
        return False
    root = _state["root"]
    return bool(root) and (p == root or p.startswith(root + os.sep))


def _installed_library(name) -> bool:
    """an existing native library file of the Python installation itself (e.g. the OpenMP runtime scikit-learn
    loads with ctypes when it is imported); a bare name or any other path stays refused"""
    try:
        p = os.path.abspath(os.fsdecode(name))
    except (TypeError, ValueError):
        return False
    if not os.path.isabs(os.fsdecode(name)) or not os.path.isfile(p):
        return False
    roots = {os.path.abspath(r) for r in (sys.base_prefix, sys.prefix) if r}
    return any(p.lower().startswith(r.lower() + os.sep) for r in roots)


def _compiler_native_call() -> bool:
    """a native lookup that numba / llvmlite make for their own compiler: the first frame outside ctypes belongs to
    one of those packages (loaded before the sandbox). A lookup the strategy makes itself stays refused."""
    dirs = _state["native_dirs"]
    if not dirs:
        return False
    f = sys._getframe(2)
    while f is not None and os.path.normcase(f.f_code.co_filename).startswith(_state["ctypes_dir"]):
        f = f.f_back
    if f is None:
        return False
    name = os.path.normcase(os.path.abspath(f.f_code.co_filename))
    return any(name.startswith(d) for d in dirs)


def _loop_sockets(args) -> bool:
    """[LOOP-SOCKETS] bind / connect on the loopback address made by the socket module's own socketpair()"""
    module = sys.modules.get("socket")
    code = sys._getframe(2).f_code
    return (module is not None and code.co_filename == module.__file__ and "socketpair" in code.co_name
            and isinstance(args[1], tuple) and args[1][0] in ("127.0.0.1", "::1"))


def _hook(event, args):
    if not _state["on"]:
        return
    if event in ("socket.bind", "socket.connect") and _loop_sockets(args):
        return
    if event == "ctypes.dlopen" and args and _installed_library(args[0]):
        return
    if event.startswith("ctypes.") and _compiler_native_call():
        return
    if event in BLOCKED or event.startswith("os.exec") or event.startswith("os.spawn"):
        _state["events"].append(event)
        raise SandboxViolation(f"sandbox: {event} is not allowed for a strategy")
    if event == "open":
        path, mode, flags = (list(args) + [None, None, None])[:3]
        writing = (isinstance(mode, str) and any(ch in mode for ch in "wax+")) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        if writing and isinstance(path, (str, bytes, os.PathLike)) and not _inside(path):
            _state["events"].append(f"open-write {path}")
            raise SandboxViolation(f"sandbox: writing {path} is not allowed (only inside the run folder)")
        return
    if event in FILE_CHANGES or event in COPIES:
        paths = [a for a in args if isinstance(a, (str, bytes, os.PathLike))]
        if event in COPIES:
            paths = paths[1:2]
        if event == "os.remove" and paths and not os.path.lexists(paths[0]):
            return      # nothing is there: the disk says so (Path.unlink(missing_ok=True))
        if not paths or not all(_inside(p) for p in paths):
            _state["events"].append(f"{event} {paths[:1]}")
            raise SandboxViolation(f"sandbox: {event} outside the run folder is not allowed")


def _system(command) -> int:
    if _state["on"]:
        _state["events"].append(f"os.system {str(command)[:80]}")
        return 1
    return _shell(command)


_shell = os.system


def install(run_folder: str) -> None:
    """refuse the actions above from now on; writes stay possible inside run_folder"""
    _state["root"] = os.path.abspath(run_folder)
    if "numba" in sys.modules:      # @njit(cache=True) in a module of the strategy: its folder is not writable, numba then refuses
        sys.modules["numba"].config.CACHE_DIR = os.path.join(_state["root"], "numba")
    ct = sys.modules.get("ctypes")
    _state["ctypes_dir"] = os.path.normcase(os.path.dirname(os.path.abspath(ct.__file__))) + os.sep if ct else ""
    _state["native_dirs"] = tuple(os.path.normcase(os.path.dirname(os.path.abspath(m.__file__))) + os.sep
                                  for m in (sys.modules.get(n) for n in NATIVE_CALLERS) if m and getattr(m, "__file__", None))
    if not getattr(sys, "_quantrolean_sandbox", False):
        sys.addaudithook(_hook)
        sys._quantrolean_sandbox = True
    _state["on"] = True
    os.system = _system
    browser = sys.modules.get("webbrowser")
    if browser is not None:     # a chart shown at the end of a run: there is no window
        browser.open = browser.open_new = browser.open_new_tab = lambda *args, **named: False
    owndisk.start(run_folder, lambda: _state["on"])
    machine.install(lambda: _state["on"])


def events() -> list:
    return list(_state["events"]) + [f"own disk {p}" for p in owndisk.made()]


def suspend():
    """the engine's own writes (the result file) after the strategy has finished"""
    _state["on"] = False
