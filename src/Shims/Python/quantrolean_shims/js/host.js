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
// node --experimental-permission --allow-fs-read=... --allow-fs-write=<run folder> host.js <job.json>
//
// Runs one JavaScript strategy file on the charts of the job and writes what it did to job.out. The file runs in a context of
// its own: no process, no network and no disk; require() knows the modules of its repository that the job lists, the small
// packages of small.js and the platform's own modules. The time is that of the bars, random numbers repeat.

const fs = require('fs');
const path = require('path');
const vm = require('vm');
const small = require('./small.js');
const used = require('./used.js');

const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const platform = require(`./${job.platform}.js`);

class MissingModule extends Error { constructor(name) { super(`module ${name} is not available`); this.name = 'MissingModule'; } }

function column(file, n) {
  const b = fs.readFileSync(file);
  return new Float64Array(b.buffer, b.byteOffset, n);
}

function bars(c) {      // six columns behind one another: time (ms), open, high, low, close, volume
  const all = column(c.file, 6 * c.n), out = { market: c.market, minutesPerCandle: c.step / 60000, step: c.step };
  ['time', 'open', 'high', 'low', 'close', 'volume'].forEach((k, i) => { out[k] = all.subarray(i * c.n, (i + 1) * c.n); });
  return out;
}

const minuteBars = {};
function chartOf(c) {
  const x = bars(c);
  x.minutes = () => {
    const m = minuteBars[c.market] ||= c.minutes ? bars(c.minutes) : x;
    m.at = t => { let a = 0, b = m.time.length; while (a < b) { const k = (a + b) >> 1; if (m.time[k] < t) a = k + 1; else b = k; } return a; };
    return m;
  };
  return x;
}

const quietLog = new Proxy({}, { get: (o, k) => k === 'then' ? undefined : () => {} });
const error = e => ({ type: e && e.name || 'Error', msg: String(e && e.message || e).slice(0, 400), line: ((e && e.stack || '').split('\n').find(x => x.includes('strategy:')) || '').trim().slice(0, 200) });

