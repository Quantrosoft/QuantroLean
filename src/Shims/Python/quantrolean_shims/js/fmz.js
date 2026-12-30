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
// The functions a strategy of the FMZ platform (formerly BotVS) finds, after the platform's public API documentation: exchange,
// exchanges, TA, talib, Sleep, _C, _G, _N, _D, _Cross, Log..., Chart. The program is one endless loop with Sleep() in it; here
// the time that passes in Sleep() is that of the minute bars.
//
// [SLEEP-A-BAR] a Sleep() lasts at least one step (job.grain, a minute): between two bars nothing changes. A program that asks
// the exchange 2000 times without sleeping is taken a step further too; after the first time, as soon as its round of questions
// starts again.
// [RESTING-ORDERS] an order at or through the last price, or with the price -1, trades at once at the last price. Another one
// rests until a later minute trades beyond its price. No costs, no spread: Buy and Sell of a ticker are one tick apart.
// [CONTRACTS] on a futures exchange SetDirection() decides what Buy and Sell mean; the amount is coins on Futures_Binance and
// contracts of 100 USD (BTC) or 10 USD elsewhere.
// [BY-SYMBOL] a function given a pair ("ETH_USDT", "ETH_USDT.swap") answers for that market and leaves the exchange on its own; null for
// a pair that is not here. A program that orders by pair or reads GetMarkets() has contracts margined in USDT there: CtVal coins each, a
// power of ten (0.01 BTC, 0.1 ETH), and the names of its futures end in the contract.
// [WITH-STOCK] a spot account starts with money only; a program that trades nothing gets half of it in the coin and a second run.

const fs = require('fs');
const vm = require('vm');
const TA = require('./ta.js');
const used = require('./used.js');
const { moment, lodash } = require('./small.js');

const MONEY = 1e6, PERIODS = { M1: 60, M3: 180, M5: 300, M15: 900, M30: 1800, H1: 3600, H2: 7200, H4: 14400, H6: 21600, H12: 43200, D1: 86400, D3: 259200, W1: 604800 };
const flat = x => Array.from(x, v => Number.isNaN(v) ? null : v);

// -- the clock and the minutes of a market
class Market {
  constructor(bars) { Object.assign(this, { symbol: bars.market, t: bars.time, o: bars.open, h: bars.high, l: bars.low, c: bars.close, v: bars.volume, k: 0, sets: {} }); this.contract = 10 ** (2 - Math.floor(Math.log10(this.c[0]))); this.tick = Math.max(10 ** (Math.floor(Math.log10(this.c[0])) - 5), 1e-8); }
  last() { return this.c[this.k]; }
  set(period) {      // the bars of a period: finished ones as objects, the running one from its minutes
    if (this.sets[period]) return this.sets[period];
    const ms = period * 1000, all = [], first = [];
    let cur = null, id = -1;
    for (let i = 0; i < this.t.length; i++) {
      const j = Math.floor(this.t[i] / ms);
      if (j !== id) { id = j; cur = { Time: j * ms, Open: this.o[i], High: this.h[i], Low: this.l[i], Close: this.c[i], Volume: this.v[i], OpenInterest: 0 }; all.push(cur); first.push(i); } else { if (this.h[i] > cur.High) cur.High = this.h[i]; if (this.l[i] < cur.Low) cur.Low = this.l[i]; cur.Close = this.c[i]; cur.Volume += this.v[i]; }
    }
    return this.sets[period] = { all, first, j: 0, i: -1, run: null };
  }
  records(period, limit) {
    const s = this.set(period);
    while (s.j + 1 < s.first.length && s.first[s.j + 1] <= this.k) { s.j++; s.run = null; }
    if (!s.run) { s.i = s.first[s.j]; s.run = { Time: s.all[s.j].Time, Open: this.o[s.i], High: this.h[s.i], Low: this.l[s.i], Close: this.c[s.i], Volume: this.v[s.i], OpenInterest: 0 }; }
    for (const r = s.run; s.i < this.k;) { s.i++; if (this.h[s.i] > r.High) r.High = this.h[s.i]; if (this.l[s.i] < r.Low) r.Low = this.l[s.i]; r.Close = this.c[s.i]; r.Volume += this.v[s.i]; }
    const out = s.all.slice(Math.max(0, s.j - limit + 1), s.j);
    out.push(Object.assign({}, s.run));
    return out;
  }
}

const pair = symbol => symbol.replace(/(USD|USDT|EUR|JPY|GBP)$/, '_USDT').replace(/^([^_]+)$/, '$1_USDT');

