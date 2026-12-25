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
"""[LEFT-OUT] The strategies of a file its normal run leaves out (the workers' option --rest).

A normal run takes the leaf strategy classes of a file, the first --max-classes of them, or the strategies the file's own
run holds. What stays behind never ran:

- the leaf classes after the first --max-classes,
- a class the file derives another one from although it is a whole strategy itself (an entry strategy and its variant with
  a trailed entry, a rule and its version for the other direction),
- the classes the file's own run does not use.

With --rest a worker runs exactly these, each alone, and no other. A base class counts as whole when none of its methods is
abstract or raises NotImplementedError and it enters the market: it has a body of its own for one of the methods in `acts`
and one of its methods calls one of the names in `calls`."""
from __future__ import annotations

import inspect
import types

from quantrolean_shims.driver import _code_names

MOST = 60   # classes per file


def _methods(cls, base) -> dict:
    """name -> function of the methods a class has from the file and its repository, not from the platform"""
    platform = base.__module__.split(".")[0]
    out = {}
    for k in reversed(cls.__mro__):
        if k is object or k.__module__.split(".")[0] == platform:
            continue
        for name, f in vars(k).items():
            f = inspect.unwrap(getattr(f, "__func__", f)) if callable(getattr(f, "__func__", f)) else None
            if isinstance(f, types.FunctionType):
                out[name] = f
    return out


def _empty(fn) -> bool:
    """a body that is `pass`, a constant or the argument as it came"""
    return not fn.__code__.co_names and len(fn.__code__.co_code) <= 6


def whole(cls, base, acts: tuple = (), calls: frozenset = frozenset()) -> bool:
    own = _methods(cls, base)
    if getattr(cls, "__abstractmethods__", None) or any("NotImplementedError" in _code_names(f.__code__) for f in own.values()):
        return False
    if acts and not any(n in own and not _empty(own[n]) for n in acts):
        return False
    return not calls or any(_code_names(f.__code__) & calls for f in own.values())


def left_out(mod, base, limit: int, acts: tuple = (), calls: frozenset = frozenset(), used=None) -> list:
    """the classes to run with --rest. used: the strategies of the file's own run, None when its classes run alone"""
    own = list(dict.fromkeys(c for c in vars(mod).values() if isinstance(c, type) and issubclass(c, base) and c is not base
                             and c.__module__ == mod.__name__))
    leaves = [c for c in own if not any(o is not c and issubclass(o, c) for o in own)] or own
    ran = leaves[:limit] if used is None else list(used)
    return [c for c in leaves if c not in ran][:MOST] + [
        c for c in own if c not in leaves and c not in ran and whole(c, base, acts, calls)][:MOST]
