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
"""[OPEN-READ]: the reads of a bar that is only opening, which the backtrader shim reports (backtrader/_core.py).

    python -I tests/PythonShims/test_opening_reads.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src" / "Shims" / "Python")]
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import backtrader as bt  # noqa: E402
from backtrader import _core  # noqa: E402


class Feed(bt.feeds.PandasData):
    lines = ("signal",)
    params = (("signal", -1),)


class Honest(bt.Strategy):
    def next_open(self):
        if len(self.data) < 2:
            return
        if not self.position and self.data.close[-1] > self.data.open[-1] and self.data.open[0] > 0:
            self.order_target_percent(target=0.5)      # the engine sizes it at the running bar's close: not the strategy's read
        elif self.position and self.data.signal[-1] < 0:
            self.close()


class Peeks(bt.Strategy):
    def next_open(self):
        if len(self.data) < 2:
            return
        if not self.position and self.data.signal[0] > 0:
            self.buy(size=1)
        elif self.position and self.data.close[0] < self.data.open[0]:
            self.close()


class Gets(bt.Strategy):
    def next_open(self):
        self.data.high.get(size=2)
        self.data.high.get(ago=-1, size=2)


class Later(bt.Strategy):
    """reads the finished bar in next: nothing to report"""

    def next(self):
        if self.data.close[0] > self.data.open[0]:
            self.buy(size=1)


def run(strategy, cheat=True):
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(size=300))
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame({"open": o, "high": np.maximum(o, c) + 1, "low": np.minimum(o, c) - 1, "close": c, "volume": 1.0,
                       "signal": np.sign(c - o)}, index=pd.date_range("2024-01-01", periods=300))
    cerebro = bt.Cerebro(cheat_on_open=cheat)
    cerebro.adddata(Feed(dataname=df))
    cerebro.addstrategy(strategy)
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="t")
    _core.future_reads_reset()
    t = cerebro.run()[0].analyzers.t.get_analysis()
    return _core.opening_reads(), _core.future_reads(), t


reads, future, trades = run(Honest)
assert reads == {} and future == {} and trades.total.closed > 10, (reads, future)
reads, future, trades = run(Peeks)
assert set(reads) == {"signal", "close"} and future == {}, (reads, future)
assert trades.won.total > 0.9 * trades.total.closed, trades      # what makes such a result worthless
reads, future, trades = run(Gets)
assert reads == {"high": 299}, reads      # get(ago=-1) ends on the finished bar
reads, future, trades = run(Later)
assert reads == {}, reads
reads, future, trades = run(Peeks, cheat=False)
assert reads == {}, reads                 # next_open is never called
print("ok: opening reads")
