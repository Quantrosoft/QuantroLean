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
// The markets, the account and the trading tables of the Indicore platform.
//
// - An order a program sends is carried out once the call that sent it has returned, at the prices of that moment: the platform's
//   documentation says that an order and its trade never show in the tables at once. Then AsyncOperationFinished hears of it.
// - The account allows positions both ways and stops and limits of a trade of their own; currencies trade in lots of 1000, the rest in
//   single contracts; it is in dollars, leverage 1:100. When the equity falls below the margin in use everything is closed.
// - A waiting order, a stop and a limit get their price when the market passes it inside a minute, else the first price beyond.
// - A trailing stop of 1 follows every price, one of N moves by N pips once the market has gone N pips further.

const fs = require('fs');
const { Host, LuaError, Ret, tostr } = require('./lua.js');
const S = require('./indicore_streams.js');

const CURRENCIES = new Set('AUD CAD CHF EUR GBP HKD JPY NZD SGD USD'.split(' '));
const NAMES = { NAS100: 'NAS100', US500: 'SPX500', US30: 'US30', GER40: 'GER30', UK100: 'UK100' };
const ALSO = { 'GER40': 'GER40', 'GER30': 'GER40', 'SPX500': 'US500', 'US500': 'US500', 'NDX': 'NAS100', 'DE30': 'GER40' };
const PIP = { XAU: 0.1, XAG: 0.01, BTC: 1, ETH: 0.1 };

function npy(file) {      // {fd, at, type, shape} of a column file of numpy
  const fd = fs.openSync(file, 'r'), b = Buffer.alloc(12);
  fs.readSync(fd, b, 0, 12, 0);
  const wide = b[6] > 1, n = wide ? b.readUInt32LE(8) : b.readUInt16LE(8), h = Buffer.alloc(n);
  fs.readSync(fd, h, 0, n, wide ? 12 : 10);
  const text = h.toString('latin1'), shape = /'shape': \(([^)]*)\)/.exec(text)[1].split(',').map(x => x.trim()).filter(x => x).map(Number);
  if (/'fortran_order': True/.test(text) && shape.length > 1) throw new Error(`${file}: columns first`);
  return { fd, at: (wide ? 12 : 10) + n, type: /'descr': '([^']*)'/.exec(text)[1], shape };
}
function read(f, from, count) {      // numbers from..from+count
  const size = +f.type.slice(2), b = new ArrayBuffer(count * size), view = new Uint8Array(b);
  for (let k = 0; k < view.length;) { const got = fs.readSync(f.fd, view, k, Math.min(view.length - k, 1 << 28), f.at + from * size + k); if (!got) throw new Error('short file'); k += got; }
  if (f.type === '<f8') return new Float64Array(b);
  if (f.type === '<i8') { const a = new BigInt64Array(b), out = new Float64Array(count); for (let i = 0; i < count; i++) out[i] = Number(a[i]); return out; }
  if (f.type === '<i4') return Float64Array.from(new Int32Array(b));
  throw new Error(`numbers of type ${f.type}`);
}

const LEAD = 560 * 86400;      // minutes before the first day of the run, for the bars a program loads

