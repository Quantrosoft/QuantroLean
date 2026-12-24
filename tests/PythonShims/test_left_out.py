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
"""[LEFT-OUT]: --rest runs the strategies of a file its normal run leaves out, and only those (quantrolean_shims/leftout.py);
[NAMED-STRATEGIES]: a freqtrade strategy loads others by name (freqtrade/resolvers).

    python -I tests/PythonShims/test_left_out.py

The workers run small files on made-up bars, once as always and once with --rest."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path[:0] = [str(SHIMS)]
import numpy as np  # noqa: E402

RULE = """
    def next(self):
        if not self.position and self.data.close[0] > self.data.close[-{n}]:
            self.buy()
        elif self.position and self.data.close[0] < self.data.close[-{n}]:
            self.close()
"""
BT = "import backtrader as bt\n" + "".join(
    f"\nclass Rule{n}(bt.Strategy):\n{RULE.format(n=n)}" for n in range(1, 7)) + """

class Variant(Rule1):
    def stop(self):
        pass


class Template(bt.Strategy):
    def next(self):
        if self.wants():
            self.buy()

    def wants(self):
        raise NotImplementedError


class Filled(Template):
    def wants(self):
        return not self.position


class Watcher(bt.Strategy):
    def next(self):
        pass


class LoudWatcher(Watcher):
    def stop(self):
        print("done")
"""
OWN_RUN = """

cerebro = bt.Cerebro()
cerebro.addstrategy(Rule2)
cerebro.adddata(bt.feeds.GenericCSVData(dataname="bars.csv"))
cerebro.run()
"""
BTPY = """
from backtesting import Strategy


class First(Strategy):
    def init(self):
        pass

    def next(self):
        if not self.position and self.data.Close[-1] > self.data.Close[-2]:
            self.buy()
        elif self.position and self.data.Close[-1] < self.data.Close[-2]:
            self.position.close()


class Second(First):
    pass
"""
FT = """
from freqtrade.strategy import IStrategy


