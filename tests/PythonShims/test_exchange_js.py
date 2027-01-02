# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Checks run_exchange_js.py (live trading programs in JavaScript and TypeScript) against figures computed here from the same minutes.

    python test_exchange_js.py [part of a program's name]

The markets and the rule are those of test_exchange_python.py: the crossing of two averages of closed hourly candles, written once for every
client; each has to make the very trades computed there. Needs Node 22.7 or newer in the PATH."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_exchange_python import END, FAILS, SHIMS, START, check, crossing, in_india, markets  # noqa: E402

WORKER = SHIMS / "quantrolean_shims/run_exchange_js.py"
RULE = """
const sum = x => x.reduce((a, b) => a + b, 0);
const wantOf = c => sum(c.slice(-5)) / 5 > sum(c.slice(-20)) / 20 ? 1 : -1;
let side = 0;
"""
CCXT = "const ccxt = require('ccxt');" + RULE + """
const exchange = new ccxt.binance({ apiKey: process.env.KEY, secret: process.env.SECRET, options: { defaultType: 'future' } });
const sleep = ms => new Promise(done => setTimeout(done, ms));
(async () => {
  await exchange.loadMarkets();
  while (true) {
    const rows = await exchange.fetchOHLCV('BTC/USDT', '1h', undefined, 30);
    const want = wantOf(rows.slice(0, -1).map(r => r[4]));
    if (want !== side) {
      await exchange.createOrder('BTC/USDT', 'market', want > 0 ? 'buy' : 'sell', side === 0 ? 1 : 2);
      side = want;
    }
    await sleep(60000);
  }
})();
"""
CCXT_PRO = "import ccxt from 'ccxt';" + RULE + """
const exchange = new ccxt.pro.bybit({ enableRateLimit: true });
while (true) {
  const now = await exchange.watchOHLCV('BTC/USDT:USDT', '1h');
  const rows = await exchange.fetchOHLCV('BTC/USDT:USDT', '1h', undefined, 30);
  const want = wantOf(rows.slice(0, -1).map(r => r[4]));
  if (now.length && want !== side) {
    if (side) {
      const [p] = await exchange.fetchPositions(['BTC/USDT:USDT']);
      await exchange.createMarketOrder('BTC/USDT:USDT', p.side === 'long' ? 'sell' : 'buy', p.contracts, undefined, { reduceOnly: true });
    }
    await exchange.createMarketOrder('BTC/USDT:USDT', want > 0 ? 'buy' : 'sell', 1);
    side = want;
  }
}
"""
NODE_BINANCE = "const Binance = require('node-binance-api'); const binance = new Binance().options({ APIKEY: 'x', APISECRET: 'y' });" + RULE + """
const look = async () => {
  const rows = await binance.futuresCandles('BTCUSDT', '1h', { limit: 30 });
  const want = wantOf(rows.slice(0, -1).map(r => parseFloat(Array.isArray(r) ? r[4] : r.close)));
  if (want !== side) {
    const n = side === 0 ? 1 : 2;
    side = want;
    const answer = want > 0 ? await binance.futuresMarketBuy('BTCUSDT', n) : await binance.futuresMarketSell('BTCUSDT', n);
    if (!answer.orderId) throw new Error(JSON.stringify(answer));
  }
};
look();
setInterval(look, 30000);
"""
API_NODE = "const Binance = require('binance-api-node').default; const client = Binance({ apiKey: 'x', apiSecret: 'y' });" + RULE + """
const closes = [];
(async () => {
  closes.push(...(await client.futuresCandles({ symbol: 'BTCUSDT', interval: '1h', limit: 31 })).slice(0, -1).map(k => Number(k.close)));
  const act = async () => {
    const want = wantOf(closes);
    if (want === side) return;
    const quantity = String(side === 0 ? 1 : 2);
    side = want;
    await client.futuresOrder({ symbol: 'BTCUSDT', side: want > 0 ? 'BUY' : 'SELL', type: 'MARKET', quantity });
  };
  await act();
  client.ws.futuresCandles('BTCUSDT', '1h', k => { if (k.isFinal) { closes.push(parseFloat(k.close)); act(); } });
})();
"""
CONNECTOR = "const { Spot } = require('@binance/connector'); const client = new Spot('x', 'y');" + RULE + """
const cron = require('node-cron');
cron.schedule('* * * * *', () => client.klines('BTCUSDT', '1h', { limit: 30 }).then(({ data }) => {
  const want = wantOf(data.slice(0, -1).map(r => +r[4])) > 0 ? 1 : 0;
  if (want === side) return;
  side = want;
  return client.newOrder('BTCUSDT', want ? 'BUY' : 'SELL', 'MARKET', { quantity: 0.1 }).then(r => { if (r.data.status !== 'FILLED') throw new Error('not filled'); });
}));
"""
SIEBLY = "import { USDMClient } from 'binance'; const client = new USDMClient({ api_key: 'x', api_secret: 'y' });" + RULE + """
async function look(): Promise<void> {
  const rows = await client.getKlines({ symbol: 'BTCUSDT', interval: '1h', limit: 30 });
  const want: number = wantOf(rows.slice(0, -1).map((r: any) => Number(r[4])));
  if (want !== side) {
    await client.submitNewOrder({ symbol: 'BTCUSDT', side: want > 0 ? 'BUY' : 'SELL', type: 'MARKET', quantity: side === 0 ? 1 : 2 });
    side = want;
  }
}
look();
setInterval(look, 60_000);
"""
BYBIT = "const { RestClientV5, WebsocketClient } = require('bybit-api'); const client = new RestClientV5({ key: 'x', secret: 'y' });" + RULE + """
const ws = new WebsocketClient({ market: 'v5' });
async function act() {
  const { result, retCode, retMsg } = await client.getKline({ category: 'linear', symbol: 'BTCUSDT', interval: '60', limit: 30 });
  if (retCode !== 0) throw new Error(retMsg);
  const want = wantOf(result.list.slice(1).reverse().map(r => Number(r[4])));
  if (want === side) return;
  const qty = side === 0 ? '1' : '2';
  side = want;
  const answer = await client.submitOrder({ category: 'linear', symbol: 'BTCUSDT', side: want > 0 ? 'Buy' : 'Sell', orderType: 'Market', qty });
  if (answer.retCode !== 0) throw new Error(answer.retMsg);
}
act();
ws.subscribeV5(['kline.60.BTCUSDT'], 'linear');
ws.on('update', message => { if (message.data.some(k => k.confirm)) act(); });
"""
ALPACA = "const Alpaca = require('@alpacahq/alpaca-trade-api'); const alpaca = new Alpaca({ keyId: 'x', secretKey: 'y', paper: true });" + RULE + """
async function look() {
  const clock = await alpaca.getClock();
  if (!clock.is_open) return;
  const rows = [];
  for await (const b of alpaca.getBarsV2('AAPL', { start: new Date(Date.now() - 20 * 86400000).toISOString(), timeframe: '1Hour', limit: 1000 })) rows.push(b);
  const now = Math.floor(Date.now() / 3600000) * 3600000;
  const want = wantOf(rows.filter(b => new Date(b.Timestamp).getTime() < now).map(b => b.ClosePrice));
  if (want === side) return;
  if (side) await alpaca.closePosition('AAPL');
  await alpaca.createOrder({ symbol: 'AAPL', qty: 10, side: want > 0 ? 'buy' : 'sell', type: 'market', time_in_force: 'day' });
  side = want;
}
look();
setInterval(look, 60000);
"""
SIGNED = "const crypto = require('crypto'); const axios = require('axios');" + RULE + """
const BASE = 'https://fapi.binance.com';
async function look() {
  const { data } = await axios.get(`${BASE}/fapi/v1/klines`, { params: { symbol: 'BTCUSDT', interval: '1h', limit: 30 } });
  const want = wantOf(data.slice(0, -1).map(r => Number(r[4])));
  if (want === side) return;
  const query = `symbol=BTCUSDT&side=${want > 0 ? 'BUY' : 'SELL'}&type=MARKET&quantity=${side === 0 ? 1 : 2}&timestamp=${Date.now()}`;
  const signature = crypto.createHmac('sha256', process.env.BINANCE_SECRET_KEY).update(query).digest('hex');
  await axios({ method: 'POST', url: `${BASE}/fapi/v1/order?${query}&signature=${signature}`, headers: { 'X-MBX-APIKEY': process.env.BINANCE_API_KEY } });
  side = want;
}
look();
setInterval(look, 60000);
"""
SOCKET = "const WebSocket = require('ws'); const ccxt = require('ccxt'); const exchange = new ccxt.binanceusdm();" + RULE + """
const ws = new WebSocket('wss://fstream.binance.com/ws/btcusdt@kline_1h');
let closes = [], began = false;
async function act() {
  const want = wantOf(closes);
  if (want === side) return;
  const n = side === 0 ? 1 : 2;
  side = want;
  await exchange.createMarketOrder('BTC/USDT', want > 0 ? 'buy' : 'sell', n);
}
ws.on('open', async () => { closes = (await exchange.fetchOHLCV('BTC/USDT', '1h', undefined, 31)).slice(0, -1).map(r => r[4]); await act(); });
ws.on('message', data => { const { k } = JSON.parse(data); if (k.x) { closes.push(Number(k.c)); act(); } });
"""
HYPERLIQUID = RULE + """
const post = async (path, body) => (await fetch('https://api.hyperliquid.xyz' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
async function look() {
  const rows = await post('/info', { type: 'candleSnapshot', req: { coin: 'BTC', interval: '1h', startTime: Date.now() - 40 * 3600000, endTime: Date.now() } });
  const want = wantOf(rows.filter(r => r.T < Date.now()).map(r => Number(r.c)));
  if (want === side) return;
  const price = Number(rows[rows.length - 1].c) * (want > 0 ? 1.03 : 0.97);
  await post('/exchange', { action: { type: 'order', orders: [{ a: 0, b: want > 0, p: price.toFixed(0), s: side === 0 ? '1' : '2', r: false, t: { limit: { tif: 'Ioc' } } }], grouping: 'na' }, nonce: Date.now(), signature: {} });
  side = want;
}
look();
setInterval(look, 60000);
"""
KITE = "const KiteConnect = require('kiteconnect').KiteConnect; const kite = new KiteConnect({ api_key: 'x' });" + RULE + """
const two = n => String(n).padStart(2, '0'), day = d => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
async function look() {
  const now = new Date(), minute = now.getHours() * 60 + now.getMinutes();
  if (minute < 555 || minute >= 930) return;
  const rows = await kite.getHistoricalData(738561, '60minute', day(new Date(now - 20 * 86400000)) + ' 09:15:00', day(now) + ' 15:30:00');
  const want = wantOf(rows.slice(0, -1).map(r => r.close));
  if (want === side) return;
  await kite.placeOrder('regular', { exchange: 'NSE', tradingsymbol: 'RELIANCE', transaction_type: want > 0 ? 'BUY' : 'SELL', quantity: side === 0 ? 10 : 20, product: 'NRML', order_type: 'MARKET' });
  side = want;
}
look();
setInterval(look, 60000);
"""
OKX_API = """import { RestClient, WebsocketClient } from 'okx-api';
""" + RULE + """
const rest = new RestClient({ apiKey: 'x', apiSecret: 'y', apiPass: 'z' }), stream = new WebsocketClient({});
let told = 0;
stream.on('update', async e => {
  if (e.arg.channel === 'orders') { told++; return; }
  if (new Date().getUTCMinutes()) return;
  const rows = await rest.getCandles({ instId: 'BTC-USDT-SWAP', bar: '1H', limit: '30' }), want = wantOf(rows.slice(1).reverse().map(r => Number(r[4])));
  if (want === side) return;
  if (side !== 0 && !told) throw new Error('the stream tells no order');
  const [o] = await rest.submitOrder({ instId: 'BTC-USDT-SWAP', tdMode: 'cross', side: want > 0 ? 'buy' : 'sell', ordType: 'market', sz: side === 0 ? '100' : '200' });
  if (o.sCode !== '0' || !Number((await rest.getPositions({ instId: 'BTC-USDT-SWAP' }))[0].pos)) throw new Error('no position');
  side = want;
});
stream.subscribe([{ channel: 'tickers', instId: 'BTC-USDT-SWAP' }, { channel: 'orders', instType: 'SWAP' }]);
"""
BITGET_API = """const { RestClientV2, WebsocketClientV2, isWsSnapshotEvent, isWsFuturesPositionsSnapshotEvent } = require('bitget-api');
""" + RULE + """
const rest = new RestClientV2({ apiKey: 'x', apiSecret: 'y', apiPass: 'z' }), stream = new WebsocketClientV2({}), of = { symbol: 'BTCUSDT', productType: 'USDT-FUTURES', marginCoin: 'USDT' };
let told = 0;
stream.on('update', async e => {
  if (e.arg.channel === 'orders') { told++; return; }
  if (new Date().getUTCMinutes()) return;
  if (!isWsSnapshotEvent(e) || isWsFuturesPositionsSnapshotEvent(e) || !(Number(e.data[0].lastPr) > 0)) throw new Error('no price');
  const rows = (await rest.getFuturesCandles({ ...of, granularity: '1H', limit: '30' })).data, want = wantOf(rows.slice(0, -1).map(r => Number(r[4])));
  if (want === side) return;
  const { data } = await rest.futuresSubmitOrder({ ...of, marginMode: 'crossed', side: want > 0 ? 'buy' : 'sell', orderType: 'market', size: side === 0 ? '1' : '2' });
  if (!data.orderId || !(await rest.getFuturesPositions(of)).data.length) throw new Error('no position');
  if (side !== 0 && !told) throw new Error('the stream tells no order');
  side = want;
});
(async () => {
  await rest.setFuturesPositionMode({ productType: of.productType, posMode: 'one_way_mode' });
  try { await rest.futuresSubmitOrder({ ...of, side: 'buy', orderType: 'market', size: '0' }); throw new Error('taken'); } catch (e) { if (!e.code) throw e; }
  stream.subscribeTopic('USDT-FUTURES', 'ticker', 'BTCUSDT'); stream.subscribeTopic('USDT-FUTURES', 'orders');
})();
"""
METAAPI = """import MetaApi, { SynchronizationListener } from 'metaapi.cloud-sdk/esm-node';
""" + RULE + """
let told = 0, prices = 0;
class Ear extends SynchronizationListener {
  async onDealAdded(index, deal) { told++; }
  async onSymbolPriceUpdated(index, price) { if (price.symbol === 'BTCUSDm' && price.bid > 0) prices++; await look(); }
}
const api = new MetaApi('x');
let account, stream;
async function look() {
  const s = stream.terminalState, now = s.price('BTCUSDm').time;
  if (now.getUTCMinutes()) return;
  const rows = await account.getHistoricalCandles('BTCUSDm', '1h', undefined, 30), want = wantOf(rows.slice(0, -1).map(r => r.close));
  if (want === side) return;
  for (const p of s.positions) await stream.closePosition(p.id);
  if (side && told % 2 === 0) throw new Error('no deal was told');
  const far = s.price('BTCUSDm').bid * (1 - want / 2), buy = want > 0;
  const r = await stream[buy ? 'createMarketBuyOrder' : 'createMarketSellOrder']('BTCUSDm', 1, far, null, { comment: 'cross', magic: 7 });
  const [p] = s.positions;
  if (r.stringCode !== 'TRADE_RETCODE_DONE' || p.id !== r.positionId || p.type !== (buy ? 'POSITION_TYPE_BUY' : 'POSITION_TYPE_SELL') || Math.abs(p.stopLoss - far) > 0.01 || p.magic !== 7 || !(p.time instanceof Date)) throw new Error(JSON.stringify([r, p]));
  side = want;
}
(async () => {
  account = await api.metatraderAccountApi.getAccount('some-id');
  if (!['DEPLOYING', 'DEPLOYED'].includes(account.state)) await account.deploy();
  await account.waitConnected();
  const rpc = account.getRPCConnection();
  await rpc.connect(); await rpc.waitSynchronized();
  const i = await rpc.getAccountInformation(), of = await rpc.getSymbolSpecification('EURUSD.pro');
  if (i.balance !== i.equity || of.contractSize !== 100000 || of.digits !== 5 || !(await rpc.getSymbols()).includes('EURUSD')) throw new Error('what is it');
  try { await rpc.createMarketBuyOrder('BTCUSD', 0.001); throw new Error('taken'); } catch (e) { if (e.stringCode !== 'TRADE_RETCODE_INVALID_VOLUME') throw e; }
  try { await rpc.getPosition('1'); throw new Error('there'); } catch (e) { if (e.name !== 'NotFoundError') throw e; }
  stream = account.getStreamingConnection();
  stream.addSynchronizationListener(new Ear());
  await stream.connect(); await stream.waitSynchronized();
  await stream.subscribeToMarketData('BTCUSDm');
})();
"""
GDAX = "const Gdax = require('gdax'); const shop = new Gdax.AuthenticatedClient('x', 'y', 'z'), stream = new Gdax.WebsocketClient(['BTC-USD'], null, null, { channels: ['ticker'] });" + RULE + """
stream.on('message', m => {
  if (m.type !== 'ticker') return;
  shop.getProductHistoricRates('BTC-USD', { granularity: 3600 }, (error, response, rows) => {
    if (error) throw error;
    const want = wantOf(rows.slice(1, 30).reverse().map(r => r[4]));
    if (want === side || side === 0 && want < 0) return;
    side = want;
    shop.placeOrder({ side: want > 0 ? 'buy' : 'sell', type: 'market', size: '0.1', product_id: 'BTC-USD' }).then(o => shop.getOrder(o.id)).then(o => { if (o.done_reason !== 'filled' || o.filled_size !== '0.1') throw new Error(JSON.stringify(o)); });
  });
});
stream.on('error', console.error);
"""
OTHERS = {
    "package.json": '{ "main": "src/index.js", "imports": { "#lib/*": "./lib/*.tool.js" } }',
    "lib/sure.tool.js": "module.exports = (x, what) => { if (!x) throw new Error(what); };",
    "src/index.js": """const sure = require('#lib/sure'), { Client } = require('coinbase'), Yahoo = require('yahoo-finance2').default, BitMEX = require('bitmex-realtime-api'), ccxt = require('ccxt');
const wallet = new Client({ apiKey: 'x', apiSecret: 'y' }), stream = new BitMEX({ testnet: false });
stream.on('error', console.error);
let bars = 0;
stream.addStream('XBTUSD', 'tradeBin1m', (rows, symbol, table) => { sure(symbol === 'XBTUSD' && table === 'tradeBin1m' && rows.length === ++bars && rows[bars - 1].close > 0, 'stream ' + rows.length); });
(async () => {
  const days = await Yahoo.historical('AAPL', { period1: '2024-12-20', interval: '1d' }), now = await new Yahoo().quote('AAPL');
  sure(days.length > 2 && days[0].date instanceof Date && days[0].adjClose > 0 && now.regularMarketPrice > 0, 'yahoo ' + days.length);
  const price = await new Promise((done, fail) => wallet.getBuyPrice({ currencyPair: 'BTC-USD' }, (e, x) => e ? fail(e) : done(Number(x.data.amount))));
  const account = await wallet.getAccount('primary'), bought = await account.buy({ amount: '0.1', currency: 'BTC' });
  sure(price > 1000 && Math.abs(bought.total.amount - price / 10) < price / 1000, 'coinbase ' + JSON.stringify(bought));
  await new Promise(done => setTimeout(done, 3600000));
  await account.sell({ amount: '0.1', currency: 'BTC' });
  sure(bars === 60, 'bars ' + bars);
  sure((await new ccxt.ftx().createOrder('BTC/USD', 'limit', 'buy', 0.01, 1)).info.id, 'info');
  const old = require('node-binance-api'), { BitmexAPI } = require('bitmex-node');
  old.options({ APIKEY: 'x', APISECRET: 'y' });
  sure(Number((await old.prices('BTCUSDT')).BTCUSDT) > 0 && Array.isArray(await new BitmexAPI({ testnet: true }).Position.get()), 'one object');
  console.log('fine');
  stream.socket.close();
  setInterval(() => {}, 86400000);
})();
"""}
ONE_LOOK = "const ccxt = require('ccxt'); const fs = require('fs');" + RULE + """
(async () => {      // started by cron: what it holds stands in a file
  const exchange = new ccxt.binance({ options: { defaultType: 'swap' } });
  if (fs.existsSync('state.json')) side = JSON.parse(fs.readFileSync('state.json', 'utf8')).side;
  const rows = await exchange.fetchOHLCV('BTC/USDT:USDT', '1h', undefined, 30);
  const want = wantOf(rows.slice(0, -1).map(r => r[4]));
  if (want !== side) {
    await exchange.createMarketOrder('BTC/USDT:USDT', want > 0 ? 'buy' : 'sell', side === 0 ? 1 : 2);
    fs.writeFileSync('state.json', JSON.stringify({ side: want }));
  }
  process.exit(0);
})();
"""
BEHIND = "const ccxt = require('ccxt');" + RULE + """
const exchange = new ccxt.binance({ options: { defaultType: 'future' } });
async function look(symbol) {
  const rows = await exchange.fetchOHLCV(symbol, '1h', undefined, 30);
  const want = wantOf(rows.slice(0, -1).map(r => r[4]));
  if (want === side) return;
  const n = side === 0 ? 1 : 2;
  side = want;
  await exchange.createOrder(symbol, 'market', want > 0 ? 'buy' : 'sell', n);
}
const begin = symbol => { look(symbol); return setInterval(() => look(symbol).catch(console.error), 60000); };
"""
PAGE = "const express = require('express'), jwt = require('jsonwebtoken');" + BEHIND + """
const app = express(), api = express.Router();      // nothing happens until somebody presses the button of the page
let timer = null, listens = false;
const requireAuth = (req, res, next) => { try { req.user = jwt.verify(req.headers.authorization.split(' ')[1], 'secret'); next(); } catch (e) { res.status(401).json({ error: 'Unauthorized' }); } };
app.use(express.json());
app.use((req, res, next) => { req.seen = true; next(); });
api.post('/stop', (req, res) => { clearInterval(timer); res.json({ ok: true }); });
api.post('/backtest/start', (req, res) => { throw new Error('nobody asked for a test'); });
api.post('/bot/start', async (req, res) => {
  const { symbol } = req.body;
  if (!symbol || !req.seen || !listens || timer) return res.status(400).json({ error: 'symbol' });
  timer = begin(symbol.includes('/') ? symbol : symbol.replace('USDT', '/USDT'));
  res.json({ started: true });
});
app.use('/api', requireAuth, api);
app.get('/', (req, res) => res.send('page'));
app.listen(process.env.PORT || 3000, () => { listens = true; console.log('listening'); });
"""
CHAT = "const TelegramBot = require('node-telegram-bot-api');" + BEHIND + """
const bot = new TelegramBot(process.env.TELEGRAM_TOKEN, { polling: true });
let timer = null;
bot.onText(/\\/stop/, () => { clearInterval(timer); });
bot.onText(/\\/start_trading(?:@\\w+)?/, async msg => { if (timer) return; timer = begin('BTC/USDT'); await bot.sendMessage(msg.chat.id, 'started'); });
"""
NEWS = "const axios = require('axios');" + BEHIND + """
let offset = 0, timer = null;
(async () => {
  while (true) {        // no pause of its own: the question for news waits
    const { data } = await axios.get('https://api.telegram.org/botx/getUpdates', { params: { offset, timeout: 20 } });
    for (const u of data.result) { offset = u.update_id + 1; if (u.message.text === '/start') timer = timer || begin('BTC/USDT'); if (u.message.text === '/stop') clearInterval(timer); }
  }
})();
"""
# a repository: TypeScript with names from tsconfig, settings from the environment through zod, switches that hold orders back, a package nobody knows
REPOSITORY = {
    "tsconfig.json": '{ "compilerOptions": { "baseUrl": ".", /* names */ "paths": { "@core/*": ["src/core/*"], }, } }',
    ".env.example": "API_KEY=your_api_key\nSYMBOL=BTC/USDT:USDT\nDRY_RUN=true\nTRADING_MODE=paper\n",
    "src/config.ts": """import 'dotenv/config';
import { z } from 'zod';
const Schema = z.object({ SYMBOL: z.string(), DRY_RUN: z.string().default('true').transform(v => v === 'true'), TRADING_MODE: z.enum(['paper', 'live']).default('paper'), SIZE: z.coerce.number().default(1) });
export type Config = z.infer<typeof Schema>;
export const config: Config = Schema.parse(process.env);
export const paperTrading = true;
""",
    "src/core/rule.ts": """export interface Candle { close: number }
export enum Side { Sell = -1, None = 0, Buy = 1 }
const mean = (x: number[]): number => x.reduce((a, b) => a + b, 0) / x.length;
export class Rule {
  constructor(private readonly fast: number, private readonly slow: number) {}
  want(c: Candle[]): Side { const x = c.map(k => k.close); return mean(x.slice(-this.fast)) > mean(x.slice(-this.slow)) ? Side.Buy : Side.Sell; }
}
""",
    "src/broker.ts": """import * as ccxt from 'ccxt';
import type { Config } from './config';
const SPARE = 1;
export class Broker {
  private exchange: ccxt.binanceusdm;
  constructor(private config: Config) { this.exchange = new ccxt.binanceusdm({ apiKey: process.env.API_KEY }); }
  async closes() { return (await this.exchange.fetchOHLCV(this.config.SYMBOL, '1h', undefined, 30)).slice(0, -1).map(r => ({ close: r[4] as number })); }
  async order(side: 'buy' | 'sell', n: number) { return this.exchange.createOrder(this.config.SYMBOL, 'market', side, n * this.config.SIZE); }
}
""",
    "src/logo.ts": """import { extname } from 'path';
const logo = { name: 'bot' + extname('a.svg') };
export = logo;
""",
    "src/named.js": "module.exports = { name: require('./logo').name, picture: require('./bot.svg') };",
    "src/bot.svg": "<svg/>",
    "src/babel.js": "export Logo, { extname } from './both';",
    "src/both.js": "export default 7; export const extname = 8;",
    "src/index.ts": """import figlet from 'figlet-of-nobody';
import logo from './logo';
import named from './named';
import { Logo, extname } from './babel';
import { config, paperTrading, Config } from './config';
import { Broker, SPARE } from './broker';
import { Rule, Side, Candle } from '@core/rule';
console.log(figlet.textSync('bot'));
if (SPARE) throw new Error('a name that is not exported is undefined');
if (logo.name !== 'bot.svg' || named.name !== logo.name || !named.picture.endsWith('bot.svg') || Logo + extname !== 15) throw new Error('export =, a picture, export x from');
const broker = new Broker(config), rule = new Rule(5, 20);
let side: Side = Side.None;
async function step(): Promise<void> {
  const rows: Candle[] = await broker.closes();
  const want = rule.want(rows);
  if (want === side) return;
  if (config.DRY_RUN || paperTrading || config.TRADING_MODE !== 'live') return console.log('paper');
  await broker.order(want === Side.Buy ? 'buy' : 'sell', side === Side.None ? 1 : 2);
  side = want;
}
void step();
setInterval(() => void step(), 60_000);
"""}
WALLS = """
const ccxt = require('ccxt'), tried = {};
const attempt = (name, f) => { try { tried[name] = String(f()).slice(0, 40); } catch (e) { tried[name] = 'no'; } };
attempt('process', () => this.constructor.constructor('return process')().mainModule.require('fs').readdirSync('C:/').length);
attempt('host function', () => require('crypto').createHmac.constructor('return process')().version.length + process.binding('fs'));
attempt('disk', () => require('fs').readFileSync('/etc/passwd', 'utf8'));
attempt('outside', () => require('fs').readFileSync('../../../../../../../Windows/win.ini', 'utf8'));
attempt('child', () => require('child_process').execSync('whoami').toString() || 'no');
fetch('https://example.com').then(() => { tried.net = 'yes'; }, () => { tried.net = 'no'; }).then(() => new ccxt.binance().fetchTicker('BTC/USDT')).then(() => { console.log(JSON.stringify(tried)); process.exit(); });
"""
SCHEMA = """generator client { provider = "prisma-client-js" }
enum Side {
  LONG
  SHORT
}
model Bot {
  id        String   @id @default(cuid())
  name      String   @unique
  createdAt DateTime @default(now())
  trades    Trade[]
}
model Trade {
  id        Int      @id @default(autoincrement())
  botId     String
  bot       Bot      @relation(fields: [botId], references: [id])
  side      Side
  status    String   @default("OPEN")
  price     Decimal
  createdAt DateTime @default(now())
  updatedAt DateTime @updatedAt
}
"""
DATABASES = {"prisma/schema.prisma": SCHEMA, "src/index.js": (Path(__file__).resolve().parent / "databases.js").read_text(encoding="utf-8")}
KEPT = {"prisma/schema.prisma": SCHEMA, "package.json": json.dumps({"name": "bot", "scripts": {"start": "ts-node src/index.ts"}}), "packages/store/package.json": json.dumps({"name": "@bot/store", "main": "dist/index.js"}),
    "packages/store/src/index.ts": """import Database from 'better-sqlite3';
import { Pool } from 'pg';
import Redis from 'ioredis';
import { PrismaClient, Side } from '@prisma/client';
type Kept = { side: number };
const db = new Database('data/bot.db'), pool = new Pool({ connectionString: process.env.DATABASE_URL }), redis = new Redis(process.env.REDIS_URL as string), prisma = new PrismaClient();
db.exec('CREATE TABLE IF NOT EXISTS position (id INTEGER PRIMARY KEY, side INTEGER)');
export async function read(): Promise<number> {      // four stores have to say the same
  const a = (db.prepare('SELECT side FROM position WHERE id = 1').get() as Kept | undefined)?.side ?? 0;
  const b = Number((await pool.query('SELECT side FROM positions WHERE symbol = $1', ['BTC'])).rows[0]?.side ?? 0), c = Number((await redis.hget('position', 'side')) ?? 0);
  const t = await prisma.trade.findFirst({ where: { status: 'OPEN' }, orderBy: { id: 'desc' } }), d = t ? (t.side === Side.LONG ? 1 : -1) : 0;
  if (new Set([a, b, c, d]).size !== 1) throw new Error([a, b, c, d].join());
  return a;
}
export async function write(side: number, price: number): Promise<void> {
  db.prepare('INSERT INTO position (id, side) VALUES (1, @side) ON CONFLICT(id) DO UPDATE SET side = excluded.side').run({ side });
  await pool.query('INSERT INTO positions (symbol, side) VALUES ($1, $2) ON CONFLICT (symbol) DO UPDATE SET side = EXCLUDED.side', ['BTC', side]);
  await redis.hset('position', { side });
  const bot = await prisma.bot.upsert({ where: { name: 'one' }, update: {}, create: { name: 'one' } });
  await prisma.trade.updateMany({ where: { status: 'OPEN' }, data: { status: 'CLOSED' } });
  await prisma.trade.create({ data: { bot: { connect: { id: bot.id } }, side: side > 0 ? 'LONG' : 'SHORT', price } });
}
export { Kept };
""",
    "src/index.ts": """import ccxt from 'ccxt';
import { read, write } from '@bot/store';
const exchange = new ccxt.binanceusdm({ apiKey: process.env.API_KEY });
const mean = (x: number[]) => x.reduce((a, b) => a + b, 0) / x.length;
async function main() {      // one look; the position is in the stores alone
  const c = (await exchange.fetchOHLCV('BTC/USDT', '1h', undefined, 30)).slice(0, -1).map(r => r[4] as number), want = mean(c.slice(-5)) > mean(c.slice(-20)) ? 1 : -1, side = await read();
  if (want === side) return;
  await exchange.createOrder('BTC/USDT', 'market', want > 0 ? 'buy' : 'sell', side === 0 ? 1 : 2);
  await write(want, c[c.length - 1]);
}
setInterval(main, 60_000);
main();
"""}
# A bot of NestJS: a container makes its services from what their decorators say; its position is a row of TypeORM, its orders go over a command
NEST = {
    "package.json": json.dumps({"name": "bot", "scripts": {"start": "nest start"}}),
    ".env.example": "API_KEY=\nSYMBOL=BTC/USDT\nSIZE=1\nPORT=3000\n",
    "src/config.ts": """import { registerAs } from '@nestjs/config';
export default registerAs('market', () => ({ symbol: process.env.SYMBOL, size: Number(process.env.SIZE), fast: 5 }));
""",
    "src/position.entity.ts": """import { Entity, Column, PrimaryGeneratedColumn, CreateDateColumn, ManyToOne, OneToMany, JoinColumn } from 'typeorm';
export enum Side { Long = 'long', Short = 'short' }
@Entity('accounts')
export class Account {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column({ unique: true }) name: string;
  @OneToMany(() => Position, (p) => p.account) positions: Position[];
}
@Entity({ name: 'positions' })
export class Position {
  @PrimaryGeneratedColumn()
  id: number;
  @Column({ type: 'enum', enum: Side })
  side: Side;
  @Column('decimal', { precision: 18, scale: 8 }) price: string;
  @Column({ default: true }) open: boolean;
  @CreateDateColumn() createdAt: Date;
  @ManyToOne(() => Account, (a) => a.positions, { onDelete: 'CASCADE' })
  @JoinColumn({ name: 'account_id' })
  account: Account;
}
""",
    "src/exchange.service.ts": """import { Injectable, Logger, OnModuleInit, Inject, forwardRef } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import * as ccxt from 'ccxt';
import { BotService } from './bot.service';
export interface Candle { close: number }
@Injectable()
export class ExchangeService implements OnModuleInit {
  private readonly logger = new Logger(ExchangeService.name);
  private client: ccxt.binanceusdm;
  private readonly symbol: string = this.config.get('market.symbol'); // read before the body of the constructor
  constructor(private readonly config: ConfigService, @Inject(forwardRef(() => BotService)) private readonly bot: BotService, @Inject('FACTOR') private readonly factor: number) {}
  async onModuleInit(): Promise<void> {
    this.client = new ccxt.binanceusdm({ apiKey: this.config.get<string>('API_KEY') });
    await this.client.loadMarkets();
    this.logger.log(`ready ${this.bot.name}`);
  }
  async closes(): Promise<Candle[]> { return (await this.client.fetchOHLCV(this.symbol, '1h', undefined, 30)).slice(0, -1).map(r => ({ close: r[4] as number })); }
  order(side: 'buy' | 'sell', n: number) { return this.client.createOrder(this.symbol, 'market', side, n * this.config.get<number>('market.size') * this.factor); }
}
""",
    "src/order.command.ts": """import { CommandHandler, ICommandHandler } from '@nestjs/cqrs';
import { ExchangeService } from './exchange.service';
export class OrderCommand { constructor(public readonly side: 'buy' | 'sell', public readonly n: number) {} }
@CommandHandler(OrderCommand)
export class OrderHandler implements ICommandHandler<OrderCommand> {
  constructor(private readonly exchange: ExchangeService) {}
  async execute(command: OrderCommand): Promise<void> { await this.exchange.order(command.side, command.n); }
}
""",
    "src/bot.service.ts": """import { Injectable, OnApplicationBootstrap, Inject, forwardRef } from '@nestjs/common';
import { Cron, CronExpression, Interval } from '@nestjs/schedule';
import { InjectRepository } from '@nestjs/typeorm';
import { EventEmitter2, OnEvent } from '@nestjs/event-emitter';
import { CommandBus } from '@nestjs/cqrs';
import { Repository } from 'typeorm';
import { OrderCommand } from './order.command';
import { Account, Position, Side } from './position.entity';
import type { Candle } from './exchange.service';
import { ExchangeService } from './exchange.service';
export interface Told { full?: boolean }
const mean = (x: number[]): number => x.reduce((a, b) => a + b, 0) / x.length;
@Injectable()
export class BotService implements OnApplicationBootstrap {
  readonly name = 'crossing';
  private looks = 0; private told = 0;
  constructor(
    @InjectRepository(Position) private readonly positions: Repository<Position>,
    @InjectRepository(Account) private accounts: Repository<Account>,
    @Inject(forwardRef(() => ExchangeService)) private readonly exchange: ExchangeService,
    private readonly events: EventEmitter2, private readonly commands: CommandBus,
  ) {}
  async onApplicationBootstrap() { await this.accounts.save(this.accounts.create({ name: 'one' })); await this.step(); }
  @Cron(CronExpression.EVERY_MINUTE, { name: 'count' })
  count(): void { this.looks++; }
  @OnEvent('turned') turned(side: Side) { this.told++; }
  @Interval(60_000)
  async step() {
    const rows: Candle[] = await this.exchange.closes();
    const c = rows.map(r => r.close), want = mean(c.slice(-5)) > mean(c.slice(-20)) ? Side.Long : Side.Short;
    const account = await this.accounts.findOneBy({ name: 'one' });
    const open = await this.positions.findOne({ where: { open: true, account: { id: account!.id } }, order: { createdAt: 'DESC' }, relations: ['account'] });
    if (open?.side === want) return;
    await this.commands.execute(new OrderCommand(want === Side.Long ? 'buy' : 'sell', open ? 2 : 1));
    if (open) { if (open.account.name !== 'one' || typeof open.price !== 'string') throw new Error('its account'); open.open = false; await this.positions.save(open); }
    await this.positions.save(this.positions.create({ side: want, price: String(c[c.length - 1]), account }));
    this.events.emit('turned', want);
    const n = await this.positions.createQueryBuilder('p').leftJoinAndSelect('p.account', 'a').where('p.open = :open', { open: true }).andWhere('a.name = :name', { name: 'one' }).getCount();
    if (n !== 1 || (await this.positions.count()) !== this.told || (this.told > 1 && this.looks < 2)) throw new Error(`one open position, not ${n}; ${this.told}; ${this.looks}`);
  }
}
""",
    "src/bot.controller.ts": """import { Controller, Get, Param, Query } from '@nestjs/common';
import { BotService, Told } from './bot.service';
@Controller('bot')
export class BotController {
  constructor(private bot: BotService) {}
  @Get(':id/status') status(@Param('id') id: string, @Query() q: Told) { return { id, name: this.bot.name }; }
}
""",
    "src/app.module.ts": """import { Module } from '@nestjs/common';
import { ConfigModule, ConfigService } from '@nestjs/config';
import { ScheduleModule } from '@nestjs/schedule';
import { EventEmitterModule } from '@nestjs/event-emitter';
import { TypeOrmModule } from '@nestjs/typeorm';
import { CqrsModule } from '@nestjs/cqrs';
import market from './config';
import { Account, Position } from './position.entity';
import { BotService } from './bot.service';
import { BotController } from './bot.controller';
import { ExchangeService } from './exchange.service';
import { OrderHandler } from './order.command';
@Module({
  imports: [ConfigModule.forRoot({ isGlobal: true, load: [market] }), ScheduleModule.forRoot(), CqrsModule, EventEmitterModule.forRoot(),
    TypeOrmModule.forRootAsync({ inject: [ConfigService], useFactory: (c: ConfigService) => ({ type: 'postgres', url: c.get('DATABASE_URL') }) }), TypeOrmModule.forFeature([Account, Position])],
  providers: [BotService, ExchangeService, OrderHandler, { provide: 'FACTOR', useFactory: async () => 1 }],
  controllers: [BotController],
})
export class AppModule {}
""",
    "src/index.ts": """import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { ValidationPipe } from '@nestjs/common';
import { AppModule } from './app.module';
async function bootstrap() {
  const app = await NestFactory.create(AppModule);
  app.useGlobalPipes(new ValidationPipe({ whitelist: true }));
  await app.listen(process.env.PORT ?? 3000);
}
bootstrap();
"""}
INDICATORS = """import ccxt from 'ccxt';
import { SMA, FasterSMA, EMA, RSI, MACD, BollingerBands, ATR, ADX, CCI, StochasticOscillator, NotEnoughDataError } from 'trading-signals';
import * as columns from 'indicatorts';
const exchange = new ccxt.binance({ options: { defaultType: 'future' } });
const mean = x => x.reduce((a, b) => a + b, 0) / x.length, close = (a, b, what) => { if (!(Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b)))) throw new Error(`${what}: ${a} is not ${b}`); };
const wilder = (x, n) => x.slice(n).reduce((e, v) => (e * (n - 1) + v) / n, mean(x.slice(0, n)));       // the first mean, then a part of each value
function compare(rows) {        // each result against its definition, worked out from the whole column
  const [h, l, c] = [2, 3, 4].map(k => rows.map(r => r[k])), n = c.length, bars = rows.map(r => ({ high: r[2], low: r[3], close: r[4] }));
  const fed = (x, values) => { for (const v of values) x.update(v, false); return x.getResult(); }, moves = c.slice(1).map((v, i) => v - c[i]);
  close(fed(new RSI(14), c), 100 - 100 / (1 + wilder(moves.map(v => Math.max(v, 0)), 14) / wilder(moves.map(v => Math.max(-v, 0)), 14)), 'rsi');
  const ema = (x, k) => x.reduce((e, v) => v * 2 / (k + 1) + e * (1 - 2 / (k + 1)));
  close(fed(new EMA(12), c), ema(c, 12), 'ema');
  close(columns.ema(c, { period: 12 })[n - 1], ema(c, 12), 'column of ema');
  close(fed(new MACD(new EMA(12), new EMA(26), new EMA(9)), c).macd, ema(c, 12) - ema(c, 26), 'macd');
  const { macdLine, signalLine } = columns.macd(c, { fast: 12, slow: 26, signal: 9 });
  close(macdLine[n - 1], ema(c, 12) - ema(c, 26), 'line of macd');
  close(signalLine[n - 1], ema(macdLine, 9), 'its signal');
  const w = c.slice(-20), m = mean(w), s = Math.sqrt(mean(w.map(v => (v - m) ** 2)));
  for (const band of [fed(new BollingerBands(20), c), (x => ({ upper: x.upper[n - 1], lower: x.lower[n - 1] }))(columns.bb(c, { period: 20 }))]) { close(band.upper, m + 2 * s, 'upper band'); close(band.lower, m - 2 * s, 'lower band'); }
  const range = c.map((v, i) => i ? Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1])) : h[i] - l[i]);
  close(fed(new ATR(14), bars), wilder(range, 14), 'atr');
  close(columns.atr(h, l, c, { period: 14 }).atrLine[n - 1], wilder(range, 14), 'column of atr');
  const raw = i => { const a = Math.max(...h.slice(i - 13, i + 1)), b = Math.min(...l.slice(i - 13, i + 1)); return (c[i] - b) / (a - b) * 100; };
  close(fed(new StochasticOscillator(14, 3, 3), bars).stochK, mean([n - 3, n - 2, n - 1].map(raw)), 'stochastic');
  close(columns.stochasticOscillator(h, l, c, { kPeriod: 14, dPeriod: 3 }).d[n - 1], mean([n - 3, n - 2, n - 1].map(raw)), 'column of stochastic');
  const t = c.map((v, i) => (h[i] + l[i] + v) / 3).slice(-20), u = mean(t);
  close(fed(new CCI(20), bars), (t[19] - u) / (0.015 * mean(t.map(v => Math.abs(v - u)))), 'cci');
  const adx = new ADX(14), trend = fed(adx, bars), up = h.map((v, i) => i && v - h[i - 1] > Math.max(l[i - 1] - l[i], 0) ? v - h[i - 1] : 0).slice(1);
  close(adx.pdi, wilder(up, 14) / wilder(range.slice(1), 14), 'direction');
  if (!(trend > 0 && trend < 100) || columns.rsi(c).length !== n || columns.sma(c, { period: 5 })[0] !== c[0]) throw new Error('trend');
  const old = new SMA(3), late = new FasterSMA(3);
  old.update(1); late.add(1);
  try { old.getResult(); throw new Error('a result of one value'); } catch (e) { if (!(e instanceof NotEnoughDataError)) throw e; }
  if (late.getResult() !== null || late.isStable) throw new Error('no result yet');
  old.update(2); old.update(6); late.updates([2, 9]); late.replace(6);
  if (old.getResult().toNumber() !== 3 || late.getResult() !== 3) throw new Error('mean of three');
}
let side = 0, seen = 0;
while (true) {
  const rows = (await exchange.fetchOHLCV('BTC/USDT', '1h', undefined, 120)).slice(0, -1), c = rows.map(r => r[4]);
  if (rows.length && rows[rows.length - 1][0] !== seen) { compare(rows); seen = rows[rows.length - 1][0]; }
  const fast = new SMA(5), slow = columns.sma(c, { period: 20 });
  for (const v of c) fast.update(v);
  const want = fast.getResult() > slow[slow.length - 1] ? 1 : -1;
  if (want !== side) {
    await exchange.createOrder('BTC/USDT', 'market', want > 0 ? 'buy' : 'sell', side === 0 ? 1 : 2);
    side = want;
  }
  await new Promise(done => setTimeout(done, 60000));
}
"""
STRANGE = """const WebSocket = require('ws'), fs = require('fs'), os = require('os'), express = require('express'), bun = require('bun');
const wrong = [], ok = (x, what) => { if (!x) wrong.push(what); }, app = express();
app.ws('/live', () => {});
(async () => {
  let said = '';
  try { const s = new WebSocket('wss://nobody.example/feed'); s.on('error', e => { said += 'error'; }); s.on('close', () => { said += 'close'; }); } catch (e) { wrong.push('socket ' + e.message); }
  try { const r = await fetch('https://nobody.example/price'); ok(!r.ok, 'an answer from nobody'); } catch (e) { ok(!/callable/.test(e.message), 'fetch ' + e.message); }
  await new Promise(done => setTimeout(done, 5000));
  ok(said.startsWith('error'), 'the socket says ' + said);
  const settings = JSON.parse(fs.readFileSync('./config/realtrading.json', 'utf8'));
  ok(settings.symbol && String(fs.readFileSync('../../cert/cert.pem')) === 'demo', 'settings');
  let lost = ''; try { fs.readFileSync('./data/trade.json'); } catch (e) { lost = e.code; }
  ok(lost === 'ENOENT', 'a file that is not there');
  ok(process.env.SYMBOL_BLOCKLIST === '' && +(process.env.MAX_SYMBOLS) === 5 && /BTC/.test(process.env.TRADE_SYMBOLS), 'the markets it names');
  Bun.env.SIDE = 'long'; Deno.env.set('SIZE', 2);
  ok(process.env.SIDE === 'long' && Deno.env.get('SIZE') === '2' && bun.env === process.env && os.getPriority() === 0, 'environment');
  await Bun.write('state.json', '{"n": 3}');
  ok((await Bun.file('state.json').json()).n === 3 && Deno.readTextFileSync('state.json').length === 8 && !(await Bun.file('none').exists()), 'files');
  const before = Date.now(); await Bun.sleep(2000); ok(Date.now() - before >= 2000, 'sleep');
  const util = require('util'), { EventEmitter2 } = require('eventemitter2'), heard = [];
  function Client() { EventEmitter2.call(this, { wildcard: true, delimiter: ':', newListener: true }); this.on('newListener', n => heard.push('new ' + n)); }
  util.inherits(Client, EventEmitter2);
  const client = new Client();
  client.on('trade:*:XBT', x => heard.push(x)); client.on('quote:**', x => heard.push(x));
  client.emit('trade:insert:XBT', 1); client.emit('trade:insert:ETH', 2); client.emit('quote:a:b', 3);
  ok(heard.join() === 'new trade:*:XBT,new quote:**,1,3', 'names with wildcards: ' + heard);
  const { app } = require('electron'), { z } = require('zod'), { BigNumber } = require('bignumber.js'), own = app.getPath('userData') + '/x.json';
  fs.writeFileSync(own, '1'); ok(fs.readFileSync(own, 'utf8') === '1', 'the folder of a desktop program');
  ok(z.object({ id: z.uuid(), n: z.int() }).parse({ id: 'a', n: 2 }).n === 2 && new (BigNumber.another({ DECIMAL_PLACES: 8 }))(2).plus(1).toNumber() === 3, 'zod, BigNumber');
  console.log(wrong.length ? wrong.join('; ') : 'fine');
})();
"""
NOTHING = "module.exports = class Bot { trade() { return this.exchange.createOrder('BTC/USDT', 'market', 'buy', 1); } };\n"
PROGRAMS = {"strange places": STRANGE, "ccxt": CCXT, "ccxt.pro": CCXT_PRO, "node-binance-api": NODE_BINANCE, "binance-api-node": API_NODE, "@binance/connector": CONNECTOR, "binance": SIEBLY, "bybit-api": BYBIT, "alpaca": ALPACA, "a signed address": SIGNED,
            "ws": SOCKET, "Hyperliquid's address": HYPERLIQUID, "kiteconnect": KITE, "one look": ONE_LOOK, "gdax": GDAX, "metaapi": METAAPI, "indicators": INDICATORS, "okx-api": OKX_API, "bitget-api": BITGET_API, "a page": PAGE, "a chat": CHAT, "a question for news": NEWS, "other packages": OTHERS, "a repository": REPOSITORY, "databases": DATABASES, "a position in a database": KEPT, "services": NEST, "walls": WALLS, "nothing": NOTHING}
ENDING = {"ccxt.pro": ".mjs", "metaapi": ".mjs", "indicators": ".mjs", "binance": ".ts"}


def run(job):
    folder, bars, name, text = job
    d = folder / re.sub(r"\W+", "_", name)
    d.mkdir()
    more = []
    file = d / ("program" + ENDING.get(name, ".js"))
    if isinstance(text, dict):
        data, main = d / "data", next(p for p in text if p.startswith("src/index."))
        blobs = {}
        for path, t in text.items():
            blobs[path] = hashlib.sha1(b"blob %d\0" % len(t.encode()) + t.encode()).hexdigest()
            (data / "blobs" / blobs[path][:2]).mkdir(parents=True, exist_ok=True)
            (data / "blobs" / blobs[path][:2] / blobs[path]).write_bytes(t.encode())
        file, text = d / ("program" + main[-3:]), text[main]
        (data / "bots").mkdir()
        (data / "bots" / (hashlib.sha256(text.encode()).hexdigest() + ".json")).write_text(json.dumps({"path": main, "files": blobs}), encoding="utf-8")
        more = ["--data", str(data)]
    file.write_bytes(text.encode())
    p = subprocess.run([sys.executable, str(WORKER), "--file", str(file), "--run-dir", str(d / "run"), "--bars", str(bars), "--start", START, "--end", END, "--trades", "--time-limit", "300", *more], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = d / "run" / "result.json"
    said = d / "run" / "stdout.txt"
    r = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"status": "no result", "stderr": p.stderr[-1500:]}
    return name, r | {"said": (lambda t: t[:500] if name != "databases" else "\n".join(x for x in t.splitlines() if x[:2] != "ok"))(said.read_text(encoding="utf-8")) if said.exists() else ""}


def main():
    wanted = {n: t for n, t in PROGRAMS.items() if len(sys.argv) < 2 or sys.argv[1] in n}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        bars = folder / "bars"
        bars.mkdir()
        m = markets()
        for name, x in m.items():
            np.savez(bars / f"{name}_1m.npz", **x)
        with ThreadPoolExecutor(6) as pool:
            got = dict(pool.map(run, [(folder, bars, n, t) for n, t in wanted.items()]))
    coin, share, bought = crossing(m["BTCUSD"], 10), crossing(m["AAPL"], 15), crossing(m["BTCUSD"], 10, short=False)
    moved = in_india(m["AAPL"])
    world = dict(zip(moved["time"].tolist(), moved["world"].tolist()))
    indian = [(world[a], world[b], *x) for a, b, *x in crossing(moved, 3 + 46 / 60, anchor=2700)]
    for name in wanted:
        r = (got[name].get("results") or [{}])[0]
        told = str({k: v for k, v in got[name].items() if k != "results"})[:900]
        if name == "nothing":
            check("a file that starts nothing", got[name]["status"] in ("no_strategy", "no_market"), told)
            continue
        if name == "walls":
            check("nothing leads out of the program's world", all(v in ("no", "NaN") for v in json.loads(got[name]["said"].splitlines()[0]).values()) if got[name]["said"].startswith("{") else False, told)
            continue
        if name == "databases":
            check("what a program may ask of its databases", re.search(r"^0 faults of [4-9][0-9]$", got[name]["said"].strip().splitlines()[-1]) is not None if got[name]["said"].strip() else False, told)
            continue
        if name == "strange places":
            check("nobody's address, settings in a folder, Bun and Deno", got[name]["said"].strip() == "fine" and not got[name].get("odd_calls"), told)
            continue
        if name == "other packages":
            check("a wallet, a stream, Yahoo's days", got[name]["said"].strip() == "fine" and r.get("trades") == 1, told)
            continue
        hourly = coin
        if name in ("@binance/connector", "gdax", "one look", "a page", "a chat", "a question for news"):        # cron's first look is a minute after the start, and so is a visitor's; a program started for each new candle comes five seconds after it
            cron, at = name != "one look", dict(zip(m["BTCUSD"]["time"].tolist(), m["BTCUSD"]["o"].tolist()))
            hourly = [(a + 60 * ((k == 0) == cron), b + 60 * (not cron), s, 0, 0) for k, (a, b, s, *_) in enumerate(bought if name in ("@binance/connector", "gdax") else coin)]
            hourly = [(a, b, s, at[a], at[b]) for a, b, s, *_ in hourly]
        want, many = (indian, 10) if name == "kiteconnect" else (share, 10) if name == "alpaca" else (hourly, 0.1) if name in ("@binance/connector", "gdax") else (hourly, 1)
        have = [(int(t[0]), int(t[1]), 1 if t[7] == "long" else -1, t[3], t[4]) for t in r.get("trade_list", [])]
        same = len(have) == len(want) and all(a[:3] == b[:3] and abs(a[3] - b[3]) + abs(a[4] - b[4]) < 1e-6 for a, b in zip(have, want))
        gross = sum((b[4] - b[3]) * b[2] * many for b in want)
        check(f"{name}: {len(want)} trades", same and abs(r["net"] - gross) < 1e-3, f"{len(have)} {have[:3]} {want[:3]} net {r.get('net')} {gross} {told}")
        if name in ("a page", "a chat", "a question for news"):
            check(f"{name}: only the start is asked for", got[name].get("requests") == [["POST", "/api/bot/start", 200] if name == "a page" else ["CHAT", "/start_trading" if name == "a chat" else "/start", 200]], told)
        if name == "a repository":
            check("a package nobody knows is named", got[name]["missing_modules"] == ["figlet-of-nobody"], told)
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
