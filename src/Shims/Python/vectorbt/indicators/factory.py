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
"""Indicators the vectorbt way: Indicator.run(inputs, params) computes the outputs for every parameter combination
(lists of values are combined element-wise, run_combs / param_product build combinations) and puts them side by
side as columns, labelled by the parameter values that were passed (level names <short_name>_<param>). An output
is an attribute; <output>_above / _below / _crossed_above / _crossed_below / _equal compare it.

IndicatorFactory(...).from_apply_func(f) / from_custom_func(f) build such an indicator from a function of 2-D
arrays; IndicatorFactory.from_talib / from_pandas_ta / from_ta wrap those libraries (QuantroLean's own shims)."""
from __future__ import annotations

import inspect
import itertools

import numpy as np
import pandas as pd

from .._plotting import empty_figure

_UNSET = object()
# options of Indicator.run that from_apply_func / from_custom_func also take, as defaults of run
_RUN_OPTS = {"short_name": None, "hide_params": None, "hide_default": True, "param_product": False,
             "per_column": False}
# index and columns of the inputs of the indicator being run, for apply functions with keep_pd
_FRAME = {"index": None, "columns": None}


def _input_frame(x, name_hint):
    if isinstance(x, pd.DataFrame):
        return x, True
    if isinstance(x, pd.Series):
        return x.to_frame(name=x.name if x.name is not None else None), False
    a = np.asarray(x, dtype=float)
    if a.ndim == 1:
        return pd.DataFrame(a[:, None]), False
    return pd.DataFrame(a), True


def _as_list(v):
    if isinstance(v, (list, tuple, np.ndarray, pd.Index, range)) and not isinstance(v, str):
        return list(v)
    return [v]


