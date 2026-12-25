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
"""test_tqsdk.py: programs for TqSdk (run_tqsdk.py, tqsdk_names.py) against figures computed here from the same minutes.

    python test_tqsdk.py

A made-up market of 45 days (a coin: its clock is UTC). Each program runs in a process of its own; the hourly crossing is
recomputed trade by trade, the resting order at the minute that first trades beyond its price."""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

WORKER = Path(__file__).resolve().parents[2] / "src/Shims/Python/quantrolean_shims/run_tqsdk.py"
FAILS = []
BEGIN = int(pd.Timestamp("2025-01-01").timestamp())


def check(name, fine, text=""):
    print("ok  " if fine else "FAIL", name, "" if fine else text)
    if not fine:
        FAILS.append(name)


def market(seed):
    rng = np.random.default_rng(seed)
    n = 45 * 1440
    c = 20000 * np.exp(np.cumsum(rng.normal(0, 0.0006, n)))
    o = np.r_[c[0], c[:-1]] * np.exp(rng.normal(0, 0.0001, n))
    h, low = np.maximum(o, c) * (1 + rng.uniform(0, 0.0004, n)), np.minimum(o, c) * (1 - rng.uniform(0, 0.0004, n))
    return {"time": BEGIN + 60 * np.arange(n), "o": o, "h": h, "l": low, "c": c, "v": rng.integers(1, 90, n).astype(float)}


HEAD = """from tqsdk import TqApi, TqAuth, TqSim, TqBacktest, TargetPosTask, BacktestFinished
from tqsdk.tafunc import ma
from datetime import date
"""
CROSS = HEAD + """
api = TqApi(TqSim(), backtest=TqBacktest(date(2019, 1, 1), date(2019, 9, 1)), auth=TqAuth("", ""))
k = api.get_kline_serial("SHFE.rb2005", 3600, 60)
t = TargetPosTask(api, "SHFE.rb2005")
while True:
    api.wait_update()
    if api.is_changing(k.iloc[-1], "datetime"):
        a, b = ma(k["close"], 5), ma(k["close"], 20)
        if b.iloc[-2] == b.iloc[-2]:
            t.set_target_volume(2 if a.iloc[-2] > b.iloc[-2] else -2)
"""
SLOW = CROSS.replace("    api.wait_update()\n", "    api.wait_update()\n    last = k.close.iloc[-1]\n")       # looks at a price each time: no step is left out
OLD = CROSS.replace("k.iloc[-1], ", "k[-1], ").replace("b.iloc[-2] ==", "k.close[-20:].mean() * 0 + b.iloc[-2] ==").replace("from datetime", "import time\nfrom datetime")
COROUTINE = HEAD + """
api = TqApi(auth=TqAuth("", ""))
async def follow(symbol):
    k = api.get_kline_serial(symbol, 3600, 60)
    t = TargetPosTask(api, symbol)
    async with api.register_update_notify(k) as chan:
        async for _ in chan:
            if api.is_changing(k.iloc[-1], "datetime"):
                a, b = ma(k["close"], 5), ma(k["close"], 20)
                if b.iloc[-2] == b.iloc[-2]:
                    t.set_target_volume(2 if a.iloc[-2] > b.iloc[-2] else -2)
api.create_task(follow("SHFE.rb2005"))
while True:
    api.wait_update()
"""
REST = HEAD + """
api = TqApi(auth=TqAuth("", ""))
q = api.get_quote("SHFE.rb2005")
api.wait_update()
o = api.insert_order("SHFE.rb2005", "BUY", "OPEN", 3, limit_price=q.last_price * 0.99)
bad = api.insert_order("SHFE.rb2005", "SELL", "CLOSE", 1)
while o.status != "FINISHED":
    api.wait_update()
p = api.get_position("SHFE.rb2005")
print(bad.is_error, p.pos_long, p.pos_long_today, o.trade_price, q.datetime)
day = q.datetime[:10]
while q.datetime[:10] == day:
    api.wait_update()
print(p.pos_long_his, p.pos_long_today, q.price_tick, q.volume_multiple)
c = api.insert_order("SHFE.rb2005", "SELL", "CLOSE", 3)
api.wait_update()
print(c.status, p.pos_long)
api.close()
"""
DAYS = HEAD + """
import json, time
from datetime import datetime
from tqsdk.tafunc import time_to_datetime
api = TqApi(auth=TqAuth("", ""))
d, k, m = api.get_kline_serial("KQ.m@SHFE.rb", 86400, 30), api.get_kline_serial("KQ.m@SHFE.rb", 900, 50), api.get_kline_serial(["KQ.m@SHFE.rb", "KQ.m@SHFE.cu"], 900, 50)
q = api.get_quote("KQ.m@SHFE.rb")
while q.datetime < "2025-02-10 10:07:30":
    api.wait_update()
x = d.iloc[-1]
print(json.dumps([str(time_to_datetime(x.datetime)), x.open, x.high, x.low, x.close, x.volume, k.iloc[-2].close, k.high.iloc[-1], m.close1.iloc[-1], m.close1.iloc[-2], m.close.iloc[-2], q.pre_close, q.highest,
                  q.underlying_symbol, str(datetime.now()), datetime.fromtimestamp(k.datetime.iloc[-1] / 1e9).strftime("%H:%M"), time.strftime("%H:%M")]))
"""
TWICE = HEAD + """
for n in (5, 10, 20, 30, 40, 50):
    api = TqApi(TqSim(init_balance=200000), backtest=TqBacktest(date(2019, 1, 1), date(2019, 9, 1)))
    k = api.get_kline_serial("SHFE.rb2005", 14400, 60)
    t = TargetPosTask(api, "SHFE.rb2005")
    try:
        while True:
            api.wait_update()
            if api.is_changing(k.iloc[-1], "datetime"):
                t.set_target_volume(1 if k.close.iloc[-2] > ma(k.close, n).iloc[-2] else 0)
    except BacktestFinished:
        print(n, api.get_account().balance)
        api.close()
"""
GRID = HEAD + """
api = TqApi(auth=TqAuth("", ""))
q = api.get_quote("SHFE.rb2005")
def buy():
    return api.insert_order("SHFE.rb2005", "BUY", "OPEN", 100000)
buy()
api.wait_update()
api.wait_update()
raise ValueError(str(api.get_position("SHFE.rb2005").pos))
"""
PROGRAMS = {"cross": CROSS, "slow": SLOW, "old": OLD, "coroutine": COROUTINE, "rest": REST, "days": DAYS, "twice": TWICE, "money": GRID, "nothing": "def ma(x):\n    return x\n",
            "wall": HEAD + "import socket\nsocket.create_connection(('127.0.0.1', 80))\n"}


