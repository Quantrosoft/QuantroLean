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
"""jesse.services.cache: `cached`, the per-execution memo for strategy methods.

While the strategy executes (self._is_executing), a decorated method's results are kept per argument tuple in an
lru_cache (so the arguments must be hashable, as in jesse); Strategy clears every such cache before and after each
execution. Outside an execution the method runs uncached."""
from functools import lru_cache


def cached(method):
    def decorated(self, *args, **kwargs):
        if not self._is_executing:
            return method(self, *args, **kwargs)
        memo = self._cached_methods.get(method)
        if memo is None:
            memo = lru_cache()(method)
            self._cached_methods[method] = memo
        return memo(self, *args, **kwargs)

    return decorated
