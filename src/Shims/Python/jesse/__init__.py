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
"""QuantroLean jesse shim: runs jesse strategies through jesse's research backtest, with the behaviour of jesse 3.7.7
(and its jesse-rust 1.3.1 kernels) as measured by the probes in quantrolean_shims/probes/jesse.

Scope: the backtest path the corpus worker (quantrolean_shims/run_jesse.py) uses - research.backtest on 1-minute rows
with gaps (the timestamp replay), futures or spot exchanges, the strategy API, indicators, utils and helpers the corpus
strategies call. Live trading, the dashboard, databases, optimisation and the CLI are not part of it; their modules
are absent, so importing them fails as an import of a missing module."""
import os

JESSE_DIR = os.path.dirname(os.path.abspath(__file__))


def __getattr__(name):
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
