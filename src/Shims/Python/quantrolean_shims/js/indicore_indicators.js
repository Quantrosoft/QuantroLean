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
// Parameters and indicators of the Indicore platform: the ones its users wrote in Lua, and the ones that came with it, written here from
// their usual definitions (OWN, at the end).

const { Host, LuaError, Ret, tostr } = require('./lua.js');
const S = require('./indicore_streams.js');

const none = () => {};

/** a value as a parameter holds it: a number for one written as text, whole where the parameter is (Hull's average asks for sqrt(20) bars) */
function fitting(p, v) {
  if (p.type !== 'integer' && p.type !== 'double') return v;
  if (typeof v === 'string' && v.trim() !== '' && Number.isFinite(+v)) v = +v;
  return p.type === 'integer' && typeof v === 'number' ? Math.trunc(v) : v;
}
class Params extends Host {
  constructor() { super(); this.kind = 'parameters'; this.items = []; this.by = new Map(); }
  add(id, type, name, value, min, max) { const p = { id, type, name, value, first: value, min, max, choices: [], flag: 0 }; this.items.push(p); this.by.set(id, p); }
  get(k) { const p = this.by.get(k); return p === undefined ? undefined : p.value; }
  set(k, v) { const p = this.by.get(k); if (p === undefined) this.add(k, typeof v, k, v); else p.value = fitting(p, v); }
  copy() { const q = new Params(); for (const p of this.items) { const c = { ...p, choices: p.choices }; q.items.push(c); q.by.set(c.id, c); } q.custom = this.custom; return q; }
}
const adder = (type, basis) => (s, id, name, about, value, min, max) => { s.add(id, type, name, value === undefined ? basis : value, min, max); };
const chooser = (s, id, name, about, value) => { const p = s.by.get(id); if (p !== undefined) p.choices.push(value); };
const getter = (s, id) => s.get(id);      // programs ask for parameters they never declared, and set them: no error
const setter = (s, id, v) => { s.set(id, v); };
Params.prototype.L = {
  __proto__: null, addGroup: none, addInteger: adder('integer', 0), addDouble: adder('double', 0), addBoolean: adder('boolean', false), addString: adder('string', ''), addFile: adder('string', ''), addColor: adder('color', 0), addDate: adder('date', 0),
  addStringAlternative: chooser, addIntegerAlternative: chooser, addDoubleAlternative: chooser, setFlag: (s, id, f) => { const p = s.by.get(id); if (p !== undefined) p.flag |= f; },
  getInteger: getter, getDouble: getter, getBoolean: getter, getString: getter, getFile: getter, getColor: getter, getDate: getter, setInteger: setter, setDouble: setter, setBoolean: setter, setString: setter, setColor: setter, setFile: setter, setDate: setter,
  getCustomParameters: (s, id) => s.custom === undefined ? undefined : s.custom(s.get(id)), size: s => s.items.length, count: s => s.items.length,
};

/** what a strategy or an indicator holds of an indicator: its outputs, and update() */
class Instance extends Host {
  constructor(world, profile, source, params) {
    super();
    Object.assign(this, { kind: 'instance', world, profile, source, params, outs: [], inner: [], byId: new Map(), candles: [], texts: [], done: 0, seen: -1, seenQuote: -1, version: 0, title: profile.id, busy: false, direct: false });
    for (const o of source.written()) o.readers.push(this);
  }
  register(out, inner) { out.owner = this; (inner ? this.inner : this.outs).push(out); if (!inner) this.byId.set(out.id, out); out.fit(this.source.n); return out; }
  get(k) {
    if (k === 'DATA') return this.outs[0] || this.candles[0];
    if (k === 'parameters') return this.params;
    return typeof k === 'string' ? this.byId.get(k) : undefined;
  }
  stream(i) { const out = this.outs[i]; if (out === undefined) throw new LuaError(`indicator ${this.profile.id} has no stream ${tostr(i)}`); return out; }
  /** from the last bar it knows, or the first one whose source has changed; a wish for all of it (UpdateAll) would only give the same */
  update() {
    const src = this.source, n = src.n;
    if (this.busy || this.seen === src.version && this.seenQuote === this.world.quotes && this.done === n) return;
    this.busy = true;
    this.version++;
    for (const o of this.outs) o.fit(n);
    for (const o of this.inner) o.fit(n);
    const from = Math.max(0, this.done - 1), mode = this.done === 0 ? UPDATE.All : UPDATE.Last;
    if (this.direct) for (const o of this.outs) o.changed(from);
    try { for (let p = from; p < n; p++) this.step(p, mode); } finally { this.busy = false; }
    this.done = Math.min(n, this.again === undefined ? n : this.again + 1);
    this.again = undefined;
    this.seen = src.version;
    this.seenQuote = this.world.quotes;
  }
}
Instance.prototype.L = {
  __proto__: null, update: s => { s.update(); }, getStream: (s, i) => s.stream(i), getStreamCount: s => s.outs.length, getCandleOutput: (s, i) => s.candles[i], getCandleOutputsCount: s => s.candles.length,
  getTextOutput: (s, i) => s.texts[i], getTextOutputCount: s => s.texts.length, name: s => s.title, profile: s => s.profile, setPrecision: none,
};
const UPDATE = { New: 1, Last: 0, All: 2 };

