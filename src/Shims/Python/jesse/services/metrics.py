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
"""jesse.services.metrics: the trade statistics and the ratios of the sampled balance.

The ratios work on the percentage changes of the balance samples (store.app.daily_balance, one sample a day), with
pandas doing the arithmetic in the same order jesse does, so the numbers match it to the last bit:
- Sharpe = mean / sample standard deviation x sqrt(annualization);
- Sortino = mean / sqrt(sum of squared negative changes / count of changes incl. the first NaN) x sqrt(annualization);
  no downside: +inf for a positive mean, -inf otherwise;
- Calmar = CAGR (the product of 1 + change over the elapsed days / 365) / the largest fall of the compounded balance;
- max_drawdown in percent of the compounded balance's running peak; omega = gains / losses over a zero threshold.
A metric the series cannot define is NaN."""
from datetime import datetime, timezone
from typing import List

import numpy as np
import pandas as pd

import jesse.helpers as jh
from jesse.store import store

BALANCE_SAMPLE_LAG_MS = 120_000


def _series(returns, rf=0.0, periods=252):
    if rf != 0:
        returns = returns - (rf / periods)
    if isinstance(returns, pd.DataFrame):
        returns = returns[returns.columns[0]]
    return returns


def autocorr_penalty(returns):
    r = returns.dropna()
    n = len(r)
    if n < 3:
        return np.nan
    with np.errstate(divide='ignore', invalid='ignore'):
        coef = np.abs(np.corrcoef(r[:-1], r[1:])[0, 1])
    return np.sqrt(1 + 2 * np.sum([((n - x) / n) * coef ** x for x in range(1, n)]))


def sharpe_ratio(returns, rf=0.0, periods=365, annualize=True, smart=False):
    r = _series(returns, rf, periods)
    sd = r.std(ddof=1)
    if smart:
        sd = sd * autocorr_penalty(r)
    out = r.mean() / sd
    if annualize:
        out = out * np.sqrt(1 if periods is None else periods)
    return pd.Series([out])


def sortino_ratio(returns, rf=0, periods=365, annualize=True, smart=False):
    r = _series(returns, rf, periods)
    down = np.sqrt((r[r < 0] ** 2).sum() / len(r))
    if down == 0:
        out = np.inf if r.mean() > 0 else -np.inf
    else:
        if smart:
            down = down * autocorr_penalty(r)
        out = r.mean() / down
        if annualize:
            out = out * np.sqrt(1 if periods is None else periods)
    return pd.Series([out])


def _growth_per_year(r):
    """(1 + CAGR) of a change series by its elapsed calendar days; None for zero days"""
    years = float((r.index[-1] - r.index[0]).days) / 365
    if years == 0:
        return None
    ratio = np.clip((1 + r).prod() / 1, 1e-10, 1e10)
    with np.errstate(over='ignore', under='ignore'):
        return ratio ** (1 / years) - 1


def cagr(returns, rf=0.0, compounded=True, periods=365):
    g = _growth_per_year(_series(returns, rf))
    return pd.Series([0.0 if g is None else g])


def calmar_ratio(returns):
    r = _series(returns)
    g = _growth_per_year(r)
    if g is None:
        return pd.Series([0.0])
    wealth = (1 + r.fillna(0)).cumprod()
    worst = abs((wealth / wealth.expanding(min_periods=1).max() - 1).min())
    return pd.Series([g / worst if worst != 0 else 0])


def max_drawdown(returns):
    wealth = (returns.fillna(0) + 1).cumprod()
    return pd.Series([(wealth / wealth.expanding(min_periods=0).max()).min() - 1])


def calculate_max_underwater_period(daily_balance: list, timestamps: list | None = None) -> int:
    if len(daily_balance) < 2:
        return 0
    longest, peak, peak_i = 0, daily_balance[0], 0
    use_ts = timestamps is not None and len(timestamps) == len(daily_balance)
    for i in range(1, len(daily_balance)):
        b = daily_balance[i]
        if b >= peak:
            peak, peak_i = b, i
        else:
            days = int((timestamps[i] - timestamps[peak_i]) / 86_400_000) if use_ts else i - peak_i
            longest = max(longest, days)
    return longest


