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
"""The indicator base class. A built-in indicator either composes other indicators and line operations in its
__init__ (its lines are bound to theirs) or computes its lines over the whole series with numpy (_ql_vec)."""
from __future__ import annotations

import numpy as np

from ._core import LineSeries, _aligned, _as_line
from .lineiterator import LineIterator

NAN = float("nan")


def builtin(f):
    f._ql_builtin = True
    return f


class Indicator(LineIterator):
    _ql_kind = "ind"
    csv = False

    def __init__(self, *args, **kwargs):
        pass

    # helpers for the numpy built-ins
    def _in(self, k=0, line=0):
        d = self.datas[k]
        ln = d.lines[line] if isinstance(d, LineSeries) else _as_line(d)
        return np.asarray(_aligned(ln, self.lines[0].clock), dtype=float)

    def _inl(self, name, k=0):
        d = self.datas[k]
        return np.asarray(_aligned(getattr(d.lines, name), self.lines[0].clock), dtype=float)

    def _out(self, arr, line=0):
        arr = np.asarray(arr, dtype=float)
        mp = self._minperiod
        if mp > 1:
            arr = arr.copy()
            arr[:mp - 1] = NAN
        self.lines[line].arr[:] = arr

    def _plotlabel(self):
        return []

    def _plotinit(self):
        pass


IndicatorBase = Indicator


class LinePlotterIndicator(Indicator):
    """LinePlotterIndicator(line, name=...): a line shown as an indicator"""
    lines = ("lineplotter",)

    def _ql_pre_init(self, args, kwargs):
        self._ql_name = kwargs.pop("name", None)
        return super()._ql_pre_init(args, kwargs)

    def __init__(self, *args, **kwargs):
        self.lines[0] = self.datas[0].lines[0]
        if self._ql_name:
            self.lines._names[0] = self._ql_name


class MtLinePlotterIndicator(LinePlotterIndicator):
    pass
