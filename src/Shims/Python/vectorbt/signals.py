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
"""Random signals as vectorbt draws them: vbt.RAND / RANDX / RANDNX / RPROB / RPROBX / RPROBNX, the signals
accessor's generate_random* and Portfolio.from_random_signals.

vectorbt draws in numba-compiled functions from numba's own generator (np.random inside njit), not from numpy's
global one. numba seeds it like numpy's legacy RandomState (MT19937 init_genrand with the seed as uint32) and draws
uniform, randint (masked rejection, nothing drawn for a single value), shuffle / permutation and choice without
replacement (a permutation of the population) the same way, so one legacy RandomState here gives the original's
numbers; the generators follow vectorbt.signals.nb step by step (the order of the draws decides the signals).
vbt.utils.random_.set_seed seeds it too, as vectorbt's set_seed seeds numba."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

_RS = np.random.RandomState()  # numba's generator: seeded from the OS until a seed is set


def seed(value) -> None:
    """numba's np.random.seed (the seed taken as uint32)"""
    _RS.seed(int(value) & 0xFFFFFFFF)


def _uniform() -> float:
    return _RS.uniform(0.0, 1.0)


def _randint(low, high) -> int:
    if high - low == 1:  # a single possible value draws nothing
        return int(low)
    return int(_RS.randint(low, high, dtype=np.int64))


def _flex(a, i, col, flex_2d):
    """vectorbt's flex_select_auto_nb: a scalar, a row or column vector or a 2-D array, length-1 axes repeated"""
    if a.ndim == 0:
        return a.item()
    if a.ndim == 1:
        if flex_2d:
            return a[0 if a.shape[0] == 1 else col]
        return a[0 if a.shape[0] == 1 else i]
    return a[0 if a.shape[0] == 1 else i, 0 if a.shape[1] == 1 else col]


# ---------------------------------------------------------------------------------------------- choice functions
def _rand_choice(from_i, to_i, col, n):
    """rand_choice_nb: min(range, n) distinct bars of the range (a permutation of it, drawn even for 0 bars)"""
    size = min(to_i - from_i, int(_flex(np.asarray(n), 0, col, True)))
    return from_i + _RS.permutation(to_i - from_i)[:size]


def _rand_by_prob_choice(from_i, to_i, col, prob, pick_first, flex_2d):
    """rand_by_prob_choice_nb: each bar of the range with its probability (one uniform draw per bar)"""
    out = []
    for i in range(from_i, to_i):
        if _uniform() < _flex(prob, i, col, flex_2d):
            out.append(i)
            if pick_first:
                break
    return np.asarray(out, dtype=np.int64)


# ---------------------------------------------------------------------------------------------- generators
def _generate(shape, pick_first, choice, *args):
    """generate_nb"""
    out = np.full(shape, False)
    for col in range(shape[1]):
        idxs = choice(0, shape[0], col, *args)
        if len(idxs) == 0:
            continue
        if pick_first:
            if idxs[0] < 0 or idxs[0] >= shape[0]:
                raise ValueError("First returned index is out of bounds")
            out[idxs[0], col] = True
        else:
            if np.any(idxs < 0) or np.any(idxs >= shape[0]):
                raise ValueError("Returned indices are out of bounds")
            out[idxs, col] = True
    return out


def _generate_ex(entries, wait, until_next, skip_until_exit, pick_first, choice, *args):
    """generate_ex_nb: per entry, exits chosen from wait bars after it up to the next entry (until_next) or the end"""
    exits = np.full_like(entries, False)
    for col in range(entries.shape[1]):
        entry_idxs = np.flatnonzero(entries[:, col])
        last_exit_i = -1
        for k in range(entry_idxs.shape[0]):
            if skip_until_exit and entry_idxs[k] <= last_exit_i:
                continue
            from_i = entry_idxs[k] + wait
            to_i = entry_idxs[k + 1] if k < entry_idxs.shape[0] - 1 and until_next else entries.shape[0]
            if to_i > from_i:
                idxs = choice(from_i, to_i, col, *args)
                if len(idxs) == 0:
                    continue
                if pick_first:
                    if idxs[0] < from_i or idxs[0] >= to_i:
                        raise ValueError("First returned index is out of bounds")
                    exits[idxs[0], col] = True
                    last_exit_i = idxs[0]
                else:
                    if np.any(idxs < from_i) or np.any(idxs >= to_i):
                        raise ValueError("Returned indices are out of bounds")
                    exits[idxs, col] = True
                    last_exit_i = idxs[-1]
    return exits