class Market {
  constructor(book, name, id) {
    const a = name.slice(0, 3), b = name.slice(3), pair = name.length === 6 && CURRENCIES.has(b);
    this.name = name;
    this.instrument = pair ? `${a}/${b}` : NAMES[name] || name;
    this.id = String(id);
    this.book = book;
    this.fx = pair && CURRENCIES.has(a);
    this.quoted = pair ? b : name === 'GER40' ? 'EUR' : name === 'UK100' ? 'GBP' : 'USD';
    this.pip = this.fx ? b === 'JPY' ? 0.01 : 0.0001 : PIP[a] || 1;
    this.digits = this.fx ? b === 'JPY' ? 3 : 5 : a === 'XAG' ? 3 : 2;
    this.lot = this.fx ? 1000 : 1;
    this.weekend = !(a === 'BTC' || a === 'ETH');
    this.t = null;
    this.sets = new Map();
    this.list = [];
    this.i = 0;
    this.bid = this.ask = this.wasBid = this.wasAsk = NaN;
    this.when = 0;
    this.day = { end: -Infinity, hi: NaN, lo: NaN };
  }
  load() {
    if (this.t !== null) return this;
    const { quotes, start, end } = this.book.job, f = npy(`${quotes}/${this.name}_t.npy`), t = read(f, 0, f.shape[0]);
    fs.closeSync(f.fd);
    const place = x => { let a = 0, b = t.length; while (a < b) { const m = (a + b) >> 1; if (t[m] < x) a = m + 1; else b = m; } return a; };
    const from = place(start - LEAD), to = place(end);
    this.t = t.slice(from, to);
    const q = npy(`${quotes}/${this.name}_x.npy`);
    if (q.shape[0] !== t.length || q.shape[1] !== 8) throw new Error(`${this.name}: ${q.shape} prices for ${t.length} minutes`);
    this.x = read(q, from * 8, (to - from) * 8);
    fs.closeSync(q.fd);
    const v = npy(`${quotes}/${this.name}_v.npy`);
    this.v = read(v, from, to - from);
    fs.closeSync(v.fd);
    this.i = this.first = place(Math.max(start, this.book.time || 0)) - from;
    if (this.i > 0) { const k = (this.i - 1) * 8; this.bid = this.wasBid = this.x[k + 3]; this.ask = this.wasAsk = this.x[k + 7]; this.when = this.t[this.i - 1] + 59; }
    this.live = [new S.Ticks(this, true), new S.Ticks(this, false)];
    if (this.i > 0) { const d = S.ole(this.when + S.newYork(this.when)); this.live[0].push(d, this.bid); this.live[1].push(d, this.ask); }
    return this;
  }
  /** bars of a size and side; the ones before now are built from the minutes: `count` of them, or from the date `since` on */
  series(tf, bid, count = 300, since = 0) {
    this.load();
    const key = `${tf} ${bid}`, have = this.sets.get(key);
    if (have !== undefined && (since === 0 || have.since !== 0 && have.since <= since) && have.count >= count) return have.stream;
    if (tf[0] === 't') { const s = this.live[bid ? 0 : 1]; s.keep(); return s; }
    const bars = new S.Bars(this, tf, bid), step = S.frameSeconds(tf), last = this.i, at = bid ? 0 : 4, x = this.x;
    let first;
    if (since) { const u = S.utcOf(S.local(since)); let a = 0, b = last; while (a < b) { const m = (a + b) >> 1; if (this.t[m] < u) a = m + 1; else b = m; } first = a; } else {
      first = Math.max(0, last - Math.ceil(count * step / 60));
      const back = this.t[Math.min(last, this.t.length - 1)] - count * step * (this.weekend && step >= 3600 ? 1.45 : 1) - 4 * 86400;
      while (first > 0 && step > 60 && this.t[first] > back) first = Math.max(0, first - 2000);
    }
    if (first > 0 && first < last) { const l = this.t[first] + S.newYork(this.t[first]), e = S.candle(tf, l)[0]; if (l !== e) { const next = S.candle(tf, l)[1]; while (first < last && this.t[first] + S.newYork(this.t[first]) < next) first++; } }      // no half bar in front
    for (let i = first; i < last; i++) { const k = i * 8 + at; bars.add(this.t[i] + S.newYork(this.t[i]), x[k], x[k + 1], x[k + 2], x[k + 3], this.v[i]); }
    if (since === 0 && bars.n > count) { const cut = bars.n - count; for (const q of ['t', 'o', 'h', 'l', 'c', 'v']) bars[q].splice(0, cut); }
    this.list.push(bars);
    this.sets.set(key, { since, count, stream: bars.stream });
    return bars.stream;
  }
  /** the k-th of the four prices of the minute it stands at */
  quote(k, tell) {
    const i = this.i, q = i * 8, x = this.x, high = x[q + 1] - x[q] <= x[q] - x[q + 2], c = k === 0 ? 0 : k === 3 ? 3 : (k === 1) === high ? 1 : 2;
    const t = this.t[i] + (k === 3 ? 59 : 20 * k), at = t + S.newYork(t);
    this.wasBid = this.bid; this.wasAsk = this.ask;
    this.bid = x[q + c]; this.ask = x[q + 4 + c];
    if (this.ask < this.bid) this.ask = this.bid;
    this.when = t;
    if (this.book.busy.has(this)) this.book.met(this, k === 0);
    const v = this.v[i] / 4;
    for (const b of this.list) { const p = b.bid ? this.bid : this.ask; b.add(at, p, p, p, p, v); }
    const d = S.ole(at);
    this.live[0].push(d, this.bid); this.live[1].push(d, this.ask);
    if (at >= this.day.end) this.day = { end: S.candle('D1', at)[1], hi: this.ask, lo: this.bid };
    if (this.ask > this.day.hi) this.day.hi = this.ask;
    if (this.bid < this.day.lo) this.day.lo = this.bid;
    if (tell) this.book.time = t;
  }
}

