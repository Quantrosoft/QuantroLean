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
"""zipline.utils.input_validation: argument checks and conversions used as preprocess processors."""
import datetime
from collections import OrderedDict
from functools import partial, wraps

import numpy as np
import pandas as pd

from .preprocess import call, preprocess

NoneType = type(None)


def _qualified_name(obj):
    module = getattr(obj, "__module__", None)
    name = getattr(obj, "__qualname__", getattr(obj, "__name__", repr(obj)))
    if module in ("builtins", None):
        return name
    return "%s.%s" % (module, name)


def verify_indices_all_unique(obj):
    axis_names = [("index",), ("index", "columns"), ("items", "major_axis", "minor_axis")][obj.ndim - 1]
    for axis_name, index in zip(axis_names, obj.axes):
        if index.is_unique:
            continue
        raise ValueError("Duplicate entries in {type}.{axis}: {dupes}.".format(
            type=type(obj).__name__, axis=axis_name, dupes=sorted(index[index.duplicated()])))
    return obj


def optionally(preprocessor):
    @wraps(preprocessor)
    def wrapper(func, argname, arg):
        return arg if arg is None else preprocessor(func, argname, arg)
    return wrapper


def ensure_upper_case(func, argname, arg):
    if isinstance(arg, str):
        return arg.upper()
    raise TypeError("{0}() expected argument '{1}' to be a string, but got {2} instead.".format(
        func.__name__, argname, arg))


def ensure_dtype(func, argname, arg):
    try:
        return np.dtype(arg)
    except TypeError as exc:
        raise TypeError("{func}() couldn't convert argument {argname}={arg!r} to a numpy dtype.".format(
            func=_qualified_name(func), argname=argname, arg=arg)) from exc


def ensure_timezone(func, argname, arg):
    from zoneinfo import ZoneInfo
    if isinstance(arg, datetime.tzinfo):
        return arg
    if isinstance(arg, str):
        return ZoneInfo(arg)
    raise TypeError("{func}() couldn't convert argument {argname}={arg!r} to a timezone.".format(
        func=_qualified_name(func), argname=argname, arg=arg))


def ensure_timestamp(func, argname, arg):
    try:
        return pd.Timestamp(arg)
    except ValueError as exc:
        raise TypeError("{func}() couldn't convert argument {argname}={arg!r} to a pandas Timestamp.\n"
                        "Original error was: {t}: {e}".format(func=_qualified_name(func), argname=argname, arg=arg,
                                                               t=_qualified_name(type(exc)), e=exc)) from exc


def expect_dtypes(__funcname=None, **named):
    def _expect(f):
        return f
    return _expect


def _type_names(types):
    return " or ".join(_qualified_name(t) for t in types) if isinstance(types, tuple) else _qualified_name(types)


def expect_types(__funcname=None, **named):
    """decorator: the named arguments must be of the given types"""
    for name, type_ in named.items():
        if not isinstance(type_, (type, tuple)):
            raise TypeError("expect_types() expected a type or tuple of types for argument '{name}', but got {type_} "
                            "instead.".format(name=name, type_=type_))

    def _expect_type(type_):
        def _check(func, argname, argvalue):
            if isinstance(argvalue, type_):
                return argvalue
            fname = __funcname if isinstance(__funcname, str) else _qualified_name(func)
            raise TypeError("{fname}() expected a value of type {types} for argument '{argname}', but got {got} "
                            "instead.".format(fname=fname, types=_type_names(type_), argname=argname,
                                              got=type(argvalue).__name__))
        return _check

    return preprocess(**{k: _expect_type(v) for k, v in named.items()})


def optional(type_):
    """a type or None"""
    return (type_ + (NoneType,)) if isinstance(type_, tuple) else (type_, NoneType)


