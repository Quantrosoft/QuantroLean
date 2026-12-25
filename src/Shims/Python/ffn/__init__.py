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
"""ffn for QuantroLean strategies: the figures and the portfolio weights scripts take from `ffn` or `bt.ffn`, computed with numpy, scipy
and scikit-learn. As with the original, every function that works on prices or returns is a method of pandas objects as well
(`prices.to_returns()`, `prices.rebase()`, `returns.calc_inv_vol_weights()`)."""
from __future__ import annotations

import math
import re
import types

import numpy as np
import pandas as pd

YEAR = 365.25
get_prices = None               # the worker's: (list of tickers, **arguments) -> a table of prices


# ------------------------------------------------------------------------------------------------ prices and returns
def to_returns(prices):
    return prices / prices.shift(1) - 1


def to_log_returns(prices):
    return np.log(prices / prices.shift(1))


def to_price_index(returns, start=100):
    return (returns.replace(to_replace=np.nan, value=0) + 1).cumprod() * start


def rebase(prices, value=100):
    if isinstance(prices, pd.DataFrame):
        return prices.apply(lambda x: x / x.loc[x.first_valid_index()] * value if x.first_valid_index() is not None else x)
    return prices / prices.iloc[0] * value


def to_drawdown_series(prices):
    p = prices.copy().ffill()
    return p / p.cummax() - 1


def calc_max_drawdown(prices):
    return (prices / prices.expanding(min_periods=1).max()).min() - 1


def year_frac(start, end) -> float:
    if start > end:
        raise ValueError("start cannot be larger than end")
    return (pd.Timestamp(end) - pd.Timestamp(start)).total_seconds() / (YEAR * 86400)


def calc_total_return(prices):
    return prices.iloc[-1] / prices.iloc[0] - 1


def calc_cagr(prices):
    y = year_frac(prices.index[0], prices.index[-1])
    return (prices.iloc[-1] / prices.iloc[0]) ** (1 / y) - 1 if y else float("nan")


def calc_mtd(daily, monthly=None):
    p = daily[daily.index < daily.index[-1].replace(day=1).normalize()]
    return daily.iloc[-1] / (p.iloc[-1] if len(p) else daily.iloc[0]) - 1


def calc_ytd(daily, yearly=None):
    p = daily[daily.index < daily.index[-1].replace(month=1, day=1).normalize()]
    return daily.iloc[-1] / (p.iloc[-1] if len(p) else daily.iloc[0]) - 1


def infer_nperiods(data, annualization_factor=None):
    if len(data) < 3:
        return None
    gap = float(np.median(np.diff(data.index.values).astype("timedelta64[s]").astype(float))) / 86400
    for days, n in ((1.5, annualization_factor or 252), (8, 52), (35, 12), (100, 4), (400, 1)):
        if gap <= days:
            return n
    return None


def annualize(returns, durations, one_year=365.0):
    return (1.0 + returns) ** (one_year / durations) - 1.0


def deannualize(returns, nperiods):
    return np.power(1 + returns, 1.0 / nperiods) - 1.0


def to_excess_returns(returns, rf, nperiods=None):
    if isinstance(rf, (int, float)) and nperiods is not None:
        rf = deannualize(rf, nperiods)
    return returns - rf


def calc_sharpe(returns, rf=0.0, nperiods=None, annualize=True):
    er = to_excess_returns(returns, rf, nperiods)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = er.mean() / er.std(ddof=1)
    return s * np.sqrt(nperiods or infer_nperiods(returns) or 1) if annualize else s


calc_risk_return_ratio = calc_sharpe


