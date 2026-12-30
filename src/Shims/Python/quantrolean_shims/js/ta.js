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
// Indicators on whole columns, for the JavaScript strategies. Every value uses its own bar and earlier ones only; NaN until
// a value exists. The first value of a smoothed average is the mean of its first n inputs (TA-Lib); `first` = true starts it
// with the first input instead (Tulip's ema and what is built on it).

const nan = n => new Float64Array(n).fill(NaN);
const start = x => { let i = 0; while (i < x.length && Number.isNaN(x[i])) i++; return i; };

function smooth(x, n, k, first) {
  const out = nan(x.length), s = start(x);
  if (s + (first ? 1 : n) > x.length) return out;
  let i, v;
  if (first) { v = x[s]; i = s; } else {
    v = 0;
    for (i = s; i < s + n; i++) v += x[i];
    v /= n;
    i = s + n - 1;
  }
  out[i] = v;
  for (i++; i < x.length; i++) out[i] = v += k * (x[i] - v);
  return out;
}

const ema = (x, n, first) => smooth(x, n, 2 / (n + 1), first);
const wilder = (x, n, first) => smooth(x, n, 1 / n, first);

function sma(x, n) {
  const out = nan(x.length), s = start(x);
  let sum = 0;
  for (let i = s; i < x.length; i++) {
    sum += x[i];
    if (i - s >= n) sum -= x[i - n];
    if (i - s >= n - 1) out[i] = sum / n;
  }
  return out;
}

function wma(x, n) {
  const out = nan(x.length), s = start(x), w = n * (n + 1) / 2;
  for (let i = s + n - 1; i < x.length; i++) {
    let v = 0;
    for (let k = 0; k < n; k++) v += x[i - k] * (n - k);
    out[i] = v / w;
  }
  return out;
}

const map = (f, ...cols) => { const n = cols[0].length, out = new Float64Array(n); for (let i = 0; i < n; i++) out[i] = f(...cols.map(c => c[i])); return out; };
const map2 = (a, b, f) => { const out = new Float64Array(a.length); for (let i = 0; i < a.length; i++) out[i] = f(a[i], b[i]); return out; };

function extreme(x, n, better) {
  const out = nan(x.length), s = start(x);
  for (let i = s + n - 1; i < x.length; i++) {
    let v = x[i];
    for (let k = 1; k < n; k++) if (better(x[i - k], v)) v = x[i - k];
    out[i] = v;
  }
  return out;
}
const highest = (x, n) => extreme(x, n, (a, b) => a > b);
const lowest = (x, n) => extreme(x, n, (a, b) => a < b);

function barsSince(x, n, better) {      // of the best of the last n + 1 bars, the latest of equals
  const out = nan(x.length);
  for (let i = n; i < x.length; i++) {
    let at = 0;
    for (let k = 1; k <= n; k++) if (better(x[i - k], x[i - at])) at = k;
    out[i] = at;
  }
  return out;
}

function stddev(x, n) {
  const m = sma(x, n), out = nan(x.length);
  for (let i = 0; i < x.length; i++) {
    if (Number.isNaN(m[i])) continue;
    let v = 0;
    for (let k = 0; k < n; k++) v += (x[i - k] - m[i]) ** 2;
    out[i] = Math.sqrt(v / n);
  }
  return out;
}

function trueRange(h, l, c) {
  const out = nan(h.length);
  out[0] = h[0] - l[0];
  for (let i = 1; i < h.length; i++) out[i] = Math.max(h[i], c[i - 1]) - Math.min(l[i], c[i - 1]);
  return out;
}

function shift(x, n) { const out = nan(x.length); for (let i = n; i < x.length; i++) out[i] = x[i - n]; return out; }
const after = (x, n) => { const out = Float64Array.from(x); out.fill(NaN, 0, n); return out; };

function atr(h, l, c, n) { return wilder(after(trueRange(h, l, c), 1), n); }

