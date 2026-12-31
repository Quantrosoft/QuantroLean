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
"""[SHARED-PRICES] The prices a host in Java or JavaScript reads: one file for every run that asks for the same ones.

Such a host gets a market as plain 64-bit numbers - times, opens, highs, lows, closes, volumes, one column behind the other. Seven
years of minutes are 150 MB, and they are the same for every program of a corpus. A run used to write them into its own folder and to
remove them at its end; here they are written once, below default_folder()'s parent, and named after their content: a file of that
name always holds these numbers, whoever wrote it.

A run lays a market once and starts its host on it several times, so the process that laid a file holds it open until it ends: nobody
can remove it before. A file no run holds goes when a new one is laid and nobody has asked for it in KEPT_MINUTES minutes. Kept for two
weeks they filled a disk: the check for knowledge of the future lays the prices after each cut anew, 59 GB in an hour.
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import numpy as np

from quantrolean_shims.bars import default_folder

try:
    import fcntl
except ImportError:      # Windows: a file that is open cannot be removed
    fcntl = None

KEPT_MINUTES = 20
_held = {}      # file -> its descriptor, until this process ends


def folder() -> Path:
    return default_folder().parent / "price_files"


def _hold(target: Path) -> int:
    """opens the file for the life of this process; its size"""
    if target not in _held:
        f = os.open(target, os.O_RDONLY)
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_SH)
        _held[target] = f
    return os.fstat(_held[target]).st_size


def _forget(where: Path) -> None:
    limit = time.time() - KEPT_MINUTES * 60
    for e in os.scandir(where):
        try:
            if os.stat(e.path).st_mtime >= limit:
                continue
            if fcntl:
                f = os.open(e.path, os.O_RDONLY)
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    os.unlink(e.path)
                finally:
                    os.close(f)
            else:
                os.unlink(e.path)
        except OSError:      # a run holds it, or has just removed it
            pass


def lay(columns) -> Path:
    """the file that holds these columns, written if no run has laid it yet"""
    data = np.concatenate([np.asarray(c, dtype=np.float64) for c in columns])
    target = folder() / f"{hashlib.blake2b(data, digest_size=16).hexdigest()}.f64"
    target.parent.mkdir(parents=True, exist_ok=True)
    part, last = target.with_suffix(f".{os.getpid()}.part"), None
    for _ in range(100):
        try:
            if _hold(target) == data.nbytes:
                os.utime(target)
                return target
            os.close(_held.pop(target))
        except FileNotFoundError:
            pass
        except PermissionError as e:      # Windows, for a moment: another run is just putting the same file there or removing it
            last = e
            time.sleep(0.05)
            continue
        _forget(target.parent)
        data.tofile(part)
        try:
            os.replace(part, target)
        except PermissionError as e:      # a run that laid the same file a moment earlier holds it
            last = e
            part.unlink()
            time.sleep(0.05)
    raise last or OSError(f"{target} does not stay")
