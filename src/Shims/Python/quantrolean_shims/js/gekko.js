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
// The trading method interface of Gekko, after its public documentation (Creating a strategy): init, update, log, check, end;
// addIndicator, addTalibIndicator, addTulipIndicator; advice('long' | 'short' | {direction, trigger}). A method sees one candle
// after the other, each complete. The advice trades at that candle's close, as Gekko's paper trader does in a backtest.
//
// [ADVICE] 'long' buys, 'short' sells what is held: a spot account is flat after it. The first 'short' of a method that holds
// nothing trades nothing. An advice equal to the last one is not sent again.
// [TRAILING] the trigger of a long advice, {type: 'trailingStop', trailPercentage | trailValue}, follows the closes of the
// minute bars and sells at the first close at or below the line.
// [NETS] convnetjs, synaptic, neataptic and gauss are those of nets.js, made anew for every chart from the host's repeating numbers;
// job.seed starts further on in them, job.nets = 'mended' takes an absent input as zero and an absent target as no error.
// [FIRST-NET] a method that reads its stored net before it ever wrote one gets the net it has just made: the file its author had
// from an earlier run lies in no repository, and without one no candle would pass.
// [HOLLOW] modules that many methods name and none of them uses are there and fail with their first use.
// [TELLS] a module that writes to somebody outside (request, twilio) takes the message and never answers.
// [A-METHOD] a file indicators/MACD.js that holds a trading method is not the indicator of that name: Gekko's own is.

const TA = require('./ta.js');
const used = require('./used.js');
const { lodash: _ } = require('./small.js');
const nets = require('./nets.js');

const val = (p, names, other) => { if (typeof p === 'number') return p; for (const n of names) if (p && p[n] !== undefined) return Number(p[n]); return other; };