class Indicator:
    """the result of run(): outputs as attributes, the parameter values per column"""
    _short_name = "custom"
    _input_names: tuple = ()
    _param_names: tuple = ()
    _output_names: tuple = ()
    _defaults: dict = {}
    _run_defaults: dict = {}
    _compute = None

    def __init__(self, wrapper_index, columns, outputs: dict, inputs: dict, params: dict, ndim, name):
        self.index = wrapper_index
        self.columns = columns
        self._outputs = outputs
        self._inputs = inputs
        self._params = params
        self._ndim = ndim
        self._name = name
        self.short_name = type(self)._short_name

    # ------------------------------------------------------------------ run
    @classmethod
    def run(cls, *args, short_name=_UNSET, hide_params=_UNSET, hide_default=_UNSET, param_product=_UNSET,
            per_column=_UNSET, **kwargs):
        # an option not passed here takes the value given to from_apply_func / from_custom_func, else the default
        opts = {**_RUN_OPTS, **cls._run_defaults}
        short_name = opts["short_name"] if short_name is _UNSET else short_name
        hide_params = opts["hide_params"] if hide_params is _UNSET else hide_params
        hide_default = opts["hide_default"] if hide_default is _UNSET else hide_default
        param_product = opts["param_product"] if param_product is _UNSET else param_product
        per_column = opts["per_column"] if per_column is _UNSET else per_column
        args = list(args)
        inputs = {}
        for name in cls._input_names:
            if args:
                inputs[name] = args.pop(0)
            elif name in kwargs:
                inputs[name] = kwargs.pop(name)
            else:
                raise TypeError(f"run() missing required input '{name}'")
        passed = {}
        for name in cls._param_names:
            if args:
                passed[name] = args.pop(0)
            elif name in kwargs:
                passed[name] = kwargs.pop(name)
        params = {p: passed.get(p, cls._defaults.get(p)) for p in cls._param_names}
        missing = [p for p in cls._param_names if params[p] is None and p not in cls._defaults]
        if missing:
            raise TypeError(f"run() missing required param '{missing[0]}'")
        return cls._build(inputs, params, passed, short_name or cls._short_name, param_product,
                          hide_params or [], hide_default, kwargs)

    @classmethod
    def run_combs(cls, *args, r=2, param_product=False, comb_func=itertools.combinations, short_names=None,
                  speedup=False, **kwargs):
        """r indicators whose parameters are the r-combinations of the given values"""
        args = list(args)
        inputs = [args.pop(0) if args else kwargs.pop(n) for n in cls._input_names]
        pvals = {}
        for name in cls._param_names:
            if args:
                pvals[name] = args.pop(0)
            elif name in kwargs:
                pvals[name] = kwargs.pop(name)
        if param_product:
            grid = list(itertools.product(*[_as_list(v) for v in pvals.values()]))
        else:
            lens = [len(_as_list(v)) for v in pvals.values()]
            n = max(lens) if lens else 1
            grid = list(zip(*[(_as_list(v) * n)[:n] if len(_as_list(v)) == 1 else _as_list(v)
                              for v in pvals.values()]))
        combs = list(comb_func(grid, r))
        names = short_names or [f"{cls._short_name}_{k + 1}" for k in range(r)]
        out = []
        for k in range(r):
            kw = {p: [c[k][j] for c in combs] for j, p in enumerate(pvals)}
            out.append(cls.run(*inputs, short_name=names[k], **kw, **kwargs))
        return tuple(out)

    @classmethod
    def _build(cls, inputs, params, passed, short_name, param_product, hide_params, hide_default, kwargs):
        frames = {k: _input_frame(v, k) for k, v in inputs.items()}
        first = next(iter(frames.values()))[0] if frames else None
        any_df = any(isdf for _, isdf in frames.values())
        in_cols = first.columns if first is not None else pd.RangeIndex(1)
        lists = {p: _as_list(v) for p, v in params.items()}
        if param_product:
            combos = list(itertools.product(*lists.values())) if lists else [()]
        else:
            n = max([len(v) for v in lists.values()], default=1)
            for p, v in lists.items():
                if len(v) not in (1, n):
                    raise ValueError(f"param {p}: {len(v)} values, others have {n}")
            combos = list(zip(*[(v * n if len(v) == 1 else v) for v in lists.values()])) if lists else [()]
        index = first.index if first is not None else None
        outs = {o: [] for o in cls._output_names}
        for combo in combos:
            pv = dict(zip(params.keys(), combo))
            _FRAME["index"], _FRAME["columns"] = index, in_cols    # again each time: an inner run may change it
            res = cls._compute(**{k: f.to_numpy(dtype=float) for k, (f, _) in frames.items()}, **pv, **kwargs)
            if not isinstance(res, tuple):
                res = (res,)
            for o, a in zip(cls._output_names, res):
                a = np.asarray(a)
                outs[o].append(a if a.ndim == 2 else a[:, None])
        shown = [p for p in params if (p in passed or not hide_default) and p not in hide_params]
        tuples = []
        for combo in combos:
            pv = dict(zip(params.keys(), combo))
            for c in in_cols:
                tuples.append(tuple(pv[p] for p in shown) + (c,))
        level_names = [f"{short_name}_{p}" for p in shown] + [in_cols.name]
        ncol = len(tuples)
        sr_name = None
        if not any_df and ncol == 1:
            ndim = 1
            t = tuples[0]
            shown_vals = t[:-1]
            names = {v.name for v in inputs.values() if isinstance(v, pd.Series)}
            in_name = t[-1] if (len(names) == 1 and first.columns[0] is not None and
                                not isinstance(first.columns, pd.RangeIndex)) else None
            if shown_vals:
                sr_name = tuple(_np_scalar(v) for v in shown_vals) + ((in_name,) if in_name is not None else ())
                if len(sr_name) == 1:
                    sr_name = sr_name[0]
            else:
                sr_name = in_name
            columns = pd.Index([sr_name])
        else:
            ndim = 2
            if not shown:
                columns = in_cols
            else:
                # the parameter levels stacked on the input columns, then vectorbt's redundant levels dropped
                # (index_fns.stack_indexes): an unnamed input level of one value (more than one column) or of the
                # range 0..n-1 (a NumPy input) goes, so MA.run(<2-D array>, 27).ma has the levels (window, ewm)
                arrays = [[_np_scalar(t[j]) for t in tuples] for j in range(len(shown))]
                if isinstance(in_cols, pd.MultiIndex):
                    rest = [[t[-1][j] for t in tuples] for j in range(in_cols.nlevels)]
                    names = level_names[:-1] + list(in_cols.names)
                else:
                    rest = [[t[-1] for t in tuples]]
                    names = level_names
                columns = _stack_indexes(pd.MultiIndex.from_arrays(arrays + rest, names=names))
        outputs = {o: np.concatenate(v, axis=1) for o, v in outs.items()}
        param_cols = {p: [_np_scalar(c[j]) for c in combos for _ in in_cols] for j, p in enumerate(params)}
        obj = cls(index, columns, outputs, {k: f for k, (f, _) in frames.items()}, param_cols, ndim, sr_name)
        obj.short_name = short_name
        return obj

    # ------------------------------------------------------------------ access
    def _wrap(self, a, name=None):
        if self._ndim == 1:
            return pd.Series(a[:, 0], index=self.index, name=self._name)
        return pd.DataFrame(a, index=self.index, columns=self.columns)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        outs = self.__dict__.get("_outputs", {})
        if name in outs:
            return self._wrap(outs[name])
        ins = self.__dict__.get("_inputs", {})
        if name in ins:
            return self._wrap(ins[name].to_numpy(dtype=float)[:, self._input_map()])
        params = self.__dict__.get("_params", {})
        if name in params:
            v = params[name]
            return v[0] if self._ndim == 1 else pd.Series(v, index=self.columns)
        if name.endswith("_list") and name[:-5] in params:
            return list(params[name[:-5]])
        for suffix, op in _COMPARE.items():
            if name.endswith(suffix):
                base = name[: -len(suffix)]
                if base in outs or base in ins:
                    return lambda other, *a, crossover=False, **k: self._compare(base, other, op, k)
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def _compare(self, base, other, op, kwargs):
        mine = getattr(self, base)
        if isinstance(other, Indicator):
            other = getattr(other, other._output_names[0])
        a = mine.to_numpy(dtype=float)
        a = a[:, None] if a.ndim == 1 else a
        if isinstance(other, (pd.Series, pd.DataFrame)):
            b = other.to_numpy(dtype=float)
            b = b[:, None] if b.ndim == 1 else b
            cols = self.columns
            if isinstance(other, pd.DataFrame) and b.shape[1] != a.shape[1]:
                if a.shape[1] == 1:
                    a = np.repeat(a, b.shape[1], axis=1)
                    cols = other.columns
                elif b.shape[1] == 1:
                    b = np.repeat(b, a.shape[1], axis=1)
                else:
                    pos = _align_to_level(cols, other.columns)
                    if pos is not None:
                        b = b[:, pos]
                        cols = _stack_indexes(cols, other.columns[pos])
            elif isinstance(other, pd.DataFrame) and self._ndim == 2 and not cols.equals(other.columns):
                cols = _combine_columns(cols, other.columns)
            elif isinstance(other, pd.DataFrame) and self._ndim == 1:
                cols = other.columns
        else:
            b = np.asarray(other, dtype=float)
            cols = self.columns
        res = op(a, b, kwargs)
        if res.shape[1] == 1 and self._ndim == 1 and not isinstance(other, pd.DataFrame):
            name = self._name
            if isinstance(other, pd.Series) and other.name != self._name:
                name = None
            return pd.Series(res[:, 0], index=self.index, name=name)
        return pd.DataFrame(res, index=self.index, columns=cols)

    # ------------------------------------------------------------------ indexing
    def _input_map(self):
        """the input column of each output column (the inputs repeat once per parameter combination)"""
        m = self.__dict__.get("_in_map")
        if m is None:
            ins = self.__dict__.get("_inputs", {})
            k = max(len(next(iter(ins.values())).columns), 1) if ins else 1
            m = np.arange(len(self.columns)) % k
        return m

    def _indexing(self, pd_func):
        """vectorbt's indexing (ArrayWrapper.indexing_func_meta): pd_func runs on a frame of row positions and one of
        column positions shaped like the outputs; what it selects is selected from outputs, inputs and parameters"""
        index, columns = self.index, self.columns
        n_rows, n_cols = len(index), len(columns)
        if self._ndim == 1:
            im = pd_func(pd.Series(np.arange(n_rows), index=index, name=self._name))
        else:
            im = pd_func(pd.DataFrame(np.broadcast_to(np.arange(n_rows)[:, None], (n_rows, n_cols)), index=index,
                                      columns=columns))
        if not isinstance(im, (pd.Series, pd.DataFrame)):
            raise pd.errors.IndexingError("Selection of a scalar is not allowed")
        if self._ndim == 1:
            rows, cols = im.to_numpy(), 0
        else:
            cm = pd_func(pd.DataFrame(np.broadcast_to(np.arange(n_cols), (n_rows, n_cols)), index=index,
                                      columns=columns))
            if isinstance(im, pd.DataFrame):
                rows, cols = im.to_numpy()[:, 0], cm.to_numpy()[0]
            else:
                one_col = bool(np.all(cm.to_numpy() == cm.to_numpy().item(0)))
                one_idx = bool(np.all(im.to_numpy() == im.to_numpy().item(0)))
                if one_col and one_idx:
                    raise pd.errors.IndexingError("Must select at least two unique indices in one of both axes")
                if one_col:
                    rows, cols = im.to_numpy(), int(cm.to_numpy()[0])
                elif one_idx:  # one row of several columns: vectorbt's indicator cannot hold it
                    raise AssertionError(f"{len(cm)} and 1 do not match")
                else:
                    raise pd.errors.IndexingError()
        if isinstance(cols, np.ndarray):
            new_columns, pos = im.columns, [int(c) for c in cols]
        else:
            new_columns, pos = columns[[cols]], [cols]
        rows = np.asarray(rows, dtype=np.int64)
        new = object.__new__(type(self))
        new.__dict__.update(self.__dict__)
        new.index = im.index
        new.columns = new_columns
        new._ndim = im.ndim
        new._name = new_columns[0] if im.ndim == 1 else None
        new._outputs = {k: v[rows][:, pos] for k, v in self._outputs.items()}
        new._inputs = {k: f.iloc[rows] for k, f in self._inputs.items()}
        new._in_map = self._input_map()[pos]
        new._params = {k: [v[p] for p in pos] for k, v in self._params.items()}
        return new

    def __getitem__(self, key):
        return self._indexing(lambda x: x.__getitem__(key))

    def xs(self, *args, **kwargs):
        return self._indexing(lambda x: x.xs(*args, **kwargs))

    @property
    def iloc(self):
        ind = self

        class _ILoc:
            def __getitem__(self, key):
                return ind._indexing(lambda x: x.iloc.__getitem__(key))
        return _ILoc()

    @property
    def loc(self):
        ind = self

        class _Loc:
            def __getitem__(self, key):
                return ind._indexing(lambda x: x.loc.__getitem__(key))
        return _Loc()

    @property
    def wrapper(self):
        from .._wrap import Wrapper
        return Wrapper(self.index, self.columns, self._ndim, name=self._name)

    @property
    def output_names(self):
        return list(self._output_names)

    @property
    def input_names(self):
        return list(self._input_names)

    @property
    def param_names(self):
        return list(self._param_names)

    def plot(self, *a, **k):
        return empty_figure()

    def stats(self, *a, **k):
        out = getattr(self, self._output_names[0])
        return out.describe() if hasattr(out, "describe") else pd.Series()

    def __repr__(self):
        return f"<QuantroLean vectorbt {type(self).__name__} {len(self.columns)} column(s)>"