function rsi(x, n) {
  const up = nan(x.length), down = nan(x.length);
  for (let i = 1; i < x.length; i++) { const d = x[i] - x[i - 1]; up[i] = Math.max(d, 0); down[i] = Math.max(-d, 0); }
  return map2(wilder(up, n), wilder(down, n), (u, d) => Number.isNaN(u) ? NaN : u + d === 0 ? 0 : 100 * u / (u + d));
}

function dm(h, l) {
  const plus = nan(h.length), minus = nan(h.length);
  for (let i = 1; i < h.length; i++) {
    const u = h[i] - h[i - 1], d = l[i - 1] - l[i];
    plus[i] = u > d && u > 0 ? u : 0;
    minus[i] = d > u && d > 0 ? d : 0;
  }
  return [plus, minus];
}

// a running sum that loses its n-th part each bar; it begins with the first n - 1 values
function wilderSum(x, n) {
  const out = nan(x.length), s = start(x);
  let sum = 0;
  for (let i = s; i < x.length; i++) {
    sum = i < s + n - 1 ? sum + x[i] : sum - sum / n + x[i];
    if (i >= s + n - 2) out[i] = sum;
  }
  return out;
}

function directional(h, l, c, n, early) {      // early: DI from the bar of the first sum on (Tulip), else from the one after it (TA-Lib)
  const [p, m] = dm(h, l), tr = wilderSum(after(trueRange(h, l, c), 1), n), sp = wilderSum(after(p, 1), n), sm = wilderSum(after(m, 1), n);
  const share = map2(tr, tr, a => a);
  if (!early) share.fill(NaN, 0, Math.min(n, c.length));
  const plus = map2(sp, share, (a, b) => Number.isNaN(b) ? NaN : b === 0 ? 0 : 100 * a / b), minus = map2(sm, share, (a, b) => Number.isNaN(b) ? NaN : b === 0 ? 0 : 100 * a / b);
  const dx = map2(plus, minus, (a, b) => Number.isNaN(a) ? NaN : a + b === 0 ? 0 : 100 * Math.abs(a - b) / (a + b));
  return { plus, minus, dx, adx: wilder(dx, n), dmPlus: sp, dmMinus: sm };
}

function macd(x, fast, slow, signal, first) {
  let a = ema(x, fast, first);
  const b = ema(x, slow, first);
  if (!first) {      // TA-Lib seeds both averages so that they start on the bar of the slow one
    const s = start(x) + slow - fast, y = Float64Array.from(x);
    y.fill(NaN, 0, Math.min(s, x.length));
    a = ema(y, fast, false);
  }
  const line = map2(a, b, (p, q) => p - q);
  if (first) line.fill(NaN, 0, Math.min(start(x) + slow - 1, x.length));
  const sig = ema(line, signal, first);
  if (!first) line.fill(NaN, 0, start(sig));      // all three begin together
  return [line, sig, map2(line, sig, (p, q) => p - q)];
}

const dema = (x, n, first) => { const a = ema(x, n, first), b = ema(a, n, first); return map2(a, b, (p, q) => 2 * p - q); };
const tema = (x, n, first) => { const a = ema(x, n, first), b = ema(a, n, first), c = ema(b, n, first); return map((p, q, r) => 3 * p - 3 * q + r, a, b, c); };
const trima = (x, n) => sma(sma(x, Math.ceil((n + 1) / 2)), Math.floor((n + 1) / 2));
const hma = (x, n) => wma(map2(wma(x, Math.max(Math.floor(n / 2), 1)), wma(x, n), (a, b) => 2 * a - b), Math.max(Math.floor(Math.sqrt(n)), 1));
const zlema = (x, n) => { const lag = Math.floor((n - 1) / 2); return ema(map2(x, shift(x, lag), (a, b) => a + (a - b)), n, true); };

function kama(x, n) {
  const out = nan(x.length), s = start(x);
  if (s + n >= x.length) return out;
  let v = x[s + n - 1];
  for (let i = s + n; i < x.length; i++) {
    let way = 0;
    for (let k = 0; k < n; k++) way += Math.abs(x[i - k] - x[i - k - 1]);
    const e = way === 0 ? 0 : Math.abs(x[i] - x[i - n]) / way, w = (e * (2 / 3 - 2 / 31) + 2 / 31) ** 2;
    out[i] = v += w * (x[i] - v);
  }
  return out;
}