/** `instance` inside the program of an indicator */
class Inside extends Host {
  constructor(owner) { super(); this.kind = 'instance'; this.owner = owner; this.own = new Map(); }
  get(k) { return k === 'source' ? this.owner.profile.view ? undefined : this.owner.source : k === 'parameters' ? this.owner.params : this.own.has(k) ? this.own.get(k) : this.owner.get(k); }
  set(k, v) { this.own.set(k, v); }
}
Inside.prototype.L = {
  __proto__: null, name: (s, t) => { if (t !== undefined) s.owner.title = tostr(t); return s.owner.title; },
  addStream: (s, id, type, name, label, color, first, extent) => { const o = s.owner.register(new S.Out(s.owner.source, id, first, extent), false); if (color !== undefined) o.base = color; return o; },
  addInternalStream: (s, first, extent) => s.owner.register(new S.Out(s.owner.source, '', first, extent), true),
  addCopyStream: (s, id, type, name, label, color, from) => { s.owner.outs.push(from); s.owner.byId.set(id, from); return from; },
  createTextOutput: (s, label, id, font, size, h, v, color, extent) => { const t = s.owner.register(new S.Texts(s.owner.source, id, extent), true); if (color !== undefined) t.base = color; s.owner.texts.push(t); return t; },
  createCandleGroup: (s, label, id, o, h, l, c, v) => { const g = new S.Candles(id, o, h, l, c, v); s.owner.candles.push(g); if (!s.owner.byId.has(id)) s.owner.byId.set(id, g); return g; },
  updateFrom: (s, p) => { const i = s.owner; if (i.busy) i.again = Math.max(0, p); else { i.done = Math.min(i.done, Math.max(0, p) + 1); i.seen = -1; } },
  createChannelGroup: none, createFromToBarGroup: none, setLabelColor: none, ownerDrawn: none,
  initView: (s, instrument, digits, pip, bid) => { const b = s.owner.source.bars; Object.assign(b.market, { instrument: tostr(instrument), digits, pip }); b.bid = bid !== false; },
  addViewBar: (s, date) => { const i = s.owner, b = i.source.bars; b.t.push(date); for (const a of [b.o, b.h, b.l, b.c, b.v]) a.push(0); b.version++; for (const o of [...i.outs, ...i.inner]) o.fit(b.t.length); },
  drawOnMainChart: none,
  getStream: (s, i) => s.owner.stream(i), getStreamCount: s => s.owner.outs.length,
};

class Written extends Instance {      // an indicator in Lua
  constructor(world, profile, source, params) {
    super(world, profile, source, params);
    const env = this.env = world.environment(this, profile.chunk.text);
    env.set('instance', new Inside(this));
    env.set('profile', profile);
    profile.chunk(env);
    const prepare = env.get('Prepare');
    if (typeof prepare === 'function') prepare(false);
    const f = env.get('Update');
    this.step = typeof f === 'function' ? f : none;
    this.f = this.outs.length ? this.outs[0].f : source.f;
  }
  told(...a) { const f = this.env.get('AsyncOperationFinished'); if (typeof f === 'function') f(...a); }
}

class Own extends Instance {      // an indicator of the platform
  constructor(world, profile, source, params) {
    super(world, profile, source, params);
    this.direct = true;      // it writes into its outputs itself
    this.step = OWN[profile.id].make(this, source, params.items.map(p => p.value));
  }
  out(id, first, extent) { return this.register(new S.Out(this.source, id, first, extent), false); }
  text(id) { const t = this.register(new S.Texts(this.source, id, 0), true); this.byId.set(id, t); this.texts.push(t); return t; }
}

