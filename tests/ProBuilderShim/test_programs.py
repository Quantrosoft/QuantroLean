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
"""Tests of the ProRealTime shim: the language, the platform's calculations and its order rules on made-up minutes.

  python -I -B test_programs.py [--tool <ProBuilderCorpus.exe>] [--work <folder>]

A program runs on bars of one minute unless a test says otherwise, prices have a spread of 0.50 (buys pay it), a point is 1
and a contract one unit. A bar is finished when a later minute comes. The first bar is number 0; what a program orders at the close of bar n trades on bar n + 1. A minute
walks open, then the extreme nearer to the open, then the other one, then close."""
from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
bad = []


def check(name: str, got, want):
    same = got == want
    print(("ok    " if same else "WRONG ") + name + ("" if same else f"\n   got  {got}\n   want {want}"))
    if not same:
        bad.append(name)


class Tool:
    def __init__(self, args):
        self.exe, self.work = args.tool, Path(args.work)

    def _json(self, *cmd) -> dict:
        p = subprocess.run([self.exe, *map(str, cmd)], capture_output=True, text=True, encoding="utf-8")
        if p.returncode or not p.stdout.strip():
            raise SystemExit(f"{cmd}: exit {p.returncode}\n{p.stderr[-2000:]}")
        return json.loads(p.stdout)

    def read(self, text: str) -> dict:
        path = self.work / "read.txt"
        path.write_text(text, encoding="utf-8")
        return self._json("read", "--file", path)

    def chart(self, text: str, minutes: list, start="2026-03-02T10:00", spread=0.5, bar=1, **options) -> dict:
        """minutes: (open, high, low, close[, volume]) one after the other from `start`, or with their own time in front."""
        rows, t = [], datetime.fromisoformat(start)
        for m in minutes:
            if isinstance(m[0], str):
                t, m = datetime.fromisoformat(m[0]), m[1:]
            rows.append(",".join([t.strftime("%Y-%m-%dT%H:%M")] + [repr(float(x)) for x in m[:4]]
                                 + [repr(float(m[4] if len(m) > 4 else 100)), repr(spread)]))
            t += timedelta(minutes=1)
        path, program = self.work / "minutes.csv", self.work / "program.txt"
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        program.write_text(text, encoding="utf-8")
        cmd = ["chart", "--file", program, "--minutes", path, "--bar", bar, "--include", self.work]
        for k, v in options.items():
            cmd += ["--" + k, v]
        r = self._json(*cmd)
        if r["kind"] == "ok":
            r["fills"] = [(f[0][11:], f[1], round(f[2], 6), f[3]) for f in r["fills"]]
        return r


def flat(*closes) -> list:
    """Minutes that stand still at one price each."""
    return [(c, c, c, c) for c in closes]


