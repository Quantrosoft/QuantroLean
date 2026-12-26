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
// Time, bars and streams of numbers of the Indicore platform, as its public documentation tells of them.
//
// Every date is a number of days since 30 December 1899 on the clock of New York. A trading day starts there at 17:00, a trading week
// with the Sunday trading day (Saturday 17:00).
//
// A stream answers 0 where nothing was written, hasData() tells the two apart: the strategies of the platform's users count on it (they ask
// whether SAR.UP > SAR.DN, one of which is never there, and start an average from the empty value before the first). Below zero an index
// counts from the end: NOW, -1, is the last value, NOW - 1 the one before it. Any other one outside of the stream is an error.

const { Host, LuaError, Ret, tostr } = require('./lua.js');

const DAY = 86400, ZERO = 25569;
const sunday = (y, m, nth) => { const d = new Date(Date.UTC(y, m, 1)).getUTCDay(); return Date.UTC(y, m, 1 + (7 - d) % 7 + 7 * (nth - 1)) / 1000; };
let from = 1, to = 0, shift = 0;
function newYork(t) {      // seconds to add to UTC: summer time runs from the second Sunday of March, 2:00, to the first one of November
  if (t >= from && t < to) return shift;
  const y = new Date(t * 1000).getUTCFullYear(), a = sunday(y, 2, 2) + 7 * 3600, b = sunday(y, 10, 1) + 6 * 3600;
  if (t < a) { from = sunday(y - 1, 10, 1) + 6 * 3600; to = a; shift = -18000; } else if (t < b) { from = a; to = b; shift = -14400; } else { from = b; to = sunday(y + 1, 2, 2) + 7 * 3600; shift = -18000; }
  return shift;
}
const ole = local => (local + ZERO * DAY) / DAY;               // seconds of New York's clock -> date, one rounding: programs ask whether a candle is longer than 1 / 24
const local = date => Math.round((date - ZERO) * DAY);         // and back
function utcOf(local) { const t = local + 18000, s = newYork(t); return s === -18000 ? t : local + 14400; }

const FRAMES = /^([tmHDWMY])(\d+)$/;
function frame(tf) { const m = FRAMES.exec(tf); if (!m) throw new LuaError(`unknown period '${tostr(tf)}'`); return [m[1], +m[2]]; }
function frameSeconds(tf) { const [k, n] = frame(tf); return n * { t: 1, m: 60, H: 3600, D: DAY, W: 7 * DAY, M: 30 * DAY, Y: 365 * DAY }[k]; }
/** start and end (seconds of New York's clock) of the candle that holds `at` */
function candle(tf, at, dayShift = -7, weekShift = 0) {
  const [k, n] = frame(tf), day0 = ((24 + dayShift) % 24) * 3600;
  if (k === 'm' || k === 'H') {
    const len = n * (k === 'm' ? 60 : 3600), base = len > 3600 ? day0 : 0, a = Math.floor((at - base) / len) * len + base;
    return [a, a + len];
  }
  if (k === 't') return [at, at];
  const back = day0 ? 1 : 0, d = Math.floor((at - day0) / DAY) + back;      // the date the trading day is called by
  const start = x => (x - back) * DAY + day0;
  if (k === 'D') { const a = Math.floor(d / n) * n; return [start(a), start(a + n)]; }
  if (k === 'W') { const a = d - (((d + 4 - weekShift) % 7) + 7) % 7; return [start(a), start(a + 7 * n)]; }
  const x = new Date(d * DAY * 1000), y = x.getUTCFullYear(), m = k === 'M' ? Math.floor(x.getUTCMonth() / n) * n : 0, first = (yy, mm) => Date.UTC(yy, mm, 1) / 1000 / DAY;
  return k === 'M' ? [start(first(y, m)), start(first(y, m + n))] : [start(first(y, 0)), start(first(y + n, 0))];
}

function closed(at) { const w = new Date(at * 1000), d = w.getUTCDay(), h = w.getUTCHours(); return d === 6 || d === 5 && h >= 17 || d === 0 && h < 17; }

const MIXED = { median: (o, h, l) => (h + l) / 2, typical: (o, h, l, c) => (h + l + c) / 3, weighted: (o, h, l, c) => (h + l + 2 * c) / 4 };

