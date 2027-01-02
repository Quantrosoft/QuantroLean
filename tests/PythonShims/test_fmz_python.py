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
"""The Python pages of the FMZ platform (run_fmz_python.py, fmz_names.py) on made minute bars: what a program reads, what it trades and at
which price, against an independent calculation. The JavaScript pages have test_fmz.py; the market is the same."""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fmz as J  # noqa: E402

FAILS = J.FAILS
check, wider, LEAD = J.check, J.wider, J.LEAD
AFTER = 5       # a step of the clock ends five seconds into a minute


def run(folder, name, text, *args):
    file = folder / f"{name}.md"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(J.ROOT / "quantrolean_shims" / "run_fmz_python.py"), "--file", str(file), "--run-dir", str(folder / name), "--bars", str(folder / "bars"), "--markets", "TEST", "--trades", *args],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}


PAGE = "> Name\n\nreader\n\n> Strategy Arguments\n\n|Argument|Default|Description|\n|----|----|----|\n|Period|15|bars|\n|Turn|true|on|\n\n\n> Source (python)\n\n``` python\n%s\n```\n\n> Detail\n"
READ = """'''backtest
start: 2020-01-01 00:00:00
period: 1h
exchanges: [{"eid":"OKEX","currency":"BTC_USDT"}]
'''
import time, datetime, talib as tl
def main():
    a, b, t = exchange.GetRecords(PERIOD_H1), exchange.GetRecords(PERIOD_M15, 50), exchange.GetTicker()
    Log(len(a), a[-1].Time, a[-1]['Close'], a[-2].High, a[-2].Volume, len(b), b[0].Open)
    Log(TA.MA(a, 20)[-1], TA.EMA(a, 20)[-1], TA.RSI(a, 14)[-1], TA.ATR(a, 14)[-1], TA.MACD(a)[0][-1], TA.BOLL(a, 20, 2)[0][-1], tl.CCI(a.High, a.Low, a.Close, 20)[-1])
    Log(TA.Highest(a, 10, 'High'), TA.Lowest(a, 10, 'Low'), t.Last, t.Buy < t['Last'] < t.Sell, _N(3.14159, 2), _N(-3.14159, 3), _D(), int(time.time()), _Cross([1, 2, 3, 4], [2, 2.5, 2.8, 3]), _Cross([5, 1, 1], [2, 2, 2]))
    _G('k', {'a': 1})
    Log(_G('k')['a'], _G('none'), Period, Turn, exchange.GetName(), exchange.GetCurrency(), Unix(), datetime.datetime.now().minute)
"""
CROSS = """def main():
    held, last = False, 0
    while True:
        r = exchange.GetRecords(PERIOD_H1)
        bar = r[-1].Time
        if bar != last:
            last = bar
            r.pop()
            f, s = TA.MA(r, 5), TA.MA(r, 20)
            if f[-1] > s[-1] and not held:
                exchange.Buy(-1, 100000)
                held = True
            elif f[-1] < s[-1] and held:
                exchange.Sell(-1, exchange.GetAccount().Stocks)
                held = False
        %s
"""
REST = """def main():
    t = _C(exchange.GetTicker)
    n = exchange.Buy(_N(t.Last * 0.99, 4), 2)
    while exchange.GetOrder(n).Status == ORDER_STATE_PENDING:
        Sleep(5000)
    Log(Unix(), exchange.GetOrder(n)['AvgPrice'])
    k = exchange.Sell(t.Last * 2, 1)
    Log(len(exchange.GetOrders()), exchange.GetAccount().FrozenStocks, exchange.CancelOrder(k), len(exchange.GetOrders()))
    exchange.Sell(-1, 2)
"""
FUTURE = """def main():
    exchange.SetContractType('swap'); exchange.SetMarginLevel(5); exchange.SetDirection('sell')
    Log(exchange.Buy(-1, 1) is None)
    exchange.Sell(-1, 3); Sleep(3600000)
    p = exchange.GetPosition()[0]
    Log(p.Type == PD_SHORT, p.Amount, p.Price)
    exchange.SetDirection('closesell'); Log(exchange.Buy(-1, 5) is None); exchange.Buy(-1, 1); Sleep(3600000); exchange.Buy(-1, 2); Log(len(exchange.GetPosition()))
    exchange.SetDirection('buy'); exchange.Buy(-1, 2); Sleep(7200000); exchange.SetDirection('closebuy'); exchange.Sell(-1, 2)
"""
PAIRS = """'''backtest
period: 1h
exchanges: [{"eid":"Futures_OKCoin","currency":"TEST_USD"}]
'''
def main():
    exchange.SetMarginLevel("TEST_USDT.swap", 5)
    m = exchange.GetMarkets()
    x = m["TEST_USDT.swap"]
    Log(",".join(m), x["CtVal"], x.CtValCcy, x["AmountSize"], x["AmountPrecision"], x["PricePrecision"], x["BaseAsset"] + x["QuoteAsset"], m["TEST_USDT.quarter"] is x, "TEST_USDT.quarter" in m)
    exchange.CreateOrder("TEST_USDT.swap", "sell", -1, 3)
    n = exchange.CreateOrder("TEST_USDT.swap", "buy", 1, 2)
    Sleep(3600000)
    p, q = exchange.GetPositions(), exchange.GetPositions("TEST_USDT.swap")
    Log(len(p), len(q), p[0].Symbol, p[0].Amount, len(exchange.GetOrders("TEST_USDT.swap")), exchange.GetOrder(n).Symbol, len(exchange.GetRecords("TEST_USDT.swap", 3600, 5)))
    Log(exchange.GetTicker("NONE_USDT") is None, exchange.CreateOrder("NONE_USDT.swap", "buy", -1, 1) is None, len(exchange.GetPositions("NONE_USDT.swap")))
    exchange.CreateOrder("TEST_USDT.swap", "closesell", -1, 3)
"""
PAIRS_TOLD = ["TEST_USDT.swap 1.0 TEST 0.01 2 3 TESTUSDT True False", "1 1 TEST_USDT.swap 3.0 1 TEST_USDT.swap 5", "True True 0"]
OLD = "def main():\n    print 'python 2'\n    if FastPeriod < SlowPeriod and UseIt is False:\n        exchange.Buy(-1, 500)\n    Sleep(LoopInterval)\n    raise RuntimeError, 'own end'\n"


