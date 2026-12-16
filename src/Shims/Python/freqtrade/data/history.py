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
"""history loading: the engine's bar loader stands behind it"""
from __future__ import annotations

_loader = None   # set by the engine: fn(pair, timeframe) -> DataFrame


def load_pair_history(pair: str, timeframe: str, datadir=None, *, timerange=None, fill_up_missing: bool = True,
                      drop_incomplete: bool = False, startup_candles: int = 0, data_format=None, candle_type=None):
    if _loader is None:
        raise RuntimeError("no bar loader: load_pair_history works inside a QuantroLean run only")
    return _loader(pair, timeframe)


def load_data(datadir, timeframe, pairs, **kwargs):
    return {p: load_pair_history(p, timeframe, datadir) for p in pairs}