const table = (names, make) => ({ names, make });
const wrong = m => { throw new LuaError(m); };
const flag = v => v === true || v === 'y' || v === 'Y';

class Account {
  constructor(job, markets) {
    Object.assign(this, { job, name: job.account || '10000001', balance: job.deposit, deposit: job.deposit, time: job.start, trades: [], orders: [], closed: [], rows: [], events: [], queue: [], ids: 1000, requests: 0, busy: new Set(), cuts: 0, refused: {}, sent: 0, filled: 0, worst: 0, peak: job.deposit, days: [], worth: [], dayEnd: 0, rates: new Map(), versions: 1 });
    this.markets = new Map(markets.map((m, i) => [m, new Market(this, m, i + 1)]));
  }
  market(name) {      // by its name on the platform, by ours or by the number of its offer
    const s = tostr(name), k = s.replace('/', '').toUpperCase();
    for (const m of this.markets.values()) if (m.instrument === s || m.name === k || m.id === s || m.name === ALSO[k]) return m;
    return undefined;
  }
  known(name) { return this.market(name) || wrong(`instrument ${tostr(name)} is not available`); }
  /** dollars for one unit of the currency a market is quoted in */
  rate(m) {
    if (m.quoted === 'USD') return 1;
    const hour = Math.floor(this.time / 3600), r = this.rates.get(m.quoted);
    if (r !== undefined && r.hour === hour) return r.rate;
    const direct = this.markets.get(m.quoted + 'USD'), other = direct || this.markets.get('USD' + m.quoted);
    if (other === undefined) return 1;
    other.load();
    let a = 0, b = other.t.length;
    while (a < b) { const k = (a + b) >> 1; if (other.t[k] <= this.time) a = k + 1; else b = k; }
    const p = other.x[Math.max(0, a - 1) * 8 + 3], rate = direct ? p : 1 / p;
    this.rates.set(m.quoted, { hour, rate });
    return rate;
  }
  margin(m) { const base = m.name.slice(0, 3); return (m.fx && base === 'USD' ? m.lot : m.lot * m.bid * this.rate(m)) / 100; }
  gain(t, price) { return t.side * (price - t.open) * t.lot * this.rate(t.m); }
  exit(t) { return t.side > 0 ? t.m.bid : t.m.ask; }
  floating() { let x = 0; for (const t of this.trades) x += this.gain(t, this.exit(t)); return x; }
  used() { let x = 0; for (const t of this.trades) x += this.margin(t.m) * t.lot / t.m.lot; return x; }
  equity() { return this.trades.length ? this.balance + this.floating() : this.balance; }
  watch() {      // after every price of the market the program runs on
    const e = this.equity();
    if (e > this.peak) this.peak = e; else if (this.peak - e > this.worst) this.worst = this.peak - e;
    if (this.time >= this.dayEnd) { this.days.push(this.time * 1000); this.worth.push(e); this.dayEnd = (Math.floor(this.time / 86400) + 1) * 86400; } else this.worth[this.worth.length - 1] = e;
    if (this.trades.length && this.job.margin !== false && e < this.used()) { this.cuts++; for (const t of [...this.trades]) this.close(t, t.lot, this.exit(t), 'M'); }
  }

