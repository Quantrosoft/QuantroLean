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
"""Return and drawdown series of pandas_ta (close-to-close, the library's definitions)."""
from __future__ import annotations

import numpy as np

from pandas_ta._kit import done, fill, frame, pint, tag
from pandas_ta.utils import get_offset, verify_series

_CAT = "performance"


def drawdown(close, offset=None, **kwargs):
    close = verify_series(close)
    offset = get_offset(offset)
    mx = close.cummax()
    dd = mx - close
    pct = 1 - close / mx
    with np.errstate(divide="ignore", invalid="ignore"):
        lg = np.log(mx) - np.log(close)
    parts = []
    for s in (dd, pct, lg):
        if offset != 0:
            s = s.shift(offset)
        parts.append(fill(s, kwargs))
    dd, pct, lg = parts
    tag(dd, "DD", _CAT)
    tag(pct, "DD_PCT", _CAT)
    tag(lg, "DD_LOG", _CAT)
    return frame({dd.name: dd, pct.name: pct, lg.name: lg}, "DD", _CAT)


def log_return(close, length=None, cumulative=None, offset=None, **kwargs):
    length = pint(length, 1)
    cumulative = bool(cumulative) if cumulative is not None and cumulative else False
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = np.log(close / close.iloc[0]) if cumulative else np.log(close / close.shift(length))
    return done(out, offset, kwargs, f"{'CUM' if cumulative else ''}LOGRET_{length}", _CAT)


def percent_return(close, length=None, cumulative=None, offset=None, **kwargs):
    length = pint(length, 1)
    cumulative = bool(cumulative) if cumulative is not None and cumulative else False
    close = verify_series(close, length)
    offset = get_offset(offset)
    if close is None:
        return None
    out = close / close.iloc[0] - 1 if cumulative else close.pct_change(length)
    return done(out, offset, kwargs, f"{'CUM' if cumulative else ''}PCTRET_{length}", _CAT)
