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
"""[CLASS-RUNS] What a worker calls in a file that builds no portfolio when it runs: its functions that reach the framework's
backtest (driver.driven_functions), then the methods of its own classes that do. The object is made with the values
driver.arg_value knows by name (bars, symbol, dates, cash, no costs); what only the author can say is taken from the file:

[OWN-CONFIG]  a parameter annotated with a class of the author's (a configuration dataclass, a strategy base class with one
              concrete child in the file) gets an object of it, made the same way;
[OWN-PARAMS]  params / config / settings without a value get the dictionary of that kind the class or the file defines
              (DEFAULT_PARAMS, self.PARAMS_DEFAULT, CONFIG) when there is exactly one;
[OWN-SIGNALS] entries and exits (or a frame / series of signals) come from the file's own signal functions, one run for each of the
              first four: functions or methods named after signals or strategies that build no portfolio themselves and give a
              pair of series, or a frame or dictionary with such columns.
[OWN-STRATEGY] an engine that takes a strategy (strategy, strategy_class) runs with each concrete strategy class of the file and of the
              modules of its repository: those derived from the class the parameter is annotated with, or, without one, those that
              have every method the file calls on it; each made with its own defaults, at most forty.
A function that needs anything else is skipped with the names it lacks: no strategy value is invented."""
from __future__ import annotations

import asyncio
import enum
import importlib
import inspect
import os
import re
import sys
import types

import numpy as np
import pandas as pd

from quantrolean_shims.driver import MISSING, _code_names, arguments, driven_functions, handed

PARAM_WORDS = r"params?|parameters|config|configuration|settings|strategy_params|strategy_config|options"
PARAMS_ARG = re.compile(rf"(?:{PARAM_WORDS})", re.I)
PARAMS_NAME = re.compile(rf"_?(?:default_?|strategy_?|base_?|best_?)*(?:{PARAM_WORDS})(?:_?defaults?)?", re.I)
FRAMES_ARGS = {"data_dict", "price_dict", "frames", "dataframes", "all_data", "price_data_dict"}
ENTRY = {"entries", "entry", "long_entries", "long_entry", "buy_signals", "buy_signal", "buys", "buy", "entry_signals", "long_signals"}
EXIT = {"exits", "exit", "long_exits", "long_exit", "sell_signals", "sell_signal", "sells", "sell", "exit_signals", "exit_long"}
SHORT_ENTRY = {"short_entries", "short_entry", "short_signals", "enter_short"}
SHORT_EXIT = {"short_exits", "short_exit", "cover_signals", "exit_short"}
SIDES = (ENTRY | {"enter_long"}, EXIT, SHORT_ENTRY, SHORT_EXIT)
WHOLE = {"signals", "signal", "sig", "signals_df", "signal_df", "df_signals", "df_with_signals", "price_data_with_signals", "signal_series",
         "data_with_signals", "strategy_output"}
MAKER = re.compile(r"signal|strateg|entr(?:y|ies)", re.I)
SEARCH = re.compile(r"optim|grid|walk|sweep|sensitiv|monte|plot|compar|report|_all\b", re.I)
RESULT_HEAD = 4
STRATEGY_ARG = re.compile(r"_?strat(?:egy)?(?:_?(?:instance|obj|object|class|cls|type))?", re.I)
MOST_STRATEGIES = 40
LIBRARY_ROOTS = (sys.base_prefix, sys.prefix, os.path.dirname(os.path.abspath(__file__)))


def lower_columns(text: str) -> bool:
    """[COLUMN-CASE] does the file write its price columns in lower case (df["close"]) more often than not (df["Close"])"""
    q = "[" + chr(34) + chr(39) + "]"
    return len(re.findall(rf"\[\s*{q}close{q}|\.close\b", text)) > len(re.findall(rf"\[\s*{q}Close{q}|\.Close\b", text))


def own_classes(mod) -> dict:
    """the classes the file itself defines, enumerations and exceptions left out"""
    return {n: c for n, c in vars(mod).items() if isinstance(c, type) and c.__module__ == mod.__name__ and c.__name__ == n
            and not issubclass(c, (enum.Enum, BaseException))}


