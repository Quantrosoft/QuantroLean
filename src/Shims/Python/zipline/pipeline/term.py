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
"""zipline.pipeline.term: the terms of a pipeline - columns, factors, filters, classifiers.

[ZIP-PIPE] a pipeline computed for session D sees the daily bars up to the session before D; a window of length
n is the n rows ending there, rows before the first bar are nan. The assets of the output are those alive on D
(start_date < D <= end_date), filtered by the screen; an empty output has an object index and object columns
(probe 11). Each term computes one value per asset for one day; a windowed input that is itself a term is the
term's values over the last n days."""
import re

import numpy as np

NotSpecified = type("NotSpecifiedType", (), {"__repr__": lambda self: "NotSpecified"})()


class Term:
    """a node of a pipeline"""
    inputs = NotSpecified
    window_length = NotSpecified
    mask = NotSpecified
    params = ()
    dtype = np.float64
    window_safe = False
    ndim = 2
    domain = None

    def __init__(self, inputs=NotSpecified, window_length=NotSpecified, mask=NotSpecified, dtype=NotSpecified,
                 **kwargs):
        if inputs is not NotSpecified:
            self.inputs = tuple(inputs)
        elif self.inputs is not NotSpecified:
            self.inputs = tuple(self.inputs)
        if window_length is not NotSpecified:
            self.window_length = window_length
        if mask is not NotSpecified:
            self.mask = mask
        if dtype is not NotSpecified:
            self.dtype = dtype
        param_names = self.params if isinstance(self.params, (tuple, list)) else tuple(self.params)
        defaults = dict(self.params) if isinstance(self.params, dict) else {}
        values = {}
        for name in param_names:
            if name in kwargs:
                values[name] = kwargs.pop(name)
            elif name in defaults:
                values[name] = defaults[name]
            else:
                raise TypeError("%s expected a keyword parameter %r." % (type(self).__name__, name))
        if kwargs:
            raise TypeError("%s() got unexpected keyword arguments: %s" % (type(self).__name__, sorted(kwargs)))
        self.params = values
        for name, value in values.items():
            setattr(self, name, value)

    # one day's values of this term for the given assets
    def values(self, engine, day, assets):
        raise NotImplementedError

    def window_of(self, engine, day, assets, length):
        """values of the last `length` days, oldest first (rows x assets)"""
        return np.vstack([engine.term_values(self, d, assets) for d in range(day - length + 1, day + 1)])

    def __repr__(self):
        return "%s(%s)" % (type(self).__name__, ", ".join("%s=%r" % kv for kv in sorted(self.params.items()))
                                                  if isinstance(self.params, dict) else "")

    def recursive_repr(self):
        """the short name a term has inside another term's name: 'SimpleMovingAverage(...)' (probe 17)"""
        return "%s(...)" % type(self).__name__

    def __getitem__(self, key):
        """[ZIP-TERM-SLICE] probe 19: the original's terms take term[asset] (a one-asset slice), so iterating a term
        that has no __iter__ of its own asks term[0] and ends in this TypeError, whatever the term's class. The
        corpus never slices a term (grep of the 352 zipline files, 20.12.2026): an asset key stops the run loudly."""
        from ..assets._assets import Asset
        if not isinstance(key, Asset):
            raise TypeError("Term.__getitem__() expected a value of type Asset for argument 'key', but got %s instead."
                            % type(key).__name__)
        raise NotImplementedError("term[asset] (a one-asset slice of %s) is not in the zipline shim"
                                  % type(self).__name__)


class Column:
    """the declaration of a dataset column"""

    def __init__(self, dtype=np.float64, missing_value=NotSpecified, doc=None, metadata=None, currency_aware=False):
        self.dtype = dtype
        self.missing_value = np.nan if missing_value is NotSpecified else missing_value
        self.doc = doc
        self.metadata = metadata or {}
        self.currency_aware = currency_aware

    def bind(self, dataset, name):
        return BoundColumn(dataset, name, self.dtype, self.missing_value)


