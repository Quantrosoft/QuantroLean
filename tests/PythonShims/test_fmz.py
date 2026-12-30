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
"""run_fmz.py and js/fmz.js on a market of 45 days of minutes made here: the bars a program reads, its trades against a
reckoning in numpy, resting orders, contracts, programs without Sleep(), the arguments of a page, the walls. Needs Node.js;
without it the test says so and passes."""
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "src" / "Shims" / "Python"
sys.path.insert(0, str(ROOT))
import talib  # noqa: E402

FAILS = []
LEAD = 30 * 1440      # the minutes a program may look back on at its first moment, the end of the last of them (run_fmz.py: leadDays)


def check(name, ok, more=""):
    print(("ok   " if ok else "FAIL ") + name, more if not ok else "")
    if not ok:
        FAILS.append(name)


def market(n=45 * 1440, seed=11):
    r = np.random.default_rng(seed)
    c = np.round(200 * np.exp(np.cumsum(r.normal(0, 0.0009, n))), 4)
    o = np.concatenate([[200.0], c[:-1]])
    h, low = np.maximum(o, c) + np.round(r.uniform(0, 0.08, n), 4), np.minimum(o, c) - np.round(r.uniform(0, 0.08, n), 4)
    return pd.DataFrame({"date": pd.date_range("2025-01-01", periods=n, freq="min", tz="UTC"), "open": o, "high": h, "low": low, "close": c, "volume": r.integers(1, 90, n).astype(float)})


def wider(m, rule):
    return m.set_index("date").resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).reset_index()


def lay(folder, m):
    folder.mkdir(parents=True)
    for tf, f in (("1h", wider(m, "1h")), ("1m", m)):
        np.savez(folder / f"TEST_{tf}.npz", time=f["date"].dt.tz_localize(None).astype("datetime64[s]").astype("int64"), **{k[0]: f[k].to_numpy() for k in ("open", "high", "low", "close", "volume")})
        (folder / f"TEST_{tf}.csv.json").write_text(json.dumps({"symbol": "TEST"}))


def run(folder, name, text, *args):
    file = folder / f"{name}.md"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(ROOT / "quantrolean_shims" / "run_fmz.py"), "--file", str(file), "--run-dir", str(folder / name), "--bars", str(folder / "bars"), "--markets", "TEST", "--trades", *args],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}


READ = """function main() {
    var a = exchange.GetRecords(PERIOD_H1), b = exchange.GetRecords(PERIOD_M15, 50), m = TA.MACD(a), t = exchange.GetTicker();
    Log(a.length, a[a.length - 1].Time, a[a.length - 1].Close, a[a.length - 2].High, a[a.length - 2].Volume, b.length, b[0].Open);
    Log(TA.MA(a, 20)[a.length - 1], TA.EMA(a, 20)[a.length - 1], TA.RSI(a, 14)[a.length - 1], TA.ATR(a, 14)[a.length - 1], m[0][a.length - 1], TA.BOLL(a, 20, 2)[0][a.length - 1], talib.CCI(a, 20)[a.length - 1]);
    Log(TA.Highest(a, 10, 'High'), TA.Lowest(a, 10, 'Low'), t.Last, t.Buy < t.Last && t.Last < t.Sell, _N(3.14159, 2), _N(-3.14159, 3), _D(), new Date().getTime(), _Cross([1, 2, 3, 4], [2, 2.5, 2.8, 3]), _Cross([5, 1, 1], [2, 2, 2]));
    _G('k', { a: 1 }); Log(_G('k').a, _G('none'), Period, exchange.GetName(), exchange.GetCurrency(), Unix());
}"""
READ_PAGE = "> Name\n\nreader\n\n> Strategy Arguments\n\n|Argument|Default|Description|\n|----|----|----|\n|Period|15|bars|\n|Turn|true|on|\n|Word|swap|kind|\n|Lost|the text|the text|\n\n\n> Source (javascript)\n\n``` javascript\n%s\n```\n\n> Detail\n\nx\n"
CROSS = """function main() { var held = false, last = 0;
    while (true) { var r = exchange.GetRecords(PERIOD_H1); var bar = r[r.length - 1].Time;
        if (bar !== last) { last = bar; r.pop(); var f = TA.MA(r, 5), s = TA.MA(r, 20), k = r.length - 1;
            if (f[k] > s[k] && !held) { exchange.Buy(-1, 100000); held = true; } else if (f[k] < s[k] && held) { exchange.Sell(-1, exchange.GetAccount().Stocks); held = false; } }
        %s } }"""
