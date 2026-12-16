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
"""Data filters: a data's bars pass its filters once, bar by bar, before the run (backtrader's preload).

The filter protocol as backtrader documents it: data.addfilter(f, *args, **kwargs) - a class is instantiated at once
with the data (f(data, *args, **kwargs)) and then called as obj(data) for every bar, anything else is called as
f(data, *args, **kwargs). The call sees the new bar at [0] of the data's lines (the bars before it at [-1], [-2] ...,
read and write) and returns True when it took the bar out of the stream (data.backwards()), else the bar goes on to
the next filter and is delivered. A filter may hold bars back and hand them out later through the data's bar stack:
data._add2stack(bar) / data._save2stack(erase=True) put a bar (values in line order) on it, the stacked bars are
delivered before the next new bar is read, without passing the filters again; when an earlier filter of the chain
left bars on the stack, a later filter is called once for each of them instead of for the current bar (each moved
onto a new slot first). An object with a last(data) method is asked once more when the data has no bars left.
"""
from __future__ import annotations

from collections import deque

import numpy as np

from ._core import Lines, num2date


class LoadLine:
    """a data line while the data loads through its filters: a growing list read relative to the newest bar
    ([0] newest, [-1] the one before); reading before the first bar counts from the end, as backtrader's
    preloaded buffers do"""
    __slots__ = ("vals", "name")

    def __init__(self, name):
        self.vals = []
        self.name = name

    def _i(self, ago):
        n = len(self.vals)
        i = n - 1 + int(ago)
        if i >= n or i < -n:
            raise IndexError("array index out of range")
        return i

    def __getitem__(self, ago):
        return self.vals[self._i(ago)]

    def __setitem__(self, ago, value):
        try:
            i = self._i(ago)
        except IndexError:
            raise IndexError("array assignment index out of range") from None  # array.array's words
        self.vals[i] = float(value)

    def __len__(self):
        return len(self.vals)

    def __float__(self):
        return float(self[0])

    def get(self, ago=0, size=1):
        end = len(self.vals) + int(ago)
        start = end - int(size)
        return self.vals[start:end] if start >= 0 and end <= len(self.vals) else []

    @property
    def array(self):
        return self.vals

    def datetime(self, ago=0, tz=None, naive=True):
        return num2date(self[ago], tz, naive)

    def date(self, ago=0, tz=None, naive=True):
        return self.datetime(ago, tz, naive).date()

    def time(self, ago=0, tz=None, naive=True):
        return self.datetime(ago, tz, naive).time()


def run_filters(data, arrays: dict) -> dict:
    """the data's bars (arrays by line name, already cut to fromdate / todate) after its filters, as arrays"""
    names = list(data._ql_lines)
    n = len(arrays["datetime"])
    cols = [np.asarray(arrays[nm], dtype=float) if nm in arrays else np.full(n, np.nan) for nm in names]
    loading = [LoadLine(nm) for nm in names]
    lines = Lines(loading, names)
    object.__setattr__(data, "lines", lines)
    data.l = lines
    data._barstack = deque()
    data._barstash = deque()
    k = 0
    while True:
        data.forward()
        if data._fromstack():                      # a held-back bar is the next bar
            continue
        if not data._fromstack(stash=True):
            if k >= n:
                data.backwards(force=True)
                break
            for ln, col in zip(loading, cols):
                ln.vals[-1] = float(col[k])
            k += 1
        removed = False
        for ff, fargs, fkwargs in data._ql_filters:
            if data._barstack:                     # bars an earlier filter left: this filter sees each of them
                for _ in range(len(data._barstack)):
                    data._fromstack(forward=True)
                    removed = ff(data, *fargs, **fkwargs)
            else:
                removed = ff(data, *fargs, **fkwargs)
            if removed:
                break
    for ff, fargs, fkwargs in data._ql_ffilters:
        ff.last(data, *fargs, **fkwargs)
    while data._fromstack(forward=True):
        pass
    return {nm: np.array(ln.vals, dtype=float) for nm, ln in zip(names, loading)}