  // -------------------------------------------------------------------------------------------- orders
  id() { return String(++this.ids); }
  tell(kind, ...a) { this.events.push([kind, ...a]); }
  mark(m) { if (this.orders.some(o => o.m === m)) this.busy.add(m); else this.busy.delete(m); }
  place(o) { this.orders.push(o); this.busy.add(o.m); this.versions++; this.tell('orders', o.id, 'W', o.req); return o; }
  drop(o, status = 'C') { const k = this.orders.indexOf(o); if (k < 0) return; this.orders.splice(k, 1); this.mark(o.m); this.versions++; o.status = status; if (o.trade) o.trade[o.type === 'S' ? 'stop' : 'limit'] = null; this.tell('orders', o.id, status, o.req); }
  open(m, side, lot, price, src) {
    const t = { id: this.id(), m, side, lot, open: price, time: this.time, stop: null, limit: null, order: src.id, req: src.req, text: src.text, from: '' };
    this.trades.push(t);
    this.filled++;
    this.versions++;
    this.tell('trades', t.id, src.id, src.req);
    for (const [type, a] of [['S', src.stop], ['L', src.limit]]) if (a) this.guard(t, type, a, src.req, src.text);
    return t;
  }
  guard(t, type, a, req, text) {      // a stop or a limit of a trade
    const at = a.rate !== undefined ? a.rate : (a.peg === 'M' ? this.exit(t) : t.open) + a.pips * t.m.pip, now = this.exit(t), s = t.side;
    if (!Number.isFinite(at) || (type === 'S' ? s * (now - at) <= 0 : s * (at - now) <= 0)) { this.refuse(type === 'S' ? 'the stop is on the wrong side of the market' : 'the limit is on the wrong side of the market'); return null; }
    if (type === 'S' ? t.stop : t.limit) this.drop(type === 'S' ? t.stop : t.limit);
    const o = this.place({ id: this.id(), type, m: t.m, side: -s, lot: t.lot, rate: at, trade: t, req, text, trail: a.trail || 0, base: now, far: Math.abs(now - at), time: this.time });
    t[type === 'S' ? 'stop' : 'limit'] = o;
    return o;
  }
  close(t, lot, price, how, order) {
    const part = Math.min(lot, t.lot), gain = t.side * (price - t.open) * part * this.rate(t.m);
    this.balance += gain;
    this.rows.push([t.time, this.time, part, t.open, price, Math.round(gain * 1e6) / 1e6, t.m.name, t.side > 0 ? 'long' : 'short']);
    if (this.rows.length > 200000) throw Object.assign(new Error('more than 200000 trades'), { stops: true });
    this.closed.push({ ...t, lot: part, exit: price, end: this.time, gain, closeOrder: order ? order.id : this.id(), closeReq: order ? order.req : '', how });
    if (this.closed.length > 600) this.closed.splice(0, 200);
    this.versions++;
    this.tell('trades', t.id, order ? order.id : '', order ? order.req : '');
    if (part < t.lot) { t.lot -= part; for (const o of [t.stop, t.limit]) if (o) o.lot = t.lot; return; }
    this.trades.splice(this.trades.indexOf(t), 1);
    for (const o of [t.stop, t.limit]) if (o && this.orders.includes(o)) this.drop(o, o === order ? 'F' : 'C');
  }
  refuse(why) { this.refused[why] = (this.refused[why] || 0) + 1; }
  /** whether the way of the market to its new price passes the order, and the price it gets */
  reached(o, gap) {
    const up = o.side > 0 === (o.type === 'S' || o.type === 'SE'), now = o.side > 0 ? o.m.ask : o.m.bid, was = o.side > 0 ? o.m.wasAsk : o.m.wasBid;
    if (!(up ? now >= o.rate : now <= o.rate)) return NaN;
    return gap || !(up ? was < o.rate : was > o.rate) ? now : o.rate;
  }
  met(m, gap) {
    this.time = m.when;
    let hit = null;
    for (const o of this.orders) if (o.m === m) { const p = this.reached(o, gap); if (p === p) (hit ||= []).push([Math.abs(p - (o.side > 0 ? m.wasAsk : m.wasBid)), o, p]); }
    if (hit !== null) for (const [, o, p] of hit.length > 1 ? hit.sort((a, b) => a[0] - b[0]) : hit) if (this.orders.includes(o)) this.fill(o, p);
    for (const o of this.orders) if (o.trail && o.m === m) this.follow(o);
  }
  follow(o) {
    const s = o.side, now = s > 0 ? o.m.ask : o.m.bid, gone = -s * (now - o.base), step = o.trail === 1 ? 0 : o.trail * o.m.pip;
    if (gone <= 0 || gone < step) return;
    const by = step ? Math.floor(gone / step + 1e-9) * step : gone;
    o.base -= s * by; o.rate -= s * by;
    this.versions++;
  }
  fill(o, price) {
    if (o.trade) { this.close(o.trade, o.trade.lot, price, o.type, o); return; }
    this.drop(o, 'F');
    if (o.group) for (const x of [...this.orders]) if (x.group === o.group) this.drop(x);
    if (o.net) { for (const t of [...this.trades]) if (t.m === o.m && t.side === -o.side) this.close(t, t.lot, price, o.type, o); return; }
    if (!this.affords(o.m, o.lot)) { this.refuse('not enough usable margin'); return; }
    this.open(o.m, o.side, o.lot, price, o);
  }
  affords(m, lot) { return this.job.margin === false || this.equity() - this.used() >= this.margin(m) * lot / m.lot; }