class Bars {      // the bars of one market, size and side, the last one still growing
  constructor(market, tf, bid) {
    Object.assign(this, { market, tf, bid, t: [], o: [], h: [], l: [], c: [], v: [], end: -Infinity, version: 0, mixed: {}, streams: {} });
    this.tick = tf[0] === 't';
    this.stream = new BarStream(this);
  }
  get n() { return this.t.length; }
  add(at, o, h, l, c, v) {      // a price or a whole minute at `at`, seconds of New York's clock
    this.version++;
    const k = this.t.length - 1;
    if (at >= this.end || this.tick) {
      if (this.tick) this.t.push(ole(at));
      else { const x = candle(this.tf, at); this.end = x[1]; this.t.push(ole(x[0])); }
      this.o.push(o); this.h.push(h); this.l.push(l); this.c.push(c); this.v.push(v);
      for (const m in this.mixed) this.mixed[m].push(MIXED[m](o, h, l, c));
      return;
    }
    if (h > this.h[k]) this.h[k] = h;
    if (l < this.l[k]) this.l[k] = l;
    this.c[k] = c;
    this.v[k] += v;
    for (const m in this.mixed) this.mixed[m][k] = MIXED[m](this.o[k], this.h[k], this.l[k], c);
  }
  of(name) {
    if (this.streams[name]) return this.streams[name];
    let v = { open: this.o, high: this.h, low: this.l, close: this.c, volume: this.v }[name];
    if (v === undefined) v = this.mixed[name] = this.c.map((c, i) => MIXED[name](this.o[i], this.h[i], this.l[i], c));
    return this.streams[name] = new Stream(this, v, name);
  }
}

class Stream extends Host {      // numbers beside the bars of `bars`
  constructor(bars, v, id) { super(); this.kind = 'tick_stream'; this.bars = bars; this.v = v; this.id = id; this.f = 0; this.extent = 0; }
  get n() { return this.v.length; }
  get version() { return this.bars.version; }
  at(i) { const x = this.v[i]; return x === x ? x === undefined ? NaN : x : 0; }
  has(i) { const x = this.v[i]; return x === x && x !== undefined; }
  get(k) {
    if (typeof k !== 'number') return undefined;
    const x = this.v[k];
    if (x === undefined) { const i = Math.trunc(k < 0 ? k + this.n : k); if (i === k || !(i >= 0 && i < this.n)) return beyond(); return this.get(i); }
    return x === x ? x : 0;
  }
  date(i) {      // a stream that runs past its bars goes on with empty ones
    const t = this.bars.t, n = t.length;
    if (i < 0) i += this.n;
    if (!(i >= 0 && i < this.n)) return beyond();
    if (i < n) return t[i];
    let a = local(t[n - 1]);
    for (let k = n - 1; k < i; k++) do a = candle(this.bars.tf, a)[1]; while (this.bars.market.weekend && closed(a));
    return ole(a);
  }
  written() { return []; }      // the outputs of indicators it is made of
  title() { return `${this.bars.market.instrument}${this.id && this.id !== 'bar' ? '.' + this.id : ''}`; }
}
function beyond() { throw new LuaError('Specified index is out of range'); }
/** an index as the platform's C functions take it: a whole number, the fraction cut off */
const index = i => { if (typeof i !== 'number') throw new LuaError(`bad argument (index expected, got ${tostr(i)})`); return Math.trunc(i); };
Stream.prototype.L = {
  __proto__: null,
  size: s => s.n, first: s => s.f, tick: (s, i) => s.get(i), date: (s, i) => s.date(index(i)), hasData: (s, i) => { i = index(i); return s.has(i < 0 ? s.n + i : i); },
  serial: (s, i) => { const d = s.date(index(i)); return d === undefined ? undefined : s.bars.tick ? i + 1 : Math.round(d * 1440); }, barSize: s => s.bars.tf, instrument: s => s.bars.market.instrument, name: s => s.title(), isBar: s => s instanceof BarStream, isBid: s => s.bars.bid, isAlive: () => true,
  pipSize: s => s.bars.market.pip, getPrecision: s => s.bars.market.digits, getDisplayPrecision: s => s.bars.market.digits, supportsVolume: () => true, isBarStream: s => s instanceof BarStream,
};

