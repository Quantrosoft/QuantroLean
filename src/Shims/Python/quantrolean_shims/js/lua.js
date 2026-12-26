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
// Lua 5.1 programs, translated to JavaScript.
//
//   const chunk = compile(text, name);        a function (env) => what the file returns
//   const env = new Env(); env.set('x', 1); chunk(env); env.get('Update')
//
// nil is undefined, booleans, numbers and strings are JavaScript's own, a table is a Table, a function takes its arguments one by one.
// What gives no or one value gives it plainly; two values and more come as a Ret. An object of the host derives from Host: `L` of its
// class holds its functions (self first), get(key) and set(key, value) the rest.
// A translated program reaches nothing but its own names and the ones its Env holds: every name it writes gets a mark ($name for a
// global, name$3 for a local), so none can mean a name of JavaScript. Line numbers are those of the Lua file.

const vm = require('vm');

class LuaError extends Error { constructor(value) { super(typeof value === 'string' ? value : tostr(value)); this.name = 'LuaError'; this.value = value; } }
class Ret { constructor(a) { this.a = a; } }
class Host { get() { return undefined; } set(k) { throw new LuaError(`attempt to set field '${tostr(k)}' of a ${this.constructor.name}`); } }
Host.prototype.L = Object.create(null);

class Table {
  constructor(a, pairs) {
    this.a = a || [undefined];      // 1..n without a hole
    this.h = null;
    this.mt = undefined;
    if (pairs) for (let i = 0; i < pairs.length; i += 2) this.set(pairs[i], pairs[i + 1]);
  }
  get(k) {
    if (typeof k === 'number' && k > 0 && k < this.a.length && k === Math.floor(k)) return this.a[k];
    return this.h === null ? undefined : this.h.get(k);
  }
  set(k, v) {
    if (typeof k === 'number') {
      const a = this.a, n = a.length;
      if (k > 0 && k < n && k === Math.floor(k)) {
        a[k] = v;
        if (v === undefined && k === n - 1) { let m = n - 1; while (m > 1 && a[m - 1] === undefined) m--; a.length = m; }
        return;
      }
      if (k === n) {
        if (v === undefined) return;
        a.push(v);
        if (this.h !== null) { this.h.delete(k); for (let j = n + 1; this.h.size && this.h.has(j); j++) { const x = this.h.get(j); this.h.delete(j); if (x === undefined) break; a.push(x); } }
        return;
      }
      if (k !== k) throw new LuaError('table index is NaN');
    } else if (k === undefined) throw new LuaError('table index is nil');
    if (this.h === null) { if (v === undefined) return; this.h = new Map(); }
    if (v === undefined) { if (this.h.has(k)) this.h.set(k, undefined); } else this.h.set(k, v);
  }
  len() { return this.a.length - 1; }
  keys() {
    const out = [];
    for (let i = 1; i < this.a.length; i++) out.push(i);
    if (this.h !== null) for (const [k, v] of this.h) if (v !== undefined) out.push(k);
    return out;
  }
  next(k) {      // the order of a walk stays while it only clears fields
    if (k === undefined || !this.walk) { this.walk = this.keys(); this.place = new Map(this.walk.map((x, i) => [x, i])); }
    let i = k === undefined ? 0 : this.place.get(k) + 1;
    if (i !== i) throw new LuaError("invalid key to 'next'");
    for (; i < this.walk.length; i++) { const v = this.get(this.walk[i]); if (v !== undefined) return new Ret([this.walk[i], v]); }
    return undefined;
  }
}

// ---------------------------------------------------------------------------------------------------------------- values
function type(v) {
  if (v === undefined || v === null) return 'nil';
  switch (typeof v) { case 'number': return 'number'; case 'string': return 'string'; case 'boolean': return 'boolean'; case 'function': return 'function'; }
  return v instanceof Table ? 'table' : v.kind || 'userdata';
}
function num2str(n) {
  if (Number.isInteger(n) && Math.abs(n) < 1e15) return Object.is(n, -0) ? '-0' : String(n);
  if (n !== n) return 'nan';
  if (n === Infinity) return 'inf';
  if (n === -Infinity) return '-inf';
  return general(n, 14, false);
}
function general(n, p, alt) {      // %.<p>g
  if (n === 0) return Object.is(n, -0) ? '-0' : '0';
  p = p || 1;
  const e = Number(n.toExponential(p - 1).split('e')[1]);
  let s = e < -4 || e >= p ? n.toExponential(p - 1) : n.toFixed(Math.max(0, p - 1 - e));
  if (!alt) s = s.includes('e') ? s.replace(/\.?0+e/, 'e') : s.includes('.') ? s.replace(/\.?0+$/, '') : s;
  return s.replace(/e([+-])(\d)$/, 'e$10$2');
}
const ids = new WeakMap();
let nextId = 0x10000;
function tostr(v) {
  switch (typeof v) { case 'string': return v; case 'number': return num2str(v); case 'boolean': return v ? 'true' : 'false'; case 'undefined': return 'nil'; }
  if (v === null) return 'nil';
  if (v instanceof Table) { const m = meta(v, '__tostring'); if (m !== undefined) return one(m(v)); }
  if (!ids.has(v)) ids.set(v, (nextId += 16).toString(16).padStart(8, '0'));
  return type(v) + ': ' + ids.get(v);
}
function tonum(v, base) {
  if (typeof v === 'number' && base === undefined) return v;
  if (typeof v !== 'string' && !(typeof v === 'number')) return undefined;
  const s = String(v).trim();
  if (base !== undefined && base !== 10) {
    const x = s.toLowerCase().replace(/^0x/, base === 16 ? '' : '0x');
    let n = 0;
    if (!x) return undefined;
    for (const c of x) { const d = parseInt(c, 36); if (!(d < base)) return undefined; n = n * base + d; }
    return n;
  }
  if (/^[+-]?0x[0-9a-f]+$/i.test(s)) return s[0] === '-' ? -parseInt(s.slice(1), 16) : parseInt(s.replace('+', ''), 16);
  return /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(s) ? Number(s) : undefined;
}
const meta = (v, name) => v instanceof Table && v.mt !== undefined ? v.mt.get(name) : undefined;
const one = v => v instanceof Ret ? v.a[0] : v;
const nth = (v, i) => v instanceof Ret ? v.a[i] : i === 0 ? v : undefined;
const all = v => v instanceof Ret ? v.a : v === undefined ? [] : [v];
const ret = a => a.length === 1 ? a[0] : a.length === 0 ? undefined : new Ret(a);
const truth = v => v !== undefined && v !== false && v !== null;

