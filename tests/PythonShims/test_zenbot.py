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
"""run_zenbot.py and js/zenbot.js on a market made here: the library's averages and oscillators against a reckoning in numpy, the
trades of a strategy against those the same rule gives in pandas, options, period_length, warm-up, a repository's own library, promises,
the walls. Needs Node.js; without it the test says so and passes."""
import hashlib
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


def check(name, ok, more=""):
    print(("ok   " if ok else "FAIL ") + name, more if not ok else "")
    if not ok:
        FAILS.append(name)


def market(n=40 * 1440, seed=5):
    r = np.random.default_rng(seed)
    c = np.round(300 * np.exp(np.cumsum(r.normal(0, 0.0008, n))), 4)
    o = np.concatenate([[300.0], c[:-1]])
    return pd.DataFrame({"date": pd.date_range("2025-03-01", periods=n, freq="min", tz="UTC"), "open": o, "high": np.maximum(o, c) + 0.05, "low": np.minimum(o, c) - 0.05, "close": c, "volume": r.integers(1, 90, n).astype(float)})


def wider(m, rule):
    return m.set_index("date").resample(rule).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).reset_index()


def lay(folder, m):
    folder.mkdir(parents=True)
    for tf, f in (("1h", wider(m, "1h")), ("4h", wider(m, "4h")), ("1m", m)):
        np.savez(folder / f"TEST_{tf}.npz", time=f["date"].dt.tz_localize(None).astype("datetime64[s]").astype("int64"), **{k[0]: f[k].to_numpy() for k in ("open", "high", "low", "close", "volume")})
        (folder / f"TEST_{tf}.csv.json").write_text(json.dumps({"symbol": "TEST"}))


