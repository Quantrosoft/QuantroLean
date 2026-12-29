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
"""[OWN-DISK] What a script writes outside its run folder goes into the run folder, and the script finds it there again.

Many scripts make a folder for their results or logs before anything else - beside their own file, in the author's home,
on the author's drive (os.makedirs(os.path.dirname(__file__) + "/logs"), Path("C:/data/out").mkdir()). The sandbox
refused that and the backtest behind it never ran (198 files of the corpus on 24.12.2026: 84 freqtrade, 68 vectorbt, 40
backtrader, 6 nautilus). Now a path outside the run folder has a second place, <run folder>/_disk/<drive>/<its rest>:

* a folder made, a file opened for writing, a sqlite database outside the run folder is made there, also one named by its address
  (connect("file:state.db?mode=rwc", uri=True)) [BY-ADDRESS];
* a path that exists there is read, listed, renamed and deleted there; every other path is the real one, read-only as before;
* a file opened for appending or updating that exists only on the real disk is copied first (up to COPY_LIMIT bytes);
* [NO-FLUSH] nothing waits for the disk itself: os.fsync returns at once and a database is not flushed at every commit (a program that
  keeps its state in one at every bar waited longer for the disk than it computed).

[RENAME-REPLACES] A file renamed onto one that exists takes its place, as on the Linux and macOS machines most of the corpus was
written on. Windows refuses it: a program that keeps its state in one file (write state.tmp, rename it to state.json) and
counts a failed write as none wrote it again at every bar.

[OWN-FOLDERS] A folder the script writes into, or changes to, exists where the author ran it; a missing one is made - inside
the run folder too ("results/out.csv").

Nothing outside the run folder changes: a call that does not pass through these functions still meets the audit hook of
sandbox.py. Deleting or renaming what lies only on the real disk stays refused.

    start(root, active)    replaces the functions once per process; while active() is False (the engine's own writes)
                           every path is the real one
"""
from __future__ import annotations

import builtins
import errno
import functools
import io
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import urllib.parse

NAME = "_disk"
COPY_LIMIT = 200_000_000
_state = {"root": None, "disk": None, "used": False, "active": None, "made": []}
_real = {}


def _mode(path, name="stat"):
    """the file mode on the real disk, 0 when nothing is there (os.path's own tests may call the replaced os.stat)"""
    try:
        return _real[name](path).st_mode
    except (OSError, ValueError):
        return 0


def _isdir(path):
    return stat.S_ISDIR(_mode(path))


def _isfile(path):
    return stat.S_ISREG(_mode(path))


def _lexists(path):
    return _mode(path, "lstat") != 0


def _absolute(path):
    """the absolute path of a path argument, None for a file descriptor, the null device and the like"""
    if isinstance(path, bool) or not isinstance(path, (str, bytes, os.PathLike)):
        return None
    try:
        name = os.fsdecode(path)
        if not name or name.lower() == os.devnull.lower() or name.startswith(("\\\\.\\", "\\\\?\\")):
            return None
        return os.path.abspath(name)
    except (TypeError, ValueError):
        return None


def second(path):
    """the second place of a path outside the run folder, None for a path inside it"""
    root = _state["root"]
    if root is None or not _state["active"]():
        return None
    p = _absolute(path)
    if p is None or p == root or p.startswith(root + os.sep):
        return None
    drive, rest = os.path.splitdrive(p)
    drive = "".join(c if c.isalnum() else "_" for c in drive).strip("_") or "root"
    return os.path.join(_state["disk"], drive, rest.lstrip("\\/")).rstrip("\\/")


def _there(path):
    """the second place when something lies there"""
    q = second(path) if _state["used"] else None
    return q if q is not None and _lexists(q) else None


def _note(path, q):
    _state["used"] = True
    if len(_state["made"]) < 20:
        _state["made"].append(os.fsdecode(path))
    return q


def _make(folder):
    """the folder and what is missing above it"""
    if not _isdir(folder):
        _make(os.path.dirname(folder))
        _real["mkdir"](folder)


def _to_write(path, keep):
    """the place a file is written at; keep: its present content counts (append, update)"""
    if not _state["active"]():
        return path
    q = second(path)
    if q is None:
        p = _absolute(path)
        if p is not None and not _isdir(os.path.dirname(p)):   # [OWN-FOLDERS]
            _make(os.path.dirname(p))
        return path
    _make(os.path.dirname(q))
    if keep and not _lexists(q) and _isfile(path):
        if _real["stat"](path).st_size > COPY_LIMIT:
            raise PermissionError(errno.EACCES, "sandbox: too large to change in the run folder", os.fsdecode(path))
        shutil.copyfile(path, q)
    return _note(path, q)


def _exists_already(path):
    return FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), os.fsdecode(path))


def _mkdir(path, mode=0o777, *, dir_fd=None):
    q = second(path)
    if q is None:
        return _real["mkdir"](path, mode)
    if _lexists(q) or _lexists(path):
        raise _exists_already(path)
    _make(os.path.dirname(q))
    return _real["mkdir"](_note(path, q), mode)


def _open(file, mode="r", *args, **kwargs):
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        if "x" in mode and second(file) is not None and _lexists(file):
            raise _exists_already(file)
        file = _to_write(file, keep="w" not in mode and "x" not in mode)
    else:
        file = _there(file) or file
    return _real["open"](file, mode, *args, **kwargs)


def _os_open(path, flags, mode=0o777, *, dir_fd=None):
    if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
        path = _to_write(path, keep=not flags & os.O_TRUNC)
    else:
        path = _there(path) or path
    return _real["os_open"](path, flags, mode)


