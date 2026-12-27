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
// node --experimental-permission --allow-fs-read=... --allow-fs-write=<run folder> indicore.js <job.json>
//
// Runs one Lua strategy of the Indicore platform (FXCM Trading Station / Marketscope) on the charts of the job and writes what it did
// to job.out. The platform is written from its public documentation. The program has no network and no disk: requests are never
// answered, mails and sounds go nowhere, alerts are counted.
//
// A minute is four prices, each with bid and ask: its open, the nearer extreme, the other one, its close. With each one the orders the
// market passes are filled, the bars grow, due timers call, Update() runs, and what it ordered is carried out. An error in a call of the
// program is counted and the run goes on ("errors"); the platform would have stopped the strategy.

const fs = require('fs');
const lua = require('./lua.js');
const used = require('./used.js');
const S = require('./indicore_streams.js');
const I = require('./indicore_indicators.js');
const { Account, open } = require('./indicore_account.js');

const { Host, LuaError, Ret, Table, tostr } = lua;
const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const none = () => {};
const est = t => S.ole(t + S.newYork(t));

class Quiet extends Host { constructor(name) { super(); this.kind = 'table'; this.name = name; } get(k) { return () => undefined; } set() {} }
class Request extends Host { constructor() { super(); this.kind = 'http_request'; } }
Request.prototype.L = { __proto__: null, setRequestHeader: none, setAgent: none, start: none, load: none, cancel: none, loading: () => false, success: () => false, successful: () => false, httpStatus: () => 0, response: () => '', responseHeader: () => undefined, responseHeaders: () => '' };
class ValueMap extends Host { constructor() { super(); this.kind = 'valuemap'; this.map = new Map(); this.children = []; } get(k) { return this.map.get(k); } set(k, v) { if (v === undefined) this.map.delete(k); else this.map.set(k, v); } }
ValueMap.prototype.L = { __proto__: null, append: (s, m) => { if (m instanceof ValueMap) s.children.push(m); } };
class Plain extends Host { constructor(kind, fields) { super(); this.kind = kind; this.fields = fields; } get(k) { return Object.hasOwn(this.fields, k) ? this.fields[k] : undefined; } }
class Colors extends Host { get(k) { return COLORS[k]; } }
// name:rrggbb, the names of the web
const COLORS = Object.assign(Object.create(null), Object.fromEntries(('AliceBlue:f0f8ff AntiqueWhite:faebd7 Aqua:00ffff Aquamarine:7fffd4 Azure:f0ffff Beige:f5f5dc Bisque:ffe4c4 Black:000000 BlanchedAlmond:ffebcd Blue:0000ff ' +
  'BlueViolet:8a2be2 Brown:a52a2a BurlyWood:deb887 CadetBlue:5f9ea0 Chartreuse:7fff00 Chocolate:d2691e Coral:ff7f50 CornflowerBlue:6495ed Cornsilk:fff8dc ' +
  'Crimson:dc143c Cyan:00ffff DarkBlue:00008b DarkCyan:008b8b DarkGoldenrod:b8860b DarkGray:a9a9a9 DarkGreen:006400 DarkKhaki:bdb76b DarkMagenta:8b008b ' +
  'DarkOliveGreen:556b2f DarkOrange:ff8c00 DarkOrchid:9932cc DarkRed:8b0000 DarkSalmon:e9967a DarkSeaGreen:8fbc8f DarkSlateBlue:483d8b DarkSlateGray:2f4f4f ' +
  'DarkTurquoise:00ced1 DarkViolet:9400d3 DeepPink:ff1493 DeepSkyBlue:00bfff DimGray:696969 DodgerBlue:1e90ff FireBrick:b22222 FloralWhite:fffaf0 ' +
  'ForestGreen:228b22 Fuchsia:ff00ff Gainsboro:dcdcdc GhostWhite:f8f8ff Gold:ffd700 Goldenrod:daa520 Gray:808080 Green:008000 GreenYellow:adff2f Honeydew:f0fff0 ' +
  'HotPink:ff69b4 IndianRed:cd5c5c Indigo:4b0082 Ivory:fffff0 Khaki:f0e68c Lavender:e6e6fa LavenderBlush:fff0f5 LawnGreen:7cfc00 LemonChiffon:fffacd ' +
  'LightBlue:add8e6 LightCoral:f08080 LightCyan:e0ffff LightGoldenrodYellow:fafad2 LightGreen:90ee90 LightGrey:d3d3d3 LightPink:ffb6c1 LightSalmon:ffa07a ' +
  'LightSeaGreen:20b2aa LightSkyBlue:87cefa LightSlateGray:778899 LightSteelBlue:b0c4de LightYellow:ffffe0 Lime:00ff00 LimeGreen:32cd32 Linen:faf0e6 ' +
  'Magenta:ff00ff Maroon:800000 MediumAquamarine:66cdaa MediumBlue:0000cd MediumOrchid:ba55d3 MediumPurple:9370db MediumSeaGreen:3cb371 MediumSlateBlue:7b68ee ' +
  'MediumSpringGreen:00fa9a MediumTurquoise:48d1cc MediumVioletRed:c71585 MidnightBlue:191970 MintCream:f5fffa MistyRose:ffe4e1 Moccasin:ffe4b5 NavajoWhite:ffdead ' +
  'Navy:000080 OldLace:fdf5e6 Olive:808000 OliveDrab:6b8e23 Orange:ffa500 OrangeRed:ff4500 Orchid:da70d6 PaleGoldenrod:eee8aa PaleGreen:98fb98 ' +
  'PaleTurquoise:afeeee PaleVioletRed:db7093 PapayaWhip:ffefd5 PeachPuff:ffdab9 Peru:cd853f Pink:ffc0cb Plum:dda0dd PowderBlue:b0e0e6 Purple:800080 Red:ff0000 ' +
  'RosyBrown:bc8f8f RoyalBlue:4169e1 SaddleBrown:8b4513 Salmon:fa8072 SandyBrown:f4a460 SeaGreen:2e8b57 Seashell:fff5ee Sienna:a0522d Silver:c0c0c0 SkyBlue:87ceeb ' +
  'SlateBlue:6a5acd SlateGray:708090 Snow:fffafa SpringGreen:00ff7f SteelBlue:4682b4 Tan:d2b48c Teal:008080 Thistle:d8bfd8 Tomato:ff6347 Turquoise:40e0d0 ' +
  'Violet:ee82ee Wheat:f5deb3 White:ffffff WhiteSmoke:f5f5f5 Yellow:ffff00 YellowGreen:9acd32').split(' ').map(x => { const [n, h] = x.split(':'), v = parseInt(h, 16); return [n, (v >> 16) + (v & 0xff00) + ((v & 0xff) << 16)]; })));