def calc_sortino_ratio(returns, rf=0.0, nperiods=None, annualize=True):
    er = to_excess_returns(returns, rf, nperiods)
    down = np.minimum(er, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = er.mean() / np.sqrt((down ** 2).mean())
    return s * np.sqrt(nperiods or infer_nperiods(returns) or 1) if annualize else s


def calc_calmar_ratio(prices):
    d = calc_max_drawdown(prices)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.divide(calc_cagr(prices), abs(d))


def calc_information_ratio(returns, benchmark_returns):
    d = returns - benchmark_returns
    s = d.std(ddof=1)
    return d.mean() / s if s else 0.0


def calc_prob_mom(returns, other_returns):
    from scipy.stats import t
    return t.cdf(calc_information_ratio(returns, other_returns) * math.sqrt(len(returns)), len(returns) - 1)


def drawdown_details(drawdown, index_type=None):
    """one row for each fall: Start, End, Length (days), drawdown"""
    v = np.nan_to_num(drawdown.to_numpy(float))
    under = np.r_[False, v < 0, False]
    a, b = np.flatnonzero(under[1:] & ~under[:-1]), np.flatnonzero(under[:-1] & ~under[1:])
    rows = []
    for i, j in zip(a, b):
        j = min(j, len(v) - 1)
        rows.append([drawdown.index[i], drawdown.index[j], (drawdown.index[j] - drawdown.index[i]).days, v[i:j + 1].min()])
    return pd.DataFrame(rows, columns=["Start", "End", "Length", "drawdown"]) if rows else None


def to_monthly(series, method="ffill", how="end"):
    return series.resample("ME" if how == "end" else "MS").last().ffill()


def asfreq_actual(series, freq, method="ffill", how="end", normalize=False):
    return series.resample(freq).last().ffill()


def merge(*series):
    out = [pd.DataFrame(s) for s in series]
    return pd.concat(out, axis=1)


def drop_duplicate_cols(df):
    names = pd.unique(np.asarray(df.columns, dtype=object))
    return pd.concat({n: (df[n] if isinstance(df[n], pd.Series) else df[n][[*df[n].columns]].iloc[:, int(np.argmax(df[n].count().to_numpy()))]) for n in names}, axis=1)


def winsorize(x, axis=0, limits=0.01):
    from scipy.stats.mstats import winsorize as w
    f = lambda s: pd.Series(np.asarray(w(s.to_numpy(), limits=limits)), index=s.index)
    return x.apply(f, axis=axis) if isinstance(x, pd.DataFrame) else f(x)


def rollapply(data, window, fn):
    out = data.copy()
    out[:] = np.nan
    for i in range(window, len(data) + 1):
        out.iloc[i - 1] = fn(data.iloc[i - window:i])
    return out


def get_num_days_required(offset, period="d", perc_required=0.90, annualization_factor=252):
    x = pd.Timestamp("2010-01-01")
    days = (x + offset - x).days * annualization_factor / 365
    need = days * perc_required if period == "d" else days * perc_required / (21 if period == "m" else 252)
    return need


def get(tickers, provider=None, common_dates=True, forward_fill=False, clean_tickers=True, column_names=None, ticker_field_sep=":", mrefresh=False, existing=None, **kwargs):
    """closing prices of tickers ("spy,agg" or a list), one column each, named in small letters without signs"""
    names = [t.strip() for t in tickers.split(",")] if isinstance(tickers, str) else [str(t) for t in tickers]
    p = get_prices([n for n in names if n], **{k: v for k, v in kwargs.items() if k in ("start", "end", "interval")})
    p.columns = list(column_names) if column_names else [clean_ticker(n) for n in names if n] if clean_tickers else [n for n in names if n]
    if existing is not None:
        p = merge(existing, p)
    if common_dates:
        p = p.dropna()
    return p.ffill() if forward_fill else p


def clean_ticker(ticker: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "", str(ticker).split(" ")[0]).lower()


def clean_tickers(tickers):
    return [clean_ticker(t) for t in tickers]


# ------------------------------------------------------------------------------------------------ weights
def covariance(returns, method="ledoit-wolf"):
    if method == "standard":
        return returns.cov().to_numpy()
    if method == "ledoit-wolf":
        from sklearn.covariance import ledoit_wolf
        return ledoit_wolf(returns)[0]
    raise NotImplementedError("covar_method not implemented")


def calc_inv_vol_weights(returns):
    v = 1.0 / returns.std(ddof=1)
    v[np.isinf(v)] = np.nan
    return v / v.sum()


def calc_mean_var_weights(returns, weight_bounds=(0.0, 1.0), rf=0.0, covar_method="ledoit-wolf", options=None):
    """the weights with the best ratio of mean to deviation"""
    from scipy.optimize import minimize
    n, mean, cov = len(returns.columns), returns.mean().to_numpy(), covariance(returns, covar_method)

    def bad(w):
        return -(w @ mean - rf) / max(math.sqrt(max(w @ cov @ w, 0)), 1e-300)

    r, best = None, math.inf
    for start in (np.ones(n) / n, None):            # a second try from where the first one stopped
        r = minimize(bad, r.x if start is None else start, method="SLSQP", constraints={"type": "eq", "fun": lambda w: w.sum() - 1.0}, bounds=[weight_bounds] * n, options=options)
        if r.success or abs(r.x.sum() - 1) < 1e-6 and best - r.fun < 1e-6:
            break
        best = r.fun
    else:
        raise Exception(r.message)
    return pd.Series(r.x, index=returns.columns)


def calc_erc_weights(returns, initial_weights=None, risk_weights=None, covar_method="ledoit-wolf", risk_parity_method="ccd", maximum_iterations=100, tolerance=1e-8):
    """long weights whose shares of the risk are equal (or `risk_weights`): the lowest w'Cw/2 - sum(b log w), one weight after the other"""
    n, c = len(returns.columns), covariance(returns, covar_method)
    b = np.ones(n) / n if risk_weights is None else np.asarray(risk_weights, float)
    w = 1 / np.sqrt(np.diag(c)) if initial_weights is None else np.asarray(initial_weights, float)
    w = w / w.sum()
    w = w / math.sqrt(w @ c @ w)
    for _ in range(max(int(maximum_iterations), 1) * 10):
        old = w.copy()
        for i in range(n):
            q = c[i] @ w - c[i, i] * w[i]
            w[i] = (-q + math.sqrt(q * q + 4 * c[i, i] * b[i])) / (2 * c[i, i])
        if np.abs(w / w.sum() - old / old.sum()).max() < tolerance:
            break
    else:
        raise ValueError(f"No solution found after {maximum_iterations} iterations.")
    return pd.Series(w / w.sum(), index=returns.columns, name="erc")


def limit_weights(weights, limit=0.1):
    """no weight above `limit`, what is cut goes to the others in proportion"""
    if 1.0 / limit > len(weights):
        raise ValueError("invalid limit -> 1 / limit must be <= len(weights)")
    w = pd.Series(weights, dtype=float)
    if np.round(w.sum(), 1) != 1.0:
        raise ValueError(f"Expecting weights (that sum to 1) - sum is {w.sum():.4f}")
    for _ in range(len(w) + 1):
        over = w > limit + 1e-15
        if not over.any():
            break
        rest = w < limit
        spare = (w[over] - limit).sum()
        w[over] = limit
        if not rest.any() or w[rest].sum() <= 0:
            break
        w[rest] += w[rest] / w[rest].sum() * spare
    return w


def random_weights(n, bounds=(0.0, 1.0), total=1.0):
    low, high = bounds
    if high < low or n * high < total or n * low > total:
        raise ValueError("solution not possible with given n and bounds")
    w, left = [0.0] * n, -float(total)
    for i in range(n - 1):
        k = n - i - 1
        a, b = -left - k * high, -left - k * low
        w[i] = np.random.uniform(max(a, low), min(b, high))
        left += w[i]
    w[-1] = -left
    np.random.shuffle(w)
    return w


# ------------------------------------------------------------------------------------------------ the report on a price series
ROWS = ["start", "end", "rf", "total_return", "cagr", "max_drawdown", "calmar", "mtd", "three_month", "six_month", "ytd", "one_year", "three_year", "five_year", "ten_year", "incep"]
ROWS += [f"{s}_{k}" for s in ("daily", "monthly", "yearly") for k in ("sharpe", "sortino", "mean", "vol", "skew", "kurt")]
ROWS[ROWS.index("monthly_sharpe"):ROWS.index("monthly_sharpe")] = ["best_day", "worst_day"]
ROWS[ROWS.index("yearly_sharpe"):ROWS.index("yearly_sharpe")] = ["best_month", "worst_month"]
ROWS += ["best_year", "worst_year", "avg_drawdown", "avg_drawdown_days", "avg_up_month", "avg_down_month", "win_year_perc", "twelve_month_win_perc"]


class PerformanceStats:
    """the figures of one series of prices, each an attribute and a row of `stats`"""

    def __init__(self, prices, rf=0.0, annualization_factor=252):
        self.prices, self.name, self.rf, self.annualization_factor = prices, prices.name, rf, annualization_factor
        self._update(prices)

    def set_riskfree_rate(self, rf):
        self.rf = rf
        self._update(self.prices)

    def _update(self, p):
        for k in ROWS:
            if k != "rf":
                setattr(self, k, float("nan"))
        p = p.dropna()
        self.return_table, self.lookback_returns, self.drawdown_details = pd.DataFrame(), pd.Series(dtype=float), None
        self.daily_prices = self.monthly_prices = self.yearly_prices = p
        self.returns = self.log_returns = self.drawdown = p * 0
        if len(p):
            self.start, self.end = p.index[0], p.index[-1]
        if len(p) > 1:
            self._figures(p)
        self.stats = pd.Series({k: getattr(self, k) for k in ROWS}, dtype=object)

    def _figures(self, p):
        rf, n = self.rf if isinstance(self.rf, (int, float)) else 0.0, self.annualization_factor
        d = p.resample("D").last().dropna()
        m, y = p.resample("ME").last().dropna(), p.resample("YE").last().dropna()
        self.daily_prices, self.monthly_prices, self.yearly_prices = d, m, y
        self.returns, self.log_returns, self.drawdown = to_returns(p), to_log_returns(p), to_drawdown_series(d)
        self.total_return, self.cagr, self.max_drawdown = calc_total_return(p), calc_cagr(p), float(self.drawdown.min())
        self.incep, self.calmar = self.cagr, self.cagr / abs(self.max_drawdown) if self.max_drawdown else float("inf")
        self.mtd, self.ytd = calc_mtd(d), calc_ytd(d)
        end = d.index[-1]
        for name, months in (("three_month", 3), ("six_month", 6), ("one_year", 12), ("three_year", 36), ("five_year", 60), ("ten_year", 120)):
            q = d[:end - pd.DateOffset(months=months)]
            if len(q):
                r = d.iloc[-1] / q.iloc[-1] - 1
                setattr(self, name, r if months <= 12 else calc_cagr(d[q.index[-1]:]))
        for key, s, k in (("daily", d, n), ("monthly", m, 12), ("yearly", y, 1)):
            r = to_returns(s).dropna()
            if len(r) < 2:
                continue
            for a, v in (("sharpe", calc_sharpe(r, rf, k)), ("sortino", calc_sortino_ratio(r, rf, k)), ("mean", r.mean() * k), ("vol", r.std(ddof=1) * math.sqrt(k)),
                         ("skew", r.skew()), ("kurt", r.kurt() if len(r) > 3 else float("nan"))):
                setattr(self, f"{key}_{a}", float(v))
            one = key.replace("daily", "day").replace("ly", "")
            setattr(self, "best_" + one, r.max())
            setattr(self, "worst_" + one, r.min())
        r = to_returns(m).dropna()
        if len(r):
            t = pd.DataFrame({"y": r.index.year, "m": r.index.month, "r": r.to_numpy()}).pivot_table(index="y", columns="m", values="r").reindex(columns=range(1, 13)).fillna(0.0)
            t[13] = (t + 1).prod(axis=1) - 1
            self.return_table = t
            self.avg_up_month, self.avg_down_month = r[r > 0].mean(), r[r <= 0].mean()
            w = (m / m.shift(11) - 1).dropna()
            self.twelve_month_win_perc = float((w > 0).mean()) if len(w) else float("nan")
        r = to_returns(y).dropna()
        self.win_year_perc = float((r > 0).mean()) if len(r) else float("nan")
        self.drawdown_details = drawdown_details(self.drawdown)
        if self.drawdown_details is not None:
            self.avg_drawdown, self.avg_drawdown_days = self.drawdown_details["drawdown"].mean(), self.drawdown_details["Length"].mean()
        self.lookback_returns = pd.Series({k: getattr(self, k) for k in ("mtd", "three_month", "six_month", "ytd", "one_year", "three_year", "five_year", "ten_year", "incep")}, name=self.name)

    def display(self):
        print(self.stats.to_string())

    def display_monthly_returns(self):
        print(self.return_table.to_string())

    def display_lookback_returns(self):
        return self.lookback_returns

    def to_csv(self, sep=",", path=None):
        return self.stats.to_csv(path, sep=sep)

    def plot(self, *a, **k):
        return drawn()

    plot_histogram = plot


def drawn():
    """a picture nobody looks at"""
    import matplotlib.pyplot as plt
    return plt.figure().gca()


class GroupStats(dict):
    """the reports on several series side by side, by name or by number"""

    def __init__(self, *prices):
        super().__init__()
        names = []
        for p in prices:
            names += list(p.columns) if isinstance(p, pd.DataFrame) else [getattr(p, "name", "") or getattr(p, "names", "")]
        self._names = names
        self._given = pd.concat([pd.DataFrame(p) for p in prices], axis=1).dropna()
        self._given.columns = names
        self._start, self._end, self._rf = self._given.index[0] if len(self._given) else None, self._given.index[-1] if len(self._given) else None, 0.0
        self._update()

    def _update(self):
        self.prices = self._given.loc[self._start:self._end]
        for i, n in enumerate(self._names):
            super().__setitem__(n, PerformanceStats(self.prices.iloc[:, i], rf=self._rf))
        self.stats = pd.DataFrame({n: dict.__getitem__(self, n).stats for n in self._names})
        self.lookback_returns = pd.DataFrame({n: dict.__getitem__(self, n).lookback_returns for n in self._names})

    def __getitem__(self, k):
        return dict.__getitem__(self, self._names[k] if isinstance(k, (int, np.integer)) else k)

    def set_riskfree_rate(self, rf):
        self._rf = rf
        self._update()

    def set_date_range(self, start=None, end=None):
        self._start, self._end = pd.Timestamp(start) if start else self._given.index[0], pd.Timestamp(end) if end else self._given.index[-1]
        self._update()

    def display(self):
        print(self.stats.to_string())

    def display_lookback_returns(self):
        return self.lookback_returns

    def to_csv(self, sep=",", path=None):
        return self.stats.to_csv(path, sep=sep)

    def plot(self, *a, **k):
        return drawn()

    plot_histogram = plot_scatter_matrix = plot_correlation = plot_drawdown = plot


def calc_perf_stats(prices, *a, **k):
    return PerformanceStats(prices, *a, **k)


def calc_stats(prices):
    return PerformanceStats(prices) if isinstance(prices, pd.Series) else GroupStats(*[prices[c] for c in prices.columns])


def plot_heatmap(data, *a, **k):
    return drawn()


plot_corr_heatmap = plot_heatmap


def extend_pandas():
    for name in ("to_returns", "to_log_returns", "to_price_index", "rebase", "calc_perf_stats", "to_drawdown_series", "calc_max_drawdown", "calc_cagr", "calc_total_return", "calc_inv_vol_weights",
                 "calc_mean_var_weights", "calc_erc_weights", "calc_stats", "to_monthly", "asfreq_actual", "drop_duplicate_cols", "to_excess_returns", "calc_sharpe", "calc_sortino_ratio",
                 "calc_calmar_ratio", "calc_information_ratio", "calc_risk_return_ratio", "annualize", "winsorize", "rollapply", "plot_heatmap", "plot_corr_heatmap", "infer_nperiods"):
        f = globals()[name]
        for c in (pd.Series, pd.DataFrame):
            setattr(c, name, (lambda g: lambda self, *a, **k: g(self, *a, **k))(f))


extend_pandas()
core = types.ModuleType("ffn.core")
core.__dict__.update({k: v for k, v in globals().items() if not k.startswith("__")})
data = types.ModuleType("ffn.data")
data.get = get
__version__ = "1.1.2"
