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
"""zipline.utils.functional"""
from functools import reduce


def mapall(funcs, seq):
    for func in funcs:
        for elem in seq:
            yield func(elem)


def same(*values):
    if not values:
        return True
    first, rest = values[0], values[1:]
    return all(value == first for value in rest)


def dzip_exact(*dicts):
    if not same(*[d.keys() for d in dicts]):
        raise ValueError("dict keys not all equal")
    return {k: tuple(d[k] for d in dicts) for k in dicts[0]}


def unzip(seq, elem_len=None):
    ret = tuple(zip(*seq))
    if ret:
        return ret
    if elem_len is None:
        raise ValueError("cannot unzip empty sequence without 'elem_len'")
    return ((),) * elem_len


def getattrs(value, attrs, default=None):
    try:
        for attr in attrs:
            value = getattr(value, attr)
    except AttributeError:
        if default is None:
            raise
        value = default
    return value


def set_attribute(name, value):
    def decorator(f):
        setattr(f, name, value)
        return f
    return decorator


def foldr(f, seq, default=None):
    return reduce(lambda a, b: f(b, a), reversed(seq), default)


def invert(d):
    out = {}
    for k, v in d.items():
        out.setdefault(v, set()).add(k)
    return out
