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
"""Strictly increasing nonces from the wall time (or a given timestamp) at second, millisecond or microsecond
precision; client order ids end with one."""
import time
import warnings
from typing import Optional, Union


class NonceCreator:
    SECONDS_PRECISION = 1
    MILLISECONDS_PRECISION = 1000
    MICROSECONDS_PRECISION = 1000000

    def __init__(self, precision: int):
        self._precision = int(precision)
        self._last_tracking_nonce = 0

    @classmethod
    def for_seconds(cls):
        return cls(precision=cls.SECONDS_PRECISION)

    @classmethod
    def for_milliseconds(cls):
        return cls(precision=cls.MILLISECONDS_PRECISION)

    @classmethod
    def for_microseconds(cls):
        return cls(precision=cls.MICROSECONDS_PRECISION)

    def get_tracking_nonce(self, timestamp: Optional[Union[float, int]] = None) -> int:
        candidate = int((timestamp or self._time()) * self._precision)
        if candidate > self._last_tracking_nonce:
            self._last_tracking_nonce = candidate
        else:
            self._last_tracking_nonce += 1
        return self._last_tracking_nonce

    @staticmethod
    def _time() -> float:
        return time.time()


_milliseconds_nonce_provider = NonceCreator.for_milliseconds()
_microseconds_nonce_provider = NonceCreator.for_microseconds()


def get_tracking_nonce() -> int:
    return _microseconds_nonce_provider.get_tracking_nonce()


def get_tracking_nonce_low_res() -> int:
    warnings.warn(message="This method has been deprecate in favor of NonceCreator.", category=DeprecationWarning)
    return _milliseconds_nonce_provider.get_tracking_nonce()