function t3(x, n, v) {
  const c1 = -(v ** 3), c2 = 3 * v * v + 3 * v ** 3, c3 = -6 * v * v - 3 * v - 3 * v ** 3, c4 = 1 + 3 * v + v ** 3 + 3 * v * v, e = [];
  for (let k = 0, y = x; k < 6; k++) e.push(y = ema(y, n));
  return map((a, b, c, d) => c1 * a + c2 * b + c3 * c + c4 * d, e[5], e[4], e[3], e[2]);
}

function average(x, n, type) {      // TA-Lib's moving average types
  return [sma, ema, wma, dema, tema, trima, kama, ema, (y, m) => t3(y, m, 0.7)][type || 0](x, n);
}

const typical = (h, l, c) => map((a, b, d) => (a + b + d) / 3, h, l, c);

function cci(h, l, c, n) {
  const x = typical(h, l, c), m = sma(x, n), out = nan(x.length);
  for (let i = 0; i < x.length; i++) {
    if (Number.isNaN(m[i])) continue;
    let d = 0;
    for (let k = 0; k < n; k++) d += Math.abs(x[i - k] - m[i]);
    out[i] = d === 0 ? 0 : (x[i] - m[i]) / (0.015 * d / n);
  }
  return out;
}

function mfi(h, l, c, v, n) {
  const x = typical(h, l, c), out = nan(x.length);
  for (let i = n; i < x.length; i++) {
    let up = 0, down = 0;
    for (let k = i - n + 1; k <= i; k++) { if (x[k] > x[k - 1]) up += x[k] * v[k]; else if (x[k] < x[k - 1]) down += x[k] * v[k]; }
    out[i] = up + down === 0 ? 0 : 100 * up / (up + down);
  }
  return out;
}

const stochK = (h, l, c, n) => map((x, a, b) => a === b ? 0 : 100 * (x - b) / (a - b), c, highest(h, n), lowest(l, n));
const change = (x, n, f) => map2(x, shift(x, n), f);

function psar(h, l, step, most) {
  const out = nan(h.length);
  if (h.length < 2) return out;
  let up = h[0] + l[0] <= h[1] + l[1], af = step, ext = up ? h[0] : l[0], sar = up ? l[0] : h[0];
  for (let i = 1; i < h.length; i++) {
    sar += af * (ext - sar);
    if (up) {
      sar = Math.min(sar, l[i - 1], i > 1 ? l[i - 2] : Infinity);
      if (l[i] < sar) { up = false; sar = Math.max(ext, h[i]); ext = l[i]; af = step; } else if (h[i] > ext) { ext = h[i]; af = Math.min(af + step, most); }
    } else {
      sar = Math.max(sar, h[i - 1], i > 1 ? h[i - 2] : -Infinity);
      if (h[i] > sar) { up = true; sar = Math.min(ext, l[i]); ext = h[i]; af = step; } else if (l[i] < ext) { ext = l[i]; af = Math.min(af + step, most); }
    }
    out[i] = sar;
  }
  return out;
}

function regression(x, n) {      // [value at the last bar, slope, intercept, value one bar on]
  const a = nan(x.length), b = nan(x.length), c = nan(x.length), d = nan(x.length), sx = n * (n - 1) / 2, sxx = (n - 1) * n * (2 * n - 1) / 6;
  for (let i = start(x) + n - 1; i < x.length; i++) {
    let sy = 0, sxy = 0;
    for (let k = 0; k < n; k++) { sy += x[i - n + 1 + k]; sxy += k * x[i - n + 1 + k]; }
    const m = (n * sxy - sx * sy) / (n * sxx - sx * sx), q = (sy - m * sx) / n;
    a[i] = q + m * (n - 1); b[i] = m; c[i] = q; d[i] = q + m * n;
  }
  return [a, b, c, d];
}

