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
"""The JavaScript side of the shims: the indicators of js/ta.js against the TA-Lib shim, the small packages, and Gekko methods
whose trades can be told beforehand, and the neural networks of js/nets.js. Needs Node.js; without it the test says so and passes."""
import json
import math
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

JS = ROOT / "quantrolean_shims" / "js"
FAILS = []


def check(name, ok, more=""):
    print(("ok   " if ok else "FAIL ") + name, more if not ok else "")
    if not ok:
        FAILS.append(name)


def node(script, folder):
    f = Path(folder) / "probe.js"
    f.write_text(script, encoding="utf-8")
    p = subprocess.run([shutil.which("node"), str(f)], capture_output=True, text=True, encoding="utf-8", check=False)
    if p.returncode:
        raise SystemExit(p.stderr[-1500:])
    return json.loads(p.stdout)


def market(n=900, seed=7):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, 0.004, n)))
    o = np.concatenate([[100.0], c[:-1]])
    h, low = np.maximum(o, c) * (1 + r.uniform(0, 0.003, n)), np.minimum(o, c) * (1 - r.uniform(0, 0.003, n))
    return pd.DataFrame({"date": pd.date_range("2025-01-01", periods=n, freq="h", tz="UTC"), "open": o, "high": h, "low": low, "close": c, "volume": r.integers(10, 900, n).astype(float)})