class Exchange {
  constructor(sim, name, index, stock) {
    this.sim = sim; this.name = name; this.index = index; this.futures = name.startsWith('Futures_'); this.coins = name === 'Futures_Binance' || name === 'Futures_CTP';
    this.period = sim.job.period || 3600; this.direction = 'buy'; this.contract = this.futures ? 'swap' : ''; this.margin = 10; this.barLimit = 500; this.rate = 1; this.orders = new Map(); this.books = {};
    this.cash = MONEY; this.start = stock; this.use(index);
    const api = this.api = {};
    for (const k of ['GetName', 'GetLabel', 'GetCurrency', 'GetBaseCurrency', 'GetQuoteCurrency', 'GetTicker', 'GetTickers', 'GetDepth', 'GetTrades', 'GetRecords', 'GetAccount', 'GetAssets', 'GetPosition', 'GetPositions', 'GetOrder', 'GetOrders', 'GetHistoryOrders', 'CancelOrder', 'Buy', 'Sell', 'CreateOrder', 'SetDirection', 'SetContractType', 'GetContractType', 'SetMarginLevel', 'SetCurrency', 'SetPrecision', 'SetRate', 'GetRate', 'GetUSDCNY', 'SetBase', 'GetBase', 'SetTimeout', 'SetProxy', 'SetMaxBarLen', 'GetMinStock', 'GetMinPrice', 'GetFee', 'GetFundings', 'GetMarkets', 'GetPeriod', 'GetRawJSON', 'GetRecordsRaw', 'IO', 'Go', 'Log', 'EncodeParams'])
      api[k] = (...a) => { this.sim.asked(k); return this[k] ? this[k](...a) : null; };
  }
  use(i) { this.m = this.sim.market(i); this.b = this.books[this.m.symbol] ||= { long: [0, 0], short: [0, 0], stock: this.futures ? 0 : (this.start && Object.keys(this.books).length === 0 ? this.start / this.m.last() : 0) }; if (this.start && !this.took && !this.futures) { this.cash -= this.start; this.took = true; } }
  value(price, m = this.m) { return this.coins ? 1 : this.linear ? m.contract : (m.symbol.startsWith('BTC') ? 100 : 10) / price; }      // units of one contract
  code(m = this.m) { return pair(m.symbol) + (this.futures ? '.' + (this.contract || 'swap') : ''); }
  at(symbol, f) {      // [BY-SYMBOL]
    if (typeof symbol !== 'string' || !symbol.includes('_')) return f();
    const i = this.sim.find(symbol.split('_')[0]), m = this.m, b = this.b;
    if (i === undefined) { this.sim.foreign.add(symbol); return symbol.split('_')[0] === this.meant ? f() : null; }
    this.use(i);
    try { return f(); } finally { this.m = m; this.b = b; }
  }
  GetName() { return this.name; } GetLabel() { return this.name + (this.index ? this.index + 1 : ''); }
  GetCurrency() { return pair(this.m.symbol); } GetBaseCurrency() { return this.GetCurrency().split('_')[0]; } GetQuoteCurrency() { return 'USDT'; }
  GetTicker(symbol) { return this.at(symbol, () => this.ticker()); }
  ticker() { const m = this.m, p = m.last(), k = m.k; return { Info: {}, High: m.h[k], Low: m.l[k], Sell: p + m.tick, Buy: p - m.tick, Last: p, Open: m.o[k], Volume: m.v[k], OpenInterest: 0, Time: this.sim.now, Symbol: this.code() }; }
  GetTickers() { return this.sim.job.symbols.map(s => this.GetTicker(pair(s))); }
  GetMarkets() {
    if (this.futures) this.linear = true;
    return Object.fromEntries(this.sim.job.symbols.map((s, i) => {
      const m = this.sim.market(i), places = Math.max(Math.floor(Math.log10(m.c[0])) - 1, 0), size = this.futures && !this.coins ? 0.01 : 10 ** -places, base = pair(s).split('_')[0];
      return [this.code(m), { Symbol: pair(s).replace('_', ''), BaseAsset: base, QuoteAsset: 'USDT', TickSize: m.tick, AmountSize: size, PricePrecision: Math.max(-Math.round(Math.log10(m.tick)), 0), AmountPrecision: Math.max(-Math.round(Math.log10(size)), 0),
        MinQty: size, MaxQty: 1e6, MinNotional: 5, MaxNotional: 1e9, CtVal: this.futures ? this.value(1, m) : 1, CtValCcy: base, Info: {} }];
    }));
  }
  GetDepth(symbol) { return this.at(symbol, () => this.depth()); }
  depth() { const p = this.m.last(), d = this.m.tick, side = s => Array.from({ length: 20 }, (q, i) => ({ Price: p + s * d * (i + 1), Amount: 5 + (i * 7) % 11 })); return { Info: {}, Asks: side(1), Bids: side(-1), Time: this.sim.now }; }
  GetTrades(symbol) { return this.at(symbol, () => this.trades()); }
  trades() { const m = this.m, k = m.k, up = m.c[k] >= m.o[k]; return [m.o[k], up ? m.l[k] : m.h[k], up ? m.h[k] : m.l[k], m.c[k]].map((p, i, l) => ({ Id: k * 4 + i, Time: m.t[k] + i * 15000, Price: p, Amount: m.v[k] / 4 || 1, Type: i && p < l[i - 1] ? 1 : 0 })); }
  GetRecords(a, b, c) { if (typeof a === 'string') return this.at(a, () => this.GetRecords(b, c)); const p = Number(a) > 0 ? Number(a) : this.period; return this.m.records(p < 60 ? 60 : p, Number(b) > 0 ? Number(b) : this.barLimit); }
  frozen(side) { let s = 0; for (const o of this.orders.values()) if (o.Status === 0 && o.Type === side && !this.futures) s += side === 0 ? o.Price * o.units : o.units; return s; }
  upnl() { let s = 0; if (this.futures) for (const [sym, b] of Object.entries(this.books)) { const p = this.sim.price(sym); s += b.long[0] * (p - b.long[1]) - b.short[0] * (p - b.short[1]); } return s; }
  GetAccount() {
    const p = this.m.last(), u = this.upnl();
    if (this.futures) { const used = Object.entries(this.books).reduce((s, [sym, b]) => s + (b.long[0] + b.short[0]) * this.sim.price(sym) / this.margin, 0); return { Info: { totalWalletBalance: this.cash, totalMarginBalance: this.cash + u, availableBalance: this.cash - used, totalUnrealizedProfit: u }, Balance: this.cash - used, FrozenBalance: used, Stocks: (this.cash - used) / p, FrozenStocks: used / p, Equity: this.cash + u, UPnL: u }; }
    const fb = this.frozen(0), fs_ = this.frozen(1);
    return { Info: {}, Balance: this.cash - fb, FrozenBalance: fb, Stocks: this.b.stock - fs_, FrozenStocks: fs_, Equity: this.cash + this.b.stock * p, UPnL: 0 };
  }
  GetAssets() { const a = this.GetAccount(); return [{ Currency: 'USDT', Amount: a.Balance, FrozenAmount: a.FrozenBalance }, { Currency: this.GetBaseCurrency(), Amount: a.Stocks, FrozenAmount: a.FrozenStocks }]; }
  GetPosition(symbol) { return this.futures ? this.at(symbol, () => this.position(this.m, this.b)) : null; }
  position(m, b) {
    const out = [], p = m.last();
    [['long', 0, 1], ['short', 1, -1]].forEach(([k, type, s]) => { const [u, px] = b[k]; if (u > 1e-12) { const n = this.coins ? u : Math.round(u / this.value(px, m) * 1e6) / 1e6; out.push({ Info: {}, MarginLevel: this.margin, Amount: n, FrozenAmount: 0, CanCover: n, Price: px, Profit: s * u * (p - px), Type: type, ContractType: this.contract, Margin: u * px / this.margin, Symbol: this.code(m) }); } });
    return out;
  }
  GetPositions(symbol) {      // without a pair: those of every market
    if (!this.futures) return [];
    if (symbol) return this.GetPosition(symbol) || [];
    return Object.entries(this.books).flatMap(([s, b]) => this.position(this.sim.markets.find(m => m && m.symbol === s), b));
  }
  view(o) { return o ? { Info: {}, Id: o.Id, Price: o.Price, Amount: o.Amount, DealAmount: o.DealAmount, AvgPrice: o.AvgPrice, Status: o.Status, Type: o.Type, Offset: o.Offset, ContractType: this.contract, Time: o.Time, Symbol: this.code(o.m) } : null; }
  GetOrder(id) { return this.view(this.orders.get(Number(id))); }
  GetOrders(symbol) { return this.at(symbol, () => [...this.orders.values()].filter(o => o.Status === 0 && (!symbol || o.m === this.m)).map(o => this.view(o))) || []; }
  GetHistoryOrders() { return [...this.orders.values()].slice(-50).map(o => this.view(o)); }
  CancelOrder(id) { const o = this.orders.get(Number(id && id.Id !== undefined ? id.Id : id)); if (!o || o.Status !== 0) return false; o.Status = 2; this.sim.resting.delete(o); return true; }
  SetDirection(d) { this.direction = String(d); return true; } SetContractType(c) { this.contract = String(c); return { InstrumentID: this.contract, InstrumentName: this.contract, VolumeMultiple: 1, PriceTick: this.m.tick, MaxLimitOrderVolume: 1e6, LongMarginRatio: 0.1, IsTrading: 1, ExpireDate: '20991231' }; } GetContractType() { return this.contract; }
  SetMarginLevel(a, b) { this.margin = Number(b === undefined ? a : b) || 10; return true; } SetPrecision() { return true; } SetRate(r) { return r === undefined ? 1 : this.rate; } GetRate() { return 1; } GetUSDCNY() { return 7; } SetBase() { return ''; } GetBase() { return ''; } SetTimeout() {} SetProxy() {}
  SetMaxBarLen(n) { this.barLimit = Math.min(Number(n) || 500, 5000); return true; } GetMinStock() { return 0.0001; } GetMinPrice() { return this.m.tick; } GetFee() { return { Buy: 0, Sell: 0 }; } GetFundings() { return []; } GetPeriod() { return this.period; } GetRawJSON() { return '{}'; } Log() { return 1; } EncodeParams(x) { return Object.entries(x || {}).map(p => p.join('=')).join('&'); }
  SetCurrency(c) { const i = this.sim.find(String(c).split(/[_/.-]/)[0]); if (i !== undefined) this.use(i); else { this.sim.foreign.add(String(c)); this.meant = String(c).split(/[_/.-]/)[0]; } return true; }      // meant: the pair that is not here and for which this market stands
  IO(what, x) { if (what === 'currency') return x === undefined ? this.GetCurrency() : this.SetCurrency(x); return what === 'api' ? {} : true; }
  Go(name, ...a) { const v = this.api[name] ? this.api[name](...a) : null; return { wait: () => v, Wait: () => v }; }
  Buy(price, amount) { return this.place(0, price, amount); } Sell(price, amount) { return this.place(1, price, amount); }
  CreateOrder(symbol, side, price, amount) {
    const before = this.direction;
    if (this.futures) { this.direction = side; this.linear = true; }
    try { return this.at(symbol, () => this.place(/^(buy|closesell)/.test(side) ? 0 : 1, price, amount)); } finally { this.direction = before; }
  }
  place(type, price, amount) {
    if (amount === undefined) { amount = price; price = -1; }
    price = Number(price); amount = Number(amount);
    const last = this.m.last(), market = !(price > 0);
    if (!(amount > 0) || !Number.isFinite(amount)) return this.sim.refuse(`amount ${amount}`);
    let offset = 0;
    if (this.futures) {
      const d = this.direction.replace(/_today|_yesterday/, '');
      if (type === 0 && d !== 'buy' && d !== 'closesell' || type === 1 && d !== 'sell' && d !== 'closebuy') return this.sim.refuse(`direction ${d}`);
      offset = d.startsWith('close') ? 1 : 0;
    }
    const at = market ? last : price;
    const units = this.futures ? amount * this.value(at) : market && type === 0 ? amount / last : amount;
    if (this.futures && offset) { const held = this.b[type === 0 ? 'short' : 'long'][0]; if (units > held * (1 + 1e-6)) return this.sim.refuse('more than the position'); }
    if (this.futures && !offset && units * at / this.margin > this.GetAccount().Balance) return this.sim.refuse('margin');
    if (!this.futures && (type === 0 ? units * at > this.cash - this.frozen(0) + 1e-9 : units > this.b.stock - this.frozen(1) + 1e-9)) return this.sim.refuse(type === 0 ? 'money' : 'stock');
    const o = { Id: this.sim.ids++, Price: market ? 0 : price, Amount: amount, DealAmount: 0, AvgPrice: 0, Status: 0, Type: type, Offset: offset, Time: this.sim.now, units, ex: this, m: this.m, b: this.b };
    this.orders.set(o.Id, o);
    if (this.orders.size > 5000) for (const [id, q] of this.orders) { if (q.Status !== 0) this.orders.delete(id); if (this.orders.size <= 4000) break; }
    if (market || (type === 0 ? price >= last : price <= last)) this.fill(o, last, this.sim.now); else this.sim.resting.add(o);
    return o.Id;
  }
  fill(o, price, time) {
    const side = o.Type === 0 ? 1 : -1, b = o.b;
    let u = o.units;
    if (!this.futures) { this.cash -= side * u * price; b.stock += side * u; } else if (o.Offset) { const p = b[o.Type === 0 ? 'short' : 'long']; u = Math.min(u, p[0]); this.cash += -side * u * (price - p[1]); p[0] -= u; if (p[0] < 1e-9) p[0] = 0; } else { const p = b[o.Type === 0 ? 'long' : 'short']; p[1] = (p[0] * p[1] + u * price) / (p[0] + u); p[0] += u; }
    o.Status = 1; o.DealAmount = o.Amount; o.AvgPrice = price;
    this.sim.resting.delete(o);
    if (u > 0) this.sim.fills.push([time, o.m.symbol, side * u, price]);
  }
}

