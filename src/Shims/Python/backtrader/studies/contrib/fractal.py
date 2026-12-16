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
"""Bill Williams fractals (backtrader.studies.contrib.fractal.Fractal)"""
from __future__ import annotations

import numpy as np

from ...indicator import NAN, builtin
from ...indicators import PeriodN


class Fractal(PeriodN):
    """Fractal marks over the last period bars. When the first (oldest) highest high of the window stands at
    position shift_to_potential_fractal counted from the window's oldest bar, fractal_bearish gets that high
    * (1 + bardist); the same with the lowest low and (1 - bardist) for fractal_bullish. As backtrader's study,
    the mark is written two bars back from the bar that completes the window - with the default parameters onto
    the fractal bar itself, which a strategy reads before the window is complete (a look-ahead of the reference
    kept for equal results). Bars without a mark hold NaN. With Cerebro(runonce=False) backtrader shows a mark only from the bar that completes its window on; QuantroLean computes the study before the run, so there the mark is visible at once (known difference)."""
    lines = ("fractal_bearish", "fractal_bullish")
    params = (("period", 5), ("bardist", 0.015), ("shift_to_potential_fractal", 2))
    plotinfo = dict(subplot=False, plotlinelabels=False, plot=True)
    plotlines = dict(
        fractal_bearish=dict(marker="^", markersize=4.0, color="lightblue", fillstyle="full", ls=""),
        fractal_bullish=dict(marker="v", markersize=4.0, color="lightblue", fillstyle="full", ls=""))

    @builtin
    def _ql_vec(self):
        hi, lo = self._inl("high"), self._inl("low")
        n, p, s, bd = len(hi), self.p.period, self.p.shift_to_potential_fractal, self.p.bardist
        bear, bull = np.full(n, NAN), np.full(n, NAN)
        for t in range(p - 1, n):
            wh, wl = hi[t - p + 1:t + 1], lo[t - p + 1:t + 1]
            if t < 2 or np.isnan(wh).any() or np.isnan(wl).any():
                continue
            if int(np.argmax(wh)) == s:
                bear[t - 2] = wh[s] * (1 + bd)
            if int(np.argmin(wl)) == s:
                bull[t - 2] = wl[s] * (1 - bd)
        self.lines[0].arr[:] = bear     # marks before the minimum period stay: backtrader writes them as well
        self.lines[1].arr[:] = bull
