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
"""[CLASS-RUNS], [OWN-CONFIG], [OWN-PARAMS], [OWN-SIGNALS], [COLUMN-CASE], [QUIET-MODULES], [PRICE-CLIENTS], [ONE-PROCESS] and
[ASKED-ARGS], [LEFT-BY-EXIT] and [OWN-LIST]: what the Python workers do for a file that would otherwise build nothing.

  python -I -B test_class_runs.py

Runs the vectorbt and the backtrader worker on small files with the made-up bars of test_price_files.py."""
import argparse
import concurrent.futures
import multiprocessing
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src" / "Shims" / "Python"))
from quantrolean_shims import clients, oneprocess, quiet  # noqa: E402
from quantrolean_shims.bars import BarSource  # noqa: E402
from quantrolean_shims.standins import Prices  # noqa: E402
from test_charts import result  # noqa: E402
from test_price_files import make_bars  # noqa: E402

HEAD = """import dataclasses
import pandas as pd
import vectorbt as vbt
"""
CLASS = HEAD + """

@dataclasses.dataclass
class Settings:
    fast: int = 5
    slow: int = 20


class Backtester:
    def __init__(self, data: pd.DataFrame, config: Settings, initial_capital):
        self.data, self.config, self.cash = data.copy(), config, initial_capital

    def _build(self):
        close = self.data["close"]
        fast, slow = close.rolling(self.config.fast).mean(), close.rolling(self.config.slow).mean()
        return vbt.Portfolio.from_signals(close, fast > slow, fast < slow, init_cash=self.cash)

    def optimize(self):
        raise RuntimeError("a search is not the first thing to run")

    def run(self):
        return self._build()
"""
BASE = """import abc


class BaseStrategy(abc.ABC):
    def __init__(self, fast=5, slow=20):
        self.fast, self.slow = fast, slow

    @abc.abstractmethod
    def generate_signals(self, df):
        ...
"""
CROSS = """from strategies.base import BaseStrategy


class Cross(BaseStrategy):
    def generate_signals(self, df):
        fast, slow = df["close"].rolling(self.fast).mean(), df["close"].rolling(self.slow).mean()
        return fast > slow, fast < slow


class Reverse(Cross):
    def generate_signals(self, df):
        return super().generate_signals(df)[::-1]


class NeedsAKey(Cross):
    def __init__(self, api_key):
        super().__init__()


class CrossResult:
    pass
"""
ENGINE = HEAD + """from strategies.base import BaseStrategy


def run_backtest(strategy: BaseStrategy, df: pd.DataFrame):
    entries, exits = strategy.generate_signals(df)
    return vbt.Portfolio.from_signals(df["close"], entries, exits)
"""
RULES = """import dataclasses
import pandas as pd


@dataclasses.dataclass
class Decisions:
    entries: pd.Series
    exits: pd.Series
    direction: str = "long"


def cross_signals(df, params: dict):
    fast, slow = df["close"].rolling(params.get("fast", 5)).mean(), df["close"].rolling(int(params.get("slow", 20))).mean()
    return Decisions(fast > slow, fast < slow)


def threshold_signals(df, params: dict):
    return df["close"] > params["level"], df["close"] < params["level"]


def signal_count(df):
    raise RuntimeError("no rule")
"""
WANTS_SIGNALS = HEAD + """

def run_backtest(df: pd.DataFrame, entries: pd.Series, exits: pd.Series):
    return vbt.Portfolio.from_signals(df["close"], entries, exits)
"""
BY_NAME = HEAD + """

class Rules:
    @staticmethod
    def cross(df):
        fast, slow = df["close"].rolling(5).mean(), df["close"].rolling(20).mean()
        return fast > slow, fast < slow

    @staticmethod
    def reverse(df):
        return Rules.cross(df)[::-1]


MAP = {"cross": Rules.cross, "reverse": Rules.reverse}


def signals_of(name, df):
    if name not in MAP:
        raise KeyError(name)
    return MAP.get(name)(df)


def run_backtest(df, strategy_name: str):
    entries, exits = signals_of(strategy_name, df)
    return vbt.Portfolio.from_signals(df["close"], entries, exits)
"""
BY_FUNCTION = HEAD + """

class Rules:
    @staticmethod
    def cross_strategy(df):
        fast, slow = df["close"].rolling(5).mean(), df["close"].rolling(20).mean()
        return fast > slow, fast < slow


def run_backtest(df, strategy_func):
    entries, exits = strategy_func(df)
    return vbt.Portfolio.from_signals(df["close"], entries, exits)
"""
SIGNALS = HEAD + """DEFAULT_PARAMS = {"n": 10}


def ma_signals(df, params):
    mean = df["Close"].rolling(params["n"]).mean()
    return df["Close"] > mean, df["Close"] < mean


def backtest(close, entries, exits):
    return vbt.Portfolio.from_signals(close, entries, exits)
"""
LACKS = HEAD + """

def backtest(close, threshold):
    return vbt.Portfolio.from_signals(close, close > threshold, close < threshold)
"""
PAGE = HEAD + """import streamlit as st
import structlog
from tenacity import retry, stop_after_attempt
import yfinance as yf

log = structlog.get_logger()
n = st.sidebar.slider("window", 2, 50, 12)
kind = st.selectbox("average", ["sma", "ema"])
left, right = st.columns(2)


@retry(stop=stop_after_attempt(3))
def load(name):
    return yf.download(name)


if left.button("Run backtest"):
    close = load("SPY")["Close"].squeeze()
    mean = close.rolling(n).mean() if kind == "sma" else None
    log.info("loaded", bars=len(close))
    pf = vbt.Portfolio.from_signals(close, close > mean, close < mean)
    right.metric("return", 1)
    st.stop()
    raise RuntimeError("the page ended above")
"""
ASKED = HEAD + """import argparse
from multiprocessing import Pool


def mean(n):
    return n + 5


p = argparse.ArgumentParser()
p.add_argument("--data", required=True)
p.add_argument("--symbol", required=True)
a = p.parse_args()
close = pd.read_csv(a.data, index_col=0, parse_dates=True)["Close"]
with Pool(8) as pool:
    ns = pool.map(mean, [1, 2])
for n in ns:
    vbt.Portfolio.from_signals(close, close > close.rolling(n).mean(), close < close.rolling(n).mean())
"""


