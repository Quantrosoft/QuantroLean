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
"""Hummingbot executors on run_hummingbot.py: positions with stop, target, time limit and trailing stop, as a calculation of
its own over the same price path says; averaging in, the grid, the old module names, and a controller file.

  python -X utf8 tests/PythonShims/test_hummingbot.py
"""
import calendar
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
FEE, HALF = 0.001, 0.00005                                   # of the paper exchange; half a step of its book
SCRIPT = '''
from decimal import Decimal
from hummingbot.core.data_type.common import OrderType
from hummingbot.strategy.directional_strategy_base import DirectionalStrategyBase
class Barriers(DirectionalStrategyBase):
    directional_strategy_name, trading_pair, exchange = "barriers", "BTC-USDT", "binance_perpetual"
    order_amount_usd = Decimal("1000")
    stop_loss, take_profit, time_limit = {stop}, {target}, {limit}
    trailing_stop_activation_delta, trailing_stop_trailing_delta = {start}, {trail}
    take_profit_order_type = OrderType.{kind}
    markets = {{exchange: {{trading_pair}}}}
    candles = []
    def get_signal(self):
        k, rest = divmod(int(self.current_timestamp), 3600)
        return (1 if k % 2 else -1) if rest == 0 else 0
'''
OLD = '''
from decimal import Decimal
from hummingbot.core.data_type.common import OrderType, PositionSide
from hummingbot.smart_components.executors.position_executor.data_types import PositionConfig, TrailingStop
from hummingbot.smart_components.executors.position_executor.position_executor import PositionExecutor
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
class OldNames(ScriptStrategyBase):
    markets = {{"binance_perpetual": {{"BTC-USDT"}}}}
    executor = None
    def on_tick(self):
        k, rest = divmod(int(self.current_timestamp), 3600)
        if rest or (self.executor and (not self.executor.is_closed or self.current_timestamp - self.executor.close_timestamp <= 30)):
            return
        price = self.connectors["binance_perpetual"].get_mid_price("BTC-USDT")
        self.executor = PositionExecutor(strategy=self, position_config=PositionConfig(
            timestamp=self.current_timestamp, trading_pair="BTC-USDT", exchange="binance_perpetual",
            side=PositionSide.LONG if k % 2 else PositionSide.SHORT, amount=Decimal("1000") / price, entry_price=price,
            stop_loss={stop}, take_profit={target}, time_limit={limit}, open_order_type=OrderType.MARKET,
            take_profit_order_type=OrderType.{kind},
            trailing_stop=TrailingStop(activation_price_delta=Decimal({start}), trailing_delta=Decimal({trail}))))
'''
MANY = '''
from decimal import Decimal as D
from hummingbot.core.data_type.common import OrderType, TradeType
from hummingbot.strategy.script_strategy_base import ScriptStrategyBase
from hummingbot.strategy_v2.executors.dca_executor.data_types import DCAExecutorConfig, DCAMode
from hummingbot.strategy_v2.executors.dca_executor.dca_executor import DCAExecutor
from hummingbot.strategy_v2.executors.grid_executor.data_types import GridExecutorConfig
from hummingbot.strategy_v2.executors.grid_executor.grid_executor import GridExecutor
from hummingbot.strategy_v2.executors.position_executor.data_types import TripleBarrierConfig
from hummingbot.strategy_v2.executors.twap_executor.data_types import TWAPExecutorConfig, TWAPMode
from hummingbot.strategy_v2.executors.twap_executor.twap_executor import TWAPExecutor
class {name}(ScriptStrategyBase):
    markets = {{"binance_perpetual": {{"BTC-USDT"}}}}
    executor = None
    def on_tick(self):
        if self.executor is None:
            common = dict(timestamp=self.current_timestamp, connector_name="binance_perpetual", trading_pair="BTC-USDT")
            self.executor = {make}
        elif self.executor.is_closed and not self.said:
            self.said = True
            print("CLOSED", self.executor.close_type.name, float(self.executor.filled_amount_quote), float(self.executor.net_pnl_quote))
    said = False
'''
DCA = '''DCAExecutor(self, DCAExecutorConfig(side=TradeType.BUY, amounts_quote=[D(100), D(200), D(300)], prices=[D(49900), D(49500), D(49000)],
                                      take_profit=D("0.004"), stop_loss=D("0.05"), mode=DCAMode.MAKER, **common))'''
