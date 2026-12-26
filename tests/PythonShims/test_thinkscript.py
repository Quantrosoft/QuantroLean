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
"""thinkScript: every function against a plain reckoning bar by bar, worked out for all bars at once and again as a value that hangs on the
position; a larger period as the day so far; no study knows a bar that has not come; orders and what they are filled at; the worker."""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
sys.path.insert(0, str(ROOT))
from quantrolean_shims import thinkscript as T  # noqa: E402

FAILS = []
nan = float("nan")


def check(name, ok, said=""):
    print("ok  " if ok else "FAIL", name, "" if ok else str(said)[:600])
    if not ok:
        FAILS.append(name)


def same(a, b, tol=1e-9):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a.shape == b.shape and bool(np.all((np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= tol * np.maximum(1, np.maximum(np.abs(a), np.abs(b))))))


def bars(n=900, seconds=3600, seed=4, start=1704153600):
    r = np.random.default_rng(seed)
    c = np.round(100 * np.exp(np.cumsum(r.normal(0, 0.006, n))), 2)
    o = np.round(np.concatenate([[100.0], c[:-1]]) + r.normal(0, 0.1, n), 2)
    h, low = np.round(np.maximum(o, c) + np.abs(r.normal(0, 0.3, n)), 2), np.round(np.minimum(o, c) - np.abs(r.normal(0, 0.3, n)), 2)
    return start + seconds * np.arange(n), o, h, low, c, np.round(r.uniform(50, 500, n))


def chart(b, seconds=3600, n=None, **more):
    return T.Chart(*(x[:n] for x in b), seconds, "US500", 0.25, None, **more)


def values(text, names, b, seconds=3600, n=None):
    p = T.Program(text)
    for x in names:
        p.need(p.main, x)
    r = T.Run(p, chart(b, seconds, n))
    return [r.flatten(r.spread(r.value(x))).full for x in names]


B = bars()
t, o, h, low, c, v = B
N = len(t)


def each(f, begin=0):
    return [f(i) if i >= begin else nan for i in range(N)]


def back(a, k):
    return [a[i - k] if i >= k else nan for i in range(N)]


def ema(a, n):
    out, s = [], nan
    for x in a:
        s = x if s != s else s + 2 / (n + 1) * (x - s)
        out.append(s)
    return out


def wilders(a, n):
    out, s, seen = [], nan, []
    for x in a:
        if x == x:
            seen.append(x)
            s = sum(seen) / n if len(seen) == n else s + (x - s) / n if len(seen) > n else nan
        out.append(s)
    return out


def line(a, i, n):
    return np.polyval(np.polyfit(np.arange(n), a[i - n + 1:i + 1], 1), n - 1)


def streak():
    out = []
    for i in range(N):
        was = out[-1] if out and i > 1 else 0.0
        out.append(nan if i < 1 else (was + 1 if was >= 1 else 1.0) if c[i] > c[i - 1] else (was - 1 if was <= -1 else -1.0) if c[i] < c[i - 1] else 0.0)
    return out