def built(name: str, root: Path, bars: Path, text: str) -> dict:
    folder = root / name
    folder.mkdir()
    return result("run_vectorbt.py", folder, bars, text) if name != "lacks" else lacking(folder, bars, text)


def lacking(folder: Path, bars: Path, text: str) -> dict:
    try:
        return result("run_vectorbt.py", folder, bars, text)
    except AssertionError as e:
        return e.args[0]


def workers(root: Path, bars: Path):
    cases = {"class": CLASS, "signals": SIGNALS, "lacks": LACKS, "page": PAGE, "asked": ASKED}
    with ThreadPoolExecutor(3) as pool:
        res = dict(zip(cases, pool.map(lambda n: built(n, root, bars, cases[n]), cases)))
    assert [(d["function"], d["status"]) for d in res["class"]["driven"]] == [("Backtester.run", "ok")], res["class"]["driven"]
    assert [(d["function"], d["status"]) for d in res["signals"]["driven"]] == [("backtest <- ma_signals", "ok")], res["signals"]["driven"]
    assert res["lacks"]["driven"] == [{"function": "backtest", "status": "skipped", "missing": ["threshold"]}], res["lacks"]
    assert res["page"]["portfolios_built"] == 1 and "SystemExit" in str(res["page"]["main_error"]), res["page"]
    assert {"streamlit", "structlog", "tenacity"} <= set(res["page"]["quiet_modules"]), res["page"]["quiet_modules"]
    assert res["asked"]["portfolios_built"] == 2 and "main_error" not in res["asked"], res["asked"]


def quiet_modules():
    st = quiet.module("streamlit")
    assert st.number_input("n", 1, 9, 4) == 4 and st.number_input("n", min_value=2) == 2 and st.slider("n", 0.5, 2.0) == 0.5
    assert st.checkbox("x") is False and st.multiselect("m", ["a", "b"], ["b"]) == ["b"] and st.radio("r", ("a", "b"), 1) == "b"
    assert st.button("Run") and not st.button("Delete") and st.secrets["key"] == ""
    a, b = st.tabs(["one", "two"])
    with a, st.expander("more"):
        assert b.text_input("t", "v") == "v"
    st.session_state.runs = 1
    assert st.session_state["runs"] == 1 and "other" not in st.session_state
    fn = lambda x: x + 1    # noqa: E731
    assert st.cache_data(fn) is fn and st.cache_data(ttl=60)(fn)(1) == 2
    px = quiet.module("plotly.express")
    assert px.line([1], x="a").update_layout(title="t") is not None
    try:
        float(px.line([1]))
    except TypeError:
        pass
    else:
        raise AssertionError("a picture has no number")
    assert issubclass(quiet.module("tenacity").RetryError, Exception)
    assert quiet.quiet("plotly.graph_objects") and not quiet.quiet("pandas")