  // -------------------------------------------------------------------------------------------- what a program sends
  send(cookie, map, owner) {
    const get = k => map.get(k), command = get('Command') || 'CreateOrder', req = String(5000000 + ++this.requests);
    const parts = command === 'CreateOCO' ? map.children : [map];
    if (command === 'CreateOCO' && !parts.length) return new Ret([false, 'an OCO needs orders']);
    if (command === 'CreateOrder' || command === 'CreateOCO') for (const p of parts) {
      for (const k of ['OrderType', 'OfferID', 'AcctID', 'BuySell']) if (p.get(k) === undefined || p.get(k) === '') return new Ret([false, `the field ${k} is not specified`]);
      if (this.market(p.get('OfferID')) === undefined) return new Ret([false, 'the offer is not found']);
    } else if (command !== 'EditOrder' && command !== 'DeleteOrder') return new Ret([false, `unknown command ${tostr(command)}`]);
    this.sent++;
    if (this.queue.length > 5000) throw Object.assign(new Error('more than 5000 orders at once'), { stops: true });
    this.queue.push({ cookie, command, maps: parts.map(p => new Map(p.map)), req, owner });
    return new Ret([true, parts.map((p, i) => i ? `${req}${i}` : req).join(',')]);
  }
  /** carries out what waits, then lets the programs hear of it; they may send more */
  work(hear) {
    for (let guard = 0; this.queue.length || this.events.length; guard++) {
      if (guard > 10000) throw Object.assign(new Error('the answers to its orders make the program send orders without an end'), { stops: true });
      const q = this.queue.shift();
      if (q !== undefined) {
        const say = [];
        q.maps.forEach((p, i) => { let ok = true, text; try { text = this.carry(q.command, p, i ? `${q.req}${i}` : q.req, q.maps.length > 1 ? q.req : null); } catch (e) { if (!(e instanceof LuaError)) throw e; ok = false; text = e.value; this.refuse(text); } say.push([ok, text]); });
        for (const [ok, text] of say) hear(q.owner, q.cookie, ok, text);
      }
      const events = this.events;
      this.events = [];
      for (const e of events) hear(null, ...e);
    }
  }
  carry(command, p, req, group) {
    const get = k => p.get(k), num = k => { const x = get(k); return x === undefined ? undefined : typeof x === 'number' ? x : Number(x); }, text = get('CustomID') || get('QTXT') || '';
    if (command === 'DeleteOrder') { const o = this.orders.find(x => x.id === tostr(get('OrderID'))) || wrong('the order is not found'); this.drop(o); return ''; }
    if (command === 'EditOrder') return this.edit(p, num);
    const type = get('OrderType'), m = this.market(get('OfferID')), side = get('BuySell') === 'B' ? 1 : -1, net = flag(get('NetQtyFlag')), now = side > 0 ? m.ask : m.bid, order = { id: this.id(), req, text };
    if (!(now > 0)) wrong('there is no price for the instrument');
    let lot = Math.floor((num('Quantity') || 0) / m.lot + 1e-9) * m.lot;
    const attached = k => num('Rate' + k) !== undefined ? { rate: num('Rate' + k) } : num('PegPriceOffsetPips' + k) !== undefined ? { pips: num('PegPriceOffsetPips' + k), peg: get('PegType' + k) } : null;
    const stop = attached('Stop'), limit = attached('Limit');
    if (stop) stop.trail = num('TrailStepStop') || 0;
    switch (type) {
      case 'OM': case 'O': case 'OR': case 'MARKET': {
        if (!(lot > 0)) wrong('the amount of the order is less than a lot');
        if (!this.affords(m, lot)) wrong('not enough usable margin');
        this.open(m, side, lot, now, { ...order, stop, limit });
        return order.id;
      }
      case 'CM': case 'C': case 'CR': {
        if (net) { let any = false; for (const t of [...this.trades]) if (t.m === m && t.side === -side) { any = true; this.close(t, t.lot, now, 'C', order); } if (!any) wrong('there is nothing to close'); return order.id; }
        const t = this.trades.find(x => x.id === tostr(get('TradeID'))) || wrong('the trade is not found');
        if (t.side === side) wrong('the direction of the closing order is that of the trade');
        this.close(t, lot > 0 ? lot : t.lot, this.exit(t), 'C', order);
        return order.id;
      }
      case 'SE': case 'LE': case 'RE': case 'STE': case 'LTE': {
        const back = type === 'LE' || type === 'LTE', rate = num('Rate') !== undefined ? num('Rate') : num('PegPriceOffsetPips') !== undefined ? now + num('PegPriceOffsetPips') * m.pip : NaN;
        if (!Number.isFinite(rate)) wrong('the rate of the order is not specified');
        if (!net && !(lot > 0)) wrong('the amount of the order is less than a lot');
        if (net && !this.trades.some(t => t.m === m && t.side === -side)) wrong('there is no position for a net order');
        if (back ? side * (now - rate) <= 0 : side * (rate - now) <= 0) wrong('the rate of the entry order is on the wrong side of the market');
        this.place({ ...order, type: back ? 'LE' : 'SE', m, side, lot, rate, net, stop, limit, group, trade: null, trail: num('TrailUpdatePips') || num('TrailStepStop') && net && num('TrailStepStop') || 0, base: now, time: this.time });
        return order.id;
      }
      case 'S': case 'L': {
        const t = this.trades.find(x => x.id === tostr(get('TradeID')));
        const a = { rate: num('Rate'), pips: num('PegPriceOffsetPips'), peg: get('PegType'), trail: type === 'S' ? num('TrailUpdatePips') || num('TrailStepStop') || 0 : 0 };
        if (a.rate === undefined && a.pips === undefined) wrong('the rate of the order is not specified');
        if (t === undefined) { const e = this.orders.find(x => x.id === tostr(get('TradeID')) && !x.trade) || wrong('the trade is not found'); e[type === 'S' ? 'stop' : 'limit'] = a; return order.id; }
        const o = this.guard(t, type, a, req, text) || wrong('the rate of the order is on the wrong side of the market');
        return o.id;
      }
      default: return wrong(`unknown type of order ${tostr(type)}`);
    }
  }
  edit(p, num) {
    const o = this.orders.find(x => x.id === tostr(p.get('OrderID'))) || wrong('the order is not found'), t = o.trade, now = o.side > 0 ? o.m.ask : o.m.bid;
    let rate = num('Rate');
    if (rate === undefined && num('PegPriceOffsetPips') !== undefined) rate = (p.get('PegType') === 'O' && t ? t.open : now) + num('PegPriceOffsetPips') * o.m.pip;
    if (rate !== undefined) {
      const up = o.side > 0 === (o.type === 'S' || o.type === 'SE');
      if (!Number.isFinite(rate) || (up ? rate <= now : rate >= now)) wrong('the rate of the order is on the wrong side of the market');
      o.rate = rate;
    }
    const q = num('Quantity');
    if (q > 0 && !t) o.lot = Math.floor(q / o.m.lot + 1e-9) * o.m.lot;
    const trail = num('TrailUpdatePips') !== undefined ? num('TrailUpdatePips') : num('TrailStepStop');
    if (trail !== undefined) o.trail = trail;
    o.base = now;
    this.versions++;
    this.tell('orders', o.id, 'W', o.req);
    return '';
  }
}

