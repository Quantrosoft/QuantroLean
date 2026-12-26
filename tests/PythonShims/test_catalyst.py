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
"""Checks of the Catalyst layer (quantrolean_shims/catalyst_names.py, run_catalyst.py) on bars made up here.

  python tests/PythonShims/test_catalyst.py"""
import json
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

from quantrolean_shims import catalyst_names as cn  # noqa: E402

bad = []


def check(name, good, more=""):
    print(("ok    " if good else "FAIL  ") + name + (f"  {more}" if more and not good else ""))
    if not good:
        bad.append(name)


class Market:
    def __init__(self, name, seed, days=40, start=1735689600, gaps=0.02):
        dice = np.random.default_rng(seed)
        t = start + 60 * np.arange(days * 1440)
        t = t[dice.random(len(t)) > gaps]                       # some minutes without a bar
        c = 100 * np.exp(np.cumsum(dice.normal(0, 0.0008, len(t))))
        o = np.r_[100.0, c[:-1]]
        w = np.abs(dice.normal(0, 0.0004, (2, len(t)))) * c
        self.name, self.t, self.o, self.c, self.h, self.l, self.v = name, t, o, c, np.maximum(o, c) + w[0], np.minimum(o, c) - w[1], dice.integers(1, 90, len(t)).astype(float)


class World:
    def __init__(self, begin=5):
        self.m = {"btc_usdt": Market("BTCUSD", 1), "eth_usdt": Market("ETHUSD", 2)}
        self.begin = begin

    def market(self, pair):
        return self.m[pair]

    def first(self, daily):
        return int(self.m["btc_usdt"].t[0])

    def steps(self, m, daily):
        d = m.t // 86400
        return m.t[np.r_[d[1:] != d[:-1], True]] if daily else m.t[m.t >= m.t[0] + self.begin * 86400]


def table(m, until, rule):
    """the slow way: a table of the minutes up to one moment, cut on the clock by pandas"""
    k = m.t <= until
    t = pd.DataFrame({"open": m.o[k], "high": m.h[k], "low": m.l[k], "close": m.c[k], "volume": m.v[k]}, index=pd.to_datetime(m.t[k], unit="s", utc=True))
    r = t.resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    r["close"] = r["close"].ffill()
    for f in ("open", "high", "low"):
        r[f] = r[f].fillna(r["close"])
    return r


def history():
    """data.history against the slow way at 40 moments, every frequency"""
    world, seen = World(), {"n": 0, "worst": 0.0, "shape": True}

    def initialize(context):
        context.a, context.b, context.i = cn.symbol("btc_usdt"), cn.symbol("eth_usdt"), 0

    def handle(context, data):
        context.i += 1
        if context.i % 1201:
            return
        now = cn.get_datetime()
        for asset in (context.a, context.b):
            for freq, rule, count in (("1T", "1min", 30), ("5T", "5min", 20), ("30T", "30min", 12), ("60T", "60min", 7), ("4H", "4h", 9), ("1D", "1D", 4), ("1d", "1D", 1)):
                got = data.history(asset, ["open", "high", "low", "close", "volume"], bar_count=count, frequency=freq)
                want = table(asset._m, now.timestamp(), rule).iloc[-count:]
                # the clock may be on in a bar this asset has no minute of yet: then it repeats the last close
                want = want.reindex(got.index)
                want["close"] = want["close"].ffill()
                gap = want["open"].isna()
                for f in ("open", "high", "low"):
                    want.loc[gap, f] = want.loc[gap, "close"]
                want["volume"] = want["volume"].fillna(0.0)
                seen["shape"] &= len(got) == count
                seen["worst"] = max(seen["worst"], float(np.nanmax(np.abs(got.to_numpy() - want.to_numpy()))) if not gap.iloc[0] or count > 1 else 0.0)
                seen["n"] += 1
        price = data.history(context.a, "price", 3, "1T")
        both = data.history([context.a, context.b], "close", bar_count=5, frequency="1H")
        many = data.history([context.a, context.b], ["open", "close"], bar_count=5, frequency="1H")
        seen["shape"] &= isinstance(price, pd.Series) and price.iloc[-1] == data.current(context.a, "price") and list(both.columns) == [context.a, context.b] and bool(many["close"].equals(both))
        turned = many.swapaxes(2, 0)
        seen["shape"] &= bool(turned.iloc[0]["close"].equals(both[context.a])) and list(turned.items) == [context.a, context.b] and list(many.items) == ["open", "close"]
        seen["shape"] &= cn.symbol("USDT_BTC") is context.a and list(context.exchanges) == ["bitfinex", "poloniex"] and context.exchanges["binance"].name == "binance"
        context.exchanges.pop("binance")
    cn.Engine(world, initialize, handle, exchange="bitfinex, poloniex").run()
    check(f"history: {seen['n']} tables as pandas cuts them", seen["n"] > 400 and seen["worst"] < 1e-9 and seen["shape"], str(seen))


