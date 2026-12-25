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
"""[NAMED-FEED] and [OWN-CHART]: which bars a file's feeds get - what the name of their data source states, and the chart a
table gives a strategy class that runs alone.

  python -I -B test_charts.py

Runs the backtrader, backtesting.py and vectorbt workers on small files with the made-up bars of test_price_files.py."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_price_files import make_bars  # noqa: E402

WORKERS = HERE.parents[1] / "src" / "Shims" / "Python" / "quantrolean_shims"
HOLD = """import backtrader as bt


class Hold(bt.Strategy):
    def next(self):
        if not self.position:
            self.buy()


"""
OWN = HOLD + """c = bt.Cerebro()
c.addstrategy(Hold)
c.adddata(bt.feeds.GenericCSVData(dataname='data/USDJPY_5m_5Yea.csv'))
c.adddata(bt.feeds.GenericCSVData(dataname='data/xauusd_H1.csv', timeframe=bt.TimeFrame.Minutes))
c.adddata(bt.feeds.GenericCSVData(dataname='prices.txt', timeframe=bt.TimeFrame.Minutes, compression=15))
c.run()
"""
CROSS = """from backtesting import Strategy


class Cross(Strategy):
    def init(self):
        pass

    def next(self):
        if not self.position:
            self.buy()
"""
SIGNALS = """import pandas as pd
import vectorbt as vbt
close = pd.read_csv('prices.csv', index_col=0, parse_dates=True)['Close']
pf = vbt.Portfolio.from_signals(close, close > close.shift(1), close < close.shift(1))
"""


def result(worker: str, folder: Path, bars: Path, text: str, *more) -> dict:
    f = folder / "case.py"
    f.write_text(text, encoding="utf-8")
    run = folder / "run"
    run.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-I", "-B", str(WORKERS / worker), "--file", str(f), "--run-dir", str(run), "--bars",
                    str(bars), *more], check=True, capture_output=True)
    res = json.loads((run / "result.json").read_text(encoding="utf-8"))
    assert res["status"] == "ok", res
    return res


def datas(folder: Path, bars: Path, text: str, *more) -> list:
    res = result("run_backtrader.py", folder, bars, text, *more)
    return [(d["symbol"], d["tf"], d["price_scale"], d.get("stated")) for d in res["results"][0]["datas"]]


def main():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        bars = t / "bars"
        bars.mkdir()
        make_bars(bars)                      # XAUUSD, EURUSD, BTCUSD, US500, NAS100: no USDJPY
        got = datas(t, bars, OWN)
        # a market that is not here leaves the symbol open and still gives its time frame; a named one keeps its prices;
        # the unnamed source gets a symbol that no source named
        assert got[0][1] == "5m" and got[0][3] == "5m", got
        assert got[1] == ("XAUUSD", "1h", 1.0, "XAUUSD 1h"), got
        assert got[2][1] == "15m" and got[2][3] is None and got[2][0] != "XAUUSD", got

        assert datas(t, bars, HOLD)[0][1] == "1h"
        table = t / "charts.csv"
        rows = ["stem;symbol;timeframe", "case;XAUUSD;15m", "other;EURUSD;1d"]
        table.write_text(chr(10).join(rows), encoding="utf-8")
        assert datas(t, bars, HOLD, "--charts", str(table)) == [("XAUUSD", "15m", 10.0, None)]
        res = result("run_backtestingpy.py", t, bars, CROSS, "--charts", str(table))
        assert [(d["symbol"], d["tf"]) for d in res["results"][0]["datas"]] == [("XAUUSD", "15m")], res
        res = result("run_vectorbt.py", t, bars, SIGNALS, "--charts", str(table))
        assert res["tf"] == "15m" and list(res["symbols"].values()) == ["XAUUSD"], (res["tf"], res["symbols"])
        table.write_text(chr(10).join([rows[0], "case;;1d"]), encoding="utf-8")
        assert datas(t, bars, HOLD, "--charts", str(table))[0][1] == "1d"
    print("charts of files and feeds: all checks passed")


if __name__ == "__main__":
    main()
