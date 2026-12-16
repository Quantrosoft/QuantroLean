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
"""Fillers: how much of an order one bar can fill, set with broker.set_filler(...) (or BackBroker(filler=...)). The
broker calls filler(order, price, ago) and fills that much of the order's remaining size; the rest waits for the
next bar. Sizes are floored ((volume * perc) // 100), never above what is left of the order."""
from __future__ import annotations

from ._core import MetaBase


class FixedSize(MetaBase):
    """At most `size` per bar, and never more than the bar's volume (size None / 0: the whole volume)."""
    params = (("size", None),)

    def __call__(self, order, price, ago):
        left = abs(order.executed.remsize)
        vol = order.data.volume[ago]
        return min(left, vol, self.p.size or vol)


class FixedBarPerc(MetaBase):
    """`perc` percent (0 - 100) of the bar's volume per bar."""
    params = (("perc", 100.0),)

    def __call__(self, order, price, ago):
        part = (order.data.volume[ago] * self.p.perc) // 100
        return min(part, abs(order.executed.remsize))


class BarPointPerc(MetaBase):
    """The bar's volume spread evenly over its price levels, (high - low + minmov) // minmov of them (floored as
    floats); `perc` percent (0 - 100) of one level's share per bar."""
    params = (("minmov", None), ("perc", 100.0))

    def __call__(self, order, price, ago):
        data = order.data
        minmov = self.p.minmov or 0.01
        levels = (data.high[ago] - data.low[ago] + minmov) // minmov
        part = ((data.volume[ago] / levels) * self.p.perc) // 100
        return min(part, abs(order.executed.remsize))