def orders():
    """market, limit and stop orders fill at the close of the bar that comes after them, or later"""
    world, log = World(), {}
    m = world.m["btc_usdt"]

    def initialize(context):
        context.a, context.i = cn.symbol("btc_usdt"), 0

    def handle(context, data):
        i, a = context.i, context.a
        px = data.current(a, "price")
        if i == 0:
            log["i"], log["market"] = int(cn._now().at(a)), cn.order(a, 2.0)
            log["empty"] = context.portfolio.positions[a].amount == 0 and len(context.portfolio.positions) == 0
        if i == 1:
            log["held"], log["cash"] = context.portfolio.positions[a].amount, context.portfolio.cash
            log["limit"], log["limit at"] = cn.order(a, 1.0, limit_price=px * 0.995), px * 0.995
            log["stop"], log["stop at"] = cn.order(a, -1.0, stop_price=px * 0.99), px * 0.99
            log["waiting"] = [o.id for o in cn.get_open_orders(a)]
        if i == 2:
            log["dropped"] = cn.order(a, 5.0, limit_price=px * 0.5)
            cn.cancel_order(log["dropped"])
        if i == 20000:
            cn.order_target_percent(a, 0.5)
        if i == 20001:
            log["half"] = context.portfolio.positions[a].amount * px / context.portfolio.portfolio_value
            context.order_target(a, 0)
        if i == 20002:
            log["flat"] = a not in context.portfolio.positions
        context.i += 1
    e = cn.Engine(world, initialize, handle, capital=10000)
    perf = e.run()
    i, o = log["i"], {x.id: x for x in e.orders}
    check("market order at the next bar's close", o[log["market"]].executed_price == m.c[i + 1] and log["held"] == 2.0 and abs(log["cash"] - (10000 - 2 * m.c[i + 1])) < 1e-9)
    later = m.c[i + 2:]
    k = int(np.flatnonzero(later <= log["limit at"])[0])
    check("limit order at the first close not above it", o[log["limit"]].executed_price == later[k], f"{o[log['limit']].executed_price} {later[k]}")
    k = int(np.flatnonzero(later <= log["stop at"])[0])
    check("stop order at the first close that reaches it", o[log["stop"]].executed_price == later[k])
    check("cancelled order stays out", o[log["dropped"]].status == 2 and o[log["dropped"]].filled == 0 and log["waiting"] == [log["limit"], log["stop"]])
    check("half of the money, then flat", abs(log["half"] - 0.5) < 0.01 and log["flat"] and log["empty"], str(log["half"]))
    units = sum(q for _, _, q, _ in e.fills)
    check("cash and the table add up", abs(units) < 1e-9 and abs(perf["portfolio_value"].iloc[-1] - 10000 + sum(q * p for _, _, q, p in e.fills)) < 1e-6 and len(cn.extract_transactions(perf)) == len(e.fills))