def _np_scalar(v):
    if isinstance(v, (bool, np.bool_)):
        return np.bool_(v)
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return np.int64(v)
    if isinstance(v, (float, np.floating)):
        return np.float64(v)
    return v


def _stack_indexes(*indexes) -> pd.Index:
    """the levels of the indexes side by side, as vectorbt stacks columns: a level repeating another one (same name,
    same values) is dropped keeping the last, then unnamed levels that hold a single value or the range 0..n-1 are
    dropped while another level remains"""
    arrays, names = [], []
    for ix in indexes:
        for i in range(ix.nlevels):
            arrays.append(list(ix.get_level_values(i)))
            names.append(ix.names[i])
    seen, keep = [], []
    for i in range(len(arrays) - 1, -1, -1):
        key = (names[i], tuple(arrays[i]))
        if key not in seen:
            seen.append(key)
            keep.append(i)
    keep.reverse()
    arrays, names = [arrays[i] for i in keep], [names[i] for i in keep]
    if len(arrays) > 1:
        n = len(arrays[0])
        drop = [i for i, (v, nm) in enumerate(zip(arrays, names))
                if nm is None and ((n > 1 and len(set(map(repr, v))) == 1) or v == list(range(n)))]
        if drop and len(drop) < len(arrays):
            arrays = [a for i, a in enumerate(arrays) if i not in drop]
            names = [nm for i, nm in enumerate(names) if i not in drop]
    if len(arrays) == 1:
        return pd.Index(arrays[0], name=names[0])
    return pd.MultiIndex.from_arrays(arrays, names=names)


