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
"""vectorbtpro's Splitter: windows of an index, each cut into sets (train, test) [WINDOWS]"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._more import offset


class RelRange:
    """a range that begins offset bars after the one before and is length long: a share of the rest (length_space "free") or of the
    whole window ("all"), or a number of bars"""

    def __init__(self, offset=0, offset_anchor="prev_end", offset_space="free", length=1.0, length_space="free", out_of_bounds="warn", is_gap=False):
        if offset_anchor not in ("prev_end", "start"):
            raise NotImplementedError(f"RelRange(offset_anchor={offset_anchor!r}) is not supported by the shim")
        self.offset, self.length, self.whole, self.is_gap = offset, length, length_space == "all", is_gap


def _bars(length, total: int, index=None) -> int:
    """a length as a number of bars: a share of the total, a number, a duration"""
    if isinstance(length, (float, np.floating)) and abs(length) <= 1:
        return int(round(total * length)) if length >= 0 else -int(round(-total * length))
    if isinstance(length, (int, float, np.number)):
        return int(length)
    return int(np.searchsorted(np.asarray(index), np.asarray(index[:1] + offset(length))[0]))


def _cut(start: int, stop: int, split, index) -> list:
    """the sets of the window [start, stop)"""
    if split is None:
        return [(start, stop)]
    n = stop - start
    if not isinstance(split, (tuple, list)):
        k = _bars(split, n, index[start:stop])
        k = n + k if k < 0 else k
        return [(start, start + k), (start + k, stop)]
    out, at = [], start
    for part in split:
        func = getattr(part, "key", None) if type(part).__name__ == "RepFunc" else part if callable(part) else None
        if func is not None:
            hit = np.flatnonzero(np.asarray(func(index[start:stop])))
            out.append((start + hit[0], start + hit[-1] + 1) if len(hit) else (start, start))
            continue
        if not isinstance(part, RelRange):
            part = RelRange(length=part, length_space="all")
        at += _bars(part.offset, n if part.whole else stop - at, index[start:stop])
        end = min(stop, at + _bars(part.length, n if part.whole else stop - at, index[start:stop]))
        if not part.is_gap:
            out.append((at, end))
        at = end
    return out


class Splitter:
    def __init__(self, index, windows: list, split=None, set_labels=None, split_labels=None, **kwargs):
        self.index = index
        self.bounds_list = [w if isinstance(w, list) else _cut(w[0], w[1], split, index) for w in windows]
        m = max((len(w) for w in self.bounds_list), default=1)
        self.set_labels = pd.Index(set_labels if set_labels is not None else [f"set_{i}" for i in range(m)], name="set")
        self.split_labels = pd.Index(split_labels if split_labels is not None else range(len(self.bounds_list)), name="split")
        self.named = m > 1 or set_labels is not None

    n_splits = property(lambda self: len(self.bounds_list))
    n_sets = property(lambda self: len(self.set_labels))

    # ---- windows
    @classmethod
    def from_rolling(cls, index, length, offset=0, offset_anchor="prev_end", split=None, **kwargs):
        n, k, windows, at = len(index), _bars(length, len(index), index), [], 0
        cuts = _cut(0, k, split, index)
        step = (k if len(cuts) < 2 or offset_anchor != "prev_end" else cuts[-1][1] - cuts[-1][0]) + _bars(offset, k, index)
        while at + k <= n:
            windows.append((at, at + k))
            at += max(1, step)
        return cls(index, windows, split, **kwargs)

    @classmethod
    def from_n_rolling(cls, index, n, length="optimize", split=None, **kwargs):
        size = len(index)
        k = max(1, 2 * size // (n + 1)) if length in (None, "optimize") else min(size, _bars(length, size, index))
        starts = np.round(np.linspace(0, size - k, n)).astype(int)
        return cls(index, [(int(s), int(s) + k) for s in dict.fromkeys(starts)], split, **kwargs)

    @classmethod
    def from_expanding(cls, index, min_length, offset, split=None, **kwargs):
        size, k = len(index), _bars(min_length, len(index), index)
        return cls(index, [(0, e) for e in range(k, size + 1, max(1, _bars(offset, size, index)))], split, **kwargs)

    @classmethod
    def from_n_expanding(cls, index, n, min_length=None, split=None, **kwargs):
        size = len(index)
        k = size // n if min_length is None else _bars(min_length, size, index)
        return cls(index, [(0, int(e)) for e in np.round(np.linspace(k, size, n))], split, **kwargs)

    @classmethod
    def from_ranges(cls, index, every=None, lookback_period=None, start=None, end=None, split=None, **kwargs):
        if every is None:
            starts = [index.get_indexer([pd.Timestamp(x)], method="bfill")[0] for x in np.atleast_1d(start)]
            ends = [index.get_indexer([pd.Timestamp(x)], method="ffill")[0] + 1 for x in np.atleast_1d(end)]
            return cls(index, list(zip(starts, ends)), split, **kwargs)
        edges = pd.date_range(index[0], index[-1], freq=offset(every))
        back = offset(lookback_period) if lookback_period is not None else offset(every)
        windows = [(index.searchsorted(e - back), index.searchsorted(e)) for e in edges if e - back >= index[0] - pd.Timedelta(days=1)]
        return cls(index, [(int(a), int(b)) for a, b in windows if b > a], split, **kwargs)

    @classmethod
    def from_splits(cls, index, splits, **kwargs):
        def pair(x):
            x = np.arange(len(index))[x] if isinstance(x, slice) else np.asarray(x)
            return int(x[0]), int(x[-1]) + 1
        return cls(index, [[pair(x) for x in s] if isinstance(s, (list, tuple)) else [pair(s)] for s in splits], **kwargs)

    @classmethod
    def from_purged_walkforward(cls, index, n_folds=10, n_test_folds=1, min_train_folds=2, purge_td=None, embargo_td=None, **kwargs):
        """[PURGED] folds in the order of time: train on all before, test on the next; purge_td is left out between the two"""
        edges = np.round(np.linspace(0, len(index), n_folds + 1)).astype(int)
        gap = 0 if purge_td is None else _bars(purge_td, len(index), index)
        windows = [[(0, max(1, int(edges[k]) - gap)), (int(edges[k]), int(edges[k + n_test_folds]))] for k in range(min_train_folds, n_folds - n_test_folds + 1)]
        kwargs.setdefault("set_labels", ["train", "test"])
        return cls(index, windows, **{k: v for k, v in kwargs.items() if k in ("set_labels", "split_labels")})

    def __getattr__(self, name):
        if name.startswith("from_"):
            raise NotImplementedError(f"Splitter.{name} is not supported by the shim")
        raise AttributeError(name)

    # ---- what a script takes from them
    def _pieces(self):
        for label, sets in zip(self.split_labels, self.bounds_list):
            for name, (a, b) in zip(self.set_labels, sets):
                yield (label, name), a, b

    def _keys(self, keys):
        return pd.MultiIndex.from_tuples(keys, names=["split", "set"]) if self.named else pd.Index([k[0] for k in keys], name="split")

    def take(self, obj, into=None, **kwargs):
        keys, parts = [], []
        for key, a, b in self._pieces():
            keys.append(key)
            parts.append(obj.iloc[a:b] if hasattr(obj, "iloc") else obj[a:b])
        if into in ("stacked", "reset_stacked"):
            if into == "reset_stacked":
                parts = [p.reset_index(drop=True) for p in parts]
            return pd.concat(parts, axis=1, keys=self._keys(keys))
        if into is not None:
            raise NotImplementedError(f"Splitter.take(into={into!r}) is not supported by the shim")
        cells = np.empty(len(parts), dtype=object)
        for i, p in enumerate(parts):
            cells[i] = p
        return pd.Series(cells, index=self._keys(keys))

    def apply(self, function, *args, merge_func=None, set_=None, split=None, **kwargs):
        from ._more import merged
        keys, results = [], []
        for key, a, b in self._pieces():
            if set_ is not None and key[1] != set_:
                continue

            def cut(x, a=a, b=b):
                return x.obj.iloc[a:b] if isinstance(x, Takeable) else x
            keys.append(key)
            results.append(function(*map(cut, args), **{k: cut(v) for k, v in kwargs.items() if not k.startswith("_")}))
        return merged(results, self._keys(keys), merge_func)

    @property
    def splits(self):
        return pd.DataFrame([[slice(a, b) for a, b in sets] for sets in self.bounds_list], index=self.split_labels, columns=self.set_labels[:len(self.bounds_list[0])])

    def get_bounds(self, index_bounds=False, **kwargs):
        rows = [(a, b) if not index_bounds else (self.index[a], self.index[min(b, len(self.index) - 1)]) for _, a, b in self._pieces()]
        return pd.DataFrame(rows, index=self._keys([k for k, _, _ in self._pieces()]), columns=["start", "end"])

    bounds = property(lambda self: self.get_bounds())
    index_bounds = property(lambda self: self.get_bounds(index_bounds=True))

    def plot(self, *args, **kwargs):
        from vectorbt._plotting import empty_figure
        return empty_figure()

    plots = plot_coverage = plot

    def stats(self, *args, **kwargs):
        return pd.Series({"Index Start": self.index[0], "Index End": self.index[-1], "Splits": self.n_splits, "Sets": self.n_sets})


class SKLSplitter:
    """[WINDOWS] for scikit-learn: split(X) yields the rows of train and test"""

    def __init__(self, splitter="from_rolling", *args, **kwargs):
        self.make, self.args, self.kwargs = splitter, args, kwargs

    def get_splitter(self, X, *args, **kwargs):
        make = getattr(Splitter, self.make) if isinstance(self.make, str) else self.make
        return make(X.index, *self.args, **self.kwargs)

    def split(self, X, *args, **kwargs):
        for sets in self.get_splitter(X).bounds_list:
            yield tuple(np.arange(a, b) for a, b in sets[:2])

    def get_n_splits(self, X, *args, **kwargs):
        return self.get_splitter(X).n_splits


SplitterCV = SKLSplitter


class Takeable:
    def __init__(self, obj, *args, **kwargs):
        self.obj = obj
