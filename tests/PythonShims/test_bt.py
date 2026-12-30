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
"""test_bt.py: the packages bt and ffn against sums made here date by date, and the worker run_bt.py.

    python test_bt.py"""
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2] / "src/Shims/Python"
sys.path.insert(0, str(ROOT))
import bt  # noqa: E402
import ffn  # noqa: E402

FAILS = []
A = bt.algos


def check(name, fine, text=""):
    print("ok  " if fine else "FAIL", name, "" if fine else text)
    if not fine:
        FAILS.append(name)


def raises(kind, call):
    try:
        call()
    except kind:
        return True
    return False


def prices(n=700, names="abcd", seed=3):
    rng = np.random.default_rng(seed)
    d = pd.bdate_range("2019-01-01", periods=n)
    return pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, (n, len(names))) * np.linspace(0.5, 1.6, len(names)), axis=0)), index=d, columns=list(names))


def by_hand(p, weights_on, whole=True, fee=lambda q, x: 0.0, start=1e6):
    """value at every date of a portfolio brought to weights_on(date number) (None: left alone)"""
    x = p.to_numpy()
    cash, held, out = start, np.zeros(x.shape[1]), []
    for i in range(len(x)):
        w = weights_on(i)
        if w is not None:
            for k in range(len(held)):          # first what goes, then the others in their order
                if k not in w and held[k]:
                    cash += held[k] * x[i, k] - fee(-held[k], x[i, k])
                    held[k] = 0.0
            base = cash + held @ x[i]
            for k, share in w.items():
                money = share * base - held[k] * x[i, k]
                q = money / x[i, k]
                if whole:
                    q = math.floor(q) if held[k] > 0 or held[k] == 0 and money > 0 else math.ceil(q)
                while whole and q and fee(q, x[i, k]) and q * x[i, k] + fee(q, x[i, k]) > money + 1e-6:
                    q -= 1
                cash -= q * x[i, k] + (fee(q, x[i, k]) if q else 0.0)
                held[k] += q
        out.append(cash + held @ x[i])
    return np.array(out)


def values(algos, p, **k):
    b = bt.Backtest(bt.Strategy("s", algos), p, **k)
    r = bt.run(b)
    return b.strategy.values.to_numpy()[1:], b, r


