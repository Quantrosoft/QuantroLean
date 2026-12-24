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
[OWN-DEFAULTS] without one, an empty dictionary where the function (or the class) reads every setting with a default of its own
              (params.get("fast", 20)) or hands them on by name (**params): what runs are the author's defaults;
[OWN-SIGNALS] entries and exits (or a frame / series of signals) come from the file's own signal functions, one run for each of the
              first four: functions or methods named after signals or strategies that build no portfolio themselves and give a
              pair of series, or a frame, a dictionary or an object with such columns.
[REPO-SIGNALS] where the file has none, they come from the strategy modules of its repository: the signal methods of each class made with
              its own defaults, and signal functions, one run for each of at most forty that give a pair of series or a frame of
              the bars' length with a column of signals.
[OWN-STRATEGY] an engine that takes a strategy (strategy, strategy_class) runs with each concrete strategy class of the file and of the
              modules of its repository: those derived from the class the parameter is annotated with, or, without one, those that
              have every method the file calls on it; each made with its own defaults, at most forty.
[EACH-CHOICE]  a function that takes the name of a strategy (strategy, strategy_name, strategy_type, signal_type) runs once with each name
              the file compares it with (strategy_name == "donchian") or looks it up under (STRATEGIES[strategy_name]);
[OWN-FUNCTIONS] one that takes a signal function (strategy_func, signal_fn) runs with each signal function of the file, or else of the
              repository's strategy modules, that gives signals for the bars.
A function that needs anything else is skipped with the names it lacks: no strategy value is invented."""
from __future__ import annotations

import ast
import asyncio
import enum
import importlib
import importlib.util
import inspect
import os
import re
import sys
import textwrap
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
MAKER_ARG = re.compile(r"(?:strat(?:egy)?|signals?|entry)_?(?:func|fn|function|callable|generator|factory)", re.I)
CHOICE_ARG = re.compile(r"_?strat(?:egy)?(?:_?(?:name|type|id|key|kind))?|signal_type", re.I)
NO_MAKER = re.compile(r"optim|grid|walk|sweep|plot|compar|report|_all|load|save|send|store|publish|fetch|regist|describe|valid|count|list|summar", re.I)
SIGNAL_COLUMN = re.compile(r"(?:^|_)(?:signals?|entry|entries|exits?|buys?|sells?|positions?|long|short)(?:_|$)", re.I)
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


def reads_defaults(fn, name: str) -> bool:
    """[OWN-DEFAULTS] is every setting of the dictionary `name` read with a default: only x.get(key, default), at least once, never
    x[key], x.get(key) or x.key (x = the parameter, or the attribute of that name a constructor keeps it in)"""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    except (OSError, TypeError, SyntaxError, ValueError):
        return False
    names = {name, "_" + name}

    def is_it(node) -> bool:
        return isinstance(node, ast.Name) and node.id == name or isinstance(node, ast.Attribute) and node.attr in names \
            and isinstance(node.value, ast.Name) and node.value.id == "self"
    calls = {id(n.func): n for n in ast.walk(tree) if isinstance(n, ast.Call)}
    good = sum(k.arg is None and is_it(k.value) for n in calls.values() for k in n.keywords)
    for n in ast.walk(tree):
        if isinstance(n, ast.Subscript) and is_it(n.value) and isinstance(n.ctx, ast.Load):
            return False
        if isinstance(n, ast.Attribute) and is_it(n.value):
            call = calls.get(id(n))
            if n.attr == "get" and call is not None and len(call.args) + len(call.keywords) == 2:
                good += 1
            elif n.attr not in ("copy", "items", "update", "keys", "setdefault"):
                return False
    return good > 0


def strategy_modules(folder, package: str) -> list:
    """the repository modules that hold strategies (by the name of the module or of a class in it); package: the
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
            if "def " not in text or not (re.search("strateg|signal", "/".join(parts), re.I) or re.search(r"class [A-Za-z0-9_]*Strateg", text)):
                continue
            up = re.fullmatch(r"_ql_up([0-9]+)", parts[0])
            if up:
                parts = package.split(".")[:-int(up[1])] + parts[1:]
            try:
                if all(p.isidentifier() for p in parts):
                    m = importlib.import_module(".".join(parts))
                else:       # strategies/007-donchian/strategy.py
                    name = re.sub("[^A-Za-z0-9_]", "_", "_ql_" + "_".join(parts))
                    spec = importlib.util.spec_from_file_location(name, path)
                    m = sys.modules[name] = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(m)
            except BaseException as e:      # noqa: BLE001 - a module that does not load gives no strategies
                if isinstance(e, KeyboardInterrupt):
                    raise
                continue
            out.append(m)
    return out