class BoundColumn(Term):
    """a column of a dataset: its window is raw daily bars"""
    window_safe = True

    def __init__(self, dataset, name, dtype=np.float64, missing_value=np.nan):
        self.dataset = dataset
        self.name = name
        self.dtype = dtype
        self.missing_value = missing_value
        self.params = {}
        self.inputs = ()
        self.window_length = 0

    @property
    def qualname(self):
        return "%s.%s" % (self.dataset.__name__, self.name)

    @property
    def latest(self):
        """[ZIP-LATEST] a Filter for a bool column, a Factor for a float or datetime column (probe 17: close.latest
        is a Factor, latest > 112.0 a filter), else a Classifier"""
        kind = np.dtype(self.dtype)
        cls = _LatestFilter if kind == bool else (Latest if kind.kind in "fM" else _LatestClassifier)
        return cls(inputs=[self], window_length=1)

    def values(self, engine, day, assets):
        return engine.raw_window(self.name, day, assets, 1)[-1]

    def window_of(self, engine, day, assets, length):
        return engine.raw_window(self.name, day, assets, length)

    def __repr__(self):
        return "%s::%s" % (self.qualname, np.dtype(self.dtype).name)

    def __hash__(self):
        return hash((self.dataset, self.name))

    def __eq__(self, other):
        return isinstance(other, BoundColumn) and other.dataset is self.dataset and other.name == self.name


def _nan_like(x):
    return np.full(np.shape(x), np.nan)


class ComputableTerm(Term):
    """a term computed from windows of its inputs"""

    def values(self, engine, day, assets):
        windows = [inp.window_of(engine, day, assets, self.window_length) for inp in self.inputs]
        out = np.full(len(assets), self._missing(), dtype=self._out_dtype())
        self.compute(day, np.asarray(assets), out, *windows, **self._kw())
        return out

    def _kw(self):
        return self.params if isinstance(self.params, dict) else {}

    def _missing(self):
        return np.nan if np.dtype(self.dtype).kind == "f" else (False if np.dtype(self.dtype) == bool else -1)

    def _out_dtype(self):
        return np.dtype(self.dtype)

    def compute(self, today, assets, out, *inputs):
        raise NotImplementedError


class _LatestMixin:
    """a column's value of the last bar; BoundColumn.latest picks the Factor / Filter / Classifier class below"""
    window_length = 1

    def __init__(self, inputs, window_length=1):
        ComputableTerm.__init__(self, inputs=inputs, window_length=window_length)
        col = self.inputs[0]
        self.dtype = col.dtype

    def compute(self, today, assets, out, data):
        out[:] = data[-1]

    def __repr__(self):
        return "Latest(%r)" % (self.inputs[0],)


