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
// The part of three common JavaScript packages that trading strategies use - lodash (underscore), moment and Node's util -
// written from their public documentation, so that a strategy file runs without a package installed.

const isObject = x => x !== null && (typeof x === 'object' || typeof x === 'function');
const isPlain = x => isObject(x) && Object.prototype.toString.call(x) === '[object Object]';
const list = x => x === null || x === undefined ? [] : Array.isArray(x) || ArrayBuffer.isView(x) || typeof x === 'string' ? Array.from(x) : isObject(x) ? Object.values(x) : [];
const at = (x, path) => String(path).replace(/\[(\w+)\]/g, '.$1').split('.').filter(k => k !== '').reduce((o, k) => o === null || o === undefined ? undefined : o[k], x);
const fn = f => typeof f === 'function' ? f : f === undefined || f === null ? x => x : Array.isArray(f) ? x => at(x, f[0]) === f[1]
  : isObject(f) ? x => Object.keys(f).every(k => _.isEqual(x === null || x === undefined ? undefined : x[k], f[k])) : x => at(x, f);
const pick = better => (x, f) => { let best, value; for (const y of list(x)) { const v = fn(f)(y); if (v === undefined || v === null || Number.isNaN(v)) continue; if (value === undefined || better(v, value)) { best = y; value = v; } } return best; };
const each = (x, f) => {
  if (Array.isArray(x) || ArrayBuffer.isView(x)) { for (let i = 0; i < x.length; i++) if (f(x[i], i, x) === false) break; } else if (isObject(x)) for (const k of Object.keys(x)) if (f(x[k], k, x) === false) break;
  return x;
};
const pairs = x => Array.isArray(x) ? x.map((y, i) => [i, y]) : isObject(x) ? Object.entries(x) : [];

function merge(to, ...from) {
  for (const x of from) if (isObject(x)) for (const k of Object.keys(x)) {
    if (isPlain(x[k]) || Array.isArray(x[k])) to[k] = merge(isObject(to[k]) ? to[k] : Array.isArray(x[k]) ? [] : {}, x[k]);
    else if (x[k] !== undefined) to[k] = x[k];
  }
  return to;
}

function copy(x) {
  if (Array.isArray(x)) return x.map(copy);
  if (x instanceof Date) return new Date(+x);
  if (x instanceof Moment) return x.clone();
  if (isPlain(x)) { const o = Object.create(Object.getPrototypeOf(x)); for (const k of Object.keys(x)) o[k] = copy(x[k]); return o; }
  return x;
}

function equal(a, b) {
  if (Object.is(a, b)) return true;
  if (!isObject(a) || !isObject(b)) return false;
  const p = Object.keys(a), q = Object.keys(b);
  return p.length === q.length && p.every(k => equal(a[k], b[k]));
}