def _functions(cls, home: str) -> dict:
    """name -> function of every method the class or a base class of the same file defines"""
    out = {}
    for k in reversed([k for k in cls.__mro__ if k.__module__ == home]):
        for n, f in vars(k).items():
            f = f.__func__ if isinstance(f, (staticmethod, classmethod)) else f.fget if isinstance(f, property) else f
            if isinstance(f, types.FunctionType):
                out[n] = inspect.unwrap(f)
    return out


def building_methods(mod, file: str, build_names: set) -> list:
    """(class, names of its methods that reach the backtest): those no other such method calls first, a search over many
    settings after a single run; the classes that no other of them uses first"""
    reach = {n for n, _ in driven_functions(mod, file, build_names)}
    home, found = mod.__name__, []
    for cls in own_classes(mod).values():
        if inspect.isabstract(cls):
            continue
        fns = {n: f for n, f in _functions(cls, home).items() if isinstance(f, types.FunctionType)}
        names = {n: _code_names(f.__code__) for n, f in fns.items()}
        hits = {n for n, used in names.items() if used & (build_names | reach)}
        grew = True
        while grew:
            more = {n for n, used in names.items() if n not in hits and used & hits}
            hits |= more
            grew = bool(more)
        if not hits:
            continue
        called = set().union(*(names[n] & hits - {n} for n in hits)) if hits else set()
        order = sorted((n for n in hits if not n.startswith("__") and not isinstance(inspect.getattr_static(cls, n), property)),
                       key=lambda n: (n in called, bool(SEARCH.search(n)), list(fns).index(n)))
        found.append((cls, order, set().union(*names.values())))
    used = {c for c, _, _ in found for o, _, words in found if o is not c and c.__name__ in words}
    return [(c, order) for c, order, _ in sorted(found, key=lambda x: x[0] in used)]


def repo_classes(folder, package: str) -> list:
    """the classes of the repository modules that hold strategies (by the name of the module or of a class in it); package: the
    synthetic package of a file with relative imports, whose upper folders lie in _ql_up<n> (runner_common.own_package)"""
    out = []
    for base, _dirs, files in sorted(os.walk(folder)) if folder else ():
        for f in sorted(files):
            path = os.path.join(base, f)
            parts = os.path.relpath(path, folder)[:-3].replace(os.sep, "/").split("/")
            if not f.endswith(".py") or f in ("__init__.py", "setup.py") or any(p.lower().startswith("test") for p in parts):
                continue
            with open(path, encoding="utf-8-sig", errors="replace") as s:
                text = s.read()
            if "class " not in text or not (re.search("strateg", "/".join(parts), re.I) or re.search(r"class [A-Za-z0-9_]*Strateg", text)):
                continue
            up = re.fullmatch(r"_ql_up([0-9]+)", parts[0])
            if up:
                parts = package.split(".")[:-int(up[1])] + parts[1:]
            try:
                m = importlib.import_module(".".join(parts))
            except BaseException as e:      # noqa: BLE001 - a module that does not load gives no strategies
                if isinstance(e, KeyboardInterrupt):
                    raise
                continue
            out += [c for n, c in vars(m).items() if isinstance(c, type) and c.__module__ == m.__name__ and c.__name__ == n]
    return out