# ---------------------------------------------------------------------- factors / filters
class Factor(ComputableTerm):
    """a numeric term"""
    window_safe = False

    def rank(self, method="ordinal", ascending=True, mask=NotSpecified, groupby=NotSpecified):
        return Rank(self, method=method, ascending=ascending, mask=mask)

    def zscore(self, mask=NotSpecified, groupby=NotSpecified):
        return _Normalized(self, "zscore", mask)

    def demean(self, mask=NotSpecified, groupby=NotSpecified):
        return _Normalized(self, "demean", mask)

    def top(self, N, mask=NotSpecified, groupby=NotSpecified):
        return self.rank(ascending=False, mask=mask) <= N

    def bottom(self, N, mask=NotSpecified, groupby=NotSpecified):
        return self.rank(ascending=True, mask=mask) <= N

    def percentile_between(self, min_percentile, max_percentile, mask=NotSpecified):
        return _Percentile(self, min_percentile, max_percentile)

    def isnan(self):
        return _Unary(self, np.isnan, bool)

    def notnan(self):
        return _Unary(self, lambda x: ~np.isnan(x), bool)

    notnull = notnan

    def isnull(self):
        return self.isnan()

    def isfinite(self):
        return _Unary(self, np.isfinite, bool)

    def fillna(self, fill_value):
        return _Unary(self, lambda x: np.where(np.isnan(x), fill_value, x), np.float64)

    def eq(self, other):
        return _Binary(self, other, np.equal, bool)

    def __neg__(self):
        return _Unary(self, np.negative, np.float64)

    def __abs__(self):
        return _Unary(self, np.abs, np.float64)

    def log(self):
        return _Unary(self, np.log, np.float64)

    def log1p(self):
        return _Unary(self, np.log1p, np.float64)

    def sqrt(self):
        return _Unary(self, np.sqrt, np.float64)

    def exp(self):
        return _Unary(self, np.exp, np.float64)

    def abs(self):
        return self.__abs__()

    def winsorize(self, min_percentile, max_percentile, mask=NotSpecified, groupby=NotSpecified):
        def clip(x):
            v = x[~np.isnan(x)]
            if not len(v):
                return x
            lo, hi = np.nanpercentile(v, [min_percentile * 100, max_percentile * 100])
            return np.clip(x, lo, hi)
        return _Unary(self, clip, np.float64)

    # [ZIP-SUMMARY] one value per day over the assets alive that day (and in the mask), the same for every asset
    # (probe 17)
    def mean(self, mask=NotSpecified):
        return _Summary(self, "mean", mask)

    def stddev(self, mask=NotSpecified):
        return _Summary(self, "stddev", mask)

    def max(self, mask=NotSpecified):
        return _Summary(self, "max", mask)

    def min(self, mask=NotSpecified):
        return _Summary(self, "min", mask)

    def median(self, mask=NotSpecified):
        return _Summary(self, "median", mask)

    def sum(self, mask=NotSpecified):
        return _Summary(self, "sum", mask)

    def notnull_count(self, mask=NotSpecified):
        return _Summary(self, "notnull_count", mask)

    def quantiles(self, bins, mask=NotSpecified):
        return _Quantiles(self, bins)

    def quartiles(self, mask=NotSpecified):
        return _Quantiles(self, 4)

    def quintiles(self, mask=NotSpecified):
        return _Quantiles(self, 5)

    def deciles(self, mask=NotSpecified):
        return _Quantiles(self, 10)


def _arith(op, dtype=np.float64):
    def method(self, other):
        return _Binary(self, other, op, dtype)
    return method


def _rarith(op, dtype=np.float64):
    def method(self, other):
        return _Binary(other, self, op, dtype)
    return method


for _name, _op in (("add", np.add), ("sub", np.subtract), ("mul", np.multiply), ("truediv", np.divide),
                   ("pow", np.power), ("mod", np.mod)):
    setattr(Factor, "__%s__" % _name, _arith(_op))
    setattr(Factor, "__r%s__" % _name, _rarith(_op))
for _name, _op in (("lt", np.less), ("le", np.less_equal), ("gt", np.greater), ("ge", np.greater_equal)):
    setattr(Factor, "__%s__" % _name, _arith(_op, bool))


class Filter(ComputableTerm):
    """a boolean term"""
    dtype = bool

    def __and__(self, other):
        return _Binary(self, other, np.logical_and, bool)

    def __or__(self, other):
        return _Binary(self, other, np.logical_or, bool)

    def __invert__(self):
        return _Unary(self, np.logical_not, bool)

    __rand__ = __and__
    __ror__ = __or__

    def if_else(self, if_true, if_false):
        return _IfElse(self, if_true, if_false)


class Classifier(ComputableTerm):
    dtype = np.int64

    def eq(self, other):
        return _Binary(self, other, np.equal, bool)

    def isnull(self):
        return _Unary(self, lambda x: np.array([v is None or v == -1 for v in x], dtype=bool), bool)

    def notnull(self):
        return _Unary(self, lambda x: np.array([v is not None and v != -1 for v in x], dtype=bool), bool)

    def _each(self, test):
        return _Unary(self, lambda x: np.array([v is not None and bool(test(v)) for v in x], dtype=bool), bool)

    def element_of(self, choices):
        choices = frozenset(choices)
        return self._each(lambda v: v in choices)

    def startswith(self, prefix):
        return self._each(lambda v: v.startswith(prefix))

    def endswith(self, suffix):
        return self._each(lambda v: v.endswith(suffix))

    def has_substring(self, substring):
        return self._each(lambda v: substring in v)

    def matches(self, pattern):
        return self._each(re.compile(pattern).match)


