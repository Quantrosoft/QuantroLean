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
"""vn.py strategies on run_vnpy.py: the two generations of names trade the same, as a calculation of its own says.

  python -X utf8 tests/PythonShims/test_vnpy.py
"""
import calendar
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
NEW = '''
from vnpy_ctastrategy import (CtaTemplate, StopOrder, TickData, BarData, TradeData, OrderData, BarGenerator, ArrayManager)
from vnpy.trader.constant import Direction, Interval
class DoubleMa(CtaTemplate):
    author = "test"
    fast_window = 5
    slow_window = 20
    fast_ma0 = 0.0
    parameters = ["fast_window", "slow_window"]
    variables = ["fast_ma0"]
    def __init__(self, cta_engine, strategy_name, vt_symbol, setting):
        super().__init__(cta_engine, strategy_name, vt_symbol, setting)
        self.bg = BarGenerator(self.on_bar, 15, self.on_15min_bar)
        self.am = ArrayManager(30)
    def on_init(self):
        self.write_log("init")
        self.load_bar(3)
    def on_tick(self, tick: TickData):
        self.bg.update_tick(tick)
    def on_bar(self, bar: BarData):
        self.bg.update_bar(bar)
    def on_15min_bar(self, bar: BarData):
        self.cancel_all()
        am = self.am
        am.update_bar(bar)
        if not am.inited:
            return
        fast, slow = am.sma(self.fast_window, array=True), am.sma(self.slow_window, array=True)
        up, down = fast[-1] > slow[-1] and fast[-2] < slow[-2], fast[-1] < slow[-1] and fast[-2] > slow[-2]
        if up:
            if self.pos == 0:
                self.buy(bar.close_price * 1.01, 1)
            elif self.pos < 0:
                self.cover(bar.close_price * 1.01, 1)
                self.buy(bar.close_price * 1.01, 1)
        elif down:
            if self.pos == 0:
                self.short(bar.close_price * 0.99, 1)
            elif self.pos > 0:
                self.sell(bar.close_price * 0.99, 1)
                self.short(bar.close_price * 0.99, 1)
        self.put_event()
    def on_trade(self, trade: TradeData):
        assert trade.direction in (Direction.LONG, Direction.SHORT) and trade.datetime
'''
OLD = '''# encoding: UTF-8
from vnpy.trader.vtConstant import EMPTY_STRING, EMPTY_FLOAT
from vnpy.trader.app.ctaStrategy.ctaTemplate import (CtaTemplate, BarGenerator, ArrayManager)
class DoubleMaOld(CtaTemplate):
    className = 'DoubleMaOld'
    fastWindow = 5
    slowWindow = 20
    initDays = 3
    paramList = ['name', 'className', 'author', 'vtSymbol', 'fastWindow', 'slowWindow']
    varList = ['inited', 'trading', 'pos']
    def __init__(self, ctaEngine, setting):
        super(DoubleMaOld, self).__init__(ctaEngine, setting)
        self.bg = BarGenerator(self.onBar, 15, self.on15MinBar)
        self.am = ArrayManager(30)
    def onInit(self):
        self.writeCtaLog(u'init')
        initData = self.loadBar(self.initDays)
        for bar in initData:
            self.onBar(bar)
        self.putEvent()
    def onStart(self):
        print 'start', self.vtSymbol
    def onBar(self, bar):
        self.bg.updateBar(bar)
    def on15MinBar(self, bar):
        self.cancelAll()
        self.am.updateBar(bar)
        if not self.am.inited:
            return
        fast, slow = self.am.sma(self.fastWindow, array=True), self.am.sma(self.slowWindow, True)
        if fast[-1] > slow[-1] and fast[-2] < slow[-2]:
            if self.pos < 0:
                self.cover(bar.close * 1.01, 1)
            self.buy(bar.close * 1.01, 1)
        elif fast[-1] < slow[-1] and fast[-2] > slow[-2]:
            if self.pos > 0:
                self.sell(bar.close * 0.99, 1)
            self.short(bar.close * 0.99, 1)
        self.putEvent()
'''
STOPS = '''
from datetime import time
from vnpy.app.cta_strategy import CtaTemplate, TargetPosTemplate, StopOrder
from vnpy.app.cta_strategy.backtesting import BacktestingEngine
class Break(CtaTemplate):
    """from 10:00 of each day on: a stop to buy above and one to sell below the first half hour from 9:30; out at 15:55"""
    fixed = 3
    parameters = ["fixed"]
    day = None
    def on_init(self):
        self.load_bar(1)
    def on_bar(self, bar):
        self.cancel_all()
        if self.day != bar.datetime.date():
            self.day, self.hi, self.lo, self.done = bar.datetime.date(), 0, 1e9, False
        at = bar.datetime.time()
        if time(9, 30) <= at < time(10, 0):
            self.hi, self.lo = max(self.hi, bar.high_price), min(self.lo, bar.low_price)
        elif time(10, 0) <= at < time(15, 55) and self.hi and not self.done:
            if self.pos == 0:
                self.up = self.buy(self.hi, self.fixed, stop=True)
                self.dn = self.short(self.lo, self.fixed, True)
        elif at >= time(15, 55):
            if self.pos > 0:
                self.sell(bar.close_price * 0.99, abs(self.pos))
            elif self.pos < 0:
                self.cover(bar.close_price * 1.01, abs(self.pos))
    def on_trade(self, trade):
        self.done = True
    def on_stop_order(self, stop_order: StopOrder):
        pass
class Want(TargetPosTemplate):
    def on_bar(self, bar):
        super().on_bar(bar)
        if bar.datetime.minute == 0:
            self.set_target_pos({10: 2, 12: -1, 15: 0}.get(bar.datetime.hour, self.target_pos))
if __name__ == "__main__":
    engine = BacktestingEngine()
    engine.set_parameters(vt_symbol="IF88.CFFEX", interval="1m", rate=0.3 / 10000, slippage=0.2, size=300, pricetick=0.2, capital=1_000_000)
    engine.add_strategy(Break, {"fixed": 2})
    engine.load_data()
    engine.run_backtesting()
    df = engine.calculate_result()
'''


