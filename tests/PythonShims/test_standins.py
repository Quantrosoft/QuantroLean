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
"""[ASKED-FRAME], [ASKED-RANGE], the ccxt stand-in, the captured stdout and the names newer packages dropped.

  python -I -B test_standins.py

The bars are made up: a random walk per symbol and time frame, 400 bars each."""
import asyncio
import codecs
import importlib
import importlib.metadata
import io
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"))
from quantrolean_shims import compat  # noqa: E402
from quantrolean_shims.bars import BarSource, prepare  # noqa: E402
from quantrolean_shims.runner_common import Captured  # noqa: E402
from quantrolean_shims.standins import Prices, asked_since, ccxt_module, corpus_tf, yfinance_module  # noqa: E402

START = 1764547200    # Monday 2025-12-01 00:00 UTC


def make_bars(folder: Path):
    rng = np.random.default_rng(1)
    for sym, price in (("US500", 6800.0), ("BTCUSD", 91000.0), ("ETHUSD", 3000.0)):
        for tf, sec in (("1m", 60), ("5m", 300), ("15m", 900), ("30m", 1800), ("1h", 3600), ("4h", 14400), ("1d", 86400)):
            c = price * np.exp(np.cumsum(rng.normal(0, 0.0005, 400)))
            o = np.r_[price, c[:-1]]
            pd.DataFrame({"time": START + sec * np.arange(400), "open": o, "high": np.maximum(o, c) * 1.0002,
                          "low": np.minimum(o, c) * 0.9998, "close": c, "volume": rng.integers(1, 99, 400)}
                         ).to_csv(folder / f"{sym}_{tf}.csv", index=False)
    prepare(folder)


def step(index) -> pd.Timedelta:
    return index[-1] - index[-2]