def _value(engine, x, day, assets):
    if isinstance(x, Term):
        return engine.term_values(x, day, assets)
    return x


class _Derived(Term):
    """a term computed from other terms' values on the same day"""
    window_length = 0
    window_safe = True

    def window_of(self, engine, day, assets, length):
        return Term.window_of(self, engine, day, assets, length)


class _UnaryImpl(_Derived):
    def __init__(self, term, fn, dtype):
        self.term, self.fn, self.dtype = term, fn, dtype
        self.params, self.inputs = {}, (term,)

    def values(self, engine, day, assets):
        with np.errstate(all="ignore"):
            return np.asarray(self.fn(engine.term_values(self.term, day, assets)))


class _BinaryImpl(_Derived):
    def __init__(self, left, right, fn, dtype):
        self.left, self.right, self.fn, self.dtype = left, right, fn, dtype
        self.params, self.inputs = {}, tuple(t for t in (left, right) if isinstance(t, Term))

    def values(self, engine, day, assets):
        with np.errstate(all="ignore"):
            out = self.fn(_value(engine, self.left, day, assets), _value(engine, self.right, day, assets))
        return np.broadcast_to(np.asarray(out), (len(assets),)).copy()


class _IfElseImpl(_Derived):
    def __init__(self, cond, a, b):
        self.cond, self.a, self.b = cond, a, b
        self.params, self.inputs = {}, (cond,)

    def values(self, engine, day, assets):
        c = engine.term_values(self.cond, day, assets).astype(bool)
        return np.where(c, _value(engine, self.a, day, assets), _value(engine, self.b, day, assets))


class _UnaryFactor(_UnaryImpl, Factor):
    pass


class _UnaryFilter(_UnaryImpl, Filter):
    pass


class _BinaryFactor(_BinaryImpl, Factor):
    pass


class _BinaryFilter(_BinaryImpl, Filter):
    pass


class _IfElse(_IfElseImpl, Factor):
    pass


# the class names a term of an expression shows (probe 17: type(latest > 112.0) and type(5.0 > sma) are
# NumExprFilter)
for _cls, _name in ((_UnaryFactor, "NumExprFactor"), (_BinaryFactor, "NumExprFactor"),
                    (_UnaryFilter, "NumExprFilter"), (_BinaryFilter, "NumExprFilter")):
    _cls.__name__ = _cls.__qualname__ = _name


class Latest(_LatestMixin, Factor):
    def __iter__(self):
        """[ZIP-TERM-ITER] probe 19: a numeric column's latest is iterable as the custom factors are, and iterating
        it raises - so data.current(asset, column.latest) ends in "object of type 'Latest' has no len()" (probe 18)"""
        raise ValueError("%s does not have multiple outputs." % type(self).__name__)


class _LatestFilter(_LatestMixin, Filter):
    pass


class _LatestClassifier(_LatestMixin, Classifier):
    pass


def _Unary(term, fn, dtype):
    return (_UnaryFilter if np.dtype(dtype) == bool else _UnaryFactor)(term, fn, dtype)


def _Binary(left, right, fn, dtype):
    return (_BinaryFilter if np.dtype(dtype) == bool else _BinaryFactor)(left, right, fn, dtype)


