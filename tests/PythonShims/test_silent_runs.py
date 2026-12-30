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
"""[SILENT-RUN]: a program that ends well without ever being in the market runs again with what may have been missing - more feeds, an account that pays
its fixed size, orders that turn a position, a livelier market - and says so; one that trades, and one that never can, keep their first run.

    python -I -B tests/PythonShims/test_silent_runs.py"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src" / "Shims" / "Python"))
from test_charts import result  # noqa: E402
from test_price_files import make_bars  # noqa: E402

BT = """
import backtrader as bt


class Rule(bt.Strategy):
    def next(self):
        d = {feed}
        if not self.getposition(d) and len(self) % 20 == 5 and {when}:
            self.buy(data=d, size={size})
        elif self.getposition(d) and len(self) % 20 == 15:
            self.close(data=d)
"""
BUILT = """

import yfinance as yf
cerebro = bt.Cerebro()
cerebro.addstrategy(Rule)
cerebro.adddata(bt.feeds.PandasData(dataname=yf.download("SPY", period="1y")))
cerebro.broker.setcash(20000)
cerebro.run()
"""
BTPY = """
from backtesting import Backtest, Strategy
from backtesting.lib import crossover
from backtesting.test import SMA


class Rule(Strategy):
    def init(self):
        self.fast, self.slow = self.I(SMA, self.data.Close, 5), self.I(SMA, self.data.Close, 20)

    def next(self):
        if self.data.Close[-1] < {least}:
            return
        if crossover(self.fast, self.slow):
            self.buy()
        elif crossover(self.slow, self.fast):
            self.{other}
"""
SAMPLE = """
from backtesting import Backtest, Strategy
from backtesting.test import EURUSD

frame = EURUSD.copy()
{column}


class Rule(Strategy):
    def init(self):
        pass

    def next(self):
        if {when} and not self.position:
            self.buy()
        elif len(self.data) % 9 == 0:
            self.position.close()


Backtest(frame, Rule, cash=100000).run()
"""


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        bars = t / "bars"
        bars.mkdir()
        make_bars(bars)     # on the scale of the shims US500 stands at 68, BTCUSD at 91

        def run(worker, text):
            res = result(worker, t, bars, text)["results"]
            assert len(res) == 1, res
            return res[0]

        def bt(feed="self.data", when="True", size="1", more=""):
            return run("run_backtrader.py", BT.format(feed=feed, when=when, size=size) + more)

        r = bt()
        assert r["trades"] > 0 and "silent_with" not in r and r["start_value"] == 10000, r
        r = bt(size="5000")
        assert r["trades"] > 0 and r["silent_with"] == {"feeds": 1, "cash": 10000.0, "market": "US500"} and r["start_value"] == 1e6, r
        assert [d["symbol"] for d in r["datas"]] == ["US500"], r["datas"]
        r = bt(feed="self.datas[-1]", when="len(self.datas) > 1")
        assert r["trades"] > 0 and r["silent_with"]["feeds"] == 1 and len(r["datas"]) == 6 and r["start_value"] == 10000, r
        r = bt(when="self.data.close[0] > 80")
        assert r["trades"] > 0 and r["silent_with"]["market"] == "US500" and r["datas"][0]["symbol"] == "BTCUSD", r
        r = bt(when="self.data.close[0] < 0")
        assert r["trades"] == 0 and "silent_with" not in r and r["start_value"] == 10000 and r["datas"][0]["symbol"] == "US500", r
        r = bt(size="5000", more=BUILT)
        assert r["trades"] > 0 and r["silent_with"] == {"feeds": 1, "cash": 20000.0, "market": "US500"} and r["start_value"] == 1e6, r
        r = bt(more=BUILT)
        assert r["trades"] > 0 and "silent_with" not in r and r["start_value"] == 20000, r

        def btpy(least=0, other="sell()"):
            return run("run_backtestingpy.py", BTPY.format(least=least, other=other))

        r = btpy()
        was = r["silent_with"]
        assert not was["exclusive_orders"] and was["market"] == r["datas"][0]["symbol"] == "US500" and r["trades"] > 9 > 2 * was["trades"], r
        r = btpy(other="position.close()")
        assert r["trades"] > 0 and "silent_with" not in r, r
        r = btpy(least=80, other="position.close()")
        assert r["trades"] > 0 and r["silent_with"]["market"] == "US500" and r["datas"][0]["symbol"] == "BTCUSD", r
        # [SAMPLE-PRICES] the library's own prices with a column of the file stay; untouched they give way to the market of its words
        r = run("run_backtestingpy.py", SAMPLE.format(column='frame["up"] = frame.Close > frame.Close.rolling(5).mean()', when="self.data.up[-1]"))
        assert r["trades"] > 9 and r["datas"][0]["own_frame"] and r["datas"][0]["symbol"] == "EURUSD" and r["datas"][0]["tf"] == "1h", r
        r = run("run_backtestingpy.py", SAMPLE.format(column="# an index", when="True"))
        assert r["trades"] > 9 and "own_frame" not in r["datas"][0], r
        r = btpy(least=1e9)
        assert r["trades"] == 0 and "silent_with" not in r and r["datas"][0]["symbol"] == "US500", r
    print("silent programs: more feeds, money, turning orders, a livelier market: all checks passed")


if __name__ == "__main__":
    main()
