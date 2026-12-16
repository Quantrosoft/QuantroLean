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
"""Hyperopt parameters. Outside hyperopt (all shim runs) `.value` is the loaded value and `.range` holds only it."""
from __future__ import annotations

from typing import Any, Sequence

from freqtrade.exceptions import OperationalException


class BaseParameter:
    category: str | None = None
    default: Any
    value: Any
    in_space: bool = False
    name: str = ""

    def __init__(self, *, default: Any, space: str | None = None, optimize: bool = True, load: bool = True, **kwargs):
        if "name" in kwargs:
            raise ValueError("Name is determined by parameter field name and can not be specified manually.")
        self.category = space
        self._space_params = kwargs
        self.value = default
        self.default = default
        self.optimize = optimize
        self.load = load

    def __repr__(self):
        return f"{self.__class__.__name__}({self.value})"

    def get_space(self, name: str):
        raise NotImplementedError("hyperopt spaces are not part of the QuantroLean freqtrade shim")

    def can_optimize(self):
        return self.in_space and self.optimize


class NumericParameter(BaseParameter):
    float_or_int = int | float

    def __init__(self, low, high=None, *, default, space=None, optimize=True, load=True, **kwargs):
        if high is not None and isinstance(low, Sequence):
            raise ValueError(f"{self.__class__.__name__} low must be a number if high is specified.")
        if high is None or isinstance(low, Sequence):
            if not isinstance(low, Sequence) or len(low) != 2:
                raise ValueError(f"{self.__class__.__name__} space must be [low, high]")
            self.low, self.high = low
        else:
            self.low, self.high = low, high
        super().__init__(default=default, space=space, optimize=optimize, load=load, **kwargs)


class IntParameter(NumericParameter):
    def __init__(self, low, high=None, *, default, space=None, optimize=True, load=True, **kwargs):
        super().__init__(low=low, high=high, default=default, space=space, optimize=optimize, load=load, **kwargs)

    @property
    def range(self):
        if self.can_optimize():
            return range(int(self.low), int(self.high) + 1)
        return range(int(self.value), int(self.value) + 1)


class RealParameter(NumericParameter):
    def __init__(self, low, high=None, *, default, space=None, optimize=True, load=True, **kwargs):
        super().__init__(low=low, high=high, default=default, space=space, optimize=optimize, load=load, **kwargs)


class DecimalParameter(NumericParameter):
    def __init__(self, low, high=None, *, default, decimals: int = 3, space=None, optimize=True, load=True, **kwargs):
        self._decimals = decimals
        default = round(default, self._decimals)
        super().__init__(low=low, high=high, default=default, space=space, optimize=optimize, load=load, **kwargs)

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, new):
        self._value = round(new, self._decimals) if new is not None else new

    @property
    def range(self):
        if self.can_optimize():
            step = 10 ** -self._decimals
            n = int(round((self.high - self.low) / step)) + 1
            return [round(self.low + i * step, self._decimals) for i in range(n)]
        return [self.value]


class CategoricalParameter(BaseParameter):
    def __init__(self, categories: Sequence[Any], *, default=None, space=None, optimize=True, load=True, **kwargs):
        categories = list(categories)   # dict keys, sets, generators
        if len(categories) < 2:
            e = OperationalException("CategoricalParameter space must be [a, b, ...] (at least two parameters)")
            e.ql_caller_error = True  # freqtrade refuses such a parameter the same way
            raise e
        self.opt_range = categories
        super().__init__(default=default if default is not None else categories[0], space=space, optimize=optimize,
                         load=load, **kwargs)

    @property
    def range(self):
        return list(self.opt_range) if self.can_optimize() else [self.value]


class BooleanParameter(CategoricalParameter):
    def __init__(self, *, default=None, space=None, optimize=True, load=True, **kwargs):
        super().__init__(categories=[True, False], default=default, space=space, optimize=optimize, load=load, **kwargs)
