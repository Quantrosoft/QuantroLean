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
"""Signal generators: random entries and exits (vbt.RAND, from_random_signals). The draws come from numpy's
generator seeded with `seed`; they are not the original's draws."""
from __future__ import annotations

import numpy as np
import pandas as pd


def random_signals(close, n=None, prob=None, entry_prob=None, exit_prob=None, seed=None):
    rng = np.random.default_rng(seed)
    idx = close.index
    m = len(idx)
    if n is not None:
        en = np.zeros(m, bool)
        ex = np.zeros(m, bool)
        pos = 0
        picks = np.sort(rng.choice(np.arange(0, m - 1, 2), size=min(int(n), (m - 1) // 2), replace=False))
        for p in picks:
            if p >= pos:
                en[p] = True
                q = p + 1 + int(rng.integers(0, 1))
                ex[min(q, m - 1)] = True
                pos = q + 1
    else:
        pe = entry_prob if entry_prob is not None else prob
        px = exit_prob if exit_prob is not None else prob
        en = rng.random(m) < (pe or 0)
        ex = rng.random(m) < (px or 0)
    return pd.Series(en, index=idx), pd.Series(ex, index=idx)