class Profile extends Host {
  constructor(world, id, text) {
    super();
    Object.assign(this, { kind: 'profile', world, id, title: id, needs: 'tick', first: new Params() });
    const own = OWN[id];
    if (text === undefined) { this.needs = own.bar ? 'bar' : 'tick'; for (const [k, v, type] of own.params) this.first.add(k, type || (typeof v === 'string' ? 'string' : 'integer'), k, v); return; }
    this.chunk = text;
    const env = world.environment(null), me = new Description(this);
    env.set('indicator', me);
    env.set('profile', this);
    text(env);
    const init = env.get('Init');
    if (typeof init !== 'function') throw new LuaError(`${id} has no Init`);
    init();
  }
  make(source, params) {
    if (this.view) source = new S.Bars({ instrument: '', pip: 1, digits: 5, weekend: false }, 'm1', true).stream;      // it lays its own bars, whatever it is given
    if (source instanceof Instance) source = source.get('DATA');
    if (!(source instanceof S.Stream)) throw new LuaError(`indicator ${this.id}: the source must be a stream, not ${tostr(source)}`);
    if (source instanceof S.Ticks) source.keep();
    if (this.needs === 'bar' && !(source instanceof S.BarStream) && !(source instanceof S.Ticks)) throw new LuaError(`indicator ${this.id} needs bars as its source`);
    if (this.needs === 'tick' && source instanceof S.BarStream) source = source.part('close');
    return this.chunk === undefined ? new Own(this.world, this, source, params) : new Written(this.world, this, source, params);
  }
}
Profile.prototype.L = {
  __proto__: null, id: s => s.id, name: s => s.title, description: s => s.title, parameters: s => s.first.copy(), requiredSource: s => s.needs === 'bar' ? 2 : 1, type: () => 1, createInstance: (s, source, params) => s.make(source, params instanceof Params ? params : s.first.copy()),
  tag: () => undefined, profileType: () => 1, profileLanguage: () => 1,
};

/** `indicator` (or `strategy`) inside Init() */
class Description extends Host { constructor(profile) { super(); this.kind = 'indicator'; this.profile = profile; this.tags = {}; } get(k) { return k === 'parameters' ? this.profile.first : undefined; } }
Description.prototype.L = {
  __proto__: null, name: (s, t) => { s.profile.title = tostr(t); }, description: none, type: (s, k) => { s.profile.view = k === 3; }, requiredSource: (s, k) => { s.profile.needs = k === 2 ? 'bar' : 'tick'; }, setTag: (s, k, v) => { s.tags[tostr(k)] = v; }, replaceSource: none, path: () => '',
};

// ------------------------------------------------------------------------------------------------ the platform's own indicators
const top = (s, p, n) => { let m = -Infinity; for (let i = p - n + 1; i <= p; i++) { const x = s.at(i); if (!(x <= m)) m = x; } return m; };
const low = (s, p, n) => { let m = Infinity; for (let i = p - n + 1; i <= p; i++) { const x = s.at(i); if (!(x >= m)) m = x; } return m; };
const avg = (s, p, n) => S.mean(s, p - n + 1, p);
const over = (a, p, n) => { let x = 0; for (let i = p - n + 1; i <= p; i++) x += a[i]; return x / n; };
/** one value after another, smoothed: k = 2 / (n + 1); the first value starts it */
const smooth = (a, p, x, k) => { const q = p > 0 ? a[p - 1] : NaN; a[p] = q === q && q !== undefined ? q + k * (x - q) : x; return a[p]; };
/** Wilder's average: the mean of the first n values from `first`, then a step of 1 / n */
function wilder(n, first) { const raw = [], out = []; return (p, x) => { raw[p] = x; out[p] = p < first + n - 1 ? NaN : p === first + n - 1 ? over(raw, p, n) : out[p - 1] + (x - out[p - 1]) / n; return out[p]; }; }
const range = (h, l, c, p) => Math.max(h.at(p) - l.at(p), Math.abs(h.at(p) - c.at(p - 1)), Math.abs(l.at(p) - c.at(p - 1)));
const parts = s => ['open', 'high', 'low', 'close'].map(k => s.part(k));
const put = (o, p, x) => { if (p >= o.f) o.put(p, x); };
const average = (id, value) => ({ params: [['N', 7]], make(self, s, [n]) { const o = self.out(id, s.f + n - 1); return p => { if (p >= o.f) o.v[p] = value(s, p, n); }; } });