GRID = '''GridExecutor(self, GridExecutorConfig(side=TradeType.BUY, start_price=D(49000), end_price=D(50500), limit_price=D(48000), total_amount_quote=D(400),
            min_spread_between_orders=D("0.005"), min_order_amount_quote=D(50), max_open_orders=3, order_frequency=0,
            triple_barrier_config=TripleBarrierConfig(take_profit=D("0.01"), open_order_type=OrderType.LIMIT_MAKER,
                                                      take_profit_order_type=OrderType.LIMIT_MAKER), **common))'''
TWAP = '''TWAPExecutor(self, TWAPExecutorConfig(side=TradeType.SELL, total_amount_quote=D(1100), total_duration=600, order_interval=60, {how}, **common))'''
CONTROLLER = '''
from decimal import Decimal
from typing import List
from pydantic import Field
from hummingbot.core.data_type.common import TradeType
from hummingbot.data_feed.candles_feed.data_types import CandlesConfig
from hummingbot.strategy_v2.controllers.directional_trading_controller_base import (
    DirectionalTradingControllerBase, DirectionalTradingControllerConfigBase)
class HoursConfig(DirectionalTradingControllerConfigBase):
    controller_name: str = "hours"
    candles_config: List[CandlesConfig] = []
    connector_name: str = "binance_perpetual"
    trading_pair: str = "BTC-USDT"
    interval: str = Field(default="5m")
class Hours(DirectionalTradingControllerBase):
    def __init__(self, config, *args, **kwargs):
        config.candles_config = [CandlesConfig(connector=config.connector_name, trading_pair=config.trading_pair, interval=config.interval, max_records=30)]
        super().__init__(config, *args, **kwargs)
    async def update_processed_data(self):
        df = self.market_data_provider.get_candles_df(self.config.connector_name, self.config.trading_pair, self.config.interval, 30)
        assert len(df) == 30
        df.ta.bbands(length=20, lower_std=2.0, upper_std=2.0, append=True)
        assert "BBP_20_2.0_2.0" in df.columns
        k, rest = divmod(int(self.market_data_provider.time()), 7200)
        self.processed_data = {"signal": 1 if rest < 60 else 0, "features": df}
'''


def check(name, have, want):
    if have != want:
        raise SystemExit(f"FAIL {name}: {have}, expected {want}")


def near(name, have, want, tol=1e-6):
    if not abs(have / want - 1) < tol:
        raise SystemExit(f"FAIL {name}: {have}, expected {want}")


def bars(folder, c, name):
    """minutes with these closes, each opening at the close before; returns the ticks (time, price), four a minute"""
    t = np.arange(len(c)) * 60 + calendar.timegm((2026, 1, 5, 0, 0, 0))
    o = np.r_[c[0], c[:-1]]
    r = np.random.default_rng(5).random((2, len(c))) * 8
    h, l = np.round(np.maximum(o, c) + r[0], 2), np.round(np.minimum(o, c) - r[1], 2)
    os.makedirs(f"{folder}/{name}", exist_ok=True)
    for sym in ("BTCUSD", "ETHUSD"):
        np.savez(f"{folder}/{name}/{sym}_1m.npz", time=t, o=o, h=h, l=l, c=c, v=np.ones(len(t)))
    up = c >= o
    p = np.stack([o, np.where(up, l, h), np.where(up, h, l), c], 1).ravel()
    return (t[:, None] + np.arange(4) * 15).ravel(), p