def language(tool: Tool):
    # a program needs an order to be one; NEVER keeps it from trading
    never = "\nif 1 = 2 then\n buy at market\nendif\n"

    def values(text: str, minutes: list, names: str) -> list:
        return [b["values"] for b in tool.chart(text + never, minutes + minutes[-1:], show=names)["bars"]]
    up = flat(10, 11, 13, 12)
    check("a variable keeps its value, [n] is its value n bars ago", values(
        "if close > close[1] then\n a = close\nendif\nb = a[1]\nonce c = close\nc = c + 1", up, "a,b,c"),
        [[0, 0, 11], [11, 0, 12], [13, 11, 13], [13, 13, 14]])
    check("BARINDEX counts from 0, before the first bar stands its price", values("a = barindex\nb = close[2]", up, "a,b"),
          [[0, 10], [1, 10], [2, 10], [3, 11]])
    check("loops, BREAK and CONTINUE", values(
        "n = 0\nfor i = 1 to 5 do\n if i = 2 then\n  continue\n endif\n if i = 5 then\n  break\n endif\n n = n + i\nnext\n"
        "k = 0\nfor j = 3 downto 1 do\n k = k * 10 + j\nnext\nw = 0\nwhile w < 7 do\n w = w + 2\nwend", flat(1), "n,k,w"), [[8, 321, 8]])
    check("precedence: NOT, AND, OR; MOD; minus", values(
        "a = 1 = 1 or 1 = 2 and 1 = 2\nb = not 1 = 2 and 1 = 1\nc = 7 mod 4 + 2 * 3\nd = -2 + 5\ne = 10 / 4 / 5", flat(1), "a,b,c,d,e"),
        [[1, 1, 9, 3, 0.5]])
    check("=< and => are <= and >=, a dash is a minus", values("a = 1 =< 1\nb = 1 => 2\nc = 5 \u2013 2", flat(1), "a,b,c"), [[1, 0, 3]])
    check("CROSSES OVER / UNDER", values("a = close crosses over 11.5\nb = close crosses under 12.5", up, "a,b"), [[0, 0], [0, 0], [1, 0], [0, 1]])
    check("ELSIF and a function with an offset", values(
        "if close = 10 then\n a = 1\nelsif close = 11 then\n a = 2\nelse\n a = 3\nendif\nb = highest[2](close)[1]\nc = (high + low)[1]", up, "a,b,c"),
        [[1, 10, 20], [2, 10, 20], [3, 11, 22], [3, 13, 26]])
    check("a series exists on every bar, also where the program does not come by [WHOLE-SERIES]", values(
        "if barindex = 3 then\n a = summation[3](close)\nendif", up, "a"), [[0], [0], [0], [36]])
    check("degrees, natural logarithm, rounding", [[round(v, 9) for v in b] for b in values(
        "a = sin(30)\nb = atan(1)\nc = log(exp(2))\nd = round(2.345, 2)\ne = round(2.5)\nf = square(3) + sqrt(16) + abs(-1) + max(2, 3)", flat(1), "a,b,c,d,e,f")],
        [[0.5, 45, 2, 2.35, 3, 17]])
    check("TIME is the end of the bar, OPENTIME its begin", values("a = time\nb = opentime\nc = hour\nd = opendayofweek\ne = date", flat(1), "a,b,c,d,e"),
          [[100100, 100000, 10, 1, 20260302]])
    (tool.work / "two.txt").write_text("x = close * 2\ny = x[1]\nreturn x coloured(1, 2, 3) as \"X\", y", encoding="utf-8")
    check("CALL returns the indicator's values", values('a, b = call "two"\nc = call "two"', up, "a,b,c"), [[20, 0, 20], [22, 20, 22], [26, 22, 26], [24, 26, 24]])
    check("an indicator that is not there", tool.chart('a = call "none"' + never, up)["kind"], "missing_module")
    check("REM is a remark, whatever its signs", values("REM ### it's 100 ' of : them\na = 1 rem the rest\nb = 3 + a", flat(1), "a,b"), [[1, 4]])
    check("the present is the end of the bar [CURRENT]", values("a = currenttime = time\nb = currentdayofweek\nc = currenthour * 100 + currentminute\nd = openday", flat(1), "a,b,c,d"),
          [[1, 1, 1001, 2]])
    check("UNDEFINED compares with nothing", values("once a = undefined\nb = a = 0 or a > 0 or a <= 0\nif barindex = 1 then\n a = 2\nendif\nc = a", flat(1, 1), "b,c"), [[0, None], [0, 2]])
    check("a length set below the call [FIRST-BAR]", values("a = highest[n](close)\nn = 2", flat(3, 1, 1, 1), "a"), [[3], [3], [1], [1]])
    check("a misspelt setting does nothing", tool.chart("defparam preloadpars = 5" + never, up)["notes"][0][:17], "[UNKNOWN-SETTING]")
    two = "a = close\ntimeframe(3 minutes{})\nb = close\nc = high[1]\nd = summation[2](close)\ne = barindex\nf = a[1]\ntimeframe(default)\ng = close[1] + d"
    minutes = [(m, m + 0.5, m, m) for m in range(1, 9)]                     # from 10:00: bars of three minutes end with 3 and 6
    check("the unfinished bar of another time frame [TIME-FRAMES]", values(two.format(""), minutes, "a,b,c,d,e,f,g"),
          [[1, 1, 1.5, 1, 0, 0, 2], [2, 2, 2.5, 2, 0, 0, 3], [3, 3, 3.5, 3, 0, 0, 5], [4, 4, 3.5, 7, 1, 3, 10], [5, 5, 3.5, 8, 1, 3, 12], [6, 6, 3.5, 9, 1, 3, 14],
           [7, 7, 6.5, 13, 2, 6, 19], [8, 8, 6.5, 14, 2, 6, 21]])
    check("only its finished bars with UPDATEONCLOSE", values(two.format(", updateonclose"), minutes, "a,b,c,d,e,f,g"),
          [[1, 0, 0, 0, 0, 0, 1], [2, 0, 0, 0, 0, 0, 1], [3, 3, 3.5, 3, 0, 0, 5], [4, 3, 3.5, 3, 0, 0, 6], [5, 3, 3.5, 3, 0, 0, 7], [6, 6, 3.5, 9, 1, 3, 14],
           [7, 6, 3.5, 9, 1, 3, 15], [8, 6, 3.5, 9, 1, 3, 16]])
    check("days and weeks beside minutes", [b["values"] for b in tool.chart("timeframe(daily, updateonclose)\na = open\nb = close\ntimeframe(weekly)\nc = open" + never,
          [("2026-03-05T16:58", 1, 1, 1, 1), ("2026-03-05T16:59", 2, 2, 2, 2), ("2026-03-05T17:00", 3, 3, 3, 3), ("2026-03-08T18:00", 4, 4, 4, 4), ("2026-03-08T18:01", 5, 5, 5, 5)],
          show="a,b,c")["bars"]], [[0, 0, 1], [1, 2, 1], [3, 3, 1], [3, 3, 4]])
    check("a time frame below the chart's", tool.chart("timeframe(1 minute)\na = close" + never, up, bar=5)["kind"], "unsupported")
    check("a variable nobody sets", tool.chart("a = b + 1" + never, up)["kind"], "config_required")
    check("its value from the user", [b["values"] for b in tool.chart("a = b + 1" + never, flat(1, 1), set="b=4", show="a")["bars"]], [[5]])
    text = "Words about the program.\nWMA: 50\n\n-----\n{}\n-----\nand its larger size\n-----\n{}\n"
    program = "defparam cumulateorders = false\nif close > 1 then\n buy {} contract at market\nendif"
    r = tool.read(text.format(program.format(1), program.format(5)))
    check("the programs in a text, once for all sizes [CODE-IN-TEXT] [SAME-BUT-SIZE]",
          (r["kind"], [(p["line"], p["orders"], p["other_sizes"]) for p in r["programs"]]), ("ok", [(5, ["buy"], 1)]))
    check("a text without a program", tool.read("Nothing to see here, 1 or 2 words.\n")["kind"], "no_strategy")


