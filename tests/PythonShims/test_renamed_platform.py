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
"""A strategy written for a renamed copy of freqtrade ([RENAMED-PLATFORM], renamed.py): the other name answers with this package's freqtrade; the
copy beside the strategy never runs. The same for a copy of backtesting.py ([RENAMED-BACKTESTING]). And the namespaces typing.io and typing.re, which newer Python versions do not have (compat.py).

  python -I tests/PythonShims/test_renamed_platform.py"""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SHIM = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
FAILS = []
CODE = '''from typing.io import IO
from typing.re import Pattern
import freqtrade.strategy
import coingro.vendor.qtpylib.indicators as qtpylib
from coingro.persistence import Trade
from coingro.strategy import IStrategy, IntParameter
from coingro.strategy.interface import IStrategy as Same

assert Same is IStrategy is freqtrade.strategy.IStrategy
assert freqtrade.strategy.__spec__.name == "freqtrade.strategy"


class Turns(IStrategy):
    timeframe = "1h"
    minimal_roi = {"0": 10}
    stoploss = -0.9
    every = IntParameter(2, 100, default=50, space="buy")

    def populate_indicators(self, frame, metadata):
        frame["row"] = range(len(frame))
        frame["middle"] = qtpylib.typical_price(frame)
        return frame

    def populate_entry_trend(self, frame, metadata):
        frame.loc[(frame["row"] % self.every.value == 0) & (frame["middle"] > 0), "enter_long"] = 1
        return frame

    def populate_exit_trend(self, frame, metadata):
        frame.loc[frame["row"] % self.every.value == 20, "exit_long"] = 1
        return frame
'''

ENGINE = '''import os
import sys
import backtesting
from synapse.backtesting import Backtest, Strategy
from synapse.lib import crossover
from synapse.risk_management.share import Share
from synapse.multi_backtester.multi_backtester import MultiBacktest

home = "/home/nobody_here/project"      # the author's folder: its modules are the repository's
sys.path.insert(0, home)
assert os.listdir(home) == ["synapse"] and "risk_management" in os.listdir(os.path.join(home, "synapse"))
assert Strategy is backtesting.Strategy and Backtest is backtesting.Backtest


class Turns(Strategy):
    def init(self):
        self.size = Share(self, share=0.5)
        self.fast = self.I(self.data.ta.sma(5))
        self.slow = self.I(self.data.df.Close.rolling(20).mean(), name="slow")

    def next(self):
        if crossover(self.fast, self.slow):
            for trade in self.trades():
                trade.close()
            self.buy(size=self.size.get())
        elif crossover(self.slow, self.fast):
            self.position().close()
            self.sell(size=self.size.get(), ticker=self.data.tickers[0])


if __name__ == "__main__":
    many = MultiBacktest(Turns, cash=50000, commission=0.001, database_name="results")
    many.backtest_stock("ADBE", "1day", "us", "somewhere")
'''
SHARE = """from synapse.backtesting import Strategy


class Share:
    def __init__(self, strategy, share):
        assert isinstance(strategy, Strategy)
        self.strategy, self.share = strategy, share

    def get(self):
        return max(1, int(self.strategy.equity(None) * self.share / self.strategy.data.Close[-1]))
"""


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name, "" if ok else detail)
    if not ok:
        FAILS.append(name)


def run(d: Path, name: str, beside: str) -> dict:
    """beside: what the repository has under the other name - the platform's copy, something else, or nothing"""
    home = d / name
    (home / "run").mkdir(parents=True)
    file = home / "strategy.py"
    file.write_text(CODE, encoding="utf-8")
    own = home / "modules" / "strategy" / "coingro"
    (own / "strategy" if beside else own.parent).mkdir(parents=True)
    for f in {"copy": ("__init__.py", "strategy/__init__.py", "strategy/interface.py"), "other": ("__init__.py", "strategy/__init__.py")}.get(beside, ()):
        (own / f).write_text("raise SystemError('the copy ran')", encoding="utf-8")
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIM / "quantrolean_shims" / "run_freqtrade.py"), "--file", str(file), "--run-dir", str(home / "run"),
                    "--bars", str(d / "bars"), "--modules", str(home / "modules"), "--trades"], capture_output=True, stdin=subprocess.DEVNULL)
    return json.loads((home / "run" / "result.json").read_text(encoding="utf-8"))