const text = b => { const s = b.toString('utf8'); return (s.includes('\ufffd') ? b.toString('latin1') : s).replace(/^\ufeff/, ''); };
const chunks = new Map();
function chunk(file, name) { let c = chunks.get(file); if (c === undefined) { const t = text(fs.readFileSync(file)); chunks.set(file, c = lua.compile(t, name)); c.text = t; } return c; }

// ------------------------------------------------------------------------------------------------ core
const FLAGS = ['PERIODS', 'ALLOW_TRADE', 'ACCOUNT', 'SOUND', 'EMAIL', 'INSTRUMENTS', 'INDICATOR', 'BIDASK', 'BARPERIODS', 'TRADE', 'ORDER', 'PRICE', 'DATE', 'DATETIME', 'DATE_OR_NULL', 'DATETIME_OR_NULL', 'LEVEL_STYLE', 'LINE_STYLE', 'ONLYINDICATORS', 'ONLYOSCILLATORS', 'STRATEGY', 'PERIODS_EDIT', 'BARPERIODS_EDIT'];
const FLAG = Object.fromEntries(FLAGS.map((k, i) => ['FLAG_' + k, 1 << i]));
const other = (s, i) => { if (typeof s === 'number') return s; if (!(s instanceof S.Stream)) throw new LuaError(`a stream is expected, not ${tostr(s)}`); return s.get(i); };
const crossing = f => (a, b, p, q) => { if (q === undefined) q = p; return f(other(a, p - 1), other(b, q - 1), other(a, p), other(b, q)); };
const over = (x, y, a, b) => x <= y && a > b, under = (x, y, a, b) => x >= y && a < b, overTouch = (x, y, a, b) => x < y && a >= b, underTouch = (x, y, a, b) => x > y && a <= b;
let known = NaN, calendar = null;
function dated(d) {
  const t = S.local(d), day = Math.floor(t / 86400), r = t - day * 86400;
  if (day !== known) { const w = new Date(t * 1000); known = day; calendar = [w.getUTCFullYear(), w.getUTCMonth() + 1, w.getUTCDate(), w.getUTCDay() + 1]; }
  return { __proto__: null, year: calendar[0], month: calendar[1], day: calendar[2], hour: Math.floor(r / 3600), min: Math.floor(r % 3600 / 60), sec: r % 60, wday: calendar[3] };
}
class Moment extends Table {      // a date as a table; programs make one for every bar they look back over
  constructor(f) { super(null); this.f = f; }
  whole() { if (this.f !== null) { const f = this.f; this.f = null; for (const k in f) super.set(k, f[k]); } return this; }
  get(k) { return this.f !== null ? this.f[k] : super.get(k); }
  set(k, v) { this.whole(); super.set(k, v); }
  keys() { this.whole(); return super.keys(); }
}
const two = x => String(x).padStart(2, '0');
function findDate(s, d, precise) {
  const from = s.from || 0;      // of the live prices only the last ones are held
  let a = from, b = s.n;
  while (a < b) { const m = (a + b) >> 1; if (s.date(m) <= d + 1e-9) a = m + 1; else b = m; }
  return a === from ? -1 : precise && Math.abs(s.date(a - 1) - d) > 1e-6 ? -1 : a - 1;
}
/** a line through two points, as values of the stream: what a zigzag is made of. The points themselves keep their price to the last digit */
function drawLine(s, r, a, i, b, k, color) {
  const at = q => q === k ? b : q === i ? a : a + (b - a) * (q - i) / (k - i);
  for (let q = Math.trunc(r.get('from')); q <= r.get('to'); q++) { s.put(q, at(q)); if (color !== undefined) (s.colors ||= [])[q] = color; }
}
function eraseStream(s, r) { for (let q = Math.trunc(r.get('from')); q <= r.get('to'); q++) s.put(q, undefined); }
const span = (a, b) => new Table(null, ['from', a, 'to', b]);
const CORE = {
  __proto__: null, ...FLAG, Indicator: 1, Oscillator: 2, View: 3, Tick: 1, Bar: 2, Line: 1, Dot: 3, Signal: 1, Strategy: 2, Both: 3, UpdateNew: I.UPDATE.New, UpdateLast: I.UPDATE.Last, UpdateAll: I.UPDATE.All, ASYNC_REDRAW: 1,
  LINE_NONE: 0, LINE_SOLID: 1, LINE_DASH: 2, LINE_DOT: 3, LINE_DASHDOT: 4, H_Left: 0, H_Center: 1, H_Right: 2, V_Top: 0, V_Center: 1, V_Bottom: 2, CR_LEFT: 0, CR_RIGHT: 1, CR_TOP: 0, CR_BOTTOM: 1, CR_CENTER: 2, CR_CHART: 3,
  COLOR_BACKGROUND: 0, COLOR_CUSTOMLEVEL: 0, COLOR_DOWNCANDLE: 255, COLOR_UPCANDLE: 65280, COLOR_LABEL: 0, COLOR_LINE: 0, TZ_EST: 1, TZ_UTC: 2, TZ_GMT: 2, TZ_LOCAL: 3, TZ_TS: 4, TZ_SERVER: 5, TZ_FINANCIAL: 6, OWNER_UNKNOWN: 0, OWNER_MAIN_AREA: 1, OWNER_ADDITIONAL_AREA: 2, OWNER_INTERNAL: 3,
  rgb: (r, g, b) => r + 256 * g + 65536 * b, colors: () => new Colors(), valuemap: () => new ValueMap(), app_path: () => 'C:', version: () => '3.4', requires: () => true,
  crosses: crossing((x, y, a, b) => over(x, y, a, b) || under(x, y, a, b)), crossesOver: crossing(over), crossesUnder: crossing(under), touches: crossing((x, y, a, b) => overTouch(x, y, a, b) || underTouch(x, y, a, b)), crossesOverOrTouch: crossing(overTouch), crossesUnderOrTouch: crossing(underTouch),
  dateToTable: d => new Moment(dated(d)), tableToDate: t => { const g = k => t.get(k) || 0; return S.ole(Date.UTC(g('year'), g('month') - 1, g('day'), g('hour'), g('min'), g('sec')) / 1000); },
  formatDate: d => { const x = dated(d); return `${two(x.day)}/${two(x.month)}/${x.year} ${two(x.hour)}:${two(x.min)}:${two(x.sec)}`; }, date: (y, m, d) => S.ole(Date.UTC(y, m - 1, d) / 1000), datetime: (y, m, d, h, n, s) => S.ole(Date.UTC(y, m - 1, d, h, n, s) / 1000),
  getcandle(tf, d, day = -7, week = 0) { const x = S.candle(tf, S.local(d), day, week); return new Ret([S.ole(x[0]), S.ole(x[1])]); }, findDate, range: span, rangeTo: (p, n) => span(p - n + 1, p), rangeFrom: (p, n) => span(p, p + n - 1),
  isnontrading(d, day = -7) { const at = S.local(d); if (!S.closed(at - (day + 7) * 3600)) return new Ret([false, undefined]); let x = at; while (S.closed(x - 3600)) x -= 3600; return new Ret([true, S.ole(x)]); },
  parseCsv(s, sep = ',') { const p = tostr(s).split(sep), t = new Table(); p.forEach((x, i) => t.set(i, x)); return new Ret([t, p.length]); }, makeHttpLoader: () => new Request(), drawLine, eraseStream, makeArray: n => { const t = new Table(); for (let i = 0; i <= (n || 0); i++) t.set(i, 0); return t; },
  max: S.MATHEX.max, min: S.MATHEX.min, minmax: S.MATHEX.minmax, avg: S.MATHEX.avg, sum: S.MATHEX.sum, stdev: S.MATHEX.stdev, lwma: S.MATHEX.lwma, lreg: S.MATHEX.lreg, devsq: S.MATHEX.devsq, meandev: S.MATHEX.meandev,
};

