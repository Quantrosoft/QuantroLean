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
"""zipline.utils.compat"""
import functools
import inspect
import math
from collections.abc import Mapping, Sequence  # noqa: F401
from contextlib import ExitStack, contextmanager  # noqa: F401
from html import escape as escape_html  # noqa: F401
from types import MappingProxyType as mappingproxy  # noqa: F401


def consistent_round(val):
    """round half away from zero for .5 (numpy and Python round half to even)"""
    if (val % 1) == 0.5:
        return math.ceil(val)
    return round(val)


update_wrapper = functools.update_wrapper
wraps = functools.wraps


def getargspec(f):
    full = inspect.getfullargspec(f)
    return full.args, full.varargs, full.varkw, full.defaults


unicode = str
