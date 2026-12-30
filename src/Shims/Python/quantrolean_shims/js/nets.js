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
// Small neural networks for strategy files: the part of three public packages that trading methods use - convnetjs (Vol, Net, Trainer),
// synaptic (Architect, Trainer, Network) and neataptic (architect, Network) - written from their public documentation, no code of theirs.
// With them gauss (Collection, Vector), which the same methods use on the forecasts.
//
// The weights start at random (the host's numbers, which repeat), so a net here is not the net its author trained: the method around it
// is the same, its forecasts are those of a net of the same size trained on the same candles.
// [LAYERS] fully connected layers (relu, tanh, sigmoid, none), a regression or softmax end, stochastic gradient steps with momentum, adagrad,
// windowgrad or adadelta. A convolution is told its size by `filters` and `sx`; one that has neither hands nothing on, and the layers
// after it have their own constants only.
// [ABSENT] a number that is not there - an input beyond the end of the list, a target an output was never given - is undefined, and what
// is counted with it is not a number, as in any JavaScript. Such a net is lost with its first step: every forecast after it is NaN, no
// comparison with it is true. With `mended` an absent input counts as zero and an output without a target has no error, which is what the
// author may have meant.
// [LOST] once the constants of the last layer are NaN nothing brings the net back: from there on it answers at once.
// [MEMORY] Architect.LSTM: layers of LSTM cells one after another, each fed by the one before it; the error runs back STEPS steps within a
// layer, to the layer below for the newest step. No connections beside that order, no dropout. A single number is a list of one.
// [DENSITY] gauss' density(percent) is told as a percentile subset of the values: here the middle that many percent, in order.

const STEPS = 12;
const NODE = {      // name -> [value, slope from the value]
  relu: [x => x > 0 ? x : 0, y => y > 0 ? 1 : 0], tanh: [Math.tanh, y => 1 - y * y], sigmoid: [x => 1 / (1 + Math.exp(-x)), y => y * (1 - y)], none: [x => x, () => 1],
};
const isList = x => Array.isArray(x) || ArrayBuffer.isView(x);
const list = x => isList(x) ? Array.from(x) : [x];