TICKS = """
from vnpy_ctastrategy import CtaTemplate, TickData
class Tick(CtaTemplate):
    minute = None
    def on_init(self):
        self.load_bar(3)
    def on_tick(self, tick: TickData):
        assert tick.bid_price_1 == tick.ask_price_1 == tick.last_price
        minute, self.minute = self.minute, tick.datetime.minute
        if minute == self.minute:
            return
        if self.minute == 0 and self.pos == 0:
            self.buy(tick.last_price + 5, 1)
        elif self.minute == 30 and self.pos:
            self.sell(tick.last_price - 5, abs(self.pos))
"""


TOLD = """
from vnpy_ctastrategy import CtaTemplate
from vnpy.trader.constant import Status
from vnpy_ctastrategy.base import StopOrderStatus
class Told(CtaTemplate):
    names, heard, n = [], [], 0
    def on_init(self):
        self.load_bar(1)
    def on_bar(self, bar):
        if not self.trading:
            return
        self.n += 1
        if self.n == 5:
            self.names = self.buy(bar.close_price - 50, 2, stop=True)
        elif self.n == 9:
            self.sell(bar.close_price - 5, 2)
    def on_stop_order(self, stop_order):
        self.heard.append(("stop", stop_order.stop_orderid == self.names[0], stop_order.status == StopOrderStatus.TRIGGERED, self.pos))
        self.names = stop_order.vt_orderids
    def on_order(self, order):
        self.heard.append(("order", order.vt_orderid in self.names, order.status == Status.ALLTRADED, order.traded, self.pos))
    def on_trade(self, trade):
        self.heard.append(("trade", trade.vt_orderid in self.names, self.pos))
        if len(self.heard) == 4:
            want = [("stop", False, False, 0), ("stop", True, True, 0), ("order", True, True, 2.0, 0), ("trade", True, 2.0)]
            assert self.heard[1:] == want[1:], self.heard
"""
CLOCK = """
from vnpy_ctastrategy import CtaTemplate
from vnpy.trader.event import EVENT_TIMER, EVENT_ACCOUNT
class Clock(CtaTemplate):
    seconds, tick = 0, None
    def on_start(self):
        self.cta_engine.event_engine.register(EVENT_TIMER, self.on_second)
        self.cta_engine.event_engine.register(EVENT_ACCOUNT + "one", self.on_account)
    def on_account(self, event):
        raise AssertionError("no account speaks here")
    def on_tick(self, tick):
        self.tick = tick
    def on_second(self, event):
        self.seconds += 1
        if self.tick and self.seconds % 7200 == 0:
            (self.sell if self.pos else self.buy)(self.tick.last_price * (0.99 if self.pos else 1.01), 1)
"""
COPY = {        # a repository with a copy of the framework of its own: other words, a pair and an exchange in front, classes and methods of its own
    "mine/__init__.py": "",
    "mine/constant.py": """
from enum import Enum
class Direction(Enum):
    LONG = "LONG"
    SHORT = "SHORT"
class Offset(Enum):
    OPEN = "OPEN"
    CLOSE = "CLOSE"
class Status(Enum):
    NOTTRADED = "NOTTRADED"
    ALLTRADED = "ALLTRADED"
    CANCELLED = "CANCELLED"
""",
    "mine/chat.py": """
from a_package_nobody_has import Document, Field
class Message(Document):
    text = Field()
tell = Message
""",
    "mine/template.py": """
from __future__ import annotations
from multiprocessing import Value
from mine.constant import Direction, Status
from mine.chat import tell
LOCK = Value("i", 0)
class Sender:
    def __init__(self, strategy, pair, place):
        self.strategy, self.pair, self.place, self.orders, self.now = strategy, pair, place, {}, 0
    def go_to(self, want, price):
        way = want - self.now
        with LOCK.get_lock():
            LOCK.value += 1
        if way and not self.orders:
            call = self.strategy.buy if way > 0 else self.strategy.sell
            self.orders.update(call(self.pair, self.place, price * (1.01 if way > 0 else 0.99), abs(way)))
    def on_order(self, order):
        before = self.orders.get(order.vt_order_id)
        if before is None:
            return
        done = order.traded - before.traded
        self.now += done if order.direction == Direction.LONG.value else -done
        if order.status == Status.ALLTRADED.value:
            self.orders.pop(order.vt_order_id)
class CtaTemplate:
    def __init__(self, engine, name, settings):
        self.engine = engine
    def buy(self, symbol, exchange, price, volume, stop=False, lock=False):
        raise NotImplementedError
    def sell(self, symbol, exchange, price, volume, stop=False, lock=False):
        raise NotImplementedError
    def half_of(self, size):
        return size / 2
"""}
OWN = """
from mine.template import CtaTemplate, Sender
from mine.constant import Direction, Status
class Mine(CtaTemplate):
    symbol_pair, exchange, n = "btc_usdt", "BINANCE", 0
    def __init__(self, engine, name, settings):
        super().__init__(engine, name, settings)
        self.sender = Sender(self, self.symbol_pair, self.exchange)
    def on_bar(self, bar):
        self.n += 1
        if self.n % 100 == 0:
            self.sender.go_to(self.half_of({1: 4, 2: -2}.get(self.n // 100 % 4, 0)), bar.close_price)
    def on_order(self, order):
        self.sender.on_order(order)
"""


