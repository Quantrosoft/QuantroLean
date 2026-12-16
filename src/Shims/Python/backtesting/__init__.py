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
"""QuantroLean's backtesting.py: the API of the backtesting.py package (Backtest, Strategy, backtesting.lib,
backtesting.test) for strategies written for it, implemented anew from its documented behaviour (no code of the
original). Plots are not drawn. backtesting.test offers stand-in frames for its sample data (see that module)."""
from contextlib import contextmanager

from . import lib  # noqa: F401
from .backtesting import Backtest, Strategy  # noqa: F401

__version__ = "0.6.5"
__all__ = ["Backtest", "Strategy", "lib", "Pool", "set_bokeh_output"]


def set_bokeh_output(notebook=False):
    """QuantroLean draws no plots: nothing to set"""
    return None


class _SerialPool:
    """a pool that runs everything in this process"""

    def map(self, func, iterable, chunksize=None):
        return list(map(func, iterable))

    def imap(self, func, iterable, chunksize=1):
        return map(func, iterable)

    def starmap(self, func, iterable, chunksize=None):
        return [func(*a) for a in iterable]


@contextmanager
def Pool(processes=None, initializer=None, initargs=()):  # noqa: N802 - the name backtesting.py exports
    """a process pool stand-in: everything runs in this process"""
    if initializer is not None:
        initializer(*initargs)
    yield _SerialPool()