def price_clients(bars: Path):
    prices = Prices(BarSource(bars, "US500"), "1h", 100)
    text = "from binance.client import Client\nimport MetaTrader5 as mt5\nimport openalgo\nimport akshare\nfrom alpaca.data import x\nimport baostock as bs\nfrom pandas_datareader import data as pdr"
    assert clients.install(prices, text) == ["binance", "MetaTrader5", "openalgo", "alpaca", "akshare", "baostock", "pandas_datareader"]
    assert "tushare" not in sys.modules and "alpaca_trade_api" not in sys.modules
    from binance.client import Client
    c = Client("", "")
    rows = c.get_historical_klines("BTCUSDT", Client.KLINE_INTERVAL_15MINUTE, "1 Dec, 2025")
    assert len(rows[0]) == 12 and rows[1][0] - rows[0][0] == 900000 and rows[0][6] == rows[1][0] - 1, rows[:2]
    first = c.get_klines(symbol="BTCUSDT", interval="15m", startTime=rows[0][0], limit=10)
    after = c.get_klines(symbol="BTCUSDT", interval="15m", startTime=first[-1][0] + 1, limit=10)
    assert first == rows[:10] and after == rows[10:20]
    try:
        c.create_order(symbol="BTCUSDT")
    except Exception as e:      # noqa: BLE001
        assert "MissingModule" in type(e).__name__, e
    else:
        raise AssertionError("an order went through")
    import MetaTrader5 as mt5
    r = pd.DataFrame(mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H1, 0, 50))
    assert mt5.initialize() and r["time"].diff().dropna().mode()[0] == 3600 and list(r)[:5] == ["time", "open", "high", "low", "close"]
    from openalgo import api, ta
    df = api(api_key="k").history(symbol="SPY", exchange="NSE", interval="5m", start_date="2025-12-01", end_date="2025-12-02")
    assert list(df) == ["close", "high", "low", "open", "volume"] and str(df.index.tz) == "Asia/Kolkata"
    a, b = pd.Series([1, 1, 3, 3, 1, 1, 3.0]), pd.Series([2.0] * 7)
    assert ta.crossover(a, b).tolist() == [False, False, True, False, False, False, True]
    assert ta.crossunder(a, b).tolist() == [False, False, False, False, True, False, False]
    buy, sell = np.array([1, 1, 0, 0, 1, 1], bool), np.array([0, 0, 1, 1, 0, 0], bool)
    assert ta.exrem(buy, sell).tolist() == [True, False, False, False, True, False]
    assert ta.flip(buy, sell).tolist() == [True, True, False, False, True, True]
    assert isinstance(ta.ema(df["close"], 9), pd.Series) and isinstance(ta.highest(df["high"], 9), np.ndarray)
    line, side = ta.supertrend(df["high"], df["low"], df["close"], 10, 3.0)
    known = side.notna()
    assert known.sum() > 50 and set(side[known]) <= {-1.0, 1.0}
    assert ((line < df["close"]) == (side == -1.0))[known].all()        # the line is below the price while it rises
    import akshare
    import baostock as bs
    import pandas_datareader as pdr
    import pandas_datareader.data as web
    one, two = web.DataReader("SPY", "yahoo", "2025-12-01"), pdr.data.get_data_yahoo(["SPY", "QQQ"], start="2025-12-01")
    assert list(one.columns) == ["High", "Low", "Open", "Close", "Volume", "Adj Close"] and one.index.tz is None
    assert list(two["Adj Close"].columns) == ["SPY", "QQQ"] and np.allclose(two["Close"]["SPY"].dropna(), one["Close"]) and two.columns.names == ["Attributes", "Symbols"], two.head()
    turned = pdr.DataReader("SPY", data_source="stooq", start="2025-12-01")
    assert turned.index[0] == one.index[-1] and "Adj Close" not in turned
    index = web.DataReader(["SP500", "DEXUSEU"], "fred", "2025-12-01")
    assert list(index.columns) == ["SP500", "DEXUSEU"] and index.index.name == "DATE" and index["SP500"].notna().any()
    try:
        web.DataReader("DGS10", "fred")
        raise AssertionError("a series of FRED")
    except OSError as e:
        assert "DGS10" in str(e)
    assert bs.login().error_code == "0"
    rs, rows = bs.query_history_k_data_plus("SPY", "date,code,open,close,volume,peTTM", start_date="2025-12-01", frequency="d", adjustflag="2"), []
    while (rs.error_code == "0") & rs.next():
        rows.append(rs.get_row_data())
    b = pd.DataFrame(rows, columns=rs.fields)
    whole = bs.query_history_k_data_plus("SPY", "date,close", start_date="2025-12-01").get_data()
    assert list(b["close"]) == list(whole["close"]) and isinstance(b["close"][0], str) and b["code"][0] == "SPY" and b["peTTM"][0] == "" and b["date"][0] >= "2025-12-01", b.head()
    asked = bs.query_trade_dates(start_date="2025-12-01").get_data()
    assert list(asked[asked["is_trading_day"] == "1"]["calendar_date"])[:5] == list(b["date"])[:5], asked.head()
    assert str(akshare.tool_trade_date_hist_sina()["trade_date"].iloc[-1]) == b["date"].iloc[-1]
    d = akshare.stock_zh_a_hist(symbol="SPY", period="daily", start_date="20251201")
    assert np.allclose(b["close"].astype(float), d.iloc[-len(b):, 2]), (b.head(), d.head())
    assert d.shape[1] == 11 and d.iloc[0, 0] >= "2025-12-01"


