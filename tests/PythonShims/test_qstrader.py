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
"""Checks of the QSTrader layer (quantrolean_shims/qstrader_names.py, run_qstrader.py) on bars made up here: each run against the same
rule reckoned bar by bar in plain Python, and against the same bars cut short.

  python tests/PythonShims/test_qstrader.py"""
import json
import os
import queue
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import qstrader_names as qt  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


DAYS = pd.bdate_range("2020-01-01", periods=700)
FRAMES = {}
for k, seed in (("AAA", 1), ("BBB", 2), ("CCC", 3)):
    dice = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(dice.normal(0.0003, 0.012, len(DAYS))))
    o = np.r_[100.0, c[:-1]] * np.exp(dice.normal(0, 0.004, len(DAYS)))
    FRAMES[k] = pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.004, "low": np.minimum(o, c) * 0.996, "close": c, "volume": 1000.0}, index=DAYS)
FRAMES["CCC"] = FRAMES["CCC"].iloc[90:]       # begins later
UNTIL = [None]


def source(name, seconds):
    f = FRAMES[name] if UNTIL[0] is None else FRAMES[name].iloc[:UNTIL[0]]
    return f.index.as_unit("s").asi8.tolist(), f.index.to_pydatetime().tolist(), *(f[k].tolist() for k in ("open", "high", "low", "close", "volume")), 1.0


qt.SOURCE[0], qt.MAX_RUNS[0] = source, 100


class Cross(qt.AbstractStrategy):
    def __init__(self, ticker, q, fast=10, slow=30):
        self.ticker, self.q, self.fast, self.slow, self.c, self.on = ticker, q, fast, slow, [], False

    def calculate_signals(self, event):
        if event.type == qt.EventType.BAR and event.ticker == self.ticker:
            self.c.append(event.adj_close_price / qt.PriceParser.PRICE_MULTIPLIER)
            if len(self.c) >= self.slow:
                up = np.mean(self.c[-self.fast:]) > np.mean(self.c[-self.slow:])
                if up != self.on:
                    self.q.put(qt.SignalEvent(self.ticker, "BOT" if up else "SLD", 70))
                    self.on = up


def by_hand(f, fast=10, slow=30):
    out, on, c = [], False, f["close"].to_numpy().round(7)
    for i in range(slow - 1, len(f) - 1):
        up = c[i - fast + 1:i + 1].mean() > c[i - slow + 1:i + 1].mean()
        if up != on:
            out.append((int(f.index[i + 1].timestamp()), 70 if up else -70, f["open"].iloc[i + 1]))
            on = up
    return out


def same(fills, want):
    return len(fills) == len(want) and all(a[1] == b[0] and a[2] == b[1] and abs(a[3] - b[2]) < 1e-6 for a, b in zip(fills, want))


# --- events
q = queue.Queue()
s = qt.TradingSession(None, Cross("AAA", q), ["AAA"], 100000.0, events_queue=q, position_sizer=qt.NaivePositionSizer())
res = s.start_trading()
run = qt.RUNS[-1]
want = by_hand(FRAMES["AAA"])
check("a crossing of averages, order by order", same(run.fills, want), (run.fills[:3], want[:3]))
cash, held, eq = 100000.0, 0, []
at = {w[0]: w for w in want}
for t, row in FRAMES["AAA"].iterrows():
    if int(t.timestamp()) in at:
        _, n, px = at[int(t.timestamp())]
        cash, held = cash - n * px, held + n
    eq.append(cash + held * row["close"])
check("its equity at every bar", len(eq) == len(run.values) and np.allclose(eq, run.values, atol=1e-2), (eq[-1], run.values[-1]))
check("the worst inside a bar", all(w <= v + 1e-9 for w, v in zip(run.worst, run.values)))
high = np.maximum.accumulate(eq)
check("the results name the drawdown", abs(res["max_drawdown_pct"] - np.max((high - eq) / high)) < 1e-6, res["max_drawdown_pct"])
for n in (200, 451):
    UNTIL[0] = n
    q = queue.Queue()
    qt.TradingSession(None, Cross("AAA", q), ["AAA"], 100000.0, events_queue=q, position_sizer=qt.NaivePositionSizer()).start_trading()
    end = int(DAYS[n - 1].timestamp())
    check(f"the same orders on {n} bars", qt.RUNS[-1].fills == [f for f in run.fills if f[1] <= end])
