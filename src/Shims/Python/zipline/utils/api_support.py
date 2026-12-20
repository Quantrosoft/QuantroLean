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
"""zipline.utils.api_support: the bridge from zipline.api functions to the running algorithm."""
from functools import wraps

from .. import api
from .algo_instance import get_algo_instance, set_algo_instance


class ZiplineAPI:
    """context manager that makes an algorithm the target of the zipline.api functions"""

    def __init__(self, algo_instance):
        self.algo_instance = algo_instance

    def __enter__(self):
        self.old_algo_instance = get_algo_instance()
        set_algo_instance(self.algo_instance)

    def __exit__(self, _type, _value, _tb):
        set_algo_instance(self.old_algo_instance)


def api_method(f):
    """export f as zipline.api.<name>: it calls the method of the running algorithm"""
    @wraps(f)
    def wrapped(*args, **kwargs):
        algo_instance = get_algo_instance()
        if algo_instance is None:
            raise RuntimeError("zipline api method %s must be called during a simulation." % f.__name__)
        return getattr(algo_instance, f.__name__)(*args, **kwargs)
    setattr(api, f.__name__, wrapped)
    api.__all__.append(f.__name__)
    f.is_api_method = True
    return f


def require_not_initialized(exception):
    def decorator(method):
        @wraps(method)
        def wrapped_method(self, *args, **kwargs):
            if self.initialized:
                raise exception
            return method(self, *args, **kwargs)
        return wrapped_method
    return decorator


def require_initialized(exception):
    def decorator(method):
        @wraps(method)
        def wrapped_method(self, *args, **kwargs):
            if not self.initialized:
                raise exception
            return method(self, *args, **kwargs)
        return wrapped_method
    return decorator


def disallowed_in_before_trading_start(exception):
    def decorator(method):
        @wraps(method)
        def wrapped_method(self, *args, **kwargs):
            if self._in_before_trading_start:
                raise exception
            return method(self, *args, **kwargs)
        return wrapped_method
    return decorator


def allowed_only_in_before_trading_start(exception):
    def decorator(method):
        @wraps(method)
        def wrapped_method(self, *args, **kwargs):
            if not self._in_before_trading_start:
                raise exception
            return method(self, *args, **kwargs)
        return wrapped_method
    return decorator


__all__ = ["ZiplineAPI", "api_method", "require_not_initialized", "require_initialized",
           "disallowed_in_before_trading_start", "allowed_only_in_before_trading_start", "set_algo_instance",
           "get_algo_instance"]
