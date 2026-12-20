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
"""zipline.utils.cache"""
import pandas as pd  # noqa: F401


class Expired(Exception):
    """a CachedObject has expired"""


_ALWAYS_EXPIRED = object()


class CachedObject:
    def __init__(self, value, expires):
        self._value = value
        self._expires = expires

    @classmethod
    def expired(cls):
        return cls(_ALWAYS_EXPIRED, _ALWAYS_EXPIRED)

    def unwrap(self, dt):
        expires = self._expires
        if expires is _ALWAYS_EXPIRED or expires < dt:
            raise Expired(self._expires)
        return self._value

    def _unsafe_get_value(self):
        return self._value


class ExpiringCache:
    def __init__(self, cache=None, cleanup=lambda value_to_clean: None):
        self._cache = cache if cache is not None else {}
        self.cleanup = cleanup

    def get(self, key, dt):
        try:
            return self._cache[key].unwrap(dt)
        except Expired:
            self.cleanup(self._cache[key]._unsafe_get_value())
            del self._cache[key]
            raise KeyError(key)

    def set(self, key, value, expiration_dt):
        self._cache[key] = CachedObject(value, expiration_dt)


class dataframe_cache(dict):
    pass