def check(name, have, want):
    if have != want:
        raise SystemExit(f"FAIL {name}: {have}, expected {want}")


def market(folder):
    """12 weekdays of minutes, a random walk; the week's gap is there"""
    r = np.random.default_rng(3)
    t0 = calendar.timegm((2026, 1, 5, 0, 0, 0))
    t = np.concatenate([np.arange(1440) * 60 + t0 + d * 86400 for d in range(16) if d % 7 < 5])
    c = np.round(4000 + np.cumsum(r.normal(0, 0.6, len(t))), 2)
    o = np.r_[4000.0, c[:-1]]
    h, l = np.round(np.maximum(o, c) + r.random(len(t)), 2), np.round(np.minimum(o, c) - r.random(len(t)), 2)
    np.savez(os.path.join(folder, "XAUUSD_1m.npz"), time=t, o=o, h=h, l=l, c=c, v=np.ones(len(t)))
    return t, o, h, l, c


def run(folder, name, text, copy=None):
    page = Path(folder) / f"{name}.py"
    page.write_text(text, encoding="utf-8", newline="")
    for path, lines in (copy or {}).items():
        target = Path(folder, "modules", name, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(lines, encoding="utf-8", newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "quantrolean_shims" / "run_vnpy.py"), "--file", str(page), "--run-dir", f"{folder}/{name}", "--bars", folder, "--markets",
                        "XAUUSD", "--start", "2026-01-08", "--end", "2026-01-30", "--trades", *(["--modules", f"{folder}/modules"] if copy else [])], capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL, check=False)
    try:
        return json.loads(Path(folder, name, "result.json").read_text(encoding="utf-8"))
    except OSError:
        raise SystemExit(f"FAIL no result: {p.stderr[-900:]}") from None


