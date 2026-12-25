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
"""[PRICE-FILES], [OWN-FRAME] and [FILE-RUNS]: price files a script does not have, the frames it makes from them, and
backtests in functions nobody calls.

  python -I -B test_price_files.py

Each reading case is a small file of its own, because the columns an answered file gets follow the text of the file
that reads it. The bars are made up: a random walk per symbol, minutes of three days."""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims.bars import BarSource, market_name, prepare  # noqa: E402
from quantrolean_shims.driver import arguments, driven_functions  # noqa: E402
from quantrolean_shims.pricefiles import PriceFiles, canon, origin, stated, timeframe_of  # noqa: E402
from quantrolean_shims.standins import Prices  # noqa: E402

CASES = {
    "title": ("import pandas as pd\ndf = pd.read_csv('data/XAUUSD_M15.csv', index_col=0, parse_dates=True)\n"
              "x = df['Close'] - df['Open'] + df['High'] - df['Low']\n"),
    "names": ("import pandas as pd\ndf = pd.read_csv('EURUSD_1h.csv', header=None,\n"
              "                 names=['date', 'time', 'o', 'h', 'l', 'c', 'v'])\n"
              "df.index = pd.to_datetime(df['date'] + ' ' + df['time'])\n"),
    "rename": ("import pandas as pd\ndf = pd.read_csv('https://example.com/raw/GOOG.csv')\n"
               "df = df.rename(columns={'timestamp': 'datetime', 'Open': 'open', 'High': 'high', 'Low': 'low',\n"
               "                        'Close': 'close', 'Volume': 'volume'})\n"
               "df = df.set_index(pd.to_datetime(df['datetime']))\n"),
    "mt5": ("import pandas as pd\ndf = pd.read_csv('XAUUSD60.csv', sep='\\t')\n"
            "df['t'] = pd.to_datetime(df['<DATE>'] + ' ' + df['<TIME>'])\nc = df['<CLOSE>'] + df['<SPREAD>']\n"),
    "epoch": ("import pandas as pd\ndf = pd.read_csv('BTCUSDT-15m.csv', usecols=['open_time', 'open', 'high', 'low',\n"
              "                 'close', 'volume'])\ndf['open_time'] = pd.to_datetime(df['open_time'], unit='ms')\n"),
    "format": ("import pandas as pd\ndf = pd.read_csv('prices_daily.csv', skiprows=1)\n"
               "df.index = pd.to_datetime(df['date'], format='%Y%m%d')\ny = df['close'] + df['open'] + df['adj_close']\n"),
    "positions": ("import pandas as pd\ndf = pd.read_csv('EURUSD_5min.csv')\n"
                  "df.columns = ['time', 'open', 'high', 'low', 'close', 'volume']\ndf['time'] = pd.to_datetime(df['time'])\n"),
    "parquet": ("import pandas as pd\ndf = pd.read_parquet('BTC_USDT_1h.parquet')\nc = df['close'] + df['open']\n"),
    "chinese": ("import pandas as pd\ndf = pd.read_csv('600000.csv', encoding='gbk', parse_dates=['\u65e5\u671f'],\n"
                "                 index_col='\u65e5\u671f')\n"
                "x = df['\u5f00\u76d8\u4ef7'] + df['\u6700\u9ad8\u4ef7'] + df['\u6700\u4f4e\u4ef7'] + df['\u6536\u76d8\u4ef7']\n"),
}
DRIVEN = ("import os\n\ndef Cerebro():\n    pass\n\ndef build(cash):\n    return Cerebro()\n\n"
          "def test_all():\n    return build(5)\n\ndef other():\n    return os.getcwd()\n\n"
          "def run(df, symbol, magic):\n    return build(1)\n\ndef cls_run(strategy, prices, start_date):\n    return build(2)\n")


def make_bars(folder: Path):
    rng = np.random.default_rng(1)
    start = 1764547200    # Monday 2025-12-01 00:00 UTC
    for sym, price, gap in (("XAUUSD", 4200.0, 7), ("EURUSD", 1.16, 0), ("BTCUSD", 91000.0, 0), ("US500", 6800.0, 11),
                            ("NAS100", 25000.0, 13)):
        for tf, sec in (("1m", 60), ("5m", 300), ("15m", 900), ("30m", 1800), ("1h", 3600), ("4h", 14400), ("1d", 86400)):
            n = 400
            c = price * np.exp(np.cumsum(rng.normal(0, 0.0005, n)))
            o = np.r_[price, c[:-1]]
            df = pd.DataFrame({"time": start + sec * np.arange(n), "open": o, "high": np.maximum(o, c) * 1.0002,
                               "low": np.minimum(o, c) * 0.9998, "close": c, "volume": rng.integers(1, 99, n)})
            if gap:
                df = df[df.index % gap != 3]
            df.to_csv(folder / f"{sym}_{tf}.csv", index=False)
    prepare(folder)