function directional(self, s, n) {      // +DI and -DI by Wilder
  const [, h, l, c] = parts(s), up = wilder(n, s.f + 1), dn = wilder(n, s.f + 1), tr = wilder(n, s.f + 1);
  return p => {
    if (p < s.f + 1) return null;
    const a = h.at(p) - h.at(p - 1), b = l.at(p - 1) - l.at(p), t = tr(p, range(h, l, c, p)), u = up(p, a > b && a > 0 ? a : 0), d = dn(p, b > a && b > 0 ? b : 0);
    return [t > 0 ? 100 * u / t : 0, t > 0 ? 100 * d / t : 0];
  };
}
function stochastic(self, s, k, slow, d, kindK, kindD) {
  const [, h, l, c] = parts(s), first = s.f + k - 1, K = self.out('K', first + slow - 1), D = self.out('D', first + slow + d - 2), num = [], den = [], raw = [], eK = [], eD = [];
  return p => {
    if (p < first) return;
    const a = low(l, p, k), b = top(h, p, k);
    num[p] = c.at(p) - a; den[p] = b - a;
    raw[p] = b > a ? 100 * num[p] / den[p] : p > first ? raw[p - 1] : 50;
    const x = kindK === 'EMA' ? smooth(eK, p, raw[p], 2 / (slow + 1)) : p < K.f ? NaN : kindK === 'MT' ? (y => y > 0 ? 100 * over(num, p, slow) / y : 100)(over(den, p, slow)) : over(raw, p, slow);
    put(K, p, x);
    if (p < K.f) return;
    const y = kindD === 'EMA' ? smooth(eD, p, x, 2 / (d + 1)) : NaN;
    put(D, p, kindD === 'EMA' ? y : p < D.f ? NaN : over(K.v, p, d));
  };
}
function levels(mode, o, h, l, c) {      // P, R1..R4, S1..S4 of the day before
  const w = h - l, p = mode === 'Woodie' ? (h + l + 2 * c) / 4 : (h + l + c) / 3, r = [1, 2, 3, 4];
  const f = { Camarilla: i => c + w * 1.1 / [12, 6, 4, 2][i - 1], Fibonacci: i => p + w * [0.382, 0.618, 1, 1.618][i - 1], FibonacciR: i => p + w * [0.236, 0.382, 0.5, 0.618][i - 1] }[mode];
  const g = { Camarilla: i => c - w * 1.1 / [12, 6, 4, 2][i - 1], Fibonacci: i => p - w * [0.382, 0.618, 1, 1.618][i - 1], FibonacciR: i => p - w * [0.236, 0.382, 0.5, 0.618][i - 1] }[mode];
  if (f) return [p, ...r.map(f), ...r.map(g)];
  return [p, 2 * p - l, p + w, mode === 'Floor' ? h + 2 * (p - l) : 2 * p + h - 2 * l, 3 * p + h - 3 * l, 2 * p - h, p - w, mode === 'Floor' ? l - 2 * (h - p) : 2 * p - 2 * h + l, 3 * p - 3 * h + l];
}

