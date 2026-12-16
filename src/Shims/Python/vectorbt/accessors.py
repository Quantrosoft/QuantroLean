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
"""The .vbt accessor of pandas Series and DataFrames: crossings, shifts, rolling and exponential means, signal
helpers (.vbt.signals), returns ratios (.vbt.returns), column helpers (tile, repeat, concat ...) and splitters
(rolling_split, range_split). Plot methods return figures that are not drawn."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ._plotting import empty_figure
from .indicators.factory import _crossed, _stack_indexes
from .returns_acc import ReturnsAccessor


def _2d(obj):
    a = obj.to_numpy()
    return a[:, None] if a.ndim == 1 else a


def _like(obj, a, columns=None):
    if isinstance(obj, pd.Series) and (a.ndim == 1 or a.shape[1] == 1) and columns is None:
        return pd.Series(a.reshape(-1), index=obj.index, name=obj.name)
    cols = columns if columns is not None else (obj.columns if isinstance(obj, pd.DataFrame) else [obj.name])
    return pd.DataFrame(a if a.ndim == 2 else a[:, None], index=obj.index, columns=cols)


def _other(obj, other):
    if isinstance(other, (pd.Series, pd.DataFrame)):
        b = other.to_numpy(dtype=float)
        if b.ndim == 1:
            b = b[:, None]
        return b
    return np.asarray(other, dtype=float)


def _rand_shape(shape):
    """vectorbt's generate_random shape: an int or a 1-tuple is one column read row-wise (flex_2d False)"""
    if not isinstance(shape, tuple):
        return (shape, 1), False
    if len(shape) == 1:
        return (shape[0], 1), False
    return shape, True