const SIGNS = ['+', '-', '*', '/', '%', '^'], NAMES = ['__add', '__sub', '__mul', '__div', '__mod', '__pow'];
const what = v => type(v) + ' value';
function arith(k, a, b) {
  const x = tonum(a), y = tonum(b);
  if (x !== undefined && y !== undefined) switch (k) { case 0: return x + y; case 1: return x - y; case 2: return x * y; case 3: return x / y; case 4: return x - Math.floor(x / y) * y; default: return Math.pow(x, y); }
  const m = meta(a, NAMES[k]) || meta(b, NAMES[k]);
  if (m !== undefined) return one(m(a, b));
  throw new LuaError(`attempt to perform arithmetic (${SIGNS[k]}) on a ${what(x === undefined ? a : b)}`);
}
const add = (a, b) => typeof a === 'number' && typeof b === 'number' ? a + b : arith(0, a, b);
const sub = (a, b) => typeof a === 'number' && typeof b === 'number' ? a - b : arith(1, a, b);
const mul = (a, b) => typeof a === 'number' && typeof b === 'number' ? a * b : arith(2, a, b);
const div = (a, b) => typeof a === 'number' && typeof b === 'number' ? a / b : arith(3, a, b);
const mod = (a, b) => typeof a === 'number' && typeof b === 'number' ? a - Math.floor(a / b) * b : arith(4, a, b);
const pow = (a, b) => typeof a === 'number' && typeof b === 'number' ? Math.pow(a, b) : arith(5, a, b);
function unm(a) {
  if (typeof a === 'number') return -a;
  const x = tonum(a), m = meta(a, '__unm');
  if (x !== undefined) return -x;
  if (m !== undefined) return one(m(a, a));
  throw new LuaError(`attempt to perform arithmetic on a ${what(a)}`);
}
function order(k, a, b) {
  if (typeof a === 'string' && typeof b === 'string') return k === '__lt' ? a < b : a <= b;
  const m = meta(a, k) || meta(b, k);
  if (m !== undefined) return truth(one(m(a, b)));
  if (k === '__le' && (meta(a, '__lt') || meta(b, '__lt'))) return !order('__lt', b, a);
  throw new LuaError(`attempt to compare ${type(a) === type(b) ? `two ${type(a)} values` : `${type(a)} with ${type(b)}`}`);
}
const lt = (a, b) => typeof a === 'number' && typeof b === 'number' ? a < b : order('__lt', a, b);
const le = (a, b) => typeof a === 'number' && typeof b === 'number' ? a <= b : order('__le', a, b);
function eq(a, b) {
  if (a === b) return true;
  if (!(a instanceof Table && b instanceof Table)) return false;
  const m = meta(a, '__eq');
  return m !== undefined && m === meta(b, '__eq') && truth(one(m(a, b)));
}
function cat(a, b) {
  if (typeof a === 'string' && typeof b === 'string') return a + b;
  const x = typeof a === 'string' || typeof a === 'number', y = typeof b === 'string' || typeof b === 'number';
  if (x && y) return tostr(a) + tostr(b);
  const m = meta(a, '__concat') || meta(b, '__concat');
  if (m !== undefined) return one(m(a, b));
  throw new LuaError(`attempt to concatenate a ${what(x ? b : a)}`);
}
function len(v) {
  if (typeof v === 'string') return v.length;
  if (v instanceof Table) return v.len();
  throw new LuaError(`attempt to get length of a ${what(v)}`);
}
function idx(o, k) {
  if (o instanceof Host) { if (typeof k !== 'string') return o.get(k); const f = o.L[k]; return f !== undefined ? f : o.get(k); }
  if (o instanceof Table) {
    const v = o.get(k);
    if (v !== undefined || o.mt === undefined) return v;
    const m = o.mt.get('__index');
    return m === undefined ? undefined : typeof m === 'function' ? one(m(o, k)) : idx(m, k);
  }
  if (typeof o === 'string') return typeof k === 'string' ? STRING.get(k) : undefined;
  throw new LuaError(`attempt to index a ${what(o)} (key '${tostr(k)}')`);
}
function put(o, k, v) {
  if (o instanceof Table) {
    if (o.mt !== undefined && o.get(k) === undefined) {
      const m = o.mt.get('__newindex');
      if (m !== undefined) { if (typeof m === 'function') m(o, k, v); else put(m, k, v); return; }
    }
    o.set(k, v);
  } else if (o instanceof Host) o.set(k, v);
  else throw new LuaError(`attempt to index a ${what(o)} (key '${tostr(k)}')`);
}
function fn(f, name) {
  if (typeof f === 'function') return f;
  const m = meta(f, '__call');
  if (m !== undefined) return (...a) => m(f, ...a);
  throw new LuaError(`attempt to call ${name ? `'${name}' ` : ''}(a ${what(f)})`);
}
function loopNumber(v, which) { const x = tonum(v); if (x === undefined) throw new LuaError(`'for' ${which} must be a number`); return x; }
function join(a, tail) { const t = all(tail); return t.length ? ret(a.concat(t)) : ret(a); }

// ---------------------------------------------------------------------------------------------------------------- strings
const CLASS = {
  a: c => c >= 65 && c <= 90 || c >= 97 && c <= 122, d: c => c >= 48 && c <= 57, l: c => c >= 97 && c <= 122, u: c => c >= 65 && c <= 90, s: c => c === 32 || c >= 9 && c <= 13,
  c: c => c < 32 || c === 127, p: c => c >= 33 && c <= 47 || c >= 58 && c <= 64 || c >= 91 && c <= 96 || c >= 123 && c <= 126, x: c => CLASS.d(c) || c >= 65 && c <= 70 || c >= 97 && c <= 102, z: c => c === 0,
};
CLASS.w = c => CLASS.a(c) || CLASS.d(c);
function inClass(c, k) { const f = CLASS[k.toLowerCase()]; return f ? k >= 'a' ? f(c) : !f(c) : c === k.charCodeAt(0); }

class Pattern {      // one try of a Lua pattern at a place of a text
  constructor(s, p) { this.s = s; this.p = p; this.caps = []; this.steps = 0; }
  end(p) {      // the place behind the single character class at p
    const P = this.p;
    if (p >= P.length) throw new LuaError('malformed pattern');
    if (P[p] === '%') { if (p + 1 >= P.length) throw new LuaError("malformed pattern (ends with '%')"); return p + 2; }
    if (P[p] !== '[') return p + 1;
    let q = p + 1;
    if (P[q] === '^') q++;
    do { if (q >= P.length) throw new LuaError("malformed pattern (missing ']')"); if (P[q++] === '%') q++; } while (P[q] !== ']');
    return q + 1;
  }
  single(i, p, e) {
    if (i >= this.s.length) return false;
    const c = this.s.charCodeAt(i), P = this.p;
    if (P[p] === '.') return true;
    if (P[p] === '%') return inClass(c, P[p + 1]);
    if (P[p] !== '[') return P.charCodeAt(p) === c;
    let q = p + 1, not = false;
    if (P[q] === '^') { not = true; q++; }
    for (; q < e - 1; q++) {
      if (P[q] === '%') { q++; if (inClass(c, P[q])) return !not; } else if (P[q + 1] === '-' && q + 2 < e - 1) { if (P.charCodeAt(q) <= c && c <= P.charCodeAt(q + 2)) return !not; q += 2; } else if (P.charCodeAt(q) === c) return !not;
    }
    return not;
  }
  match(i, p) {
    const P = this.p, s = this.s;
    if (++this.steps > 5e6) throw new LuaError('pattern too complex');
    for (;;) {
      if (p >= P.length) return i;
      if (P[p] === '(') {
        const at = P[p + 1] === ')';
        this.caps.push({ from: i, to: at ? -2 : -1 });
        const r = this.match(i, p + (at ? 2 : 1));
        if (r < 0) this.caps.pop();
        return r;
      }
      if (P[p] === ')') {
        let k = this.caps.length - 1;
        while (k >= 0 && this.caps[k].to !== -1) k--;
        if (k < 0) throw new LuaError('invalid pattern capture');
        this.caps[k].to = i;
        const r = this.match(i, p + 1);
        if (r < 0) this.caps[k].to = -1;
        return r;
      }
      if (P[p] === '$' && p + 1 === P.length) return i === s.length ? i : -1;
      if (P[p] === '%' && P[p + 1] === 'b') {
        if (s[i] !== P[p + 2]) return -1;
        let n = 1, j = i + 1;
        for (; j < s.length; j++) { if (s[j] === P[p + 3]) { if (--n === 0) break; } else if (s[j] === P[p + 2]) n++; }
        if (j >= s.length) return -1;
        i = j + 1; p += 4; continue;
      }
      if (P[p] === '%' && P[p + 1] === 'f') {
        const e = this.end(p + 2), was = i === 0 ? 0 : s.charCodeAt(i - 1), is = i < s.length ? s.charCodeAt(i) : 0, t = new Pattern(String.fromCharCode(was, is), P);
        if (t.single(0, p + 2, e) || !t.single(1, p + 2, e)) return -1;
        p = e; continue;
      }
      if (P[p] === '%' && CLASS.d(P.charCodeAt(p + 1))) {
        const c = this.caps[+P[p + 1] - 1];
        if (!c || c.to < 0) throw new LuaError('invalid capture index');
        const x = s.slice(c.from, c.to);
        if (!s.startsWith(x, i)) return -1;
        i += x.length; p += 2; continue;
      }
      const e = this.end(p), q = P[e];
      if (q === '?') { if (this.single(i, p, e)) { const r = this.match(i + 1, e + 1); if (r >= 0) return r; } p = e + 1; continue; }
      if (q === '-') { for (;;) { const r = this.match(i, e + 1); if (r >= 0) return r; if (!this.single(i, p, e)) return -1; i++; } }
      if (q === '*' || q === '+') {
        let n = 0;
        while (this.single(i + n, p, e)) n++;
        for (const least = q === '+' ? 1 : 0; n >= least; n--) { const r = this.match(i + n, e + 1); if (r >= 0) return r; }
        return -1;
      }
      if (!this.single(i, p, e)) return -1;
      i++; p = e;
    }
  }
  found(from, to) { return this.caps.length ? this.caps.map(c => c.to === -2 ? c.from + 1 : this.s.slice(c.from, c.to)) : from === undefined ? [] : [this.s.slice(from, to)]; }
}
function search(s, p, init) {
  const fixed = p[0] === '^', body = fixed ? p.slice(1) : p;
  for (let i = init; i <= s.length; i++) { const m = new Pattern(s, body), e = m.match(i, 0); if (e >= 0) return [i, e, m]; if (fixed) break; }
  return null;
}
function text(v, i, f) { if (typeof v === 'string') return v; if (typeof v === 'number') return tostr(v); throw new LuaError(`bad argument #${i} to '${f}' (string expected, got ${v === undefined ? 'no value' : type(v)})`); }
function number(v, i, f) { const x = tonum(v); if (x === undefined) throw new LuaError(`bad argument #${i} to '${f}' (number expected, got ${v === undefined ? 'no value' : type(v)})`); return x; }
const start = (i, n) => i === undefined ? 0 : i > 0 ? i - 1 : i < 0 ? Math.max(0, n + i) : 0;