run = streak()
true = [nan] + [max(h[i], c[i - 1]) - min(low[i], c[i - 1]) for i in range(1, N)]
cum = np.cumsum(v)
WHAT = {        # the expression, a plain reckoning of it
    "Average(close, 10)": each(lambda i: sum(c[i - 9:i + 1]) / 10, 9),
    "Sum(volume, 3)": each(lambda i: v[i] + v[i - 1] + v[i - 2], 2),
    "Highest(high, 7)": each(lambda i: max(h[i - 6:i + 1]), 6),
    "Lowest(low[2], 7)": each(lambda i: min(low[i - 8:i - 1]), 8),
    "StDev(close, 12)": each(lambda i: math.sqrt(sum((x - sum(c[i - 11:i + 1]) / 12) ** 2 for x in c[i - 11:i + 1]) / 12), 11),
    "LinDev(close, 5)": each(lambda i: sum(abs(x - sum(c[i - 4:i + 1]) / 5) for x in c[i - 4:i + 1]) / 5, 4),
    "WMA(close, 4)": each(lambda i: (4 * c[i] + 3 * c[i - 1] + 2 * c[i - 2] + c[i - 3]) / 10, 3),
    "Inertia(close, 9)": each(lambda i: line(c, i, 9), 8),
    "ExpAverage(close, 9)": ema(c, 9),
    "WildersAverage(close, 9)": wilders(c, 9),
    "MovingAverage(AverageType.WILDERS, close, 6)": wilders(c, 6),
    "TrueRange(high, close, low)": true,
    "close crosses above open[3]": each(lambda i: float(c[i] > o[i - 3] and c[i - 1] <= o[i - 4]), 4),
    "Crosses(close, open[1], CrossingDirection.ANY)": each(lambda i: float(c[i] > o[i - 1] and c[i - 1] <= o[i - 2] or c[i] < o[i - 1] and c[i - 1] >= o[i - 2]), 2),
    "(close > open) within 3 bars": each(lambda i: float(any(c[i - k] > o[i - k] for k in range(3))), 2),
    "GetValue(close, 5)": back(c, 5),
    "GetMaxValueOffset(high, 6)": each(lambda i: float(min(range(6), key=lambda k: (-h[i - k], k))), 5),
    "Round(close / 3, 1)": [math.floor(x / 3 * 10 + 0.5) / 10 for x in c],
    "if close > open then high else if close < open then low else 0": [h[i] if c[i] > o[i] else low[i] if c[i] < o[i] else 0.0 for i in range(N)],
    "close between low[1] and high[1]": each(lambda i: float(low[i - 1] <= c[i] <= h[i - 1]), 1),
    "close is greater than close from 2 bars ago": each(lambda i: float(c[i] > c[i - 2]), 2),
    "HighestAll(high)": np.maximum.accumulate(h),
    "TotalSum(volume)": cum,
    "BarNumber() % 7": [(i + 1) % 7 for i in range(N)],
    "fold i = 0 to 5 with s = 0 do s + GetValue(close, i) * (i + 1)": each(lambda i: sum(c[i - k] * (k + 1) for k in range(5)), 4),
    "fold i = 0 to 9 with s = 0 while GetValue(close, i) > GetValue(open, i) do s + 1": each(lambda i: float(next((k for k in range(9) if i < k or not c[i - k] > o[i - k]), 9))),
    "Average(close, 10)[2] - Average(close[1], 10)[1]": [0.0 if i >= 11 else nan for i in range(N)],
    "!(close > open) or close > 1e9": [float(not c[i] > o[i]) for i in range(N)],
    "Max(open, close) - Min(open, close)": np.abs(o - c),
    "hlc3 * 3 - high": low + c,
}
HEAD = "input price = close;\n"
names = [f"x{i}" for i in range(len(WHAT))]
text = HEAD + "".join(f"def x{i} = {e};\n" for i, e in enumerate(WHAT))
for (e, want), got in zip(WHAT.items(), values(text, names, B)):
    check(e, same(got, want, 1e-8), [(i, got[i], want[i]) for i in range(N) if not same([got[i]], [want[i]], 1e-8)][:4])

# values that refer to themselves
own = values("""def run = CompoundValue(1, if close > close[1] then (if run[1] >= 1 then run[1] + 1 else 1) else if close < close[1] then (if run[1] <= -1 then run[1] - 1 else -1) else 0, 0);
def count = count[1] + 1; rec total = total[1] + volume; def held; if close > open { held = close; } else { held = held[1]; }
def trend = {default flat, up, down}; trend = if close > open then trend.up else if trend[1] == trend.up then trend.flat else trend.down;
def smooth = smooth[1] + (close - smooth[1]) / 5; def deep = deep[1] + deep[2] + 1;""", ["run", "count", "total", "held", "trend", "smooth", "deep"], B)
want, s = [], 0.0
for i in range(N):
    s = c[i] if c[i] > o[i] else s
    want.append(s)
r2 = list(run)
r2[1] = 0.0         # the first bar with a bar before it begins at the value given for the beginning
for i in range(2, N):
    was = r2[i - 1]
    r2[i] = (was + 1 if was >= 1 else 1.0) if c[i] > c[i - 1] else (was - 1 if was <= -1 else -1.0) if c[i] < c[i - 1] else 0.0
check("CompoundValue that refers to itself", same(own[0], r2), (own[0][:6], r2[:6]))
check("count = count[1] + 1", same(own[1], np.arange(1, N + 1)))
check("a rec", same(own[2], cum))
check("a value set in two blocks", same(own[3], want))
want, s = [], 0
for i in range(N):
    s = 1 if c[i] > o[i] else 0 if s == 1 else 2
    want.append(s)