def calculations(tool: Tool):
    rng = random.Random(7)
    price, minutes = 100.0, []
    for _ in range(300):
        o = price
        c = o + rng.gauss(0, 1)
        h, low = max(o, c) + abs(rng.gauss(0, 0.5)), min(o, c) - abs(rng.gauss(0, 0.5))
        minutes.append((o, h, low, c, rng.randint(1, 500)))
        price = c + rng.gauss(0, 0.1)
    O, H, L, C, V = ([m[i] for m in minutes] for i in range(5))
    n = len(C)

    def window(x, i, k):
        return x[max(0, i - k + 1):i + 1]

    def mean(x, k):
        return [sum(window(x, i, k)) / len(window(x, i, k)) for i in range(n)]

    def ema(x, k):
        r = [x[0]]
        for v in x[1:]:
            r.append(r[-1] + 2 / (k + 1) * (v - r[-1]))
        return r

    def wilder(x, k):                                              # begins as the plain mean of the first k values
        r = []
        for i, v in enumerate(x):
            r.append(sum(x[:i + 1]) / (i + 1) if i < k else (r[-1] * (k - 1) + v) / k)
        return r

    def std(x, k):
        return [math.sqrt(sum((v - sum(w) / len(w)) ** 2 for v in w) / len(w)) for w in (window(x, i, k) for i in range(n))]
    tr = [H[0] - L[0]] + [max(H[i], C[i - 1]) - min(L[i], C[i - 1]) for i in range(1, n)]
    gain, loss = ([max(s * (C[i] - C[i - 1]), 0) for i in range(1, n)] for s in (1, -1))
    rsi = [50] + [100 * u / (u + d) if u + d else 50 for u, d in zip(wilder(gain, 14), wilder(loss, 14))]
    line = [a - b for a, b in zip(ema(C, 12), ema(C, 26))]
    signal = ema(line, 9)
    typical = [(H[i] + L[i] + C[i]) / 3 for i in range(n)]
    cci = [0] * n
    for i in range(1, n):
        w = window(typical, i, 20)
        m = sum(w) / len(w)
        cci[i] = (typical[i] - m) / (0.015 * sum(abs(v - m) for v in w) / len(w))
    raw = [100 * (C[i] - min(window(L, i, 14))) / (max(window(H, i, 14)) - min(window(L, i, 14))) for i in range(n)]
    obv = [0.0]
    for i in range(1, n):
        obv.append(obv[-1] + (V[i] if C[i] > C[i - 1] else -V[i] if C[i] < C[i - 1] else 0))
    atr = wilder(tr, 17)
    trend, lower, upper, line_st = 1, 0.0, 0.0, []
    for i in range(n):
        middle, width = (H[i] + L[i]) / 2, 1.5 * atr[i]
        new = 1 if i == 0 or C[i] > upper else -1 if C[i] < lower else trend
        a, b = middle - width, middle + width
        if i and new == trend == 1:
            a = max(a, lower)
        if i and new == trend == -1:
            b = min(b, upper)
        trend, lower, upper = new, a, b
        line_st.append(a if new == 1 else b)
    up = [0.0] + [max(H[i] - H[i - 1], 0) if H[i] - H[i - 1] > L[i - 1] - L[i] else 0 for i in range(1, n)]
    down = [0.0] + [max(L[i - 1] - L[i], 0) if L[i - 1] - L[i] > H[i] - H[i - 1] else 0 for i in range(1, n)]
    dm = {k: [[0.0] + [100 * a / b for a, b in zip(wilder(x[1:], k), wilder(tr[1:], k))] for x in (up, down)] for k in (10, 14)}
    adx = {k: [0.0] + wilder([100 * abs(a - b) / (a + b) if a + b else 0 for a, b in zip(p[1:], m[1:])], k) for k, (p, m) in dm.items()}

    def line_of(x, k):                                             # numpy's least squares would say the same
        r = []
        for i in range(n):
            w = window(x, i, k)
            m, a = (len(w) - 1) / 2, sum(w) / len(w)
            s = sum((j - m) * (v - a) for j, v in enumerate(w)) / (sum((j - m) ** 2 for j in range(len(w))) or 1)
            r.append((s, a + s * m))
        return r
    top, bottom = [max(window(H, i, 14)) for i in range(n)], [min(window(L, i, 14)) for i in range(n)]
    twice = lambda x: ema(ema(x, 3), 5)
    smi = [100 * a / b for a, b in zip(twice([C[i] - (top[i] + bottom[i]) / 2 for i in range(n)]), twice([(top[i] - bottom[i]) / 2 for i in range(n)]))]
    e1 = ema(C, 9)
    e2 = ema(e1, 9)
    sar, value, extreme, factor, long = [L[0]], L[0], H[0], 0.02, True
    for i in range(1, n):
        value += factor * (extreme - value)
        before = range(max(0, i - 2), i)
        value = min([value] + [L[k] for k in before]) if long else max([value] + [H[k] for k in before])
        if (L[i] < value) if long else (H[i] > value):
            value = max(extreme, H[i], H[i - 1]) if long else min(extreme, L[i], L[i - 1])
            long, factor = not long, 0.02
            extreme = H[i] if long else L[i]
        elif (H[i] > extreme) if long else (L[i] < extreme):
            extreme, factor = H[i] if long else L[i], min(0.2, factor + 0.02)
        sar.append(value)
    wants = {
        "adx[14]": adx[14], "adxr[10]": [(adx[10][i] + adx[10][max(0, i - 10)]) / 2 for i in range(n)], "sar[0.02,0.02,0.2]": sar,
        "diplus[14](close)": dm[14][0], "diminus[14](close)": dm[14][1], "di[14](close)": [a - b for a, b in zip(*dm[14])],
        "tema[9](close)": [3 * (a - b) + c for a, b, c in zip(e1, e2, ema(e2, 9))], "dema[9](close)": [2 * a - b for a, b in zip(e1, e2)],
        "linearregression[20](close)": [e for _, e in line_of(C, 20)], "linearregressionslope[20](close)": [s for s, _ in line_of(C, 20)],
        "smi[14,3,5](close)": smi, "williams[14](close)": [-100 * (t - c) / (t - b) for t, c, b in zip(top, C, bottom)],
        "bollingerbandwidth[20](close)": [4 * v for v in std(C, 20)],
        "average[10](close)": mean(C, 10), "average[10,1](close)": ema(C, 10), "exponentialaverage[10](close)": ema(C, 10),
        "weightedaverage[5](close)": [sum((k + 1) * v for k, v in enumerate(w)) / (len(w) * (len(w) + 1) / 2) for w in (window(C, i, 5) for i in range(n))],
        "wilderaverage[10](close)": wilder(C, 10), "highest[20](high)": [max(window(H, i, 20)) for i in range(n)],
        "lowest[20](low)[1]": [min(window(L, max(0, i - 1), 20)) for i in range(n)], "std[20](close)": std(C, 20),
        "bollingerup[20,2](close)": [a + 2 * b for a, b in zip(mean(C, 20), std(C, 20))], "rsi[14](close)": rsi,
        "macdline[12,26,9](close)": line, "macdsignal[12,26,9](close)": signal, "macd[12,26,9](close)": [a - b for a, b in zip(line, signal)],
        "averagetruerange[14](close)": wilder(tr, 14), "cci[20](typicalprice)": cci, "stochastic[14,3](close)": mean(raw, 3), "obv(close)": obv,
        "supertrend[1.5,17]": line_st, "average[3](rsi[14](close))": mean(rsi, 3),
        "momentum[12](close)": [C[i] - C[max(0, i - 12)] for i in range(n)],
    }
    text = "\n".join(f"v{k} = {f}" for k, f in enumerate(wants)) + "\nif 1 = 2 then\n buy at market\nendif\n"
    bars = tool.chart(text, minutes + minutes[-1:], show=",".join(f"v{k}" for k in range(len(wants))))["bars"]
    for k, (name, want) in enumerate(wants.items()):
        far = max(abs(b["values"][k] - w) for b, w in zip(bars, want))
        check("calculation: " + name, (len(bars), far < 1e-8 or far), (n, True))


