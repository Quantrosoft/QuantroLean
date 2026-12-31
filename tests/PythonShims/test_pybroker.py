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
"""Checks of the PyBroker layer (quantrolean_shims/pybroker_names.py, run_pybroker.py) on bars made up here: each run against the same
rule reckoned bar by bar in plain Python, and against the same bars cut short.

  python tests/PythonShims/test_pybroker.py"""
import json
import math
import os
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

from quantrolean_shims import pybroker_names as pb  # noqa: E402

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
    o = np.r_[100.0, c[:-1]] * np.exp(dice.normal(0, 0.006, len(DAYS)))
    FRAMES[k] = pd.DataFrame({"date": DAYS, "symbol": k, "open": o, "high": np.maximum(o, c) * 1.004, "low": np.minimum(o, c) * 0.996, "close": c, "volume": 1000.0})
A = FRAMES["AAA"]
UNTIL = [None]
pb.SOURCE[0], pb.MAX_RUNS[0] = lambda name, timeframe="": FRAMES[name].iloc[:UNTIL[0]], 1000
AT = [int(d.timestamp()) for d in DAYS]


def run(fn, symbols="AAA", indicators=None, models=None, cash=100000, hooks=(), windows=None, **config):
    s = pb.Strategy(pb.YFinance(), "2010-01-01", "2030-01-01", pb.StrategyConfig(initial_cash=cash, **config))
    s.add_execution(fn, symbols, indicators=indicators, models=models)
    for name, value in hooks:
        getattr(s, name)(value) if not isinstance(value, dict) else getattr(s, name)(**value)
    res = s.walkforward(windows=windows, train_size=0.5) if windows else s.backtest()
    return res, pb.RUNS[-1]


def same(fills, want):
    return len(fills) == len(want) and all(a[1] == b[0] and abs(a[2] - b[1]) < 1e-9 and abs(a[3] - b[2]) < 1e-9 for a, b in zip(fills, want))


# --- signals, orders, money
pb.indicator("fast", lambda d, n: pb.sumv(d.close, n) / n, n=10)
pb.indicator("slow", lambda d, n: pb.sumv(d.close, n) / n, n=30)


def cross(ctx):
    if ctx.bars < 30:
        return
    up = ctx.indicator("fast")[-1] > ctx.indicator("slow")[-1]
    if up and not ctx.long_pos():
        ctx.buy_shares = ctx.calc_target_shares(0.5)
    elif not up and ctx.long_pos():
        ctx.sell_all_shares()


def cross_by_hand(cut=None):
    f = A.iloc[:cut]
    c, o, cash, held, out, curve, wait = f["close"].to_numpy(), f["open"].to_numpy(), 100000.0, 0, [], [], 0
    for i in range(len(f)):
        if wait:
            out.append((AT[i], wait, o[i]))
            cash, held, wait = cash - wait * o[i], held + wait, 0
        value = cash + held * c[i]
        curve.append(value)
        if i >= 29 and i < len(f) - 1:
            up = c[i - 9:i + 1].mean() > c[i - 29:i + 1].mean()
            wait = int(0.5 * value / c[i]) if up and not held else -held if not up and held else 0
    return out, curve


res, r = run(cross, indicators=[pb.INDICATORS["fast"], pb.INDICATORS["slow"]])
want, curve = cross_by_hand()
check("a crossing of averages, order by order", same(r.fills, want), (r.fills[:3], want[:3]))
check("its equity at every bar", np.allclose(r.values_, curve), (r.values_[-1], curve[-1]))
check("the worst inside a bar", all(w <= v + 1e-9 for w, v in zip(r.worst, r.values_)))
high = np.maximum.accumulate(curve)
check("the metrics name the drawdown", abs(res.metrics.max_drawdown - np.min(np.array(curve) - high)) < 1e-6 and float(res.metrics_df.set_index("name")["value"]["trade_count"]) == len(res.trades), res.metrics.max_drawdown)
check("prices nobody named are opens", r.asked == {"nobody": len(want)}, r.asked)
for n in (200, 451):
    UNTIL[0] = n
    _, part = run(cross, indicators=["fast", "slow"])
    check(f"the same orders on {n} bars", part.fills == [f for f in r.fills if f[1] <= AT[n - 1]] and same(part.fills, cross_by_hand(n)[0]))