function _(x) { return _.chain(x); }
Object.assign(_, {
  noop() {}, identity: x => x, constant: x => () => x,
  each, forEach: each, forOwn: each, forIn: each, eachRight: (x, f) => { const y = list(x); for (let i = y.length - 1; i >= 0; i--) f(y[i], i, x); return x; },
  map: (x, f) => pairs(x).map(([k, y]) => fn(f)(y, k, x)), pluck: (x, k) => list(x).map(y => at(y, k)), flatMap: (x, f) => list(x).flatMap((y, i) => fn(f)(y, i, x)),
  filter: (x, f) => pairs(x).filter(([k, y]) => fn(f)(y, k, x)).map(p => p[1]), reject: (x, f) => pairs(x).filter(([k, y]) => !fn(f)(y, k, x)).map(p => p[1]),
  find: (x, f, from) => { const y = list(x).slice(from || 0); return y.find((z, i) => fn(f)(z, i, x)); }, findLast: (x, f) => list(x).reverse().find(fn(f)),
  findIndex: (x, f) => list(x).findIndex(fn(f)), findLastIndex: (x, f) => list(x).findLastIndex(fn(f)), findKey: (x, f) => (pairs(x).find(([k, y]) => fn(f)(y, k, x)) || [])[0],
  some: (x, f) => list(x).some(fn(f)), every: (x, f) => list(x).every(fn(f)),
  reduce: (x, f, a) => { const y = pairs(x); let i = 0; if (a === undefined && y.length) { a = y[0][1]; i = 1; } for (; i < y.length; i++) a = f(a, y[i][1], y[i][0], x); return a; },
  reduceRight: (x, f, a) => list(x).reduceRight(f, a),
  size: x => x === null || x === undefined ? 0 : typeof x === 'string' || Array.isArray(x) ? x.length : isObject(x) ? Object.keys(x).length : 0,
  first: x => list(x)[0], head: x => list(x)[0], last: x => x === null || x === undefined ? undefined : x[x.length - 1], nth: (x, n) => list(x).at(n || 0),
  initial: (x, n) => list(x).slice(0, -(n || 1)), tail: x => list(x).slice(1), rest: (x, n) => list(x).slice(n || 1),
  take: (x, n) => list(x).slice(0, n === undefined ? 1 : n), takeRight: (x, n) => { const y = list(x); return n === 0 ? [] : y.slice(-(n || 1)); },
  drop: (x, n) => list(x).slice(n === undefined ? 1 : n), dropRight: (x, n) => { const y = list(x); return y.slice(0, Math.max(y.length - (n === undefined ? 1 : n), 0)); }, slice: (x, a, b) => list(x).slice(a, b),
  max: (x, f) => pick((a, b) => a > b)(x, f), min: (x, f) => pick((a, b) => a < b)(x, f), maxBy: pick((a, b) => a > b), minBy: pick((a, b) => a < b),
  sum: x => list(x).reduce((a, b) => a + b, 0), sumBy: (x, f) => list(x).reduce((a, b) => a + fn(f)(b), 0), mean: x => _.sum(x) / _.size(x), meanBy: (x, f) => _.sumBy(x, f) / _.size(x),
  sortBy: (x, ...f) => { const g = f.flat().map(fn); return list(x).map((y, i) => [y, i]).sort((a, b) => { for (const h of g.length ? g : [y => y]) { const p = h(a[0]), q = h(b[0]); if (p < q) return -1; if (p > q) return 1; } return a[1] - b[1]; }).map(p => p[0]); },
  orderBy: (x, keys, ways) => { const g = [].concat(keys).map(fn), w = [].concat(ways || []); return list(x).sort((a, b) => { for (let i = 0; i < g.length; i++) { const p = g[i](a), q = g[i](b), s = w[i] === 'desc' ? -1 : 1; if (p < q) return -s; if (p > q) return s; } return 0; }); },
  groupBy: (x, f) => { const o = {}; for (const y of list(x)) (o[fn(f)(y)] ||= []).push(y); return o; }, keyBy: (x, f) => Object.fromEntries(list(x).map(y => [fn(f)(y), y])), countBy: (x, f) => { const o = {}; for (const y of list(x)) { const k = fn(f)(y); o[k] = (o[k] || 0) + 1; } return o; },
  uniq: x => [...new Set(list(x))], uniqBy: (x, f) => { const s = new Set(); return list(x).filter(y => { const k = fn(f)(y); return s.has(k) ? false : s.add(k); }); },
  compact: x => list(x).filter(Boolean), flatten: x => list(x).flat(), flattenDeep: x => list(x).flat(Infinity), chunk: (x, n) => { const y = list(x), o = []; for (let i = 0; i < y.length; i += n || 1) o.push(y.slice(i, i + (n || 1))); return o; },
  concat: (...x) => [].concat(...x), without: (x, ...y) => list(x).filter(z => !y.includes(z)), difference: (x, ...y) => list(x).filter(z => !y.flat().includes(z)), intersection: (x, ...y) => _.uniq(x).filter(z => y.every(q => q.includes(z))), union: (...x) => _.uniq(x.flat()),
  includes: (x, y) => typeof x === 'string' ? x.includes(y) : list(x).includes(y), indexOf: (x, y) => list(x).indexOf(y), lastIndexOf: (x, y) => list(x).lastIndexOf(y), reverse: x => x.reverse(), fill: (x, v, a, b) => x.fill(v, a, b),
  zip: (...x) => Array.from({ length: Math.max(0, ...x.map(y => y.length)) }, (q, i) => x.map(y => y[i])), zipObject: (k, v) => Object.fromEntries(k.map((x, i) => [x, v && v[i]])), object: (k, v) => v ? Object.fromEntries(k.map((x, i) => [x, v[i]])) : Object.fromEntries(k),
  remove: (x, f) => { const out = []; for (let i = 0; i < x.length;) if (fn(f)(x[i], i, x)) out.push(x.splice(i, 1)[0]); else i++; return out; }, pull: (x, ...y) => { for (let i = x.length - 1; i >= 0; i--) if (y.includes(x[i])) x.splice(i, 1); return x; },
  range: (a, b, s) => { if (b === undefined) { b = a; a = 0; } s = s || (a <= b ? 1 : -1); const o = []; for (let v = a; s > 0 ? v < b : v > b; v += s) o.push(v); return o; }, times: (n, f) => Array.from({ length: n }, (q, i) => (f || (x => x))(i)),
  keys: x => isObject(x) ? Object.keys(x) : [], values: x => list(x), toPairs: x => Object.entries(x || {}), pairs: x => Object.entries(x || {}), fromPairs: x => Object.fromEntries(x), invert: x => Object.fromEntries(Object.entries(x).map(([k, v]) => [v, k])),
  mapValues: (x, f) => Object.fromEntries(Object.entries(x || {}).map(([k, v]) => [k, fn(f)(v, k, x)])), mapKeys: (x, f) => Object.fromEntries(Object.entries(x || {}).map(([k, v]) => [fn(f)(v, k, x), v])),
  pick: (x, ...k) => typeof k[0] === 'function' ? Object.fromEntries(Object.entries(x).filter(([p, v]) => k[0](v, p))) : Object.fromEntries(k.flat().filter(p => x && p in x).map(p => [p, x[p]])), omit: (x, ...k) => Object.fromEntries(Object.entries(x || {}).filter(([p]) => !k.flat().includes(p))),
  has: (x, k) => { const p = String(k).split('.'), l = p.pop(), o = p.length ? at(x, p.join('.')) : x; return isObject(o) && Object.prototype.hasOwnProperty.call(o, l); }, get: (x, k, d) => { const v = at(x, Array.isArray(k) ? k.join('.') : k); return v === undefined ? d : v; },
  set: (x, k, v) => { const p = (Array.isArray(k) ? k.join('.') : String(k).replace(/\[(\w+)\]/g, '.$1')).split('.'); let o = x; p.slice(0, -1).forEach(q => { if (!isObject(o[q])) o[q] = {}; o = o[q]; }); o[p.at(-1)] = v; return x; },
  extend: Object.assign, assign: Object.assign, assignIn: Object.assign, merge, defaults: (x, ...d) => { for (const y of d) for (const k in y) if (x[k] === undefined) x[k] = y[k]; return x; },
  clone: x => Array.isArray(x) ? x.slice() : x instanceof Moment ? x.clone() : isPlain(x) ? Object.assign(Object.create(Object.getPrototypeOf(x)), x) : x, cloneDeep: copy, isEqual: equal, isMatch: (x, y) => fn(y)(x),
  isNumber: x => typeof x === 'number', isFinite: x => Number.isFinite(x), isInteger: x => Number.isInteger(x), isString: x => typeof x === 'string', isArray: x => Array.isArray(x), isObject, isPlainObject: isPlain, isFunction: x => typeof x === 'function', isBoolean: x => typeof x === 'boolean', isDate: x => Object.prototype.toString.call(x) === '[object Date]',
  isNaN: x => typeof x === 'number' && Number.isNaN(x), isNull: x => x === null, isNil: x => x === null || x === undefined, isUndefined: x => x === undefined, isEmpty: x => _.size(x) === 0, isRegExp: x => x instanceof RegExp, isError: x => x instanceof Error,
  round: (x, n) => { const p = 10 ** (n || 0); return Math.round(x * p) / p; }, floor: (x, n) => { const p = 10 ** (n || 0); return Math.floor(x * p) / p; }, ceil: (x, n) => { const p = 10 ** (n || 0); return Math.ceil(x * p) / p; }, clamp: (x, a, b) => b === undefined ? Math.min(x, a) : Math.min(Math.max(x, a), b), inRange: (x, a, b) => b === undefined ? x >= 0 && x < a : x >= a && x < b,
  toNumber: Number, toString: String, toArray: list, toInteger: x => Math.trunc(Number(x)) || 0, parseInt: (x, n) => parseInt(x, n), capitalize: x => x.charAt(0).toUpperCase() + x.slice(1).toLowerCase(), upperFirst: x => x.charAt(0).toUpperCase() + x.slice(1), lowerCase: x => String(x).toLowerCase(), toLower: x => String(x).toLowerCase(), toUpper: x => String(x).toUpperCase(), startsWith: (x, y) => x.startsWith(y), endsWith: (x, y) => x.endsWith(y), trim: x => x.trim(), padStart: (x, n, c) => String(x).padStart(n, c), padEnd: (x, n, c) => String(x).padEnd(n, c), padLeft: (x, n, c) => String(x).padStart(n, c), padRight: (x, n, c) => String(x).padEnd(n, c), repeat: (x, n) => x.repeat(n), split: (x, y) => x.split(y), join: (x, y) => list(x).join(y),
  bind: (f, self, ...a) => f.bind(self, ...a), bindAll: (x, ...names) => { for (const k of names.flat()) x[k] = x[k].bind(x); return x; }, partial: (f, ...a) => (...b) => f(...a, ...b), once: f => { let done = false, v; return function (...a) { if (!done) { done = true; v = f.apply(this, a); } return v; }; }, memoize: f => { const m = new Map(); return x => { if (!m.has(x)) m.set(x, f(x)); return m.get(x); }; },
  defer: (f, ...a) => f(...a), delay: (f, ms, ...a) => f(...a), debounce: f => f, throttle: f => f, after: (n, f) => { let k = 0; return (...a) => ++k >= n ? f(...a) : undefined; }, result: (x, k) => typeof x[k] === 'function' ? x[k]() : x[k], uniqueId: (() => { let n = 0; return p => (p || '') + ++n; })(), random: (a, b) => b === undefined ? Math.floor(Math.random() * (a + 1)) : a + Math.floor(Math.random() * (b - a + 1)), sample: x => list(x)[0],
  now: () => Date.now(), tap: (x, f) => { f(x); return x; }, thru: (x, f) => f(x),
  chain: x => new Proxy({}, { get: (o, k) => k === 'value' || k === 'valueOf' ? () => x : typeof _[k] === 'function' ? (...a) => _.chain(_[k](x, ...a)) : undefined }),
});
Object.assign(_, { contains: _.includes, collect: _.map, select: _.filter, detect: _.find, any: _.some, all: _.every, foldl: _.reduce, inject: _.reduce, unique: _.uniq, sortedUniq: _.uniq, indexBy: _.keyBy, any_: undefined });
delete _.any_;

