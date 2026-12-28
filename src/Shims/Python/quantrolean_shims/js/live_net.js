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
// The packages by which a program of live.js speaks to an address: fetch, axios, request, got, superagent, needle, http and https, undici; ws
// and the browser's WebSocket. Every question goes to run_exchange_js.py, which answers for the exchanges' own addresses.

const { EventEmitter } = world, { Buffer } = globalThis;
const REASONS = { 200: 'OK', 201: 'Created', 204: 'No Content', 400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found', 422: 'Unprocessable Entity', 429: 'Too Many Requests' };

const form = q => {      // {a: [1, 2]} as a=1&a=2
  if (q === undefined || q === null) return '';
  if (typeof q === 'string') return q.replace(/^\?/, '');
  if (typeof q.entries === 'function' && !Array.isArray(q)) return String(q);
  return Object.entries(q).filter(([, v]) => v !== undefined && v !== null).flatMap(([k, v]) => Array.isArray(v) ? v.map(x => [k, x]) : [[k, v instanceof Date ? v.toISOString() : typeof v === 'object' ? JSON.stringify(v) : v]]).map(([k, v]) => encodeURIComponent(k) + '=' + encodeURIComponent(v)).join('&');
};
world.form = form;
const text = body => body === undefined || body === null ? null : typeof body === 'string' ? body : Buffer.isBuffer(body) ? body.toString('utf8') : body instanceof URLSearchParams ? String(body) : body instanceof Form ? JSON.stringify(Object.fromEntries(body.all)) : JSON.stringify(body);
class Form { constructor() { this.all = []; } append(k, v) { this.all.push([k, String(v)]); } set(k, v) { this.append(k, v); } get(k) { return (this.all.find(x => x[0] === k) || [])[1]; } getHeaders() { return {}; } }
globalThis.FormData = Form;
world.packs['form-data'] = () => Form;

/** [status, text] or an error as of a cable that is not plugged in */
world.sent = 0;      // questions that may change something: what waits at an exchange is new only after one of them
const web = world.web = (method, url, params, body) => {
  if (method && !/^get$/i.test(method)) world.sent++;
  let to = String(url);
  const q = form(params);
  if (q) to += (to.includes('?') ? '&' : '?') + q;
  const got = host.call('web', String(method || 'GET').toUpperCase(), to, text(body));
  if (got) return got;
  const name = (to.match(/^\w+:\/\/([^/:]+)/) || [])[1] || to;
  throw Object.assign(new Error(`getaddrinfo ENOTFOUND ${name}`), { code: 'ENOTFOUND', errno: -3008, syscall: 'getaddrinfo', hostname: name });
};
/** [LONG-POLL] a server keeps a question open that waits for news, as addresses.py says; a promise only where there is something to wait for */
const held = (url, params, body) => {
  if (!String(url).includes('getUpdates')) return null;
  const said = [String(url).split('?')[1] || '', form(params), text(body) || ''].map(t => /"?timeout"?[=:]\s*"?(\d+)/.exec(t)).find(Boolean);
  return world.sleep(1000 * Math.max(said ? Number(said[1]) : 1, 1));
};
const parsed = t => { try { return JSON.parse(t); } catch { return t; } };

// ---- fetch
class Headers {
  constructor(o) { this.all = new Map(); if (o) for (const [k, v] of typeof o.entries === 'function' && !Array.isArray(o) ? o.entries() : Array.isArray(o) ? o : Object.entries(o)) this.set(k, v); }
  get(k) { const v = this.all.get(String(k).toLowerCase()); return v === undefined ? null : v; }
  set(k, v) { this.all.set(String(k).toLowerCase(), String(v)); }
  append(k, v) { this.set(k, v); }
  has(k) { return this.all.has(String(k).toLowerCase()); }
  delete(k) { this.all.delete(String(k).toLowerCase()); }
  forEach(f) { for (const [k, v] of this.all) f(v, k, this); }
  entries() { return this.all.entries(); }
  keys() { return this.all.keys(); }
  values() { return this.all.values(); }
  raw() { return Object.fromEntries([...this.all].map(([k, v]) => [k, [v]])); }
  [Symbol.iterator]() { return this.all.entries(); }
}
const HEAD = () => ({ 'content-type': 'application/json', date: new Date().toUTCString() });
class Response {
  constructor(body, o = {}) { this._t = body === undefined || body === null ? '' : String(body); this.status = o.status || 200; this.ok = this.status < 300; this.statusText = o.statusText || REASONS[this.status] || ''; this.headers = new Headers(o.headers || HEAD()); this.url = o.url || ''; this.redirected = false; this.type = 'basic'; this.bodyUsed = false; }
  async json() { return JSON.parse(this._t); }
  async text() { return this._t; }
  async arrayBuffer() { const b = Buffer.from(this._t); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); }
  async buffer() { return Buffer.from(this._t); }
  async blob() { return { size: this._t.length, text: async () => this._t }; }
  get body() { const t = this._t; return { getReader: () => { let done = false; return { read: async () => done ? { done: true } : (done = true, { done: false, value: Buffer.from(t) }), releaseLock() {}, cancel() {} }; }, pipe(x) { return x; }, on() { return this; }, async *[Symbol.asyncIterator]() { yield Buffer.from(t); } }; }
  clone() { return new Response(this._t, this); }
}
class Request { constructor(url, o = {}) { Object.assign(this, o); this.url = String(url.url || url); this.method = o.method || url.method || 'GET'; this.headers = new Headers(o.headers); } }
const fetch = async (url, o = {}) => {
  const to = url && url.url ? url.url : String(url);
  let got;
  const wait = held(to, null, o.body);
  if (wait) await wait;
  try { got = web(o.method || url && url.method || 'GET', to, null, o.body !== undefined ? o.body : url && url.body); } catch (e) { throw Object.assign(new TypeError('fetch failed'), { cause: e, code: e.code }); }
  return new Response(got[1], { status: got[0], url: to });
};
Object.assign(fetch, { default: fetch, fetch, Headers, Response, Request, FetchError: Error });
Object.assign(globalThis, { fetch, Headers, Response, Request });
for (const n of ['node-fetch', 'cross-fetch', 'isomorphic-fetch', 'isomorphic-unfetch', 'node-fetch-cjs', 'make-fetch-happen', 'whatwg-fetch', 'cross-fetch/polyfill', 'fetch-retry', 'node-fetch-commonjs']) world.packs[n] = () => n === 'fetch-retry' ? f => f || fetch : fetch;

// ---- axios
class AxiosError extends Error { constructor(m, code, config, request, response) { super(m); this.name = 'AxiosError'; this.isAxiosError = true; Object.assign(this, { code, config, request, response, status: response && response.status }); } toJSON() { return { message: this.message, code: this.code }; } }
class CanceledError extends AxiosError {}
class Interceptors { constructor() { this.all = []; } use(a, b) { this.all.push([a, b]); return this.all.length - 1; } eject(i) { this.all[i] = null; } clear() { this.all = []; } }
function makeAxios(defaults = {}) {
  const inter = { request: new Interceptors(), response: new Interceptors() };
  const ask = async (a, b) => {
    let c = typeof a === 'string' ? { ...b, url: a } : { ...a };
    c = { method: 'get', ...self.defaults, ...c, headers: Object.assign({}, self.defaults.headers && self.defaults.headers.common, c.headers), params: self.defaults.params || c.params ? { ...self.defaults.params, ...(c.params instanceof URLSearchParams ? Object.fromEntries(c.params) : c.params) } : undefined };
    c.headers.set ||= function (k, v) { this[k] = v; }; c.headers.get ||= function (k) { return this[k]; };
    for (const x of inter.request.all) if (x && x[0]) c = await x[0](c) || c;
    let r = null, error = null;
    try {
      const url = /^\w+:\/\//.test(c.url || '') || !c.baseURL ? c.url : String(c.baseURL).replace(/\/+$/, '') + (c.url ? '/' + String(c.url).replace(/^\/+/, '') : '');
      let data = c.data;
      for (const f of [].concat(c.transformRequest || [])) data = f(data, c.headers);
      const wait = held(url, c.params, data);
      if (wait) await wait;
      const [status, body] = web(c.method, url, c.params, data);
      let x = c.responseType === 'text' ? body : c.responseType === 'arraybuffer' ? Buffer.from(body) : parsed(body);
      for (const f of [].concat(c.transformResponse || [])) x = f(typeof x === 'string' ? x : body);
      r = { data: x, status, statusText: REASONS[status] || '', headers: HEAD(), config: c, request: { path: url } };
      const fine = c.validateStatus === undefined ? status < 300 : !c.validateStatus || c.validateStatus(status);
      if (!fine) error = new AxiosError(`Request failed with status code ${status}`, status < 500 ? 'ERR_BAD_REQUEST' : 'ERR_BAD_RESPONSE', c, r.request, r);
    } catch (e) { error = e instanceof AxiosError ? e : new AxiosError(e.message, e.code, c, {}); }
    let p = error ? Promise.reject(error) : Promise.resolve(r);
    for (const x of inter.response.all) if (x) p = p.then(x[0], x[1]);
    return p;
  };
  const self = (a, b) => ask(a, b);
  Object.assign(self, { defaults: { headers: { common: {}, get: {}, post: {}, put: {}, delete: {} }, ...defaults }, interceptors: inter, request: ask, getUri: c => c.url, create: d => makeAxios({ ...self.defaults, ...d, headers: { common: {}, get: {}, post: {}, put: {}, delete: {}, ...(d && d.headers), ...{ common: { ...(d && d.headers && d.headers.common) } } } }) });
  for (const m of ['get', 'delete', 'head', 'options']) self[m] = (url, c) => ask({ ...c, method: m, url });
  for (const m of ['post', 'put', 'patch']) { self[m] = (url, data, c) => ask({ ...c, method: m, url, data }); self[m + 'Form'] = self[m]; }
  return Object.assign(self, { Axios: class {}, AxiosError, CanceledError, Cancel: CanceledError, AxiosHeaders: Headers, isAxiosError: e => !!(e && e.isAxiosError), isCancel: e => e instanceof CanceledError, all: x => Promise.all(x), spread: f => a => f(...a), CancelToken: { source: () => ({ token: {}, cancel() {} }) }, HttpStatusCode: {} });
}
const axios = makeAxios();
axios.default = axios; axios.axios = axios;
world.packs.axios = () => axios;
for (const n of ['axios-retry', 'axios-rate-limit', 'axios-cookiejar-support']) world.packs[n] = () => Object.assign(x => x, { default: x => x, wrapper: x => x, exponentialDelay: () => 1000, isNetworkOrIdempotentRequestError: () => true });

// ---- request and its relatives
const asked = (a, b) => typeof a === 'string' ? { ...b, uri: a } : { ...a };
function plain(o) {
  let url = String(o.uri || o.url && (o.url.href || o.url) || '');
  if (o.baseUrl && !/^\w+:/.test(url)) url = o.baseUrl.replace(/\/$/, '') + '/' + url.replace(/^\//, '');
  const body = o.body !== undefined ? o.body : typeof o.json === 'object' ? o.json : o.form ? form(o.form) : o.formData;
  const [status, t] = web(o.method || 'GET', url, o.qs, body);
  return { statusCode: status, statusMessage: REASONS[status], headers: HEAD(), body: o.json ? parsed(t) : t, text: t };
}
const request = (a, b, c) => {
  const o = asked(a, typeof b === 'object' ? b : {}), cb = [b, c, o.callback].find(x => typeof x === 'function'), e = new EventEmitter();
  world.soon(() => { let r; try { r = plain(o); } catch (x) { if (cb) cb(x); else if (e.listenerCount('error')) e.emit('error', x); return; } if (cb) cb(null, r, r.body); e.emit('response', r); e.emit('data', r.text); e.emit('end'); e.emit('complete', r, r.body); });
  return Object.assign(e, { pipe: x => x, auth() { return e; }, end() {}, abort() {} });
};
const promised = async (a, b) => { const o = asked(a, b), r = plain(o); if (r.statusCode >= 300 && o.simple !== false) throw Object.assign(new Error(`${r.statusCode} - ${r.text}`), { name: 'StatusCodeError', statusCode: r.statusCode, error: r.body, response: r }); return o.resolveWithFullResponse ? r : r.body; };
const verbs = (f, set = m => ({ method: m })) => { for (const m of ['get', 'post', 'put', 'patch', 'delete', 'del', 'head']) f[m] = (a, b, c) => typeof a === 'string' ? f({ ...(typeof b === 'object' ? b : {}), uri: a, ...set(m === 'del' ? 'DELETE' : m.toUpperCase()) }, ...[b, c].filter(x => typeof x === 'function')) : f({ ...a, ...set(m === 'del' ? 'DELETE' : m.toUpperCase()) }, b, c); f.defaults = d => verbs((a, b, c) => f({ ...d, ...asked(a, typeof b === 'object' ? b : {}) }, ...[b, c].filter(x => typeof x === 'function'))); f.jar = () => ({}); return f; };
world.packs.request = () => verbs(request);
for (const n of ['request-promise', 'request-promise-native', 'requestretry']) world.packs[n] = () => verbs(promised);
const got = (a, b) => {
  const o = typeof a === 'string' || a instanceof URL ? { ...b, url: String(a) } : { ...a }, url = o.prefixUrl ? String(o.prefixUrl).replace(/\/$/, '') + '/' + String(o.url).replace(/^\//, '') : o.url;
  const p = (async () => { const [status, t] = web(o.method || 'GET', url, o.searchParams || o.query, o.json && typeof o.json === 'object' ? o.json : o.form ? form(o.form) : o.body); const r = { statusCode: status, headers: HEAD(), body: o.responseType === 'json' || o.json === true ? parsed(t) : t }; if (status >= 300 && o.throwHttpErrors !== false) throw Object.assign(new Error(`Response code ${status} (${REASONS[status]})`), { name: 'HTTPError', response: r, statusCode: status, code: 'ERR_NON_2XX_3XX_RESPONSE' }); return r; })();
  p.json = async () => { const r = await p; return typeof r.body === 'string' ? JSON.parse(r.body) : r.body; };
  p.text = async () => String((await p).body);
  return p;
};
for (const m of ['get', 'post', 'put', 'patch', 'delete', 'head']) got[m] = (a, b) => got(a, { ...b, method: m.toUpperCase() });
got.extend = d => { const f = (a, b) => got(a, { ...d, ...b }); for (const m of ['get', 'post', 'put', 'patch', 'delete', 'head']) f[m] = (a, b) => got(a, { ...d, ...b, method: m.toUpperCase() }); f.extend = e => got.extend({ ...d, ...e }); return f; };
got.default = got.got = got;
for (const n of ['got', 'got-cjs', 'ky', 'ky-universal']) world.packs[n] = () => got;
class Ask {      // superagent's chain
  constructor(m, url) { this.m = m; this.u = url; this.q = {}; }
  query(q) { this.q = typeof q === 'string' ? Object.fromEntries(new URLSearchParams(q)) : { ...this.q, ...q }; return this; }
  send(b) { this.b = typeof b === 'object' && typeof this.b === 'object' ? { ...this.b, ...b } : b; return this; }
  set() { return this; } type() { return this; } accept() { return this; } timeout() { return this; } retry() { return this; } auth() { return this; } buffer() { return this; } parse() { return this; } ok() { return this; } agent() { return this; }
  go() { const [status, t] = web(this.m, this.u, this.q, this.b), r = { status, statusCode: status, ok: status < 300, text: t, body: parsed(t), headers: HEAD() }; if (!r.ok) throw Object.assign(new Error(REASONS[status]), { status, response: r }); return r; }
  end(cb) { world.soon(() => { let r; try { r = this.go(); } catch (e) { cb(e, e.response); return; } cb(null, r); }); }
  then(a, b) { return new Promise((done, fail) => { try { done(this.go()); } catch (e) { fail(e); } }).then(a, b); }
  catch(f) { return this.then(undefined, f); }
}
const agent = (m, url) => url === undefined ? new Ask('GET', m) : new Ask(m, url);
for (const m of ['get', 'post', 'put', 'patch', 'delete', 'del', 'head']) agent[m] = (url, q) => { const a = new Ask(m === 'del' ? 'DELETE' : m.toUpperCase(), url); return q ? (m === 'get' ? a.query(q) : a.send(q)) : a; };
agent.agent = () => agent;
world.packs.superagent = () => agent;
const needle = (m, url, data, o, cb) => { cb = [data, o, cb].find(x => typeof x === 'function'); const go = () => { const post = !/get|head/i.test(m), [status, t] = web(m, url, post ? null : typeof data === 'object' ? data : null, post && typeof data !== 'function' ? data : null); return { statusCode: status, body: parsed(t), headers: HEAD(), raw: t }; }; if (cb) { world.soon(() => { let r; try { r = go(); } catch (e) { cb(e); return; } cb(null, r, r.body); }); return new EventEmitter(); } return (async () => go())(); };
for (const m of ['get', 'post', 'put', 'delete']) needle[m] = (url, ...a) => needle(m, url, ...(m === 'get' ? [null, ...a] : a));
world.packs.needle = () => needle;
const undici = { fetch, request: async (url, o = {}) => { const [status, t] = web(o.method || 'GET', url, o.query, o.body); return { statusCode: status, headers: HEAD(), body: { json: async () => JSON.parse(t), text: async () => t, dump: async () => {} } }; }, Agent: class {}, Pool: class {}, ProxyAgent: class {}, setGlobalDispatcher() {}, Headers, Response, Request };
world.packs.undici = () => undici;

// ---- http and https; a server of the program's own hears nobody
function http(secure) {
  const ask = (a, b, c) => {
    const cb = [a, b, c].find(x => typeof x === 'function'), o = typeof a === 'string' || a instanceof URL ? { ...(typeof b === 'object' ? b : {}), url: String(a) } : { ...a }, e = new EventEmitter();
    const url = o.url || `${o.protocol || (secure ? 'https:' : 'http:')}//${String(o.hostname || o.host || 'localhost').replace(/^\w+:\/\//, '')}${o.port && o.port != 443 && o.port != 80 ? ':' + o.port : ''}${o.path || '/'}`;
    let body = '';
    const go = () => {
      let got;
      try { got = web(o.method || 'GET', url, null, body || null); } catch (x) { if (e.listenerCount('error')) e.emit('error', x); return; }
      const r = Object.assign(new EventEmitter(), { statusCode: got[0], statusMessage: REASONS[got[0]], headers: HEAD(), setEncoding() { return r; }, resume() { return r; }, pipe: x => x, async *[Symbol.asyncIterator]() { yield Buffer.from(got[1]); } });
      if (cb) cb(r); e.emit('response', r);
      world.soon(() => { r.emit('data', Buffer.from(got[1])); r.emit('end'); r.emit('close'); });
    };
    return Object.assign(e, { write(x) { body += x; return true; }, end(x) { if (typeof x === 'string' || Buffer.isBuffer(x)) body += x; const wait = held(url, null, body); if (wait) wait.then(go); else world.soon(go); return e; }, setTimeout() { return e; }, setHeader() {}, abort() {}, destroy() {}, setNoDelay() {}, flushHeaders() {} });
  };
  class Server extends EventEmitter { listen(...a) { const cb = a.find(x => typeof x === 'function'); if (cb) world.soon(cb); return this; } close(cb) { if (cb) world.soon(cb); return this; } address() { return { port: 3000, address: '0.0.0.0' }; } setTimeout() {} unref() { return this; } }
  return { request: ask, get: (a, b, c) => { const e = ask(a, b, c); e.end(); return e; }, Agent: class { constructor() {} destroy() {} }, globalAgent: {}, Server: new Proxy(Server, { apply: () => new Server() }), createServer: (...a) => world.server(a.find(f => typeof f === 'function')), STATUS_CODES: REASONS, METHODS: ['GET', 'POST'] };
}
world.packs.http = () => http(false); world.packs.https = () => http(true); world.packs.http2 = () => world.silence('http2');
world.packs['follow-redirects'] = () => ({ http: http(false), https: http(true) });
for (const n of ['https-proxy-agent', 'http-proxy-agent', 'socks-proxy-agent', 'proxy-agent', 'agentkeepalive', 'tunnel', 'global-agent', 'http-proxy-middleware']) world.quiet.add(n);

// ---- sockets
let sockets = 0;
class WebSocket extends EventEmitter {
  constructor(url, ...more) {
    super();
    this.url = String(url); this.readyState = 0; this.binaryType = 'nodebuffer'; this.bufferedAmount = 0; this.id = ++sockets;
    for (const k of ['open', 'message', 'error', 'close']) this['on' + k] = null;
    const known = host.call('open', this.id, this.url);
    world.soon(() => {
      if (this.readyState === 3) return;
      if (!known) { this.readyState = 3; this._tell('error', Object.assign(new Error(`getaddrinfo ENOTFOUND ${this.url}`), { code: 'ENOTFOUND' })); this._tell('close', 1006, ''); return; }
      this.readyState = 1; host.sockets.set(this.id, { hear: t => this._tell('message', t) }); this._tell('open');
    });
  }
  _tell(name, ...a) {
    if (name !== 'error' || this.listenerCount('error')) this.emit(name, ...(name === 'message' ? [a[0], false] : a));
    const e = name === 'message' ? { data: a[0], type: name, target: this } : name === 'close' ? { code: a[0], reason: a[1], wasClean: a[0] === 1000, type: name, target: this } : { type: name, target: this, error: a[0], message: a[0] && a[0].message };
    if (typeof this['on' + name] === 'function') this['on' + name](e);
    for (const f of this._e && this._e[name] || []) f(e);
  }
  addEventListener(name, f) { ((this._e ||= {})[name] ||= []).push(f); }
  removeEventListener(name, f) { if (this._e && this._e[name]) this._e[name] = this._e[name].filter(x => x !== f); }
  send(x, o, cb) { if (this.readyState === 0) throw new Error('WebSocket is not open: readyState 0 (CONNECTING)'); if (this.readyState === 1) host.call('send', this.id, text(x)); cb = typeof o === 'function' ? o : cb; if (cb) world.soon(cb); }
  close(code = 1000, reason = '') { if (this.readyState === 3) return; this.readyState = 3; host.sockets.delete(this.id); host.call('close', this.id); world.soon(() => this._tell('close', code, reason)); }
  terminate() { this.close(1006); }
  ping(a, b, cb) { cb = [a, b, cb].find(x => typeof x === 'function'); if (cb) world.soon(cb); if (this.readyState === 1) world.soon(() => this.emit('pong', '')); }
  pong() {}
  reconnect() {}
  isPaused() { return false; }
}
Object.assign(WebSocket, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3, WebSocket, default: WebSocket });
Object.assign(WebSocket.prototype, { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 });
class SocketServer extends EventEmitter { constructor(o, cb) { super(); this.clients = new Set(); if (cb) world.soon(cb); } close(cb) { if (cb) world.soon(cb); } address() { return { port: 8080 }; } handleUpgrade() {} }
WebSocket.Server = WebSocket.WebSocketServer = SocketServer;
globalThis.WebSocket = WebSocket;
world.WebSocket = WebSocket;
for (const n of ['ws', 'isomorphic-ws', 'reconnecting-websocket', 'html5-websocket', 'faye-websocket', 'partysocket', 'ws-reconnect', 'persistent-websocket']) world.packs[n] = () => WebSocket;
class Client extends EventEmitter {       // the package websocket
  connect(url) {
    const s = new WebSocket(url), c = new EventEmitter();
    Object.assign(c, { connected: true, sendUTF: x => s.send(x), send: x => s.send(x), close: () => s.close(), drop: () => s.close(), ping() {} });
    s.on('open', () => this.emit('connect', c)); s.on('message', t => c.emit('message', { type: 'utf8', utf8Data: String(t) })); s.on('close', (code, why) => { c.connected = false; c.emit('close', code, why); }); s.on('error', e => this.emit('connectFailed', e));
  }
  abort() {}
}
world.packs.websocket = () => ({ client: Client, w3cwebsocket: WebSocket, server: SocketServer, connection: EventEmitter });
}
