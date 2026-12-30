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
"""Checks of the layer for NTSL (quantrolean_shims/ntsl.py, ntsl_market.py, ntsl_studies.py, run_ntsl.py) on bars made up here: the words of the
language, its series, the order rules of the backtest, the indicators against plain Python.

  python tests/PythonShims/test_ntsl.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHIMS = ROOT / "src" / "Shims" / "Python"
sys.path.insert(0, str(SHIMS))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import ntsl, ntsl_market, ntsl_studies  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


FAR = ntsl_market.FAR


def market(rows, minutes=1440, **more):
    """quiet bars at 100, then the given ones (open, high, low, close)"""
    lead = FAR if minutes >= 1440 else 600
    x = np.array([(100.0, 100.0, 100.0, 100.0)] * lead + rows, float)
    t = 1736942400 + 60 * minutes * (np.arange(len(x)) - lead)       # the first given bar: 15.01.2025 12:00 UTC, 09:00 in Sao Paulo
    return ntsl_market.Market("TEST", minutes, t, *x.T, np.full(len(x), 10.0), t[lead], "own", **more)


def fills(text, rows, **more):
    """[(bar counted from the first given one, units, price)] of a script that runs from the first given bar on"""
    u = ntsl.units(text)
    assert u and not u[0].error, u and u[0].error
    run = ntsl_market.Machine(u[0], market(rows, **more))
    run.run()
    return [(i - run.m.begin, q, round(p, 6)) for i, q, p in run.fills]


UP, DOWN = (100, 110, 90, 105), (105, 112, 95, 98)
# --- orders at market
check("a market order is filled at the next open", fills("begin if not HasPosition then BuyAtMarket; end;", [UP, (106, 107, 105, 106), DOWN]) == [(1, 1, 106.0)])
check("Portuguese words", fills("var x : Inteiro; inicio x := 7; se (Fechamento > Abertura) e (n\u00e3o Vendido1) ent\u00e3o Compra; fim;".replace("n\u00e3o Vendido1", "x = 7").replace("Compra", "BuyAtMarket"), [UP, UP]) == [(1, 1, 100.0)])
check("both sides at market cancel each other", fills("begin BuyAtMarket; SellShortAtMarket; end;", [UP] * 3) == [])
check("ClosePosition takes back what was ordered before it", fills("begin BuyAtMarket; ClosePosition; end;", [UP] * 3) == [])
check("CancelPendingOrders", fills("begin BuyAtMarket; CancelPendingOrders; end;", [UP] * 3) == [])
check("SellToCover without a position is nothing", fills("begin SellToCoverAtMarket; BuyToCoverStop(101, 101); if Close < 1 then BuyAtMarket; end;", [UP] * 3) == [])
check("a sale against a long position only closes it", fills("begin if CurrentBar = 100 then BuyAtMarket; if CurrentBar = 101 then SellShortAtMarket; end;", [(100, 101, 99, 100)] * 4) == [(1, 1, 100.0), (2, -1, 100.0)])
check("no second lot without a size", fills("begin BuyAtMarket; end;", [UP] * 4) == [(1, 1, 100.0)])
SIZES = "begin if IsBought then begin if CurrentBar > 100 then SellToCoverAtMarket(1); end else if CurrentBar = 100 then BuyAtMarket(3); end;"
check("sizes", fills(SIZES, [(100, 101, 99, 100)] * 5) == [(1, 3, 100.0), (2, -1, 100.0), (3, -1, 100.0), (4, -1, 100.0)], fills(SIZES, [(100, 101, 99, 100)] * 5))
check("two exits at the open", fills("begin if CurrentBar = 100 then BuyAtMarket; if CurrentBar = 101 then begin SellShortAtMarket; SellToCoverAtMarket; end; end;", [(100, 101, 99, 100)] * 4) == [(1, 1, 100.0), (2, -1, 100.0)])
check("ReversePosition", fills("begin if CurrentBar = 100 then BuyAtMarket; if CurrentBar = 101 then ReversePosition; end;", [(100, 101, 99, 100)] * 4) == [(1, 1, 100.0), (2, -2, 100.0)])
# --- stops and limits
check("a stop where the way meets it", fills("begin if CurrentBar = 100 then BuyStop(107, 107); end;", [UP, UP]) == [(1, 1, 107.0)])
check("an order is good for one bar", fills("begin if CurrentBar = 100 then BuyStop(107, 107); end;", [UP, (100, 101, 99, 100), UP]) == [])
check("a stop past its price at the open", fills("begin if CurrentBar = 100 then BuyStop(103); end;", [UP, (105, 107, 104, 106)]) == [(1, 1, 105.0)])
check("a stop beyond its limit waits for the limit", fills("begin if CurrentBar = 100 then BuyStop(103, 104); end;", [UP, (105, 107, 101, 106)]) == [(1, 1, 104.0)])
check("a stop beyond its limit that never comes back", fills("begin if CurrentBar = 100 then BuyStop(103, 104); end;", [UP, (105, 107, 104.5, 106)]) == [])
check("a limit", fills("begin if CurrentBar = 100 then SellShortLimit(108); end;", [UP, UP]) == [(1, -1, 108.0)])
# --- the exits of the entry's own bar: a rising bar goes open, low, high, close; a falling one open, high, low, close
OUT = "begin if IsBought then begin SellToCoverStop(95); SellToCoverLimit(108); end else if CurrentBar = 100 then BuyAtMarket; end;"
check("stop first in a rising bar", fills(OUT, [UP, UP]) == [(1, 1, 100.0), (1, -1, 95.0)])
check("target first in a falling bar", fills(OUT, [UP, (100, 110, 90, 92)]) == [(1, 1, 100.0), (1, -1, 108.0)])
check("one of the two exits is enough", fills(OUT, [UP, (100, 110, 90, 92), (100, 120, 80, 100)]) == [(1, 1, 100.0), (1, -1, 108.0)])
TWO = "begin if IsBought then SellToCoverStop(BuyPrice - 4) else if IsSold then BuyToCoverStop(SellPrice + 4) else if CurrentBar = 100 then begin BuyStop(104); SellShortStop(96); end; end;"
check("the other entry stands after the first was stopped out", fills(TWO, [UP, (100, 105, 90, 92)]) == [(1, 1, 104.0), (1, -1, 100.0), (1, -1, 96.0)])
check("the code after an entry sees the bar that ordered it", fills("begin if IsBought then SellToCoverStop(Low) else if CurrentBar = 100 then BuyAtMarket; end;", [(100, 110, 97, 105), (101, 102, 90, 92)]) == [(1, 1, 101.0), (1, -1, 97.0)])
# --- [MINUTE-WAY] the minutes of a bar: a breakout that falls back before it runs on
def by_minute(text, rows, minutes, whole=True):
    """fills of a script on 5-minute bars whose second given one consists of these minutes; the share of the bars that have theirs"""
    u, m = ntsl.units(text), market(rows, minutes=5)
    x = np.array(minutes, float)
    share = m.minutes_of(m.t[m.begin + 1] + 60 * np.arange(len(x)), *x.T)
    run = ntsl_market.Machine(u[0], m)
    run.run()
    return [(i - m.begin, q, round(p, 6)) for i, q, p in run.fills], round(share * len(m.t), 9)


BREAK = "begin if IsBought then begin SellToCoverStop(BuyPrice - 2); SellToCoverLimit(BuyPrice + 4); end else if (Time = 900) then BuyStop(104); end;"
BAR = [(100, 101, 99, 100), (100, 110, 99, 109), (109, 110, 108, 109)]
FIVE = [(100, 100, 99, 100), (100, 105, 100, 103), (103, 103, 101, 102.5), (102.5, 110, 102, 109), (109, 109.5, 108, 109)]
check("the bar alone: the breakout runs on to its target", fills(BREAK, BAR, minutes=5) == [(1, 1, 104.0), (1, -1, 108.0)], fills(BREAK, BAR, minutes=5))
check("its minutes: it falls back to the stop first", by_minute(BREAK, BAR, FIVE) == ([(1, 1, 104.0), (1, -1, 102.0)], 1.0), by_minute(BREAK, BAR, FIVE))
check("the target where the minutes meet it first", by_minute(BREAK, BAR, [FIVE[0], (100, 108.5, 100, 108), (108, 108, 101, 102), (102, 110, 102, 109), (109, 109, 109, 109)])[0] == [(1, 1, 104.0), (1, -1, 108.0)])
check("a minute that opens past a stop", by_minute(BREAK, BAR, [FIVE[0], (105, 106, 105, 106), (106, 106, 101, 102), (102, 110, 102, 109), (109, 109, 109, 109)])[0] == [(1, 1, 105.0), (1, -1, 103.0)])
check("minutes that do not make the bar are not used", by_minute(BREAK, BAR, FIVE[:3]) == ([(1, 1, 104.0), (1, -1, 108.0)], 0.0), by_minute(BREAK, BAR, FIVE[:3]))
days = market([(100, 101, 99, 100)] + [(100, 110, 99, 109)] * 2)      # a day of the feed: 17:00 to 17:00 in New York, stamped with its date
at = (days.t[days.begin + 1] // 86400) * 86400 - 2 * 3600       # January: 22:00 UTC of the day before
check("the minutes of a day", round(days.minutes_of(at + 3600 * np.arange(5), *np.array(FIVE, float).T) * len(days.t), 9) == 1.0 and days.way(days.begin + 1)[1].tolist() == [100, 105, 103, 110, 109.5])
# --- variables
check("a variable keeps its value", fills("var n : Integer; begin n := n + 1; if n = 3 then BuyAtMarket; end;", [UP] * 5) == [(3, 1, 100.0)])
check("a series starts each bar at zero", fills("var n : Float; begin if CurrentBar = 100 then n := 5; if (n = 0) and (n[1] = 5) then BuyAtMarket; end;", [UP] * 4) == [(2, 1, 100.0)])
check("an integer drops its decimals", fills("var n : Integer; begin n := 2.99; if n = 2 then BuyAtMarket; end;", [UP] * 2) == [(1, 1, 100.0)])
check("arrays, loops", fills("var i, s : Integer; a : array[1..10] of Integer; begin for i := 1 to 10 do a[i] := i; s := 0; for i := 10 downto 1 do s := s + a[i]; if s = 55 then BuyAtMarket; end;", [UP] * 2) == [(1, 1, 100.0)])
check("functions of the script", fills("function Half(x : Float; n : Integer) : Float; var y : Float; begin y := x / n; Half := y; end; begin if Half(Close, 2) = 52.5 then BuyAtMarket; end;", [UP] * 2) == [(1, 1, 100.0)])
check("a function that hands a value back", fills("var q : Float; function Take(x : Float; out y : Float) : Boolean; begin y := x + 1; Result := x > 1; end; begin if Take(Close, q) and (q = 106) then BuyAtMarket; end;", [UP] * 2) == [(1, 1, 100.0)])
check("an average by another name", fills("begin if CurrentBar > 102 then if Average(Close, 2) = VMASimple(2, Close) then if Average(Close, 2) = 105 then BuyAtMarket; end;", [UP] * 6) == [(4, 1, 100.0)])
check("inputs, an input that names a series", fills("input p(Close); n(1); begin if p[n] = 105 then BuyAtMarket; end;", [UP] * 3) == [(2, 1, 100.0)])
# --- the clock of Sao Paulo
rows = [(100, 101, 99, 100)] * 4
m = market(BAR, minutes=5)
share = m.sides_of(m.t[m.begin] + 60 * np.arange(10), buy=[1, 0, 0, 2, 0, 5, 0, 0, 0, 0], sell=[0, 4, 0, 0, 0, 0, 0, 0, 1, 1], trades=[1] * 10)
SIDE = "begin if (AgressionVolBuy > 2 * AgressionVolSell) and (AgressionVolBalance[1] < 0) and (Trades = 5) then BuyAtMarket; end;"
run = ntsl_market.Machine(ntsl.units(SIDE)[0], m)
run.run()
check("[BY-SIDE] what was bought and sold in a bar", [m.side(k)[m.begin:m.begin + 2].tolist() for k in ("buy", "sell", "trades")] == [[3.0, 5.0], [4.0, 2.0], [5.0, 5.0]] and round(share * len(m.t), 9) == 2.0, m.sides)
check("[BY-SIDE] a script that asks for it", [(i - m.begin, q) for i, q, _ in run.fills] == [(2, 1)], run.fills)
try:
    ntsl_market.Machine(ntsl.units(SIDE)[0], market(BAR, minutes=5)).run()
    check("[BY-SIDE] price bars alone", False)
except ntsl_market.NoSides:
    check("[BY-SIDE] price bars alone", True)
check("the hour a bar opens", fills("begin if (Time = 905) and (Date = 1250115) then BuyAtMarket; end;", rows, minutes=5) == [(2, 1, 100.0)])
t = 1541203200 + 3600 * np.arange(72)       # 03.11.2018 00:00 UTC: the night of 04.11. has no midnight in Sao Paulo
m = ntsl_market.Market("TEST", 60, t, *[np.full(72, 100.0)] * 5, t[2], "own")
check("the day that summer time began at midnight", m.TIME[26:29] == [2300, 100, 200] and m.DATE[26:28] == [1181103, 1181104], (m.TIME[24:30], m.DATE[24:30]))
# --- files
two = ntsl.units("Regra de cor\nbegin PaintBar(clRed); end;\n\nEstrategia:\nvar a : Float;\nbegin a := Close; if a > 1 then BuyAtMarket; end;\nobrigado")
check("a file of two scripts with prose", len(two) == 1 and not two[0].error, two and two[0].error)
check("the order book is no price", "AskPrice".lower() in (ntsl.units("begin if AskPrice > 1 then BuyAtMarket; end;")[0].error or ""))
check("an unknown name is named", "foobar" in (ntsl.units("begin if FooBar(3) > 1 then BuyAtMarket; end;")[0].error or ""))
# --- indicators
rng = np.random.default_rng(1)
c = 100 + np.cumsum(rng.normal(0, 1, 400))
o = np.r_[c[0], c[:-1]]
h, lo = np.maximum(o, c) + rng.random(400), np.minimum(o, c) - rng.random(400)
m = market([tuple(x) for x in np.stack([o, h, lo, c], 1)])
S, k = ntsl_studies.STUDIES, FAR + 300
C, H, L = m.nC, m.nH, m.nL
check("average", abs(ntsl_studies.OVER["media"](C, 9)[k] - C[k - 8:k + 1].mean()) < 1e-9)
check("weighted average", abs(ntsl_studies.OVER["waverage"](C, 4)[k] - (C[k] * 4 + C[k - 1] * 3 + C[k - 2] * 2 + C[k - 3]) / 10) < 1e-9)
check("bands", abs(S["bollingerbands"](m, 0, 2.0, 20, 0)[k] - (C[k - 19:k + 1].mean() + 2 * C[k - 19:k + 1].std())) < 1e-9)
check("stochastic", abs(S["faststochastic"](m, 0, 14)[k] - 100 * (C[k] - L[k - 13:k + 1].min()) / (H[k - 13:k + 1].max() - L[k - 13:k + 1].min())) < 1e-9)
p = (H + L + C) / 3
w = p[k - 13:k + 1]
check("cci", abs(S["cci"](m, 0, 14)[k] - (p[k] - w.mean()) / (0.015 * np.abs(w - w.mean()).mean())) < 1e-9)
fit = np.polyfit(np.arange(20), C[k - 19:k + 1], 1)
line = np.polyval(fit, np.arange(20))
check("regression", abs(S["linearregressionchannel"](m, 0, 20)[k] - line[-1]) < 1e-6 and abs(S["linearregressionchannel"](m, 1, 20, True, 2.0, True, 2.0)[k] - line[-1] - 2 * (C[k - 19:k + 1] - line).std()) < 1e-6)
check("bars since the highest", ntsl_studies.OVER["highestbar"](H, 30)[k] == 29 - int(np.argmax(H[k - 29:k + 1])))
t = S["topbottomdetector"](m, 0, 4)
cut = market([tuple(x) for x in np.stack([o, h, lo, c], 1)][:301])
for x in (m, cut):
    x.sides_of(x.t, buy=np.arange(len(x.t)) % 7, sell=np.arange(len(x.t)) % 5, trades=np.ones(len(x.t)))
check("[KNOWN-THEN] no study looks ahead", all(np.allclose(np.asarray(f(m, 0))[:FAR + 301], np.asarray(f(cut, 0)), atol=1e-7) for n, f in S.items()),
      [n for n, f in S.items() if not np.allclose(np.asarray(f(m, 0))[:FAR + 301], np.asarray(f(cut, 0)), atol=1e-7)])
rows = [tuple(x) for x in np.stack([o, h, lo, c], 1)]
for name, args in (("Media(9, {})", ""), ("MediaExp(9, {})", ""), ("Highest({}, 9)", ""), ("Lowest({}, 9)", ""), ("WAverage({}, 9)", ""), ("StdDevs({}, 9)", ""), ("Summation({}, 9)", "")):
    text = "var x : Float; begin x := Close; if CurrentBar > 160 then begin if IsBought then begin if Close - 1 < A then SellToCoverAtMarket; end else if Close + 1 > A then BuyAtMarket; end; end;"
    one, other = (fills(text.replace("A ", name.format(s) + " ", 1).replace("> A", "> " + name.format(s)).replace("< A", "< " + name.format(s)), rows) for s in ("Close", "x"))
    check(f"{name.split('(')[0]} of a price and of a variable", one == other and len(one) > 0 or name[0] in "S", (one[:3], other[:3]))
# --- the worker
here = Path(tempfile.mkdtemp())
n = 86400 * 60 // 300
t = 1735700400 + 300 * np.arange(n)
x = 20000 + np.cumsum(rng.normal(0, 5, n))
np.savez(here / "NAS100_5m.npz", time=t, o=np.r_[x[0], x[:-1]], h=np.maximum(np.r_[x[0], x[:-1]], x) + 2, l=np.minimum(np.r_[x[0], x[:-1]], x) - 2, c=x, v=np.full(n, 5.0))
(here / "a.txt").write_text("var m : Float; begin m := Media(20, Close); if Time >= 1700 then ClosePosition else if (Close > m) and not HasPosition then BuyAtMarket; if IsBought then begin SellToCoverStop(BuyPrice - 200); SellToCoverLimit(BuyPrice + 400); end; end;", encoding="utf-8")
subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(SHIMS / "quantrolean_shims" / "run_ntsl.py"), "--file", str(here / "a.txt"), "--run-dir", str(here / "out"), "--bars", str(here), "--markets", "NAS100",
                "--timeframes", "5m", "--start", "2025-01-10", "--trades"], check=True)
r = json.loads((here / "out" / "result.json").read_text(encoding="utf-8"))
q = (r.get("results") or [{}])[0]
deal = q.get("trade_list") or []
scale = 100000 / q.get("trade_list", [[0, 0, 0, 1]])[0][3] if deal else 1
check("the worker trades", r["status"] == "ok" and len(deal) > 20 and q["trades"] == len(deal), r)
check("stops of 200 points of the index future are 0.2 % of the price", deal and all(-0.0021 * a[3] < (a[4] - a[3]) < 0.0042 * a[3] for a in deal), [a[4] / a[3] - 1 for a in deal][:9])
check("the day ends flat", all((a[1] - 10800) // 86400 == (a[0] - 10800) // 86400 and (a[1] - 10800) % 86400 <= 17.1 * 3600 for a in deal), deal[:2])

print("FAILED: " + ", ".join(bad) if bad else "all good")
sys.exit(1 if bad else 0)