class EMA { constructor(p) { this.input = 'price'; this.weight = val(p, ['weight', 'interval', 'period', 'windowLength'], 10); this.result = false; this.age = 0; } update(x) { this.result = this.result === false ? x : x * 2 / (this.weight + 1) + this.result * (1 - 2 / (this.weight + 1)); this.age++; return this.result; } }
class SMA { constructor(p) { this.input = 'price'; this.windowLength = this.weight = val(p, ['windowLength', 'weight', 'interval', 'period'], 10); this.prices = []; this.result = 0; this.age = 0; this.sum = 0; } update(x) { const old = this.prices[this.age] || 0; this.prices[this.age] = x; this.sum += x - old; this.result = this.sum / this.windowLength; this.age = (this.age + 1) % this.windowLength; return this.result; } }
class SMMA { constructor(p) { this.input = 'price'; this.weight = val(p, ['weight', 'interval', 'period'], 10); this.sma = new SMA(this.weight); this.prices = []; this.result = 0; this.age = 0; } update(x) { this.prices[this.age++] = x; if (this.prices.length <= this.weight) { this.sma.update(x); this.result = this.sma.result; } else this.result = (this.result * (this.weight - 1) + x) / this.weight; return this.result; } }
class WMA { constructor(p) { this.input = 'price'; this.n = val(p, ['windowLength', 'weight', 'interval', 'period'], 10); this.prices = []; this.result = 0; } update(x) { this.prices.push(x); if (this.prices.length > this.n) this.prices.shift(); let s = 0, w = 0; this.prices.forEach((y, i) => { s += y * (i + 1); w += i + 1; }); return this.result = s / w; } }
class RSI {
  constructor(p) { this.input = 'candle'; this.weight = this.interval = val(p, ['interval', 'weight', 'period'], 14); this.lastClose = null; this.avgU = new SMMA(this.weight); this.avgD = new SMMA(this.weight); this.u = this.d = this.rs = this.result = this.age = 0; }
  update(c) { const x = typeof c === 'number' ? c : c.close; if (this.lastClose === null) { this.lastClose = x; this.age++; return; } this.u = Math.max(x - this.lastClose, 0); this.d = Math.max(this.lastClose - x, 0); this.avgU.update(this.u); this.avgD.update(this.d); this.rs = this.avgU.result / this.avgD.result; this.rsi = this.result = this.avgD.result === 0 ? (this.avgU.result === 0 ? 0 : 100) : 100 - 100 / (1 + this.rs); this.lastClose = x; this.age++; return this.result; }
}
class MACD { constructor(p) { this.input = 'price'; this.diff = false; this.short = new EMA(val(p, ['short'], 10)); this.long = new EMA(val(p, ['long'], 21)); this.signal = new EMA(val(p, ['signal'], 9)); this.result = 0; } update(x) { this.short.update(x); this.long.update(x); this.diff = this.short.result - this.long.result; this.signal.update(this.diff); return this.result = this.diff - this.signal.result; } }
class PPO {
  constructor(p) { this.input = 'price'; this.short = new EMA(val(p, ['short'], 12)); this.long = new EMA(val(p, ['long'], 26)); this.MACDsignal = new EMA(val(p, ['signal'], 9)); this.PPOsignal = new EMA(val(p, ['signal'], 9)); this.result = {}; this.macd = this.ppo = 0; }
  update(x) { const s = this.short.update(x), l = this.long.update(x); this.macd = s - l; this.ppo = 100 * this.macd / l; this.MACDsignal.update(this.macd); this.PPOsignal.update(this.ppo); return this.result = { shortEMA: s, longEMA: l, macd: this.macd, ppo: this.ppo, MACDsignal: this.MACDsignal.result, MACDhist: this.macd - this.MACDsignal.result, PPOsignal: this.PPOsignal.result, PPOhist: this.ppo - this.PPOsignal.result }; }
}
class DEMA {      // two versions: {short, long} the distance of two averages in percent, {weight} the double exponential average
  constructor(p) { this.input = 'price'; this.two = p && p.short !== undefined && p.weight === undefined; if (this.two) { this.short = new EMA(Number(p.short)); this.long = new EMA(Number(p.long)); } else { this.inner = new EMA(val(p, ['weight', 'interval', 'period'], 21)); this.outer = new EMA(this.inner.weight); } this.result = 0; }
  update(x) { if (this.two) { const s = this.short.update(x), l = this.long.update(x); return this.result = 100 * (s - l) / ((s + l) / 2); } this.inner.update(x); this.outer.update(this.inner.result); return this.result = 2 * this.inner.result - this.outer.result; }
}
class TEMA { constructor(p) { this.input = 'price'; const n = val(p, ['weight', 'interval', 'period'], 21); this.e = [new EMA(n), new EMA(n), new EMA(n)]; this.result = 0; } update(x) { const a = this.e[0].update(x), b = this.e[1].update(a), c = this.e[2].update(b); return this.result = 3 * a - 3 * b + c; } }
class TSI { constructor(p) { this.input = 'candle'; this.lastClose = null; const s = val(p, ['short'], 13), l = val(p, ['long'], 25); this.inner = new EMA(l); this.outer = new EMA(s); this.absoluteInner = new EMA(l); this.absoluteOuter = new EMA(s); this.result = this.tsi = 0; } update(c) { const x = typeof c === 'number' ? c : c.close; if (this.lastClose === null) { this.lastClose = x; return; } const m = x - this.lastClose; this.outer.update(this.inner.update(m)); this.absoluteOuter.update(this.absoluteInner.update(Math.abs(m))); this.lastClose = x; return this.tsi = this.result = this.absoluteOuter.result === 0 ? 0 : 100 * this.outer.result / this.absoluteOuter.result; } }
class UO {
  constructor(p) { this.input = 'candle'; const q = (k, w, n) => (p && p[k]) || { weight: w, period: n }; this.parts = [q('first', 4, 7), q('second', 2, 14), q('third', 1, 28)].map(z => [Number(z.weight), new SMA(Number(z.period)), new SMA(Number(z.period))]); this.lastClose = 0; this.uo = this.result = 0; }
  update(c) { const low = Math.min(c.low, this.lastClose), bp = c.close - low, tr = Math.max(c.high, this.lastClose) - low; let s = 0, w = 0; for (const [k, a, b] of this.parts) { a.update(bp); b.update(tr); s += k * a.sum / b.sum; w += k; } this.lastClose = c.close; return this.uo = this.result = 100 * s / w; }
}
class CCI {
  constructor(p) { this.input = 'candle'; this.constant = val(isNaN(p) ? p : {}, ['constant'], 0.015); this.maxSize = this.history = val(p, ['history', 'interval', 'period'], 90); this.hist = []; this.tp = this.avgtp = this.mean = this.size = 0; this.result = false; }
  update(c) { this.tp = (c.high + c.low + c.close) / 3; this.hist.push(this.tp); if (this.hist.length > this.maxSize) this.hist.shift(); this.size = this.hist.length; this.avgtp = this.hist.reduce((a, b) => a + b, 0) / this.size; if (this.size < this.maxSize) return; this.mean = this.hist.reduce((a, b) => a + Math.abs(b - this.avgtp), 0) / this.size; return this.result = this.mean === 0 ? 0 : (this.tp - this.avgtp) / (this.constant * this.mean); }
}
class LRC { constructor(p) { this.input = 'price'; this.depth = val(p, ['depth', 'interval', 'period'], 14); this.hist = []; this.result = false; } update(x) { this.hist.push(x); if (this.hist.length > this.depth) this.hist.shift(); if (this.hist.length < this.depth) return; return this.result = TA.regression(Float64Array.from(this.hist), this.depth)[0][this.depth - 1]; } }
class ATR { constructor(p) { this.input = 'candle'; this.smma = new SMMA(val(p, ['weight', 'interval', 'period', 'optInTimePeriod'], 14)); this.result = 0; this.prevClose = null; } update(c) { const tr = this.prevClose === null ? c.high - c.low : Math.max(c.high, this.prevClose) - Math.min(c.low, this.prevClose); this.prevClose = c.close; this.smma.update(tr); return this.result = this.smma.result; } }
class DONCHIAN { constructor(p) { this.input = 'candle'; this.n = val(p, ['period', 'interval', 'weight'], 20); this.h = []; this.l = []; this.result = { min: 0, middle: 0, max: 0 }; } update(c) { this.h.push(c.high); this.l.push(c.low); if (this.h.length > this.n) { this.h.shift(); this.l.shift(); } const a = Math.min(...this.l), b = Math.max(...this.h); return this.result = { min: a, max: b, middle: (a + b) / 2 }; } }
class BB { constructor(p) { this.input = 'price'; this.n = val(p, ['TimePeriod', 'period', 'interval', 'weight'], 20); this.up = val(isNaN(p) ? p : {}, ['NbDevUp'], 2); this.dn = val(isNaN(p) ? p : {}, ['NbDevDn'], 2); this.x = []; this.age = 0; this.result = { upper: 0, middle: 0, lower: 0 }; this.upper = this.middle = this.lower = 0; } update(x) { this.x.push(x); if (this.x.length > this.n) this.x.shift(); this.age++; const m = _.mean(this.x), s = Math.sqrt(_.mean(this.x.map(y => (y - m) ** 2))); this.middle = m; this.upper = m + this.up * s; this.lower = m - this.dn * s; return this.result = { upper: this.upper, middle: m, lower: this.lower }; } }
class CMO { constructor(p) { this.input = 'price'; this.n = val(p, ['weight', 'interval', 'period'], 14); this.x = []; this.result = 0; } update(x) { this.x.push(x); if (this.x.length > this.n + 1) this.x.shift(); let u = 0, d = 0; for (let i = 1; i < this.x.length; i++) { const m = this.x[i] - this.x[i - 1]; if (m > 0) u += m; else d -= m; } return this.result = u + d === 0 ? 0 : 100 * (u - d) / (u + d); } }
class StopLoss {
  constructor(p) { this.input = 'candle'; this.threshold = val(p, ['threshold'], 5); this.result = this.price = 0; this.action = 'continue'; this.freefall = false; }
  update(c) { const x = c.close, line = this.price * (100 - this.threshold) / 100; if (x < line) { if (!this.freefall) this.freefall = true; this.action = 'stoploss'; } else { if (this.freefall) { this.freefall = false; this.updatePrice(c); } this.price = this.price < x ? x : this.price; this.action = 'continue'; } this.result = this.price; return this.action; }
  updatePrice(c) { this.price = c.close; } long(price) { this.price = price; this.action = 'continue'; this.freefall = false; } shouldSell() { return this.action === 'stoploss'; }
}
class PSAR { constructor() { this.input = 'candle'; this.c = []; this.result = 0; } update(c) { this.c.push(c); const s = this.s; if (this.c.length < 2) return; const [p, q] = this.c.slice(-2); if (!s) { const up = q.close >= p.close; this.s = { up, af: 0.02, ext: up ? Math.max(p.high, q.high) : Math.min(p.low, q.low), sar: up ? Math.min(p.low, q.low) : Math.max(p.high, q.high) }; return this.result = this.s.sar; } s.sar += s.af * (s.ext - s.sar); if (s.up) { s.sar = Math.min(s.sar, p.low); if (q.low < s.sar) { s.up = false; s.sar = s.ext; s.ext = q.low; s.af = 0.02; } else if (q.high > s.ext) { s.ext = q.high; s.af = Math.min(s.af + 0.02, 0.2); } } else { s.sar = Math.max(s.sar, p.high); if (q.high > s.sar) { s.up = true; s.sar = s.ext; s.ext = q.high; s.af = 0.02; } else if (q.low < s.ext) { s.ext = q.low; s.af = Math.min(s.af + 0.02, 0.2); } } this.c = this.c.slice(-2); return this.result = s.sar; } }
class MFI { constructor(p) { this.input = 'candle'; this.n = val(p, ['interval', 'weight', 'period'], 14); this.x = []; this.result = 0; } update(c) { const t = (c.high + c.low + c.close) / 3; this.x.push([t, t * c.volume]); if (this.x.length > this.n + 1) this.x.shift(); let u = 0, d = 0; for (let i = 1; i < this.x.length; i++) if (this.x[i][0] > this.x[i - 1][0]) u += this.x[i][1]; else if (this.x[i][0] < this.x[i - 1][0]) d += this.x[i][1]; return this.result = u + d === 0 ? 0 : 100 * u / (u + d); } }

