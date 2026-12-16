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
"""Number helpers of pandas_ta.utils: weights for weighted averages, combinatorics, regression, means."""
from __future__ import annotations

import math
import sys

import numpy as np
from pandas import DataFrame, Series

from ._core import verify_series

EPSILON = sys.float_info.epsilon


def combination(**kwargs) -> int:
    """n choose r (n + r - 1 choose r with repetition / multichoose)"""
    n = int(abs(kwargs.pop("n", 1)))
    r = int(abs(kwargs.pop("r", 0)))
    if kwargs.pop("repetition", False) or kwargs.pop("multichoose", False):
        n = n + r - 1
    r = min(n, n - r)
    if r == 0:
        return 1
    return math.prod(range(n, n - r, -1)) // math.prod(range(1, r + 1))


def erf(x):
    """Abramowitz-Stegun 7.1.26 approximation of the error function"""
    sign = 1 if x >= 0 else -1
    x = abs(x)
    t = 1.0 / (1.0 + 0.3275911 * x)
    poly = ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t
    return sign * (1.0 - poly * np.exp(-x * x))


def fibonacci(n: int = 2, **kwargs) -> np.ndarray:
    """the first Fibonacci numbers: 1, 1, 2, 3, ... (n of them), or 0, 1, 1, 2, ... (n + 1) with zero=True;
    weighted=True divides by their sum"""
    n = int(abs(n)) if n >= 0 else 2
    if kwargs.pop("zero", False):
        a, b = 0, 1
    else:
        n -= 1
        a, b = 1, 1
    seq = [a]
    for _ in range(n):
        a, b = b, a + b
        seq.append(a)
    out = np.array(seq)
    if kwargs.pop("weighted", False):
        total = np.sum(out)
        return out / total if total > 0 else out
    return out


def geometric_mean(series: Series) -> float:
    n = series.size
    if n < 1:
        return series.iloc[0]
    has_zeros = 0 in series.values
    if has_zeros:
        series = series.fillna(0) + 1
    if np.all(series > 0):
        mean = series.prod() ** (1 / n)
        return mean - 1 if has_zeros else mean
    return 0


def linear_regression(x: Series, y: Series) -> dict:
    x, y = verify_series(x), verify_series(y)
    if x.size != y.size:
        print(f"[X] Linear Regression X and y have unequal total observations: {x.size} != {y.size}")
        return {}
    from pandas_ta import Imports
    return _linear_regression_sklearn(x, y) if Imports["sklearn"] else _linear_regression_np(x, y)


def log_geometric_mean(series: Series) -> float:
    n = series.size
    if n < 2:
        return 0
    series = series.fillna(0) + 1
    if np.all(series > 0):
        return np.exp(np.log(series).sum() / n) - 1
    return 0


def pascals_triangle(n: int = None, **kwargs) -> np.ndarray:
    """row n of Pascal's triangle; weighted / inverse (1 - weight) variants"""
    n = int(abs(n)) if n is not None else 0
    row = np.array([combination(n=n, r=i) for i in range(n + 1)])
    w = row / np.sum(row)
    weighted, inverse = kwargs.pop("weighted", False), kwargs.pop("inverse", False)
    if weighted and inverse:
        return 1 - w
    if weighted:
        return w
    if inverse:
        return None
    return row


def symmetric_triangle(n: int = None, **kwargs):
    """1, 2, .., k, .., 2, 1 of length n (n >= 2), optionally divided by its sum"""
    n = int(abs(n)) if n is not None else 2
    tri = None
    if n == 2:
        tri = [1, 1]
    if n > 2:
        half = list(range(1, n // 2 + 1)) if n % 2 == 0 else list(range(1, (n + 1) // 2 + 1))
        tri = half + half[::-1] if n % 2 == 0 else half + half[:-1][::-1]
    if kwargs.pop("weighted", False) and isinstance(tri, list):
        return tri / np.sum(tri)
    return tri


def weights(w):
    """a raw-window function returning w . window"""
    def _dot(x):
        return np.dot(w, x)
    return _dot


def zero(x):
    return 0 if abs(x) < EPSILON else x


def df_error_analysis(dfA: DataFrame, dfB: DataFrame, **kwargs) -> DataFrame:
    corr = dfA.corr(dfB, method=kwargs.pop("corr_method", "pearson"))
    if kwargs.pop("plot", False):
        diff = dfA - dfB
        diff.hist()
        if diff[diff > 0].any():
            diff.plot(kind="kde")
    if kwargs.pop("triangular", False):
        return corr.where(np.triu(np.ones(corr.shape)).astype(bool))
    return corr


def _linear_regression_np(x: Series, y: Series) -> dict:
    result = {"a": np.nan, "b": np.nan, "r": np.nan, "t": np.nan, "line": np.nan}
    xs, ys = x.sum(), y.sum()
    if int(xs) != 0:
        r = np.corrcoef(x, y)[0, 1]
        m = x.size
        # the library divides with floor division here
        b = (m * (x * y).sum() - xs * ys) // (m * (x * x).sum() - xs * xs)
        a = y.mean() - b * x.mean()
        with np.errstate(divide="ignore", invalid="ignore"):
            result = {"a": a, "b": b, "r": r, "t": r / np.sqrt((1 - r * r) / (m - 2)), "line": a + b * x}
    return result


def _linear_regression_sklearn(x: Series, y: Series) -> dict:
    from sklearn.linear_model import LinearRegression
    X = DataFrame(x)
    lr = LinearRegression().fit(X, y=y)
    r = lr.score(X, y=y)
    a, b = lr.intercept_, lr.coef_[0]
    return {"a": a, "b": b, "r": r, "t": r / np.sqrt((1 - r * r) / (x.size - 2)), "line": a + b * x}
