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
"""backtrader.utils: auto-creating dictionaries, date conversion and the small helpers strategies import."""
from __future__ import annotations

import collections
import sys

from .._core import DotDict, date2num, num2date, num2time, time2num  # noqa: F401


class AutoDictList(dict):
    def __missing__(self, key):
        value = self[key] = list()
        return value


class AutoDict(dict):
    _closed = False

    def _close(self):
        self._closed = True
        for v in self.values():
            if isinstance(v, (AutoDict, AutoOrderedDict)):
                v._close()

    def _open(self):
        self._closed = False

    def __missing__(self, key):
        if self._closed:
            raise KeyError(key)
        value = self[key] = AutoDict()
        return value

    def __getattr__(self, key):
        if key.startswith("_"):
            raise AttributeError(key)
        return self[key]

    def __setattr__(self, key, value):
        if key.startswith("_"):
            object.__setattr__(self, key, value)
            return
        self[key] = value


class AutoOrderedDict(collections.OrderedDict):
    _closed = False

    def _close(self):
        self._closed = True
        for v in self.values():
            if isinstance(v, (AutoDict, AutoOrderedDict)):
                v._close()

    def _open(self):
        self._closed = False

    def __missing__(self, key):
        if self._closed:
            raise KeyError(key)
        value = self[key] = AutoOrderedDict()
        return value

    def __getattr__(self, key):
        if key.startswith("_"):
            raise AttributeError(key)
        return self[key]

    def __setattr__(self, key, value):
        if key.startswith("_"):
            object.__setattr__(self, key, value)
            return
        self[key] = value

    def __iadd__(self, other):
        if type(self) is not type(other):
            return type(other)() + other
        return self + other

    def __isub__(self, other):
        if type(self) is not type(other):
            return type(other)() - other
        return self - other

    def __imul__(self, other):
        if type(self) is not type(other):
            return type(other)() * other
        return self + other

    def __idiv__(self, other):
        if type(self) is not type(other):
            return type(other)() // other
        return self + other

    def __itruediv__(self, other):
        if type(self) is not type(other):
            return type(other)() / other
        return self + other

    def lvalues(self):
        return list(self.values())


class flushfile:
    def __init__(self, f):
        self.f = f

    def write(self, x):
        self.f.write(x)
        self.f.flush()

    def flush(self):
        self.f.flush()


class OrderedDefaultdict(collections.OrderedDict):
    def __init__(self, *args, **kwargs):
        if not args:
            self.default_factory = None
        else:
            if not (args[0] is None or callable(args[0])):
                raise TypeError("first argument must be callable or None")
            self.default_factory = args[0]
            args = args[1:]
        super().__init__(*args, **kwargs)

    def __missing__(self, key):
        if self.default_factory is None:
            raise KeyError(key)
        self[key] = default = self.default_factory()
        return default


def tzparse(tz):
    return tz


def Localizer(tz):
    return tz


TIME_MAX = None
stdout = sys.stdout