UNTIL[0] = None


class Both(qt.AbstractStrategy):
    """a signal for the second ticker, made of the first one's bar of the same day, which comes earlier in the queue"""

    def __init__(self, q):
        self.q, self.n = q, 0

    def calculate_signals(self, event):
        if event.ticker == "AAA":
            self.n += 1
            if self.n in (50, 80):
                self.q.put(qt.SignalEvent("BBB", "BOT" if self.n == 50 else "SLD", 10))


q = queue.Queue()
h = qt.BarPriceHandler("", q, ["AAA", "BBB"], start_date=DAYS[0], end_date=DAYS[-1])
p = qt.PortfolioHandler(qt.PriceParser.parse(5000.0), q, h, qt.NaivePositionSizer(), qt.ExampleRiskManager())
qt.Backtest(h, qt.Strategies(Both(q), qt.DisplayStrategy()), p, qt.IBSimulatedExecutionHandler(q, h, qt.ExampleCompliance(None)), qt.NaivePositionSizer(), qt.ExampleRiskManager(), qt.Statistics(None, p), 5000).simulate_trading()
f = FRAMES["BBB"]
check("an order for another market waits for its next day", same(qt.RUNS[-1].fills, [(int(DAYS[50].timestamp()), 10, f["open"].iloc[50]), (int(DAYS[80].timestamp()), -10, f["open"].iloc[80])]), qt.RUNS[-1].fills)
pnl = 10 * (f["open"].iloc[80] - f["open"].iloc[50])
check("money of a closed position", abs(qt.PriceParser.display(p.portfolio.cur_cash, 6) - 5000 - pnl) < 1e-5 and not p.portfolio.positions and abs(p.portfolio.realised_pnl / 1e7 - pnl) < 1e-5, (p.portfolio.cur_cash, pnl))

pos = qt.Position("SLD", "X", 100, 50, 0)
pos.transact_shares("BOT", 40, 45)
check("a position sold short", (pos.quantity, pos.avg_price, pos.net_total) == (-60, 50, 100 * 50 - 40 * 45), vars(pos))
pos.update_market_value(44, 44)
check("its open and closed result", pos.unrealised_pnl == 60 * 6 and pos.realised_pnl == 40 * 5, (pos.unrealised_pnl, pos.realised_pnl))

q = queue.Queue()
qt.TradingSession(None, qt.MonthlyLiquidateRebalanceStrategy(["AAA", "BBB"], q), ["AAA", "BBB"], 100000.0, events_queue=q, position_sizer=qt.LiquidateRebalancePositionSizer({"AAA": 0.6, "BBB": 0.4})).start_trading()
fills = qt.RUNS[-1].fills
ends = [d for d in DAYS if (d + pd.Timedelta(days=1)).month != d.month]
first = [x for x in fills if x[1] == fills[0][1]]
i = DAYS.get_loc(ends[0])
check("shares of the equity at a month's end", [x[2] for x in first] == [int(0.6 * 100000 / round(FRAMES["AAA"]["close"].iloc[i], 7)), int(0.4 * 100000 / round(FRAMES["BBB"]["close"].iloc[i], 7))], first)
check("everything is sold before it is bought again", len(fills) == 2 * (2 * len(ends) - 1) - (0 if ends[-1] != DAYS[-1] else 4), (len(fills), len(ends)))


# --- weights
def rebalance_by_hand(weights, dates, buffer, assets):
    cash, have, wait, out, curve = 1e6, dict.fromkeys(assets, 0), {}, [], []
    for d in DAYS:
        for a in list(wait):
            if d in FRAMES[a].index:
                n = wait.pop(a) - have[a]
                if n:
                    px = FRAMES[a].at[d, "open"]
                    cash, have[a] = cash - n * px, have[a] + n
                    out.append((a, int(d.timestamp()), n, px))
        value = cash + sum(n * FRAMES[a].at[d, "close"] for a, n in have.items() if n)
        curve.append(value)
        if d in dates:
            w = {a: x for a, x in weights(d).items() if d in FRAMES[a].index}
            total = sum(weights(d).values())
            wait.update({a: int((1 - buffer) * value * x / total / FRAMES[a].at[d, "close"]) for a, x in w.items()})
    return out, curve