const PARTS = new Set(['open', 'high', 'low', 'close', 'volume', 'median', 'typical', 'weighted']);
class BarStream extends Stream {      // read as numbers it is its closes
  constructor(bars) { super(bars, bars.c, 'bar'); this.kind = 'bar_stream'; }
  get(k) { return typeof k === 'string' && PARTS.has(k) ? this.bars.of(k) : super.get(k); }
  part(k) { return this.bars.of(k); }
}
BarStream.prototype.L = { __proto__: null, ...Stream.prototype.L, getAll: (s, i) => { i = index(i); return new Ret([s.bars.o[i], s.bars.h[i], s.bars.l[i], s.bars.c[i]]); } };

const RING = 4096;
class Ticks extends Stream {      // the live prices of a market: the last ones, or all of them once an indicator reads them
  constructor(market, bid) {
    super({ market, tf: 't1', bid, tick: true, version: 0, t: [], get n() { return this.t.length; } }, [], bid ? 'Bid' : 'Ask');
    this.count = 0;
    this.whole = false;
    this.p = new Float64Array(RING);
    this.d = new Float64Array(RING);
  }
  get n() { return this.whole ? this.v.length : this.count; }
  get version() { return this.count; }
  keep() { if (this.whole) return; this.whole = true; for (let i = 0; i < this.count; i++) { this.v.push(this.p[i % RING]); this.bars.t.push(this.d[i % RING]); } }
  push(date, price) { if (this.whole) { this.v.push(price); this.bars.t.push(date); } const i = this.count++ % RING; this.p[i] = price; this.d[i] = date; }
  get from() { return this.whole ? 0 : Math.max(0, this.count - RING); }      // the first price still held
  spot(i) { if (i < 0) i += this.count; return i < 0 || i >= this.count || i < this.count - RING ? -1 : i % RING; }      // NOW is -1
  at(i) { if (this.whole && i >= 0) return super.at(i); const k = this.spot(i); return k < 0 ? NaN : this.p[k]; }
  has(i) { return this.whole && i >= 0 ? super.has(i) : this.spot(i) >= 0; }
  get(k) { if (typeof k !== 'number') return PARTS.has(k) ? this : undefined; const x = this.at(Math.trunc(k)); return x === x ? x : beyond(); }
  part() { return this; }
  date(i) { if (this.whole && i >= 0) return this.bars.t[i]; const k = this.spot(i); return k < 0 ? undefined : this.d[k]; }
}
Ticks.prototype.L = { __proto__: null, ...Stream.prototype.L, first: s => s.whole ? 0 : Math.max(0, s.count - RING), serial: (s, i) => i < 0 ? s.count + i + 1 : i + 1 };

class Out extends Stream {      // what an indicator writes
  constructor(source, id, first, extent) { super(source.bars, [], id); this.kind = 'output_stream'; this.source = source; this.f = first === undefined ? source.f : Math.max(0, Math.trunc(first)); this.extent = Math.trunc(extent) || 0; this.marks = null; this.colors = null; this.base = 0; this.owner = null; this.writes = 0; this.readers = []; }
  get version() { return this.writes + (this.owner === null ? this.source.version : this.owner.version); }
  written() { return [this]; }
  fit(n) { const v = this.v; n += this.extent; while (v.length < n) v.push(NaN); }
  put(i, x) {
    i = index(i);
    if (i < 0) i += this.n;
    if (!(i >= 0 && i < this.v.length)) return;
    if (typeof x !== 'number') x = x === undefined ? NaN : number(x);
    if (Object.is(this.v[i], x)) return;
    this.v[i] = x;
    this.changed(i);
  }
  changed(i) { this.writes++; for (const r of this.readers) if (r.done > i + 1) r.done = i + 1; }      // who reads it starts again there
  set(k, x) { if (typeof k === 'number') this.put(k, x); else super.set(k, x); }
  get(k) { return typeof k === 'number' ? super.get(k) : k === 'DATA' ? this : undefined; }
  title() { return this.id; }
}
/** the color of a bar of the line, or the line's own: strategies read a signal from it */
const hue = (s, i) => { if (s.colors === null || i === undefined) return s.base; i = index(i); const c = s.colors[i < 0 ? s.n + i : i]; return c === undefined ? s.base : c; };
function number(x) { const n = Number(x); if (typeof x !== 'string' || n !== n) throw new LuaError(`a stream holds numbers, not ${tostr(x)}`); return n; }
const none = () => {};
Out.prototype.L = {
  __proto__: null, ...Stream.prototype.L,
  set: (s, i, x, y, color) => { s.put(i, x); }, setNoData: (s, i) => { s.put(i, undefined); }, setColor: (s, i, c) => { i = index(i); (s.colors ||= [])[i < 0 ? s.n + i : i] = c; }, colorI: hue, getColor: hue, color: hue,
  setBookmark: (s, k, i) => { (s.marks ||= new Map()).set(k, i); }, getBookmark: (s, k) => s.marks !== null && s.marks.has(k) ? s.marks.get(k) : -1, id: s => s.id, label: s => s.id,
  setWidth: none, setStyle: none, setPrecision: none, addLevel: none, setVisible: none, setBreak: none, isBreak: () => false, isVisible: () => true, lineWidth: () => 1, lineStyle: () => 1, type: () => 1, levelsCount: () => 0,
};

