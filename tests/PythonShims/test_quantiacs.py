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
"""Checks of the Quantiacs layer (quantrolean_shims/run_quantiacs.py) on daily bars made up here: python tests/PythonShims/test_quantiacs.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

WORKER = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python" / "quantrolean_shims" / "run_quantiacs.py"
SETTINGS = """
def mySettings():
    settings = {}
    settings['markets'] = %s
    settings['lookback'] = %d
    settings['budget'] = 10**6
    settings['slippage'] = 0.05
    return settings
"""
RUN = """
if __name__ == '__main__':
    import quantiacsToolbox
    results = quantiacsToolbox.runts(__file__)
    print(sorted(results['stats']), len(results['fundEquity']))
"""


def bars(folder: Path):
    """90 weekdays from 02.01.2023; SPY rises by 1 a day, opens at the close before; EURUSD alternates; USDJPY rises"""
    d = np.arange(np.datetime64("2023-01-02"), np.datetime64("2023-06-30"))
    d = d[np.is_busday(d)][:90]
    t = d.astype("datetime64[s]").astype(np.int64)
    n = np.arange(len(d), dtype=float)
    for sym, c in (("SPY", 100 + n), ("US500", 1000 + 10 * n), ("EURUSD", 1.1 + 0.01 * (n % 2)), ("USDJPY", 100 + n), ("DBA", 20 + 0 * n), ("IEF", 90 - 0.1 * n), ("AAPL", 50 + n)):
        o = np.concatenate([c[:1], c[:-1]])
        np.savez(folder / f"{sym}_1d.npz", time=t, o=o, h=np.maximum(o, c), l=np.minimum(o, c), c=c, v=n + 1)
    with np.load(folder / "AAPL_1d.npz") as z:
        np.savez(folder / "MSFT_1d.npz", **{k: z[k][30:] for k in z.files})
    return t


def run(work: Path, name: str, text: str, *more) -> dict:
    (work / f"{name}.py").write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(WORKER), "--file", str(work / f"{name}.py"), "--run-dir", str(work / name), "--bars", str(work / "bars"), "--start", "2023-01-01",
                        "--end", "2023-07-01", "--trades", *more], capture_output=True, text=True, timeout=120)
    assert (work / name / "result.json").exists(), p.stderr[-2000:]
    return json.loads((work / name / "result.json").read_text(encoding="utf-8"))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "bars").mkdir()
        t = bars(work / "bars")
        # always long the index: bought at the open after the first call, held to the end
        q = run(work, "long", "import numpy as np\ndef myTradingSystem(DATE, OPEN, HIGH, LOW, CLOSE, VOL, exposure, equity, settings):\n    assert CLOSE.shape == (10, 2) and DATE[-1] > DATE[0]\n"
                "    return np.array([0., 5.]), settings\n" + SETTINGS % ("['CASH', 'F_ES']", 10) + RUN)
        r = q["results"][0]
        assert q["status"] == "ok" and r["markets"] == ["US500"] and r["trades"] == 0 and r["open_at_end"] == 1, q
        units = 100000 / 1090          # decided on the close of day 10 (1090), all of the capital
        assert abs(r["net"] - units * (1890 - 1090)) < 0.01 and r["equity_dd"] == 0 and r["calls"] == 80, r
        assert "sharpe" in (work / "long" / "stdout.txt").read_text() and "80" not in str(r["trades"])
        # in on even closes, out on odd ones; never calls runts itself; an unknown market is left out; the settings keep a counter
        q = run(work, "flip", "import numpy\ndef myTradingSystem(DATE, CLOSE, settings):\n    settings['k'] = settings.get('k', 0) + 1\n    p = numpy.zeros(CLOSE.shape[1])\n"
                "    p[1] = 1 if settings['k'] % 2 else 0\n    return p, settings\n" + SETTINGS % ("['CASH', 'F_EC', 'F_C']", 5))
        r = q["results"][0]
        assert r["left_out"] == ["F_C"] and r["trades"] == 42 and r["settings"]["k"] == 85, r
        x = r["trade_list"][0]         # decided on day 5 (close 1.10), filled at the open of day 6 (= the close of day 5), sold at the open of day 7 (= the close of day 6, 1.11)
        assert x[6:8] == ["EURUSD", "long"] and abs(x[3] - 1.10) < 1e-9 and abs(x[4] - 1.11) < 1e-9 and abs(x[5] - 0.01 * 100000 / 1.10) < 1e-3, x
        assert x[0] == int(t[5]) - 86400 + 22 * 3600 and x[1] == int(t[6]) - 86400 + 22 * 3600, (x, t[5])      # 17:00 New York the evening before
        # long the yen future = short USDJPY
        q = run(work, "yen", "import numpy\ndef myTradingSystem(CLOSE, settings):\n    settings['k'] = settings.get('k', 0) + 1\n    return numpy.array([1. if settings['k'] == 1 else 0.]), settings\n"
                + SETTINGS % ("['F_JY']", 5) + RUN)
        x, = q["results"][0]["trade_list"]
        assert x[6:8] == ["USDJPY", "short"] and abs(x[3] - 104) < 1e-4 and abs(x[4] - 105) < 1e-4 and abs(x[2] - 100000) < 1 and abs(x[5] + 100000 * (1 - 104 / 105)) < 1e-2, x
        # a system that counts on its columns gets a relative for the market without bars; a share opens at 09:30
        q = run(work, "columns", "import numpy\ndef myTradingSystem(CLOSE, settings):\n    settings['k'] = settings.get('k', 0) + 1\n    p = numpy.zeros(3)\n    p[2] = settings['k'] % 2\n    p[1] = 0 * CLOSE[-1, 2]\n"
                "    return p, settings\n" + SETTINGS % ("['F_ES', 'F_C', 'AAPL']", 5))
        r = q["results"][0]
        assert r["stood_in"] == {"F_C": "DBA"} and r["trade_list"][0][6] == "AAPL" and r["trade_list"][0][0] == int(t[5]) + 14 * 3600 + 1800, r
        # an economic series is not there; a file without a system; an error of its own
        assert run(work, "macro", "def myTradingSystem(CLOSE, USA_CPI, settings):\n    return [1], settings\n" + SETTINGS % ("['F_ES']", 5))["status"] == "refused"
        assert run(work, "none", "x = 1\n")["status"] == "no_strategy"
        q = run(work, "bad", "def myTradingSystem(CLOSE, settings):\n    return [1 / 0], settings\n" + SETTINGS % ("['F_ES']", 5))
        assert q["status"] == "error" and q["error"]["type"] == "ZeroDivisionError" and "1 / 0" in q["error"]["strategy_line"], q
        # runts() above the two functions, a Python 2 dictionary, pandas.ols, a market whose candles begin later
        q = run(work, "older", RUN.strip() + "\n" + SETTINGS % ("['F_ES', 'F_EC', 'MSFT']", 20) + """
