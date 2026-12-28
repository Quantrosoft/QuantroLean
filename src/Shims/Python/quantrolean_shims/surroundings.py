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
"""What surrounds a program on its author's machine and is no part of the strategy: the keys of accounts in the environment, an import that the
page or notebook had above the part that was kept, the window library its charts are drawn with.

- [ENV-KEYS] os.environ["ALPACA_KEY"]: an account's key, secret, token, name, address or number that is not set reads "0" where the author's own
  code asks for it by [...]; os.environ.get and os.getenv keep answering None, every other name keeps its KeyError.
- [FORGOTTEN-IMPORTS] a file that reads `bt`, `np`, `pd`, `plt` ... and binds that name nowhere (no import, no assignment) could only end with
  a NameError: it gets the module everybody means by it. The name is there before the file runs, so what a star import of the file brings
  under that name replaces it. Names with two usual meanings (time, datetime, ta) stay missing.
- [NO-WINDOWS] matplotlib.use("Qt5Agg") changes nothing: charts are drawn nowhere here."""
from __future__ import annotations

import ast
import builtins
import importlib
import os
import re
import sys

ACCOUNT_KEY = re.compile(r"KEY|SECRET|TOKEN|PASS|LOGIN|ACCOUNT|USER|URL|HOST|PORT$|CLIENT|CHAT|WEBHOOK|EMAIL|_ID$", re.I)
MEANT = {"np": "numpy", "pd": "pandas", "plt": "matplotlib.pyplot", "math": "math", "os": "os", "sys": "sys", "json": "json", "random": "random",
         "Path": "pathlib:Path", "talib": "talib", "warnings": "warnings"}
ENGINES = {"backtrader": {"bt": "backtrader", "backtrader": "backtrader"},
           "backtesting": {"Backtest": "backtesting:Backtest", "Strategy": "backtesting:Strategy", "crossover": "backtesting.lib:crossover",
                           "SMA": "backtesting.test:SMA"},
           "vectorbt": {"vbt": "vectorbt", "vectorbt": "vectorbt"}}


def environment(finder, out: dict) -> None:
    """[ENV-KEYS]; finder: the worker's MissingFinder, which knows the author's files; out["environment_keys"]: the names answered"""

    def author() -> bool:
        """does his code say os.environ[...] itself (os.environ.get and `in` ask through the library)"""
        path = os.path.abspath(sys._getframe(2).f_code.co_filename)
        return path == finder.file or os.path.normcase(path).startswith(tuple(finder.roots) or ("?",))

    class Environment(type(os.environ)):
        def __getitem__(self, key):
            try:
                return super().__getitem__(key)
            except KeyError:
                if isinstance(key, str) and ACCOUNT_KEY.search(key) and author():
                    asked = out.setdefault("environment_keys", [])
                    if key not in asked:
                        asked.append(key)
                    return "0"
                raise

    os.environ.__class__ = Environment


def unbound(tree) -> set:
    """the names a module reads and binds nowhere (what a star import may bring is not known here)"""
    read, bound = set(), set(dir(builtins))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            (read if isinstance(node.ctx, ast.Load) else bound).add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            bound.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound.update(node.names)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            bound.add(node.name)
    return read - bound


def forgotten(text: str, engine: str) -> dict:
    """[FORGOTTEN-IMPORTS] name -> what the author means by it"""
    try:
        names = unbound(ast.parse(text))
    except (SyntaxError, ValueError, RecursionError):
        return {}
    out = {}
    for name, where in {**MEANT, **ENGINES[engine]}.items():
        if name in names:
            module, _, attribute = where.partition(":")
            try:
                m = importlib.import_module(module)
            except ImportError:
                continue
            out[name] = getattr(m, attribute) if attribute else m
    return out


def no_windows(text: str) -> None:
    """[NO-WINDOWS]"""
    if "matplotlib" in text and re.search(r"\.use\(|switch_backend", text):
        try:
            import matplotlib
            import matplotlib.pyplot
        except ImportError:
            return
        matplotlib.pyplot.switch_backend("Agg")     # pyplot loads its backend through this at the first figure
        matplotlib.use = matplotlib.pyplot.switch_backend = lambda *args, **kwargs: None


def prepare(mod, engine: str, finder, out: dict, text: str, *sources) -> None:
    """all three for the module `mod` that is about to load; text: the file, sources: the modules of its repository"""
    environment(finder, out)
    no_windows(text + "".join(sources))
    names = forgotten(text, engine)
    if names:
        vars(mod).update(names)
        out["forgotten_imports"] = sorted(names)
