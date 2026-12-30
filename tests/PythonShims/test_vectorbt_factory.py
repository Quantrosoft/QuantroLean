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
"""vectorbt's IndicatorFactory.from_apply_func (vectorbt/indicators/factory.py): with keep_pd and to_2d=False the function gets each column as a Series with its index.

  python -I tests/PythonShims/test_vectorbt_factory.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import vectorbt as vbt  # noqa: E402

days = pd.date_range("2020-01-01", periods=30, freq="D")
close = pd.Series(np.arange(30.0) ** 1.5, days, name="Close")
seen = []


def mean(x, n):
    seen.append((type(x).__name__, x.index[0]))
    return x.rolling(n).mean()


maker = vbt.IndicatorFactory(input_names=["close"], param_names=["n"], output_names=["mean"])
got = maker.from_apply_func(mean, keep_pd=True, to_2d=False).run(close, n=[3, 5]).mean
want = maker.from_apply_func(lambda x, n: pd.DataFrame(x).rolling(n).mean().to_numpy()).run(close, n=[3, 5]).mean
ok = seen == [("Series", days[0])] * 2 and got.shape == (30, 2) and np.allclose(got, want, equal_nan=True)
print("all good" if ok else f"FAILED: {seen} {got.shape}")
sys.exit(not ok)