class Texts extends Out {      // labels at prices: the level is the number of the stream, get() tells the label too
  constructor(source, id, extent) { super(source, id, 0, extent); this.kind = 'text_output'; this.labels = new Map(); }
  label(i) { if (i < 0) i += this.n; return this.has(i) ? new Ret([this.v[i], ...(this.labels.get(i) || [])]) : new Ret([0, '', '', 0]); }      // without one its values are empty, not nil
}
Texts.prototype.L = {
  __proto__: null, ...Out.prototype.L, get: (s, i) => s.label(index(i)),
  set: (s, i, level, label, tip, color) => { i = index(i); s.put(i, level); s.labels.set(i < 0 ? s.n + i : i, [label, tip === undefined ? '' : tip, color === undefined ? s.base : color]); },
};

class Candles extends BarStream {      // four or five outputs that make up candles
  constructor(id, o, h, l, c, v) {
    const f = o.bars;
    super({ market: f.market, tf: f.tf, bid: f.bid, get t() { return f.t; }, get version() { return o.version; }, o: o.v, h: h.v, l: l.v, c: c.v, of: k => ({ open: o, high: h, low: l, close: c, volume: v || o })[k] || blend(k, o, h, l, c) });
    this.id = id;
    this.f = o.f;
    this.first = o;
    this.outs = [o, h, l, c, ...(v ? [v] : [])];
  }
  get n() { return this.first.n; }
  written() { return this.outs; }
}
function blend(k, o, h, l, c) { const s = new Stream(o.bars, [], k); s.f = o.f; s.at = i => MIXED[k](o.at(i), h.at(i), l.at(i), c.at(i)); s.has = i => o.has(i); s.written = () => [o, h, l, c]; s.get = i => { if (i < 0) i += o.n; return i >= 0 && i < o.n ? s.at(i) : beyond(); }; Object.defineProperty(s, 'n', { get: () => o.n }); Object.defineProperty(s, 'version', { get: () => o.version }); return s; }