const ZONES = { 1: 0, 3: 0, 4: 0, 5: 0, 6: 7 * 3600 };
function converted(from, to, d) {
  if (typeof d !== 'number') throw new LuaError('a date is expected');
  if (from === to) return d;
  const t = from === 2 ? Math.round((d - 25569) * 86400) : S.utcOf(S.local(d) - (ZONES[from] || 0));
  return to === 2 ? S.ole(t) : S.ole(t + S.newYork(t) + (ZONES[to] || 0));
}

class Core extends Host { constructor(world, owner, source) { super(); this.kind = 'table'; this.fields = new Map([['host', new Platform(world, owner)], ['indicators', new Shelf(world, source)], ['strategys', new Quiet('strategys')], ['strategies', new Quiet('strategies')]]); } get(k) { const v = this.fields.get(k); return v !== undefined ? v : CORE[k]; } set(k, v) { this.fields.set(k, v); } }

class Shelf extends Host { constructor(world, source) { super(); this.kind = 'indicators'; this.world = world; this.source = source; } }      // core.indicators, as the program with this source sees it
Shelf.prototype.L = {
  __proto__: null, findIndicator: (s, id) => s.world.profiles(id, s.source, [])[0],
  create: (s, id, source, ...v) => {
    const list = s.world.profiles(id, s.source, v);
    let first = null;
    if (!list.length) throw new LuaError(`indicator ${tostr(id)} is not installed`);
    for (const f of list) {
      let p = v[0];
      if (!(p instanceof I.Params)) { p = f.first.copy(); v.forEach((x, i) => { const q = p.items[i]; if (x !== undefined && q !== undefined) q.value = I.fitting(q, x); }); }
      try { return f.make(source, p); } catch (e) { if (!(e instanceof LuaError)) throw e; first ||= e; }      // another version of it may do
    }
    throw first;
  },
};

const numeric = (q, x) => typeof x === 'string' && (q.type === 'integer' || q.type === 'double') && x.trim() !== '' && Number.isFinite(+x);
const KIND = { integer: 'number', double: 'number', color: 'number', date: 'number', boolean: 'boolean', string: 'string' };