class Simulation {
  constructor(host, charts, stock) {
    this.job = host.job; this.host = host; this.charts = charts; this.markets = []; this.resting = new Set(); this.fills = []; this.ids = 1; this.calls = 0; this.trail = []; this.round = 0; this.steps = 0; this.refused = {}; this.foreign = new Set(); this.lines = []; this.store = {}; this.grain = (host.job.grain || 60) * 1000;
    const main = this.market(0);
    this.end = main.t[main.t.length - 1] + 60000; this.now = main.t[0] + 60000;
    const lead = main.t[0] + (host.job.leadDays || 0) * 864e5;      // what a program may look back on at its first moment
    this.exchanges = host.job.names.map((n, i) => new Exchange(this, n, Math.min(i, charts.length - 1), stock));
    this.pass(Math.max(lead - this.now, 0));
    this.first = this.now; host.now = this.now;
  }
  market(i) { if (!this.markets[i]) { this.markets[i] = new Market(this.charts[i]()); if (this.now) this.follow(this.markets[i], this.now); } return this.markets[i]; }
  find(coin) { const c = { PAXG: 'XAU', XAUT: 'XAU', XBT: 'BTC' }[coin.toUpperCase()] || coin.toUpperCase(), k = this.job.symbols.findIndex(s => s.startsWith(c)); return k < 0 ? undefined : k; }      // the coins that stand for an ounce of gold
  price(symbol) { return this.markets.find(m => m && m.symbol === symbol).last(); }
  refuse(why) { this.refused[why.split(' ')[0]] = (this.refused[why.split(' ')[0]] || 0) + 1; return null; }
  asked(what) {
    if (this.round) { if (++this.calls > this.round) this.sleep(0); return; }
    this.trail[this.calls++] = what;
    if (this.calls < 2000) return;
    const q = this.trail, same = p => { for (let i = 1000; i < 2000; i++) if (q[i] !== q[i - p]) return false; return true; };
    for (let p = 1; p <= 500 && !this.round; p++) if (same(p)) this.round = p;
    this.sleep(0);
  }
  follow(m, now) { const t = m.t; let k = m.k; if (now - t[k] > 36e5) { let a = k, b = t.length - 1; while (a < b) { const q = (a + b + 1) >> 1; if (t[q] + 60000 <= now) a = q; else b = q - 1; } k = a; } while (k + 1 < t.length && t[k + 1] + 60000 <= now) k++; m.k = k; }
  pass(ms) {
    const to = Math.min(this.now + ms, this.end);
    if (this.resting.size) {      // [RESTING-ORDERS] minute by minute
      const from = this.now;
      for (const o of [...this.resting]) {
        const m = o.m;
        for (let k = m.k + 1; k < m.t.length && m.t[k] + 60000 <= to; k++) if (m.t[k] >= from - 60000 && (o.Type === 0 ? m.l[k] < o.Price : m.h[k] > o.Price)) { o.ex.fill(o, o.Type === 0 ? Math.min(o.Price, m.o[k]) : Math.max(o.Price, m.o[k]), m.t[k] + 60000); break; }
      }
    }
    this.now = to;
    for (const m of this.markets) if (m) this.follow(m, to);
  }
  sleep(ms) {
    this.calls = 0; this.steps++;
    this.pass(Math.max(Number(ms) || 0, this.grain));
    this.host.now = this.now;
    if (this.now >= this.end) this.done('end');
    if ((this.steps & 63) === 0 && used() > this.deadline) this.host.finish(Object.assign(this.report('time limit'), { limit: this.now }));
  }
  done(why) { this.host.finish(this.report(why)); }
  report(why) { return { why, asked: this.host.asked, fills: this.fills, steps: this.steps, from: this.first, until: this.now, refused: this.refused, foreign: [...this.foreign], lines: this.lines, open: this.resting.size }; }
}