def indicators(folder):
    m = market()
    o, h, low, c, v = (m[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
    macd, signal, hist = talib.MACD(c, 12, 26, 9)
    up, mid, down = talib.BBANDS(c, 20, 2, 2)
    k, d = talib.STOCH(h, low, c, 5, 3, 0, 3, 0)
    dn, au = talib.AROON(h, low, 14)
    want = {
        "sma/outReal": talib.SMA(c, 20), "ema/outReal": talib.EMA(c, 20), "wma/outReal": talib.WMA(c, 20), "dema/outReal": talib.DEMA(c, 20), "tema/outReal": talib.TEMA(c, 20), "rsi/outReal": talib.RSI(c, 20),
        "cci/outReal": talib.CCI(h, low, c, 20), "mfi/outReal": talib.MFI(h, low, c, v, 20), "adx/outReal": talib.ADX(h, low, c, 20), "plus_di/outReal": talib.PLUS_DI(h, low, c, 20), "minus_di/outReal": talib.MINUS_DI(h, low, c, 20),
        "atr/outReal": talib.ATR(h, low, c, 20), "willr/outReal": talib.WILLR(h, low, c, 20), "mom/outReal": talib.MOM(c, 20), "roc/outReal": talib.ROC(c, 20), "stddev/outReal": talib.STDDEV(c, 20), "linearreg/outReal": talib.LINEARREG(c, 20),
        "linearreg_slope/outReal": talib.LINEARREG_SLOPE(c, 20), "obv/outReal": talib.OBV(c, v), "sar/outReal": talib.SAR(h, low), "kama/outReal": talib.KAMA(c, 20), "cmo/outReal": talib.CMO(c, 20), "trima/outReal": talib.TRIMA(c, 20),
        "macd/outMACD": macd, "macd/outMACDSignal": signal, "macd/outMACDHist": hist, "bbands/outRealUpperBand": up, "bbands/outRealMiddleBand": mid, "bbands/outRealLowerBand": down,
        "aroon/outAroonDown": talib.AROON(h, low, 20)[0], "aroon/outAroonUp": talib.AROON(h, low, 20)[1], "stoch/outSlowK": k, "stoch/outSlowD": d}
    del dn, au
    text = "const T = require(%s), b = %s; for (const k in b) b[k] = Float64Array.from(b[k]);" % (json.dumps(str(JS / "ta.js")), json.dumps({"open": list(o), "high": list(h), "low": list(low), "close": list(c), "volume": list(v)}))
    text += "const out = {}; for (const q of %s) { const [n, r] = q.split('/'); const o = n === 'macd' ? { optInFastPeriod: 12, optInSlowPeriod: 26, optInSignalPeriod: 9 } : n === 'stoch' || n === 'sar' ? {} : { optInTimePeriod: 20 };" % json.dumps(list(want))
    text += "out[q] = Array.from(T.named('talib', n, b, o)[r], x => Number.isNaN(x) ? null : x); } console.log(JSON.stringify(out));"
    for name, got in node(text, folder).items():
        a, b = np.array([math.nan if x is None else x for x in got], float), np.asarray(want[name], float)
        both = ~np.isnan(a) & ~np.isnan(b)
        off = float(np.max(np.abs(a - b)[both] / np.maximum(np.abs(b[both]), 1e-6))) if both.any() else math.inf
        check(f"talib {name}", off < 1e-7 and abs(int(np.isnan(a).sum()) - int(np.isnan(b).sum())) == 0, f"off {off:.2e}, empty {np.isnan(a).sum()} / {np.isnan(b).sum()}")


def packages(folder):
    out = node("const { lodash: _, moment, util } = require(%s);" % json.dumps(str(JS / "small.js")) + """
const m = moment.utc('2025-03-31T22:15:07Z');
console.log(JSON.stringify([_.map([1, 2, 3], x => x * 2), _.sum([1, 2, 3.5]), _.max([]) === undefined, _.last([4, 5]), _.sortBy([{ a: 3 }, { a: 1 }], 'a')[0].a, _.merge({ a: { b: 1, c: 2 } }, { a: { b: 5 } }), _([1, 2, 3, 4]).filter(x => x % 2).map(x => x + 1).value(),
  _.uniq([1, 1, 2]), _.isEqual({ a: [1, 2] }, { a: [1, 2] }), _.size({ a: 1, b: 2 }), _.get({ a: [{ b: 7 }] }, 'a[0].b'), _.chunk([1, 2, 3], 2), _.cloneDeep({ a: [1] }).a[0], _.defaults({ a: 1 }, { a: 2, b: 3 }), _.minBy([{ v: 4 }, { v: 2 }], 'v').v,
  m.format('YYYY-MM-DD HH:mm:ss'), m.unix(), m.clone().add(1, 'month').format('MM-DD'), m.clone().subtract(3, 'hours').hour(), m.diff(moment.utc('2025-03-30T22:15:07Z'), 'hours'), m.clone().startOf('day').toISOString(), m.isoWeekday(), m.isAfter('2025-01-01'), util.format('%s of %d', 'a', 3)]));""", folder)
    want = [[2, 4, 6], 6.5, True, 5, 1, {"a": {"b": 5, "c": 2}}, [2, 4], [1, 2], True, 2, 7, [[1, 2], [3]], 1, {"a": 1, "b": 3}, 2, "2025-03-31 22:15:07", 1743459307, "04-30", 19, 24, "2025-03-31T00:00:00.000Z", 1, True, "a of 3"]
    for i, (a, b) in enumerate(zip(out, want)):
        check(f"packages {i}", a == b, f"{a} not {b}")


METHOD = """
var log = require('../core/log'); var _ = require('lodash');
var strat = {};
strat.init = function () { this.name = 'cross'; this.requiredHistory = 20; this.addIndicator('fast', 'SMA', this.settings.fast); this.addTulipIndicator('slow', 'sma', { optInTimePeriod: this.settings.slow }); this.addIndicator('mine', 'TWICE', 3); };
strat.update = function (candle) { this.up = this.indicators.fast.result > this.tulipIndicators.slow.result.result; };
strat.log = function () { log.debug(this.indicators.fast.result.toFixed(2)); };
strat.check = function (candle) { if (this.indicators.mine.result !== 2 * candle.close) throw new Error('own indicator'); if (Math.abs(+candle.start - Date.now()) !== 3600000) throw new Error('time'); %s };
module.exports = strat;
"""

SECTION = "var config = require('../core/util.js').getConfig(); var settings = config.UO; module.exports = { init() { this.requiredHistory = config.tradingAdvisor.historySize; this.addIndicator('uo', 'UO', settings); }, check() { var v = this.indicators.uo.uo; if (v > settings.thresholds.high) this.advice('short'); else if (v < settings.thresholds.low) this.advice('long'); } };"


def run(folder, name, text, files=None, *args):
    folder = Path(folder) / name
    data, bars = folder / "data", folder / "bars"
    for d in (data / "bots", data / "blobs" / "ab", bars):
        d.mkdir(parents=True, exist_ok=True)
    m = market()
    fine = pd.DataFrame({"date": pd.date_range("2025-01-01", periods=len(m) * 60, freq="min", tz="UTC")})
    path = np.interp(np.arange(len(fine)), np.arange(len(m) + 1) * 60 - 1, np.concatenate([[100.0], m["close"]]))
    fine["close"] = path
    fine["open"] = np.concatenate([[100.0], path[:-1]])
    fine["high"], fine["low"], fine["volume"] = fine[["open", "close"]].max(axis=1), fine[["open", "close"]].min(axis=1), 1.0
    for tf, f in (("1h", m), ("1m", fine)):
        np.savez(bars / f"TEST_{tf}.npz", time=f["date"].dt.tz_localize(None).astype("datetime64[s]").astype("int64"), **{k[0]: f[k].to_numpy() for k in ("open", "high", "low", "close", "volume")})
        (bars / f"TEST_{tf}.csv.json").write_text(json.dumps({"symbol": "TEST"}))
    file = folder / f"{name}.js"
    file.write_text(text, encoding="utf-8")
    laid = {}
    for i, (k, body) in enumerate((files or {}).items()):
        (data / "blobs" / "ab" / f"ab{i}").write_text(body, encoding="utf-8")
        laid[k] = f"ab{i}"
    (data / "bots" / f"{name}.json").write_text(json.dumps({"path": f"strategies/{name}.js", "files": laid}))
    p = subprocess.run([sys.executable, "-B", str(ROOT / "quantrolean_shims" / "run_gekko.py"), "--file", str(file), "--run-dir", str(folder / "run"), "--bars", str(bars), "--data", str(data), "--markets", "TEST", "--timeframes", "1h", "--trades", "--equity", *args],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / "run" / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-800:]}, m


def methods(folder):
    own = {"strategies/indicators/TWICE.js": "var Indicator = function (n) { this.input = 'candle'; this.result = 0; }; Indicator.prototype.update = function (c) { this.result = 2 * c.close; }; module.exports = Indicator;",
           "config/strategies/cross.toml": "fast = 5\nslow = 20\n"}
    r, m = run(folder, "cross", METHOD % "this.advice(this.up ? 'long' : 'short');", own)
    c = m["close"]
    up = (c.rolling(5).mean() > c.rolling(20).mean()).to_numpy()
    side, want, held = 0, [], None
    for i in range(19, len(c)):
        if up[i] and not side:
            side, held = 1, i
        elif not up[i] and side:
            side = 0
            want.append((held, i, (c[i] - c[held]) * 10000 / c[0]))
    q = r.get("results", [{}])[0]
    got = q.get("trade_list", [])
    check("cross runs", r["status"] == "ok" and r.get("toml") == "config/strategies/cross.toml", str(r.get("error") or r["status"]))
    check("cross trades", len(got) == len(want) and all(abs(a[5] - b[2]) < 1e-6 for a, b in zip(got, want)), f"{len(got)} not {len(want)}")
    check("cross stamps", bool(got) and got[0][0] == str(m["date"][want[0][0]] + pd.Timedelta(hours=1))[:19])
    both = r.get("results", [{}, {}])[1]
    check("both sides", both.get("mode") == "both sides" and any(t[7] == "short" for t in both["trade_list"]))
    if got:
        s = [(want[0][0], 1)]
        eq, best, worst = 0.0, 0.0, 0.0
        k = 10000 / c[0]
        done, j, cur = 0.0, 0, None
        steps = {a: ("in", a) for a, b, g in want} | {b: ("out", b) for a, b, g in want}
        if q["open_at_end"]:
            last = next(i for i in range(want[-1][1] + 1, len(c)) if up[i])
            steps[last] = ("in", last)
        for i in range(len(c)):
            if cur is not None:
                eq = done + (c[i] - c[cur]) * k
            if i in steps:
                if steps[i][0] == "in":
                    cur = i
                else:
                    done, cur = eq, None
            best = max(best, eq)
            worst = max(worst, best - eq)
        del s, j
        check("equity drawdown", abs(worst - q["equity_dd"]) < 1e-3, f"{worst} not {q['equity_dd']}")
    # the trailing stop: 2 % below the highest close of the minutes since the purchase
    r, m = run(folder, "trail", "module.exports = { init() { this.requiredHistory = 1; this.n = 0; }, update() {}, log() {}, check(c) { if (++this.n === 50) this.advice({ direction: 'long', trigger: { type: 'trailingStop', trailPercentage: 2 } }); }, onTrade(e) { this.last = e; } };")
    q = r.get("results", [{}])[0]
    c = m["close"].to_numpy()
    path = np.interp(np.arange(len(c) * 60), np.arange(len(c) + 1) * 60 - 1, np.concatenate([[100.0], c]))
    gap, best, out = 0.02 * c[49], c[49], None
    for i in range(50 * 60, len(path)):
        if path[i] > best:
            best = path[i]
        elif path[i] <= best - gap:
            out = i
            break
    t = (q.get("trade_list") or [[None] * 10])[0]
    check("trailing stop", r["status"] == "ok" and out is not None and len(q["trade_list"]) == 1 and abs(t[4] - path[out]) < 1e-9 and t[1] == str(pd.Timestamp("2025-01-01") + pd.Timedelta(minutes=out + 1))[:19], str(r.get("error") or t))
    check("a trail has no other side", len(r.get("results", [])) == 1)
    # walls: no process, no disk, no network, no module that is not there
    for name, line in (("process", "process.binding('fs')"), ("module", "require('child_process')"), ("network", "require('https').get('https://example.com')"), ("constructor", "this.constructor.constructor('return process')().mainModule.require('fs').readdirSync('/')")):
        r, m = run(folder, f"wall_{name}", "module.exports = { init() { %s; }, check() { this.advice('long'); } };" % line)
        check(f"wall {name}", r["status"] == "error", str(r)[:300])
    r, m = run(folder, "absent", "var helper = require('../helper.js'); module.exports = { init() { this.requiredHistory = 5; }, check(c) { this.advice(c.close > c.open ? 'long' : 'short'); } };")
    check("a missing file nobody uses", r["status"] == "ok" and r["results"][0]["trades"] > 0, str(r)[:300])
    r, m = run(folder, "bare", "var helper = require('../lib/turn'); module.exports = { init() { this.requiredHistory = 5; }, check(c) { this.advice(helper(c) ? 'long' : 'short'); } };", {"lib/turn": "module.exports = c => c.close > c.open;"})
    check("a module named without extension", r["status"] == "ok" and r["results"][0]["trades"] > 0, str(r)[:300])
    r, m = run(folder, "absent2", "var helper = require('../helper.js'); module.exports = { init() { helper.start(); }, check() { this.advice('long'); } };")
    check("a missing file in use", r["status"] == "error" and r["error"]["type"] == "MissingModule", str(r)[:300])
    # [OLD-NAMES], [PLATFORM-INDICATORS]: the method expects rsi.rsi; the CCI beside it wants its period in an object and gives nothing for a number
    rsi = "module.exports = { init() { this.requiredHistory = 20; this.addIndicator('rsi', 'RSI', this.settings); }, check() { var v = this.indicators.rsi.rsi; if (v > 60) this.advice('short'); else if (v < 40) this.advice('long'); } };"
    r, m = run(folder, "rsi", rsi, {"strategies/indicators/RSI.js": "var I = function (s) { this.input = 'price'; this.n = s.interval; this.x = []; this.result = 0; }; I.prototype.update = function (p) { this.x.push(p); this.result = 50 + 40 * Math.sin(this.x.length / 5); }; module.exports = I;"})
    check("a value under its old name", r["status"] == "ok" and r["results"][0]["trades"] > 0 and "indicators" not in r, str(r)[:300])
    cci = "module.exports = { init() { this.requiredHistory = 20; this.addIndicator('cci', 'CCI', 20); }, check() { var v = this.indicators.cci.result; if (v > 100) this.advice('long'); else if (v < -100) this.advice('short'); } };"
    r, m = run(folder, "cci", cci, {"strategies/indicators/CCI.js": "var I = function (s) { this.input = 'candle'; this.n = s.period; this.result = false; }; I.prototype.update = function (c) { this.result = NaN * this.n; }; module.exports = I;"})
    check("the platform's indicators", r["status"] == "ok" and r["results"][0]["trades"] > 0 and r.get("indicators") == "platform", str(r)[:300])
    r, m = run(folder, "sections", SECTION)
    check("a section by its name", r["status"] == "ok" and r["settingsFrom"] == "sample uo" and r["results"][0]["trades"] > 0, str(r)[:300])


NETS = r"""
const random = s => () => (s = (s * 48271) % 2147483647) / 2147483647, K = (seed, mended) => make(random(seed), mended), out = {};
const net = (c, ...layers) => { const n = new c.Net(); n.makeLayers([{ type: 'input', out_sx: 1, out_sy: 1, out_depth: layers.shift() }, ...layers]); return n; };
const fc = (n, activation) => ({ type: 'fc', num_neurons: n, activation }), end = n => ({ type: 'regression', num_neurons: n });
const off = (w, d, loss) => { let worst = 0; for (let i = 0; i < w.length; i++) { const old = w[i], h = 1e-5; w[i] = old + h; const a = loss(); w[i] = old - h; const b = loss(); w[i] = old; worst = Math.max(worst, Math.abs(d[i] - (a - b) / (2 * h))); } return worst; };
// slopes against difference quotients
out.slopes = [];
for (const act of ['tanh', 'sigmoid', 'relu', undefined]) for (const soft of [false, true]) {
  const { convnetjs: c } = K(5), n = net(c, 3, fc(5, act), fc(4, act), soft ? { type: 'softmax', num_classes: 3 } : end(2)), x = new c.Vol([0.3, -0.7, 1.1]), y = soft ? 2 : [0.4, -0.2];
  n.forward(x); n.backward(y);
  const d = n.layers.map(l => [l.dw.slice(), l.db.slice()]), loss = () => { const p = n.forward(x).w; return soft ? -Math.log(p[2]) : ((p[0] - 0.4) ** 2 + (p[1] + 0.2) ** 2) / 2; };
  n.layers.forEach((l, i) => out.slopes.push(off(l.w, d[i][0], loss), off(l.b, d[i][1], loss)));
}
{ const n = new (K(5).synaptic.Architect.LSTM)(2, 3, 1), loss = () => { n.clear(); let y; for (const x of [[0.2, -0.4], [0.9, 0.1], [-0.6, 0.5], [0.3, 0.3]]) y = n.activate(x); return (y[0] - 0.8) ** 2 / 2; };
  loss(); n.layers[0].backward(n.layers[1].backward([n.y[0] - 0.8])); const d = n.layers.map(l => l.dw.slice());
  n.layers.forEach((l, i) => out.slopes.push(off(l.w, d[i], loss))); }
// tasks: exclusive or with every method, three classes, a number two steps ago
const XOR = [[0, 0, 0], [0, 1, 1], [1, 0, 1], [1, 1, 0]];
out.xor = [['sgd', 0.05], ['adagrad', 0.1], ['windowgrad', 0.01], ['adadelta', 1]].map(([method, learning_rate]) => { const { convnetjs: c } = K(5), n = net(c, 2, fc(8, 'tanh'), end(1)), t = new c.SGDTrainer(n, { method, learning_rate, momentum: 0.5 });
  for (let k = 0; k < 2500; k++) for (const [a, b, y] of XOR) t.train(new c.Vol([a, b]), [y]); return Math.max(...XOR.map(([a, b, y]) => Math.abs(n.forward(new c.Vol([a, b])).w[0] - y))); });
out.classes = [5, 6, 7].map(seed => { const { convnetjs: c } = K(seed), n = net(c, 2, fc(6, 'relu'), { type: 'softmax', num_classes: 3 }), t = new c.Trainer(n, { learning_rate: 0.01, momentum: 0.9, batch_size: 10 }), r = random(9), kind = (a, b) => a + b > 1.2 ? 2 : a > b ? 1 : 0;
  for (let k = 0; k < 40000; k++) { const a = r(), b = r(); t.train(new c.Vol([a, b]), kind(a, b)); } let hit = 0; for (let k = 0; k < 2000; k++) { const a = r(), b = r(); n.forward(new c.Vol([a, b])); hit += n.getPrediction() === kind(a, b); } return hit / 2000; });
{ const n = new (K(5).neataptic.architect.LSTM)(1, 6, 1), r = random(3); let a = 0, b = 0, miss = 0; for (let k = 0; k < 40000; k++) { const x = r() < 0.5 ? 0 : 1, y = n.activate([x]); if (k > 39000) miss += Math.abs(y[0] - a); n.propagate(0.1, [a]); a = b; b = x; } out.before = miss / 1000; }
{ const { synaptic: s } = K(5), t = new s.Trainer(new s.Architect.Perceptron(2, 6, 1)).train(XOR.map(([a, b, y]) => ({ input: [a, b], output: [y] })), { rate: 0.5, iterations: 20000, error: 0.005 }); out.perceptron = t.error; }
// what is not there: a target for one of five outputs, inputs for one of three; a layer of no neurons forecasts the mean of the targets
out.absent = [false, true].map(mended => { const { convnetjs: c } = K(5, mended), n = net(c, 3, fc(4, 'sigmoid'), end(5)), t = new c.SGDTrainer(n, { batch_size: 1 }), before = n.forward(new c.Vol([1, 1, 1])).w[0]; t.train(new c.Vol([1, 1, 1]), [7]); const after = n.forward(new c.Vol([1, 1, 1])).w[0], few = K(5, mended).convnetjs, m = net(few, 3, end(1));
  return [before, after, m.forward(new few.Vol([1])).w[0]].map(Number.isFinite); });
{ const { convnetjs: c } = K(5), n = net(c, 1, fc(0, 'tanh'), end(1)), t = new c.SGDTrainer(n, { learning_rate: 0.01, momentum: 0.1 }); for (let k = 0; k < 4000; k++) t.train(new c.Vol([k]), [7]); out.none = n.forward(new c.Vol([5])).w[0]; }
// stored and read back
{ const k = K(5), n = net(k.convnetjs, 2, fc(3, 'relu'), end(1)), m = new k.convnetjs.Net(), x = new k.convnetjs.Vol([0.2, 0.9]); m.fromJSON(JSON.parse(JSON.stringify(n))); const l = new k.neataptic.architect.LSTM(2, 3, 2); l.nodes[l.nodes.length - 1].squash = k.neataptic.methods.activation.IDENTITY;
  const q = k.neataptic.Network.fromJSON(JSON.parse(JSON.stringify(l))); out.stored = [m.forward(x).w[0] === n.forward(x).w[0], String(q.activate([0.1, 0.4])) === String(l.activate([0.1, 0.4])), l.layers[1].kinds]; }
{ const { gauss: g } = K(5), v = new g.Collection(); for (const x of [5, 1, 4, 2, 3, 6, 10, 9, 8, 7]) v.push(x); v.push(0); v.shift(); out.gauss = [v.length, v.toVector().variance(), Array.from(v.toVector().density(50))]; }
console.log(JSON.stringify(out));
"""

LEARNER = """
var convnetjs = require('convnetjs'), z = require('zero-fill'), cores = require('os').cpus().length, fs = require('fs');
var s = {};
s.init = function () { this.name = 'net'; this.requiredHistory = 10; this.x = []; this.addIndicator('stoploss', 'StopLoss', { threshold: 5 }); this.net = new convnetjs.Net(); this.net.makeLayers([{ type: 'input', out_sx: 1, out_sy: 1, out_depth: 2 }, { type: 'fc', num_neurons: 4, activation: 'tanh' }, { type: 'regression', num_neurons: %d }]);
  this.trainer = new convnetjs.SGDTrainer(this.net, { learning_rate: this.settings.learning_rate / 100, momentum: this.settings.momentum, l2_decay: this.settings.decay }); };
s.update = function (c) { this.x.push(c.close / 100 - 1); var n = this.x.length; if (n > 3) this.trainer.train(new convnetjs.Vol([this.x[n - 3], this.x[n - 2]]), [(this.x[n - 1] - this.x[n - 2]) * 100]); };
s.onTrade = function (e) { if (e.action === 'buy') this.indicators.stoploss.long(e.price); };
s.check = function () { if (this.x.length < this.settings.price_buffer_len) return; var n = this.x.length, w = this.net.forward(new convnetjs.Vol([this.x[n - 2], this.x[n - 1]])).w[0]; if (w > 0) this.advice('long'); else if (w < 0) this.advice('short'); };
module.exports = s;
"""

STORED = """
var N = require('neataptic'), fs = require('fs'), s = {};
s.init = function () { this.requiredHistory = 5; this.net = new N.architect.LSTM(1, 2, 1); };
s.check = function (c) { this.net = N.Network.fromJSON(JSON.parse(fs.readFileSync('./OUT/net.json'))); var y = this.net.activate([c.close / 200]); if (!(y[0] > 0 && y[0] < 1)) throw new Error('no forecast'); this.net.train([{ input: [c.close / 200], output: [0.5] }], { iterations: 3, error: 0.0001, rate: 0.1, clear: true });
  this.advice(c.close > c.open ? 'long' : 'short'); fs.writeFileSync('./OUT/net.json', JSON.stringify(this.net.toJSON())); };
module.exports = s;
"""


def nets(folder):
    got = node("const make = require(%s);" % json.dumps(str(JS / "nets.js")) + NETS, folder)
    check("net slopes", len(got["slopes"]) == 50 and max(got["slopes"]) < 1e-7, str(max(got["slopes"])))
    check("net exclusive or", max(got["xor"]) < 0.1, str(got["xor"]))
    check("net three classes", min(got["classes"]) > 0.95, str(got["classes"]))
    check("net memory", got["before"] < 0.1, str(got["before"]))
    check("net perceptron", got["perceptron"] <= 0.005, str(got["perceptron"]))
    check("net absent numbers", got["absent"] == [[True, False, False], [True, True, True]], str(got["absent"]))
    check("net without neurons", abs(got["none"] - 7) < 1e-6, str(got["none"]))
    check("net stored", got["stored"] == [True, True, ["sigmoid", "none"]], str(got["stored"]))
    check("gauss", got["gauss"][0] == 10 and abs(got["gauss"][1] - 11) < 1e-9 and got["gauss"][2] == [2, 3, 4, 6, 7, 8], str(got["gauss"]))
    trades, kinds = {}, (("neuralnet", 1, ()), ("neuralnet_again", 1, ()), ("neuralnet_seed", 1, ("--seed", "1")), ("neuralnet_five", 5, ()), ("neuralnet_mended", 5, ("--nets", "mended")))
    with ThreadPoolExecutor(len(kinds)) as pool:
        ran = list(pool.map(lambda k: run(folder, k[0], LEARNER % k[1], None, *k[2])[0], kinds))
    for (name, _, _), r in zip(kinds, ran):
        trades[name] = [t[:2] for t in r["results"][0]["trade_list"]] if r["status"] == "ok" else str(r)[:300]
        check(f"{name} runs", r["status"] == "ok" and r["settingsFrom"] == "sample neuralnet" and r["settings"]["price_buffer_len"] == 100, str(r)[:300])
    check("a net trades, the same way every time", len(trades["neuralnet"]) > 5 and trades["neuralnet"] == trades["neuralnet_again"])
    check("another seed, other trades", trades["neuralnet"] != trades["neuralnet_seed"])
    state = {k[0]: r["results"][0].get("nets") for k, r in zip(kinds, ran) if r["status"] == "ok"}
    check("a net tells its state", state.get("neuralnet") == {"made": 1, "weights": 12, "lost": 0} and state.get("neuralnet_five") == {"made": 1, "weights": 28, "lost": 1} and state.get("neuralnet_mended", {}).get("lost") == 0, str(state))
    check("four targets not given: no forecast", trades["neuralnet_five"] == [] and len(trades["neuralnet_mended"]) > 5, str(trades["neuralnet_five"])[:200])
    r, m = run(folder, "stored", STORED)
    check("a stored net before the first", r["status"] == "ok" and r["results"][0]["trades"] > 0, str(r)[:300])
    r, m = run(folder, "hollow", "var z = require('zero-fill'); module.exports = { init() { z(3, 4); }, check() { this.advice('long'); } };")
    check("a hollow module in use", r["status"] == "error" and r["error"]["type"] == "MissingModule", str(r)[:300])


MODULES = """
var Joi = require('joi'), isMatch = require('lodash.ismatch'), request = require('request'), Promise = require('bluebird'), tulind = require('tulind'), fs = require('fs-extra');
var util = require('../core/util.js'), config = require('../config.js'), MACD = require('./indicators/MACD.js'), Batcher = require('../core/candleBatcher');
var Batch = function () { this.n = 0; };
util.makeEventEmitter(Batch);
Batch.prototype.write = function (c) { if (++this.n % 2 === 0) this.emit('candle', c); };
module.exports = {
  init() {
    const form = Joi.object().keys({ fast: Joi.number().min(1).default(14), deep: Joi.object().keys({ slow: Joi.number().default(30) }) });
    const made = Joi.validate({ fast: 9 }, form);
    if (made.error || made.value.fast !== 9 || made.value.deep.slow !== 30 || !isMatch({ a: 1, b: 2 }, { b: 2 }) || config.tradingAdvisor.candleSize !== this.tradingAdvisor.candleSize || util.getConfig().tradingAdvisor.candleSize !== CANDLE || !new MACD({ short: 5, long: 9, signal: 3 }).update) throw new Error('modules');
    const three = new Batcher(3), wide = [];
    three.on('candle', c => wide.push(three.calculatedCandles[0]));
    three.write([1, 2, 3, 4].map(k => ({ start: k, open: k, high: k + 2, low: k - 1, close: k + 1, vwp: k, volume: k, trades: 1 })));
    three.flush();
    if (JSON.stringify(wide) !== JSON.stringify([{ start: 1, open: 1, high: 5, low: 0, close: 4, vwp: 14 / 6, volume: 6, trades: 3 }])) throw new Error('batch ' + JSON.stringify(wide));
    fs.writeJsonSync('a.json', { b: 1 });
    if (fs.readJsonSync('a.json').b !== 1) throw new Error('disk');
    request.post('http://127.0.0.1/told', { json: made }, () => { throw new Error('answered'); });
    this.requiredHistory = 40; this.seen = []; this.age_ = 0; this.batch = new Batch(); this.batch.on('candle', this.see);
    this.addTulipIndicator('v', 'vhf', { optInTimePeriod: 10 });
  },
  see(c) { this.seen.push(c.close); },
  check(c) {
    this.batch.write(c); this.closes = (this.closes || []).concat(c.close || c).slice(-11);
    if (this.closes.length === 11) {
      const x = this.closes, way = x.slice(1).reduce((s, v, i) => s + Math.abs(v - x[i]), 0), last = x.slice(1), want = (Math.max(...last) - Math.min(...last)) / way;
      if (Math.abs(this.tulipIndicators.v.result.result - want) > 1e-9) throw new Error('vhf ' + this.tulipIndicators.v.result.result + ' ' + want);
    }
    this.advice(this.seen.length % 20 < 10 ? 'long' : 'short');
  }
};
"""
NO_INDICATOR = "var method = {}; method.init = function () {}; method.check = function () {}; module.exports = method;"


def modules(folder):
    r, _ = run(folder, "modules", MODULES.replace("CANDLE", "60"), {"strategies/indicators/MACD.js": NO_INDICATOR, "sample-config.js": "module.exports = { tradingAdvisor: { candleSize: 5 } };"})
    check("small modules", r["status"] == "ok" and r["results"][0]["trades"] > 10, str(r)[:400])


def main():
    if shutil.which("node") is None:
        print("Node.js is not installed: nothing tested")
        return
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor() as pool:
        parts = []
        for part in (indicators, packages, methods, nets, modules):
            own = Path(folder) / part.__name__
            own.mkdir()
            parts.append(pool.submit(part, own))
        for p in parts:
            p.result()
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