check("a value that is one of three names", same(own[4], want), (own[4][:8], want[:8]))
want, s = [], 0.0
for i in range(N):
    s += (c[i] - s) / 5
    want.append(s)
check("a smoothed value written out", same(own[5], want))

# the same functions one bar at a time, where they hang on the position
flat = "AddOrder(OrderType.BUY_TO_OPEN, close < 0, open[-1], 1);\ndef none = GetQuantity() * 0;\n"
lines = [e for e in WHAT if not re.search(r"BarNumber|GetValue\(close, 5\)", e)]
late = {}
for e in lines:
    moved = re.sub(r"\b(close|open|high|low|volume|hlc3)\b(?!\s*\()", r"(\1 + none)", e)
    p = T.Program(flat + f"def y = {moved};\nAddOrder(OrderType.BUY_TO_OPEN, y > 1e300, open[-1], 1);")
    r = T.Run(p, chart(B))
    b = T.Broker(r.chart)
    loop = T.Loop(r, tuple(sorted(r.late)), b)
    kept = {}
    build = loop.built

    def built(head, tail=(), build=build, kept=kept, loop=loop):
        text, space = build(head, tail)
        kept["space"], kept["row"] = space, loop.rows["y"]
        return text, space
    loop.built = built
    r.leads = {}
    loop.orders([o | {"asks": False, "ahead": 0, "rests": False, "at_close": False, "later": 0} for o in p.orders])
    got = kept["space"][f"A{kept['row']}"]
    ok = [i for i in range(60, N)]
    first = values(f"def x = {e};", ["x"], B)[0]
    check("bar by bar: " + e, same([got[i] for i in ok], [first[i] for i in ok], 1e-7), [(i, got[i], first[i]) for i in ok if not same([got[i]], [first[i]], 1e-7)][:4])

# a larger period: the day so far
day = t // 86400
begin = [int(np.flatnonzero(day == d)[0]) for d in day]
days = sorted(set(day.tolist()))
ends = {d: float(c[day == d][-1]) for d in days}


def daily(f, need):
    """f(closes of the days before, close so far) at every bar"""
    out = []
    for i in range(N):
        old = [ends[d] for d in days if d < day[i]]
        out.append(f(old, float(c[i])) if len(old) >= need else nan)
    return out


said = """def a = high(period = AggregationPeriod.DAY); def b = close(period = "DAY")[1]; def m = Average(close(period = AggregationPeriod.DAY), 5);
def e = ExpAverage(close(period = AggregationPeriod.DAY), 4); def d = StDev(close(period = AggregationPeriod.DAY), 4); def dd = close(period = AggregationPeriod.DAY); def before = dd[2];
def w = WildersAverage(close(period = AggregationPeriod.DAY), 4); def mix = close - close(period = AggregationPeriod.DAY)[1]; def v = volume(period = AggregationPeriod.DAY);
def r = CompoundValue(1, (r[1] + dd) / 2, dd); def l = WMA(dd, 3);"""
got = dict(zip(["a", "b", "m", "e", "d", "before", "w", "mix", "v", "r", "l"], values(said, ["a", "b", "m", "e", "d", "before", "w", "mix", "v", "r", "l"], B)))
check("the day's high so far", same(got["a"], [max(h[begin[i]:i + 1]) for i in range(N)]))
check("the day before", same(got["b"], daily(lambda old, now: old[-1], 1)))
check("an average of days", same(got["m"], daily(lambda old, now: (sum(old[-4:]) + now) / 5, 4)))
check("an exponential average of days", same(got["e"], daily(lambda old, now: ema([*old, now], 4)[-1], 0)))
check("Wilder's average of days", same(got["w"], daily(lambda old, now: wilders([*old, now], 4)[-1], 3)))
check("a deviation of days", same(got["d"], daily(lambda old, now: float(np.std([*old[-3:], now])), 3)))
check("a weighted average of days", same(got["l"], daily(lambda old, now: (3 * now + 2 * old[-1] + old[-2]) / 6, 2)))
check("a name for a day's value keeps its days", same(got["before"], daily(lambda old, now: old[-2], 2)))
check("days with hours", same(got["mix"], daily(lambda old, now: now - old[-1], 1)))
check("the day's volume so far", same(got["v"], [sum(v[begin[i]:i + 1]) for i in range(N)]))


