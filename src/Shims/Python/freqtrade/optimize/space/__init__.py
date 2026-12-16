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
"""Hyperopt space dimensions (only described here; the shim does not run hyperopt)."""
from __future__ import annotations


class Dimension:
    def __init__(self, *args, name: str | None = None, **kwargs):
        self.args = args
        self.name = name
        self.kwargs = kwargs

    def __repr__(self):
        return f"{self.__class__.__name__}({', '.join(map(repr, self.args))}, name={self.name!r})"


class Integer(Dimension):
    def __init__(self, low, high, *args, name=None, **kwargs):
        super().__init__(low, high, *args, name=name, **kwargs)
        self.low, self.high = low, high


class Real(Dimension):
    def __init__(self, low, high, *args, name=None, **kwargs):
        super().__init__(low, high, *args, name=name, **kwargs)
        self.low, self.high = low, high


class SKDecimal(Real):
    def __init__(self, low, high, decimals=3, *args, name=None, **kwargs):
        super().__init__(low, high, *args, name=name, **kwargs)
        self.decimals = decimals


class Categorical(Dimension):
    def __init__(self, categories, *args, name=None, **kwargs):
        super().__init__(categories, *args, name=name, **kwargs)
        self.categories = list(categories)
