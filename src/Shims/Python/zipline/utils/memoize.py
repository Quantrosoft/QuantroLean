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
"""zipline.utils.memoize: lazy attributes and small caches."""
from collections import OrderedDict
from functools import wraps
from weakref import WeakKeyDictionary


class lazyval(property):
    """a property computed once per instance"""

    def __init__(self, get):
        self._get = get
        self._cache = WeakKeyDictionary()
        super().__init__(self.__get__)
        self.__doc__ = get.__doc__

    def __get__(self, instance, owner=None):
        if instance is None:
            return self
        try:
            return self._cache[instance]
        except KeyError:
            self._cache[instance] = val = self._get(instance)
            return val
        except TypeError:
            return self._get(instance)

    def __set__(self, instance, value):
        raise AttributeError("Can't set read-only attribute.")

    def __delitem__(self, instance):
        del self._cache[instance]


class classlazyval(lazyval):
    def __get__(self, instance, owner=None):
        return super().__get__(owner, owner)


def weak_lru_cache(maxsize=100):
    def decorator(f):
        cache = OrderedDict()

        @wraps(f)
        def wrapper(*args, **kwargs):
            try:
                key = (args, tuple(sorted(kwargs.items())))
                return cache[key]
            except KeyError:
                pass
            except TypeError:
                return f(*args, **kwargs)
            v = cache[key] = f(*args, **kwargs)
            if len(cache) > maxsize:
                cache.popitem(last=False)
            return v
        return wrapper
    return decorator


def remember_last(f):
    return weak_lru_cache(1)(f)