def _generate_enex(shape, entry_wait, exit_wait, entry_pick_first, exit_pick_first, entry_choice, entry_args,
                   exit_choice, exit_args):
    """generate_enex_nb: entries and exits chosen in turn, each from wait bars after the previous signal"""
    entries = np.full(shape, False)
    exits = np.full(shape, False)
    if entry_wait == 0 and exit_wait == 0:
        raise ValueError("entry_wait and exit_wait cannot be both 0")
    for col in range(shape[1]):
        prev_prev_i, prev_i, k = -2, -1, 0
        while True:
            to_i = shape[0]
            if k % 2 == 0:
                from_i = 0 if k == 0 else prev_i + entry_wait
                if from_i >= to_i:
                    break
                idxs = entry_choice(from_i, to_i, col, *entry_args)
                a, pick_first = entries, entry_pick_first
            else:
                from_i = prev_i + exit_wait
                if from_i >= to_i:
                    break
                idxs = exit_choice(from_i, to_i, col, *exit_args)
                a, pick_first = exits, exit_pick_first
            if len(idxs) == 0:
                break
            first_i = idxs[0]
            if first_i == prev_i == prev_prev_i:
                raise ValueError("Infinite loop detected")
            if first_i < from_i:
                raise ValueError("First index is out of bounds")
            if pick_first:
                if first_i >= to_i:
                    raise ValueError("First index is out of bounds")
                a[first_i, col] = True
                prev_prev_i, prev_i = prev_i, first_i
            else:
                if idxs[-1] >= to_i:
                    raise ValueError("Last index is out of bounds")
                a[idxs, col] = True
                prev_prev_i, prev_i = prev_i, idxs[-1]
            k += 1
    return entries, exits


def _uniform_summing_to_one(n):
    """uniform_summing_to_one_nb: n gaps of n - 1 sorted uniform draws in [0, 1]"""
    r = np.empty(n + 1, dtype=np.float64)
    r[0], r[1] = 0.0, 1.0
    for j in range(2, n + 1):
        r[j] = _uniform()
    r = np.sort(r)
    return r[1:] - r[:-1]


def _rescale_float_to_int(floats, int_range, total):
    """rescale_float_to_int_nb: floored to the range, the rest spread one by one on randomly chosen elements"""
    ints = np.floor((int_range[1] - int_range[0]) * (floats - 0.0) / (1.0 - 0.0) + int_range[0])
    for _ in range(int(total - ints.sum())):
        ints[_randint(0, len(ints))] += 1
    return ints


def generate_rand(shape, n, seed_=None):
    """generate_rand_nb: n distinct bars per column"""
    if seed_ is not None:
        seed(seed_)
    return _generate(shape, False, _rand_choice, n)


def generate_rand_by_prob(shape, prob, pick_first, flex_2d, seed_=None):
    """generate_rand_by_prob_nb"""
    if seed_ is not None:
        seed(seed_)
    return _generate(shape, pick_first, _rand_by_prob_choice, np.asarray(prob, dtype=float), pick_first, flex_2d)


def generate_rand_ex(entries, wait, until_next, skip_until_exit, seed_=None):
    """generate_rand_ex_nb: one exit per entry"""
    if seed_ is not None:
        seed(seed_)
    return _generate_ex(entries, wait, until_next, skip_until_exit, True, _rand_choice, 1)


def generate_rand_ex_by_prob(entries, prob, wait, until_next, skip_until_exit, flex_2d, seed_=None):
    """generate_rand_ex_by_prob_nb"""
    if seed_ is not None:
        seed(seed_)
    return _generate_ex(entries, wait, until_next, skip_until_exit, True, _rand_by_prob_choice,
                        np.asarray(prob, dtype=float), True, flex_2d)