// -- TA and talib: arrays with null where there is no value yet
const columns = x => {
  if (x.length && typeof x[0] === 'object' && x[0] !== null) { const f = k => Float64Array.from(x, r => r[k]); return { open: f('Open'), high: f('High'), low: f('Low'), close: f('Close'), volume: f('Volume') }; }
  const c = Float64Array.from(x, v => v === null || v === undefined ? NaN : v);
  return { open: c, high: c, low: c, close: c, volume: c };
};
const extreme = better => (x, n, field) => {      // of the n bars before the running one
  if (x.length < 2) return NaN;
  const from = n ? Math.max(x.length - 1 - n, 0) : 0;
  let v;
  for (let i = x.length - 2; i >= from; i--) { const y = typeof x[i] === 'object' && x[i] !== null ? x[i][field || 'Close'] : x[i]; if (v === undefined || better(y, v)) v = y; }
  return v;
};
function kdj(x, n = 9, k = 3, d = 3) {
  const b = columns(x), hi = TA.highest(b.high, n), lo = TA.lowest(b.low, n), K = [], D = [], J = [];
  let p = 50, q = 50;
  for (let i = 0; i < x.length; i++) { if (Number.isNaN(hi[i])) { K.push(null); D.push(null); J.push(null); continue; } const r = hi[i] === lo[i] ? 50 : 100 * (b.close[i] - lo[i]) / (hi[i] - lo[i]); p = (p * (k - 1) + r) / k; q = (q * (d - 1) + p) / d; K.push(p); D.push(q); J.push(3 * p - 2 * q); }
  return [K, D, J];
}
const ta = {
  MA: (x, n = 9) => flat(TA.sma(columns(x).close, n)), EMA: (x, n = 9) => flat(TA.ema(columns(x).close, n)), RSI: (x, n = 14) => flat(TA.rsi(columns(x).close, n)), ATR: (x, n = 14) => { const b = columns(x); return flat(TA.atr(b.high, b.low, b.close, n)); },
  MACD: (x, f = 12, s = 26, g = 9) => TA.macd(columns(x).close, f, s, g).map(flat), BOLL: (x, n = 20, k = 2) => { const [l, m, u] = TA.bands(columns(x).close, n, k, k, 0); return [u, m, l].map(flat); }, KDJ: kdj, OBV: x => { const b = columns(x); return flat(TA.obv(b.close, b.volume)); },
  Highest: extreme((a, b) => a > b), Lowest: extreme((a, b) => a < b), CMF: (x, n = 20) => { const b = columns(x), f = b.close.map((c, i) => b.high[i] === b.low[i] ? 0 : (2 * c - b.high[i] - b.low[i]) / (b.high[i] - b.low[i]) * b.volume[i]), s = TA.sma(f, n), v = TA.sma(b.volume, n); return flat(s.map((a, i) => a / v[i])); },
  Alligator: (x, j = 13, t = 8, l = 5) => { const b = columns(x), m = b.high.map((h, i) => (h + b.low[i]) / 2); return [[j, 8], [t, 5], [l, 3]].map(([n, s]) => flat(TA.shift(TA.wilder(m, n), s))); },
};
const ORDER = { MACD: ['optInFastPeriod', 'optInSlowPeriod', 'optInSignalPeriod'], BBANDS: ['optInTimePeriod', 'optInNbDevUp', 'optInNbDevDn', 'optInMAType'], STOCH: ['optInFastK_Period', 'optInSlowK_Period', 'optInSlowK_MAType', 'optInSlowD_Period', 'optInSlowD_MAType'], STOCHF: ['optInFastK_Period', 'optInFastD_Period', 'optInFastD_MAType'], STOCHRSI: ['optInTimePeriod', 'optInFastK_Period', 'optInFastD_Period', 'optInFastD_MAType'], SAR: ['optInAcceleration', 'optInMaximum'], MA: ['optInTimePeriod', 'optInMAType'], APO: ['optInFastPeriod', 'optInSlowPeriod', 'optInMAType'], PPO: ['optInFastPeriod', 'optInSlowPeriod', 'optInMAType'], ADOSC: ['optInFastPeriod', 'optInSlowPeriod'], ULTOSC: ['optInTimePeriod1', 'optInTimePeriod2', 'optInTimePeriod3'] };
const talib = new Proxy({}, { get: (o, name) => typeof name !== 'string' ? undefined : (x, ...a) => {
  while (Array.isArray(a[0])) a.shift();
  const options = {}, names = ORDER[name.toUpperCase()] || ['optInTimePeriod'];
  a.forEach((v, i) => { if (names[i]) options[names[i]] = v; });
  const r = TA.named('talib', name, columns(x), options);
  if (!r) throw new Error(`talib.${name} is not known`);
  const v = Object.values(r).map(flat);
  return v.length === 1 ? v[0] : v;
} });