// -- moment: a moment in UTC unless local() was asked; `clock` gives the time of the simulation
const UNITS = { ms: 1, millisecond: 1, s: 1e3, second: 1e3, m: 6e4, minute: 6e4, h: 36e5, hour: 36e5, d: 864e5, day: 864e5, w: 6048e5, week: 6048e5 };
const unit = u => u === undefined ? 'ms' : u === 'M' ? 'month' : u === 'ms' ? 'ms' : u.length > 1 ? u.toLowerCase().replace(/s$/, '') : u === 'y' ? 'year' : u;
const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'], MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
let clock = () => 0;

class Moment {
  constructor(x) { this._t = x === undefined ? clock() : x instanceof Moment ? x._t : typeof x === 'number' ? x : isObject(x) && typeof x.getTime === 'function' ? x.getTime() : Date.parse(/^\d{4}-\d\d?-\d\d?( \d\d?:\d\d(:\d\d)?)?$/.test(x) ? String(x).replace(' ', 'T') + (String(x).length > 10 ? 'Z' : '') : x); }
  clone() { return new Moment(this); } utc() { return this; } local() { return this; } tz() { return this; } utcOffset() { return 0; } locale() { return this; }
  valueOf() { return this._t; } unix() { return Math.floor(this._t / 1000); } toDate() { return new Date(this._t); } toISOString() { return new Date(this._t).toISOString(); } toJSON() { return this.toISOString(); } toString() { return this.format('ddd MMM DD YYYY HH:mm:ss') + ' GMT+0000'; } isValid() { return !Number.isNaN(this._t); }
  add(n, u) { return this._move(n, u, 1); } subtract(n, u) { return this._move(n, u, -1); }
  _move(n, u, way) {
    if (n instanceof Duration) { this._t += way * n._ms; return this; }
    if (isObject(n)) { for (const k of Object.keys(n)) this._move(n[k], k, way); return this; }
    if (typeof n === 'string' && Number.isNaN(Number(n))) [n, u] = [u, n];
    u = unit(u); n = Number(n) * way;
    if (u === 'month' || u === 'year' || u === 'quarter') { const d = new Date(this._t), day = d.getUTCDate(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + n * (u === 'year' ? 12 : u === 'quarter' ? 3 : 1)); d.setUTCDate(Math.min(day, new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate())); this._t = +d; } else this._t += n * UNITS[u];
    return this;
  }
  diff(x, u, exact) { u = unit(u); const o = new Moment(x), ms = this._t - o._t, v = u === 'month' ? (this.year() - o.year()) * 12 + this.month() - o.month() + (this.date() - o.date()) / 31 : u === 'year' ? this.diff(o, 'month', true) / 12 : ms / UNITS[u]; return exact ? v : Math.trunc(v); }
  startOf(u) { const d = new Date(this._t); u = unit(u); if (u === 'year') this._t = Date.UTC(d.getUTCFullYear(), 0, 1); else if (u === 'month' || u === 'M') this._t = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1); else if (u === 'week' || u === 'isoweek' || u === 'w') { this.startOf('day'); this._t -= ((d.getUTCDay() + (u === 'isoweek' ? 6 : 0)) % 7) * 864e5; } else this._t -= this._t % UNITS[u]; return this; }
  endOf(u) { return this.startOf(u).add(1, unit(u) === 'isoweek' ? 'week' : u).subtract(1, 'ms'); }
  isBefore(x, u) { return u ? +this.clone().endOf(u) < +new Moment(x) : this._t < +new Moment(x); } isAfter(x, u) { return u ? +this.clone().startOf(u) > +new Moment(x) : this._t > +new Moment(x); } isSame(x, u) { return u ? +this.clone().startOf(u) === +new Moment(x).startOf(u) : this._t === +new Moment(x); }
  isSameOrBefore(x, u) { return this.isBefore(x, u) || this.isSame(x, u); } isSameOrAfter(x, u) { return this.isAfter(x, u) || this.isSame(x, u); } isBetween(a, b) { return this.isAfter(a) && this.isBefore(b); }
  _get(what, set, v) { const d = new Date(this._t); if (v === undefined) return d['getUTC' + what](); d['setUTC' + set](v); this._t = +d; return this; }
  year(v) { return this._get('FullYear', 'FullYear', v); } month(v) { return this._get('Month', 'Month', v); } date(v) { return this._get('Date', 'Date', v); } hour(v) { return this._get('Hours', 'Hours', v); } hours(v) { return this.hour(v); } minute(v) { return this._get('Minutes', 'Minutes', v); } minutes(v) { return this.minute(v); } second(v) { return this._get('Seconds', 'Seconds', v); } seconds(v) { return this.second(v); } millisecond(v) { return this._get('Milliseconds', 'Milliseconds', v); } milliseconds(v) { return this.millisecond(v); }
  day(v) { if (v === undefined) return new Date(this._t).getUTCDay(); this._t += (v - this.day()) * 864e5; return this; } days(v) { return this.day(v); } weekday(v) { return this.day(v); } isoWeekday() { return this.day() || 7; } dayOfYear() { return Math.floor((this._t - Date.UTC(this.year(), 0, 1)) / 864e5) + 1; } daysInMonth() { return new Date(Date.UTC(this.year(), this.month() + 1, 0)).getUTCDate(); }
  isoWeek() { const d = this.clone().startOf('day'); d._t += (4 - d.isoWeekday()) * 864e5; return Math.ceil(d.dayOfYear() / 7); } week() { return this.isoWeek(); }
  get(u) { return this[unit(u)](); } set(u, v) { return this[unit(u)](v); } fromNow() { return `${Math.round((clock() - this._t) / 6e4)} minutes ago`; } from(x) { return new Duration(this._t - +new Moment(x)).humanize(); }
  format(f) {
    const p = (v, n) => String(v).padStart(n, '0'), h = this.hour();
    const T = { YYYY: () => this.year(), YY: () => p(this.year() % 100, 2), MMMM: () => MONTHS[this.month()], MMM: () => MONTHS[this.month()].slice(0, 3), MM: () => p(this.month() + 1, 2), M: () => this.month() + 1, DDDD: () => p(this.dayOfYear(), 3), DD: () => p(this.date(), 2), Do: () => this.date() + 'th', D: () => this.date(), dddd: () => DAYS[this.day()], ddd: () => DAYS[this.day()].slice(0, 3), dd: () => DAYS[this.day()].slice(0, 2), d: () => this.day(), E: () => this.isoWeekday(), HH: () => p(h, 2), H: () => h, hh: () => p(h % 12 || 12, 2), h: () => h % 12 || 12, mm: () => p(this.minute(), 2), m: () => this.minute(), ss: () => p(this.second(), 2), s: () => this.second(), SSS: () => p(this.millisecond(), 3), A: () => h < 12 ? 'AM' : 'PM', a: () => h < 12 ? 'am' : 'pm', X: () => this.unix(), x: () => this._t, ZZ: () => '+0000', Z: () => '+00:00', WW: () => p(this.isoWeek(), 2), W: () => this.isoWeek() };
    return String(f || 'YYYY-MM-DDTHH:mm:ssZ').replace(/\[([^\]]*)\]|YYYY|YY|MMMM|MMM|MM|M|DDDD|DD|Do|D|dddd|ddd|dd|d|E|HH|H|hh|h|mm|m|ss|s|SSS|A|a|X|x|ZZ|Z|WW|W/g, (all, kept) => kept !== undefined ? kept : T[all]());
  }
}