def run(folder, name, text, files=None):
    sha = hashlib.sha256(name.encode()).hexdigest()
    file = folder / f"{sha}.js"
    file.write_text(text, encoding="utf-8")
    laid = {}
    for k, body in (files or {}).items():
        blob = hashlib.sha256((name + k).encode()).hexdigest()
        p = folder / "data" / "blobs" / blob[:2] / blob
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
        laid[k] = blob
    (folder / "data" / "bots").mkdir(parents=True, exist_ok=True)
    (folder / "data" / "bots" / f"{sha}.json").write_text(json.dumps({"path": f"extensions/strategies/{name}/strategy.js", "files": laid}))
    p = subprocess.run([sys.executable, "-B", str(ROOT / "quantrolean_shims" / "run_zenbot.py"), "--file", str(file), "--run-dir", str(folder / name), "--bars", str(folder / "bars"), "--data", str(folder / "data"), "--markets", "TEST", "--trades"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}


CROSS = """var ema = require('../../../lib/ema'), z = require('zero-fill'), n = require('numbro'), Phenotypes = require('../../../lib/phenotype')
module.exports = { name: 'cross', description: 'two averages',
  getOptions: function () { this.option('period', 'period length, same as --period_length', String, '30m'); this.option('period_length', 'period length, same as --period', String, '30m'); this.option('min_periods', 'min', Number, 60); this.option('fast', 'n', Number, 5); this.option('slow', 'n', Number, 20) },
  calculate: function (s) { ema(s, 'a', s.options.fast); ema(s, 'b', s.options.slow) },
  onPeriod: function (s, cb) {
    if (typeof s.period.b === 'number') { if (s.period.a > s.period.b) { if (s.trend !== 'up') s.acted_on_trend = false; s.trend = 'up'; s.signal = !s.acted_on_trend ? 'buy' : null } else { if (s.trend !== 'down') s.acted_on_trend = false; s.trend = 'down'; s.signal = !s.acted_on_trend ? 'sell' : null } }
    cb() },
  onReport: function (s) { return [z(8, n(s.period.a).format('0.0'), ' ').green] }, phenotypes: { a: Phenotypes.Range(1, 5) } }
"""
VALUES = """module.exports = function container (get, set, clear) { var i = 0; return { name: 'values', getOptions: function () { this.option('period', 'x', String, '1h') },
  calculate: function (s) { get('lib.rsi')(s, 'rsi', 14); get('lib.sma')(s, 'sma', 10); get('lib.stddev')(s, 'dev', 10, 'close'); get('lib.cci')(s, 'cci', 20); get('lib.bollinger')(s, 'bol', 20) },
  onPeriod: function (s, cb) { if (++i === 700) throw new Error(JSON.stringify([s.period.rsi, s.period.sma, s.period.dev, s.period.cci, s.period.bol.upper[0], s.lookback[0].close, s.period.close, s.lookback.length])); cb() } } }
"""
PROMISE = """const own = require('../../../lib/ta_x'); module.exports = { name: 'later', getOptions () { this.option('period_length', 'x', String, '1h') }, calculate () {},
  onPeriod (s, cb) { own(s, 10).then(v => { if (v !== undefined) s.signal = s.period.close > v ? 'buy' : 'sell'; cb() }).catch(cb) } }
"""
NET = """const convnetjs = require('convnetjs'), cluster = require('cluster'), cores = require('os').cpus().length; global.forks = 0
module.exports = { name: 'net', getOptions () { this.option('period_length', 'x', String, '4h') }, calculate () {},
  onPeriod (s, cb) {
    if (!s.net) { s.net = new convnetjs.Net(); s.net.makeLayers([{ type: 'input', out_sx: 1, out_sy: 1, out_depth: 2 }, { type: 'fc', num_neurons: 3, activation: 'tanh' }, { type: 'regression', num_neurons: 1 }]); s.trainer = new convnetjs.SGDTrainer(s.net, { learning_rate: 0.01, momentum: 0.5, batch_size: 1, l2_decay: 0.001 }) }
    if (cluster.isMaster) { cluster.fork(); cluster.on('exit', code => process.exit(code)) }
    if (cluster.isWorker && s.lookback.length > 3) {
      const c = [s.period, ...s.lookback.slice(0, 3)].map(p => p.close), r = i => 100 * (c[i] / c[i + 1] - 1)
      s.trainer.train(new convnetjs.Vol([r(1), r(2)]), [r(0)]); s.signal = s.net.forward(new convnetjs.Vol([r(0), r(1)])).w[0] > 0 ? 'buy' : 'sell'
    }
    cb() } }
"""
TA_X = """const talib = require('talib'); module.exports = (s, n) => new Promise((resolve, reject) => { if (s.lookback.length < n) return resolve(); const c = [s.period.close]; s.lookback.slice(0, 30).forEach(p => c.unshift(p.close));
  talib.execute({ name: 'SMA', startIdx: 0, endIdx: c.length - 1, inReal: c, optInTimePeriod: n }, (e, r) => e ? reject(e) : resolve(r.result.outReal[r.nbElement - 1])) })
"""


def rule(up, valid, close, date, step, first):
    """trades [(entry, exit, gain of one unit)] of a rule that is long while `up`, decided at the end of each candle"""
    held, out = None, []
    for i in range(first, len(close)):
        if not valid[i]:
            continue
        if up[i] and held is None:
            held = i
        elif not up[i] and held is not None:
            out.append((str(date[held] + step)[:19], str(date[i] + step)[:19], close[i] - close[held]))
            held = None
    return out


def same(got, want, units):
    return len(got) == len(want) > 3 and all(a[0] == b[0] and a[1] == b[1] and abs(a[5] - units * b[2]) < 1e-4 for a, b in zip(got, want))


PART = """var bands = require('bollinger-bands')
module.exports = { name: 'part', getOptions: function () {}, calculate: function (s) {
  var n = s.part_options.length
  if (s.lookback.length < n - 1) return
  var x = [s.period].concat(s.lookback.slice(0, n - 1)).reverse().map(function (p) { return p.close }), b = bands(x, n, 1)
  s.period.upper = b.upper[b.upper.length - 1]
} }
"""
OTHERS = """var part = require('../part/strategy')
module.exports = { name: 'others', getOptions: function () { this.option('length', 'candles', Number, 10) }, calculate: function (s) {},
  onPeriod: function (s, cb) { part.calculate(s); if (s.period.upper) s.signal = s.period.close > s.period.upper ? 'buy' : 'sell'; cb() } }
"""


def main():
    if shutil.which("node") is None:
        print("Node.js is not installed: nothing tested")
        return
    m = market()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        lay(folder / "bars", m)
        jobs = {"cross": (CROSS, None), "values": (VALUES, None), "later": (PROMISE, {"lib/ta_x.js": TA_X}), "process": ("module.exports = { name: 'p', onPeriod: function (s, cb) { process.binding('fs') } }", None),
                "constructor": ("module.exports = { name: 'c', onPeriod: function (s, cb) { s.lookback.constructor.constructor('return process')().exit(0) } }", None), "nothing": ("module.exports = { a: 1 }", None),
                "net": (NET, None), "net_again": (NET, None),
                "others": (OTHERS, {"extensions/strategies/part/strategy.js": PART})}
        with ThreadPoolExecutor(4) as ex:
            R = dict(zip(jobs, ex.map(lambda k: run(folder, k, *jobs[k]), jobs)))
    r = R["cross"]
    seen = {(q["timeframe"], q["mode"]): q for q in r.get("results", []) if q.get("status") == "ok"}
    check("one run for every period", set(seen) == {(t, k) for t in ("30m", "1h", "4h") for k in ("spot", "both sides")}, f"{list(seen)} {str(r)[:300]}")
    if ("30m", "spot") in seen:
        f = wider(m, "30min")
        c = f["close"].to_numpy()

        def ema(n):      # begins with the mean of the n closes before the candle
            v = np.full(len(c), np.nan)
            for i in range(n, len(c)):
                before = v[i - 1] if i > n else c[:n].mean()
                v[i] = (c[i] - before) * 2 / (n + 1) + before
            return v
        a, b = ema(5), ema(20)
        want = rule(a > b, ~np.isnan(b), c, f["date"], pd.Timedelta(minutes=30), 60)
        check("trades of two averages", same(seen["30m", "spot"]["trade_list"], want, 10000 / c[0]), f"{seen['30m', 'spot']['trade_list'][:2]} {len(seen['30m', 'spot']['trade_list'])} not {want[:2]} {len(want)}")
        check("sales on the other side", any(t[7] == "short" for t in seen["30m", "both sides"]["trade_list"]))
    r = R["values"]
    e = next((q["error"] for q in r.get("results", []) if q.get("timeframe") == "1h"), {})
    try:
        got = json.loads(e.get("msg", ""))
    except ValueError:
        got = None
    f = wider(m, "1h").iloc[:700]
    c, h, low = (f[k].to_numpy() for k in ("close", "high", "low"))
    if got:
        want = [talib.RSI(c, 14)[-1], c[-10:].mean(), c[-10:].std(), talib.CCI(h, low, c, 20)[-1], c[-20:].mean() + 2 * c[-20:].std(), c[-2], c[-1], 699]
        off = [abs(x - y) for x, y in zip(got, want)]
        check("indicators", off[0] < 0.02 and max(off[1:]) < 1e-6, f"{got} not {want}")
    else:
        check("indicators", False, str(r)[:400])
    q = next((q for q in R["later"].get("results", []) if q["timeframe"] == "1h" and q["mode"] == "spot"), {}) if R["later"]["status"] == "ok" else {}
    f = wider(m, "1h")
    c = f["close"].to_numpy()
    s = pd.Series(c).rolling(10).mean().to_numpy()
    want = rule(c > s, np.arange(len(c)) >= 10, c, f["date"], pd.Timedelta(hours=1), 0)
    check("a repository's own library, by promise", same(q.get("trade_list", []), want, 10000 / c[0]), f"{str(R['later'])[:300]} {want[:2]}")
    for name in ("process", "constructor"):
        check(f"wall {name}", R[name]["status"] == "error", str(R[name])[:300])
    check("no strategy", R["nothing"]["status"] == "no_strategy", str(R["nothing"])[:300])
    q = next((q for q in R["others"].get("results", []) if q["timeframe"] == "1h" and q["mode"] == "spot"), {})
    u = (s + 1.0 * pd.Series(c).rolling(10).std(ddof=0)).to_numpy()
    want = rule(c > u, np.arange(len(c)) >= 10, c, f["date"], pd.Timedelta(hours=1), 0)
    check("a strategy made of others", same(q.get("trade_list", []), want, 10000 / c[0]), f"{str(R['others'])[:300]} {want[:2]}")
    net = [[t[:2] for q in R[k].get("results", []) for t in q["trade_list"]] for k in ("net", "net_again")]
    check("a net trades, the same way every time", R["net"]["status"] == "ok" and len(net[0]) > 5 and net[0] == net[1], str(R["net"])[:300])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