const INDICATORS = { EMA, SMA, SMMA, WMA, RSI, MACD, PPO, DEMA, TEMA, TSI, UO, CCI, LRC, ATR, DONCHIAN, BB, BBANDS: BB, CMO, StopLoss, PSAR, MFI };
const builtin = name => INDICATORS[Object.keys(INDICATORS).find(k => k.toLowerCase() === String(name).toLowerCase())];

// the module's own functions on top of these; the module may be an object or a class
function base(host, chart) {
  const b = {
    age: 0, processedTickers: 0, setup: false, settings: host.settings, config: host.settings, tradingAdvisor: host.config.tradingAdvisor, priceValue: 'close', indicators: {}, talibIndicators: {}, tulipIndicators: {},
    asyncTick: false, completedWarmup: false, _currentDirection: undefined, _made: [], fills: [], held: 0,
    init() {}, update() {}, log() {}, check() {}, end() {}, onTrade() {}, notify() {}, emit() {}, on() {}, once() {},
    addIndicator(name, type, parameters) {
      const Own = host.indicator(type) || builtin(type);
      if (!Own) throw new Error(`I do not know the indicator ${type}`);
      if (this.setup) throw new Error('Can only add indicators in the init method!');
      const made = this.indicators[name] = new Own(parameters), old = String(type).toLowerCase();
      // [OLD-NAMES] indicators of the first versions kept their value under their own name (rsi.rsi), later ones as result
      if (old !== 'result' && !(old in made)) Object.defineProperty(made, old, { get() { return this.result; }, set(v) { Object.defineProperty(this, old, { value: v, writable: true }); }, configurable: true });
      return made;
    },
    addTalibIndicator(name, type, parameters) { this._column('talib', this.talibIndicators, name, type, parameters); },
    addTulipIndicator(name, type, parameters) { this._column('tulip', this.tulipIndicators, name, type, parameters); },
    _column(library, to, name, type, parameters) {
      if (this.setup) throw new Error('Can only add indicators in the init method!');
      const columns = TA.named(library, String(type), chart, parameters);
      if (!columns) throw new Error(`I do not know the ${library} indicator ${type}`);
      to[name] = { result: {}, run() {} };
      this._made.push([to[name], Object.entries(columns)]);
    },
    advice(what) {
      if (!what) return;
      let trigger;
      if (typeof what === 'object') {
        if (typeof what.direction !== 'string') return;
        if (what.direction === 'long' && what.trigger && typeof what.trigger === 'object') {
          trigger = Object.assign({}, what.trigger);
          if (trigger.trailPercentage && !trigger.trailValue) trigger.trailValue = trigger.trailPercentage / 100 * this.candle.close;
        }
        what = what.direction;
      }
      if (what === this._currentDirection || what !== 'long' && what !== 'short') return;
      this._currentDirection = what;
      this._send = [what, trigger];
    },
  };
  return b;
}

