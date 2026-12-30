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
"""quantrolean_shims/mytt.py against sums written out by hand

    python tests/PythonShims/test_mytt.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src/Shims/Python"))
from quantrolean_shims import mytt as M  # noqa: E402

rng = np.random.default_rng(7)
c = 100 + np.cumsum(rng.normal(size=300))
h, lo = c + rng.random(300), c - rng.random(300)


def follow(x, a):
    out = [x[0]]
    for v in x[1:]:
        out.append(a * v + (1 - a) * out[-1])
    return np.array(out)


def same(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    assert a.shape == b.shape and np.array_equal(np.isnan(a), np.isnan(b)) and np.allclose(a, b, equal_nan=True), (a[-3:], b[-3:])


same(M.REF(c, 2), np.r_[np.nan, np.nan, c[:-2]])
same(M.MA(c, 5), [np.nan if i < 4 else c[i - 4:i + 1].mean() for i in range(300)])
same(M.HHV(h, 7), [np.nan if i < 6 else h[i - 6:i + 1].max() for i in range(300)])
same(M.LLV(lo, 7), [np.nan if i < 6 else lo[i - 6:i + 1].min() for i in range(300)])
same(M.EMA(c, 12), follow(c, 2 / 13))
same(M.SMA(c, 9, 2), follow(c, 2 / 9))
dif, dea, bar = M.MACD(c)
same(dif, follow(c, 2 / 13) - follow(c, 2 / 27))
same(dea, follow(dif, .2))
same(bar, 2 * (dif - dea))
true = np.r_[np.nan, [max(h[i] - lo[i], abs(c[i - 1] - h[i]), abs(c[i - 1] - lo[i])) for i in range(1, 300)]]
same(M.ATR(c, h, lo, 14), [np.nan if i < 14 else true[i - 13:i + 1].mean() for i in range(300)])
move = np.diff(c)
same(M.RSI(c, 6)[1:], follow(np.maximum(move, 0), 1 / 6) / follow(np.abs(move), 1 / 6) * 100)
up = M.CROSS(M.MA(c, 3), M.MA(c, 10))
a, b = M.MA(c, 3), M.MA(c, 10)
assert up.sum() > 5 and all(up[i] == (a[i - 1] <= b[i - 1] and a[i] > b[i]) for i in range(1, 300))
assert M.CROSS(c, 100).shape == c.shape and M.EVERY(c > 0, 3)[-1] and not M.EXIST(c < 0, 3)[-1]
k, d, j = M.KDJ(c, h, lo)
assert np.nanmin(k) >= 0 and np.nanmax(k) <= 100
same(j, 3 * k - 2 * d)
print("test_mytt: passed")
