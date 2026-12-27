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
"""[AUTHOR-SLIPS] names a backtesting.py file reads that its library does not have (quantrolean_shims/slips.py): the value the author means,
and the original's error for everybody else. [ENOUGH-MARGIN]: the worker runs a rule whose orders the author's account cannot pay with more of it.

    python tests/PythonShims/test_author_slips.py"""
import json
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

SHIMS = Path(__file__).resolve().parents[2] / "src/Shims/Python"
sys.path.insert(0, str(SHIMS))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pandas_ta as ta  # noqa: E402
import talib  # noqa: E402

from backtesting import Backtest, Strategy  # noqa: E402
from backtesting.backtesting import _indicator_warmup_nbars, _strategy_indicators  # noqa: E402 - strategies import them
from quantrolean_shims import slips  # noqa: E402

slips.use(__file__)
from backtesting.lib import crossunder  # noqa: E402

N = 400
rng = np.random.default_rng(3)
close = 100 + rng.normal(0, 1, N).cumsum()
FRAME = pd.DataFrame({"Open": close, "High": close + 1, "Low": close - 1, "Close": close + rng.normal(0, .4, N), "Volume": rng.integers(100, 900, N)},
                     index=pd.date_range("2025-01-01", periods=N, freq="h"))
seen, bad = {}, []


def check(what, ok):
    print("ok  " if ok else "FAIL", what)
    if not ok:
        bad.append(what)


def key_error(call):
    try:
        call()
    except KeyError as e:
        return repr(e)


def error(call):
    try:
        call()
    except (AttributeError, TypeError) as e:
        return f"{type(e).__name__}: {e}"


class Slips(Strategy):
    def init(self):
        self.data.df = self.data.df.rename(columns={"Volume": "volume"})
        self.data["Range"] = self.data.High - self.data.Low
        self.v = self.I(lambda: self.data.Volume.rolling(20).quantile(.9))
        self.vi = self.I(talib.VORTEX, self.data.High, self.data.Low, self.data.Close, 14)
        self.cmf = self.I(talib.CMF, self.data.High, self.data.Low, self.data.Close, self.data.Volume, 20)
        self.low = self.I(talib.BBANDS, self.data.Close, timeperiod=20, which=2)
        self.top = self.I(talib.BBANDS, self.data.Close, timeperiod=20, output="upperband")
        self.data.df.columns = self.data.df.columns.str.lower()
        self.high = self.I(talib.MAX, self.data.High, 5)
        self.p = self.I(ta.percentile, self.data.Volume, length=50, percentile=80)
        self.r = self.I(ta.percentrank, self.data.Close, length=30)
        self.m = self.I(ta.median, self.data.Volume, length=50)
        self.e = self.I(ta.sma, self.data.close, length=10)
        seen["columns"] = list(self.data.columns)
        seen["volume"] = np.asarray(self.data.Volume)
        seen["probed"] = (hasattr(self.data.Close, "rolling"), hasattr(self.position, "entry_price"), getattr(self.position, "entry_bar", None))

    def next(self):
        if not self.position():
            seen.setdefault("flat", self.position.entry_price)
            if crossunder(self.data.Close, self.e):
                self.buy(size=1, sl=self.data.Close[-1] - 5)
                self.buy(size=2, sl=self.data.Close[-1] - 6)
        elif len(self.data) - self.position.entry_bar > 9:
            t = self.trades
            seen.setdefault("entry", (self.position.entry_price, sum(x.entry_price * x.size for x in t) / sum(x.size for x in t), self.position.sl, t[-1].sl))
            self.position.close()


with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    stats = Backtest(FRAME, Slips).run()
run, C, V = stats["_strategy"], FRAME.Close.to_numpy(), FRAME.Volume
same = lambda a, b: np.allclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float), equal_nan=True)  # noqa: E731
check("the run trades", stats["# Trades"] > 10)
check("array.rolling is the Series' rolling", same(run.v, V.rolling(20).quantile(.9)))
check("pandas_ta takes the array of a run", same(run.m, V.rolling(50).median()))
check("pandas_ta.percentile with a level", same(run.p, V.rolling(50).quantile(.8)))
check("pandas_ta.percentrank counts the values before", same(run.r[200], (C[170:200] <= C[200]).mean() * 100))
check("data.close is Close", same(run.e, pd.Series(C).rolling(10).mean()))


class Account(Strategy):
    def init(self):
        pass

    def next(self):
        seen["account"] = (self.broker.equity == self.equity == self.broker.get_value(), self.cash == self._broker._cash == self.broker.getcash(),
                           self._broker.starting_cash, hasattr(self, "broker"), hasattr(self._broker, "cash"))