REST = "function main() { var t = exchange.GetTicker(), id = exchange.Buy(_N(t.Last * 0.99, 4), 2); Log(id, t.Last); while (exchange.GetOrder(id).Status === ORDER_STATE_PENDING) Sleep(5000); Log(Unix(), exchange.GetOrder(id).AvgPrice); var s = exchange.Sell(1e6, 1); Sleep(60000 * 10); Log(exchange.GetOrders().length, exchange.CancelOrder(s), exchange.GetOrders().length); exchange.Sell(-1, 2); }"
FUTURE = """function main() { exchange.SetContractType('swap'); exchange.SetMarginLevel(5); exchange.SetDirection('sell'); Log(exchange.Buy(-1, 1) === null);
    exchange.Sell(-1, 3); Sleep(3600000); var p = exchange.GetPosition()[0]; Log(p.Type === PD_SHORT, p.Amount, p.Price); exchange.SetDirection('closesell'); Log(exchange.Buy(-1, 5) === null); exchange.Buy(-1, 1); Sleep(3600000); exchange.Buy(-1, 2); Log(exchange.GetPosition().length);
    exchange.SetDirection('buy'); exchange.Buy(-1, 2); Sleep(7200000); exchange.SetDirection('closebuy'); exchange.Sell(-1, 2); }"""


# the market starts at 200: a contract margined in USDT is 10 ** (2 - 2) = 1 coin; the exchange of the page is one with contracts
PAIRS = """/*backtest
period: 1h
exchanges: [{"eid":"Futures_OKCoin","currency":"TEST_USD"}]
*/
function main() { exchange.SetMarginLevel('TEST_USDT.swap', 5); var m = exchange.GetMarkets(), k = Object.keys(m), x = m['TEST_USDT.swap']; Log(k.join(), x.CtVal, x.CtValCcy, x.AmountSize, x.AmountPrecision, x.TickSize, x.PricePrecision, x.BaseAsset + x.QuoteAsset);
    exchange.CreateOrder('TEST_USDT.swap', 'sell', -1, 3); var id = exchange.CreateOrder('TEST_USDT.swap', 'buy', 1, 2); Sleep(3600000); var p = exchange.GetPositions(), q = exchange.GetPositions('TEST_USDT.swap');
    Log(p.length, q.length, p[0].Symbol, p[0].Amount, exchange.GetOrders('TEST_USDT.swap').length, exchange.GetOrder(id).Symbol, exchange.GetTicker('TEST_USDT.swap').Last === exchange.GetTicker().Last, exchange.GetRecords('TEST_USDT.swap', 3600, 5).length);
    Log(exchange.GetTicker('NONE_USDT') === null, exchange.CreateOrder('NONE_USDT.swap', 'buy', -1, 1) === null, exchange.GetPositions('NONE_USDT.swap').length); exchange.CreateOrder('TEST_USDT.swap', 'closesell', -1, 3); }"""
PAIRS_TOLD = ["TEST_USDT.swap 1 TEST 0.01 2 0.001 3 TESTUSDT", "1 1 TEST_USDT.swap 3 1 TEST_USDT.swap true 5", "true true 0"]


CTA = "function main() { $.CTA('rb000', function (st) { var r = st.records, a = TA.MA(r, 5), b = TA.MA(r, 20), k = r.length - 2, up = a[k] > b[k]; if (up && st.position.amount <= 0) return st.position.amount < 0 ? 2 : 1; if (!up && st.position.amount >= 0) return st.position.amount > 0 ? -2 : -1; }); }"


def trades_of(r):
    return (r.get("results") or [{}])[0].get("trade_list") or []