def orders(tool: Tool):
    def fills(text: str, minutes: list, **options) -> list:
        return tool.chart(text, minutes, **options)["fills"]
    at = "if barindex = {} then\n {}\nendif\n"
    check("a market order trades at the next bar's open, buys at the ask", fills(at.format(1, "buy 2 contracts at market") + at.format(3, "sell at market"),
          [(100, 101, 99, 100), (100, 101, 99, 100.5), (103, 104, 102, 103), (104, 105, 103, 104), (106, 107, 105, 106)]),
          [("10:02", 2, 103.5, "Buy"), ("10:04", -2, 106, "Sell")])
    check("the other side turns the whole position [TURN]", fills(at.format(0, "buy at market") + at.format(1, "sellshort 2 contracts at market"), flat(100, 101, 102)),
          [("10:01", 1, 101.5, "Buy"), ("10:02", -1, 102, "SellShort (turn)"), ("10:02", -2, 102, "SellShort"), ("10:02", 2, 102.5, "End of the test")])
    check("positions add up", fills("if barindex < 2 then\n buy at market\nendif", flat(100, 101, 102)),
          [("10:01", 1, 101.5, "Buy"), ("10:02", 1, 102.5, "Buy"), ("10:02", -2, 102, "End of the test")])
    check("CumulateOrders = False does not add", fills("defparam cumulateorders = false\nif barindex < 2 then\n buy at market\nendif", flat(100, 101, 102)),
          [("10:01", 1, 101.5, "Buy"), ("10:02", -1, 102, "End of the test")])
    many = "if barindex < 3 then\n buy at market\nendif"
    check("the position's value stays within twenty times the account [NO-CASH]", fills(many, flat(100, 100, 100, 100, 100), contract="50000", cash="500000"),
          [("10:01", 50000, 100.5, "Buy"), ("10:04", -50000, 100, "End of the test")])
    check("... in the account's currency", len(fills(many, flat(100, 100, 100, 100, 100), contract="50000", cash="500000", rate="0.5")), 4)
    check("a part of the position leaves", fills(at.format(0, "buy 3 contracts at market") + at.format(1, "sell 1 contract at market"), flat(100, 100, 100)),
          [("10:01", 3, 100.5, "Buy"), ("10:02", -1, 100, "Sell"), ("10:02", -2, 100, "End of the test")])
    check("an exit without a position does nothing", fills("sell at market\nexitshort at 90 limit\nif 1 = 2 then\n buy at market\nendif", flat(100, 100, 100)), [])
    # a stop order waits one bar: the price comes on the second one
    rise = [(100, 100, 100, 100), (100, 101, 100, 101), (101, 106, 101, 105), (105, 105, 105, 105)]
    check("a stop order is there for one bar", fills(at.format(0, "buy at 104 stop"), rise), [])
    check("a stop order trades at its price (the ask reaches it)", fills(at.format(1, "buy at 104 stop"), rise)[0], ("10:02", 1, 104, "Buy stop"))
    check("a gap beyond it: at the open", fills(at.format(1, "buy at 101 stop"), rise)[0], ("10:02", 1, 101.5, "Buy stop"))
    check("a limit order to sell short", fills(at.format(1, "sellshort at 105.5 limit"), rise)[0], ("10:02", -1, 105.5, "SellShort limit"))
    check("a limit order on the wrong side is a market order", fills(at.format(1, "sellshort at 90 limit"), rise)[0], ("10:02", -1, 101, "SellShort limit"))
    entry = at.format(0, "buy at market")
    check("SET STOP LOSS from the entry's price", fills(entry + "set stop loss 3", [(100, 100, 100, 100), (100, 101, 99, 100), (99, 99, 95, 96)]),
          [("10:01", 1, 100.5, "Buy"), ("10:02", -1, 97.5, "Stop")])
    check("a minute that opens beyond the stop: at its open", fills(entry + "set stop loss 3", [(100, 100, 100, 100), (100, 101, 99, 100), (96, 97, 95, 96)])[1],
          ("10:02", -1, 96, "Stop"))
    check("the extreme nearer to the open comes first [MINUTE-PATH]", fills(entry + "set stop loss 3\nset target profit 3",
          [(100, 100, 100, 100), (100, 100, 100, 100), (100, 104, 90, 100)])[1], ("10:02", -1, 103.5, "Target"))
    check("%PROFIT and pLOSS", fills(entry + "set stop ploss 2\nset target %profit 2", [(100, 100, 100, 100), (100, 100, 100, 100), (100, 103, 99, 100)], point="1.25")[1],
          ("10:02", -1, 102.51, "Target"))
    check("$LOSS: the money of the whole position", fills(at.format(0, "buy 2 contracts at market") + "set stop $loss 40", flat(100, 100, 90), contract="10")[1],
          ("10:02", -20, 90, "Stop"))
    check("... at two units of price", fills(at.format(0, "buy 2 contracts at market") + "set stop $loss 40", [(100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 90, 95)], contract="10")[1],
          ("10:02", -20, 98.5, "Stop"))
    check("a trailing stop follows the best price", fills(entry + "set stop trailing 4", [(100, 100, 100, 100), (100, 108, 100, 108), (108, 108, 101, 102)])[1],
          ("10:02", -1, 104, "Trailing stop"))
    check("a stop that trails later: the nearer level counts", fills(entry + "set stop loss 2 trailing 6", [(100, 100, 100, 100), (100, 103, 100, 103), (103, 103, 96, 97)])[1],
          ("10:02", -1, 98.5, "Trailing stop"))
    check("a short position's stop is reached by the ask", fills(at.format(0, "sellshort at market") + "set stop loss 3", [(100, 100, 100, 100), (100, 102.4, 100, 102.4), (102.4, 104, 102.4, 104)]),
          [("10:01", -1, 100, "SellShort"), ("10:02", 1, 103, "Stop")])
    check("the stop of a position ends with it", fills(at.format(0, "buy at market\nset stop loss 1") + at.format(1, "sell at market") + at.format(2, "buy at market"),
          flat(100, 100, 100, 100, 90)), [("10:01", 1, 100.5, "Buy"), ("10:02", -1, 100, "Sell"), ("10:03", 1, 100.5, "Buy"), ("10:04", -1, 90, "End of the test")])
    check("SET STOP LOSS 0 takes it away", fills(entry + "set stop loss 3\n" + at.format(1, "set stop loss 0"), flat(100, 100, 90))[1], ("10:02", -1, 90, "End of the test"))
    check("the platform's words of the position", [b["values"] for b in tool.chart(
        at.format(0, "buy 2 contracts at market") + at.format(2, "sell at market")
        + "a = countofposition\nb = tradeprice(1)\nc = tradeindex(1)\nd = longonmarket[1]\ne = strategyprofit\nf = positionperf(1)\ng = longtriggered",
        flat(100, 100, 100, 102, 102, 102), show="a,b,c,d,e,f,g")["bars"]],
        [[0, 0, 0, 0, 0, 0, 0], [2, 100.5, 1, 0, 0, 0, 1], [2, 100.5, 1, 1, 0, 0, 0], [0, 102, 3, 1, 3, 3 / 201, 0], [0, 102, 3, 0, 3, 3 / 201, 0]])
    check("FLATAFTER closes and lets nothing in", fills("defparam flatafter = 100200\nbuy at market", flat(100, 101, 102, 103)),
          [("10:01", 1, 101.5, "Buy"), ("10:02", -1, 102, "Flat time")])
    check("QUIT", fills("buy at market\nif barindex = 2 then\n quit\nendif", flat(100, 101, 102, 103, 104)),
          [("10:01", 1, 101.5, "Buy"), ("10:02", 1, 102.5, "Buy"), ("10:03", -2, 102, "Quit")])