def daily():
    """a step a day; the day rules; nothing known early"""
    world, seen = World(), {"steps": 0, "mondays": 0, "noon": 0, "same": True}
    m = world.m["btc_usdt"]

    def initialize(context):
        context.a = cn.symbol("btc_usdt")
        cn.schedule_function(lambda c, d: seen.__setitem__("mondays", seen["mondays"] + 1), cn.date_rules.week_start(), cn.time_rules.market_open())

    def handle(context, data):
        seen["steps"] += 1
        k = m.t // 86400 == int(cn.get_datetime().timestamp()) // 86400
        seen["same"] &= data.current(context.a, "high") == m.h[k].max() and data.current(context.a, "volume") == m.v[k].sum() and data.current(context.a, "price") == m.c[k][-1]
    cn.Engine(world, initialize, handle, daily=True).run()
    days = pd.to_datetime(np.unique(m.t // 86400) * 86400, unit="s")
    check("daily mode: one step a day, its own bar", seen["steps"] == len(days) and seen["same"])
    check("week_start runs on Mondays", seen["mondays"] == int((days.weekday == 0).sum()), str(seen))

    def start(context):
        cn.symbol("btc_usdt")
        cn.schedule_function(lambda c, d: seen.__setitem__("noon", seen["noon"] + (cn.get_datetime().hour == 12)), cn.date_rules.every_day(), cn.time_rules.market_open(hours=12))
    cn.Engine(world, start).run()
    t = m.t[m.t >= m.t[0] + 5 * 86400]
    check("time rule at noon", seen["noon"] == int((t % 86400 == 43200).sum()), str(seen))


ALGORITHM = '''
from logbook import Logger
import pandas as pd
import talib
from catalyst import run_algorithm
from catalyst.api import order_target_percent, record, symbol
from catalyst.exchange.utils.stats_utils import extract_transactions, get_pretty_stats
log = Logger("test")
def initialize(context):
    context.asset = symbol("neo_btc")
    context.i = 0
def handle_data(context, data):
    context.i += 1
    if context.i % 30:
        return
    p = data.history(context.asset, "price", bar_count=40, frequency="30T")
    fast, slow = p.rolling(5).mean()[-1], p.rolling(20).mean()[-1]
    record(price=p[-1], fast=fast)
    order_target_percent(context.asset, 1 if fast > slow else 0)
def analyze(context, perf):
    raise RuntimeError("not called")
if __name__ == "__main__":
    perf = run_algorithm(capital_base=1000, data_frequency="minute", initialize=initialize, handle_data=handle_data, analyze=analyze, exchange_name="poloniex",
                         algo_namespace="x", quote_currency="usd", start=pd.to_datetime("2017-9-1", utc=True), end=pd.to_datetime("2017-10-1", utc=True))
    print(get_pretty_stats(perf), len(extract_transactions(perf)))
'''


def worker():
    """the worker on a file, with two folders one behind the other"""
    with tempfile.TemporaryDirectory() as tmp:
        m = Market("BTCUSD", 3, days=30)
        cut = len(m.t) // 2
        for name, k in (("a", slice(0, cut + 500)), ("b", slice(cut, None))):       # they overlap
            os.makedirs(f"{tmp}/{name}")
            np.savez(f"{tmp}/{name}/BTCUSD_1m.npz", time=m.t[k], **{x: getattr(m, x)[k] for x in "ohlcv"})
        Path(tmp, "algo.py").write_text(ALGORITHM, encoding="utf-8")
        p = subprocess.run([sys.executable, "-I", "-B", str(SHIMS / "quantrolean_shims" / "run_catalyst.py"), "--file", f"{tmp}/algo.py", "--run-dir", f"{tmp}/run", "--bars", f"{tmp}/a,{tmp}/b",
                            "--start", "2025-01-05", "--end", "2025-01-29", "--trades", "--equity"], capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        path = Path(tmp, "run", "result.json")
        if not path.exists():
            check("the worker writes a result", False, p.stderr[-600:])
            return
        out = json.loads(path.read_text(encoding="utf-8"))
        r = (out.get("results") or [{}])[0]
        check("the worker runs the file", out["status"] == "ok" and r.get("trades", 0) > 20 and "main_error" not in out, json.dumps(out)[:700])
        if out["status"] != "ok":
            return
        close = dict(zip((m.t + 60).tolist(), m.c.tolist()))
        T = r["trade_list"]
        check("its trades are at the closes of their minutes", all(abs(close[x[0]] - x[3]) < 1e-6 and abs(close[x[1]] - x[4]) < 1e-6 for x in T))
        check("they add up to its net", abs(sum(x[5] for x in T) - r["net"]) < 0.01 or r["open_at_end"] == 1, f"{sum(x[5] for x in T)} {r['net']}")
        check("the pair is listed as substituted", out.get("substituted") == {"neo_btc": "BTCUSD"} and T[0][6] == "BTCUSD" and r["first"] == "2025-01-05")
        check("a row a day of equity", len(Path(tmp, "run", r["equity_file"]).read_text().splitlines()) == 25)


if __name__ == "__main__":
    history()
    orders()
    daily()
    worker()
    print("all passed" if not bad else f"{len(bad)} FAILED: {bad}")
    sys.exit(bool(bad))
