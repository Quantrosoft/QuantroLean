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
// node <rights: jsrun.py> --experimental-vm-modules live.js <job.json>
//
// Runs one whole live trading program in JavaScript or TypeScript. The program lives in a context of its own (live_world.js: no
// process, no disk, no net) and in a time of its own: Date, setTimeout and the exchanges behind the packages follow the clock of
// run_exchange_js.py, which this side asks over its standard output and input, one line of JSON a question, and waits for the answer.
//
// job: {files: {path in the repository: file}, main: path, env: {...}, argv: [...], asked: [files with keys that are not there]}
// question [verb, ...]; answer {t: the moment in ms, r: result, e: {type, msg, ...}, m: [[socket, text]], stop: 1 at the end of the time}
//
// [LOOP] Between two moments everything runs that can (promises, immediates); then the clock goes to the earliest timer.
// [MODULES] import and require, .ts with its types taken off by Node itself, names from tsconfig's paths; an import that was a type only is
// dropped or stands for undefined; a settings module its repository does not hold is taken from the author's example of it.

const fs = require('fs');
const vm = require('vm');
const path = require('path').posix;
const nodeModule = require('module');

const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const FOLDER = '/bot/', HERE = __dirname.replace(/\\/g, '/');

class MissingModule extends Error { constructor(name) { super(`module ${name} is not available`); this.name = 'MissingModule'; this.code = 'MODULE_NOT_FOUND'; } }
class Exit extends Error { constructor(code) { super(`process.exit(${code || 0})`); this.name = 'Exit'; } }

// ---- the line to the other side
const hold = Buffer.alloc(1 << 20);
let printed = '', printedAll = 0;
function send(text) {
  const b = Buffer.from(text + '\n');
  for (let at = 0; at < b.length;) at += fs.writeSync(1, b, at);
}
function receive() {
  const parts = [];
  for (;;) {
    let n;
    try { n = fs.readSync(0, hold, 0, hold.length); } catch (e) { if (e.code === 'EAGAIN') continue; if (e.code === 'EOF') process.exit(0); throw e; }
    if (!n) process.exit(0);
    parts.push(Buffer.from(hold.subarray(0, n)));
    if (hold[n - 1] === 10) return Buffer.concat(parts).toString('utf8');
  }
}

const host = {
  t: 0, job, FOLDER, Exit, MissingModule, exited: false, context: null, world: null, fs, vm, path, node: { crypto: require('crypto'), util: require('util'), url: require('url'), zlib: require('zlib'),
    querystring: require('querystring'), string_decoder: require('string_decoder'), assert: require('assert'), buffer: require('buffer'), stream: require('stream'), async_hooks: require('async_hooks'),
    sqlite: (() => { try { return require('node:sqlite'); } catch { return null; } })() },      // for live_data.js alone
  placeholders: new Set(), missing: new Set(), errors: {}, asks: 0,
  call(...question) {
    if (printed) { const p = printed; printed = ''; send(JSON.stringify(['print', p])); receive(); }
    send(JSON.stringify(question));
    const a = (host.parse || JSON.parse)(receive());
    host.t = a.t; host.asks = 0;
    if (a.stop) host.leave();
    if (a.m) host.mail.push(...a.m);
    if (a.e) throw host.world ? host.world.refused(a.e) : new Error(a.e.msg);
    return a.r;
  },
  mail: [],
  isExit: e => e instanceof Exit,
  lacks(name) { if (!host.missing.has(name)) { host.missing.add(name); host.call('lacks', name); } },
  print(text) { if (printedAll < 1e6) { printed += text + '\n'; printedAll += text.length; } if (printed.length > 20000) host.call('now'); },
  leave() { process.exit(0); },      // what is worth telling was told before: 'end' and 'error'
  now() { if (++host.asks > 200) host.call('now'); return host.t; },      // a program that waits by looking at the time moves it
  error(e, where) {
    const own = String(e && e.stack || '').split('\n').find(x => x.includes(FOLDER));
    const d = { type: e && (e.name || e.constructor && e.constructor.name) || 'Error', msg: String(e && e.message !== undefined ? e.message : e).slice(0, 400), line: (own || '').trim().slice(0, 200), where, missing: e instanceof MissingModule };
    const key = `${d.type}: ${d.msg.slice(0, 120)} ${d.line.slice(0, 90)}`;
    if (!(key in host.errors)) { host.errors[key] = 0; if (Object.keys(host.errors).length < 30) host.call('error', d); }
    host.errors[key]++;
  },
};