def _combine_columns(a: pd.Index, b: pd.Index) -> pd.Index:
    """the columns of an element-wise operation on two frames of as many columns (fast window x slow window)"""
    if len(a) != len(b):
        return a
    return _stack_indexes(a, b)


def _align_to_level(a: pd.Index, b: pd.Index):
    """positions in b of a's labels on the level of a that holds b's labels (same name), last level first; None if
    no level does - vectorbt's column alignment of a frame with fewer columns"""
    if not b.is_unique:
        return None
    for i in range(a.nlevels - 1, -1, -1):
        vals = a.get_level_values(i)
        if a.names[i] == b.name and set(vals) <= set(b):
            return b.get_indexer(vals)
    return None


def _crossed(a, b, above):
    """True where a goes from below b (strictly, possibly over equal bars) to above b"""
    if b.ndim == 1:
        b = b[:, None] if b.shape[0] == a.shape[0] else b[None, :]
    b = np.broadcast_to(b, a.shape) if b.shape != a.shape else b
    x, y = (a, b) if above else (b, a)
    out = np.zeros(a.shape, dtype=bool)
    gt = x > y
    lt = x < y
    nan = np.isnan(x) | np.isnan(y)
    for j in range(a.shape[1]):
        was_below = False
        g, lo, nn, o = gt[:, j], lt[:, j], nan[:, j], out[:, j]
        cand = np.flatnonzero(g | lo | nn)
        for i in cand:
            if nn[i]:
                was_below = False
            elif lo[i]:
                was_below = True
            elif g[i]:
                if was_below:
                    o[i] = True
                was_below = False
    return out


