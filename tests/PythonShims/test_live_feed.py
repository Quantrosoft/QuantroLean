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
"""[LIVE-FEED]: --live lets a backtrader file written for a live feed trade (quantrolean_shims/run_backtrader.py); a feed class
whose __init__ leaves out the base class's, and bt.commissions.

    python -I tests/PythonShims/test_live_feed.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path[:0] = [str(SHIMS)]
import numpy as np  # noqa: E402

WAITS = """
import backtrader as bt


class Waits(bt.Strategy):
    def start(self):
        self.live = False
        self.told = []

    def notify_data(self, data, status, *args, **kwargs):
        self.told.append(data._getstatusname(status))
        self.live = status == data.LIVE

    def next(self):
        assert self.told in ([], ["LIVE"])
        if not self.live:
            return
        if not self.position and self.data.close[0] > self.data.close[-1]:
            self.buy()
        elif self.position and self.data.close[0] < self.data.close[-1]:
            self.close()
"""
ASKS = """
import backtrader as bt
from backtrader.broker import BrokerBase


class LiveBroker(BrokerBase):
    def getcash(self):
        raise RuntimeError("no connection")


class Asks(bt.Strategy):
    def next(self):
        if self.data._state != 0 or self.data.contractdetails is not None:
            return
        assert self.broker._store.get_interval(self.data._timeframe, self.data._compression) == "1h"
        store, name = self.broker._store, self.data._name
        assert store.get_symbol_balance(name) == (0.0, name)
        assert store.format_price(name, 1.5) == 1.5 and float(store.format_quantity(name, 2)) == 2.0
        assert 0 < store._min_order[name] < 0.01 and store._min_order_in_target[name] == 10.0
        if not self.position and self.data.close[0] > self.data.close[-1]:
            order = self.buy()
            assert order.binance_order["orderId"] == order.bybit_order["orderId"] == order.ref
        elif self.position and self.data.close[0] < self.data.close[-1]:
            self.close()


cerebro = bt.Cerebro()
cerebro.setbroker(LiveBroker())
cerebro.adddata(bt.feeds.GenericCSVData(dataname="bars.csv", timeframe=bt.TimeFrame.Minutes, compression=60))
cerebro.addstrategy(Asks)
cerebro.run()
"""


def bars(folder: Path) -> None:
    rng = np.random.default_rng(1)
    for tf, step, n in (("1h", 3600, 3000), ("1d", 86400, 700), ("1m", 60, 3000)):
        c = 100 * np.exp(np.cumsum(rng.normal(0, 0.004, n)))
        o = np.r_[100.0, c[:-1]]
        np.savez(folder / f"US500_{tf}.npz", time=1735689600 + step * np.arange(n, dtype="int64"), o=o, h=np.maximum(o, c) * 1.001,
                 l=np.minimum(o, c) * 0.999, c=c, v=np.full(n, 100.0))


def run(t: Path, name: str, text: str, *more) -> dict:
    f = t / f"{name}.py"
    f.write_text(text, encoding="utf-8")
    d = t / f"{name}_{len(more)}"
    p = subprocess.run([sys.executable, "-I", "-B", str(SHIMS / "quantrolean_shims" / "run_backtrader.py"), "--file", str(f), "--run-dir",
                        str(d), "--bars", str(t / "bars"), *more], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads((d / "result.json").read_text(encoding="utf-8"))


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t = Path(tmp)
        (t / "bars").mkdir()
        bars(t / "bars")
        r = run(t, "waits", WAITS)["results"][0]
        assert r["status"] == "ok" and r["trades"] == 0, r
        r = run(t, "waits", WAITS, "--live")
        assert r["live"] and r["results"][0]["status"] == "ok" and r["results"][0]["trades"] > 50, r
        r = run(t, "asks", ASKS)["results"][0]
        assert r["status"] == "error", r
        r = run(t, "asks", ASKS, "--live")
        assert r["mode"] == "captured" and r["results"][0]["status"] == "ok" and r["results"][0]["trades"] > 50, r
    import backtrader as bt

    class Bare(bt.feed.DataBase):
        def __init__(self, table="prices"):
            self.table = table

    feed = Bare()
    assert feed._compensate is None and feed._started is False and feed._qcheck == 0.0
    assert bt.commissions.CommInfo_Stocks_Perc.params.stocklike is True
    from backtrader.commissions import CommInfo_Futures_Fixed
    assert CommInfo_Futures_Fixed.params.commtype == bt.CommInfoBase.COMM_FIXED
    print("test_live_feed: passed")


if __name__ == "__main__":
    main()
