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
whose trades can be told beforehand. Needs Node.js; without it the test says so and passes."""
import json
import math
import shutil
import subprocess
import sys
import tempfile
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


def main():
    if shutil.which("node") is None:
        print("Node.js is not installed: nothing tested")
        return
    with tempfile.TemporaryDirectory() as folder:
        indicators(folder)
        packages(folder)
        methods(folder)
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