def main():
    p = prices()
    d = p.index
    new_month = [i for i in range(len(d)) if i == 0 or d[i].month != d[i - 1].month]
    equal = {k: 0.25 for k in range(4)}
    v, b, r = values([A.RunMonthly(), A.SelectAll(), A.WeighEqually(), A.Rebalance()], p)
    want = by_hand(p, lambda i: equal if i in new_month and i != len(d) - 1 else None)
    check("equal weights each month", np.allclose(v, want, atol=1e-6), f"{v[-1]} {want[-1]}")
    costly = lambda q, x: max(1.0, 0.01 * abs(q))
    v, b, r = values([A.RunWeekly(), A.SelectAll(), A.WeighEqually(), A.Rebalance()], p, commissions=costly)
    week = [i for i in range(len(d)) if i == 0 or d[i].isocalendar()[1] != d[i - 1].isocalendar()[1]]
    want = by_hand(p, lambda i: equal if i in week and i != len(d) - 1 else None, fee=costly)
    check("each week, with a commission", np.allclose(v, want, atol=1e-6) and b.strategy.fees.sum() > 100, f"{v[-1]} {want[-1]} {b.strategy.fees.sum()}")
    v, b, r = values([A.RunQuarterly(run_on_end_of_period=True, run_on_first_date=False), A.SelectAll(), A.WeighEqually(), A.Rebalance()], p, integer_positions=False, initial_capital=5000.0)
    ends = [i for i in range(1, len(d) - 1) if d[i].quarter != d[i + 1].quarter]
    check("end of a quarter, parts of units", np.allclose(v, by_hand(p, lambda i: equal if i in ends else None, whole=False, start=5000.0), atol=1e-6))
    # the two with the best three months
    def best(i):
        if i not in new_month or i == len(d) - 1:
            return None
        a = d.searchsorted(d[i] - pd.DateOffset(months=3))
        if d[i] - pd.DateOffset(months=3) < d[0]:           # the date before the first has no price, so nothing has a gain yet
            return {}
        g = p.iloc[i] / p.iloc[a] - 1
        return {k: 0.5 for k in np.argsort(-g.to_numpy())[:2]}
    v, b, r = values([A.RunMonthly(), A.SelectAll(), A.SelectMomentum(2), A.WeighEqually(), A.Rebalance()], p)
    want = by_hand(p, best)
    check("momentum", np.allclose(v, want, atol=1e-6), f"{v[-1]} {want[-1]}")
    # a table of signals and one of weights, short too
    sig = p > p.rolling(50).mean()
    v, b, r = values([A.SelectWhere(sig), A.WeighEqually(), A.Rebalance()], p)
    rows = sig.to_numpy()
    want = by_hand(p, lambda i: {k: 1 / rows[i].sum() for k in np.flatnonzero(rows[i])})
    check("signals every day", np.allclose(v, want, atol=1e-6), f"{v[-1]} {want[-1]}")
    w = pd.DataFrame({"a": 0.6, "b": -0.4}, index=d[::20])
    v, b, r = values([A.WeighTarget(w), A.Rebalance()], p)
    want = by_hand(p, lambda i: {0: 0.6, 1: -0.4} if i % 20 == 0 else None)
    check("weights of a table, short too", np.allclose(v, want, atol=1e-6) and (b.positions["b"].iloc[-1] < 0), f"{v[-1]} {want[-1]}")
    check("price is an index of the value", abs(r.prices["s"].iloc[-1] - v[-1] / 1e4) < 1e-9 and abs(r[0].total_return - (v[-1] / 1e6 - 1)) < 1e-12)
    # figures
    s = r.prices["s"]
    q = s.pct_change().dropna()
    y = (s.index[-1] - s.index[0]).total_seconds() / 365.25 / 86400
    z = r["s"]
    good = [(z.cagr, (s.iloc[-1] / s.iloc[0]) ** (1 / y) - 1), (z.max_drawdown, (s / s.cummax() - 1).min()), (z.daily_vol, q.std() * math.sqrt(252)), (z.daily_sharpe, q.mean() / q.std() * math.sqrt(252)),
            (z.daily_sortino, q.mean() / math.sqrt((np.minimum(q, 0) ** 2).mean()) * math.sqrt(252)), (r.stats.loc["best_day", "s"], q.max())]
    check("figures", all(abs(a - b) < 1e-9 for a, b in good), str(good))
    t = r.get_transactions()
    check("orders add up to the holding", t.loc[(slice(None), "a"), "quantity"].sum() == b.positions["a"].iloc[-1] and list(t.columns) == ["price", "quantity"])
    # weights from the past
    past = p.pct_change().dropna().iloc[-100:]
    iv = ffn.calc_inv_vol_weights(past)
    check("inverse deviation", np.allclose(iv, (1 / past.std()) / (1 / past.std()).sum()))
    c = past.cov().to_numpy()
    e = past.calc_erc_weights(covar_method="standard").to_numpy()
    risk = e * (c @ e)
    check("equal shares of the risk", abs(e.sum() - 1) < 1e-9 and risk.std() / risk.mean() < 1e-4, str(risk))
    m = ffn.calc_mean_var_weights(past, covar_method="standard").to_numpy()
    ratio = lambda w: (w @ past.mean().to_numpy()) / math.sqrt(w @ c @ w)
    draws = np.random.default_rng(1).dirichlet(np.ones(4), 4000)
    check("best ratio of mean and deviation", abs(m.sum() - 1) < 1e-6 and ratio(m) >= max(ratio(x) for x in draws) - 1e-3, f"{m} {ratio(m)} {max(ratio(x) for x in draws)}")
    lim = ffn.limit_weights({"a": 0.7, "b": 0.2, "c": 0.1}, 0.5)
    check("limited weights", np.allclose([lim[k] for k in "abc"], [0.5, 1 / 3, 1 / 6]))
    # algos of one's own, flows, logic
    seen = []

    class Mine(bt.Algo):
        def __init__(self, few):
            super().__init__()
            self.few = few

        def __call__(self, target):
            u = target.universe
            seen.append((target.now, u.index[-1], len(u), target.temp["selected"]))
            target.temp["weights"] = pd.Series({"a": 0.5}) if len(u) % self.few else {}
            return True

    b = bt.Backtest(bt.Strategy("own", [A.SelectThese(["a", "b"]), Mine(7), A.Rebalance()]), p.iloc[:60])
    bt.run(b)
    pos = b.positions["a"].to_numpy()[1:]
    check("an algo of one's own sees no later price", all(a == b and n == i + 2 for i, (a, b, n, _) in enumerate(seen)) and seen[0][3] == ["a", "b"] and all((q == 0) == ((i + 2) % 7 == 0) for i, q in enumerate(pos)))
    b = bt.Backtest(bt.Strategy("in", [A.RunMonthly(run_on_first_date=False), A.CapitalFlow(1000), A.SelectAll(), A.WeighEqually(), A.Rebalance()]), p * 0 + 50.0, initial_capital=0.0 + 1000)
    r = bt.run(b)
    check("money from outside is no gain", abs(r.prices["in"].iloc[-1] - 100) < 1e-9 and b.strategy.value == 1000 * (len(new_month)), f"{b.strategy.value}")
    once = A.RunOnce()
    either = A.Or([once, A.RunIfOutOfBounds(0.1)])
    b = bt.Backtest(bt.Strategy("band", [A.WeighSpecified(a=0.5, d=0.5), either, A.Rebalance()]), p)
    bt.run(b)
    n = b.strategy.get_transactions().index.get_level_values(0).nunique()
    x, y = p["a"].to_numpy(), p["d"].to_numpy()
    k, j = 1, 0
    for i in range(1, len(p)):
        a1 = x[i] / x[j] / (x[i] / x[j] + y[i] / y[j])
        if abs(a1 - 0.5) / 0.5 > 0.1:
            k, j = k + 1, i
    check("only when a holding left its band", n == k > 1, f"{n} {k}")
    # strategies inside a strategy
    s1 = bt.Strategy("s1", [A.RunOnce(), A.SelectThese(["a"]), A.WeighEqually(), A.Rebalance()])
    s2 = bt.Strategy("s2", [A.RunMonthly(), A.SelectThese(["b", "c"]), A.WeighEqually(), A.Rebalance()])
    top = bt.Strategy("top", [A.RunMonthly(), A.SelectAll(), A.WeighEqually(), A.Rebalance()], [s1, s2])
    r = bt.run(bt.Backtest(top, p, integer_positions=False), bt.Backtest(s1, p, integer_positions=False), bt.Backtest(s2, p, integer_positions=False))
    two = r.prices[["s1", "s2"]].iloc[1:].set_axis(["a", "b"], axis=1)
    want = by_hand(two, lambda i: {0: 0.5, 1: 0.5} if i in new_month and i != len(d) - 1 else None, whole=False)
    got = r.backtests["top"].strategy.values.to_numpy()[1:]
    check("strategies inside a strategy", np.allclose(got, want, rtol=1e-9) and "top>s2>c" in r.get_weights("top").columns, f"{got[-1]} {want[-1]} {list(r.get_weights('top').columns)}")
    check("closed holdings of a date without a price", raises(Exception, lambda: values([A.RunOnce(), A.SelectAll(), A.WeighEqually(), A.Rebalance()], p.where(p.index != d[50]))))
    check("two columns of one name", raises(Exception, lambda: bt.Backtest(s1, pd.concat([p, p], axis=1))))
    worker()
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