class Names(Strategy):
    """what other libraries call the open trades, the bar's number, the orders and the length of a strategy"""

    def init(self):
        self.data = self.data.drop(columns=["Unnamed: 0"])
        seen["dropped"] = (list(self.data.df.columns), len(self.data))
        plus, minus = ta.vortex(self.data.High.s, self.data.Low.s, self.data.Close.s, length=14)
        self.plus, self.minus = self.I(lambda: plus), self.I(lambda: minus)
        kept = ta.vortex(self.data.High.s, self.data.Low.s, self.data.Close.s, length=14)
        first, second = kept
        seen["names"] = (first, second, list(kept))
        self.fifty = self.I(talib.SMA, self.data.Close, 50)

    def next(self):
        if len(self) == 60:
            self.enter_long(size=1)
        elif self._i == 69:         # the 70th bar
            seen["names_run"] = (len(self.positions), self._i + 1 == len(self.data) == self.data._Data__i, self.equity() == self.equity[-1] == self._broker.equity,
                                 self.broker.equity() == self.equity, type(self.equity * 2) is np.float64, bool(self))
            self.enter_short(size=1)
        elif len(self) == 80:
            self.position.close()


class Orders(Strategy):
    def init(self):
        pass

    def next(self):
        n, price = len(self.data), self.data.Close[-1]
        if n == 10:
            self.buy(size=0)
            self.buy(size=float("nan"))
        elif n == 20:
            self.buy(size=2.6)
        elif n == 30:
            self.position.close()
        elif n == 40:
            self.buy(size=1, sl=price + 9)
        elif n in (50, 60):
            self.buy(size=500)


with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    orders = Backtest(FRAME, Orders).run()
    Backtest(FRAME, Account).run()
    named = Backtest(FRAME.assign(**{"Unnamed: 0": 1.}), Names).run()
check("2.6 units are 3, no units no order, a stop on the wrong side no order", orders["_trades"].Size.tolist() == [3])
check("the account under other names", seen["account"] == (True, True, 10_000, False, False))
check("orders the flat account cannot pay are counted", orders["_strategy"]._broker.ql_unpaid == 2)
vortex = ta.vortex(FRAME.High, FRAME.Low, FRAME.Close, length=14)
check("self.data = self.data.drop(columns=...)", seen["dropped"] == (["Open", "High", "Low", "Close", "Volume"], N))
check("plus, minus = ta.vortex(...) are the columns", same(named["_strategy"].plus, vortex.iloc[:, 0]) and same(named["_strategy"].minus, vortex.iloc[:, 1]))
check("... of a frame that is kept they are its names, as in pandas", seen["names"] == (*vortex.columns, list(vortex.columns)))
check("positions, _i, _Data__i, equity(), equity[-1]", seen["names_run"] == (1, True, True, True, True, True))
check("the library's own names for a strategy's indicators", [k for k, _ in _strategy_indicators(named["_strategy"])] == ["plus", "minus", "fifty"]
      and _indicator_warmup_nbars(named["_strategy"]) == 49)
check("enter_long, enter_short", named["_trades"].EntryBar.tolist() == [60] and named["_trades"].ExitBar.tolist() == [70])
check("the equity is indexed at its end only", error(lambda: named["_strategy"].equity.colour) == "AttributeError: 'numpy.float64' object has no attribute 'colour'"
      or "no attribute 'colour'" in str(error(lambda: named["_strategy"].equity.colour)))
bands, ha = ta.bbands(FRAME.Close, length=20, std=2), ta.heikin_ashi(FRAME.Open, FRAME.High, FRAME.Low, FRAME.Close)
real = {c: vortex.iloc[:, i] for i, c in enumerate(("plus", "minus"))}
check("the lines of ta.vortex under their other names", all(vortex[a] is not None and same(vortex[a], real[b]) for a, b in (
    ("VIp_14", "plus"), ("VIm_14", "minus"), ("VORTICSm_14", "minus"), ("VORTIC_14_14", "plus"), ("VTX_14+", "plus"), ("VTX_14-", "minus"),
    ("VORTICSP_14", "plus"), ("VORTICSN_14", "minus"), ("VORTEX_14D", "minus"), ("VTXP_14", "plus"))))
check("a setting written differently or left out", same(bands["BBU_20_2"], bands.iloc[:, 2]) and same(bands["BBL"], bands.iloc[:, 0])
      and list(bands[["BBL_20_2", "BBM_20_2"]].columns) == list(bands.columns[:2]))
