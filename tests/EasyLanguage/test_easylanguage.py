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
"""EasyLanguage: tools/EasyLanguage translates functions.els; the program runs on made bars and prints the language's standard
functions, which this file computes on its own. Also what the parser and the companion functions take.

  python -I tests/EasyLanguage/test_easylanguage.py"""
import datetime as dt
import math
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools" / "EasyLanguage"))
import el_translate  # noqa: E402

FAULTS = []


def check(what, good, more=""):
    print(("ok   " if good else "FAIL ") + what + ("" if good else "  " + str(more)[:600]))
    if not good:
        FAULTS.append(what)


def made_bars():
    """six days of 40 one-minute bars, prices in quarters: (time of the start, open, high, low, close, volume, last of the day)"""
    rnd, out, p = random.Random(7), [], 100.0
    for d in range(6):
        for m in range(40):
            o = p + rnd.choice((-0.25, 0, 0, 0.25))
            c = o + rnd.randint(-5, 5) / 4
            h, l = max(o, c) + rnd.randint(0, 3) / 4, min(o, c) - rnd.randint(0, 3) / 4
            out.append((dt.datetime(2026, 2, 2 + d, 9, 30) + dt.timedelta(minutes=m), o, h, l, c, rnd.randint(1, 50) * 4, m == 39))
            p = c
    return out


def translated(text, companions=None):
    code, report = el_translate.translate(text, companions)
    return code, [r for r in report if r["kind"] == "strategy"]