// ------------------------------------------------------------------------------------------------ the tables a program reads
const est = t => S.ole(t + S.newYork(t));
const side = s => s > 0 ? 'B' : 'S';
const pegged = a => a ? a.rate !== undefined ? 1 : a.peg === 'M' ? 3 : 2 : 0;
const TRADE = {
  TradeID: t => t.id, AccountID: (t, b) => b.name, AccountName: (t, b) => b.name, OfferID: t => t.m.id, Instrument: t => t.m.instrument, Lot: t => t.lot, AmountK: t => t.lot / 1000, BS: t => side(t.side), Open: t => t.open, Close: (t, b, at) => at,
  Stop: t => t.stop ? t.stop.rate : 0, Limit: t => t.limit ? t.limit.rate : 0, PL: (t, b, at) => t.side * (at - t.open) / t.m.pip, GrossPL: (t, b, at) => b.gain(t, at), Com: () => 0, Int: () => 0, Time: t => est(t.time), IsBuy: t => t.side > 0, Kind: () => '32', QuoteID: () => '',
  OpenOrderID: t => t.order, OpenOrderReqID: t => t.req, QTXT: t => t.text, StopOrderID: t => t.stop ? t.stop.id : '', LimitOrderID: t => t.limit ? t.limit.id : '', TradeIDOrigin: t => t.from, UsedMargin: (t, b) => b.margin(t.m) * t.lot / t.m.lot,
};
const CLOSED = {
  ...TRADE, Close: t => t.exit, PL: t => t.side * (t.exit - t.open) / t.m.pip, GrossPL: t => t.gain, NetPL: t => t.gain, OpenTime: t => est(t.time), CloseTime: t => est(t.end), CloseOrderID: t => t.closeOrder, CloseOrderReqID: t => t.closeReq, OQTXT: t => t.text, CQTXT: () => '', Stop: () => 0, Limit: () => 0, OpenQuoteID: () => '', CloseQuoteID: () => '', TradeIDRemain: () => '',
};
const ORDER = {
  OrderID: o => o.id, RequestID: o => o.req, AccountID: (o, b) => b.name, AccountName: (o, b) => b.name, OfferID: o => o.m.id, Instrument: o => o.m.instrument, TradeID: o => o.trade ? o.trade.id : '', NetQuantity: o => !!o.net, BS: o => side(o.side), Stage: o => o.trade || o.net ? 'C' : 'O', Side: o => o.side > 0 === (o.type === 'S' || o.type === 'SE') ? 1 : -1, Type: o => o.type,
  FixStatus: o => o.status || 'W', Lot: o => o.lot, AmountK: o => o.lot / 1000, Rate: o => o.rate, Stop: o => o.stop && o.stop.rate || 0, Limit: o => o.limit && o.limit.rate || 0, Time: o => est(o.time), IsBuy: o => o.side > 0, IsConditionalOrder: () => true, IsEntryOrder: o => !o.trade, Lifetime: () => 0, AtMarket: () => 0, TrlMinMove: o => o.trail, TrlRate: o => o.trail ? o.rate : 0, Distance: o => Math.round(Math.abs(o.base - o.rate) / o.m.pip),
  GTC: () => 'GTC', Kind: () => '32', QTXT: o => o.text, StopOrderID: () => '', LimitOrderID: () => '', TypeSL: () => 1, TypeStop: o => pegged(o.stop), TypeLimit: o => pegged(o.limit), ContingencyID: o => o.group || '', ContingencyType: o => o.group ? 1 : 0, PrimaryOrderId: () => '', PrimaryID: () => '', WorkingIndicator: () => true, OCOBulkID: o => o.group || '',
};
const OFFER = {
  OfferID: m => m.id, Instrument: m => m.instrument, InstrumentType: m => m.fx ? 1 : m.name[0] === 'X' ? 5 : 2, Bid: m => m.load().bid, Ask: m => m.load().ask, Hi: m => m.load().day.hi, Low: m => m.day.lo, High: m => m.load().day.hi, IntrS: () => 0, IntrB: () => 0, ContractCurrency: m => m.fx ? m.name.slice(0, 3) : 'USD', ContractSize: () => 1, Digits: m => m.digits, PointSize: m => m.pip, DefaultSortOrder: m => +m.id,
  PipCost: (m, b) => m.pip * m.lot * b.rate(m), MMR: (m, b) => b.margin(m.load()), Time: m => est(m.load().when), BidChangeDirection: () => 0, AskChangeDirection: () => 0, HiChangeDirection: () => 0, LowChangeDirection: () => 0, QuoteID: () => '1', BidID: () => '1', AskID: () => '1', BidTradable: () => 'T', AskTradable: () => 'T', SubscriptionStatus: () => 'T', Volume: () => 0, TradingStatus: () => 'O', ContractMultiplier: () => 1,
};
const ACCOUNT = {
  AccountID: a => a.name, AccountName: a => a.name, Balance: a => a.balance, Equity: a => a.equity(), DayPL: a => { const d = S.utcOf(S.candle('D1', a.time + S.newYork(a.time))[0]); let x = a.floating(); for (let i = a.closed.length - 1; i >= 0 && a.closed[i].end >= d; i--) x += a.closed[i].gain; return x; }, UsedMargin: a => a.used(), UsableMargin: a => a.equity() - a.used(), GrossPL: a => a.floating(),
  Kind: () => '32', MarginCall: () => 'N', IsUnderMarginCall: () => false, Hedging: () => 'Y', AmountLimit: () => 0, BaseUnitSize: () => 1000, NonTrdEquity: () => 0, M2MEquity: a => a.balance, UsableMarginPercentage: a => 100 * (a.equity() - a.used()) / a.equity(),
};
const SUMMARY = {
  OfferID: x => x.m.id, Instrument: x => x.m.instrument, BuyNetPL: x => x.sum(1, 'gain'), SellNetPL: x => x.sum(-1, 'gain'), GrossPL: x => x.sum(0, 'gain'), NetPL: x => x.sum(0, 'gain'), Amount: x => (x.sum(1, 'lot') - x.sum(-1, 'lot')) / 1000, BuyAmountK: x => x.sum(1, 'lot') / 1000, SellAmountK: x => x.sum(-1, 'lot') / 1000, DefaultSortOrder: x => +x.m.id,
  BuyAvgOpen: x => x.mean(1), SellAvgOpen: x => x.mean(-1),
};
for (const names of [TRADE, CLOSED, ORDER, OFFER, ACCOUNT, SUMMARY]) Object.setPrototypeOf(names, null);
const TABLES = {
  trades: table(TRADE, b => b.trades), 'closed trades': table(CLOSED, b => b.closed), orders: table(ORDER, b => b.orders), offers: table(OFFER, b => [...b.markets.values()]), accounts: table(ACCOUNT, b => [b]), messages: table({}, () => []),
  summary: table(SUMMARY, b => [...new Set(b.trades.map(t => t.m))].map(m => ({ m, sum: (s, k) => b.trades.reduce((x, t) => t.m === m && (!s || t.side === s) ? x + (k === 'lot' ? t.lot : b.gain(t, b.exit(t))) : x, 0), mean: s => { let a = 0, n = 0; for (const t of b.trades) if (t.m === m && t.side === s) { a += t.open * t.lot; n += t.lot; } return n ? a / n : 0; } }))),
};

