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
"""[ENV-KEYS] [FORGOTTEN-IMPORTS] [NO-WINDOWS] [SETTINGS-FILES]: what surrounded a program on its author's machine (quantrolean_shims/surroundings.py), and a
backtrader class that wants more than three feeds.

    python -I -B tests/PythonShims/test_surroundings.py"""
import ast
import hashlib
import json
import os
import sys
import tempfile
import typing
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src" / "Shims" / "Python"))
from quantrolean_shims import surroundings  # noqa: E402
from test_charts import result  # noqa: E402
from test_price_files import make_bars  # noqa: E402

BT = """
import os
import matplotlib
matplotlib.use("Qt5Agg")
KEY, USER = os.environ["ALPACA_KEY"], int(os.environ["ACCOUNT_ID"])
assert os.environ.get("ALPACA_KEY") is None and os.getenv("ALPACA_SECRET") is None and "ALPACA_KEY" not in os.environ
try:
    os.environ["DATA_FOLDER"]
    raise AssertionError("a folder of the author's was made up")
except KeyError:
    pass


class Cross(bt.Strategy):
    def __init__(self):
        self.daily = self.datas[4]
        self.up = bt.ind.CrossOver(self.data.close, bt.ind.SMA(self.data.close, period=20))

    def next(self):
        assert not self.data._last()
        if self.up[0] > 0 and not self.position:
            self.buy(size=np.sign(len(self)))
        elif self.up[0] < 0 and self.position:
            self.close()
"""
BTPY = """
class Cross(Strategy):
    def init(self):
        self.mean = self.I(SMA, self.data.Close, 20)

    def next(self):
        if crossover(self.data.Close, self.mean):
            self.position.close()
            self.buy()
        elif crossover(self.mean, self.data.Close):
            self.position.close()
            self.sell()


data = pd.read_csv("XAUUSD_1h.csv", index_col=0, parse_dates=True)
print(Backtest(data, Cross, cash=100000).run())
"""
VBT = """
import conf, json
from pathlib import Path
conf.settings()
assert json.load(open("config/app.json"))["fast"] == json.loads((Path(__file__).resolve().parent.parent / "config" / "app.json").read_text())["fast"] == 5
assert conf.beside() == 5
close = vbt.YFData.download("SPY", interval="1h").get("Close")
fast, slow = vbt.MA.run(close, 5), vbt.MA.run(close, 20)
print(vbt.Portfolio.from_signals(close, fast.ma_crossed_above(slow), fast.ma_crossed_below(slow)).total_return())
"""


def names():
    unbound = lambda text: surroundings.unbound(ast.parse(text))  # noqa: E731
    assert unbound("x = np.mean(y)\nprint(x)") == {"np", "y"}
    assert unbound("import numpy as np\nfrom a.b import c as y\ndef f(z, *w, **k):\n    global q\n    return np, y, z, w, k, q\nclass A: pass\nA, f") == set()
    assert unbound("from tools import *\nbt.Cerebro()") == {"bt"}             # given beforehand: what the star brings replaces it
    assert unbound("try: pass\nexcept E as e: e\nfor i in range(3): i\nwith a as b: b\n[j for j in ()]") == {"E", "a"}
    assert surroundings.forgotten("time.time(); datetime.now(); ta.sma()", "backtrader") == {}
    assert surroundings.forgotten("def broken(", "backtrader") == {}
    left = surroundings.unnamed("import ccxt\ndef make(api_key):\n    return api_key\nx = make(api_key), my_token, os.name, datetime.now(), time\nsecret = 1\nprint(secret, symbol)\n")
    assert sorted(left) == ["api_key", "datetime", "my_token", "os"] and left["api_key"] == left["my_token"] == "demo" and left["os"] is os, left       # [KEYS-TAKEN-OUT]
    assert left["datetime"].now and surroundings.unnamed("datetime.datetime.now(); time.sleep(1)")["datetime"].timedelta
    assert surroundings.lay_unnamed("def f(x: Any) -> Dict: return len(my_secret)") == ["Any", "Dict", "my_secret"] and Any is typing.Any and surroundings.lay_unnamed("print(Any)") == []  # noqa: F821
    assert surroundings.unnamed("def f():\n    global token\n    token = 1\nf()\nprint(token)") == {}


def main():
    names()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        bars = t / "bars"
        bars.mkdir()
        make_bars(bars)
        res = result("run_backtrader.py", t, bars, BT)
        assert res["environment_keys"] == ["ALPACA_KEY", "ACCOUNT_ID"] and res["forgotten_imports"] == ["bt", "np"], res
        assert len(res["results"][0]["datas"]) == 6 and res["results"][0]["trades"] > 0, res["results"]
        res = result("run_backtestingpy.py", t, bars, BTPY)
        assert res["forgotten_imports"] == ["Backtest", "SMA", "Strategy", "crossover", "pd"] and res["results"][0]["trades"] > 0, res
        assert "environment_keys" not in res
        folder = t / "modules" / "case"
        folder.mkdir(parents=True)
        (folder / "conf.py").write_text("import json, os\ndef settings():\n    raise SystemExit('no settings file')\ndef beside():\n"
                                        "    return json.load(open(os.path.join(os.path.dirname(__file__), '_ql_up1', 'config', 'app.json')))['fast']\n",
                                        encoding="utf-8")
        body, data = b'{"fast": 5}', t / "data"
        blob = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()
        (data / "bots").mkdir(parents=True)
        (data / "blobs" / blob[:2]).mkdir(parents=True)
        (data / "blobs" / blob[:2] / blob).write_bytes(body)
        (t / "case.py").write_text(VBT, encoding="utf-8")
        (data / "bots" / (hashlib.sha256((t / "case.py").read_bytes()).hexdigest() + ".json")).write_text(
            json.dumps({"path": "bots/main.py", "files": {"config/app.json": blob}}), encoding="utf-8")
        res = result("run_vectorbt.py", t, bars, VBT, "--modules", os.pathsep.join([str(t / "none"), str(t / "modules")]), "--data", str(data))
        assert res["settings"] == ["config/app.json"] and not (t / "config").exists() and not (folder / "_ql_up1").exists(), res
        assert res["forgotten_imports"] == ["vbt"] and res["left_by_exit"] == ["conf.settings()"], res
        assert res["results"][0]["columns"][0]["trades"] > 0, res
    assert "ALPACA_KEY" not in os.environ
    print("keys of accounts, forgotten imports, windows, settings files, more feeds: all checks passed")


if __name__ == "__main__":
    main()
