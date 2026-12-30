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
"""Checks of the layer for strategies of Chinese platforms (quantrolean_shims/china.py, its dialects and run_china.py) on minutes made up
here: each strategy runs in the worker, its trades are reckoned again from the same minutes in plain Python.

  python tests/PythonShims/test_china.py"""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import china  # noqa: E402
from quantrolean_shims.exchange import session  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


HERE = Path(tempfile.mkdtemp())
SHARES, FUNDS = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"], ["SPY", "GLD", "QQQ"]
DAYS, day = [], dt.date(2019, 1, 2)
while len(DAYS) < 330:
    if session(day):
        DAYS.append(day)
    day += dt.timedelta(1)
SPANS = [session(d) for d in DAYS]
MIN = {}        # market -> (days, 390, 5), nan where the day is short
for seed, name in enumerate(SHARES + FUNDS + ["US500"]):
    dice = np.random.default_rng(seed)
    n = len(DAYS) * 390
    c = {"US500": 2500.0, "GLD": 120.0}.get(name, 20.0 + 9 * seed) * np.exp(np.cumsum(dice.normal(0.0000004, 0.0009, n)))
    o = np.r_[c[0], c[:-1]] * np.exp(dice.normal(0, 0.0002, n))
    v = dice.integers(100, 5000, n) * (1.0 + (seed * 7 % 5))
    MIN[name] = np.column_stack([o, np.maximum(o, c) * 1.0003, np.minimum(o, c) * 0.9997, c, v]).round(4).reshape(len(DAYS), 390, 5)
DAILY = {}


def write(folder: Path, days: int):
    folder.mkdir()
    rows = {}
    for name, m in MIN.items():
        t, x, whole = [], [], []
        for d in range(len(DAYS)):
            a, b = SPANS[d]
            k = int(b - a) // 60
            part = m[d, :k] if d < days else m[d, :k] * 3.0      # the days cut off: other prices
            t.append(int(a) + 60 * np.arange(k))
            x.append(part)
            whole.append([part[0, 0], part[:, 1].max(), part[:, 2].min(), part[-1, 3], part[:, 4].sum()])
        t, x = np.concatenate(t), np.concatenate(x)
        np.savez(folder / f"{name}_1m.npz", time=t, **{f: x[:, i] for i, f in enumerate("ohlcv")})
        rows[name] = np.array(whole)
    np.savez(folder / "daily.npz", _sessions=np.array([np.datetime64(d, "ns").astype("int64") for d in DAYS]), **rows)
    (folder / "funds.txt").write_text(" ".join(FUNDS), encoding="utf-8")
    return rows


DAILY = write(HERE / "bars", len(DAYS))
write(HERE / "cut", 300)
LEAD = 252