function find(s, p, init, plain) {
  s = text(s, 1, 'find'); p = text(p, 2, 'find');
  const at = start(tonum(init), s.length);
  if (at > s.length) return undefined;
  if (truth(plain) || !/[\^$*+?.()[\]%-]/.test(p)) { const i = s.indexOf(p, at); return i < 0 ? undefined : new Ret([i + 1, i + p.length]); }
  const r = search(s, p, at);
  return r === null ? undefined : new Ret([r[0] + 1, r[1], ...r[2].found()]);
}
function gsub(s, p, by, most) {
  s = text(s, 1, 'gsub'); p = text(p, 2, 'gsub');
  const fixed = p[0] === '^', body = fixed ? p.slice(1) : p, max = most === undefined ? Infinity : tonum(most);
  let out = '', i = 0, n = 0;
  while (n < max) {
    const m = new Pattern(s, body), e = m.match(i, 0);
    if (e >= 0) {
      n++;
      const whole = s.slice(i, e), c = m.found(i, e);
      let v;
      if (typeof by === 'function') v = one(by(...c)); else if (by instanceof Table) v = idx(by, c[0]);
      else v = text(by, 3, 'gsub').replace(/%(.)/g, (q, k) => k === '0' ? whole : CLASS.d(k.charCodeAt(0)) ? tostr(c[+k - 1]) : k);
      out += truth(v) ? tostr(v) : whole;
    }
    if (e > i) i = e; else if (i < s.length) out += s[i++]; else break;
    if (fixed) break;
  }
  return new Ret([out + s.slice(i), n]);
}
function format(f, ...args) {
  let i = 0;
  return text(f, 1, 'format').replace(/%([-+ #0]*)(\d*)(?:\.(\d*))?([diuoxXcsqeEfgG%])/g, (q, flags, width, prec, k) => {
    if (k === '%') return '%';
    if (i >= args.length) throw new LuaError(`bad argument #${i + 2} to 'format' (no value)`);
    const v = args[i++];
    let s;
    if (k === 's') { s = tostr(v); if (prec !== undefined) s = s.slice(0, +prec); } else if (k === 'q') return '"' + tostr(v).replace(/["\\\n]/g, c => c === '\n' ? '\\\n' : '\\' + c) + '"';
    else {
      const n = number(v, i + 1, 'format');
      if (k === 'c') s = String.fromCharCode(n);
      else {
        const a = Math.abs(n), neg = n < 0 || Object.is(n, -0);
        if (n !== n || a === Infinity) s = n !== n ? 'nan' : 'inf';
        else if ('diu'.includes(k)) { s = String(Math.trunc(a)); if (prec !== undefined) s = s.padStart(+prec, '0'); } else if (k === 'o') s = Math.trunc(a).toString(8); else if (k === 'x' || k === 'X') s = (n < 0 ? 0x100000000 + Math.trunc(n) : Math.trunc(a)).toString(16);
        else {
          const p = prec === undefined ? 6 : +prec;
          s = k === 'f' ? a < 1e21 ? a.toFixed(Math.min(p, 100)) : BigInt(a).toString() : k === 'e' || k === 'E' ? a.toExponential(p).replace(/e([+-])(\d)$/, 'e$10$2') : general(a, p, flags.includes('#'));
        }
        if ('XEG'.includes(k)) s = s.toUpperCase();
        const sign = neg && n < 0 && !'xXo'.includes(k) ? '-' : flags.includes('+') ? '+' : flags.includes(' ') ? ' ' : '';
        if (flags.includes('0') && !flags.includes('-')) s = s.padStart(+width - sign.length, '0');
        s = sign + s;
      }
    }
    return flags.includes('-') ? s.padEnd(+width) : s.padStart(+width);
  });
}

function library(entries) { const t = new Table(); for (const k in entries) t.set(k, entries[k]); return t; }
const STRING = library({
  find, gsub, format,
  match(s, p, init) { s = text(s, 1, 'match'); const at = start(tonum(init), s.length), r = at > s.length ? null : search(s, text(p, 2, 'match'), at); return r === null ? undefined : ret(r[2].found(r[0], r[1])); },
  gmatch(s, p) { s = text(s, 1, 'gmatch'); p = text(p, 2, 'gmatch'); let i = 0; return () => { if (i > s.length) return undefined; const r = search(s, p, i); if (r === null) { i = s.length + 1; return undefined; } i = r[1] > r[0] ? r[1] : r[1] + 1; return ret(r[2].found(r[0], r[1])); }; },
  sub(s, i, j) { s = text(s, 1, 'sub'); const n = s.length; i = i === undefined ? 1 : number(i, 2, 'sub'); j = j === undefined ? -1 : number(j, 3, 'sub'); if (i < 0) i = Math.max(n + i + 1, 1); else if (i === 0) i = 1; if (j < 0) j = n + j + 1; return i > j ? '' : s.slice(i - 1, j); },
  len: s => text(s, 1, 'len').length, upper: s => text(s, 1, 'upper').toUpperCase(), lower: s => text(s, 1, 'lower').toLowerCase(), reverse: s => [...text(s, 1, 'reverse')].reverse().join(''),
  rep(s, n) { s = text(s, 1, 'rep'); n = Math.max(0, number(n, 2, 'rep')); if (s.length * n > 1e7) throw new LuaError('resulting string too large'); return s.repeat(n); },
  byte(s, i, j) { s = text(s, 1, 'byte'); const a = start(tonum(i), s.length), b = j === undefined ? a + 1 : tonum(j) < 0 ? s.length + tonum(j) + 1 : tonum(j), out = []; for (let k = a; k < Math.min(b, s.length); k++) out.push(s.charCodeAt(k)); return ret(out); },
  char: (...c) => String.fromCharCode(...c.map((x, i) => number(x, i + 1, 'char'))),
});

// ---------------------------------------------------------------------------------------------------------------- the standard functions
let seed = 20261226;
const random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
const M1 = names => { const o = {}; for (const k of names) { const f = Math[k]; o[k] = x => typeof x === 'number' ? f(x) : f(number(x, 1, k)); } return o; };
const MATH = library({
  ...M1(['abs', 'floor', 'ceil', 'sqrt', 'exp', 'log10', 'sin', 'cos', 'tan', 'asin', 'acos', 'atan', 'sinh', 'cosh', 'tanh']),
  log: (x, b) => b === undefined ? Math.log(number(x, 1, 'log')) : Math.log(number(x, 1, 'log')) / Math.log(number(b, 2, 'log')),
  atan2: (y, x) => Math.atan2(number(y, 1, 'atan2'), number(x, 2, 'atan2')), pow: (a, b) => Math.pow(number(a, 1, 'pow'), number(b, 2, 'pow')),
  max(...v) { let m = number(v[0], 1, 'max'); for (let i = 1; i < v.length; i++) { const x = number(v[i], i + 1, 'max'); if (x > m) m = x; } return m; },
  min(...v) { let m = number(v[0], 1, 'min'); for (let i = 1; i < v.length; i++) { const x = number(v[i], i + 1, 'min'); if (x < m) m = x; } return m; },
  fmod: (a, b) => number(a, 1, 'fmod') % number(b, 2, 'fmod'), mod: (a, b) => number(a, 1, 'mod') % number(b, 2, 'mod'),
  modf: x => new Ret([Math.trunc(number(x, 1, 'modf')), x - Math.trunc(x)]), rad: x => number(x, 1, 'rad') * Math.PI / 180, deg: x => number(x, 1, 'deg') * 180 / Math.PI,
  frexp(x) { x = number(x, 1, 'frexp'); if (x === 0 || !isFinite(x)) return new Ret([x, 0]); let e = Math.max(-1023, Math.floor(Math.log2(Math.abs(x))) + 1), m = x * Math.pow(2, -e); while (Math.abs(m) < 0.5) { m *= 2; e--; } while (Math.abs(m) >= 1) { m /= 2; e++; } return new Ret([m, e]); },
  ldexp: (m, e) => number(m, 1, 'ldexp') * Math.pow(2, number(e, 2, 'ldexp')), randomseed() {},
  random(a, b) { const r = random(); if (a === undefined) return r; if (b === undefined) { b = a; a = 1; } return Math.floor(r * (b - a + 1)) + a; },
  pi: Math.PI, huge: Infinity,
});
const isTable = (t, f) => { if (t instanceof Table) return t; throw new LuaError(`bad argument #1 to '${f}' (table expected, got ${t === undefined ? 'no value' : type(t)})`); };
const TABLE = library({
  insert(t, p, v) { isTable(t, 'insert'); if (arguments.length < 3) { t.set(t.len() + 1, p); return; } p = number(p, 2, 'insert'); const n = t.len(); if (p >= 1 && p <= n) t.a.splice(p, 0, v); else t.set(p, v); },
  remove(t, p) { isTable(t, 'remove'); const n = t.len(); if (n === 0) return undefined; p = p === undefined ? n : number(p, 2, 'remove'); if (p < 1 || p > n) return undefined; return t.a.splice(p, 1)[0]; },
  concat(t, sep = '', i = 1, j) { isTable(t, 'concat'); const out = []; for (let k = i, e = j === undefined ? t.len() : j; k <= e; k++) { const v = t.get(k); if (typeof v !== 'string' && typeof v !== 'number') throw new LuaError(`invalid value (${type(v)}) at index ${k} in table for 'concat'`); out.push(tostr(v)); } return out.join(sep); },
  sort(t, f) { const a = isTable(t, 'sort').a.slice(1); a.sort(f === undefined ? (x, y) => lt(x, y) ? -1 : lt(y, x) ? 1 : 0 : (x, y) => truth(one(f(x, y))) ? -1 : truth(one(f(y, x))) ? 1 : 0); t.a = [undefined, ...a]; },
  getn: t => isTable(t, 'getn').len(), maxn(t) { let m = isTable(t, 'maxn').len(); for (const k of t.keys()) if (typeof k === 'number' && k > m) m = k; return m; },
  foreach(t, f) { for (const k of isTable(t, 'foreach').keys()) { const r = one(f(k, t.get(k))); if (r !== undefined) return r; } return undefined; },
  foreachi(t, f) { for (let i = 1; i <= isTable(t, 'foreachi').len(); i++) { const r = one(f(i, t.get(i))); if (r !== undefined) return r; } return undefined; },
  unpack: (t, i, j) => unpack(t, i, j),
});
const bits = f => (a, ...b) => b.reduce((x, y) => f(x, number(y, 2, 'bit') | 0) | 0, number(a, 1, 'bit') | 0);
const BIT = library({
  band: bits((a, b) => a & b), bor: bits((a, b) => a | b), bxor: bits((a, b) => a ^ b), bnot: a => ~number(a, 1, 'bnot'), lshift: (a, n) => a << n, rshift: (a, n) => (a >>> n) | 0, arshift: (a, n) => a >> n, tobit: a => a | 0,
  tohex: (a, n = 8) => (a >>> 0).toString(16).padStart(8, '0').slice(-Math.abs(n)),
});
function unpack(t, i, j) { if (i === undefined && j === undefined) return ret(isTable(t, 'unpack').a.slice(1)); const out = []; for (let k = i === undefined ? 1 : i, e = j === undefined ? len(t) : j; k <= e; k++) out.push(idx(t, k)); return ret(out); }
function caught(e) { if (e instanceof LuaError) return typeof e.value === 'string' && !e.bare ? where(e) + e.value : e.value; if (e instanceof RangeError) return 'stack overflow'; if (e && e.stops) throw e; return String(e && e.message || e); }
function where(e) { const m = /lua:([^:()\n]+):(\d+)/.exec(e.stack || ''); return m ? `${m[1]}:${m[2]}: ` : ''; }

const BASE = {
  type: (...a) => { if (!a.length) throw new LuaError("bad argument #1 to 'type' (value expected)"); return type(a[0]); }, tostring: v => tostr(v),
  tonumber: (v, b) => tonum(v, b), unpack, rawget: (t, k) => isTable(t, 'rawget').get(k), rawset(t, k, v) { isTable(t, 'rawset').set(k, v); return t; }, rawequal: (a, b) => a === b, rawlen: t => len(t),
  assert(...a) { if (!truth(a[0])) throw Object.assign(new LuaError(a.length > 1 && a[1] !== undefined ? a[1] : 'assertion failed!'), { bare: true }); return ret(a); },
  error(v, level) { throw Object.assign(new LuaError(v), { bare: level === 0 }); },      // without a position, as the message of assert
  pcall(f, ...a) { try { return new Ret([true, ...all(fn(f)(...a))]); } catch (e) { return new Ret([false, caught(e)]); } },
  xpcall(f, h, ...a) { try { return new Ret([true, ...all(fn(f)(...a))]); } catch (e) { return new Ret([false, ...all(fn(h)(caught(e)))]); } },
  select(n, ...a) { if (n === '#') return a.length; n = number(n, 1, 'select'); return ret(n < 0 ? a.slice(n) : a.slice(n - 1)); },
  setmetatable(t, m) { isTable(t, 'setmetatable').mt = m; return t; },
  getmetatable(t) { return t instanceof Table ? t.mt === undefined ? undefined : t.mt.get('__metatable') === undefined ? t.mt : t.mt.get('__metatable') : undefined; },
  next: (t, k) => isTable(t, 'next').next(k),
  pairs(t) { const m = meta(t, '__pairs'); return m !== undefined ? m(t) : new Ret([BASE.next, isTable(t, 'pairs'), undefined]); },
  ipairs: t => new Ret([(x, i) => { const v = idx(x, i + 1); return v === undefined ? undefined : new Ret([i + 1, v]); }, isTable(t, 'ipairs'), 0]),
  print() {}, collectgarbage: () => 0, gcinfo: () => 0, string: STRING, math: MATH, table: TABLE, bit: BIT, _VERSION: 'Lua 5.1',
};

class Env {
  constructor() { this.extra = new Map(Object.entries(BASE)); this.names = null; this.extra.set('_G', new Globals(this)); }
  get(k) { const a = this.names !== null && Object.hasOwn(this.names, k) ? this.names[k] : null; return a === null ? this.extra.get(k) : a[0](); }
  set(k, v) { const a = this.names !== null && Object.hasOwn(this.names, k) ? this.names[k] : null; if (a === null) this.extra.set(k, v); else a[1](v); }
  share(names) {      // a second file of the same program: its names are the first one's
    if (this.names === null) this.names = { __proto__: null };
    for (const k in names) if (!Object.hasOwn(this.names, k)) this.names[k] = names[k];
  }
}
class Globals extends Host { constructor(env) { super(); this.env = env; this.kind = 'table'; } get(k) { return this.env.get(k); } set(k, v) { this.env.set(k, v); } }

// ---------------------------------------------------------------------------------------------------------------- the translator
const WORDS = new Set('and break do else elseif end false for function goto if in local nil not or repeat return then true until while'.split(' '));
const ESC = { a: '\x07', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t', v: '\v', '\\': '\\', '"': '"', "'": "'", '\n': '\n' };

function* tokens(src) {      // [kind, value, line, spelling]: kind n number, s string, i name, or the sign / word itself
  let i = 0, line = 1;
  const n = src.length, bad = m => { throw new LuaError(`${line}: ${m}`); };
  const long = at => { let k = at + 1; while (src[k] === '=') k++; return src[k] === '[' ? k - at - 1 : -1; };
  const body = (at, level) => {
    let a = at + level + 2;
    const close = ']' + '='.repeat(level) + ']', e = src.indexOf(close, a);
    if (e < 0) bad('unfinished long string');
    if (src[a] === '\r') a++;
    if (src[a] === '\n') a++;
    for (let k = at; k < e; k++) if (src[k] === '\n') line++;
    i = e + close.length;
    return src.slice(a, e);
  };
  if (src[0] === '#') i = Math.max(0, src.indexOf('\n'));
  while (i < n) {
    const c = src[i];
    if (c === '\n') { line++; i++; continue; }
    if (c === ' ' || c === '\t' || c === '\r' || c === '\f' || c === '\v' || c === '\u00a0' || c === '\ufeff') { i++; continue; }
    if (c === '-' && src[i + 1] === '-') {
      const level = src[i + 2] === '[' ? long(i + 2) : -1;
      if (level >= 0) body(i + 2, level); else { i = src.indexOf('\n', i); if (i < 0) i = n; }
      continue;
    }
    const at = line;
    if (/[A-Za-z_]/.test(c) || c > '\x7f') { let k = i + 1; while (k < n && (/\w/.test(src[k]) || src[k] > '\x7f')) k++; const w = src.slice(i, k); i = k; yield [WORDS.has(w) ? w : 'i', w, at]; continue; }
    if (/\d/.test(c) || c === '.' && /\d/.test(src[i + 1] || '')) {
      const m = /^(0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)/.exec(src.slice(i, i + 60));
      i += m[0].length;
      if (/[A-Za-z_]/.test(src[i] || '')) bad(`malformed number near '${m[0]}${src[i]}'`);
      yield ['n', Number(m[0]), at];
      continue;
    }
    if (c === '"' || c === "'") {
      let s = '', k = i + 1;
      for (;; k++) {
        if (k >= n || src[k] === '\n') bad('unfinished string');
        if (src[k] === c) break;
        if (src[k] !== '\\') { s += src[k]; continue; }
        k++;
        if (src[k] === '\r' && src[k + 1] === '\n') k++;
        if (src[k] === '\n') line++;
        const d = /^\d{1,3}/.exec(src.slice(k, k + 3));
        if (d) { s += String.fromCharCode(+d[0]); k += d[0].length - 1; } else if (src[k] === 'x' && /^[0-9a-fA-F]{2}/.test(src.slice(k + 1, k + 3))) { s += String.fromCharCode(parseInt(src.slice(k + 1, k + 3), 16)); k += 2; } else s += src[k] in ESC ? ESC[src[k]] : src[k];
      }
      i = k + 1;
      yield ['s', s, at];
      continue;
    }
    if (c === '[') { const level = long(i); if (level >= 0) { yield ['s', body(i, level), at]; continue; } }
    const three = src.slice(i, i + 3), two = three.slice(0, 2);
    const sign = three === '...' ? three : ['==', '~=', '<=', '>=', '..', '::'].includes(two) ? two : '+-*/%^#<>=(){}[];:,.'.includes(c) ? c : bad(`unexpected symbol near '${c}'`);
    i += sign.length;
    yield [sign, sign, at];
  }
  yield ['eof', '<eof>', line];
}

const PRIORITY = { or: [1, 1], and: [2, 2], '<': [3, 3], '>': [3, 3], '<=': [3, 3], '>=': [3, 3], '~=': [3, 3], '==': [3, 3], '..': [5, 4], '+': [6, 6], '-': [6, 6], '*': [7, 7], '/': [7, 7], '%': [7, 7], '^': [10, 9] };
const LIBS = new Set(['math', 'mathex', 'string', 'core']);

class Parser {      // a file as a tree: a node is [kind, line, ...]
  constructor(src) { this.t = [...tokens(src)]; this.i = 0; this.touched = new Set(); this.locals = [new Set()]; }
  get kind() { return this.t[this.i][0]; }
  get line() { return this.t[this.i][2]; }
  fail(m) { const q = this.t[this.i]; throw new LuaError(`${q[2]}: ${m} near '${q[1]}'`); }
  take(k) { if (this.kind !== k) return false; this.i++; return true; }
  need(k, open, at) { if (this.kind !== k) this.fail(open ? `'${k}' expected (to close '${open}' at line ${at})` : `'${k === 'i' ? 'name' : k}' expected`); return this.t[this.i++][1]; }
  block(...ends) {
    const out = [];
    while (!ends.includes(this.kind)) {
      if (this.kind === 'eof') this.fail(`'${ends[0]}' expected`);
      if (this.kind === 'return') {
        const line = this.line;
        this.i++;
        const v = ends.includes(this.kind) || this.kind === ';' ? [] : this.list();
        this.take(';');
        out.push(['return', line, v]);
        if (!ends.includes(this.kind)) this.fail(`'${ends[0]}' expected`);
        break;
      }
      const s = this.statement();
      if (s) out.push(s);
    }
    return out;
  }
  statement() {
    const line = this.line, k = this.kind;
    switch (k) {
      case ';': this.i++; return null;
      case 'if': {
        const arms = [];
        let last = null;
        this.i++;
        for (;;) {
          const c = this.expr();
          this.need('then');
          arms.push([c, this.block('elseif', 'else', 'end')]);
          if (this.take('elseif')) continue;
          if (this.take('else')) last = this.block('end');
          this.need('end', 'if', line);
          return ['if', line, arms, last];
        }
      }
      case 'while': { this.i++; const c = this.expr(); this.need('do'); const b = this.block('end'); this.need('end', 'while', line); return ['while', line, c, b]; }
      case 'do': { this.i++; const b = this.block('end'); this.need('end', 'do', line); return ['do', line, b]; }
      case 'repeat': { this.i++; const b = this.block('until'); this.need('until', 'repeat', line); return ['repeat', line, b, this.expr()]; }
      case 'break': this.i++; return ['break', line];
      case 'goto': this.i++; return ['goto', line, this.need('i')];
      case '::': { this.i++; const n = this.need('i'); this.need('::'); return ['label', line, n]; }
      case 'for': {
        this.i++;
        const names = [this.need('i')];
        if (this.take('=')) {
          const a = this.expr();
          this.need(',');
          const b = this.expr(), c = this.take(',') ? this.expr() : null;
          this.need('do');
          const body = this.block('end');
          this.need('end', 'for', line);
          return ['fornum', line, names[0], a, b, c, body];
        }
        while (this.take(',')) names.push(this.need('i'));
        this.need('in');
        const v = this.list();
        this.need('do');
        const body = this.block('end');
        this.need('end', 'for', line);
        return ['forin', line, names, v, body];
      }
      case 'function': {
        this.i++;
        const first = this.need('i');
        let target = ['name', line, first], self = false, name = first;
        while (this.kind === '.' || this.kind === ':') { self = this.kind === ':'; this.i++; const f = this.need('i'); if (target[0] === 'name') this.touched.add(target[2]); target = ['index', line, target, ['str', line, f]]; name += (self ? ':' : '.') + f; if (self) break; }
        return ['set', line, [target], [this.func(line, self, name)]];
      }
      case 'local': {
        this.i++;
        if (this.take('function')) { const n = this.need('i'); return ['localfunc', line, n, this.func(line, false, n)]; }
        const names = [this.need('i')];
        while (this.take(',')) names.push(this.need('i'));
        return ['local', line, names, this.take('=') ? this.list() : []];
      }
    }
    const e = this.suffixed();
    if (this.kind === '=' || this.kind === ',') {
      const targets = [e];
      while (this.take(',')) targets.push(this.suffixed());
      this.need('=');
      for (const x of targets) { if (x[0] !== 'name' && x[0] !== 'index') this.fail('syntax error'); if (x[0] === 'index' && x[2][0] === 'name') this.touched.add(x[2][2]); if (x[0] === 'name') this.touched.add(x[2]); }
      return ['set', line, targets, this.list()];
    }
    if (e[0] !== 'call' && e[0] !== 'method') this.fail('syntax error');
    return ['do call', line, e];
  }
  list() { const out = [this.expr()]; while (this.take(',')) out.push(this.expr()); return out; }
  func(line, self, name) {
    const names = self ? ['self'] : [];
    let more = false;
    this.need('(');
    if (this.kind !== ')') do { if (this.take('...')) { more = true; break; } names.push(this.need('i')); } while (this.take(','));
    this.need(')');
    const body = this.block('end');
    this.need('end', 'function', line);
    return ['function', line, names, more, body, name];
  }
  primary() {
    const line = this.line;
    if (this.kind === 'i') return ['name', line, this.t[this.i++][1]];
    if (this.take('(')) { const e = this.expr(); this.need(')', '(', line); return ['paren', line, e]; }
    return this.fail('unexpected symbol');
  }
  suffixed() {
    let e = this.primary();
    for (;;) {
      const line = this.line;
      switch (this.kind) {
        case '.': this.i++; e = ['index', line, e, ['str', line, this.need('i')]]; break;
        case '[': { this.i++; const k = this.expr(); this.need(']'); e = ['index', line, e, k]; break; }
        case ':': { this.i++; const n = this.need('i'); e = ['method', line, e, n, this.args()]; break; }
        case '(': case 's': case '{': e = ['call', line, e, this.args()]; break;
        default: return e;
      }
    }
  }
  args() {
    if (this.kind === 's') return [['str', this.line, this.t[this.i++][1]]];
    if (this.kind === '{') return [this.table()];
    const line = this.line;
    this.need('(');
    const a = this.kind === ')' ? [] : this.list();
    this.need(')', '(', line);
    return a;
  }
  table() {
    const line = this.line, items = [];
    this.need('{');
    while (this.kind !== '}') {
      if (this.kind === '[') { this.i++; const k = this.expr(); this.need(']'); this.need('='); items.push([k, this.expr()]); } else if (this.kind === 'i' && this.t[this.i + 1][0] === '=') { const k = ['str', this.line, this.need('i')]; this.i++; items.push([k, this.expr()]); } else items.push([null, this.expr()]);
      if (!this.take(',') && !this.take(';')) break;
    }
    this.need('}', '{', line);
    return ['table', line, items];
  }
  simple() {
    const line = this.line;
    switch (this.kind) {
      case 'n': return ['num', line, this.t[this.i++][1]];
      case 's': return ['str', line, this.t[this.i++][1]];
      case 'nil': case 'true': case 'false': return [this.t[this.i++][0], line];
      case '...': this.i++; return ['...', line];
      case '{': return this.table();
      case 'function': this.i++; return this.func(line, false, '');
      default: return this.suffixed();
    }
  }
  expr(limit = 0) {
    const line = this.line;
    let a;
    if (this.kind === 'not' || this.kind === '-' || this.kind === '#') { const k = this.kind; this.i++; a = ['un', line, k, this.expr(8)]; } else a = this.simple();
    for (;;) {
      const p = PRIORITY[this.kind];
      if (p === undefined || p[0] <= limit) return a;
      const k = this.kind, at = this.line;
      this.i++;
      a = ['bin', at, k, a, this.expr(p[1])];
    }
  }
}

const MARK = '\u0001';
class Writer {
  constructor(tree, touched) {
    this.scope = null;
    this.n = 0;
    this.globals = new Map();
    this.fixed = new Map();      // functions of the libraries the file never changes, fetched once
    this.touched = touched;
    this.fun = null;
    this.body = this.func([], true, tree, null);
  }
  open() { this.scope = { names: new Map(), up: this.scope }; }
  close() { this.scope = this.scope.up; }
  local(name) { const js = `${name.replace(/[^\w]/g, c => '_' + c.charCodeAt(0))}$${++this.n}`; this.scope.names.set(name, js); return js; }
  find(name) { for (let s = this.scope; s; s = s.up) if (s.names.has(name)) return s.names.get(name); return null; }
  global(name) { if (!this.globals.has(name)) this.globals.set(name, '$' + name.replace(/[^\w]/g, c => '_' + c.charCodeAt(0))); return this.globals.get(name); }
  temp() { const t = `t$${++this.n}`; this.fun.temps.push(t); return t; }
  func(names, more, body, name) {
    const outer = this.fun;
    this.fun = { temps: [], more, usesArg: false };
    this.open();
    const p = names.map(x => this.local(x)), b = this.block(body, false);
    this.close();
    const f = this.fun;
    this.fun = outer;
    const js = `(${[...p, ...(f.more ? ['...more$'] : [])].join(', ')}) => {${f.temps.length ? `let ${f.temps.join(', ')};` : ''}${b}}`;
    return name === null ? js : `(${js})`;
  }
  block(list, scope = true) {
    if (scope) this.open();
    let out = '';
    const label = list.findIndex(x => x[0] === 'label');
    if (label >= 0) {
      if (list.slice(label + 1).some(x => x[0] !== 'label')) throw new LuaError(`${list[label][1]}: a label is followed by statements, which this translator does not know`);
      out += `goto_${list[label][2]}: {${list.slice(0, label).map(x => this.statement(x)).join('')}}`;
    } else out = list.map(x => this.statement(x)).join('');
    if (scope) this.close();
    return out;
  }
  statement(s) {
    const at = `${MARK}${s[1]}${MARK}`;
    switch (s[0]) {
      case 'local': {
        const v = this.values(s[3], s[2].length);
        const names = s[2].map(x => [x, `${x.replace(/[^\w]/g, c => '_' + c.charCodeAt(0))}$${++this.n}`]);
        for (const [x, js] of names) this.scope.names.set(x, js);
        return `${at}${v.before}let ${names.map(([, js], i) => v.list[i] === 'undefined' ? js : `${js} = ${v.list[i]}`).join(', ')};${v.after}`;
      }
      case 'localfunc': { const js = this.local(s[2]); return `${at}let ${js}; ${js} = ${this.expr(s[3])};`; }
      case 'set': {
        if (s[2].length === 1 && s[3].length === 1) return at + this.store(s[2][0], this.expr(s[3][0])) + ';';
        const v = this.values(s[3], s[2].length), t = v.list.map(() => this.temp());
        return `${at}${v.before}${v.list.map((x, i) => `${t[i]} = ${x}; `).join('')}${v.after}${s[2].map((x, i) => this.store(x, t[i]) + '; ').join('')}`;
      }
      case 'do call': return `${at}${this.multi(s[2])};`;
      case 'if': return at + s[2].map(([c, b], i) => `${i ? ' else ' : ''}if (${this.cond(c)}) {${this.block(b)}}`).join('') + (s[3] ? ` else {${this.block(s[3])}}` : '');
      case 'while': return `${at}while (${this.cond(s[2])}) {${this.block(s[3])}}`;
      case 'do': return `${at}{${this.block(s[2])}}`;
      case 'repeat': { this.open(); const b = this.block(s[2], false), c = this.cond(s[3]); this.close(); return `${at}for (;;) {${b} if (${c}) break;}`; }
      case 'break': return `${at}break;`;
      case 'goto': return `${at}break goto_${s[2]};`;
      case 'return': {
        const v = s[2];
        if (v.length === 0) return `${at}return;`;
        if (v.length === 1) return `${at}return ${this.multi(v[0])};`;
        const last = v[v.length - 1], head = v.slice(0, -1).map(x => this.expr(x)).join(', ');
        return this.isMulti(last) ? `${at}return R.join([${head}], ${this.multi(last)});` : `${at}return new R.Ret([${head}, ${this.expr(last)}]);`;
      }
      case 'fornum': {
        const from = this.number(s[3]), to = this.number(s[4]), step = s[5] === null ? '1' : this.number(s[5]), k = `k$${++this.n}`, e = `e$${this.n}`, d = `d$${this.n}`;
        const known = /^\(?-?[\d.]+\)?$/.test(step), down = step.replace('(', '')[0] === '-';
        this.open();
        const i = this.local(s[2]), b = this.block(s[6]);
        this.close();
        const test = known ? `${k} ${down ? '>=' : '<='} ${e}` : `${d} > 0 ? ${k} <= ${e} : ${k} >= ${e}`;
        return `${at}for (let ${k} = ${from}, ${e} = ${to}${known ? '' : `, ${d} = ${step}`}; ${test}; ${k} += ${known ? step : d}) {let ${i} = ${k};${b}}`;
      }
      case 'forin': {
        const v = s[3], n = ++this.n, call = v.length === 1 && v[0][0] === 'call' && v[0][2][0] === 'name' && v[0][3].length === 1 ? v[0][2][2] : '';
        const plain = (call === 'pairs' || call === 'ipairs') && this.find(call) === null && !this.touched.has(call);
        const src = plain ? this.expr(v[0][3][0]) : null, list = plain ? null : this.values(v, 3);
        this.open();
        const names = s[2].map(x => this.local(x));
        while (names.length < 2) names.push(`_$${++this.n}`);
        const b = this.block(s[4]);
        this.close();
        if (call === 'ipairs' && plain) return `${at}for (let o$${n} = R.table(${src}, 'ipairs'), i$${n} = 1; ; i$${n}++) {let ${names[0]} = i$${n}, ${names[1]} = R.idx(o$${n}, i$${n}); if (${names[1]} === undefined) break;${b}}`;
        if (plain) return `${at}for (let w$${n} = R.walk(${src}), i$${n} = 0; i$${n} < w$${n}.length; i$${n} += 1) {let ${names[0]} = w$${n}[i$${n}], ${names[1]} = w$${n}.of(${names[0]}); if (${names[1]} === undefined) continue;${b}}`;
        return `${at}{${list.before}let f$${n} = ${list.list[0]}, s$${n} = ${list.list[1]}, c$${n} = ${list.list[2]};${list.after} for (;;) {const r$${n} = R.fn(f$${n})(s$${n}, c$${n}); let ${names.map((x, i) => `${x} = R.nth(r$${n}, ${i})`).join(', ')}; if (${names[0]} === undefined) break; c$${n} = ${names[0]};${b}}}`;
      }
    }
    throw new LuaError(`${s[1]}: ${s[0]}`);
  }
  values(list, n) {      // n values out of a list whose last entry may give several
    const out = [];
    let before = '';
    for (let i = 0; i < list.length; i++) {
      if (i === list.length - 1 && n > list.length && this.isMulti(list[i])) {
        const t = this.temp(), pre = [...out];
        if (pre.length) { const p = pre.map(() => this.temp()); before += pre.map((x, j) => `${p[j]} = ${x}; `).join(''); pre.forEach((x, j) => { out[j] = p[j]; }); }
        before += `${t} = ${this.multi(list[i])}; `;
        for (let j = 0; out.length < n; j++) out.push(`R.nth(${t}, ${j})`);
      } else if (i < n) out.push(this.expr(list[i]));
      else before += `${this.expr(list[i])}; `;
    }
    while (out.length < n) out.push('undefined');
    return { list: out, before, after: '' };
  }
  store(t, v) {
    if (t[0] === 'name') return `${this.find(t[2]) || this.global(t[2])} = ${v}`;
    return `R.put(${this.expr(t[2])}, ${this.expr(t[3])}, ${v})`;
  }
  isMulti(e) { return e[0] === 'call' || e[0] === 'method' || e[0] === '...'; }
  number(e) { return e[0] === 'num' ? String(e[2]) : e[0] === 'un' && e[2] === '-' && e[3][0] === 'num' ? `(-${e[3][2]})` : `R.loop(${this.expr(e)}, 'value')`; }
  isNumber(e) { return e[0] === 'num' || e[0] === 'bin' && '+-*/%^'.includes(e[2]) || e[0] === 'un' && e[2] !== 'not' || e[0] === 'paren' && this.isNumber(e[2]); }
  sure(e) { return e[0] === 'num' || e[0] === 'bin' && '+-*/%^'.includes(e[2]) && this.sure(e[3]) && this.sure(e[4]) || e[0] === 'un' && e[2] === '-' && this.sure(e[3]) || e[0] === 'paren' && this.sure(e[2]); }
  isBool(e) { return e[0] === 'true' || e[0] === 'false' || e[0] === 'bin' && PRIORITY[e[2]][0] === 3 || e[0] === 'un' && e[2] === 'not' || e[0] === 'paren' && this.isBool(e[2]) || e[0] === 'bin' && (e[2] === 'and' || e[2] === 'or') && this.isBool(e[3]) && this.isBool(e[4]); }
  cond(e) {      // as true or false of JavaScript
    if (e[0] === 'paren') return `(${this.cond(e[2])})`;
    if (e[0] === 'bin' && (e[2] === 'and' || e[2] === 'or')) return `(${this.cond(e[3])} ${e[2] === 'and' ? '&&' : '||'} ${this.cond(e[4])})`;
    if (e[0] === 'un' && e[2] === 'not') return `!${this.cond(e[3])}`;
    if (this.isBool(e)) return `(${this.expr(e)})`;
    return `R.truth(${this.expr(e)})`;
  }
  expr(e) {      // as one value
    switch (e[0]) {
      case 'num': return Number.isFinite(e[2]) ? String(e[2]) : 'Infinity';
      case 'str': return JSON.stringify(e[2]).replace(/\u2028|\u2029|\u0001/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
      case 'nil': return 'undefined';
      case 'true': case 'false': return e[0];
      case 'paren': return `(${this.expr(e[2])})`;
      case '...': return 'more$[0]';
      case 'name': { const x = this.find(e[2]); if (x) return x; if (e[2] === 'arg' && this.fun.more) return 'R.arg(more$)'; return this.global(e[2]); }
      case 'index': return this.member(e);
      case 'call': case 'method': return `R.one(${this.multi(e)})`;
      case 'function': return this.func(e[2], e[3], e[4], e[5]);
      case 'table': return this.table(e[2]);
      case 'un': return e[2] === 'not' ? `!${this.cond(e[3])}` : e[2] === '#' ? `R.len(${this.expr(e[3])})` : this.sure(e[3]) ? `(-${this.expr(e[3])})` : `R.unm(${this.expr(e[3])})`;
      case 'bin': return this.binary(e);
    }
    throw new LuaError(`${e[1]}: ${e[0]}`);
  }
  binary(e) {
    const [, , k, a, b] = e;
    if (k === 'and' || k === 'or') {
      if (this.isBool(e)) return this.cond(e);
      if (this.isBool(a)) return k === 'and' ? `(${this.cond(a)} ? ${this.expr(b)} : false)` : `(${this.cond(a)} || ${this.expr(b)})`;
      const t = this.temp();
      return k === 'and' ? `(R.truth(${t} = ${this.expr(a)}) ? ${this.expr(b)} : ${t})` : `(R.truth(${t} = ${this.expr(a)}) ? ${t} : ${this.expr(b)})`;
    }
    const x = this.expr(a), y = this.expr(b);
    if (k === '==' || k === '~=') {
      const plain = [a, b].some(q => ['num', 'str', 'nil', 'true', 'false'].includes(q[0]) || this.isNumber(q) || this.isBool(q));
      return plain ? `(${x} ${k === '==' ? '===' : '!=='} ${y})` : `${k === '==' ? '' : '!'}R.eq(${x}, ${y})`;
    }
    const both = this.sure(a) && this.sure(b);
    switch (k) {
      case '<': return `R.lt(${x}, ${y})`; case '>': return `R.gt(${x}, ${y})`; case '<=': return `R.le(${x}, ${y})`; case '>=': return `R.ge(${x}, ${y})`; case '..': return `R.cat(${x}, ${y})`;
      case '+': case '-': case '*': case '/': if (both) return `(${x} ${k} ${y})`;
    }
    return `R.${{ '+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '%': 'mod', '^': 'pow' }[k]}(${x}, ${y})`;
  }
  library(e) {      // math.floor and the like, unless the file writes to that library
    if (e[2][0] !== 'name' || e[3][0] !== 'str' || !LIBS.has(e[2][2]) || this.touched.has(e[2][2]) || this.find(e[2][2]) !== null) return null;
    const key = `${e[2][2]}.${e[3][2]}`;
    if (!this.fixed.has(key)) this.fixed.set(key, `L$${this.fixed.size}`);
    return this.fixed.get(key);
  }
  member(e) { return this.library(e) || `R.idx(${this.expr(e[2])}, ${this.expr(e[3])})`; }
  args(list) { return list.map((x, i) => i === list.length - 1 && this.isMulti(x) ? x[0] === '...' ? '...more$' : `...R.all(${this.multi(x)})` : this.expr(x)).join(', '); }
  spell(e) { return e[0] === 'name' ? e[2] : e[0] === 'index' && e[3][0] === 'str' ? (e[2][0] === 'name' ? e[2][2] + '.' : '?.') + e[3][2] : ''; }
  multi(e) {      // as whatever a call gives
    if (e[0] === '...') return 'R.ret(more$)';
    if (e[0] === 'call') return `R.fn(${this.expr(e[2])}, ${JSON.stringify(this.spell(e[2]))})(${this.args(e[3])})`;
    if (e[0] !== 'method') return this.expr(e);
    const simple = e[2][0] === 'name' && this.find(e[2][2]) !== null ? this.find(e[2][2]) : null, o = simple || this.temp(), args = this.args(e[4]);
    return `R.fn(R.idx(${simple ? o : `${o} = ${this.expr(e[2])}`}, ${JSON.stringify(e[3])}), ${JSON.stringify(this.spell(e[2]) + ':' + e[3])})(${o}${args ? ', ' + args : ''})`;
  }
  table(items) {
    if (!items.length) return 'new R.Table()';
    const a = [], p = [];
    items.forEach(([k, v], i) => { if (k === null) a.push(i === items.length - 1 && this.isMulti(v) ? v[0] === '...' ? '...more$' : `...R.all(${this.multi(v)})` : this.expr(v)); else p.push(this.expr(k), this.expr(v)); });
    return `R.make([undefined${a.map(x => ', ' + x).join('')}], [${p.join(', ')}])`;
  }
}

const RUNTIME = {
  Table, Ret, one, nth, all, ret, truth, add, sub, mul, div, mod, pow, unm, lt, le, gt: (a, b) => typeof a === 'number' && typeof b === 'number' ? a > b : order('__lt', b, a), ge: (a, b) => typeof a === 'number' && typeof b === 'number' ? a >= b : order('__le', b, a),
  eq, cat, len, idx, put, fn, join, loop: loopNumber, table: isTable,
  arg(more) { const t = new Table([undefined, ...more]); t.set('n', more.length); return t; },
  make(a, p) { let n = a.length; while (n > 1 && a[n - 1] === undefined) n--; if (a.includes(undefined, 1) && a.indexOf(undefined, 1) < n) { const t = new Table(null, p); a.forEach((x, i) => { if (i && x !== undefined) t.set(i, x); }); return t; } a.length = n; return new Table(a, p.length ? p : null); },
  walk(t) { const m = meta(t, '__pairs'), k = isTable(t, 'pairs').keys(); if (m !== undefined) throw new LuaError('__pairs in a for loop'); k.of = x => t.get(x); return k; },
};

function translate(src) {
  const p = new Parser(src), tree = p.block('eof'), w = new Writer(tree, p.touched);
  const g = [...w.globals], libs = [...new Set([...w.fixed.keys()].map(k => k.split('.')[0]))];
  let js = `((R, E) => { let ${['_unused$', ...g.map(([k, v]) => `${v} = E.get(${JSON.stringify(k)})`)].join(', ')}; E.share({__proto__: null, ${g.map(([k, v]) => `${JSON.stringify(k)}: [() => ${v}, x => { ${v} = x; }]`).join(', ')}});`
    + ` const ${['_none$ = 0', ...libs.map(k => `LIB$${k} = E.get('${k}')`), ...[...w.fixed].map(([k, v]) => `${v} = LIB$${k.split('.')[0]} === undefined ? undefined : R.idx(LIB$${k.split('.')[0]}, ${JSON.stringify(k.split('.')[1])})`)].join(', ')}; return (${w.body})(); })`;
  let line = 1;
  js = js.replace(/\u0001(\d+)\u0001|\n/g, (q, n) => { if (n === undefined) { line++; return q; } const k = Math.max(0, +n - line); line += k; return '\n'.repeat(k); });
  return js;
}

function compile(src, name) {
  let js;
  try { js = translate(src); } catch (e) { if (e instanceof LuaError) { e.syntax = true; e.message = `${name}:${e.message}`; } throw e; }
  const f = vm.runInThisContext(js, { filename: `lua:${name}` });
  return env => f(RUNTIME, env);
}

module.exports = { LuaError, Ret, Host, Table, Env, compile, translate, type, tostr, tonum, one, nth, all, ret, truth, idx, put, fn, library, where, caught, unpack, format, random };
