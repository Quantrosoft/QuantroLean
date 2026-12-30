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
"""[RENAMED-PLATFORM] A copy of freqtrade under a name of its own: `from coingro.strategy import IStrategy`, with the whole platform beside the strategy
as `coingro`. The strategy means the platform's interface, so the name answers with this package's freqtrade, module by module; what freqtrade here
does not have goes the usual way.

[RENAMED-BACKTESTING] The same with backtesting.py: `from synapse.backtesting import Strategy`, and the modules around it (stop and target, size of a trade,
several markets at once) are the repository's own. The platform's modules answer with this package's; the others come from the repository's folder of that
name, whose own __init__.py does not run; a class that is given a strategy and its settings to test many markets, to optimise or to walk forward
(MultiBacktest, HyperParameterOptimizer, WalkForwardOptimizer) runs that strategy once with these settings and its own values.
There an indicator may also be given as its finished values, `self.I(self.data.ta.sma(20))`, and the data know the indicators of pandas_ta without an import.

[AUTHORS-FOLDER] Such a file puts the author's folder on the module search path (sys.path.insert(0, "/home/me/project")) and prints what lies in it before
it imports from there. The modules come from the repository, so a folder on that path which is not here lists the repository's."""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import os
import re
import sys

INTERFACE = re.compile(r"^ *from +(\w+)\.strategy(?:\.interface)? +import +(?:\([^)]*|[^()#\n]*?)\bIStrategy\b", re.M)

ENGINE = re.compile(r"^ *from +(\w+)\.backtesting +import +(?:\([^)]*|[^()#\n]*?)\b(?:Strategy|Backtest)\b", re.M)
ENGINE_PARTS = {"backtesting": "backtesting.backtesting", "lib": "backtesting.lib", "test": "backtesting.test", "_util": "backtesting._util", "_stats": "backtesting._stats"}
MANY = ("MultiBacktest", "HyperParameterOptimizer", "WalkForwardOptimizer", "MonteCarloSimulation", "CPCV")
MANY_PARTS = ("multi_backtester.multi_backtester", "hyperparameter_optimizer.hyperparameter_optimizer", "monte_carlo_simulation.monte_carlo_simulation", "cpcv.cpcv", "wfo")
THROUGH = re.compile(r"^ *from +(\w+)\.[\w.]+ +import +(?:" + "|".join(MANY) + r")\b", re.M)     # the strategy class itself comes with a helper of the copy


def renamed(text: str, modules: str | None) -> set:
    """the names from whose `strategy` the file takes IStrategy: the folder of its repository modules holds <name>/strategy/interface.py, or nothing of
    that name (the copy did not come with the strategy)"""
    def copy(name):
        home = os.path.join(modules or "", name)
        return not (modules and (os.path.exists(home) or os.path.exists(home + ".py"))) or os.path.isfile(os.path.join(home, "strategy", "interface.py"))
    return {n for n in INTERFACE.findall(text) if n != "freqtrade" and copy(n)}


class Renamed(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, names: set):
        self.names, self.found = names, {}

    def find_spec(self, name, path=None, target=None):
        top, dot, rest = name.partition(".")
        if top not in self.names:
            return None
        try:
            module = importlib.import_module("freqtrade" + dot + rest)
        except ImportError:
            return None
        self.found[name] = module, module.__spec__
        return importlib.util.spec_from_loader(name, self, is_package=hasattr(module, "__path__"))

    def create_module(self, spec):
        return self.found[spec.name][0]

    def exec_module(self, module):
        module.__spec__ = next(s for m, s in self.found.values() if m is module)      # the import wrote the other name's into it


def renamed_engine(text: str, modules: str | None) -> set:
    """the names from whose `backtesting` the file (or a helper beside it) takes Strategy or Backtest: the folder of its repository modules holds <name>/backtesting.py, or
    nothing of that name"""
    def copy(name):
        home = os.path.join(modules or "", name)
        return not (modules and (os.path.exists(home) or os.path.exists(home + ".py"))) or os.path.isfile(os.path.join(home, "backtesting.py"))
    return {n for n in ENGINE.findall(text) + THROUGH.findall(text) if n != "backtesting" and copy(n)}