function run(host, chart, deadline) {
  host.config.tradingAdvisor.candleSize = chart.minutesPerCandle;      // whatever the author's own configuration traded
  const module = host.load(), me = Object.assign(base(host, chart), {});
  const own = typeof module === 'function' ? module.prototype && Object.getOwnPropertyNames(module.prototype).length > 1 ? new module() : module : module;
  if (!own || typeof own.check !== 'function' && typeof own.update !== 'function' && typeof own.init !== 'function') return null;
  const chain = [];
  for (let o = own; o && Object.getPrototypeOf(o) !== null; o = Object.getPrototypeOf(o)) chain.unshift(o);
  for (const o of chain) for (const k of Object.getOwnPropertyNames(o)) if (k !== 'constructor') me[k] = typeof own[k] === 'function' && !/^[A-Z]/.test(k) ? Object.assign(own[k].bind(me), own[k]) : own[k];      // given away as a callback it still knows its method
  const n = chart.close.length, out = { fills: [], advices: 0, candles: 0 };
  let units = 0, stop = null;
  const trade = (t, side, price) => {
    units = side; out.fills.push([t, side, price]);
    me.onTrade({ price, date: host.moment(t), action: side ? 'buy' : 'sell', portfolio: { asset: side, currency: side ? 0 : price }, balance: price });
  };
  host.now = chart.time[0];
  me.init();
  if (typeof me.requiredHistory !== 'number' || Number.isNaN(me.requiredHistory)) me.requiredHistory = Number(me.requiredHistory) || Number(host.config.tradingAdvisor.historySize) || 0;
  me.setup = true;
  const indicators = Object.values(me.indicators);
  for (let i = 0; i < n; i++) {
    if (((i & 127) === 0 || host.nets) && used() > deadline) { out.limit = chart.time[i]; break; }      // a net may learn for seconds at every candle
    const end = chart.time[i] + chart.step;
    if (stop) {      // [TRAILING] on the minutes of this candle
      const m = chart.minutes();
      let k = m.at(chart.time[i]);
      for (; k < m.time.length && m.time[k] < end; k++) {
        const c = m.close[k];
        if (c > stop.best) stop.best = c; else if (c <= stop.best - stop.gap) { trade(m.time[k] + 60000, 0, c); stop = null; break; }
      }
    }
    host.now = end;
    const candle = me.candle = { id: i, start: host.moment(chart.time[i]), open: chart.open[i], high: chart.high[i], low: chart.low[i], close: chart.close[i], vwp: (chart.high[i] + chart.low[i] + chart.close[i]) / 3, volume: chart.volume[i], trades: Math.max(Math.round(chart.volume[i]), 1) };
    me.age++; me.processedTickers++; me.price = me.lastPrice = candle.close; me.lastCandle = candle;
    for (const x of indicators) x.update(x.input === 'candle' ? candle : x.input === 'price' || x.input === undefined ? candle[me.priceValue] : candle);
    for (const [to, columns] of me._made) { const r = {}; for (const [k, c] of columns) r[k] = Number.isNaN(c[i]) ? undefined : c[i]; to.result = r; }
    me.update(candle);
    if (me.requiredHistory <= me.age) {
      if (!me.completedWarmup) me.completedWarmup = true;
      try { me.log(candle); } catch (e) { if (!out.log) out.log = String(e && e.message); }
      me.check(candle);
    }
    if (me._send) {
      const [what, trigger] = me._send;
      me._send = null; out.advices++;
      if (what === 'long' && !units) { trade(end, 1, candle.close); if (trigger && trigger.trailValue) stop = { gap: Number(trigger.trailValue), best: candle.close }; } else if (what === 'short' && units) { stop = null; trade(end, 0, candle.close); } else if (what === 'short') out.idle = (out.idle || 0) + 1;
      out.last = [end, what, candle.close];
      (out.ways ||= []).push([end, what === 'long' ? 1 : -1, candle.close]);
    }
    out.candles++;
  }
  try { me.end(); } catch (e) { out.log = out.log || String(e && e.message); }
  out.name = String(me.name || '');
  if (host.nets) out.nets = host.nets.state();
  return out;
}