class Duration {
  constructor(n, u) { this._ms = isObject(n) ? Object.keys(n).reduce((s, k) => s + n[k] * UNITS[unit(k)], 0) : Number(n) * UNITS[unit(u)]; }
  valueOf() { return this._ms; } as(u) { return this._ms / UNITS[unit(u)]; } asMilliseconds() { return this._ms; } asSeconds() { return this._ms / 1e3; } asMinutes() { return this._ms / 6e4; } asHours() { return this._ms / 36e5; } asDays() { return this._ms / 864e5; } asWeeks() { return this._ms / 6048e5; }
  days() { return Math.floor(this._ms / 864e5); } hours() { return Math.floor(this._ms / 36e5) % 24; } minutes() { return Math.floor(this._ms / 6e4) % 60; } seconds() { return Math.floor(this._ms / 1e3) % 60; } humanize() { return `${Math.round(this._ms / 6e4)} minutes`; }
}

const moment = Object.assign(x => new Moment(x), { utc: x => new Moment(x), unix: x => new Moment(x * 1000), duration: (n, u) => new Duration(n, u), isMoment: x => x instanceof Moment, isDuration: x => x instanceof Duration, now: () => clock(), max: (...x) => x.flat().reduce((a, b) => a > b ? a : b), min: (...x) => x.flat().reduce((a, b) => a < b ? a : b), locale() {}, months: () => MONTHS, weekdays: () => DAYS });
moment.tz = (x, zone) => zone === undefined ? new Moment() : new Moment(x);