def minute(name, d, k):
    """the price at minute k of the Chinese day, reckoned from the American minutes"""
    m, long = MIN[name][d], SPANS[d][1] - SPANS[d][0] > 20000
    if k == 0:
        return m[0, 0]
    if k <= 120:
        return m[k - 1, 3]
    return m[k + 149, 3] if long else m[120 + (k - 121) * 3 // 4, 3]


def run(text, *options, bars="bars", name=[0]):
    name[0] += 1
    out = HERE / f"r{name[0]}"
    out.mkdir()
    (out / "s.py").write_text(text, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_china.py"), "--file", str(out / "s.py"), "--run-dir", str(out / "o"), "--bars", str(HERE / bars),
                        "--daily", str(HERE / bars / "daily.npz"), "--trades", "--lead", str(LEAD), "--time-limit", "100", *options], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
    f = out / "o" / "result.json"
    got = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": "dead", "error": r.stderr[-1500:]}
    got["said"] = (out / "o" / "stdout.txt").read_text(encoding="utf-8") if (out / "o" / "stdout.txt").exists() else ""
    return got


CROSS = '''
import jqdata
def initialize(context):
    g.security = "600000.XSHG"
    set_benchmark("000300.XSHG")
    set_option("use_real_price", True)
    set_order_cost(OrderCost(close_tax=0.001, open_commission=0.0003, close_commission=0.0003, min_commission=5), type="stock")
    run_daily(market_open, time="14:50", reference_security="000300.XSHG")
def market_open(context):
    c = attribute_history(g.security, 10, "1d", ["close"])["close"]
    if c[-3:].mean() > c.mean() and context.portfolio.positions[g.security].closeable_amount == 0:
        order_value(g.security, context.portfolio.available_cash)
    elif c[-3:].mean() < c.mean() and context.portfolio.positions[g.security].closeable_amount > 0:
        order_target(g.security, 0)
'''
T_PLUS = '''
def initialize(context):
    run_daily(a, "9:31"); run_daily(b, "14:00")
def a(context):
    order("600001.XSHG", 1000); order("518880.XSHG", 1000)
def b(context):
    log.info("SOLD", order_target("600001.XSHG", 0), order_target("518880.XSHG", 0))
'''
MONTHLY = '''
def initialize(context):
    run_monthly(f, 1, time="open"); run_weekly(w, -1, time="open"); run_quarterly(q, 1, time="after_close"); run_monthly(own, 1, time="open")
    g.days = []
def f(context): print("MONTH", context.current_dt.date())
def w(context): print("WEEK", context.current_dt.date())
def q(context): print("QUARTER", context.current_dt.date())
def own(context, index="000300.XSHG", back=0): print("OWN", index)
'''
SEEN = '''
import datetime as dt
def initialize(context): run_daily(f, "10:30")
def f(context):
    t = get_price("600002.XSHG", end_date=context.current_dt, count=2, fields=["open", "high", "close"])
    h = attribute_history("600002.XSHG", 1, "5m", ["open", "close"])
    print("SEEN", context.current_dt.date(), *t.iloc[-1].tolist(), t["close"].iloc[0], h["open"].iloc[-1], h["close"].iloc[-1], h.index[-1])
    print("SAME", type(context.previous_date) == dt.date, type(context.current_dt) == dt.datetime, type(context.current_dt) == dt.date, dt.datetime.now() == context.current_dt)
'''
LIMIT = '''
def initialize(context): run_daily(f, "10:00"); run_daily(e, "9:31")
def e(context): order_target("600003.XSHG", 0)
def f(context):
    p = get_current_data()["600003.XSHG"].last_price
    order("600003.XSHG", 1000, LimitOrderStyle(p * 0.997))
'''
CAPS = '''
from jqdata import *
def initialize(context): run_monthly(f, 1)
def f(context):
    q = query(valuation.code, valuation.market_cap).filter(valuation.code.in_(get_index_stocks("000300.XSHG"))).order_by(valuation.market_cap.desc()).limit(3)
    t = get_fundamentals(q)
    print("CAPS", list(t["market_cap"].round(6)), *[get_security_info(c, context.current_dt).name for c in t["code"]])
    if context.current_dt.month == 4: print(get_fundamentals(query(valuation.pe_ratio)))
    order_target_percent(t["code"][0], 0.3)
'''
RICE = '''
from rqalpha.api import *
def init(context): context.s1 = "600004.XSHG"; scheduler.run_weekly(weekly, tradingday=1, time_rule=market_open(minute=30))
def weekly(context, bar_dict): logger.info("WEEKLY", context.now)
def handle_bar(context, bar_dict):
    h = history_bars(context.s1, 10, "1d", "close")
    print("SAME", h[-1] == bar_dict[context.s1].close, len(h))
    q = context.portfolio.positions[context.s1].quantity
    if h[-1] > h.mean() and q == 0: order_target_percent(context.s1, 0.9)
    elif h[-1] < h.mean() and q > 0: order_shares(context.s1, -q)
if __name__ == "__main__":
    from rqalpha import run_func
    print(run_func(init=init, handle_bar=handle_bar, config={"base": {"frequency": "1d", "accounts": {"stock": 100000}}}))
'''
GOLD = '''
# coding=utf-8
from __future__ import print_function, absolute_import, unicode_literals
from gm.api import *
def init(context):
    context.symbol = "SHSE.600004"
    schedule(schedule_func=algo, date_rule="1d", time_rule="14:40:00")
    subscribe(symbols=context.symbol, frequency="300s", count=5)
def algo(context):
    close = history_n(symbol=context.symbol, frequency="1d", count=10, end_time=context.now, fields="close", df=True)["close"].values
    held = context.account().position(symbol=context.symbol, side=PositionSide_Long)
    if held is None and close[-3:].mean() > close.mean():
        order_target_percent(symbol=context.symbol, percent=0.5, order_type=OrderType_Market, position_side=PositionSide_Long)
    elif held and close[-3:].mean() < close.mean():
        order_volume(symbol=context.symbol, volume=held["volume"], side=OrderSide_Sell, order_type=OrderType_Market, position_effect=PositionEffect_Close)
def on_bar(context, bars):
    if context.now.hour == 13 and context.now.minute <= 5:
        print("BAR", bars[0]["bob"].strftime("%H:%M"), bars[0].eob.strftime("%H:%M"), len(context.data(symbol=context.symbol, frequency="300s", count=5)))
def on_order_status(context, order): print("ORDER", order["status"], order.side)
def on_backtest_finished(context, indicator): print("DONE", "pnl_ratio" in indicator)
if __name__ == "__main__":
    run(strategy_id="x", filename="main.py", mode=MODE_BACKTEST, token="", backtest_start_time="2020-01-01 08:00:00", backtest_end_time="2020-06-01 16:00:00")
'''
QMT = '''
#coding:gbk
# \u4e2d the platform's own editor writes GBK, a repository often holds UTF-8
import datetime, time
def timer(ContextInfo): print("TIMER", datetime.datetime.now(), time.localtime()[3])
def init(ContextInfo):
    ContextInfo.schedule_run(timer, "20200101103000", -1, datetime.timedelta(minutes=90), "t")
    ContextInfo.stock = "600004.SH"
    ContextInfo.set_universe([ContextInfo.stock])
    ContextInfo.set_account("test")
def handlebar(ContextInfo):
    now = timetag_to_datetime(ContextInfo.get_bar_timetag(ContextInfo.barpos), "%Y%m%d %H:%M:%S")
    close = ContextInfo.get_market_data_ex(["close"], [ContextInfo.stock], period="1d", count=10)[ContextInfo.stock]["close"]
    h = ContextInfo.get_history_data(10, "1d", "close")[ContextInfo.stock]
    print("SAME", h == close.tolist(), now[:8] == close.index[-1], ContextInfo.period)
    if not hasattr(ContextInfo, "seen"):
        ContextInfo.seen = True
        passorder(23, 1101, "test", "835174.BJ", 5, -1, 100, "x", 2, "", ContextInfo)
        print("CHART", ContextInfo.stockcode + "." + ContextInfo.market)
    print("BEIJING", [(o.m_strExchangeID, o.m_nVolume) for o in get_trade_detail_data("test", "stock", "position") if o.m_strInstrumentID == "835174"])
    t0 = time.time(); time.sleep(5)
    print("CLOCK", tuple(time.localtime()[3:6]) == (14, 59, 5), 5 <= time.time() - t0 < 5.1, datetime.date.today().strftime("%Y%m%d") == now[:8])
    held = {o.m_strInstrumentID + "." + o.m_strExchangeID: o for o in get_trade_detail_data("test", "stock", "position")}
    if close.iloc[-1] > close.mean() and ContextInfo.stock not in held:
        passorder(23, 1101, "test", ContextInfo.stock, 5, -1, 2000, "x", 2, "", ContextInfo)
    elif close.iloc[-1] < close.mean() and ContextInfo.stock in held:
        passorder(24, 1101, "test", ContextInfo.stock, 5, -1, held[ContextInfo.stock].m_nCanUseVolume, "x", 2, "", ContextInfo)
'''
MIND = '''
from mindgo_api import *
def init(context):
    g.stock = "600004.SH"
    set_commission(PerShare(type="stock", cost=0.0003, min_trade_cost=5.0)); set_slippage(PriceSlippage(0.0)); set_volume_limit(daily=0.25, minute=0.5)
    run_monthly(monthly, date_rule=1)
def monthly(context, bar_dict): log.info("MONTH", get_datetime())
def before_trading(context):
    x = history([g.stock], ["close", "turnover_rate"], 10, "1d", False, "pre", True, False)[g.stock]
    g.up = x.close.iloc[-1] > x.close.mean()
    log.info("DAY", x.index[-1].date() == get_last_datetime().date(), len(x), x.turnover_rate.gt(0).all())
def handle_bar(context, bar_dict):
    bar, held = bar_dict[g.stock], g.stock in context.portfolio.stock_account.positions
    if g.up and not held and not bar.is_paused: order_target_percent(g.stock, 0.5)
    elif not g.up and held: order_target(g.stock, 0)
def on_order(context, odr): log.info("ORDER", odr.status, odr.filled_amount == abs(odr.amount) > 0)
'''
WIZARD = '''
from kuanke.wizard import *
from jqlib.optimizer import *
def initialize(context):
    g.stock, g.left = "600004.XSHG", []
    run_daily(stops, "10:00"); run_daily(f, "14:50")
def stops(context): security_stoploss(context, 0.01, g.left)
def f(context):
    p = context.portfolio.positions
    if g.stock not in p:
        money = order_style(context, [g.stock], 2, "by_cap_mean", 100)[g.stock]
        order(g.stock, max_buy_value_or_amount(g.stock, judge_security_max_proportion(context, g.stock, money, 0.4), None, None))
        print("SIZE", p[g.stock].value / context.portfolio.total_value)
    print("MA", MA_judge_duotou(g.stock, 3, 10), n_day_chg_dayu(g.stock, 5, 0.0))
    if context.current_dt.day < 5:
        w = portfolio_optimizer(context.previous_date, ["600004.XSHG", "600005.XSHG"], MinVariance(count=60), [WeightEqualConstraint(1.0)], [Bound(-1.0, 2.0)])
        print("WEIGHT", w.iloc[0], w.iloc[1])
'''
PT_DAY = '''
import pandas as pd
def initialize(context):
    g.security, g.orders = "600004.SS", []
    set_universe(g.security); set_benchmark("000300.SS")
    if not is_trade(): set_commission(commission_ratio=0.0003, min_commission=5.0); set_limit_mode("UNLIMITED")
def before_trading_start(context, data): g.before = str(get_trading_day(-1))
def handle_data(context, data):
    h = get_history(10, "1d", "close", g.security)["close"]
    log.info("PAST", str(h.index[-1].date()) == g.before, len(h), str(context.blotter.current_dt)[11:16], round(data[g.security]["close"] / data[g.security].preclose, 6))
    held = get_position(g.security).amount
    if h.iloc[-1] > h.mean() and held == 0: g.orders.append(order_target_value(g.security, context.portfolio.portfolio_value * 0.5))
    elif h.iloc[-1] <= h.mean() and held > 0: order_target(g.security, 0)
def after_trading_end(context, data):
    if g.orders:
        o, p = get_order(g.orders.pop())[0], context.portfolio.positions
        log.info("ORDER", o.status, o.symbol, o.filled == o.amount > 0, "600004.XSHG" in p, "600004.SS" in p, p["600004.XSHG"].amount == p["600004.SS"].amount == o.filled, p["600004.SS"].enable_amount)
'''
PT_MINUTE = '''
def initialize(context):
    g.some = ["600004.SS", "000005.SZ"]
    run_daily(context, enter, time="14:50")
    run_interval(context, count, 3)
def before_trading_start(context, data): g.seen, g.bars = 0, 0
def count(context): g.seen += 1
def enter(context):
    a = get_history(3, "1d", ["open", "close"], g.some, include=True)
    b = get_history(3, "1d", ["open", "close"], g.some, include=False, is_dict=True)
    x, y = a[a["code"] == g.some[0]], b[g.some[0]]
    s = get_snapshot(g.some)[g.some[0]]
    log.info("SHAPE", list(a.columns), len(a), list(b) == g.some, y.dtype.names, int(x.index[-2].strftime("%Y%m%d")) == int(y["datetime"][-1]), x["close"].iloc[-2] == y["close"][-1], abs(x["close"].iloc[-1] - s["last_px"]) < 1e-3, check_limit(g.some[0])[g.some[0]])
    if s["last_px"] > y["close"][-1] and not get_position(g.some[0]).amount: order_value(g.some[0], 100000, s["last_px"] * 1.01)
    elif s["last_px"] <= y["close"][-1] and get_position(g.some[0]).enable_amount: order_target(g.some[0], 0)
def handle_data(context, data): g.bars += 1
def after_trading_end(context, data): log.info("CALLS", g.bars, g.seen)
'''
LATER = '''
from mindgo_api import *
def init(context): pass
def handle_bar(context, bar_dict):
    n = len(history("600004.SH", ["close"], 262, "1d"))
    if n < 262: raise ValueError(f"only {n} days")
    log.info("FIRST", get_datetime().date())
'''
with ThreadPoolExecutor(6) as pool:
    jobs = {n: pool.submit(run, *a, **k) for n, (a, k) in {
        "cross": ((CROSS,), {}), "cross_cut": ((CROSS,), {"bars": "cut"}), "t1": ((T_PLUS,), {}), "months": ((MONTHLY,), {}), "seen": ((SEEN,), {}), "limit": ((LIMIT,), {}), "caps": ((CAPS,), {}), "rice": ((RICE,), {}), "gold": ((GOLD,), {}), "qmt": ((QMT,), {}), "mind": ((MIND,), {}),
        "wizard": ((WIZARD,), {}), "later": ((LATER,), {}), "ptday": ((PT_DAY,), {}), "ptmin": ((PT_MINUTE,), {})}.items()}
R = {n: j.result() for n, j in jobs.items()}
BOARD = china.Board(HERE / "bars", HERE / "bars" / "daily.npz", 1e6, LEAD)


def market(code):
    c = BOARD.find(code)
    return c.market, c.scale


def result(name):
    return (R[name].get("results") or [{}])[0]


def close(a, b, tolerance=2e-6):
    return abs(a - b) <= tolerance * max(abs(a), abs(b), 1.0)


def stamp(d, k):
    a, b = SPANS[d]
    return int(a + 60 * k) if k <= 120 else int(b - (240 - k) * (60 if b - a > 20000 else 45))


# --- a crossing, trade by trade
name, scale = market("600000.XSHG")
cash, held, want, curve = 1e6, None, [], []
for d in range(LEAD, len(DAYS)):
    c, px = DAILY[name][d - 10:d, 3], minute(name, d, 230) / scale
    if held is None and c[-3:].mean() > c.mean():
        q = int(cash / px + 1e-6) // 100 * 100
        if q * px * 1.0003 > cash:
            q = int((cash - 5) / (px * 1.0003)) // 100 * 100
        cash, held = cash - q * px - max(5, q * px * 0.0003), (d, q, px)
    elif held is not None and c[-3:].mean() < c.mean():
        cash += held[1] * px - max(5, held[1] * px * 0.0013)
        want.append((stamp(held[0], 230), stamp(d, 230), held[1] / scale, held[2] * scale, px * scale))
        held = None
got = [tuple(t[:5]) for t in result("cross").get("trade_list", [])]
check("a crossing of averages, trade by trade", len(want) > 2 and len(got) == len(want) and all(close(a, b) for g, w in zip(got, want) for a, b in zip(g, w)), (got[:2], want[:2], R["cross"].get("error")))
early = [t for t in got if t[1] < SPANS[299][0]]
check("the same trades when the days after are others", early and early == [tuple(t[:5]) for t in result("cross_cut").get("trade_list", [])][:len(early)])

# --- what was bought today
lines = [x for x in R["t1"]["said"].splitlines() if "SOLD" in x]
check("a share bought today stays until tomorrow, gold is sold at once", len(lines) == len(DAYS) - LEAD and lines[0].count("None") == 1 and "518880" in lines[0] and "None" not in lines[1], lines[:2])

# --- weeks and months
months = [d for i, d in enumerate(DAYS) if i >= LEAD and d.month != DAYS[i - 1].month]
weeks = [d for i, d in enumerate(DAYS) if i >= LEAD and (i + 1 == len(DAYS) or DAYS[i + 1].isocalendar()[1] != d.isocalendar()[1])]
said = R["months"]["said"].split()
check("the first day of a month", [said[i + 1] for i, x in enumerate(said) if x == "MONTH"] == [str(d) for d in months])
check("the first day of a quarter", [said[i + 1] for i, x in enumerate(said) if x == "QUARTER"] == [str(d) for d in months if d.month % 3 == 1])
check("an argument with a value of its own keeps it on the plan", {said[i + 1] for i, x in enumerate(said) if x == "OWN"} == {"000300.XSHG"})
check("the last day of a week", [said[i + 1] for i, x in enumerate(said) if x == "WEEK"] == [str(d) for d in weeks])

# --- the day so far
name, scale = market("600002.XSHG")
good, n = True, 0
for line in R["seen"]["said"].splitlines():
    if line.startswith("SEEN"):
        w = line.split()
        d = next(i for i, x in enumerate(DAYS) if str(x) == w[1])
        m = MIN[name][d]
        hand = [m[0, 0], m[:60, 1].max(), m[59, 3], DAILY[name][d - 1, 3], m[55, 0], m[59, 3]]
        good, n = good and all(close(float(a) * scale, b, 1e-5) for a, b in zip(w[2:8], hand)) and w[9] == "10:30:00", n + 1
check("today as far as it has come, and the last five minutes", good and n == len(DAYS) - LEAD, R["seen"]["said"][:300])

# --- a limit
name, scale = market("600003.XSHG")
want, held = [], None
for d in range(LEAD, len(DAYS)):
    if held:
        want.append((held[0], stamp(d, 1), held[1], minute(name, d, 1)))
        held = None
    limit = minute(name, d, 30) / scale * 0.997
    for k in range(30, 240):
        i = k if k < 120 else k + 150 if SPANS[d][1] - SPANS[d][0] > 20000 else None
        if i is None:
            break
        o, low = MIN[name][d, i, 0] / scale, MIN[name][d, i, 2] / scale
        if low < limit:
            held = (stamp(d, k), min(o, limit) * scale)
            break
got = [(t[0], t[1], t[3], t[4]) for t in result("limit").get("trade_list", [])]
short = {str(DAYS[i]) for i in range(LEAD, len(DAYS)) if SPANS[i][1] - SPANS[i][0] < 20000}
on = lambda t: str(dt.datetime.fromtimestamp(t[0], dt.timezone.utc).date()) in short  # noqa: E731 - half days are stretched, reckoned elsewhere
got = [t for t in got if not on(t)]
check("a limit order waits for its price until the close", len(want) > 5 and len(got) == len(want) and all(close(a, b, 1e-5) for g, w in zip(got, want) for a, b in zip(g, w)), (len(got), len(want), got[:2], want[:2]))

# --- figures
same = {x for x in R["seen"]["said"].splitlines() if x.startswith("SAME")}
check("the days of the platform are of the class the program names, also where the clock is replaced", same == {"SAME True True False True"}, same)
caps = [x.split("] ") for x in R["caps"]["said"].splitlines() if x.startswith("CAPS")]
turn = {n: (DAILY[n][:, 3] * DAILY[n][:, 4]) for n in SHARES}
first = next(i for i, d in enumerate(DAYS) if i >= LEAD and d.month != DAYS[i - 1].month)
rank = sorted(SHARES, key=lambda n: -turn[n][first - 63:first].mean())[:3]
check("the largest companies by turnover", caps and caps[0][1].split() == rank and close(float(caps[0][0].split("[")[1].split(",")[0]), 140 * turn[rank[0]][first - 63:first].mean() / 5e8, 1e-4), (caps[:1], rank))
check("a figure of a balance sheet ends the run with its name", "pe_ratio" in str(R["caps"].get("error")) and R["caps"]["results"][0]["cut"] is True, R["caps"].get("error"))

# --- the other dialect
name, scale = market("600004.XSHG")
want, held = [], None
for d in range(LEAD, len(DAYS)):
    px = minute(name, d, 239)
    h = np.r_[DAILY[name][d - 9:d, 3], px]
    if held is None and px > h.mean():
        held = (stamp(d, 239), px)
    elif held and px < h.mean():
        want.append((held[0], stamp(d, 239), held[1], px))
        held = None
got = [(t[0], t[1], t[3], t[4]) for t in result("rice").get("trade_list", [])]
check("handle_bar a minute before the close, trade by trade", len(want) > 3 and len(got) == len(want) and all(close(a, b, 1e-5) for g, w in zip(got, want) for a, b in zip(g, w)), (len(got), len(want), got[:2], want[:2], R["rice"].get("error")))
check("the last bar of the history is the bar", "SAME True 10" in R["rice"]["said"] and "SAME False" not in R["rice"]["said"])
firsts = [d for i, d in enumerate(DAYS) if i >= LEAD and DAYS[i - 1].isocalendar()[1] != d.isocalendar()[1]]
check("a weekly task half an hour after the open", [x.split()[-2:] for x in R["rice"]["said"].splitlines() if "WEEKLY" in x] == [[str(d), "10:00:00"] for d in firsts])

# --- MyQuant and QMT
name, scale = market("600004.XSHG")


def crossing(k, days):
    """the crossing of a mean of 10 closes at minute k, today's price as the last of them when `days` is 1"""
    want, held = [], None
    for d in range(LEAD, len(DAYS)):
        px = minute(name, d, k)
        h = np.r_[DAILY[name][d - 9:d, 3], px]
        last = h[-days:].mean()
        if held is None and last > h.mean():
            held = (stamp(d, k), px)
        elif held and last < h.mean():
            want.append((held[0], stamp(d, k), held[1], px))
            held = None
    return want


for title, key, want in (("a scheduled function of MyQuant, trade by trade", "gold", crossing(220, 3)), ("handlebar of QMT, trade by trade", "qmt", crossing(239, 1))):
    got = [(t[0], t[1], t[3], t[4]) for t in result(key).get("trade_list", [])]
    check(title, len(want) > 3 and len(got) == len(want) and all(close(a, b, 1e-5) for g, w in zip(got, want) for a, b in zip(g, w)), (len(got), len(want), got[:2], want[:2], R[key].get("error"), R[key].get("run_error")))
said = R["gold"]["said"].splitlines()
check("bars of five minutes over the noon", {x for x in said if x.startswith("BAR")} == {"BAR 13:00 13:05 5"} and "DONE True" in said, {x for x in said if x.startswith("BAR")})
check("the state of an order is told", sum(x.startswith("ORDER 3 1") for x in said) in (len(result("gold")["trade_list"]), len(result("gold")["trade_list"]) + 1), [x for x in said if x.startswith("ORDER")][:4])
check("the two ways to the closes of QMT", "SAME True True 1d" in R["qmt"]["said"] and "False" not in R["qmt"]["said"], R["qmt"]["said"][:200])

said = R["qmt"]["said"].splitlines()
check("the computer's clock is the board's", "CLOCK True True True" in said and not any(x.startswith("CLOCK") and "False" in x for x in said), [x for x in said if x.startswith("CLOCK")][:2])
check("a share of Beijing and the chart's symbol", said.count("CHART 510300.SH") == 1 and said.count("BEIJING [('BJ', 100)]") > 9, [x for x in said if x.startswith(("CHART", "BEIJING"))][:4])
check("a timer of QMT", [x for x in said if x.startswith("TIMER")][:3] == [f"TIMER {d} {x}:30:00 {x}" for d, x in ((DAYS[LEAD], 10), (DAYS[LEAD], 13), (DAYS[LEAD + 1], 10))], [x for x in said if x.startswith("TIMER")][:4])

# --- SuperMind
want, held = [], None
for d in range(LEAD, len(DAYS)):
    px, h = minute(name, d, 0), DAILY[name][d - 10:d, 3]
    if held is None and h[-1] > h.mean():
        held = (stamp(d, 0), px)
    elif held and h[-1] <= h.mean():
        want.append((held[0], stamp(d, 0), held[1], px))
        held = None
got, said = [(t[0], t[1], t[3], t[4]) for t in result("mind").get("trade_list", [])], R["mind"]["said"].splitlines()
check("handle_bar of SuperMind at the open, trade by trade", len(want) > 3 and len(got) == len(want) and all(close(a, b, 1e-5) for g, w in zip(got, want) for a, b in zip(g, w)), (len(got), len(want), got[:2], want[:2], R["mind"].get("error"), R["mind"].get("run_error")))
check("its history ends with yesterday", any("DAY True 10 True" in x for x in said) and not any("DAY" in x and "False" in x for x in said), said[:4])
check("its orders are told", sum("ORDER" in x and "FILLED" in x and "True" in x for x in said) in (2 * len(want), 2 * len(want) + 1), [x for x in said if "ORDER" in x][:3])
check("its first day of a month", [x.split("MONTH ")[1][:19] for x in said if "MONTH" in x] == [f"{d} 09:30:00" for d in months], [x for x in said if "MONTH" in x][:3])
r = result("later")
check("a strategy that needs 262 days starts when they are there", "262" not in str(R["later"].get("run_error")) and R["later"].get("lead") == LEAD + 40 and "FIRST " + str(DAYS[LEAD + 40]) in R["later"]["said"], (R["later"].get("lead"), R["later"].get("run_error"), R["later"]["said"][:200]))

# --- the wizard's functions
name, scale = market("600004.XSHG")
other = market("600005.XSHG")[0]
said = R["wizard"]["said"].splitlines()
means = [f"MA {x[-3:].mean() > x[-10:].mean()} {x[-1] > x[-6]}" for x in (DAILY[name][:d, 3] for d in range(LEAD, len(DAYS)))]
check("the wizard's averages", [x for x in said if x.startswith("MA")] == means, (said[:3], means[:3], R["wizard"].get("run_error")))
sizes = [float(x.split()[1]) for x in said if x.startswith("SIZE")]
check("the wizard's sizes", len(sizes) > 0 and all(0.37 < x <= 0.4005 for x in sizes), sizes[:4])
stops = [(t[1], t[4] / t[3] - 1) for t in result("wizard").get("trade_list", [])]
check("the wizard's stop", len(stops) > 1 and all(x <= -0.0099 for _, x in stops) and {dt.datetime.fromtimestamp(s, dt.timezone.utc).minute for s, _ in stops} == {0}, stops[:3])
first = next(i for i, d in enumerate(DAYS) if i >= LEAD and d.day < 5)
x = np.array([DAILY[n][first - 61:first, 3] for n in (name, other)])
v = np.linalg.solve(np.cov(x[:, 1:] / x[:, :-1] - 1), np.ones(2))
got = [float(w) for w in next(x for x in said if x.startswith("WEIGHT")).split()[1:]]
check("weights of the least variance", all(abs(a - b) < 2e-3 for a, b in zip(got, v / v.sum())), (got, v / v.sum()))

# --- PTrade
def turns(k, wish):
    want, held = [], None
    for d in range(LEAD, len(DAYS)):
        px, up = minute(name, d, k), wish(d)
        if held is None and up:
            held = (stamp(d, k), px)
        elif held and not up:
            want.append((held[0], stamp(d, k), held[1], px))
            held = None
    return want


past = lambda d: DAILY[name][d - 10:d, 3]  # noqa: E731
for title, key, want in (("handle_data of PTrade at the close, trade by trade", "ptday", turns(240, lambda d: past(d)[-1] > past(d).mean())),
                         ("run_daily of PTrade, trade by trade", "ptmin", turns(230, lambda d: minute(name, d, 230) > DAILY[name][d - 1, 3]))):
    got = [(t[0], t[1], t[3], t[4]) for t in result(key).get("trade_list", [])]
    check(title, len(want) > 3 and len(got) == len(want) and all(close(a, b, 1e-5) for g, w in zip(got, want) for a, b in zip(g, w)), (len(got), len(want), got[:2], want[:2], R[key].get("error"), R[key].get("run_error"), R[key]["said"][:300]))
said = [x.split(" PAST ")[1] for x in R["ptday"]["said"].splitlines() if " PAST " in x]
check("its history ends with yesterday, its data with today", len(said) == len(DAYS) - LEAD and all(abs(float(x.split()[3]) - DAILY[name][LEAD + i, 3] / DAILY[name][LEAD + i - 1, 3]) < 2e-5 and x.startswith("True 10 15:00") for i, x in enumerate(said)), said[:3])
said = [x.split(" ORDER ")[1] for x in R["ptday"]["said"].splitlines() if " ORDER " in x]
check("its orders and positions", len(said) > 3 and set(said) == {"8 600004.XSHG True True True True 0"}, said[:3])
said = [x.split(" SHAPE ")[1] for x in R["ptmin"]["said"].splitlines() if " SHAPE " in x]
check("the shapes of its history", len(said) == len(DAYS) - LEAD and {x.rsplit(" ", 1)[0] for x in said} == {"['code', 'open', 'close'] 6 True ('datetime', 'open', 'close') True True True"}, said[:3])
check("every minute and every interval", {x.split(" CALLS ")[1] for x in R["ptmin"]["said"].splitlines() if " CALLS " in x} == {"240 240"}, R["ptmin"]["said"][-200:])

# --- the shared file of minutes
file = HERE / "minutes.npy"
subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_china.py"), "--prepare-minutes", str(file), "--bars", str(HERE / "bars"), "--daily", str(HERE / "bars" / "daily.npz")], check=True, capture_output=True)
again = run(CROSS, "--minutes", str(file))
check("the same trades from the shared file of minutes", again.get("results") and again["results"][0]["trade_list"] == result("cross").get("trade_list"))

print("FAILED: " + ", ".join(bad) if bad else "all good")
sys.exit(1 if bad else 0)