class SignalsAccessor:
    _series = None  # pd.Series.vbt.signals / pd.DataFrame.vbt.signals: which pandas class the accessor belongs to

    def __init__(self, obj):
        self.obj = obj

    @classmethod
    def _wrap_random(cls, a, kwargs):
        if cls._series:
            if a.shape[1] > 1:
                raise ValueError("Use DataFrame accessor")
            return pd.Series(a[:, 0], **kwargs)
        return pd.DataFrame(a, **kwargs)

    @classmethod
    def generate_random(cls, shape, n=None, prob=None, pick_first=False, seed=None, **kwargs):
        """n random signals per column, or each bar with probability prob (vectorbt's draws, signals.py)"""
        from . import signals
        shape, flex_2d = _rand_shape(shape)
        if n is not None and prob is not None:
            raise ValueError("Either n or prob should be set, not both")
        if n is not None:
            a = signals.generate_rand(shape, np.broadcast_to(np.asarray(n), shape[1]), seed_=seed)
        elif prob is not None:
            a = signals.generate_rand_by_prob(shape, np.broadcast_to(np.asarray(prob, dtype=float), shape),
                                              pick_first, flex_2d, seed_=seed)
        else:
            raise ValueError("At least n or prob should be set")
        return cls._wrap_random(a, kwargs)

    @classmethod
    def generate_random_both(cls, shape, n=None, entry_prob=None, exit_prob=None, seed=None, entry_wait=1,
                             exit_wait=1, entry_pick_first=True, exit_pick_first=True, **kwargs):
        """n random entries and exits per column, or by their probabilities (vectorbt's draws, signals.py)"""
        from . import signals
        shape, flex_2d = _rand_shape(shape)
        if n is not None and (entry_prob is not None or exit_prob is not None):
            raise ValueError("Either n or any of the entry_prob and exit_prob should be set")
        if n is not None:
            en, ex = signals.generate_rand_enex(shape, np.broadcast_to(np.asarray(n), shape[1]), entry_wait,
                                                exit_wait, seed_=seed)
        elif entry_prob is not None and exit_prob is not None:
            en, ex = signals.generate_rand_enex_by_prob(
                shape, np.broadcast_to(np.asarray(entry_prob, dtype=float), shape),
                np.broadcast_to(np.asarray(exit_prob, dtype=float), shape), entry_wait, exit_wait,
                entry_pick_first, exit_pick_first, flex_2d, seed_=seed)
        else:
            raise ValueError("At least n, or entry_prob and exit_prob should be set")
        return cls._wrap_random(en, kwargs), cls._wrap_random(ex, kwargs)

    def generate_random_exits(self, prob=None, seed=None, wait=1, until_next=True, skip_until_exit=False,
                              wrap_kwargs=None):
        """one random exit after each entry, or each bar after it with probability prob (vectorbt's draws)"""
        from . import signals
        en = _2d(self.obj).astype(bool)
        if prob is not None:
            p = prob.to_numpy(dtype=float) if isinstance(prob, (pd.Series, pd.DataFrame)) else \
                np.asarray(prob, dtype=float)
            ex = signals.generate_rand_ex_by_prob(en, p, wait, until_next, skip_until_exit, self.obj.ndim == 2,
                                                  seed_=seed)
        else:
            ex = signals.generate_rand_ex(en, wait, until_next, skip_until_exit, seed_=seed)
        return _like(self.obj, ex)

    @classmethod
    def empty(cls, shape, fill_value=False, **kwargs):
        """VbtAccessor.empty with fill_value False and a bool dtype"""
        return VbtAccessor.empty(shape, fill_value=fill_value, dtype=np.bool_, **kwargs)

    @classmethod
    def empty_like(cls, other, fill_value=False, **kwargs):
        """VbtAccessor.empty_like with fill_value False and a bool dtype"""
        return VbtAccessor.empty_like(other, fill_value=fill_value, dtype=np.bool_, **kwargs)

    def fshift(self, n=1, **k):
        return self.obj.shift(n).fillna(False).astype(bool)

    def bshift(self, n=1, **k):
        return self.obj.shift(-n).fillna(False).astype(bool)

    def first(self, **k):
        b = self.obj.astype(bool)
        return b & ~b.shift(1).fillna(False).astype(bool)

    def clean(self, *others, entry_first=True, **k):
        """entries and exits alternating: an entry counts only when no entry is open, an exit only after one"""
        en = _2d(self.obj).astype(bool)
        ex = _2d(others[0]).astype(bool) if others else np.zeros_like(en)
        oen, oex = np.zeros_like(en), np.zeros_like(ex)
        for j in range(en.shape[1]):
            in_pos = False
            for i in range(en.shape[0]):
                if en[i, j] and ex[i, j]:
                    continue
                if not in_pos and en[i, j]:
                    oen[i, j], in_pos = True, True
                elif in_pos and ex[i, j]:
                    oex[i, j], in_pos = True, False
        if not others:
            return _like(self.obj, oen)
        return _like(self.obj, oen), _like(others[0], oex)

    def nth(self, n, **k):
        b = _2d(self.obj).astype(bool)
        c = np.cumsum(b, axis=0)
        return _like(self.obj, b & (c == n + 1))

    def total(self, **k):
        return self.obj.sum()

    def AND(self, other, **k):
        return self.obj & other

    def OR(self, other, **k):
        return self.obj | other

    def XOR(self, other, **k):
        return self.obj ^ other

    def plot(self, *a, **k):
        return empty_figure()

    def plot_as_entry_markers(self, *a, **k):
        return empty_figure()

    def plot_as_exit_markers(self, *a, **k):
        return empty_figure()

    def stats(self, *a, **k):
        return pd.Series({"Total": int(np.asarray(self.obj).sum())})


class OHLCVAccessor:
    def __init__(self, obj, column_names=None, freq=None):
        self.obj = obj

    def __call__(self, *a, **k):
        return self

    def plot(self, *a, **k):
        return empty_figure()

    def get_column(self, name):
        for c in self.obj.columns:
            if str(c).lower() == name.lower():
                return self.obj[c]
        return None

    @property
    def close(self):
        return self.get_column("close")


class _SubAccessor:
    """a sub-accessor (vbt.signals, vbt.returns, vbt.ohlcv): on an object the accessor of that object, on the class the
    accessor class itself, as vectorbt's CachedAccessor (pd.DataFrame.vbt.signals.empty_like(close))"""

    def __init__(self, accessor):
        self._accessor = accessor

    def __get__(self, obj, owner=None):
        return self._accessor if obj is None else self._accessor(obj._obj)