class Row extends Host {      // a row as it was when it was read
  constructor(names, of, book) { super(); this.kind = 'tradingtable_row'; this.names = names; this.of = of; this.book = book; this.fresh(); }
  fresh() { this.at = this.names === TRADE ? this.book.exit(this.of) : 0; }
  get(k) { const f = this.names[k]; if (f === undefined) return undefined; const v = f(this.of, this.book, this.at); return v === null ? undefined : v; }
}
Row.prototype.L = { __proto__: null, cell: (r, k) => r.get(k), refresh: r => { r.fresh(); return true; } };
class Enum extends Host { constructor(names, list, book) { super(); this.kind = 'tradingtable_enum'; this.names = names; this.list = list; this.book = book; this.i = 0; } }
Enum.prototype.L = { __proto__: null, next: e => e.i < e.list.length ? new Row(e.names, e.list[e.i++], e.book) : undefined, reset: e => { e.i = 0; } };
class Table extends Host {
  constructor(name, book) { super(); this.kind = 'tradingtable'; const t = TABLES[name]; this.names = t.names; this.make = t.make; this.book = book; }
  pick(k, v) {
    if (this.names === OFFER) { const m = this.book.market(v); return m === undefined || k !== 'Instrument' && k !== 'OfferID' ? [] : [m]; }
    const f = this.names[k] || wrong(`the table has no column ${tostr(k)}`), s = tostr(v);
    return this.make(this.book).filter(x => tostr(f(x, this.book, 0)) === s);
  }
}
Table.prototype.L = {
  __proto__: null, enumerator: t => new Enum(t.names, [...t.make(t.book)], t.book), findAll: (t, k, v) => new Enum(t.names, t.pick(k, v), t.book), find: (t, k, v) => { const x = t.pick(k, v); return x.length ? new Row(t.names, x[0], t.book) : undefined; }, version: t => t.book.versions, size: t => t.make(t.book).length,
};
const open = (name, book) => { const k = tostr(name).toLowerCase(); return Object.hasOwn(TABLES, k) ? new Table(k, book) : undefined; };

module.exports = { Account, Market, open };