def generate_rand_enex(shape, n, entry_wait, exit_wait, seed_=None):
    """generate_rand_enex_nb: n entries and n exits per column"""
    if seed_ is not None:
        seed(seed_)
    entries = np.full(shape, False)
    exits = np.full(shape, False)
    if entry_wait == 0 and exit_wait == 0:
        raise ValueError("entry_wait and exit_wait cannot be both 0")
    ns = np.asarray(n)
    if entry_wait == 1 and exit_wait == 1:
        both = generate_rand(shape, ns * 2)
        for col in range(shape[1]):
            idxs = np.flatnonzero(both[:, col])
            entries[idxs[0::2], col] = True
            exits[idxs[1::2], col] = True
        return entries, exits
    for col in range(shape[1]):
        n_col = int(_flex(ns, 0, col, True))
        if n_col == 1:
            entries[_randint(0, shape[0] - exit_wait), col] = True
            continue
        min_range = entry_wait + exit_wait
        min_total_range = min_range * (n_col - 1)
        if shape[0] < min_total_range + exit_wait + 1:
            raise ValueError("Cannot take a larger sample than population")
        max_free_space = shape[0] - min_total_range - 1
        free_space = min(max_free_space, 3 * shape[0] // (n_col + 1)) - exit_wait
        spaces = _rescale_float_to_int(_uniform_summing_to_one(6), (0, free_space), free_space)
        first_idx = spaces[0]
        last_idx = shape[0] - np.sum(spaces[-2:]) - exit_wait - 1
        total_range = last_idx - first_idx
        max_range = total_range - (n_col - 2) * min_range
        ranges = _rescale_float_to_int(_uniform_summing_to_one(n_col - 1), (min_range, max_range), total_range)
        idxs = np.empty(n_col, dtype=np.int64)
        idxs[0] = first_idx
        idxs[1:] = ranges
        entries[np.cumsum(idxs), col] = True
    for col in range(shape[1]):
        idxs = np.flatnonzero(entries[:, col])
        for k in range(len(idxs)):
            entry_i = idxs[k] + exit_wait
            exit_i = idxs[k + 1] - entry_wait if k < len(idxs) - 1 else shape[0] - 1
            exits[entry_i + _randint(0, exit_i - entry_i + 1), col] = True
    return entries, exits


def generate_rand_enex_by_prob(shape, entry_prob, exit_prob, entry_wait, exit_wait, entry_pick_first,
                               exit_pick_first, flex_2d, seed_=None):
    """generate_rand_enex_by_prob_nb"""
    if seed_ is not None:
        seed(seed_)
    ep, xp = np.asarray(entry_prob, dtype=float), np.asarray(exit_prob, dtype=float)
    return _generate_enex(shape, entry_wait, exit_wait, entry_pick_first, exit_pick_first,
                          _rand_by_prob_choice, (ep, entry_pick_first, flex_2d),
                          _rand_by_prob_choice, (xp, exit_pick_first, flex_2d))


# ---------------------------------------------------------------------------------------------- generator classes
def _param_label(v, k):
    """vectorbt's index_from_values: a scalar as itself, an array of one value as that value, else array_<k>"""
    a = np.asarray(v)
    if a.ndim == 0:
        return v
    if a.size and np.all(a == a.flat[0]):
        return a.flat[0]
    return f"array_{k}"


def _values(v):
    """a parameter as its list of values: a list or tuple is several values, a scalar or an array one"""
    return list(v) if isinstance(v, (list, tuple)) else [v]


def _to_2d(obj):
    a = np.asarray(obj.to_numpy(), dtype=bool)
    return a[:, None] if a.ndim == 1 else a


class _SignalResult:
    """the result of a generator run: entries / exits and the parameter values per run"""

    def __init__(self, **outputs):
        self.__dict__.update(outputs)


class _Generator:
    """vectorbt's SignalFactory generators as they are run: run(...) draws per parameter combination in order after
    set_seed(seed), the columns are the parameter levels stacked on the input columns (redundant levels dropped)"""
    short_name = ""
    param_names: tuple = ()
    per_column: tuple = ()  # parameters broadcast per column (flex_col_param_config); the others per element
    has_input = False       # entries as the input (exit generators)
    defaults: dict = {}

    @staticmethod
    def _apply(shape, flex_2d, entries, opts, **params):
        raise NotImplementedError

    @classmethod
    def run(cls, *args, input_shape=None, input_index=None, input_columns=None, seed=None, param_product=False,
            short_name=None, hide_params=None, **kwargs):
        from .indicators.factory import _stack_indexes
        from .utils.random_ import set_seed
        args = list(args)
        obj = None
        if cls.has_input:
            obj = args.pop(0) if args else kwargs.pop("entries")
            if not isinstance(obj, (pd.Series, pd.DataFrame)):
                a = np.asarray(obj)
                obj = pd.Series(a) if a.ndim == 1 else pd.DataFrame(a)
            input_shape, input_index = obj.shape, obj.index
            input_columns = obj.columns if isinstance(obj, pd.DataFrame) else pd.Index([obj.name])
        params = {}
        for p in cls.param_names:
            if args:
                params[p] = args.pop(0)
            elif p in kwargs:
                params[p] = kwargs.pop(p)
            elif p in cls.defaults:
                params[p] = cls.defaults[p]
            else:
                raise TypeError(f"run() missing required param '{p}'")
        opts = {**{k: v for k, v in cls.defaults.items() if k not in cls.param_names}, **kwargs}
        if input_shape is None:
            raise ValueError("input_shape is required")
        if not isinstance(input_shape, tuple):
            input_shape = (input_shape,)
        shape_2d = input_shape if len(input_shape) > 1 else (input_shape[0], 1)
        index = pd.RangeIndex(shape_2d[0]) if input_index is None else pd.Index(input_index)
        in_cols = pd.RangeIndex(shape_2d[1]) if input_columns is None else pd.Index(input_columns)
        lists = [_values(params[p]) for p in cls.param_names]
        if param_product:
            combos = list(itertools.product(*lists))
        elif lists:
            m = max(len(v) for v in lists)
            for p, v in zip(cls.param_names, lists):
                if len(v) not in (1, m):
                    raise ValueError(f"param {p}: {len(v)} values, others have {m}")
            combos = list(zip(*[v * m if len(v) == 1 else v for v in lists]))
        else:
            combos = [()]
        if seed is not None:
            set_seed(seed)
        flex_2d = len(input_shape) == 2
        outs = {}
        for combo in combos:
            res = cls._apply(shape_2d, flex_2d, None if obj is None else _to_2d(obj), opts,
                             **dict(zip(cls.param_names, combo)))
            for name, a in res.items():
                outs.setdefault(name, []).append(a)
        shown = [p for p in cls.param_names if p not in (hide_params or [])]
        sn = short_name or cls.short_name
        arrays = []
        for p in shown:
            j = cls.param_names.index(p)
            lab = []
            for k, combo in enumerate(combos):
                if p in cls.per_column:
                    lab.extend(_param_label(x, k) for x in np.broadcast_to(np.asarray(combo[j]), (shape_2d[1],)))
                else:
                    lab.extend([_param_label(combo[j], k)] * shape_2d[1])
            arrays.append(lab)
        tiled = [c for _ in combos for c in in_cols]
        if arrays:
            if isinstance(in_cols, pd.MultiIndex):
                rest = [[t[j] for t in tiled] for j in range(in_cols.nlevels)]
                names = [f"{sn}_{p}" for p in shown] + list(in_cols.names)
            else:
                rest, names = [tiled], [f"{sn}_{p}" for p in shown] + [in_cols.name]
            columns = _stack_indexes(pd.MultiIndex.from_arrays(arrays + rest, names=names))
        else:
            columns = in_cols
        series = len(input_shape) == 1 and len(columns) == 1
        result = {}
        for name, parts in outs.items():
            a = np.concatenate(parts, axis=1)
            result[name] = pd.Series(a[:, 0], index=index, name=columns[0]) if series else \
                pd.DataFrame(a, index=index, columns=columns)
        for k, p in enumerate(cls.param_names):
            result[p] = [c[k] for c in combos]
        return _SignalResult(**result)


class RAND(_Generator):
    short_name, param_names, per_column = "rand", ("n",), ("n",)

    @staticmethod
    def _apply(shape, flex_2d, entries, opts, n):
        return {"entries": generate_rand(shape, np.broadcast_to(np.asarray(n, dtype=np.int64), shape[1]))}


class RANDX(_Generator):
    short_name, has_input = "randx", True
    defaults = {"wait": 1, "until_next": True, "skip_until_exit": False}

    @staticmethod
    def _apply(shape, flex_2d, entries, opts):
        return {"exits": generate_rand_ex(entries, opts["wait"], opts["until_next"], opts["skip_until_exit"])}


class RANDNX(_Generator):
    short_name, param_names, per_column = "randnx", ("n",), ("n",)
    defaults = {"entry_wait": 1, "exit_wait": 1}

    @staticmethod
    def _apply(shape, flex_2d, entries, opts, n):
        en, ex = generate_rand_enex(shape, np.broadcast_to(np.asarray(n, dtype=np.int64), shape[1]),
                                    opts["entry_wait"], opts["exit_wait"])
        return {"entries": en, "exits": ex}


class RPROB(_Generator):
    short_name, param_names = "rprob", ("prob",)
    defaults = {"pick_first": False}

    @staticmethod
    def _apply(shape, flex_2d, entries, opts, prob):
        return {"entries": generate_rand_by_prob(shape, prob, opts["pick_first"], flex_2d)}


class RPROBX(_Generator):
    short_name, param_names, has_input = "rprobx", ("prob",), True
    defaults = {"wait": 1, "until_next": True, "skip_until_exit": False}

    @staticmethod
    def _apply(shape, flex_2d, entries, opts, prob):
        return {"exits": generate_rand_ex_by_prob(entries, prob, opts["wait"], opts["until_next"],
                                                  opts["skip_until_exit"], flex_2d)}


class RPROBNX(_Generator):
    short_name, param_names = "rprobnx", ("entry_prob", "exit_prob")
    defaults = {"entry_wait": 1, "exit_wait": 1, "entry_pick_first": True, "exit_pick_first": True}

    @staticmethod
    def _apply(shape, flex_2d, entries, opts, entry_prob, exit_prob):
        en, ex = generate_rand_enex_by_prob(shape, entry_prob, exit_prob, opts["entry_wait"], opts["exit_wait"],
                                            opts["entry_pick_first"], opts["exit_pick_first"], flex_2d)
        return {"entries": en, "exits": ex}