class Filler:
    """values for the parameters driver.arg_value has none for, from what the file defines"""

    def __init__(self, mod, frame: pd.DataFrame, symbol: str, tf: str, folder=None, text: str = ""):
        self.mod, self.frame, self.symbol, self.tf, self.folder, self.text = mod, frame, symbol, tf, folder, text
        self.classes = None

    def strategies(self, fn, missing: list) -> tuple:
        """[OWN-STRATEGY] (the parameter that takes a strategy, [(class name, what makes the value)]) when it is all that is missing"""
        if len(missing) != 1 or not STRATEGY_ARG.fullmatch(missing[0]):
            return None, []
        prm = inspect.signature(fn).parameters[missing[0]]
        base, note = prm.annotation, str(prm.annotation)
        if isinstance(base, str):
            base = getattr(self.mod, base.strip(" '\""), None)
        base = base if isinstance(base, type) and base is not prm.empty and self.authors(base) else None
        if base is None and note in ("str", "<class 'str'>", "dict", "<class 'dict'>"):
            return None, []
        if self.classes is None:
            self.classes = list(own_classes(self.mod).values()) + repo_classes(self.folder, self.mod.__package__ or "")
        called = set(re.findall(rf"(?<![A-Za-z0-9_]){re.escape(prm.name)}[.]([A-Za-z0-9_]+)[(]", self.text))
        as_class = bool(re.search("class|cls|type", prm.name, re.I)) or note.lower().startswith(("type[", "typing.type["))
        out = []
        for c in self.classes:
            if c is base or inspect.isabstract(c) or getattr(c, "_is_protocol", False) or re.search("mock|dummy|fake", c.__name__, re.I):
                continue
            if base is not None and not getattr(base, "_is_protocol", False):
                fits = any(k.__name__ == base.__name__ for k in c.__mro__[1:])
            elif as_class:
                fits = "strateg" in c.__name__.lower() and not re.search("base|config|param|engine|result|error", c.__name__, re.I)
            else:
                fits = bool(called) and all(callable(getattr(c, m, None)) for m in called)
            if not fits:
                continue
            if as_class:
                out.append((c.__name__, lambda c=c: c))
                continue
            try:
                kwargs, lacks = self.arguments(c)
            except Exception:       # noqa: BLE001 - a strategy whose settings cannot be made is left out
                continue
            if not lacks:
                out.append((c.__name__, lambda c=c, kwargs=kwargs: c(**kwargs)))
        return missing[0], out[:MOST_STRATEGIES]

    def authors(self, cls) -> bool:
        """is the class from the file or from a module of its repository"""
        if cls.__module__ == self.mod.__name__:
            return True
        path = str(getattr(sys.modules.get(cls.__module__), "__file__", None) or "")
        return bool(path) and not any(os.path.normcase(path).startswith(os.path.normcase(p)) for p in LIBRARY_ROOTS)

    def class_of(self, annotation):
        if isinstance(annotation, str):
            annotation = getattr(self.mod, annotation.strip(" '\""), None)
        if not isinstance(annotation, type) or annotation is inspect.Parameter.empty or not self.authors(annotation):
            return None
        if not inspect.isabstract(annotation):
            return annotation
        leaves = [c for c in own_classes(self.mod).values() if issubclass(c, annotation) and not inspect.isabstract(c)]
        return leaves[0] if len(leaves) == 1 else None

    def settings(self, owner):
        """[OWN-PARAMS] the one dictionary of settings the object, its class or the file defines"""
        for place in (owner, self.mod):
            if place is None:
                continue
            names = [n for n in dir(place) if PARAMS_NAME.fullmatch(n)]
            values = [v for v in (getattr(place, n, None) for n in names) if isinstance(v, dict) and v]
            if len(values) == 1:
                return dict(values[0])
        return MISSING

    def value(self, prm, owner=None, depth: int = 0):
        name, note = prm.name.lower(), str(prm.annotation)
        cls = None if STRATEGY_ARG.fullmatch(name) else self.class_of(prm.annotation)
        if cls is not None and depth < 3:
            kwargs, missing = self.arguments(cls, None, depth + 1)
            if not missing:
                return cls(**kwargs)
        if name in FRAMES_ARGS or ("ict[" in note and "DataFrame" in note):
            return {self.symbol: handed(self.frame)}
        if PARAMS_ARG.fullmatch(name):
            return self.settings(owner)
        return MISSING

    def arguments(self, fn, owner=None, depth: int = 0) -> tuple:
        """(keyword arguments, names of the required parameters without a value)"""
        return arguments(fn, self.frame, self.symbol, self.tf, more=lambda prm: self.value(prm, owner, depth))


def _is_flags(x, n: int) -> bool:
    """a series of signals of the bars' length: booleans, or numbers of at most five values"""
    if not isinstance(x, (pd.Series, np.ndarray)) or np.ndim(x) != 1 or len(x) != n:
        return False
    a = np.asarray(x)
    if a.dtype == bool:
        return True
    try:
        return len(np.unique(pd.Series(a).dropna().astype(float))) <= 5
    except (TypeError, ValueError):
        return False


def _signals(made, need: list, n: int):
    """the needed signal arguments out of what a signal function gave, None when it does not hold them"""
    out = {}
    for name in need:
        low = name.lower()
        if low in WHOLE:
            if isinstance(made, (pd.DataFrame, dict)) or _is_flags(made, n):
                out[name] = made
            continue
        side = next((i for i, words in enumerate(SIDES) if low in words), None)
        if side is None:
            return None
        if isinstance(made, tuple) and len(made) > side and all(_is_flags(x, n) for x in made[:side + 1]):
            out[name] = made[side]
        elif isinstance(made, (pd.DataFrame, dict)):
            keys = [k for k in (made.columns if isinstance(made, pd.DataFrame) else made) if str(k).lower() in SIDES[side]]
            if len(keys) == 1 and _is_flags(made[keys[0]], n):
                out[name] = pd.Series(made[keys[0]]).fillna(False).astype(bool)
    return out if len(out) == len(need) else None