def _by_address(database):
    """[BY-ADDRESS] what connect(..., uri=True) names: file:state.db?mode=ro, file:///C:/data/state.db, or a path like any other"""
    name = os.fsdecode(database)
    if not name.lower().startswith("file:"):
        return _to_write(name, keep=True)
    rest, _, query = name[5:].partition("#")[0].partition("?")
    path = urllib.parse.unquote(rest)
    if path.startswith("//"):       # the computer's name before the path, mostly none
        path = path[path.find("/", 2):] if "/" in path[2:] else path
    if len(path) > 2 and path[0] == "/" and path[2] == ":":
        path = path[1:]
    words = dict(w.partition("=")[::2] for w in query.split("&"))
    if path in ("", ":memory:") or words.get("mode") == "memory" or words.get("vfs") == "memdb":
        return name
    place = (_there(path) or path) if words.get("mode") == "ro" or words.get("immutable") == "1" else _to_write(path, keep=True)
    return name if place == path else "file:" + urllib.parse.quote(os.fsdecode(place).replace(os.sep, "/"), safe="/:") + ("?" + query if query else "")


def _connect(database, *args, **kwargs):
    if isinstance(database, (str, bytes, os.PathLike)) and os.fsdecode(database) not in ("", ":memory:"):
        database = _by_address(database) if kwargs.get("uri") else _to_write(database, keep=True)
    con = _real["connect"](database, *args, **kwargs)
    if _state["active"]():
        try:
            con.execute("PRAGMA synchronous=OFF").close()       # [NO-FLUSH]
        except sqlite3.Error:       # no database yet, or one that is locked: the program finds out itself
            pass
    return con


def _chdir(path):
    q = _there(path)
    if q is None and _state["active"]() and _absolute(path) is not None and not _lexists(path):   # [OWN-FOLDERS]
        q = second(path)
        if q is None:
            _make(_absolute(path))
        else:
            _make(_note(path, q))
    return _real["chdir"](q or path)


def _at(real):
    """a function of one path (exists, stat, remove, chmod ...): at the second place when something lies there"""
    @functools.wraps(real)
    def call(path, *args, **kwargs):
        return real(_there(path) or path, *args, **kwargs)
    return call


def _listdir(path="."):
    q = _there(path)
    if q is None:
        return _real["listdir"](path)
    names = _real["listdir"](q)
    return sorted({*names, *_real["listdir"](path)}) if _isdir(path) else names


class _Entries:
    """what os.scandir returns, over the entries of both places"""

    def __init__(self, items):
        self._items = iter(items)

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._items)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def close(self):
        return None


def _scandir(path="."):
    q = _there(path)
    if q is None:
        return _real["scandir"](path)
    with _real["scandir"](q) as it:
        items = list(it)
    if _isdir(path):
        have = {e.name for e in items}
        with _real["scandir"](path) as it:
            items += [e for e in it if e.name not in have]
    return _Entries(items)


def _mover(real, onto=None):
    """`onto`: the function the program's own calls go to instead [RENAME-REPLACES]"""
    @functools.wraps(real)
    def move(src, dst, **kwargs):
        q = second(dst)
        if q is not None:
            _make(os.path.dirname(q))
            _note(dst, q)
        return (onto if onto and _state["active"]() else real)(_there(src) or src, q or dst)
    return move


def _copier(real):
    """shutil.copyfile, copy2, move: from where the source lies to the second place of a target outside the run folder"""
    @functools.wraps(real)
    def copy(src, dst, *args, **kwargs):
        if second(dst) is not None:
            if os.path.isdir(dst):
                dst = os.path.join(os.fsdecode(dst), os.path.basename(os.fsdecode(src).rstrip("\\/")))
            dst = _to_write(dst, keep=False)
        return real(_there(src) or src, dst, *args, **kwargs)
    return copy


def start(root: str, active) -> None:
    """[OWN-DISK] on for run folder root while active() holds; the functions are replaced once per process"""
    _state.update(root=os.path.abspath(root), disk=os.path.join(os.path.abspath(root), NAME), active=active)
    tempfile.tempdir = _state["root"]   # its files open with a C function the replacements below do not reach
    if _real:
        return
    path = os.path
    _real.update(mkdir=os.mkdir, open=io.open, os_open=os.open, stat=os.stat, lstat=os.lstat, scandir=os.scandir,
                 listdir=os.listdir, chdir=os.chdir, connect=sqlite3.connect, fsync=os.fsync)
    os.mkdir, os.open, os.chdir, os.listdir, os.scandir = _mkdir, _os_open, _chdir, _listdir, _scandir
    builtins.open = io.open = _open
    sqlite3.connect = sqlite3.dbapi2.connect = _connect         # sqlalchemy asks dbapi2
    os.fsync = lambda fd: None if _state["active"]() else _real["fsync"](fd)
    for name in ("exists", "lexists", "isfile", "isdir"):
        setattr(path, name, _at(getattr(path, name)))
    for name in ("stat", "lstat", "access", "remove", "unlink", "rmdir", "chmod", "utime", "truncate"):
        setattr(os, name, _at(getattr(os, name)))
    os.rename, os.replace = _mover(os.rename, os.replace), _mover(os.replace)
    shutil.rmtree = _at(shutil.rmtree)
    old = shutil.copy2
    shutil.copyfile, shutil.copy2, shutil.move = _copier(shutil.copyfile), _copier(old), _copier(shutil.move)
    shutil.copytree.__defaults__ = tuple(shutil.copy2 if d is old else d for d in shutil.copytree.__defaults__)
    common = sys.modules.get("pandas.io.common")
    if common is not None and hasattr(common, "check_parent_directory"):   # [OWN-FOLDERS] _open makes the folder
        real_check = common.check_parent_directory
        common.check_parent_directory = lambda p: None if _state["active"]() else real_check(p)


def made() -> list:
    """the first paths outside the run folder that got a second place"""
    return list(_state["made"])
