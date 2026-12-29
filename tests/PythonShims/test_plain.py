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
"""Checks of the layer for programs with a backtest of their own (quantrolean_shims/run_plain.py) on daily bars made up here: python tests/PythonShims/test_plain.py"""
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

WORKER = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python" / "quantrolean_shims" / "run_plain.py"
LOAD = "import yfinance as yf, pandas as pd, numpy as np\ndf = yf.download('AAPL', start='2020-01-01', end='2023-01-01')\n"
WAVE = LOAD + "df['Signal'] = np.where(df['Close'] > df['Close'].rolling(5).mean(), 1, 0)\ndf['Returns'] = df['Close'].pct_change()\n"
PROGRAMS = {
    # the day after its signal, costs where it changes
    "table": WAVE + "df['Position'] = df['Signal'].shift(1)\ndf['Strategy_Returns'] = df['Position'] * df['Returns'] - 0.001 * df['Position'].diff().abs()\n",
    # written for the later yfinance, whose columns are (field, ticker) for one ticker too; nothing in the text says so
    "levels": LOAD + "df.columns = [c[0].lower() for c in df.columns]\ndf['signal'] = np.where(df['close'] > df['close'].rolling(5).mean(), 1, 0)\ndf['strategy'] = df['signal'].shift(1) * df['close'].pct_change()\n",
    # the return of the bar whose close makes the signal
    "late": WAVE + "df['Strategy'] = df['Signal'] * df['Returns'] * 100\n",
    # the mean of the bars around it
    "ahead": LOAD + "df['Signal'] = np.where(df['Close'].rolling(9, center=True).mean().diff() > 0, 1, -1)\ndf['Strategy'] = df['Signal'].shift(1) * df['Close'].pct_change()\n",
    # orders, not a state; never short
    "orders": LOAD + "m = df['Close'].rolling(5).mean()\nup = df['Close'] > m\ndf['Signal'] = 0\ndf.loc[up & ~up.shift(1, fill_value=False), 'Signal'] = 1\ndf.loc[~up & up.shift(1, fill_value=False), 'Signal'] = -%d\n" % 1,
    # a walk over the rows with a list of trades, buys and sells at the close
    "walk": LOAD + """
def walk(df):
    m, have, trades = df['Close'].rolling(5).mean(), None, []
    for i in range(5, len(df)):
        c = float(df['Close'].iloc[i])
        if have is None and c > m.iloc[i]:
            have = (df.index[i], c)
        elif have is not None and c <= m.iloc[i]:
            trades.append({'entry_date': have[0], 'exit_date': df.index[i], 'entry_price': have[1], 'exit_price': c, 'pnl': c - have[1]})
            have = None
    return len(trades)
print(walk(df))
""",
    # series outside of a table, held from open to open; the ticker of the position is the second one
    "loose": LOAD.replace("'AAPL'", "'SPY'") + """
px = yf.download('EURUSD=X')
signal = (px['Close'] > px['Close'].rolling(5).mean()).astype(int)
position = signal.shift(1).fillna(0)
strategy = position * (px['Open'].shift(-1) / px['Open'] - 1)
""",
    # in at the open, out at the close
    "day": LOAD + "df['Signal'] = np.where(df['Open'] > df['Close'].shift(1), -1, 1)\ndf['Strategy'] = df['Signal'] * (df['Close'] / df['Open'] - 1)\n",
    # a live loop behind the test
    "live": WAVE + "df['Strategy'] = df['Signal'].shift(1) * df['Returns']\nimport time\nwhile True:\n    try:\n        time.sleep(60)\n    except:\n        pass\n",
    # a table of weeks
    "weeks": LOAD + "w = df['Close'].resample('W-FRI').last().to_frame('px')\nw['sig'] = (w.px > w.px.rolling(3).mean()).astype(int)\nw['ret'] = w.px.pct_change()\nw['strategy'] = w.sig.shift(1) * w.ret\n",
    # nobody calls it
    "called": "import numpy as np\n\ndef strategy(df, n=5):\n    df = df.copy()\n    df['signal'] = np.where(df['Close'] > df['Close'].rolling(n).mean(), 1, 0)\n    df['strategy'] = df['signal'].shift(1) * df['Close'].pct_change()\n    return df['strategy'].cumsum()\n",
}


def bars(folder: Path) -> dict:
    """420 weekdays of a walk that goes on in its direction; each bar opens a little off the close before"""
    d = np.arange(np.datetime64("2021-01-01"), np.datetime64("2023-01-01"))
    d = d[np.is_busday(d)][:420]
    t, out = d.astype("datetime64[s]").astype(np.int64), {}
    for i, sym in enumerate(("US500", "NAS100", "EURUSD", "AAPL", "SPY")):
        rng = np.random.default_rng(i)
        x = rng.normal(0, 0.01, len(d))
        for k in range(1, len(x)):
            x[k] += 0.45 * x[k - 1]
        c = 100 * np.exp(np.cumsum(x))
        o = np.r_[100.0, c[:-1]] * (1 + rng.normal(0, 0.001, len(d)))
        out[sym] = dict(time=t, o=o, h=np.maximum(o, c) * 1.002, l=np.minimum(o, c) * 0.998, c=c, v=np.ones(len(d)))
        np.savez(folder / f"{sym}_1d.npz", **out[sym])
    return out