class Base(IStrategy):
    timeframe = "1h"
    stoploss = -0.1
    minimal_roi = {"0": 0.01}

    def populate_indicators(self, dataframe, metadata):
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        dataframe.loc[dataframe["close"] > dataframe["close"].shift(1), "enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        return dataframe


class Trailed(Base):
    trailing_stop = True


class Bare(IStrategy):
    timeframe = "1h"

    def populate_entry_trend(self, dataframe, metadata):
        return dataframe


class Full(Bare):
    stoploss = -0.1
    minimal_roi = {"0": 0.01}

    def populate_entry_trend(self, dataframe, metadata):
        dataframe.loc[dataframe["close"] < dataframe["close"].shift(1), "enter_long"] = 1
        return dataframe
"""
MEMBERS = """
from freqtrade.resolvers import StrategyResolver
from freqtrade.strategy import IStrategy
from marks import mark


class Combined(IStrategy):
    timeframe = "1h"
    stoploss = -0.1
    minimal_roi = {"0": 0.01}

    def populate_indicators(self, dataframe, metadata):
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        self.config["strategy"] = "Full"
        member = StrategyResolver.load_strategy(self.config)
        member.dp = self.dp
        assert member.timeframe == "1h"
        assert mark(dataframe)[0] == "nan"      # numpy 1's where in a module of the repository
        dataframe["enter_long"] = member.advise_entry(member.advise_indicators(dataframe.copy(), metadata), metadata)["enter_long"]
        assert (member.advise_buy(dataframe.copy(), metadata)["buy"].fillna(0) == dataframe["enter_long"].fillna(0)).all()
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        return dataframe
"""
MARKS = """
import numpy as np


def mark(frame):
    return np.where(frame.index > 0, "up", np.nan)
"""


def bars(folder: Path) -> None:
    rng = np.random.default_rng(1)
    for tf, step, n in (("1h", 3600, 3000), ("1d", 86400, 700), ("1m", 60, 3000), ("5m", 300, 3000)):
        c = 100 * np.exp(np.cumsum(rng.normal(0, 0.004, n)))
        o = np.r_[100.0, c[:-1]]
        t = 1735689600 + step * np.arange(n, dtype="int64")
        for sym in ("US500", "BTCUSD"):
            np.savez(folder / f"{sym}_{tf}.npz", time=t, o=o, h=np.maximum(o, c) * 1.001, l=np.minimum(o, c) * 0.999, c=c,
                     v=np.full(n, 100.0))


def run(t: Path, worker: str, name: str, text: str, *more) -> dict:
    f = t / f"{name}.py"
    f.write_text(text, encoding="utf-8")
    d = t / f"{name}_{worker}_{len(more)}"
    p = subprocess.run([sys.executable, "-I", "-B", str(SHIMS / "quantrolean_shims" / f"run_{worker}.py"), "--file", str(f), "--run-dir",
                        str(d), "--bars", str(t / "bars"), *more], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads((d / "result.json").read_text(encoding="utf-8"))


def names(r: dict) -> list:
    return [x["class"] for x in r.get("results") or []]


def traded(r: dict) -> bool:
    return all(x["status"] == "ok" and x["trades"] > 0 for x in r["results"])


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t = Path(tmp)
        (t / "bars").mkdir()
        bars(t / "bars")
        # the leaves in file order: Rule2 ... Rule6, Variant, Filled, LoudWatcher; whole bases: Rule1; not whole: Template, Watcher
        r = run(t, "backtrader", "many", BT)
        assert names(r) == ["Rule2", "Rule3", "Rule4", "Rule5"], names(r)
        r = run(t, "backtrader", "many", BT, "--rest")
        assert r["mode"] == "rest" and names(r) == ["Rule6", "Variant", "Filled", "LoudWatcher", "Rule1"], names(r)
        # the file's own run holds Rule2: all others stay behind
        r = run(t, "backtrader", "own", BT + OWN_RUN)
        assert r["mode"] == "captured" and names(r) == ["Rule2"], (r["mode"], names(r))
        r = run(t, "backtrader", "own", BT + OWN_RUN, "--rest")
        assert names(r) == ["Rule3", "Rule4", "Rule5", "Rule6", "Variant", "Filled", "LoudWatcher", "Rule1"], names(r)
        r = run(t, "backtestingpy", "two", BTPY)
        assert names(r) == ["Second"], names(r)
        r = run(t, "backtestingpy", "two", BTPY, "--rest")
        assert r["mode"] == "rest" and names(r) == ["First"] and traded(r), r
        r = run(t, "backtestingpy", "none", BTPY.split("class Second")[0], "--rest")
        assert r["status"] == "nothing_left" and not names(r), r
        r = run(t, "freqtrade", "base", FT)
        assert names(r) == ["Trailed", "Full"], names(r)
        r = run(t, "freqtrade", "base", FT, "--rest")
        assert names(r) == ["Base"] and traded(r), r
        # [NAMED-STRATEGIES] Combined loads Full from the module folder: the same trades as Full's own
        full = [x for x in run(t, "freqtrade", "base", FT)["results"] if x["class"] == "Full"][0]
        (t / "modules" / "combined").mkdir(parents=True)
        (t / "modules" / "combined" / "marks.py").write_text(MARKS, encoding="utf-8")
        r = run(t, "freqtrade", "combined", MEMBERS, "--modules", str(t / "modules"))
        assert r["status"] == "error" and "no file of the strategy's repository" in r["results"][0]["error"]["msg"], r
        (t / "modules" / "combined" / "strategies").mkdir()
        (t / "modules" / "combined" / "strategies" / "many.py").write_text(FT, encoding="utf-8")
        r = run(t, "freqtrade", "combined", MEMBERS, "--modules", str(t / "modules"), "--trades")["results"][0]
        assert r["status"] == "ok" and r["trades"] == full["trades"] > 0, (r, full)
    print("test_left_out: passed")


if __name__ == "__main__":
    main()
