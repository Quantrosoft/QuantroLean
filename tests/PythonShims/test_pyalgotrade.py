# MIT License
#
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
"""PyAlgoTrade strategies on run_pyalgotrade.py: trades, stops, day orders and cash as calculations of their own say.

  python -X utf8 tests/PythonShims/test_pyalgotrade.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
CROSS = '''
from pyalgotrade import strategy, plotter
from pyalgotrade.barfeed import yahoofeed
from pyalgotrade.technical import ma, cross
from pyalgotrade.stratanalyzer import returns, sharpe
class Cross(strategy.BacktestingStrategy):
    def __init__(self, feed, instrument, n):
        super(Cross, self).__init__(feed, 100000)
        self.__position, self.__instrument = None, instrument
        self.__prices = feed[instrument].getPriceDataSeries()
        self.__sma = ma.SMA(self.__prices, n)
    def onEnterCanceled(self, position):
        self.__position = None
    def onExitOk(self, position):
        self.__position = None
    def onBars(self, bars):
        if self.__position is None:
            if cross.cross_above(self.__prices, self.__sma) > 0:
                shares = int(self.getBroker().getCash() * 0.9 / bars[self.__instrument].getPrice())
                self.__position = self.enterLong(self.__instrument, shares, True)
        elif not self.__position.exitActive() and cross.cross_below(self.__prices, self.__sma) > 0:
            self.__position.exitMarket()
feed = yahoofeed.Feed()
feed.addBarsFromCSV("aapl", "aapl-2011.csv")
s = Cross(feed, "aapl", 20)
a = sharpe.SharpeRatio()
s.attachAnalyzer(a)
s.run()
print "Final portfolio value: $%.2f" % s.getBroker().getEquity()
'''
ORDERS = '''
from pyalgotrade import strategy, broker
from pyalgotrade.broker import backtesting
class Orders(strategy.BacktestingStrategy):
    """each tenth bar: a day limit 2 % below the close, else two bars later a stop 1 % below; the buy with a stop, the sale for a week"""
    def __init__(self, feed, instrument, cash):
        strategy.BacktestingStrategy.__init__(self, feed, cash)
        self.getBroker().setCommission(backtesting.TradePercentage(0.001))
        self.i, self.n, self.pos, self.log = instrument, 0, None, []
    def onEnterOk(self, position):
        if position.getShares() > 0:
            position.exitStop(position.getEntryOrder().getExecutionInfo().getPrice() * 0.97, True)
    def onEnterCanceled(self, position):
        self.pos = None
        assert position.getEntryOrder().isCanceled()
    def onExitOk(self, position):
        self.pos = None
    def onBars(self, bars):
        self.n += 1
        c = bars[self.i].getClose()
        if self.pos is None and self.n % 10 == 0:
            self.pos = self.enterLongLimit(self.i, c * 0.98, 5)
        elif self.pos is None and self.n % 10 == 2:
            self.pos = self.enterShortStop(self.i, c * 0.99, 7)
        elif self.pos and self.pos.getShares() < 0 and self.pos.getAge().days > 6 and not self.pos.exitActive():
            self.pos.exitMarket()
'''


def check(name, have, want):
    if have != want:
        raise SystemExit(f"FAIL {name}: {have}, expected {want}")


def market(folder):
    r = np.random.default_rng(5)
    t = np.array([86400 * d + 1735689600 for d in range(900) if (d + 2) % 7 < 5])      # five days of each seven
    c = np.round(150 * np.exp(np.cumsum(r.normal(0.0003, 0.015, len(t)))), 2)
    o = np.round(np.r_[150.0, c[:-1]] * (1 + r.normal(0, 0.004, len(t))), 2)
    h, l = np.round(np.maximum(o, c) * (1 + r.random(len(t)) * 0.01), 2), np.round(np.minimum(o, c) * (1 - r.random(len(t)) * 0.01), 2)
    np.savez(os.path.join(folder, "AAPL_1d.npz"), time=t, o=o, h=h, l=l, c=c, v=np.full(len(t), 1e6))
    return t, o, h, l, c


def run(folder, name, text):
    page = Path(folder) / f"{name}.py"
    page.write_text(text, encoding="utf-8", newline="")
    Path(folder, "charts.csv").write_text(f"stem;symbol;timeframe\n{name};AAPL;\n", encoding="utf-8")
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "quantrolean_shims" / "run_pyalgotrade.py"), "--file", str(page), "--run-dir", f"{folder}/{name}", "--bars", folder,
                        "--charts", f"{folder}/charts.csv", "--trades"], capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL, check=False)
    try:
        return json.loads(Path(folder, name, "result.json").read_text(encoding="utf-8"))
    except OSError:
        raise SystemExit(f"FAIL no result: {p.stderr[-900:]}") from None


def crosses(t, o, c, n=20):
    out, pos, cash = [], None, 100000.0
    d = np.full(len(c), np.nan)
    for i in range(n - 1, len(c)):
        d[i] = c[i] - np.mean(c[i - n + 1:i + 1])
    for i in range(n, len(c) - 1):
        if pos is None and d[i - 1] < 0 < d[i]:
            q = int(cash * 0.9 / c[i])
            pos = (i + 1, q)
            cash -= q * o[i + 1]
        elif pos and i >= pos[0] and d[i - 1] > 0 > d[i]:
            cash += pos[1] * o[i + 1]
            out.append([int(t[pos[0]]), int(t[i + 1]), pos[1], float(o[pos[0]]), float(o[i + 1])])
            pos = None
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t, o, h, l, c = market(tmp)
        r = run(tmp, "cross", CROSS)
        check("runs", (r["status"], len(r["results"]), r["results"][0]["markets"]), ("ok", 1, {"aapl": "AAPL"}))
        check("crossings", [x[:5] for x in r["results"][0]["trade_list"]], crosses(t, o, c))
        assert r["results"][0]["trades"] > 15
        k = run(tmp, "orders", ORDERS)["results"][0]
        check("filled by name", k["filled"], {"instrument": "AAPL", "cash": 1000000})
        longs, shorts = [x for x in k["trade_list"] if x[7] == "long"], [x for x in k["trade_list"] if x[7] == "short"]
        assert len(longs) > 3 and len(shorts) > 3, k["trades"]
        at = {int(x): i for i, x in enumerate(t)}
        for x in k["trade_list"]:
            i, j, q, entry, out = at[x[0]], at[x[1]], x[2], x[3], x[4]
            check("signal bar", (i % 10, q), (0, 5) if x[7] == "long" else (2, 7))      # bar numbers count from 1, a day order fills on the next bar only
            want = min(o[i], c[i - 1] * 0.98) if x[7] == "long" else min(o[i], c[i - 1] * 0.99)
            check("entry", round(entry, 6), round(float(want), 6))
            assert l[i] <= entry <= h[i], x
            if x[7] == "long":
                z = next(m for m in range(i + 1, len(t)) if l[m] <= entry * 0.97)
                check("stop", (j, round(out, 6)), (z, round(float(min(o[z], entry * 0.97)), 6)))
            else:
                z = next(m for m in range(i, len(t)) if t[m] - t[i] > 6 * 86400)
                check("a week", (j, out), (z + 1, float(o[z + 1])))
            check("fees", round(x[8], 6), round((entry + out) * q * 0.001, 6))
        check("net", round(k["net"], 4), round(sum(x[5] - x[8] for x in k["trade_list"]), 4))
    print("PASS")
