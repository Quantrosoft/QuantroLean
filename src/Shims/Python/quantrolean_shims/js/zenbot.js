// MIT License
//
// Copyright (c) 2026 Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.
'use strict';
// What a Zenbot strategy finds, after Zenbot's public documentation: this.option(), the state `s` with s.period (the candle under
// way), s.lookback (finished candles, the newest first), s.options, s.signal, and the library functions that write an indicator
// into s.period. calculate(s) and onPeriod(s, cb) are called once at the end of every candle.
//
// [SIGNALS] s.signal 'buy' buys, 'sell' sells what is held; the same signal again changes nothing. Signals of the warm-up
// (min_periods candles, a quarter of the run at most) are not carried out.
// [OWN-LIBRARY] '../../../lib/ema' and get('lib.ema') are the repository's own files where the job has them, else the ones here.
// [PROMISES] a library function may answer by a promise; in the strategy's context a promise is kept at once, not later.

const TA = require('./ta.js');
const used = require('./used.js');
const nets = require('./nets.js');

const mean = x => x.reduce((a, b) => a + b, 0) / x.length;
const spread = x => { const m = mean(x); return Math.sqrt(mean(x.map(v => (v - m) ** 2))); };
const ago = (s, n, key) => [s.period, ...s.lookback.slice(0, n - 1)].map(p => p[key]);

const library = {
  sma(s, key, n, source = 'close') { if (s.lookback.length >= n - 1) s.period[key] = mean(ago(s, n, source)); },
  ema(s, key, n, source = 'close') {
    if (s.lookback.length < n) return;
    let before = s.lookback[0][key];
    if (before === undefined || Number.isNaN(before)) before = mean(s.lookback.slice(0, n).map(p => p[source]));
    s.period[key] = (s.period[source] - before) * 2 / (n + 1) + before;
    s.period[key + '_slope'] = (s.period[key] - before) / before * 100;
  },
  rsi(s, key, n) {
    if (s.lookback.length < n) return;
    let up = s.lookback[0][key + '_avg_gain'], down = s.lookback[0][key + '_avg_loss'];
    if (up === undefined) {
      const c = s.lookback.slice(0, n + 1).map(p => p.close), d = c.slice(1).map((v, i) => c[i] - v);
      up = mean(d.map(v => Math.max(v, 0)).concat(0).slice(0, n)); down = mean(d.map(v => Math.max(-v, 0)).concat(0).slice(0, n));
    }
    const d = s.period.close - s.lookback[0].close;
    s.period[key + '_avg_gain'] = (up * (n - 1) + Math.max(d, 0)) / n; s.period[key + '_avg_loss'] = (down * (n - 1) + Math.max(-d, 0)) / n;
    const l = s.period[key + '_avg_loss'];
    s.period[key] = l === 0 ? 100 : Math.round((100 - 100 / (1 + s.period[key + '_avg_gain'] / l)) * 100) / 100;
  },
  srsi(s, key, n, k, d) {
    library.rsi(s, key + '_rsi', n);
    const r = ago(s, n, key + '_rsi').filter(v => v !== undefined);
    if (r.length < n) return;
    const lo = Math.min(...r), hi = Math.max(...r);
    s.period[key + '_s'] = hi === lo ? 0 : (s.period[key + '_rsi'] - lo) / (hi - lo) * 100;
    const a = ago(s, k, key + '_s').filter(v => v !== undefined); if (a.length === k) s.period[key + '_K'] = mean(a);
    const b = ago(s, d, key + '_K').filter(v => v !== undefined); if (b.length === d) s.period[key + '_D'] = mean(b);
  },
  stddev(s, key, n, source = 'close') { const x = ago(s, n, source).filter(v => v !== undefined); if (x.length > 1) s.period[key] = spread(x); },
  cci(s, key, n, constant = 0.015) {
    const t = [s.period, ...s.lookback.slice(0, n - 1)].map(p => (p.high + p.low + p.close) / 3);
    if (t.length < n) return;
    const m = mean(t), d = mean(t.map(v => Math.abs(v - m)));
    s.period[key] = d === 0 ? 0 : (t[0] - m) / (constant * d);
  },
  bollinger(s, key, n) {
    if (s.lookback.length <= n) return;
    const c = ago(s, n, 'close'), k = s.options.bollinger_time || 2, m = mean(c), w = spread(c) * k;
    s.period[key] = { upper: [m + w], mid: [m], lower: [m - w] };
  },
  highest(s, key, n, source = 'high') { if (s.lookback.length >= n) s.period[key] = Math.max(...s.lookback.slice(0, n).map(p => p[source])); },
  lowest(s, key, n, source = 'low') { if (s.lookback.length >= n) s.period[key] = Math.min(...s.lookback.slice(0, n).map(p => p[source])); },
  vwap(s, key) { const x = [s.period, ...s.lookback], v = x.reduce((a, p) => a + p.volume, 0); s.period[key] = v ? x.reduce((a, p) => a + p.volume * p.close, 0) / v : s.period.close; },
  notify: () => ({ pushMessage() {} }),
};