check("HA_OPEN is HA_open", same(ha.HA_OPEN, ha.iloc[:, 0]) and not hasattr(ha, "HA_MIDDLE"))
check("a name with no meaning stays an error", "KeyError" in str(key_error(lambda: bands["SMA_20"])) and type(bands[["BBL_20_2"]]) is pd.DataFrame)
check("talib.VORTEX gives both lines", same(run.vi, vortex.to_numpy().T[:2]))
check("talib.BBANDS with which= gives that line", same(run.low, talib.BBANDS(C, timeperiod=20)[2]))
check("talib.CMF", same(run.cmf, ta.cmf(FRAME.High, FRAME.Low, FRAME.Close, V, length=20)))
check("... and by its name", same(run.top, talib.BBANDS(C, timeperiod=20)[0]))
check("the prices stay when the columns are renamed in place", same(run.high, talib.MAX(FRAME.High.to_numpy(), 5)) and "renamed price columns" in slips.used())
check("a frame with other names stays as the author made it", seen["columns"] == ["open", "high", "low", "close", "volume", "range"])
check("... and the run keeps its prices", same(seen["volume"], V))
check("the position's entry is the average one, its stop the last trade's", same(seen["entry"][0], seen["entry"][1]) and seen["entry"][2] == seen["entry"][3])
check("no entry when flat", np.isnan(seen["flat"]))
check("hasattr and getattr with a default still say no", seen["probed"] == (False, False, None))
check("a name nobody can mean stays missing", error(lambda: run.position.colour) == "AttributeError: 'Position' object has no attribute 'colour'")
check("a data column the author had stays missing", error(lambda: run.data.funding_rate) == "AttributeError: Column 'funding_rate' not in data")
check("the names used are listed", {"array.rolling", "talib.CMF", "position.entry_price", "position()", "backtesting.lib.crossunder", "data.df = frame"} <= set(slips.used()))
slips.use()
off = named["_strategy"]
check("off: the other names", [error(f) for f in (lambda: len(off), lambda: off.equity(), lambda: off.positions, lambda: off._i, lambda: off.enter_short)] == [
    "TypeError: object of type 'Names' has no len()", "TypeError: 'numpy.float64' object is not callable", "AttributeError: 'Names' object has no attribute 'positions'",
    "AttributeError: 'Names' object has no attribute '_i'", "AttributeError: 'Names' object has no attribute 'enter_short'"])
check("off: a strategy is true, its equity numpy's", bool(off) and type(off.equity) is np.float64)
a, b = ta.vortex(FRAME.High, FRAME.Low, FRAME.Close, length=14)
check("off: a result unpacks to its names", (a, b) == tuple(vortex.columns))
try:
    off.data = FRAME
    check("off: data has no setter", False)
except AttributeError as e:
    check("off: data has no setter", str(e) == "property 'data' of 'Names' object has no setter")
check("off: the array", error(lambda: run.data.Close.rolling) == "AttributeError: '_Array' object has no attribute 'rolling'")
check("off: talib", error(lambda: talib.VORTEX) == "AttributeError: module 'talib' has no attribute 'VORTEX'")
check("off: an argument talib does not have", error(lambda: talib.BBANDS(C, which=2)) == "TypeError: BBANDS() got an unexpected keyword argument 'which'")
check("an argument too many", error(lambda: talib.SMA(C, 20, 3)) == "TypeError: SMA() takes at most 2 positional arguments (3 given)")
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    try:
        Backtest(FRAME, Orders).run()
        check("off: an order of no units ends the run", False)
    except AssertionError as e:
        check("off: an order of no units ends the run", str(e).startswith("size must be a positive fraction"))
check("off: the position", error(lambda: run.position()) == "TypeError: 'Position' object is not callable")
check("off: pandas_ta gives None for an array", ta.median(np.arange(99.), length=5) is None)
RISKY = """
import pandas as pd
from backtesting import Backtest, Strategy
from backtesting.lib import crossunder


class Risky(Strategy):
    def init(self):
        self.mean = self.I(lambda: self.data.Close.rolling(20).mean())

    def next(self):
        price = self.data.Close[-1]
        if not self.position and crossunder(self.data.Close, self.mean):
            self.buy(size=self.equity * .02 / (price * .001), sl=price * .999, tp=price * 1.002)


data = pd.read_csv("BTC-USD-1h.csv", index_col=0, parse_dates=True)
bt = Backtest(data, Risky, cash=10_000)
print(bt.run())
"""
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    t = Path(tmp)
    (t / "bars").mkdir()
    for tf, step in (("1h", 3600), ("1d", 86400), ("1m", 60), ("5m", 300)):
        c = 300 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, .004, 3000)))
        o = np.r_[300., c[:-1]]
        for sym in ("US500", "BTCUSD"):
            np.savez(t / "bars" / f"{sym}_{tf}.npz", time=1735689600 + step * np.arange(3000), o=o, h=np.maximum(o, c) * 1.001, l=np.minimum(o, c) * .999, c=c, v=np.full(3000, 100.))
    (t / "risky.py").write_text(RISKY, encoding="utf-8")
    p = subprocess.run([sys.executable, "-I", "-B", SHIMS / "quantrolean_shims/run_backtestingpy.py", "--file", t / "risky.py", "--run-dir", t / "out", "--bars", t / "bars"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    r = json.loads((t / "out/result.json").read_text(encoding="utf-8")) if p.returncode == 0 else {"results": [{}], "error": p.stderr[-800:]}
    one = r["results"][0]
    own = one.get("own_account") or {}
    check("[ENOUGH-MARGIN] the rule trades, its own account is kept", one.get("trades", 0) > 50 and one.get("enough_margin") == 100 and own.get("trades") == 0
          and own.get("unpaid_orders", 0) > 50 and own.get("start_value") == 10000 and one.get("start_value") == 1000000)
    check("the worker lists the names", {"array.rolling", "backtesting.lib.crossunder", "part of a unit"} <= set(r.get("author_slips") or {}))
    if bad:
        print(json.dumps(r)[:1500])
print("FAILED: " + ", ".join(bad) if bad else "all passed")
sys.exit(bool(bad))