def session(model, universe, **kw):
    kw = {"cash_buffer_percentage": 0.01, "long_only": True, "data_handler": qt.BacktestDataHandler(universe, [qt.CSVDailyBarDataSource("", qt.Equity)]), **kw}
    x = qt.BacktestTradingSession(pd.Timestamp("2003-09-30", tz="UTC"), pd.Timestamp("2019-12-31", tz="UTC"), universe, model, **kw)
    x.run()
    return x, qt.RUNS[-1]


def equal(a, b):
    return len(a) == len(b) and all(x[:3] == y[:3] and abs(x[3] - y[3]) < 1e-9 for x, y in zip(sorted(a, key=lambda x: (x[1], x[0])), sorted(b, key=lambda x: (x[1], x[0]))))


u = qt.StaticUniverse(["EQ:AAA", "EQ:BBB"])
x, run = session(qt.FixedSignalsAlphaModel({"EQ:AAA": 0.6, "EQ:BBB": 0.4}), u, rebalance="end_of_month")
month = [a for a, b in zip(DAYS, DAYS[1:]) if a.month != b.month]
want, curve = rebalance_by_hand(lambda d: {"AAA": 0.6, "BBB": 0.4}, month, 0.01, ["AAA", "BBB"])
check("60/40 at the end of every month", equal(run.fills, want), (run.fills[:3], want[:3]))
check("its equity curve", np.allclose(x.get_equity_curve()["Equity"], curve), (x.get_equity_curve().tail(1), curve[-1]))
_, run = session(qt.SingleSignalAlphaModel(u), u, rebalance="weekly", rebalance_weekday="FRI")
want, _ = rebalance_by_hand(lambda d: {"AAA": 1, "BBB": 1}, [d for d in DAYS if d.weekday() == 4], 0.01, ["AAA", "BBB"])
check("equal weights every Friday", equal(run.fills, want), (run.fills[:3], want[:3]))
_, run = session(qt.FixedSignalsAlphaModel({"EQ:AAA": 1.0}), qt.StaticUniverse(["EQ:AAA"]), rebalance="buy_and_hold")
check("buy and hold", [f[1] for f in run.fills] == [int(DAYS[1].timestamp())], run.fills)
_, run = session(qt.FixedSignalsAlphaModel({"EQ:AAA": 1.0, "EQ:BBB": -1.0}), u, rebalance="daily", long_only=False, gross_leverage=2.0)
a, b = FRAMES["AAA"]["close"].iloc[0], FRAMES["BBB"]["close"].iloc[0]
check("long and short with leverage", [f[2] for f in run.fills[:2]] == [int(1e6 / a), -int(1e6 / b)], run.fills[:2])
try:
    session(qt.FixedSignalsAlphaModel({"EQ:AAA": -1.0}), qt.StaticUniverse(["EQ:AAA"]), rebalance="daily")
    check("a negative weight in a long-only session", False)
except ValueError:
    check("a negative weight in a long-only session", True)


class Top(qt.AlphaModel):
    """the asset with the best return over 20 days, after 20 days"""

    def __init__(self, signals, universe):
        self.signals, self.universe = signals, universe

    def __call__(self, dt):
        names = self.universe.get_assets(dt)
        w = dict.fromkeys(names, 0.0)
        if self.signals.warmup >= 21:
            w[max(names, key=lambda a: self.signals["momentum"](a, 20))] = 1.0
        return w


late = qt.DynamicUniverse({"EQ:AAA": pd.Timestamp("2019-01-01", tz="UTC"), "EQ:BBB": pd.Timestamp("2019-01-01", tz="UTC"), "EQ:CCC": pd.Timestamp(DAYS[150], tz="UTC")})