def engine(d: Path, name: str, copy: bool) -> dict:
    """a strategy for a copy of backtesting.py; copy: the platform's copy lies beside the module of the repository"""
    home = d / name
    (home / "run").mkdir(parents=True)
    file = home / "strategy.py"
    file.write_text(ENGINE, encoding="utf-8")
    own = home / "modules" / "strategy" / "synapse"
    (own / "risk_management").mkdir(parents=True)
    (own / "risk_management" / "share.py").write_text(SHARE, encoding="utf-8")
    for f in ("__init__.py", "backtesting.py") if copy else ():
        (own / f).write_text("raise SystemError('the copy ran')", encoding="utf-8")
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIM / "quantrolean_shims" / "run_backtestingpy.py"), "--file", str(file), "--run-dir", str(home / "run"),
                    "--bars", str(d / "bars"), "--modules", str(home / "modules"), "--trades"], capture_output=True, stdin=subprocess.DEVNULL)
    return json.loads((home / "run" / "result.json").read_text(encoding="utf-8"))


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "bars").mkdir()
        t = np.arange(1735689600, 1735689600 + 3600 * 1500, 3600)
        c = 90000 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.001, len(t))))
        o = np.r_[90000.0, c[:-1]]
        np.savez(d / "bars" / "BTCUSD_1h.npz", time=t, o=o, h=np.maximum(o, c) * 1.0005, l=np.minimum(o, c) * 0.9995, c=c, v=np.full(len(t), 100.0))
        (d / "bars" / "BTCUSD_1h.csv.json").write_text(json.dumps({"symbol": "BTCUSD", "timeframe": "1h", "source": "made up"}))
        for tf, step in (("1d", 86400), ("1h", 3600)):
            np.savez(d / "bars" / f"US500_{tf}.npz", time=1735689600 + step * np.arange(len(t)), o=o / 5, h=np.maximum(o, c) / 4.99, l=np.minimum(o, c) / 5.01, c=c / 5, v=np.full(len(t), 100.0))
        with ThreadPoolExecutor(5) as ex:
            engines = [ex.submit(engine, d, "engine" + str(k), k) for k in (True, False)]
            got = dict(zip(("copy", "", "other"), ex.map(lambda q: run(d, *q), (("there", "copy"), ("alone", ""), ("else", "other")))))
    for name, r in (("the copy beside it", got["copy"]), ("no copy beside it", got[""])):
        one = (r.get("results") or [{}])[0]
        check(f"{name}: the other name is the platform", r["status"] == "ok" and r.get("renamed_platform") == ["coingro"], str(r)[:1500])
        check(f"{name}: the strategy trades", one.get("trades", 0) >= 25, str(one.get("trades")))
    r = got["other"]
    check("a package of the repository without the interface stays itself", r["status"] == "error" and "renamed_platform" not in r and "the copy ran" in str(r["error"]), str(r)[:900])
    r, one = engines[0].result(), (engines[0].result().get("results") or [{}])[0]
    check("a copy of backtesting.py: the platform, the repository's module and the settings of its many-markets test", r["status"] == "ok"
          and r.get("renamed_platform") == ["synapse"] and r.get("mode") == "captured" and one.get("start_value") == 50000 and one.get("trades", 0) >= 20, str(r)[:1500])
    r = engines[1].result()
    check("a folder of that name that is no copy stays itself", "renamed_platform" not in r, str(r)[:900])
    print("all good" if not FAILS else f"{len(FAILS)} FAILED")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