UNTIL[0] = None

# --- an indicator that knows the bars after it
pb.indicator("centred", lambda d: pd.Series(d.close).rolling(5, center=True, min_periods=1).mean().to_numpy())


def peek(ctx):
    if ctx.indicator("centred")[-1] > ctx.close[-1] and not ctx.long_pos():
        ctx.buy_shares, ctx.hold_bars = 10, 2


_, r = run(peek, indicators="centred")
c = A["close"].to_numpy()
known = [c[max(0, i - 2):i + 1].mean() for i in range(len(c))]
want, i = [], 1
while i < len(c) - 1:
    if known[i] > c[i]:
        want.append((AT[i + 1], 10, A["open"][i + 1]))
        if i + 3 < len(c):
            want.append((AT[i + 3], -10, A["open"][i + 3]))
        i += 3
    else:
        i += 1
check("an indicator is told only what was known, and named", r.saw_ahead == ["centred"] and same(r.fills, want), (r.saw_ahead, r.fills[:4], want[:4]))


# --- stops and targets
def bracket(ctx):
    if not ctx.long_pos() and not ctx.short_pos() and ctx.bars % 7 == 0:
        ctx.stop_loss_pct, ctx.stop_profit_pct = 1.5, 2.5
        if ctx.bars % 2:
            ctx.buy_shares = 100
        else:
            ctx.sell_shares = 100


def bracket_by_hand():
    o, h, lo = (A[k].to_numpy() for k in ("open", "high", "low"))
    out, pos, wait = [], None, 0
    for i in range(len(A)):
        if wait:
            pos = (wait, o[i], i)
            out.append((AT[i], 100 * wait, o[i]))
            wait = 0
        if pos:
            side, px, first = pos
            stop, goal = px * (1 - side * 0.015), px * (1 + side * 0.025)
            if (lo[i] <= stop if side > 0 else h[i] >= stop):
                out.append((AT[i], -100 * side, stop if i == first or (o[i] > stop) == (side > 0) else o[i]))
                pos = None
            elif (h[i] >= goal if side > 0 else lo[i] <= goal):
                out.append((AT[i], -100 * side, goal if i == first or (o[i] < goal) == (side > 0) else o[i]))
                pos = None
        if not pos and (i + 1) % 7 == 0 and i < len(A) - 1:
            wait = 1 if (i + 1) % 2 else -1
    return out


_, r = run(bracket)
want = bracket_by_hand()
check("stop and target, long and short", same(r.fills, want) and len(want) > 100, (r.fills[:4], want[:4]))


def trail(ctx):
    if not ctx.long_pos():
        ctx.buy_shares, ctx.stop_trailing_pct = 10, 3


_, r = run(trail)
o, h, lo, out, pos, best, wait = *(A[k].to_numpy() for k in ("open", "high", "low")), [], None, None, False
for i in range(len(A)):
    if wait:
        pos = best = o[i]
        first, wait = i, False
        out.append((AT[i], 10, o[i]))
    if pos:
        stop = best * 0.97
        if lo[i] <= stop:
            out.append((AT[i], -10, stop if i == first or o[i] > stop else o[i]))
            pos = None
        best = max(best, h[i])
    wait = pos is None and i < len(A) - 1
check("a stop that trails the highest price of the bars before", same(r.fills, out) and len(out) > 20, (r.fills[:4], out[:4]))