module.exports = (random, mended) => {
  const normal = s => s * Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());

  class Vol {      // width x height x depth numbers in w, their slopes in dw; an array is 1 x 1 x length
    constructor(sx, sy, depth, c) {
      if (isList(sx)) { this.sx = this.sy = 1; this.depth = sx.length; this.w = Array.from(sx); return; }
      [this.sx, this.sy, this.depth] = [sx, sy, depth];
      const n = sx * sy * depth || 0, s = Math.sqrt(1 / n);
      this.w = Array.from({ length: n }, () => c === undefined ? normal(s) : c);
    }
    get dw() { return this._dw ||= new Array(this.w.length).fill(0); }
    set dw(x) { this._dw = x; }
    _at(x, y, d) { return (this.sx * y + x) * this.depth + d; }
    get(x, y, d) { return this.w[this._at(x, y, d)]; }
    set(x, y, d, v) { this.w[this._at(x, y, d)] = v; }
    add(x, y, d, v) { this.w[this._at(x, y, d)] += v; }
    get_grad(x, y, d) { return this.dw[this._at(x, y, d)]; }
    set_grad(x, y, d, v) { this.dw[this._at(x, y, d)] = v; }
    cloneAndZero() { return new Vol(this.sx, this.sy, this.depth, 0); }
    clone() { const v = this.cloneAndZero(); v.w = this.w.slice(); return v; }
    setConst(a) { this.w.fill(a); }
    toJSON() { return { sx: this.sx, sy: this.sy, depth: this.depth, w: this.w.slice() }; }
    fromJSON(o) { [this.sx, this.sy, this.depth] = [o.sx, o.sy, o.depth]; this.w = Array.from(o.w); this._dw = undefined; }
  }

  class Dense {
    constructor(inputs, n, node) {
      Object.assign(this, { inputs, n, node: NODE[node] ? node : 'none', kinds: null, x: null });
      this.w = Float64Array.from({ length: inputs * n }, () => normal(Math.sqrt(1 / inputs)));
      this.b = new Float64Array(n);
      this.dw = new Float64Array(inputs * n); this.db = new Float64Array(n); this.y = new Float64Array(n);
    }
    become(node) { this.node = node; if (node === 'relu') this.b.fill(0.1); return this; }
    of(i) { return NODE[this.kinds ? this.kinds[i] : this.node]; }
    forward(x) {
      const { inputs, n, w, b, y } = this;
      if (mended && x.length < inputs) { const z = new Float64Array(inputs); for (let j = 0; j < x.length; j++) z[j] = x[j]; x = z; }
      for (let i = 0; i < n; i++) { let s = b[i]; for (let j = 0, k = i * inputs; j < inputs; j++) s += x[j] * w[k + j]; y[i] = this.of(i)[0](s); }
      this.x = x;
      return y;
    }
    backward(e) {
      const { inputs, n, w, x, y, dw, db } = this, back = new Float64Array(inputs);
      for (let i = 0; i < n; i++) {
        const d = e[i] * this.of(i)[1](y[i]);
        if (d === 0) continue;
        db[i] += d;
        for (let j = 0, k = i * inputs; j < inputs; j++) { back[j] += d * w[k + j]; dw[k + j] += d * x[j]; }
      }
      return back;
    }
  }

  class Net {
    constructor() { this.layers = []; this.lost = null; made.push(this); }
    makeLayers(defs) {
      if (!isList(defs) || defs.length < 2 || defs[0].type !== 'input') throw new Error('a net begins with an input layer and has at least two');
      this.defs = Array.from(defs, d => Object.assign({}, d)); this.layers = []; this.lost = null; this.end = undefined;
      const size = d => (d.out_sx || d.sx || 1) * (d.out_sy || d.sy || 1) * (d.out_depth === undefined ? d.depth : d.out_depth);
      let n = size(defs[0]);
      for (const d of Array.from(defs).slice(1)) {
        const end = d.type === 'regression' || d.type === 'softmax', many = d.type === 'softmax' ? d.num_classes : d.num_neurons;
        if (d.type === 'fc' || end) {
          if (d.activation === 'maxout' || d.drop_prob) throw new Error('no maxout and no dropout here');
          const l = new Dense(n, many, 'none');
          this.layers.push(!end && NODE[d.activation] ? l.become(d.activation) : l);
          n = many;
        } else if (d.type === 'conv' && d.filters === undefined && d.sx === undefined) n = 0; else if (NODE[d.type] && this.layers.length) this.layers[this.layers.length - 1].node = d.type; else throw new Error(`no layer ${d.type} here`);
        if (end) this.end = d.type;
      }
    }
    forward(v) {
      if (this.lost) return this.out = this.lost;
      let x = v && v.w || v;
      for (const l of this.layers) x = l.forward(x);
      const n = x.length, w = new Array(n);
      if (this.end === 'softmax') {
        let top = -Infinity, s = 0;
        for (let i = 0; i < n; i++) if (!(x[i] <= top)) top = x[i];
        for (let i = 0; i < n; i++) s += w[i] = Math.exp(x[i] - top);
        for (let i = 0; i < n; i++) w[i] /= s;
      } else for (let i = 0; i < n; i++) w[i] = x[i];
      const out = Object.create(Vol.prototype);
      out.sx = out.sy = 1; out.depth = n; out.w = w;
      if (w[0] !== w[0] && this.layers[this.layers.length - 1].b.every(Number.isNaN)) this.lost = out;      // [LOST]
      return this.out = out;
    }
    backward(y) {      // the error of the last forward, half the square of the distance; a number is the first output's, {dim, val} one output's
      if (this.lost) return NaN;
      const p = this.out.w, n = p.length, e = new Float64Array(n);
      let loss = 0;
      if (this.end === 'softmax') { for (let i = 0; i < n; i++) e[i] = p[i] - (i === y ? 1 : 0); loss = -Math.log(p[y]); } else if (isList(y)) {
        for (let i = 0; i < (mended ? Math.min(n, y.length) : n); i++) { e[i] = p[i] - y[i]; loss += 0.5 * e[i] * e[i]; }
      } else {
        const [i, v] = typeof y === 'number' ? [0, y] : [y.dim, y.val];
        if (i >= 0 && i < n) e[i] = p[i] - v;
        loss = 0.5 * (p[i] - v) ** 2;
      }
      let back = e;
      for (let i = this.layers.length - 1; i >= 0; i--) back = this.layers[i].backward(back);
      return loss;
    }
    getPrediction() { return this.out.w.indexOf(Math.max(...this.out.w)); }
    toJSON() { return { defs: this.defs, layers: this.layers.map(l => ({ w: Array.from(l.w), b: Array.from(l.b) })) }; }
    fromJSON(o) { this.makeLayers(o.defs); o.layers.forEach((l, i) => { this.layers[i].w.set(l.w); this.layers[i].b.set(l.b); }); }
  }

  class Trainer {
    constructor(net, o = {}) {
      Object.assign(this, { net, k: 0, sums: [], more: [], learning_rate: 0.01, l1_decay: 0, l2_decay: 0, batch_size: 1, method: 'sgd', momentum: 0.9, ro: 0.95, eps: 1e-6 });
      for (const n of Object.keys(o)) if (o[n] !== undefined) this[n] = o[n];
      if (!['sgd', 'adagrad', 'windowgrad', 'adadelta'].includes(this.method)) throw new Error(`no training method ${this.method} here`);
    }
    step(w, d, at, decay) {
      const { learning_rate: a, momentum: m, ro, eps, method, l1_decay: l1, l2_decay: l2, batch_size: batch } = this, s = this.sums[at] ||= new Float64Array(w.length), u = this.more[at] ||= new Float64Array(w.length);
      for (let i = 0; i < w.length; i++) {
        const g = d[i] / batch + (decay ? l2 * w[i] + l1 * Math.sign(w[i]) : 0);
        let move;
        if (method === 'sgd') { move = m * s[i] - a * g; s[i] = move; } else if (method === 'adagrad') { s[i] += g * g; move = -a * g / Math.sqrt(s[i] + eps); } else if (method === 'windowgrad') { s[i] = ro * s[i] + (1 - ro) * g * g; move = -a * g / Math.sqrt(s[i] + eps); } else {
          s[i] = ro * s[i] + (1 - ro) * g * g; move = -Math.sqrt((u[i] + eps) / (s[i] + eps)) * g; u[i] = ro * u[i] + (1 - ro) * move * move;
        }
        w[i] += move; d[i] = 0;
      }
    }
    train(x, y) {
      this.net.forward(x);
      const cost = this.net.backward(y);
      if (++this.k % this.batch_size === 0 && !this.net.lost) this.net.layers.forEach((l, i) => { this.step(l.w, l.dw, 2 * i, true); this.step(l.b, l.db, 2 * i + 1, false); });
      return { loss: cost, cost_loss: cost, l1_decay_loss: 0, l2_decay_loss: 0, softmax_loss: cost, fwd_time: 0, bwd_time: 0 };
    }
  }

  class Cells {      // one layer of LSTM cells; four rows of weights a cell: what goes in, the gates in, keep and out
    constructor(inputs, n) {
      this.inputs = inputs; this.n = n; this.m = inputs + n + 1;
      this.w = Float64Array.from({ length: 4 * n * this.m }, () => normal(0.1)); this.dw = new Float64Array(this.w.length);
      for (let i = 0; i < n; i++) this.w[(4 * i + 2) * this.m + this.m - 1] = 1;      // keeps at first
      this.clear();
    }
    clear() { this.c = new Float64Array(this.n); this.h = new Float64Array(this.n); this.past = []; }
    forward(x) {
      const { inputs, n, m, w } = this, z = new Float64Array(m), a = new Float64Array(4 * n), c = new Float64Array(n), h = new Float64Array(n);
      for (let j = 0; j < inputs; j++) z[j] = x[j];      // an absent one is NaN here
      z.set(this.h, inputs); z[m - 1] = 1;
      for (let r = 0; r < 4 * n; r++) { let s = 0; for (let j = 0, k = r * m; j < m; j++) s += w[k + j] * z[j]; a[r] = r % 4 === 0 ? Math.tanh(s) : 1 / (1 + Math.exp(-s)); }
      for (let i = 0; i < n; i++) { c[i] = a[4 * i + 2] * this.c[i] + a[4 * i + 1] * a[4 * i]; h[i] = a[4 * i + 3] * Math.tanh(c[i]); }
      this.past.push({ z, a, c, before: this.c });
      if (this.past.length > STEPS) this.past.shift();
      this.c = c; this.h = h;
      return h;
    }
    backward(e) {      // the error of the newest step through the steps kept; what goes back to the inputs is that of the newest step
      const { inputs, n, m, w, dw } = this;
      let dh = Float64Array.from(e), dc = new Float64Array(n), first = null;
      for (let t = this.past.length - 1; t >= 0; t--) {
        const { z, a, c, before } = this.past[t], back = new Float64Array(m), older = new Float64Array(n);
        for (let i = 0; i < n; i++) {
          const g = a[4 * i], go = a[4 * i + 1], keep = a[4 * i + 2], show = a[4 * i + 3], q = Math.tanh(c[i]), s = dc[i] + dh[i] * show * (1 - q * q);
          const d = [s * go * (1 - g * g), s * g * go * (1 - go), s * before[i] * keep * (1 - keep), dh[i] * q * show * (1 - show)];
          older[i] = s * keep;
          for (let r = 0; r < 4; r++) for (let j = 0, k = (4 * i + r) * m; j < m; j++) { back[j] += d[r] * w[k + j]; dw[k + j] += d[r] * z[j]; }
        }
        first ||= back.slice(0, inputs);
        dc = older; dh = back.slice(inputs, inputs + n);
      }
      return first;
    }
  }

  const made = [];      // every net of this chart, for state()
  let newest = null;      // the network made last, for a method that reads its own stored one before it ever wrote it
  class Memory {      // the network of synaptic and neataptic: activate, propagate, train; logistic outputs unless told otherwise
    constructor(sizes, memory) {
      this.sizes = sizes; this.memory = memory; this.input = sizes[0]; this.output = sizes[sizes.length - 1]; this.layers = [];
      for (let i = 1; i < sizes.length; i++) this.layers.push(memory && i < sizes.length - 1 ? new Cells(sizes[i - 1], sizes[i]) : new Dense(sizes[i - 1], sizes[i], 'sigmoid'));
      newest = this;
      if (made.length < 9) made.push(this);
    }
    get nodes() {      // the outputs are the last of them; only they take another squash
      const l = this.layers[this.layers.length - 1], from = this.sizes.slice(0, -1).reduce((a, b) => a + b, 0) - 0;
      return Array.from({ length: from + l.n }, (q, i) => i < from ? Object.freeze({}) : { get squash() { return l.kinds ? l.kinds[i - from] : l.node; }, set squash(f) { if (!NODE[f]) throw new Error('no such squash here'); (l.kinds ||= new Array(l.n).fill(l.node))[i - from] = f; }, get bias() { return l.b[i - from]; }, set bias(v) { l.b[i - from] = v; } });
    }
    activate(x) { let y = list(x); for (const l of this.layers) y = l.forward(y); this.y = y; return Array.from(y); }
    noTraceActivate(x) { return this.activate(x); }
    propagate(rate, a, b, c) {      // synaptic: (rate, target); neataptic: (rate, momentum, update, target)
      const want = list(c !== undefined ? c : b !== undefined ? b : a);
      let e = Float64Array.from(this.y, (v, i) => v - want[i]);
      for (let i = this.layers.length - 1; i >= 0; i--) e = this.layers[i].backward(e);
      for (const l of this.layers) for (const [w, d] of l.b ? [[l.w, l.dw], [l.b, l.db]] : [[l.w, l.dw]]) for (let i = 0; i < w.length; i++) { w[i] -= rate * Math.max(-5, Math.min(5, d[i])); d[i] = 0; }
    }
    clear() { for (const l of this.layers) if (l.clear) l.clear(); }
    reset() { Object.assign(this, new Memory(this.sizes, this.memory)); }
    train(set, o = {}) {      // passes over the set until its mean squared error is small enough
      const rate = isList(o.rate) ? o.rate[0] : typeof o.rate === 'number' ? o.rate : 0.3, most = o.iterations || 20000, enough = o.error === undefined ? 0.03 : o.error;
      let error = Infinity, k = 0;
      while (k < most && error > enough) {
        error = 0; k++;
        for (const s of o.shuffle ? Array.from(set, q => [random(), q]).sort((p, q) => p[0] - q[0]).map(q => q[1]) : set) {
          const y = this.activate(s.input), want = list(s.output);
          this.propagate(rate, want);
          if (o.clear) this.clear();
          error += y.reduce((q, v, i) => q + (v - want[i]) ** 2, 0) / y.length;
        }
        error /= set.length || 1;
        if (!Number.isFinite(error)) break;
      }
      return { error, iterations: k, time: 0 };
    }
    test(set) { let e = 0; for (const s of set) { const y = this.activate(s.input), want = list(s.output); e += y.reduce((q, v, i) => q + (v - want[i]) ** 2, 0) / y.length; } return { error: e / (set.length || 1), time: 0 }; }
    toJSON() { return { sizes: this.sizes, memory: this.memory, kinds: this.layers[this.layers.length - 1].kinds, weights: this.layers.map(l => [Array.from(l.w), l.b ? Array.from(l.b) : null]) }; }
    static fromJSON(o) { const n = new Memory(o.sizes, o.memory); o.weights.forEach(([w, b], i) => { n.layers[i].w.set(w); if (b) n.layers[i].b.set(b); }); n.layers[n.layers.length - 1].kinds = o.kinds || null; return n; }
    clone() { return Memory.fromJSON(this.toJSON()); }
  }
  const flat = a => a.filter(x => typeof x === 'number'), LSTM = function (...a) { return new Memory(flat(a), true); }, Perceptron = function (...a) { return new Memory(flat(a), false); };
  class Teacher {      // the values of the documentation's example where the caller gives none
    constructor(net) { this.network = net; }
    train(set, o) { return this.network.train(set, Object.assign({ rate: 0.1, iterations: 20000, error: 0.005 }, o)); }
    trainAsync(set, o) { return Promise.resolve(this.train(set, o)); }
    test(set) { return this.network.test(set); }
  }
  class Vector extends Array {
    mean() { return this.reduce((a, b) => a + b, 0) / this.length; }
    variance() { const m = this.mean(); return this.reduce((a, b) => a + (b - m) ** 2, 0) / this.length; }
    stdev() { return Math.sqrt(this.variance()); }
    density(percent) { const s = Array.from(this).sort((a, b) => a - b), cut = Math.floor(s.length * (1 - percent / 100) / 2); return Vector.from(s.slice(cut, s.length - cut)); }      // [DENSITY]
  }
  class Collection extends Array { toVector() { return Vector.from(this); } }
  const rest = what => class { constructor() { throw new Error(`no ${what} here`); } };

  return {
    convnetjs: { Vol, Net, Trainer, SGDTrainer: Trainer, randf: (a, b) => a + (b - a) * random(), randi: (a, b) => Math.floor(a + (b - a) * random()), randn: (m, s) => m + normal(s), REVISION: 'shim' },
    synaptic: { Architect: { LSTM, Perceptron }, Trainer: Object.assign(Teacher, { cost: { MSE: 'MSE', CROSS_ENTROPY: 'CROSS_ENTROPY', BINARY: 'BINARY' } }), Network: Memory, Neuron: rest('single neuron'), Layer: rest('single layer') },
    neataptic: { architect: { LSTM, Perceptron }, Network: Memory, methods: { activation: { LOGISTIC: 'sigmoid', TANH: 'tanh', IDENTITY: 'none', RELU: 'relu' }, cost: { MSE: 'MSE' }, mutation: {}, rate: {}, selection: {} }, Neat: rest('evolution') },
    gauss: { Collection, Vector },
    stored: () => newest && JSON.stringify(newest),
    // how many nets, the weights between the numbers and the forecast of the largest (0: its forecast is a constant it learns), how many ended NaN
    state: () => ({ made: made.length, weights: Math.max(0, ...made.map(n => n.layers.reduce((s, l) => s + l.w.length, 0))), lost: made.filter(n => n.layers.some(l => l.w.some(Number.isNaN) || l.b && l.b.some(Number.isNaN))).length }),
  };
};

module.exports.of = host => {      // the packages of one chart, from the host's repeating numbers
  if (host.netsOf !== host.context) {
    const random = host.context._random;
    for (let i = 0; i < (host.job.seed || 0) * 7919; i++) random();
    host.netsOf = host.context; host.nets = module.exports(random, host.job.nets === 'mended');
  }
  return host.nets;
};
