// MIT License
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
function (host) {
'use strict';
// The world of one program of live.js, evaluated inside its context: the globals, Node's own modules, a disk in memory that starts with
// the files of the repository, the net (host.call('web') asks the exchanges' addresses, live_net.js holds the packages for it).
//
// [QUIET] A package that only tells, shows or keeps something answers every use with itself and does nothing.
// [ASKED] A settings module that is not in the repository answers a question for a key, a market or an amount with one of ours.

const { FOLDER, path, Exit, MissingModule } = host, job = host.job;
const world = { packs: {}, quiet: new Set() };

// ---- quiet things
const QUIET = Symbol('quiet'), SHOWN = Symbol.for('nodejs.util.inspect.custom');
function quiet(name) {
  const f = function () {};
  const all = {
    get(o, k) {
      if (k === QUIET) return true;
      if (k === 'then' || k === 'toJSON' || k === '__esModule') return undefined;
      if (k === SHOWN) return () => '';
      if (k === Symbol.toPrimitive) return hint => hint === 'string' ? '' : NaN;      // compared with a number it is neither more nor less
      if (k === 'toString') return () => '';
      if (k === 'valueOf') return () => NaN;
      if (k === Symbol.iterator) return function* () {};
      if (k === Symbol.asyncIterator) return async function* () {};
      if (k === 'prototype') return f.prototype;
      if (k === 'length' || k === 'size') return 0;
      if (k === 'default') return p;
      if (k === 'on' || k === 'once' || k === 'addListener') return (what, cb) => { if (/^(connect|connected|ready|open|listening)$/.test(what) && typeof cb === 'function') world.soon(cb); return p; };       // it is there, and no more is heard of it
      if (k === 'catch') return () => q;
      if (k === 'finally') return cb => { if (typeof cb === 'function') world.soon(cb); return q; };
      if (k === 'listen') return (...a) => { const cb = a.find(x => typeof x === 'function'); if (cb) world.soon(cb); return q; };
      return k in o && Object.prototype.hasOwnProperty.call(o, k) ? o[k] : p;
    },
    apply: (o, self, args) => { const cb = args[args.length - 1]; if (typeof cb === 'function' && /^function\s*\w*\s*\(\s*(e|er|err|error|_)\b|^\(?\s*(e|er|err|error|_)\b/.test(String(cb))) world.soon(() => cb(null, p, p)); return q; },
    construct: () => p, set: (o, k, v) => { try { o[k] = v; } catch { /* a name of a function */ } return true; }, has: (o, k) => k !== QUIET ? k in o : true,
  };
  const p = new Proxy(f, all), q = new Proxy(f, { ...all, get: (o, k) => k === 'then' ? (done, fail) => Promise.resolve(p).then(done, fail) : all.get(o, k) });      // what a call gives can be waited for
  return p;
}
world.isQuiet = x => { try { return (typeof x === 'function' || typeof x === 'object' && x !== null) && x[QUIET] === true; } catch { return false; } };
world.makeQuiet = quiet;
const silent = {};
world.silence = name => silent[name] ||= quiet(name);

// ---- time
// [ENGLISH] the machine speaks English: a program that shows an amount in the machine's own way often reads it back
for (const k of ['DateTimeFormat', 'NumberFormat', 'Collator', 'PluralRules', 'RelativeTimeFormat', 'ListFormat']) { const K = Intl[k]; Intl[k] = new Proxy(K, { construct: (o, a) => new K(a[0] === undefined ? 'en-US' : a[0], a[1]), apply: (o, self, a) => new K(a[0] === undefined ? 'en-US' : a[0], a[1]) }); }
for (const [P, names] of [[Date.prototype, ['toLocaleString', 'toLocaleDateString', 'toLocaleTimeString']], [Number.prototype, ['toLocaleString']], [BigInt.prototype, ['toLocaleString']]]) for (const n of names) { const f = P[n]; Object.defineProperty(P, n, { value: function (l, o) { return f.call(this, l === undefined || Array.isArray(l) && !l.length ? 'en-US' : l, o); }, writable: true, configurable: true }); }
const RealDate = Date;
const LiveDate = class Date extends RealDate {
  constructor(...a) { if (a.length) super(...a); else super(host.now()); }
  toString() { return isNaN(this) ? 'Invalid Date' : super.toString().replace(/\s*\(.*\)$/, () => ` (${new Intl.DateTimeFormat('en-US', { timeZoneName: 'long' }).formatToParts(this).find(x => x.type === 'timeZoneName').value})`); }
  toTimeString() { return this.toString().slice(16); }
  static now() { return host.now(); }
};
globalThis.Date = new Proxy(LiveDate, { apply: () => new LiveDate().toString() });
let seed = 20261228;
Math.random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
class Timer {
  constructor(x) { this.x = x; }
  ref() { this.x.ref = true; return this; }
  unref() { this.x.ref = false; return this; }
  hasRef() { return this.x.ref !== false; }
  refresh() { this.x.at = host.t + this.x.ms; return this; }
  close() { host.clear(this.x.id); return this; }
  [Symbol.toPrimitive]() { return this.x.id; }
}
const clear = t => { if (t !== null && t !== undefined) host.clear(typeof t === 'object' ? t.x && t.x.id : Number(t)); };
const T = {
  setTimeout: (f, ms, ...a) => { if (typeof f !== 'function') throw new TypeError('The "callback" argument must be of type function'); return new Timer(host.timer(f, ms, a, false)); },
  setInterval: (f, ms, ...a) => { if (typeof f !== 'function') throw new TypeError('The "callback" argument must be of type function'); return new Timer(host.timer(f, ms, a, true)); },
  setImmediate: (f, ...a) => new Timer(host.immediate(f, a)), clearTimeout: clear, clearInterval: clear, clearImmediate: clear, queueMicrotask: f => { Promise.resolve().then(f); },
};
const sleep = world.sleep = (ms, value) => new Promise(done => { host.timer(() => done(value), ms, [], false); });
world.soon = f => { host.immediate(f, []); };
T.setTimeout[host.node.util.promisify.custom] = sleep;
T.setImmediate[host.node.util.promisify.custom] = v => sleep(0, v);
Object.assign(globalThis, T);

// ---- what a program prints
const say = (...a) => host.print(host.node.util.format(...a));
world.say = say;
const console = { log: say, info: say, warn: say, error: say, debug: say, trace: say, dir: say, table: x => say(x), group: say, groupCollapsed: say, groupEnd() {}, clear() {}, time() {}, timeEnd() {}, timeLog() {}, count() {}, assert(x, ...a) { if (!x) say(...a); }, Console: class { constructor() { return console; } } };
globalThis.console = console;

// ---- the environment
const env = world.env = new Proxy({ ...job.env }, {
  get(o, k) {
    if (typeof k !== 'string' || k in o) return o[k];
    if (/_(KEY|KEY_ID|SECRET|SECRET_KEY|TOKEN|PASSPHRASE)$/.test(k) && !job.named.includes(k)) return 'demo';       // a name the program puts together
    return undefined;
  },
  set(o, k, v) { o[k] = String(v); return true; },
});
const listeners = {};
world.uncaught = e => { const l = listeners.uncaughtException; if (l && l.length) { for (const f of l) try { f(e, 'uncaughtException'); } catch (x) { return x instanceof Exit; } return true; } return false; };
world.rejected = e => { const l = listeners.unhandledRejection; if (l && l.length) { for (const f of l) try { f(e, Promise.resolve()); } catch { return false; } return true; } return false; };
const pipe = { write(x) { host.print(String(x).replace(/\n$/, '')); return true; }, on() { return pipe; }, once() { return pipe; }, end() {}, isTTY: false, columns: 120, rows: 40, cursorTo() {}, clearLine() {}, moveCursor() {} };
const process = {
  env, argv: ['node', FOLDER + job.main, ...job.argv], argv0: 'node', execArgv: [], execPath: '/usr/bin/node', pid: 4711, ppid: 1, platform: 'linux', arch: 'x64', title: 'node', version: 'v22.21.0', versions: { node: '22.21.0', v8: '12.4' }, exitCode: undefined,
  exit(code) { host.exited = true; for (const f of listeners.exit || []) try { f(code || 0); } catch { /* at its end */ } throw new Exit(code); }, abort() { this.exit(1); }, kill() { return true; },
  cwd: () => FOLDER.slice(0, -1), chdir() {}, umask: () => 18, uptime: () => (host.t - job.began) / 1000, hrtime: Object.assign(() => { const t = host.now(); return [Math.floor(t / 1000), (t % 1000) * 1e6]; }, { bigint: () => BigInt(Math.round(host.now())) * 1000000n }),
  memoryUsage: Object.assign(() => ({ rss: 1e8, heapTotal: 5e7, heapUsed: 3e7, external: 1e6, arrayBuffers: 1e5 }), { rss: () => 1e8 }), cpuUsage: () => ({ user: 1e6, system: 1e5 }), nextTick: (f, ...a) => { Promise.resolve().then(() => f(...a)); },
  on(name, f) { (listeners[name] ||= []).push(f); return process; }, off() { return process; }, removeListener() { return process; }, removeAllListeners() { return process; }, emit() { return false; }, listeners: n => listeners[n] || [], listenerCount: n => (listeners[n] || []).length,
  setMaxListeners() { return process; }, emitWarning() {}, loadEnvFile() {}, getBuiltinModule: n => world.pack(String(n).replace(/^node:/, '')), stdout: pipe, stderr: pipe, stdin: { on() { return this; }, once() { return this; }, setRawMode() { return this; }, resume() { return this; }, pause() { return this; }, setEncoding() { return this; }, isTTY: false, unref() {} }, features: {}, config: {}, release: { name: 'node' }, getuid: () => 1000, geteuid: () => 1000,
};
process.addListener = process.once = process.prependListener = process.on;
globalThis.process = process; globalThis.global = globalThis;
const performance = { now: () => host.now() - job.began, timeOrigin: job.began, mark() {}, measure() {}, getEntriesByName: () => [], clearMarks() {} };
globalThis.performance = performance;

// ---- events
class EventEmitter {
  _on(name, f, first) { const l = (this._l ||= new Map()); l.set(name, first ? [f, ...(l.get(name) || [])] : [...(l.get(name) || []), f]); return this; }
  on(name, f) { return this._on(name, f); }
  addListener(name, f) { return this._on(name, f); }
  prependListener(name, f) { return this._on(name, f, true); }
  once(name, f) { const g = (...a) => { this.off(name, g); return f.apply(this, a); }; g.listener = f; return this._on(name, g); }
  off(name, f) { const l = this._l && this._l.get(name); if (l) this._l.set(name, l.filter(x => x !== f && x.listener !== f)); return this; }
  removeListener(name, f) { return this.off(name, f); }
  removeAllListeners(name) { if (this._l) { if (name === undefined) this._l.clear(); else this._l.delete(name); } return this; }
  emit(name, ...a) {
    const l = this._l && this._l.get(name);
    if (!l || !l.length) { if (name === 'error') throw a[0] instanceof Error ? a[0] : new Error(`Unhandled error. (${a[0]})`); return false; }
    for (const f of l) f.apply(this, a);
    return true;
  }
  listeners(name) { return (this._l && this._l.get(name) || []).slice(); }
  listenerCount(name) { return this.listeners(name).length; }
  eventNames() { return this._l ? [...this._l.keys()] : []; }
  setMaxListeners() { return this; }
  getMaxListeners() { return 10; }
}
EventEmitter.EventEmitter = EventEmitter; EventEmitter.default = EventEmitter; EventEmitter.defaultMaxListeners = 10;
EventEmitter.once = (e, name) => new Promise((done, fail) => { e.once(name, (...a) => done(a)); if (name !== 'error' && e.once) e.once('error', fail); });
const callable = C => new Proxy(C, { apply: (o, self, a) => {       // EventEmitter.call(this), as functions do that inherit by util.inherits
  if (!self) return;
  for (let p = C.prototype; p && p !== Object.prototype; p = Object.getPrototypeOf(p)) for (const k of Object.getOwnPropertyNames(p)) if (k !== 'constructor' && !(k in self)) self[k] = p[k];
  if (self._set) self._set(...a);
} });
const Emitter = callable(EventEmitter);
world.callable = callable;
world.EventEmitter = EventEmitter;

// ---- the disk: the files of the repository, and what the program writes
const kept = world.disk = host.kept ||= new Map(), gone = host.gone ||= new Set();
const place = f => { f = String(f && f.href ? f.pathname : f).replace(/\\/g, '/').replace(/^file:\/\//, '').replace(/^[A-Za-z]:/, ''); return path.normalize(f.startsWith('/') ? f : FOLDER + f); };
const inside = f => f.startsWith(FOLDER) ? f.slice(FOLDER.length) : null;
const failed = (code, f, call) => Object.assign(new Error(`${code}: no such file or directory, ${call} '${f}'`), { code, errno: -2, path: String(f), syscall: call });
const has = f => { const p = place(f); return kept.has(p) || !gone.has(p) && inside(p) !== null && inside(p) in job.files; };
const folders = new Set(['/', FOLDER.slice(0, -1), '/tmp']);
const isFolder = f => { const p = place(f).replace(/\/$/, '') || '/'; return folders.has(p) || [...kept.keys()].some(x => x.startsWith(p + '/')) || p.startsWith(FOLDER) && Object.keys(job.files).some(x => x.startsWith(p.slice(FOLDER.length) + '/')); };
const SECRET = /(^|\/)(\.?(secrets?|credentials?|keys?|api[_-]?keys?|auth|tokens?|config[._-]?(local|secrets?)?))(\.\w+)?$/i;
function bytes(f) {
  const p = place(f);
  if (kept.has(p)) return kept.get(p);
  if (!has(f)) {
    if ((SECRET.test(p) || /(^|\/)[\w-]*(settings?|config(uration)?|options|account)[\w-]*\.json$|(^|\/)configs?\/[^/]+\.json$/i.test(p)) && /\.json$/.test(p)) return host.node.buffer.Buffer.from('{"__asked__": true}');
    if (/\.(pem|crt|cert|cer|key|p12|pfx)$/i.test(p)) return host.node.buffer.Buffer.from('demo');       // the certificate of its page or of a key that opens nothing
    throw failed('ENOENT', f, 'open');
  }
  return host.fs.readFileSync(job.files[inside(p)]);
}
const read = (f, o) => { const b = bytes(f), e = typeof o === 'string' ? o : o && o.encoding; return e ? b.toString(e) : host.node.buffer.Buffer.from(b); };
const write = (f, x) => { gone.delete(place(f)); kept.set(place(f), host.node.buffer.Buffer.from(typeof x === 'string' || x instanceof Uint8Array ? x : String(x))); };
const stat = f => { if (!has(f) && !isFolder(f)) throw failed('ENOENT', f, 'stat'); const file = has(f), d = new LiveDate(job.began); return { isFile: () => file, isDirectory: () => !file, isSymbolicLink: () => false, size: file ? bytes(f).length : 0, mtime: d, ctime: d, atime: d, birthtime: d, mtimeMs: job.began, ctimeMs: job.began }; };
const list = (f, o) => {
  const p = place(f).replace(/\/$/, '') + '/', names = new Set();
  if (!isFolder(f)) throw failed('ENOENT', f, 'scandir');
  for (const x of [...kept.keys(), ...Object.keys(job.files).map(q => FOLDER + q).filter(q => !gone.has(q))]) if (x.startsWith(p)) names.add(x.slice(p.length).split('/')[0]);
  return [...names].sort().map(n => o && o.withFileTypes ? { name: n, isFile: () => has(p + n), isDirectory: () => !has(p + n), isSymbolicLink: () => false } : n);
};
const stream = f => { const s = new EventEmitter(); return Object.assign(s, { write(x, e, cb) { write(f, (has(f) ? bytes(f).toString() : '') + x); if (typeof (cb || e) === 'function') world.soon(cb || e); return true; }, end(x) { if (x) this.write(x); world.soon(() => { s.emit('finish'); s.emit('close'); }); return s; }, close() {}, destroy() {}, pipe: x => x, writable: true }); };
const D = {
  existsSync: f => { try { return has(f) || isFolder(f) || /[/](?:public|dist|build)$/.test(String(f)) || SECRET.test(place(f)) && /\.json$/.test(place(f)); } catch { return false; } }, readFileSync: read, writeFileSync: write, appendFileSync: (f, x) => write(f, (has(f) ? bytes(f).toString() : '') + x), mkdirSync: f => { folders.add(place(f).replace(/\/$/, '')); }, unlinkSync: f => { if (!has(f)) throw failed('ENOENT', f, 'unlink'); kept.delete(place(f)); gone.add(place(f)); },
  readdirSync: list, statSync: stat, lstatSync: stat, fstatSync: stat, accessSync: f => { stat(f); }, rmSync: f => { kept.delete(place(f)); gone.add(place(f)); }, rmdirSync() {}, renameSync: (a, b) => { write(b, bytes(a)); kept.delete(place(a)); gone.add(place(a)); }, copyFileSync: (a, b) => write(b, bytes(a)), openSync: f => { if (!has(f)) write(f, ''); return 100; }, closeSync() {}, writeSync() {}, fsyncSync() {}, chmodSync() {}, mkdtempSync: f => f + 'abc123', realpathSync: f => place(f), truncateSync: f => write(f, ''), utimesSync() {},
};
const promises = {}, fs = { ...D, promises, constants: { F_OK: 0, R_OK: 4, W_OK: 2, X_OK: 1 }, createWriteStream: stream, watch: () => quiet('watch'), watchFile() {}, unwatchFile() {},
  createReadStream(f, o) { const s = new EventEmitter(); s.path = f; s.pipe = x => { world.soon(() => { if (x && x._take) x._take(read(f, 'utf8')); }); return x; }; s.setEncoding = () => s; s.close = s.destroy = () => {}; s[Symbol.asyncIterator] = async function* () { yield read(f, 'utf8'); }; world.soon(() => { let t; try { t = read(f, o || 'utf8'); } catch (e) { s.emit('error', e); return; } s.emit('data', t); s.emit('end'); s.emit('close'); }); return s; } };
for (const k of Object.keys(D)) {
  const name = k.replace(/Sync$/, '');
  promises[name] = async (...a) => D[k](...a);
  fs[name] ||= (...a) => { const cb = a.pop(); let r, e = null; if (typeof cb !== 'function') return; try { r = D[k](...a); } catch (x) { e = x; } if (name === 'exists') world.soon(() => cb(r)); else world.soon(() => cb(e, r)); };
}
promises.access = async f => { stat(f); };
world.fs = fs;
for (const at of [FOLDER, path.dirname(FOLDER + job.main) + '/']) if (!has(at + '.env')) write(at + '.env', Object.entries(job.env).map(([k, v]) => `${k}=${v}`).join('\n') + '\n');
Object.assign(world.packs, { fs: () => fs, 'fs/promises': () => promises, 'graceful-fs': () => fs,
  'fs-extra': () => ({ ...fs, ...promises, ...D, ensureDir: async () => {}, ensureDirSync() {}, ensureFile: async f => { if (!has(f)) write(f, ''); }, ensureFileSync: f => { if (!has(f)) write(f, ''); }, pathExists: async f => fs.existsSync(f), pathExistsSync: f => fs.existsSync(f), readJson: async f => host.parse(read(f, 'utf8')), readJsonSync: f => host.parse(read(f, 'utf8')), writeJson: async (f, x) => write(f, JSON.stringify(x)), writeJsonSync: (f, x) => write(f, JSON.stringify(x)), outputFile: async (f, x) => write(f, x), outputJson: async (f, x) => write(f, JSON.stringify(x)), remove: async f => { kept.delete(place(f)); } }) });

// ---- settings that are not there [ASKED]
const lookup = question => { for (const [rx, v] of job.words) if (new RegExp(rx, 'i').test(question)) return v; return undefined; };
world.lookup = lookup;
function asked(above) {
  const f = function () { return asked(above); };
  return new Proxy(f, {
    get(o, k) {
      if (k === '__esModule') return false;
      if (typeof k !== 'string') return k === Symbol.toPrimitive ? () => 'demo' : undefined;
      if (Object.prototype.hasOwnProperty.call(o, k) && k !== 'prototype' && k !== 'name' && k !== 'length') return o[k];
      if (k === 'then' || k === 'toJSON') return undefined;
      if (k === 'toString' || k === 'valueOf') return () => 'demo';
      if (k === 'default') return asked(above);
      const v = lookup(k);
      return v === undefined ? asked(above + '.' + k) : /^(true|false)$/.test(v) ? v === 'true' : /^-?[\d.]+$/.test(v) && !/id|key|pass|user|account|login|pin/i.test(k) ? Number(v) : /s$|list/i.test(k) && v.includes(',') ? v.split(',') : v;
    },
    has: () => true, construct: () => asked(above),
  });
}
world.settingsFile = (name, x) => x && x.__asked__ ? asked(name) : x;
const parse = JSON.parse;
JSON.parse = (text, f) => { const x = parse(text, f); return x && typeof x === 'object' && x.__asked__ === true ? asked('file') : x; };
world.absent = (what, from) => {
  const made = world.generated && world.generated(what); if (made) return made;       // Prisma writes its client into the repository when it is installed      // a module of the repository nobody has: settings are answered, of the rest nothing is known until it is used
  const base = path.basename(what).replace(/\.\w+$/, '');
  if (/^(ccxt|node-binance-api|bybit-api|binance)$/.test(base)) return world.pack(base, from);       // an example inside the package's own repository
  if (/config|setting|secret|credential|key|constant|param|env|auth|token/i.test(what)) { host.placeholders.add(what); return asked(what); }
  if (/\.(css|scss|svg|png|html)$/.test(what)) return {};
  const fail = () => { host.lacks(what); throw new MissingModule(what); };
  return new Proxy(function () {}, { get: (o, k) => k === QUIET || k === '__esModule' || k === 'then' || typeof k === 'symbol' ? undefined : k === 'prototype' ? o.prototype : fail(), apply: fail, construct: fail, ownKeys: () => ['prototype'] });
};

// ---- Node's own modules
const { util, crypto, url, zlib, querystring, string_decoder, assert, buffer, stream: streams, async_hooks } = host.node;
Object.assign(globalThis, { Buffer: buffer.Buffer, URL: url.URL, URLSearchParams: url.URLSearchParams, TextEncoder: util.TextEncoder, TextDecoder: util.TextDecoder, atob: buffer.atob, btoa: buffer.btoa, structuredClone: x => { try { return parse(JSON.stringify(x)); } catch { return x; } } });
globalThis.crypto = { randomUUID: () => crypto.randomUUID(), getRandomValues: a => crypto.getRandomValues(a), subtle: crypto.webcrypto.subtle };
globalThis.Event = class Event { constructor(type, o) { this.type = type; Object.assign(this, o); } };
globalThis.EventTarget = class EventTarget extends EventEmitter { addEventListener(n, f) { this.on(n, f); } removeEventListener(n, f) { this.off(n, f); } dispatchEvent(e) { this.emit(e.type, e); return true; } };
globalThis.AbortSignal = class AbortSignal extends EventTarget { constructor() { super(); this.aborted = false; } throwIfAborted() { if (this.aborted) throw this.reason; } static timeout() { return new AbortSignal(); } static any() { return new AbortSignal(); } };
globalThis.AbortController = class AbortController { constructor() { this.signal = new AbortSignal(); } abort(reason) { this.signal.aborted = true; this.signal.reason = reason || new Error('This operation was aborted'); this.signal.emit('abort', { type: 'abort' }); if (this.signal.onabort) this.signal.onabort(); } };
globalThis.MessageChannel = class { constructor() { this.port1 = quiet('port'); this.port2 = quiet('port'); } };
const answers = question => { const v = host.call('know', String(question)); return v === null ? '1' : v; };
world.answer = answers;
const readline = {
  createInterface: () => { const r = new EventEmitter(); return Object.assign(r, { question(q, o, cb) { cb = typeof o === 'function' ? o : cb; if (!cb) return Promise.resolve(answers(q)); world.soon(() => cb(answers(q))); }, close() { r.emit('close'); }, prompt() {}, setPrompt() {}, write() {}, pause() { return r; }, resume() { return r; }, [Symbol.asyncIterator]: async function* () {} }); },
  cursorTo() { return true; }, clearLine() { return true; }, clearScreenDown() { return true; }, moveCursor() { return true; }, emitKeypressEvents() {},
};
readline.promises = { createInterface: () => ({ question: async q => answers(q), close() {}, on() {} }) };
const nothing = (...a) => { const cb = a[a.length - 1]; if (typeof cb === 'function') world.soon(() => cb(null, '', '')); return Object.assign(new EventEmitter(), { stdout: new EventEmitter(), stderr: new EventEmitter(), stdin: pipe, kill() {}, unref() {}, pid: 1, send() {} }); };
const cluster = Object.assign(new EventEmitter(), { isMaster: true, isPrimary: true, isWorker: false, workers: {}, fork: () => nothing(), setupMaster() {}, setupPrimary() {} });
Object.assign(world.packs, {
  path: () => path, 'path/posix': () => path, util: () => ({ ...util, inherits: (a, b) => { a.super_ = b; Object.setPrototypeOf(a.prototype, b.prototype); }, promisify: f => f[util.promisify.custom] || ((...a) => new Promise((done, fail) => f(...a, (e, r) => e ? fail(e) : done(r)))), default: util }), 'util/types': () => util.types, events: () => Emitter, 'events/once': () => EventEmitter.once,
  crypto: () => crypto, url: () => ({ ...url, URL: url.URL, URLSearchParams: url.URLSearchParams, fileURLToPath: x => String(x).replace(/^file:\/\//, ''), pathToFileURL: x => new url.URL('file://' + x) }), zlib: () => zlib, querystring: () => querystring, string_decoder: () => string_decoder, assert: () => assert, 'assert/strict': () => assert.strict, buffer: () => buffer,
  stream: () => streams, 'stream/promises': () => streams.promises, async_hooks: () => async_hooks, timers: () => ({ ...T }), 'timers/promises': () => ({ setTimeout: sleep, setImmediate: v => sleep(0, v), setInterval: async function* (ms, v) { for (;;) { await sleep(ms); yield v; } }, scheduler: { wait: sleep } }), perf_hooks: () => ({ performance, PerformanceObserver: quiet('observer'), monitorEventLoopDelay: () => quiet('delay') }),
  os: () => ({ EOL: '\n', platform: () => 'linux', type: () => 'Linux', hostname: () => 'bot', homedir: () => '/home/bot', tmpdir: () => '/tmp', cpus: () => [{ model: 'cpu', speed: 1, times: {} }], totalmem: () => 8e9, freemem: () => 4e9, loadavg: () => [0, 0, 0], uptime: () => 1e5, networkInterfaces: () => ({}), userInfo: () => ({ username: 'bot', homedir: '/home/bot' }), arch: () => 'x64', release: () => '6.0', availableParallelism: () => 1, getPriority: () => 0, setPriority() {}, endianness: () => 'LE', machine: () => 'x64', constants: { signals: {}, priority: {} }, version: () => '1' }),
  child_process: () => ({ exec: nothing, spawn: nothing, fork: nothing, execFile: nothing, execSync: () => buffer.Buffer.from(''), spawnSync: () => ({ status: 0, stdout: '', stderr: '' }), execFileSync: () => buffer.Buffer.from('') }), readline: () => readline, 'readline/promises': () => readline.promises, cluster: () => cluster, module: () => ({ createRequire: from => world.requireFrom(from), builtinModules: [] }),
  worker_threads: () => ({ isMainThread: true, parentPort: null, workerData: null, threadId: 0, Worker: class extends EventEmitter { postMessage() {} terminate() { return Promise.resolve(0); } unref() {} }, MessageChannel: globalThis.MessageChannel }), net: () => quiet('net'), tls: () => quiet('tls'), dgram: () => quiet('dgram'), tty: () => ({ isatty: () => false }), vm: () => quiet('vm'), v8: () => quiet('v8'), process: () => process, console: () => console, constants: () => ({}), punycode: () => quiet('punycode'), inspector: () => quiet('inspector'), diagnostics_channel: () => quiet('diagnostics'), 'node:test': () => quiet('test'), repl: () => quiet('repl'),
  dns: () => ({ lookup: (n, o, cb) => { (cb || o)(null, '127.0.0.1', 4); }, resolve: (n, cb) => cb(null, ['127.0.0.1']), promises: { lookup: async () => ({ address: '127.0.0.1', family: 4 }), resolve: async () => ['127.0.0.1'] }, setDefaultResultOrder() {}, setServers() {} }),
});

// ---- [OTHER-RUNTIMES] Bun and Deno, as far as programs that trade use them. A page behind Bun.serve or Deno.serve is asked for nothing: its one handler answers every path
const text = f => read(f, 'utf8');
globalThis.Bun = {
  env: process.env, argv: process.argv, version: '1.1.0', main: FOLDER, sleep: ms => sleep(ms instanceof Date ? ms - Date.now() : ms), nanoseconds: () => performance.now() * 1e6, randomUUIDv7: () => crypto.randomUUID(), exit: c => process.exit(c),
  file: f => ({ name: f, get size() { return has(f) ? bytes(f).length : 0; }, exists: async () => has(f), text: async () => text(f), json: async () => parse(text(f)), arrayBuffer: async () => read(f).buffer, bytes: async () => read(f), delete: async () => D.rmSync(f) }),
  write: async (f, x) => { f = f && f.name || f; write(f, x && typeof x.text === 'function' ? await x.text() : x); return bytes(f).length; },
  serve: o => { host.serving = true; return { port: o && o.port || 3000, hostname: 'localhost', url: new url.URL('http://localhost:3000'), stop() {}, reload() {}, publish() {}, upgrade: () => false }; },
  spawn: () => ({ stdout: '', stderr: '', exited: Promise.resolve(0), kill() {} }), spawnSync: () => ({ exitCode: 0, stdout: '', stderr: '' }),
};
globalThis.Deno = {
  env: { get: k => process.env[k], set(k, v) { process.env[k] = String(v); }, delete(k) { delete process.env[k]; }, has: k => process.env[k] !== undefined, toObject: () => ({ ...process.env }) }, args: [], version: { deno: '2.0.0' }, build: { os: 'linux', arch: 'x86_64' },
  exit: c => process.exit(c), inspect: x => util.inspect(x), cwd: () => FOLDER, readTextFile: async f => text(f), readTextFileSync: text, writeTextFile: async (f, x) => write(f, x), writeTextFileSync: write, stat: async f => stat(f), mkdir: async f => D.mkdirSync(f, { recursive: true }),
  remove: async f => D.rmSync(f), addSignalListener() {}, removeSignalListener() {}, errors: { NotFound: class NotFound extends Error {} }, test() {}, serve: () => { host.serving = true; return { finished: new Promise(() => {}), shutdown: async () => {}, addr: { port: 8000 } }; },
};
world.packs.bun = () => ({ ...globalThis.Bun, default: globalThis.Bun });

// ---- packages by name
const made = {};
world.knows = name => name in world.packs || world.quiet.has(name.split('/')[0]) || world.quiet.has(name.split('/').slice(0, 2).join('/'));
world.pack = (name, from) => {
  if (name in made) return made[name];
  if (name in world.packs) return made[name] = world.packs[name]();
  for (const one of [name, name.split('/').slice(0, 2).join('/'), name.split('/')[0]]) if (world.quiet.has(one)) { host.placeholders.add(one); return world.silence(one); }
  const rule = world.rules && world.rules(name, from);
  if (rule !== undefined) return made[name] = rule;
  return undefined;
};
world.requirer = (load, resolve, module, main) => Object.assign(what => load(what), { resolve: Object.assign(resolve, { paths: () => [] }), cache: {}, main: main || undefined, extensions: {} });
world.requireFrom = () => world.requirer(what => { const x = world.pack(String(what).replace(/^node:/, '')); if (x === undefined) throw new MissingModule(what); return x; }, x => x);

// ---- an answer that was a refusal
world.refused = e => {
  const make = world.errors && world.errors[e.type];
  const x = make ? new make(e.msg) : new Error(e.msg);
  if (!make) x.name = e.type;
  return x;
};
return world;
}
