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
"""zipline.utils.preprocess: decorators that convert arguments before a function runs."""
import inspect
from functools import wraps

NO_DEFAULT = object()


def preprocess(*_unused, **processors):
    """decorator: process the named arguments with processor(func, argname, argvalue) before calling"""
    if _unused:
        raise TypeError("preprocess() doesn't accept positional arguments")

    def _decorator(f):
        sig = inspect.signature(f)
        unknown = set(processors) - set(sig.parameters)
        if unknown:
            raise TypeError("Got processors for unknown arguments: %s." % unknown)

        @wraps(f)
        def wrapper(*args, **kwargs):
            bound = sig.bind(*args, **kwargs)
            bound.apply_defaults()
            for name, proc in processors.items():
                bound.arguments[name] = proc(f, name, bound.arguments[name])
            return f(*bound.args, **bound.kwargs)
        return wrapper
    return _decorator


def call(f):
    """a processor that calls f on the argument value"""
    @wraps(f)
    def processor(func, argname, arg):
        return f(arg)
    return processor


def _noop(func, argname, arg):
    return arg