def add(x):
    return x + 1


def one_process():
    oneprocess.install()
    with concurrent.futures.ProcessPoolExecutor(max_workers=200) as pool:
        assert list(pool.map(add, [1, 2])) == [2, 3] and pool.submit(add, 1).result() == 2
        assert [f.result() for f in concurrent.futures.as_completed([pool.submit(add, 4)])] == [5]
    got = []
    multiprocessing.set_start_method("fork")        # Windows has none: the author's machine did
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        assert pool.map(add, [1]) == [2] and pool.apply_async(add, (1,), callback=got.append).get() == 2 and got == [2]
    p = multiprocessing.Process(target=got.append, args=(7,))
    p.start()
    p.join()
    assert got == [2, 7] and p.exitcode == 0
    oneprocess.fill_argparse({"symbol": "US500", "timeframe": "1h"}.get, "US500", "1h")
    argv, sys.argv = sys.argv, ["x"]
    try:
        p = argparse.ArgumentParser()
        p.add_argument("csv")
        p.add_argument("--symbol", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--n", type=int, default=3)
        a = p.parse_args()
        assert (a.csv, a.symbol, a.out, a.n) == ("US500_1h.csv", "US500", "out", 3), a
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="command", required=True)
        sub.add_parser("live")
        sub.add_parser("backtest").add_argument("--data", required=True)
        a = p.parse_args()
        assert (a.command, a.data) == ("backtest", "US500_1h.csv"), a
        assert (input("Enter the ticker symbol: "), input("Timeframe (1d, 4h or 1h): ")) == ("US500", "1h")
        p = argparse.ArgumentParser(exit_on_error=False)
        p.add_argument("--threshold", required=True)
        sys.stderr, err = open("nul" if sys.platform == "win32" else "/dev/null", "w"), sys.stderr
        try:
            p.parse_args()
        except (SystemExit, argparse.ArgumentError):
            pass
        else:
            raise AssertionError("a threshold was made up")
        finally:
            sys.stderr = err
    finally:
        sys.argv = argv