def main():
    for name, tf in (("60m", "1h"), ("1wk", "1w"), ("1mo", "1M"), ("4h", "4h"), ("1 hour", "1h"), ("1D", "1d"), ("1M", "1M"),
                     ("90m", "90m"), ("1440m", "1d"), ("2h", "2h"), ("1m", "1m"), ("3mo", "1M"), (None, "X"), ("fast", "X"), ("", "X"),
                     ("0m", "X"), ("30s", "X")):
        assert corpus_tf(name, "X") == tf, (name, corpus_tf(name, "X"))
    last = pd.Timestamp("2026-06-30 12:00", tz="UTC")
    for start, period, want in (("2025-01-01", None, "2025-01-01"), (None, "60d", "2026-05-01 12:00"), (None, "2y", "2024-06-30 12:00"),
                                (None, "6mo", "2025-12-30 12:00"), (None, "ytd", "2026-01-01"), (None, "max", "1970-01-01"),
                                ("6 months ago UTC", None, "2025-12-30 12:00"), ("1 day ago", None, "2026-06-29 12:00"),
                                (1764547200000, None, "2025-12-01"), (0, None, "1970-01-01"), (None, None, None), ("soon", None, None),
                                (pd.Timestamp("2025-01-01", tz="Europe/Berlin"), None, "2024-12-31 23:00")):
        got = asked_since(start, period, last)
        assert got == (None if want is None else pd.Timestamp(want, tz="UTC")), (start, period, got)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        make_bars(root)
        prices = Prices(BarSource(root, "US500"), "1d", 100)
        yf = yfinance_module(prices)
        a = yf.download("SPY", period="1d", interval="15m")                   # 96 bars asked for: --max-bars all the same
        assert len(a) == 100 and step(a.index) == pd.Timedelta("15min") and prices.handed[-1]["tf"] == "15m"
        a = yf.download("SPY", period="max", interval="15m")                  # more than --max-bars: as far as the bars reach
        assert len(a) == 400 and a.index[0] == pd.Timestamp(START, unit="s")
        a = yf.download("SPY", start="2025-12-03", end="2025-12-04", interval="15m")
        assert len(a) == 400 - 2 * 96
        assert step(yf.download("SPY").index) == pd.Timedelta("1D")
        assert step(yf.Ticker("SPY").history("2y", "1h").index) == pd.Timedelta("1h")
        assert step(yf.Ticker("SPY").history(period="1y", interval="90m").index) == pd.Timedelta("90min")

        ccxt = sys.modules["ccxt"] = ccxt_module(prices)
        from ccxt.base.errors import ExchangeError, NetworkError
        import ccxt.async_support as ccxt_async
        import ccxt.pro  # noqa: F401
        assert ccxt.NetworkError is NetworkError and issubclass(ccxt.RequestTimeout, NetworkError)
        assert issubclass(ccxt.BadSymbol, ExchangeError) and not issubclass(NetworkError, ExchangeError)
        ex = ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "future"}})
        assert ccxt.binance is type(ex) and ex.id == "binance" and ex.options["defaultType"] == "future"
        assert [s for s in ex.load_markets() if s.endswith("/USDT")] == ["BTC/USDT", "ETH/USDT"] == ex.symbols
        since, rows = START * 1000, []
        while True:                                                            # the usual loop over pages
            page = ex.fetch_ohlcv("BTC/USDT", "5m", since=since, limit=150)
            rows += page
            if len(page) < 150:
                break
            since = page[-1][0] + 1
        assert len(rows) == 400 and rows[0][0] == START * 1000 and all(b[0] - x[0] == 300000 for x, b in zip(rows, rows[1:]))
        assert len(ex.fetch_ohlcv("BTC/USDT", "1h", limit=50)) == 100          # never fewer than the run's bars
        assert ex.parse8601("2025-12-01T00:00:00Z") == START * 1000 and ex.iso8601(START * 1000) == "2025-12-01T00:00:00.000Z"
        assert ex.milliseconds() == (START + 399 * 86400) * 1000 and ex.parse_timeframe("4h") == 14400

        async def awaited():
            e = ccxt_async.kraken()
            await e.load_markets()
            r = await e.fetch_ohlcv("ETH/USDT", "1h", since=START * 1000)
            await e.close()
            return r
        assert len(asyncio.run(awaited())) == 400

        real, sys.stdout = sys.stdout, Captured(root / "stdout.txt", 40)
        try:
            mine = sys.stdout
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            print("one", sys.stdout.encoding.lower())
            sys.stdout = codecs.getwriter("utf-8")(sys.stdout.buffer)
            print("two \u20ac")
            sys.stdout = io.TextIOWrapper(mine.buffer, encoding="utf-8")
            print("three")
            sys.stdout.flush()
            sys.stdout = mine
            sys.stdout.buffer.write(b"four\n")
            print("x" * 100)
        finally:
            sys.stdout.flush()
            sys.stdout = real
        text = (root / "stdout.txt").read_text(encoding="utf-8")
        assert text.startswith("one utf-8\ntwo \u20ac\nthree\nfour\nxxx") and len(text) == 40 and mine.dropped == len(text.split('four')[0]) + 5 + 101 - 40, (text, mine.dropped)

    added = compat.install("from sklearn.utils.fixes import loguniform")
    assert time.clock() <= time.clock() and "time.clock" in added
    from pandas.core.common import PerformanceWarning, SettingWithCopyWarning
    assert issubclass(PerformanceWarning, Warning) and issubclass(SettingWithCopyWarning, Warning)
    if importlib.util.find_spec("sklearn"):
        from sklearn.utils.fixes import loguniform
        assert loguniform(0.1, 1.0).rvs(random_state=1) > 0.09
    assert abs(np.irr([-100, 39, 59, 55, 20]) - 0.28095) < 1e-5 and abs(np.npv(0.281, [-100, 39, 59, 55, 20]) + 0.0085) < 1e-4      # numpy's own examples
    assert list(pd.DataFrame({"a": [1, 2]}, index=["x", "y"])._stat_axis) == ["x", "y"]
    assert compat.install() == []                                              # nothing twice
    compat.old_styles("plt.style.use('seaborn-whitegrid')")                    # [STYLES]
    from matplotlib import style
    assert {"seaborn", "seaborn-whitegrid"} <= set(style.library)
    # [ONLY-WATCHING]
    from memory_profiler import profile
    from typeguard import typechecked
    assert [typechecked(f)(2) for f in [lambda x: x + 1]] == [3] and profile(precision=4)(len)([1]) == 1
    assert importlib.metadata.version("numpy") == np.__version__ and importlib.metadata.version("quantrolean-shims") == "1.0.0"
    try:
        importlib.metadata.version("no-such-package")
        raise AssertionError("a package that cannot be imported has a version")
    except importlib.metadata.PackageNotFoundError:
        pass
    print("test_standins: ok")


if __name__ == "__main__":
    main()