class Host {
  constructor() {
    this.job = job; this.config = job.config; this.settings = job.settings; this.moment = small.moment; this.lodash = small.lodash; this.now = 0;
    small.setClock(() => this.now);
    this.context = null;
  }
  fresh() {      // a new context: no state of an earlier chart
    let seed = 20261225;
    const host = this, random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
    const now = () => host.now;
    this.context = vm.createContext({ console: quietLog, setTimeout: () => 0, setInterval: () => 0, setImmediate: () => 0, clearTimeout() {}, clearInterval() {}, _now: now, _random: random });
    vm.runInContext('Math.random = _random; { const D = Date; Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(_now()); } static now() { return _now(); } }; }', this.context);
    this.context.global = this.context;
    this.context.process = { env: {}, argv: ['node', 'gekko'], on() {}, exit() { throw new Error('process.exit'); }, cwd: () => '/', platform: 'linux', nextTick() {}, memoryUsage: () => ({}), hrtime: () => [0, 0] };
    this.loaded = {};
    if (platform.context) platform.context(this);
  }
  load() { this.fresh(); return this.run(job.file, job.path); }
  run(file, name) {
    if (this.loaded[name]) return this.loaded[name].exports;
    const m = this.loaded[name] = { exports: {}, id: name, children: [] };
    let text = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '').replace(/^#!.*/, '');
    if (/\.json$/.test(name)) return m.exports = JSON.parse(text);
    if (/^(?:import\s.+from\s|export\s)/m.test(text)) text = this.commonjs(text);
    const f = vm.runInContext(`(function (exports, require, module, __filename, __dirname) {${text}\n})`, this.context, { filename: (file === job.file ? 'strategy:' : 'module:') + name, timeout: 20000 });
    f.call(m.exports, m.exports, x => this.require(x, name), m, '/' + name, '/' + path.posix.dirname(name));
    return m.exports;
  }
  commonjs(t) {      // import / export written the older way
    return t.replace(/^import\s+(\w+)\s+from\s+(['"][^'"]+['"]);?/gm, 'const $1 = (m => m && m.default !== undefined ? m.default : m)(require($2));').replace(/^import\s+\*\s+as\s+(\w+)\s+from\s+(['"][^'"]+['"]);?/gm, 'const $1 = require($2);')
      .replace(/^import\s+\{([^}]+)\}\s+from\s+(['"][^'"]+['"]);?/gm, (q, n, f) => `const {${n.replace(/\s+as\s+/g, ': ')}} = require(${f});`).replace(/^export\s+default\s+/gm, 'module.exports = ').replace(/^export\s+(const|let|var|function|class)\s+(\w+)/gm, 'module.exports.$2 = undefined; $1 $2');
  }
  file(name) { for (const x of [name, name + '.js', name + '.json', name + '/index.js']) if (job.modules[x]) return x; return null; }
  require(what, from) {
    const plain = String(what).replace(/^node:/, '').replace(/\.js$/, '');
    if (/^[./]/.test(what) || what.includes('/')) {
      const name = path.posix.normalize(path.posix.join(path.posix.dirname(from), String(what))), found = this.file(name) || this.file(path.posix.normalize(String(what).replace(/^\/+/, '')));
      if (platform.first && platform.first(this, plain) !== undefined) return platform.first(this, plain);
      if (found) return this.run(job.modules[found], found);
    }
    const last = plain.split('/').pop();
    if (plain === 'lodash' || plain === 'underscore' || plain === 'lodash3' || /^lodash\//.test(plain)) return /^lodash\//.test(plain) ? small.lodash[last] || small.lodash : small.lodash;
    if (plain === 'moment' || plain === 'moment-timezone') return small.moment;
    if (plain === 'util') return small.util;
    if (plain === 'path') return path.posix;
    if (plain === 'events') return Object.assign(class EventEmitter { on() { return this; } once() { return this; } emit() { return false; } removeListener() { return this; } }, { EventEmitter: class { on() { return this; } emit() { return false; } } });
    if (plain === 'assert') return Object.assign((x, m) => { if (!x) throw new Error(m || 'assertion failed'); }, { equal: (a, b, m) => { if (a != b) throw new Error(m || `${a} != ${b}`); }, ok: (x, m) => { if (!x) throw new Error(m || 'assertion failed'); } });
    if (plain === 'chai' || plain === 'sinon') { const pass = new Proxy(() => pass, { get: (o, k) => k === 'then' ? undefined : pass }); return pass; }      // checks an author left in
    if (plain === 'mathjs') return small.mathjs;
    if (['colors', 'chalk', 'cli-color', 'sprintf', 'winston', 'bunyan'].includes(plain)) return quietLog;
    if (plain === 'fs' || plain === 'fs-extra') return this.disk();
    const own = platform.module && platform.module(this, plain, last);
    if (own !== undefined) return own;
    if (/^\./.test(what)) {      // a file its repository no longer has: many are named and never used
      const fail = () => { throw new MissingModule(what); };
      return new Proxy(function () {}, { get: fail, apply: fail, construct: fail });
    }
    throw new MissingModule(what);
  }
  disk() {      // the disk of the strategy: empty, it forgets what is written
    const kept = {};
    const read = f => { if (f in kept) return kept[f]; const e = new Error(`ENOENT: no such file or directory, open '${f}'`); e.code = 'ENOENT'; throw e; };
    return { existsSync: f => f in kept, readFileSync: read, writeFileSync: (f, t) => { kept[f] = String(t); }, appendFileSync: (f, t) => { kept[f] = (kept[f] || '') + t; }, mkdirSync() {}, unlinkSync: f => { delete kept[f]; }, readdirSync: () => [], createWriteStream: () => ({ write() {}, end() {}, on() {} }), writeFile: (f, t, ...c) => { kept[f] = String(t); const g = c.pop(); if (typeof g === 'function') g(null); }, appendFile: (f, t, ...c) => { kept[f] = (kept[f] || '') + t; const g = c.pop(); if (typeof g === 'function') g(null); }, readFile: (f, ...c) => { const g = c.pop(); try { g(null, read(f)); } catch (e) { g(e); } } };
  }
  indicator(type) { return platform.indicatorFile ? platform.indicatorFile(this, type) : undefined; }
}

// [HOST-FUNCTION] everything the host lends a program has the host's own Function behind it (x.constructor.constructor), and that
// one would see `process`: it builds nothing here. No socket opens either.
const no = function () { throw new Error('not available'); };
for (const f of [function () {}, async function () {}, function* () {}, async function* () {}]) Object.defineProperty(Object.getPrototypeOf(f), 'constructor', { value: no });
require('net').Socket.prototype.connect = no;

const host = new Host(), out = { results: [] };
host.charts = job.charts.map(c => () => chartOf(c));
host.finish = r => {      // from within a program that never ends by itself
  out.results.push(Object.assign({ market: job.charts[0].market }, r));
  fs.writeFileSync(job.out, JSON.stringify(out));
  process.exit(0);
};
if (job.configFile) {      // the author's configuration is a program of its own
  try { host.fresh(); host.author = host.run(job.configFile, 'config.js'); } catch (e) { out.configError = error(e); }
  if (host.author && host.author.tradingAdvisor) Object.assign(host.config.tradingAdvisor, host.author.tradingAdvisor);
}
if (platform.settings) {
  const s = platform.settings(host, job.name, fs.readFileSync(job.file, 'utf8'));
  host.settings = s.settings;
  Object.assign(out, { settings: s.settings, settingsFrom: s.from, section: s.section, asked: s.asked, tradingAdvisor: host.config.tradingAdvisor });
}
const deadline = used() + job.seconds * 1000;
for (const c of platform.whole ? job.charts.slice(0, 1) : job.charts) {
  const r = { market: c.market, step: c.step };
  try {
    const x = platform.run(host, platform.whole ? null : chartOf(c), deadline);
    if (x === null) { out.status = 'no_strategy'; break; }
    Object.assign(r, x);
  } catch (e) { r.error = error(e); if (e instanceof MissingModule) r.error.missing = true; }
  out.results.push(r);
  if (r.error && r.error.missing || used() > deadline) break;
}
fs.writeFileSync(job.out, JSON.stringify(out));