// ---- timers
let timers = [], count = 0, immediates = [];
host.timer = function (f, ms, args, repeat) {
  ms = Math.min(Math.max(Number(ms) || 0, 1), 2 ** 31);
  const x = { id: ++count, f, args, ms, repeat, at: host.t + ms, ref: true };
  timers.push(x);
  return x;
};
host.immediate = (f, args) => { const x = { id: ++count, f, args }; immediates.push(x); return x; };
host.clear = function (id) { timers = timers.filter(x => x.id !== id); immediates = immediates.filter(x => x.id !== id); };
host.sockets = new Map();
host.shared = name => {       // a file of the other hosts, made inside the program's context
  const m = { exports: vm.runInContext('({})', host.context) };
  vm.runInContext(`(function (module, exports) {${fs.readFileSync(path.join(HERE, name), 'utf8')}\n})`, host.context, { filename: name })(m, m.exports);
  return m.exports;
};

const settle = () => new Promise(done => setImmediate(done));
async function call(f, args, where) {
  try { const r = f(...args); if (r && typeof r.then === 'function') r.then(undefined, () => {}); } catch (e) { if (!(e instanceof Exit)) { if (!host.world.uncaught(e)) { host.error(e, where); host.crashed = true; } } }
  await settle();
}
async function loop() {      // [LOOP]
  for (;;) {
    await settle();
    if (host.exited || host.crashed) return;
    if (immediates.length) { const now = immediates; immediates = []; for (const x of now) await call(x.f, x.args || [], 'immediate'); continue; }
    let next = null;
    for (const x of timers) if (!next || x.at < next.at || x.at === next.at && x.id < next.id) next = x;
    if (!host.sockets.size && !timers.some(x => x.ref) && !host.mail.length) return;
    if (!host.mail.length) host.call('wait', next ? Math.max(next.at - host.t, 0) : null, host.sockets.size);
    while (host.mail.length) {
      const [id, text] = host.mail.shift(), s = host.sockets.get(id);
      if (s) await call(s.hear, [text], 'socket');
      if (host.exited || host.crashed) return;
    }
    for (const x of timers.filter(q => q.at <= host.t).sort((a, b) => a.at - b.at || a.id - b.id)) {
      if (!timers.includes(x)) continue;
      if (x.repeat) x.at = host.t + x.ms; else timers.splice(timers.indexOf(x), 1);
      await call(x.f, x.args || [], 'timer');
      if (host.exited || host.crashed) return;
    }
  }
}