def own_strategies(t: Path, bars: Path):
    """[OWN-STRATEGY] an engine runs each strategy of its repository that needs no value of the author's"""
    folder = t / "modules" / "case" / "strategies"
    folder.mkdir(parents=True)
    for name, text in (("__init__.py", ""), ("base.py", BASE), ("cross.py", CROSS)):
        (folder / name).write_text(text, encoding="utf-8")
    want = ["run_backtest <- Cross", "run_backtest <- Reverse"]
    for text in (ENGINE, ENGINE.replace("strategy: BaseStrategy", "strategy")):     # by the base class, by the methods called
        res = result("run_vectorbt.py", t, bars, text, "--modules", str(t / "modules"))
        assert [d["function"] for d in res["driven"]] == want, res["driven"]
        assert [r["made_by"] for r in res["results"]] == want, res["results"]
        assert res["results"][0]["columns"][0]["trades"] > 0, res["results"]
    (folder / "rules.py").write_text(RULES, encoding="utf-8")
    for text, calls in ((WANTS_SIGNALS, ["cross_signals", "Cross.generate_signals", "Reverse.generate_signals"]),       # [REPO-SIGNALS] [OWN-DEFAULTS]
                        (BY_NAME, ["cross", "reverse"]),                                 # [EACH-CHOICE]
                        (BY_FUNCTION, ["Rules.cross_strategy"])):                         # [OWN-FUNCTIONS]
        res = result("run_vectorbt.py", t, bars, text, "--modules", str(t / "modules"))
        got = [d["function"].partition(" <- ")[2] for d in res["driven"]]
        assert sorted(got) == sorted(calls), got
        assert all(r["columns"][0]["trades"] > 0 for r in res["results"]), res["results"]


SETTINGS = """import os
import sys

def parse_config():
    if not os.path.exists("config.ini"):
        print("no settings file")
        sys.exit(1)

def helper():
    raise SystemExit(3)
"""
LISTED = """import argparse
import backtrader as bt
import conf
conf.parse_config()
{more}

class Follow(bt.Strategy):
    {inside}

    def __init__(self):
        self.fast = [bt.indicators.SMA(d.close, period=5) for d in self.datas]
        self.slow = [bt.indicators.SMA(d.close, period=20) for d in self.datas]
        self.seen = {{name: 0 for name in {words}}}

    def notify_trade(self, trade):
        self.seen[{words}[{words}.index(trade.getdataname())]] += 1

    def next(self):
        for i in range(len({words})):
            d, size = self.datas[i], self.getposition(self.datas[i]).size
            if not size and self.fast[i][0] > self.slow[i][0]:
                self.buy(data=d, size=1)
            elif size and self.fast[i][0] < self.slow[i][0]:
                self.close(data=d)


if __name__ == "__main__":
    symbols = ["not", "of", "the", "class"]
    print(len(symbols))
    conf.run(stocks={words})
"""


def left_by_exit(t: Path, bars: Path):
    """[LEFT-BY-EXIT] a settings module that ends the program; [OWN-LIST] a class that walks along the names of the author's markets"""
    folder = t / "modules" / "case" / "conf"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "__init__.py").write_text(SETTINGS, encoding="utf-8")
    more = ("--modules", str(t / "modules"), "--trades")
    for names, inside, words, count in ("", 'stocks = ["510300", "159915", "513100"]', "self.stocks", 3), ('stocks = ["510300", "159915"]', "params = ()", "stocks", 3), \
            ("", 'stocks = ["510300"]', "self.stocks", 1):
        text = LISTED.format(more=names, inside=inside, words=words)
        res = result("run_backtrader.py", t, bars, text, *more)
        run = res["results"][0]
        assert res["left_by_exit"] == ["conf.parse_config()"], res
        assert run["own_list"] == "stocks" and len(run["datas"]) == count and run["trades"] > 0, run
    line = "self.seen[self.datas[self.datas.index(trade.getdataname())]] += 1"
    plain = LISTED.format(more="", inside="params = ()", words="self.datas")
    assert line in plain
    plain = plain.replace(line, "pass")
    res = result("run_backtrader.py", t, bars, plain, *more)
    assert "own_list" not in res["results"][0] and len(res["results"][0]["datas"]) == 1, res     # the list of the main block is none of the class
    for ends in ("import sys; sys.exit(0)", "argparse.ArgumentParser().parse_args(['--nothing'])", "x = conf.helper()"):       # the program's own end stays its end
        try:
            res = result("run_backtrader.py", t, bars, LISTED.format(more=ends, inside="stocks = []", words="self.stocks"), *more)
        except AssertionError as e:
            res = e.args[0]
        assert res["status"] == "error" and "SystemExit" in str(res), res


def main():
    quiet_modules()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        bars = t / "bars"
        bars.mkdir()
        make_bars(bars)
        workers(t, bars)
        own_strategies(t, bars)
        left_by_exit(t, bars)
        price_clients(bars)
        one_process()
    print("class runs, own strategies, quiet modules, price clients, one process, asked arguments and questions, programs that a missing settings file ends, lists of markets: all checks passed")


if __name__ == "__main__":
    main()