import numpy
import pandas as pd
def myTradingSystem(CLOSE, settings):
    assert not settings.has_key('nothing') and numpy.isfinite(CLOSE).all()
    x, y = pd.Series(CLOSE[:, 0]), pd.Series(3 * CLOSE[:, 0] + 7)
    m, w = pd.ols(y=y, x=x), pd.ols(y=y, x=x, window=5)
    assert abs(m.beta['x'] - 3) < 1e-6 and abs(m.beta['intercept'] - 7) < 1e-3 and len(w.beta) == 16 and abs(w.beta['x'].iloc[-1] - 3) < 1e-6
    return [1, 0, 0], settings
""")
        r = q["results"][0]
        assert q["status"] == "ok" and r["begin"] == str(np.datetime64(int(t[49]), "s"))[:10] and r["net"] > 0, q
        # a system that never comes back from a call
        q = run(work, "endless", "def myTradingSystem(CLOSE, settings):\n    while True:\n        pass\n" + SETTINGS % ("['F_ES']", 5), "--time-limit", "3")
        assert q["status"] == "ok" and q["results"][0]["cut"], q
        # a class with the two methods
        q = run(work, "cls", "import quantiacsToolbox\nclass S:\n    def mySettings(self):\n        return {'markets': ['F_ES'], 'lookback': 3}\n    def myTradingSystem(self, CLOSE, settings):\n"
                "        return [-1], settings\nquantiacsToolbox.runts(S())\n")
        assert q["results"][0]["net"] < 0 and q["results"][0]["equity_dd"] > 0, q
    print("all good")


if __name__ == "__main__":
    main()