def monthly_returns(daily_balance: list, timestamps: list) -> dict:
    if len(daily_balance) < 2 or len(timestamps) != len(daily_balance):
        return {}
    closes = {}
    for ts, bal in zip(timestamps[1:], daily_balance[1:]):
        d = datetime.fromtimestamp((ts - BALANCE_SAMPLE_LAG_MS) / 1000, tz=timezone.utc)
        closes[(d.year, d.month)] = bal
    out, prev = {}, daily_balance[0]
    for k, c in closes.items():
        out[k] = (c / prev - 1) * 100 if prev != 0 else 0.0
        prev = c
    return out


def omega_ratio(returns, rf=0.0, required_return=0.0, periods=365):
    r = _series(returns, rf, periods)
    thr = required_return if periods == 1 else (1 + required_return) ** (1.0 / periods) - 1
    ex = r - thr
    num = ex[ex > 0.0].sum()
    den = -1.0 * ex[ex < 0.0].sum()
    return pd.Series([num / den if den > 0.0 else np.nan])


def to_drawdown_series(returns):
    wealth = (1 + returns.fillna(0)).cumprod()
    return (wealth / np.maximum.accumulate(wealth) - 1.0).replace([np.inf, -np.inf, -0], 0)


def ulcer_index(returns):
    dd = to_drawdown_series(returns)
    return np.sqrt(np.divide((dd ** 2).sum(), returns.shape[0] - 1))


def conditional_value_at_risk(returns, sigma=1, confidence=0.95):
    if len(returns) < 2:
        return 0
    s = np.sort(_series(returns))
    k = int((1 - confidence) * len(s))
    if k == 0:
        return s[0] if len(s) > 0 else 0
    m = s[:k].mean()
    return m if ~np.isnan(m) else 0


def serenity_index(returns, rf=0):
    pitfall = abs(conditional_value_at_risk(to_drawdown_series(returns))) / returns.std()
    return pd.Series([(returns.sum() - rf) / (ulcer_index(returns) * pitfall)])


def safe_convert(value, convert_type=float):
    try:
        if isinstance(value, pd.Series):
            value = value.iloc[0]
        if np.isnan(value):
            return np.nan
        return convert_type(value)
    except BaseException:
        return np.nan


def balance_metrics(daily_balance: list, timestamps: list, annualization: int) -> dict:
    timed = len(timestamps) == len(daily_balance)
    if timed:
        chg = pd.DataFrame(daily_balance, index=pd.to_datetime(timestamps, unit='ms', utc=True)).pct_change(1)
    else:
        chg = pd.DataFrame(daily_balance).pct_change(1)
    few = len(chg) < 2
    nan = np.nan
    months = list(monthly_returns(daily_balance, timestamps).values())
    return {
        'max_drawdown': safe_convert(nan if few else max_drawdown(chg).iloc[0] * 100),
        'max_underwater_period': safe_convert(nan if len(daily_balance) < 2 else calculate_max_underwater_period(
            daily_balance, timestamps if timed else None)),
        'annual_return': safe_convert(nan if few or not timed else cagr(chg, periods=annualization).iloc[0] * 100),
        'sharpe_ratio': safe_convert(nan if few else sharpe_ratio(chg, periods=annualization).iloc[0]),
        'calmar_ratio': safe_convert(nan if few or not timed else calmar_ratio(chg).iloc[0]),
        'sortino_ratio': safe_convert(nan if few else sortino_ratio(chg, periods=annualization).iloc[0]),
        'smart_sharpe': safe_convert(nan if few else sharpe_ratio(chg, periods=annualization, smart=True).iloc[0]),
        'smart_sortino': safe_convert(nan if few else sortino_ratio(chg, periods=annualization, smart=True).iloc[0]),
        'omega_ratio': safe_convert(nan if few else omega_ratio(chg, periods=annualization).iloc[0]),
        'serenity_index': safe_convert(nan if few else serenity_index(chg).iloc[0]),
        'positive_months': safe_convert(nan if not timed else sum(r > 0 for r in months), int),
        'negative_months': safe_convert(nan if not timed else sum(r < 0 for r in months), int),
    }


