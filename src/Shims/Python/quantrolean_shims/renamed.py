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
does not have goes the usual way."""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import os
import re

INTERFACE = re.compile(r"^ *from +(\w+)\.strategy(?:\.interface)? +import +(?:\([^)]*|[^()#\n]*?)\bIStrategy\b", re.M)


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