def signal_makers(mod, build_names: set, file: str, owner=None) -> list:
    """(name, callable) of the file's own signal functions and, with an object, its signal methods"""
    reach = {n for n, _ in driven_functions(mod, file, build_names)}
    out = []
    if owner is not None:
        fns = _functions(type(owner), mod.__name__)
        out += [(n, getattr(owner, n)) for n, f in fns.items() if MAKER.search(n) and not n.startswith("__")
                and not _code_names(f.__code__) & build_names and callable(getattr(owner, n, None))]
    out += [(n, f) for n, f in vars(mod).items() if isinstance(f, types.FunctionType) and f.__module__ == mod.__name__
            and MAKER.search(n) and n not in reach]
    return out


def _run(fn, kwargs: dict):
    out = fn(**kwargs)
    return asyncio.run(out) if inspect.iscoroutine(out) else out


def _raise(e: BaseException):
    raise e


def plans(mod, file: str, build_names: set, frame: pd.DataFrame, symbol: str, tf: str, folder=None, text: str = ""):
    """what to call, in order: (name, list of thunks, names that are missing); a thunk may raise what the file raises"""
    fill = Filler(mod, frame, symbol, tf, folder, text)

    def with_signals(name, fn, kwargs, missing, owner):
        """[OWN-SIGNALS] one call of fn for each of the file's signal functions that gives what is missing"""
        if not missing or not all(m.lower() in WHOLE | set().union(*SIDES) for m in missing):
            return []
        calls = []
        for made_by, make in signal_makers(mod, build_names, file, owner):
            try:
                args, lacks = fill.arguments(make, owner)
                got = None if lacks else _signals(_run(make, args), missing, len(frame))
            except Exception:       # noqa: BLE001 - a signal function that fails gives no run
                continue
            if got is not None:
                calls.append((f"{name} <- {made_by}", lambda got=got: _run(fn, {**kwargs, **got})))
            if len(calls) == RESULT_HEAD:
                break
        return calls

    def plan(name, fn, owner=None):
        try:
            kwargs, missing = fill.arguments(fn, owner)
        except (TypeError, ValueError):
            return None
        except Exception as e:      # noqa: BLE001 - a configuration of the file that cannot be made is this function's failure
            return name, [(name, lambda e=e: _raise(e))], []
        prm, made = fill.strategies(fn, missing)
        calls = [(f"{name} <- {label}", lambda make=make: _run(fn, {**kwargs, prm: make()})) for label, make in made]
        calls = calls or with_signals(name, fn, kwargs, missing, owner)
        if calls:
            return name, calls, []
        return name, [] if missing else [(name, lambda: _run(fn, kwargs))], missing

    for name, fn in driven_functions(mod, file, build_names):
        p = plan(name, fn)
        if p:
            yield p
    for cls, methods in building_methods(mod, file, build_names):
        try:
            kwargs, missing = fill.arguments(cls)
        except (TypeError, ValueError):
            continue
        except Exception as e:      # noqa: BLE001 - as above
            yield cls.__name__, [(cls.__name__, lambda e=e: _raise(e))], []
            continue
        prm, made = fill.strategies(cls, missing)
        if missing and not made:
            yield cls.__name__, [], missing
            continue
        for m in methods or [None]:
            calls, lacks = [], []
            for label, make in made or [("", None)]:
                name = cls.__name__ + (f"({label})" if label else "")
                try:
                    obj = cls(**kwargs, **({prm: make()} if make else {}))      # a fresh object for each method: a run leaves its state in it
                except Exception as e:          # noqa: BLE001 - reported as this class's failure
                    calls.append((name, lambda e=e: _raise(e)))
                    continue
                p = plan(f"{name}.{m}", getattr(obj, m), obj) if m is not None else None
                if p:
                    calls += p[1]
                    lacks = p[2]
            yield f"{cls.__name__}.{m}" if m else cls.__name__, calls, [] if calls else lacks