function obv(c, v) { const out = nan(c.length); let s = v[0]; out[0] = s; for (let i = 1; i < c.length; i++) out[i] = s += c[i] > c[i - 1] ? v[i] : c[i] < c[i - 1] ? -v[i] : 0; return out; }
function ad(h, l, c, v) { const out = nan(c.length); let s = 0; for (let i = 0; i < c.length; i++) out[i] = s += h[i] === l[i] ? 0 : (2 * c[i] - h[i] - l[i]) / (h[i] - l[i]) * v[i]; return out; }
function rolling(x, n) { return map2(sma(x, n), x, a => a * n); }
const aroon = (h, l, n) => [map2(barsSince(l, n, (a, b) => a < b), l, k => 100 * (n - k) / n), map2(barsSince(h, n, (a, b) => a > b), h, k => 100 * (n - k) / n)];
const bands = (x, n, up, down, type) => { const m = average(x, n, type), s = stddev(x, n); return [map2(m, s, (a, b) => a - down * b), m, map2(m, s, (a, b) => a + up * b)]; };

function ultimate(h, l, c, n1, n2, n3) {
  const bp = nan(c.length), tr = nan(c.length);
  for (let i = 1; i < c.length; i++) { const low = Math.min(l[i], c[i - 1]); bp[i] = c[i] - low; tr[i] = Math.max(h[i], c[i - 1]) - low; }
  const part = n => map2(rolling(bp, n), rolling(tr, n), (a, b) => a / b);
  return map((a, b, d) => 100 * (4 * a + 2 * b + d) / 7, part(n1), part(n2), part(n3));
}

function cmo(x, n, wild) {
  const up = nan(x.length), down = nan(x.length);
  for (let i = 1; i < x.length; i++) { const d = x[i] - x[i - 1]; up[i] = Math.max(d, 0); down[i] = Math.max(-d, 0); }
  const f = wild ? wilder : sma;
  return map2(f(up, n), f(down, n), (u, d) => u + d === 0 ? 0 : 100 * (u - d) / (u + d));
}

// -- by name, with the option and result names the two libraries use in JavaScript. b = {open, high, low, close, volume}
const num = (o, names, other) => { for (const k of names) if (o && o[k] !== undefined && o[k] !== null && !Number.isNaN(Number(o[k]))) return Number(o[k]); return other; };
const N = (o, d) => Math.max(Math.round(num(o, ['optInTimePeriod', 'period', 'interval', 'length'], d)), 1);
const FSS = o => [num(o, ['optInFastPeriod', 'short', 'fast'], 12), num(o, ['optInSlowPeriod', 'long', 'slow'], 26), num(o, ['optInSignalPeriod', 'signal'], 9)].map(Math.round);
const DEV = (o, d) => [num(o, ['optInNbDevUp', 'optInNbStdDevs', 'optInNbDev'], d), num(o, ['optInNbDevDn', 'optInNbStdDevs', 'optInNbDev'], d)];
const MA = (o, k) => Math.round(num(o, [k || 'optInMAType'], 0));

const with_ = (k, d) => map2(k, d, (a, b) => Number.isNaN(b) ? NaN : a);      // K from the first bar of D on

