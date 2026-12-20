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
"""zipline.pipeline.filters: the filters of a pipeline."""
import numpy as np

from ..term import CustomFilter, Filter, NotSpecified  # noqa: F401


class StaticAssets(Filter):
    """true for the given assets"""
    window_length = 0

    def __init__(self, assets):
        self.assets = frozenset(assets)
        self.params, self.inputs = {}, ()

    def values(self, engine, day, assets):
        return np.array([a in self.assets for a in assets], dtype=bool)

    def window_of(self, engine, day, assets, length):
        return np.vstack([self.values(engine, d, assets) for d in range(day - length + 1, day + 1)])


class SingleAsset(Filter):
    """[ZIP-SINGLE-ASSET] true for one asset; the asset has to be alive on every session of the pipeline chunk it is
    computed for, else NonExistentAssetInTimeFrame (engine.check_chunk, probe 17)"""
    window_length = 0
    window_safe = True

    def __init__(self, asset):
        self._asset = asset
        self.params, self.inputs = {}, ()

    def existence_targets(self):
        """(asset, rows before the chunk the check covers beyond the term's own extra rows)"""
        return [(self._asset, 0)]

    def values(self, engine, day, assets):
        return np.array([int(a) == int(self._asset) for a in assets], dtype=bool)

    def window_of(self, engine, day, assets, length):
        return np.vstack([self.values(engine, d, assets) for d in range(day - length + 1, day + 1)])


class StaticSids(StaticAssets):
    def __init__(self, sids):
        self.sids = frozenset(sids)
        self.params, self.inputs = {}, ()

    def values(self, engine, day, assets):
        return np.array([int(a) in self.sids for a in assets], dtype=bool)


class AtLeastN(CustomFilter):
    """true where at least N of the window's rows are true"""
    window_safe = True
    params = ("N",)

    def compute(self, today, assets, out, arg, N):
        out[:] = np.sum(arg, axis=0) >= N


class All(CustomFilter):
    window_safe = True

    def compute(self, today, assets, out, arg):
        out[:] = arg.sum(axis=0) == arg.shape[0]


class Any(CustomFilter):
    window_safe = True

    def compute(self, today, assets, out, arg):
        out[:] = arg.sum(axis=0) > 0


__all__ = ["All", "Any", "AtLeastN", "CustomFilter", "Filter", "SingleAsset", "StaticAssets", "StaticSids"]
