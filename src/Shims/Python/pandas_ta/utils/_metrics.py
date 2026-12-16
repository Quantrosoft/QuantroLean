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
"""Performance metrics of pandas_ta.utils, as the library defines them (its own year of 252 trading days and its
own Sharpe / Sortino / Calmar variants; strategies that print or filter on them see the library's numbers)."""
from __future__ import annotations

import numpy as np
from pandas import Series, Timedelta

from ._core import verify_series
from ._math import linear_regression, log_geometric_mean
from ._time import total_time

_TRADING_DAYS = 252


def _returns(close, log):
    from pandas_ta.performance import log_return, percent_return
    return log_return(close=close) if log else percent_return(close=close)


def cagr(close: Series) -> float:
    close = verify_series(close)
    return (close.iloc[-1] / close.iloc[0]) ** (1 / total_time(close)) - 1


def calmar_ratio(close: Series, method: str = "percent", years: int = 3) -> float:
    if years <= 0:
        print("[!] calmar_ratio 'years' argument must be greater than zero.")
        return None
    close = verify_series(close)
    close = close[close.index > close.index[-1] - Timedelta(days=365.25 * years)]
    return cagr(close) / max_drawdown(close, method=method)


def downside_deviation(returns: Series, benchmark_rate: float = 0.0, tf: str = "years") -> float:
    returns = verify_series(returns)
    per_year = returns.shape[0] / total_time(returns, tf)
    bench = (1 + benchmark_rate) ** (1 / per_year) - 1
    down = bench - returns
    sq = (down[down > 0] ** 2).sum()
    return np.sqrt(sq / (returns.shape[0] - 1)) * np.sqrt(per_year)


def jensens_alpha(returns: Series, benchmark_returns: Series) -> float:
    returns, benchmark_returns = verify_series(returns), verify_series(benchmark_returns)
    benchmark_returns.interpolate(inplace=True)
    return linear_regression(benchmark_returns, returns)["a"]


def log_max_drawdown(close: Series) -> float:
    close = verify_series(close)
    return np.log(close.iloc[-1]) - np.log(close.iloc[0]) - max_drawdown(close, method="log")


def max_drawdown(close: Series, method: str = None, all: bool = False) -> float:
    from pandas_ta.performance import drawdown
    close = verify_series(close)
    top = drawdown(close).max()
    dd = {"dollar": top.iloc[0], "percent": top.iloc[1], "log": top.iloc[2]}
    if all:
        return dd
    return dd[method] if isinstance(method, str) and method in dd else dd["dollar"]


def optimal_leverage(close: Series, benchmark_rate: float = 0.0, period=_TRADING_DAYS, log: bool = False,
                     capital: float = 1.0, **kwargs) -> float:
    close = verify_series(close)
    kwargs.pop("use_cagr", False)
    r = _returns(close, log)
    mu, sd = period * r.mean(), np.sqrt(period) * r.std()
    return int(capital * sd ** (-2) * (mu - benchmark_rate))


def pure_profit_score(close: Series):
    close = verify_series(close)
    idx = Series(0, index=close.reset_index().index)
    r = linear_regression(idx, close)["r"]
    if r is not np.nan:
        return r * cagr(close)
    return 0


def sharpe_ratio(close: Series, benchmark_rate: float = 0.0, log: bool = False, use_cagr: bool = False,
                 period: int = _TRADING_DAYS) -> float:
    close = verify_series(close)
    r = _returns(close, log)
    if use_cagr:
        return cagr(close) / volatility(close, r, log=log)
    return (period * r.mean() - benchmark_rate) / (np.sqrt(period) * r.std())


def sortino_ratio(close: Series, benchmark_rate: float = 0.0, log: bool = False) -> float:
    close = verify_series(close)
    r = _returns(close, log)
    return (cagr(close) - benchmark_rate) / downside_deviation(r)


def volatility(close: Series, tf: str = "years", returns: bool = False, log: bool = False, **kwargs) -> float:
    close = verify_series(close)
    r = close if returns else _returns(close, log)
    # the library takes .std() of the scalar log-geometric mean here
    return log_geometric_mean(r).std()