def top(d):
    i, names = DAYS.get_loc(d), ["AAA", "BBB"] + (["CCC"] if d >= DAYS[150] else [])
    if i < 20:
        return dict.fromkeys(names, 0.0)

    def ret(a):
        since = DAYS[150] if a == "CCC" else DAYS[0]
        c = FRAMES[a]["close"][max(since, DAYS[i - 20]):d]
        return c.iloc[-1] / c.iloc[0] - 1 if len(c) > 1 else 0.0
    best = max(names, key=ret)
    return {a: float(a == best) for a in names}


def top_run():
    data = qt.BacktestDataHandler(late, [])
    sig = qt.SignalsCollection({"momentum": qt.MomentumSignal(pd.Timestamp("2003-09-30", tz="UTC"), late, lookbacks=[20])}, data)
    return session(Top(sig, late), late, rebalance="end_of_month", signals=sig, data_handler=data, burn_in_dt=pd.Timestamp("2003-10-20", tz="UTC"))


_, run = top_run()
hand, cash, have, wait = [], 1e6, dict.fromkeys(FRAMES, 0), {}
for d in DAYS:
    for a in list(wait):
        if d in FRAMES[a].index:
            n, px = wait.pop(a) - have[a], FRAMES[a]["open"].get(d)
            if n:
                cash, have[a] = cash - n * px, have[a] + n
                hand.append((a, int(d.timestamp()), n, px))
    value = cash + sum(n * FRAMES[a].at[d, "close"] for a, n in have.items() if n)
    if d in month and d >= DAYS[0] + pd.Timedelta(days=20):
        w = top(d)
        wait = {a: int(0.99 * value * x / FRAMES[a].at[d, "close"]) if sum(w.values()) else 0 for a, x in {**{a: 0.0 for a, n in have.items() if n}, **w}.items()}
check("the strongest of three, one of them listed later", equal(run.fills, hand), (run.fills[:4], hand[:4]))
UNTIL[0] = 400
_, part = top_run()
UNTIL[0] = None
end = int(DAYS[399].timestamp())
check("the same orders on 400 bars", [f for f in part.fills if f[0] != "CCC" and f[1] <= end][:8] == [f for f in run.fills if f[0] != "CCC" and f[1] <= end][:8], (part.fills[:3], run.fills[:3]))


class Peek(qt.AlphaModel):
    def __init__(self, data):
        self.data, self.seen = data, []

    def __call__(self, dt):
        f = self.data.get_assets_historical_range_close_price(dt - pd.Timedelta(days=30), dt + pd.Timedelta(days=30), ["EQ:AAA"])
        self.seen.append((dt, f.index[-1], self.data.get_asset_latest_mid_price(dt + pd.Timedelta(days=9), "EQ:AAA")))
        return {"EQ:AAA": 1.0}


data = qt.BacktestDataHandler(u, [])
m = Peek(data)
session(m, qt.StaticUniverse(["EQ:AAA"]), rebalance="daily", data_handler=data)
check("no price later than the session's time", all(last == dt.normalize() and px == FRAMES["AAA"]["close"][dt.tz_localize(None).normalize()] for dt, last, px in m.seen), m.seen[:2])
v = qt.VolatilitySignal(None, qt.StaticUniverse(["X"]), [3])
sma = qt.SMASignal(None, qt.StaticUniverse(["X"]), [3])
for px in (10, 11, 12, 11, 13):
    v.append("X", px)
    sma.append("X", px)
check("average and deviation of a buffer", abs(sma("X", 3) - 12) < 1e-12 and abs(v("X", 3) - np.std([12 / 11 - 1, 11 / 12 - 1, 13 / 11 - 1]) * 252 ** 0.5) < 1e-12)

# --- the worker
tmp = Path(tempfile.mkdtemp())
(tmp / "bars").mkdir()
for market, name in (("SPY", "AAA"), ("US500", "BBB"), ("TLT", "CCC")):
    f = FRAMES[name] if market != "US500" else FRAMES[name] * 60
    np.savez(tmp / "bars" / f"{market}_1d.npz", time=f.index.as_unit("s").asi8, o=f["open"], h=f["high"], l=f["low"], c=f["close"], v=f["volume"])