class Platform extends Host {      // core.host, as one program sees it
  constructor(world, owner) { super(); this.kind = 'host'; this.world = world; this.owner = owner; }
  get(k) { return k === 'Trading' ? this.trading ||= new Trading(this) : k === 'Window' ? new Plain('window', { CurrentPane: new Plain('pane', { Data: new Quiet('data') }) }) : k === 'ReferencePoints' ? new Quiet(k) : undefined; }
}
Platform.prototype.L = {
  __proto__: null, findTable: (s, name) => open(name, s.world.book), getTradingProperty: (s, ...a) => COMMANDS.getTradingProperty(s, ...a), version: () => 'Marketscope 3.4', trace: none,
  execute: (s, what, ...a) => { const f = COMMANDS[tostr(what)]; if (f === undefined) { s.world.unknown[tostr(what)] = (s.world.unknown[tostr(what)] || 0) + 1; return undefined; } return f(s, ...a); },
};
class Trading extends Host { constructor(host) { super(); this.kind = 'trading'; this.host = host; } }
Trading.prototype.L = { __proto__: null, getTradingProperty: (s, ...a) => COMMANDS.getTradingProperty(s.host, ...a) };

function property(book, name, instrument) {
  const m = instrument === undefined ? null : book.known(instrument);
  if (name === 'baseUnitSize') return m === null ? 1000 : m.lot;
  if (/^can/.test(name) || name === 'marketStatus') return true;
  if (/^(MMR|EMR|LMR)$/.test(name)) return book.margin(m.load());
  if (/^conditionalDistance/.test(name)) return 0;
  return { maxQuantity: 5000, minQuantity: 1, UserName: 'user', SessionID: '1', isSimulation: true, ReportURL: '' }[name];
}
const later = (s, cookie, ...a) => { if (cookie !== undefined) s.world.answers.push([s.owner, cookie, true, ...a]); };
const COMMANDS = {
  __proto__: null,
  getTradingProperty: (s, name, instrument) => property(s.world.book, tostr(name), instrument), getServerTime: s => est(s.world.book.time), convertTime: (s, a, b, d) => converted(a, b, d), isTableFilled: () => true, isReadyForTrade: () => true, getTradingDayOffset: () => -7, getTradingWeekOffset: () => 0,
  setTimer: (s, cookie, seconds) => s.world.timer(s.owner, cookie, seconds), killTimer: (s, id) => { s.world.timers = s.world.timers.filter(t => t.id !== id); }, subscribeTradeEvents: (s, cookie, table) => { s.world.listeners.push([s.owner, cookie, tostr(table)]); s.world.offers ||= tostr(table) === 'offers'; }, unsubscribeTradeEvents: (s, cookie) => { s.world.listeners = s.world.listeners.filter(x => x[1] !== cookie || x[0] !== s.owner); },
  getHistory(s, cookie, instrument, tf, since, until, bid) { const m = s.world.book.known(instrument); later(s, cookie); return m.series(tostr(tf), bid !== false, 300, since || 0); },
  getHistory1(s, cookie, instrument, tf, count, until, bid) { const m = s.world.book.known(instrument); later(s, cookie); return m.series(tostr(tf), bid !== false, Math.max(1, count || 300)); },
  getSyncHistory(s, instrument, tf, bid, more, done, started) { const m = s.world.book.known(instrument); if (typeof done === 'number') later(s, done); return m.series(tostr(tf), bid !== false, 300 + (more || 0)); },
  getBidPrice: s => s.world.main.live[0], getAskPrice: s => s.world.main.live[1], stop: s => { s.world.ended = true; }, prompt: none, getProperty: () => undefined, calculateDate: (s, stream, i) => stream.date(i), calculatePositionOfDate: (s, d) => findDate(s.world.main.live[0], d, false), getIndicatorOwner: () => 1, extendHistory: none,
};
for (const k of ['addCommand', 'setStatus', 'drawLine', 'drawLabel', 'drawLabel1', 'removeLine', 'removeLabel', 'removeAll', 'createFont', 'deleteFont', 'attachOuputToChart', 'attachTextToChart', 'addCommandChart']) COMMANDS[k] = none;

class Terminal extends Host { constructor(world, owner) { super(); this.kind = 'terminal'; this.world = world; this.owner = owner; } }
const told = (s, message) => { const w = s.world; w.alerts++; if (w.said.length < 5) w.said.push(tostr(message).slice(0, 120)); };
Terminal.prototype.L = { __proto__: null, alertMessage: (s, instrument, price, message) => told(s, message), alertSound: none, alertEmail: none, execute: (s, cookie, map) => map instanceof ValueMap ? s.world.book.send(cookie, map, s.owner) : new Ret([false, 'a valuemap is expected']) };

const LIBRARIES = {      // require(name) leaves a table of that name
  http_lua: () => new Plain('table', { createRequest: () => new Request(), toBase64: x => x, fromBase64: x => x, md2: x => x, toHex: x => x }),
  storagedb: world => new Plain('table', { get_db: name => { const k = tostr(name), d = world.stores[k] ||= new Map(), p = new Plain('db', {}); p.L = { __proto__: null, get: (q, n, first) => d.has(tostr(n)) ? d.get(tostr(n)) : first, put: (q, n, v) => { d.set(tostr(n), tostr(v)); } }; return p; } }),
};
const WIN32 = new Plain('table', {
  formatNumber: (n, group, digits) => { const s = Number(n).toFixed(Math.max(0, digits || 0)); return group === true ? s.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : s; }, tickCount: () => 0, hfTickCount: () => 0, fileAttributes: () => undefined, files: () => () => undefined,
  formatDate: d => CORE.formatDate(d), tempFolder: () => 'C:', getRegistry: () => undefined, currentTimeUTC: () => 25569, currentTimeLocal: () => 25569, getCurrentTimeZone: () => 'EST',
});
const MATH2D = new Plain('table', {
  lineEquation: (x1, y1, x2, y2) => { const a = (y2 - y1) / (x2 - x1); return new Ret([a, y1 - a * x1]); },
});
const MATHEX = lua.library(S.MATHEX);