def _bcast(a, b):
    if b.ndim == 1 and b.shape[0] == a.shape[0]:
        return b[:, None]
    return b


_COMPARE = {
    "_crossed_above": lambda a, b, k: _crossed(a, np.asarray(b, dtype=float), True),
    "_crossed_below": lambda a, b, k: _crossed(a, np.asarray(b, dtype=float), False),
    "_above": lambda a, b, k: a > _bcast(a, b),
    "_below": lambda a, b, k: a < _bcast(a, b),
    "_equal": lambda a, b, k: a == _bcast(a, b),
}


class IndicatorFactory:
    """builds an indicator class from a function: IndicatorFactory(input_names=[...], param_names=[...],
    output_names=[...]).from_apply_func(f, **defaults)"""

    def __init__(self, class_name="Indicator", class_docstring="", module_name=None, short_name=None,
                 prepend_name=True, input_names=None, param_names=None, in_output_names=None, output_names=None,
                 output_flags=None, custom_output_props=None, attr_settings=None, **kwargs):
        self.class_name = class_name
        self.short_name = short_name or class_name.lower()
        self.input_names = list(input_names or [])
        self.param_names = list(param_names or [])
        self.output_names = list(output_names or ["out"]) + list(in_output_names or [])
        self.custom_output_props = custom_output_props or {}

    def _make(self, compute, defaults, run_defaults=None):
        attrs = {"_short_name": self.short_name, "_input_names": tuple(self.input_names),
                 "_param_names": tuple(self.param_names), "_output_names": tuple(self.output_names),
                 "_defaults": dict(defaults), "_run_defaults": dict(run_defaults or {}),
                 "_compute": staticmethod(compute)}
        cls = type(self.class_name, (Indicator,), attrs)
        for name, prop in self.custom_output_props.items():
            setattr(cls, name, property(prop))
        return cls

    def from_apply_func(self, apply_func, cache_func=None, pass_packed=False, kwargs_to_args=None,
                        numba_loop=False, use_ray=False, keep_pd=False, to_2d=True, **defaults):
        """apply_func(*inputs, *params, **kwargs) on 2-D arrays (or 1-D per column with to_2d=False); with keep_pd
        the inputs are DataFrames with the index and columns of the inputs given to run"""
        inputs, params = self.input_names, self.param_names
        accepted = _accepted(apply_func)
        param_defaults = {p: defaults.pop(p) for p in list(defaults) if p in params}
        run_defaults = {o: defaults.pop(o) for o in list(defaults) if o in _RUN_OPTS}
        extra_defaults = defaults

        def compute(**kw):
            ins = [kw.pop(n) for n in inputs]
            ps = [kw.pop(p) for p in params]
            kk = {**extra_defaults, **kw}
            kk = {k: v for k, v in kk.items() if accepted is None or k in accepted}
            if keep_pd:
                idx, cols = _FRAME["index"], _FRAME["columns"]
                ins = [pd.DataFrame(x, index=idx if idx is not None and len(idx) == len(x) else None,
                                    columns=cols if cols is not None and len(cols) == x.shape[1] else None)
                       for x in ins]
            if to_2d:
                res = apply_func(*ins, *ps, **kk)
            else:
                cols = []
                for j in range(ins[0].shape[1] if ins else 1):
                    cols.append(apply_func(*[x[:, j] for x in ins], *ps, **kk))
                if cols and isinstance(cols[0], tuple):
                    res = tuple(np.column_stack([c[i] for c in cols]) for i in range(len(cols[0])))
                else:
                    res = np.column_stack(cols)
            if isinstance(res, (pd.Series, pd.DataFrame)):
                res = res.to_numpy()
            if isinstance(res, tuple):
                res = tuple(np.asarray(x.to_numpy() if hasattr(x, "to_numpy") else x, dtype=float) for x in res)
            return res

        return self._make(compute, param_defaults, run_defaults)

    def from_custom_func(self, custom_func, **defaults):
        """custom_func(*inputs, *param_lists, **kwargs) for all combinations at once; run per combination here"""
        inputs, params = self.input_names, self.param_names
        param_defaults = {p: defaults.pop(p) for p in list(defaults) if p in params}
        run_defaults = {o: defaults.pop(o) for o in list(defaults) if o in _RUN_OPTS}

        def compute(**kw):
            ins = [kw.pop(n) for n in inputs]
            ps = [[kw.pop(p)] for p in params]
            res = custom_func(*ins, *ps, **{**defaults, **kw})
            if isinstance(res, tuple):
                return tuple(np.asarray(x) for x in res)
            return np.asarray(res)

        return self._make(compute, param_defaults, run_defaults)

    def from_func(self, func, **defaults):
        return self.from_apply_func(func, **defaults)

    @staticmethod
    def from_talib(func_name, **kwargs):
        import talib.abstract as ta
        f = ta.Function(func_name.upper())
        inputs = _talib_inputs(f)
        params = list(f.parameters.keys())
        outputs = [o.lower() for o in f.output_names]
        defaults = dict(f.parameters)

        def compute(**kw):
            ins = {n: kw.pop(n) for n in inputs}
            ps = {p: kw.pop(p) for p in params}
            cols = ins[inputs[0]].shape[1]
            outs = [np.empty_like(ins[inputs[0]]) for _ in outputs]
            for j in range(cols):
                data = {n: ins[n][:, j] for n in inputs}
                g = ta.Function(func_name.upper())
                g.set_parameters(ps)
                r = g(_TalibInputs(data))
                r = r if isinstance(r, (list, tuple)) else [r]
                for k, a in enumerate(r):
                    outs[k][:, j] = np.asarray(a, dtype=float)
            return tuple(outs) if len(outs) > 1 else outs[0]

        fac = IndicatorFactory(class_name=func_name.upper(), short_name=func_name.lower(), input_names=inputs,
                               param_names=params, output_names=outputs)
        return fac._make(compute, defaults)

    @staticmethod
    def from_pandas_ta(func_name, **kwargs):
        return _library_indicator("pandas_ta", func_name)

    @staticmethod
    def from_ta(cls_name, **kwargs):
        raise NotImplementedError("IndicatorFactory.from_ta is not part of QuantroLean's vectorbt")

    @staticmethod
    def get_talib_indicators():
        import talib
        return set(talib.get_functions())

    @staticmethod
    def get_pandas_ta_indicators(*a, **k):
        return set()

    @staticmethod
    def get_ta_indicators(*a, **k):
        return set()


