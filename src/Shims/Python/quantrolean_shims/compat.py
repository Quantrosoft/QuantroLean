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
"""Names that numpy 2 and pandas 2 removed but strategies written for numpy 1 / pandas 1 still use.

install() adds each name only where the installed version lacks it, with the meaning it had before removal:
numpy's constant and type aliases (`np.NaN`, `np.float`, `np.float_` ...), `DataFrame.append` / `Series.append`
(pandas 1: concatenation, a dict or a named Series becomes one row) and `iteritems` (pandas 1: `items`). The same for
names other packages dropped (MOVED_NAMES: a pandas warning class moved to pandas.errors ...) and `time.clock`, the
processor clock Python 3.8 removed.

numpy1_view(module) gives one strategy module `where` / `select` that accept strings mixed with numbers, a pattern
older strategies use (`np.where(c, 'up', np.nan)`) and numpy 2 refuses with a DTypePromotionError: the numeric
operand is converted to strings (NaN becomes 'nan'). The modules of the file's repository get it too
(readable._Loader)."""
from __future__ import annotations

import builtins
import importlib
import time
import types
import warnings

import numpy as np
import pandas as pd

NUMPY_ALIASES = {
    "NaN": np.nan, "NAN": np.nan, "Inf": np.inf, "Infinity": np.inf, "PINF": np.inf, "NINF": -np.inf,
    "infty": np.inf, "NZERO": -0.0, "PZERO": 0.0,
    "float_": np.float64, "complex_": np.complex128, "longfloat": np.longdouble, "singlecomplex": np.complex64,
    "cfloat": np.complex128, "longcomplex": np.clongdouble, "clongfloat": np.clongdouble, "unicode_": np.str_,
    "string_": np.bytes_, "bool8": np.bool_, "int0": np.intp, "uint0": np.uintp,
    "float": builtins.float, "int": builtins.int, "bool": builtins.bool, "object": builtins.object,
    "str": builtins.str, "complex": builtins.complex, "long": builtins.int, "unicode": builtins.str,
    "product": np.prod, "cumproduct": np.cumprod, "sometrue": np.any, "alltrue": np.all, "round_": np.round,
}


# module that lost the name -> {name: module that has it now}; done only where that module is installed and loads
MOVED_NAMES = {
    "pandas.core.common": {"SettingWithCopyWarning": "pandas.errors", "PerformanceWarning": "pandas.errors",
                           "SettingWithCopyError": "pandas.errors", "AbstractMethodError": "pandas.errors"},
    "sklearn.utils.fixes": {"loguniform": "scipy.stats"},
}


def _missing(obj, name: str) -> bool:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            getattr(obj, name)
            return False
        except AttributeError:
            return True


def _frame_append(self, other, ignore_index=False, verify_integrity=False, sort=False):
    if isinstance(other, (pd.Series, dict)):
        if isinstance(other, dict):
            if not ignore_index:
                raise TypeError("Can only append a dict if ignore_index=True")
            other = pd.Series(other)
        if other.name is None and not ignore_index:
            raise TypeError("Can only append a Series if ignore_index=True or if the Series has a name")
        index = pd.Index([other.name], name=self.index.name)
        other = other.to_frame().T.infer_objects()
        other.index = index
    elif isinstance(other, list):
        if not other:
            return self.copy()
        if not isinstance(other[0], pd.DataFrame):
            other = pd.DataFrame(other)
            if self.index.name is not None and not ignore_index:
                other.index.name = self.index.name
    to_concat = [self, *other] if isinstance(other, list) else [self, other]
    return pd.concat(to_concat, ignore_index=ignore_index, verify_integrity=verify_integrity, sort=sort)


def _series_append(self, to_append, ignore_index=False, verify_integrity=False):
    to_concat = [self, *to_append] if isinstance(to_append, (list, tuple)) else [self, to_append]
    return pd.concat(to_concat, ignore_index=ignore_index, verify_integrity=verify_integrity)


def _numeric_to_str(a, b):
    """a string operand and a numeric one: the numeric one as strings ('nan' for NaN); None for other pairs"""
    a, b = np.asarray(a), np.asarray(b)
    if a.dtype.kind in "US" and b.dtype.kind in "biufc":
        return a, b.astype(str)
    if b.dtype.kind in "US" and a.dtype.kind in "biufc":
        return a.astype(str), b
    return None


def where(condition, *xy):
    try:
        return np.where(condition, *xy)
    except TypeError as e:
        fixed = _numeric_to_str(*xy) if len(xy) == 2 and "promot" in str(e) else None
        if fixed is None:
            raise
        return np.where(condition, *fixed)


def select(condlist, choicelist, default=0):
    try:
        return np.select(condlist, choicelist, default)
    except TypeError as e:
        if "promot" not in str(e) and "DType" not in str(e):
            raise
        choices = [np.asarray(c) for c in choicelist]
        if any(c.dtype.kind in "US" for c in choices) or np.asarray(default).dtype.kind in "US":
            return np.select(condlist, [c.astype(str) for c in choices], str(np.asarray(default).item())
                             if np.ndim(default) == 0 else np.asarray(default).astype(str))
        raise


def numpy1_view(module) -> list:
    """give a strategy module a numpy whose where / select accept strings mixed with numbers; only the strategy's
    own references change, numpy and pandas themselves stay as they are"""
    view = types.ModuleType("numpy")
    view.__dict__.update(np.__dict__)
    view.where, view.select = where, select
    swapped = []
    for name, value in list(vars(module).items()):
        if value is np:
            setattr(module, name, view)
            swapped.append(name)
        elif value is np.where:
            setattr(module, name, where)
            swapped.append(name)
        elif value is np.select:
            setattr(module, name, select)
            swapped.append(name)
    return swapped


def install(text: str = "") -> list:
    """add the missing names; returns the ones added. text: the strategy's source - a module of MOVED_NAMES outside pandas
    is imported only when the source names it (scikit-learn takes seconds to load)"""
    added = []
    if not hasattr(time, "clock"):
        time.clock = time.perf_counter
        added.append("time.clock")
    for old, names in MOVED_NAMES.items():
        if not old.startswith("pandas.") and old not in text:
            continue
        try:
            module = importlib.import_module(old)
        except ImportError:
            continue
        for name, new in names.items():
            if hasattr(module, name):
                continue
            value = getattr(importlib.import_module(new), name, None)
            if value is None and name.endswith("Warning"):   # pandas 3 has no SettingWithCopyWarning anywhere: nothing raises it
                value = type(name, (Warning,), {})
            if value is not None:
                setattr(module, name, value)
                added.append(f"{old}.{name}")
    for name, value in NUMPY_ALIASES.items():
        if _missing(np, name):
            setattr(np, name, value)
            added.append(f"numpy.{name}")
    if _missing(pd.DataFrame, "append"):
        pd.DataFrame.append = _frame_append
        added.append("DataFrame.append")
    if _missing(pd.Series, "append"):
        pd.Series.append = _series_append
        added.append("Series.append")
    for cls in (pd.DataFrame, pd.Series):
        if _missing(cls, "iteritems"):
            cls.iteritems = cls.items
            added.append(f"{cls.__name__}.iteritems")
    return added