def _rank_1d(values, method, ascending):
    out = np.full(len(values), np.nan)
    ok = ~np.isnan(values)
    v = values[ok] if ascending else -values[ok]
    n = len(v)
    if not n:
        return out
    order = np.argsort(v, kind="mergesort")
    ranks = np.empty(n)
    if method == "ordinal":
        ranks[order] = np.arange(1, n + 1)
    else:
        sv = v[order]
        i = 0
        dense = 0
        while i < n:
            j = i
            while j + 1 < n and sv[j + 1] == sv[i]:
                j += 1
            dense += 1
            if method == "average":
                r = (i + j + 2) / 2.0
            elif method == "min":
                r = i + 1
            elif method == "max":
                r = j + 1
            else:
                r = dense
            ranks[order[i:j + 1]] = r
            i = j + 1
    out[ok] = ranks
    return out


class Rank(Factor):
    window_length = 0
    window_safe = True

    def __init__(self, factor, method="ordinal", ascending=True, mask=NotSpecified):
        self.factor, self.method, self.ascending, self.mask = factor, method, ascending, mask
        self.params, self.inputs = {"method": method, "ascending": ascending}, (factor,)

    def values(self, engine, day, assets):
        v = engine.term_values(self.factor, day, assets).astype(float)
        alive = engine.alive_mask(day, assets)
        if self.mask is not NotSpecified:
            alive = alive & engine.term_values(self.mask, day, assets).astype(bool)
        v = np.where(alive, v, np.nan)
        return _rank_1d(v, self.method, self.ascending)

    def window_of(self, engine, day, assets, length):
        return Term.window_of(self, engine, day, assets, length)


class _Normalized(Factor):
    window_length = 0
    window_safe = True

    def __init__(self, factor, how, mask):
        self.factor, self.how, self.mask = factor, how, mask
        self.params, self.inputs = {}, (factor,)

    def values(self, engine, day, assets):
        v = engine.term_values(self.factor, day, assets).astype(float)
        alive = engine.alive_mask(day, assets)
        if self.mask is not NotSpecified:
            alive = alive & engine.term_values(self.mask, day, assets).astype(bool)
        v = np.where(alive, v, np.nan)
        with np.errstate(all="ignore"):
            if self.how == "demean":
                return v - np.nanmean(v)
            return (v - np.nanmean(v)) / np.nanstd(v)

    def window_of(self, engine, day, assets, length):
        return Term.window_of(self, engine, day, assets, length)


class _Summary(Factor):
    """[ZIP-SUMMARY] Factor.mean() .. notnull_count(): the summary of the factor's values of the day"""
    window_length = 0
    window_safe = True
    ndim = 1

    def __init__(self, factor, how, mask):
        # the mask selects the values summarized; it is not the term's output mask (every asset gets the summary)
        self.factor, self.how, self.of_mask = factor, how, mask
        self.params, self.inputs = {}, (factor,) if mask is NotSpecified else (factor, mask)

    def __repr__(self):
        return "%s.%s()" % (self.factor.recursive_repr(), self.how)

    def values(self, engine, day, assets):
        v = engine.term_values(self.factor, day, assets).astype(float)
        alive = engine.alive_mask(day, assets)
        if self.of_mask is not NotSpecified:
            alive = alive & engine.term_values(self.of_mask, day, assets).astype(bool)
        v = v[alive & ~np.isnan(v)]
        if self.how == "notnull_count":
            out = float(len(v))
        elif self.how == "sum":
            out = float(v.sum())
        elif not len(v):
            out = np.nan
        else:
            out = float({"mean": np.mean, "stddev": np.std, "max": np.max, "min": np.min,
                         "median": np.median}[self.how](v))
        return np.full(len(assets), out)

    def window_of(self, engine, day, assets, length):
        return Term.window_of(self, engine, day, assets, length)


class _Percentile(Filter):
    window_length = 0

    def __init__(self, factor, lo, hi):
        self.factor, self.lo, self.hi = factor, lo, hi
        self.params, self.inputs = {}, (factor,)

    def values(self, engine, day, assets):
        v = engine.term_values(self.factor, day, assets).astype(float)
        v = np.where(engine.alive_mask(day, assets), v, np.nan)
        if np.all(np.isnan(v)):
            return np.zeros(len(v), dtype=bool)
        lo, hi = np.nanpercentile(v, [self.lo, self.hi])
        with np.errstate(invalid="ignore"):
            return (v >= lo) & (v <= hi)