function cross(a, b) {      // bars since a crossed b: positive when it went above, negative below, 0 when never
  let k = 0;
  for (let i = Math.min(a.length, b.length) - 1, ia = a.length - 1, ib = b.length - 1; i >= 0; i--, ia--, ib--) {
    const x = a[ia], y = b[ib];
    if (x === null || y === null || typeof x !== 'number' || typeof y !== 'number') break;
    if (x < y) { if (k > 0) break; k--; } else if (x > y) { if (k < 0) break; k++; } else break;
  }
  return k;
}

// underscore's older names beside lodash's, and decimal.js as far as strategies go
const same = q => x => Object.keys(q).every(k => x && x[k] === q[k]);
const underscore = Object.assign(Object.create(null), lodash, { findWhere: (l, q) => Object.values(l || []).find(same(q)), where: (l, q) => Object.values(l || []).filter(same(q)), include: (l, x) => Object.values(l || []).includes(x), partition: (l, f) => [l.filter(x => f(x)), l.filter(x => !f(x))] });
class Decimal {
  constructor(x) { this.n = Number(x instanceof Decimal ? x.n : x); }
  toNumber() { return this.n; } valueOf() { return this.n; } toString() { return String(this.n); } toFixed(k) { return this.n.toFixed(k); }
}
for (const [names, f] of [['add plus', (a, b) => a + b], ['sub minus', (a, b) => a - b], ['mul times', (a, b) => a * b], ['div dividedBy', (a, b) => a / b], ['mod modulo', (a, b) => a % b], ['pow toPower', (a, b) => a ** b], ['sqrt squareRoot', a => Math.sqrt(a)], ['abs absoluteValue', a => Math.abs(a)],
  ['neg negated', a => -a], ['round', a => Math.round(a)], ['floor', a => Math.floor(a)], ['ceil', a => Math.ceil(a)], ['toDecimalPlaces toDP', (a, k, how) => { const p = 10 ** (k || 0), v = Number((a * p).toPrecision(14)); return (how === 0 || how === 2 ? Math.ceil(v) : how === 1 || how === 3 ? Math.floor(v) : Math.round(v)) / p; }], ['toSD toSignificantDigits', (a, k) => Number(a.toPrecision(k || 15))]])
  for (const k of names.split(' ')) { Decimal.prototype[k] = function (x, y) { return new Decimal(f(this.n, x === undefined ? x : Number(x), y)); }; Decimal[k] = (x, ...y) => new Decimal(x)[k](...y); }