// ------------------------------------------------------------------------------------------------ one run
class World {
  constructor(chart) {
    this.book = new Account({ ...job, ...chart }, job.markets);
    this.chart = chart;
    Object.assign(this, { quotes: 0, offers: false, timers: [], timerIds: 0, listeners: [], answers: [], alerts: 0, said: [], unknown: {}, stores: {}, ended: false, errors: 0, first: null, missing: new Set(), used: new Set(), helpers: new Set(), byFile: new Map() });
    this.main = this.book.market(chart.market).load();
  }
  environment(owner, source) {
    const env = new lua.Env();
    const core = new Core(this, owner, source);
    core.set('now', () => est(this.book.time));
    for (const [k, v] of [['core', core], ['mathex', MATHEX], ['NOW', -1], ['win32', WIN32], ['math2d', MATH2D], ['terminal', new Terminal(this, owner)], ['resources', RESOURCES], ['interop', INTEROP], ['os', this.system()], ['io', this.disk()], ['debug', new Quiet('debug')], ['package', new Plain('table', { path: '', cpath: '', loaded: new Table() })]]) env.set(k, v);
    env.set('require', name => { const k = tostr(name); if (!Object.hasOwn(LIBRARIES, k)) { this.missing.add(k); throw new LuaError(`module '${k}' not found`); } const t = LIBRARIES[k](this); env.set(k, t); return t; });
    env.set('dofile', path => this.dofile(tostr(path), env, owner));
    env.set('loadstring', source => { try { const c = lua.compile(tostr(source), 'string'); return () => c(env); } catch (e) { return new Ret([undefined, lua.caught(e)]); } });
    return env;
  }
  system() {
    const now = () => est(this.book.time);
    return lua.library({ time: t => t instanceof Table ? Math.round((CORE.tableToDate(t) - 25569) * 86400) : Math.round((now() - 25569) * 86400), clock: () => this.quotes / 1000, getenv: () => undefined, execute: () => undefined, remove: none, rename: none, tmpname: () => 'tmp', difftime: (a, b) => a - b,
      date: (f, t) => { const x = dated(t === undefined ? now() : t / 86400 + 25569); if (/^!?\*t/.test(f || '')) return new Moment(x); return (f || '%c').replace(/%(.)/g, (q, k) => ({ Y: x.year, m: two(x.month), d: two(x.day), H: two(x.hour), M: two(x.min), S: two(x.sec), c: CORE.formatDate(t === undefined ? now() : t / 86400 + 25569), '%': '%' })[k] ?? ''); } });
  }
  disk() {      // no file is there; what is written is forgotten
    const file = new Quiet('file');
    file.kind = 'file';
    file.L = { __proto__: null, write: f => f, close: () => true, read: () => undefined, lines: () => () => undefined, flush: none, seek: () => 0, setvbuf: none };
    return lua.library({ open: (name, mode) => /[wa]/.test(mode || 'r') ? file : new Ret([undefined, `${tostr(name)}: No such file or directory`]), close: none, write: none, read: () => undefined, lines: name => { throw new LuaError(`${tostr(name)}: No such file or directory`); }, output: () => file, stdout: file, stderr: file });
  }
  dofile(path, env, owner) {
    const name = path.split(/[\\/]/).pop();
    if (/^helper(alert)?\.lua$/i.test(name)) { helper(this, env, owner); return undefined; }
    const f = Object.hasOwn(job.modules, name.toLowerCase()) ? job.modules[name.toLowerCase()] : undefined;
    if (f === undefined) { this.missing.add(name); throw new LuaError(`cannot open ${path}`); }
    return chunk(f, name)(env);
  }
  /** the name the archive has for an indicator it does not hold as asked: the same letters (its files lost signs and double blanks), or the later edition with the same first parameters */
  near(id) {
    if (this.letters === undefined) { this.letters = new Map(); for (const k of Object.keys(job.indicators)) { const x = k.replace(/[^A-Z0-9]/g, ''); if (!this.letters.has(x)) this.letters.set(x, k); } }
    return this.letters.get(id.replace(/[^A-Z0-9]/g, '')) ?? [id + '_NEW', id + ' WITH ALERT'].find(k => Object.hasOwn(job.indicators, k));
  }
  /** the indicators of that name, the one first that fits best what the program with this source wants of it */
  profiles(name, source, args) {
    let id = tostr(name).toUpperCase();
    if (!Object.hasOwn(job.indicators, id) && I.OWN[id] === undefined) id = this.near(id) ?? id;
    const files = Object.hasOwn(job.indicators, id) ? job.indicators[id] : [], own = I.OWN[id];
    if (!files.length || own !== undefined && own.labels && /getTextOutput/.test(source || '')) {      // who asks for labels means the platform's own
      if (own === undefined) { this.missing.add(id); return []; }
      if (!this.byFile.has(id)) this.byFile.set(id, new I.Profile(this, id));
      return [this.byFile.get(id)];
    }
    this.used.add(id);
    const list = [];
    let first = null;
    for (const file of files) {
      if (!this.byFile.has(file)) try { this.byFile.set(file, new I.Profile(this, id, chunk(file, id))); } catch (e) { if (!(e instanceof LuaError)) throw e; first ||= e; continue; }
      list.push(this.byFile.get(file));
    }
    if (!list.length) throw first;
    if (list.length === 1) return list;
    const has = w => new RegExp(`\\b${w}\\b`).test(source || ''), rank = new Map();
    for (const f of list) {
      const wrong = args[0] instanceof I.Params ? args[0].items.filter(p => !f.first.by.has(p.id)).length : args.filter((x, i) => { const q = f.first.items[i]; return x !== undefined && (q === undefined || typeof x !== KIND[q.type] && !numeric(q, x)); }).length;
      const outs = [...new Set([...f.chunk.text.matchAll(/addStream\s*\(\s*"(\w+)"/g)].map(m => m[1]))], ids = f.first.items.filter(p => p.type !== 'color' && !/width|style/i.test(p.id) && /^\w+$/.test(p.id));
      rank.set(f, [wrong, -outs.filter(k => new RegExp(`\\.${k}\\b`).test(source || '')).length, -ids.filter(p => has(p.id)).length / Math.max(1, ids.length)]);
    }
    return list.sort((a, b) => { const p = rank.get(a), q = rank.get(b); return p[0] - q[0] || p[1] - q[1] || p[2] - q[2]; });
  }
  timer(owner, cookie, seconds) { const id = ++this.timerIds, every = Math.max(1, seconds || 1); this.timers.push({ id, owner, cookie, every, next: this.book.time + every }); return id; }
  fail(e) {
    if (e && e.stops) throw e;
    const m = e instanceof LuaError ? lua.where(e) + tostr(e.value) : e instanceof RangeError ? lua.caught(e) : String(e && e.stack || e).split('\n').slice(0, 3).join(' | ');
    this.errors++;
    if (this.first === null) this.first = { msg: m.slice(0, 400), at: new Date(this.book.time * 1000).toISOString().slice(0, 16), layer: !(e instanceof LuaError) };
  }
  call(f, ...a) { try { f(...a); } catch (e) { this.fail(e); } }
  hear(owner, ...a) {      // the answer to one program, or an event for all that listen: [table, ids...]
    if (owner !== null) { if (owner === this.strategy) this.answer(...a); else this.call(() => owner.told(...a)); return; }
    for (const [who, cookie, table] of [...this.listeners]) if (table === a[0]) { if (who === this.strategy) this.answer(cookie, true, ...a.slice(1)); else this.call(() => who.told(cookie, true, ...a.slice(1))); }
  }
  answer(...a) { const f = this.env.get('AsyncOperationFinished'); if (typeof f === 'function') this.call(f, ...a); }
  settle() {
    while (this.answers.length) { const [owner, ...a] = this.answers.shift(); this.hear(owner, ...a); }
    if (this.book.queue.length || this.book.events.length) this.book.work((...a) => this.hear(...a));
  }
}
const RESOURCES = new Plain('resources', {}), INTEROP = new Plain('interop', {});
RESOURCES.L = { __proto__: null, get: (s, k) => tostr(k) };
INTEROP.L = { __proto__: null, instance: () => undefined, isalive: () => false, size: () => 0 };

/** what helper.lua of the platform does, as the documentation tells: histories by number, ExtUpdate() for each bar that closed */
function helper(world, env, owner) {
  const subs = [], fn = k => { const f = env.get(k); return typeof f === 'function' ? f : null; };
  let title = '', show = true;
  const subscribe = (id, instrument, tf, count, bid, kind) => {
    const m = instrument === undefined || instrument === '' ? world.main : world.book.known(instrument), t = tostr(tf).toLowerCase() === 't1' ? 't1' : tostr(tf);
    if (t === 't1') { m.load(); const s = m.live[bid === false ? 1 : 0]; subs.push({ id, s, bars: null }); return s; }
    const s = m.series(t, bid !== false, count), k = tostr(kind === undefined ? 'bar' : kind);
    const out = k === 'bar' || k === 'tick' ? s : s.get(k);
    if (out === undefined) throw new LuaError(`unknown kind of prices '${k}'`);
    subs.push({ id, s: out, bars: s.bars, n: s.n });
    return out;
  };
  env.set('ExtSubscribe', (id, instrument, tf, bid, kind) => subscribe(id, instrument, tf, 300, bid, kind));
  env.set('ExtSubscribe1', (id, instrument, tf, count, bid, kind) => subscribe(id, instrument, tf, Math.max(1, count || 300), bid, kind));
  env.set('Update', () => {
    const f = fn('ExtUpdate');
    if (f === null) return;
    for (const q of subs) {
      if (q.bars === null) { if (q.s.n > 0) f(q.id, q.s, q.s.n - 1); } else if (q.bars.n !== q.n) { q.n = q.bars.n; if (q.n > 1) f(q.id, q.s, q.n - 2); }
    }
  });
  env.set('AsyncOperationFinished', (...a) => { const f = fn('ExtAsyncOperationFinished'); return f === null ? undefined : f(...a); });
  env.set('ExtSetupSignal', (t, on) => { title = tostr(t === undefined ? '' : t); show = on !== false; });
  env.set('ExtSetupSignalMail', none);
  env.set('ExtSignal', (s, p, message) => { if (show) told({ world }, `${title}${tostr(message)}`); });
  env.set('ExtTrace', none);
}

class Me extends Host {      // `instance` of a strategy
  constructor(world, params) { super(); this.kind = 'instance'; this.world = world; this.params = params; this.own = new Map(); this.title = ''; }
  get(k) { return k === 'bid' ? this.world.main.live[0] : k === 'ask' ? this.world.main.live[1] : k === 'parameters' ? this.params : this.own.get(k); }
  set(k, v) { this.own.set(k, v); }
}
Me.prototype.L = { __proto__: null, name: (s, t) => { if (t !== undefined) s.title = tostr(t); return s.title; } };
class Mine extends Host { constructor(name) { super(); this.kind = 'profile'; this.title = name; this.first = new I.Params(); this.needs = 'tick'; } get(k) { return k === 'parameters' ? this.first : undefined; } }
Mine.prototype.L = { __proto__: null, id: s => job.name.toUpperCase(), name: s => s.title, description: s => s.title, parameters: s => s.first.copy() };

const SWITCH = /^(allow_?trad(e|ing)|can_?trade|(is)?(need)?auto_?trad(e|ing)|isneedautotrading|enable_?trad(e|ing)|trading_?(enabled|allowed)|use_?trading|do_?trad(e|ing))$/i;
const NOTHING = /^(no|none|no action|nothing)$/i, OPPOSITES = [['over', 'under'], ['above', 'below'], ['up', 'down'], ['rising', 'falling'], ['long', 'short'], ['bullish', 'bearish'], ['positive', 'negative'], ['buy', 'sell']];
/** [EACH-CHOICE] Many strategies leave to the user what a signal does and come with "no action" everywhere. A signal upwards buys and its
 * counterpart downwards sells, one pair of signals at a time: [{parameter: value, ...}, ...] */
function choices(params) {
  const value = (p, how) => p.choices.find(v => how.test(v)), acts = params.items.filter(p => p.type === 'string' && value(p, /^buy$/i) && value(p, /^sell$/i) && value(p, NOTHING));
  if (acts.length < 2 || acts.some(p => !NOTHING.test(p.value))) return [];
  const up = [], down = [];
  for (const p of acts) {
    const text = tostr(p.name === undefined || p.name === '' ? p.id : p.name).toLowerCase().replace(/over(?=bought|sold)/g, 'too ').replace(/[^a-z0-9]+/g, ' ');
    for (const [a, b] of OPPOSITES) {
      const word = w => new RegExp(w.length > 3 ? w : `\\b${w}\\b`), x = word(a).test(text), y = word(b).test(text);
      if (x !== y) { (x ? up : down).push({ p, key: text.replace(word(x ? a : b), '#').trim() }); break; }
    }
  }
  if (!up.length || !down.length) { up.length = down.length = 0; acts.forEach((p, i) => (i % 2 ? down : up).push({ p, key: i >> 1 })); }
  const out = [];
  for (const same of [true, false]) for (const u of up) {      // first those that say the same but for the direction, then what is left in its order
    if (u.used) continue;
    const d = down.find(q => !q.used && (!same || q.key === u.key));
    if (d === undefined) continue;
    u.used = d.used = true;
    out.push([acts.indexOf(u.p), { [u.p.id]: value(u.p, /^buy$/i), [d.p.id]: value(d.p, /^sell$/i) }]);
  }
  return out.sort((a, b) => a[0] - b[0]).map(q => q[1]).slice(0, 8);
}
/** the values a user has to give before a strategy runs: the account, leave to trade, the market; then the periods and values of the job */
function choose(params, chart, book) {
  const settings = {}, frames = [];
  for (const p of params.items) {
    if (p.flag & FLAG.FLAG_ACCOUNT) p.value = book.name;
    else if (p.type === 'boolean' && (p.flag & FLAG.FLAG_ALLOW_TRADE || SWITCH.test(p.id))) { if (p.value !== true) settings[p.id] = true; p.value = true; } else if (p.flag & FLAG.FLAG_INSTRUMENTS) { const m = book.market(p.value); p.value = m === undefined ? book.market(chart.market).instrument : m.instrument; } else if (p.flag & (FLAG.FLAG_PERIODS | FLAG.FLAG_BARPERIODS | FLAG.FLAG_PERIODS_EDIT | FLAG.FLAG_BARPERIODS_EDIT)) frames.push(p);
    if (p.type === 'string' && p.value === undefined) p.value = '';
  }
  const own = frames.map(p => p.value);
  if (chart.timeframe && frames.length) {      // the smallest of its periods becomes the one asked for, the others keep their distance
    const steps = ['m1', 'm5', 'm15', 'm30', 'H1', 'H4', 'D1', 'W1'], size = tf => { try { return S.frameSeconds(tostr(tf)); } catch (e) { return NaN; } }, least = Math.min(...own.map(size).filter(x => x > 1));
    for (const p of frames) { const x = size(p.value); if (!(x > 1)) continue; const want = S.frameSeconds(chart.timeframe) * x / least; p.value = steps.reduce((a, b) => Math.abs(Math.log(size(b) / want)) < Math.abs(Math.log(size(a) / want)) ? b : a); }
  }
  for (const [k, v] of Object.entries(job.set || {})) { const p = params.by.get(k); if (p !== undefined) p.value = p.type === 'boolean' ? /^(true|yes|1)$/i.test(v) : p.type === 'string' ? v : Number(v); }
  for (const [k, v] of Object.entries(chart.choice || {})) params.by.get(k).value = v;
  return { settings, periods: Object.fromEntries(frames.map(p => [p.id, p.value])), own: Object.fromEntries(frames.map(p => [p.id, p.first])) };
}

function run(chart, deadline) {
  const world = new World(chart), book = world.book, file = chunk(job.file, job.name), out = { market: chart.market };
  const describe = world.environment(null), mine = new Mine(job.name), about = new I.Description(mine);
  describe.set('strategy', about);
  describe.set('indicator', about);
  describe.set('profile', mine);
  file(describe);
  const init = describe.get('Init');
  if (typeof init !== 'function') return { ...out, no_strategy: true, error: { type: 'no Init()' } };
  init();
  out.title = mine.title;
  const params = mine.first.copy(), chosen = choose(params, chart, book);
  Object.assign(out, chosen);
  const pairs = chart.choice ? [] : choices(params);
  if (chart.timeframe && job.charts.some(c => c.market === chart.market && !c.timeframe) && Object.keys(chosen.own).every(k => chosen.own[k] === chosen.periods[k])) return { ...out, same: true };      // the author's own periods, run already
  params.custom = id => { const p = world.profiles(id, file.text, [])[0]; return p === undefined ? undefined : p.first.copy(); };
  const owner = world.strategy = { told: none }, env = world.env = world.environment(owner, file.text), me = new Me(world, params);
  env.set('instance', me);
  env.set('profile', mine);
  file(env);
  try {
    const prepare = env.get('Prepare');
    if (typeof prepare !== 'function') return { ...out, no_strategy: true, error: { type: 'no Prepare()' } };
    prepare(false);
  } catch (e) {
    if (e && e.stops) throw e;
    world.fail(e);
    return { ...out, error: { type: world.missing.size ? 'missing' : 'Prepare', msg: world.first.msg, layer: world.first.layer }, missing: [...world.missing] };
  }
  const update = env.get('Update'), main = world.main, n = main.t.length, markets = [...book.markets.values()];
  if (typeof update !== 'function') return { ...out, no_strategy: true, error: { type: 'no Update()' } };
  world.settle();
  const from = main.i;
  let bad = 0;
  for (; main.i < n && !world.ended; main.i++) {
    const t = main.t[main.i];
    for (const m of markets) if (m !== main && m.t !== null) while (m.i < m.t.length && m.t[m.i] < t) { for (let k = 0; k < 4; k++) m.quote(k, false); m.i++; }
    for (let k = 0; k < 4; k++) {
      world.quotes++;
      for (const m of markets) if (m !== main && m.t !== null && m.i < m.t.length && m.t[m.i] === t) { m.quote(k, false); if (k === 3) m.i++; }
      main.quote(k, true);
      book.time = main.when;
      if (book.trades.length || book.rows.length) book.watch();
      if (book.events.length || world.answers.length) world.settle();
      if (world.offers) for (const m of markets) if (m.t !== null && m.when === main.when) world.hear(null, 'offers', m.id);
      if (world.timers.length) for (const q of [...world.timers]) if (book.time >= q.next && world.timers.includes(q)) { q.next = book.time + q.every; world.hear(q.owner, q.cookie, true); }
      const errors = world.errors;
      world.call(update);
      bad = world.errors > errors ? bad + 1 : 0;
      if (book.queue.length || book.events.length || world.answers.length) world.settle();
    }
    if (bad > 20000) { out.stopped_by_errors = true; break; }
    if ((main.i & 1023) === 0 && used() > deadline) { out.time_limit = true; break; }
  }
  out.minutes = main.i - from;
  if (pairs.length && !book.sent) out.pairs = pairs;
  out.open_at_end = book.trades.length;
  for (const t of [...book.trades]) book.close(t, t.lot, book.exit(t), 'end');
  if (book.rows.length) book.watch();
  const release = env.get('ReleaseInstance');
  if (typeof release === 'function') world.call(release);
  Object.assign(out, { trades: book.rows, net: Math.round((book.balance - book.deposit) * 1e4) / 1e4, equity_dd: Math.round(book.worst * 1e4) / 1e4, times: book.days, worth: book.worth, orders: book.sent, refused: book.refused, margin_cuts: book.cuts, alerts: world.alerts, said: world.said, errors: world.errors, first_error: world.first, indicators: [...world.used], missing: [...world.missing], unknown: world.unknown, stopped_itself: world.ended });
  return out;
}

const noFunction = function () { throw new Error('not available'); };      // nothing the program holds leads to JavaScript's own Function
for (const f of [function () {}, async function () {}, function* () {}, async function* () {}]) Object.defineProperty(Object.getPrototypeOf(f), 'constructor', { value: noFunction });

const answer = { results: [] }, last = used() + job.seconds * 1000, charts = [...job.charts];
let pairs = null;
for (let i = 0; i < charts.length; i++) {
  const chart = charts[i];
  let r;
  try { r = run(chart, used() + (last - used()) / (charts.length - i)); } catch (e) {
    r = { market: chart.market, error: { type: e instanceof LuaError ? e.syntax ? 'syntax' : 'LuaError' : e && e.stops ? 'limit' : 'layer', msg: (e instanceof LuaError ? tostr(e.syntax ? e.message : lua.caught(e)) : String(e && e.stack || e)).slice(0, 600) } };
  }
  r.timeframe = chart.timeframe || 'own';
  r.chart = chart;
  if (r.pairs) {      // nothing happens before the user has chosen: this chart and the ones to come run with each choice
    pairs = r.pairs;
    charts.splice(i, charts.length - i, ...charts.slice(i).flatMap(c => pairs.map(choice => ({ ...c, choice }))));
    i--;
    continue;
  }
  answer.results.push(r);
}
fs.writeFileSync(job.out, JSON.stringify(answer));
