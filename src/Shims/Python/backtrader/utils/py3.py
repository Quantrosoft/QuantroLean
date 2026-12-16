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
"""Python 2/3 helpers scripts still import."""
import itertools
import queue  # noqa: F401
import sys
import urllib.parse as urlparse  # noqa: F401
import urllib.request as urllib2  # noqa: F401
from io import StringIO  # noqa: F401

PY2 = False
string_types = (str,)
integer_types = (int,)
long = int
unicode = str
range = range
zip = zip
map = map
filter = filter
cmp = lambda a, b: (a > b) - (a < b)  # noqa: E731
bytes = bytes
bstr = bytes
MAXINT = sys.maxsize
MAXFLOAT = sys.float_info.max
MINFLOAT = sys.float_info.min  # the smallest positive float, as backtrader has it
MININT = -sys.maxsize - 1
winreg = None


def iterkeys(d):
    return iter(d.keys())


def itervalues(d):
    return iter(d.values())


def iteritems(d):
    return iter(d.items())


def keys(d):
    return list(d.keys())


def values(d):
    return list(d.values())


def items(d):
    return list(d.items())


def with_metaclass(meta, *bases):
    class Metaclass(meta):
        def __new__(cls, name, this_bases, d):
            return meta(name, bases, d)
    return type.__new__(Metaclass, "temporary_class", (), {})


izip = zip
imap = map
ifilter = filter
_ = itertools