for (const [names, f] of [['gt greaterThan', (a, b) => a > b], ['gte greaterThanOrEqualTo', (a, b) => a >= b], ['lt lessThan', (a, b) => a < b], ['lte lessThanOrEqualTo', (a, b) => a <= b], ['eq equals', (a, b) => a === b], ['cmp comparedTo', (a, b) => Math.sign(a - b)], ['isZero', a => a === 0], ['isNaN', a => Number.isNaN(a)], ['isNegative isNeg', a => a < 0], ['isPositive isPos', a => a > 0]])
  for (const k of names.split(' ')) Decimal.prototype[k] = function (x) { return f(this.n, Number(x)); };
Object.assign(Decimal, { ROUND_UP: 0, ROUND_DOWN: 1, ROUND_CEIL: 2, ROUND_FLOOR: 3, ROUND_HALF_UP: 4, set() {}, config() {}, max: (...a) => new Decimal(Math.max(...a.map(Number))), min: (...a) => new Decimal(Math.min(...a.map(Number))) });
const decimal = new Proxy(Decimal, { apply: (o, t, a) => new Decimal(a[0]) });

const date = (t, f) => moment(t).format(f ? f.replace(/yyyy/g, 'YYYY').replace(/dd/g, 'DD').replace(/hh/g, 'HH') : 'YYYY-MM-DD HH:mm:ss');

