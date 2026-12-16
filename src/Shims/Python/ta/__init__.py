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
"""QuantroLean shim of the "ta" technical-analysis library (bukosabino ta 0.11 API) for strategies that
`import ta`: ta.momentum, ta.trend, ta.volatility, ta.volume, ta.others, ta.utils and the add_*_ta wrappers, same
names, defaults and results, computed here (full rolling windows through Lean, see quantrolean_shims.rolling)."""
from ta.wrapper import (add_all_ta_features, add_momentum_ta, add_others_ta, add_trend_ta, add_volatility_ta,
                        add_volume_ta)

__version__ = "0.11.0"

__all__ = [
    "add_all_ta_features",
    "add_momentum_ta",
    "add_others_ta",
    "add_trend_ta",
    "add_volatility_ta",
    "add_volume_ta",
]