// ---- modules
const ENDS = ['', '.ts', '.js', '.mjs', '.cjs', '.tsx', '.jsx', '.mts', '.cts', '.json', '/index.ts', '/index.js', '/index.mjs', '/index.tsx', '/index.json'];
let loaded = {}, esm = {}, wanted = {};
host.load = (what, from) => load(what, from || job.main);
const isFile = name => Object.prototype.hasOwnProperty.call(job.files, name);
function near(name) {
  name = path.normalize(name).replace(/^\/+/, '').replace(/\/$/, '');
  if (name === '.') name = '';
  for (const e of ENDS) { const n = name ? name + e : e.replace(/^[/]/, ''); if (n && isFile(n)) return n; }
  const other = name.replace(/\.(m|c)?js(x)?$/, '');
  if (other !== name) for (const e of ['.ts', '.tsx', '.mts', '.cts']) if (isFile(other + e)) return other + e;
  return null;
}
let aliases = null;
function alias(what) {      // tsconfig's paths and baseUrl, package.json's _moduleAliases, the names of the packages of a workspace
  if (!aliases) {
    aliases = [];
    for (const name of Object.keys(job.files).filter(x => /(^|\/)(tsconfig[^/]*|jsconfig|package)\.json$/.test(x))) {
      let c;
      try { c = JSON.parse(fs.readFileSync(job.files[name], 'utf8').replace(/^\uFEFF/, '').replace(/("(?:[^"\\]|\\.)*")|\/\/[^\n]*|\/\*[\s\S]*?\*\//g, (m, s) => s || '').replace(/,(\s*[}\]])/g, '$1')); } catch { continue; }
      const folder = path.dirname(name), o = c.compilerOptions || {}, base = path.join(folder, o.baseUrl || '.');
      for (const [k, v] of Object.entries(o.paths || {})) for (const to of v) aliases.push([k.replace(/\*$/, ''), k.endsWith('*'), path.join(base, to.replace(/\*$/, ''))]);
      for (const [k, w] of Object.entries({ ...c._moduleAliases, ...c.imports })) { const v = w && typeof w === 'object' ? w.default || w.import || w.node : w; if (typeof v === 'string') aliases.push([k.replace(/\*$/, ''), true, path.join(folder, v.replace(/\*.*$/, '')), (v.split('*')[1] || '')]); }
      if (o.baseUrl) aliases.push(['', true, base]);
      if (typeof c.name === 'string' && /(^|\/)package\.json$/.test(name) && folder !== '.') {      // its built files are not in the repository, their sources are
        const src = x => String(x).replace(/^\.\//, '').replace(/^(?:dist|build|lib|out)\//, 'src/').replace(/\.d\.ts$|\.[mc]?[jt]s$/, ''), to = x => typeof x === 'string' ? x : x && typeof x === 'object' ? to(x.import || x.default || x.require || x.node || x.types) : '';
        for (const [k, v] of Object.entries(c.exports && typeof c.exports === 'object' ? c.exports : {})) if (/^\.\/[^*]+$/.test(k) && to(v)) aliases.push([c.name + k.slice(1), false, path.join(folder, src(to(v)))]);
        for (const x of [to(c.exports && c.exports['.'] || c.exports), c.source, c.main, 'src/index', 'index', 'src/main'].filter(x => typeof x === 'string' && x)) aliases.push([c.name, false, path.join(folder, src(x))]);
        aliases.push([c.name + '/', true, folder], [c.name + '/', true, path.join(folder, 'src')]);
      }
    }
  }
  for (const [from, open, to, end] of aliases) if (open ? what.startsWith(from) : what === from) { const f = near(path.join(to, what.slice(from.length) + (end || ''))); if (f) return f; }
  return null;
}
function resolve(what, from) {      // a file of the repository, or null
  what = String(what).replace(/^file:\/\//, '');
  if (what.startsWith(FOLDER)) return near(what.slice(FOLDER.length));
  if (/^\.{0,2}\//.test(what) || what === '.' || what === '..') {
    const name = what.startsWith('/') ? what : path.join(path.dirname(from), what), found = near(name);
    if (found) return found;
    const folder = path.dirname(path.normalize(name)), stem = path.basename(name).replace(/\.(js|ts|json|mjs)$/, '').toLowerCase();       // config.example.js for config.js
    return Object.keys(job.files).find(x => path.dirname(x) === folder && path.basename(x).toLowerCase() !== path.basename(from).toLowerCase() &&
      new RegExp(`^[._-]?(?:(?:example|sample|default|template)[._-])?${stem.replace(/[^\w]/g, '\\$&')}[._-]?(?:example|sample|default|template|dist|public)?\\.(?:js|ts|json|mjs)(?:\\.(?:example|sample|dist))?$`).test(path.basename(x).toLowerCase())) || null;
  }
  return alias(what);
}
// [DECORATORS] V8 has none: what a framework hangs on a class or a field in front of it is taken away, the class stays
function undecorated(text) {
  const rx = /(^[ \t]*|[(,;{}]\s*|\)\s*)@([A-Za-z_$][\w$.]*)/gm;
  let out = '', at = 0, m;
  while ((m = rx.exec(text))) {
    if (m.index < at) { rx.lastIndex = at; continue; }
    let i = m.index + m[0].length;
    if (text[i] === '(') for (let depth = 0, q = null; i < text.length; i++) {
      const c = text[i];
      if (q) { if (c === '\\') i++; else if (c === q) q = null; } else if (c === '"' || c === '\'' || c === '`') q = c; else if (c === '(') depth++; else if (c === ')' && !--depth) { i++; break; }
    }
    out += text.slice(at, m.index) + m[1]; at = i; rx.lastIndex = Math.max(i - 1, m.index + 1);
  }
  return out + text.slice(at);
}
const sources = {};
function source(name) {
  if (sources[name]) return sources[name];
  let text = fs.readFileSync(job.files[name], 'utf8').replace(/^\uFEFF/, '').replace(/^#!.*/, '');
  const typed = /\.[mc]?tsx?$/.test(name) || /\.(ts|tsx)\.(example|sample)$/.test(name);
  if (typed) {
    const full = /@[A-Za-z_$]/.test(text) && /["'](?:@nestjs\/|nest-commander|typedi|tsyringe|inversify|typeorm)/.test(text), late = /constructor\s*\([^{;]*?\b(?:private|public|protected|readonly)\s/.test(text) && /^[ \t]*(?:[\w#$]+[ \t]+)*[\w#$]+[ \t]*[?!]?(?::[^=\n]*)?=[^\n]*\bthis\./m.test(text);
    if (full || late || /^\s*@\w/m.test(text)) { const plain = text; text = host.world.decorated(text, !full); try { nodeModule.stripTypeScriptTypes(text, { mode: 'transform' }); } catch { text = plain; } }      // [INJECTION]
    text = nodeModule.stripTypeScriptTypes(text.replace(/^(\s*)import\s+(\w+)\s*=\s*require\(/gm, '$1const $2 = require(').replace(/^export\s*=\s*/gm, 'module.exports = '), { mode: 'transform' });
    text = text.replace(/\n\/\/# sourceMappingURL=.*$/, '');
    if (/^\s*@\w/m.test(text)) for (let k = 0; k < 6 && /(^[ \t]*|[(,]\s*)@[A-Za-z_$]/m.test(text); k++) text = undecorated(text);
  }
  text = text.replace(/^export\s+(?!default\b|type\b)([\w$]+)\s*(?:,\s*[{]([^{}]*)[}])?\s+from(?=\s*["'])/gm, (all, one, more) => `export { default as ${one}${more ? ', ' + more : ''} } from`);      // `export X from` of Babel
  const module = !/\.(cjs|cts)$/.test(name) && (/^\s*(?:import\s*(?:[\w${*"']|\/\*)|export\s+(?:default|const|let|var|function|async|class|\{|\*)|export\{)/m.test(text) || /\.mjs$/.test(name)), whole = typed && module && /^module\.exports = /m.test(text);
  if (whole) text = text.replace(/^module\.exports = /m, 'export default ');      // `export = x`: import and require both get x itself
  if (typed && module) text = text.replace(/^([ \t]*import\s+)([\s\S]*?)(\s+from\s+["'][^"']+["'])/gm, (all, a, names, b) => {      // an import whose name nobody uses was a type
    if (/^type\b/.test(names)) return '';
    const rest = text.replace(all, ''), used = n => new RegExp(`(?<![\\w$"']|(?<![.][.])[.])${n.replace(/\$/g, '\\$')}(?![\\w$"'])`).test(rest);
    const one = names.match(/^([\w$]+)?\s*,?\s*(?:\{([\s\S]*)\})?$/);
    if (!one) return all;
    const list = (one[2] || '').split(',').map(x => x.trim()).filter(x => x && !/^type\s/.test(x) && used(x.split(/\s+as\s+/).pop()));
    const main = one[1] && used(one[1]) ? one[1] : '';
    return main || list.length ? a + main + (main && list.length ? ', ' : '') + (list.length ? `{ ${list.join(', ')} }` : '') + b : '';
  });
  if (typed && module) text = text.replace(/^([ \t]*export\s*)\{([^{}]*)\}(?!\s*from)/gm, (all, a, names) => {      // a type of the file that is exported by name went with the types
    const rest = text.replace(all, '');
    return a + '{' + names.split(',').filter(x => { const n = x.trim().split(/\s+as\s+/)[0]; return n && (n === 'default' || new RegExp(`(?<![\\w$"']|(?<![.][.])[.])${n.replace(/\$/g, '\\$')}(?![\\w$"'])`).test(rest)); }).join(',') + '}';
  });
  return sources[name] = { text, module, whole };
}
// [UNKNOWN-PACKAGE] of the thousands of packages most have nothing to do with the market: one that is not here answers as a quiet one and
// is named in the result; one whose name speaks of prices, orders or signals ends the program, for its answers would be made up.
const TRADES = /ccxt|binance|bybit|kucoin|coinbase|kraken|bitfinex|bitmex|bitget|deribit|okx|okex|huobi|gate-?api|mexc|alpaca|oanda|polymarket|hyperliquid|uniswap|indicator|candle|signal|ta-?lib|technical|tradingview|exchange|trad(?:e|ing)|strateg|backtest|kline|ohlc|quote|ticker|market|broker|finance|stock|(?:^|[-_/])ta(?:$|[-_/])/i;
const TELLS = /tele|notif|discord|slack|mail|logg|^logs?$|messag|^sms|webhook|firebase|service-?account/i;      // a file the repository leaves out: what tells people something may stay silent
function load(what, from) {      // what require gives
  const plain = String(what).replace(/^(?:node|npm|jsr):\/?/, '').replace(/^https?:\/\/(?:esm\.sh|cdn\.skypack\.dev|unpkg\.com|cdn\.jsdelivr\.net\/npm|deno\.land\/x|deno\.land\/std[^/]*|jspm\.dev)\/(?:v\d+\/)?/, '').replace(/^(@[^/]+\/[^/@]+|[^/@]+)@[^/]*/, '$1').replace(/\/(?:mod|index)\.[jt]s$|\?.*$/, '');
  if (!/^[./]/.test(what) || !/\w/.test(what)) {
    const got = host.world.pack(plain, from);
    if (got !== undefined) return got;
  }
  const name = resolve(what, from);
  if (name) return run(name);
  if (/^[./]/.test(what)) {
    const asked = host.world.absent(String(what), from);
    if (asked !== undefined) return asked;
  }
  host.lacks(plain);
  const file = /^[./]/.test(what), stem = file ? path.basename(plain) : plain;
  if (file && !TELLS.test(stem) || TRADES.test(stem)) throw new MissingModule(what);
  return host.world.silence(plain);
}
function compiled(name, make) { try { return make(); } catch (e) { if (e && e.name === 'SyntaxError' && !String(e.message).includes(name)) e.message += ` in ${name}`; throw e; } }
function run(name) {
  if (loaded[name]) return loaded[name].exports;
  if (/[.](?:png|jpe?g|gif|svg|ico|webp|css|scss|less|woff2?|ttf|mp3|wav)$/i.test(name)) return (loaded[name] = { exports: '/' + name }).exports;      // a picture is its address
  if (/\.json(\.\w+)?$/.test(name)) { loaded[name] = { exports: host.world.settingsFile(name, host.parse(fs.readFileSync(job.files[name], 'utf8').replace(/^\uFEFF/, ''))) }; return loaded[name].exports; }
  const s = source(name);
  if (s.module) {
    const m = build(name);
    if (m.status === 'unlinked' || m.status === 'linked') start(m);
    if (m.status === 'errored') throw m.error;
    return s.whole ? m.namespace.default : m.namespace;
  }
  const m = loaded[name] = { exports: vm.runInContext('({})', host.context), id: name, filename: FOLDER + name, children: [], loaded: false, paths: [] };
  const f = compiled(name, () => vm.runInContext(`(function (exports, require, module, __filename, __dirname) {${s.text}\n})`, host.context, { filename: FOLDER + name, importModuleDynamically: what => dynamic(what, name) }));
  const require = host.world.requirer(what => load(what, name), what => FOLDER + (resolve(what, name) || what), m, host.main);
  if (!host.main) { host.main = m; require.main = m; }
  try { f.call(m.exports, m.exports, require, m, FOLDER + name, path.dirname(FOLDER + name)); } catch (e) { delete loaded[name]; throw e; }
  m.loaded = true;
  return m.exports;
}
const imports = text => {      // {module: [names asked of it]}
  const out = {};
  for (const m of text.matchAll(/^\s*(?:import|export)\s+(?:([\w$]+)\s*,?\s*)?(?:\{([^}]*)\}|\*\s*(?:as\s+[\w$]+)?)?\s*from\s*["']([^"']+)["']/gm)) (out[m[3]] ||= []).push(...(m[2] || '').split(',').map(x => x.trim().split(/\s+as\s+/)[0]).filter(Boolean));
  return out;
};
function synthetic(key, value, names) {
  const plain = value !== null && (typeof value === 'object' || typeof value === 'function');
  const own = plain && !host.world.isQuiet(value) ? Object.keys(value).concat(typeof value === 'function' ? Object.getOwnPropertyNames(value).filter(x => !['length', 'name', 'prototype', 'caller', 'arguments'].includes(x)) : []) : [];
  const all = [...new Set(['default', '__star', ...own.filter(x => /^[\w$]+$/.test(x)), ...names])];
  return new vm.SyntheticModule(all, function () {
    for (const n of all) this.setExport(n, n === '__star' ? value : n === 'default' ? (plain && !host.world.isQuiet(value) && value.__esModule && 'default' in value ? value.default : value) : plain ? value[n] : undefined);
  }, { context: host.context, identifier: key });
}
function build(name) {
  if (esm[name]) return esm[name];
  const s = source(name);
  let text = s.text;
  const give = (n, v) => new RegExp(`(?:const|let|var|function|class)\\s+(?:\\{[^}]*\\b)?${n}\\b|import\\s+(?:\\{[^}]*\\b)?${n}\\b`).test(text) ? '' : `const ${n} = ${v};`;
  text = `${give('__filename', JSON.stringify(FOLDER + name))}${give('__dirname', JSON.stringify(path.dirname(FOLDER + name)))}${give('require', 'import.meta.require')}${give('module', '{exports: {}}')}` + text;
  text = text.replace(/(^|[;\n])(\s*)import\s*\*\s*as\s+([\w$]+)\s+from\s*(["'][^"']+["'])/g, (all, a, b, n, from) => { const what = from.slice(1, -1), to = /^[./]/.test(what) || !host.world.knows(what) ? resolve(what, name) : null; return to && !/\.json/.test(to) ? all : `${a}${b}import { __star as ${n} } from ${from}`; });       // all of a package
  if (wanted[name]) text += `\n;const __none = undefined; export { ${[...wanted[name]].map(n => `__none as ${n}`).join(', ')} };`;
  const m = esm[name] = compiled(name, () => new vm.SourceTextModule(text, {
    context: host.context, identifier: FOLDER + name, importModuleDynamically: what => dynamic(what, name),
    initializeImportMeta(meta) {
      meta.url = 'file://' + FOLDER + name; meta.filename = FOLDER + name; meta.dirname = meta.dir = path.dirname(FOLDER + name); meta.path = FOLDER + name; meta.file = path.basename(name); meta.env = host.world.env; meta.main = name === job.main;
      meta.require = host.world.requirer(what => load(what, name), what => what, null, null); meta.resolve = what => 'file://' + FOLDER + (resolve(what, name) || what);
    },
  }));
  const asked = imports(s.text);
  m.linkRequests(m.moduleRequests.map(r => {
    const to = /^[./]/.test(r.specifier) || !host.world.knows(r.specifier.replace(/^node:/, '')) ? resolve(r.specifier, name) : null;
    if (to && !/\.json/.test(to) && source(to).module) return build(to);
    return synthetic(r.specifier, load(r.specifier, name), asked[r.specifier] || []);
  }));
  return m;
}
function start(m) {
  m.instantiate();
  const p = m.evaluate();
  p.then(undefined, () => {});
  return p;
}
async function dynamic(what, from) {
  const to = resolve(what, from);
  if (to && !/\.json/.test(to) && source(to).module) { const m = build(to); if (m.status === 'unlinked' || m.status === 'linked') await start(m); return m; }
  const m = synthetic(what, load(what, from), []);
  await m.link(() => {});
  await m.evaluate();
  return m;
}

function fresh() {      // a new process: nothing of an earlier start is left but the disk
  loaded = {}; esm = {}; timers = []; immediates = []; host.sockets.clear(); host.mail = []; host.main = null; host.serving = false; host.exited = host.crashed = false;
  host.context = vm.createContext({});
  host.parse = vm.runInContext('JSON.parse', host.context);
  const part = name => vm.runInContext(`(${fs.readFileSync(path.join(HERE, name), 'utf8').replace(/^[^]*?'use strict';/, '')}\n)`, host.context, { filename: name });
  host.world = part('live_world.js')(host);
  for (const name of ['live_net.js', 'live_packages.js', 'live_data.js', 'live_web.js', 'live_clients.js', 'live_nest.js']) part(name)(host, host.world);
}

// [HOST-FUNCTION] what the host lends the context has the host's own Function behind it (x.constructor.constructor): it builds nothing. No socket opens.
const no = function () { throw new Error('not available'); };
for (const f of [function () {}, async function () {}, function* () {}, async function* () {}]) Object.defineProperty(Object.getPrototypeOf(f), 'constructor', { value: no });
require('net').Socket.prototype.connect = no;
require('dgram').Socket.prototype.send = no;

process.on('unhandledRejection', e => { if (!(e instanceof Exit) && !(host.world && host.world.rejected(e))) host.error(e, 'promise'); });
process.on('uncaughtException', e => { if (!(e instanceof Exit)) { host.error(e, 'host'); host.crashed = true; } });

(async () => {
  host.call('now');
  for (;;) {
    let ended = null;
    for (let round = 0; ; round++) {
      fresh();
      try {
        if (source(job.main).module) { const p = start(build(job.main)); p.then(undefined, e => { if (!(e instanceof Exit)) { host.error(e, 'main'); host.crashed = true; } }); } else run(job.main);
      } catch (e) {
        const gone = e && e.name === 'SyntaxError' && String(e.message).match(/requested module '([^']+)' does not provide an export named '([^']+)'/);
        const at = gone && String(e.stack).match(/\/bot\/([^\n]+?):\d+/), lacks = to => to && !(wanted[to] && wanted[to].has(gone[2])) && !new RegExp(`export\\s*(?:\\{[^}]*(?<![\\w$])${gone[2]}(?![\\w$])|(?:async\\s+)?(?:const|let|var|function[*]?|class)\\s+${gone[2]}(?![\\w$]))`).test(source(to).text);
        const to = gone && gone[2] !== 'default' && round < 200 && [at && at[1], ...Object.keys(sources).filter(n => (imports(sources[n].text)[gone[1]] || []).includes(gone[2]))].map(n => n && resolve(gone[1], n)).find(lacks);
        if (to) { (wanted[to] ||= new Set()).add(gone[2]); continue; }       // a type under a value's name
        if (!(e instanceof Exit)) { host.error(e, 'main'); host.crashed = true; }
      }
      break;
    }
    await loop();
    ended = { crashed: !!host.crashed, exited: host.exited, placeholders: [...host.placeholders], missing: [...host.missing], serving: host.serving };
    if (!host.call('end', ended)) host.leave();
  }
})();