def bars(tool: Tool):
    never = "\nif 1 = 2 then\n buy at market\nendif\n"
    minutes = [("2026-03-02T09:58", 1, 5, 1, 2), ("2026-03-02T09:59", 2, 3, 2, 3), ("2026-03-02T10:00", 3, 4, 3, 4), ("2026-03-02T10:07", 4, 4, 0.5, 1)]
    show = "o,h,l,c,v"
    text = "o = open\nh = high\nl = low\nc = close\nv = volume" + never
    check("5-minute bars; the last one is not finished", [(b["start"], b["values"]) for b in tool.chart(text, minutes, bar=5, show=show)["bars"]],
          [("2026-03-02T09:55", [1, 5, 1, 3, 200]), ("2026-03-02T10:00", [3, 4, 3, 4, 100])])
    days = [("2026-03-05T16:59", 1, 1, 1, 1), ("2026-03-05T17:00", 2, 2, 2, 2), ("2026-03-06T16:00", 3, 3, 3, 3), ("2026-03-08T18:00", 4, 4, 4, 4),
            ("2026-03-09T18:00", 5, 5, 5, 5), ("2026-03-16T10:00", 6, 6, 6, 6)]
    check("the day around the clock ends at 17:00 New York", [(b["start"][:10], b["values"][0], b["close"]) for b in tool.chart(text, days, bar=1440, show=show)["bars"]],
          [("2026-03-05", 1, 1), ("2026-03-06", 2, 3), ("2026-03-09", 4, 4), ("2026-03-10", 5, 5)])
    check("weeks begin on Monday", [(b["start"][:10], b["values"][0], b["close"]) for b in tool.chart(text, days, bar=10080, show=show)["bars"]],
          [("2026-03-02", 1, 3), ("2026-03-09", 4, 5)])
    check("only the session's minutes", [b["start"][11:] for b in tool.chart(text, minutes, bar=5, show=show, session="10:00-11:00")["bars"]], ["10:00"])
    r = tool.chart("defparam preloadbars = 2\na = barindex\nbuy at market", flat(1, 2, 3, 4, 5, 6), show="a", **{"from": "2026-03-02T10:04"})
    check("the bars before the start: the last ones only, and no order on them [PRELOAD]", ([(b["start"][11:], b["values"]) for b in r["bars"]], r["fills"][0]),
          ([("10:02", [0]), ("10:03", [1]), ("10:04", [2])], ("10:05", 1, 6.5, "Buy")))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", default=str(REPO / "tools" / "ProBuilderCorpus" / "bin" / "Release" / "ProBuilderCorpus.exe"))
    ap.add_argument("--work", default=None)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="probuilder_test_") as folder:
        args.work = args.work or folder
        tool = Tool(args)
        language(tool)
        calculations(tool)
        orders(tool)
        bars(tool)
    print(f"{len(bad)} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
