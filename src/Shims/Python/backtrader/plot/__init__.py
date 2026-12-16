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
"""backtrader.plot: QuantroLean draws nothing. Every name here (Plot, Plot_OldSync, PlotScheme, and whatever a
plotting add-on adds under this path) is a class that takes any arguments, keeps attributes set on it and answers any
method with an empty list; every module path under backtrader.plot imports and holds the same."""
from __future__ import annotations

import importlib.abc
import importlib.machinery
import sys
import types


class _NoPlot:
    """a plotter / scheme that draws nothing"""

    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *args, **kwargs: []


def _name(name):
    if name.startswith("__"):
        raise AttributeError(name)
    return type(name, (_NoPlot,), {})


class _NoPlotModule(types.ModuleType):
    def __getattr__(self, name):
        cls = _name(name)
        setattr(self, name, cls)
        return cls


class _NoPlotFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """answers every import below backtrader.plot with a module of no-op classes"""

    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(__name__ + "."):
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        mod = _NoPlotModule(spec.name)
        mod.__path__ = []
        return mod

    def exec_module(self, module):
        pass


Plot = Plot_OldSync = _name("Plot_OldSync")
PlotScheme = _name("PlotScheme")


def __getattr__(name):
    cls = _name(name)
    globals()[name] = cls
    return cls


if not any(isinstance(f, _NoPlotFinder) for f in sys.meta_path):
    sys.meta_path.append(_NoPlotFinder())
