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
function (host, world) {
// [INJECTION] A program built on NestJS (or typedi, tsyringe, inversify) starts nothing itself: its classes say in decorators what they need, and a container
// makes them. decorated() turns the decorators of a file into calls behind each class before the types go, with the types of its constructor; the container
// here makes every provider once, runs what a module does when it comes up, then its plans (@Cron, @Interval, @Timeout) and its page (live_web.js).
// TypeORM keeps its entities as rows in memory like live_data.js. A provider nobody declared is quiet.
const { EventEmitter, sleep, soon, lookup } = world, packs = world.packs, { rowsOf, same, order, copy, pattern, uuid } = world.data;
const pack = (names, make) => { for (const n of names.split(' ')) { packs[n] = make; world.quiet.delete(n); } };
const own = x => Object.assign(x, { default: x });

// ---- reading decorators
const after = (before, c) => /\s/.test(c) || c === '!' && /[\w$)\]]/.test(before) ? before : c;      // `x!` is x
const word = c => c !== undefined && /[\w$]/.test(c);
function skip(t, i, before) {      // the place behind a string, a comment, a regular expression; i itself where none begins
  const c = t[i];
  if (c === '/' && t[i + 1] === '/') { const n = t.indexOf('\n', i); return n < 0 ? t.length : n; }
  if (c === '/' && t[i + 1] === '*') { const n = t.indexOf('*/', i + 2); return n < 0 ? t.length : n + 2; }
  if (c === '"' || c === '\'' || c === '`') { for (i++; i < t.length && t[i] !== c; i++) { if (t[i] === '\\') i++; else if (c === '`' && t[i] === '$' && t[i + 1] === '{') i = close(t, i + 1) - 1; } return i + 1; }
  if (c === '/' && (/[(=,:[!&|?{};>]/.test(before) || /(?<![\w$.])(?:return|typeof|case|in|of|void)\s*$/.test(t.slice(Math.max(0, i - 12), i)))) { let set = false; for (i++; i < t.length && (set || t[i] !== '/') && t[i] !== '\n'; i++) { if (t[i] === '\\') i++; else if (t[i] === '[') set = true; else if (t[i] === ']') set = false; } return i + 1; }
  return i;
}
function close(t, i) {      // behind the bracket that closes the one at i
  let depth = 0, before = '(';
  while (i < t.length) {
    const j = skip(t, i, before);
    if (j > i) { if (t[i] !== '/' || !/[/*]/.test(t[i + 1])) before = 'a'; i = j; continue; }
    const c = t[i++];
    if ('([{'.includes(c)) depth++; else if (')]}'.includes(c) && !--depth) return i;
    before = after(before, c);
  }
  return i;
}
const blank = s => s.replace(/[^\n]/g, '');
const space = (t, i) => { for (;;) { while (i < t.length && /\s/.test(t[i])) i++; const j = t[i] === '/' && /[/*]/.test(t[i + 1] || '') ? skip(t, i, 'a') : i; if (j === i) return i; i = j; } };
function one(t, i) { let n = i + 1; while (n < t.length && /[\w$.]/.test(t[n])) n++; if (t[n] === '<') { const e = typeEnd(t, n, '('); if (t[e] === '(') n = e; } if (t[n] === '(') n = close(t, n); return [t.slice(i + 1, n), n]; }      // @Name<Type>(...)
function typeEnd(t, i, stops) {      // where a type ends
  let depth = 0, before = ':';
  for (; i < t.length; i++) {
    const j = skip(t, i, 'a'); if (j > i) { i = j - 1; before = 'a'; continue; }
    const c = t[i];
    if (!depth && c === '(' && stops.includes('(')) return i;
    if (c === '<') depth++; else if (c === '>' && t[i - 1] !== '=') depth--;
    else if ('([{'.includes(c)) { if (!depth && c === '{' && stops.includes('{') && !/[:|&(,>]/.test(before === '>' && t.slice(0, i).trimEnd().endsWith('=>') ? '(' : before === '>' ? 'a' : before)) return i; i = close(t, i) - 1; before = ')'; continue; }
    else if (!depth && (stops.includes(c) && !(c === '=' && t[i + 1] === '>') || c === '\n' && stops.includes('\n') && !/[:|&(,=]/.test(before) && !/^\s*[|&.]/.test(t.slice(i, i + 40)))) return i;
    if (!/\s/.test(c)) before = c;
  }
  return i;
}
let shapes = new Set();      // the file's own types: no value stands behind them
const typeName = s => { const p = String(s || '').replace(/\/\*[^]*?\*\//g, '').split('|').map(x => x.trim()).filter(x => !/^(null|undefined)$/.test(x)); const m = p.length === 1 && /^([A-Za-z_$][\w$.]*)\s*(<[^]*>)?$/.exec(p[0]); if (!m) return /^(string|number|boolean)$/.test(p[0]) ? p[0][0].toUpperCase() + p[0].slice(1) : 'undefined'; return { string: 'String', number: 'Number', boolean: 'Boolean', any: 'undefined', unknown: 'undefined', object: 'undefined', bigint: 'BigInt', void: 'undefined', never: 'undefined', symbol: 'Symbol', true: 'Boolean', false: 'Boolean', this: 'undefined', typeof: 'undefined', keyof: 'undefined' }[m[1]] || (shapes.has(m[1]) ? 'undefined' : m[1]); };
const lazy = l => `[${l.map(x => `() => (${x})`).join(', ')}]`;
function params(t) {      // the parameters between the brackets: [their text without decorators, [{type, decorators}]]
  let out = '', at = 0, i = 0, depth = 0, list = [], now = { deco: [] };
  const end = n => { const m = /^\s*(?:(?:public|private|protected|readonly|override)\s+)*(?:\.\.\.)?([\w$]+|\{[^]*?\}|\[[^]*?\])\s*\??\s*(?::([^]*))?$/.exec(now.plain.replace(/\/\*[^]*?\*\/|\/\/[^\n]*/g, '')); if (now.plain.trim() || now.deco.length) list.push({ name: m && /^[\w$]+$/.test(m[1]) ? m[1] : '', type: typeName(m && m[2] ? m[2].slice(0, typeEnd(m[2], 0, '=')) : ''), deco: now.deco, held: /^\s*(?:public|private|protected|readonly|override)\s/.test(now.plain.replace(/\/\*[^]*?\*\/|\/\/[^\n]*/g, '')) }); now = { deco: [], plain: '' }; return n; };
  now.plain = '';
  while (i < t.length) {
    const j = skip(t, i, 'a');
    if (j > i) { now.plain += t.slice(i, j); i = j; continue; }
    const c = t[i];
    if (c === '@' && !depth && /[A-Za-z_$]/.test(t[i + 1])) { const [e, n] = one(t, i); now.deco.push(e); out += t.slice(at, i) + blank(t.slice(i, n)); at = i = n; continue; }
    if ('([{'.includes(c)) { const n = close(t, i); now.plain += t.slice(i, n); i = n; continue; }
    if (c === '<') depth++; else if (c === '>' && t[i - 1] !== '=') depth--;
    if (c === ',' && depth <= 0) { end(); i++; depth = 0; continue; }
    now.plain += c; i++;
  }
  end();
  return [out + t.slice(at), list];
}
function members(t) {      // a class body: [its text without decorators, its description]; what a field reads from a property of the constructor is read after that is set, as TypeScript does it
  let i = 0, ctor = null, body = -1;
  const cuts = [], needs = [];
  const methods = [], fields = [];
  while (i < t.length) {
    i = space(t, i);
    if (t[i] === ';') { i++; continue; }
    const deco = [];
    while (t[i] === '@') { const [e, n] = one(t, i); deco.push(e); cuts.push([i, n, blank(t.slice(i, n))]); i = space(t, n); }
    if (i >= t.length) break;
    const rx = /(?:(?:public|private|protected|static|async|readonly|override|abstract|declare|get|set|accessor)\s+(?![(:=;?!<]))*\*?\s*/y; rx.lastIndex = i; const mods = (rx.exec(t) || [''])[0];
    i += mods.length;
    let n = i;
    if (t[i] === '[') n = close(t, i); else if (t[i] === '"' || t[i] === '\'') n = skip(t, i, 'a'); else while (n < t.length && /[\w$#]/.test(t[n])) n++;
    if (n === i) { if (t[i] === '{') { i = close(t, i); continue; } i++; continue; }
    const name = t.slice(i, n); i = space(t, n);
    if (name === 'static' && t[i] === '{') { i = close(t, i); continue; }
    if (t[i] === '<') { i = space(t, typeEnd(t, i, '(')); }
    if (t[i] === '?' || t[i] === '!') i = space(t, i + 1);
    if (t[i] === '(') {
      const e = close(t, i), [plain, list] = params(t.slice(i + 1, e - 1));
      cuts.push([i + 1, e - 1, plain]); i = space(t, e);
      if (t[i] === ':') i = typeEnd(t, i + 1, '{;');
      const full = t[i] === '{', from = i + 1;
      i = full ? close(t, i) : i + 1;
      if (name === 'constructor') { if (full) { ctor = list; const s = /(?<![\w$.])super\s*\(/g; s.lastIndex = from; const m = s.exec(t); body = m && m.index < i ? close(t, m.index + m[0].length - 1) : from; } } else if (full && (deco.length || list.some(p => p.deco.length))) methods.push({ name, still: /\bstatic\b/.test(mods), deco, list });
      continue;
    }
    let type = '';
    if (t[i] === ':') { const e = typeEnd(t, i + 1, '=;\n'); type = t.slice(i + 1, e); i = space(t, e); }
    if (t[i] === '=') { const from = i; let before = '=', last = i; for (i++; i < t.length;) { const j = skip(t, i, before); if (j > i) { if (t[i] !== '/' || !/[/*]/.test(t[i + 1])) { before = 'a'; last = j; } i = j; continue; } const c = t[i]; if (c === ';') break; if ('([{'.includes(c)) { last = i = close(t, i); before = ')'; continue; } if (c === '\n' && !/[=+\-*/%&|?:,.(<>!]/.test(before) && !/^\s*(?:[.?:+\-*/&|=,)<>]|as\b|satisfies\b)/.test(t.slice(i, i + 60))) break; if (!/\s/.test(c)) { before = after(before, c); last = i + 1; } i++; } if (!/\bstatic\b/.test(mods) && /^#?[\w$]+$/.test(name)) needs.push([from, last, name]); }
    if (deco.length) fields.push({ name, deco, type: typeName(type) });
  }
  const say = s => /^[\w$]+$/.test(s) ? JSON.stringify(s) : /^['"]/.test(s) ? s : 'null';
  const parts = [ctor ? `ctor: { types: ${lazy(ctor.map(p => p.type))}, names: ${JSON.stringify(ctor.map(p => p.name))}, deco: [${ctor.map(p => lazy(p.deco)).join(', ')}] }` : '', methods.length ? `methods: [${methods.map(m => `{ name: ${say(m.name)}, still: ${m.still}, deco: ${lazy(m.deco)}, types: ${lazy(m.list.map(p => p.type))}, args: [${m.list.map(p => lazy(p.deco)).join(', ')}] }`).join(', ')}]` : '',
    fields.length ? `fields: [${fields.map(f => `{ name: ${say(f.name)}, deco: ${lazy(f.deco)}, type: () => ${f.type} }`).join(', ')}]` : ''].filter(Boolean);
  const held = (ctor || []).filter(p => p.held && p.name).map(p => p.name), late = held.length ? needs.filter(([a, b]) => new RegExp(`\\bthis\\s*[?!]?\\.\\s*(?:${held.map(n => n.replace(/\$/g, '\\$')).join('|')})(?![\\w$])`).test(t.slice(a, b))) : [];
  late.forEach(([a, b, name], k) => cuts.push([a, b, `; #late${k} = () => { this.${name} ${t.slice(a, b)}; }`]));
  if (late.length) cuts.push([body, body, `;${late.map((x, k) => `this.#late${k}();`).join('')}`]);
  cuts.sort((a, b) => a[0] - b[0]);
  let out = '', at = 0; for (const [a, b, s] of cuts) { out += t.slice(at, a) + s; at = b; }
  return [out + t.slice(at), parts.length ? `{ ${parts.join(', ')} }` : '{}'];
}
world.decorated = (t, only) => {      // only: the decorators go and nobody calls them
  let out = '', at = 0, i = 0, found = [], before = ';';
  shapes = new Set([...t.matchAll(/^[ \t]*(?:export\s+)?(?:declare\s+)?(?:type|interface)\s+([\w$]+)/gm)].map(m => m[1]).filter(n => !new RegExp(`\\b(?:class|const|enum|function)\\s+${n.replace(/\$/g, '\\$')}(?![\\w$])`).test(t)));
  const head = /(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([\w$]+)/y;
  while (i < t.length) {
    const j = skip(t, i, before);
    if (j > i) { if (t[i] !== '/' || !/[/*]/.test(t[i + 1])) before = 'a'; i = j; continue; }
    const c = t[i];
    if (c === '@' && /[A-Za-z_$]/.test(t[i + 1] || '') && !/[\w$)\]'"]/.test(t[i - 1] || ' ')) { const [e, n] = one(t, i); found.push(e); out += t.slice(at, i) + blank(t.slice(i, n)); at = i = n; continue; }
    if ('edac'.includes(c) && !word(t[i - 1]) && t[i - 1] !== '.') {
      head.lastIndex = i; const m = /[(=,:?&|[>]/.test(before) && !found.length || /\b(?:return|new)\s+$/.test(t.slice(Math.max(0, i - 12), i)) ? null : head.exec(t);      // a class inside an expression has no place for a call behind it
      if (m) {
        let b = i + m[0].length;
        while (b < t.length && t[b] !== '{') { const k = skip(t, b, 'a'); if (k > b) b = k; else if (t[b] === '(' || t[b] === '[') b = close(t, b); else if (t[b] === '<') { let d = 0; for (; b < t.length; b++) { if (t[b] === '<') d++; else if (t[b] === '>' && t[b - 1] !== '=' && !--d) { b++; break; } } } else b++; }
        const e = close(t, b), [text, about] = members(t.slice(b + 1, e - 1));
        out += t.slice(at, b + 1) + text + '}';
        if (!only && (found.length || about !== '{}')) out += `;__decorate_class(() => ${m[1]}, ${lazy(found)}, ${about});`;
        at = i = e; found = []; before = '}'; continue;
      }
    }
    if (c === ';' || c === '=') found = [];
    before = after(before, c);
    i++;
  }
  return out + t.slice(at);
};

// ---- what the decorators say of a class
const META = new WeakMap(), store = new WeakMap();
const M = c => { let m = META.get(c); if (!m) META.set(c, m = { inject: {}, fields: [], routes: [], plans: [], args: {}, cols: {}, rel: {}, hooks: {} }); return m; };
const keep = (k, v, t, p) => { let m = store.get(t); if (!m) store.set(t, m = new Map()); m.set(String(p) + '|' + String(k), v); }, recall = (k, t, p) => { for (let x = t; x && (typeof x === 'object' || typeof x === 'function'); x = Object.getPrototypeOf(x)) { const m = store.get(x), n = String(p) + '|' + String(k); if (m && m.has(n)) return m.get(n); } return undefined; };
Object.assign(Reflect, { defineMetadata: keep, getMetadata: recall, getOwnMetadata: recall, hasMetadata: (...a) => recall(...a) !== undefined, hasOwnMetadata: (...a) => recall(...a) !== undefined, metadata: (k, v) => (t, p) => keep(k, v, t, p) });
pack('reflect-metadata', () => own({}));
const safe = f => { try { return f(); } catch (e) { if (e && e.name === 'ReferenceError') return undefined; throw e; } };      // a type that went with the types
Object.defineProperty(globalThis, '__decorate_class', { enumerable: false, value: (get, deco, about) => {
  const C = safe(get); if (typeof C !== 'function') return;
  const m = M(C), P = C.prototype, call = (f, ...a) => typeof f === 'function' && !world.isQuiet(f) ? f(...a) : undefined;
  if (about.ctor) { m.types = () => about.ctor.types.map(safe); m.names = about.ctor.names; about.ctor.deco.forEach((l, i) => l.forEach(d => call(safe(d), C, undefined, i))); keep('design:paramtypes', about.ctor.types.map(safe), C, undefined); }
  for (const f of about.fields || []) { m.kinds = { ...m.kinds, [f.name]: f.type }; keep('design:type', safe(f.type), P, f.name); for (const d of [...f.deco].reverse()) call(safe(d), P, f.name); }
  for (const f of about.methods || []) { const on = f.still ? C : P, d = Object.getOwnPropertyDescriptor(on, f.name); f.args.forEach((l, i) => l.forEach(x => call(safe(x), on, f.name, i))); if (!d) continue; let now = d; for (const x of [...f.deco].reverse()) { const r = call(safe(x), on, f.name, now); if (r && typeof r === 'object' && ('value' in r || 'get' in r)) now = r; } Object.defineProperty(on, f.name, now); }
  for (const d of [...deco].reverse()) call(safe(d), C);
} });
const typesOf = C => { for (let c = C; typeof c === 'function' && c !== Function.prototype; c = Object.getPrototypeOf(c)) { const m = META.get(c); if (m && m.types) return m; if (/^class[^{]*\{[^]*?\bconstructor\s*\(/.test(Function.prototype.toString.call(c)) && !(m && m.types)) return null; } return null; };
const fieldsOf = C => { const out = []; for (let c = C; typeof c === 'function' && c !== Function.prototype; c = Object.getPrototypeOf(c)) if (META.has(c)) out.push(...META.get(c).fields); return out; };
const planned = C => { const out = []; for (let c = C; typeof c === 'function' && c !== Function.prototype; c = Object.getPrototypeOf(c)) if (META.has(c)) out.push(...META.get(c).plans); return out; };
const nothing = function () { return new.target ? undefined : () => {}; };      // a decorator that only tells other tools something, or a class with nothing in it
const inject = token => (t, name, i) => { if (name === undefined) M(t).inject[i] = token; else M(t.constructor).fields.push([name, token]); };

// ---- the container
class Container {
  constructor() { this.known = new Map(); this.made = new Map(); this.busy = new Map(); this.controllers = new Set(); this.list = []; }
  add(p) { if (!p) return; if (typeof p === 'function') { if (!this.known.has(p)) { this.known.set(p, { useClass: p }); this.list.push(p); } } else if (p.provide !== undefined) { if (!this.known.has(p.provide)) this.list.push(p.provide); this.known.set(p.provide, p); } }
  plain(token) { return token && token.forwardRef ? token.forwardRef() : token; }
  late(token) { const at = () => this.made.get(token); return new Proxy({}, { get: (o, k) => { const x = at(); if (!x) return k === 'then' ? undefined : world.silence(String(k)); const v = x[k]; return typeof v === 'function' ? v.bind(x) : v; }, set: (o, k, v) => { const x = at(); if (x) x[k] = v; return true; }, has: (o, k) => { const x = at(); return !!x && k in x; } }); }      // two that need each other
  absent(token, name) { const v = typeof token === 'string' ? lookup(token) : undefined; if (v !== undefined) return v; return world.silence(String(typeof token === 'function' ? token.name : typeof token === 'string' ? token : name || 'provider')); }
  async get(token, name, way = []) {
    token = this.plain(token);
    if (this.made.has(token)) return this.made.get(token);
    if (way.includes(token)) return this.late(token);
    if (this.busy.has(token)) return this.busy.get(token);
    const p = this.known.get(token) || (typeof token === 'function' && !/^(String|Number|Boolean|Object|Array|Function|Date|Map|Promise)$/.test(token.name) && /^class\b/.test(Function.prototype.toString.call(token)) ? { useClass: token } : null);
    if (!p) return this.absent(token, name);
    const go = (async () => {
      let x;
      if ('useValue' in p) x = p.useValue; else if (p.useExisting) x = await this.get(p.useExisting, name, [...way, token]);
      else if (p.useFactory) { const args = []; for (const t of p.inject || []) args.push(await this.get(t && t.token !== undefined && 'optional' in t ? t.token : t, '', [...way, token])); x = await p.useFactory(...args); }
      else x = await this.make(p.useClass || token, [...way, token]);
      this.made.set(token, x);
      return x;
    })();
    this.busy.set(token, go);
    try { return await go; } finally { this.busy.delete(token); }
  }
  async make(C, way) {
    const m = typesOf(C), args = [];
    if (m) { const own = { ...m.inject, ...(META.has(C) ? META.get(C).inject : {}) }, types = m.types(); for (let i = 0; i < types.length; i++) args.push(await this.get(i in own ? own[i] : types[i], m.names[i], way)); }
    const x = new C(...args);
    for (const [name, token] of fieldsOf(C)) if (x[name] === undefined) x[name] = await this.get(token !== undefined ? token : safe(M(C).kinds && M(C).kinds[name] || (() => undefined)), name, way);
    return x;
  }
  now(token, name, way = []) {      // the same without waiting, for the small containers
    token = this.plain(token); if (this.made.has(token)) return this.made.get(token); if (way.includes(token)) return this.late(token);
    const p = this.known.get(token) || (typeof token === 'function' ? { useClass: token } : null); if (!p) return this.absent(token, name); let x; const next = [...way, token];
    if ('useValue' in p) x = p.useValue; else if (p.useToken) x = this.now(p.useToken, name, next); else if (p.useFactory) x = p.useFactory(this.face || this); else { const C = p.useClass || token, m = typesOf(C), own = m ? { ...m.inject, ...(META.has(C) ? META.get(C).inject : {}) } : {}; x = new C(...(m ? m.types().map((t, i) => this.now(i in own ? own[i] : t, m.names[i], next)) : [])); for (const [n, t] of fieldsOf(C)) if (x[n] === undefined) x[n] = this.now(t !== undefined ? t : safe(M(C).kinds[n] || (() => undefined)), n, next); }
    this.made.set(token, x); return x;
  }
}
pack('typedi', () => { const c = new Container(); const Container_ = { get: t => c.now(t), set: (t, v) => { if (t && t.id !== undefined) c.made.set(t.id, 'value' in t ? t.value : t.factory ? t.factory(c) : c.now(t.type)); else c.made.set(t, v); }, has: t => c.made.has(t), reset() { c.made.clear(); }, of() { return this; } }; return Object.assign({ default: Container_, Container: Container_, Service: o => C => { const id = o && (o.id || typeof o === 'string' && o); if (id) c.known.set(id, { useClass: C }); }, Inject: t => inject(typeof t === 'function' && !/^class/.test(String(t)) ? { forwardRef: t } : t), Token: class { constructor(n) { this.name = n; } } }, { __esModule: true }); });
pack('tsyringe', () => { const c = new Container(), reg = (t, p) => { c.known.set(t, typeof p === 'function' ? { useClass: p } : p); return face; }, face = { resolve: t => c.now(t), register: reg, registerSingleton: (t, C) => reg(t, C || t), registerInstance: (t, v) => reg(t, { useValue: v }), registerType: (t, C) => reg(t, C), isRegistered: t => c.known.has(t), clearInstances() { c.made.clear(); }, reset() {}, createChildContainer: () => face }; c.face = face; return own({ container: face, injectable: nothing, singleton: nothing, scoped: nothing, autoInjectable: nothing, registry: nothing, inject: t => inject(t), injectAll: t => inject(t), delay: f => ({ forwardRef: f }), Lifecycle: {}, instanceCachingFactory: f => f }); });
pack('inversify', () => { class Box { constructor() { this.c = new Container(); this.c.face = this; } bind(t) { const c = this.c, more = { inSingletonScope: () => more, inTransientScope: () => more, inRequestScope: () => more, whenTargetNamed: () => more, onActivation: () => more }, set = p => { c.known.set(t, p); return more; }; return { to: C => set({ useClass: C }), toSelf: () => set({ useClass: t }), toConstantValue: v => set({ useValue: v }), toDynamicValue: f => set({ useFactory: () => f({ container: this, get: x => this.get(x) }) }), toService: s => set({ useToken: s }), toFactory: f => set({ useFactory: () => f({ container: this }) }) }; }
  get(t) { return this.c.now(t); } resolve(t) { return this.c.now(t); } async getAsync(t) { return this.get(t); } isBound(t) { return this.c.known.has(t); } load(...m) { for (const x of m) if (x && x.f) x.f(t => this.bind(t)); } unbind() {} rebind(t) { this.c.made.delete(t); return this.bind(t); } createChild() { return this; } snapshot() {} restore() {} } return own({ Container: Box, ContainerModule: class { constructor(f) { this.f = f; } }, AsyncContainerModule: class { constructor(f) { this.f = f; } }, injectable: nothing, inject: t => inject(t), named: nothing, optional: nothing, postConstruct: nothing, unmanaged: nothing, multiInject: t => inject(t), decorate() {}, LazyServiceIdentifier: class { constructor(f) { this.forwardRef = f; } } }); });

// ---- rxjs, as far as such programs go
class Observable {
  constructor(f) { this.f = f; }
  subscribe(a, b, c) { const o = typeof a === 'object' && a ? a : { next: a, error: b, complete: c }; let done = false, end; const s = { get closed() { return done; }, unsubscribe() { done = true; if (typeof end === 'function') end(); else if (end && end.unsubscribe) end.unsubscribe(); }, add() {} }, out = { next: v => { if (!done && o.next) o.next(v); }, error: e => { if (done) return; done = true; if (o.error) o.error(e); else host.error(e, 'stream'); }, complete: () => { if (done) return; done = true; if (o.complete) o.complete(); }, get closed() { return done; } }; try { end = this.f ? this.f(out) : undefined; } catch (e) { out.error(e); } return s; }
  pipe(...l) { return l.reduce((x, f) => f(x), this); } toPromise() { return lastOf(this, undefined, true); } forEach(f) { return new Promise((done, fail) => this.subscribe({ next: f, error: fail, complete: done })); }
}
class Subject extends Observable { constructor() { super(o => { if (this.had) this.had.forEach(v => o.next(v)); this.ears.add(o); return () => this.ears.delete(o); }); this.ears = new Set(); } next(v) { if (this.had) { this.had.push(v); while (this.had.length > this.most) this.had.shift(); } [...this.ears].forEach(o => o.next(v)); } error(e) { [...this.ears].forEach(o => o.error(e)); } complete() { [...this.ears].forEach(o => o.complete()); } asObservable() { return this; } unsubscribe() { this.ears.clear(); } }
class BehaviorSubject extends Subject { constructor(v) { super(); this.had = [v]; this.most = 1; } get value() { return this.had[0]; } getValue() { return this.had[0]; } }
class ReplaySubject extends Subject { constructor(n = 1e9) { super(); this.had = []; this.most = n; } }
const stream = x => x instanceof Observable ? x : x && typeof x.then === 'function' ? new Observable(o => { x.then(v => { o.next(v); o.complete(); }, e => o.error(e)); }) : new Observable(o => { for (const v of x || []) o.next(v); o.complete(); });
const firstOf = (s, o, all) => new Promise((done, fail) => { let x; x = s.subscribe({ next: v => { done(v); soon(() => x && x.unsubscribe()); }, error: fail, complete: () => o && 'defaultValue' in o ? done(o.defaultValue) : fail(new Error('no elements in sequence')) }); }), lastOf = (s, o, loose) => new Promise((done, fail) => { let v, any = loose; s.subscribe({ next: y => { v = y; any = true; }, error: fail, complete: () => any ? done(v) : o && 'defaultValue' in o ? done(o.defaultValue) : fail(new Error('no elements in sequence')) }); });
const op = f => (...a) => s => new Observable(o => { const r = f(o, ...a); const x = s.subscribe({ next: r.next || (v => o.next(v)), error: r.error || (e => o.error(e)), complete: r.complete || (() => o.complete()) }); return () => { x.unsubscribe(); if (r.end) r.end(); }; });
const inner = way => op((o, f) => { let open = 0, over = false, n = 0, now; const queue = [], run = v => { if (way === 'last' && now) { now.unsubscribe(); open = 0; } open++; now = stream(f(v, n++)).subscribe({ next: y => o.next(y), error: e => o.error(e), complete: () => { open--; if (queue.length) run(queue.shift()); else if (over && !open) o.complete(); } }); }; return { next: v => { if (way === 'one' && open) queue.push(v); else if (!(way === 'skip' && open)) run(v); }, complete: () => { over = true; if (!open) o.complete(); } }; });
const every = (ms, first) => new Observable(o => { let on = true; (async () => { await sleep(first); for (let n = 0; on && !o.closed; n++) { o.next(n); if (ms === undefined) { o.complete(); return; } await sleep(ms); } })(); return () => { on = false; }; });
const RX = { Observable, Subject, BehaviorSubject, ReplaySubject, AsyncSubject: ReplaySubject, Subscription: class { constructor() { this.l = []; } add(x) { this.l.push(x); } unsubscribe() { this.l.forEach(x => x && x.unsubscribe && x.unsubscribe()); } }, of: (...v) => stream(v), from: stream, EMPTY: stream([]), NEVER: new Observable(() => {}), defer: f => new Observable(o => stream(f()).subscribe(o)), throwError: f => new Observable(o => o.error(typeof f === 'function' ? f() : f)), interval: ms => every(ms, ms), timer: (first, ms) => every(ms, first instanceof Date ? Math.max(0, first - host.now()) : first), firstValueFrom: firstOf, lastValueFrom: lastOf,
  merge: (...l) => new Observable(o => { let n = l.length; const x = l.map(s => stream(s).subscribe({ next: v => o.next(v), error: e => o.error(e), complete: () => { if (!--n) o.complete(); } })); return () => x.forEach(y => y.unsubscribe()); }), fromEvent: (e, n) => new Observable(o => { const f = v => o.next(v); e.on(n, f); return () => e.off && e.off(n, f); }), forkJoin: l => new Observable(o => { const keys = Object.keys(l); Promise.all(keys.map(k => lastOf(stream(l[k])))).then(v => { o.next(Array.isArray(l) ? v : Object.fromEntries(keys.map((k, i) => [k, v[i]]))); o.complete(); }, e => o.error(e)); }), combineLatest: l => new Observable(o => { const v = [], had = new Set(); l.forEach((s, i) => stream(s).subscribe(x => { v[i] = x; had.add(i); if (had.size === l.length) o.next([...v]); })); }), isObservable: x => x instanceof Observable,
  map: op((o, f) => { let n = 0; return { next: v => { let r; try { r = f(v, n++); } catch (e) { o.error(e); return; } o.next(r); } }; }), filter: op((o, f) => { let n = 0; return { next: v => { if (f(v, n++)) o.next(v); } }; }), tap: op((o, f) => { const g = typeof f === 'function' ? { next: f } : f || {}; return { next: v => { if (g.next) g.next(v); o.next(v); }, error: e => { if (g.error) g.error(e); o.error(e); }, complete: () => { if (g.complete) g.complete(); o.complete(); } }; }), catchError: op((o, f) => ({ error: e => { let r; try { r = f(e); } catch (x) { o.error(x); return; } stream(r).subscribe(o); } })), take: op((o, n) => { let k = 0; return { next: v => { if (k++ < n) o.next(v); if (k === n) o.complete(); } }; }), skip: op((o, n) => { let k = 0; return { next: v => { if (k++ >= n) o.next(v); } }; }), toArray: op(o => { const l = []; return { next: v => l.push(v), complete: () => { o.next(l); o.complete(); } }; }), reduce: op((o, f, a) => { let x = a; return { next: v => { x = x === undefined ? v : f(x, v); }, complete: () => { o.next(x); o.complete(); } }; }), scan: op((o, f, a) => { let x = a; return { next: v => { x = x === undefined ? v : f(x, v); o.next(x); } }; }),
  withLatestFrom: (...l) => s => new Observable(o => { const v = [], had = new Set(), x = l.map((y, i) => stream(y).subscribe(z => { v[i] = z; had.add(i); })); const m = s.subscribe({ next: y => { if (had.size === l.length) o.next([y, ...v]); }, error: e => o.error(e), complete: () => o.complete() }); return () => { m.unsubscribe(); x.forEach(y => y.unsubscribe()); }; }),
  pairwise: op(o => { let had, any = false; return { next: v => { if (any) o.next([had, v]); any = true; had = v; } }; }), first: op((o, f) => ({ next: v => { if (!f || f(v)) { o.next(v); o.complete(); } } })), last: op(o => { let had, any = false; return { next: v => { had = v; any = true; }, complete: () => { if (any) o.next(had); o.complete(); } }; }), distinct: op((o, f) => { const had = new Set(); return { next: v => { const k = f ? f(v) : v; if (!had.has(k)) { had.add(k); o.next(v); } } }; }), bufferCount: op((o, n) => { let l = []; return { next: v => { l.push(v); if (l.length === n) { o.next(l); l = []; } }, complete: () => { if (l.length) o.next(l); o.complete(); } }; }), count: op(o => { let n = 0; return { next: () => { n++; }, complete: () => { o.next(n); o.complete(); } }; }), defaultIfEmpty: op((o, d) => { let any = false; return { next: v => { any = true; o.next(v); }, complete: () => { if (!any) o.next(d); o.complete(); } }; }), ignoreElements: op(() => ({ next: () => {} })), mergeAll: () => inner('all')(x => x), concatAll: () => inner('one')(x => x), switchAll: () => inner('last')(x => x), mergeWith: (...l) => s => RX.merge(s, ...l), concat: (...l) => new Observable(o => { let at, on = true; const go = i => { if (!on) return; if (i === l.length) { o.complete(); return; } at = stream(l[i]).subscribe({ next: v => o.next(v), error: e => o.error(e), complete: () => go(i + 1) }); }; go(0); return () => { on = false; if (at) at.unsubscribe(); }; }), concatWith: (...l) => s => RX.concat(s, ...l), zip: (...l) => new Observable(o => { const q = l.map(() => []), x = l.map((s, i) => stream(s).subscribe({ next: v => { q[i].push(v); if (q.every(y => y.length)) o.next(q.map(y => y.shift())); }, error: e => o.error(e), complete: () => { if (!q[i].length) o.complete(); } })); return () => x.forEach(y => y.unsubscribe()); }),
  finalize: op((o, f) => ({ end: f, complete: () => { o.complete(); f(); }, error: e => { o.error(e); f(); } })), startWith: (...l) => s => new Observable(o => { l.forEach(v => o.next(v)); return s.subscribe(o); }), mergeMap: inner('all'), flatMap: inner('all'), concatMap: inner('one'), switchMap: inner('last'), exhaustMap: inner('skip'), delay: ms => s => new Observable(o => s.subscribe({ next: v => sleep(ms).then(() => o.next(v)), error: e => o.error(e), complete: () => sleep(ms).then(() => o.complete()) })), timeout: () => s => s, share: () => s => s, shareReplay: () => s => s, publish: () => s => s, retry: () => s => s, retryWhen: () => s => s, takeUntil: x => s => new Observable(o => { const y = s.subscribe(o); stream(x).subscribe(() => { y.unsubscribe(); o.complete(); }); return () => y.unsubscribe(); }), takeWhile: op((o, f) => ({ next: v => { if (f(v)) o.next(v); else o.complete(); } })), distinctUntilChanged: op((o, f) => { let had, any = false; return { next: v => { if (!any || !(f ? f(had, v) : had === v)) { any = true; had = v; o.next(v); } } }; }), bufferTime: ms => s => new Observable(o => { let l = []; const t = every(ms, ms).subscribe(() => { o.next(l); l = []; }), x = s.subscribe({ next: v => l.push(v), complete: () => { o.next(l); o.complete(); } }); return () => { t.unsubscribe(); x.unsubscribe(); }; }) };
for (const k of ['debounceTime', 'throttleTime', 'auditTime', 'sampleTime']) RX[k] = ms => s => new Observable(o => { let wait = false, v; return s.subscribe({ next: x => { v = x; if (k === 'throttleTime') { if (!wait) { wait = true; o.next(v); sleep(ms).then(() => { wait = false; }); } } else if (!wait) { wait = true; sleep(ms).then(() => { wait = false; o.next(v); }); } }, error: e => o.error(e), complete: () => o.complete() }); });
pack('rxjs rxjs/operators rxjs/webSocket', () => own({ ...RX }));

// ---- @nestjs/*
const LOG = class Logger { constructor(name) { this.name = name; } setContext(n) { this.name = n; } setLogLevels() {} localInstance() { return this; } static overrideLogger() {} };
for (const [k, to] of [['log', 'log'], ['error', 'error'], ['warn', 'warn'], ['debug', 'log'], ['verbose', 'log'], ['fatal', 'error']]) { const f = function (...a) { console[to](this && this.name && typeof this.name === 'string' && this !== LOG ? `[${this.name}]` : '', ...a.map(x => x && x.stack || x)); }; LOG.prototype[k] = f; LOG[k] = f; }
class HttpException extends Error { constructor(r, status) { super(typeof r === 'string' ? r : r && r.message || 'Http Exception'); this.name = this.constructor.name; this.response = r; this.status = status; } getStatus() { return this.status || 500; } getResponse() { return this.response; } }
const STATUS = { OK: 200, CREATED: 201, ACCEPTED: 202, NO_CONTENT: 204, BAD_REQUEST: 400, UNAUTHORIZED: 401, PAYMENT_REQUIRED: 402, FORBIDDEN: 403, NOT_FOUND: 404, CONFLICT: 409, UNPROCESSABLE_ENTITY: 422, TOO_MANY_REQUESTS: 429, INTERNAL_SERVER_ERROR: 500, BAD_GATEWAY: 502, SERVICE_UNAVAILABLE: 503, GATEWAY_TIMEOUT: 504 };
const errors = {}, exception = n => errors[n] ||= ({ [n]: class extends HttpException { constructor(r = n) { super(r, { BadRequest: 400, Unauthorized: 401, Forbidden: 403, NotFound: 404, Conflict: 409, UnprocessableEntity: 422, InternalServerError: 500, BadGateway: 502, ServiceUnavailable: 503 }[n.replace('Exception', '')] || 500); } } })[n];
const verb = m => (path = '') => (P, name) => { M(P.constructor).routes.push({ m, path: [].concat(path)[0] || '', name }); }, arg = f => (k, ...pipes) => (P, name, i) => { (M(P.constructor).args[name] ||= {})[i] = (q, r) => f(q, r, typeof k === 'string' ? k : undefined); };
const modules = {};      // [module class]: what forRoot and its like add
const dynamic = (C, more = {}) => ({ module: C, providers: [], ...more });
const COMMON = { Module: o => C => { M(C).module = o; }, Injectable: nothing, Global: nothing, Catch: nothing, Controller: p => C => { M(C).prefix = typeof p === 'string' ? p : Array.isArray(p) ? p[0] : p && [].concat(p.path)[0] || ''; }, Inject: inject, Optional: nothing, forwardRef: f => ({ forwardRef: f }), Logger: LOG, ConsoleLogger: LOG, HttpException, HttpStatus: STATUS, RequestMethod: { GET: 0, POST: 1, ALL: 5 }, Scope: { DEFAULT: 0, TRANSIENT: 1, REQUEST: 2 }, VersioningType: { URI: 0, HEADER: 1 },
  Get: verb('get'), Post: verb('post'), Put: verb('put'), Patch: verb('patch'), Delete: verb('delete'), All: verb('all'), Body: arg((q, r, k) => k ? q.body[k] : q.body), Query: arg((q, r, k) => k ? q.query[k] : q.query), Param: arg((q, r, k) => k ? q.params[k] : q.params), Headers: arg((q, r, k) => k ? q.headers[k.toLowerCase()] : q.headers), Req: arg(q => q), Request: arg(q => q), Res: arg((q, r) => r), Response: arg((q, r) => r), Ip: arg(q => q.ip), Session: arg(q => q.session), HostParam: arg(() => 'localhost'), Next: arg(() => () => {}),
  SetMetadata: (k, v) => (t, n, d) => keep(k, v, d ? d.value : t, undefined), createParamDecorator: f => data => (P, name, i) => { (M(P.constructor).args[name] ||= {})[i] = (q, r) => f(data, { switchToHttp: () => ({ getRequest: () => q, getResponse: () => r }), getHandler: () => P[name], getClass: () => P.constructor, getType: () => 'http', getArgs: () => [q, r] }); }, applyDecorators: (...l) => (...a) => { l.flat().forEach(d => { if (typeof d === 'function' && !world.isQuiet(d)) d(...a); }); }, mixin: C => C, CACHE_MANAGER: 'CACHE_MANAGER', Dependencies: nothing,
  CacheModule: { register: () => dynamic({}), registerAsync: () => dynamic({}) }, HttpModule: { register: () => dynamic({}), registerAsync: () => dynamic({}) } };
const loose = o => new Proxy(own(o), { get: (x, k) => k in x || typeof k === 'symbol' || k === 'then' || k === '__esModule' ? x[k] : /Exception$/.test(k) ? exception(k) : /^[A-Z][A-Z_]+$/.test(k) ? k : x[k] = /(Pipe|Interceptor|Guard|Filter|Adapter|Strategy|Error|Builder|Serializer|Factory|Service|Indicator|Module|Host|Bus|Logger|Subscriber)$/.test(k) && !/^(On|Use|Inject)[A-Z]/.test(k) ? quietClass(k) : nothing, has: () => true });
// a class with nothing in it; some are called and give one: FileInterceptor('x')
const quietClass = n => { const C = function () { return !new.target ? C : new.target === C ? world.makeQuiet(n) : undefined; }; Object.defineProperty(C, 'name', { value: n }); for (const k of ['forRoot', 'forRootAsync', 'forFeature', 'forFeatureAsync', 'register', 'registerAsync', 'registerQueue', 'registerQueueAsync']) C[k] = () => dynamic(C); return C; };
pack('@nestjs/common', () => loose({ ...COMMON }));
for (const p of ['common/interfaces', 'common/decorators', 'common/enums', 'common/exceptions', 'common/services']) world.nests = [...(world.nests || []), '@nestjs/' + p];
const AT = (() => { const h = (n, p) => (Number(n) % 12) + (p === 'PM' ? 12 : 0); return new Proxy({ EVERY_SECOND: '* * * * * *', EVERY_MINUTE: '*/1 * * * *', EVERY_HOUR: '0 0-23/1 * * *', EVERY_WEEK: '0 0 * * 0', EVERY_WEEKDAY: '0 0 * * 1-5', EVERY_WEEKEND: '0 0 * * 6,0', EVERY_1ST_DAY_OF_MONTH_AT_MIDNIGHT: '0 0 1 * *', EVERY_1ST_DAY_OF_MONTH_AT_NOON: '0 12 1 * *', EVERY_QUARTER: '0 0 1 */3 *', EVERY_YEAR: '0 0 1 1 *', EVERY_DAY_AT_MIDNIGHT: '0 0 * * *', EVERY_DAY_AT_NOON: '0 12 * * *', EVERY_30_MINUTES_BETWEEN_9AM_AND_5PM: '0 */30 9-17 * * *', EVERY_30_MINUTES_BETWEEN_9AM_AND_6PM: '0 */30 9-18 * * *', EVERY_30_MINUTES_BETWEEN_10AM_AND_7PM: '0 */30 10-19 * * *', EVERY_2ND_HOUR: '0 */2 * * *', EVERY_2ND_MONTH: '0 0 1 */2 *', EVERY_6_MONTHS: '0 0 1 */6 *' }, { get(o, k) { if (typeof k !== 'string' || k in o) return o[k]; let m;
  if ((m = /^EVERY_(\d+)_SECONDS$/.exec(k))) return `*/${m[1]} * * * * *`; if ((m = /^EVERY_(\d+)_MINUTES$/.exec(k))) return `0 */${m[1]} * * * *`; if ((m = /^EVERY_(\d+)_HOURS$/.exec(k))) return `0 0-23/${m[1]} * * *`; if ((m = /^EVERY_DAY_AT_(\d+)(AM|PM)$/.exec(k))) return `0 ${h(m[1], m[2])} * * *`; if ((m = /^MONDAY_TO_FRIDAY_AT_(\d+)(?:_(\d+))?(AM|PM)$/.exec(k))) return `0 ${m[2] || 0} ${h(m[1], m[3])} * * 1-5`; return undefined; } }); })();
const plan = make => (...a) => (P, name) => { M(P.constructor).plans.push({ name, ...make(...a) }); };
class SchedulerRegistry { constructor() { this.jobs = new Map(); this.others = new Map(); } addCronJob(n, j) { this.jobs.set(n, j); } getCronJob(n) { return this.jobs.get(n) || world.makeQuiet('job'); } getCronJobs() { return this.jobs; } deleteCronJob(n) { const j = this.jobs.get(n); if (j && j.stop) j.stop(); this.jobs.delete(n); } doesExist(t, n) { return this.jobs.has(n) || this.others.has(n); } addInterval(n, x) { this.others.set(n, x); } addTimeout(n, x) { this.others.set(n, x); } getIntervals() { return [...this.others.keys()]; } getTimeouts() { return []; } getInterval(n) { return this.others.get(n); } deleteInterval(n) { globalThis.clearInterval(this.others.get(n)); this.others.delete(n); } deleteTimeout(n) { globalThis.clearTimeout(this.others.get(n)); this.others.delete(n); } }
pack('@nestjs/schedule', () => own({ ScheduleModule: { forRoot: () => dynamic({}) }, SchedulerRegistry, CronExpression: AT, Cron: plan((at, o) => ({ cron: at, o: o || {} })), Interval: plan((a, b) => ({ every: b === undefined ? a : b })), Timeout: plan((a, b) => ({ after: b === undefined ? a : b })) }));
const settings = {}, inPath = (o, k) => String(k).split('.').reduce((x, n) => x === undefined || x === null ? undefined : x[n], o);
class ConfigService { get(k, d) { const f = d && typeof d === 'object' && 'infer' in d ? undefined : d, v = inPath(settings, k); if (v !== undefined) return v; const e = world.env[k]; return e !== undefined ? e : f !== undefined ? f : lookup(String(k).replace(/([a-z])([A-Z])/g, '$1_$2').replace(/\./g, '_')); } getOrThrow(k, d) { const v = this.get(k, d); if (v === undefined) return 'demo'; return v; } set(k, v) { settings[k] = v; } get internalConfig() { return settings; } }
pack('@nestjs/config', () => { const load = async o => { for (const f of o && o.load || []) { const x = await (typeof f === 'function' ? f() : f); if (f.KEY) settings[f.space] = x; else for (const [k, v] of Object.entries(x || {})) settings[k] = v; } if (o && typeof o.validate === 'function') Object.assign(settings, await o.validate({ ...world.env })); return true; };
  return own({ ConfigModule: { forRoot: o => dynamic({}, { ready: () => load(o), providers: (o && o.load || []).filter(f => f.KEY).map(f => ({ provide: f.KEY, useFactory: f })) }), forFeature: f => dynamic({}, { ready: () => load({ load: [f] }), providers: f && f.KEY ? [{ provide: f.KEY, useFactory: f }] : [] }) }, ConfigService, registerAs: (space, f) => Object.assign(f, { KEY: `CONFIGURATION(${space})`, space, asProvider: () => ({ imports: [], useFactory: f, inject: [] }) }) }); });
const sameParts = (x, y) => {       // the parts of two names, '*' for any one part, '**' for any number of them
  if (x[0] === '**') return sameParts(x.slice(1), y) || y.length > 0 && sameParts(x, y.slice(1));
  if (y[0] === '**') return sameParts(y, x);
  if (!x.length || !y.length) return x.length === y.length;
  return (x[0] === '*' || y[0] === '*' || x[0] === y[0]) && sameParts(x.slice(1), y.slice(1));
};
class EventEmitter2 extends EventEmitter {       // with { wildcard: true } 'trade:*' hears 'trade:XBTUSD'; with { newListener: true } it tells of each listener that comes or goes
  constructor(o) { super(); this._set(o); }
  _set(o) { if (o && o.wildcard) this._by = o.delimiter || '.'; if (o && o.newListener) this._tells = true; }
  _parts(n) { return Array.isArray(n) ? n.map(String) : String(n).split(this._by); }
  _on(n, f, first) { if (this._tells && n !== 'newListener') this.emit('newListener', n, f); return super._on(Array.isArray(n) ? n.join(this._by || '.') : n, f, first); }
  off(n, f) { const had = this.listeners(n).length; super.off(n, f); if (this._tells && n !== 'removeListener' && this.listeners(n).length < had) this.emit('removeListener', n, f); return this; }
  listeners(n) { if (!this._by || !this._l) return super.listeners(n); const x = this._parts(n); return [...this._l].filter(([k]) => sameParts(this._parts(k), x)).flatMap(([, l]) => l); }
  emit(n, ...a) {
    const l = this.listeners(n), all = this._any || [], was = this.event;
    if (!l.length && !all.length) return super.emit(n, ...a);
    this.event = n;
    try { for (const f of all) f.call(this, n, ...a); for (const f of l) f.apply(this, a); } finally { this.event = was; }
    return true;
  }
  async emitAsync(n, ...a) { return Promise.all(this.listeners(n).map(f => f.apply(this, a))); }
  onAny(f) { if (typeof f === 'function') (this._any ||= []).push(f); return this; }
  offAny(f) { this._any = f ? (this._any || []).filter(x => x !== f) : []; return this; }
  many(n, times, f) { const g = (...a) => { if (--times <= 0) this.off(n, g); return f.apply(this, a); }; g.listener = f; return this.on(n, g); }
  hasListeners(n) { return n === undefined ? this.eventNames().length > 0 : this.listeners(n).length > 0; }
}
const Emitter2 = world.callable(EventEmitter2);
pack('@nestjs/event-emitter eventemitter2', () => own(Object.assign(Emitter2, { EventEmitterModule: { forRoot: () => dynamic({}) }, EventEmitter2: Emitter2, OnEvent: plan(n => ({ event: String(n) })) })));
class HttpService { constructor() { const a = world.pack('axios'); this.axiosRef = a.default || a; for (const k of ['get', 'post', 'put', 'delete', 'patch', 'head', 'request']) this[k] = (...x) => new Observable(o => { this.axiosRef[k](...x).then(r => { o.next(r); o.complete(); }, e => o.error(e)); }); } }
pack('@nestjs/axios', () => own({ HttpModule: { register: () => dynamic({}), registerAsync: () => dynamic({}) }, HttpService }));
class JwtService { sign() { return 'demo'; } async signAsync() { return 'demo'; } verify() { return { sub: 1, id: 1, userId: 1, email: 'demo@example.com' }; } async verifyAsync() { return this.verify(); } decode() { return this.verify(); } }
pack('@nestjs/jwt', () => own({ JwtModule: { register: () => dynamic({}), registerAsync: () => dynamic({}) }, JwtService })); pack('@nestjs/passport', () => loose({ PassportSerializer: class { }, PassportModule: { register: () => dynamic({}) }, AuthGuard: () => class { canActivate() { return true; } }, PassportStrategy: () => class { } }));
class Reflector { get(k, t) { return recall(typeof k === 'function' ? k.KEY : k, t, undefined); } getAllAndOverride(k, l) { for (const t of l) { const v = this.get(k, t); if (v !== undefined) return v; } return undefined; } getAllAndMerge(k, l) { return l.flatMap(t => this.get(k, t) || []); } static createDecorator() { return Object.assign(nothing, { KEY: 'k' }); } }
pack('@nestjs/websockets', () => loose({ WebSocketServer: () => (P, name) => { M(P.constructor).fields.push([name, 'web socket server']); }, WebSocketGateway: nothing, SubscribeMessage: nothing, MessageBody: nothing, ConnectedSocket: nothing, WsException: HttpException }));
pack('@nestjs/swagger', () => loose({ DocumentBuilder: class { constructor() { const x = new Proxy({}, { get: (o, k) => k === 'build' ? () => ({}) : () => x }); return x; } }, SwaggerModule: { createDocument: () => ({}), setup() {}, loadPluginMetadata() {} }, PartialType: C => class extends C {}, OmitType: C => class extends C {}, PickType: C => class extends C {}, IntersectionType: C => class extends C {} }));
pack('@nestjs/mapped-types', () => own({ PartialType: C => class extends C {}, OmitType: C => class extends C {}, PickType: C => class extends C {}, IntersectionType: C => class extends C {} }));
pack('@nestjs/cache-manager', () => own({ CacheModule: { register: () => dynamic({}), registerAsync: () => dynamic({}) }, CACHE_MANAGER: 'CACHE_MANAGER', CacheInterceptor: quietClass('CacheInterceptor'), CacheKey: nothing, CacheTTL: nothing }));
const queueName = n => `queue ${typeof n === 'object' ? n.name : n}`, bull = p => () => { const b = world.pack(p), Queue = b.Queue || b.default || b, provide = (...l) => l.flat().map(x => ({ provide: queueName(x), useFactory: () => new Queue(x.name || 'default') }));
  return loose({ BullModule: { forRoot: () => dynamic({}), forRootAsync: () => dynamic({}), registerQueue: (...l) => dynamic({}, { providers: provide(...l) }), registerQueueAsync: (...l) => dynamic({}, { providers: provide(...l) }), registerFlowProducer: () => dynamic({}) }, InjectQueue: n => inject(queueName(n)), getQueueToken: queueName, Processor: n => C => { M(C).queue = typeof n === 'object' ? n.name : n; }, Process: plan(o => ({ job: typeof o === 'object' ? o.name : o, serves: true })), WorkerHost: class { }, OnWorkerEvent: nothing }); };
pack('@nestjs/bull', bull('bull')); pack('@nestjs/bullmq', bull('bullmq'));
pack('@nestjs/mongoose', () => { const g = () => { const x = world.pack('mongoose'); return x.default || x; }, shape = C => { const out = {}; for (let c = C; typeof c === 'function' && c !== Function.prototype; c = Object.getPrototypeOf(c)) for (const [k, o] of Object.entries(META.has(c) ? META.get(c).cols : {})) if (!(k in out)) out[k] = Array.isArray(o.o) ? o.o : { type: safe(M(c).kinds[k]) || Object, ...(typeof o.o === 'function' ? { type: o.o } : o.o || {}) }; return out; };
  return own({ MongooseModule: { forRoot: () => dynamic({}), forRootAsync: () => dynamic({}), forFeature: l => dynamic({}, { providers: (l || []).map(x => ({ provide: x.name + 'Model', useFactory: () => g().model(x.name, x.schema) })) }), forFeatureAsync: l => dynamic({}, { providers: (l || []).map(x => ({ provide: x.name + 'Model', useFactory: async () => g().model(x.name, await x.useFactory()) })) }) }, InjectModel: n => inject(n + 'Model'), InjectConnection: () => inject('mongoose connection'), getModelToken: n => n + 'Model', Schema: nothing, Prop: o => (P, name) => { M(P.constructor).cols[name] = { o }; }, SchemaFactory: { createForClass: C => { const S = g().Schema; return new S(shape(C)); } } }); });

const CORE = () => {
  const app = async (root, page) => {
    const box = new Container(), modulesIn = new Set(), ready = [], instances = [];
    const take = async (m, way = []) => {
      m = await m; if (m && m.forwardRef) m = m.forwardRef(); if (!m) return;
      const C = m.module || m, about = typeof C === 'function' && META.has(C) ? META.get(C).module || {} : {}, first = !modulesIn.has(C); if (m === C && !first) return; modulesIn.add(C);
      if (m.ready) await m.ready();
      for (const x of [...(first ? about.imports || [] : []), ...(m !== C ? m.imports || [] : [])]) await take(x);
      for (const p of [...(first ? about.providers || [] : []), ...(m !== C ? m.providers || [] : [])]) box.add(p);
      for (const p of [...(first ? about.controllers || [] : []), ...(m !== C ? m.controllers || [] : [])]) { box.add(p); box.controllers.add(p); }
      if (typeof C === 'function') box.add(C);
    };
    for (const [t, v] of [['CACHE_MANAGER', () => { const s = new Map(); return { get: async k => { const x = s.get(k); return x && x[1] > host.now() ? x[0] : undefined; }, set: async (k, v2, ttl) => { s.set(k, [v2, host.now() + Number(typeof ttl === 'object' && ttl ? ttl.ttl * 1000 : ttl || 1e12)]); return v2; }, del: async k => { s.delete(k); }, reset: async () => s.clear(), clear: async () => s.clear(), wrap: async (k, f) => f(), store: { keys: async () => [...s.keys()] } }; }], ['web socket server', () => world.makeQuiet('server')]]) box.known.set(t, { useFactory: v });
    for (const C of [ConfigService, SchedulerRegistry, EventEmitter2, HttpService, JwtService, Reflector, LOG]) box.known.set(C, { useFactory: () => new C() });
    box.known.set(ModuleRef, { useValue: { get: t => box.made.get(box.plain(t)) || box.absent(t), resolve: t => box.get(t), create: C => box.make(C, []) } });
    if (world.typeorm) world.typeorm(box);
    world.nest = box;
    await take(root);
    for (const t of box.list) if (typeof t === 'function' || box.known.get(t).useFactory || box.known.get(t).useClass) { let x; try { x = await box.get(t); } catch (e) { if (host.isExit(e)) throw e; host.error(e, typeof t === 'function' ? t.name : String(t)); x = world.silence('provider'); box.made.set(t, x); } if (x && typeof x === 'object' && !world.isQuiet(x) && !instances.some(y => y[1] === x)) instances.push([t, x]); }
    let up = false;
    const http = world.pack('express')(), base = { prefix: '' };
    const init = async () => {
      if (up) return; up = true;
      for (const [, x] of instances) if (typeof x.onModuleInit === 'function') try { await x.onModuleInit(); } catch (e) { if (host.isExit(e)) throw e; host.error(e, `${x.constructor.name}.onModuleInit`); }
      const jobs = box.made.get(SchedulerRegistry) || await box.get(SchedulerRegistry), bus = await box.get(EventEmitter2), cron = world.pack('node-cron');
      for (const [, x] of instances) for (const p of planned(x.constructor)) {
        const f = (...a) => { try { const r = x[p.name](...a); if (r && typeof r.then === 'function') r.then(undefined, e => { if (host.isExit(e)) throw e; host.error(e, p.name); }); return r; } catch (e) { if (host.isExit(e)) throw e; host.error(e, p.name); return undefined; } };
        if (p.cron !== undefined) { if (p.o.disabled) continue; const at = p.cron instanceof Date ? null : String(p.cron); if (at) jobs.addCronJob(p.o.name || uuid(), (cron.default || cron).schedule(at, () => f(), { timezone: p.o.timeZone })); else sleep(Math.max(0, p.cron - host.now())).then(() => f()); }
        else if (p.every !== undefined) jobs.addInterval(p.name, setInterval(() => f(), Number(p.every))); else if (p.after !== undefined) setTimeout(() => f(), Number(p.after)); else if (p.event !== undefined) bus.on(p.event, f);
      }
      for (const [, x] of instances) { const m = META.get(x.constructor); if (!m || !m.queue) continue; const b = world.pack('bullmq'), serve = planned(x.constructor).filter(p => p.serves); new b.Worker(m.queue, async j => typeof x.process === 'function' && !serve.length ? x.process(j) : (serve.find(p => p.job === j.name) || serve.find(p => p.job === undefined || p.job === '*') ? x[(serve.find(p => p.job === j.name) || serve.find(p => p.job === undefined || p.job === '*')).name](j) : undefined)); }
      for (const [, x] of instances) if (typeof x.onApplicationBootstrap === 'function') try { await x.onApplicationBootstrap(); } catch (e) { if (host.isExit(e)) throw e; host.error(e, `${x.constructor.name}.onApplicationBootstrap`); }
      for (const C of box.controllers) { const m = META.get(C), x = box.made.get(C); if (!m || !x) continue; for (const r of m.routes) http[r.m](('/' + [base.prefix, m.prefix, r.path].filter(Boolean).join('/')).replace(/\/+/g, '/'), async (q, s) => { const a = [], give = m.args[r.name] || {}; for (const i of Object.keys(give)) a[i] = give[i](q, s); const v = await x[r.name](...a); if (!s.headersSent) s.status(200).json(v); }); }
    };
    const chain = ['useGlobalPipes', 'useGlobalFilters', 'useGlobalInterceptors', 'useGlobalGuards', 'enableCors', 'enableShutdownHooks', 'useLogger', 'useWebSocketAdapter', 'enableVersioning', 'use', 'useStaticAssets', 'setBaseViewsDir', 'setViewEngine', 'useBodyParser', 'disable', 'set', 'flushLogs', 'connectMicroservice', 'register'];
    const self = { get: t => { t = box.plain(t); return box.made.has(t) ? box.made.get(t) : box.absent(t); }, resolve: async t => box.get(t), select: () => self, init: async () => { await init(); return self; }, listen: async (port, a, b) => { await init(); const cb = [a, b].find(f => typeof f === 'function'); if (page) world.serve(http, cb).catch(e => host.error(e, 'server')); return world.server(http); }, startAllMicroservices: async () => self, close: async () => {}, getUrl: async () => 'http://localhost:3000', getHttpServer: () => world.server(http), getHttpAdapter: () => ({ getInstance: () => http, getType: () => 'express', get: (...x) => http.get(...x), getHttpServer: () => world.server(http) }), setGlobalPrefix: p => { base.prefix = p; return self; } };
    for (const k of chain) self[k] = () => self;
    return { self, init };
  };
  const NestFactory = { create: async m => (await app(m, true)).self, createApplicationContext: async m => { const x = await app(m, false); await x.init(); return x.self; }, createMicroservice: async m => (await app(m, false)).self };
  return loose({ NestFactory, Reflector, ModuleRef, APP_GUARD: 'APP_GUARD', APP_FILTER: 'APP_FILTER', APP_INTERCEPTOR: 'APP_INTERCEPTOR', APP_PIPE: 'APP_PIPE', DiscoveryService: class { getProviders() { return []; } getControllers() { return []; } }, HttpAdapterHost: class { get httpAdapter() { return world.makeQuiet('adapter'); } } });
};
class ModuleRef {}
pack('@nestjs/core', CORE);
pack('nest-commander', () => loose({ CommandFactory: { run: async m => { const { NestFactory } = world.pack('@nestjs/core'); await NestFactory.createApplicationContext(m); } }, Command: nothing, Option: nothing, SubCommand: nothing, CommandRunner: class { } }));
const HANDLES = new Map(), handler = kind => (...l) => C => { for (const x of l.flat()) { const k = kind + (typeof x === 'function' ? x.name : x); if (!HANDLES.has(k)) HANDLES.set(k, []); HANDLES.get(k).push(C); } };
class CommandBus { async execute(x) { const l = HANDLES.get('c ' + x.constructor.name); return l && world.nest ? world.nest.get(l[0]).then(h => h.execute(x)) : undefined; } } class QueryBus extends CommandBus {}
class EventBus extends Subject { publish(x) { for (const C of HANDLES.get('e ' + x.constructor.name) || []) if (world.nest) world.nest.get(C).then(h => h.handle(x)).catch(e => host.error(e, C.name)); this.next(x); } publishAll(l) { l.forEach(x => this.publish(x)); } }
class AggregateRoot { #l = []; publish() {} publishAll() {} apply(e) { this.#l.push(e); const f = this['on' + e.constructor.name]; if (typeof f === 'function') f.call(this, e); } commit() { const l = this.#l; this.#l = []; l.forEach(e => this.publish(e)); } uncommit() { this.#l = []; } getUncommittedEvents() { return this.#l; } loadFromHistory() {} }
class EventPublisher { mergeObjectContext(o) { o.publish = x => world.nest && world.nest.get(EventBus).then(b => b.publish(x)); return o; } mergeClassContext(C) { return C; } }
pack('@nestjs/cqrs', () => loose({ CqrsModule: { forRoot: () => dynamic({}) }, CommandBus, QueryBus, EventBus, AggregateRoot, EventPublisher, CommandHandler: handler('c '), QueryHandler: handler('c '), EventsHandler: handler('e '), ofType: (...l) => s => new Observable(o => s.subscribe(x => { if (l.some(C => x instanceof C)) o.next(x); })) }));
pack('typeorm-naming-strategies', () => own({ SnakeNamingStrategy: class {} }));
for (const n of ['throttler', 'terminus', 'serve-static', 'platform-express', 'platform-fastify', 'platform-socket.io', 'platform-ws', 'microservices', 'graphql', 'apollo', 'testing', 'devtools-integration', 'elasticsearch', 'cli']) pack('@nestjs/' + n, () => loose({}));
const under = world.rules;      // a file inside one of these packages
world.rules = (name, from) => { const m = /^(@nestjs\/[\w-]+|typeorm)\//.exec(name); return m && packs[m[1]] ? world.pack(m[1], from) : under ? under(name, from) : undefined; };

// ---- TypeORM
const entity = C => { const cols = {}, rel = {}; for (let c = C; typeof c === 'function' && c !== Function.prototype; c = Object.getPrototypeOf(c)) if (META.has(c)) { Object.assign(cols, { ...META.get(c).cols, ...cols }); Object.assign(rel, { ...META.get(c).rel, ...rel }); } return { cols, rel, key: Object.keys(cols).find(k => cols[k].key) || 'id' }; };
class Find { constructor(o, v) { this.o = o; this.v = v; } get value() { return this.v; } }
const finds = Object.fromEntries('In Not IsNull MoreThan MoreThanOrEqual LessThan LessThanOrEqual Between Like ILike Equal Any Raw ArrayContains ArrayOverlap'.split(' ').map(k => [k, (...v) => new Find(k, k === 'Between' ? v : v[0])]));
const val = x => typeof x === 'string' && x.trim() !== '' && Number.isFinite(Number(x)) ? Number(x) : x, less = (a, b) => typeof a === 'number' || typeof b === 'number' ? order(val(a), val(b)) : order(a, b);
const meets = (x, w) => w instanceof Find ? { In: () => (w.v || []).some(v => meets(x, v)), Any: () => (w.v || []).some(v => meets(x, v)), Not: () => !meets(x, w.v), IsNull: () => x === null || x === undefined, MoreThan: () => x != null && less(x, w.v) > 0, MoreThanOrEqual: () => x != null && less(x, w.v) >= 0, LessThan: () => x != null && less(x, w.v) < 0, LessThanOrEqual: () => x != null && less(x, w.v) <= 0, Between: () => x != null && less(x, w.v[0]) >= 0 && less(x, w.v[1]) <= 0, Like: () => pattern(w.v).test(String(x)), ILike: () => new RegExp(pattern(w.v).source, 'i').test(String(x)), Equal: () => meets(x, w.v), Raw: () => true, ArrayContains: () => Array.isArray(x) && w.v.every(v => x.includes(v)), ArrayOverlap: () => Array.isArray(x) && w.v.some(v => x.includes(v)) }[w.o]() : same(x ?? null, w) || x != null && w != null && typeof x !== 'object' && String(x) === String(w);
const repos = new Map();
function repository(C) {
  if (typeof C !== 'function') C = [...repos.keys()].find(x => x.name === (C && C.options ? C.options.name : C)) || ({ [String(C && C.options ? C.options.name : C)]: class {} })[String(C && C.options ? C.options.name : C)];
  if (repos.has(C)) return repos.get(C);
  const R = rowsOf('typeorm ' + C.name), E = () => entity(C), id = () => E().key;
  const holds = (d, w) => Array.isArray(w) ? !w.length || w.some(x => holds(d, x)) : Object.entries(w || {}).every(([k, v]) => { if (v === undefined) return true; const r = E().rel[k]; if (r && !(v instanceof Find)) { const to = near(d, k); return typeof v === 'object' && v !== null ? to.some(x => repository(r.to()).holds(x, v)) : to.some(x => meets(x[repository(r.to()).id()], v)); } return meets(d[k], v); });
  const near = (d, k) => { const r = E().rel[k], other = r && r.to && r.to(); if (!other) return []; const O = repository(other); if (r.one && !(k + 'Id' in d) && r.kind === 'OneToOne') { const back = Object.entries(entity(other).rel).find(([, x]) => x.to && x.to() === C); if (back) return O.rows.filter(x => meets(x[back[0] + 'Id'], d[id()])); } if (r.one) return O.rows.filter(x => d[k + 'Id'] != null && meets(x[O.id()], d[k + 'Id'])); const back = Object.entries(entity(other).rel).find(([, x]) => x.one && x.to && x.to() === C); return back ? O.rows.filter(x => meets(x[back[0] + 'Id'], d[id()])) : []; };
  const shape = (d, wants = []) => { const x = Object.assign(Object.create(C.prototype), copy(d)); for (const [k, r] of Object.entries(E().rel)) { const more = wants.filter(w => w === k || w.startsWith(k + '.')); if (more.length || r.eager) { const l = near(d, k).map(y => repository(r.to()).shape(y, more.filter(w => w !== k).map(w => w.slice(k.length + 1)))); x[k] = r.one ? l[0] || null : l; } } return x; };
  const relations = o => { const r = o && o.relations; return !r ? [] : Array.isArray(r) ? r : Object.entries(r).flatMap(([k, v]) => v === true ? [k] : v ? [k, ...relations({ relations: v }).map(x => `${k}.${x}`)] : []); };
  const sort = (l, by) => { const s = Object.entries(by || {}); return s.length ? [...l].sort((a, b) => { for (const [k, w] of s) { const c = less(a[k], b[k]); if (c) return /^desc/i.test(w && w.direction || w) || w === -1 ? -c : c; } return 0; }) : l; };
  const list = (o = {}) => { const l = sort(R.filter(d => holds(d, o.where)), o.order); return l.slice(o.skip || 0, o.take === undefined ? undefined : (o.skip || 0) + o.take).map(d => shape(d, relations(o))); };
  const put = x => { const { cols, rel, key } = E(); let d = x[key] !== undefined && x[key] !== null ? R.find(r => meets(r[key], x[key])) : null; const now = new Date(host.now());
    if (!d) { d = {}; const auto = cols[key]; d[key] = x[key] ?? (auto && auto.key === 'uuid' ? uuid() : R.reduce((m, r) => Math.max(m, Number(r[key]) || 0), 0) + 1); for (const [k, c] of Object.entries(cols)) if (k !== key) d[k] = c.made || c.renew ? now : c.o && c.o.default !== undefined ? typeof c.o.default === 'function' ? /now|current_timestamp/i.test(String(c.o.default())) ? now : uuid() : copy(c.o.default) : null; const alone = Object.keys(cols).find(k => cols[k].o && cols[k].o.unique && x[k] != null && R.some(r => meets(r[k], x[k]))); if (alone) throw Object.assign(new Error('duplicate key value violates unique constraint'), { code: '23505' }); R.push(d); }
    for (const [k, v] of Object.entries(x)) { if (v === undefined || typeof v === 'function') continue; const r = rel[k]; if (r && v && typeof v === 'object') { if (r.one) d[k + 'Id'] = v[repository(r.to()).id()] ?? put2(r.to(), v); else if (Array.isArray(v)) { const back = Object.entries(entity(r.to()).rel).find(([, y]) => y.one && y.to() === C); if (r.cascade) v.forEach(y => { if (back) y[back[0]] = { [key]: d[key] }; Object.assign(y, put2(r.to(), y, true)); }); } continue; } if (r && v === null) { d[k + 'Id'] = null; continue; } d[k] = copy(v); const c = cols[k]; if (c && /decimal|numeric|bigint/.test(c.o && c.o.type || '') && typeof d[k] === 'number' && !(c.o && c.o.transformer)) d[k] = String(d[k]); }
    for (const [k, c] of Object.entries(cols)) if (c.renew) d[k] = now; for (const [k, v] of Object.entries(d)) if (!(k in x) || k === key || cols[k] && (cols[k].renew || x[k] === undefined)) x[k] = copy(v); return x; };
  const put2 = (T, v, whole) => { const y = repository(T).put(v); return whole ? y : y[repository(T).id()]; }, crit = w => w === undefined || w === null ? () => false : Array.isArray(w) ? d => w.some(x => typeof x === 'object' ? holds(d, x) : meets(d[id()], x)) : typeof w === 'object' && !(w instanceof Date) ? d => holds(d, w) : d => meets(d[id()], w);
  const gone = l => { l.forEach(d => R.splice(R.indexOf(d), 1)); return { affected: l.length, raw: [] }; }, up = (l, v) => { for (const d of l) { const x = { [id()]: d[id()] }; for (const [k, y] of Object.entries(v)) x[k] = typeof y === 'function' ? (m => m ? Number(d[m[1]]) + (m[2] === '-' ? -1 : 1) * Number(m[3]) : d[k])(/["`]?(\w+)["`]?\s*([-+])\s*([\d.]+)/.exec(y())) : y; put(x); } return { affected: l.length, raw: [], generatedMaps: [] }; };
  const repo = { target: C, rows: R, id, holds, shape, put, metadata: { name: C.name, tableName: C.name.toLowerCase(), columns: [] }, get manager() { return manager; }, create: v => Array.isArray(v) ? v.map(x => repo.create(x)) : Object.assign(Object.create(C.prototype), v), merge: (a, ...b) => Object.assign(a, ...b), preload: async v => { const d = R.find(r => meets(r[id()], v[id()])); return d ? Object.assign(shape(d), v) : undefined; }, save: async v => Array.isArray(v) ? v.map(put) : put(v), insert: async v => { const l = [].concat(v).map(put); return { identifiers: l.map(x => ({ [id()]: x[id()] })), generatedMaps: [], raw: l }; }, find: async o => list(o), findBy: async w => list({ where: w }), findAndCount: async (o = {}) => [list(o), R.filter(d => holds(d, o.where)).length], findOne: async (o, more) => { if (o === undefined || o === null) return null; const q = typeof o !== 'object' ? { where: { [id()]: o }, ...more } : 'where' in o || 'order' in o || 'relations' in o ? o : { where: o, ...more }; return list({ ...q, take: 1 })[0] || null; }, findOneBy: async w => list({ where: w, take: 1 })[0] || null, findByIds: async l => list({ where: l.map(x => ({ [id()]: x })) }),
    findOneOrFail: async o => { const d = await repo.findOne(o); if (!d) throw Object.assign(new Error(`Could not find any entity of type "${C.name}"`), { name: 'EntityNotFoundError' }); return d; }, findOneByOrFail: async w => repo.findOneOrFail({ where: w }), count: async (o = {}) => R.filter(d => holds(d, o.where)).length, countBy: async w => R.filter(d => holds(d, w)).length, exist: async (o = {}) => R.some(d => holds(d, o.where)), exists: async (o = {}) => R.some(d => holds(d, o.where)), existsBy: async w => R.some(d => holds(d, w)), update: async (w, v) => up(R.filter(crit(w)), v), delete: async w => gone(R.filter(crit(w))), softDelete: async w => gone(R.filter(crit(w))), remove: async v => { gone(R.filter(d => [].concat(v).some(x => meets(d[id()], x[id()])))); return v; }, clear: async () => { R.length = 0; }, increment: async (w, k, n) => up(R.filter(crit(w)), Object.fromEntries([[k, () => `"${k}" + ${n}`]])), decrement: async (w, k, n) => up(R.filter(crit(w)), Object.fromEntries([[k, () => `"${k}" - ${n}`]])),
    upsert: async (v, o) => { const keys = Array.isArray(o) ? o : o && o.conflictPaths && (Array.isArray(o.conflictPaths) ? o.conflictPaths : Object.keys(o.conflictPaths)) || [id()]; for (const x of [].concat(v)) { const d = R.find(r => keys.every(k => meets(r[k], x[k]))); put(d ? { ...x, [id()]: d[id()] } : { ...x }); } return { identifiers: [], raw: [] }; }, sum: async (k, w) => R.filter(d => holds(d, w)).reduce((a, d) => a + Number(d[k] || 0), 0), average: async (k, w) => { const l = R.filter(d => holds(d, w)); return l.length ? l.reduce((a, d) => a + Number(d[k] || 0), 0) / l.length : null; }, maximum: async (k, w) => R.filter(d => holds(d, w)).map(d => d[k]).sort(less).pop() ?? null, minimum: async (k, w) => R.filter(d => holds(d, w)).map(d => d[k]).sort(less)[0] ?? null, query: async () => [], extend: x => Object.assign(Object.create(repo), x), createQueryBuilder: a => build(repo, a) };
  repos.set(C, repo); return repo;
}
function build(repo, alias = '') {      // a query put together step by step
  const given = {}, tests = [], sorts = [], picks = [], groups = [], wants = []; let most, from = 0, mode = 'select', set = {}, values = [], calm = false;
  const field = s => String(s).replace(/["`]/g, '').replace(new RegExp(`^${alias}\\.`), ''), read = (d, s) => { const f = field(s); if (!f.includes('.')) return d[f]; const [a, b] = f.split('.'), k = Object.keys(entity(repo.target).rel).find(x => x === a) || (joined[a] || '').split('.').pop(); const y = k && repo.shape(d, [k])[k]; return y ? y[b] : d[b]; }, joined = {};
  const value = s => { s = s.trim(); const m = /^\(?\s*:(?:\.\.\.)?(\w+)\s*\)?$/.exec(s); return m ? given[m[1]] : /^'.*'$/.test(s) ? s.slice(1, -1) : /^(true|false)$/i.test(s) ? /true/i.test(s) : /^now\(\)$/i.test(s) ? new Date(host.now()) : Number(s); };
  const single = s => { let m; s = s.trim().replace(/^\((.*)\)$/, '$1'); if (/^(1\s*=\s*1|true)$/i.test(s)) return () => true;
    if ((m = /^([\w."`]+)\s+is\s+(not\s+)?null$/i.exec(s))) return d => (read(d, m[1]) == null) === !m[2]; if ((m = /^([\w."`]+)\s+between\s+(\S+)\s+\u0001\s+(\S+)$/i.exec(s))) return d => { const x = read(d, m[1]); return x != null && less(x, value(m[2])) >= 0 && less(x, value(m[3])) <= 0; };
    if ((m = /^([\w."`]+)\s*(not\s+in|in|not\s+like|like|ilike|=|!=|<>|>=|<=|>|<)\s*(.+)$/i.exec(s))) return d => { const x = read(d, m[1]), y = value(m[3]), o = m[2].toLowerCase().replace(/\s+/g, ' '); return o === 'in' ? [].concat(y).some(v => meets(x, v)) : o === 'not in' ? ![].concat(y).some(v => meets(x, v)) : o === 'like' ? pattern(y).test(String(x)) : o === 'ilike' ? new RegExp(pattern(y).source, 'i').test(String(x)) : o === 'not like' ? !pattern(y).test(String(x)) : o === '=' ? meets(x, y) : o === '!=' || o === '<>' ? !meets(x, y) : x != null && (o === '>' ? less(x, y) > 0 : o === '<' ? less(x, y) < 0 : o === '>=' ? less(x, y) >= 0 : less(x, y) <= 0); };
    host.lacks('typeorm where: ' + s.slice(0, 60)); return () => true; };
  const rule = s => { if (typeof s === 'function') return () => true; if (s && s.tests) return s.tests; if (typeof s !== 'string') return d => repo.holds(d, s); const t = s.replace(/(between\s+\S+\s+)and/gi, '$1\u0001'); const ors = t.split(/\s+or\s+/i).map(x => x.split(/\s+and\s+/i).map(y => single(y.replace(/^\(+(?!:)|(?<![(\w])\)+$/g, '')))); return d => ors.some(l => l.every(f => f(d))); };
  const rows = () => { let l = repo.rows.filter(d => tests.reduce((ok, [how, f]) => how === 'or' ? ok || f(d) : ok && f(d), true)); if (sorts.length) l = [...l].sort((a, b) => { for (const [k, w] of sorts) { const c = less(read(a, k), read(b, k)); if (c) return /desc/i.test(w || '') ? -c : c; } return 0; }); return l; }, cut = l => l.slice(from, most === undefined ? undefined : from + most);
  const figure = (e, l) => { const m = /^(count|sum|avg|min|max)\s*\(\s*(?:distinct\s+)?([^)]*)\)/i.exec(String(e).replace(/^coalesce\(\s*/i, '')); if (!m) { const c = l[0]; return c ? copy(read(c, e)) ?? null : null; } const v = l.map(d => read(d, m[2])).filter(x => x != null), n = v.map(Number), f = m[1].toLowerCase(); return f === 'count' ? String(m[2] === '*' ? l.length : /distinct/i.test(e) ? new Set(v.map(String)).size : v.length) : !v.length ? (/^coalesce/i.test(e) ? '0' : null) : f === 'sum' ? String(n.reduce((a, b) => a + b, 0)) : f === 'avg' ? String(n.reduce((a, b) => a + b, 0) / n.length) : [...v].sort(less)[f === 'min' ? 0 : v.length - 1]; };
  const raw = () => { const agg = picks.some(p => /^(coalesce\(\s*)?(count|sum|avg|min|max)\s*\(/i.test(p[0])), l = rows(), sets = groups.length ? [...l.reduce((m, d) => { const k = JSON.stringify(groups.map(g => read(d, g))); if (!m.has(k)) m.set(k, []); m.get(k).push(d); return m; }, new Map()).values()] : agg ? [l] : l.map(d => [d]); return cut(sets.map(s => picks.length ? Object.fromEntries(picks.map(([e, n]) => [n || String(e).replace(/["`]/g, '').replace('.', '_'), figure(e, s)])) : Object.fromEntries(Object.entries(s[0]).map(([k, v]) => [`${alias}_${k}`, v])))); };
  const run = async () => { if (mode === 'update') return repo.update(rows().map(d => d[repo.id()]), set); if (mode === 'delete') return repo.delete(rows().map(d => d[repo.id()])); if (mode === 'insert') { const out = []; for (const v of [].concat(values)) try { out.push(await repo.insert(v)); } catch (e) { if (!calm) throw e; } return { identifiers: out.flatMap(x => x.identifiers), raw: [] }; } return raw(); };
  const whole = () => cut(rows()).map(d => repo.shape(d, wants)), q = { tests: null, look: () => rows().length > 0, where: (s, p) => { Object.assign(given, p); tests.length = 0; tests.push(['and', rule(s)]); return q; }, andWhere: (s, p) => { Object.assign(given, p); tests.push(['and', rule(s)]); return q; }, orWhere: (s, p) => { Object.assign(given, p); tests.push(['or', rule(s)]); return q; }, setParameter: (k, v) => { given[k] = v; return q; }, setParameters: p => { Object.assign(given, p); return q; }, orderBy: (k, w) => { sorts.length = 0; if (k && typeof k === 'object') sorts.push(...Object.entries(k)); else if (k) sorts.push([k, w]); return q; }, addOrderBy: (k, w) => { sorts.push([k, w]); return q; }, groupBy: g => { groups.push(g); return q; }, addGroupBy: g => { groups.push(g); return q; }, limit: n => { most = n; return q; }, take: n => { most = n; return q; }, offset: n => { from = n || 0; return q; }, skip: n => { from = n || 0; return q; },
    select: (e, n) => { if (e === undefined) return q; picks.length = 0; for (const x of [].concat(e)) picks.push([x, n]); return q; }, addSelect: (e, n) => { for (const x of [].concat(e)) picks.push([x, n]); return q; }, distinct: () => q, distinctOn: () => q, getMany: async () => whole(), getOne: async () => whole()[0] || null, getOneOrFail: async () => { const x = whole()[0]; if (!x) throw new Error('EntityNotFoundError'); return x; }, getCount: async () => rows().length, getManyAndCount: async () => [whole(), rows().length], getExists: async () => rows().length > 0, getRawMany: async () => raw(), getRawOne: async () => raw()[0], execute: run, update: (C, v) => { if (typeof C === 'function') { repo = repository(C); if (v) set = v; } else if (C) set = C; mode = 'update'; return q; }, set: v => { set = v; return q; }, delete: () => { mode = 'delete'; return q; }, insert: () => { mode = 'insert'; return q; }, into: C => { repo = repository(C); return q; }, from: (C, a) => { repo = repository(C); if (a) alias = a; return q; }, values: v => { values = v; return q; }, orIgnore: () => { calm = true; return q; }, orUpdate: () => { calm = true; return q; }, returning: () => q, softDelete: () => { mode = 'delete'; return q; }, clone: () => q, getQuery: () => '', getSql: () => '', setLock: () => q, cache: () => q, useTransaction: () => q, having: () => q, withDeleted: () => q, printSql: () => q, stream: async () => new EventEmitter() };
  for (const k of ['leftJoin', 'innerJoin', 'leftJoinAndSelect', 'innerJoinAndSelect', 'leftJoinAndMapOne', 'leftJoinAndMapMany']) q[k] = (p, a) => { if (typeof p === 'string') { joined[a] = p; if (/Select/.test(k)) wants.push(joined[p.split('.')[0]] ? field(joined[p.split('.')[0]]) + '.' + p.split('.')[1] : field(p)); } return q; };
  return q;
}
const manager = { getRepository: C => repository(C), getCustomRepository: C => new C(), create: (C, v) => repository(C).create(v || {}), query: async () => [], transaction: async (a, b) => (b || a)(manager), createQueryBuilder: (C, a) => C ? build(repository(C), a) : build(repository(class Nothing {}), ''), connection: null, async save(C, v) { if (typeof C !== 'function') { v = C; const l = [].concat(v); const out = []; for (const x of l) out.push(await repository(x.constructor).save(x)); return Array.isArray(v) ? out : out[0]; } return repository(C).save(v); }, async remove(C, v) { if (v === undefined) { v = C; C = [].concat(v)[0].constructor; } return repository(C).remove(v); }, release: async () => {} };
for (const k of ['find', 'findOne', 'findOneBy', 'findBy', 'findOneOrFail', 'findOneByOrFail', 'findAndCount', 'count', 'countBy', 'update', 'delete', 'insert', 'upsert', 'softDelete', 'increment', 'decrement', 'exists', 'existsBy', 'clear', 'sum']) manager[k] = (C, ...a) => repository(C)[k](...a);
class DataSource { constructor(o) { this.options = o || {}; this.isInitialized = this.isConnected = true; this.manager = manager; } async initialize() { return this; } async connect() { return this; } async destroy() {} async close() {} async synchronize() {} async runMigrations() { return []; } async showMigrations() { return false; } async query() { return []; } getRepository(C) { return repository(C); } getMetadata(C) { return repository(C).metadata; } get entityMetadatas() { return []; } transaction(a, b) { return manager.transaction(a, b); } createQueryBuilder(C, a) { return manager.createQueryBuilder(C, a); } createEntityManager() { return manager; } createQueryRunner() { return { manager, connect: async () => {}, startTransaction: async () => {}, commitTransaction: async () => {}, rollbackTransaction: async () => {}, release: async () => {}, query: async () => [], isTransactionActive: true, connection: this }; } }
const source = new DataSource(); manager.connection = source; manager.dataSource = source;
pack('typeorm', () => {
  const col = more => (a, b) => (P, name) => { M(P.constructor).cols[name] = { o: typeof a === 'string' ? { type: a, ...b } : a && typeof a === 'object' ? a : {}, ...more }; }, rel = (kind, isOne) => (to, back, o) => (P, name) => { const x = typeof back === 'object' && back ? back : o || {}; M(P.constructor).rel[name] = { kind, one: isOne, to: () => { const C = typeof to === 'string' ? [...repos.keys()].find(y => y.name === to) : /^class\b/.test(String(to)) ? to : to(); return C; }, eager: !!x.eager, cascade: !!x.cascade }; };
  class BaseEntity { async save() { return repository(this.constructor).save(this); } async remove() { return repository(this.constructor).remove(this); } static getRepository() { return repository(this); } static createQueryBuilder(a) { return build(repository(this), a); } }
  for (const k of ['find', 'findOne', 'findOneBy', 'findBy', 'findOneOrFail', 'findOneByOrFail', 'findAndCount', 'count', 'countBy', 'create', 'insert', 'update', 'delete', 'upsert', 'clear', 'merge']) BaseEntity[k] = function (...a) { return repository(this)[k](...a); };
  class Repository { constructor(C) { return new Proxy(this, { get: (o, k) => k in o && k !== 'constructor' ? o[k] : repository(C)[k] }); } }
  return loose({ ...finds, Entity: nothing, ViewEntity: nothing, Column: col({}), PrimaryColumn: col({ key: 'given' }), PrimaryGeneratedColumn: a => (P, name) => { M(P.constructor).cols[name] = { o: {}, key: a === 'uuid' ? 'uuid' : 'counts' }; }, CreateDateColumn: col({ made: true }), UpdateDateColumn: col({ renew: true }), DeleteDateColumn: col({}), VersionColumn: col({}), ManyToOne: rel('ManyToOne', true), OneToOne: rel('OneToOne', true), OneToMany: rel('OneToMany', false), ManyToMany: rel('ManyToMany', false), JoinColumn: nothing, JoinTable: nothing, Index: nothing, Unique: nothing, Check: nothing, BaseEntity, Repository, EntityManager: Object, DataSource, Connection: DataSource, Brackets: class { constructor(f) { const l = [], q = { where: (s, p) => { l.push(['and', s, p]); return q; }, andWhere: (s, p) => { l.push(['and', s, p]); return q; }, orWhere: (s, p) => { l.push(['or', s, p]); return q; } }; f(q); this.tests = d => l.reduce((ok, [how, s, p], i) => { const f = matcher(s, p); return how === 'or' && i ? ok || f(d) : ok && f(d); }, true); } },
    createConnection: async () => source, getConnection: () => source, getRepository: C => repository(C), getManager: () => manager, getCustomRepository: C => new C(), EntityRepository: nothing, EntitySchema: class { constructor(o) { this.options = o; } }, QueryFailedError: class extends Error {}, EntityNotFoundError: class extends Error {}, TypeORMError: class extends Error {} }); });
const matcher = (s, p) => { const one = repository(class Row {}); return d => { one.rows.length = 0; const x = {}; for (const [k, v] of Object.entries(d)) x[k] = v; one.rows.push(x); const a = (/([A-Za-z_]\w*)\./.exec(typeof s === 'string' ? s : '') || [])[1] || ''; const q = build(one, a); q.where(s, p); const hit = q.look(); one.rows.length = 0; return hit; }; };
const tokenOf = C => `repository ${typeof C === 'function' ? C.name : C}`;
pack('@nestjs/typeorm', () => own({ TypeOrmModule: { forRoot: () => dynamic({}), forRootAsync: () => dynamic({}), forFeature: l => { for (const C of l || []) repository(C); return dynamic({}, { providers: (l || []).map(C => ({ provide: tokenOf(C), useFactory: () => repository(C) })) }); } }, InjectRepository: C => inject(tokenOf(C)), InjectDataSource: () => inject('typeorm source'), InjectConnection: () => inject('typeorm source'), InjectEntityManager: () => inject('typeorm manager'), getRepositoryToken: tokenOf, getDataSourceToken: () => 'typeorm source' }));
world.typeorm = box => { box.known.set('typeorm source', { useValue: source }); box.known.set('typeorm manager', { useValue: manager }); box.known.set(DataSource, { useValue: source }); };
}