def repo_classes(modules: list) -> list:
    """the classes those modules define themselves"""
    return [c for m in modules for n, c in vars(m).items() if isinstance(c, type) and c.__module__ == m.__name__ and c.__name__ == n]


def choices(mod, text: str, name: str) -> list:
    """[EACH-CHOICE] the names the file compares `name` with, or finds it under in a dictionary of its own, in their order"""
    out = []

    def add(node):
        for c in node.elts if isinstance(node, (ast.Tuple, ast.List, ast.Set)) else [node]:
            if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value:
                out.append(c.value)

    def table(node):
        """a dictionary the module or one of its classes holds under that name"""
        key = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
        for place in (mod, *own_classes(mod).values()) if key else ():
            d = vars(place).get(key)
            if isinstance(d, dict) and d and all(isinstance(k, str) for k in d):
                out.extend(d)
                return
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []

    called = {}         # the parameters of the file's functions: a name handed on may have another name there
    for f in ast.walk(tree):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            called[f.name] = [a.arg for a in f.args.posonlyargs + f.args.args if a.arg not in ("self", "cls")]
    names, before = {name}, 0
    while len(names) > before:
        before = len(names)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                args = called.get(n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else "", [])
                names |= {args[i] for i, a in enumerate(n.args[:len(args)]) if isinstance(a, ast.Name) and a.id in names}
                names |= {k.arg for k in n.keywords if k.arg in args and isinstance(k.value, ast.Name) and k.value.id in names}

    def bare(node):
        """strategy_name.lower() is strategy_name"""
        while isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("lower", "upper", "strip"):
            node = node.func.value
        return isinstance(node, ast.Name) and node.id in names
    for n in ast.walk(tree):
        if isinstance(n, ast.Compare) and bare(n.left) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.Eq, ast.In)):
            add(n.comparators[0]) if not isinstance(n.comparators[0], (ast.Name, ast.Attribute)) else table(n.comparators[0])
        elif isinstance(n, ast.Subscript) and bare(n.slice):
            table(n.value)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args and bare(n.args[0]):
            table(n.func.value)
        elif isinstance(n, ast.Match) and bare(n.subject):
            for c in n.cases:
                for p in c.pattern.patterns if isinstance(c.pattern, ast.MatchOr) else [c.pattern]:
                    if isinstance(p, ast.MatchValue):
                        add(p.value)
    return list(dict.fromkeys(out))


class Filler:
    """values for the parameters driver.arg_value has none for, from what the file defines"""

    def __init__(self, mod, frame: pd.DataFrame, symbol: str, tf: str, folder=None, text: str = ""):
        self.mod, self.frame, self.symbol, self.tf, self.folder, self.text = mod, frame, symbol, tf, folder, text
        self.classes = self.modules = None

    def repository(self) -> list:
        if self.modules is None:
            self.modules = strategy_modules(self.folder, self.mod.__package__ or "")
        return self.modules

    def strategies(self, fn, missing: list) -> tuple:
        """[OWN-STRATEGY] (the parameter that takes a strategy, [(class name, what makes the value)]) when it is all that is missing"""
        if len(missing) == 1 and CHOICE_ARG.fullmatch(missing[0]):     # [EACH-CHOICE]
            names = choices(self.mod, self.text, missing[0])
            if names:
                return missing[0], [(c, lambda c=c: c) for c in names[:MOST_STRATEGIES]]
        if not missing:         # a name with a default: the other names the file knows run after it
            for prm in inspect.signature(fn).parameters.values():
                if CHOICE_ARG.fullmatch(prm.name) and isinstance(prm.default, str):
                    names = choices(self.mod, self.text, prm.name)
                    if prm.default in names and len(names) > 1:
                        return prm.name, [(c, lambda c=c: c) for c in sorted(names, key=lambda c: c != prm.default)[:MOST_STRATEGIES]]
            return None, []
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
            self.classes = list(own_classes(self.mod).values()) + repo_classes(self.repository())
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

    def value(self, prm, owner=None, depth: int = 0, fn=None):
        name, note = prm.name.lower(), str(prm.annotation)
        cls = None if STRATEGY_ARG.fullmatch(name) else self.class_of(prm.annotation)
        if cls is not None and depth < 3:
            kwargs, missing = self.arguments(cls, None, depth + 1)
            if not missing:
                return cls(**kwargs)
        if name in FRAMES_ARGS or ("ict[" in note and "DataFrame" in note):
            return {self.symbol: handed(self.frame)}
        if PARAMS_ARG.fullmatch(name):
            found = self.settings(owner)
            return {} if found is MISSING and fn is not None and reads_defaults(fn, prm.name) else found
        return MISSING

    def arguments(self, fn, owner=None, depth: int = 0) -> tuple:
        """(keyword arguments, names of the required parameters without a value)"""
        return arguments(fn, self.frame, self.symbol, self.tf, more=lambda prm: self.value(prm, owner, depth, fn))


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