# --- prices of the script's own
def limits(ctx):
    if not ctx.long_pos():
        ctx.buy_shares, ctx.buy_limit_price = 10, ctx.close[-1] * 0.99
    else:
        ctx.sell_all_shares()
        ctx.sell_fill_price = pb.PriceType.CLOSE


_, r = run(limits)
want, i, c = [], 0, A["close"].to_numpy()
while i < len(A) - 1:
    limit = c[i] * 0.99
    if lo[i + 1] <= limit:
        want.append((AT[i + 1], 10, min(o[i + 1], limit)))
        if i + 2 < len(A):
            want.append((AT[i + 2], -10, c[i + 2]))
        i += 2
    else:
        i += 1
check("limit orders and a close", same(r.fills, want) and len(want) > 50, (r.fills[:4], want[:4]))


def trigger(ctx):
    """a buy stop at the last high as a program writes it: a function that is shown the bar, and a limit that turns down what was not reached"""
    level = float(ctx.high[-1])
    if ctx.long_pos():
        ctx.sell_all_shares()
        return
    ctx.buy_shares, ctx.buy_limit_price = 10, 1e10
    ctx.buy_fill_price = lambda symbol, bar: max(level, bar.open[-1]) if bar.high[-1] >= level else 1e11


_, r = run(trigger)
want, i = [], 0
while i < len(A) - 1:
    if h[i + 1] >= h[i]:
        want.append((AT[i + 1], 10, max(h[i], o[i + 1])))
        if i + 2 < len(A):
            want.append((AT[i + 2], -10, o[i + 2]))
        i += 2
    else:
        i += 1
check("a price beyond its limit does not fill", same(r.fills, want) and set(r.asked) == {"a function", "nobody"}, (r.fills[:4], want[:4], r.asked))


# --- several symbols
def ranked(ctx):
    ctx.score = ctx.close[-1] / ctx.close[-21] - 1 if ctx.bars > 20 else None
    if ctx.bars > 20 and not ctx.long_pos():
        ctx.buy_shares, ctx.hold_bars = 10, 5


names, C, O = list(FRAMES), {k: f["close"].to_numpy() for k, f in FRAMES.items()}, {k: f["open"].to_numpy() for k, f in FRAMES.items()}
_, r = run(ranked, symbols=names, max_long_positions=1)
want, i, best = [], 20, None
while i < len(DAYS) - 1:
    best = max([k for k in names if k != best], key=lambda k: C[k][i] / C[k][i - 20])       # the one still held asks for nothing
    want.append((best, AT[i + 1], 10, O[best][i + 1]))
    if i + 6 < len(DAYS):
        want.append((best, AT[i + 6], -10, O[best][i + 6]))
    i += 5          # the bar before the exit has asked for the next one
check("one position, the best score first", [f[:3] for f in r.fills[:9]] == [w[:3] for w in want[:9]], (r.fills[:5], want[:5]))


def strength(ctx):
    ctx.long_score = ctx.close[-1] / ctx.close[-61] - 1 if ctx.bars > 60 else float("nan")


_, r = run(strength, symbols=names, hooks=[("set_max_long_positions", 1), ("enable_rotation", {"worst_rank_held": 1})])
held, want = None, []
for i in range(60, len(DAYS) - 1):
    best = max(names, key=lambda k: C[k][i] / C[k][i - 60])
    if best != held:
        want += [(held, AT[i + 1], "out")] if held else []
        want.append((best, AT[i + 1], "in"))
        held = best
check("a rotation into the strongest", [(f[0], f[1], "in" if f[2] > 0 else "out") for f in r.fills] == want, (r.fills[:4], want[:4]))


def halves(sizes):
    for s in sizes.signals("buy"):
        sizes.set_shares(s, 7)


_, r = run(ranked, symbols=names, hooks=[("set_pos_size_handler", halves)])
check("sizes from a handler", {abs(f[2]) for f in r.fills} == {7.0}, r.fills[:3])
first = []


