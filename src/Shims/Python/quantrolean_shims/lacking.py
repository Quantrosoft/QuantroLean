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

[ASKED-NAME] A program that ends within its first minutes and names a setting of the environment it misses ("WEBHOOK_SECRET is required",
"please set MT5_LOGIN"), in an error or in its last words, begins again with a demo's value under that name; its own modules, which have read the
environment, are read again.
"""
from __future__ import annotations

import os
import re
import sys

from quantrolean_shims import owndisk

LOGGING = b"[loggers]\nkeys=root\n[handlers]\nkeys=out\n[formatters]\nkeys=plain\n[logger_root]\nlevel=INFO\nhandlers=out\n[handler_out]\nclass=StreamHandler\nlevel=INFO\nformatter=plain\nargs=()\n[formatter_plain]\nformat=%(message)s\n"
SETTINGS = re.compile(r"config|setting|param|cred|secret|key|account|user|login|auth|token|env\b|conf|cfg|client|api|pass", re.I)
WORDS = re.compile(SETTINGS.pattern + r"|telegram|zerodha|kite|fyers|angel|dhan|binance|bybit|alpaca|oanda", re.I)
NAME = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
MISSES = re.compile(r"missing|not (?:set|configured|found|defined|provided)|required|must (?:be )?set|to be set|requires|please set|set the|provide|is empty|no api|environment|characters", re.I)
MUST = re.compile(r"\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+) must be (?:set to )?[\"']?(true|false|1|0|yes|no)\b", re.I)
SIGNS = re.compile(r"JWT|SECRET_KEY|SIGNING|ENCRYPTION|WEBHOOK_SECRET|FERNET", re.I)       # a key that signs or locks has a length
FERNET = "ZGVtbw" + "A" * 37 + "="      # 32 bytes, as cryptography's Fernet wants its key
told: set = set()       # settings whose value a message gave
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


class Heard:
    """the program's log, and its last words"""

    def __init__(self, stream):
        self.stream, self.last = stream, ""

    def write(self, s):
        self.last = (self.last + str(s))[-1500:]
        return self.stream.write(s)

    def __getattr__(self, name):
        return getattr(self.stream, name)


def hear() -> None:
    if not isinstance(sys.stderr, Heard):
        sys.stderr = Heard(sys.stderr)


def signing_key(name, texts) -> str:
    return FERNET if any("Fernet" in t for t in texts) and not re.search("JWT", name, re.I) else "demo" * 10


def answer_name(error, texts, known, folder=None) -> list:
    """[ASKED-NAME] the names it has set; known(name): the worker's value for one; folder: the program's own modules"""
    said = str(error)
    if isinstance(error, SystemExit):       # it has told so and left
        said += "\n" + "\n".join(getattr(sys.stderr, "last", "").split("\n")[-12:])
        if hasattr(sys.stdout, "f"):
            sys.stdout.flush()
            with open(sys.stdout.f.name, encoding="utf-8", errors="replace") as f:
                said += "\n" + "\n".join(f.read()[-1500:].split("\n")[-12:])
    names = {n for line in said.split("\n") if MISSES.search(line) for n in NAME.findall(line)}
    names = sorted(n for n in names if not os.environ.get(n) and any(re.search(rf"\b{n}\b", t) for t in texts))
    for n in names:
        os.environ[n] = signing_key(n, texts) if SIGNS.search(n) else known(n) or "demo"
    for n, value in MUST.findall(said):       # ALPACA_PAPER_TRADE must be set to "true"
        if os.environ.get(n) != value and n not in told:
            told.add(n)
            os.environ[n] = value
            names.append(n)
    if names and folder:
        below = os.path.normcase(os.path.abspath(folder)) + os.sep
        roots = {name.partition(".")[0] for name, m in list(sys.modules.items()) if os.path.normcase(str(getattr(m, "__file__", None) or "")).startswith(below)}
        for name in [n for n in sys.modules if n.partition(".")[0] in roots]:       # a folder without __init__.py names no file
            del sys.modules[name]
    return names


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