// -- the packages around a strategy
const text = x => new String(String(x));
const numbro = x => ({ format: () => String(x), value: () => Number(x), multiply(k) { return numbro(x * k); }, divide(k) { return numbro(x / k); }, add(k) { return numbro(x + k); }, subtract(k) { return numbro(x - k); } });
const stats = { numbers: x => x.filter(v => typeof v === 'number'), sum: x => x.reduce((a, b) => a + b, 0), mean, stdev: spread, variance: x => spread(x) ** 2, sampleStdev: x => spread(x) * Math.sqrt(x.length / (x.length - 1)), median: x => { const y = [...x].sort((a, b) => a - b), k = y.length >> 1; return y.length % 2 ? y[k] : (y[k - 1] + y[k]) / 2; }, percentile: (x, p) => { const y = [...x].sort((a, b) => a - b); return y[Math.min(y.length - 1, Math.max(0, Math.ceil(y.length * p) - 1))]; } };
function trend(chart, o = {}) {      // the last points against the average of the points before them
  const c = o.reversed ? [...chart].reverse() : [...chart], last = o.lastPoints || 1, n = o.avgPoints || 10;
  if (c.length < (o.avgMinimum || last)) return null;
  const a = mean(c.slice(-last)), b = mean(c.slice(-last - n, -last));
  return b ? a / b : 0;
}
const MS = { ms: 1, s: 1000, m: 60000, h: 3600000, d: 86400000, w: 604800000 };
const lasting = t => { const m = /^(\d+)(ms|s|m|h|d|w)$/.exec(String(t)); return m ? m[1] * MS[m[2]] : NaN; };
const timebucket = (...a) => { const size = a.length > 1 ? a[1] : a[0], at = a.length > 1 ? a[0] : timebucket.now(), n = lasting(size); return { resize: q => timebucket(at, q), toMilliseconds: () => Math.floor(at / n) * n, toString: () => size + Math.floor(at / n), subtract: k => timebucket(at - k * n, size), add: k => timebucket(at + k * n, size), value: Math.floor(at / n) }; };
const talibOf = () => ({ functions: [], execute(p, cb) {
  const pick = k => p[k] ? Float64Array.from(p[k]) : undefined, close = pick('close') || pick('inReal') || pick('inReal0');
  const r = TA.named('talib', p.name, { open: pick('open') || close, high: pick('high') || close, low: pick('low') || close, close, volume: pick('volume') || close }, p);
  if (!r) { if (cb) cb(new Error(`talib.${p.name} is not known`)); return { error: 'unknown' }; }
  const first = Math.max(...Object.values(r).map(v => { const i = Array.from(v).findIndex(q => !Number.isNaN(q)); return i < 0 ? v.length : i; })), out = { begIndex: first, nbElement: close.length - first, result: {} };
  for (const k of Object.keys(r)) out.result[k] = Array.from(r[k]).slice(first);
  if (cb) cb(null, out);
  return out;
} });
const tulindOf = () => ({ indicators: new Proxy({}, { get: (o, name) => typeof name !== 'string' ? undefined : { indicator(inputs, options, cb) {
  const c = Float64Array.from(inputs[inputs.length - 1]), h = inputs.length > 1 ? Float64Array.from(inputs[0]) : c, l = inputs.length > 2 ? Float64Array.from(inputs[1]) : inputs.length > 1 ? c : c;
  const r = TA.named('tulip', name, { open: c, high: h, low: l, close: c, volume: c }, options);
  if (!r) return cb(new Error(`tulind ${name} is not known`));
  cb(null, Object.values(r).map(v => Array.from(v).filter(q => !Number.isNaN(q))));
} } }) });