def before(ctxs):
    first[:] = [max(ctxs, key=lambda k: ctxs[k].close[-1] / ctxs[k].close[-61]) if all(c.bars > 60 for c in ctxs.values()) else None, len(ctxs)]


def chosen(ctx):
    if ctx.symbol == first[0] and not ctx.long_pos():
        ctx.buy_shares = 10
    elif ctx.symbol != first[0] and ctx.long_pos():
        ctx.sell_all_shares()


_, r = run(chosen, symbols=names, hooks=[("set_before_exec", before)])
held, want = None, []
for i in range(60, len(DAYS) - 1):
    best = max(names, key=lambda k: C[k][i] / C[k][i - 60])
    if best != held:
        want += [(held, AT[i + 1], -10)] if held else []
        want.append((best, AT[i + 1], 10))
        held = best
check("a function before the others sees every symbol", first[1] == len(names) and sorted(f[:3] for f in r.fills) == sorted(want), (r.fills[:4], want[:4]))

# --- a model learns before it is asked
seen = []


class Mean:
    def predict(self, x):
        return x["fast"].to_numpy() * 0 + 1.0


def train(symbol, train_data, test_data):
    seen.append((train_data["date"].max(), test_data["date"].min(), test_data["date"].max(), len(train_data)))
    return Mean(), ["fast"]


def follow(ctx):
    seen_at.append((ctx.dt, len(ctx.preds("mean")), ctx.preds("mean")[-1]))
    if ctx.preds("mean")[-1] > 0 and not ctx.long_pos():
        ctx.buy_shares, ctx.hold_bars = 1, 10


seen_at = []
m = pb.model("mean", train, indicators=[pb.INDICATORS["fast"]])
_, r = run(follow, models=m, windows=3)
check("a model is trained on the bars before its window", len(seen) == 3 and all(a < b <= c_ for a, b, c_, _ in seen) and seen[0][2] < seen[1][1] and min(n for *_, n in seen) > 100, seen)
many = []


def train_all(symbols, train_data, test_data):
    many.append((sorted(symbols), sorted(set(train_data["symbol"])), sorted(set(test_data["symbol"])), train_data["date"].max() < test_data["date"].min()))
    return Mean(), ["fast"]


kept = list(seen_at)
_, r_all = run(follow, symbols=names, models=pb.model("mean", train_all, indicators=[pb.INDICATORS["fast"]], pooled=True), windows=2)
check("a pooled model is trained once for all symbols", many == [(sorted(names), sorted(names), sorted(names), True)] * 2 and {f[0] for f in r_all.fills} == set(names), (many, r_all.fills[:3]))
seen_at = kept
d = pb.YFinance().query(["AAA"], "2010-01-01", "2030-01-01")
check("the adjusted close", list(d["adj_close"]) == list(d["close"]) and "adj_close" in pb.CUSTOM)
pb.unregister_columns("adj_close")
check("only the windows are traded", seen_at[0][0] == seen[0][1].to_pydatetime() and all(p == 1.0 for _, _, p in seen_at) and r.fills[0][1] > int(seen[0][0].timestamp()), seen_at[:2])

# --- vectors
x = pd.Series(A["close"])
check("vectors", all(np.allclose(a, b, equal_nan=True) for a, b in ((pb.highv(x, 7), x.rolling(7).max()), (pb.lowv(x, 7), x.rolling(7).min()), (pb.sumv(x, 7), x.rolling(7).sum()), (pb.returnv(x, 3), x.pct_change(3)))))
z = np.log(A[["high", "low", "close"]])
tr = np.maximum(z["high"], z["close"].shift()) - np.minimum(z["low"], z["close"].shift())
u = (z["close"] - z["close"].rolling(20).mean().shift()) / (tr.rolling(14).mean() * 21 ** 0.5)
got = pb.close_minus_ma("cmma", 20, 14)(A)
check("close minus average", np.allclose(got.to_numpy()[40:], [100 * 0.5 * (1 + math.erf(v / 2 ** 0.5)) - 50 for v in u[40:]]), got.tolist()[-2:])

