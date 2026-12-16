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
"""Resampling and replaying as data filters: clone.addfilter(ResamplerDaily) makes a DataClone the daily bars of its
source, as cerebro.resampledata(source, timeframe=TimeFrame.Days) would (the Replayer classes the same: QuantroLean
treats replaydata like resampledata). Keyword arguments of addfilter (compression ...) go with it. On a data that is
not a DataClone the filter does nothing."""
from __future__ import annotations

from .dataseries import TimeFrame


class DTFaker:
    """a stand-in data that gives a fixed datetime (kept for imports)"""

    def __init__(self, data, forcedata=None):
        self.data = data
        self.forcedata = forcedata


class _ResampleFilter:
    _ql_timeframe = None

    def __init__(self, data, **kwargs):
        self.data = data
        self.p = kwargs

    def __call__(self, data, *args, **kwargs):
        return False

    def last(self, data):
        return False


def _make(name, tf):
    return type(name, (_ResampleFilter,), {"_ql_timeframe": tf, "_ql_replay": name.startswith("Replayer")})


Resampler = _make("Resampler", None)
Replayer = _make("Replayer", None)
for _n, _tf in (("Ticks", TimeFrame.Ticks), ("Seconds", TimeFrame.Seconds), ("Minutes", TimeFrame.Minutes),
                ("Daily", TimeFrame.Days), ("Weekly", TimeFrame.Weeks), ("Monthly", TimeFrame.Months),
                ("Yearly", TimeFrame.Years)):
    for _kind in ("Resampler", "Replayer"):
        if _kind == "Replayer" and _n == "Yearly":
            continue
        globals()[_kind + _n] = _make(_kind + _n, _tf)