def halves(old, now):
    s = nan
    for x in [*old, now]:
        s = x if s != s else (s + x) / 2
    return s


check("a day's value that refers to itself", same(got["r"], daily(halves, 0)))

# no study knows a bar that has not come
quiet, bad, count = [], [], 0
cut = [400, 401, 555, 700]
for name, body in T.studies().items():
    probe = T.Scope("", {})
    T.Program("def x = 1;").gather(body, None, probe.vars, probe)
    for k, plot in enumerate(probe.plots):
        count += 1
        text = f'def x = {name}()."{plot}";'
        whole = values(text, ["x"], B)[0]
        if np.isnan(whole[300:]).all():
            quiet.append(f"{name}.{plot}")
        for n in cut:
            part = values(text, ["x"], B, n=n)[0]
            if not same(part[-1:], whole[n - 1:n], 1e-7):
                bad.append(f"{name}.{plot} at {n}: {part[-1]} {whole[n - 1]}")
check(f"{count} plots of {len(T.studies())} studies have values", not quiet, quiet)
check("no study knows a bar that has not come", not bad, bad[:8])
part = values(said, ["a", "m", "e", "d", "r"], B, n=467)
check("no larger period knows its end", all(same(x[-1:], got[k][466:467], 1e-9) for k, x in zip(["a", "m", "e", "d", "r"], part)))

# studies against a plain reckoning
r = values("def a = RSI(length = 5); def b = MACD(3, 8, 4).Diff; def u = BollingerBands(length = 10, \"num dev up\" = 1.5).UpperBand; def k = StochasticFull(KPeriod = 6, DPeriod = 2, \"slowing period\" = 1).FullD;"
           "def cc = CCI(8); def s = LinearRegressionSlope(close, 7); def p = ATR(4); def rr = reference RSI(length = 5).RSI[1]; def q = RSI(close, 5);", ["a", "b", "u", "k", "cc", "s", "p", "rr", "q"], B)
gain, loss = (wilders([nan] + [max(w * (c[i] - c[i - 1]), 0) for i in range(1, N)], 5) for w in (1, -1))
rsi = [100 * a / (a + b) if a == a else nan for a, b in zip(gain, loss)]
value = [a - b for a, b in zip(ema(c, 3), ema(c, 8))]
fast = each(lambda i: 100 * (c[i] - min(low[i - 5:i + 1])) / (max(h[i - 5:i + 1]) - min(low[i - 5:i + 1])), 5)
mean = (h + low + c) / 3
check("RSI", same(r[0], rsi))
check("MACD", same(r[1], [a - b for a, b in zip(value, ema(value, 4))]))
check("BollingerBands", same(r[2], each(lambda i: np.mean(c[i - 9:i + 1]) + 1.5 * np.std(c[i - 9:i + 1]), 9)))
check("StochasticFull", same(r[3], each(lambda i: (fast[i] + fast[i - 1]) / 2, 6)))
check("CCI", same(r[4], each(lambda i: (mean[i] - np.mean(mean[i - 7:i + 1])) / (0.015 * np.mean(np.abs(mean[i - 7:i + 1] - np.mean(mean[i - 7:i + 1])))), 7)))
check("LinearRegressionSlope", same(r[5], each(lambda i: np.polyfit(np.arange(7), c[i - 6:i + 1], 1)[0], 6), 1e-7))
check("ATR", same(r[6], wilders(true, 4)))
check("a study's bar before", same(r[7], back(rsi, 1)))
check("a price handed to a study first", same(r[8], rsi))

# times
x, y, z, w = values("def a = SecondsFromTime(0930); def b = SecondsTillTime(1600); def d = GetYYYYMMDD(); def e = GetDayOfWeek(GetYYYYMMDD());", ["a", "b", "d", "e"], B)
check("SecondsFromTime in New York", x[14] == -0.5 * 3600 and x[15] == 0.5 * 3600 and y[15] == 6 * 3600, (x[14:17], y[15]))       # 02.01.2024 14:00 UTC is 09:00 there
check("the date and its weekday", z[0] == 20240102 and w[0] == 2 and z[24] == 20240103, (z[0], w[0]))


# orders
def trade(text, b=B, seconds=3600, **more):
    r = T.Run(T.Program(text), chart(b, seconds, **more))
    k = r.trade()
    index = {int(q) * 1000: i for i, q in enumerate(b[0])}
    return [(index.get(int(f[0]), int(f[0])), f[1], f[2]) for f in k.fills], k


