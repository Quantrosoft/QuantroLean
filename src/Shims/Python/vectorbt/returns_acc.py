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
"""returns.vbt.returns: ratios of a Series / DataFrame of per-bar returns (freq from the call, the settings or the
index)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import _metrics as M
from ._wrap import infer_freq


class ReturnsAccessor:
    def __init__(self, obj, freq=None, year_freq=None, **kwargs):
        self.obj = obj
        self._freq = freq
        self.year_freq = year_freq

    def __call__(self, freq=None, year_freq=None, **kwargs):
        return ReturnsAccessor(self.obj, freq=freq if freq is not None else self._freq,
                               year_freq=year_freq if year_freq is not None else self.year_freq)

    @property
    def freq(self):
        return infer_freq(self.obj.index, self._freq)

    def _r(self):
        return M.as2d(self.obj)

    def _red(self, v, name):
        if isinstance(self.obj, pd.Series):
            x = np.asarray(v).reshape(-1)[0]
            return float(x)
        return pd.Series(np.asarray(v).reshape(-1), index=self.obj.columns, name=name)

    def _af(self):
        return M.ann_factor(self.freq, self.year_freq)

    def sharpe_ratio(self, risk_free=0.0, ddof=1, **k):
        return self._red(M.sharpe(self._r(), self._af(), risk_free, ddof), "sharpe_ratio")

    def sortino_ratio(self, required_return=0.0, **k):
        return self._red(M.sortino(self._r(), self._af(), required_return), "sortino_ratio")

    def calmar_ratio(self, **k):
        return self._red(M.calmar(self._r(), self._af()), "calmar_ratio")

    def omega_ratio(self, risk_free=0.0, required_return=0.0, **k):
        return self._red(M.omega(self._r(), self._af(), risk_free, required_return), "omega_ratio")

    def annualized(self, **k):
        return self._red(M.annualized_return(self._r(), self._af()), "annualized_return")

    annualized_return = annualized

    def annualized_volatility(self, ddof=1, **k):
        return self._red(M.annualized_volatility(self._r(), self._af(), ddof), "annualized_volatility")

    def total(self, **k):
        return self._red(M.total_return_from_returns(self._r()), "total_return")

    total_return = total

    def max_drawdown(self, **k):
        return self._red(M.max_drawdown_from_returns(self._r()), "max_drawdown")

    def downside_risk(self, required_return=0.0, **k):
        return self._red(M.downside_risk(self._r(), self._af(), required_return), "downside_risk")

    def cumulative(self, start_value=0.0, **k):
        c = (self.obj + 1).cumprod()
        return c * start_value if start_value else c - 1

    def drawdown(self, **k):
        v = (self.obj + 1).cumprod()
        return v / v.cummax() - 1

    def daily(self, **k):
        return (self.obj + 1).resample("1D").prod() - 1

    def annual(self, **k):
        return (self.obj + 1).resample("YE").prod() - 1

    def stats(self, *a, **k):
        return returns_stats(self.obj, self._freq)

    def plot_cumulative(self, *a, **k):
        from ._plotting import empty_figure
        return empty_figure()

    def qs(self, *a, **k):
        raise NotImplementedError("quantstats reports are not part of QuantroLean's vectorbt")


def returns_stats(r, freq=None) -> pd.Series:
    acc = ReturnsAccessor(r, freq=freq)
    s = r if isinstance(r, pd.Series) else r.iloc[:, 0]
    a = ReturnsAccessor(s, freq=freq)
    out = {"Start": s.index[0], "End": s.index[-1], "Total Return [%]": a.total() * 100}
    try:
        out.update({"Annualized Return [%]": a.annualized() * 100,
                    "Annualized Volatility [%]": a.annualized_volatility() * 100,
                    "Max Drawdown [%]": -a.max_drawdown() * 100, "Sharpe Ratio": a.sharpe_ratio(),
                    "Calmar Ratio": a.calmar_ratio(), "Omega Ratio": a.omega_ratio(),
                    "Sortino Ratio": a.sortino_ratio()})
    except ValueError:
        out["Max Drawdown [%]"] = -a.max_drawdown() * 100
    del acc
    return pd.Series(out, dtype=object)