class VbtAccessor:
    def __init__(self, obj):
        self._obj = obj

    @property
    def obj(self):
        return self._obj

    # ------------------------------------------------------------------ sub-accessors
    signals = _SubAccessor(SignalsAccessor)
    returns = _SubAccessor(ReturnsAccessor)
    ohlcv = _SubAccessor(OHLCVAccessor)
    ohlc = ohlcv

    # ------------------------------------------------------------------ creation
    @classmethod
    def empty(cls, shape, fill_value=np.nan, **kwargs):
        """a Series (shape n or (n,)) or a DataFrame of shape filled with fill_value; kwargs go to the constructor"""
        if not isinstance(shape, tuple) or len(shape) == 1:
            return pd.Series(np.full(shape, fill_value), **kwargs)
        return pd.DataFrame(np.full(shape, fill_value), **kwargs)

    @classmethod
    def empty_like(cls, other, fill_value=np.nan, **kwargs):
        """empty() of other's shape, index and name / columns"""
        if isinstance(other, pd.Series):
            return cls.empty(other.shape, fill_value=fill_value, index=other.index, name=other.name, **kwargs)
        return cls.empty(other.shape, fill_value=fill_value, index=other.index, columns=other.columns, **kwargs)

    @property
    def px(self):
        return self

    @property
    def wrapper(self):
        from ._wrap import Wrapper
        o = self._obj
        cols = o.columns if isinstance(o, pd.DataFrame) else pd.Index([o.name])
        return Wrapper(o.index, cols, 2 if isinstance(o, pd.DataFrame) else 1,
                       name=getattr(o, "name", None))

    # ------------------------------------------------------------------ comparisons
    def crossed_above(self, other, wait=0, **k):
        a = _2d(self._obj).astype(float)
        return self._cross(a, other, True)

    def crossed_below(self, other, wait=0, **k):
        a = _2d(self._obj).astype(float)
        return self._cross(a, other, False)

    def _cross(self, a, other, above):
        b = _other(self._obj, other)
        cols = None
        if isinstance(other, pd.DataFrame) and a.shape[1] == 1 and b.shape[1] > 1:
            a = np.repeat(a, b.shape[1], axis=1)
            cols = other.columns
        res = _crossed(a, b, above)
        if cols is not None:
            return pd.DataFrame(res, index=self._obj.index, columns=cols)
        out = _like(self._obj, res)
        if isinstance(out, pd.Series) and isinstance(other, pd.Series) and other.name != self._obj.name:
            out.name = None
        return out

    # ------------------------------------------------------------------ shifts and windows
    def fshift(self, n=1, fill_value=np.nan, **k):
        out = self._obj.shift(n)
        return out if fill_value is np.nan or fill_value != fill_value else out.fillna(fill_value)

    def bshift(self, n=1, **k):
        return self._obj.shift(-n)

    def diff(self, n=1, **k):
        return self._obj.diff(n)

    def pct_change(self, n=1, **k):
        return self._obj.pct_change(n)

    def to_returns(self, **k):
        return self._obj.pct_change()

    def cumsum(self, **k):
        return self._obj.cumsum()

    def rolling_mean(self, window, minp=None, **k):
        from ._metrics import rolling_mean  # vectorbt's running-sum mean (rolling_mean_nb)
        o = self._obj
        out = rolling_mean(o.to_numpy(dtype=float), window, minp)
        if isinstance(o, pd.Series):
            return pd.Series(out, index=o.index, name=o.name)
        return pd.DataFrame(out, index=o.index, columns=o.columns)

    def rolling_std(self, window, minp=None, ddof=1, **k):
        return self._obj.rolling(window, min_periods=minp if minp is not None else window).std(ddof=ddof)

    def rolling_max(self, window, minp=None, **k):
        return self._obj.rolling(window, min_periods=minp if minp is not None else window).max()

    def rolling_min(self, window, minp=None, **k):
        return self._obj.rolling(window, min_periods=minp if minp is not None else window).min()

    def rolling_apply(self, window, func, *args, minp=None, **k):
        return self._obj.rolling(window, min_periods=minp if minp is not None else window).apply(
            lambda x: func(np.asarray(x), *args), raw=True)

    def rolling(self, *a, **k):
        return self._obj.rolling(*a, **k)

    def expanding_mean(self, minp=1, **k):
        return self._obj.expanding(min_periods=minp).mean()

    def expanding_max(self, minp=1, **k):
        return self._obj.expanding(min_periods=minp).max()

    def expanding_min(self, minp=1, **k):
        return self._obj.expanding(min_periods=minp).min()

    def ewm_mean(self, span, minp=0, adjust=True, **k):
        return self._obj.ewm(span=span, min_periods=minp, adjust=adjust).mean()

    def ewm_std(self, span, minp=0, adjust=True, ddof=1, **k):
        return self._obj.ewm(span=span, min_periods=minp, adjust=adjust).std(bias=ddof == 0)

    def ffill(self, **k):
        return self._obj.ffill()

    def fillna(self, value, **k):
        return self._obj.fillna(value)

    def max_drawdown(self, **k):
        v = self._obj
        return (v / v.cummax() - 1).min()

    def sharpe_ratio(self, **k):
        return ReturnsAccessor(self._obj).sharpe_ratio(**k)

    def argmax(self, **k):
        return self._obj.idxmax()

    def argmin(self, **k):
        return self._obj.idxmin()

    # ------------------------------------------------------------------ columns
    def tile(self, n, keys=None, axis=1, **k):
        o = self._obj
        df = o.to_frame() if isinstance(o, pd.Series) else o
        parts = [df] * n
        if keys is None:
            out = pd.concat(parts, axis=1)
            return out
        return pd.concat(parts, axis=1, keys=list(keys))

    def repeat(self, n, keys=None, axis=1, **k):
        o = self._obj
        df = o.to_frame() if isinstance(o, pd.Series) else o
        cols = []
        arrays = []
        for c in df.columns:
            for r in range(n):
                cols.append((c, keys[r]) if keys is not None else c)
                arrays.append(df[c].to_numpy())
        idx = pd.MultiIndex.from_tuples(cols) if keys is not None else pd.Index(cols)
        return pd.DataFrame(np.column_stack(arrays), index=df.index, columns=idx)

    def concat(self, *others, keys=None, **k):
        """as vectorbt: every object becomes a frame first (a Series one column named after it, widened to the
        columns of a wider frame among the objects), then the frames are put side by side with `keys` as the
        outermost column level; plain columns that are all 0 are renumbered"""
        objs = [self._obj] + [getattr(o, "_obj", o) for o in others]
        index = next((o.index for o in objs if isinstance(o, (pd.Series, pd.DataFrame))), None)
        wide = next((o.columns for o in objs if isinstance(o, pd.DataFrame) and o.shape[1] > 1), None)
        frames = []
        for o in objs:
            if isinstance(o, pd.DataFrame):
                frames.append(o)
                continue
            if isinstance(o, pd.Series):
                vals, ix, name = o.to_numpy(), o.index, (o.name if o.name is not None else 0)
            else:
                vals = np.asarray(o)
                ix = index if index is not None and vals.ndim >= 1 and len(vals) == len(index) else None
                if vals.ndim == 2:
                    frames.append(pd.DataFrame(vals, index=ix))
                    continue
                name = 0
            if wide is not None:
                frames.append(pd.DataFrame(np.repeat(np.asarray(vals).reshape(-1, 1), len(wide), axis=1), index=ix,
                                           columns=wide))
            else:
                frames.append(pd.DataFrame({name: vals}, index=ix))
        out = pd.concat(frames, axis=1, keys=keys)
        if not isinstance(out.columns, pd.MultiIndex) and len(out.columns) and all(c == 0 for c in out.columns):
            out.columns = pd.RangeIndex(len(out.columns))
        return out

    def _on_index(self, fn, axis=1, inplace=False):
        """as vectorbt's apply_on_index: fn on the columns (axis 1) or the index (axis 0); in place or on a copy"""
        o = self._obj
        if axis == 1 and isinstance(o, pd.Series):
            new = fn(pd.Index([o.name]))
            if inplace:
                o.name = new[0] if len(new) else o.name
                return None
            c = o.copy()
            c.name = new[0] if len(new) else o.name
            return c
        target = o if inplace else o.copy()
        if axis == 1:
            target.columns = fn(target.columns)
        else:
            target.index = fn(target.index)
        return None if inplace else target

    def unstack_to_df(self, index_levels=0, column_levels=1, symmetric=False, **k):
        o = self._obj
        if isinstance(o, pd.Series) and isinstance(o.index, pd.MultiIndex):
            return o.unstack(level=column_levels)
        return o.to_frame() if isinstance(o, pd.Series) else o

    def unstack_to_array(self, **k):
        return self.unstack_to_df(**k).to_numpy()

    def drop_levels(self, levels, axis=1, inplace=False, strict=True):
        """as vectorbt: an index with one level stays as it is; strict=False drops only the levels that exist and
        never the last one"""
        def fn(ix):
            if not isinstance(ix, pd.MultiIndex):
                return ix
            if strict:
                return ix.droplevel(levels)
            todo = set()
            for lv in ((levels,) if isinstance(levels, (int, str)) else levels):
                if lv in ix.names or (isinstance(lv, int) and (0 <= lv < ix.nlevels or lv == -1)):
                    todo.add(lv)
            return ix.droplevel(list(todo)) if len(todo) < ix.nlevels else ix
        return self._on_index(fn, axis, inplace)

    def rename_levels(self, name_dict, axis=1, inplace=False, strict=True):
        """as vectorbt: {old name: new name}; a name that is not a level raises unless strict=False"""
        def fn(ix):
            if not isinstance(name_dict, dict):
                return ix.rename(name_dict)
            for old, new in name_dict.items():
                if isinstance(ix, pd.MultiIndex) and old in ix.names:
                    ix = ix.rename(new, level=old)
                elif not isinstance(ix, pd.MultiIndex) and ix.name == old:
                    ix = ix.rename(new)
                elif strict:
                    raise KeyError(f"Level '{old}' not found")
            return ix
        return self._on_index(fn, axis, inplace)

    def stack_index(self, index, on_top=True, axis=1, inplace=False, **k):
        """as vectorbt: the levels side by side with its rules for repeated and redundant levels (_stack_indexes)"""
        from .indicators.factory import _stack_indexes

        def fn(ix):
            vals = index if isinstance(index, pd.Index) else pd.Index(list(index))
            return _stack_indexes(vals, ix) if on_top else _stack_indexes(ix, vals)
        return self._on_index(fn, axis, inplace)

    def select_levels(self, levels, **k):
        o = self._obj.copy()
        o.columns = o.columns.get_level_values(levels)
        return o

    def align_to(self, other, **k):
        return self._obj

    def broadcast_to(self, other, **k):
        if isinstance(other, pd.DataFrame) and isinstance(self._obj, pd.Series):
            return pd.DataFrame(np.repeat(self._obj.to_numpy()[:, None], other.shape[1], axis=1),
                                index=other.index, columns=other.columns)
        return self._obj

    # ------------------------------------------------------------------ splitters
    # Each splitter returns, per set, (frame, indexes): the frame holds one column block per range (row 0 = the
    # range's first bar, shorter ranges NaN-padded at the end; columns <split_idx, input column>), indexes the bar
    # labels of each range (named split_<k>). One set -> that pair, several sets -> a tuple of pairs. Ranges come
    # as in vectorbt: n picks round(linspace) of all candidate ranges, a length in (0, 1) is a share of the bars,
    # set_lens cut each range into sets with the rest after them (left_to_right) or before them.
    def rolling_split(self, n=None, window_len=None, min_len=1, set_lens=(), left_to_right=True, keys=None,
                      plot=False, **k):
        total = len(self._obj)
        if window_len is None and n is None:
            raise ValueError("At least n or window_len must be set")
        if window_len is None:
            window_len = total // n
        if 0 < window_len < 1:
            window_len = math.floor(window_len * total)
        window_len = int(window_len)
        starts = np.arange(total - window_len + 1)
        ends = np.arange(window_len - 1, total)
        return self._split_ranges(starts, ends, n, min_len, "window_len", set_lens, left_to_right, keys)

    def range_split(self, n=None, range_len=None, min_len=1, start_idxs=None, end_idxs=None, set_lens=(),
                    left_to_right=True, keys=None, plot=False, **k):
        index = self._obj.index
        total = len(index)
        if start_idxs is None and end_idxs is None:
            if range_len is None and n is None:
                raise ValueError("At least n, range_len, or start_idxs and end_idxs must be set")
            if range_len is None:
                range_len = total // n
            if 0 < range_len < 1:
                range_len = math.floor(range_len * total)
            range_len = int(range_len)
            starts = np.arange(total - range_len + 1)
            ends = np.arange(range_len - 1, total)
        elif start_idxs is None or end_idxs is None:
            raise ValueError("Both start_idxs and end_idxs must be set")
        else:
            starts, ends = (np.asarray([index.get_loc(x) for x in v]) if isinstance(v, pd.Index) else np.asarray(v)
                            for v in (start_idxs, end_idxs))
            starts, ends = np.broadcast_arrays(starts, ends)
        return self._split_ranges(starts, ends, n, min_len, "range_len", set_lens, left_to_right, keys)

    def expanding_split(self, n=None, min_len=1, set_lens=(), left_to_right=True, keys=None, plot=False, **k):
        total = len(self._obj)
        return self._split_ranges(np.zeros(total, dtype=int), np.arange(total), n, min_len, "window_len", set_lens,
                                  left_to_right, keys)

    def split(self, splitter, keys=None, plot=False, **k):
        """any splitter whose split(x) yields per range a tuple of position arrays, one per set (scikit-learn's
        yield (train, test))"""
        positions = pd.Series(np.arange(len(self._obj)), index=self._obj.index)
        return self._split_frames([tuple(np.asarray(s) for s in sets) for sets in splitter.split(positions, **k)],
                                  keys)

    def _split_ranges(self, starts, ends, n, min_len, len_name, set_lens, left_to_right, keys):
        starts, ends = np.asarray(starts), np.asarray(ends)
        keep = ends - starts + 1 >= min_len
        if not keep.any():
            raise ValueError(f"There are no ranges that meet {len_name}>={min_len}")
        starts, ends = starts[keep], ends[keep]
        if n is not None:
            if n > len(starts):
                raise ValueError(f"n cannot be bigger than the maximum number of ranges {len(starts)}")
            pick = np.round(np.linspace(0, len(starts) - 1, n)).astype(int)
            starts, ends = starts[pick], ends[pick]
        ranges = []
        for i, (a, b) in enumerate(zip(starts, ends)):
            length = b - a + 1
            if len(set_lens) == 0:
                ranges.append((np.arange(a, b + 1),))
                continue
            lens_i = set_lens[i] if isinstance(set_lens[0], (list, tuple, np.ndarray)) else set_lens
            l2r = left_to_right[i] if isinstance(left_to_right, (list, tuple, np.ndarray)) else left_to_right
            lens = []
            for j, x in enumerate(lens_i):
                x = math.floor(x * length) if 0 < x < 1 else x
                if x == 0:
                    raise ValueError(f"Set {j} in the range {i} is empty")
                lens.append(int(x))
            if sum(lens) >= length:
                raise ValueError(f"Range of length {length} too short to split into {len(lens_i) + 1} sets")
            lens = lens + [length - sum(lens)] if l2r else [length - sum(lens)] + lens
            cuts = np.cumsum([0] + lens)
            ranges.append(tuple(np.arange(a + cuts[j], a + cuts[j + 1]) for j in range(len(lens))))
        return self._split_frames(ranges, keys)

    def _split_frames(self, ranges, keys):
        if not ranges:
            raise ValueError("No splits were generated")
        o = self._obj
        if keys is not None and not isinstance(keys, pd.Index):
            keys = pd.Index(keys)
        ncols = 1 if isinstance(o, pd.Series) else o.shape[1]
        out = []
        for per_range in zip(*ranges):
            frames, indexes = [], []
            for kk, pos in enumerate(per_range):
                frames.append(o.iloc[pos].reset_index(drop=True))
                indexes.append(pd.Index(o.index[pos], name=keys[kk] if keys is not None else f"split_{kk}"))
            df = pd.concat(frames, axis=1).reset_index(drop=True)
            top = keys if keys is not None else pd.Index(np.arange(len(indexes)), name="split_idx")
            df.columns = _stack_indexes(top.repeat(ncols), df.columns)
            out.append((df, indexes))
        return out[0] if len(out) == 1 else tuple(out)

    # ------------------------------------------------------------------ figures
    def plot(self, *a, **k):
        return empty_figure(self._obj if isinstance(self._obj, pd.Series) else self._obj.iloc[:, 0])

    def heatmap(self, *a, **k):
        return empty_figure()

    def ts_heatmap(self, *a, **k):
        return empty_figure()

    def scatterplot(self, *a, **k):
        return empty_figure()

    def histplot(self, *a, **k):
        return empty_figure()

    def boxplot(self, *a, **k):
        return empty_figure()

    def barplot(self, *a, **k):
        return empty_figure()

    def lineplot(self, *a, **k):
        return empty_figure()

    def volume(self, *a, **k):
        return empty_figure()

    def overlay_with_heatmap(self, *a, **k):
        return empty_figure()

    def plot_against(self, *a, **k):
        return empty_figure()

    def stats(self, *a, **k):
        return self._obj.describe()

    def describe(self, *a, **k):
        return self._obj.describe()

    def __call__(self, *a, **k):
        return self


class _SeriesSignals(SignalsAccessor):
    _series = True


class _FrameSignals(SignalsAccessor):
    _series = False


class SeriesVbtAccessor(VbtAccessor):
    """pd.Series.vbt"""
    signals = _SubAccessor(_SeriesSignals)


class FrameVbtAccessor(VbtAccessor):
    """pd.DataFrame.vbt"""
    signals = _SubAccessor(_FrameSignals)


def register():
    for cls in (pd.Series, pd.DataFrame):
        if "vbt" in getattr(cls, "_accessors", set()):
            continue
        pd.api.extensions.register_series_accessor("vbt")(SeriesVbtAccessor) if cls is pd.Series else \
            pd.api.extensions.register_dataframe_accessor("vbt")(FrameVbtAccessor)