def crosses(t, o, c, begin):
    """[(entry, exit, side)] of the crossing averages: bars of 15 minutes, in at the open of the minute behind the bar"""
    last = c[14::15]
    sma = lambda n, i: np.mean(last[i - n + 1:i + 1])       # noqa: E731
    out, pos = [], None
    for i in range(29, len(last)):
        z = (i + 1) * 15
        if z >= len(t) or t[z - 1] < begin:
            continue
        f, s, f1, s1 = sma(5, i), sma(20, i), sma(5, i - 1), sma(20, i - 1)
        side = 1 if f > s and f1 < s1 else -1 if f < s and f1 > s1 else 0
        if side:
            if pos:
                out.append((int(t[pos[0]]), int(t[z]), float(o[pos[0]]), float(o[z]), "long" if pos[1] > 0 else "short"))
            pos = (z, side)
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t, o, h, l, c = market(tmp)
        a, b = run(tmp, "new", NEW)["results"][0], run(tmp, "old", OLD)["results"][0]
        check("version 4 runs", a["status"], "ok")
        check("version 1 runs", (b["status"], b.get("error")), ("ok", None))
        mine = lambda r: [(x[0], x[1], x[3], x[4], x[7]) for x in r["trade_list"]]      # noqa: E731
        start = t[np.searchsorted(t, t[0] + 3 * 86400)]     # three days of history before the first order
        check("trades", mine(a), crosses(t, o, c, start))
        check("the names of version 1", mine(b), mine(a))
        assert a["trades"] > 20
        r = run(tmp, "stops", STOPS)
        k, w = r["results"]
        check("settings of the file's own backtest", (k["setting"], w["setting"]), ({"fixed": 2}, {}))
        rows = []
        local = t - 5 * 3600        # New York in January
        for day in np.unique(local // 86400):
            i = np.flatnonzero(local // 86400 == day)
            m = local[i] % 86400 // 60
            box = i[(m >= 570) & (m < 600)]
            if len(box) < 30 or t[box[0]] < start:
                continue
            up, dn = h[box].max(), l[box].min()
            z = next((j for j in i[(m >= 601) & (m <= 955)] if h[j] >= up or l[j] <= dn), None)
            if z is None:
                continue
            side = 1 if h[z] >= up else -1
            entry = max(up, o[z]) if side > 0 else min(dn, o[z])
            out = i[m == 956][0]
            if side > 0 and l[z] <= dn:         # both sides in one minute: bought and sold
                continue
            rows.append((int(t[z]), int(t[out]), round(float(entry), 2), round(float(o[out]), 2), "long" if side > 0 else "short"))
        check("stops", [(x[0], x[1], round(x[3], 2), round(x[4], 2), x[7]) for x in k["trade_list"]], rows)
        assert len(rows) >= 6 and {x[4] for x in rows} == {"long", "short"}, rows
        hours = {(x[0] - 5 * 3600) % 86400 // 60 for x in w["trade_list"]} | {(x[1] - 5 * 3600) % 86400 // 60 for x in w["trade_list"]}
        check("wanted positions", hours, {601, 721, 901})
        pnl = 0.0
        for x in w["trade_list"]:
            pnl += x[5]
        check("net", round(pnl, 4), round(w["net"], 4))
        k = run(tmp, "ticks", TICKS)["results"][0]
        check("run on ticks", (k["status"], k.get("mode")), ("ok", "four ticks a minute"))
        second = np.where(c >= o, l, h)     # the tick behind a minute's open
        i = [j for j in range(len(t)) if t[j] >= start and t[j] // 60 % 60 in (0, 30)]
        i = i[int(t[i[0]] // 60 % 60 == 30):]
        check("trades on ticks", [x[:5] for x in k["trade_list"]], [[int(t[a]), int(t[b]), 1, float(second[a]), float(second[b])] for a, b in zip(i[::2], i[1::2])])

        told = run(tmp, "told", TOLD)["results"][0]
        check("a stop's fill is told as an order", (told["status"], told.get("error"), told["trades"], told["trade_list"][0][2]), ("ok", None, 1, 2))
        clock = run(tmp, "clock", CLOCK)["results"][0]
        begin = next(i for i in range(len(t)) if t[i] >= clock["trade_list"][0][0]) - 120       # a trade every 120 bars, at the open behind the second tick's order
        n = len(clock["trade_list"])
        check("the timer", (clock["status"], clock["mode"], n > 20, [x[0] for x in clock["trade_list"]]),
              ("ok", "four ticks a minute", True, [int(t[begin + 120 + 240 * k]) for k in range(n)]))
        out = run(tmp, "mine", OWN, COPY)
        m = out["results"][0]
        check("a repository's own copy", (m["status"], m.get("error"), out.get("copies_that_fail"), out["lent_methods"]), ("ok", None, None, ["half_of"]))
        check("its chat service is absent", [x.split(":")[0] for x in out["copies_without"]["mine.template"]], ["from mine.chat import tell"])
        check("its position", ({(x[7], x[2]) for x in m["trade_list"]}, m["trades"] > 20, abs(m["open_at_end"]) <= 2), ({("long", 2), ("short", 1)}, True, True))
    print("PASS")
