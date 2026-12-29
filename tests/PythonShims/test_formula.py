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
"""Checks of the layer for the Chinese formula languages (quantrolean_shims/formula.py, formula_market.py, formula_studies.py, tradeblazer.py, run_formula.py)
on bars made up here: the grammar, the functions against pandas, the order rules.

  python tests/PythonShims/test_formula.py"""
import json
import math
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

from quantrolean_shims import formula, formula_market, tradeblazer  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


T0 = 1736942400     # 15.01.2025 12:00 UTC


def market(rows, minutes=60, **more):
    x = np.array(rows, float)
    t = T0 + 60 * minutes * np.arange(len(x))
    m = formula_market.Market("TEST", minutes, [t, *x.T[:4], x.T[4] if x.shape[1] > 4 else np.full(len(x), 10.0)], T0, **more)
    return m


def unit(text):
    u = formula.units(text)
    assert u, "no formula with orders"
    assert not u[0].error, u[0].error
    return u[0]


def fills(text, rows, minutes=60, **more):
    """[(bars since the first, lots, price)]"""
    u, m = unit(text), market(rows, minutes, **more)
    when, q, price, _, _ = formula_market.run(u, formula_market.build(u), m)
    return [(int((w - T0) // (60 * minutes)), round(float(a), 6), round(float(p) / m.scale, 6)) for w, a, p in zip(when, q, price)]


def worth(lines, rows):
    """what each name of a formula is worth on every bar, in the market's own prices"""
    u, m = unit(lines + "1<0,BK;"), market(rows)
    m.o, m.h, m.l, m.c = (a / m.scale for a in (m.o, m.h, m.l, m.c))
    n = len(m.t)
    A = np.full((u.arrays, n), math.nan)
    formula_market.build(u)(0, np.arange(n), m.o, m.h, m.l, m.c, m.v, m.o, m.h, m.l, m.c, m.v, m.T, A, 60, 1.0, False, 1, 1, False, np.zeros(9, np.int64), np.zeros(9))
    return {k: A[i] for k, i in u.places.items()}


# ------------------------------------------------------------------------------------------------ the functions
rng = np.random.default_rng(5)
c = 100 + np.cumsum(rng.normal(0, 1, 160))
o = np.r_[100, c[:-1]]
h, l = np.maximum(o, c) + rng.random(160), np.minimum(o, c) - rng.random(160)
v = rng.integers(1, 50, 160).astype(float)
ROWS = np.c_[o, h, l, c, v]
C, H, L, V = (pd.Series(x) for x in (c, h, l, v))
ups = (C > C.shift(1)).to_numpy()
last = np.array([next((float(j) for j in range(i + 1) if ups[i - j]), math.nan) for i in range(160)])
run = np.array([next((j for j in range(i + 1) if not ups[i - j]), i + 1) for i in range(160)], float)


def smoothed(x, a):
    y = [x[0]]
    for q in x[1:]:
        y.append(a * q + (1 - a) * y[-1])
    return np.array(y)


WANT = {
    "MA(C,5)": C.rolling(5).mean(), "EMA(C,9)": C.ewm(span=9, adjust=False).mean(), "SMA(C,6,2)": smoothed(c, 2 / 6), "DMA(C,0.3)": smoothed(c, 0.3),
    "WMA(C,4)": C.rolling(4).apply(lambda x: x @ np.arange(1, 5) / 10), "REF(C,3)": C.shift(3), "HHV(H,7)": H.rolling(7, 1).max(), "LLV(L,7)": L.rolling(7, 1).min(), "HV(H,7)": H.rolling(7, 1).max().shift(1),
    "LV(L,7)": L.rolling(7, 1).min().shift(1), "HHV(H,0)": H.cummax(), "SUM(V,5)": V.rolling(5, 1).sum(), "SUM(V,0)": V.cumsum(), "COUNT(C>REF(C,1),6)": pd.Series(ups * 1.0).rolling(6, 1).sum(),
    "STD(C,8)": C.rolling(8).std(), "STDP(C,8)": C.rolling(8).std(ddof=0), "VAR(C,8)": C.rolling(8).var(), "AVEDEV(C,8)": C.rolling(8).apply(lambda x: abs(x - x.mean()).mean()),
    "SLOPE(C,6)": C.rolling(6).apply(lambda x: np.polyfit(np.arange(6), x, 1)[0]), "FORCAST(C,6)": C.rolling(6).apply(lambda x: np.polyval(np.polyfit(np.arange(6), x, 1), 5)),
    "BARSLAST(C>REF(C,1))": last, "BARSLASTCOUNT(C>REF(C,1))": run, "HHVBARS(H,7)": H.rolling(7, 1).apply(lambda x: float(np.argmax(x.to_numpy()[::-1]))), "MAX(C,REF(C,1))": C.combine(C.shift(1), max).where(C.shift(1).notna()),
    "IFELSE(C>O,1,-1)": np.where(c > o, 1, -1), "ABS(C-O)": abs(c - o), "MEDIAN(C,5)": C.rolling(5).median(), "CROSS(C,MA(C,5))": ((C > C.rolling(5).mean()) & (C.shift(1) <= C.rolling(5).mean().shift(1))) * 1.0,
    "CROSSDOWN(C,MA(C,5))": ((C < C.rolling(5).mean()) & (C.shift(1) >= C.rolling(5).mean().shift(1))) * 1.0, "EVERY(C>O,2)": (pd.Series((c > o) * 1.0).rolling(2).sum() == 2) * 1.0, "BARPOS": np.arange(1, 161),
    "VALUEWHEN(C>REF(C,1),C)": C.where(ups).ffill(), "ROUND(C,1)": np.floor(c * 10 + 0.5) / 10, "COVAR(C,V,5)": C.rolling(5).cov(V, ddof=0), "CORRELATION(C,V,5)": C.rolling(5).corr(V),
}
got = worth("".join(f"X{i}:={k};" for i, k in enumerate(WANT)), ROWS)
for i, (k, w) in enumerate(WANT.items()):
    w = np.asarray(w, float)
    check(k, np.allclose(got[f"X{i}"], w, equal_nan=True, atol=1e-8), f"{got[f'X{i}'][-3:]} {w[-3:]}")

# ------------------------------------------------------------------------------------------------ the grammar
up, dn, flat = (10, 12, 9, 11), (11, 12, 8, 9), (10, 10, 10, 10)
check("every way to give a name a value", list(worth("a:=1;b:a+1;c1^^b*2,COLORRED;d..c1-1;", [up] * 2)["D"]) == [3, 3])
check("wide characters, comments", fills("A\uff1a=MA\uff08C\uff0c1\uff09\uff1b//x,BK;\n{C>O,SK;}C\uff1eO\uff0cBK\uff1b(* C>O,SP; *)", [up] * 2) == [(1, 1, 10)])
check("no semicolon at the end of a line", fills("A:=MA(C,1)\nC>O,BK\nAUTOFILTER", [up] * 2) == [(1, 1, 10)])
check("AND, OR and their signs", list(worth("A:=C>O AND C<O OR 1=1;B1:=C>O&&C<O;D:=C<O||C>O;E:=NOT(C>O);", [up] * 2)[k][1] for k in ("A", "B1", "D", "E")) == [1, 0, 1, 0])
check("Tongdaxin's words", fills("ENTERLONG:C>O,LINETHICK0;\nEXITLONG:C<O;", [up, dn, flat]) == [(1, 1, 11), (2, -1, 10)])
check("a parameter from the page's table", unit("|Argument|Default|Description|\n|----|----|----|\n|LEN|35|bars|\n``` pascal\nC>MA(C,LEN),BK;\n```").asked == {"LEN": 35})
check("a parameter from a comment", unit("//N7 1 50 12\nC>MA(C,N7),BK;").asked == {"N7": 12})
check("a name without any value", formula.units("C>MA(C,WHATISTHIS),BK;")[0].error == "no value for WHATISTHIS")
check("[NO-LOOK-AHEAD]", "looks ahead" in formula.units("X:=ZIG(3,5);X>REF(X,1),BK;")[0].error and "looks ahead" in formula.units("BACKSET(C>O,3),BK;")[0].error)
check("[NOT-IN-BARS]", "not in bars" in formula.units("OPI>REF(OPI,1),BK;")[0].error)
check("no orders, no strategy", formula.units("X:MA(C,5);") == [])

# ------------------------------------------------------------------------------------------------ the orders
check("filled at the next open", fills("C>O,BK;C<O,SP;AUTOFILTER;", [up, flat, dn, (13, 14, 12, 13)]) == [(1, 1, 10), (3, -1, 13)])
check("[AUTOFILTER] one opening, then one closing", fills("C>O,BK;C>O,SK;C<O,SP;AUTOFILTER;", [up, up, up, dn, dn, flat]) == [(1, 1, 10), (4, -1, 11)])
check("BPK and SPK turn the position round", fills("C>O,BPK;C<O,SPK;AUTOFILTER;", [up, up, dn, dn, up, flat]) == [(1, 1, 10), (3, -2, 11), (5, 2, 10)])
check("the same line once in a row", fills("C>O,BK(1);C<O,SP(1);", [up, up, up, dn, flat]) == [(1, 1, 10), (4, -1, 10)])
check("TRADE_AGAIN", fills("C>O,BK(1);C<O,SP(BKVOL);TRADE_AGAIN(2);", [up, up, up, dn, flat]) == [(1, 1, 10), (2, 1, 10), (4, -2, 10)])
check("one signal a bar, the first line", fills("C>O,BK(1);C>O,SK(1);", [up, flat]) == [(1, 1, 10)])
check("SP only closes what was bought", fills("C<O,BK(1);C>O,SP(1);C>O,BP(1);", [up, up]) == [])
check("BKPRICE is the close of its bar, BKHIGH from the bar after it", fills("C>O,BK;BKPRICE=11 AND BKHIGH=15,SP;AUTOFILTER;".replace("=11", "/C=11/12").replace("=15", "/C=15/12"), [up, (10, 15, 9, 9.5), (12, 13, 11, 12), flat]) == [(1, 1, 10), (3, -1, 10)])
check("BARSBK", fills("C>O,BK;BARSBK>=2,SP;AUTOFILTER;", [up, flat, flat, (13, 13, 13, 13)]) == [(1, 1, 10), (3, -1, 13)])
check("lots as parts of the first", fills("C>O,BK(50);C<O,SP(20);", [up, dn, flat]) == [(1, 1, 11), (2, -0.4, 10)])
check("CLOSEOUT", fills("C>O,SK(2);C<O,CLOSEOUT;", [up, dn, flat]) == [(1, -1, 11), (2, 1, 10)])
check("IF THEN BEGIN END ELSE", fills("IF C>O THEN BEGIN 1,BK(1); X:=1; END ELSE BEGIN 1,SP(1); END", [up, dn, flat]) == [(1, 1, 11), (2, -1, 10)])
check("VARIABLE keeps its value", fills("VARIABLE:N9:=0; N9:=N9+1; N9=3,BK;", [flat] * 4) == [(3, 1, 10)])
fine = [[T0 + 60 * i for i in range(120)]] + [[10.0 + (i % 60 == 20) for i in range(120)]] * 4 + [[1.0] * 120]
live = unit("C>O,BK;C<=O,SP;AUTOFILTER;MULTSIG(0,0,2,0);")
m = market([(10, 11, 10, 10)] * 2, fine=fine)
when, q, price, _, _ = formula_market.run(live, formula_market.build(live), m)
check("[MULTSIG] every minute, so many a bar", [(int(w - T0) // 60, float(a)) for w, a in zip(when, q)] == [(21, 1), (22, -1), (81, 1), (82, -1)], str(list(zip(when - T0, q))))
day = [(100 + i % 7, 101 + i % 7, 99 + i % 7, 100 + i % 7) for i in range(24 * 4)]
m = market(day, 15, day=True)      # Wednesday 07:00 to Thursday 07:00 in New York
check("[CHINESE-DAY]", len(m.t) == 24 and m.T[1, 0] == 900 and m.T[1, -1] == 1445 and m.T[10, -1] == 0 and m.T[8, -1] == 24, str(m.T[:, [0, -1]]))
u = unit("TIME=1430,BK;CLOSEMINUTE<=15,SP;AUTOFILTER;")
when, q, _, _, _ = formula_market.run(u, formula_market.build(u), m)
check("the clock", u.day and [int(w - T0) // 60 for w in when] == [495, 510] and list(q) == [1, -1], str((when - T0) // 60))


# ------------------------------------------------------------------------------------------------ TradeBlazer
def tb(body, minutes, declared="", params="", **more):
    """[(minutes since the first, lots, price)] of a script on bars of an hour made of these closes of minutes"""
    x = np.asarray(minutes, float)
    n, o = len(x) // 60, np.r_[x[0], x[:-1]]
    t, hi, lo = T0 + 60 * np.arange(len(x)), np.maximum(o, x), np.minimum(o, x)
    z = [a.reshape(n, 60) for a in (o, hi, lo, x)]
    m = formula_market.Market("TEST", 60, [t[::60], z[0][:, 0], z[1].max(1), z[2].min(1), z[3][:, -1], np.full(n, 60.0)], T0, fine=[t, o, hi, lo, x, np.ones(len(x))], **more)
    m.scale, m.fine = 1.0, (t, np.arange(len(x)) // 60, o, hi, lo, x, np.ones(len(x)))
    us = tradeblazer.units("Params\n" + params + "\nVars\n Numeric unused(0);\n" + declared + "\nBegin\n" + body + "\nEnd\n")
    assert us and not us[0].error, us and us[0].error
    when, q, price, _, _ = tradeblazer.run(us[0], tradeblazer.build(us[0]), m)
    return [(int(w - T0) // 60, round(float(a), 6), round(float(p), 6)) for w, a, p in zip(when, q, price)]


hill = np.r_[np.full(60, 10.0), np.linspace(10, 16, 61)[1:], np.linspace(16, 4, 121)[1:]]        # 10, up to 16 in the second hour, down to 4 in the next two
check("a break is bought in its minute", tb("If(MarketPosition==0 && High>=12) Buy(1,12);", hill) == [(79, 1, 12)])
check("[AT-MARKET] a price that has passed is not given", tb("If(MarketPosition==0 And Close>=14) { Buy(1,12); }", hill) == [(99, 1, 14)])
check("at the close of the bar", tb("If(MarketPosition==0 && Close>Close[1]) Buy(1,Close);", hill) == [(119, 1, 16)])
check("Sell, SellShort turns the position", tb("If(High>=12 && CurrentBar==1) Buy(1,12); If(MarketPosition==1 && Low<=10 && CurrentBar>1) SellShort(1,10);", hill) == [(79, 1, 12), (179, -2, 10)])
check("a line sends one order a bar", tb("If(High>=12 && CurrentBar==1) Buy(1,12); If(MarketPosition==1 && Close>=13) Sell(0,13);", hill) == [(79, 1, 12), (89, -1, 13)])
check("[ONE-UNIT]", tb("If(CurrentBar>0 && CurrentBar<3) Buy(1,Open);", hill) == [(60, 1, 10.1)] and len(tb("If(CurrentBar>0 && CurrentBar<3 && CurrentContracts<5) Buy(1,Open);", hill)) == 2)
check("a series keeps its value, starts anew every minute", tb("n1=n1+1; If(n1==3) Buy(1,Open);", hill, "NumericSeries n1(0);") == [(120, 1, 15.9)])
check("a number begins anew every run", tb("k1=k1+1; If(k1==2) Buy(1,Open); If(CurrentBar==2) Buy(1,Open);", hill, "Numeric k1(0);") == [(120, 1, 15.9)])
check("EntryPrice, BarsSinceEntry", tb("If(CurrentBar==1) Buy(1,Open); If(BarsSinceEntry>=2 && Low<EntryPrice) Sell(0,EntryPrice);", hill) == [(60, 1, 10.1), (180, -1, 9.9)])
check("else, braces, for, a parameter", tb("s1=0; For i1=1 To N9 { s1=s1+i1; } If(s1==6) { If(CurrentBar==9) Buy(1,Open); Else { SellShort(1,Open); } }", hill, "Numeric s1(0); Numeric i1(0);", "Numeric N9(3);") == [(0, -1, 10)])
check("HighD, Highest", tb("If(CurrentBar==3 && Highest(High,3)==16 && HighD(0)==16 && Highest(High[1],2)==16) Buy(1,Open);", hill) == [(180, 1, 9.9)])
check("a second market is refused", tradeblazer.units("Params\nVars\nBegin\nIf(data2.Close>1) Buy(1,Close);\nEnd")[0].error == "another market (data2)")

# ------------------------------------------------------------------------------------------------ the worker
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    n = 3000
    x = 100 + np.cumsum(rng.normal(0, 0.3, n))
    np.savez(d / "XAUUSD_1h.npz", time=T0 + 3600 * np.arange(n), o=np.r_[100, x[:-1]], h=np.maximum(np.r_[100, x[:-1]], x) + 0.1, l=np.minimum(np.r_[100, x[:-1]], x) - 0.1, c=x, v=np.full(n, 5.0))
    (d / "s.txt").write_bytes("\u5747\u7ebf:MA(C,5);//\u5747\u7ebf\r\nCROSSUP(C,\u5747\u7ebf),BPK;\r\nCROSSDOWN(C,\u5747\u7ebf),SPK;\r\nAUTOFILTER;".encode("gb18030"))
    r = subprocess.run([sys.executable, "-I", "-B", str(SHIMS / "quantrolean_shims" / "run_formula.py"), "--file", str(d / "s.txt"), "--run-dir", str(d / "out"), "--bars", str(d), "--markets", "XAUUSD", "--timeframes", "1h", "--start", "2025-01-01", "--trades"],
                       capture_output=True, text=True)
    res = json.loads((d / "out" / "result.json").read_text(encoding="utf-8")) if not r.returncode else {"results": []}
    one = (res["results"] or [{}])[0]
    check("the worker", res.get("status") == "ok" and one.get("trades", 0) > 100 and abs(sum(t[5] for t in one["trade_list"]) - one["net"]) < 1e-3 and one["equity_dd"] > 0, r.stderr[-300:] or str(res)[:300])

print("all good" if not bad else f"{len(bad)} FAILED: {bad}")
sys.exit(bool(bad))
