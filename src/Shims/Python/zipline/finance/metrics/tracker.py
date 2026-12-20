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
"""zipline.finance.metrics.tracker: the daily performance packet of a simulation.

[ZIP-PERF] one row per session, written at the session close (probe 05, 10, 12):
- period_open = first minute of the session, period_close = its close; starting_* = the previous row's ending_*;
  capital_used = the session's cash flow (fills and commissions); pnl = portfolio pnl of the session; returns =
  the session's return on the start value.
- algo_volatility = std(returns so far, ddof=1) * sqrt(252) (nan on the first row); sharpe = mean / std(ddof=1) *
  sqrt(252); sortino = mean * sqrt(252) / sqrt(mean(min(r, 0)^2)); max_drawdown = the lowest value / running peak - 1
  of the compounded returns (peak starting at 1); max_leverage = running maximum of the session-close leverage.
- benchmark: zero returns when none is set (then alpha / beta are None); set_benchmark(asset) takes the daily price
  returns of the asset (the first session: close / previous close - 1, or open to close when the asset starts that
  day); benchmark_volatility like algo_volatility; beta = cov / var, alpha = (1 + mean(r - beta * b))^252 - 1, a
  nan of either is None.
- excess_return and treasury_period_return are 0.0; period_label is 'YYYY-MM'; trading_days counts the sessions."""
import numpy as np
import pandas as pd

from ...errors import BenchmarkAssetNotAvailableTooEarly  # noqa: F401

ANN = np.sqrt(252)


def annual_volatility(r):
    if len(r) < 2:
        return np.nan
    return float(np.std(r, ddof=1) * ANN)


def sharpe_ratio(r):
    if len(r) < 2:
        return np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.divide(np.mean(r), np.std(r, ddof=1)) * ANN)