def worker():
    """the worker on bars made here"""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "bars").mkdir()
        p = prices(names=["SPY", "AGG", "US500"])
        for k in p:
            v = p[k].to_numpy()
            np.savez(t / "bars" / f"{k}_1d.npz", time=(p.index.astype("int64") // 10 ** 9).to_numpy(), o=v, h=v * 1.001, l=v * 0.999, c=v, v=v * 0 + 1000)
        RUN = "s = bt.Strategy('m', [bt.algos.RunMonthly(), bt.algos.SelectAll(), bt.algos.WeighEqually(), bt.algos.Rebalance()])\nbt.run(bt.Backtest(s, data))\n"
        body = {"plain": "import bt\ndata = bt.get('spy,agg', start='2019-03-01')\ns = bt.Strategy('x', [bt.algos.RunMonthly(), bt.algos.SelectAll(), bt.algos.WeighEqually(), bt.algos.Rebalance()])\n"
                         "r = bt.run(bt.Backtest(s, data))\nr.display()\nr.plot()\nprint(r.get_security_weights().tail())\n",
                "never": "import bt\ndef make(prices):\n    s = bt.Strategy('y', [bt.algos.RunWeekly(), bt.algos.SelectAll(), bt.algos.WeighInvVol(), bt.algos.Rebalance()])\n    return bt.Backtest(s, prices)\n",
                "only": "import bt\ns = bt.Strategy('z', [bt.algos.RunOnce(), bt.algos.SelectAll(), bt.algos.WeighEqually(), bt.algos.Rebalance()])\n",
                "none": "def f(x):\n    return x\n",
                "made": "import bt, numpy as np\ndata = bt.get('spy,agg', start='2019-03-01')\ndata['spy'] = 100 * np.exp(np.linspace(0, 1, len(data)))\n" + RUN,
                "scaled": "import bt\ndata = bt.get('spy,agg', start='2019-03-01')\ndata = data / data.iloc[0] * 100\n" + RUN,
                "candle": "import bt\nimport pandas as pd\ndata = pd.DataFrame({'Open': bt.get('spy').iloc[:, 0], 'Volume': 1000.0})\n" + RUN,
                "column": "import bt\nimport pandas as pd\ndata = pd.read_csv('../assets/AGG.csv', index_col='Date', parse_dates=True)[['Close']]\n" + RUN,
                "table": "import bt\nimport pandas as pd\ndata = pd.read_csv('my_funds.csv', index_col=0, parse_dates=True)\nprint(['SPY', 'AGG'])\n" + RUN,
                "query": "import bt\nimport pandas as pd\nfrom sqlalchemy import create_engine\ncon = create_engine('mysql+pymysql://u:p@host/db')\n"
                         "data = pd.read_sql(\"select SPY,AGG,Date from adj_close where Date between '2019-03-01' and '2019-12-31'\", con).set_index('Date')\n" + RUN}
        # [SETTINGS-FILES] a program that looks for the folder of its repository first; the prices in it come from the run's bars
        body["folder"] = ("import bt\nimport pandas as pd\nfrom pathlib import Path\nhome = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / 'course' / 'data').is_dir())\n"
                          "data = pd.read_csv(home / 'course' / 'data' / 'SPY_AGG.csv', index_col=0, parse_dates=True)\nprint(['SPY', 'AGG'])\n" + RUN)
        empty = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
        for f in ("bots", "blobs/e6"):
            (t / "data" / f).mkdir(parents=True)
        (t / "data" / "blobs" / "e6" / empty).write_bytes(b"")

        def run(n):
            (t / f"{n}.py").write_text(body[n], encoding="utf-8", newline="")
            if n == "folder":
                name = hashlib.sha256(body[n].encode()).hexdigest()
                (t / "data" / "bots" / f"{name}.json").write_text(json.dumps({"path": "main.py", "files": {"course/data/.keep": empty}}), encoding="utf-8")
            subprocess.run([sys.executable, "-B", str(ROOT / "quantrolean_shims/run_bt.py"), "--file", str(t / f"{n}.py"), "--run-dir", str(t / n), "--bars", str(t / "bars"), "--data", str(t / "data"), "--trades", "--equity"],
                           capture_output=True, stdin=subprocess.DEVNULL)
            f = t / n / "result.json"
            return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": "none"}

        with ThreadPoolExecutor(5) as ex:
            got = dict(zip(body, ex.map(run, body)))
        x = got["plain"]
        q = (x.get("results") or [{}])[0]
        tl = q.get("trade_list") or [[0] * 10]
        first = p.loc["2019-03-01":]
        at = pd.Timestamp(tl[0][0], unit="s", tz="UTC").tz_convert("America/New_York")
        price = {"SPY": first["SPY"].iloc[0], "AGG": first["AGG"].iloc[0]}[tl[0][6]] if tl[0][6] else 0
        check("worker: trades of a script", x["status"] == "ok" and q["trades"] > 10 and str(at)[:16] == "2019-03-01 16:00" and abs(tl[0][3] - price) < 1e-6 and q["markets"] == ["AGG", "SPY"]
              and (Path(t / "plain" / "equity_0.csv")).exists(), str(x)[:900])
        v = pd.read_csv(t / "plain" / "equity_0.csv")["equity"].to_numpy() if (t / "plain" / "equity_0.csv").exists() else np.zeros(1)
        check("worker: the fall of the equity", abs((np.maximum.accumulate(v) - v).max() - q.get("equity_dd", -1)) < 0.01 and abs(v[-1] - 1e6 - q.get("net", 0)) < 0.01)
        check("worker: a function that builds one is called", got["never"].get("status") == "ok" and got["never"]["results"][0]["trades"] > 100, str(got["never"])[:700])
        check("worker: a strategy nobody runs", got["only"].get("status") == "ok" and got["only"]["results"][0]["open_at_end"] >= 1, str(got["only"])[:700])
        why = {n: (got[n]["status"], (got[n].get("results") or [{}])[0].get("refused")) for n in ("made", "scaled", "candle")}
        check("worker: prices of no market", why["made"] == ("refused", "prices of its own: spy") and why["scaled"] == ("ok", None) and why["candle"][0] == "refused" and "candle" in why["candle"][1], str(why))
        q = (got["column"].get("results") or [{}])[0]
        check("worker: a column called Close is the market of its file", got["column"]["status"] == "ok" and q.get("markets") == ["AGG"], str(got["column"])[:700])
        for n, end in (("table", str(p.index[-1])[:10]), ("query", "2019-12-31")):
            q = (got[n].get("results") or [{}])[0]
            check(f"worker: a table of closes, {n}", q.get("markets") == ["AGG", "SPY"] and q.get("trades", 0) > 5 and q["until"] <= end and abs(pd.Timestamp(q["until"]) - pd.Timestamp(end)).days < 5, str(got[n])[:900])
        q = (got["folder"].get("results") or [{}])[0]
        check("worker: the folder of the repository, prices of the run", got["folder"].get("settings") == ["course/data/.keep"] and q.get("trades", 0) > 0, str(got["folder"])[:900])
        check("worker: no strategy", got["none"]["status"] == "no_strategy", str(got["none"])[:300])


if __name__ == "__main__":
    main()