const OWN = {
  __proto__: null,
  MVA: average('MVA', avg), LWMA: average('LWMA', (s, p, n) => { let x = 0; for (let k = 1; k <= n; k++) x += k * s.at(p - n + k); return x * 2 / (n * (n + 1)); }),
  REGRESSION: average('REGRESSION', (s, p, n) => { const [a, b] = S.line(s, p - n + 1, p); return a * n + b; }),
  EMA: { params: [['N', 7]], make(self, s, [n]) { const o = self.out('EMA', s.f + n - 1), e = [], k = 2 / (n + 1); return p => { smooth(e, p, s.at(p), k); put(o, p, e[p]); }; } },
  WMA: { params: [['N', 7]], make(self, s, [n]) { const o = self.out('WMA', s.f + n - 1), f = wilder(n, s.f); return p => { if (p >= s.f) put(o, p, f(p, s.at(p))); }; } },
  SMMA: { params: [['N', 7]], make(self, s, [n]) { const o = self.out('SMMA', s.f + n - 1), f = wilder(n, s.f); return p => { if (p >= s.f) put(o, p, f(p, s.at(p))); }; } },
  TMA: { params: [['N', 7]], make(self, s, [n]) { const a = Math.ceil((n + 1) / 2), b = n + 1 - a, o = self.out('TMA', s.f + n - 1), m = []; return p => { if (p < s.f + a - 1) return; m[p] = avg(s, p, a); if (p >= o.f) o.v[p] = over(m, p, b); }; } },
  KAMA: {
    params: [['N', 10]], make(self, s, [n]) {
      const o = self.out('KAMA', s.f + n), e = [];
      return p => {
        if (p < s.f + n) { e[p] = s.at(p); return; }
        let way = 0;
        for (let i = p - n + 1; i <= p; i++) way += Math.abs(s.at(i) - s.at(i - 1));
        const r = way > 0 ? Math.abs(s.at(p) - s.at(p - n)) / way : 0, k = r * (2 / 3 - 2 / 31) + 2 / 31;
        smooth(e, p, s.at(p), k * k);
        put(o, p, e[p]);
      };
    },
  },
  RSI: {
    params: [['N', 14]], make(self, s, [n]) {
      const o = self.out('RSI', s.f + n), up = wilder(n, s.f + 1), dn = wilder(n, s.f + 1);
      return p => { if (p < s.f + 1) return; const d = s.at(p) - s.at(p - 1), a = up(p, Math.max(d, 0)), b = dn(p, Math.max(-d, 0)); put(o, p, a + b > 0 ? 100 * a / (a + b) : 50); };
    },
  },
  ROC: { params: [['N', 14]], make(self, s, [n]) { const o = self.out('ROC', s.f + n); return p => { if (p >= o.f) { const q = s.at(p - n); o.v[p] = 100 * (s.at(p) - q) / q; } }; } },
  KRI: { params: [['N', 14]], make(self, s, [n]) { const o = self.out('KRI', s.f + n - 1); return p => { if (p >= o.f) { const m = avg(s, p, n); o.v[p] = 100 * (s.at(p) - m) / m; } }; } },
  TSI: {
    params: [['N1', 25], ['N2', 13]], make(self, s, [a, b]) {
      const o = self.out('TSI', s.f + a + b - 1), e = [[], [], [], []];
      return p => { if (p < s.f + 1) return; const m = s.at(p) - s.at(p - 1), x = smooth(e[1], p, smooth(e[0], p, m, 2 / (a + 1)), 2 / (b + 1)), y = smooth(e[3], p, smooth(e[2], p, Math.abs(m), 2 / (a + 1)), 2 / (b + 1)); put(o, p, y > 0 ? 100 * x / y : 0); };
    },
  },
  MACD: {
    params: [['SN', 12], ['LN', 26], ['IN', 9]], make(self, s, [a, b, c]) {
      const M = self.out('MACD', s.f + Math.max(a, b) - 1), G = self.out('SIGNAL', M.f + c - 1), H = self.out('HISTOGRAM', G.f), x = [], y = [];
      return p => { const m = smooth(x, p, s.at(p), 2 / (a + 1)) - smooth(y, p, s.at(p), 2 / (b + 1)); put(M, p, m); if (p >= G.f) { G.v[p] = over(M.v, p, c); H.v[p] = m - G.v[p]; } };
    },
  },
  BB: { params: [['N', 20], ['Dev', 2, 'double']], make(self, s, [n, d]) { const T = self.out('TL', s.f + n - 1), B = self.out('BL', T.f), A = self.out('AL', T.f); return p => { if (p < T.f) return; const m = avg(s, p, n), w = d * S.deviation(s, p - n + 1, p); T.v[p] = m + w; B.v[p] = m - w; A.v[p] = m; }; } },
  ATR: { bar: true, params: [['N', 14]], make(self, s, [n]) { const [, h, l, c] = parts(s), o = self.out('ATR', s.f + n), t = []; return p => { if (p < s.f + 1) return; t[p] = range(h, l, c, p); if (p >= o.f) o.v[p] = over(t, p, n); }; } },
  CCI: {
    bar: true, params: [['N', 14]], make(self, s, [n]) {
      const t = s.part('typical'), o = self.out('CCI', s.f + n - 1);
      return p => { if (p < o.f) return; const m = avg(t, p, n); let d = 0; for (let i = p - n + 1; i <= p; i++) d += Math.abs(t.at(i) - m); o.v[p] = d > 0 ? (t.at(p) - m) / (0.015 * d / n) : 0; };
    },
  },
  RLW: { bar: true, params: [['N', 14]], make(self, s, [n]) { const [, h, l, c] = parts(s), o = self.out('RLW', s.f + n - 1); return p => { if (p < o.f) return; const a = top(h, p, n), b = low(l, p, n); o.v[p] = a > b ? -100 * (a - c.at(p)) / (a - b) : -50; }; } },
  STOCHASTIC: { bar: true, params: [['K', 5], ['SD', 3], ['D', 3], ['MVAT_K', 'MVA'], ['MVAT_D', 'MVA']], make: (self, s, v) => stochastic(self, s, ...v) },
  SSD: { bar: true, params: [['K', 5], ['SD', 3], ['D', 3]], make: (self, s, [k, a, d]) => stochastic(self, s, k, a, d, 'MVA', 'MVA') },
  SFK: { bar: true, params: [['K', 5], ['D', 3]], make: (self, s, [k, d]) => stochastic(self, s, k, 1, d, 'MVA', 'MVA') },
  DMI: { bar: true, params: [['N', 14]], make(self, s, [n]) { const P = self.out('DIP', s.f + n), M = self.out('DIM', P.f), f = directional(self, s, n); return p => { const r = f(p); if (r !== null) { put(P, p, r[0]); put(M, p, r[1]); } }; } },
  ADX: {
    bar: true, params: [['N', 14]], make(self, s, [n]) {
      const o = self.out('ADX', s.f + 2 * n - 1), f = directional(self, s, n), a = wilder(n, s.f + n);
      return p => { const r = f(p); if (r === null || p < s.f + n) return; const t = r[0] + r[1]; put(o, p, a(p, t > 0 ? 100 * Math.abs(r[0] - r[1]) / t : 0)); };
    },
  },
  AROON: {
    bar: true, params: [['N', 25]], make(self, s, [n]) {
      const [, h, l] = parts(s), U = self.out('UP', s.f + n), D = self.out('DOWN', U.f);
      return p => { if (p < U.f) return; U.v[p] = 100 * (n - (p - S.extreme(h, p - n, p, true)[1])) / n; D.v[p] = 100 * (n - (p - S.extreme(l, p - n, p, false)[1])) / n; };
    },
  },
  SAR: {      // UP holds the points above the prices (the way is down), DN the ones below
    bar: true, params: [['Step', 0.02, 'double'], ['Max', 0.2, 'double']], make(self, s, [step, max]) {
      const [, h, l] = parts(s), U = self.out('UP', s.f + 1), D = self.out('DN', U.f), up = [], sar = [], best = [], k = [];
      return p => {
        if (p <= s.f) return;
        if (p === s.f + 1) { up[p] = h.at(p) + l.at(p) >= h.at(p - 1) + l.at(p - 1); sar[p] = up[p] ? Math.min(l.at(p), l.at(p - 1)) : Math.max(h.at(p), h.at(p - 1)); best[p] = up[p] ? Math.max(h.at(p), h.at(p - 1)) : Math.min(l.at(p), l.at(p - 1)); k[p] = step; } else {
          const u = up[p - 1];
          let x = sar[p - 1] + k[p - 1] * (best[p - 1] - sar[p - 1]);
          x = u ? Math.min(x, l.at(p - 1), l.at(p - 2)) : Math.max(x, h.at(p - 1), h.at(p - 2));
          if (u ? l.at(p) < x : h.at(p) > x) { up[p] = !u; sar[p] = best[p - 1]; best[p] = u ? l.at(p) : h.at(p); k[p] = step; } else {
            const more = u ? h.at(p) > best[p - 1] : l.at(p) < best[p - 1];
            up[p] = u; sar[p] = x; best[p] = more ? u ? h.at(p) : l.at(p) : best[p - 1]; k[p] = more ? Math.min(max, k[p - 1] + step) : k[p - 1];
          }
        }
        U.v[p] = up[p] ? NaN : sar[p];
        D.v[p] = up[p] ? sar[p] : NaN;
      };
    },
  },
  ICH: {
    bar: true, params: [['X', 9], ['Y', 26], ['Z', 52]], make(self, s, [x, y, z]) {
      const [, h, l, c] = parts(s), mid = (p, n) => (top(h, p, n) + low(l, p, n)) / 2, T = self.out('SL', s.f + x - 1), K = self.out('TL', s.f + y - 1), C = self.out('CS', s.f, -y), A = self.out('SA', K.f + y, y), B = self.out('SB', s.f + z - 1 + y, y);
      self.byId.set('DL', C);
      return p => {
        if (p >= s.f + y) C.put(p - y, c.at(p));
        if (p >= T.f) T.v[p] = mid(p, x);
        if (p >= K.f) { K.v[p] = mid(p, y); A.put(p + y, (T.v[p] + K.v[p]) / 2); }
        if (p >= s.f + z - 1) B.put(p + y, mid(p, z));
      };
    },
  },
  HA: {
    bar: true, params: [], make(self, s) {
      const [o, h, l, c] = parts(s), [O, H, L, C] = ['open', 'high', 'low', 'close'].map(k => self.out(k, s.f));
      self.candles.push(new S.Candles('HA', O, H, L, C));
      return p => { if (p < s.f) return; C.v[p] = (o.at(p) + h.at(p) + l.at(p) + c.at(p)) / 4; O.v[p] = p === s.f ? (o.at(p) + c.at(p)) / 2 : (O.v[p - 1] + C.v[p - 1]) / 2; H.v[p] = Math.max(h.at(p), O.v[p], C.v[p]); L.v[p] = Math.min(l.at(p), O.v[p], C.v[p]); };
    },
  },
  EWO: { bar: true, params: [['Fast', 5], ['Slow', 35]], make(self, s, [a, b]) { const m = s.part('median'), o = self.out('EWO', s.f + Math.max(a, b) - 1); return p => { if (p >= o.f) o.v[p] = avg(m, p, a) - avg(m, p, b); }; } },
  TRENDSTOP: {      // the lowest low (highest high) of the last bars, which only follows the way until a close (or the bar) crosses it
    bar: true, params: [['N', 14], ['Mode', 'Close']], make(self, s, [n, mode]) {
      const [, h, l, c] = parts(s), o = self.out('TRENDSTOP', s.f + n), up = [], close = mode === 'Close' || mode === 'C' || mode === undefined;
      return p => {
        if (p < o.f) return;
        const a = low(l, p - 1, n), b = top(h, p - 1, n);
        if (p === o.f) { up[p] = c.at(p) >= (a + b) / 2; o.v[p] = up[p] ? a : b; return; }
        const u = up[p - 1], x = u ? Math.max(o.v[p - 1], a) : Math.min(o.v[p - 1], b);
        up[p] = u ? (close ? c : l).at(p) >= x : (close ? c : h).at(p) > x;
        o.v[p] = up[p] === u ? x : up[p] ? a : b;
      };
    },
  },
  FRACTAL: {      // a label at a high above the two on either side of it, and at a low below them
    labels: true, bar: true, params: [], make(self, s) {
      const [, h, l] = parts(s), up = self.text('Up'), dn = self.text('Dn'), L = up.L, sides = [-2, -1, 1, 2];
      return p => {
        const q = p - 2;
        if (q < s.f + 2) return;
        if (sides.every(k => h.at(q) > h.at(q + k))) L.set(up, q, h.at(q), 'up'); else L.setNoData(up, q);
        if (sides.every(k => l.at(q) < l.at(q + k))) L.set(dn, q, l.at(q), 'down'); else L.setNoData(dn, q);
      };
    },
  },
  PIVOT: {
    bar: true, params: [['BS', 'D1'], ['CalcMode', 'Pivot'], ['ShowMode', 'HIST']], make(self, s, [tf, mode]) {
      const days = s.bars.market.series(tf, s.bars.bid).bars, outs = ['P', 'R1', 'R2', 'R3', 'R4', 'S1', 'S2', 'S3', 'S4'].map(k => self.out(k, s.f));
      let at = 0;
      return p => {
        const t = days.t, d = s.date(p) + 1e-6;
        if (!(at < t.length && t[at] <= d)) at = 0;
        if (at === 0) { let a = 0, b = t.length; while (a < b) { const m = (a + b) >> 1; if (t[m] <= d) a = m + 1; else b = m; } at = a - 1; }
        while (at + 1 < t.length && t[at + 1] <= d) at++;
        if (at < 1) { at = 0; return; }
        const v = levels(mode, days.o[at - 1], days.h[at - 1], days.l[at - 1], days.c[at - 1]);
        for (let i = 0; i < outs.length; i++) outs[i].v[p] = v[i];
      };
    },
  },
};

module.exports = { Params, fitting, Instance, Profile, Description, OWN, UPDATE, Ret };