def load(name: str, text: str, folder: Path):
    p = folder / f"case_{name}.py"
    p.write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(f"case_{name}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    for name, tf in (("xauusd m15", "15m"), ("btc 1h", "1h"), ("eurusd 5min", "5m"), ("xauusd60", "1h"), ("es daily", "1d"),
                     ("spx 240min", "4h"), ("data", None), ("aapl 2020 2024", None), ("2006 min 005", "5m"),
                     ("2005 2006 day 001", "1d")):
        assert timeframe_of(name) == tf, (name, timeframe_of(name))
    have = {"XAUUSD", "EURUSD", "GBPUSD", "BTCUSD", "ETHUSD", "US500", "NAS100"}      # [NAMED-FEED]
    for name, want in (("data/XAUUSD_5m_5Yea.csv", ("XAUUSD", "5m")), ("GBPUSD_H1.csv", ("GBPUSD", "1h")),
                       ("eurcad.csv", (None, None)), ("BTC-USD", ("BTCUSD", None)), ("btc_usdt_m5_2024.csv", ("BTCUSD", "5m")),
                       ("LTCUSDT-5m-2023-01.csv", (None, "5m")), ("SPY.csv", (None, None)), ("ethbtc_1h.csv", (None, "1h")),
                       ("eth_1hour_data_90day.csv", ("ETHUSD", "1h")), ("resampled_Niftyfutures-5m.csv", (None, "5m")),
                       ("orcl-1995-2014.txt", (None, None)), ("GOLDMAN.csv", (None, None))):
        assert stated(name, have) == want, (name, stated(name, have))
    assert stated("GBPUSD_H1.csv", have - {"GBPUSD"}) == (None, "1h")
    wide = have | {"USDJPY", "AAPL", "SOLUSD", "XAGUSD", "US30", "SPOTCRUDE"}
    for name, want in (("USDJPY_5m_5Yea.csv", ("USDJPY", "5m")), ("usd-jpy daily.csv", ("USDJPY", "1d")),
                       ("AAPL.csv", ("AAPL", None)), ("SOLUSDT-1h.csv", ("SOLUSD", "1h")), ("MSFT_1d.csv", (None, "1d")),
                       ("SOL_USDT_PERP_5m.csv", ("SOLUSD", "5m")), ("data/SOL-USD_1h.pkl", ("SOLUSD", "1h")),
                       ("DOGE_USDT_4h_20170817.pkl", (None, "4h"))):
        assert stated(name, wide) == want, (name, stated(name, wide))
    shares = wide | {"KO", "NOW", "ALL", "MA", "ES", "LOW"}     # [SHARE-TICKERS]
    for name, want in (("daily-KO.csv", "KO"), ("ko_1h.csv", None), ("NOW_1d.csv", "NOW"), ("run_now.csv", None), ("ALL_1d.csv", None),
                       ("ma_1h.csv", None), ("MA.csv", "MA"), ("futures_ES_daily.csv", "US500"), ("low.parquet", None),
                       ("CL_1h.csv", "SPOTCRUDE"), ("cl_1h.csv", None), ("SLV.csv", None), ("AAPL_SLV.csv", "AAPL")):
        assert stated(name, shares)[0] == want, (name, stated(name, shares))
    for name, want in (("EURUSD=X", "EURUSD"), ("JPY=X", "USDJPY"), ("^GSPC", "US500"), ("SPY", "US500"), ("CL=F", "SPOTCRUDE"),
                       ("SLV", "XAGUSD"), ("ES=F", "US500"), ("MSFT", None), ("CHF=X", None), ("aapl", "AAPL")):
        assert market_name(name, wide) == want, (name, market_name(name, wide))
    assert [canon(x) for x in ("<TICKVOL>", "Adj Close", "Unnamed: 0", "\u6536\u76d8\u4ef7", "rsi")] == ["volume", "close", "date", "close", ""]
    home = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        (root / "bars").mkdir()
        (root / "run").mkdir()
        make_bars(root / "bars")
        os.chdir(root / "run")
        bars = BarSource(root / "bars", "US500")
        prices = Prices(bars, "1d", 300, share_prices=True)
        files = PriceFiles(prices, ["US500", "NAS100", "EURUSD"], str(root / "run"), "")
        files.install()
        assert os.path.exists("data/XAUUSD_M15.csv") and Path("XAUUSD_M15.csv").is_file() and os.path.isfile("spy.csv")
        for no in ("results.csv", "trades_BTC.txt.bak", "report.csv", "XAUUSD_M15.json", "optimization_results.csv", "."):
            assert not files.is_price_file(no), no
        got = {k: load(k, t, root) for k, t in CASES.items()}

        def raw(sym, tf):
            d = bars.frame(sym, tf).tail(300)
            return d["close"].to_numpy(), pd.DatetimeIndex(d["date"]).tz_localize(None)

        def same(a, b, eps=1e-9):
            assert len(a) == len(b) and np.allclose(np.asarray(a, float), b, rtol=eps), (len(a), len(b), a[:3], b[:3])

        c, t = raw("XAUUSD", "15m")
        same(got["title"].df["Close"], c)
        assert got["title"].df.index.equals(t)
        c, t = raw("EURUSD", "1h")
        same(got["names"].df["c"], c)
        assert (got["names"].df.index == t).all()
        c, t = raw("NAS100", "1d")
        same(got["rename"].df["close"], c / 100.0)            # a share: the index of its words, scaled into 50 - 500
        assert (got["rename"].df.index == t).all()
        c, t = raw("XAUUSD", "1h")
        have = got["mt5"].df                                  # EURUSD_1h was the first file of 1h: its time stamps
        assert (have["t"] == raw("EURUSD", "1h")[1]).all() and (have["<SPREAD>"] == 20).all()
        assert np.isclose(have["<CLOSE>"].iloc[-1], c[-1])
        c, t = raw("BTCUSD", "15m")
        assert (got["epoch"].df["open_time"] == raw("XAUUSD", "15m")[1]).all() and got["epoch"].df["close"].iloc[-1] > 50000
        d = got["format"].df                                  # a name without a symbol: the run's first one
        assert d["adj_close"].equals(d["close"]) and (d.index == raw("NAS100", "1d")[1]).all()
        assert np.isclose(d["close"].iloc[-1], raw("US500", "1d")[0][-1] / 100.0)
        same(got["positions"].df["close"], raw("EURUSD", "5m")[0])
        assert isinstance(got["parquet"].df.index, pd.DatetimeIndex) and got["parquet"].df["close"].iloc[0] > 50000
        assert got["chinese"].x.notna().all() and isinstance(got["chinese"].df.index, pd.DatetimeIndex)
        try:
            pd.read_csv("results.csv")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("a results file was answered")

        made = got["title"].df["Close"].shift(1).dropna().rolling(1).mean().iloc[20:]
        assert origin(prices.handed, made)["symbol"] == "XAUUSD"
        names = ("AES_4h", "AES_d", "AES_w", "AES_2019_daily", "2006-day-001", "2006-week-001", "train", "test", "close_data",
                 "600000", "600001")
        same = {n: files.bars("in/" + n + ".csv")[:2] for n in names}      # [ONE-INSTRUMENT]
        assert len({same[n][0] for n in names[:4]}) == 1 and same["AES_d"][1] == "1d" and same["AES_w"][1] == "1w", same
        assert same["2006-day-001"][0] == same["2006-week-001"][0] and same["2006-week-001"][1] == "1w", same
        assert same["train"][0] == same["test"][0] == same["close_data"][0] and same["600000"][0] != same["600001"][0], same
        four = got["title"].df["Close"].resample("1h").last().dropna()
        assert origin(prices.handed, four)["symbol"] == "XAUUSD"
        assert origin(prices.handed, np.random.default_rng(3).normal(100, 5, 200)) is None

        mod = load("driven", DRIVEN, root)
        order = [n for n, _ in driven_functions(mod, mod.__file__, {"Cerebro"})]
        assert order == ["test_all", "run", "cls_run", "build"], order
        frame = prices.frame("US500").tz_localize(None)
        kw, missing = arguments(mod.run, frame, "US500", "1d", [int])
        assert missing == ["magic"] and kw["symbol"] == "US500" and kw["df"]["close"].equals(frame["Close"])
        kw, missing = arguments(mod.cls_run, frame, "US500", "1d", [int])
        assert not missing and kw["strategy"] is int and "Close" in kw["prices"].columns
        kw, missing = arguments(mod.cls_run, frame, "US500", "1d")
        assert missing == ["strategy"] and isinstance(kw["prices"], pd.Series)
        os.chdir(home)
    print("price files, own frames, driven functions: all checks passed")


if __name__ == "__main__":
    main()
