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
"""zipline probe 19: which pipeline objects are iterable, outside a run - probe 18 showed that data.current /
data.history take an iterable field argument as several fields (len, then x[i]) and end the process on a single
field that is no str, so whether a term counts as iterable decides between a TypeError and the crash. Per kind
(bound column, the dataset, a column's latest, arithmetic, comparisons, rank / zscore / top / quantiles / isnan,
built-in window factors, a custom factor with and without several outputs, a custom filter, an output of a
several-output factor): the class name, isinstance(x, Iterable), len(x), iter(x) and up to three items of it."""
import itertools
import os
import sys
from collections.abc import Iterable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _zh  # noqa: E402,F401 - puts the engine's site first on sys.path

from zipline.pipeline import CustomFactor, CustomFilter  # noqa: E402
from zipline.pipeline.data import USEquityPricing  # noqa: E402
from zipline.pipeline.factors import AverageDollarVolume, Returns, SimpleMovingAverage  # noqa: E402


class Two(CustomFactor):
    inputs = [USEquityPricing.close]
    window_length = 2
    outputs = ["a", "b"]

    def compute(self, today, assets, out, close):
        out.a[:] = close[-1]
        out.b[:] = close[0]


class One(CustomFactor):
    inputs = [USEquityPricing.close]
    window_length = 2

    def compute(self, today, assets, out, close):
        out[:] = close[-1]


class Pos(CustomFilter):
    inputs = [USEquityPricing.close]
    window_length = 1

    def compute(self, today, assets, out, close):
        out[:] = close[-1] > 0


close = USEquityPricing.close
KINDS = [
    ("bound column", lambda: close),
    ("volume column", lambda: USEquityPricing.volume),
    ("dataset", lambda: USEquityPricing),
    ("latest", lambda: close.latest),
    ("latest + 1", lambda: close.latest + 1),
    ("latest * latest", lambda: close.latest * close.latest),
    ("-latest", lambda: -close.latest),
    ("latest > 5", lambda: close.latest > 5),
    ("~(latest > 5)", lambda: ~(close.latest > 5)),
    ("(latest > 5) & (latest < 10)", lambda: (close.latest > 5) & (close.latest < 10)),
    ("latest.rank()", lambda: close.latest.rank()),
    ("latest.zscore()", lambda: close.latest.zscore()),
    ("latest.top(2)", lambda: close.latest.top(2)),
    ("latest.quantiles(2)", lambda: close.latest.quantiles(2)),
    ("latest.isnan()", lambda: close.latest.isnan()),
    ("SimpleMovingAverage", lambda: SimpleMovingAverage(inputs=[close], window_length=3)),
    ("Returns", lambda: Returns(window_length=2)),
    ("AverageDollarVolume", lambda: AverageDollarVolume(window_length=2)),
    ("custom factor, one output", lambda: One()),
    ("custom factor, two outputs", lambda: Two()),
    ("output a of the two", lambda: Two().a),
    ("custom filter", lambda: Pos()),
]


def items(x):
    it = iter(x)
    return [type(v).__name__ for v in itertools.islice(it, 3)]


for name, make in KINDS:
    try:
        obj = make()
    except Exception as e:  # noqa: BLE001 - the outcome is the probe's subject
        print(name, "-> make ! %s: %s" % (type(e).__name__, str(e)[:200]))
        continue
    print(name, "-> class", type(obj).__name__, "| Iterable", isinstance(obj, Iterable))
    _zh.show("  len", lambda: len(obj))
    _zh.show("  iter", lambda: items(obj))