up = [i for i in range(1, N) if c[i] > c[i - 1] * 1.008]
down = [i for i in range(1, N) if c[i] < c[i - 1] * 0.992]
SIGNAL = "def up = close > close[1] * 1.008; def down = close < close[1] * 0.992;\n"


def plain(open_, close_, short=False):
    held, out = 0, []
    for i in range(N - 1):
        if not held and i in open_:
            held = 1
            out.append((i + 1, -5.0 if short else 5.0, o[i + 1]))
        elif held and i in close_:
            held = 0
            out.append((i + 1, 5.0 if short else -5.0, o[i + 1]))
    return out


su, sd = set(up), set(down)
got, _ = trade(SIGNAL + "AddOrder(OrderType.BUY_TO_OPEN, up, open[-1], 5); AddOrder(OrderType.SELL_TO_CLOSE, down, open[-1], 5);")
check("in and out at the next open, one entry at a time", got == plain(su, sd) and len(got) > 20, (got[:3], plain(su, sd)[:3]))
got, k = trade(SIGNAL + "AddOrder(OrderType.BUY_TO_OPEN, up, close, 5, name = \"x\" + close); AddOrder(OrderType.SELL_TO_CLOSE, down, low);")
check("whatever price is asked for, the next open", got == plain(su, sd) and len(k.better) == len(got))
got, _ = trade(SIGNAL + "AddOrder(OrderType.SELL_TO_OPEN, down, tradeSize = 5); AddOrder(OrderType.BUY_TO_CLOSE, up);")
check("short", got == plain(sd, su, True))
got, _ = trade(SIGNAL + "AddOrder(OrderType.BUY_AUTO, up, open[-1], 5); AddOrder(OrderType.SELL_AUTO, down, open[-1], 5);")
want, held = [], 0
for i in range(N - 1):
    way = 1 if i in su else -1 if i in sd else 0
    if way and way != held:
        want.append((i + 1, 5.0 * way * (2 if held else 1), o[i + 1]))
        held = way
check("both ways round and round", got == want and len(got) > 20, (got[:3], want[:3]))
got, _ = trade(SIGNAL + "AddOrder(OrderType.SELL_TO_OPEN, down, open[-1], 5); AddOrder(OrderType.BUY_TO_OPEN, up, open[-1], 5); AddOrder(OrderType.SELL_TO_CLOSE, down); AddOrder(OrderType.BUY_TO_CLOSE, up);")
check("an opening order the other side's close makes room for", [(i, np.sign(u)) for i, u, _ in got if abs(u) == 5] and sum(u for _, u, _ in got) in (5, -5, 0)
      and [i for i, _, _ in got] == [q for i, u, _ in want for q in ((i,) if abs(u) == 5 else (i, i))], got[:5])

STOP = SIGNAL + "input risk = 1.5; def in = !IsNaN(EntryPrice()); def bars = if in then bars[1] + 1 else 0;\nAddOrder(OrderType.BUY_TO_OPEN, up, open[-1], 5);\n"
got, _ = trade(STOP + "AddOrder(OrderType.SELL_TO_CLOSE, close < EntryPrice() - risk or bars >= 12);")
want, held = [], None
for i in range(N - 1):
    if held is None:
        if i in su:
            held = (i + 1, o[i + 1])
            want.append((i + 1, 5.0, o[i + 1]))
    elif i >= held[0] and (c[i] < held[1] - 1.5 or i - held[0] + 1 >= 12):
        want.append((i + 1, -5.0, o[i + 1]))
        held = None
check("an exit that hangs on the entry's price and age", got == want and len(got) > 20, (got[:4], want[:4]))
got, _ = trade(STOP + "AddOrder(OrderType.SELL_TO_CLOSE, low[-1] <= EntryPrice() - risk, EntryPrice() - risk);")
want, held = [], None
for i in range(N):
    if held is None:
        if i in su and i + 1 < N:
            held = (i + 1, o[i + 1])
            want.append((i + 1, 5.0, o[i + 1]))
    if held is not None and i >= held[0] and i + 1 < N and low[i + 1] <= held[1] - 1.5:
        p = held[1] - 1.5
        want.append((i + 1, -5.0, p) if h[i + 1] >= p else (i + 2, -5.0, o[i + 2]))
        held = None