def main():
    if shutil.which("node") is None:
        print("Node.js is not installed: nothing tested")
        return
    m = market()
    o, h, low, c = (m[k].to_numpy() for k in ("open", "high", "low", "close"))
    t0 = int(m["date"][0].timestamp())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        lay(folder / "bars", m)
        jobs = {"read": READ_PAGE % READ, "cross": CROSS % "Sleep(1000);", "nosleep": CROSS % "", "rest": REST, "future": FUTURE, "pairs": PAIRS, "ontick": "var n = 0; function onTick() { if (++n === 100) exchange.Buy(-1, 1000); if (n === 200) exchange.Sell(-1, 1); }",
                "stock": "function main() { for (var i = 0; i < 5; i++) { exchange.Sell(-1, 10); Sleep(60000); } }", "asked": "function main() { if (FastPeriod < SlowPeriod && UseIt === false) exchange.Buy(-1, 500); Sleep(LoopInterval); throw new Error('own end'); }",
                "process": "function main() { process.exit(1); }", "module": "function main() { require('fs').readFileSync('x'); }", "constructor": "function main() { this.constructor.constructor('return process')().mainModule.require('fs'); }", "network": "function main() { Log(HttpQuery('https://example.com') === null, Dial('x') === null); fetch('https://example.com'); }",
                "cta": CTA,
                "library": "$.Test = function () { return 1; };"}
        with ThreadPoolExecutor(5) as ex:
            R = dict(zip(jobs, ex.map(lambda k: run(folder, k, jobs[k]), jobs)))
    r = R["read"]
    lines = [x.split(" ") for x in (r.get("results") or [{}])[0].get("lines", [])]
    check("the page is read", r.get("arguments") == {"Period": 15, "Turn": True, "Word": "swap"} and r.get("strategy") == "reader", str(r)[:400])
    if len(lines) == 4:
        now = int(lines[3][5]) - t0      # seconds
        check("the first moment", now == LEAD * 60, str(now))
        seen = m.iloc[:now // 60]
        hours, quarters = wider(seen, "1h"), wider(seen, "15min")
        a = hours.iloc[-1]
        check("bars", [float(x) for x in lines[0]] == [min(500, len(hours)), a["date"].timestamp() * 1000, a["close"], hours.iloc[-2]["high"], hours.iloc[-2]["volume"], 50, quarters.iloc[-50]["open"]], str(lines[0]))
        hc, hh, hl = (hours[k].to_numpy()[-500:] for k in ("close", "high", "low"))
        want = [talib.SMA(hc, 20)[-1], talib.EMA(hc, 20)[-1], talib.RSI(hc, 14)[-1], talib.ATR(hh, hl, hc, 14)[-1], talib.MACD(hc, 12, 26, 9)[0][-1], talib.BBANDS(hc, 20, 2, 2)[0][-1], talib.CCI(hh, hl, hc, 20)[-1]]
        check("indicators", all(abs(float(x) - w) < 1e-6 * max(1, abs(w)) for x, w in zip(lines[1], want)), f"{lines[1]} not {want}")
        x = lines[2]
        check("extremes and helpers", [float(x[0]), float(x[1]), float(x[2])] == [hh[-11:-1].max(), hl[-11:-1].min(), seen["close"].iloc[-1]] and x[3:6] == ["true", "3.14", "-3.141"] and x[-3:] == [str((t0 + now) * 1000), "2", "-2"], str(x))
        check("store and names", lines[3][:5] == ["1", "null", "15", "Binance", "TEST_USDT"], str(lines[3]))
    else:
        check("the reader's lines", False, str(r)[:500])
    # the crossing of two means, decided once an hour on finished bars, filled at the last price
    first = LEAD
    hours = wider(m, "1h")
    hc = hours["close"].to_numpy()
    f, s = pd.Series(hc).rolling(5).mean().to_numpy(), pd.Series(hc).rolling(20).mean().to_numpy()
    held, want = None, []
    for at in [first] + [k * 60 + 1 for k in range(LEAD // 60, len(hc))]:      # the minute after which the program sees a new hour
        k = (at - 1) // 60 - 1
        if f[k] > s[k] and held is None:
            held = at
        elif f[k] < s[k] and held is not None:
            want.append((t0 + held * 60, t0 + at * 60, c[held - 1], c[at - 1], 100000 / c[held - 1] * (c[at - 1] - c[held - 1])))
            held = None
    for name in ("cross", "nosleep"):
        got = trades_of(R[name])
        late = 0 if name == "cross" else 3600
        ok = len(got) == len(want) and all(abs(g[0] - w[0]) <= late and abs(g[1] - w[1]) <= late for g, w in zip(got, want))
        if name == "cross":
            ok = ok and all(abs(g[3] - w[2]) < 1e-6 and abs(g[4] - w[3]) < 1e-6 and abs(g[5] - w[4]) < 1e-3 for g, w in zip(got, want))
        check(f"trades of {name}", bool(want) and ok, f"{len(got)} not {len(want)}: {got[:2]} {want[:2]} {str(R[name])[:300]}")
    got = trades_of(R["cta"])
    turns = [w[0] for w in want] + [w[1] for w in want]
    check("the futures template", len(got) >= 2 * len(want) - 1 and {g[7] for g in got} == {"long", "short"} and {g[0] for g in got[1:]} <= set(turns) and all(a[1] == b[0] for a, b in zip(got, got[1:])), f"{len(got)} {got[:3]} {str(R['cta'])[:300]}")
    # a limit order one percent below: the first minute whose low goes beyond it
    q = (R["rest"].get("results") or [{}])[0]
    price = np.floor(c[first - 1] * 0.99 * 1e4 + 1e-5) / 1e4
    hit = next(i for i in range(first, len(low)) if low[i] < price)
    x = " ".join(q.get("lines", [])).split(" ")
    got = trades_of(R["rest"])
    check("resting order", len(got) == 1 and got[0][0] == t0 + (hit + 1) * 60 and abs(got[0][3] - min(price, o[hit])) < 1e-9 and got[0][2] == 2, f"{got} at {t0 + (hit + 1) * 60} {price} {str(R['rest'])[:300]}")
    check("cancelled order", x[-3:] == ["1", "true", "0"], str(x))
    # contracts: a coin each on this exchange; a short of three closed in two parts, then a long
    got = trades_of(R["future"])
    at = [first, first + 60, first + 120, first + 240]
    want = [(at[0], at[1], 1, "short"), (at[0], at[2], 2, "short"), (at[2], at[3], 2, "long")]
    check("contracts", len(got) == 3 and all(g[0] == t0 + a * 60 and g[1] == t0 + b * 60 and abs(g[2] - n) < 1e-9 and g[7] == side and abs(g[5] - n * (c[b - 1] - c[a - 1]) * (1 if side == "long" else -1)) < 1e-4 for g, (a, b, n, side) in zip(got, want)), f"{got} {str(R['future'])[:400]}")
    q = (R["future"].get("results") or [{}])[0]
    check("refused orders", q.get("refused") == {"direction": 1, "more": 1} and [x.split(" ")[0] for x in q.get("lines", [])] == ["true", "true", "true", "0"], str(q)[:300])
    if len(got) == 3:
        gain = sum(g[5] for g in got)
        check("net", abs(gain - q["net"]) < 1e-3, f"{gain} {q['net']}")
    from quantrolean_shims import run_fmz
    text = "> Name\n\nx\n\n> Strategy Arguments\n\n|Argument|Default|Description|Type|\n|----|----|----|----|\n|Words|a&#124;b|words|string|\n|None|||string|\n|N|0.5||number|\n|On|false||boolean|\n\n\n" \
           "> Source (javascript)\n\n``` javascript\nvar t = `\n``` js\nx\n```\n`;\nfunction main() {}\n\n```\n\n> Detail\n\nx\n"
    code, given, _ = run_fmz.page(text)
    check("a page with fences in its program, typed arguments", code == "var t = `\n``` js\nx\n```\n`;\nfunction main() {}\n\n" and given == {"Words": "a|b", "None": "", "N": 0.5, "On": False}, f"{code!r} {given}")
    got, q = trades_of(R["pairs"]), (R["pairs"].get("results") or [{}])[0]
    check("orders by pair", q.get("lines") == PAIRS_TOLD and len(got) == 1 and got[0][7] == "short" and abs(got[0][2] - 3) < 1e-9 and q.get("foreign") == ["NONE_USDT", "NONE_USDT.swap"], f"{got} {str(R['pairs'])[:900]}")
    got = trades_of(R["ontick"])
    check("onTick", len(got) == 1 and got[0][0] == t0 + (first + 99) * 60 and got[0][1] == t0 + (first + 199) * 60, f"{got} {str(R['ontick'])[:300]}")
    q = (R["stock"].get("results") or [{}])[0]
    check("a run with coins", q.get("mode") == "half in the coin" and q.get("orders") == 5, str(q)[:300])
    q = (R["asked"].get("results") or [{}])[0]
    check("arguments by name", sorted(q.get("asked", [])) == ["FastPeriod", "LoopInterval", "SlowPeriod", "UseIt"] and q.get("orders") == 1 and (q.get("error") or q.get("stopped_by") or {}).get("msg") == "own end", str(q)[:400])
    for name in ("process", "module", "constructor", "network"):
        check(f"wall {name}", R[name]["status"] == "error", str(R[name])[:300])
    check("a library is no strategy", R["library"]["status"] == "no_strategy", str(R["library"])[:300])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