class Called(tuple):
    """the trades, also when the author calls them (self.trades()), as such a copy has it"""

    def __call__(self):
        return self


def ways_of_the_copy() -> None:
    from backtesting import backtesting as engine
    import pandas_ta  # noqa: F401 - gives every DataFrame its `.ta`
    plain = engine.Strategy.I

    def I(self, func, *args, **kwargs):  # noqa: E743
        if callable(func):
            return plain(self, func, *args, **kwargs)
        kwargs.setdefault("name", str(getattr(func, "name", None) or "values"))
        return plain(self, lambda: func, *args, **kwargs)
    engine.Strategy.I = I
    engine._Amount.__call__ = lambda self, ticker=None: float(self)      # self.equity(ticker), self.position(ticker): one market here
    engine.Position.__call__ = lambda self, ticker=None: self
    engine._Data.tickers = property(lambda data: ["market"])
    for owner, name in ((engine.Order, "__init__"), (engine.Strategy, "buy"), (engine.Strategy, "sell")):       # an order may name its market and its time
        def of_one_market(self, *args, _own=getattr(owner, name), ticker=None, entry_time=None, **kwargs):
            return _own(self, *args, **kwargs)
        setattr(owner, name, of_one_market)
    for name in ("trades", "closed_trades"):
        setattr(engine.Strategy, name, property(lambda self, now=getattr(engine.Strategy, name).fget: Called(now(self))))
    engine._Data.ta = property(lambda data: data.df.ta)


def authors_folder(modules: str | None) -> None:
    real = os.listdir

    def listdir(path="."):
        try:
            return real(path)
        except FileNotFoundError:
            asked = os.path.normpath(os.fsdecode(path)) + os.sep
            for home in (os.path.normpath(p) + os.sep for p in sys.path if isinstance(p, str) and p and not os.path.isdir(p)):
                if asked.startswith(home):
                    here = os.path.join(modules or "", asked[len(home):])
                    return real(here) if modules and os.path.isdir(here) else []
            raise
    os.listdir = listdir


class RenamedEngine(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """frame: () -> the bars a strategy is given when the file names markets of its author; settings: the arguments Backtest knows"""

    def __init__(self, names: set, modules: str | None, frame, settings: tuple):
        self.names, self.modules, self.frame, self.settings, self.found = names, modules, frame, settings, {}
        ways_of_the_copy()
        authors_folder(modules)

    def find_spec(self, name, path=None, target=None):
        top, _, rest = name.partition(".")
        if top not in self.names:
            return None
        if not rest:
            spec = importlib.util.spec_from_loader(name, self, is_package=True)
            home = os.path.join(self.modules or "", top)
            spec.submodule_search_locations = [home] if self.modules and os.path.isdir(home) else []
            return spec
        if rest in ENGINE_PARTS:
            module = importlib.import_module(ENGINE_PARTS[rest])
            self.found[name] = module, module.__spec__
            return importlib.util.spec_from_loader(name, self, is_package=hasattr(module, "__path__"))
        return importlib.util.spec_from_loader(name, self) if rest in MANY_PARTS else None

    def create_module(self, spec):
        return self.found[spec.name][0] if spec.name in self.found else None

    def exec_module(self, module):
        name = module.__spec__.name
        if name in self.found:
            module.__spec__ = self.found[name][1]
        elif "." in name:
            for one in MANY:
                setattr(module, one, self.many(one))

    def many(self, name: str) -> type:
        frame, settings = self.frame, self.settings

        def __init__(self, strategy, *rest, **given):
            self.strategy, self.given = strategy, {k: v for k, v in given.items() if k in settings}

        def __getattr__(self, asked):
            if asked.startswith("_"):
                raise AttributeError(asked)

            def once(*args, **kwargs):
                from backtesting import Backtest
                return Backtest(frame(), self.strategy, **self.given).run()
            return once
        return type(name, (), {"__init__": __init__, "__getattr__": __getattr__})