def sortino_ratio(r):
    if len(r) < 2:
        return np.nan
    down = np.clip(r, None, 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        dr = np.sqrt(np.nanmean(down * down)) * ANN
        return float(np.divide(np.nanmean(r) * 252, dr))


def max_drawdown(r):
    if len(r) < 1:
        return np.nan
    cum = np.empty(len(r) + 1)
    cum[0] = 100.0
    cum[1:] = 100.0 * np.cumprod(1 + r)
    peak = np.fmax.accumulate(cum)
    return float(np.nanmin((cum - peak) / peak))


def alpha_beta(r, b):
    r = np.asarray(r, dtype=float)
    b = np.asarray(b, dtype=float)
    if len(r) < 2:
        return np.nan, np.nan
    ind = np.where(np.isnan(r), np.nan, b)
    with np.errstate(divide="ignore", invalid="ignore"):
        ind_res = ind - np.nanmean(ind)
        cov = np.nanmean(ind_res * r)
        var = np.nanmean(ind_res * ind_res)
        beta = cov / var
        alpha_series = r - beta * b
        alpha = (np.nanmean(alpha_series) + 1) ** 252 - 1
    return float(alpha), float(beta)


class BenchmarkSource:
    """the benchmark's daily returns over the simulation's sessions"""

    def __init__(self, benchmark_asset, trading_calendar, sessions, data_portal, emission_rate="daily",
                 benchmark_returns=None):
        self.benchmark_asset = benchmark_asset
        self.sessions = sessions
        if benchmark_asset is None and benchmark_returns is None:
            self._daily = np.zeros(len(sessions))
            self.is_zero = True
            return
        self.is_zero = False
        if benchmark_returns is not None:
            s = pd.Series(benchmark_returns)
            idx = s.index
            if getattr(idx, "tz", None) is not None:
                idx = idx.tz_convert(None)
            s.index = pd.DatetimeIndex(idx).normalize()
            self._daily = s.reindex(sessions).fillna(0.0).values.astype(float)
            return
        asset = benchmark_asset
        start_date = pd.Timestamp(asset.start_date)
        if start_date < sessions[0]:
            hist = data_portal.get_history_window([asset], sessions[-1], len(sessions) + 1, "1d", "price", "daily")
            series = hist[asset].values.astype(float)
            with np.errstate(divide="ignore", invalid="ignore"):
                self._daily = series[1:] / series[:-1] - 1
        elif start_date == sessions[0]:
            hist = data_portal.get_history_window([asset], sessions[-1], len(sessions), "1d", "price", "daily")
            series = hist[asset].values.astype(float)
            first_open = data_portal.get_spot_value(asset, "open", sessions[0], "daily")
            first_close = data_portal.get_spot_value(asset, "close", sessions[0], "daily")
            out = np.empty(len(series))
            with np.errstate(divide="ignore", invalid="ignore"):
                out[1:] = series[1:] / series[:-1] - 1
            out[0] = (first_close - first_open) / first_open
            self._daily = out
        else:
            raise ValueError("cannot set benchmark to asset that does not exist during the simulation period (asset "
                             "start date=%r)" % start_date)

    def daily_returns(self):
        return self._daily


class MetricsTracker:
    """keeps the ledger and writes the daily performance packet"""

    def __init__(self, trading_calendar, first_session, last_session, capital_base, emission_rate,
                 data_frequency, asset_finder, metrics=None):
        from ..ledger import Ledger
        self.emission_rate = emission_rate
        self._trading_calendar = trading_calendar
        self._first_session = first_session
        self._last_session = last_session
        self._capital_base = capital_base
        self._current_session = first_session
        self._market_open = None
        self._market_close = None
        self._session_count = 0
        self._sessions = trading_calendar.sessions_in_range(first_session, last_session)
        self._total_session_count = len(self._sessions)
        self._ledger = Ledger(self._sessions, capital_base, data_frequency)
        self._benchmark = None
        self._max_leverage = 0.0
        self._prev_pnl = 0.0
        self._prev_cash_flow = 0.0
        self._start_cash = None
        self._start_value = None
        self._start_exposure = None

    # ----------------------------------------------------------------- ledger pass-through
    @property
    def portfolio(self):
        return self._ledger.portfolio

    @property
    def account(self):
        return self._ledger.account

    @property
    def positions(self):
        return self._ledger.position_tracker.positions

    def update_position(self, asset, amount=None, last_sale_price=None, last_sale_date=None, cost_basis=None):
        self._ledger.position_tracker.update_position(asset, amount, last_sale_price, last_sale_date, cost_basis)

    def override_account_fields(self, **kwargs):
        self._ledger.override_account_fields(**kwargs)

    def process_transaction(self, transaction):
        self._ledger.process_transaction(transaction)

    def handle_splits(self, splits):
        self._ledger.process_splits(splits)

    def process_order(self, event):
        self._ledger.process_order(event)

    def process_commission(self, commission):
        self._ledger.process_commission(commission)

    def process_close_position(self, asset, dt, data_portal):
        self._ledger.close_position(asset, dt, data_portal)

    def capital_change(self, amount):
        self._ledger.capital_change(amount)

    def sync_last_sale_prices(self, dt, data_portal, handle_non_market_minutes=False):
        self._ledger.sync_last_sale_prices(dt, data_portal, handle_non_market_minutes=handle_non_market_minutes)

    # ----------------------------------------------------------------- simulation events
    def handle_start_of_simulation(self, benchmark_source):
        self._benchmark = benchmark_source
        p = self._ledger.portfolio
        self._start_cash = p.cash
        self._start_value = p.positions_value
        self._start_exposure = p.positions_exposure

    def handle_market_open(self, session_label, data_portal):
        ledger = self._ledger
        ledger.start_of_session(session_label)
        self._current_session = session_label
        minutes = self._trading_calendar.session_minutes(session_label)
        self._market_open = minutes[0]
        self._market_close = self._trading_calendar.session_close(session_label)
        p = ledger.portfolio
        self._prev_pnl = p.pnl
        self._prev_cash_flow = p.cash_flow

    def handle_minute_close(self, dt, data_portal):
        self.sync_last_sale_prices(dt, data_portal)
        self._max_leverage = max(self._max_leverage, self._ledger.account.leverage)

    def handle_market_close(self, dt, data_portal):
        completed_session = self._current_session
        if self.emission_rate == "daily":
            self.sync_last_sale_prices(dt, data_portal)
        session_ix = self._session_count
        self._session_count += 1
        ledger = self._ledger
        ledger.end_of_session(session_ix)
        p = ledger.portfolio
        stats = ledger.position_tracker.stats
        pv, gross_leverage, net_leverage = ledger.calculate_period_stats()
        daily = {
            "period_open": self._market_open,
            "period_close": dt,
            "ending_cash": p.cash,
            "long_value": stats.long_value,
            "transactions": ledger.transactions(),
            "capital_used": p.cash_flow - self._prev_cash_flow,
            "ending_value": p.positions_value,
            "orders": ledger.orders(),
            "pnl": p.pnl - self._prev_pnl,
            "net_leverage": net_leverage,
            "short_exposure": stats.short_exposure,
            "positions": ledger.positions,
            "portfolio_value": p.portfolio_value,
            "gross_leverage": gross_leverage,
            "long_exposure": stats.long_exposure,
            "returns": ledger.todays_returns,
            "starting_value": self._start_value,
            "shorts_count": stats.shorts_count,
            "ending_exposure": p.positions_exposure,
            "short_value": stats.short_value,
            "starting_exposure": self._start_exposure,
            "starting_cash": self._start_cash,
            "longs_count": stats.longs_count,
        }
        self._start_cash = p.cash
        self._start_value = p.positions_value
        self._start_exposure = p.positions_exposure
        r = np.asarray(ledger.daily_returns_array[:session_ix + 1], dtype=float)
        b = np.asarray(self._benchmark.daily_returns()[:session_ix + 1], dtype=float)
        if self._benchmark.is_zero:
            alpha = beta = None
        else:
            alpha, beta = alpha_beta(r, b)
            alpha = None if np.isnan(alpha) else alpha
            beta = None if np.isnan(beta) else beta
        self._max_leverage = max(self._max_leverage, ledger.account.leverage)
        bench_cum = float(np.prod(1 + b) - 1) if len(b) else 0.0
        cumulative = {
            "treasury_period_return": 0.0,
            "excess_return": 0.0,
            "alpha": alpha,
            "beta": beta,
            "trading_days": session_ix + 1,
            "period_label": pd.Timestamp(completed_session).strftime("%Y-%m"),
            "algo_volatility": annual_volatility(r),
            "benchmark_period_return": bench_cum,
            "benchmark_volatility": annual_volatility(b),
            "max_leverage": self._max_leverage,
            "sharpe": sharpe_ratio(r),
            "sortino": sortino_ratio(r),
            "algorithm_period_return": p.returns,
            "max_drawdown": max_drawdown(r),
        }
        return {"period_start": self._first_session, "period_end": self._last_session,
                "capital_base": self._capital_base, "daily_perf": daily, "cumulative_risk_metrics": cumulative,
                "progress": (session_ix + 1) / self._total_session_count}

    def handle_simulation_end(self, data_portal):
        return {"capital_base": self._capital_base}