def _plain(made):
    """an object that holds series (a dataclass or named tuple with entries and exits) as a dictionary, anything else as it is"""
    if hasattr(made, "_asdict"):
        return made._asdict()
    if made is None or isinstance(made, (pd.Series, pd.DataFrame, np.ndarray, tuple, list, dict, str, type)) or not hasattr(made, "__dict__"):
        return made
    held = {k: v for k, v in vars(made).items() if isinstance(v, (pd.Series, np.ndarray))}
    return held or made


def _signals(made, need: list, n: int):
    """the needed signal arguments out of what a signal function gave, None when it does not hold them"""
    out, whole, made = {}, made, _plain(made)
    for name in need:
        low = name.lower()
        if low in WHOLE:
            if isinstance(made, (pd.DataFrame, dict)) or _is_flags(made, n):
                out[name] = whole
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


def repo_makers(fill, build_names: set, modules=None):
    """[REPO-SIGNALS] (label, callable, its object) of the signal methods and functions of the repository's strategy modules"""
    modules = fill.repository() if modules is None else modules
    for m in modules:
        for n, f in list(vars(m).items()):
            if isinstance(f, types.FunctionType) and f.__module__ == m.__name__ and not n.startswith("_") and MAKER.search(n) \
                    and not NO_MAKER.search(n) and not _code_names(f.__code__) & build_names:
                yield n, f, m
    for c in repo_classes(modules):
        if inspect.isabstract(c) or issubclass(c, (enum.Enum, BaseException)):
            continue
        names = [n for n in dir(c) if not n.startswith("_") and MAKER.search(n) and not NO_MAKER.search(n) and callable(getattr(c, n, None))]
        if not names:
            continue
        try:
            kwargs, lacks = fill.arguments(c)
            obj = None if lacks else c(**kwargs)
        except Exception:           # noqa: BLE001 - a class that cannot be made gives no signals
            continue
        for n in names if obj is not None else ():
            yield f"{c.__name__}.{n}", getattr(obj, n), obj


def signal_functions(fill, mod, build_names: set, file: str, owner) -> list:
    """[OWN-FUNCTIONS] (name, what gives the function) of the signal functions that give signals for the bars: the file's, else the repository's"""
    out = []
    for makers in (lambda: ((n, f, owner) for n, f in signal_makers(mod, build_names, file, owner)),
                   lambda: repo_makers(fill, build_names, [mod]), lambda: repo_makers(fill, build_names)):
        for name, make, obj in makers():
            try:
                args, lacks = fill.arguments(make, obj)
                if not lacks and any(isinstance(v, (pd.DataFrame, pd.Series)) for v in args.values()) and signal_frame(_run(make, args), fill.frame):
                    out.append((name, lambda make=make: make))
            except Exception:       # noqa: BLE001 - a function that fails gives no run
                continue
            if len(out) == MOST_STRATEGIES:
                break
        if out:
            break
    return out


def signal_frame(made, frame: pd.DataFrame) -> bool:
    """is it a pair of series, a series or a frame of the bars' length with a column of signals the bars do not have"""
    made = _plain(made)
    if isinstance(made, tuple):
        return len(made) > 1 and all(_is_flags(x, len(frame)) for x in made[:2])
    if isinstance(made, dict):
        return any(SIGNAL_COLUMN.search(str(k)) and _is_flags(v, len(frame)) for k, v in made.items())
    if isinstance(made, pd.DataFrame):
        have = {str(c).lower() for c in frame.columns}
        return len(made) == len(frame) and any(SIGNAL_COLUMN.search(str(c)) and str(c).lower() not in have for c in made.columns)
    return isinstance(made, pd.Series) and _is_flags(made, len(frame))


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
        for made_by, make, obj in repo_makers(fill, build_names) if not calls else ():      # [REPO-SIGNALS]
            try:
                args, lacks = fill.arguments(make, obj)
                if lacks or not any(isinstance(v, (pd.DataFrame, pd.Series)) for v in args.values()):       # it must read the bars
                    continue
                made = _run(make, args)
                got = _signals(made, missing, len(frame)) if signal_frame(made, frame) else None
            except Exception:       # noqa: BLE001 - as above
                continue
            if got is not None:
                calls.append((f"{name} <- {made_by}", lambda got=got: _run(fn, {**kwargs, **got})))
            if len(calls) == MOST_STRATEGIES:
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
        if len(missing) == 1 and MAKER_ARG.fullmatch(missing[0]):       # [OWN-FUNCTIONS]
            prm, made = missing[0], signal_functions(fill, mod, build_names, file, owner)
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
