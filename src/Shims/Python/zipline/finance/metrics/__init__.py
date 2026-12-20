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
"""zipline.finance.metrics: the metric sets of a simulation."""
from .tracker import MetricsTracker

_metrics_sets = {}


def register(name, function=None):
    """register a metrics set factory under a name"""
    if function is None:
        return lambda f: register(name, f)
    if name in _metrics_sets:
        raise ValueError("metrics set %r is already registered" % name)
    _metrics_sets[name] = function
    return function


def unregister(name):
    try:
        del _metrics_sets[name]
    except KeyError as exc:
        raise ValueError("metrics set %r was not already registered" % name) from exc


def load(name):
    try:
        function = _metrics_sets[name]
    except KeyError as exc:
        raise ValueError("no metrics set registered as %r, options are: %r" % (name, sorted(_metrics_sets))) from exc
    return function()


metrics_sets = _metrics_sets


@register("default")
def default_metrics():
    return {"default"}


@register("none")
def none_metrics():
    return set()


__all__ = ["MetricsTracker", "load", "register", "unregister", "metrics_sets"]