// ------------------------------------------------------------------------------------------------ numbers over a part of a stream
function span(f) {      // (stream, from, to) or (stream, {from =, to =})
  return (s, a, b) => {
    if (!(s instanceof Stream)) throw new LuaError(`bad argument #1 (stream expected, got ${tostr(s)})`);
    if (a === undefined) return f(s, s.f, s.n - 1);
    if (typeof a !== 'number') { b = a.get('to'); a = a.get('from'); } else if (b === undefined) b = s.n - 1;
    a = index(a);
    b = index(b);
    if (b < 0) { b += s.n; if (a < 0) a += s.n; }
    return a >= 0 && b < s.n ? f(s, a, b) : beyond();
  };
}
const side = (s, k) => s instanceof BarStream ? s.part(k) : s;
function sum(s, a, b) { let x = 0; for (let i = a; i <= b; i++) x += s.at(i); return x; }
const mean = (s, a, b) => sum(s, a, b) / (b - a + 1);
function squares(s, a, b) { const m = mean(s, a, b); let x = 0; for (let i = a; i <= b; i++) { const d = s.at(i) - m; x += d * d; } return x; }
function line(s, a, b) {      // y = p x + q through the values, x = 1 at a
  const n = b - a + 1;
  let sx = 0, sy = 0, sxy = 0, sxx = 0;
  for (let i = 1; i <= n; i++) { const y = s.at(a + i - 1); sx += i; sy += y; sxy += i * y; sxx += i * i; }
  const p = n > 1 ? (n * sxy - sx * sy) / (n * sxx - sx * sx) : 0;
  return [p, (sy - p * sx) / n];
}
function extreme(s, a, b, up) { let at = -1, best = NaN; for (let i = a; i <= b; i++) { const x = s.at(i); if (x === x && (at < 0 || (up ? x >= best : x <= best))) { best = x; at = i; } } return [best, at]; }
const deviation = (s, a, b) => Math.sqrt(squares(s, a, b) / (b - a + 1));
const MATHEX = {
  sum: span((s, a, b) => sum(s, a, b)), avg: span((s, a, b) => mean(s, a, b)), stdev: span((s, a, b) => deviation(s, a, b)), devsq: span((s, a, b) => squares(s, a, b)),
  meandev: span((s, a, b) => { const m = mean(s, a, b); let x = 0; for (let i = a; i <= b; i++) x += Math.abs(s.at(i) - m); return x / (b - a + 1); }),
  lwma: span((s, a, b) => { let x = 0, w = 0; for (let i = a, k = 1; i <= b; i++, k++) { x += s.at(i) * k; w += k; } return x / w; }),
  geomean: span((s, a, b) => { let x = 0; for (let i = a; i <= b; i++) x += Math.log(s.at(i)); return Math.exp(x / (b - a + 1)); }),
  max: span((s, a, b) => { const r = extreme(side(s, 'high'), a, b, true); return new Ret([r[0], r[1]]); }), min: span((s, a, b) => { const r = extreme(side(s, 'low'), a, b, false); return new Ret([r[0], r[1]]); }),
  minmax: span((s, a, b) => { const l = extreme(side(s, 'low'), a, b, false), h = extreme(side(s, 'high'), a, b, true); return new Ret([l[0], h[0], l[1], h[1]]); }),
  lreg: span((s, a, b) => { const [p, q] = line(s, a, b); return p * (b - a + 1) + q; }), lregSlope: span((s, a, b) => line(s, a, b)[0]),
  regChannel: span((s, a, b) => { const [p, q] = line(s, a, b); let x = 0, raff = 0; for (let i = a; i <= b; i++) { const d = s.at(i) - p * (i - a + 1) - q; x += d * d; raff = Math.max(raff, Math.abs(d)); } return new Ret([p, q, Math.sqrt(x / (b - a + 1)), raff]); }),
  median_s: span((s, a, b) => { const x = []; for (let i = a; i <= b; i++) x.push(s.at(i)); x.sort((p, q) => p - q); const m = x.length >> 1; return x.length % 2 ? x[m] : (x[m - 1] + x[m]) / 2; }),
  correl(x, y, a, b, c, d) { a = index(a); b = index(b); if (c === undefined) c = a; if (d === undefined) d = c + b - a; const mx = mean(x, a, b), my = mean(y, c, d); let p = 0, q = 0, r = 0; for (let i = a, j = c; i <= b; i++, j++) { const u = x.at(i) - mx, w = y.at(j) - my; p += u * w; q += u * u; r += w * w; } return p / Math.sqrt(q * r); },
  covar(x, y, a, b, c, d) { a = index(a); b = index(b); if (c === undefined) c = a; if (d === undefined) d = c + b - a; const mx = mean(x, a, b), my = mean(y, c, d); let p = 0; for (let i = a, j = c; i <= b; i++, j++) p += (x.at(i) - mx) * (y.at(j) - my); return p / (b - a + 1); },
};
MATHEX.max2 = MATHEX.max;
MATHEX.min2 = MATHEX.min;

module.exports = { Texts, closed, newYork, ole, local, utcOf, frame, frameSeconds, candle, Bars, Stream, BarStream, Ticks, Out, Candles, MATHEX, sum, mean, extreme, deviation, line, side };