const shared = {
  sma: (b, o) => [sma(b.close, N(o, 30))], wma: (b, o) => [wma(b.close, N(o, 30))], trima: (b, o) => [trima(b.close, N(o, 30))], kama: (b, o) => [kama(b.close, N(o, 30))],
  hma: (b, o) => [hma(b.close, N(o, 30))], rsi: (b, o) => [rsi(b.close, N(o, 14))], cci: (b, o) => [cci(b.high, b.low, b.close, N(o, 14))],
  mfi: (b, o) => [mfi(b.high, b.low, b.close, b.volume, N(o, 14))], adx: (b, o) => [directional(b.high, b.low, b.close, N(o, 14)).adx],
  dx: (b, o) => [directional(b.high, b.low, b.close, N(o, 14)).dx], atr: (b, o) => [atr(b.high, b.low, b.close, N(o, 14))],
  adxr: (b, o) => { const n = N(o, 14), a = directional(b.high, b.low, b.close, n).adx; return [map2(a, shift(a, n - 1), (p, q) => (p + q) / 2)]; },
  natr: (b, o) => [map2(atr(b.high, b.low, b.close, N(o, 14)), b.close, (a, c) => 100 * a / c)], mom: (b, o) => [change(b.close, N(o, 10), (a, p) => a - p)],
  willr: (b, o) => { const n = N(o, 14); return [map((c, h, l) => h === l ? 0 : -100 * (h - c) / (h - l), b.close, highest(b.high, n), lowest(b.low, n))]; },
  obv: b => [obv(b.close, b.volume)], ad: b => [ad(b.high, b.low, b.close, b.volume)], psar: (b, o) => [psar(b.high, b.low, num(o, ['optInAcceleration', 'optInAccelerationFactorStep'], 0.02), num(o, ['optInMaximum', 'optInAccelerationFactorMaximum'], 0.2))],
  linreg: (b, o) => [regression(b.close, N(o, 14))[0]], stddev: (b, o) => [stddev(b.close, N(o, 5))], max: (b, o) => [highest(b.close, N(o, 30))], min: (b, o) => [lowest(b.close, N(o, 30))],
  bop: b => [map((o, h, l, c) => h === l ? 0 : (c - o) / (h - l), b.open, b.high, b.low, b.close)], medprice: b => [map2(b.high, b.low, (h, l) => (h + l) / 2)],
  typprice: b => [typical(b.high, b.low, b.close)], wclprice: b => [map((h, l, c) => (h + l + 2 * c) / 4, b.high, b.low, b.close)],
  avgprice: b => [map((o, h, l, c) => (o + h + l + c) / 4, b.open, b.high, b.low, b.close)],
  aroonosc: (b, o) => { const [d, u] = aroon(b.high, b.low, N(o, 14)); return [map2(u, d, (p, q) => p - q)]; },
  ultosc: (b, o) => [ultimate(b.high, b.low, b.close, num(o, ['optInTimePeriod1', 'optInFastPeriod'], 7), num(o, ['optInTimePeriod2', 'optInMediumPeriod'], 14), num(o, ['optInTimePeriod3', 'optInSlowPeriod'], 28))],
};

