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
import importlib.abc
import importlib.machinery
import importlib.metadata
import importlib.util
import os
import re
import sys
import time
import types
import typing
import warnings

import numpy as np
import pandas as pd


def _irr(values):
    """np.irr of numpy before 1.20: the rate of interest at which the payments are worth nothing"""
    r = np.roots(np.asarray(values, float)[::-1])
    r = r[(r.imag == 0) & (r.real > 0)].real
    if not len(r):
        return np.nan
    rate = 1 / r - 1
    return float(rate[np.argmin(np.abs(rate))])


def _npv(rate, values):
    v = np.asarray(values, float)
    return float((v / (1 + rate) ** np.arange(len(v))).sum())


NUMPY_ALIASES = {
    "irr": _irr, "npv": _npv,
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


def nan_to_num(x, copy=True, *rest, **more):
    """numpy 1 took copy=False, or a 0 in its place, for a single number and a list too"""
    return _real_nan_to_num(x, bool(copy) or not isinstance(x, np.ndarray), *rest, **more)


_real_nan_to_num = np.nan_to_num
_told = []


def _tell_numba() -> None:
    """[COMPILED-WHERE] a function numba compiles in such a module meets the two functions above: there they are numpy's own"""
    if _told or "numba" not in sys.modules:
        return
    from numba.extending import overload

    @overload(where)
    def _where(condition, x=None, y=None):
        if x is None or y is None:
            return lambda condition, x=None, y=None: np.where(condition)
        return lambda condition, x=None, y=None: np.where(condition, x, y)

    @overload(select)
    def _select(condlist, choicelist, default=0):
        return lambda condlist, choicelist, default=0: np.select(condlist, choicelist, default)

    _told.append(True)


def numpy1_view(module) -> list:
    """give a strategy module a numpy whose where / select accept strings mixed with numbers; only the strategy's
    own references change, numpy and pandas themselves stay as they are"""
    _tell_numba()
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


class _Ix:
    """[OLD-PANDAS] .ix: labels first, positions for whole numbers on an axis that has none as labels"""

    def __init__(self, obj):
        self.obj = obj

    def _axis(self, key, axis):
        """(positions?, key) of one axis"""
        index = self.obj.axes[axis]
        parts = [x for x in ((key.start, key.stop) if isinstance(key, slice) else key if isinstance(key, (list, np.ndarray, pd.Index)) else [key])
                 if x is not None]
        whole = bool(parts) and all(isinstance(x, (int, np.integer)) and not isinstance(x, (bool, np.bool_)) for x in parts)
        return whole and not pd.api.types.is_integer_dtype(index), key

    def _labels(self, key):
        keys = key if isinstance(key, tuple) and self.obj.ndim > 1 else (key,)
        out = []
        for axis, k in enumerate(keys):
            by_position, k = self._axis(k, axis)
            out.append(self.obj.axes[axis][k] if by_position and not isinstance(k, slice) else
                       self.obj.axes[axis][k].tolist() if by_position else k)
        return out

    def __getitem__(self, key):
        out = self._labels(key)
        return self.obj.loc[tuple(out)] if len(out) > 1 else self.obj.loc[out[0]]

    def __setitem__(self, key, value):
        out = self._labels(key)
        self.obj.loc[tuple(out) if len(out) > 1 else out[0]] = value


def _frame_sort(self, columns=None, axis=0, ascending=True, inplace=False, **kwargs):
    columns = kwargs.get("by", columns)
    if columns is None:
        return self.sort_index(axis=axis, ascending=ascending, inplace=inplace)
    return self.sort_values(by=columns, ascending=ascending, inplace=inplace)


def _series_order(self, na_last=None, ascending=True, kind="quicksort", na_position="last", inplace=False):
    return self.sort_values(ascending=ascending, na_position=na_position, inplace=inplace)


def _series_sort(self, axis=0, ascending=True, kind="quicksort", na_position="last", inplace=True):
    return self.sort_values(ascending=ascending, na_position=na_position, inplace=inplace)


def _rolling(how: str, kind: str):
    def call(arg, *args, **kwargs):
        x = arg if isinstance(arg, (pd.Series, pd.DataFrame)) else pd.Series(np.asarray(arg, dtype=float))
        args = list(args)
        other = args.pop(0) if how in ("corr", "cov") and args and not isinstance(args[0], int) else kwargs.pop("arg2", None)
        if kind == "rolling":
            window = kwargs.pop("window", None) or args.pop(0)
        func = kwargs.pop("func", None) or (args.pop(0) if how in ("apply", "quantile") else None)
        least = kwargs.pop("min_periods", None)
        least = args.pop(0) if least is None and args else least
        w = x.rolling(int(window), min_periods=least, center=bool(kwargs.pop("center", False))) if kind == "rolling" else \
            x.expanding(min_periods=1 if least is None else least)
        extra = {"ddof": kwargs["ddof"]} if how in ("std", "var") and "ddof" in kwargs else {}
        out = w.apply(func, raw=True) if how == "apply" else w.quantile(func) if how == "quantile" else \
            getattr(w, how)(other) if other is not None else getattr(w, how)(**extra)
        return out if isinstance(arg, (pd.Series, pd.DataFrame)) else out.to_numpy()
    return call


def _ewm(how: str):
    def call(arg, com=None, span=None, halflife=None, alpha=None, min_periods=0, freq=None, adjust=True, how_=None, ignore_na=False, **kwargs):
        x = arg if isinstance(arg, (pd.Series, pd.DataFrame)) else pd.Series(np.asarray(arg, dtype=float))
        out = getattr(x.ewm(com=com, span=span, halflife=halflife, alpha=alpha, min_periods=min_periods, adjust=adjust, ignore_na=ignore_na), how)()
        return out if isinstance(arg, (pd.Series, pd.DataFrame)) else out.to_numpy()
    return call


def _index_sets(name: str, how: str):
    real = getattr(pd.Index, name)
    if getattr(real, "_ql", False):
        return

    def call(self, other):
        return getattr(self, how)(other) if isinstance(other, pd.Index) and self.dtype == object else real(self, other)
    call._ql = True
    setattr(pd.Index, name, call)


def _by_axis(real):
    def call(self, *args, **kwargs):
        return real(self, axis=args[0], **kwargs) if args else real(self, **kwargs)
    call._ql = True
    return call


def _get_loc(real):
    def get_loc(self, key, method=None, tolerance=None):
        if method is None:
            return real(self, key)
        i = int(self.get_indexer([key], method=method, tolerance=tolerance)[0])       # pandas 1: the row before (pad), after (backfill) or nearest
        if i < 0:
            raise KeyError(key)
        return i
    return get_loc


def old_pandas(text: str) -> list:
    """[OLD-PANDAS] what pandas dropped between 0.17 and 1.0, only the names the source calls: a column may bear the same name"""
    added = []

    def add(owner, name, value, pattern):
        if re.search(pattern, text) and _missing(owner, name):
            setattr(owner, name, value)
            added.append(f"{getattr(owner, '__name__', owner)}.{name}")
    for cls in (pd.DataFrame, pd.Series):
        add(cls, "ix", property(_Ix), r"\.ix\s*\[")
        add(cls, "irow", lambda self, i: self.iloc[i], r"\.irow\(")
        add(cls, "iget", lambda self, i: self.iloc[i], r"\.iget\(")
        add(cls, "as_matrix", lambda self, columns=None: (self if columns is None else self[columns]).to_numpy(), r"\.as_matrix\(")
    add(pd.DataFrame, "icol", lambda self, i: self.iloc[:, i], r"\.icol\(")
    add(pd.DataFrame, "sort", _frame_sort, r"\.sort\(")
    add(pd.Series, "sort", _series_sort, r"\.sort\(")
    add(pd.Series, "order", _series_order, r"\.order\(")
    add(pd.Series, "iget_value", lambda self, i: self.iloc[i], r"\.iget_value\(")
    add(pd.DataFrame, "get_value", lambda self, i, c: self.at[i, c], r"\.get_value\(")
    add(pd, "TimeSeries", pd.Series, r"\bTimeSeries\b")
    add(pd.DataFrame, "from_items", classmethod(lambda cls, items, columns=None, orient="columns": cls(
        dict(items), columns=columns) if orient == "columns" else cls.from_dict(dict(items), orient, columns=columns)), r"\.from_items\(")
    for name in ("any", "all"):                                          # table.any(1)
        if re.search(rf"\.{name}\(\s*[01]\s*[,)]", text) and not hasattr(getattr(pd.DataFrame, name), "_ql"):
            setattr(pd.DataFrame, name, _by_axis(getattr(pd.DataFrame, name)))
            added.append(f"DataFrame.{name}(axis)")
    if re.search(r"\.get_loc\([^#]*?\bmethod\s*=", text):
        for cls in (pd.Index, pd.DatetimeIndex):
            cls.get_loc = _get_loc(cls.get_loc)
        added.append("Index.get_loc(method)")
    if ".index" in text and re.search(r"[)a-z] [|&] [(a-z]", text):      # longs.index | shorts.index was the union of both
        for name, how in (("__or__", "union"), ("__and__", "intersection")):
            _index_sets(name, how)
            added.append("Index." + name)
    for how in ("mean", "std", "var", "sum", "max", "min", "median", "apply", "corr", "cov", "quantile", "skew", "kurt", "count"):
        add(pd, "rolling_" + how, _rolling(how, "rolling"), r"\brolling_" + how)
        add(pd, "expanding_" + how, _rolling(how, "expanding"), r"\bexpanding_" + how)
    for name, how in (("ewma", "mean"), ("ewmstd", "std"), ("ewmvar", "var"), ("ewmvol", "std")):
        add(pd, name, _ewm(how), r"\b" + name)
    add(pd, "ols", _Ols, r"\bols\(")
    return added


class _Ols:
    """pandas.ols(y=, x=, window=): least squares over all rows, with a window over the last so many of them. beta: a value (a column) for each column of x - "x" where x is a series -
    and one named intercept"""

    def __init__(self, y=None, x=None, intercept=True, window=None, min_periods=None, window_type=None, **_):
        x = x.to_frame("x") if isinstance(x, pd.Series) else pd.DataFrame(x)
        x = x.assign(intercept=1.0) if intercept else x
        rows = pd.concat([y.rename("y_"), x], axis=1).dropna()
        a, b = rows.iloc[:, 1:].to_numpy(float), rows.iloc[:, 0].to_numpy(float)
        if not window:
            self.beta = pd.Series(np.linalg.lstsq(a, b, rcond=None)[0], index=x.columns)
            fitted = a @ self.beta.to_numpy()
            self.y_fitted = pd.Series(fitted, index=rows.index)
            self.r2 = float(1 - ((b - fitted) ** 2).sum() / ((b - b.mean()) ** 2).sum())
        else:
            first = int(min_periods or window)
            fits = [np.linalg.lstsq(a[max(0, i - int(window)):i], b[max(0, i - int(window)):i], rcond=None)[0] for i in range(first, len(b) + 1)]
            self.beta = pd.DataFrame(fits, index=rows.index[first - 1:], columns=x.columns)
            self.y_fitted = (rows.iloc[first - 1:, 1:] * self.beta).sum(axis=1)
        self.resid = (rows.iloc[:, 0] - self.y_fitted).dropna()


_set_printoptions = np.set_printoptions


def _print_options(precision=None, threshold=None, *args, **kwargs):
    """numpy.set_printoptions(threshold=nan) once meant: print every number"""
    return _set_printoptions(precision, sys.maxsize if threshold is not None and threshold != threshold else threshold, *args, **kwargs)


def thread_counts(text: str) -> None:
    """[THREAD-COUNTS] scikit-learn asks the loaded libraries for their threads at the first k-means of a process (sklearn.utils.parallel
    _get_threadpool_controller), which opens them once more - closed in the sandbox. It keeps the answer, so it is asked before"""
    if "sklearn" in text or "hmmlearn" in text:
        try:
            from sklearn.utils.parallel import _get_threadpool_controller
            known = _get_threadpool_controller()
            known.info()
            for api in ("blas", "openmp"):        # each function it calls later is looked up once
                with known.limit(limits=1, user_api=api):
                    pass
        except ImportError:
            pass


def old_styles(text: str) -> None:
    """[STYLES] plt.style.use("seaborn-whitegrid"): matplotlib 3.8 knows it as seaborn-v0_8-whitegrid only"""
    if "seaborn" not in text or "style" not in text:
        return
    try:
        library = importlib.import_module("matplotlib.style").library
    except (ImportError, AttributeError):
        return
    if isinstance(library, dict):
        for name in [n for n in library if n.startswith("seaborn-v0_8")]:
            library.setdefault(name.replace("-v0_8", ""), library[name])


def plain_console() -> None:
    """[PLAIN-CONSOLE] click (and typer), rich, loguru and tqdm open Windows' kernel32 for the colours of the console - closed in the sandbox. They get what they find on a computer without such a console"""
    if os.name != "nt":
        return
    click, colours, rich = types.ModuleType("click._winconsole"), types.ModuleType("colorama.win32"), types.ModuleType("rich._windows")
    click._get_windows_console_stream = lambda f, encoding, errors: None
    colours.windll, colours.STDOUT, colours.STDERR, colours.ENABLE_VIRTUAL_TERMINAL_PROCESSING = None, -11, -12, 4
    colours.winapi_test = colours.SetConsoleTextAttribute = lambda *_: None
    rich.WindowsConsoleFeatures = lambda vt=True, truecolor=False: types.SimpleNamespace(vt=vt, truecolor=truecolor)
    rich.get_windows_console_features = rich.WindowsConsoleFeatures
    for module in (click, colours, rich):
        sys.modules.setdefault(module.__name__, module)


def only_watching() -> list:
    """[ONLY-WATCHING] packages that check the types or measure the lines of a function and give it back as it was: where one is not installed
    its decorator does nothing. A package that can be imported here has a version, also when nobody installed it"""
    def same(*args, **_):
        return args[0] if len(args) == 1 and callable(args[0]) else lambda f: f
    added = []
    for name, names in (("typeguard", ("typechecked", "typeguard_ignore")), ("beartype", ("beartype",)), ("memory_profiler", ("profile",)), ("line_profiler", ("profile",))):
        if name not in sys.modules and importlib.util.find_spec(name) is None:
            module = sys.modules[name] = types.ModuleType(name)
            module.__dict__.update(dict.fromkeys(names, same), check_type=lambda value, *_, **__: value, install_import_hook=lambda *_, **__: None, TypeCheckError=type("TypeCheckError", (Exception,), {}))
            added.append(name)
    real = importlib.metadata.version

    def version(name):
        try:
            return real(name)
        except importlib.metadata.PackageNotFoundError:
            module = str(name).replace("-", "_")
            if module.isidentifier() and (module in sys.modules or importlib.util.find_spec(module) is not None):
                return str(getattr(sys.modules.get(module), "__version__", None) or "1.0.0")
            raise
    if not hasattr(real, "_ql_known"):
        version._ql_known = True
        importlib.metadata.version = version
    return added


class _Calendars(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """[CALENDARS] pandas_market_calendars, exchange_calendars, trading_calendars and holidays where neither the machine nor the program's repository has them (calendars.py)"""

    def find_spec(self, name, path=None, target=None):
        if name not in ("pandas_market_calendars", "exchange_calendars", "trading_calendars", "holidays") or importlib.machinery.PathFinder.find_spec(name):
            return None
        return importlib.machinery.ModuleSpec(name, self)

    def create_module(self, spec):
        from . import calendars
        return calendars.modules()[spec.name]

    def exec_module(self, module):
        """made whole by calendars.modules()"""


class _Settings(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """[SETTING-CLASSES] pydantic_settings as it is; a class of settings that lacks its author's environment then starts (setting_classes.py)"""

    def find_spec(self, name, path=None, target=None):
        if name != "pydantic_settings" or (real := importlib.machinery.PathFinder.find_spec(name)) is None:
            return None
        self.real, real.loader = real.loader, self
        return real

    def create_module(self, spec):
        return self.real.create_module(spec)

    def exec_module(self, module):
        self.real.exec_module(module)
        from . import setting_classes
        setting_classes.install(lambda name: next((v for rx, v in SETTINGS if re.search(rx, name, re.I)), None))


SETTINGS = (("database|sqlalchemy|(^|_)db(_|$)|dsn", "sqlite://"), ("redis", "redis://localhost:6379"), ("ur[li]|endpoint|origin", "http://localhost:8000"), ("host", "localhost"))


def install(text: str = "") -> list:
    """add the missing names; returns the ones added. text: the strategy's source - a module of MOVED_NAMES outside pandas
    is imported only when the source names it (scikit-learn takes seconds to load)"""
    added = only_watching()
    plain_console()
    if re.search(r"BB[LMUBP]_[0-9X.]+_[0-9X.]+_[0-9X.]+", re.sub(r"\{[^{}]*\}", "X", text)):   # [TWO-STD]
        try:
            volatility = importlib.import_module("pandas_ta.volatility")
            volatility.NEW_NAMES = True
            added.append("pandas_ta.bbands: columns of release 0.4")
        except ImportError:
            pass
    if not any(isinstance(f, _Calendars) for f in sys.meta_path):
        sys.meta_path[:0] = [_Calendars(), _Settings()]
    for old, names in (("typing.io", ("IO", "TextIO", "BinaryIO")), ("typing.re", ("Pattern", "Match"))):     # not in Python 3.13 any more
        if old not in sys.modules:
            sys.modules[old] = module = types.ModuleType(old)
            vars(module).update({n: getattr(typing, n) for n in names}, __all__=list(names))
            added.append(old)
    if not hasattr(time, "clock"):
        time.clock = time.perf_counter
        added.append("time.clock")
    np.set_printoptions = _print_options
    if "nan_to_num" in text and "numba" not in text:
        np.nan_to_num = nan_to_num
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
    if _missing(pd.DataFrame, "_stat_axis"):      # the index of a table, by the name old scripts take it from
        pd.DataFrame._stat_axis = property(lambda self: self.index)
    thread_counts(text)
    old_styles(text)
    return added + old_pandas(text)