function globals(sim, args) {
  const e = sim.exchanges.map(x => x.api), nothing = () => {};
  const keep = (...a) => { if (sim.lines.length < 40) sim.lines.push(a.map(x => typeof x === 'object' ? JSON.stringify(x) : String(x)).join(' ').slice(0, 200)); };
  const picture = new Proxy(() => picture, { get: (o, k) => k === 'then' || typeof k !== 'string' ? undefined : picture, apply: () => picture }), chart = () => picture;
  const order = (type, a) => { const ex = typeof a[0] === 'object' && a[0] !== null ? a.shift() : e[0], o = sim.exchanges.find(x => x.api === ex) || sim.exchanges[0], p = o.m.last(), id = o.futures ? (o.SetDirection(type ? 'sell' : 'buy'), o.place(type, -1, a[0])) : o.place(type, type ? -1 : p, a[0]); return id === null ? null : { price: p, amount: Number(a[0]) }; };
  const contract = (dir, type) => (ex, c, n) => { const o = sim.exchanges.find(x => x.api === ex) || sim.exchanges[0]; if (typeof ex !== 'object') [c, n] = [ex, c]; o.SetContractType(c); o.SetDirection(dir); const id = o.place(type, -1, n); return id === null ? null : { price: o.m.last(), amount: Number(n) }; };
  const cover = (dir, type, k) => (ex, c) => { const o = sim.exchanges.find(x => x.api === ex) || sim.exchanges[0], u = o.b[k][0]; if (!u) return null; o.SetDirection(dir); o.place(type, -1, o.coins ? u : u / o.value(o.m.last()) * 0.999999); return { price: o.m.last(), amount: u }; };
  const library = { PlotLine: nothing, PlotRecords: nothing, PlotFlag: nothing, PlotHLine: nothing, PlotTitle: nothing, PlotFly: nothing, PlotMultLine: nothing, Draw: nothing, Buy: (...a) => order(0, a), Sell: (...a) => order(1, a), GetAccount: x => (typeof x === 'object' && x || e[0]).GetAccount(), CancelPendingOrders: x => { const o = sim.exchanges.find(y => y.api === x) || sim.exchanges[0]; o.GetOrders().forEach(q => o.CancelOrder(q.Id)); return true; },
    OpenLong: contract('buy', 0), OpenShort: contract('sell', 1), CoverLong: cover('closebuy', 1, 'long'), CoverShort: cover('closesell', 0, 'short'),
    GetCfg: () => picture,
    CTA: (symbol, f, interval) => {      // the template's own loop: f answers with lots to buy (> 0) or to sell (< 0); a position on the other side is closed first
      const o = sim.exchanges[0], go = (dir, type, n) => { o.SetDirection(dir); return o.place(type, -1, n); };
      o.SetContractType(String(symbol).split(',')[0]);
      for (;;) {
        const held = o.GetPositions().map(p => [p.Type === 0 ? p.Amount : -p.Amount, p.Price, p.Profit])[0] || [0, 0, 0];
        let n = Number(f({ symbol, records: o.GetRecords(), account: o.GetAccount(), positions: o.GetPositions(), ticker: o.GetTicker(), position: { amount: held[0], hold_price: held[1], hold_profit: held[2], profit: held[2] } })) || 0;
        if (n * held[0] < 0) { const k = Math.min(Math.abs(n), Math.abs(held[0])); go(n > 0 ? 'closesell' : 'closebuy', n > 0 ? 0 : 1, k); n -= Math.sign(n) * k; }
        if (n) go(n > 0 ? 'buy' : 'sell', n > 0 ? 0 : 1, Math.abs(n));
        sim.sleep(interval || 500);
      }
    },
    Cross: (a, b) => { if (typeof a === 'number') { const r = e[0].GetRecords(); [a, b] = [ta.EMA(r, a), ta.EMA(r, b)]; } return cross(a, b); } };
  const G = Object.assign({}, args, {
    exchange: e[0], exchanges: e, TA: ta, talib, _: underscore, Decimal: decimal, $: library, ext: library, Sleep: ms => sim.sleep(ms), EventLoop: ms => { sim.sleep(ms); return null; },
    _C: (f, ...a) => { for (let i = 0; i < 12; i++) { const r = f(...a); if (r !== null && r !== false && r !== undefined) return r; sim.sleep(3000); } throw new Error('_C: no answer'); }, _CDelay: nothing,
    _N: (x, n = 4) => { if (typeof x !== 'number' || typeof n === 'object') return Number(x); const p = 10 ** Math.abs(n); return n >= 0 ? Math.trunc(x * p + (x >= 0 ? 1e-9 : -1e-9)) / p : Math.trunc(x / p) * p; },
    _D: (t, f) => typeof t === 'string' ? date(sim.now, t) : date(t === undefined || t === null ? sim.now : t, f), _T: x => x, _Cross: cross,
    _G: (k, v) => { if (k === undefined) return 1; if (k === null) { sim.store = {}; return null; } if (v === undefined) return k in sim.store ? JSON.parse(sim.store[k]) : null; if (v === null) delete sim.store[k]; else sim.store[k] = JSON.stringify(v); return v; },
    Log: keep, LogProfit: nothing, LogProfitReset: nothing, LogStatus: nothing, LogReset: nothing, LogVacuum: nothing, EnableLog: nothing, EnableLogLocal: nothing, SetFailover: nothing, TableInfo: nothing, Hash: () => '', LogError: keep, SetErrorFilter: nothing, GetLastError: () => '', Chart: chart, KLineChart: chart, GetCommand: () => null, GetMeta: () => null,
    HttpQuery: () => null, HttpQuery_Go: () => ({ wait: () => null }), Mail: nothing, Mail_Go: () => ({ wait: nothing }), Dial: () => null, DBExec: () => ({ columns: [], values: [] }), Unix: () => Math.floor(sim.now / 1000), UnixNano: () => sim.now * 1e6, IsVirtual: () => true, Version: () => '3.6', GetOS: () => 'linux', GetPid: () => '1', UUID: () => '00000000-0000-4000-8000-000000000001', MD5: () => '', Encode: () => '', HMAC: () => '', StrFormat: (f, ...a) => { let i = 0; return f.replace(/%[sdf]/g, () => a[i++]); }, __Thread: undefined, __threading: undefined, moment, alert: nothing,
    ORDER_STATE_PENDING: 0, ORDER_STATE_CLOSED: 1, ORDER_STATE_CANCELED: 2, ORDER_STATE_UNKNOWN: 3, ORDER_TYPE_BUY: 0, ORDER_TYPE_SELL: 1, ORDER_OFFSET_OPEN: 0, ORDER_OFFSET_CLOSE: 1, PD_LONG: 0, PD_SHORT: 1, PD_LONG_YD: 2, PD_SHORT_YD: 3, LOG_TYPE_BUY: 0, LOG_TYPE_SELL: 1, LOG_TYPE_CANCEL: 2 });
  for (const [k, v] of Object.entries(PERIODS)) G['PERIOD_' + k] = v;
  return G;
}

