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
// [WEB-PROGRAMS] A program with a page of its own (express, fastify, koa, http) or with a chat it listens to (Telegram), without a server.
//
// listen() opens no port: its callback runs, then the requests its author would send from the page are made inside the process, once each - first those
// that connect or log in, then those that start the bot, never one that stops, resets, tests or simulates. What a request must bring is answered by name as
// a setting is. A guard in front of a request (a user, a token) is the author's own login and lets it through. A chat hears the commands that start the bot.
const { EventEmitter, sleep, lookup } = world, packs = world.packs;
const pack = (names, make) => { for (const n of names.split(' ')) { packs[n] = make; world.quiet.delete(n); } };
const own = x => Object.assign(x, { default: x });
const WORDS = 'all|bot|trad\\w*|auto\\w*|engine|live|strateg\\w+|scanner|scan|session|agent|loop|monitor\\w*|system|logic';
const FIRST = /(^|[/_-])(connect|login|init(iali[sz]e)?)$/i;
const START = new RegExp(`(^|[/_-])(starts?|run|enable|activate|resume|launch)([/_-]?(the[_-]?)?(${WORDS}))*$|(^|/)(auto[_-]?trad\\w*|trading)/(on|toggle)$`, 'i');
const NEVER = /stop|delete|close|back_?-?test|train|test|demo|paper|simul|optimi|reset|shut|disconnect|logout|replay|download|report|email|telegram/i;
const GUARD = /user|auth|token|api_?key|login|permission|verify|require|admin|session|limit|protect|validate/i, REFUSES = /\b40[13]\b|unauthori[sz]ed|forbidden|jsonwebtoken|jwt/i;
const USER = { id: 1, _id: '1', userId: 1, uid: '1', username: 'demo', name: 'demo', email: 'demo@example.com', role: 'admin', isAdmin: true };
const flat = a => a.flat(9).filter(f => typeof f === 'function');
const pass = Object.assign((q, r, next) => { if (typeof next === 'function') next(); }, { passes: true });
const number = v => typeof v === 'string' && /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : v;

const fields = rest => new Proxy({}, {       // the fields a request must bring, by their names
  get: (o, k) => { if (typeof k !== 'string' || k in Object.prototype || k === 'then' || k === 'toJSON') return Object.prototype[k]; const v = number(lookup(k)); return v !== undefined ? v : rest && !/^(price|stop|limit|take|test|dry|paper|demo|error)/i.test(k) ? 'demo' : undefined; },
  has: (o, k) => typeof k === 'string' && lookup(k) !== undefined,
});

function routes(node, prefix = '', before = []) {       // what a program has laid down, routers within routers: [{method, path, before, run}]
  const out = [], front = [...before];
  for (const x of node.rows) {
    if (x.m === 'use') {
      for (const f of x.run) if (f.rows) out.push(...routes(f, prefix + x.path, front)); else if (!x.path || x.path === '/') front.push(f);
    } else for (const p of [].concat(x.path)) if (typeof p === 'string') out.push({ method: x.m === 'all' ? 'POST' : x.m.toUpperCase(), path: (prefix + p).replace(/\/+/g, '/'), before: [...front], run: x.run });
  }
  return out;
}
function order(all) {      // in the order an author would click them
  const found = [];
  for (const r of all) {
    const bare = r.path.replace(/\/:[^/]*/g, '').replace(/\/$/, '');
    if (NEVER.test(bare) || !/GET|POST|PUT|PATCH/.test(r.method)) continue;
    const rank = FIRST.test(bare) ? 0 : START.test(bare) ? 1 : null;
    if (rank !== null && !found.some(x => x.r.path === r.path)) found.push({ rank, r });
  }
  return found.sort((a, b) => a.rank - b.rank).map(x => x.r).slice(0, 8);
}
const guards = f => f.passes || world.isQuiet(f) || GUARD.test(f.name || '') || REFUSES.test(String(f));

