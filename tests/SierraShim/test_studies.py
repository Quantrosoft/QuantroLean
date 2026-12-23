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
"""Tests of the Sierra Chart shim: the C++ of language.cpp in the interpreter, the platform's calculations and its order
rules with the studies of studies.cpp on made-up minutes.

  python -I -B test_studies.py [--clang clang++] [--tool <SierraCorpus.exe>] [--work <folder>]

Prices have a spread of 0.50 unless a test says otherwise, a tick is 0.25, one contract is worth 50 per point. A minute walks
open, then its low and high (the low first when the close is nearer to the high), then close."""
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

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
INCLUDE = REPO / "src" / "SierraShim" / "include"
CLANG = ["-x", "c++", "-std=c++17", "-fsyntax-only", "-nostdinc", "-fms-extensions", "-target", "x86_64-pc-windows-msvc", "-w",
         "-Wno-non-pod-varargs", "-Xclang", "-ast-dump=json", "-I", str(INCLUDE)]
bad = []


def check(name: str, got, want):
    same = got == want
    print(("ok    " if same else "WRONG ") + name + ("" if same else f"\n   got  {got}\n   want {want}"))
    if not same:
        bad.append(name)


class Tool:
    def __init__(self, args):
        self.args, self.work = args, Path(args.work)

    def tree(self, name: str) -> Path:
        path = self.work / (name + ".json")
        with open(path, "wb") as f:
            subprocess.run([self.args.clang, *CLANG, str(HERE / (name + ".cpp"))], stdout=f, check=True)
        return path

    def chart(self, tree: Path, study: str, minutes: list, start="2026-03-02T10:00", spread=0.5, **options) -> dict:
        """minutes: (open, high, low, close[, volume]) one after the other from `start`, or with their own time in front."""
        rows, t = [], datetime.fromisoformat(start)
        for m in minutes:
            if isinstance(m[0], str):
                t, m = datetime.fromisoformat(m[0]), m[1:]
            rows.append(";".join([t.isoformat()] + [repr(float(x)) for x in m[:4]] + [repr(float(m[4] if len(m) > 4 else 100)), repr(spread)]))
            t += timedelta(minutes=1)
        path = self.work / "minutes.csv"
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        cmd = [self.args.tool, "chart", "--tree", str(tree), "--study", "scsf_" + study, "--minutes", str(path)]
        for k, v in options.items():
            for x in v if isinstance(v, list) else [v]:
                cmd += ["--" + k.rstrip("_"), str(x)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if p.returncode:
            raise SystemExit(p.stdout + p.stderr)
        return json.loads(p.stdout)


def fills(result: dict) -> list:
    return [(f["time"][11:16], f["units"] / 50, f["price"], f["tag"]) for f in result["fills"]]


def flat(price: float, n: int) -> list:
    return [(price, price, price, price)] * n


def averages(tool: Tool, tree: Path):
    """The formulas once more, over the whole series instead of bar by bar."""
    rnd, rows, last = random.Random(5), [], 100.0
    for _ in range(80):
        path = [last]
        for _ in range(3):
            path.append(path[-1] + rnd.randint(-6, 6) * 0.25)
        rows.append((path[0], max(path), min(path), path[-1]))
        last = path[-1] + rnd.randint(-1, 1) * 0.25
    n = 5
    r = tool.chart(tree, "Averages", rows, spread=0, bar=1)["values"]
    c, h, l = [x[3] for x in rows], [x[1] for x in rows], [x[2] for x in rows]
    N = len(c)
    window = lambda x, t: x[t - n + 1:t + 1]
    want = [[0.0] * N for _ in range(12)]
    for t in range(N):
        if t >= n - 1:
            w = window(c, t)
            mean = sum(w) / n
            want[0][t] = mean
            want[2][t] = sum((i + 1) * x for i, x in enumerate(w)) / 15
            slope = sum((i - 2) * (x - mean) for i, x in enumerate(w)) / 10
            want[5][t] = mean + 2 * slope
            want[6][t] = math.sqrt(sum((x - mean) ** 2 for x in w) / n)
        want[1][t] = c[0] if t == 0 else want[1][t - 1] + (c[t] - want[1][t - 1]) * 2 / (min(n, t + 1) + 1)
        want[3][t] = c[0] if t == 0 else want[3][t - 1] + (c[t] - want[3][t - 1]) / n
        if t >= n - 1:
            want[4][t] = sum(c[:n]) / n if t == n - 1 else (want[4][t - 1] * (n - 1) + c[t]) / n
        want[11][t] = max(h[max(0, t - n + 1):t + 1]) - min(l[max(0, t - n + 1):t + 1])
    ranges = [h[0] - l[0]] + [max(h[t], c[t - 1]) - min(l[t], c[t - 1]) for t in range(1, N)]
    for t in range(n - 1, N):
        want[9][t] = sum(window(ranges, t)) / n
    side = 0
    for t in range(N):
        now = (c[t] > want[0][t]) - (c[t] < want[0][t])
        want[10][t] = 0 if not now or not side or now == side else -now
        side = now or side
    # directional movement: sums after Wilder, the first over the bars 1 to n
    up = [0.0] + [max(h[t] - h[t - 1], 0) if h[t] - h[t - 1] > l[t - 1] - l[t] else 0 for t in range(1, N)]
    down = [0.0] + [max(l[t - 1] - l[t], 0) if l[t - 1] - l[t] > h[t] - h[t - 1] else 0 for t in range(1, N)]
    def wilder(x):
        s = [0.0] * N
        s[n] = sum(x[1:n + 1])
        for t in range(n + 1, N):
            s[t] = s[t - 1] * (1 - 1 / n) + x[t]
        return s
    a, b, tr = wilder(up), wilder(down), wilder(ranges)
    dx = [0.0] * N
    for t in range(n, N):
        plus, minus = a[t] / tr[t], b[t] / tr[t]
        dx[t] = 100 * abs(plus - minus) / (plus + minus) if plus + minus else dx[t - 1]
    first = 2 * n - 1
    want[8][first] = sum(dx[n:2 * n]) / n
    for t in range(first + 1, N):
        want[8][t] = want[8][t - 1] + (dx[t] - want[8][t - 1]) / n
    names = ["simple", "exponential", "weighted", "Wilder", "smoothed", "linear regression", "standard deviation", "RSI", "ADX", "ATR", "crossing", "extremes"]
    for k, name in enumerate(names):
        if k == 7:
            continue
        check("study calculation: " + name, [t for t in range(N) if abs(r[k][t] - want[k][t]) > 1e-9][:5], [])
    # RSI: the average of a bar without a rise before it starts anew, so it is compared where both sides have moved
    u, d = [0.0], [0.0]
    au, ad = [0.0], [0.0]
    for t in range(1, N):
        x = c[t] - c[t - 1]
        u.append(max(x, 0))
        d.append(max(-x, 0))
        for s, av in ((u, au), (d, ad)):
            some = [y for y in s[max(0, t - n + 1):t + 1] if y]
            av.append((sum(some) / len(some) if some else 0.0) if av[-1] == 0 else av[-1] + (s[t] - av[-1]) / n)
        want[7][t] = 0 if t < n or au[t] == 0 else 100 if ad[t] == 0 else 100 - 100 / (1 + au[t] / ad[t])
    check("study calculation: RSI", [t for t in range(N) if abs(r[7][t] - want[7][t]) > 1e-9][:5], [])


def orders(tool: Tool, tree: Path):
    base = flat(100, 3)
    # bar 2 is closed when the minute 10:03 opens at 102: bought there at the ask, target 2.00 above the fill
    r = tool.chart(tree, "Bracket", base + [(102, 102, 102, 102), (102, 103, 102, 103), (103, 105, 103, 105), (105, 105, 105, 105), (105, 106, 105, 105)], bar=1)
    check("bracket: entry at the ask of the next bar, target at its price", fills(r), [("10:03", 2, 102.25, "BuyEntry"), ("10:05", -2, 104.25, "Target1")])
    check("bracket: what the study is told", r["said"], ["the target works at its price", "position 2 at 102.25, with orders 0", "last trade 200.00, today 200.00, flat 1"])
    check("bracket: refused", r["refused"], {"a further entry in the same direction": 1, "an exit without a position": 1, "one order per bar": 1})
    # stop 1.00 below the fill of 100.25: reached at a last price of 99.25, sold at the bid; a gap below it is sold at the new bid
    r = tool.chart(tree, "Bracket", base + [(100, 100, 98, 98)], bar=1)
    check("bracket: stop on the way", fills(r), [("10:03", 2, 100.25, "BuyEntry"), ("10:03", -2, 99.0, "Stop1")])
    r = tool.chart(tree, "Bracket", base + [(100, 100, 100, 100), (97, 98, 97, 98)], bar=1)
    check("bracket: stop behind a gap", fills(r)[:2], [("10:03", 2, 100.25, "BuyEntry"), ("10:04", -2, 96.75, "Stop1")])
    check("bracket: flat again before the study is called", fills(r)[2:], [("10:04", 2, 97.25, "BuyEntry")])

    path = base + [(100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 98, 98)]
    r = tool.chart(tree, "Window", path, bar=1, buttons="2", attach="4/8", from_="2026-03-02T10:01")
    check("trade window: its target of 4 ticks, once the button is pressed", fills(r), [("10:04", -1, 99.75, "SellEntry"), ("10:05", 1, 98.75, "Target1")])
    r = tool.chart(tree, "Window", path, bar=1, buttons="2", from_="2026-03-02T10:01")
    check("trade window: without attached orders the position stays", (fills(r), r["notes"]), ([("10:04", -1, 99.75, "SellEntry")],
          ["[TRADE-WINDOW] the study uses the attached orders of the user's trade window: there are none"]))
    check("button: without it nothing trades", fills(tool.chart(tree, "Window", path, bar=1, attach="4/8", from_="2026-03-02T10:01")), [])

    # three parts of one contract; the first target moves the stops of the others to the entry plus a tick
    r = tool.chart(tree, "Groups", base + [(100, 100, 100, 100), (100, 102, 100, 102), (102, 102, 99, 99)], bar=1)
    check("groups: break even after the first target", fills(r),
          [("10:03", 1, 100.25, "BuyEntry")] * 3 + [("10:04", -1, 101.25, "Target1"), ("10:05", -1, 100.25, "StopAll"), ("10:05", -1, 100.25, "StopAll")])
    r = tool.chart(tree, "Groups", base + [(100, 100, 97, 97)], bar=1)
    check("groups: the common stop", fills(r), [("10:03", 1, 100.25, "BuyEntry")] * 3 + [("10:03", -1, 98.0, "StopAll")] * 3)

    r = tool.chart(tree, "Reversal", base + flat(100, 2) + flat(101, 4), bar=1)
    check("reversal: two orders, the old stop is gone", fills(r),
          [("10:03", 2, 100.25, "BuyEntry"), ("10:05", -2, 100.75, "Reversal"), ("10:05", -2, 100.75, "SellEntry"), ("10:07", 2, 101.25, "Flatten")])

    # bought at 100.25, turned at 100.75, covered at 101.25: two contracts of 50 per point
    check("reversal: the statistics", r["said"], ["trades 2 won 50.00 lost -50.00 drawdown -50.00 worst day 0.00 today 2 filled 8"])
    check("reversal: an order for another symbol", r["refused"], {"an order for another symbol": 1})

    r = tool.chart(tree, "Oco", base + [(100, 104, 100, 104), (104, 106, 98, 98)], bar=1)
    check("OCO: the buy stop fills, the sell stop is gone", fills(r), [("10:03", 1, 103.25, "OCO buy"), ("10:04", -1, 105.25, "Target1")])
    r = tool.chart(tree, "Oco", base + [(100, 100, 98.5, 98.5), (98.5, 100, 98.5, 100)], bar=1)
    check("OCO: the sell stop with its own attached orders", fills(r), [("10:03", -1, 98.75, "OCO sell"), ("10:04", 1, 100.0, "Stop1")])

    path = base + [(100, 100, 100, 100), (100, 104, 100, 104), (104, 104, 102.5, 102.5), (102.5, 102.5, 95, 95)]
    r = tool.chart(tree, "Trailing", path, bar=1)
    check("trailing stop: 2.00 behind the best price", fills(r), [("10:03", 1, 100.25, "BuyEntry"), ("10:06", -1, 101.75, "Stop1")])
    r = tool.chart(tree, "Trailing", path, bar=1, input="0=1")
    check("triggered trailing stop: 1.00 behind once 3.00 are won", fills(r), [("10:03", 1, 100.25, "BuyEntry"), ("10:05", -1, 102.75, "Stop1")])
    r = tool.chart(tree, "Trailing", path, bar=1, input="0=2")
    check("step trailing stop: steps of 2.00", fills(r), [("10:03", 1, 100.25, "BuyEntry"), ("10:06", -1, 100.0, "Stop1")])

    day = [("2026-03-02T10:00", 100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 100, 100), (100, 100, 98, 99), (99, 99, 99, 99),
           (99, 99, 99, 99), ("2026-03-02T18:00", 100, 100, 88, 100), (100, 100, 100, 100)]
    r = tool.chart(tree, "Resting", day, bar=1)
    check("resting orders: moved by a change, one contract out, the day order ends with its session", fills(r),
          [("10:04", 3, 99.0, "BuyEntry"), ("10:06", -1, 98.75, "BuyExit")])


def bars(tool: Tool, tree: Path):
    # [MINUTE-ENDS] a call on the minute's high sells there; with calls at the open and the close only the high of 10:03 goes
    # unseen, the close of 10:04 is sold at its bid, and the stop still meets the high of 10:05
    rows = flat(100, 3) + [(100, 106, 100, 103), (103, 104, 103, 104), (104, 106, 103, 103)] + flat(103, 2)
    r = tool.chart(tree, "Fade", rows, bar=1)
    check("calls: on the path of a minute", fills(r)[:1], [("10:03", -1, 105.75, "SellEntry")])
    r = tool.chart(tree, "Fade", rows, bar=1, calls="ends")
    check("calls: at the ends of a minute", fills(r), [("10:04", -1, 103.75, "SellEntry"), ("10:05", 1, 105, "Stop1")])
    # bars of 5 minutes over the change of the session at 17:00 / 18:00
    rows = [("2026-03-02T16:50", 100, 100, 100, 100, 10)] + [(100 + i, 100 + i, 100 + i, 100 + i, 10) for i in range(1, 10)]
    rows += [("2026-03-02T17:30", 1, 1, 1, 1, 10), ("2026-03-02T18:00", 200, 200, 200, 200, 10)] + [(200, 200, 200, 200, 10)] * 6
    v = tool.chart(tree, "Manual", rows, bar=5, from_="2026-03-02T16:55")["values"]
    check("bars: change to the bar before", v[0][:4], [0, 5, 91, 0])
    check("bars: full recalculation only over the history", v[2][:4], [0, 0, 0, 0])
    check("bars: begin", v[3][:4], [16 * 3600 + 3000, 16 * 3600 + 3300, 18 * 3600, 18 * 3600 + 300])
    check("bars: the evening belongs to the next day", v[4][:4], [0, 0, 1, 1])
    check("bars: first bar of the day", v[5][:4], [0, 0, 2, 2])
    check("bars: bar at the start of a period", v[6][:4], [0, 0, 2, 2])
    # the last bar: called with its first price, not again while the price stays
    check("bars: volume", v[7][:4], [50, 50, 50, 2])
    check("bars: a chart in New York time", v[8][:4], v[3][:4])
    w = tool.chart(tree, "Manual", rows, bar=5, zone="America/Chicago", session="16:00-15:00")["values"]
    check("bars: a chart in Chicago time", w[8][:2], [x + 3600 for x in w[3][:2]])
    # called for the history, again when bar 1 is added, then as the last bar for 5 prices and once more when bar 2 begins
    check("bars: calls per bar", v[1][:4], [2, 6, 2, 1])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clang", default="C:/Program Files/LLVM/bin/clang++.exe" if sys.platform == "win32" else "clang++")
    ap.add_argument("--tool", default=str(REPO / "tools" / "SierraCorpus" / "bin" / "Release" / "SierraCorpus.exe"))
    ap.add_argument("--work", default=None)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="sierra_test_") as folder:
        args.work = args.work or folder
        tool = Tool(args)
        p = subprocess.run([args.tool, "test", "--tree", str(tool.tree("language"))], capture_output=True, text=True, encoding="utf-8")
        for line in p.stdout.splitlines():
            check("language: " + line.partition(":")[0], line.partition(": ")[2], "ok")
        tree = tool.tree("studies")
        averages(tool, tree)
        orders(tool, tree)
        bars(tool, tree)
    print(f"{len(bad)} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