function guess(name) {      // [ASKED-ARGS] an argument the page does not list, by its name
  const k = name.toLowerCase();
  return /interval|sleep|delay|tick|wait/.test(k) ? 1000 : /lever|margin/.test(k) ? 10 : /amount|lot|qty|size|vol/.test(k) ? 0.1 : /ratio|rate|percent|pct|slip|fee/.test(k) ? 0.01 : /fast|short/.test(k) ? 7 : /slow|long/.test(k) ? 21 : /period|len|num|count|max/.test(k) ? 14 : /^is|^use|enable|debug|reset|open/.test(k) ? false : 1;
}

function run(host, chart, deadline) {
  const args = Object.assign({}, host.job.arguments), asked = host.asked = [], text = fs.readFileSync(host.job.file, 'utf8');
  for (;;) {
    host.fresh();
    const sim = host.sim = new Simulation(host, host.charts, host.job.stock || 0), G = globals(sim, args);
    sim.deadline = deadline;
    for (const k of Object.keys(G)) if (G[k] !== undefined) host.context[k] = G[k];
    const go = code => vm.runInContext(code, host.context, { filename: 'strategy:' + host.job.path, timeout: Math.max(deadline - used(), 1000) * 10 });      // on the wall, for a loop that never sleeps
    try {
      go(text);
      go(`if (typeof init === 'function') init(); if (typeof main === 'function') main(); else if (typeof onTick === 'function') for (;;) { onTick(); Sleep(500); } else _none();`);
      return sim.report('returned');
    } catch (e) {
      const lost = /^(\w+) is not defined$/.exec(e && e.message || '');
      if (lost && lost[1] === '_none') return null;
      if (lost && !(lost[1] in args) && asked.length < 25 && !new RegExp('(^|[^\\w$.])' + lost[1].replace(/\$/g, '\\$') + '\\s*[(.\\[]').test(text)) { args[lost[1]] = guess(lost[1]); asked.push(lost[1]); continue; }
      if (e && e.code === 'ERR_SCRIPT_EXECUTION_TIMEOUT') return Object.assign(sim.report('time limit'), { limit: sim.now });
      return Object.assign(sim.report('error'), { failed: { type: e && e.name || 'Error', msg: String(e && e.message || e).slice(0, 400), line: ((e && e.stack || '').split('\n').find(x => x.includes('strategy:')) || '').trim().slice(0, 160) } });
    }
  }
}

module.exports = { run, whole: true };      // whole: the job's charts are the markets of one run