const util = {
  format: (f, ...a) => typeof f === 'string' ? f.replace(/%[sdifjoO%]/g, m => m === '%%' ? '%' : a.length ? String(a.shift()) : m) + a.map(x => ' ' + x).join('') : [f, ...a].join(' '),
  inspect: x => { try { return JSON.stringify(x); } catch (e) { return String(x); } }, inherits(a, b) { Object.setPrototypeOf(a.prototype, b.prototype); Object.setPrototypeOf(a, b); a.super_ = b; }, isArray: Array.isArray, isDeepStrictEqual: equal, promisify: f => f, deprecate: f => f,
};

// -- mathjs: the statistics of a list, and Math
const numbers = x => x.flat(Infinity);
const mathjs = Object.assign(Object.create(null), Object.fromEntries(Object.getOwnPropertyNames(Math).map(k => [k, Math[k]])), {
  sum: (...x) => _.sum(numbers(x)), mean: (...x) => _.mean(numbers(x)), min: (...x) => Math.min(...numbers(x)), max: (...x) => Math.max(...numbers(x)), prod: (...x) => numbers(x).reduce((a, b) => a * b, 1),
  variance: x => { const y = numbers(x), m = _.mean(y); return _.sum(y.map(v => (v - m) ** 2)) / (y.length - 1); }, std: x => Math.sqrt(mathjs.variance(x)),
  median: x => { const y = numbers(x).sort((a, b) => a - b), k = y.length >> 1; return y.length % 2 ? y[k] : (y[k - 1] + y[k]) / 2; },
  add: (a, b) => a + b, subtract: (a, b) => a - b, multiply: (a, b) => a * b, divide: (a, b) => a / b, mod: (a, b) => a - b * Math.floor(a / b), square: x => x * x, round: (x, n) => _.round(x, n),
});
mathjs.var = mathjs.variance;

module.exports = { lodash: _, moment, util, mathjs, setClock: f => { clock = f; } };