def trades(trades_list: List, daily_balance: list, final: bool = True) -> dict:
    annualization = jh.get_config('env.metrics.annualization', 365)
    cur = jh.app_currency()
    start_bal = sum(e.starting_assets[cur] for e in store.exchanges.storage.values())
    end_bal = sum(e.assets[cur] for e in store.exchanges.storage.values())
    if not trades_list:
        return {'total': 0, 'win_rate': 0, 'net_profit_percentage': 0, 'annualization': annualization}
    df = pd.DataFrame.from_records([t.to_dict for t in trades_list])
    n = len(df)
    win = df.loc[df['PNL'] > 0]
    lose = df.loc[df['PNL'] < 0]
    nw, nl = len(win), len(lose)
    pnl = df['PNL'].to_numpy()
    up = np.clip(pnl, 0, 1).astype(bool).cumsum()
    dn = np.clip(pnl, -1, 0).astype(bool).cumsum()
    streak = np.where(pnl >= 0, up - np.maximum.accumulate(np.where(pnl <= 0, up, 0)),
                      -dn + np.maximum.accumulate(np.where(pnl >= 0, dn, 0)))
    lo, hi = streak.min(), streak.max()
    win_rate = 0 if nw == 0 else nw / (nl + nw)

    def side_rate(side):
        w = len(df.loc[(df['type'] == side) & (df['PNL'] > 0)])
        lz = len(df.loc[(df['type'] == side) & (df['PNL'] < 0)])
        return w / (lz + w) if (lz + w) > 0 else 0

    longs = len(df.loc[df['type'] == 'long'])
    shorts = len(df.loc[df['type'] == 'short'])
    longs_pct = longs / (longs + shorts) * 100
    net = df['PNL'].sum()
    avg_win = win['PNL'].mean()
    avg_loss = abs(lose['PNL'].mean())
    expectancy = (0 if np.isnan(avg_win) else avg_win) * win_rate - (0 if np.isnan(avg_loss) else avg_loss) * (
            1 - win_rate)
    exp_pct = (expectancy / start_bal) * 100
    if store.app.ending_time is not None and store.app.starting_time is not None:
        days = (store.app.ending_time - store.app.starting_time) / (1000 * 60 * 60 * 24)
        per_day = n / days if days > 0 else 0
    else:
        per_day = 0
    return {
        'total': safe_convert(n, int),
        'total_winning_trades': safe_convert(nw, int),
        'total_losing_trades': safe_convert(nl, int),
        'starting_balance': safe_convert(start_bal),
        'finishing_balance': safe_convert(end_bal),
        'win_rate': safe_convert(win_rate),
        'win_rate_longs': safe_convert(side_rate('long')),
        'win_rate_shorts': safe_convert(side_rate('short')),
        'ratio_avg_win_loss': safe_convert(avg_win / avg_loss),
        'longs_count': safe_convert(longs, int),
        'longs_percentage': safe_convert(longs_pct),
        'shorts_percentage': safe_convert(100 - longs_pct),
        'shorts_count': safe_convert(shorts, int),
        'fee': safe_convert(df['fee'].sum()),
        'net_profit': safe_convert(net),
        'net_profit_percentage': safe_convert((net / start_bal) * 100),
        'average_win': safe_convert(avg_win),
        'average_loss': safe_convert(avg_loss),
        'expectancy': safe_convert(expectancy),
        'expectancy_percentage': safe_convert(exp_pct),
        'expected_net_profit_every_100_trades': safe_convert(exp_pct * 100),
        'average_holding_period': safe_convert(df['holding_period'].mean()),
        'average_winning_holding_period': safe_convert(win['holding_period'].mean()),
        'average_losing_holding_period': safe_convert(lose['holding_period'].mean()),
        'gross_profit': safe_convert(win['PNL'].sum()),
        'gross_loss': safe_convert(lose['PNL'].sum()),
        'annualization': annualization,
        **balance_metrics(daily_balance, store.app.daily_balance_timestamps, annualization),
        'total_open_trades': safe_convert(store.app.total_open_trades, int),
        'open_pl': safe_convert(store.app.total_open_pl),
        'winning_streak': safe_convert(max(hi, 0), int),
        'losing_streak': safe_convert(0 if lo > 0 else abs(lo), int),
        'largest_losing_trade': safe_convert(0 if nl == 0 else lose['PNL'].min()),
        'largest_winning_trade': safe_convert(0 if nw == 0 else win['PNL'].max()),
        'current_streak': safe_convert(streak[-1], int),
        'avg_trades_per_day': safe_convert(per_day),
        'avg_trades_per_week': safe_convert(per_day * 7),
        'avg_trades_per_month': safe_convert(per_day * 30.44),
    }


def hyperparameters(routes_arr: list) -> list:
    s = routes_arr[0].strategy
    if not s.hp:
        return []
    dna = s.dna()
    out = [['DNA', f"{dna[:5]}*****{dna[-5:]}" if dna is not None and len(dna) > 16 else dna]]
    return out + [[k, s.hp[k]] for k in s.hp]