def run(folder, name, text, prices):
    page = Path(folder) / f"{name}.py"
    page.write_text(text, encoding="utf-8", newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "quantrolean_shims" / "run_hummingbot.py"), "--file", str(page), "--run-dir", f"{folder}/{name}",
                        "--bars", f"{folder}/{prices}", "--days", "2", "--trades"], capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL, check=False)
    try:
        r = json.loads(Path(folder, name, "result.json").read_text(encoding="utf-8"))
    except OSError:
        raise SystemExit(f"FAIL {name} no result: {p.stderr[-900:]}") from None
    check(f"{name} status", (r["status"], r["results"][0].get("tick_errors") if r.get("results") else r.get("error")), ("ok", 0))
    return r["results"][0], Path(folder, name, "stdout.txt").read_text(encoding="utf-8")


def seconds(text):
    import datetime
    return int(datetime.datetime.fromisoformat(text).timestamp())


def expected(t, p, begin, s):
    """[(side, entry time, entry price, exit time, exit price)]: a market order fills one tick after the tick it was decided on; a
    barrier is measured on the result after the opening fee, at the price the position would close at now"""
    out, i, free = [], int(np.searchsorted(t, begin)), 0.0
    closed = None
    while i < len(t) - 1:
        if t[i] % 3600 or (closed is not None and t[i] - closed <= 30):
            i += 1
            continue
        side = 1 if t[i] // 3600 % 2 else -1
        entry, start, trail = p[i + 1] * (1 + side * HALF), t[i], None
        goal = entry * (1 + side * s["target"])
        for j in range(i + 1, len(t) - 1):
            if s["kind"] == "LIMIT" and j > i + 1 and side * (p[j] * (1 - side * HALF) - goal) >= 0:
                out.append((side, t[i + 1], entry, t[j], goal))
                break
            net = side * (p[j] * (1 - side * HALF) / entry - 1) - FEE
            hit = net <= -s["stop"]
            if not hit:
                if trail is None:
                    trail = net - s["trail"] if net > s["start"] else None
                elif net < trail:
                    hit = True
                else:
                    trail = max(trail, net - s["trail"])
            hit = hit or (s["kind"] == "MARKET" and net >= s["target"]) or t[j] >= start + s["limit"]
            if hit:
                j += 1
                out.append((side, t[i + 1], entry, t[j], p[j] * (1 - side * HALF)))
                break
        else:
            break
        closed, i = t[j], j + 1
    return out


def barriers(folder, t, p, name, s, text=SCRIPT):
    r, _ = run(folder, name, text.format(**s), "walk")
    have = [(1 if x[2] == "long" else -1, seconds(x[0]), x[4], seconds(x[1]), x[5]) for x in r["trade_list"]]
    begin = t[-1] + 15 - 2 * 86400
    want = expected(t, p, begin, s)
    check(f"{name} trades", len(have), len(want))
    for a, b in zip(have, want):
        check(f"{name} side and times", (a[0], a[1], a[3]), (b[0], b[1], b[3]))
        near(f"{name} entry", a[2], b[2])
        near(f"{name} exit", a[4], b[4])
    return len(have)