def crossing(m):
    """entries and exits of the hourly crossing: decided at the first opening of an hour, filled there"""
    c = m["c"].reshape(-1, 60)[:, -1]
    o = m["o"][::60]
    a, b = pd.Series(c).rolling(5).mean().to_numpy(), pd.Series(c).rolling(20).mean().to_numpy()
    out, side, at = [], 0, None
    for i in range(20, len(c)):
        want = 1 if a[i - 1] > b[i - 1] else -1
        if want != side:
            if side:
                out.append((int(m["time"][at * 60]), int(m["time"][i * 60]), side, o[at], o[i]))
            side, at = want, i
    return out


def main():
    m, other = market(1), market(2)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "bars").mkdir()
        np.savez(folder / "bars" / "BTCUSD_1m.npz", **m)
        np.savez(folder / "bars" / "ETHUSD_1m.npz", **other)

        def run(name):
            f = folder / f"{name}.py"
            f.write_text(PROGRAMS[name], encoding="utf-8")
            out = folder / name
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(WORKER), "--one", "--file", str(f), "--run-dir", str(out), "--bars", str(folder / "bars"), "--markets", "BTCUSD,ETHUSD", "--start", "2025-01-01",
                            "--end", "2025-01-13" if name == "slow" else "2025-02-15", "--trades", "--time-limit", "300"], capture_output=True, stdin=subprocess.DEVNULL)
            p, s = out / "result.json", out / "stdout.txt"
            return name, json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"status": "none"}, s.read_text(encoding="utf-8") if s.exists() else ""

        with ThreadPoolExecutor(5) as ex:
            got = {n: (r, s) for n, r, s in ex.map(run, PROGRAMS)}
    whole = crossing(m)
    units = 2 * 10 * 3800 / m["o"][0]
    for name in ("cross", "slow", "old", "coroutine"):
        r = (got[name][0].get("results") or [{}])[0]
        t = r.get("trade_list", [])
        want = [w for w in whole if name != "slow" or w[1] < BEGIN + 12 * 86400]
        same = len(t) == len(want) > 5 and all(a[0] == b[0] and a[1] == b[1] and a[7] == ("long" if b[2] > 0 else "short") and abs(a[3] - b[3]) < 1e-3 and abs(a[4] - b[4]) < 1e-3 and abs(a[2] - units) < 1e-6 for a, b in zip(t, want))
        check(f"hourly crossing, {name}", same, f"{len(t)} {len(want)} {t[:2]} {want[:2]} {str(got[name][0])[:500]}")
    cross, slow = got["cross"][0]["results"][0], got["slow"][0]["results"][0]
    check("steps left out only where nothing was read", cross["skipped"] == 45 * 24 and slow["skipped"] == 0 and slow["steps"] == 12 * 2880 - 1, f"{cross['skipped']} {slow['skipped']} {slow['steps']}")
    # equity: position at the close of every minute, its worst price inside
    t = cross["trade_list"]
    pos, cash = np.zeros(len(m["c"]) + 1), np.zeros(len(m["c"]) + 1)
    for q in t:
        a, b = ((q[k] - BEGIN) // 60 for k in (0, 1))
        s = q[2] * (1 if q[7] == "long" else -1)
        pos[a] += s
        cash[a] -= s * q[3]
        pos[b] -= s
        cash[b] += s * q[4]
    last = whole[-1]
    a = (last[1] - BEGIN) // 60             # the position still open at the end
    pos[a] -= last[2] * units
    cash[a] += last[2] * units * last[4]
    pos, cash = np.cumsum(pos)[:-1], np.cumsum(cash)[:-1]
    close, up, down = cash + pos * m["c"], cash + np.where(pos > 0, pos * m["h"], pos * m["l"]), cash + np.where(pos > 0, pos * m["l"], pos * m["h"])
    dd = np.max(np.maximum.accumulate(np.maximum(np.maximum(close, up), 0)) - np.minimum(close, down))
    check("equity drawdown", abs(dd - cross["equity_dd"]) < 0.5 and abs(sum(q[5] for q in t) - cross["net"]) < 1e-3, f"{dd} {cross['equity_dd']}")
    # a buy order one per cent below the first close
    r, text = got["rest"]
    lines = text.split("\n")
    px = m["c"][0] * 0.99
    i = int(np.flatnonzero(m["l"][1:] < px)[0]) + 1
    at, paid = (m["time"][i], m["o"][i]) if m["o"][i] < px else (m["time"][i] + 60, px)
    x = (r.get("results") or [{}])[0].get("trade_list") or [[0] * 10]
    check("a resting order", x[0][0] == at and abs(x[0][3] - paid) < 1e-3 and lines[0].startswith("True 3 3 "), f"{x} {at} {paid} {lines[:3]} {str(r)[:300]}")
    day = (int(at) // 86400 + 1) * 86400
    check("yesterday's position closes at the new day", x[0][1] == day and lines[1] == "3 0 1.0 10" and lines[2] == "FINISHED 0", f"{x} {day} {lines}")
    # candles of a day under way
    r, text = got["days"]
    try:
        v = json.loads(text)
        n = 40 * 1440 + 10 * 60 + 7
        f, g = 3800 / m["o"][0], 60000 / other["o"][0]
        d = slice(40 * 1440, n + 1)
        q = 40 * 1440 + 10 * 60
        exp = [m["o"][40 * 1440] * f, m["h"][d].max() * f, m["l"][d].min() * f, m["c"][n] * f, m["v"][d].sum(), m["c"][q - 1] * f, m["h"][q:n + 1].max() * f, other["c"][n] * g, other["c"][q - 1] * g, m["c"][q - 1] * f,
               m["c"][40 * 1440 - 1] * f, m["h"][d].max() * f]
        near = all(abs(a - b) < 1e-6 * max(abs(b), 1) for a, b in zip(v[1:13], exp))
        check("candles under way, a second market", near, f"{v} {exp}")
        check("one clock", v[0] == "2025-02-10 00:00:00" and v[13] == "SHFE.rb2710" and v[14].startswith("2025-02-10 10:07:59") and v[15] == "10:00" and v[16] == "10:07", str(v))
    except ValueError:
        check("candles under way, a second market", False, f"{text[:300]} {str(r)[:500]}")
    r, text = got["twice"]
    check("one run for each connection, four at most", len(r.get("results", [])) == 4 and text.count("\n") == 4 and all(q["deposit"] == 200000 for q in r["results"]), f"{len(r.get('results', []))} {text}")
    r, text = got["money"]
    check("an order beyond the money", r.get("results", [{}])[0].get("refused") == {"money": 1} and r["main_error"]["msg"] == "0", str(r)[:400])
    check("no program", got["nothing"][0]["status"] in ("no_strategy", "no_market"), str(got["nothing"][0])[:300])
    check("no network", got["wall"][0]["status"] == "error" and got["wall"][0]["sandbox"], str(got["wall"][0])[:400])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