function request(r, rest) {      // one request inside the process: the promise of its status
  const params = {}, url = r.path.replace(/:(\w+)(\([^)]*\))?\??/g, (m, n) => params[n] = String(lookup(n) || '1'));
  return new Promise(done => {
    let status = 200, sent = false;
    const end = s => { if (sent) return; sent = res.headersSent = res.sent = true; done(s || status); };
    const req = Object.assign(new EventEmitter(), { method: r.method, url, originalUrl: url, path: url, baseUrl: '', hostname: 'localhost', protocol: 'http', ip: '127.0.0.1', params, query: fields(rest), body: fields(rest), cookies: {}, user: USER, userId: 1, session: { user: USER, userId: 1, save(cb) { if (cb) cb(); } },
      headers: { host: 'localhost', authorization: 'Bearer demo', 'x-api-key': 'demo', 'content-type': 'application/json' }, get(k) { return this.headers[String(k).toLowerCase()]; }, header(k) { return this.get(k); }, is: () => true, isAuthenticated: () => true, socket: { remoteAddress: '127.0.0.1' }, connection: { remoteAddress: '127.0.0.1' }, app: r.app, log: console });
    const res = Object.assign(new EventEmitter(), { headersSent: false, locals: {}, app: r.app, req, status(n) { status = Number(n); return this; }, code(n) { return this.status(n); }, sendStatus(n) { status = n; end(); return this; }, writeHead(n) { status = n; return this; }, write() { return true; }, on() { return this; }, once() { return this; } });
    Object.defineProperty(res, 'statusCode', { get: () => status, set: n => { status = n; } });
    for (const k of ['json', 'jsonp', 'send', 'end', 'render', 'redirect', 'sendFile', 'sendfile', 'download']) res[k] = () => { end(); return res; };
    for (const k of ['set', 'append', 'header', 'setHeader', 'type', 'contentType', 'cookie', 'clearCookie', 'removeHeader', 'vary', 'format', 'links', 'attachment', 'flushHeaders', 'getHeader']) res[k] = () => res;
    const fail = e => { if (host.isExit(e)) throw e; host.error(e, `${r.method} ${r.path}`); end(500); };
    const chain = [...r.before.filter(f => !guards(f)), ...r.run.slice(0, -1).filter(f => !guards(f)), ...r.run.slice(-1)];
    if (r.kind === 'koa') {
      const ctx = { req, res, request: req, response: res, params, query: req.query, state: { user: USER }, headers: req.headers, get: k => req.get(k), set() {}, throw(n, t) { throw new Error(t || String(n)); }, cookies: { get() {}, set() {} }, path: url, method: r.method, url, set status(n) { status = n; }, get status() { return status; }, body: undefined };
      const step = i => chain[i] ? Promise.resolve(chain[i](ctx, () => step(i + 1))) : Promise.resolve();
      Promise.resolve().then(() => step(0)).then(() => end(), fail);
      return;
    }
    if (r.kind === 'fastify') { Promise.resolve().then(() => chain[chain.length - 1].call(r.app, req, res)).then(x => { if (x !== undefined) end(); }, fail); return; }
    const step = i => {
      const f = chain[i];
      if (!f) return end(404);
      const next = e => { if (e && e !== 'route' && e !== 'router') fail(e); else step(i + 1); };
      try { const x = f.call(r.app, req, res, next); if (x && typeof x.then === 'function') x.then(undefined, fail); } catch (e) { fail(e); }
    };
    step(0);
  });
}
const chats = [];       // what else of a program starts by a word: [name, call]
let served = null, at = 0;
async function serve(app, cb) {
  if (cb) world.soon(cb);
  if (app && app.rows) (served ||= []).push(app); else served ||= [];
  host.serving = true;
  if (served.busy) return;
  served.busy = true;
  await sleep(1);
  for (; at < served.length; at++) for (const r of order(routes(served[at]))) {
    const entry = [r.method, r.path, 0];
    r.kind = served[at].kind; r.app = served[at];
    const ask = async () => { entry[2] = await request(r, false); if (entry[2] === 400 || entry[2] === 422) entry[2] = await request(r, true); };       // a field it asks for under a name nobody knows
    ask().catch(() => {}).then(() => host.call('request', entry));
    await sleep(5000);
  }
  served.busy = false;
}
world.serve = serve;
async function hear() { await sleep(1); for (const [name, call] of chats.splice(0)) { const entry = ['CHAT', name, 0]; try { await call(); entry[2] = 200; } catch (e) { if (host.isExit(e)) throw e; host.error(e, name); entry[2] = 500; } host.call('request', entry); await sleep(5000); } }
const says = (name, call) => { name = '/' + String(name).replace(/^\//, ''); if (NEVER.test(name) || !START.test(name) || chats.some(x => x[0] === name)) return; if (!chats.length) hear(); chats.push([name, call]); };

const server = app => { const s = new EventEmitter(); return Object.assign(s, { listen(...a) { const cb = a.find(x => typeof x === 'function'); serve(app, () => { s.listening = true; s.emit('listening'); if (cb) cb.call(s); }).catch(e => host.error(e, 'server')); return s; }, close(cb) { if (typeof cb === 'function') world.soon(cb); return s; }, address: () => ({ port: 3000, address: '0.0.0.0', family: 'IPv4' }), setTimeout: () => s, unref: () => s, ref: () => s, closeAllConnections() {}, keepAliveTimeout: 0, headersTimeout: 0 }); };
world.server = server;

function router(kind) {
  const r = Object.assign(function (req, res, next) { if (typeof next === 'function') next(); }, { rows: [], kind });
  r.use = (...a) => { const p = typeof a[0] === 'string' || a[0] instanceof RegExp || Array.isArray(a[0]) && typeof a[0][0] === 'string' ? a.shift() : ''; for (const x of [].concat(p)) r.rows.push({ m: 'use', path: typeof x === 'string' ? x.replace(/\/$/, '') : 'x', run: flat(a) }); return r; };
  for (const m of ['get', 'post', 'put', 'delete', 'patch', 'all', 'options', 'head', 'del']) r[m] = (p, ...f) => { if (m === 'get' && !f.length) return (r.settings || {})[p]; if (kind === 'koa' && typeof f[0] === 'string') p = f.shift(); r.rows.push({ m, path: p, run: flat(f) }); return r; };
  r.route = p => { const x = {}; for (const m of ['get', 'post', 'put', 'delete', 'patch', 'all']) x[m] = (...f) => { r[m](p, ...f); return x; }; return x; };
  r.ws = r.param = () => r; r.routes = r.middleware = () => r; r.allowedMethods = () => pass; r.prefix = p => { for (const x of r.rows) if (typeof x.path === 'string') x.path = p + x.path; return r; };
  return r;
}
function application(kind) {
  const r = router(kind);
  r.settings = {}; r.locals = {}; r.context = {};
  Object.assign(r, { set(k, v) { r.settings[k] = v; return r; }, enable(k) { r.settings[k] = true; return r; }, disable(k) { r.settings[k] = false; return r; }, enabled: k => !!r.settings[k], disabled: k => !r.settings[k], engine: () => r, render() {}, on: () => r, once: () => r, emit: () => true, callback: () => r, mountpath: '/' });
  r.listen = (...a) => server(r).listen(...a);
  return r;
}
pack('express polka restify express-promise-router', () => own(Object.assign(() => application('express'), { Router: Object.assign(() => router('express'), {}), json: () => pass, urlencoded: () => pass, raw: () => pass, text: () => pass, static: () => pass, createServer: () => application('express') })));
pack('body-parser', () => own(Object.assign(() => pass, { json: () => pass, urlencoded: () => pass, raw: () => pass, text: () => pass })));
pack('cors helmet morgan compression cookie-parser express-session express-rate-limit', () => own(Object.assign(() => pass, { rateLimit: () => pass, token() {}, contentSecurityPolicy: Object.assign(() => pass, { getDefaultDirectives: () => ({}) }) })));
pack('koa', () => own(function Koa() { return application('koa'); }));
pack('koa-router @koa/router', () => own(function Router(o) { const r = router('koa'); if (o && o.prefix) for (const m of ['get', 'post', 'put', 'delete', 'all']) { const f = r[m]; r[m] = (p, ...a) => f(o.prefix + p, ...a); } return r; }));
pack('fastify', () => {
  const make = () => {
    const r = application('fastify'), listen = r.listen;
    for (const m of ['get', 'post', 'put', 'delete', 'patch', 'all']) { const f = r[m]; r[m] = (p, o, h) => f(p, h || (o && o.handler) || o); }
    r.route = o => { for (const m of [].concat(o.method)) r.rows.push({ m: m.toLowerCase(), path: o.url || o.path, run: [o.handler] }); return r; };
    r.listen = (...a) => { listen(...a.map(f => typeof f === 'function' ? () => f(null, 'http://localhost:3000') : f)); return Promise.resolve('http://localhost:3000'); };
    r.log = console; r.server = server(r); r.addHook = r.decorate = r.decorateRequest = r.addContentTypeParser = r.setErrorHandler = r.setNotFoundHandler = () => r; r.ready = r.close = async cb => { if (typeof cb === 'function') cb(); };
    r.register = (f, o) => { if (typeof f !== 'function' || world.isQuiet(f)) return r; const inner = make(); r.rows.push({ m: 'use', path: o && o.prefix || '', run: [inner] }); const x = f(inner, o || {}, () => {}); return x && x.then ? x.then(() => r) : r; };
    return r;
  };
  return own(Object.assign(make, { fastify: make }));
});
// ---- a page's socket: somebody has come and sends the words that start the bot
class Socket extends EventEmitter {
  constructor() { super(); this.id = 'demo'; this.handshake = { auth: { token: 'demo' }, query: {}, headers: {}, address: '127.0.0.1' }; this.data = {}; this.rooms = new Set(); this.broadcast = this; this.connected = true; }
  on(name, f) { if (!/^(disconnect|error)/.test(name)) says(String(name).replace(/[:.\s]/g, '-').replace(/([a-z])([A-Z])/g, '$1-$2'), () => f(fields(false), () => {})); return this; }
  emit() { return true; } to() { return this; } in() { return this; } join() {} leave() {} disconnect() {} use() {}
}
class Sockets extends EventEmitter {
  constructor() { super(); this.engine = world.makeQuiet('engine'); this.sockets = this; this.adapter = world.makeQuiet('adapter'); }
  on(name, f) { if (/^connect(ion)?$/.test(name)) world.soon(() => f(new Socket())); return this; }
  emit() { return true; } to() { return this; } in() { return this; } of() { return this; } use() { return this; } attach() { return this; } listen() { host.serving = true; return this; } close(cb) { if (cb) cb(); } get volatile() { return this; }
}
pack('socket.io', () => own(Object.assign(both(Sockets), { Server: Sockets })));
function both(C) { return new Proxy(C, { apply: (t, self, a) => new C(...a) }); }

// ---- a chat: who sits there sends the commands that start the bot
const who = () => Number(lookup('TELEGRAM_CHAT_ID')) || 1;
const message = text => ({ message_id: 1, date: Math.floor(host.now() / 1000), text, chat: { id: who(), type: 'private' }, from: { id: who(), is_bot: false, first_name: 'demo', username: 'demo' }, entities: [{ type: 'bot_command', offset: 0, length: text.length }] });
class TelegramBot extends EventEmitter {
  onText(rx, f) { const names = [...String(rx.source).matchAll(/\/\(?([a-z][\w|]*)/gi)].flatMap(m => m[1].split('|')); for (const n of names) says(n, () => { const text = '/' + n; rx.lastIndex = 0; const m = rx.exec(text); if (m) return f(message(text), m); }); return this; }
  on(name, f) {
    const words = name === 'message' || name === 'text' ? [...String(f).matchAll(/['"`]\/([a-z]\w*)/gi)].map(m => m[1]) : name === 'callback_query' ? [...String(f).matchAll(/['"`]([a-z][\w:-]*)['"`]/gi)].map(m => m[1]) : [];
    for (const n of new Set(words)) says(n, () => f(name === 'callback_query' ? { id: '1', data: n, message: message(''), from: message('').from } : message('/' + n)));
    return this;
  }
  isPolling() { return true; }
}
for (const k of ('sendMessage sendPhoto sendDocument sendVideo sendAnimation sendSticker sendMediaGroup sendChatAction editMessageText editMessageCaption editMessageReplyMarkup deleteMessage answerCallbackQuery answerCbQuery pinChatMessage unpinChatMessage forwardMessage copyMessage ' +
  'setMyCommands getMyCommands getMe getChat getChatMember getUpdates getFile getFileLink startPolling stopPolling setWebHook deleteWebHook setWebhook deleteWebhook processUpdate openWebHook closeWebHook logOut close banChatMember createChatInviteLink exportChatInviteLink setChatMenuButton').split(' ')) TelegramBot.prototype[k] = async function () { return message(''); };
pack('node-telegram-bot-api', () => own(Object.assign(TelegramBot, { TelegramBot })));
pack('telegraf grammy', () => {
  const ctx = text => { const m = message(text); return new Proxy({ message: m, msg: m, update: { message: m }, chat: m.chat, from: m.from, match: '', session: {}, state: {}, payload: '' }, { get: (t, k) => k in t || typeof k !== 'string' || k === 'then' ? t[k] : async () => m }); };
  class Bot { constructor() { this.telegram = this.api = new TelegramBot(); }
    command(names, ...f) { for (const n of [].concat(names)) if (typeof n === 'string') says(n, () => f[f.length - 1](ctx('/' + n), async () => {})); return this; }
    launch(cb) { if (typeof cb === 'function') cb(); return Promise.resolve(); } start(...f) { return typeof f[0] === 'function' ? this.command('start', ...f) : Promise.resolve(); }
    use() { return this; } on() { return this; } hears() { return this; } action() { return this; } help() { return this; } settings() { return this; } catch() { return this; } stop() {} init() { return Promise.resolve(); } handleUpdate() { return Promise.resolve(); } webhookCallback() { return pass; } callbackQuery() { return this; } }
  const Markup = world.makeQuiet('Markup');
  return own({ Telegraf: Bot, Bot, Markup, session: () => pass, InlineKeyboard: class { text() { return this; } row() { return this; } url() { return this; } }, Keyboard: class { text() { return this; } row() { return this; } resized() { return this; } }, Scenes: world.makeQuiet('Scenes'), Context: class {}, webhookCallback: () => pass });
});
}