def main():
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(6) as pool:
        rng = np.random.default_rng(11)
        n = 4 * 1440
        t, p = bars(folder, np.round(50000 * np.exp(np.cumsum(rng.normal(0, 0.0006, n))), 2), "walk")
        wide = {"stop": 0.004, "target": 0.004, "limit": 5400, "start": 0.5, "trail": 0.1, "kind": "MARKET"}
        cases = {"market": wide, "limit": dict(wide, kind="LIMIT"), "clock": dict(wide, stop=0.5, target=0.5, limit=1800),
                 "trail": dict(wide, stop=0.01, target=0.5, limit=20000, start=0.002, trail=0.0015)}
        jobs = {k: pool.submit(barriers, folder, t, p, k, s) for k, s in cases.items()}
        jobs["old names"] = pool.submit(barriers, folder, t, p, "old", cases["trail"], OLD)
        # a slide through the three levels and back: all filled at their own prices, one closing order at the target
        slide = np.r_[np.full(2 * 1440 + 60, 50000.0), np.linspace(50000, 48900, 600), np.linspace(48900, 50400, 600)]
        slide = np.round(np.r_[slide, np.full(4 * 1440 - len(slide), 50400.0)], 2)
        bars(folder, slide, "slide")
        wave = np.round(49500 + 700 * np.sin(np.arange(4 * 1440) / 90), 2)
        bars(folder, wave, "wave")
        dca = pool.submit(run, folder, "dca", MANY.format(name="Levels", make=DCA), "slide")
        grid = pool.submit(run, folder, "grid", MANY.format(name="Grid", make=GRID), "wave")
        hours = pool.submit(run, folder, "hours", CONTROLLER, "walk")
        taker = pool.submit(run, folder, "taker", MANY.format(name="Slices", make=TWAP.format(how="mode=TWAPMode.TAKER")), "walk")
        maker = pool.submit(run, folder, "maker", MANY.format(name="Patient", make=TWAP.format(
            how='mode=TWAPMode.MAKER, limit_order_buffer=D("0.0005"), order_resubmission_time=120')), "walk")
        done = {k: f.result() for k, f in jobs.items()}
        check("enough trades", all(v >= 12 for v in done.values()), True)

        r, said = dca.result()
        buys = [f for f in r["fill_list"] if f[3] == "BUY"]
        sells = [f for f in r["fill_list"] if f[3] == "SELL"]
        check("levels bought at their prices", [round(f[4]) for f in buys], [49900, 49500, 49000])
        amounts = [100 / 49900, 200 / 49500, 300 / 49000]
        for f, a in zip(buys, amounts):
            near("level amount", f[5], a, 1e-3)
        check("one closing order", len(sells), 1)
        mean = 600 / sum(amounts)
        gain = sells[0][4] / mean - 1 - FEE
        # decided at a minute's high, filled at its close: at most 8 points (the size of the wicks) lower
        check("closed at the target after the opening fee", 0.004 - 8 / mean <= gain < 0.0045, True)
        check("reason", said.split()[:2], ["CLOSED", "TAKE_PROFIT"])

        r, said = grid.result()
        # five levels from 49000 to 50500 would be 375 apart: the amount allows six, 300 apart; those above the first price
        # are opened beside it and their targets, 50399 and more, lie above the wave
        buys = {round(f[4], 2) for f in r["fill_list"][3:] if f[3] == "BUY"}
        check("grid levels", buys, {49000.0, 49300.0, 49600.0})
        check("each level closes its target further on", {round(f[4], 2) for f in r["fill_list"] if f[3] == "SELL"}, {49490.0, 49793.0, 50096.0})
        check("the grid opens its levels again", r["trades"] >= 10 and r["net"] > 0, True)

        r, said = taker.result()
        times = [seconds(x[0]) for x in r["fill_list"]]
        check("eleven slices a minute apart", (len(times), set(np.diff(times).tolist()), said.split()[:2]), (11, {60}, ["CLOSED", "COMPLETED"]))
        r, said = maker.result()
        near("patient slices sell all of it", sum(x[4] * x[5] for x in r["fill_list"]), 1100, 0.01)
        check("patient slices end", (said.split()[:2], {x[3] for x in r["fill_list"]}), (["CLOSED", "COMPLETED"], {"SELL"}))

        r, _ = hours.result()
        check("a controller file trades", r["trades"] >= 20, True)
        held = sorted(seconds(x[1]) - seconds(x[0]) for x in r["trade_list"])
        check("time limit of the controller base", held[len(held) // 2], 2700)
        print("PASS hummingbot:", ", ".join(f"{k} {v} trades" for k, v in done.items()), f"; grid {r['trades']}")


if __name__ == "__main__":
    main()