// -- settings: the author's file, else Gekko's sample configuration, else what the source asks for
const thresholds = (low, high, persistence) => ({ low, high, persistence });
const NET = { threshold_buy: 1, threshold_sell: -1, learning_rate: 0.01, momentum: 0.1, decay: 0.01, stoploss_enabled: false, stoploss_threshold: 0.85, hodl_threshold: 1, hodle_threshold: 1, price_buffer_len: 100, min_predictions: 1000 };
const SAMPLE = {
  macd: { short: 10, long: 21, signal: 9, thresholds: { down: -0.025, up: 0.025, persistence: 1 } }, ppo: { short: 12, long: 26, signal: 9, thresholds: { down: -0.025, up: 0.025, persistence: 2 } },
  dema: { weight: 21, short: 10, long: 21, thresholds: { down: -0.025, up: 0.025 } }, rsi: { interval: 14, thresholds: thresholds(30, 70, 2) }, tsi: { short: 13, long: 25, thresholds: thresholds(-25, 25, 1) },
  uo: { first: { weight: 4, period: 7 }, second: { weight: 2, period: 14 }, third: { weight: 1, period: 28 }, thresholds: thresholds(30, 70, 1) }, cci: { constant: 0.015, history: 90, thresholds: { up: 100, down: -100, persistence: 0 } },
  stochrsi: { interval: 3, thresholds: thresholds(20, 80, 3) }, varppo: { momentum: 'TSI', short: 12, long: 26, signal: 9, thresholds: { weightLow: 120, weightHigh: -120, persistence: 0 } },
  'talib-macd': { parameters: { optInFastPeriod: 10, optInSlowPeriod: 21, optInSignalPeriod: 9 }, thresholds: { down: -0.025, up: 0.025 } }, 'tulip-macd': { optInFastPeriod: 10, optInSlowPeriod: 21, optInSignalPeriod: 9, thresholds: { down: -0.025, up: 0.025 } },
  'tulip-adx': { optInTimePeriod: 10, candleSize: 60, historySize: 10, thresholds: { up: 30, down: 20 } }, tma: { short: 7, medium: 25, long: 99 },
  neuralnet_v2: NET, zuki_nn: NET, neuralnet: Object.assign({}, NET, { method: 'adadelta', learning_rate: 1.2, momentum: 0.9, decay: 0.1 }),
};
const NODE = /^(thresholds?|parameters?|params|options|settings|first|second|third|macd|rsi|adx|cci|ema|sma|dema|bb|bbands|stoch|stochrsi|mfi|di|aroon|ppo|tsi|atr|smaLong|smaMiddle|smaShort)$/i;