# --- the worker
tmp = Path(tempfile.mkdtemp())
(tmp / "bars").mkdir()
for market, name, k in (("SPY", "AAA", 1), ("US500", "BBB", 60), ("TLT", "CCC", 1)):
    f = FRAMES[name]
    np.savez(tmp / "bars" / f"{market}_1d.npz", time=pd.DatetimeIndex(f["date"]).as_unit("s").asi8, o=k * f["open"], h=k * f["high"], l=k * f["low"], c=k * f["close"], v=f["volume"])


def work(text, *more):
    d = Path(tempfile.mkdtemp(dir=tmp))
    (d / "a.py").write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_pybroker.py"), "--file", str(d / "a.py"), "--run-dir", str(d / "out"), "--bars", str(tmp / "bars"), "--trades", "--equity", *more],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    f = d / "out" / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": "none", "results": [], "stderr": p.stderr[-800:]}


HEAD = """
import numpy as np, pandas as pd, pybroker
from pybroker import Strategy, StrategyConfig, YFinance, ExecContext
def cross(ctx):
    if ctx.bars < 30: return
    up = ctx.close[-10:].mean() > ctx.close[-30:].mean()
    if up and not ctx.long_pos(): ctx.buy_shares = ctx.calc_target_shares(0.5)
    elif not up and ctx.long_pos(): ctx.sell_all_shares()
"""
r = work(HEAD + """
s = Strategy(YFinance(), '1/1/2022', '1/1/2023', StrategyConfig(initial_cash=100_000))
s.add_execution(cross, ['SPY'])
print(s.backtest().metrics_df)
""", "--markets", "SPY,US500")
want = cross_by_hand()[0]
t = r["results"][0]["trade_list"]
check("a script, all bars", r["status"] == "ok" and r["results"][0]["symbol"] == "SPY" and len(t) == len(want) // 2 and abs(t[0][3] - want[0][2]) < 1e-6 and t[0][2] == want[0][1], (r.get("main_error"), t[:1], want[:2]))
q = r["results"][1]
check("then on every market, a dear one as a share", q["symbol"] == "US500" and q["price_scale"] == {"SPY": 10.0 ** round(math.log10(q["price_scale"]["SPY"]))} and q["trade_list"][0][3] > 5000 and q["trade_list"][0][2] < 10, q["trade_list"][:1])
r = work("from __future__ import annotations\nfrom dataclasses import dataclass\nfrom typing import Literal" + HEAD + """
@dataclass(frozen=True)
class Spec:
    fast_window: int
    slow_window: int
@dataclass(frozen=True)
class Policy:
    timing: Literal['open', 'close']
def prepare_cross_data(data: pd.DataFrame, spec: Spec) -> pd.DataFrame:
    d = data.copy()
    d['quick'], d['lazy'] = d['close'].rolling(spec.fast_window).mean(), d['close'].rolling(spec.slow_window).mean()
    return d
def run_cross(data: pd.DataFrame, spec: Spec, policy: Policy):
    if data[['quick', 'lazy']].isna().any().any(): raise ValueError('not warm')
    pybroker.register_columns('quick', 'lazy')
    def go(ctx):
        if ctx.quick[-1] > ctx.lazy[-1] and not ctx.long_pos(): ctx.buy_shares = 1
        elif ctx.quick[-1] < ctx.lazy[-1] and ctx.long_pos(): ctx.sell_all_shares()
    s = Strategy(data, data['date'].min(), data['date'].max()); s.add_execution(go, data['symbol'].iloc[0])
    return s.backtest()
""")
quick, lazy, hand, held = x.rolling(20).mean().to_numpy(), x.rolling(100).mean().to_numpy(), [], False
for i in range(99, len(A) - 1):
    if (quick[i] > lazy[i]) != held:
        held = not held
        hand.append((AT[i + 1], o[i + 1]))
check("a function that wants prepared bars and settings", r["status"] == "ok" and r["called"]["prepared"] == ["prepare_cross_data"] and r["called"]["filled"] == {"fast_window": 20, "slow_window": 100, "timing": "open"} and np.allclose([y for q in r["results"][0]["trade_list"] for y in ((q[0], q[3]), (q[1], q[4]))], hand[:len(hand) // 2 * 2]),
      (r.get("called"), r.get("call_errors"), r["results"][0]["trade_list"][:2], hand[:4]))
r = work(HEAD + """
import yfinance as yf
df = yf.download('SPY', start='2015-01-01').reset_index().rename(columns=str.lower).assign(symbol='SPY')
s = Strategy(df, '1/1/2015', '1/1/2023'); s.add_execution(cross, 'SPY'); s.backtest()
""", "--markets", "US500,TLT")
check("a frame the script fetched, on every market", [(q["symbol"], q.get("own_prices")) for q in r["results"]] == [("SPY", None), ("US500", None), ("TLT", None)] and len({q["net"] for q in r["results"]}) == 3, [(q["symbol"], q["net"], q.get("own_prices")) for q in r["results"]])
# [ITS-MARKET] a price file of the author's: its ticker is the name of the file in every pass
r = work(HEAD + """
df = pd.read_pickle('testdata/daily_1.pkl')
s = Strategy(df, '1/1/2015', '1/1/2023'); s.add_execution(cross, sorted(df['symbol'].unique().tolist())); s.backtest()
""", "--markets", "US500,TLT")
check("the trades of a price file, on every market", len({q["symbol"] for q in r["results"]}) == len(r["results"]) > 1 and all({v[6] for v in q["trade_list"]} == {q["symbol"]} for q in r["results"]),
      (r.get("main_error"), [(q["symbol"], q["trades"], {v[6] for v in q.get("trade_list", [])}) for q in r["results"]]))
r = work(HEAD + """
import tushare
from pybroker.data import DataSource
class Mine(DataSource):
    def __init__(self, kind): super().__init__(); self.kind = kind
    def _fetch_data(self, symbols, start_date, end_date, timeframe, adjust): return tushare.pro_bar(list(symbols))
class Program:
    def __init__(self, engine): self.engine = engine; engine.register(self)
    def test_one(self, symbol):
        s = Strategy(Mine('.SZ'), '1/1/2022', '1/1/2023'); s.add_execution(cross, symbol)
        self.result = s.backtest(adjust='hfq')
""")
check("a method of a program, a vendor's data source", r["status"] == "ok" and r["called"]["function"] == "Program.test_one" and r["results"][0]["trades"] == len(want) // 2, (r.get("called"), r.get("call_errors"), r.get("main_error")))
r = work(HEAD + """
rng = np.random.default_rng(5); c = 50 * np.exp(np.cumsum(rng.normal(0, 0.02, 400)))
df = pd.DataFrame({'symbol': 'XYZ', 'date': pd.bdate_range('2021-01-01', periods=400), 'open': c, 'high': c * 1.01, 'low': c * 0.99, 'close': c, 'volume': 1.0})
s = Strategy(df, '1/1/2021', '1/1/2023'); s.add_execution(cross, 'XYZ'); s.backtest()
df['mine'] = 1.0
pybroker.register_columns('mine')
s = Strategy(df, '1/1/2021', '1/1/2023'); s.add_execution(cross, 'XYZ'); s.backtest()
""")
check("prices a script draws are replaced or marked", len(r["results"]) == 2 and r["results"][0]["bars"] == 700 and "own_prices" not in r["results"][0] and r["results"][1].get("own_prices") == ["XYZ"], [(q.get("bars"), q.get("own_prices")) for q in r["results"]])
print("all cases as measured" if not bad else f"{len(bad)} BAD: {bad}")
sys.stdout.flush()
os._exit(1 if bad else 0)