def trades_of(r):
    return (r.get("results") or [{}])[0].get("trade_list") or []


def main():
    m = J.market()
    o, low, c = (m[k].to_numpy() for k in ("open", "low", "close"))
    t0 = int(m["date"][0].timestamp())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        J.lay(folder / "bars", m)
        jobs = {"read": PAGE % READ, "cross": PAGE % CROSS % "Sleep(1000)", "nosleep": PAGE % CROSS % "pass", "rest": PAGE % REST, "future": PAGE % FUTURE, "pairs": PAGE % PAIRS, "old": PAGE % OLD,
                "stock": PAGE % "def main():\n    for i in range(5):\n        exchange.Sell(-1, 10)\n        Sleep(60000)\n", "network": PAGE % "import urllib.request\ndef main():\n    urllib.request.urlopen('http://127.0.0.1:9')\n",
                "library": PAGE % "x = 1\n"}
        with ThreadPoolExecutor(5) as ex:
            R = dict(zip(jobs, ex.map(lambda k: run(folder, k, jobs[k]), jobs)))
    r = R["read"]
    lines = [x.split(" ") for x in (r.get("results") or [{}])[0].get("lines", [])]
    check("the page is read", r.get("arguments") == {"Period": 15, "Turn": True} and r.get("strategy") == "reader" and r.get("exchanges") == ["OKEX"], str(r)[:400])
    if len(lines) == 4:
        now = int(lines[3][6]) - t0
        check("the first moment", now == LEAD * 60, str(now))
        seen = m.iloc[:now // 60]
        hours, quarters = wider(seen, "1h"), wider(seen, "15min")
        a = hours.iloc[-1]
        check("bars", [float(x) for x in lines[0]] == [min(500, len(hours)), a["date"].timestamp() * 1000, a["close"], hours.iloc[-2]["high"], hours.iloc[-2]["volume"], 50, quarters.iloc[-50]["open"]], str(lines[0]))
        hc, hh, hl = (hours[k].to_numpy()[-500:] for k in ("close", "high", "low"))
        T = J.talib
        want = [T.SMA(hc, 20)[-1], T.EMA(hc, 20)[-1], T.RSI(hc, 14)[-1], T.ATR(hh, hl, hc, 14)[-1], T.MACD(hc, 12, 26, 9)[0][-1], T.BBANDS(hc, 20, 2, 2)[0][-1], T.CCI(hh, hl, hc, 20)[-1]]
        check("indicators", all(abs(float(x) - w) < 1e-6 * max(1, abs(w)) for x, w in zip(lines[1], want)), f"{lines[1]} not {want}")
        x = lines[2]
        check("extremes and helpers", [float(x[0]), float(x[1]), float(x[2])] == [hh[-11:-1].max(), hl[-11:-1].min(), seen["close"].iloc[-1]] and x[3:6] == ["True", "3.14", "-3.141"] and x[-3:] == [str(t0 + now), "2", "-2"], str(x))
        check("store and names", lines[3][:6] == ["1", "None", "15", "True", "OKEX", "TEST_USDT"] and lines[3][7] == "0", str(lines[3]))
    else:
        check("the reader's lines", False, str(r)[:500])
    hours = wider(m, "1h")
    hc = hours["close"].to_numpy()
    f, s = pd.Series(hc).rolling(5).mean().to_numpy(), pd.Series(hc).rolling(20).mean().to_numpy()
    held, want = None, []
    for at in [LEAD] + [k * 60 + 1 for k in range(LEAD // 60, len(hc))]:      # the minute after which the program sees a new hour
        k = (at - 1) // 60 - 1
        moment = t0 + at * 60 + (AFTER if at > LEAD else 0)
        if f[k] > s[k] and held is None:
            held = at, moment
        elif f[k] < s[k] and held is not None:
            want.append((held[1], moment, c[held[0] - 1], c[at - 1], 100000 / c[held[0] - 1] * (c[at - 1] - c[held[0] - 1])))
            held = None
    for name in ("cross", "nosleep"):
        got = trades_of(R[name])
        late = 0 if name == "cross" else 3600
        ok = len(got) == len(want) and all(abs(g[0] - w[0]) <= late and abs(g[1] - w[1]) <= late for g, w in zip(got, want))
        if name == "cross":
            ok = ok and all(abs(g[3] - w[2]) < 1e-6 and abs(g[4] - w[3]) < 1e-6 and abs(g[5] - w[4]) < 1e-3 for g, w in zip(got, want))
        check(f"trades of {name}", bool(want) and ok, f"{len(got)} not {len(want)}: {got[:2]} {want[:2]} {str(R[name])[:300]}")
    # a limit order one percent below: the first minute whose low goes beyond it
    q = (R["rest"].get("results") or [{}])[0]
    price = np.floor(c[LEAD - 1] * 0.99 * 1e4 + 1e-5) / 1e4
    hit = next(i for i in range(LEAD, len(low)) if low[i] < price)
    x = " ".join(q.get("lines", [])).split(" ")
    got = trades_of(R["rest"])
    check("resting order", len(got) == 1 and got[0][0] == t0 + (hit + 1) * 60 and abs(got[0][3] - min(price, o[hit])) < 1e-9 and got[0][2] == 2, f"{got} at {t0 + (hit + 1) * 60} {price} {str(R['rest'])[:300]}")
    check("cancelled order", x[-4:] == ["1", "1.0", "True", "0"], str(x))
    # contracts: a coin each on this exchange; a short of three closed in two parts, then a long
    got = trades_of(R["future"])
    at = [LEAD, LEAD + 60, LEAD + 120, LEAD + 240]
    want = [(at[0], at[1], 1, "short"), (at[0], at[2], 2, "short"), (at[2], at[3], 2, "long")]
    stamp = lambda a: t0 + a * 60       # noqa: E731
    check("contracts", len(got) == 3 and all(0 <= g[0] - stamp(a) <= 20 and 0 <= g[1] - stamp(b) <= 20 and abs(g[2] - n) < 1e-9 and g[7] == side and abs(g[5] - n * (c[b - 1] - c[a - 1]) * (1 if side == "long" else -1)) < 1e-4
                                             for g, (a, b, n, side) in zip(got, want)), f"{got} {want} {str(R['future'])[:400]}")
    q = (R["future"].get("results") or [{}])[0]
    check("refused orders", q.get("refused") == {"direction": 1, "more than the position": 1} and [x.split(" ")[0] for x in q.get("lines", [])] == ["True", "True", "True", "0"], str(q)[:300])
    got, q = trades_of(R["pairs"]), (R["pairs"].get("results") or [{}])[0]
    check("orders by pair", q.get("lines") == PAIRS_TOLD and len(got) == 1 and got[0][7] == "short" and abs(got[0][2] - 3) < 1e-9, f"{got} {str(R['pairs'])[:900]}")
    q = (R["stock"].get("results") or [{}])[0]
    check("a run with coins", q.get("mode") == "half in the coin" and q.get("orders") == 5, str(q)[:300])
    q = (R["old"].get("results") or [{}])[0]
    check("arguments by name, Python 2", sorted(q.get("asked", [])) == ["FastPeriod", "LoopInterval", "SlowPeriod", "UseIt"] and q.get("orders") == 1 and (q.get("stopped_by") or {}).get("msg") == "own end", str(R["old"])[:500])
    check("wall network", R["network"]["status"] == "error", str(R["network"])[:300])
    check("a library is no strategy", R["library"]["status"] == "no_strategy", str(R["library"])[:300])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
