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
"""The statistics Series backtesting.py returns from Backtest.run(): the keys, units and definitions it documents
(returns from the equity curve, annualised on the trading days the index implies, drawdowns of the equity curve,
trade figures from the closed trades), plus _strategy, _equity_curve and _trades."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._util import _data_period, _Indicator


def warmup_bars(strategy) -> int:
    """bars before every indicator kept as an attribute of the strategy (scatter ones aside) has a value"""
    if strategy is None:
        return 0
    inds = [v for v in vars(strategy).values() if isinstance(v, _Indicator) and not v._opts.get("scatter")]
    return max((int(np.isnan(v.astype(float)).argmin(axis=-1).max()) for v in inds), default=0)


def _geometric_mean(returns: pd.Series) -> float:
    r = returns.dropna() + 1
    if np.any(r <= 0):
        return 0
    return float(np.exp(np.log(r).sum() / (len(r) or np.nan)) - 1)


def _drawdown_runs(dd: pd.Series):
    """per drawdown (a run of bars below the equity high): its length from the high before it to the bar that
    regains the high (or the last bar), and its depth - both on that bar's index"""
    vals = dd.values
    n = len(vals)
    dated = isinstance(dd.index, pd.DatetimeIndex)
    lengths = [pd.NaT if dated else np.nan] * n
    depths = np.full(n, np.nan)
    below = np.flatnonzero(vals > 0)
    if len(below):
        breaks = np.flatnonzero(np.diff(below) > 1)
        firsts = np.concatenate(([below[0]], below[breaks + 1]))
        lasts = np.concatenate((below[breaks], [below[-1]]))
        for a, b in zip(firsts, lasts):
            start = max(a - 1, 0)
            end = b + 1 if b + 1 < n else b
            lengths[end] = dd.index[end] - dd.index[start]
            depths[end] = vals[a:b + 1].max()
    durations = pd.Series(lengths, index=dd.index, dtype="timedelta64[ns]" if dated else float)
    return durations, pd.Series(depths, index=dd.index)


def _round_td(value, period):
    if not isinstance(value, pd.Timedelta):
        return value
    resolution = getattr(period, "resolution_string", None) or period.resolution
    return value.ceil(resolution)


class _Stats(pd.Series):
    def __repr__(self):
        with pd.option_context("display.max_colwidth", 20):
            return super().__repr__()