const talib = Object.assign({}, shared, {
  ema: (b, o) => [ema(b.close, N(o, 30))], dema: (b, o) => [dema(b.close, N(o, 30))], tema: (b, o) => [tema(b.close, N(o, 30))],
  t3: (b, o) => [t3(b.close, N(o, 5), num(o, ['optInVFactor'], 0.7))], ma: (b, o) => [average(b.close, N(o, 30), MA(o))],
  macd: (b, o) => { const [a, s, h] = macd(b.close, ...FSS(o)); return { outMACD: a, outMACDSignal: s, outMACDHist: h }; },
  plus_di: (b, o) => [directional(b.high, b.low, b.close, N(o, 14)).plus], minus_di: (b, o) => [directional(b.high, b.low, b.close, N(o, 14)).minus],
  plus_dm: (b, o) => [directional(b.high, b.low, b.close, N(o, 14)).dmPlus], minus_dm: (b, o) => [directional(b.high, b.low, b.close, N(o, 14)).dmMinus],
  trange: b => [after(trueRange(b.high, b.low, b.close), 1)], sar: (b, o) => shared.psar(b, o), cmo: (b, o) => [cmo(b.close, N(o, 14), true)],
  aroon: (b, o) => { const [d, u] = aroon(b.high, b.low, N(o, 14)); return { outAroonDown: d, outAroonUp: u }; },
  bbands: (b, o) => { const [l, m, u] = bands(b.close, N(o, 5), ...DEV(o, 2), MA(o)); return { outRealUpperBand: u, outRealMiddleBand: m, outRealLowerBand: l }; },
  apo: (b, o) => [map2(average(b.close, FSS(o)[0], MA(o)), average(b.close, FSS(o)[1], MA(o)), (a, c) => a - c)],
  ppo: (b, o) => [map2(average(b.close, FSS(o)[0], MA(o)), average(b.close, FSS(o)[1], MA(o)), (a, c) => 100 * (a - c) / c)],
  roc: (b, o) => [change(b.close, N(o, 10), (a, p) => 100 * (a / p - 1))], rocp: (b, o) => [change(b.close, N(o, 10), (a, p) => a / p - 1)],
  rocr: (b, o) => [change(b.close, N(o, 10), (a, p) => a / p)], trix: (b, o) => { const n = N(o, 30); return [change(ema(ema(ema(b.close, n), n), n), 1, (a, p) => 100 * (a / p - 1))]; },
  stoch: (b, o) => {
    const k = average(stochK(b.high, b.low, b.close, num(o, ['optInFastK_Period'], 5)), num(o, ['optInSlowK_Period'], 3), MA(o, 'optInSlowK_MAType'));
    const d = average(k, num(o, ['optInSlowD_Period'], 3), MA(o, 'optInSlowD_MAType'));
    return { outSlowK: with_(k, d), outSlowD: d };
  },
  stochf: (b, o) => { const k = stochK(b.high, b.low, b.close, num(o, ['optInFastK_Period'], 5)); const d = average(k, num(o, ['optInFastD_Period'], 3), MA(o, 'optInFastD_MAType')); return { outFastK: with_(k, d), outFastD: d }; },
  stochrsi: (b, o) => { const r = rsi(b.close, N(o, 14)), k = stochK(r, r, r, num(o, ['optInFastK_Period'], 5)); const d = average(k, num(o, ['optInFastD_Period'], 3), MA(o, 'optInFastD_MAType')); return { outFastK: with_(k, d), outFastD: d }; },
  linearreg: (b, o) => [regression(b.close, N(o, 14))[0]], linearreg_slope: (b, o) => [regression(b.close, N(o, 14))[1]], linearreg_intercept: (b, o) => [regression(b.close, N(o, 14))[2]],
  tsf: (b, o) => [regression(b.close, N(o, 14))[3]], linearreg_angle: (b, o) => { const s = regression(b.close, N(o, 14))[1]; return [map2(s, s, a => Math.atan(a) * 180 / Math.PI)]; },
  adosc: (b, o) => { const x = ad(b.high, b.low, b.close, b.volume); return [map2(ema(x, num(o, ['optInFastPeriod'], 3), true), ema(x, num(o, ['optInSlowPeriod'], 10), true), (a, c) => a - c)]; },
});