class _TalibInputs(dict):
    pass


def _talib_inputs(f):
    names = []
    for v in f.input_names.values():
        for n in (v if isinstance(v, (list, tuple)) else [v]):
            names.append(n.lower())
    return names


def _accepted(fn):
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return None
    if any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values()):
        return None
    return set(sig.parameters)


def _library_indicator(module, func_name):
    mod = __import__(module)
    fn = getattr(mod, func_name.lower())
    sig = inspect.signature(fn)
    inputs = [p for p in sig.parameters if p in ("open", "high", "low", "close", "volume", "open_")]
    params = [p for p, v in sig.parameters.items() if p not in inputs and v.default is not inspect.Parameter.empty
              and p not in ("offset", "kwargs")]
    defaults = {p: sig.parameters[p].default for p in params}

    def compute(**kw):
        ins = {n: kw.pop(n) for n in inputs}
        ps = {p: kw.pop(p) for p in params}
        outs = []
        for j in range(ins[inputs[0]].shape[1]):
            r = fn(**{n: pd.Series(ins[n][:, j]) for n in inputs}, **{k: v for k, v in ps.items() if v is not None})
            outs.append(r.to_numpy(dtype=float) if isinstance(r, (pd.Series, pd.DataFrame)) else np.asarray(r))
        if outs and outs[0].ndim == 2:
            return tuple(np.column_stack([o[:, k] for o in outs]) for k in range(outs[0].shape[1]))
        return np.column_stack(outs)

    fac = IndicatorFactory(class_name=func_name.upper(), short_name=func_name.lower(), input_names=inputs,
                           param_names=params, output_names=[func_name.lower()])
    return fac._make(compute, defaults)