def work(text, *more, name="a.py"):
    d = Path(tempfile.mkdtemp(dir=tmp))
    (d / name).write_text(text, encoding="utf-8")
    r = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_qstrader.py"), "--file", str(d / name), "--run-dir", str(d / "out"), "--bars", str(tmp / "bars"), "--trades", "--equity",
                        *more], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    f = d / "out" / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": "none", "results": [], "stderr": r.stderr[-800:]}


CLASS = """
import numpy as np
from qstrader.event import SignalEvent, EventType
from qstrader.strategy.base import AbstractStrategy
class Cross(AbstractStrategy):
    def __init__(self, ticker, events_queue, short_window=10, long_window=30, base_quantity=70):
        self.t, self.q, self.a, self.b, self.n, self.c, self.on = ticker, events_queue, short_window, long_window, base_quantity, [], False
    def calculate_signals(self, event):
        if event.type == EventType.BAR and event.ticker == self.t:
            self.c.append(event.adj_close_price)
            if len(self.c) >= self.b:
                up = np.mean(self.c[-self.a:]) > np.mean(self.c[-self.b:])
                if up != self.on:
                    self.q.put(SignalEvent(self.t, 'BOT' if up else 'SLD', self.n))
                    self.on = up
"""
want = by_hand(FRAMES["AAA"])
x = work(CLASS, "--markets", "SPY,US500")
r = x["results"]
check("a class alone is built and run", x["status"] == "ok" and r[0]["symbol"] == "SPY" and r[0]["trades"] == len(want) // 2, x)
check("then on every market", [q["symbol"] for q in r] == ["SPY", "US500"] and r[1]["trades"] == len(by_hand(FRAMES["BBB"])) // 2, [q.get("symbol") for q in r])
t = r[1]["trade_list"][0]
w = by_hand(FRAMES["BBB"])
check("a dear market is traded as a share, told at its own prices", r[1]["price_scale"] == {"US500": 100.0} and abs(t[3] - 60 * w[0][2]) < 1e-3 and abs(t[2] - 0.7) < 1e-9, (t, r[1]["price_scale"]))
SCRIPT = CLASS + """
import click, datetime
from qstrader import settings
from qstrader.compat import queue
from qstrader.trading_session import TradingSession
def run(config, testing, tickers, filename):
    q = queue.Queue()
    return TradingSession(config, Cross(tickers[0], q), tickers, 10000.0, datetime.datetime(2000, 1, 1), datetime.datetime(2014, 1, 1), q, title=['a pair of SPY/TLT']).start_trading(testing=testing)
"""
MAIN = """
@click.command()
@click.option('--config', default=settings.DEFAULT_CONFIG_FILENAME, help='Config filename')
@click.option('--testing/--no-testing', default=False)
@click.option('--tickers', default='SPY', help='Tickers (use comma)')
@click.option('--filename', default='')
def main(config, testing, tickers, filename):
    run(settings.from_file(config, testing), testing, tickers.split(','), filename)
if __name__ == '__main__':
    main()
"""
x = work(SCRIPT + MAIN)
check("a script with options, a pair in its words", x["status"] == "ok" and x["results"][0]["markets"] == {"SPY": "SPY", "TLT": "TLT"} and "main_error" not in x, x)
check("the usual sizer has its own quantity", x["results"][0]["trade_list"][0][2] == 100, x["results"][0]["trade_list"][:1])
x = work(SCRIPT)
check("a function nobody calls is called", x.get("called", {}).get("function") == "run" and x["results"][0]["trades"] > 5, x)
x = work("from qstrader.sentiment_handler.sentdex_sentiment_handler import SentdexSentimentHandler\nSentdexSentimentHandler('', 'a.csv', None)")
check("what is not there is refused by name", "sentiment" in x["main_error"]["msg"], x)
print("all cases as measured" if not bad else f"{len(bad)} BAD: {bad}")
sys.stdout.flush()
os._exit(1 if bad else 0)