def run(work: Path, name: str) -> dict:
    (work / f"{name}.py").write_text(PROGRAMS[name], encoding="utf-8")
    p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(WORKER), "--file", str(work / f"{name}.py"), "--run-dir", str(work / name), "--bars", str(work / "bars"), "--start", "2021-01-01", "--end", "2023-01-01",
                        "--markets", "NAS100", "--time-limit", "60", "--trades"], capture_output=True, text=True, timeout=150, stdin=subprocess.DEVNULL)
    assert (work / name / "result.json").exists(), (name, p.stderr[-2000:])
    return json.loads((work / name / "result.json").read_text(encoding="utf-8"))


def expected(x: dict, wait: int = 1, short: bool = False) -> list:
    """[(entry, exit, units, net)] of holding the market while the close is above its mean of 5, from the open `wait` bars later on"""
    c, o = x["c"], x["o"]
    m = np.array([np.nan if i < 4 else c[i - 4:i + 1].mean() for i in range(len(c))])
    p = np.r_[np.zeros(wait), np.where(c > m, 1, 0)[:-wait]]
    out, at = [], None
    for i in range(len(p)):
        if p[i] and at is None:
            at = i
        elif not p[i] and at is not None:
            u = 10000 / o[at]
            out.append((int(x["time"][at]), int(x["time"][i]), u * (o[i] - o[at])))
            at = None
    return out


def expected_weeks(x: dict) -> list:
    """the same for a table of weeks: the last close of each against the mean of three, held from the first bar of the next one"""
    day = x["time"] // 86400
    week = (day + 5) // 7                                       # each ends with a Friday; day 0 was a Thursday
    last = np.r_[np.flatnonzero(np.diff(week)), len(day) - 1]
    c = x["c"][last]
    p = np.array([i >= 2 and c[i] > c[i - 2:i + 1].mean() for i in range(len(c))])
    hold = np.zeros(len(day), bool)
    for i in range(1, len(last)):
        hold[last[i - 1] + 1:last[i] + 1] = p[i - 1]
    k = np.flatnonzero(np.diff(np.r_[False, hold]))
    return [(int(x["time"][a]), int(x["time"][z]), 10000 / x["o"][a] * (x["o"][z] - x["o"][a])) for a, z in zip(k[::2], k[1::2])]


def same(r: dict, want: list, least: int = 20) -> bool:
    got = r["trade_list"]
    return len(want) >= least and len(got) == len(want) and all(g[0] == w[0] and g[1] == w[1] and abs(g[5] - w[2]) < 1e-3 for g, w in zip(got, want))


def main():
    with tempfile.TemporaryDirectory(prefix="plain_") as tmp:
        work = Path(tmp)
        (work / "bars").mkdir()
        market = bars(work / "bars")["NAS100"]
        with ThreadPoolExecutor(4) as ex:
            q = dict(zip(PROGRAMS, ex.map(lambda n: run(work, n), PROGRAMS)))
    bad = []

    def check(name, ok, *said):
        print("ok " if ok else "BAD", name, *([] if ok else said))
        if not ok:
            bad.append(name)

    first = {n: (r.get("results") or [{}])[0] for n, r in q.items()}
    want = expected(market)
    for name in ("table", "live", "called", "loose", "levels"):
        r = first[name]
        check(name, r.get("how") == "checked" and r.get("symbol") == "NAS100" and "late" not in r and same(r, want), q[name])
    r = first["orders"]
    check("orders", r.get("how") == "named" and same(r, want), q["orders"])
    r = first["walk"]                                       # its first trade begins a bar later: the walk starts at row 5
    check("walk", r.get("how") == "listed" and same({"trade_list": r["trade_list"][1:]}, want[1:]), q["walk"])
    r = first["late"]
    check("late", r.get("how") == "checked" and (r.get("late") == 1 and same(r, expected(market)) or r["net"] <= 0), q["late"])
    r = first["weeks"]
    check("weeks", r.get("how") == "checked" and same(r, expected_weeks(market), 10), q["weeks"], expected_weeks(market))
    r = first["ahead"]
    check("ahead", r.get("status") == "refused" and q["ahead"]["status"] == "refused" and "trade_list" not in r, q["ahead"])
    r = first["day"]
    gap = np.r_[False, market["o"][1:] > market["c"][:-1]]
    side = np.where(gap, -1, 1)
    net = (10000 / market["o"] * side * (market["c"] - market["o"])).sum()
    check("day", r.get("how") == "checked day" and r["trades"] >= 418 and abs(r["net"] - net) < 60, r.get("trades"), r.get("net"), net, q["day"].get("found"))
    check("live ends", q["live"]["main_error"]["type"] == "Endless", q["live"])
    check("called by the runner", q["called"]["driven"] == {"strategy": "called"}, q["called"])
    print("all good" if not bad else f"{len(bad)} BAD: {bad}")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
