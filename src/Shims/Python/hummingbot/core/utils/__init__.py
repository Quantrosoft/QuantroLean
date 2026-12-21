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
"""Small helpers: an async TTL cache decorator, DataFrame to text without exponents, a free local port."""
import errno
import functools
import socket
import time

import numpy as np
import pandas as pd


def async_ttl_cache(ttl: int = 3600, maxsize: int = 1):
    """caches the coroutine's result per argument set for ttl seconds (wall time), at most maxsize entries"""
    def decorator(fn):
        cache = {}

        @functools.wraps(fn)
        async def memoize(*args, **kwargs):
            key = str((args, kwargs))
            now = time.monotonic()
            hit = cache.get(key)
            if hit is not None and hit[0] > now:
                return hit[1]
            value = await fn(*args, **kwargs)
            if key not in cache and len(cache) >= maxsize:
                cache.pop(next(iter(cache)))
            cache[key] = (now + ttl, value)
            return value

        memoize.cache_clear = lambda: cache.clear()
        return memoize

    return decorator


def map_df_to_str(df: pd.DataFrame) -> pd.DataFrame:
    """floats printed positionally without trailing zeros, everything as text"""
    def fmt(x):
        return np.format_float_positional(x, trim="-") if isinstance(x, float) else x
    return df.apply(lambda series: series.map(fmt)).astype(str)


def detect_available_port(starting_port: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        port = starting_port
        while port < 65535:
            try:
                s.bind(("127.0.0.1", port))
                break
            except OSError as e:
                if e.errno == errno.EADDRINUSE:
                    port += 1
                    continue
        return port
