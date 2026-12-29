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
"""The jesse worker on strategies written for older jesse editions, on made-up bars.

  python -I -B test_older_jesse.py

[OLDER-JESSE] self.capital, self.leverage = n, on_close_position(self, order), prepare(self), a fee in the place of the precision, metrics before the first
trade, get_all_trading_routes; [ENOUGH-MARGIN] an order of three times the balance; [COMPILED-WHERE] a neighbour module whose numba function
calls np.where; the anchor timeframe as a data route; eight indicators against the answers of jesse 3.7.7 (measured)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SHIMS = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))

BOT = """
import jesse.indicators as ta
from jesse import utils
from jesse.services.selectors import get_all_trading_routes
from jesse.strategies import Strategy
import helper

class Swing(Strategy):
    def __init__(self):
        super().__init__()
        self.leverage = 7
        self.closed = 0
        assert self.capital == 10000
    def prepare(self): self.vars['length'] = 20
    def before(self):
        assert self.metrics['no_such_number'] != self.metrics['no_such_number'] and len(get_all_trading_routes()) == 1
        assert len(self.get_candles(self.exchange, self.symbol, utils.anchor_timeframe(self.timeframe))) > 0
    def level(self):
        return helper.above(self.candles[:, 2], ta.sma(self.candles, self.vars['length']))
    def should_long(self): return self.level() > 0
    def should_short(self): return self.level() < 0
    def should_cancel_entry(self): return True
    def go_long(self):
        qty = utils.risk_to_qty(self.capital, 2, self.price, self.price * 0.99, self.fee_rate)
        assert qty > 0
        self.buy = qty * 3, self.price
    def go_short(self): self.sell = utils.size_to_qty(self.capital, self.price) * 3, self.price
    def update_position(self):
        if (self.level() > 0) != self.is_long: self.liquidate()
    def on_close_position(self, order): self.closed += 1
"""
HELPER = """
import numba
import numpy as np

@numba.njit
def signs(closes, level):
    return np.where(closes > level, 1, -1)

def above(closes, level):
    return signs(closes[-5:], level)[-1]
"""
SAID = {     # jesse 3.7.7 on the candles of candles(): the last value of each field
    ("stoch", ()): [3.34238867111, 3.137348268819],
    ("stochf", ()): [6.21116277175, 5.305798037718],
    ("wt", ()): [-58.28675281734, -51.25187803941, 0.0, 1.0, 0.0, 0.0, -7.03487477793],
    ("ift_rsi", ()): [0.9728460554678],
    ("vwap", ()): [116.1100447809],
    ("vwap", (("anchor", "W"),)): [115.9072840891],
    ("vwap", (("anchor", "4h"),)): [112.6770704769],
    ("vwmacd", ()): [-0.7337004533565, 0.8729724975309, -1.606672950887],
    ("linearreg_angle", ()): [-34.55404913739],
    ("bollinger_bands_width", ()): [0.08894532386467],
}


def candles() -> np.ndarray:
    n = 900
    i = np.arange(n)
    close = 100 + 8 * np.sin(i / 17) + 3 * np.sin(i / 5) + i * 0.01
    opened = np.r_[100, close[:-1]]
    high, low = np.maximum(opened, close) + 0.3 + 0.2 * np.sin(i / 3), np.minimum(opened, close) - 0.3 - 0.2 * np.cos(i / 4)
    return np.column_stack([1700006400000 + i * 3600000, opened, close, high, low, 50 + 20 * np.sin(i / 7)])


def check_indicators() -> None:
    import jesse.indicators as ta
    k = candles()
    for (name, wanted), fields in SAID.items():
        got = getattr(ta, name)(k, **dict(wanted))
        got = list(got) if isinstance(got, tuple) else [got]
        assert len(got) == len(fields) and np.allclose(np.asarray(got, dtype=float), fields, rtol=1e-9), (name, wanted, got, fields)


def main() -> None:
    check_indicators()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "bars").mkdir()
        (root / "modules" / "bot").mkdir(parents=True)
        n = 90 * 1440
        i = np.arange(n)
        close = 20000 + 900 * np.sin(i / 4000) + 150 * np.sin(i / 700)
        opened = np.r_[20000, close[:-1]]
        np.savez(root / "bars" / "BTCUSD_1m.npz", time=1700006400 + i * 60, o=opened, h=np.maximum(opened, close) + 1, l=np.minimum(opened, close) - 1, c=close,
                 v=np.full(n, 5.0))
        (root / "bot.py").write_text(BOT, encoding="ascii")
        (root / "modules" / "bot" / "helper.py").write_text(HELPER, encoding="ascii")
        done = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_jesse.py"), "--file", str(root / "bot.py"), "--run-dir",
                               str(root / "run"), "--bars", str(root / "bars"), "--timeframe", "1h", "--trades", "--modules", str(root / "modules")],
                              capture_output=True, text=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr[-2000:]
        out = json.loads((root / "run" / "result.json").read_text(encoding="utf-8"))
        r = out["results"][0]
        assert r["status"] == "ok", r["error"]
        assert r["leverage"] == 10 and r["trades"] > 5 and r["data_tfs"] and len(r["trade_list"]) == r["trades"], r
    print("older jesse: all checks passed")


if __name__ == "__main__":
    main()
