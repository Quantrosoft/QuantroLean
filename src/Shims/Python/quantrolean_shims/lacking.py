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
"""Files a program looks for where they do not lie.

[KEPT-ELSEWHERE] A settings file of the program's repository (runner_common.settings_files) lies beside the program and its modules. A module
that looks for it from its own place (`Path(__file__).parents[2] / "config" / "rules.yaml"`), or a program that names the folder on its
author's machine, looks elsewhere: where nothing is, the file of that name answers whose path has the most folders in common at its end.

[ASKED-FILE] A program that ends within its first minutes on a settings file its repository does not hold - its author keeps it to himself -
begins again with one that answers each question by its name, as a file with keys does ([KEY-FILES] in run_exchange_python.py). A program
that catches the error itself goes on with the values of its own. Tables, models and databases are not made up.

[CAUGHT-FILE] A program that catches the error, says "config.json not found" and ends - within its first minutes, without a question to its
exchange - begins again as well: the settings files it looked for in vain are laid.
"""
from __future__ import annotations

import os
import re

from quantrolean_shims import owndisk

LOGGING = b"[loggers]\nkeys=root\n[handlers]\nkeys=out\n[formatters]\nkeys=plain\n[logger_root]\nlevel=INFO\nhandlers=out\n[handler_out]\nclass=StreamHandler\nlevel=INFO\nformatter=plain\nargs=()\n[formatter_plain]\nformat=%(message)s\n"
SETTINGS = re.compile(r"config|setting|param|cred|secret|key|account|user|login|auth|token|env\b|conf|cfg|client|api|pass", re.I)
WORDS = re.compile(SETTINGS.pattern + r"|telegram|zerodha|kite|fyers|angel|dhan|binance|bybit|alpaca|oanda", re.I)
given: list = []        # the paths answered so far
missed: dict = {}       # settings files somebody looked for in vain


def _parts(path) -> list:
    return [x.lower() for x in re.split(r"[\\/]+", os.fsdecode(path)) if x not in ("", ".")]


def common(a, b) -> int:
    """how many folders and names two paths have in common, counted from their ends"""
    n = 0
    for x, y in zip(reversed(a), reversed(b)):
        if x != y:
            break
        n += 1
    return n


def keep(settings) -> None:
    """[KEPT-ELSEWHERE] settings: [(path in the repository, bytes, places)]"""
    held: dict = {}
    for path, body, _ in settings:
        held.setdefault(_parts(path)[-1], []).append((_parts(path), body))
    if not held:
        return
    there, done = owndisk._there, set()

    def found(path):
        q = there(path)
        if q is not None or isinstance(path, int):
            return q
        try:
            name = os.path.basename(os.fsdecode(path)).lower()
        except TypeError:
            return None
        if name not in held:
            return None
        q = owndisk.second(path)
        if q is None or q in done or owndisk._lexists(path):
            return None
        done.add(q)         # a program that removes it does not get it again
        parts = _parts(os.path.abspath(os.fsdecode(path)))
        body = max(held[name], key=lambda x: common(x[0], parts))[1]
        owndisk._make(os.path.dirname(q))
        with owndisk._real["open"](q, "wb") as f:
            f.write(body)
        given.append(os.fsdecode(path))
        return owndisk._note(path, q)
    owndisk._there = found


def body_of(path, texts):
    """what a settings file of this name says, None for one that is no settings file"""
    name = _parts(path)[-1]
    kind = name.rsplit(".", 1)[-1] if "." in name else ""
    near = "/".join(_parts(path)[-3:])
    if "log" in name and kind in ("conf", "ini", "cfg", "config"):
        return LOGGING
    if kind in ("json", "yaml", "yml", "toml"):
        if "log" in name:
            return {"json": b'{"version": 1}', "toml": b"version = 1\n"}.get(kind, b"version: 1\n")
        if SETTINGS.search(near):
            return {"json": b'{"__asked__": true}', "toml": b"__asked__ = true\n"}.get(kind, b"__asked__: true\n")
        return b"{}" if kind == "json" else None
    if kind in ("ini", "cfg", "conf", "config", "properties", "inf") and any("onfig" in t and "arser" in t for t in texts):
        return b"[__asked__]\n"
    if kind in ("", "txt", "key", "inf", "dat", "pem", "cfg", "conf", "config") and WORDS.search(near):
        return b"demo\n" * 8
    return None


def watch(texts) -> None:
    """[CAUGHT-FILE] from here on it is noted which settings files are looked for in vain; at every start of the program, one watcher in all"""
    there, seen = getattr(owndisk._there, "ql_there", owndisk._there), set()

    def looked(path):
        q = there(path)
        if q is None and isinstance(path, (str, os.PathLike)) and path not in seen:
            seen.add(path)
            name = os.fsdecode(path)
            if _parts(name) and SETTINGS.search(_parts(name)[-1]) and "." in _parts(name)[-1] and not owndisk._lexists(path) and body_of(name, texts) is not None:
                missed[os.path.abspath(name)] = True
        return q
    looked.ql_there = there
    owndisk._there = looked


def answer_missed(texts) -> bool:
    """[CAUGHT-FILE] lay them; False where there is none"""
    paths = [p for p in missed if p not in given and not os.path.exists(p)][:8]
    missed.clear()
    return any([answer(FileNotFoundError(2, "no such file", p), texts) for p in paths])


def answer(error, texts) -> bool:
    """[ASKED-FILE] lay the file this FileNotFoundError names; False where none is to be made"""
    path = error.filename or next(iter(re.findall(r"'([^']+)'", str(error))), None) or next(iter(re.findall(r"([^\s'\"]+\.\w{2,10})\b", str(error))), None)
    if not path or not isinstance(path, (str, bytes)):
        return False
    path = os.fsdecode(path).replace("\\\\", "\\")
    if not _parts(path) or path in given or os.path.exists(path):
        return False
    body = body_of(path, texts)
    if body is None:
        return False
    given.append(path)
    try:
        with open(path, "wb") as f:
            f.write(body)
    except OSError:
        return False
    return True
