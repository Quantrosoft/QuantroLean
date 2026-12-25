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
"""Lumibot strategies on run_lumibot.py: trades, brackets and trailing stops as calculations of their own say.

  python -X utf8 tests/PythonShims/test_lumibot.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
DAILY = '''
from datetime import datetime
from lumibot.backtesting import YahooDataBacktesting
from lumibot.brokers import Alpaca
from lumibot.strategies.strategy import Strategy
from lumibot.traders import Trader
class Cross(Strategy):
    parameters = {"fast": 5, "slow": 20}
    def initialize(self, symbol="AAPL"):
        self.symbol, self.sleeptime = symbol, "1D"
    def on_trading_iteration(self):
        bars = self.get_historical_prices(self.symbol, 21, "day")
        if bars is None or len(bars.df) < 21:
            return
        c = bars.df["close"]
        assert bars.df.index[-1].date() < self.get_datetime().date()
        fast, slow = c.rolling(self.parameters["fast"]).mean(), c.rolling(self.parameters["slow"]).mean()
        position = self.get_position(self.symbol)
        if fast.iloc[-1] > slow.iloc[-1] and position is None:
            quantity = self.get_cash() * 0.5 // self.get_last_price(self.symbol)
            self.submit_order(self.create_order(self.symbol, quantity, "buy"))
            assert self.get_position(self.symbol) is None
        elif fast.iloc[-1] < slow.iloc[-1] and position is not None:
            self.sell_all()
if __name__ == "__main__":
    Cross.backtest(YahooDataBacktesting, datetime(2020, 1, 1), datetime(2021, 1, 1), benchmark_asset="SPY", budget=50000)
'''
MINUTES = '''
from lumibot.strategies import Strategy
from lumibot.traders import Trader
from lumibot.brokers import Alpaca
from lumibot.entities import Asset, Order
class Brackets(Strategy):
    """at 10:00 a purchase with a target 0.4 % above and a stop 0.3 % below, at 13:00 a sale with a trailing stop of 0.2 %; flat before the close"""
    def initialize(self):
        self.sleeptime = "30M"
        self.asset = Asset("AAPL", asset_type=Asset.AssetType.STOCK)
        self.done = []
    def on_trading_iteration(self):
        now, price = self.get_datetime(), self.get_last_price(self.asset)
        if (now.hour, now.minute) == (10, 0):
            self.submit_order(self.create_order(self.asset, 100, "buy", take_profit_price=price * 1.004, stop_loss_price=price * 0.997, type="bracket"))
        elif (now.hour, now.minute) == (13, 0):
            if self.get_position(self.asset) is not None:
                self.sell_all()
            order = self.create_order(self.asset, 40, "sell")
            order.add_child_order(self.create_order(self.asset, 40, "buy", trail_percent=0.002))
            self.submit_order(order)
    def before_market_closes(self):
        self.sell_all()
    def on_filled_order(self, position, order, price, quantity, multiplier):
        self.done.append((order.side, price))
trader = Trader()
trader.add_strategy(Brackets(broker=Alpaca({"API_KEY": "x", "PAPER": True})))
trader.run_all()
'''


def check(name, have, want):
    if have != want and isinstance(want, list):
        i = next((i for i, (x, y) in enumerate(zip(have, want)) if x != y), min(len(have), len(want)))
        raise SystemExit(f"FAIL {name}: number {i} of {len(have)} is {have[i:i + 2]}, expected {want[i:i + 2]} of {len(want)}")
    if have != want:
        raise SystemExit(f"FAIL {name}: {have}, expected {want}")


def market(folder):
    """AAPL in winter 2025/26: thirty-minute and daily bars of the American session, 14:30 to 21:00 UTC"""
    r = np.random.default_rng(11)
    days = [d for d in range(20393, 20393 + 118) if (d + 3) % 7 < 5]        # from Saturday, 2025-11-01; before that date's change the clock differs
    days = [d for d in days if d >= 20395]
    t = np.array([d * 86400 + 52200 + 1800 * i for d in days for i in range(13)])
    c = np.round(150 * np.exp(np.cumsum(r.normal(0, 0.003, len(t)))), 2)
    o = np.round(np.r_[150.0, c[:-1]], 2)
    h, l = np.round(np.maximum(o, c) * (1 + r.random(len(t)) * 0.001), 2), np.round(np.minimum(o, c) * (1 - r.random(len(t)) * 0.001), 2)
    np.savez(os.path.join(folder, "AAPL_30m.npz"), time=t, o=o, h=h, l=l, c=c, v=np.full(len(t), 1e5))
    a, b = np.arange(0, len(t), 13), np.arange(12, len(t), 13)
    np.savez(os.path.join(folder, "AAPL_1d.npz"), time=np.array(days) * 86400, o=o[a], h=h.reshape(-1, 13).max(1), l=l.reshape(-1, 13).min(1), c=c[b], v=np.full(len(days), 1e6))
    return t, o, h, l, c


def run(folder, name, text):
    page = Path(folder) / f"{name}.py"
    page.write_text(text, encoding="utf-8", newline="")
    Path(folder, "charts.csv").write_text(f"stem;symbol;timeframe\n{name};AAPL;\n", encoding="utf-8")
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "quantrolean_shims" / "run_lumibot.py"), "--file", str(page), "--run-dir", f"{folder}/{name}", "--bars", folder,
                        "--charts", f"{folder}/charts.csv", "--start", "2025-11-03", "--end", "2026-02-20", "--trades"], capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL, check=False)
    try:
        return json.loads(Path(folder, name, "result.json").read_text(encoding="utf-8"))
    except OSError:
        raise SystemExit(f"FAIL no result: {p.stderr[-900:]}") from None


def crosses(t, o, c):
    o, c, t = o[::13], c[12::13], t[::13]
    out, pos, cash = [], None, 50000.0
    for i in range(21, len(c)):
        if t[i] >= 1771545600:      # 2026-02-20
            break
        f, s = np.mean(c[i - 5:i]), np.mean(c[i - 20:i])
        if f > s and pos is None:
            q = cash * 0.5 // o[i]
            pos = i, q
            cash -= q * o[i]
        elif f < s and pos:
            cash += pos[1] * o[i]
            out.append([int(t[pos[0]]), int(t[i]), pos[1], float(o[pos[0]]), float(o[i])])
            pos = None
    return out


def brackets(t, o, h, l, c):
    """[(entry, exit, side)]: the same day's bars, the stop before the target, the trail from the best price of the bars before"""
    out = []
    for d in range(0, len(t), 13):
        if t[d] >= 1771545600:
            break
        i, buy = d + 1, float(o[d + 1])     # 10:00
        up, down, end = buy * 1.004, buy * 0.997, None
        for k in range(i, d + 7):
            if l[k] <= down:
                end = min(down, float(o[k]))
                break
            if h[k] >= up:
                end = max(up, float(o[k]))
                break
        out.append((buy, float(o[d + 7]) if end is None else end, "long"))
        i, sold = d + 7, float(o[d + 7])    # 13:00
        best, end = None, None
        for k in range(i, d + 13):
            best = float(o[k]) if best is None else best
            line = best * 1.002
            if h[k] >= line:
                end = max(line, float(o[k]))
                break
            best = min(best, float(l[k]))
        out.append((sold, float(c[d + 12]) if end is None else end, "short"))
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t, o, h, l, c = market(tmp)
        r = run(tmp, "daily", DAILY)
        check("runs", (r["status"], len(r["results"]), r.get("main_error")), ("ok", 1, None))
        k = r["results"][0]
        check("budget", k["deposit"], 50000.0)
        check("daily trades", [x[:5] for x in k["trade_list"]], crosses(t, o, c))
        assert k["trades"] >= 2, k
        k = run(tmp, "minutes", MINUTES)["results"][0]
        have = [(round(x[3], 6), round(x[4], 6), x[7]) for x in k["trade_list"]]
        want = [(round(a, 6), round(b, 6), s) for a, b, s in brackets(t, o, h, l, c)]
        check("brackets", have, want)
        assert len(want) > 100
        check("net", round(k["net"], 4), round(sum(x[5] for x in k["trade_list"]), 4))
    print("PASS")