check("a stop that rests in the next bar", got == want and len(got) >= 10, (got[:4], want[:4]))
got, _ = trade("AddOrder(OrderType.BUY_TO_OPEN, close[-1] > close * 1.008, open[-1], 5); AddOrder(OrderType.SELL_TO_CLOSE, close < close[1] * 0.992);")
want = plain({i for i in range(N - 1) if i in su}, sd)
check("what a bar ahead tells is known a bar later", got == want, (got[:4], want[:4]))
got, _ = trade("AddOrder(OrderType.BUY_TO_OPEN, open[-1] < close - 0.15, open[-1], 5); AddOrder(OrderType.SELL_TO_CLOSE, close < close[1] * 0.992);")
check("the next open is known at the next open", got[0][0] - 1 == next(i for i in range(N) if o[i + 1] < c[i] - 0.15), got[:2])
got, k = trade(SIGNAL + "AddOrder(OrderType.BUY_TO_OPEN, up, open[-1], Floor(50 / close)); AddOrder(OrderType.SELL_TO_CLOSE, down);")
check("sizes that come to nothing are one unit", k.sizeless and [i for i, _, _ in got] == [i for i, _, _ in plain(su, sd)] and abs(got[0][1]) == 1)
got, _ = trade("""input mode = {default Trend, "Mean Reversion"}; def buy; def sell; switch (mode) { case Trend: buy = close > close[1] * 1.008; sell = close < close[1] * 0.992; case "Mean Reversion": buy = no; sell = no; }
script Twice { input data = close; input much = 1.0; plot Out = data * much; plot Other = data; }
AddOrder(OrderType.BUY_TO_OPEN, buy and Twice(close, 2).Out > Twice().Other and GetSymbol() == "/ES:XCME", open[-1], 5); AddLabel(yes, "x", Color.RED); AddOrder(OrderType.SELL_TO_CLOSE, sell);""")
check("choices, scripts, the market's name", got == plain(su, sd))
try:
    trade("AddOrder(OrderType.BUY_TO_OPEN, imp_volatility > 1);")
    check("what is not there is named", False)
except T.Refused as e:
    check("what is not there is named", "implied volatility" in str(e), e)
got, _ = trade("input use = no; def a = if use then imp_volatility else close;" + SIGNAL + "AddOrder(OrderType.BUY_TO_OPEN, up and a > 0 and !(use and imp_volatility > 1), open[-1], 5); AddOrder(OrderType.SELL_TO_CLOSE, down);")
check("what a setting leaves out need not be there", got == plain(su, sd))

# the worker
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / "bars").mkdir()
    for seconds, tf in ((60, "1m"), (3600, "1h"), (86400, "1d")):
        q = bars(900, seconds)
        np.savez(d / "bars" / f"US500_{tf}.npz", time=q[0], o=q[1], h=q[2], l=q[3], c=q[4], v=q[5])
    (d / "a.txt").write_text("# a strategy\n" + SIGNAL + "AddOrder(OrderType.BUY_TO_OPEN, up, open[-1], 5);\nAddOrder(OrderType.SELL_TO_CLOSE, down);\n", encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(ROOT / "quantrolean_shims" / "run_thinkscript.py"), "--file", str(d / "a.txt"), "--run-dir", str(d / "out"), "--bars", str(d / "bars"),
                        "--markets", "US500", "--timeframes", "1h,1d", "--trades", "--equity"], capture_output=True, text=True, env=os.environ | {"PYTHONIOENCODING": "utf-8"})
    r = json.loads((d / "out" / "result.json").read_text(encoding="utf-8")) if (d / "out" / "result.json").exists() else {"status": p.stderr[-500:]}
    want = plain(su, sd)
    rows = (r.get("results") or [{}])[0].get("trade_list") or []
    check("the worker's trades", r["status"] == "ok" and len(rows) == len(want) // 2 and same([x[3] for x in rows], [x[2] for x in want[::2]][:len(rows)])
          and same([x[4] for x in rows], [x[2] for x in want[1::2]]), (r.get("status"), r.get("error"), rows[:1], want[:2]))
    check("the worker's equity", bool(list((d / "out").glob("equity*"))), list((d / "out").iterdir()))

print("all passed" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(bool(FAILS))