BARS = made_bars()
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    code, report = translated((HERE / "functions.els").read_text(encoding="utf-8"))
    check("one strategy, its late declaration included", len(report) == 1 and report[0]["status"] == "ok", report)
    (tmp / "El.cs").write_text(code, encoding="utf-8")
    (tmp / "bars.txt").write_text("".join(f"{t:%Y-%m-%dT%H:%M} {o} {h} {l} {c} {v} {int(e)}\n" for t, o, h, l, c, v, e in BARS), encoding="utf-8")
    p = subprocess.run(["dotnet", "run", "--project", str(HERE / "EasyLanguageTest.csproj"), f"-p:ElSource={tmp / 'El.cs'}", "--", str(tmp / "bars.txt")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = p.stdout
seen = {}
for line in out.splitlines():
    m = re.match(r"(?:more +|last +)?(\d{7}) +(\d{3,4}) +(.*)", line)
    if m:
        if seen and (int(m.group(1)), int(m.group(2))) < max(seen):
            seen.clear()         # the study started again with more bars back
        seen.setdefault((int(m.group(1)), int(m.group(2))), {}).update((a + ("5m" if a == "mid" and line.startswith("last") else ""), float(b)) for a, b in re.findall(r"(\w+)= *(-?[\d.]+(?:E-?\d+)?)", m.group(3)))
seen = {k: v for k, v in seen.items() if "none" in v}
check("the program ran", p.returncode == 0 and len(seen) > 100, (p.returncode, out[-500:], p.stderr[-500:]))

O, H, L, C, V = ([b[k] for b in BARS] for k in range(1, 6))
T = [b[0] + dt.timedelta(minutes=1) for b in BARS]
KEY = [((t.year - 1900) * 10000 + t.month * 100 + t.day, t.hour * 100 + t.minute) for t in T]
first = next((i for i, k in enumerate(KEY) if k in seen), 0)      # the first bar after the bars back the program needs


def smoothed(x, start, f):
    """from the first bar on: start(i), then f(i, the value before)"""
    out = {first: start(first)}
    for i in range(first + 1, len(x)):
        out[i] = f(i, out[i - 1])
    return out


def avg(x, i, n):
    return sum(x[i - k] for k in range(n)) / n


def k_of(i, n, h=H, l=L, c=C):
    hi, lo = max(h[i - n + 1:i + 1]), min(l[i - n + 1:i + 1])
    return 100 * (c[i] - lo) / (hi - lo) if hi > lo else 0


TR = [H[0] - L[0]] + [max(H[i], C[i - 1]) - min(L[i], C[i - 1]) for i in range(1, len(C))]
UP = [0] + [H[i] - H[i - 1] if H[i] - H[i - 1] > max(0, L[i - 1] - L[i]) else 0 for i in range(1, len(C))]
DN = [0] + [L[i - 1] - L[i] if L[i - 1] - L[i] > max(0, H[i] - H[i - 1]) else 0 for i in range(1, len(C))]
X = range(len(C))
fastk = [k_of(i, 5) if i >= 4 else 0 for i in X]
fastd = smoothed(C, lambda i: fastk[i], lambda i, a: a + (fastk[i] - a) / 2)
slowd = smoothed(C, lambda i: fastd[i], lambda i, a: a + (fastd[i] - a) / 2)
ema = {n: smoothed(C, lambda i: C[i], lambda i, a: a + 2 / (n + 1) * (C[i] - a)) for n in (4, 9)}
wild = {k: smoothed(C, lambda i: avg(x, i, 6), lambda i, a: a + (x[i] - a) / 6) for k, x in (("up", UP), ("dn", DN), ("tr", TR))}
plus, minus = ({i: 100 * wild[k][i] / wild["tr"][i] for i in wild[k]} for k in ("up", "dn"))
dx = {i: 100 * abs(plus[i] - minus[i]) / (plus[i] + minus[i]) if plus[i] + minus[i] else 0 for i in plus}
ax = smoothed(C, lambda i: dx[i], lambda i, a: a + (dx[i] - a) / min(6, i - first + 1))
smooth = smoothed(C, lambda i: avg(C, i, 5), lambda i, a: a + (C[i] - a) / 5)
volat = smoothed(C, lambda i: avg(TR, i, 5), lambda i, a: a + (TR[i] - a) / 5)
ad = smoothed(C, lambda i: (C[i] - O[i]) / (H[i] - L[i]) * V[i] if H[i] > L[i] else 0, lambda i, a: a + ((C[i] - O[i]) / (H[i] - L[i]) * V[i] if H[i] > L[i] else 0))
sign = [0] + [(C[i] > C[i - 1]) - (C[i] < C[i - 1]) for i in range(1, len(C))]
obv = smoothed(C, lambda i: sign[i] * V[i], lambda i, a: a + sign[i] * V[i])
sar, side, ep, af = {}, 0, 0, 0
for i in range(first, len(C)):
    if i == first:
        side, af = (1 if C[i] >= C[i - 1] else -1), 0.02
        ep, sar[i] = (max(H[i], H[i - 1]), min(L[i], L[i - 1])) if side == 1 else (min(L[i], L[i - 1]), max(H[i], H[i - 1]))
        continue
    s = sar[i - 1] + af * (ep - sar[i - 1])
    s = min(s, L[i - 1], L[i - 2]) if side == 1 else max(s, H[i - 1], H[i - 2])
    if side == 1 and L[i] <= s:
        side, s, ep, af = -1, max(ep, H[i]), L[i], 0.02
    elif side == -1 and H[i] >= s:
        side, s, ep, af = 1, min(ep, L[i]), H[i], 0.02
    elif side == 1 and H[i] > ep or side == -1 and L[i] < ep:
        ep, af = (H[i] if side == 1 else L[i]), min(af + 0.02, 0.2)
    sar[i] = s


def mfi(i):
    tp = [(H[j] + L[j] + C[j]) / 3 for j in range(i - 6, i + 1)]
    up = sum(tp[j] * V[i - 6 + j] for j in range(1, 7) if tp[j] > tp[j - 1])
    al = sum(tp[j] * V[i - 6 + j] for j in range(1, 7) if tp[j] != tp[j - 1])
    return 100 * up / al if al else 0


def corr(i, n=10):
    a, b = C[i - n + 1:i + 1], V[i - n + 1:i + 1]
    ma, mb = sum(a) / n, sum(b) / n
    d = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / d if d else 0


def slope(i, n=6):
    y = C[i - n + 1:i + 1]
    return sum((k - (n - 1) / 2) * v for k, v in enumerate(y)) / sum((k - (n - 1) / 2) ** 2 for k in range(n))


def swing(i, occur, x, strength, length, up):
    n = 0
    for j in range(strength, length):
        a = [x[i - j + k] for k in range(1, strength + 1)]
        b = [x[i - j - k] for k in range(1, strength + 1)]
        v = x[i - j]
        if all(y < v for y in a) and all(y <= v for y in b) if up else all(y > v for y in a) and all(y >= v for y in b):
            n += 1
            if n == occur:
                return v
    return -1


def day(i, back):
    """the bars of the day `back` days before the bar's, from the first bar calculated"""
    days = sorted({T[j].date() for j in range(first, i + 1)})
    return [j for j in range(first, i + 1) if T[j].date() == days[-1 - back]] if back < len(days) else []


FIVE = []        # (end, high, low, close)
for t, o, h, l, c, v, e in BARS:
    end = t + dt.timedelta(minutes=5 - t.minute % 5)
    if not FIVE or FIVE[-1][0] != end:
        FIVE.append([end, h, l, c])
    FIVE[-1][1:] = [max(FIVE[-1][1], h), min(FIVE[-1][2], l), c]
wrong = {}
for i in range(first, len(C)):
    f = max(j for j, x in enumerate(FIVE) if x[0] <= T[i])
    hd, ld = day(i, 1), day(i, 0)
    # a variable of data 2 starts with the bar it is first set on
    f0 = max(j for j, x in enumerate(FIVE) if x[0] <= T[first])
    want = {"fastk": fastk[i], "fastd": fastd[i], "slowd": slowd[i], "macd": ema[4][i] - ema[9][i], "kf": k_of(i, 7),
            "kd": None, "ksd": None, "p": plus[i], "m": minus[i], "dx": dx[i], "ax": ax[i], "axr": (ax[i] + ax[i - 5]) / 2 if i - first + 1 > 6 else ax[i],
            "smooth": smooth[i], "volat": volat[i], "adx": ax[i], "plus": plus[i], "minus": minus[i], "sar": sar[i],
            "mid": (max(C[i - 6:i + 1]) + min(C[i - 6:i + 1])) / 2, "kelt": avg(C, i, 5) + 1.5 * avg(TR, i, 5), "mfi": mfi(i), "ad": ad[i],
            "obv": obv[i], "ups": sum(C[i - k] > C[i - k - 1] for k in range(8)), "slope": slope(i), "corr": corr(i), "swh": swing(i, 1, H, 2, 12, True),
            "swl": swing(i, 2, L, 1, 12, False), "hd": max(H[j] for j in hd) if hd else -1, "ld": min(L[j] for j in ld), "od": O[ld[0]],
            "cd": C[hd[-1]] if hd else -1, "ls": min(L[j] for j in hd) if hd else -1, "range": H[i] - L[i], "th": max(H[i], C[i - 1]), "tl": min(L[i], C[i - 1]),
            "alpha": 0.2, "five": FIVE[f][3], "before": FIVE[f - 1][3] if f - 1 >= f0 else 0, "avg5": sum(FIVE[f - k][3] for k in range(3)) / 3,
            "k5": k_of(f, 4, *[[x[k] for x in FIVE] for k in (1, 2, 3)]), "slow2": FIVE[f - 1][3], "points": 5, "loops": 4,
            "dow": T[i].isoweekday() % 7, "day": T[i].day, "year": 126, "mins": T[i].hour * 60 + T[i].minute,
            "later": (T[i] + dt.timedelta(minutes=45)).hour * 100 + (T[i] + dt.timedelta(minutes=45)).minute,
            "jul": (T[i].date() - dt.date(1899, 12, 30)).days, "mid5m": 3, "in": 3, "num": 2.5, "status": 2, "none": -1}
    num = [C[i - k] - min(L[i - k - 6:i - k + 1]) for k in range(3 + 3)]
    den = [max(H[i - k - 6:i - k + 1]) - min(L[i - k - 6:i - k + 1]) for k in range(3 + 3)]
    kd = [100 * sum(num[k:k + 3]) / sum(den[k:k + 3]) for k in range(4)]
    want["kd"], want["ksd"] = (kd[0] if i >= first + 2 else None), (sum(kd) / 4 if i >= first + 5 else None)      # sums of variables: 0 before the first bar
    got = seen.get(KEY[i], {})
    for name, x in want.items():
        if x is not None and (name not in got or abs(got[name] - x) > 1e-3 * max(1, abs(x)) * (1 if name == "fastk" else 1e-3)):
            wrong.setdefault(name, []).append((str(T[i]), x, got.get(name)))
check(f"the standard functions on {len(C) - first} bars", not wrong, {k: (len(v), v[:2]) for k, v in wrong.items()})
fills = re.search(r"^fills (.*)$", out, re.M)
at = [C[first + 44], O[first + 49], O[first + 60], O[first + 68]]
check("orders with their number after `this bar`, all contracts, a name from an input",
      fills and [x.split()[:2] for x in fills.group(1).split(" | ")] == [["2", f"{at[0]:g}"], ["-2", f"{at[1]:g}"], ["-3", f"{at[2]:g}"], ["3", f"{at[3]:g}"]]
      and "abx" in fills.group(1), (fills and fills.group(1), at))

code, report = translated("vars: s(0);\ns = My_Signal(10, s);\nif s > 0 then buy next bar at market;\n",
                          {"mysignal": "[LegacyColorValue = true];\ninputs: n(numericsimple), last(numericref);\nlast = Average(Close, n);\nMy_Signal = Close - last;"})
check("a function of the author's folder, an input by reference", report and report[0]["status"] == "ok" and report[0]["functions"] == ["my_signal"], report)
code, report = translated("if Other_Function(3) > 0 then buy next bar at market;\n")
check("a function nobody has is named", report and "Other_Function" in str(report[0].get("error")), report)
print("all passed" if not FAULTS else f"{len(FAULTS)} faults")
sys.exit(bool(FAULTS))