class _Quantiles(Classifier):
    window_length = 0

    def __init__(self, factor, bins):
        self.factor, self.bins = factor, bins
        self.params, self.inputs = {}, (factor,)

    def values(self, engine, day, assets):
        v = engine.term_values(self.factor, day, assets).astype(float)
        out = np.full(len(v), -1, dtype=np.int64)
        ok = ~np.isnan(v)
        if ok.sum():
            r = _rank_1d(v, "ordinal", True)[ok]
            out[ok] = np.floor((r - 1) * self.bins / ok.sum()).astype(np.int64)
        return out


class CustomTermMixin:
    """a user term: compute(today, assets, out, *inputs) over windows of its inputs"""

    def __new__(cls, inputs=NotSpecified, outputs=NotSpecified, window_length=NotSpecified, mask=NotSpecified,
                dtype=NotSpecified, missing_value=NotSpecified, ndim=NotSpecified, **kwargs):
        return object.__new__(cls)

    def __init__(self, inputs=NotSpecified, outputs=NotSpecified, window_length=NotSpecified, mask=NotSpecified,
                 dtype=NotSpecified, missing_value=NotSpecified, ndim=NotSpecified, **kwargs):
        Term.__init__(self, inputs=inputs, window_length=window_length, mask=mask, dtype=dtype, **kwargs)
        if self.inputs is NotSpecified:
            from ..errors import TermInputsNotSpecified
            raise TermInputsNotSpecified(termname=type(self).__name__)
        if self.window_length is NotSpecified:
            from ..errors import WindowLengthNotSpecified
            raise WindowLengthNotSpecified(termname=type(self).__name__)
        self.outputs = outputs if outputs is not NotSpecified else getattr(type(self), "outputs", NotSpecified)


class CustomFactor(CustomTermMixin, Factor):
    """a user factor"""
    dtype = np.float64

    def __getattr__(self, name):
        outputs = self.__dict__.get("outputs", NotSpecified)
        if outputs is not NotSpecified and name in outputs:
            return _Output(self, name)
        raise AttributeError("%r object has no attribute %r" % (type(self).__name__, name))

    def values(self, engine, day, assets):
        outputs = self.outputs
        if outputs is NotSpecified or outputs is None:
            return ComputableTerm.values(self, engine, day, assets)
        windows = [inp.window_of(engine, day, assets, self.window_length) for inp in self.inputs]
        rec = np.recarray(len(assets), dtype=[(o, np.float64) for o in outputs])
        for o in outputs:
            rec[o] = np.nan
        self.compute(day, np.asarray(assets), rec, *windows, **self._kw())
        return rec

    def __iter__(self):
        if self.outputs is NotSpecified:
            raise ValueError("%s does not have multiple outputs." % type(self).__name__)
        return iter([_Output(self, o) for o in self.outputs])


class _Output(Factor):
    window_length = 0
    window_safe = True

    def __init__(self, parent, name):
        self.parent, self.name = parent, name
        self.params, self.inputs = {}, (parent,)

    def values(self, engine, day, assets):
        return np.asarray(engine.term_values(self.parent, day, assets)[self.name], dtype=float)

    def window_of(self, engine, day, assets, length):
        return Term.window_of(self, engine, day, assets, length)


# [ZIP-TERM-NAMES] probe 19: the class names the original's objects carry (type(x).__name__, and in its messages):
# zscore / demean -> GroupedRowTransform, quantiles -> Quantiles, an output of a several-output factor -> RecarrayField
for _cls, _name in ((_Normalized, "GroupedRowTransform"), (_Quantiles, "Quantiles"), (_Output, "RecarrayField")):
    _cls.__name__ = _cls.__qualname__ = _name


class CustomFilter(CustomTermMixin, Filter):
    """a user filter"""
    dtype = bool


class CustomClassifier(CustomTermMixin, Classifier):
    """a user classifier"""
    dtype = np.int64


_ = _nan_like