def expect_element(__funcname=None, **named):
    def _expect_element(collection):
        if isinstance(collection, (set, frozenset)):
            collection_for_error_message = tuple(sorted(collection))
        else:
            collection_for_error_message = collection

        def _check(func, argname, argvalue):
            if argvalue in collection:
                return argvalue
            fname = __funcname if isinstance(__funcname, str) else _qualified_name(func)
            raise ValueError("{fname}() expected a value in {collection} for argument '{argname}', but got {value} "
                             "instead.".format(fname=fname, collection=collection_for_error_message,
                                               argname=argname, value=repr(argvalue)))
        return _check

    return preprocess(**{k: _expect_element(v) for k, v in named.items()})


def _expect_bounded(make_bounded_check, __funcname=None, **named):
    def _make(bounds):
        lower, upper = bounds

        def _check(func, argname, argvalue):
            if make_bounded_check(lower, upper)(argvalue):
                return argvalue
            fname = __funcname if isinstance(__funcname, str) else _qualified_name(func)
            raise ValueError("{fname}() expected a value {bounds} for argument '{argname}', but got {value} "
                             "instead.".format(fname=fname, bounds="in the range %s" % (bounds,), argname=argname,
                                               value=argvalue))
        return _check
    return preprocess(**{k: _make(v) for k, v in named.items()})


def expect_bounded(__funcname=None, **named):
    def make_check(lower, upper):
        return lambda v: (lower is None or lower <= v) and (upper is None or v <= upper)
    return _expect_bounded(make_check, __funcname=__funcname, **named)


def expect_strictly_bounded(__funcname=None, **named):
    def make_check(lower, upper):
        return lambda v: (lower is None or lower < v) and (upper is None or v < upper)
    return _expect_bounded(make_check, __funcname=__funcname, **named)


def expect_dimensions(__funcname=None, **dimensions):
    def _expect_dimension(expected_ndim):
        def _check(func, argname, argvalue):
            actual_ndim = argvalue.ndim
            if actual_ndim != expected_ndim:
                fname = __funcname if isinstance(__funcname, str) else _qualified_name(func)
                if actual_ndim == 0:
                    actual_repr = "scalar"
                else:
                    actual_repr = "%d-D array" % actual_ndim
                raise ValueError("{func}() expected a {expected:d}-D array for argument {argname!r}, but got a "
                                 "{actual} instead.".format(func=fname, expected=expected_ndim, argname=argname,
                                                            actual=actual_repr))
            return argvalue
        return _check
    return preprocess(**{k: _expect_dimension(v) for k, v in dimensions.items()})


def coerce(from_, to, **to_kwargs):
    def preprocessor(func, argname, arg):
        if isinstance(arg, from_):
            return to(arg, **to_kwargs)
        return arg
    return preprocessor


def coerce_types(**kwargs):
    def _coerce(types):
        return coerce(*types)
    return preprocess(**{k: _coerce(v) for k, v in kwargs.items()})


class error_keywords:
    def __init__(self, *args, **kwargs):
        self.messages = kwargs

    def __call__(self, func):
        @wraps(func)
        def assert_keywords_and_call(*args, **kwargs):
            for field, message in self.messages.items():
                if field in kwargs:
                    raise TypeError(message)
            return func(*args, **kwargs)
        return assert_keywords_and_call


coerce_string = partial(coerce, str)


def validate_keys(dict_, expected, funcname):
    expected = set(expected)
    received = set(dict_)
    missing = expected - received
    if missing:
        raise ValueError("Missing keys in {}:\nExpected Keys: {}\nReceived Keys: {}".format(
            funcname, sorted(expected), sorted(received)))
    unexpected = received - expected
    if unexpected:
        raise ValueError("Unexpected keys in {}:\nExpected Keys: {}\nReceived Keys: {}".format(
            funcname, sorted(expected), sorted(received)))


__all__ = ["call", "coerce", "coerce_string", "coerce_types", "ensure_dtype", "ensure_timestamp",
           "ensure_timezone", "ensure_upper_case", "error_keywords", "expect_bounded", "expect_dimensions",
           "expect_dtypes", "expect_element", "expect_strictly_bounded", "expect_types", "optional", "optionally",
           "preprocess", "validate_keys", "verify_indices_all_unique", "OrderedDict"]