const di = (b, o) => { const d = directional(b.high, b.low, b.close, N(o, 14), true); return { diPlus: d.plus, diMinus: d.minus }; };
const tulip = Object.assign({}, shared, {
  adx: (b, o) => [directional(b.high, b.low, b.close, N(o, 14), true).adx], dx: (b, o) => [directional(b.high, b.low, b.close, N(o, 14), true).dx],
  ema: (b, o) => [ema(b.close, N(o, 30), true)], dema: (b, o) => [dema(b.close, N(o, 30), true)], tema: (b, o) => [tema(b.close, N(o, 30), true)], zlema: (b, o) => [zlema(b.close, N(o, 30))],
  wilders: (b, o) => [wilder(b.close, N(o, 30))], tr: b => [trueRange(b.high, b.low, b.close)], di,
  macd: (b, o) => { const [a, s, h] = macd(b.close, ...FSS(o), true); return { macd: a, macdSignal: s, macdHistogram: h }; },
  dm: (b, o) => { const d = directional(b.high, b.low, b.close, N(o, 14), true); return { dmPlus: d.dmPlus, dmMinus: d.dmMinus }; },
  aroon: (b, o) => { const [d, u] = aroon(b.high, b.low, N(o, 14)); return { aroonDown: d, aroonUp: u }; },
  bbands: (b, o) => { const [l, m, u] = bands(b.close, N(o, 20), ...DEV(o, 2), 0); return { bbandsLower: l, bbandsMiddle: m, bbandsUpper: u }; },
  stoch: (b, o) => { const k = sma(stochK(b.high, b.low, b.close, num(o, ['optInFastKPeriod'], 5)), num(o, ['optInSlowKPeriod'], 3)); return { stochK: k, stochD: sma(k, num(o, ['optInSlowDPeriod'], 3)) }; },
  stochrsi: (b, o) => { const n = N(o, 14), r = rsi(b.close, n); return [map((x, h, l) => h === l ? 0 : (x - l) / (h - l), r, highest(r, n), lowest(r, n))]; },
  ao: b => { const m = map2(b.high, b.low, (h, l) => (h + l) / 2); return [map2(sma(m, 5), sma(m, 34), (a, c) => a - c)]; },
  apo: (b, o) => [map2(ema(b.close, FSS(o)[0], true), ema(b.close, FSS(o)[1], true), (a, c) => a - c)], ppo: (b, o) => [map2(ema(b.close, FSS(o)[0], true), ema(b.close, FSS(o)[1], true), (a, c) => 100 * (a - c) / c)],
  roc: (b, o) => [change(b.close, N(o, 10), (a, p) => a / p - 1)], rocr: (b, o) => [change(b.close, N(o, 10), (a, p) => a / p)], cmo: (b, o) => [cmo(b.close, N(o, 14), false)],
  trix: (b, o) => { const n = N(o, 30); return [change(ema(ema(ema(b.close, n, true), n, true), n, true), 1, (a, p) => 100 * (a - p) / a)]; },
  dpo: (b, o) => { const n = N(o, 20); return [map2(shift(b.close, Math.floor(n / 2) + 1), sma(b.close, n), (a, m) => a - m)]; },
  emv: b => { const out = nan(b.close.length); for (let i = 1; i < out.length; i++) { const r = b.high[i] - b.low[i]; out[i] = r === 0 || !b.volume[i] ? 0 : ((b.high[i] + b.low[i] - b.high[i - 1] - b.low[i - 1]) / 2) / (b.volume[i] / 10000 / r); } return [out]; },
  vhf: (b, o) => { const n = N(o, 28), way = sma(change(b.close, 1, (a, p) => Math.abs(a - p)), n); return [map((h, l, w) => (h - l) / (w * n), highest(b.close, n), lowest(b.close, n), way)]; },
  ma: talib.ma, adosc: talib.adosc, marketfi: b => [map((h, l, v) => (h - l) / v, b.high, b.low, b.volume)],
  vwma: (b, o) => { const n = N(o, 20); return [map2(sma(map2(b.close, b.volume, (a, v) => a * v), n), sma(b.volume, n), (a, v) => a / v)]; },
  linregslope: (b, o) => [regression(b.close, N(o, 14))[1]], linregintercept: (b, o) => [regression(b.close, N(o, 14))[2]], tsf: (b, o) => [regression(b.close, N(o, 14))[3]],
  fisher: (b, o) => {
    const n = N(o, 9), m = map2(b.high, b.low, (h, l) => (h + l) / 2), hi = highest(m, n), lo = lowest(m, n), out = nan(m.length);
    let v = 0, f = 0;
    for (let i = n - 1; i < m.length; i++) {
      const r = hi[i] - lo[i] || 0.001;
      v = Math.max(-0.999, Math.min(0.999, 0.66 * ((m[i] - lo[i]) / r - 0.5) + 0.67 * v));
      out[i] = f = 0.5 * Math.log((1 + v) / (1 - v)) + 0.5 * f;
    }
    return { fisher: out, fisherPeriod: shift(out, 1) };
  },
});

// {result name: column} of an indicator, null when the library has none of that name
function named(library, name, bars, options) {
  const f = library === 'talib' ? talib[name.toLowerCase()] : tulip[name.toLowerCase()];
  if (!f) return null;
  const r = f(bars, options || {});
  return Array.isArray(r) ? { [library === 'talib' ? 'outReal' : 'result']: r[0] } : r;
}

module.exports = { named, talib, tulip, ema, sma, wma, wilder, rsi, macd, atr, cci, mfi, stddev, highest, lowest, hma, dema, tema, bands, stochK, directional, regression, psar, trueRange, obv, aroon, kama, average, cmo, map2, shift };