const bands = (x, n = 20, k = 2) => {      // the last n values at every place: mean and k standard deviations
  const o = { upper: [], mid: [], lower: [] };
  for (let i = n; i <= x.length; i++) { const w = x.slice(i - n, i), m = mean(w), d = k * spread(w); o.upper.push(m + d); o.mid.push(m); o.lower.push(m - d); }
  return o;
};
const channel = (x, n = 20, k = 2) => {      // the average close and k average ranges
  const o = { upper: [], mid: [], lower: [] }, r = x.map((b, i) => i ? Math.max(b.high, x[i - 1].close) - Math.min(b.low, x[i - 1].close) : b.high - b.low), q = 2 / (n + 1);
  let m, a;
  x.forEach((b, i) => { m = i ? m + q * (b.close - m) : b.close; a = i ? a + q * (r[i] - a) : r[i]; if (i >= n - 1) { o.upper.push(m + k * a); o.mid.push(m); o.lower.push(m - k * a); } });
  return o;
};
const packages = { 'bollinger-bands': bands, keltnerchannel: { kc: channel }, 'zero-fill': (n, x, fill = '0') => x === undefined ? y => packages['zero-fill'](n, y, fill) : text(String(x).padStart(n, fill)), numbro, numeral: numbro, 'stats-lite': stats, trend, timebucket, talib: null, tulind: null, 'number-abbreviate': Object.assign(function () { return { abbreviate: x => String(x) }; }, {}), 'run-series': (l, cb) => { l.forEach(f => f(() => {})); if (cb) cb(); } };
packages.talib = talibOf(); packages.tulind = tulindOf();
const phenotype = () => new Proxy({}, { get: (o, k) => k === 'then' ? undefined : () => ({}) });