def compute_stats(trades, equity: np.ndarray, ohlc_data: pd.DataFrame, strategy_instance,
                  risk_free_rate: float = 0) -> pd.Series:
    assert -1 < risk_free_rate < 1
    index = ohlc_data.index
    peak = np.maximum.accumulate(equity)
    dd = 1 - equity / peak
    dd_dur, dd_depth = _drawdown_runs(pd.Series(dd, index=index))
    equity_df = pd.DataFrame({"Equity": equity, "DrawdownPct": dd, "DrawdownDuration": dd_dur}, index=index)

    if isinstance(trades, pd.DataFrame):
        trades_df = trades
        commissions = None
    else:
        trades_df = pd.DataFrame({
            "Size": [t.size for t in trades],
            "EntryBar": [t.entry_bar for t in trades],
            "ExitBar": [t.exit_bar for t in trades],
            "EntryPrice": [t.entry_price for t in trades],
            "ExitPrice": [t.exit_price for t in trades],
            "SL": [t.sl for t in trades],
            "TP": [t.tp for t in trades],
            "PnL": [t.pl for t in trades],
            "Commission": [t._commissions for t in trades],
            "ReturnPct": [t.pl_pct for t in trades],
            "EntryTime": [t.entry_time for t in trades],
            "ExitTime": [t.exit_time for t in trades],
        })
        trades_df["Duration"] = trades_df["ExitTime"] - trades_df["EntryTime"]
        trades_df["Tag"] = [t.tag for t in trades]
        if len(trades_df) and strategy_instance is not None:
            for ind in strategy_instance._indicators:
                values = np.atleast_2d(ind)
                names = ind.name if isinstance(ind.name, list) else [ind.name] * len(values)
                for j, (row, nm) in enumerate(zip(values, names)):
                    suffix = f"_{j}" if len(values) > 1 and not isinstance(ind.name, list) else ""
                    trades_df[f"Entry_{nm}{suffix}"] = row[trades_df["EntryBar"].values]
                    trades_df[f"Exit_{nm}{suffix}"] = row[trades_df["ExitBar"].values]
        commissions = sum(t._commissions for t in trades)
    del trades

    pl = trades_df["PnL"]
    returns = trades_df["ReturnPct"]
    durations = trades_df["Duration"]
    period = _data_period(index)

    s = pd.Series(dtype=object)
    s.loc["Start"] = index[0]
    s.loc["End"] = index[-1]
    s.loc["Duration"] = s.End - s.Start

    exposed = np.zeros(len(index), dtype=int)
    for a, b in zip(trades_df["EntryBar"].values, trades_df["ExitBar"].values):
        exposed[int(a):int(b) + 1] = 1
    s.loc["Exposure Time [%]"] = exposed.mean() * 100
    s.loc["Equity Final [$]"] = equity[-1]
    s.loc["Equity Peak [$]"] = equity.max()
    if commissions:
        s.loc["Commissions [$]"] = commissions
    s.loc["Return [%]"] = (equity[-1] - equity[0]) / equity[0] * 100
    first_bar = warmup_bars(strategy_instance)
    close = ohlc_data.Close.values
    s.loc["Buy & Hold Return [%]"] = (close[-1] - close[first_bar]) / close[first_bar] * 100

    day_returns = np.array(np.nan)
    g_day = 0.0
    year_days = np.nan
    dated = isinstance(index, pd.DatetimeIndex)
    if dated:
        step_days = period.days
        weekend_share = index.dayofweek.to_series().between(5, 6).mean()
        has_weekends = weekend_share > 2 / 7 * .6
        year_days = {7: 52, 31: 12, 365: 1}.get(step_days, 365 if has_weekends else 252)
        rule = {7: "W", 31: "ME", 365: "YE"}.get(step_days, "D")
        day_returns = equity_df["Equity"].resample(rule).last().dropna().pct_change()
        g_day = _geometric_mean(day_returns)
    ann = (1 + g_day) ** year_days - 1
    s.loc["Return (Ann.) [%]"] = ann * 100
    var = day_returns.var(ddof=int(bool(day_returns.shape)))
    s.loc["Volatility (Ann.) [%]"] = np.sqrt((var + (1 + g_day) ** 2) ** year_days
                                             - (1 + g_day) ** (2 * year_days)) * 100
    if dated:
        years = (s.loc["Duration"].days + s.loc["Duration"].seconds / 86400) / 365.25
        s.loc["CAGR [%]"] = ((s.loc["Equity Final [$]"] / equity[0]) ** (1 / years) - 1) * 100 if years else np.nan

    s.loc["Sharpe Ratio"] = (s.loc["Return (Ann.) [%]"] - risk_free_rate * 100) / \
        (s.loc["Volatility (Ann.) [%]"] or np.nan)
    with np.errstate(divide="ignore"):
        downside = np.sqrt(np.mean(day_returns.clip(-np.inf, 0) ** 2)) * np.sqrt(year_days)
        s.loc["Sortino Ratio"] = (ann - risk_free_rate) / downside
    max_dd = -np.nan_to_num(dd.max())
    s.loc["Calmar Ratio"] = ann / (-max_dd or np.nan)

    eq_log = np.log(equity[1:] / equity[:-1])
    mk_log = np.log(close[1:] / close[:-1])
    beta = np.nan
    if len(eq_log) > 1 and len(mk_log) > 1:
        cov = np.cov(eq_log, mk_log)
        beta = cov[0, 1] / cov[1, 1]
    s.loc["Alpha [%]"] = s.loc["Return [%]"] - risk_free_rate * 100 - \
        beta * (s.loc["Buy & Hold Return [%]"] - risk_free_rate * 100)
    s.loc["Beta"] = beta
    s.loc["Max. Drawdown [%]"] = max_dd * 100
    s.loc["Avg. Drawdown [%]"] = -dd_depth.mean() * 100
    s.loc["Max. Drawdown Duration"] = _round_td(dd_dur.max(), period)
    s.loc["Avg. Drawdown Duration"] = _round_td(dd_dur.mean(), period)

    n_trades = len(trades_df)
    s.loc["# Trades"] = n_trades
    win_rate = np.nan if not n_trades else (pl > 0).mean()
    s.loc["Win Rate [%]"] = win_rate * 100
    s.loc["Best Trade [%]"] = returns.max() * 100
    s.loc["Worst Trade [%]"] = returns.min() * 100
    s.loc["Avg. Trade [%]"] = _geometric_mean(returns) * 100
    s.loc["Max. Trade Duration"] = _round_td(durations.max(), period)
    s.loc["Avg. Trade Duration"] = _round_td(durations.mean(), period)
    s.loc["Profit Factor"] = returns[returns > 0].sum() / (abs(returns[returns < 0].sum()) or np.nan)
    s.loc["Expectancy [%]"] = returns.mean() * 100
    s.loc["SQN"] = np.sqrt(n_trades) * pl.mean() / (pl.std() or np.nan)
    s.loc["Kelly Criterion"] = win_rate - (1 - win_rate) / (pl[pl > 0].mean() / -pl[pl < 0].mean())

    s.loc["_strategy"] = strategy_instance
    s.loc["_equity_curve"] = equity_df
    s.loc["_trades"] = trades_df
    return _Stats(s)


__all__ = ["compute_stats", "_Indicator"]