// the sample values of a name; of the two DEMA indicators the one whose settings the source reads
function sample(key, text) {
  const s = JSON.parse(JSON.stringify(SAMPLE[key]));
  if (key === 'dema') for (const k of /\.weight\b/.test(text) ? ['short', 'long'] : ['weight']) delete s[k];
  return s;
}

function guess(path, text) {      // a number for a setting nobody gave, from its name and that of the indicator it belongs to
  const key = path[path.length - 1], node = path.slice(0, -1).map(x => x.toLowerCase()).reverse().find(x => SAMPLE[x]);
  if (node) {
    const s = SAMPLE[node], h = s.thresholds, v = { up: h.up === undefined ? h.high : h.up, high: h.high === undefined ? h.up : h.high, down: h.down === undefined ? h.low : h.down, low: h.low === undefined ? h.down : h.low }[key];
    if (typeof s[key] === 'number') return s[key];
    if (v !== undefined) return v;
  }
  const k = key.toLowerCase(), cci = /cci/i.test(text), adx = /adx/i.test(text), size = /weight|period|interval|length|size|window/.test(k);
  return /persist|hodle?_/.test(k) ? 1 : /constant/.test(k) ? 0.015 : /stop|loss|trail/.test(k) ? 5 : /profit|gain/.test(k) ? 5 : /\bfee\b|percent|pct/.test(k) ? 0.25 : /signal/.test(k) ? 9 : /short|fast/.test(k) ? 10 : /medium|middle/.test(k) ? 15 : /long|slow/.test(k) ? 21
    : /^(up|down)$/.test(k) ? (cci ? (k === 'up' ? 100 : -100) : adx ? (k === 'up' ? 30 : 20) : k === 'up' ? 0.025 : -0.025) : /low|oversold/.test(k) && !size ? 30 : /high|overbought/.test(k) && !size ? 70 : /history/.test(k) ? (cci ? 90 : 10) : /debug|enable|use/.test(k) ? 0 : 14;
}

// [SECTIONS] the sections of the configuration a source reads: config.<name>, config['<name>']; the older methods name their own
const COMMON = new Set(['tradingAdvisor', 'silent', 'debug', 'backtest', 'watch', 'paperTrader', 'trader', 'production', 'candleWriter', 'performanceAnalyzer', 'daterange', 'importer', 'adapter', 'sqlite', 'mongodb', 'postgresql', 'exchange', 'gekko', 'hasOwnProperty']);
const sections = text => [...new Set([...text.matchAll(/\bconfig(?:\.([A-Za-z_]\w*)|\[\s*['"]([^'"]+)['"]\s*\])/g)].map(m => m[1] || m[2]))].filter(k => !COMMON.has(k));

function askedSettings(text, name) {      // the tree of names the source reads below settings / config.<name>
  const tree = {}, names = [], word = name.replace(/[^\w]/g, '.');
  const re = new RegExp(`(?:\\b(?:settings|customSettings)|\\bconfig\\.${word}|\\bconfig\\[\\s*['"]${word}['"]\\s*\\])((?:\\.\\w+)+)`, 'g');
  for (const m of text.matchAll(re)) {
    const p = m[1].slice(1).split('.');
    let o = tree;
    for (let i = 0; i < p.length; i++) {
      const last = i === p.length - 1;
      if (/^(toFixed|toString|length|hasOwnProperty)$/.test(p[i])) break;
      if (!last && /^(toFixed|toString)$/.test(p[i + 1]) || last && !NODE.test(p[i])) { if (o[p[i]] === undefined) { o[p[i]] = guess(p.slice(0, i + 1), text); names.push(p.slice(0, i + 1).join('.')); } break; }
      if (typeof o[p[i]] !== 'object') o[p[i]] = {};
      o = o[p[i]];
    }
  }
  return [tree, names];
}

