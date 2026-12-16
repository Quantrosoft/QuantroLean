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
"""Heikin-Ashi candles as a frame with open / high / low / close (and volume when present)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def heikinashi(bars: pd.DataFrame) -> pd.DataFrame:
    o, h, l_, c = (bars[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    ha_c = (o + h + l_ + c) / 4
    ha_o = np.empty(len(o))
    if len(o):
        ha_o[0] = (o[0] + c[0]) / 2
        for i in range(1, len(o)):
            ha_o[i] = (ha_o[i - 1] + ha_c[i - 1]) / 2
    data = {"open": ha_o, "high": np.maximum.reduce([h, ha_o, ha_c]), "low": np.minimum.reduce([l_, ha_o, ha_c]),
            "close": ha_c}
    if "volume" in bars:
        data["volume"] = bars["volume"].to_numpy()
    out = pd.DataFrame(data, index=bars.index)
    if "date" in bars:
        out.insert(0, "date", bars["date"].to_numpy())
    return out