function module_(host, plain, last) {
  if (last === 'phenotype') return phenotype();
  if (/^(convnetjs|synaptic|neataptic)$/.test(plain)) return nets.of(host)[plain];
  if (plain === 'os') return { EOL: String.fromCharCode(10), cpus: () => [{}], platform: () => 'linux', hostname: () => 'bot' };
  if (plain === 'cluster') return { isMaster: false, isPrimary: false, isWorker: true, fork() {}, on() {} };      // the net learns in the worker, and here is only one
  if (/(^|\/)lib\//.test(plain) && library[last]) return library[last];
  return packages[plain];
}

const CONTEXT = `for (const k of ['green', 'red', 'grey', 'gray', 'cyan', 'yellow', 'white', 'magenta', 'blue', 'bold', 'inverse', 'underline', 'dim', 'black']) Object.defineProperty(String.prototype, k, { get() { return this.valueOf(); }, configurable: true });
Promise = class { constructor(f) { this.s = 0; this.w = []; const go = s => v => { if (this.s) return; if (s === 1 && v && typeof v.then === 'function') return v.then(go(1), go(2)); this.s = s; this.v = v; this.w.splice(0).forEach(w => w()); }; try { f(go(1), go(2)); } catch (e) { go(2)(e); } }
  then(a, b) { return new Promise((y, n) => { const w = () => { const f = this.s === 1 ? a : b; if (typeof f !== 'function') return this.s === 1 ? y(this.v) : n(this.v); let r; try { r = f(this.v); } catch (e) { return n(e); } y(r); }; if (this.s) w(); else this.w.push(w); }); }
  catch(f) { return this.then(undefined, f); } finally(f) { return this.then(v => { f(); return v; }, e => { f(); throw e; }); }
  static resolve(v) { return new Promise(y => y(v)); } static reject(e) { return new Promise((y, n) => n(e)); } static all(l) { return new Promise((y, n) => { const o = []; let k = l.length; if (!k) y(o); l.forEach((p, i) => Promise.resolve(p).then(v => { o[i] = v; if (!--k) y(o); }, n)); }); } };`;

function context(host) { require('vm').runInContext(CONTEXT, host.context); timebucket.now = () => host.now; }

function run(host, chart, deadline) {
  const get = what => {
    const k = String(what).replace(/^(lib|conf|exchanges|strategies)[.:]/, (q, a) => a + '/'), last = k.split('/').pop();
    if (/^lib\//.test(k)) { const f = host.file(k) || host.file(k + '/index'); return f ? called(host.run(host.job.modules[f], f)) : library[last] || (() => { throw new Error(`${what} is not available`); }); }
    return what === 'conf' ? {} : { list: [] };
  };
  const called = f => typeof f === 'function' && /^function\s*(container)?\s*\(\s*get\b|^\(?\s*get\b/.test(String(f)) ? f(get, () => {}, () => {}) : f;
  const made = called(host.load());
  if (!made || typeof made.onPeriod !== 'function') return null;
  const s = { options: { min_periods: 0, buy_pct: 99, sell_pct: 99, markdown_buy_pct: 0, markup_sell_pct: 0, order_type: 'maker', currency_capital: 1000, asset_capital: 0, mode: 'sim', strategy: made.name, selector: 'gdax.BTC-USD', rsi_periods: 14, poll_trades: 30000, max_slippage_pct: 5, currency_increment: null, avg_slippage_pct: 0.045, stats: false, verbose: false, debug: false },
    lookback: [], trades: [], my_trades: [], my_prev_trades: [], balance: { asset: 0, currency: 1000, deposit: 1000 }, start_capital: 1000, start_price: chart.open[0], product_id: 'BTC-USD', asset: 'BTC', currency: 'USD', selector: { normalized: 'gdax.BTC-USD', exchange_id: 'gdax', product_id: 'BTC-USD' }, exchange: { name: 'gdax', makerFee: 0, takerFee: 0 }, product: { min_size: 0.001, increment: 0.01 }, quote: {}, in_preroll: true, strategy: made, vol_since_last_blink: 0, day_count: 1 };
  s.ctx = { options: s.options, option: (n, about, type, preset) => { if (preset === undefined && (typeof type !== 'function')) preset = type; if (preset !== undefined || !(n in s.options)) s.options[n] = preset; } };
  s.ctx.option = s.ctx.option.bind(s.ctx);
  // some forks keep each strategy's options apart, and a strategy made of others hands them its own
  for (const f of [host.job.file, ...Object.values(host.job.modules)]) for (const m of require('fs').readFileSync(f, 'utf8').matchAll(/\bs\.(\w+_options)\b/g)) s[m[1]] = s.options;
  if (made.getOptions) made.getOptions.call(s.ctx, s);
  s.options.period = s.options.period_length = s.options.periodLength = `${chart.step / 60000}m`;
  const numbers = Object.values(s.options).filter(v => typeof v === 'number' && Number.isFinite(v)), keep = Math.min(Math.max(1500, 3 * Math.max(...numbers, 0)), 20000);
  const warm = Math.min(Math.max(...['min_periods'].map(k => Number(s.options[k]) || 0), 0), Math.floor(chart.close.length / 4));
  const out = { fills: [], ways: [], advices: 0, candles: 0, name: made.name || undefined };
  let units = 0;
  const act = (t, price) => {
    const what = s.signal;
    s.signal = null;
    if (s.in_preroll || what !== 'buy' && what !== 'sell') return;
    out.advices++; s.last_signal = what; s.acted_on_trend = true;
    out.ways.push([t, what === 'buy' ? 1 : -1, price]);
    const side = what === 'buy' ? 1 : 0;
    if (side === units) return;
    units = side; out.fills.push([t, side, price]);
    const worth = s.balance.currency + s.balance.asset * price;
    s.balance = side ? { asset: worth / price, currency: 0, deposit: 1000 } : { asset: 0, currency: worth, deposit: 1000 };
    s.my_trades.push({ time: t, type: what, price, size: worth / price, fee: 0, slippage: 0, execution_time: 0, order_type: 'maker', cancel_after: 'day' });
    if (side) s.last_buy_price = price; else s.last_sell_price = price;
    if (typeof made.orderExecuted === 'function') made.orderExecuted.call(s.ctx, s, what, () => {});
  };
  const n = chart.close.length;
  for (let i = 0; i < n; i++) {
    if ((i & 63) === 0 && used() > deadline) { out.limit = chart.time[i]; break; }
    const t = chart.time[i], end = t + chart.step, close = chart.close[i];
    host.now = end;
    s.in_preroll = i < warm;
    s.period = { period_id: s.options.period + Math.floor(t / chart.step), size: s.options.period, time: t, open: chart.open[i], high: chart.high[i], low: chart.low[i], close, volume: chart.volume[i], close_time: end - 1, latest_trade_time: end - 1 };
    s.trades = [{ time: end - 1, price: close, size: chart.volume[i], side: close >= chart.open[i] ? 'buy' : 'sell', trade_id: i }];
    s.quote = { bid: close, ask: close };
    s.asset_capital = s.balance.asset * close;
    if (typeof made.calculate === 'function') { made.calculate.call(s.ctx, s); act(end, close); }
    made.onPeriod.call(s.ctx, s, () => {});
    act(end, close);
    s.lookback.unshift(s.period);
    if (s.lookback.length > keep) s.lookback.length = keep;
    s.action = null;
    out.candles++;
  }
  return out;
}

module.exports = { run, context, module: module_ };