function section(host, name, text) {
  const own = x => x && Object.keys(x).find(k => k.toLowerCase() === name.toLowerCase());
  const [asked, names] = askedSettings(text, name);
  let found = null, from = 'asked';
  if (host.job.toml) { found = host.job.toml; from = 'toml'; } else if (host.author && own(host.author)) { found = host.author[own(host.author)]; from = 'config'; } else {
    const key = Object.keys(SAMPLE).find(k => k === name.toLowerCase()) || Object.keys(SAMPLE).find(k => name.toLowerCase().includes(k)) || (/settings\.price_buffer_len\b/.test(text) ? 'neuralnet' : undefined);
    if (key) { found = sample(key, text); from = 'sample ' + key; }
  }
  // [PASSED-WHOLE] addIndicator('x', 'PPO', this.settings): the indicator reads names the source does not show
  const whole = [...text.matchAll(/addIndicator\s*\(\s*[^,()]+,\s*['"](\w+)['"]\s*,\s*(?:this\.)?(?:settings|config\.\w+)\s*\)/g)].map(m => m[1].toLowerCase()).filter(k => SAMPLE[k] && !(found && 'thresholds' in found));
  for (const k of whole) found = _.merge(_.omit(sample(k, text), 'thresholds'), found || {});
  const known = JSON.stringify(found || {});
  return { settings: _.merge({}, asked, JSON.parse(known)), from, asked: names.filter((n, i) => names.indexOf(n) === i && _.get(JSON.parse(known), n) === undefined) };
}

function settings(host, name, text) {
  const all = {};
  for (const k of [name, ...sections(text)]) all[k] = section(host, k, text);
  const named = sections(text), main = named.length && !/\bthis\.settings\b(?!\s*=)/.test(text) ? named[0] : name;
  for (const k of Object.keys(all)) host.config[k] = all[k].settings;
  return Object.assign({ section: main }, all[main]);
}

const emits = C => {      // util.makeEventEmitter
  const p = C.prototype || C;
  p.on = p.once = p.addListener = function (name, f) { ((this._heard ||= {})[name] ||= []).push(f); return this; };
  p.emit = function (name, ...a) { const l = (this._heard || {})[name] || []; for (const f of l) f.apply(this, a); return l.length > 0; };
  p.removeListener = p.removeAllListeners = function () { return this; };
  return C;
};

class Batcher {      // core/candleBatcher: every `size` candles written make one, told as 'candle'
  constructor(size) { if (typeof size !== 'number') throw new Error('candleSize is not a number'); this.candleSize = size; this.smallCandles = []; this.calculatedCandles = []; }
  write(candles) {
    this.calculatedCandles = [];
    for (const c of candles) {
      if (this.smallCandles.push(c) < this.candleSize) continue;
      const all = this.smallCandles, sum = f => all.reduce((s, x) => s + (f(x) || 0), 0), volume = sum(x => x.volume);
      this.smallCandles = [];
      const made = { start: all[0].start, open: all[0].open, high: Math.max(...all.map(x => x.high)), low: Math.min(...all.map(x => x.low)), close: c.close,
        vwp: volume ? sum(x => (x.vwp || x.close) * x.volume) / volume : all[0].open, volume, trades: sum(x => x.trades) };
      this.calculatedCandles.push(made);
      this.emit('candle', made);
    }
  }
  flush() {}
}
emits(Batcher);

function method(host, name) {      // [A-METHOD]
  const f = builtin(name) && Object.keys(host.job.modules).find(k => new RegExp(`(^|/)indicators?/${name}(\\.js)?$`, 'i').test(k));
  return Boolean(f) && /\bmethod\.(init|check)\s*=/.test(require('fs').readFileSync(host.job.modules[f], 'utf8'));
}

function first(host, plain) {      // Gekko's own core, whatever a repository holds of it
  if (/^\.{1,2}\/(\S*\/)?\w+$/.test(plain) && method(host, plain.split('/').pop())) return builtin(plain.split('/').pop());
  if (host.job.standard && /(^|\/)indicators?\//i.test(plain) && builtin(plain.split('/').pop())) return builtin(plain.split('/').pop());
  if (/(^|\/)core\/candleBatcher$/i.test(plain)) return Batcher;
  if (/(^|\/)core\/log$|^\.?\/?log$/.test(plain)) return new Proxy({}, { get: () => () => {} });
  if (/(^|\/)core\/util$/.test(plain)) return { getConfig: () => host.config, setConfig() {}, die: m => { throw new Error('die: ' + m); }, dirs: () => new Proxy({}, { get: () => '/' }), gekkoMode: () => 'backtest', gekkoEnv: () => 'standalone', getVersion: () => '0.6.8', getPackage: () => ({}), logVersion() {}, inherit: (a, b) => { Object.setPrototypeOf(a.prototype, b.prototype); }, toMicro: m => Math.floor(m.unix() * 1e6), minToMs: m => m * 60000, defer: f => (...a) => f(...a), setGekkoMode() {}, launchUI: () => false, makeEventEmitter: emits, dir: () => '/' };
  return undefined;
}

const TELLS = /^(request|request-promise|request-promise-native|node-fetch|axios|got|twilio|nodemailer|telegraf|node-telegram-bot-api|pushbullet|ifttt-webhook-channel)$/;
const quiet = new Proxy(function () {}, { get: (o, k) => typeof k === 'symbol' ? undefined : k === 'then' || k === 'catch' || k === 'finally' ? () => quiet : quiet, apply: () => quiet, construct: () => quiet });

function joi() {      // the form of a method's settings: what is not set has the form's own value
  const node = (keys, other) => new Proxy({}, { get: (o, k) => typeof k === 'symbol' ? undefined : k === '_keys' ? keys : k === '_other' ? other : k === 'object' || k === 'keys' ? x => node(x || {}, other)
    : k === 'default' ? v => node(keys, v) : k === 'validate' ? (x, form) => ({ error: null, value: form && form._keys ? filled(x, form) : filled(x, { _keys: keys, _other: other }) }) : () => node(keys, other) });
  const filled = (x, form) => {
    if (!form._keys) return x === undefined ? form._other : x;
    const out = Object.assign({}, x);
    for (const [k, f] of Object.entries(form._keys)) { const v = filled(out[k], f); if (v !== undefined) out[k] = v; }
    return out;
  };
  return node();
}

const HOLLOW = /^(zero-fill|numbro|stats-lite|async|cluster|tulind|talib|convnetjs\/build\/deepqlearn)$/;
function hollow(name, has = {}) {
  const fail = () => { const e = new Error(`module ${name} is not available`); e.name = 'MissingModule'; throw e; };
  return new Proxy(function () {}, { get: (o, k) => has[k] || fail(), apply: fail, construct: fail });
}
const HELPER = { trailingStopLoss: () => ({ line: 0, create(percent, price) { this.gap = percent; this.line = price * (1 - percent / 100); }, update(price) { this.line = Math.max(this.line, price * (1 - this.gap / 100)); }, destroy() { this.line = 0; }, isTriggered(price) { return price < this.line; } }) };

function moduleOf(host, plain, last) {
  if (/indicators?\//i.test(plain) || builtin(last)) return builtin(last);
  if (/(core|^)\/(tulind|talib)$/.test(plain)) return { methods: {}, indicators: {} };
  if (/^(convnetjs|synaptic|neataptic|gauss)$/.test(plain)) return nets.of(host)[plain];
  if (HOLLOW.test(plain)) return hollow(plain);
  if (TELLS.test(plain)) return quiet;
  if (plain === 'joi') return joi();
  if (plain === 'bluebird') return Object.assign(class extends Promise {}, { promisifyAll: x => x, promisify: f => f });
  if (/^lodash\.\w+$/.test(plain)) return _[Object.keys(_).find(k => k.toLowerCase() === plain.slice(7).toLowerCase())];
  if (/^\.{1,2}\/(\S*\/)?config$/.test(plain)) return host.config;
  if (plain === 'os') return { EOL: '\n', cpus: () => [{}], platform: () => 'linux' };
  if (last === 'helper') return hollow('../helper.js', HELPER);      // of the file most collections had beside their methods the one function the net methods call
  return undefined;
}

function context(host) {      // [FIRST-NET]
  if (host.plainDisk) return;
  host.plainDisk = host.disk;
  host.disk = function () {
    const disk = this.plainDisk(), read = disk.readFileSync;
    Object.assign(disk, { createReadStream: () => quiet, createWriteStream: () => quiet, ensureFileSync() {}, ensureDirSync() {}, ensureFile() {}, ensureDir() {},
      writeJsonSync: (f, x) => disk.writeFileSync(f, JSON.stringify(x)), readJsonSync: f => JSON.parse(disk.readFileSync(f, 'utf8')) });
    disk.readFileSync = (f, ...a) => {
      try { return read(f, ...a); } catch (e) { const net = /\.json$/.test(f) && this.netsOf === this.context && this.nets.stored(); if (net) return net; throw e; }
    };
    return disk;
  };
}

function indicatorFile(host, type) {      // the repository's own indicator of that name
  if ((host.job.standard || method(host, type)) && builtin(type)) return undefined;
  const f = Object.keys(host.job.modules).find(k => /indicators?\/[^/]+\.js$/i.test(k) && k.split('/').pop().slice(0, -3).toLowerCase() === String(type).toLowerCase());
  return f ? host.run(host.job.modules[f], f) : undefined;
}

module.exports = { run, builtin, settings, first, context, module: moduleOf, indicatorFile };
