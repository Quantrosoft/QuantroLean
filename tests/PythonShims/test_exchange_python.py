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
"""test_exchange_python.py: programs that trade through the client of an exchange or a broker (run_exchange_python.py, exchange.py and the
clients' stand-ins) against figures computed here from the same minutes.

    python test_exchange_python.py

Made-up markets of 45 days: coins that trade round the clock, shares with the sessions of the New York exchange, a currency pair with its weekends. One rule - the crossing
of two averages of closed hourly candles - is written once for every client; each has to make the very trades this file computes. The fills of
single orders are checked on an account of their own, in this process."""
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

SHIMS = Path(__file__).resolve().parents[2] / "src/Shims/Python"
sys.path.insert(0, str(SHIMS))
from quantrolean_shims import addresses, alpaca_names, asked, binance_names, calendars, ccxt_names, exchange as ex, coin_names, coinbase_names, futu_names, fxcm_names, gate_names, iq_names, shoonya_names, hyperliquid_names, ib_names, india_names, metaapi_names, oanda_names, okx_names, robin_names, venue_names, xt_names  # noqa: E402

WORKER = SHIMS / "quantrolean_shims/run_exchange_python.py"
FAILS = []
BEGIN = int(pd.Timestamp("2025-01-01").timestamp())
START, END = "2025-01-07", "2025-02-12"


def check(name, fine, text=""):
    print("ok  " if fine else "FAIL", name, "" if fine else text)
    if not fine:
        FAILS.append(name)


def minutes(t, first, seed):
    rng = np.random.default_rng(seed)
    n = len(t)
    c = first * np.exp(np.cumsum(rng.normal(0, 0.0006, n)))
    o = np.r_[c[0], c[:-1]] * np.exp(rng.normal(0, 0.0001, n))
    h, low = np.maximum(o, c) * (1 + rng.uniform(0, 0.0004, n)), np.minimum(o, c) * (1 - rng.uniform(0, 0.0004, n))
    return {"time": t, "o": o, "h": h, "l": low, "c": c, "v": rng.integers(1, 90, n).astype(float)}


def markets():
    coin = BEGIN + 60 * np.arange(45 * 1440)
    days = [ex.session((pd.Timestamp("2025-01-01") + pd.Timedelta(days=k)).date()) for k in range(45)]
    share = np.concatenate([np.arange(int(s[0]), int(s[1]), 60) for s in days if s])
    wall = pd.to_datetime(coin, unit="s", utc=True).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
    pair = minutes(coin[np.asarray(wall.weekday < 5)], 1.1, 5)
    pair |= {k: np.round(pair[k], 5) for k in "ohlc"}
    return {"EURUSD": pair, "BTCUSD": minutes(coin, 20000.0, 1), "ETHUSD": minutes(coin, 1500.0, 2), "AAPL": minutes(share, 200.0, 3), "SPY": minutes(share, 500.0, 4)}


def in_india(m):
    """New York's session at India's hours, 9:15 to 15:30; the moments in the world"""
    there = pd.to_datetime(m["time"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None)
    keep = np.asarray(there.hour * 60 + there.minute) < 570 + 375
    return {k: v[keep] for k, v in m.items()} | {"time": np.asarray((there - pd.Timedelta(hours=5, minutes=45)).astype("int64") // 10 ** (9 if there.dtype == "datetime64[ns]" else 0))[keep], "world": m["time"][keep]}


def in_shanghai(m):
    """the first four hours of New York's session at Shanghai's, 9:30 to 11:30 and 13:00 to 15:00; the moments in the world"""
    there = pd.to_datetime(m["time"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None)
    since = np.asarray(there.hour * 60 + there.minute) - 570
    keep = (since >= 0) & (since < 240)
    day = np.asarray((there.normalize() - pd.Timestamp(0)).days)
    return {k: v[keep] for k, v in m.items()} | {"time": (day * 86400 + 5400 + since * 60 + (since >= 120) * 5400)[keep], "world": m["time"][keep]}


def in_hong_kong(m):
    """the first five and a half hours of New York's session at Hong Kong's, 9:30 to 12:00 and 13:00 to 16:00; the moments in the world"""
    there = pd.to_datetime(m["time"], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None)
    since = np.asarray(there.hour * 60 + there.minute) - 570
    keep = (since >= 0) & (since < 330)
    day = np.asarray((there.normalize() - pd.Timestamp(0)).days)
    return {k: v[keep] for k, v in m.items()} | {"time": (day * 86400 + 5400 + since * 60 + (since >= 150) * 3600)[keep], "world": m["time"][keep]}


def crossing(m, hour, short=True, anchor=0, shanghai=False):
    """[(entry, exit, quantity, entry price, exit price)] of the crossing from START on, at the first moment that knows a closed candle; `shanghai`: its noon, and
    what was bought today is sold tomorrow"""
    t = m["time"]
    key = (t - anchor - (5400 * (t % 86400 >= 18000) if shanghai else 0)) // 3600
    first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    close = m["c"][np.r_[first[1:], len(t)] - 1]
    begin, end = pd.Timestamp(START).timestamp() + hour * 3600, pd.Timestamp(END).timestamp()
    side, since, out = 0, None, []
    i = max(int(np.searchsorted(t, begin)), 0)
    if t[i] > begin:
        i -= 1          # the price of the moment the program begins
    while i < len(t) and t[i] < end:
        k = int(np.searchsorted(first, i, side="right")) - 1        # the candle under way
        if k >= 20:
            want = 1 if close[k - 5:k].mean() > close[k - 20:k].mean() else -1 if short else 0
            if want != side and not (shanghai and side and t[i] // 86400 == since[0] // 86400):
                if side:
                    out.append((since[0], int(t[i]), side, since[1], m["o"][i]))
                side, since = want, (int(t[i]), m["o"][i])
        i = int(first[k + 1]) if k + 1 < len(first) else len(t)
    return out


AVERAGES = """
def want_of(c):
    return 1 if sum(c[-5:]) / 5 > sum(c[-20:]) / 20 else -1
side = 0
"""
CCXT = """import ccxt, time
""" + AVERAGES + """
exchange = ccxt.binance({'apiKey': 'x', 'secret': 'y', 'options': {'defaultType': 'future'}})
while True:
    c = [r[4] for r in exchange.fetch_ohlcv('BTC/USDT', '1h', limit=30)[:-1]]
    want = want_of(c)
    if want != side:
        exchange.create_order('BTC/USDT', 'market', 'buy' if want > 0 else 'sell', 1 if side == 0 else 2)
        side = want
    time.sleep(60)
"""
LOOK = AVERAGES + """
exchange = ccxt.binance({'options': {'defaultType': 'future'}})
def look(symbol='BTC/USDT'):
    global side
    want = want_of([r[4] for r in exchange.fetch_ohlcv(symbol, '1h', limit=30)[:-1]])
    if want != side:
        exchange.create_order(symbol, 'market', 'buy' if want > 0 else 'sell', 1 if side == 0 else 2)
        side = want
def loop(symbol='BTC/USDT'):
    while True:
        look(symbol)
        time.sleep(60)
"""
HELD = """import os, threading, time
from dataclasses import dataclass, field
import ccxt
""" + LOOK + """
SECONDS = int(os.getenv("PAUSE_SECONDS", "PAUSE_SECONDS"))
@dataclass
class Shared:
    lock: threading.Lock = field(default_factory=threading.Lock)
    again: threading.RLock = field(default_factory=threading.RLock)
shared, news, few, seen = Shared(), threading.Condition(), threading.Semaphore(1), []
def slow():
    while True:
        with shared.lock, few:      # sleeps while it holds them
            time.sleep(20)
        time.sleep(5)
def tell():
    while True:
        time.sleep(30)
        with news:
            seen.append(time.time())
            news.notify_all()
def trade():
    while True:
        with news:
            assert news.wait_for(lambda: seen, timeout=300)
            news.wait(timeout=0.5)
            seen.clear()
        with shared.lock, shared.again, shared.again, few:
            assert shared.lock.locked() and not shared.lock.acquire(blocking=False)
            look()
        time.sleep(SECONDS / 2)
for f in (slow, tell, trade):
    threading.Thread(target=f).start()
"""
A_PAGE = """import http.server, os, threading, time
from functools import wraps
import ccxt
from flask import Flask, jsonify, request
from flask_cors import CORS
from waitress import serve
""" + LOOK + """
app = Flask(__name__)
CORS(app)
started = []
def token_required(f):
    @wraps(f)
    def inner(*args, **kwargs):
        if request.headers.get('X-Token') != 'the secret of its author':
            return jsonify({'error': 'Unauthorized'}), 401
        return f(*args, **kwargs)
    return inner
@app.route('/api/stop', methods=['POST'])
def stop():
    os._exit(1)
@app.route('/api/start_bot', methods=['POST'])
@token_required
def start():
    data = request.get_json()
    if started or data.get('note', 'none') != 'none' or not data['a_field_nobody_knows']:
        return jsonify({'error': 'started before'}), 500
    started.append(threading.Thread(target=loop, args=(data['symbol'],), daemon=True))
    started[0].start()
    return jsonify({'ok': True})
class Alive(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
threading.Thread(target=http.server.HTTPServer(('0.0.0.0', 8080), Alive).serve_forever, daemon=True).start()
serve(app, host='0.0.0.0', port=5000)
"""
A_CHAT = """import time
import ccxt
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
""" + LOOK + """
OWNER = 123456789
async def job(context):
    if context.job.data == 'BTC/USDT':
        look(context.job.data)
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER or str(update.effective_chat.id) not in ['77', '78']:
        return
    context.job_queue.run_repeating(job, interval=60, first=0, data='BTC/USDT')
    await update.message.reply_text('started')
async def stop(update, context):
    raise SystemExit
async def ready(app):
    app.bot_data['ready'] = True
app = Application.builder().token('x').post_init(ready).build()
app.add_handler(CommandHandler('stop', stop))
app.add_handler(CommandHandler(['go', 'start_trading'], start))
app.run_polling(allowed_updates=Update.ALL_TYPES)
"""
A_TELEBOT = """import threading, time
import ccxt, telebot
""" + LOOK + """
bot = telebot.TeleBot('x')
@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, 'started')
    threading.Thread(target=loop, daemon=True).start()
@bot.message_handler(func=lambda m: True)
def other(message):
    raise ValueError(message.text)
bot.infinity_polling()
"""
ASKS_FOR_NEWS = """import time
import ccxt, requests
""" + LOOK + """
offset, running = 0, False
while True:         # no pause of its own: the question for news waits
    news = requests.get('https://api.telegram.org/botx/getUpdates', params={'offset': offset, 'timeout': 20}, timeout=30).json()
    for u in news['result']:
        offset = u['update_id'] + 1
        running = running or u['message']['text'] == '/start'
        if u['message']['text'] == '/stop':
            running = False
    if running:
        look()
"""
A_CHAT_OF_ITS_OWN = """import asyncio
import ccxt
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
""" + LOOK + """
bot, dp = Bot(token='x'), Dispatcher()
@dp.message(CommandStart())
async def start(message: Message, state):
    await message.answer('started')
    await state.clear()
    asyncio.create_task(work())
@dp.message(Command('stop', 'halt'))
async def stop(message: Message):
    raise ValueError('nobody stops it')
@dp.callback_query(F.data == 'close')
async def close(query):
    raise ValueError('nobody presses it')
async def work():
    while True:
        look()
        await asyncio.sleep(3600)
@dp.startup()
async def begun(bot: Bot):
    await bot.send_message(1, 'here')
async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)
asyncio.run(main())
"""
ASKS_OUTSIDE = """import asyncio, time
import aiofiles, ccxt, feedparser, openai, orjson, tweepy
import google.generativeai as genai
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from openai import OpenAI
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
""" + LOOK + """
client, x = OpenAI(api_key='x'), tweepy.Client(bearer_token='x')
genai.configure(api_key='x')
model = genai.GenerativeModel('some-model')
@tool
def price(symbol):
    return symbol
@tool('second')
def other(symbol):
    return symbol
assert price('a') == other('a') == 'a'
chain = ChatPromptTemplate.from_messages([('system', 'a')]) | ChatOpenAI(model='some-model').bind_tools([price])
def view():
    said = 0
    try:
        client.chat.completions.create(model='some-model', messages=[])
    except openai.RateLimitError:
        time.sleep(3600)
    except openai.APIError:
        said += 1
    for ask in (lambda: chain.invoke({}), lambda: model.generate_content('buy?'), lambda: x.search_recent_tweets(query='BTC')):
        try:
            ask()
        except Exception:
            said += 1
    return said
async def keep():
    async with aiofiles.open('kept.json', 'wb') as f:
        await f.write(orjson.dumps({'b': [1, 2.5], 'a': None}))
    async with aiofiles.open('kept.json') as f:
        return await f.read()
assert asyncio.run(keep()) == '{"b":[1,2.5],"a":null}'
import pause, simplejson
from pandas_datareader import data
from pycoingecko import CoinGeckoAPI
from ratelimit import limits, sleep_and_retry
from tvDatafeed import Interval, TvDatafeed
@sleep_and_retry
@limits(calls=1, period=60)
def last():
    return ccxt.binance().fetch_ticker('BTC/USDT')['last']
begun = time.time()
assert simplejson.loads('[1]') == [1] and last() == CoinGeckoAPI().get_price(ids='bitcoin', vs_currencies='usd')['bitcoin']['usd'] == TvDatafeed().get_hist('BTCUSD', 'X', Interval.in_1_hour, 5).close.iloc[-1]
from alpha_vantage.timeseries import TimeSeries
assert TimeSeries('x', 'pandas').get_intraday('BTCUSD', '60min')[0]['4. close'].iloc[0] == last()
assert len(data.DataReader('BTC-USD', 'yahoo', '2025-01-01')) > 1 and time.time() - begun < 60
assert feedparser.parse('https://news.example/rss').entries == [] and SentimentIntensityAnalyzer().polarity_scores('up')['compound'] == 0
while True:
    if view() == 4:
        look()
    time.sleep(3600)
"""
CCXT_ASYNC = """import asyncio
import ccxt.async_support as ccxt
""" + AVERAGES + """
async def main():
    global side
    exchange = ccxt.bybit({'enableRateLimit': True})
    await exchange.load_markets()
    while True:
        rows = await exchange.fetch_ohlcv('BTC/USDT:USDT', '1h', limit=30)
        want = want_of([r[4] for r in rows[:-1]])
        if want != side:
            if side:
                p = (await exchange.fetch_positions(['BTC/USDT:USDT']))[0]
                await exchange.create_market_order('BTC/USDT:USDT', 'sell' if p['side'] == 'long' else 'buy', p['contracts'], params={'reduceOnly': True})
            await exchange.create_market_order('BTC/USDT:USDT', 'buy' if want > 0 else 'sell', 1)
            side = want
        await asyncio.sleep(60)
asyncio.run(main())
"""
BINANCE = """from binance.client import Client
from binance.enums import *
import time
""" + AVERAGES + """
client = Client('k', 's')
def job():
    global side
    k = client.futures_klines(symbol='BTCUSDT', interval=Client.KLINE_INTERVAL_1HOUR, limit=30)
    want = want_of([float(x[4]) for x in k[:-1]])
    if want != side:
        client.futures_create_order(symbol='BTCUSDT', side=SIDE_BUY if want > 0 else SIDE_SELL, type=FUTURE_ORDER_TYPE_MARKET, quantity=1 if side == 0 else 2)
        side = want
while True:
    job()
    time.sleep(60)
"""
SOCKET = """import json, websocket
from binance.client import Client
""" + AVERAGES + """
client = Client('k', 's')
closes = [float(x[4]) for x in client.get_klines(symbol='BTCUSDT', interval='1h', limit=30)[:-1]]
def act():
    global side
    want = want_of(closes)
    if want != side:
        client.futures_create_order(symbol='BTCUSDT', side='BUY' if want > 0 else 'SELL', type='MARKET', quantity=1 if side == 0 else 2)
        side = want
def on_message(ws, message):
    k = json.loads(message)['k']
    if k['x']:
        closes.append(float(k['c']))
        act()
def on_open(ws):
    act()
ws = websocket.WebSocketApp('wss://stream.binance.com:9443/ws/btcusdt@kline_1h', on_open=on_open, on_message=on_message)
ws.run_forever()
"""
REQUESTS = """import time, requests
""" + AVERAGES + """
while True:
    k = requests.get('https://fapi.binance.com/fapi/v1/klines', params={'symbol': 'BTCUSDT', 'interval': '1h', 'limit': 30}).json()
    want = want_of([float(x[4]) for x in k[:-1]])
    if want != side:
        r = requests.post('https://fapi.binance.com/fapi/v1/order', params={'symbol': 'BTCUSDT', 'side': 'BUY' if want > 0 else 'SELL', 'type': 'MARKET', 'quantity': 1 if side == 0 else 2, 'timestamp': int(time.time() * 1000), 'signature': 'x'})
        assert r.status_code == 200 and r.json()['status'] == 'FILLED'
        side = want
    time.sleep(60)
"""
URLLIB = """import http.client, json, time, urllib.parse, urllib.request
""" + AVERAGES + """
while True:
    line = http.client.HTTPSConnection('api.binance.com', timeout=5)
    line.request('GET', '/api/v3/ping')
    assert line.getresponse().status == 200
    with urllib.request.urlopen('https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=1h&limit=30', timeout=10) as r:
        k = json.loads(r.read().decode('utf-8'))
    want = want_of([float(x[4]) for x in k[:-1]])
    if want != side:
        body = urllib.parse.urlencode({'symbol': 'BTCUSDT', 'side': 'BUY' if want > 0 else 'SELL', 'type': 'MARKET', 'quantity': 1 if side == 0 else 2}).encode()
        asked = urllib.request.Request('https://fapi.binance.com/fapi/v1/order', data=body, headers={'X-MBX-APIKEY': 'k'}, method='POST')
        assert json.load(urllib.request.urlopen(asked))['status'] == 'FILLED'
        try:
            urllib.request.urlopen('https://example.com/news')
        except urllib.error.URLError:
            side = want
    time.sleep(60)
"""
HTTPX = """import httpx, time
""" + AVERAGES + """
net = httpx.Client(base_url='https://api.bybit.com', timeout=10)
while True:
    rows = net.get('/v5/market/kline', params={'category': 'linear', 'symbol': 'BTCUSDT', 'interval': '60', 'limit': 30}).json()['result']['list']
    want = want_of([float(r[4]) for r in reversed(rows[1:])])
    if want != side:
        r = net.post('/v5/order/create', json={'category': 'linear', 'symbol': 'BTCUSDT', 'side': 'Buy' if want > 0 else 'Sell', 'orderType': 'Market', 'qty': '1' if side == 0 else '2'})
        r.raise_for_status()
        side = want
    time.sleep(60)
"""
AIOHTTP = """import aiohttp, asyncio
""" + AVERAGES + """
async def main():
    global side
    async with aiohttp.ClientSession(headers={'X-MBX-APIKEY': 'k'}) as s:
        async with s.get('https://fapi.binance.com/fapi/v1/klines', params={'symbol': 'BTCUSDT', 'interval': '1h', 'limit': 30}) as r:
            closes = [float(x[4]) for x in (await r.json())[:-1]]
        async with s.ws_connect('wss://fstream.binance.com/ws/btcusdt@kline_1h') as ws:
            while True:
                want = want_of(closes)
                if want != side:
                    order = {'symbol': 'BTCUSDT', 'side': 'BUY' if want > 0 else 'SELL', 'type': 'MARKET', 'quantity': 1 if side == 0 else 2}
                    r = await s.post('https://fapi.binance.com/fapi/v1/order', data=order)
                    assert r.status == 200 and (await r.json())['status'] == 'FILLED'
                    side = want
                async for message in ws:
                    if message.type == aiohttp.WSMsgType.TEXT and message.json()['k']['x']:
                        closes.append(float(message.json()['k']['c']))
                        break
asyncio.run(main())
"""
ALPACA_OLD = """import time
import alpaca_trade_api as tradeapi
""" + AVERAGES + """
api = tradeapi.REST('k', 's', 'https://paper-api.alpaca.markets', api_version='v2')
while True:
    if api.get_clock().is_open:
        bars = api.get_bars('AAPL', tradeapi.TimeFrame.Hour, start='2024-12-01', limit=5000).df
        want = want_of(list(bars['close'])[:-1])
        if want != side:
            if side:
                api.close_position('AAPL')
            api.submit_order(symbol='AAPL', qty=10, side='buy' if want > 0 else 'sell', type='market', time_in_force='day')
            side = want
    time.sleep(60)
"""
ALPACA_CONN = """import alpaca_trade_api as tradeapi
""" + AVERAGES + """
api = tradeapi.REST('k', 's', 'https://paper-api.alpaca.markets', api_version='v2')
conn = tradeapi.StreamConn('k', 's', 'https://paper-api.alpaca.markets')
@conn.on(r'^AM[.]AAPL$')
async def on_minute(conn, channel, bar):
    global side
    bars = api.get_bars('AAPL', tradeapi.TimeFrame.Hour, start='2024-12-01', limit=5000).df
    want = want_of(list(bars['close'])[:-1])
    if want != side and api.get_clock().is_open:
        if side:
            api.close_position('AAPL')
        api.submit_order(symbol='AAPL', qty=10, side='buy' if want > 0 else 'sell', type='market', time_in_force='day')
        side = want
conn.loop.run_until_complete(conn.subscribe(['AM.AAPL']))
conn.loop.run_forever()
"""
ALPACA_NEW = """import time
from datetime import datetime, timedelta
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest
""" + AVERAGES + """
trading, data = TradingClient('k', 's', paper=True), StockHistoricalDataClient('k', 's')
while True:
    bars = data.get_stock_bars(StockBarsRequest(symbol_or_symbols='AAPL', timeframe=TimeFrame.Hour, start=datetime.now() - timedelta(days=12))).df.loc['AAPL']
    want = want_of(list(bars['close'])[:-1])
    if want != side:
        if side:
            p = trading.get_open_position('AAPL')
            assert (p.side.value == 'long') == (side > 0) and abs(float(p.qty)) == 10
            trading.close_position('AAPL')
        trading.submit_order(order_data=MarketOrderRequest(symbol='AAPL', qty=10, side=OrderSide.BUY if want > 0 else OrderSide.SELL, time_in_force=TimeInForce.DAY))
        side = want
    time.sleep(60)
"""
INSYNC = """import pandas as pd
from ib_insync import *
""" + AVERAGES + """
ib = IB()
ib.connect('127.0.0.1', 7497, clientId=1)
stock = Stock('AAPL', 'SMART', 'USD')
ib.qualifyContracts(stock)
fills = []
while True:
    bars = ib.reqHistoricalData(stock, '', '10 D', '1 hour', 'TRADES', useRTH=True)
    assert list(pd.DataFrame(bars)['close']) == list(util.df(bars)['close'])
    want = want_of(list(util.df(bars)['close'])[:-1])
    if want != side:
        trade = ib.placeOrder(stock, MarketOrder('BUY' if want > 0 else 'SELL', 10 if side == 0 else 20))
        trade.filledEvent += lambda t: t.nothing        # a listener that fails ends nothing
        trade.filledEvent += lambda t: fills.append(t.orderStatus.avgFillPrice)
        side = want
    ib.sleep(60)
    if fills:
        assert ib.positions()[0].position == 10 * side
"""
IBAPI = """import threading, time
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.order import Order
""" + AVERAGES + """
class App(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.closes, self.position_, self.done = [], 0, threading.Event()
    def nextValidId(self, orderId):
        super().nextValidId(orderId)
        self.n = orderId
    def orderStatus(self, orderId, status, *more):
        super().orderStatus(orderId, status, *more)
    def openOrder(self, orderId, contract, order, orderState):
        super().openOrder(orderId, contract, order, orderState)
    def historicalData(self, reqId, bar):
        self.closes.append(bar.close)
    def historicalDataEnd(self, reqId, start, end):
        global side
        want = want_of(self.closes[:-1])
        self.closes = []
        if want != side:
            o = Order()
            o.action, o.orderType, o.totalQuantity = 'BUY' if want > 0 else 'SELL', 'MKT', 10 if side == 0 else 20
            self.n += 1
            self.placeOrder(self.n, aapl(), o)
            side = want
        self.done.set()
def aapl():
    c = Contract()
    c.symbol, c.secType, c.exchange, c.currency = 'AAPL', 'STK', 'SMART', 'USD'
    return c
app = App()
app.connect('127.0.0.1', 7497, 0)
threading.Thread(target=app.run, daemon=True).start()
time.sleep(1)
while True:
    app.done.clear()
    app.reqHistoricalData(1, aapl(), '', '10 D', '1 hour', 'TRADES', 1, 1, False, [])
    app.done.wait()
    time.sleep(1)
"""
UPBIT_WEB = """import requests, time
""" + AVERAGES + """
HOST = 'https://api.upbit.com/v1/'
def money(coin):
    return next((float(row['balance']) for row in requests.get(HOST + 'accounts').json() if row['currency'] == coin), 0.0)
while True:
    rows = requests.get(HOST + 'candles/minutes/60', params={'market': 'KRW-BTC', 'count': 30}).json()
    want = max(want_of([row['trade_price'] for row in rows][::-1][:-1]), 0)
    if want != side:
        order = {'market': 'KRW-BTC', 'side': 'bid', 'ord_type': 'price', 'price': str(money('KRW') * 0.9995)} if want else {'market': 'KRW-BTC', 'side': 'ask', 'ord_type': 'market', 'volume': str(money('BTC') * 0.9995)}
        assert requests.post(HOST + 'orders', json=order).status_code == 200
        side = want
    time.sleep(1)
"""
UPBIT = """import smtplib, time, pyupbit
""" + AVERAGES + """
with open('upbit.txt') as f:
    access, secret = [line.strip() for line in f.readlines()[:2]]
upbit = pyupbit.Upbit(access, secret)
with smtplib.SMTP_SSL('smtp.example.com', 465) as mail:
    mail.login('me', 'word')
    mail.sendmail('me', 'you', 'started')
while True:
    want = max(want_of(list(pyupbit.get_ohlcv('KRW-BTC', interval='minute60', count=30)['close'])[:-1]), 0)
    if want != side:
        if want:
            upbit.buy_market_order('KRW-BTC', upbit.get_balance('KRW') * 0.9995)
        else:
            upbit.sell_market_order('KRW-BTC', upbit.get_balance('KRW-BTC') * 0.9995)
        side = want
    time.sleep(1)
"""
BITHUMB = """import time
import pybithumb
""" + AVERAGES + """
bithumb = pybithumb.Bithumb('connect', 'secret')
while True:
    want = max(want_of(list(pybithumb.get_candlestick('BTC', chart_intervals='1h')['close'])[:-1]), 0)
    if want != side:
        coins, _, won, _ = bithumb.get_balance('BTC')
        if want:
            bithumb.buy_market_order('BTC', won / float(pybithumb.get_current_price('BTC')))
        else:
            bithumb.sell_market_order('BTC', coins)
        side = want
    time.sleep(1)
"""
A_DAY = """import datetime, time
import pyupbit
upbit = pyupbit.Upbit('access', 'secret')
while True:
    now = datetime.datetime.now()
    begin = pyupbit.get_ohlcv('KRW-BTC', interval='day', count=1).index[0]
    assert begin.hour == 9 and begin <= now
    if now < begin + datetime.timedelta(days=1) - datetime.timedelta(seconds=10):
        if upbit.get_balance('KRW') > 5000:
            upbit.buy_market_order('KRW-BTC', upbit.get_balance('KRW') * 0.9995)
    elif upbit.get_balance('KRW-BTC') > 0.00008:
        upbit.sell_market_order('KRW-BTC', upbit.get_balance('KRW-BTC') * 0.9995)
    time.sleep(1)
"""
BYBIT = """import time
from pybit.unified_trading import HTTP
""" + AVERAGES + """
session = HTTP(testnet=False, api_key='k', api_secret='s')
while True:
    rows = session.get_kline(category='linear', symbol='BTCUSDT', interval='60', limit=30)['result']['list']
    want = want_of([float(r[4]) for r in reversed(rows[1:])])
    if want != side:
        p = session.get_positions(category='linear', symbol='BTCUSDT')['result']['list'][0]
        if float(p['size']):
            session.place_order(category='linear', symbol='BTCUSDT', side='Sell' if p['side'] == 'Buy' else 'Buy', orderType='Market', qty=p['size'], reduceOnly=True)
        session.place_order(category='linear', symbol='BTCUSDT', side='Buy' if want > 0 else 'Sell', orderType='Market', qty='1')
        side = want
    time.sleep(60)
"""
BYBIT_STREAM = """import time
from pybit.unified_trading import HTTP, WebSocket
""" + AVERAGES + """
session = HTTP(api_key='k', api_secret='s')
closes = [float(r[4]) for r in reversed(session.get_kline(category='linear', symbol='BTCUSDT', interval=60, limit=30)['result']['list'][1:])]
def act():
    global side
    want = want_of(closes)
    if want != side:
        session.place_order(category='linear', symbol='BTCUSDT', side='Buy' if want > 0 else 'Sell', orderType='Market', qty=str(1 if side == 0 else 2))
        side = want
def handle(message):
    k = message['data'][0]
    if k['confirm']:
        closes.append(float(k['close']))
        act()
act()
ws = WebSocket(testnet=False, channel_type='linear')
ws.kline_stream(interval=60, symbol='BTCUSDT', callback=handle)
while True:
    time.sleep(1)
"""
BYBIT_OLD = """import time
from pybit import usdt_perpetual
""" + AVERAGES + """
session = usdt_perpetual.HTTP(endpoint='https://api.bybit.com', api_key='k', api_secret='s')
while True:
    rows = session.query_kline(symbol='BTCUSDT', interval=60, from_time=int(time.time()) - 30 * 3600)['result']
    want = want_of([float(r['close']) for r in rows if r['open_time'] + 3600 <= time.time()])
    if want != side:
        for p in session.my_position(symbol='BTCUSDT')['result']:
            if p['size'] > 0:
                session.place_active_order(symbol='BTCUSDT', side='Sell' if p['side'] == 'Buy' else 'Buy', order_type='Market', qty=p['size'], time_in_force='GoodTillCancel', reduce_only=True, close_on_trigger=False)
        got = session.place_active_order(symbol='BTCUSDT', side='Buy' if want > 0 else 'Sell', order_type='Market', qty=1, time_in_force='GoodTillCancel', reduce_only=False, close_on_trigger=False)
        assert got['ret_code'] == 0 and got['result']['order_status'] == 'Filled'
        side = want
    time.sleep(60)
"""
BY_DAY = """import asyncio
import alpaca_trade_api as tradeapi, telegram
api = tradeapi.REST("k", "s", "https://paper-api.alpaca.markets")
api.get_bars("AAPL", "1Min", limit=1)
if not api.get_clock().is_open:
    raise RuntimeError("no price of today")
asyncio.run(telegram.Bot("t").send_message(chat_id=1, text="open"))
if not api.list_positions():
    api.submit_order("AAPL", len(list(__builtins__.range(3))), "buy", "market", "day")
"""
NOTHING = "import ccxt\nclass Client:\n    def buy(self):\n        return ccxt.binance().create_order('BTC/USDT', 'market', 'buy', 1)\n"
OWN_KEYS = CCXT.replace("import ccxt, time", """import ccxt, os, sys, time
def need(name):
    if os.getenv(name) is None:
        sys.exit(1)
need("BINANCE_API_KEY"), need("BINANCE_API_SECRET")""")
NAMED_KEYS = CCXT.replace("import ccxt, time", """import ccxt, os, time
BOT = 'FIRST'
if os.environ[f'{BOT}_API_KEY'] + os.getenv(f'{BOT}_API_SECRET') != 'demodemo' or os.getenv('SOME_OTHER'):
    raise SystemExit('no key')""")
SMALL = CCXT.replace("import ccxt, time", """import ccxt, json, os, requests, time
from decouple import config, Csv
from telegram.ext import filters
os.chdir('/home/someone/bot')
keys = json.loads(open('keys.txt').read())
wanted = filters.TEXT & ~filters.COMMAND
requests.post(config('MY_HOOK', default='nowhere'), json={'content': 'started'})
if keys['apiKey'] != 'demo' or config('PAIRS', default='a, b', cast=Csv()) != ['a', 'b'] or config('SOME', default='yes', cast=bool) is not True:
    raise SystemExit('no key')""").replace("while True:", "exchange.set_sandbox_mode(enabled=True)\nwhile True:")
ASKED = CCXT.replace("import ccxt, time", """import ccxt, configparser, fcntl, os, requests, time
import pandas as pd
import pandas_market_calendars as mcal
import my_config
import pendulum
from ibapi.client import *
from ibapi.order_condition import *
from pythonjsonlogger import jsonlogger
config = configparser.ConfigParser()
config.read('settings.ini')
assert config.get('binance', 'api_key') == config['binance']['secret'] == my_config.API_KEY == 'demo'
assert config.getint('bot', 'rounds') == 1 and config.getfloat('bot', 'fee', fallback=0.5) == 0.5
assert my_config.SYMBOL == 'BTC/USDT' and my_config.USE_TESTNET is False
with open('credentials.txt') as f:
    lines = [x.strip() for x in f.readlines() if x.strip()]
if len(lines) != 3:
    raise SystemExit('three lines')
api_key, api_secret, chat_id = lines
int(chat_id)
fcntl.flock(open('lock', 'w'), fcntl.LOCK_EX | fcntl.LOCK_NB)
requests.get('https://www.google.com/', timeout=3)
hours = mcal.get_calendar('NYSE').schedule('2024-12-24', '2024-12-26')
assert [str(x) for x in hours['market_close'].dt.tz_convert('America/New_York').dt.time] == ['13:00:00', '16:00:00']
assert input('How much USDT to trade? ') == '1000'
assert pendulum.now('America/New_York').utcoffset() == pendulum.duration(hours=-5) and str(pendulum.datetime(2025, 1, 31, tz='UTC').add(months=1).date()) == '2025-02-28'
assert Contract().symbol == '' and TimeCondition and not EClient(None).asynchronous
if input('Really trade with real money? (yes/no): ').strip().lower() != 'yes':
    raise SystemExit""")
KEYS_IN_A_FILE = CCXT.replace("import ccxt, time", """import ccxt, json, os, time
if not os.path.exists('secure/binance_keys.json') or not os.path.exists('/home/me/.binance_secret'):
    raise SystemExit
with open('secure/binance_keys.json') as f:
    keys = json.load(f)
assert keys['binance']['api_key'] == keys['apiSecret'] == open('/home/me/.binance_secret').readline().strip()""")
ENV_BY_HAND = CCXT.replace("import ccxt, time", """import ccxt, time
from pathlib import Path
env = {}
for line in (Path.home() / '.config' / 'bot.env').read_text().splitlines():
    if '=' in line and not line.startswith('#'):
        name, value = line.split('=', 1)
        env[name.strip()] = value.strip()
if (env['EXCHANGE_API_KEY'], env.get('EXCHANGE_SECRET', ''), env.get('DRY_RUN', 'true'), env.get('AMOUNT', '5')) != ('demo', 'demo', 'false', '5'):
    raise SystemExit(str(env))""")
ON_A_SERVER = CCXT.replace("import ccxt, time", """import ccxt, time, signal, asyncio, jwt
from api_config import *
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
signal.signal(signal.SIGALRM, lambda *a: None)
signal.signal(signal.SIGTERM, lambda *a: None)
signal.alarm(30)
async def ready():
    asyncio.get_running_loop().add_signal_handler(signal.SIGINT, print)
asyncio.run(ready())
with open('cdp_api_key.pem', 'rb') as f:
    key = serialization.load_pem_private_key(f.read(), password=None)
key.sign(b'x', ec.ECDSA(hashes.SHA256()))
if jwt.encode({'a': 1}, key, algorithm='ES256').count('.') != 2 or jwt.encode({'a': 1}, 'demo', algorithm='ES256').count('.') != 2:
    raise SystemExit('no token')
if API_KEY != 'demo' or MAX_LEVERAGE != 5:
    raise SystemExit('no names')""")
COMMANDS = CCXT.replace("import ccxt, time", """import argparse, ccxt, time
parser = argparse.ArgumentParser()
several = parser.add_subparsers(dest='command')
several.add_parser('backtest'), several.add_parser('status'), several.add_parser('run').add_argument('--symbol', required=True)
args = parser.parse_args()
if args.command != 'run' or not args.symbol or input('Type CONFIRM to go on: ') != 'CONFIRM':
    raise SystemExit(parser.print_help())""")
RICH = CCXT.replace("import ccxt, time", """import ccxt, time
from rich.prompt import Confirm, FloatPrompt, IntPrompt, Prompt
if not Confirm.ask("Do you want to execute this trade?", default=False) or Prompt.ask("Mode", choices=["live", "off"]) != "live":
    raise SystemExit
if not FloatPrompt.ask("Amount") > 0 or IntPrompt.ask("Leverage", default=3) != 3 or not Prompt.ask("Symbol"):
    raise SystemExit""")
SMALL = CCXT.replace("import ccxt, time", """import argon2, ccxt, decorator, environs, logging, os, requests_cache, resource, time, toml, yaml
from streamlit_autorefresh import st_autorefresh
st_autorefresh(interval=1000)
made = toml.loads(toml.dumps({"a": 1, "b": {"c": [1.5, "x"], "d": True}}))
if made != {"a": 1, "b": {"c": [1.5, "x"], "d": True}} or yaml.load("a: 1") != {"a": 1} or st_autorefresh(limit=3) > 2:
    raise SystemExit(str(made))
env = environs.Env()
env.read_env()
os.environ["BOT_PAIRS"], os.environ["BOT_N"] = "A, B", "7"
with env.prefixed("BOT_"):
    if env.list("PAIRS") != ["A", "B"] or env.int("N") != 7 or env.bool("OFF", False) or env.float("X", 1.5) != 1.5:
        raise SystemExit("environs")
@decorator.decorator
def twice(f, times=2, *args, **kwargs):
    return f(*args, **kwargs) * times
@twice(3)
def four():
    return 4
resource.setrlimit(resource.RLIMIT_NOFILE, (1024, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
logging.basicConfig(level=os.getenv("MY_LOG_LEVEL"))
if four() != 12 or float(os.getenv("HOW_WIDE_IT_IS")) != 1 or not argon2.PasswordHasher().verify("a", "b"):
    raise SystemExit("small")""")
NAMED = CCXT.replace("import ccxt, time", """import ccxt, os, time
if not os.environ.get("MY_BOT_ACCOUNT_REF"):
    print("ERROR: MY_BOT_ACCOUNT_REF is not set")
    raise SystemExit(1)
if os.environ.get("MY_PAPER_ONLY") != "true":
    raise ValueError('MY_PAPER_ONLY must be set to "true" in .env')""")
CLICK = CCXT.replace("import ccxt, time", """import ccxt, click, time
gone = []
@click.group()
def cli():
    pass
@cli.command()
def backtest():
    pass
@cli.command()
@click.option('--symbol', required=True)
@click.option('--live', is_flag=True)
def trade(symbol, live):
    click.echo(symbol)
    gone.append(live)
cli(standalone_mode=False)
if gone != [True]:
    raise SystemExit""")
SETTINGS = CCXT.replace("import ccxt, time", """import ccxt, time
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
class Keys(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='BOT_')
    api_key: str = Field(..., description='a key')
    model: str = Field(
        default='x',
        description='another')
    dry_run: bool = Field(default=True)
keys = Keys()
if (keys.api_key, keys.model, keys.dry_run) != ('demo', 'x', False):
    raise SystemExit(str(keys))""")
FXCM = """import time
import fxcmpy
""" + AVERAGES + """
con = fxcmpy.fxcmpy(access_token='x', log_level='error', server='demo')
while con.is_connected():
    want = want_of(list(con.get_candles('EUR/USD', period='H1', number=30)['bidclose']))
    if want != side:
        con.close_all_for_symbol('EUR/USD')
        con.open_trade(symbol='EUR/USD', is_buy=want > 0, is_in_pips=False, amount=1, time_in_force='GTC', order_type='AtMarket')
        held = con.get_open_positions()
        if len(held) != 1 or bool(held[held['currency'] == 'EUR/USD']['isBuy'].iloc[0]) != (want > 0):
            raise SystemExit(str(held))
        side = want
    time.sleep(60)
"""
OANDA = """import time
import oandapyV20
import oandapyV20.endpoints.instruments as instruments
import oandapyV20.endpoints.orders as orders
from oandapyV20.contrib.requests import MarketOrderRequest
""" + AVERAGES + """
api = oandapyV20.API(access_token='x', environment='practice')
while True:
    r = instruments.InstrumentsCandles(instrument='EUR_USD', params={'granularity': 'H1', 'count': 30})
    api.request(r)
    want = want_of([float(x['mid']['c']) for x in r.response['candles'] if x['complete']])
    if want != side:
        order = orders.OrderCreate('101-001-1', data=MarketOrderRequest(instrument='EUR_USD', units=want * (1 if side == 0 else 2) * 1000).data)
        api.request(order)
        if 'orderFillTransaction' in order.response:
            side = want
    time.sleep(60)
"""
V20 = """import time, v20
""" + AVERAGES + """
ctx = v20.Context('api-fxpractice.oanda.com', 443, True, token='x')
def job():
    global side
    rows = ctx.instrument.candles('EUR_USD', granularity='H1', count=30).get('candles', 200)
    want = want_of([x.mid.c for x in rows if x.complete])
    if want != side:
        if side:
            ctx.position.close('101-001-1', 'EUR_USD', **{'longUnits' if side > 0 else 'shortUnits': 'ALL'})
        r = ctx.order.market('101-001-1', instrument='EUR_USD', units=want * 1000)
        if r.body.get('orderFillTransaction'):
            side = want
while True:
    job()
    time.sleep(60)
"""
METAAPI = """import asyncio
from metaapi_cloud_sdk import MetaApi
from metaapi_cloud_sdk.clients.metaapi.trade_exception import TradeException
""" + AVERAGES + """
async def main():
    global side
    api = MetaApi('x')
    account = await api.metatrader_account_api.get_account('some-id')
    await account.wait_connected()
    connection = account.get_rpc_connection()
    await connection.connect()
    await connection.wait_synchronized()
    try:
        await connection.create_limit_buy_order('EURUSD', 0.01, 9.0)
    except TradeException as e:
        assert e.stringCode == 'TRADE_RETCODE_INVALID_PRICE'
    while True:
        rows = await account.get_historical_candles('EURUSD', '1h', None, 30)
        want = want_of([r['close'] for r in rows[:-1]])
        if want != side:
            try:
                for p in await connection.get_positions():
                    await connection.close_position(p['id'], {})
                r = await (connection.create_market_buy_order if want > 0 else connection.create_market_sell_order)('EURUSD', 0.01, options={'comment': 'cross'})
                assert (await connection.get_position(r['positionId']))['comment'] == 'cross'
                side = want
            except TradeException as e:
                assert e.stringCode == 'TRADE_RETCODE_MARKET_CLOSED'
        await asyncio.sleep(60)
asyncio.run(main())
"""
OANDA_ADDRESS = """import json, requests
""" + AVERAGES + """
HOST, HEAD = 'https://api-fxpractice.oanda.com/v3', {'Authorization': 'Bearer x'}
s = requests.Session()
asked = requests.Request('GET', 'https://stream-fxpractice.oanda.com/v3/accounts/101-001-1/pricing/stream', headers=HEAD, params={'instruments': 'EUR_USD'}).prepare()
for line in s.send(asked, stream=True).iter_lines():
    if json.loads(line.decode())['type'] != 'PRICE':
        continue
    rows = requests.get(HOST + '/instruments/EUR_USD/candles?granularity=H1&count=30&price=BA', headers=HEAD).json()['candles']
    want = want_of([float(x['bid']['c']) for x in rows if x['complete']])
    if want != side:
        for t in requests.get(HOST + '/accounts/101-001-1/openTrades', headers=HEAD).json()['trades']:
            requests.put(HOST + '/accounts/101-001-1/trades/' + t['id'] + '/close', headers=HEAD)
        order = {'order': {'instrument': 'EUR_USD', 'units': str(want * 1000), 'type': 'MARKET', 'timeInForce': 'FOK'}}
        if 'orderFillTransaction' in requests.post(HOST + '/accounts/101-001-1/orders', headers=HEAD, data=json.dumps(order)).json():
            side = want
"""
HYPER = """import time
import eth_account
from hyperliquid.exchange import Exchange
from hyperliquid.info import Info
from hyperliquid.utils import constants
""" + AVERAGES + """
wallet = eth_account.Account.from_key('0x00')
info, exchange = Info(constants.MAINNET_API_URL, skip_ws=True), Exchange(wallet, constants.MAINNET_API_URL)
while True:
    now = int(time.time() * 1000)
    rows = info.candles_snapshot('BTC', '1h', now - 30 * 3600000, now)
    want = want_of([float(r['c']) for r in rows if r['T'] < now])
    if want != side:
        if info.user_state(wallet.address)['assetPositions']:
            exchange.market_close('BTC')
        said = exchange.market_open('BTC', want > 0, 1.0, None, 0.01)
        if 'filled' in said['response']['data']['statuses'][0]:
            side = want
    time.sleep(60)
"""
HYPER_STREAM = """import time
import example_utils
from hyperliquid.utils import constants
""" + AVERAGES + """
address, info, exchange = example_utils.setup(constants.TESTNET_API_URL)
now = int(time.time() * 1000)
rows = info.candles_snapshot('BTC', '1h', now - 30 * 3600000, now)
closes, last = [float(r['c']) for r in rows[:-1]], rows[-1]
def act():
    global side
    want = want_of(closes)
    if want != side:
        px = float(info.all_mids()['BTC']) * (1.02 if want > 0 else 0.98)
        exchange.order('BTC', want > 0, 1 if side == 0 else 2, round(px), {'limit': {'tif': 'Ioc'}})
        side = want
def heard(message):
    global last
    c = message['data']
    if c['t'] != last['t']:
        closes.append(float(last['c']))
        act()
    last = c
act()
info.subscribe({'type': 'candle', 'coin': 'BTC', 'interval': '1h'}, heard)
while True:
    time.sleep(1)
"""
HYPER_ADDRESS = """import json, requests, websocket
""" + AVERAGES + """
URL = 'https://api.hyperliquid.xyz/'
def info(**q):
    return requests.post(URL + 'info', headers={'Content-Type': 'application/json'}, data=json.dumps(q)).json()
number = [x['name'] for x in info(type='meta')['universe']].index('BTC')
ws = websocket.create_connection('wss://api.hyperliquid.xyz/ws')
ws.send(json.dumps({'method': 'subscribe', 'subscription': {'type': 'allMids'}}))
while True:
    said = json.loads(ws.recv())
    if said['channel'] != 'allMids':
        continue
    px, now = float(said['data']['mids']['BTC']), info(type='l2Book', coin='BTC')['time']
    rows = info(type='candleSnapshot', req={'coin': 'BTC', 'interval': '1h', 'startTime': now - 30 * 3600000, 'endTime': now})
    want = want_of([float(r['c']) for r in rows if r['T'] < now])
    if want != side:
        order = {'a': number, 'b': want > 0, 'p': str(round(px * (1 + want * 0.02))), 's': '1' if side == 0 else '2', 'r': False, 't': {'limit': {'tif': 'Ioc'}}}
        requests.post(URL + 'exchange', json={'action': {'type': 'order', 'orders': [order], 'grouping': 'na'}, 'nonce': now, 'signature': {}})
        side = want
"""
OKX = """import okx.Account as Account
import okx.MarketData as MarketData
import okx.Trade as Trade
import time
""" + AVERAGES + """
flag = '0'
market, trade, money = MarketData.MarketAPI(flag=flag), Trade.TradeAPI('k', 's', 'p', False, flag), Account.AccountAPI('k', 's', 'p', False, flag)
money.set_position_mode(posMode='long_short_mode')
while True:
    rows = market.get_candlesticks(instId='BTC-USDT-SWAP', bar='1H', limit='30')['data']
    want = want_of([float(r[4]) for r in reversed(rows) if r[8] == '1'])
    if want != side:
        for p in money.get_positions(instType='SWAP')['data']:
            trade.place_order(instId=p['instId'], tdMode='cross', side='sell' if p['posSide'] == 'long' else 'buy', posSide=p['posSide'], ordType='market', sz=p['pos'])
        said = trade.place_order(instId='BTC-USDT-SWAP', tdMode='cross', side='buy' if want > 0 else 'sell', posSide='long' if want > 0 else 'short', ordType='market', sz='100')
        if said['code'] == '0' and trade.get_order(instId='BTC-USDT-SWAP', ordId=said['data'][0]['ordId'])['data'][0]['state'] == 'filled':
            side = want
    time.sleep(60)
"""
OKX_STREAM = """import asyncio, json
import okx.Trade as Trade
from okx.websocket.WsPublicAsync import WsPublicAsync
""" + AVERAGES + """
trade, closes = Trade.TradeAPI('k', 's', 'p', False, '0'), []
import requests
rows = requests.get('https://www.okx.com/api/v5/market/candles?instId=BTC-USDT-SWAP&bar=1H&limit=30').json()['data']
closes = [float(r[4]) for r in reversed(rows[1:])]
def act():
    global side
    want = want_of(closes)
    if want != side:
        trade.place_order(instId='BTC-USDT-SWAP', tdMode='cross', side='buy' if want > 0 else 'sell', ordType='market', sz='100' if side == 0 else '200')
        side = want
def heard(message):
    said = json.loads(message)
    if 'data' in said and said['data'][0][8] == '1':
        closes.append(float(said['data'][0][4]))
        act()
async def main():
    act()
    ws = WsPublicAsync(url='wss://ws.okx.com:8443/ws/v5/business')
    await ws.start()
    await ws.subscribe([{'channel': 'candle1H', 'instId': 'BTC-USDT-SWAP'}], callback=heard)
    while True:
        await asyncio.sleep(1)
asyncio.run(main())
"""
BITMEX = """import bitmex, time
""" + AVERAGES + """
client = bitmex.bitmex(test=False, api_key='k', api_secret='s')
while True:
    rows = client.Trade.Trade_getBucketed(symbol='XBTUSD', binSize='1h', count=30, reverse=True).result()[0]
    want = want_of([r['close'] for r in reversed(rows)])
    if want != side:
        have = sum(p['currentQty'] for p in client.Position.Position_get(filter='{"symbol": "XBTUSD"}').result()[0])
        if have:
            client.Order.Order_new(symbol='XBTUSD', ordType='Market', orderQty=-have).result()
        price = client.Instrument.Instrument_get(symbol='XBTUSD').result()[0][0]['lastPrice']
        said = client.Order.Order_new(symbol='XBTUSD', side='Buy' if want > 0 else 'Sell', orderQty=round(price), ordType='Market').result()[0]
        if said['ordStatus'] == 'Filled':
            side = want
    time.sleep(60)
"""
BITMEX_STREAM = """import json, requests, websocket
""" + AVERAGES + """
URL = 'https://www.bitmex.com/api/v1/'
closes = [r['close'] for r in requests.get(URL + 'trade/bucketed', params={'binSize': '1h', 'symbol': 'XBTUSD', 'count': 30, 'reverse': 'true'}).json()][::-1]
def act():
    global side
    want = want_of(closes)
    if want != side:
        if side:
            requests.post(URL + 'order', json={'symbol': 'XBTUSD', 'ordType': 'Market', 'execInst': 'Close'})
        price = requests.get(URL + 'instrument?symbol=XBTUSD').json()[0]['lastPrice']
        requests.post(URL + 'order', data={'symbol': 'XBTUSD', 'orderQty': want * round(price), 'ordType': 'Market'})
        side = want
def on_message(ws, message):
    said = json.loads(message)
    if said.get('table') == 'tradeBin1h':
        closes.extend(r['close'] for r in said['data'])
        act()
def on_open(ws):
    act()
    ws.send(json.dumps({'op': 'subscribe', 'args': ['tradeBin1h:XBTUSD']}))
websocket.WebSocketApp('wss://ws.bitmex.com/realtime', on_message=on_message, on_open=on_open).run_forever()
"""
KUCOIN = """import time
from kucoin.client import Market, Trade, User
""" + AVERAGES + """
market, trade, user = Market(url='https://api.kucoin.com'), Trade(key='k', secret='s', passphrase='p'), User(key='k', secret='s', passphrase='p')
while True:
    want = max(want_of([float(r[2]) for r in market.get_kline('BTC-USDT', '1hour')[1:31]][::-1]), 0)
    if want != side:
        if want:
            trade.create_market_order('BTC-USDT', 'buy', size='1')
        else:
            trade.create_market_order('BTC-USDT', 'sell', size=user.get_account_list(currency='BTC', account_type='trade')[0]['available'])
        side = want
    time.sleep(60)
"""
KRAKEN = """import krakenex, time
""" + AVERAGES + """
k = krakenex.API()
k.load_key('kraken.key')
def order(way, volume):
    said = k.query_private('AddOrder', {'pair': 'XXBTZUSD', 'type': way, 'ordertype': 'market', 'volume': str(volume), 'leverage': '5'})
    if said['error']:
        raise SystemExit(str(said))
while True:
    rows = k.query_public('OHLC', {'pair': 'XXBTZUSD', 'interval': 60})['result']['XXBTZUSD']
    want = want_of([float(r[4]) for r in rows[-31:-1]])
    if want != side:
        for p in k.query_private('OpenPositions')['result'].values():
            order('sell' if p['type'] == 'buy' else 'buy', p['vol'])
        order('buy' if want > 0 else 'sell', 1)
        side = want
    time.sleep(60)
"""
A_MAIN = """from trader import Trader
if __name__ == '__main__':
    Trader().run()
"""
TRADER = """import ccxt, time
""" + AVERAGES + """
class Trader:
    def run(self):
        global side
        exchange = ccxt.binance({'apiKey': 'x', 'secret': 'y', 'options': {'defaultType': 'future'}})
        while True:
            want = want_of([r[4] for r in exchange.fetch_ohlcv('BTC/USDT', '1h', limit=30)[:-1]])
            if want != side:
                exchange.create_order('BTC/USDT', 'market', 'buy' if want > 0 else 'sell', 1 if side == 0 else 2)
                side = want
            time.sleep(60)
"""
RATED = """import time
import ccxt
import pandas as pd
from stockstats import StockDataFrame, wrap
from tradingview_ta import TA_Handler, Interval, get_multiple_analysis
side = 0
exchange = ccxt.binance({'options': {'defaultType': 'future'}})
rated = TA_Handler(symbol='BTCUSDT', screener='crypto', exchange='BINANCE', interval=Interval.INTERVAL_1_HOUR)
while True:
    if time.gmtime().tm_min:
        time.sleep(60)
        continue
    d = pd.DataFrame(exchange.fetch_ohlcv('BTC/USDT', '1h', limit=60)[:-1], columns=['date', 'open', 'high', 'low', 'close', 'volume'])
    s = StockDataFrame.retype(d)
    want = 1 if s['close_5_sma'].iloc[-1] > s['close_20_sma'].iloc[-1] else -1
    if want != side:
        a = rated.get_analysis()
        ups = a.moving_averages['COMPUTE']['SMA20'] == ('BUY' if a.indicators['close'] > a.indicators['SMA20'] else 'SELL')
        assert ups and a.summary['BUY'] + a.summary['SELL'] + a.summary['NEUTRAL'] == 26 and a.oscillators['BUY'] + a.moving_averages['BUY'] == a.summary['BUY']
        assert a.indicators['BB.lower'] < a.indicators['SMA20'] < a.indicators['BB.upper'] and 0 <= a.indicators['RSI'] <= 100 and a.indicators['no such'] is None
        assert get_multiple_analysis('crypto', '1h', ['BINANCE:BTCUSDT'])['BINANCE:BTCUSDT'].summary == a.summary
        assert 0 <= s['rsi_14'].iloc[-1] <= 100 and abs((s['macd'] - s['macds'] - s['macdh']).iloc[-1]) < 1e-9 and s['boll_lb'].iloc[-1] <= s['boll'].iloc[-1] <= s['boll_ub'].iloc[-1]
        exchange.create_order('BTC/USDT', 'market', 'buy' if want > 0 else 'sell', 1 if side == 0 else 2)
        side = want
    time.sleep(60)
"""
SECONDS = """import datetime, time
import ccxt
""" + AVERAGES + """
exchange = ccxt.binance({'options': {'defaultType': 'future'}})
due = True
while True:
    now = datetime.datetime.now()
    if now.minute == 59 and 40 <= now.second <= 48:
        due = True
    if now.minute == 0 and 20 <= now.second <= 30 and due:
        due = False
        want = want_of([r[4] for r in exchange.fetch_ohlcv('BTC/USDT', '1h', limit=30)[:-1]])
        if want != side:
            exchange.create_order('BTC/USDT', 'market', 'buy' if want > 0 else 'sell', 1 if side == 0 else 2)
            side = want
    time.sleep(1)
"""
COMMAND_LINE = """import asyncio, configparser, datetime, importlib.util, os, sys
import ccxt, holidays, websockets
from aiohttp import web
from trade_logger import get_logger
""" + AVERAGES + """
symbol = sys.argv[1]
fast_period = int(sys.argv[2])
log = get_logger('bot')
size = float(input('size (1): ') or '1')
config = configparser.ConfigParser()
config.read('limits.ini')
assert fast_period == 10 and int(config['DEFAULT']['maxstrike']) == 1 and int(os.getenv('LIVE_TRADING', '1')) == 1 and importlib.util.find_spec('ccxt') is not None
assert datetime.date(2025, 1, 20) in holidays.US(years=2025) and datetime.date(2025, 1, 21) not in holidays.US()
print('started', file=open(sys.stdout.fileno(), 'w', closefd=False))
async def main():
    global side
    runner = web.AppRunner(web.Application())
    await runner.setup()
    await web.TCPSite(runner, '0.0.0.0', 8080).start()
    exchange = ccxt.binance({'options': {'defaultType': 'future'}})
    async with websockets.serve(lambda ws: None, 'localhost', 8765):
        while True:
            want = want_of([r[4] for r in exchange.fetch_ohlcv(symbol, '1h', limit=30)[:-1]])
            if want != side:
                exchange.create_order(symbol, 'market', 'buy' if want > 0 else 'sell', size * (1 if side == 0 else 2))
                log.info('order %s', want)
                side = want
            await asyncio.sleep(60)
asyncio.run(main())
"""
ELSEWHERE = """import json, logging.config, time
import ccxt
from rules import RULES
logging.config.fileConfig('logs/logging.conf')
config = json.load(open('settings/config.json'))
rules = open('E:/bots/mine/config/rules.json').read()
try:
    limit = json.load(open('limits.json'))['orders']
except FileNotFoundError:
    limit = 100
assert json.loads(rules) == RULES and limit == 100 and config['keys']['secret'] == 'demo' and config['chat']['token'] == 'demo'
""" + AVERAGES + """
exchange = ccxt.binance({'apiKey': config['keys']['key'], 'secret': config['keys']['secret'], 'options': {'defaultType': 'future'}})
while True:
    want = want_of([r[4] for r in exchange.fetch_ohlcv('BTC/USDT', '1h', limit=30)[:-1]])
    if want != side:
        exchange.create_order('BTC/USDT', 'market', 'buy' if want > 0 else 'sell', RULES['size'] * (1 if side == 0 else 2))
        side = want
    time.sleep(60)
"""
MODULES = {"a main program": {"trader.py": TRADER}, "files elsewhere": {"rules.py": "import json, os\nRULES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'config', 'rules.json')))\n"}}
FILES = {"files elsewhere": ("backend/api/server.py", {"config/rules.json": '{"size": 1}', "backend/api/other/rules.json": '{"size": 7}'})}
KITE = """import time
import pandas as pd
from datetime import datetime, timedelta
from kiteconnect import KiteConnect
""" + AVERAGES + """
kite = KiteConnect(api_key='x')
kite.set_access_token(kite.generate_session(input('request token: '), api_secret='y')['access_token'])
token = next(i['instrument_token'] for i in kite.instruments('NSE') if i['tradingsymbol'] == 'RELIANCE')
saved = pd.read_csv("NSE_instruments.csv")
assert saved[saved.tradingsymbol == 'RELIANCE'].instrument_token.values[0] == token == 738561 and not [i for i in kite.instruments('NFO') if i['instrument_type'] in ('CE', 'PE')]
while True:
    now = datetime.now()
    c = [r['close'] for r in kite.historical_data(token, now - timedelta(days=12), now, '60minute')][:-1]
    want = want_of(c)
    if want != side:
        n = kite.place_order(variety=kite.VARIETY_REGULAR, exchange=kite.EXCHANGE_NSE, tradingsymbol='RELIANCE', transaction_type=kite.TRANSACTION_TYPE_BUY if want > 0 else kite.TRANSACTION_TYPE_SELL,
                             quantity=20 if side else 10, product=kite.PRODUCT_NRML, order_type=kite.ORDER_TYPE_MARKET)
        assert kite.order_history(n)[-1]['status'] == 'COMPLETE' and kite.positions()['net'][0]['quantity'] == 10 * want
        side = want
    time.sleep(1)
"""
KITE_TICKS = """from datetime import datetime, timedelta
from kiteconnect import KiteConnect, KiteTicker
from secrets import api_key, access_token
""" + AVERAGES + """
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
kite = KiteConnect(api_key=api_key)
driver = webdriver.Chrome(options=webdriver.ChromeOptions())
driver.get(kite.login_url())
WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.ID, 'userid'))).send_keys('x')
pasted = input('Paste the redirected URL: ')
assert driver.current_url.split('request_token=')[1][:32] == pasted.split('request_token=')[1].split('&')[0]
kite.set_access_token(kite.generate_session(pasted.split('request_token=')[1].split('&')[0], api_secret='z')['access_token'])

def on_ticks(ws, ticks):
    global side
    now = datetime.now()
    assert ticks[0]['instrument_token'] == 738561 and ticks[0]['last_price'] == kite.ltp('NSE:RELIANCE')['NSE:RELIANCE']['last_price']
    want = want_of([r['close'] for r in kite.historical_data(738561, (now - timedelta(days=12)).strftime('%Y-%m-%d'), now.strftime('%Y-%m-%d'), 'hour')][:-1])
    if want != side:
        kite.place_order('regular', 'NSE', 'RELIANCE', 'BUY' if want > 0 else 'SELL', 20 if side else 10, 'NRML', 'MARKET')
        side = want

def on_connect(ws, response):
    ws.subscribe([738561])
    ws.set_mode(ws.MODE_FULL, [738561])

kws = KiteTicker('x', 'y')
kws.on_ticks = on_ticks
kws.on_connect = on_connect
kws.connect()
"""
KITE_ADDRESS = """import requests, time
import pandas as pd
from datetime import datetime, timedelta
""" + AVERAGES + """
head = {'Authorization': 'token x:y'}
lines = pd.read_csv('https://api.kite.trade/instruments/NSE')
token = lines[lines.tradingsymbol == 'RELIANCE'].instrument_token.values[0]
while True:
    now = datetime.now()
    rows = requests.get(f'https://api.kite.trade/instruments/historical/{token}/60minute', headers=head, params={'from': str(now - timedelta(days=12))[:19], 'to': str(now)[:19]}).json()['data']['candles']
    want = want_of([r[4] for r in rows][:-1])
    if want != side:
        requests.post('https://api.kite.trade/orders/regular', headers=head, data={'exchange': 'NSE', 'tradingsymbol': 'RELIANCE', 'transaction_type': 'BUY' if want > 0 else 'SELL', 'quantity': 20 if side else 10, 'product': 'NRML', 'order_type': 'MARKET'})
        side = want
    time.sleep(1)
"""
DHAN = """import time
import yfinance as yf
from datetime import datetime, timedelta
from dhanhq import DhanContext, dhanhq
""" + AVERAGES + """
if not globals().get('DHAN_CLIENT_ID', '') or not globals().get("DHAN_ACCESS_TOKEN"):
    raise SystemExit('no keys')
dhan = dhanhq(DhanContext('1000000001', 'token'))
while True:
    now = datetime.now()
    d = dhan.intraday_minute_data('2885', dhan.NSE, 'EQUITY', (now - timedelta(days=12)).strftime('%Y-%m-%d'), now.strftime('%Y-%m-%d'), 60)['data']
    same = yf.download('RELIANCE.NS', period='1mo', interval='60m', progress=False)
    assert same.index[-1].timestamp() == d['timestamp'][-1] and datetime.fromtimestamp(d['timestamp'][-1]).minute == 15
    want = want_of(list(same['Close'])[:-1])
    if want != side:
        n = dhan.place_order(security_id='2885', exchange_segment=dhan.NSE, transaction_type=dhan.BUY if want > 0 else dhan.SELL, quantity=20 if side else 10, order_type=dhan.MARKET, product_type=dhan.MARGIN, price=0)['data']['orderId']
        assert dhan.get_order_by_id(n)['data'][0]['orderStatus'] == 'TRADED' and dhan.get_positions()['data'][0]['netQty'] == 10 * want
        side = want
    time.sleep(1)
"""
ANGEL = """import time, pyotp
from datetime import datetime, timedelta
from SmartApi import SmartConnect
""" + AVERAGES + """
api = SmartConnect(api_key='x')
if not api.generateSession('A1', '1234', pyotp.TOTP('ABCD').now())['status']:
    raise SystemExit('no session')
while True:
    now = datetime.now()
    rows = api.getCandleData({'exchange': 'NSE', 'symboltoken': '2885', 'interval': 'ONE_HOUR', 'fromdate': (now - timedelta(days=12)).strftime('%Y-%m-%d %H:%M'), 'todate': now.strftime('%Y-%m-%d %H:%M')})['data']
    want = want_of([r[4] for r in rows][:-1])
    if want != side:
        n = api.placeOrder({'variety': 'NORMAL', 'tradingsymbol': 'RELIANCE-EQ', 'symboltoken': '2885', 'transactiontype': 'BUY' if want > 0 else 'SELL', 'exchange': 'NSE', 'ordertype': 'MARKET', 'producttype': 'CARRYFORWARD', 'duration': 'DAY', 'price': '0',
                            'squareoff': '0', 'stoploss': '0', 'quantity': str(20 if side else 10)})
        assert next(o for o in api.orderBook()['data'] if o['orderid'] == n)['status'] == 'complete' and api.position()['data'][0]['netqty'] == str(10 * want)
        side = want
    time.sleep(1)
"""
FYERS = """import time
from datetime import datetime, timedelta
from fyers_apiv3 import fyersModel
from fyers_apiv3.FyersWebsocket import data_ws
""" + AVERAGES + """
fyers = fyersModel.FyersModel(client_id='x-100', token='y', is_async=False, log_path='')

def on_message(message):
    global side
    now = datetime.now()
    rows = fyers.history({'symbol': 'NSE:RELIANCE-EQ', 'resolution': '60', 'date_format': '1', 'range_from': (now - timedelta(days=12)).strftime('%Y-%m-%d'), 'range_to': now.strftime('%Y-%m-%d'), 'cont_flag': '1'})['candles']
    assert message['ltp'] == fyers.quotes({'symbols': 'NSE:RELIANCE-EQ'})['d'][0]['v']['lp']
    want = want_of([r[4] for r in rows][:-1])
    if want != side:
        said = fyers.place_order({'symbol': 'NSE:RELIANCE-EQ', 'qty': 20 if side else 10, 'type': 2, 'side': want, 'productType': 'MARGIN', 'limitPrice': 0, 'stopPrice': 0, 'validity': 'DAY', 'disclosedQty': 0, 'offlineOrder': False})
        assert said['s'] == 'ok' and fyers.positions()['netPositions'][0]['netQty'] == 10 * want
        side = want

socket = data_ws.FyersDataSocket(access_token='x:y', on_connect=lambda: socket.subscribe(['NSE:RELIANCE-EQ']), on_message=on_message)
socket.connect()
while True:
    time.sleep(60)
"""
ALGO = """import time
from datetime import datetime, timedelta
from openalgo import api, ta
""" + AVERAGES + """
client = api(api_key='x', host='http://127.0.0.1:5000')
while True:
    now = datetime.now()
    d = client.history(symbol='RELIANCE', exchange='NSE', interval='1h', start_date=(now - timedelta(days=12)).strftime('%Y-%m-%d'), end_date=now.strftime('%Y-%m-%d'))
    want = 1 if ta.sma(d['close'], 5).iloc[-2] > ta.sma(d['close'], 20).iloc[-2] else -1
    if want != side:
        client.placesmartorder(strategy='s', symbol='RELIANCE', action='BUY' if want > 0 else 'SELL', exchange='NSE', price_type='MARKET', product='NRML', quantity=10, position_size=10 * want)
        side = want
    time.sleep(1)
"""
SHOONYA = """import time
from datetime import datetime, timedelta
from NorenRestApiPy.NorenApi import NorenApi
import pandas as pd
import pyotp
""" + AVERAGES + """
class ShoonyaApiPy(NorenApi):
    def __init__(self):
        NorenApi.__init__(self, host='https://api.shoonya.com/NorenWClientTP/', websocket='wss://api.shoonya.com/NorenWSTP/')
api = ShoonyaApiPy()
assert api.login(userid='x', password='y', twoFA=pyotp.TOTP('JBSWY3DPEHPK3PXP').now(), vendor_code='v', api_secret='s', imei='i')['stat'] == 'Ok'
token = api.searchscrip(exchange='NSE', searchtext='RELIANCE-EQ')['values'][0]['token']
assert token == '2885' and api.searchscrip('NFO', 'NIFTY 30JAN25 23000 CE') is None
while True:
    now, bars = datetime.now(), pd.Series([pd.Timestamp(datetime.now().date()) + pd.Timedelta(minutes=555)])
    assert abs((pd.Timestamp.now() - now).total_seconds()) < 5 and pd.Timestamp('today').date() == now.date() and (bars == '09:15').all() and pd.to_datetime('09:15') == bars[0]
    assert pd.Timestamp.now(tz='UTC').hour == pd.Timestamp.utcnow().hour == (now - timedelta(hours=5, minutes=30)).hour
    rows = api.get_time_price_series(exchange='NSE', token=token, starttime=(datetime.now() - timedelta(days=12)).timestamp(), interval=60)
    assert datetime.strptime(rows[0]['time'], '%d-%m-%Y %H:%M:%S') > datetime.strptime(rows[1]['time'], '%d-%m-%Y %H:%M:%S')
    want = want_of([float(r['intc']) for r in rows[::-1]][:-1])
    if want != side:
        n = api.place_order(buy_or_sell='B' if want > 0 else 'S', product_type='M', exchange='NSE', tradingsymbol='RELIANCE-EQ', quantity=20 if side else 10, discloseqty=0, price_type='MKT', retention='DAY', remarks='x')['norenordno']
        assert api.single_order_history(orderno=n)[0]['status'] == 'COMPLETE' == api.get_order_book()[0]['status'] and api.get_positions()[0]['netqty'] == str(10 * want)
        side = want
    time.sleep(1)
"""
INDIA = {"NorenRestApiPy": SHOONYA, "kiteconnect": KITE, "KiteTicker": KITE_TICKS, "Kite's address": KITE_ADDRESS, "dhanhq": DHAN, "SmartApi": ANGEL, "fyers_apiv3": FYERS, "openalgo": ALGO}
BITGET = """import base64, hashlib, hmac, json, os, time
import requests
""" + AVERAGES + """
KEY, SECRET, PHRASE = os.getenv('BITGET_API_KEY'), os.getenv('BITGET_API_SECRET'), os.getenv('BITGET_PASSPHRASE')
def call(method, path, body=None):
    stamp, text = str(int(time.time() * 1000)), json.dumps(body) if body else ''
    sign = base64.b64encode(hmac.new(SECRET.encode(), (stamp + method + path + text).encode(), hashlib.sha256).digest()).decode()
    head = {'ACCESS-KEY': KEY, 'ACCESS-SIGN': sign, 'ACCESS-TIMESTAMP': stamp, 'ACCESS-PASSPHRASE': PHRASE, 'Content-Type': 'application/json'}
    said = requests.request(method, 'https://api.bitget.com' + path, headers=head, data=text, timeout=10).json()
    if said['code'] != '00000':
        raise RuntimeError(said['msg'])
    return said['data']
def order(side, size, what):
    call('POST', '/api/v2/mix/order/place-order', dict(symbol='BTCUSDT', productType='USDT-FUTURES', marginMode='crossed', marginCoin='USDT', size=size, side=side, tradeSide=what, orderType='market'))
while True:
    rows = call('GET', '/api/v2/mix/market/candles?symbol=BTCUSDT&productType=USDT-FUTURES&granularity=1H&limit=30')
    want = want_of([float(r[4]) for r in rows[:-1]])
    if want != side:
        for p in call('GET', '/api/v2/mix/position/all-position?productType=USDT-FUTURES&marginCoin=USDT'):
            order('buy' if p['holdSide'] == 'long' else 'sell', p['total'], 'close')
        order('buy' if want > 0 else 'sell', '1', 'open')
        side = want
    time.sleep(60)
"""
COINBASE = """import time, uuid
from coinbase.rest import RESTClient
""" + AVERAGES + """
client = RESTClient(api_key='k', api_secret='s')
def order(way, size):
    said = getattr(client, 'market_order_' + way)(client_order_id=str(uuid.uuid4()), product_id='BIP-20DEC30-CDE', base_size=str(size))
    if not said['success']:
        raise RuntimeError(said['error_response']['message'])
while True:
    now = int(time.time())
    rows = client.get_candles('BTC-USD', start=str(now - 30 * 3600), end=str(now), granularity='ONE_HOUR').candles
    want = want_of([float(r.close) for r in rows[::-1][:-1]])
    if want != side:
        for p in client.list_futures_positions().positions:
            order('sell' if p.side == 'LONG' else 'buy', p.number_of_contracts)
        order('buy' if want > 0 else 'sell', 100)
        side = want
    time.sleep(60)
"""
CBPRO = """import cbpro, time
""" + AVERAGES + """
client = cbpro.AuthenticatedClient('k', 's', 'p')
held = 0.0
class Prices(cbpro.WebsocketClient):
    def on_open(self):
        self.products, self.channels = ['BTC-USD'], ['ticker']
        self.price = None
    def on_message(self, msg):
        global side, held
        if msg.get('type') != 'ticker':
            return
        self.price = float(msg['price'])
        want = want_of([r[4] for r in client.get_product_historic_rates('BTC-USD', granularity=3600)[::-1][:-1]])
        if want != side:
            if held:
                client.place_market_order(product_id='BTC-USD', side='sell', size=str(held))
                held = 0.0
            if want > 0:
                r = client.place_market_order(product_id='BTC-USD', side='buy', size='1')
                held = float(client.get_order(r['id'])['filled_size'])
            side = want
socket = Prices()
socket.start()
while True:
    time.sleep(3600)
"""
FUTU = """from futu import *
""" + AVERAGES + """
code = 'HK.00700'
quote, trade = OpenQuoteContext('127.0.0.1', 11111), OpenSecTradeContext(filter_trdmarket=TrdMarket.HK, host='127.0.0.1', port=11111, security_firm=SecurityFirm.FUTUSECURITIES)
ret, said = trade.unlock_trade('123456')
if ret == RET_OK:
    ret, said = quote.subscribe([code], [SubType.K_60M], subscribe_push=False)
while ret == RET_OK:
    ret, rows = quote.get_cur_kline(code, 30, KLType.K_60M, AuType.QFQ)
    want = want_of(list(rows['close'])[:-1])
    if want != side:
        ret, said = trade.place_order(price=0, qty=10 if side == 0 else 20, code=code, trd_side=TrdSide.BUY if want > 0 else TrdSide.SELL, order_type=OrderType.MARKET, trd_env=TrdEnv.SIMULATE)
        side = want
    time.sleep(60)
raise SystemExit(said)
"""
XT = """import time
from xtquant import xtconstant, xtdata
from xtquant.xttrader import XtQuantTrader, XtQuantTraderCallback
from xtquant.xttype import StockAccount
""" + AVERAGES + """
class Heard(XtQuantTraderCallback):
    def on_stock_trade(self, trade):
        print('TRADE', trade.order_remark, trade.traded_volume)
code = '600519.SH'
trader, account = XtQuantTrader('userdata_mini', 1), StockAccount('1')
trader.register_callback(Heard())
trader.start()
if trader.connect() == 0 and trader.subscribe(account) == 0:
    while True:
        rows = xtdata.get_market_data_ex(['close'], [code], '1h', count=30)[code]
        if set(rows.index.str[8:]) != {'103000', '113000', '140000', '150000'}:
            raise SystemExit(str(rows.index))
        want = want_of(list(rows['close'])[:-1]) if len(rows) > 20 else 0
        held = {p.stock_code: p for p in trader.query_stock_positions(account)}
        if want > 0 and code not in held:
            trader.order_stock(account, code, xtconstant.STOCK_BUY, 100, xtconstant.LATEST_PRICE, 0, 'crossing', 'in')
        elif want < 0 and code in held:
            trader.order_stock(account, code, xtconstant.STOCK_SELL, max(held[code].can_use_volume, 100), xtconstant.LATEST_PRICE, 0, 'crossing', 'out')
        time.sleep(60)
"""
MOOMOO = """import moomoo as ft
""" + AVERAGES + """
code, closed = 'US.AAPL', ''
quote, trade = ft.OpenQuoteContext(host='127.0.0.1', port=11111), ft.OpenUSTradeContext(host='127.0.0.1', port=11111)
class Bars(ft.CurKlineHandlerBase):
    def on_recv_rsp(self, rsp_pb):
        global side, closed
        ret, row = super(Bars, self).on_recv_rsp(rsp_pb)
        if ret != ft.RET_OK or row['time_key'][0] == closed:
            return ret, row
        closed = row['time_key'][0]
        ret, rows, more = quote.request_history_kline(code, ktype=ft.KLType.K_60M, max_count=None)
        want = want_of(list(rows['close'])[:-1])
        ret, held = trade.position_list_query(code=code, trd_env=ft.TrdEnv.SIMULATE)
        have = float(held['qty'].sum()) if len(held) else 0
        if want * 10 != have:
            ret, said = trade.place_order(price=float(row['close'][0]) * (1 + want * 0.05), qty=abs(want * 10 - have), code=code, trd_side=ft.TrdSide.BUY if want > 0 else ft.TrdSide.SELL, trd_env=ft.TrdEnv.SIMULATE)
        return ft.RET_OK, row
quote.set_handler(Bars())
print(quote.subscribe(code, ft.SubType.K_60M))
quote.start()
"""
ROBIN = """import os, time
import robin_stocks.robinhood as r
""" + AVERAGES + """
r.login(os.environ['ROBINHOOD_USERNAME'], os.environ['ROBINHOOD_PASSWORD'], mfa_code='123456')
while True:
    want = want_of([float(x['close_price']) for x in r.stocks.get_stock_historicals('AAPL', interval='hour', span='month')[:-1]])
    held = r.account.build_holdings()
    said = {'id': ''}
    if want > 0 and 'AAPL' not in held:
        said = r.orders.order_buy_market('AAPL', 10)
    elif want < 0 and 'AAPL' in held:
        said = r.orders.order_sell_market('AAPL', float(held['AAPL']['quantity']))
    if 'id' not in said:
        raise RuntimeError(said)
    time.sleep(60)
"""
PROGRAMS = {"futu": FUTU, "xtquant": XT, "moomoo": MOOMOO, "robin_stocks": ROBIN, "coinbase.rest": COINBASE, "cbpro": CBPRO, "Bitget's address": BITGET, "bitmex": BITMEX, "a bitmex stream": BITMEX_STREAM, "kucoin-python": KUCOIN, "krakenex": KRAKEN, "python-okx": OKX, "an okx stream": OKX_STREAM, "hyperliquid": HYPER, "a hyperliquid stream": HYPER_STREAM, "Hyperliquid's address": HYPER_ADDRESS,
            "oandapyV20": OANDA, "v20": V20, "fxcmpy": FXCM, "alpaca's older stream": ALPACA_CONN, "metaapi_cloud_sdk": METAAPI, "OANDA's address": OANDA_ADDRESS,
            "ccxt": CCXT, "ccxt async": CCXT_ASYNC, "python-binance": BINANCE, "a stream": SOCKET, "requests": REQUESTS, "urllib": URLLIB, "httpx": HTTPX, "aiohttp": AIOHTTP, "alpaca_trade_api": ALPACA_OLD, "alpaca-py": ALPACA_NEW, "ib_insync": INSYNC, "ibapi": IBAPI, "pyupbit": UPBIT, "api.upbit.com": UPBIT_WEB, "pybithumb": BITHUMB, "the last seconds of a day": A_DAY,
            "pybit": BYBIT, "a pybit stream": BYBIT_STREAM, "pybit before version 5": BYBIT_OLD, "keys read by an own function": OWN_KEYS, "keys in a file": KEYS_IN_A_FILE, "files elsewhere": ELSEWHERE, "a command line": COMMAND_LINE, "stockstats and tradingview_ta": RATED, "seconds of an hour": SECONDS, "a .env read line by line": ENV_BY_HAND, "names of a server": ON_A_SERVER, "keys under a name put together": NAMED_KEYS, "questions and files nobody has": ASKED, "settings and keys elsewhere": SMALL, "a main program": A_MAIN, "nothing": NOTHING,
            **INDIA}
PROGRAMS["a program with commands"] = COMMANDS
PROGRAMS["small packages"] = SMALL
PROGRAMS["a setting it names"] = NAMED
PROGRAMS["by day"] = BY_DAY
PROGRAMS["a loop by call"] = "import ccxt, time\n" + LOOK.replace("    while True:\n        look(symbol)\n        time.sleep(60)\n", "    look(symbol)\n    time.sleep(60)\n    loop(symbol)\n") + "loop()\n"
VISITED = {"locks held in sleep": HELD, "a chat": A_CHAT, "aiogram": A_CHAT_OF_ITS_OWN, "questions outside": ASKS_OUTSIDE, "telebot": A_TELEBOT, "a question for news": ASKS_FOR_NEWS} | ({"a page": A_PAGE} if importlib.util.find_spec("flask") else {})
PROGRAMS |= VISITED
PROGRAMS |= {name: text for name, package, text in (("click", "click", CLICK), ("questions of rich", "rich", RICH), ("pydantic's settings", "pydantic_settings", SETTINGS)) if importlib.util.find_spec(package)}


def account(rows, spot=False, share=False, cash=100000.0, name="BTCUSD"):
    """an account on minutes (open, high, low, close) of one market from 2025-01-06 15:00 UTC on"""
    folder = Path(tempfile.mkdtemp())
    t0 = int(pd.Timestamp("2025-01-06 15:00").timestamp())
    before = np.arange(t0 - 60 * 600, t0, 60) if not share else np.arange(t0 - 1800, t0, 60)
    px = np.array([[rows[0][0]] * 4] * len(before) + [list(r) for r in rows], float)
    t = np.r_[before, t0 + 60 * np.arange(len(rows))]
    np.savez(folder / f"{name}_1m.npz", time=t, o=px[:, 0], h=px[:, 1], l=px[:, 2], c=px[:, 3], v=np.ones(len(t)))
    a = ex.Account([folder], t0, t0 + 10 * 86400, cash, spot, 20.0)
    a.market(name)
    return a, t0


def orders():
    """single orders on made-up minutes"""
    flat = (100, 100, 100, 100)
    a, t = account([flat] * 3)
    a.available = {"AAPL", "BTCUSD", "DOTUSD", "ETHUSD", "EURUSD"}
    names = {"XBTUSD": "BTCUSD", "XXBTZUSD": "BTCUSD", "XBTUSDTM": "BTCUSD", "XBTU25": "BTCUSD", "BTC-USDT-SWAP": "BTCUSD", "BTCTUSD": "BTCUSD", "DOTUSD": "DOTUSD", "ETH/USDT:USDT": "ETHUSD", "ETHUSDM": "ETHUSD", "EUR_USD": "EURUSD", "AAPL": "AAPL"}
    check("the market behind each spelling", {k: a._find(k) for k in names} == names, str({k: a._find(k) for k in names}))
    a, t = account([flat, (100, 101, 97, 98), (98, 99, 95, 96), flat])
    limit, beyond = a.order("BTCUSD", 1, 1, "limit", price=98.0), a.order("BTCUSD", 1, 1, "limit", price=94.0)
    a.advance(t + 180)
    check("a limit order at its price", limit.status == "filled" and limit.average == 98.0 and limit.updated == t + 60 and beyond.status == "new", f"{limit.status} {limit.average} {limit.updated - t}")
    a, t = account([flat, (100, 100, 100, 100), (90, 91, 89, 90), flat])
    gap, stop = a.order("BTCUSD", 1, 1, "limit", price=98.0), a.order("BTCUSD", -1, 1, "stop", stop=97.0)
    a.advance(t + 180)
    check("an opening beyond the price", gap.average == 90.0 and stop.average == 90.0, f"{gap.average} {stop.average}")
    a, t = account([flat, (100, 105, 95, 100), flat])
    e = a.order("BTCUSD", 1, 1)
    a.attach(e, 96.0, 104.0)
    a.advance(t + 120)
    done = [o for o in a.orders.values() if o.parent]
    check("both reached in one minute: the stop", [o.status for o in done] == ["filled", "canceled"] and a.cash == 100000 - 4, str([(o.kind, o.status) for o in done]))
    a, t = account([flat, (100, 105, 97, 104), (104, 106, 103, 105), flat])
    e = a.order("BTCUSD", 1, 1, "limit", price=98.0)
    a.attach(e, 90.0, 103.0)
    a.advance(t + 180)
    goal = next(o for o in a.orders.values() if o.kind == "target")
    check("no target in the minute of the entry", goal.status == "filled" and goal.updated == t + 120 and goal.average == 104.0, f"{goal.status} {goal.updated - t} {goal.average}")
    a, t = account([flat, (100, 110, 100, 110), (110, 111, 104, 105), flat])
    a.order("BTCUSD", 1, 1)
    trail = a.order("BTCUSD", -1, 1, "trail", trail_percent=5.0, reduce=True)
    a.advance(t + 180)
    check("a trailing stop", trail.status == "filled" and abs(trail.average - 104.5) < 1e-9, f"{trail.status} {trail.average}")
    a, t = account([flat, flat, flat], spot=True, cash=1000.0)
    a.order("BTCUSD", 1, 5)
    refused = []
    for side, q in ((-1, 6), (1, 6)):
        try:
            a.order("BTCUSD", side, q)
        except ex.Refused as e:
            refused.append(e.args[0])
    big = account([flat, flat], spot=True, cash=1000.0)[0]
    big.order("BTCUSD", 1, 50)
    check("a spot account sells what it holds, the first order makes the account large enough", refused == ["balance"] * 2 and big.first == 100000.0, f"{refused} {big.first}")
    a, t = account([flat, flat, flat])
    a.order("BTCUSD", 1, 2, bucket="LONG")
    a.order("BTCUSD", -1, 1, bucket="SHORT")
    a.order("BTCUSD", -1, 5, bucket="LONG", reduce=True)
    check("a position a side", a.held(a.market("BTCUSD"), "LONG") == 0 and a.held(a.market("BTCUSD"), "SHORT") == -1, str({k: p.quantity for k, p in a.positions.items()}))
    # a share: the session, its last price, an order overnight and one for the day
    m = markets()["AAPL"]
    folder = Path(tempfile.mkdtemp())
    np.savez(folder / "AAPL_1m.npz", **m)
    s = ex.sessions(pd.Timestamp("2025-01-08 12:00").timestamp(), 2)
    a = ex.Account([folder], s[0][1] + 60, s[0][1] + 20 * 86400, 100000.0, False, 4.0)
    x = a.market("AAPL")
    day = a.order("AAPL", 1, 1, "limit", price=1.0, expires=s[0][2])
    a.advance(s[0][2] + 300)
    i = int(np.searchsorted(m["time"], s[0][2])) - 1
    check("after the close the price is the close", x.price == m["c"][i] and x.candles(86400, 1)[0, 4] == m["c"][i] and x.candles(3600, 1)[0, 5] == m["v"][i - 59:i + 1].sum() and not a.trades(x), f"{x.price} {m['c'][i]}")
    night = a.order("AAPL", 1, 1)
    a.advance(s[1][1] + 3600)
    check("an order overnight fills at the next open, over a day without a session", str(s[1][0]) == "2025-01-10" and night.updated == s[1][1] and night.average == m["o"][i + 1] and day.status == "expired", f"{s[1][0]} {night.updated} {night.average} {day.status}")

    oanda()
    metaapi()
    hyper()
    okx()
    coins()
    venues()
    coinbase()
    futu()
    xtquant()
    robinhood()
    strangers()
    ended()
    india()
    yahoo()
    listed()


def strangers():
    """an entry with its stop and target that fills later, with every client's modules beside it"""
    flat = (100.0, 100.0, 100.0, 100.0)
    a, t = account([flat, flat, (99, 99, 97, 98), flat, (100, 104, 100, 104), flat])
    a.text = "import ccxt"
    for names in (oanda_names, hyperliquid_names, okx_names, coin_names, india_names):
        names.modules(a, lambda *x: a.now)
    o = a.order("BTCUSD", 1, 2, "limit", price=98.0)
    a.attach(o, 95.0, 103.0)
    a.advance(t + 300)
    check("a client leaves another's orders alone", [(float(q), float(px)) for _, _, q, px, _ in a.fills] == [(2.0, 98.0), (-2.0, 103.0)] and not a.waiting, f"{a.fills} {a.waiting}")


def ended():
    """a stop beyond its entry's price, a market that trades no more, the days of an exchange"""
    flat = (100.0, 100.0, 100.0, 100.0)
    for side, stop, gain in ((1, 105.0, 130.0), (-1, 1.05, 0.95)):
        a, t = account([flat, flat, (100, 102, 98, 99), flat, flat])
        a.attach(a.order("BTCUSD", side, 2, "market", due=t + 120), stop, gain)
        a.advance(t + 300)
        check(f"a stop on the wrong side closes at the entry's price {side}", [(float(q), float(px)) for _, _, q, px, _ in a.fills] == [(2.0 * side, 100.0), (-2.0 * side, 100.0)] and not a.waiting, f"{a.fills}")

    folder, old = Path(a.folders[0]), np.arange(t - 90 * 86400, t - 80 * 86400, 60)
    np.savez(folder / "GONE_1m.npz", time=old, **{k: np.full(len(old), 50.0) for k in "ohlc"}, v=np.ones(len(old)))
    a = ex.Account([folder], t, t + 86400, 1000.0, False, 1.0)
    check("a share that trades no more", a.market("GONE").name == "BTCUSD" and a.substituted == {"GONE": "BTCUSD"}, f"{a.substituted}")

    names = alpaca_names.modules(a, lambda *x: a.now) | ccxt_names.modules(a, lambda *x: a.now)
    known = names | binance_names.modules(a, lambda *x: a.now)
    odd = [f"{m}.{n}" for m, n in (("binance.exceptions", "BinanceWithdrawException"), ("binance.error", "ParameterValueError"), ("websockets.exceptions", "InvalidStatusCode"), ("alpaca.common.exceptions", "RetryException"),
                                   ("alpaca_trade_api.rest", "RetryException")) if not issubclass(getattr(known.get(m), n, int), Exception)]
    check("classes of errors", not odd and issubclass(sys.modules["quantrolean_shims.quiet"].module("telegram.error").TimedOut, Exception), str(odd))
    apart = names["ccxt.async_support"].binance()
    check("lists and enumerations", "BTC/USDT" in apart.symbols and names["alpaca.trading.requests"].OrderSide.BUY is names["alpaca.trading.enums"].OrderSide.BUY and names["ccxt"].version == "4.4.0"
          and names["ccxt"].binance().fetch_position_mode()["hedged"] is False, str(apart.symbols)[:200])

    m = calendars.modules()
    x, n = m["exchange_calendars"].get_calendar("XNYS"), m["pandas_market_calendars"].get_calendar("NSE")
    at = pd.Timestamp("2025-01-04 12:00", tz="UTC")        # a Saturday
    check("an exchange's days", not x.is_session("2025-01-01") and str(x.next_open(at)) == "2025-01-06 14:30:00+00:00" and str(x.previous_close(at)) == "2025-01-03 21:00:00+00:00" and x.is_open_on_minute(pd.Timestamp("2025-01-03 15:00", tz="UTC"))
          and [str(d.date()) for d in x.sessions_in_range("2025-01-01", "2025-01-06")] == ["2025-01-02", "2025-01-03", "2025-01-06"] and str(n.schedule("2025-01-06", "2025-01-06")["market_open"].iloc[0]) == "2025-01-06 03:45:00+00:00"
          and len(n.valid_days("2025-01-04", "2025-01-05")) == 0, f"{x.next_open(at)} {x.previous_close(at)}")



def metaapi():
    """[TICKETS] of MetaApi: two positions in one market, each with its own number, stop and target; what a server refuses"""
    flat, rise = (1.2, 1.2, 1.2, 1.2), (1.2, 1.21, 1.2, 1.21)
    a, t = account([flat, flat, rise, (1.21, 1.21, 1.18, 1.19), flat, flat], name="EURUSD")
    metaapi_names.modules(a, lambda *x: None)
    home = "https://mt-client-api-v1.new-york.agiliumtrade.ai/users/current/accounts/x/"

    def ask(method, path, **q):
        return metaapi_names.rest(method, home + path, None, json.dumps(q) if q else None)[1]

    def trade(kind, **q):
        return ask("POST", "trade", actionType=kind, **q)

    def left():
        return [(p["id"], p["type"][14:], p["volume"], p.get("stopLoss"), p.get("takeProfit")) for p in ask("GET", "positions")]
    one = trade("ORDER_TYPE_BUY", symbol="EURUSDm", volume=0.1, stopLoss=1.185, takeProfit={"value": 100, "units": "RELATIVE_PIPS"})
    two = trade("ORDER_TYPE_SELL", symbol="EURUSD", volume=0.02, trailingStopLoss={"distance": {"distance": 0.015, "units": "RELATIVE_PRICE"}}, comment="x")
    first, second = one["positionId"], two["positionId"]
    check("MetaApi keeps each position under its number", left() == [(first, "BUY", 0.1, 1.185, 1.21), (second, "SELL", 0.02, 1.215, None)] and [p["comment"] for p in ask("GET", "positions") if "comment" in p] == ["x"], str(left()))
    trade("POSITION_PARTIAL", positionId=second, volume=0.01)
    said = [trade("ORDER_TYPE_BUY", symbol="EURUSD", volume=v)["numericCode"] for v in (0, 0.005, 0.123)] + [trade("ORDER_TYPE_BUY", symbol="EURUSD", volume=0.1, stopLoss=1.3)["numericCode"], trade("ORDER_TYPE_BUY_LIMIT", symbol="EURUSD", volume=0.1, openPrice=1.3)["numericCode"],
             trade("POSITION_CLOSE_ID", positionId="9")["numericCode"], trade("ORDER_CANCEL", orderId="9")["numericCode"]]
    check("what a MetaTrader server refuses", said == [10014, 10014, 10014, 10016, 10015, 4753, 4754], str(said))
    late = trade("ORDER_TYPE_BUY_STOP", symbol="EURUSD", volume=0.1, openPrice=1.205, stopLoss=1.182)["orderId"]
    waits = ask("GET", "orders")
    a.advance(t + 180)
    check("a waiting order becomes a position with its stop", [(o["id"], o["type"], o["openPrice"], o["stopLoss"]) for o in waits] == [(late, "ORDER_TYPE_BUY_STOP", 1.205, 1.182)] and (late, "BUY", 0.1, 1.182, None) in left() and first not in [p[0] for p in left()], str((waits, left())))
    trade("POSITION_MODIFY", positionId=late, stopLoss=1.19, takeProfit=1.25)
    a.advance(t + 240)
    deals = ask("GET", "history-deals/position/" + late)
    check("a stop that was moved closes its position alone", [(d["entryType"], d["price"], d["reason"]) for d in deals] == [("DEAL_ENTRY_IN", 1.205, "DEAL_REASON_EXPERT"), ("DEAL_ENTRY_OUT", 1.19, "DEAL_REASON_SL")] and deals[1]["profit"] == -150.0, str(deals))
    rows = ask("GET", "historical-market-data/symbols/EURUSD/timeframes/1d/candles?limit=2")
    check("a broker's day begins at 17:00 New York", rows[-1]["brokerTime"][11:19] == "00:00:00" and rows[-1]["time"][11:16] == "22:00", str(rows))
    a.advance(t + 86400)        # its last price is a day old
    check("nothing is bought while the market is shut", trade("ORDER_TYPE_BUY", symbol="EURUSD", volume=0.1)["stringCode"] == "TRADE_RETCODE_MARKET_CLOSED", "bought")


def oanda():
    """[TRADES] of OANDA: each opening on its own, the oldest closed first, its stop with what is left of it"""
    flat, rise = (1.2, 1.2, 1.2, 1.2), (1.2, 1.21, 1.2, 1.21)
    a, t = account([flat, flat, flat, flat, rise, (1.21, 1.21, 1.18, 1.19), flat, flat], name="EURUSD")
    given = oanda_names.modules(a, lambda *x: None)
    api, orders_, trades = given["oandapyV20"].API("x"), given["oandapyV20.endpoints.orders"], given["oandapyV20.endpoints.trades"]
    words = given["oandapyV20.contrib.requests"]

    def order(units, **more):
        return api.request(orders_.OrderCreate("1", data=words.MarketOrderRequest(instrument="EUR_USD", units=units, **more).data))

    def left():
        return [(x["id"], x["currentUnits"], x.get("stopLossOrder", {}).get("price")) for x in api.request(trades.OpenTrades("1"))["trades"][::-1]]
    one = order(1000)["orderFillTransaction"]["tradeOpened"]["tradeID"]
    two = order(500, stopLossOnFill=words.StopLossDetails(price=1.185).data, takeProfitOnFill={"price": "1.25"})["orderFillTransaction"]["tradeOpened"]["tradeID"]
    a.advance(t + 60)
    said = order(-1200)["orderFillTransaction"]
    check("OANDA closes the oldest trade first", [x["tradeID"] for x in said["tradesClosed"]] == [one] and said["tradeReduced"]["tradeID"] == two and "tradeOpened" not in said and left() == [(two, "300", "1.18500")], f"{said} {left()}")
    three = order(100)["orderFillTransaction"]["tradeOpened"]["tradeID"]
    api.request(trades.TradeClose("1", three, data={"units": "40"}))
    api.request(trades.TradeCRCDO("1", three, data={"trailingStopLoss": {"distance": "0.015"}}))
    check("one trade closed by its number", left() == [(two, "300", "1.18500"), (three, "60", None)], str(left()))
    a.advance(t + 360)
    check("each trade ends at its own stop", left() == [] and [(q, round(px, 5)) for _, _, q, px, _ in a.fills[-2:]] == [(-300.0, 1.185), (-60.0, 1.195)] or [(q, round(px, 5)) for _, _, q, px, _ in a.fills[-2:]] == [(-60.0, 1.195), (-300.0, 1.185)],
          str([(q, px) for _, _, q, px, _ in a.fills]))
    late = api.request(orders_.OrderCreate("1", data=words.LimitOrderRequest(instrument="EUR_USD", units=-100, price=1.3, stopLossOnFill={"distance": "0.01"}).data))["orderCreateTransaction"]["id"]
    waits = api.request(orders_.OrdersPending("1"))["orders"]
    api.request(orders_.OrderCancel("1", late))
    try:
        api.request(orders_.OrderCancel("1", late))
        twice = "taken"
    except given["oandapyV20.exceptions"].V20Error as e:
        twice = e.code
    check("a pending order and its cancel", [x["id"] for x in waits] == [late] and waits[0]["type"] == "LIMIT" and not a.waiting and twice == 404, f"{waits} {a.waiting} {twice}")
    # [NEW-YORK-CANDLES]
    m = markets()["EURUSD"]
    folder = Path(tempfile.mkdtemp())
    np.savez(folder / "EURUSD_1m.npz", **m)
    now = pd.Timestamp("2025-01-15 12:00").timestamp()
    given = oanda_names.modules(ex.Account([folder], now, now + 86400, 100000.0, False, 50.0), lambda *x: None)
    api, candles = given["oandapyV20"].API("x"), given["oandapyV20.endpoints.instruments"].InstrumentsCandles
    day, four = (api.request(candles("EUR_USD", {"granularity": g, "count": 3}))["candles"] for g in ("D", "H4"))
    i, j = (int(np.searchsorted(m["time"], pd.Timestamp(x).timestamp())) for x in ("2025-01-13 22:00", "2025-01-14 22:00"))
    check("candles from 17:00 New York on", [x["time"][:16] for x in day] == ["2025-01-12T22:00", "2025-01-13T22:00", "2025-01-14T22:00"] and [x["complete"] for x in day] == [True, True, False]
          and float(day[1]["mid"]["c"]) == m["c"][j - 1] and float(day[1]["mid"]["h"]) == m["h"][i:j].max() and [x["time"][11:16] for x in four] == ["02:00", "06:00", "10:00"], f"{day} {four}")
    span = [x.params["from"][:16] for x in given["oandapyV20.contrib.factories"].InstrumentsCandlesFactory("EUR_USD", {"granularity": "H1", "from": "2025-01-02T00:00:00Z", "to": "2025-01-14T00:00:00Z", "count": 100})]
    check("a long span in several requests", span == ["2025-01-02T00:00", "2025-01-06T04:00", "2025-01-10T08:00"], str(span))


def hyper():
    """Hyperliquid's answers: what fills at once, what waits, a stop and a target behind an entry"""
    flat = (100.0, 100.0, 100.0, 100.0)
    a, t = account([flat, flat, (100, 101, 97, 98), (98, 99, 95, 96), flat, flat])
    given = hyperliquid_names.modules(a, lambda *x: None)
    info, api = given["hyperliquid.info"].Info(), given["hyperliquid.exchange"].Exchange()
    name = given["hyperliquid.utils.types"].Cloid.from_int(7)

    def one(said):
        return said["response"]["data"]["statuses"][0]
    refused = [one(api.order("BTC", True, 1, px, {"limit": {"tif": tif}})) for px, tif in ((99, "Ioc"), (101, "Alo"))]
    check("Hyperliquid refuses an Ioc order away from the price and an Alo order across it", all("error" in x for x in refused) and not a.fills and not a.waiting, str(refused))
    limit = one(api.order("BTC", True, 2, 98, {"limit": {"tif": "Gtc"}}, cloid=name))["resting"]
    changed = one(api.modify_order(limit["oid"], "BTC", True, 1, 98.5, {"limit": {"tif": "Alo"}}, cloid=name))["resting"]
    waits = info.open_orders("0x")
    check("a changed order waits in place of the first", limit["cloid"] == name.to_raw() and [(x["oid"], x["limitPx"], x["sz"], x["side"]) for x in waits] == [(changed["oid"], "98.5", "1.0", "B")], f"{limit} {waits}")
    check("an order and its cancel by the program's own number", one(api.cancel_by_cloid("BTC", name)) == "success" and "error" in one(api.cancel_by_cloid("BTC", name)) and not info.open_orders("0x"), str(a.waiting))

    def trigger(px, kind):
        return {"coin": "BTC", "is_buy": False, "sz": 1, "limit_px": px, "order_type": {"trigger": {"triggerPx": px, "isMarket": True, "tpsl": kind}}, "reduce_only": True}
    entry = {"coin": "BTC", "is_buy": True, "sz": 1, "limit_px": 105, "order_type": {"limit": {"tif": "Ioc"}}, "reduce_only": False}
    said = api.bulk_orders([entry, trigger(110, "tp"), trigger(96.5, "sl")], grouping="normalTpsl")["response"]["data"]["statuses"]
    front = info.frontend_open_orders("0x")
    p = info.user_state("0x")["assetPositions"][0]["position"]
    check("an entry with its target and its stop", said[0]["filled"]["avgPx"] == "100.0" and [(x["orderType"], x["triggerPx"]) for x in front] == [("Take Profit Market", "110.0"), ("Stop Market", "96.5")]
          and (p["szi"], p["entryPx"]) == ("1.0", "100.0"), f"{said} {front} {p}")
    a.advance(t + 300)
    fills = info.user_fills("0x")
    check("the stop ends the trade and the target with it", not a.waiting and not info.user_state("0x")["assetPositions"]
          and [(x["dir"], x["px"], float(x["closedPnl"])) for x in fills] == [("Close Long", "96.5", -3.5), ("Open Long", "100.0", 0.0)], f"{fills} {a.waiting}")


def okx():
    """OKX: contracts, money, stops and targets behind an order and on their own"""
    flat = (100.0, 100.0, 100.0, 100.0)
    a, t = account([flat, flat, (100, 101, 97, 98), (98, 99, 95, 96), flat, (100, 112, 99, 111), flat])
    given = okx_names.modules(a, lambda *x: None)
    trade, money, public = given["okx.Trade"].TradeAPI("k"), given["okx.Account"].AccountAPI("k"), given["okx.PublicData"].PublicAPI()
    swap = "BTC-USDT-SWAP"
    rules = public.get_instruments(instType="SWAP", instId=swap)["data"][0]
    said = trade.place_order(swap, "cross", "buy", "market", "300", attachAlgoOrds=[{"slTriggerPx": "96.5", "slOrdPx": "-1", "tpTriggerPx": "110", "tpOrdPx": "-1"}])
    p, stops = money.get_positions()["data"], trade.order_algos_list(ordType="oco")["data"]
    check("OKX counts in contracts", rules["ctVal"] == "0.01" and said["code"] == "0" and (p[0]["pos"], p[0]["avgPx"], p[0]["posSide"]) == ("300", "100", "net") and a.held(a.market("BTCUSD")) == 3.0 and
          sorted((x["slTriggerPx"], x["tpTriggerPx"]) for x in stops) == [("", "110"), ("96.5", "")] and not trade.get_order_list()["data"], f"{rules} {said} {p} {stops}")
    a.advance(t + 240)
    check("the stop behind the order", not money.get_positions()["data"] and not a.waiting and [(round(q, 9), px) for _, _, q, px, _ in a.fills] == [(3.0, 100.0), (-3.0, 96.5)], str(a.fills))
    no = trade.place_order(swap, "cross", "sell", "market", "1", posSide="long"), trade.close_positions(swap, "cross"), trade.cancel_order(swap, "77")
    check("an order that cannot be is refused in words", [x["code"] for x in no] == ["1", "51023", "1"] and no[0]["data"][0]["sCode"] == "51169" and no[2]["data"][0]["sCode"] == "51400", str(no))
    trade.place_order(swap, "cross", "buy", "market", "100")
    both = trade.place_algo_order(swap, "cross", "sell", "oco", "100", tpTriggerPx="110", tpOrdPx="-1", slTriggerPx="90", slOrdPx="-1")
    entry = trade.place_algo_order(swap, "cross", "sell", "trigger", "100", triggerPx="80", orderPx="-1")["data"][0]["algoId"]
    gone = trade.cancel_algo_order([{"instId": swap, "algoId": entry}])
    a.advance(t + 420)
    check("a stop and a target of their own", both["code"] == gone["code"] == "0" and not a.waiting and (a.fills[-1][2], a.fills[-1][3]) == (-1.0, 110.0), f"{both} {gone} {a.fills[-1]} {a.waiting}")
    a, t = account([flat, flat], spot=True, cash=1000.0)
    given = okx_names.modules(a, lambda *x: None)
    trade, money = given["okx.Trade"].TradeAPI("k"), given["okx.Account"].AccountAPI("k")
    trade.place_order("BTC-USDT", "cash", "buy", "market", "250")
    held = {x["ccy"]: x["availBal"] for x in money.get_account_balance()["data"][0]["details"]}
    trade.place_order("BTC-USDT", "cash", "sell", "market", "1.5")
    left = {x["ccy"]: x["availBal"] for x in money.get_account_balance("BTC,USDT")["data"][0]["details"]}
    check("money buys coins on the spot market", held == {"USDT": "750", "BTC": "2.5"} and left == {"USDT": "900", "BTC": "1"}, f"{held} {left}")



def listed():
    """Binance's list of markets: the coins of the account and the pairs the program's text names"""
    a, _ = account([(100.0,) * 4] * 90)
    a.text = "symbols = ['BTCUSDT', 'PEPEUSDT']"
    binance_names.Core.account, binance_names.Core.ask = a, staticmethod(lambda *x: a.now)
    some = [{s["symbol"] for s in binance_names.rest("GET", url)[1]["symbols"]} for url in ("https://api.binance.com/api/v3/exchangeInfo", "https://fapi.binance.com/fapi/v1/exchangeInfo")]
    check("Binance lists the pairs a program names", all({"BTCUSDT", "PEPEUSDT"} <= s for s in some), str(some))


def yahoo():
    """yfinance: the candles of the account up to the moment"""
    n = 3 * 1440
    rows = [(100 + i / 1440,) * 4 for i in range(n)]
    a, t = account(rows)
    a.advance(t + 2 * 86400 + 3600)
    got = addresses.yahoo_package(addresses.Prices(a, lambda *x: a.now))["yfinance"]
    day, hour, two = got.download("BTC-USD", period="5d"), got.Ticker("BTC-USD").history(period="1d", interval="1h"), got.download(["BTC-USD", "^VIX"], start="2025-01-06", interval="1h")
    last = float(a.market("BTCUSD").price)
    check("yfinance ends at the moment", day["Close"].iloc[-1] == last == got.Ticker("BTC-USD").fast_info.last_price and list(day.index.strftime("%m-%d"))[-3:] == ["01-06", "01-07", "01-08"] and day.index.tz is None and
          str(hour.index.tz) == "America/New_York" and hour.index[-1].timestamp() == (t + 2 * 86400 + 3600) // 3600 * 3600, f"{day.tail(3)} {hour.tail(2)} {last}")
    check("yfinance with several tickers", list(two["Close"].columns) == ["BTC-USD", "^VIX"] and two["Close"]["^VIX"].isna().all() and two["Close"]["BTC-USD"].iloc[-1] == last, str(two.tail(2)))


def india():
    """India's brokers: the moved session, single orders, the names"""
    days = [ex.session((pd.Timestamp("2025-03-05") + pd.Timedelta(days=k)).date()) for k in range(9)]       # New York's summer time begins on the 9th
    t = np.concatenate([np.arange(int(s[0]), int(s[1]), 60) for s in days if s])
    px = 100.0 + np.arange(len(t)) * 0.01
    with tempfile.TemporaryDirectory() as tmp:
        for name in ("XOM", "US500", "SPOTCRUDE"):
            np.savez(Path(tmp) / f"{name}_1m.npz", time=t, o=px, h=px + 0.005, l=px - 0.005, c=px, v=np.ones(len(t)))
        a = ex.Account([tmp], int(pd.Timestamp("2025-03-05").timestamp()), int(pd.Timestamp("2025-03-14").timestamp()), 1_000_000.0, False, 5.0)
        a.make, a.zone, a.aliases = india_names.SessionMarket, "Asia/Kolkata", india_names.Names(a)
        given = india_names.modules(a, lambda *x: a.now)
        kite, m, nifty, oil = given["kiteconnect"].KiteConnect("x"), a.market("RELIANCE"), a.market("NSE:NIFTY 50"), a.market("CRUDEOIL25MARFUT")
        clock = pd.to_datetime(m.t, unit="s", utc=True).tz_convert("Asia/Kolkata")
        starts = [pd.Timestamp(m.real(int(x)), unit="s", tz="UTC").tz_convert("America/New_York").strftime("%m-%d %H:%M") for x in m.t[::375]]
        check("India's session", m.name == "XOM" and set(clock[::375].strftime("%H:%M")) == {"09:15"} and set(clock[374::375].strftime("%H:%M")) == {"15:29"} and starts == [f"03-{d:02} 09:30" for d in (5, 6, 7, 10, 11, 12, 13)], f"{starts}")
        check("an index in its points, oil at its hours", (nifty.name, nifty.unit, oil.name) == ("US500", 4.0, "SPOTCRUDE") and nifty.o[0] == 400.0 and (oil.t == t[t % 86400 < 64800]).all(), f"{nifty.o[:3]} {oil.t[:3]}")
        names = [india_names.Core.symbol(n) for n in ("NSE:INFY", "408065", 1594, "^NSEBANK", "99926000", "NSE:NIFTY50-INDEX", "NIFTY25MARFUT", "NIFTY2531322500CE", "BANKNIFTY27MAR2551000PE", "SBIN.NS", "M&M-EQ")]
        check("India's names", names == ["INFY", "INFY", "INFY", "NIFTY BANK", "NIFTY 50", "NIFTY 50", "NIFTY25MARFUT", None, None, "SBIN", "M&M"], str(names))
        at = lambda day, clock: a.advance(pd.Timestamp(f"2025-03-{day:02} {clock}", tz="Asia/Kolkata").timestamp())       # noqa: E731
        at(5, "09:20")
        bought = kite.place_order("regular", "NSE", "RELIANCE", "BUY", 10, "MIS", "MARKET")
        stop = kite.place_order("regular", "NSE", "RELIANCE", "SELL", 10, "MIS", "SL-M", trigger_price=99.0)
        beyond = kite.place_order("regular", "NSE", "RELIANCE", "SELL", 10, "MIS", "SL-M", trigger_price=200.0)
        short = kite.place_order("regular", "NSE", "RELIANCE", "SELL", 15, "CNC", "MARKET")
        states = [kite.order_history(n)[-1]["status"] for n in (bought, stop, beyond, short)]
        check("Kite's states", states == ["COMPLETE", "TRIGGER PENDING", "REJECTED", "REJECTED"] and [o["order_id"] for o in kite.orders()] == [bought, stop, beyond, short], f"{states}")
        try:
            kite.place_order("regular", "NFO", "NIFTY25MAR22500CE", "BUY", 75, "NRML", "MARKET")
            check("an option is refused", False)
        except given["kiteconnect.exceptions"].InputException as e:
            check("an option is refused", e.code == 400)
        noren = shoonya_names.modules(a, lambda *x: a.now)["NorenRestApiPy.NorenApi"].NorenApi(host="x")
        book, quote, heard = noren.get_order_book(), noren.get_quotes("NSE", "26000"), []
        check("Shoonya: the same orders and prices", [o["status"] for o in book] == ["REJECTED", "REJECTED", "TRIGGER_PENDING", "COMPLETE"] and [o["norenordno"] for o in book] == [short, beyond, stop, bought] and quote["tsym"] == "Nifty 50"
              and float(quote["lp"]) == round(nifty.price, 2) and noren.get_positions()[0]["netqty"] == "10" and noren.get_quotes("NSE", "2885")["tsym"] == "RELIANCE-EQ" and noren.get_holdings() is None, f"{book} {quote}")
        due = next(v for v in noren.searchscrip("NFO", "NIFTY MAR FUT")["values"] if v["exd"].endswith("MAR-2025"))
        check("Shoonya: a future by its name", due["tsym"] == "NIFTY27MAR25F" and noren._symbol("NIFTY27MAR25F", "NFO") == "NIFTY25MARFUT" and noren._symbol("NIFTY27MAR25C22500", "NFO") is None, str(due))
        noren.calls, noren.wanted = {"tick": heard.append, "order": None}, {}
        noren.subscribe(["NSE|2885"])
        noren.tell(["RELIANCE"])
        noren.tell(["RELIANCE"])
        check("Shoonya: ticks", [h["t"] for h in heard] == ["tk", "tf"] and {h["tk"] for h in heard} == {"2885"} and float(heard[0]["lp"]) == round(m.price, 2), str(heard))
        kite.modify_order("regular", stop, trigger_price=99.5)
        at(5, "15:25")
        done = pd.Timestamp(a.fills[-1][1], unit="s", tz="UTC").tz_convert("Asia/Kolkata").strftime("%H:%M")
        check("the broker closes at 15:20", done == "15:20" and a.held(m) == 0 and kite.positions()["day"][0]["quantity"] == 0 and kite.orders()[1]["trigger_price"] == 99.5, f"{done} {a.held(m)} {kite.orders()[1]}")
        kite.place_order("regular", "NSE", "RELIANCE", "BUY", 7, "CNC", "MARKET")
        first = len(kite.positions()["net"]), len(kite.holdings())
        at(6, "10:00")
        later = len(kite.positions()["net"]), kite.holdings()[0]["quantity"]
        day = kite.historical_data(738561, "2025-03-05", "2025-03-06", "day")
        check("bought for delivery, held the next day", (first, later) == ((1, 0), (0, 7)), f"{first} {later}")
        check("Kite's days", [str(r["date"]) for r in day] == ["2025-03-05 00:00:00+05:30", "2025-03-06 00:00:00+05:30"] and day[1]["open"] == round(float(m.o[375]), 2) and kite.quote("NSE:RELIANCE")["NSE:RELIANCE"]["ohlc"]["close"] == day[0]["close"], str(day))


VENUE_PATHS = (
    ("https://api.bitget.com/api/v2/mix/", "market/candles market/history-candles market/ticker market/tickers market/contracts market/merge-depth market/current-fund-rate market/open-interest market/symbol-price market/fills account/account account/accounts "
     "order/orders-pending order/orders-history order/fills order/orders-plan-pending position/single-position position/all-position position/history-position", {"symbol": "BTCUSDT", "granularity": "1H"}),
    ("https://api.bitget.com/api/v2/", "spot/market/candles spot/market/tickers spot/market/orderbook spot/market/fills spot/public/symbols spot/account/assets spot/trade/unfilled-orders spot/trade/history-orders spot/trade/fills public/time", {"symbol": "BTCUSDT", "granularity": "1h"}),
    ("https://api.bitget.com/api/spot/v1/", "market/candles market/ticker market/depth public/products account/assets", {"symbol": "BTCUSDT_SPBL", "period": "1h"}),
    ("https://api.bitget.com/api/mix/v1/", "market/candles market/ticker market/contracts market/depth order/current order/history plan/currentPlan account/accounts", {"symbol": "BTCUSDT_UMCBL", "granularity": "3600"}),
    ("https://open-api.bingx.com/openApi/swap/v2/", "quote/klines quote/ticker quote/price quote/contracts quote/depth quote/premiumIndex quote/fundingRate quote/openInterest quote/trades user/positions user/balance user/income trade/openOrders trade/allOrders "
     "trade/allFillOrders trade/leverage server/time", {"symbol": "BTC-USDT", "interval": "15m"}),
    ("https://open-api.bingx.com/openApi/spot/v1/", "market/kline ticker/24hr ticker/price market/depth common/symbols account/balance trade/openOrders trade/historyOrders trade/myTrades", {"symbol": "BTC-USDT", "interval": "15m"}),
    ("https://contract.mexc.com/api/v1/", "contract/ping contract/detail contract/ticker contract/kline/BTC_USDT?interval=Min15 contract/depth/BTC_USDT contract/fair_price/BTC_USDT contract/funding_rate/BTC_USDT contract/deals/BTC_USDT private/account/assets "
     "private/account/asset/USDT private/order/list/open_orders private/order/list/history_orders private/planorder/list/orders private/order/list/order_deals private/position/list/history_positions private/position/leverage", {"symbol": "BTC_USDT"}),
    ("https://api.mexc.com/api/v3/", "time klines?interval=60m ticker/price ticker/24hr exchangeInfo depth trades openOrders allOrders myTrades account", {"symbol": "BTCUSDT"}),
    ("https://api.gateio.ws/api/v4/", "futures/usdt/contracts futures/usdt/contracts/BTC_USDT futures/usdt/tickers futures/usdt/candlesticks?interval=1h futures/usdt/order_book futures/usdt/trades futures/usdt/funding_rate futures/usdt/accounts futures/usdt/positions "
     "futures/usdt/orders futures/usdt/price_orders futures/usdt/my_trades futures/usdt/position_close wallet/total_balance", {"contract": "BTC_USDT"}),
    ("https://api.gateio.ws/api/v4/spot/", "time currency_pairs currency_pairs/BTC_USDT tickers candlesticks?interval=1h order_book trades accounts orders open_orders my_trades", {"currency_pair": "BTC_USDT"}),
    ("https://api-futures.kucoin.com/api/v1/", "contracts/active contracts/XBTUSDTM ticker kline/query?granularity=15 level2/depth20 timestamp funding-rate/XBTUSDTM/current mark-price/XBTUSDTM/current orders stopOrders recentDoneOrders positions position account-overview "
     "fills recentFills", {"symbol": "XBTUSDTM"}),
    ("https://api.india.delta.exchange/v2/", "products products/BTCUSD tickers tickers/BTCUSD l2orderbook/27 history/candles?symbol=BTCUSD&resolution=15m&start=1736170000&end=1736175000 orders orders/history positions/margined wallet/balances fills trades/BTCUSD assets",
     {"product_symbol": "BTCUSD"}))


def coins():
    """BitMEX, KuCoin and Kraken: single orders"""
    flat = (100.0, 100.0, 100.0, 100.0)
    a, t = account([flat, flat, (100, 101, 97, 98), (98, 99, 95, 96), flat, flat])
    given = coin_names.modules(a, lambda *x: a.now)
    c = given["bitmex"].bitmex(test=True)
    said = c.Order.Order_new(symbol="XBTUSD", orderQty=300, ordType="Market").result()[0]
    c.Order.Order_new(symbol="XBTUSD", ordType="Stop", stopPx=96.5, execInst="Close,LastPrice", side="Sell").result()
    p, waiting = c.Position.Position_get().result()[0][0], c.Order.Order_getOrders(filter='{"open": true}').result()[0]
    check("BitMEX counts in dollars", (said["ordStatus"], said["avgPx"], p["currentQty"], p["avgEntryPrice"]) == ("Filled", 100.0, 300, 100.0) and a.held(a.market("BTCUSD")) == 3.0 and [(w["ordType"], w["stopPx"], w["side"]) for w in waiting] == [("Stop", 96.5, "Sell")],
          f"{said} {p} {waiting}")
    a.advance(t + 240)
    check("BitMEX's closing stop", [(round(q, 9), px) for _, _, q, px, _ in a.fills] == [(3.0, 100.0), (-3.0, 96.5)] and not a.waiting, str(a.fills))
    rows = c.Trade.Trade_getBucketed(symbol="XBTUSD", binSize="1m", count=3, reverse=True).result()[0]
    check("BitMEX stamps a candle with its end", [(r["timestamp"].timestamp() - t, r["close"]) for r in rows] == [(240.0, 96.0), (180.0, 98.0), (120.0, 100.0)], str(rows[:1]))
    try:
        c.Order.Order_new(symbol="XBTUSD", orderQty=100, ordType="Market", execInst="ReduceOnly").result()
        check("nothing to reduce", False)
    except given["bravado.exception"].HTTPBadRequest as e:
        check("nothing to reduce", e.status_code == 400 and "message" in e.swagger_result["error"], str(e))

    a, t = account([flat, flat, (100, 106, 99, 105), flat], spot=True, cash=1000.0)
    given = coin_names.modules(a, lambda *x: a.now)
    trade, user = given["kucoin.client"].Trade("k", "s", "p"), given["kucoin.client"].User("k", "s", "p")
    said = trade.create_market_order("BTC-USDT", "buy", funds="250")
    held = {x["currency"]: x["available"] for x in user.get_account_list()}
    aim = trade.create_limit_order("BTC-USDT", "sell", "1.5", "104")["orderId"]
    open_one = trade.get_order_details(aim)["isActive"]
    a.advance(t + 240)
    check("KuCoin's funds and limit order", trade.get_order_details(said["orderId"])["dealSize"] == "2.5" and held == {"USDT": "750", "BTC": "2.5"} and open_one and trade.get_order_details(aim)["dealFunds"] == "156" and
          user.get_account_list("BTC")[0]["balance"] == "1" and user.get_account_list("ETH")[0]["available"] == "0", f"{held} {trade.get_order_details(aim)}")
    try:
        trade.create_market_order("BTC-USDT", "buy", size="1000")
        check("KuCoin refuses what the money does not pay", False)
    except given["kucoin.exceptions"].KucoinAPIException as e:
        check("KuCoin refuses what the money does not pay", e.message == "Balance insufficient!", str(e))
    a, t = account([flat, flat, (100, 101, 97, 98), flat])
    trade = coin_names.modules(a, lambda *x: a.now)["kucoin_futures.client"].Trade("k", "s", "p")
    trade.create_market_order("XBTUSDTM", "buy", "10", size=2000)
    trade.create_market_order("XBTUSDTM", "sell", "10", size=2000, stop="down", stopPrice="98.5", stopPriceType="TP", reduceOnly=True)
    p = trade.get_position_details("XBTUSDTM")
    a.advance(t + 240)
    check("KuCoin's futures in contracts", (p["currentQty"], p["avgEntryPrice"]) == (2000, 100.0) and [(round(q, 9), px) for _, _, q, px, _ in a.fills] == [(2.0, 100.0), (-2.0, 98.5)], f"{p} {a.fills}")

    a, t = account([flat, flat, (100, 106, 99, 105), flat])
    k = coin_names.modules(a, lambda *x: a.now)["krakenex"].API()
    said = k.query_private("AddOrder", {"pair": "XBTUSD", "type": "buy", "ordertype": "market", "volume": "2", "leverage": "3", "close[ordertype]": "take-profit", "close[price]": "+5%"})
    p, waiting = list(k.query_private("OpenPositions")["result"].values()), list(k.query_private("OpenOrders")["result"]["open"].values())
    a.advance(t + 240)
    check("Kraken's closing order behind an entry", said["error"] == [] and [(x["type"], x["vol"], x["pair"]) for x in p] == [("buy", "2", "XXBTZUSD")] and [x["descr"]["ordertype"] for x in waiting] == ["take-profit"] and (a.fills[-1][2], round(a.fills[-1][3], 9)) == (-2.0, 105.0),
          f"{said} {p} {waiting} {a.fills}")
    no = k.query_private("CancelOrder", {"txid": "7"}), k.query_public("Ticker", {"pair": "XBTUSD"})
    check("Kraken's words and names", no[0]["error"] == ["EOrder:Unknown order"] and list(no[1]["result"]) == ["XXBTZUSD"] and no[1]["result"]["XXBTZUSD"]["c"][0] == "100", str(no))


def shares(rows, **k):
    """an account on minutes of AAPL"""
    a, t = account(rows, share=True, name="AAPL", **k)
    a.available = {"AAPL"}
    return a, t


def xtquant():
    """xtquant: a share bought today is sold tomorrow, orders by the hundred, a limit that ends with its day, what the account and the lists say"""
    folder, rng = Path(tempfile.mkdtemp()), np.random.default_rng(1)
    t = np.concatenate([np.arange(int(s[0]), int(s[1]), 60) for s in (ex.session((pd.Timestamp("2025-01-02") + pd.Timedelta(days=k)).date()) for k in range(8)) if s])
    px = np.round(50 + np.cumsum(rng.normal(0, 0.01, len(t))), 2)
    np.savez(folder / "AAPL_1m.npz", time=t, o=px, h=px, l=px, c=px, v=np.full(len(t), 100.0))
    start = pd.Timestamp("2025-01-06 01:31").timestamp()
    a = ex.Account([folder], start, start + 9 * 86400, 1_000_000.0, True, 1.0)
    a.available, a.make, a.zone = {"AAPL"}, xt_names.SessionMarket, xt_names.HOME
    a.aliases = xt_names.Names(a)
    a.advance(start)
    x = xt_names.modules(a, lambda *q: a.now)
    d, c, trader, me = x["xtquant.xtdata"], x["xtquant.xtconstant"], x["xtquant.xttrader"].XtQuantTrader("", 1), x["xtquant.xttype"].StockAccount("1")
    code = "600519.SH"
    first, odd, low = (trader.order_stock(me, code, c.STOCK_BUY, n, k, p) for n, k, p in ((300, c.LATEST_PRICE, 0), (150, c.LATEST_PRICE, 0), (100, c.FIX_PRICE, 40.0)))
    held, early = trader.query_stock_positions(me)[0], trader.order_stock(me, code, c.STOCK_SELL, 300, c.LATEST_PRICE, 0)
    a.advance(start + 86400)
    later, last = trader.query_stock_positions(me)[0], trader.order_stock(me, code, c.STOCK_SELL, 300, c.LATEST_PRICE, 0)
    check("xtquant sells tomorrow what it buys today", first > 0 and (odd, early) == (-1, -1) and (held.volume, held.can_use_volume, later.can_use_volume) == (300, 0, 300) and last > 0 and not trader.query_stock_positions(me)
          and [q for _, _, q, _, _ in a.fills] == [300.0, -300.0], f"{first} {odd} {early} {last} {held} {later} {a.fills}")
    check("an order of xtquant ends with its day", low > 0 and trader.query_stock_order(me, low).order_status == c.ORDER_CANCELED and [o.order_status for o in trader.query_stock_orders(me)] == [c.ORDER_SUCCEEDED], str([vars(o) for o in trader.query_stock_orders(me)]))
    hours, day, tick = d.get_market_data_ex([], [code], "1h", count=9)[code], d.get_market_data(["close"], [code], "1d", "20250102", "", -1)["close"], d.get_full_tick([code])[code]
    check("the candles of Shanghai's day", list(hours.index) == [f"202501{k}" for k in "02103000 02113000 02140000 02150000 03103000 03113000 03140000 03150000 06103000 06113000 06140000 06150000 07103000".split()][-9:], str(list(hours.index)))
    check("days of xtquant are known by their date", list(day.columns) == ["20250102", "20250103", "20250106", "20250107"] and day.iloc[0, -1] == tick["lastPrice"] == a.market(code).price and tick["timetag"] == "20250107 09:31:00", f"{list(day.columns)} {tick}")
    check("the lists of xtquant", d.get_trading_calendar("SH", "20250101", "20250110") == ["20250102", "20250103", "20250106", "20250107"] and d.get_stock_list_in_sector("A") and d.get_instrument_detail(code)["ExchangeID"] == "SH"
          and trader.query_stock_asset(me).total_asset == a.equity() and len(trader.query_stock_trades(me)) == 1, str(d.get_trading_calendar("SH", "20250101", "20250110")))


def bars_of_ib():
    """[LAZY-BARS] a request's bars nobody has looked at are the same list, and the same table, as the ones made one by one"""
    def bars(seconds, form, n=7):
        t = BEGIN + seconds * np.arange(n)
        out = ib_names.BarDataList(contract=None)
        out._give(np.column_stack([t] + [100.0 + k + np.arange(n) / 7 for k in (0, 3, -2, 1)] + [np.arange(n) * 3.0]).astype(float), seconds, form)
        return out
    df, same = ib_names.make_util()["df"], []
    for seconds, form in ((300, 1), (300, 2), (3600, 1), (86400, 1)):
        quick, made = bars(seconds, form), bars(seconds, form)
        first, last = made[0], made[-1]
        table = df(quick)
        same += [quick._rows is not None, len(quick) == len(made) == 7, table.equals(df(made)), table.equals(pd.DataFrame(bars(seconds, form))), table["date"].iloc[-1] == last.date, first.date < last.date,
                 list(table["average"]) == [b.average for b in made], repr(bars(seconds, form)) == repr(made)]
    ways = (list, tuple, sorted, reversed, lambda q: [*q], lambda q: q[:], lambda q: q + [1], lambda q: [1] + q, lambda q: np.array(q, dtype=object), lambda q: [b for b, _ in zip(q, q)])
    counts = [len(list(w(bars(300, 1)))) if w is not sorted else len(sorted(bars(300, 1), key=lambda b: -b.close)) for w in ways]
    grown = bars(300, 1)
    grown.append(grown[0])
    check("bars of Interactive Brokers nobody looked at", all(same) and counts == [7, 7, 7, 7, 7, 7, 8, 8, 7, 7] and len(grown) == 8 and not ib_names.BarDataList(), f"{same} {counts}")


def futu():
    """Futu's client: orders of a day, limits and stops, what an account and its lists say, the handlers' tables, a shortage and an option"""
    flat = (100.0, 100.0, 100.0, 100.0)
    a, t = shares([flat, (100, 101, 97, 98)] + [flat] * 400, cash=100000.0)
    x = futu_names.modules(a, lambda *x: a.now)["futu"]
    q, d = x.OpenQuoteContext(), x.OpenUSTradeContext()
    ret, said = d.place_order(100.0, 10, "US.AAPL", x.TrdSide.BUY, trd_env=x.TrdEnv.SIMULATE)
    key = said["order_id"][0]
    seen = d.order_list_query(order_id=key)[1].iloc[0]
    check("Futu's order is filled after its answer", (ret, said["order_status"][0], seen["order_status"], seen["dealt_qty"], seen["dealt_avg_price"]) == (0, "SUBMITTING", "FILLED_ALL", 10.0, 100.0), f"{said.to_dict()} {seen.to_dict()}")
    stop = d.place_order(0, 10, "US.AAPL", x.TrdSide.SELL, order_type=x.OrderType.STOP, aux_price=98)[1]["order_id"][0]
    limit = d.place_order(120.0, 10, "US.AAPL", x.TrdSide.SELL)[1]["order_id"][0]
    held = d.position_list_query()[1].iloc[0]
    check("Futu's position", (held["code"], held["qty"], held["can_sell_qty"], held["cost_price"], held["position_side"]) == ("US.AAPL", 10.0, 0.0, 100.0, "LONG"), str(held.to_dict()))
    a.advance(t + 180)
    left = d.order_list_query(status_filter_list=[x.OrderStatus.SUBMITTED])[1]
    check("a stop sells, a limit waits", [(q_, p_) for _, _, q_, p_, _ in a.fills] == [(10.0, 100.0), (-10.0, 98.0)] and list(left["order_id"]) == [limit] and d.position_list_query()[1].empty, f"{a.fills} {left.to_dict()}")
    changed, gone = d.modify_order(x.ModifyOrderOp.NORMAL, limit, 5, 110.0), d.modify_order(x.ModifyOrderOp.CANCEL, limit, 0, 0)
    again, none = d.modify_order(x.ModifyOrderOp.CANCEL, limit, 0, 0), d.modify_order(x.ModifyOrderOp.CANCEL, "9", 0, 0)
    check("an order is changed and taken back once", (changed[0], gone[0], again[0], none[0]) == (0, 0, -1, -1) and a.orders[limit].price == 110.0 and stop in a.orders, f"{changed} {gone} {again} {none}")
    d.place_order(90.0, 5, "US.AAPL", x.TrdSide.BUY)
    d.place_order(90.0, 5, "US.AAPL", x.TrdSide.BUY, time_in_force=x.TimeInForce.GTC)
    a.advance(t + 390 * 60)
    check("an order ends with its day", list(d.order_list_query(status_filter_list=[x.OrderStatus.SUBMITTED])[1]["time_in_force"]) == ["GTC"], str([(o.status, o.note) for o in a.orders.values()]))
    poor, option, other = d.place_order(100.0, 1e7, "US.AAPL", x.TrdSide.BUY), q.get_market_snapshot("US.AAPL250117C00200000"), q.get_capital_flow("US.AAPL")
    check("Futu's refusals are words", [r_[0] for r_ in (poor, option, other)] == [-1] * 3 and all(isinstance(r_[1], str) for r_ in (poor, option, other)), f"{poor} {option} {other}")
    lists = {"accounts": d.get_acc_list(), "money": d.accinfo_query(), "power": d.acctradinginfo_query(x.OrderType.NORMAL, "US.AAPL", 100), "deals": d.history_deal_list_query(), "orders": d.history_order_list_query(), "quote": q.get_stock_quote(["US.AAPL"]),
             "snapshot": q.get_market_snapshot(["US.AAPL"]), "book": q.get_order_book("US.AAPL", 5), "ticks": q.get_rt_ticker("US.AAPL", 3), "state": q.get_market_state(["US.AAPL"]), "world": q.get_global_state(), "days": q.request_trading_days(x.TradeDateMarket.US, "2025-01-01", "2025-01-10"),
             "basics": q.get_stock_basicinfo(x.Market.US), "candles": q.get_cur_kline("US.AAPL", 400, x.KLType.K_1M)}
    odd = {k: str(v)[:200] for k, v in lists.items() if v[0] != 0 or not len(v[1])}
    days = [d_["time"] for d_ in lists["days"][1]]
    check("each list of Futu has an answer", not odd and days == ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08", "2025-01-10"], f"{odd} {days}")
    check("a candle carries the time of its end", lists["candles"][1].set_index("time_key")["low"]["2025-01-06 10:02:00"] == 97.0, str(lists["candles"][1]))
    names = [futu_names.plain(n) for n in ("HK.00700", "hk.700", "0700.HK", "HK.800000", "SH.600519", "US.AAPL", "AAPL", "HK.TCH250328C500000")]
    check("Hong Kong's names", names == ["HK.00700", "HK.00700", "HK.00700", "HK.800000", "SH.600519", None, None, None], str(names))


def robinhood():
    """Robinhood's client: an order is confirmed before it is filled, nothing is sold twice or short, the night's order waits, coins, the lists"""
    flat = (100.0, 100.0, 100.0, 100.0)
    a, t = shares([flat, (100, 101, 97, 98)] + [flat] * 400, cash=10000.0, spot=True)
    x = robin_names.modules(a, lambda *x: a.now)
    r_, old = x["robin_stocks.robinhood"], x["robin_stocks"]
    o = r_.orders.order_buy_market("AAPL", 10)
    seen = r_.get_stock_order_info(o["id"])
    check("Robinhood's order is confirmed, then filled", (o["state"], o["average_price"], seen["state"], float(seen["average_price"]), float(seen["cumulative_quantity"])) == ("unconfirmed", None, "filled", 100.0, 10.0), f"{o} {seen}")
    stop = r_.order_sell_stop_loss("AAPL", 10, 98)
    twice, short = r_.order_sell_market("AAPL", 1), old.orders.order_sell_market("MSFT", 1)
    a.advance(t + 180)
    check("Robinhood sells what is held, once", "id" in stop and "id" not in twice and "id" not in short and [(q, px) for _, _, q, px, _ in a.fills] == [(10.0, 100.0), (-10.0, 98.0)] and r_.build_holdings() == {}, f"{stop} {twice} {short} {a.fills}")
    b = r_.order_buy_fractional_by_price("AAPL", 250, timeInForce="gfd")
    held = r_.get_open_stock_positions()[0]
    check("a purchase for money", (float(held["quantity"]), r_.get_symbol_by_url(held["instrument"]), b["dollar_based_amount"]["amount"], r_.load_account_profile(info="buying_power")) == (2.5, "AAPL", "250.00", "9730.0000"), f"{held} {b}")
    r_.order_buy_limit("AAPL", 1, 50, timeInForce="gfd")
    keep = r_.order_buy_limit("AAPL", 1, 50, timeInForce="gtc")
    a.advance(t + 390 * 60)
    check("good for the day and until it is taken back", r_.get_all_open_stock_orders(info="id") == [keep["id"]] and r_.cancel_stock_order(keep["id"]) == {} and "detail" in r_.cancel_stock_order(keep["id"]), str([(o_.status, o_.note) for o_ in a.orders.values()]))
    lists = {"price": r_.get_latest_price("AAPL"), "quotes": r_.get_quotes(["AAPL"]), "candles": r_.get_stock_historicals("AAPL", "5minute", "day"), "fundamentals": r_.get_fundamentals("AAPL"), "portfolio": r_.profiles.load_portfolio_profile(), "phoenix": r_.account.load_phoenix_account(),
             "hours": r_.markets.get_market_today_hours("XNYS"), "user": r_.build_user_profile(), "orders": r_.get_all_stock_orders(), "instrument": r_.get_instruments_by_symbols("AAPL"), "address": r_.helper.request_get("https://api.robinhood.com/quotes/AAPL/")}
    check("each list of Robinhood has an answer", all(lists.values()) and lists["price"] == ["100.000000"] and r_.get_latest_price("NOSUCHNAME") == [None] and r_.options.find_tradable_options("AAPL") == [], str({k: str(v)[:80] for k, v in lists.items()}))
    a, t = account([flat, flat], cash=10000.0, spot=True)
    a.available = {"BTCUSD"}
    r_ = robin_names.modules(a, lambda *x: a.now)["robin_stocks.robinhood"]
    r_.order_buy_crypto_by_price("BTC", 1000)
    coin, no = r_.crypto.get_crypto_positions()[0], r_.order_sell_crypto_by_quantity("BTC", 11)
    check("Robinhood's coins", (coin["currency"]["code"], float(coin["quantity"]), float(coin["cost_bases"][0]["direct_cost_basis"]), r_.get_crypto_quote("BTC", "mark_price")) == ("BTC", 10.0, 1000.0, "100.000000") and "non_field_errors" in no, f"{coin} {no}")


def coinbase():
    """Coinbase's advanced trading, its futures and the exchange before it: single orders, then the lists, the prices and the streams once"""
    flat = (100.0, 100.0, 100.0, 100.0)
    down, up = [flat, flat, (100, 101, 97, 98), flat], [flat, flat, (100, 106, 99, 105), flat]

    def new(rows, **k):
        a, t = account(rows, cash=10000.0, **k)
        a.available, a.text = {"BTCUSD", "ETHUSD"}, "BTC-USD ETH-USD"
        binance_names.Core.account = a
        return a, t, coinbase_names.modules(a, lambda *x: a.now)

    def done(a):
        return [(round(q, 9), px) for _, _, q, px, _ in a.fills]
    a, t, names = new(down, spot=True)
    x = names["coinbase.rest"].RESTClient(api_key="k", api_secret="s")
    r = x.market_order_buy(client_order_id="1", product_id="BTC-USD", quote_size="1000")
    o, money = x.get_order(r["success_response"]["order_id"]), {k["currency"]: k.available_balance["value"] for k in x.get_accounts().accounts}
    check("Coinbase's purchase for money", r.success and (o.order.status, o["order"]["filled_size"]) == ("FILLED", "10") and money == {"USD": "9000", "BTC": "10", "ETH": "0"}, f"{r} {o} {money}")
    x.stop_limit_order_gtc_sell("2", "BTC-USD", "10", "98", "98.5", "STOP_DIRECTION_STOP_DOWN")
    waits = [k["status"] for k in x.list_orders(order_status=["OPEN"])["orders"]]
    a.advance(t + 240)
    no = x.market_order_sell("3", "BTC-USD", "1")
    check("Coinbase's stop with a limit", waits == ["OPEN"] and done(a) == [(10.0, 100.0), (-10.0, 98.5)], f"{waits} {a.fills}")
    check("Coinbase refuses a sale of nothing", not no["success"] and no["error_response"]["error"] == "INSUFFICIENT_FUND" and not hasattr(no, "success_response"), str(no))
    a, t, names = new(up, spot=True)
    x.market_order_buy("1", "BTC-USD", base_size="5")
    x.trigger_bracket_order_gtc_sell("2", "BTC-USD", "5", "104", "95")
    a.advance(t + 240)
    check("Coinbase's target with a stop", done(a) == [(5.0, 100.0), (-5.0, 104.0)] and not a.waiting, str(a.fills))
    a, t, names = new(up)
    x.market_order_sell("1", "BIP-20DEC30-CDE", "100")
    p, w = x.list_futures_positions().positions[0], x.get_futures_balance_summary()["balance_summary"]["total_usd_balance"]["value"]
    x.close_position("2", "BIP-20DEC30-CDE")
    check("a hundred contracts of a hundredth", done(a) == [(-1.0, 100.0), (1.0, 100.0)] and (p.side, p.number_of_contracts, w) == ("SHORT", "100", "10000"), f"{a.fills} {p} {w}")
    a, t, names = new(up, spot=True)
    y = names["cbpro"].AuthenticatedClient("k", "s", "p")
    r = y.place_market_order(product_id="BTC-USD", side="buy", funds="1000")
    fill = next(y.get_fills(order_id=r["id"]))
    check("the older exchange fills after its answer", (r["status"], r["filled_size"], y.get_order(r["id"])["filled_size"], fill["price"]) == ("pending", "0", "10", "100"), f"{r} {fill}")
    q = y.place_limit_order(product_id="BTC-USD", side="sell", price="104", size="10")
    waits, left = [k["id"] for k in y.get_orders()], next(k for k in y.get_accounts() if k["currency"] == "BTC")["available"]
    a.advance(t + 240)
    check("its limit order", waits == [q["id"]] and left == "0" and done(a) == [(10.0, 100.0), (-10.0, 104.0)] and y.place_market_order("BTC-USD", "sell", "1") == {"message": "Insufficient funds"}, f"{waits} {left} {a.fills}")
    a, t, names = new(down, spot=True)
    new_, old = "https://api.coinbase.com/api/v3/brokerage/", "https://api.exchange.coinbase.com/"
    paths = ("accounts products?product_type=SPOT products?product_type=FUTURE market/products/BTC-USD/candles?granularity=ONE_HOUR&limit=2 market/products/BTC-USD product_book?product_id=BTC-USD&limit=2 best_bid_ask?product_ids=BTC-USD "
             "products/BTC-USD/ticker?limit=3 orders/historical/batch?order_status=OPEN orders/historical/fills portfolios portfolios/u cfm/positions cfm/balance_summary intx/portfolio/u intx/positions/u transaction_summary time")
    asked = {new_ + p: None for p in paths.split()} | {old + p: None for p in "products products/BTC-USD/candles?granularity=3600 products/BTC-USD/ticker products/BTC-USD/stats products/BTC-USD/book?level=2 products/BTC-USD/trades accounts orders?status=all fills time".split()} | {
        "https://api.coinbase.com/v2/" + p: None for p in ("prices/BTC-USD/spot", "exchange-rates?currency=BTC", "time")}
    for u in asked:
        asked[u] = coinbase_names.rest("GET", u)
    odd = {u: str(v)[:200] for u, v in asked.items() if v[0] != 200 or not v[1] or not json.dumps(v[1])}
    check("each address of Coinbase has an answer", set(odd) <= {old + "orders?status=all", old + "fills"}, str(odd))
    heard = []
    for url, first in (("wss://advanced-trade-ws.coinbase.com", [{"type": "subscribe", "product_ids": ["BTC-USD"], "channel": c} for c in ("ticker", "candles", "level2", "market_trades", "heartbeats", "user")]),
                       ("wss://ws-feed.exchange.coinbase.com", [{"type": "subscribe", "product_ids": ["BTC-USD"], "channels": ["ticker", "matches", "level2_batch", "heartbeat"]}])):
        feed = binance_names.socket_of(url)
        for q in first:
            feed.hear(json.dumps(q))
        feed.step()
        heard += [m.get("channel") or m["type"] for m in feed.ready if "subscriptions" not in (m.get("channel"), m.get("type"))]
    check("the streams of both", heard == ["ticker", "candles", "l2_data", "market_trades", "heartbeats", "user", "ticker", "match", "snapshot", "heartbeat"], str(heard))


def gate():
    """gate_api: the generated client over Gate's addresses"""
    flat, up = (100.0, 100.0, 100.0, 100.0), (100.0, 104.0, 100.0, 104.0)

    def new(rows, spot):
        a, t = account(rows, spot=spot)
        a.available = {"BTCUSD", "ETHUSD"}
        binance_names.modules(a, lambda *x: a.now)
        m = gate_names.modules(a, lambda *x: a.now)["gate_api"]
        return a, t, m, m.ApiClient(m.Configuration(key="k", secret="s"))

    a, t, m, client = new([flat, up, (104.0,) * 4], False)
    f = m.FuturesApi(client)
    size, before = float(f.get_futures_contract("usdt", "BTC_USDT").quanto_multiplier), float(f.list_futures_accounts("usdt").total)
    first = f.create_futures_order("usdt", m.FuturesOrder(contract="BTC_USDT", size=1000, price="0", tif="ioc"))
    aim = f.create_futures_order(settle="usdt", futures_order=m.FuturesOrder(contract="BTC_USDT", size=-1000, price="103", tif="gtc", reduce_only=True))
    held = f.list_positions(settle="usdt", holding=True)
    check("gate_api: bought, a target waits", (first.status, first.finish_as, first.fill_price, aim.status, [(p.contract, p.size, float(p.entry_price)) for p in held], [o.id for o in f.list_futures_orders("usdt", "open")])
          == ("finished", "filled", "100", "open", [("BTC_USDT", 1000, 100.0)], [aim.id]), str((first, aim, held)))
    a.advance(t + 120)
    c, book = f.list_futures_candlesticks("usdt", "BTC_USDT", interval="1m", limit=2), f.list_futures_order_book("usdt", "BTC_USDT", limit=1)
    done = f.get_futures_order("usdt", str(aim.id))
    check("gate_api: the target is met", (done.status, done.fill_price, float(f.get_position("usdt", "BTC_USDT").size), round(float(f.list_futures_accounts("usdt").total) - before, 6)) == ("finished", "103", 0.0, round(1000 * size * 3, 6))
          and [(x.t - t, x.h) for x in c] == [(60, "104"), (120, "104")] and float(book.bids[0].p) < 104 < float(book.asks[0].p), str((done, c, book)))
    try:
        f.cancel_futures_order("usdt", "77")
        said = ""
    except m.exceptions.GateApiException as e:
        said = (e.label, e.status, isinstance(e, m.ApiException))
    check("gate_api: an order that never was", said == ("ORDER_NOT_FOUND", 400, True), str(said))
    a, t, m, client = new([flat, up], False)
    f = m.FuturesApi(client)
    f.create_order(m.Order(contract="BTC_USDT", size=1000, price="0", tif="ioc"), settle="usdt")
    wait = f.create_order(m.Order(contract="BTC_USDT", size=-1000, price="110", tif="gtc"), settle="usdt")
    said = f.cancel_order(wait.id, settle="usdt", contract="BTC_USDT").finish_as, f.list_orders(settle="usdt", contract="BTC_USDT", status="open"), f.list_futures_positions("usdt")[0].size, hasattr(f.get_futures_account(settle="usdt"), "locked")
    check("gate_api: names the client has not, and what an answer has not", said == ("cancelled", [], 1000, False), str(said))
    a = ex.Account([Path(tempfile.mkdtemp())], 0, 86400, 1000.0, True, 1.0)
    a.available, a.others = {"BTCUSD", "ON", "TSLA", "EURUSD"}, ["EURUSD"]
    said = [a._find(n) for n in ("ONUSDT", "ON_USDT", "ON", "TSLAUSDT", "BTC_USDT")]
    check("a coin with the name of a share", said == ["EURUSD", "EURUSD", "ON", "TSLA", "BTCUSD"], str(said))
    a, t, m, client = new([flat, up], True)
    s = m.SpotApi(client)
    o = s.create_order(m.Order(currency_pair="BTC_USDT", type="limit", side="buy", amount="2", price="101"))
    purse = {x.currency: float(x.available) for x in s.list_spot_accounts()}
    check("gate_api: spot", (o.status, s.list_tickers(currency_pair="BTC_USDT")[0].last, purse.get("BTC"), s.cancel_orders("BTC_USDT"), o.to_dict()["side"]) == ("closed", "100", 2.0, [], "buy"), str((o, purse)))


def iq():
    """iqoptionapi: a bet's expiry, its position from the purchase to there, what it brings, what the purse says"""
    flat, up, down = (1.1, 1.1, 1.1, 1.1), (1.1, 1.102, 1.1, 1.102), (1.102, 1.102, 1.099, 1.099)
    ends = [iq_names.expiry(*x) for x in ((0, 1), (29, 1), (31, 1), (0, 5), (610, 15), (0, 5, True), (280, 5, True))]
    check("IQ Option: expiries", ends == [60, 60, 120, 300, 1800, 300, 600], str(ends))

    def new(rows):
        a, t = account(rows, name="EURUSD", cash=10000.0)
        iq_names.modules(a, lambda *x: a.now)
        return a, t, iq_names.IQ_Option("x", "y")

    a, t, api = new([flat, up, down, (1.099, 1.099, 1.099, 1.099), flat])
    good, one = api.buy(10, "EURUSD-OTC", "call", 1)
    _, two = api.buy_digital_spot("EURUSD", 20, "PUT", 1)
    waits = (good, api.get_balance(), api.check_win_digital_v2(two), api.get_all_open_time()["turbo"]["EURUSD-OTC"]["open"], api.get_all_profit()["EURUSD"]["turbo"], api.buy(0.5, "EURUSD", "call", 1)[0], api.buy(10, "EURUSD", "long", 1)[0])
    check("IQ Option: two bets at once", waits == (True, 9970.0, (False, None), True, 0.85, False, False) and [round(q * p) for _, _, q, p, _ in a.fills] == [1000, -2000], str(waits) + str(a.fills))
    a.advance(t + 60)
    same = [api.check_win_v3(one), api.check_win_v4(one), api.check_win_digital_v2(two), api.get_balance()]
    check("IQ Option: the same price gives the stake back", same == [0.0, ("equal", 0.0), (True, 0.0), 10000.0], str(same))
    _, one = api.buy(10, "EURUSD", "call", 1)
    _, two = api.buy(10, "EURUSD", "put", 2)
    a.advance(t + 120)
    word, value = api.check_win_v3(one)
    a.advance(t + 180)
    c = api.get_candles("EURUSD", 60, 2, t + 180)
    check("IQ Option: won at the opening behind its expiry", (word, value, api.check_win(two), api.get_balance()) == ("win", 8.5, "win", 10017.0) and [(x["from"] - t, x["min"], x["max"]) for x in c] == [(120, 1.099, 1.102), (180, 1.099, 1.099)], str(c))
    rows = api.get_optioninfo_v2(5)["msg"]["closed_options"]
    check("IQ Option: what was, the newest first", [(x["win"], x["win_amount"]) for x in rows] == [("win", 18.5), ("win", 18.5), ("equal", 20.0), ("equal", 10.0)] and iq_names.score(a) == {"count": 4, "won": 2, "lost": 0, "equal": 2, "net": 17.0}, str(rows))
    says = asked.Asked((), ("EURUSD", "EURUSD,GBPUSD", "1"), "10", "2024-12-02")
    menu = chr(10).join(("Deseja operar na", " 1 - Digital", " 2 - Binaria :: "))
    got = [says.answer(q) for q in ("Indique uma paridade para operar: ", "Indique um valor para entrar: ", "Indique o valor de Stop Loss: ", "Indique a quantia de martingales: ", menu, "Tipo de conta (REAL OU PRACTICE)", "Aperte enter", "Enter quantity (1-100): ", "Use demo account? ")]
    check("[ROMANCE] questions", got == ["EURUSD", "10", "100000", "0", "1", "PRACTICE", "", "10", None], str(got))


def fxcm():
    """fxcmpy: each trade by itself, its stop and its target in pips or as prices, a part of it closed, what is over"""
    flat, low, high = (1.1, 1.1, 1.1, 1.1), (1.1, 1.1005, 1.0975, 1.098), (1.098, 1.1055, 1.098, 1.105)

    def new(rows):
        a, t = account(rows, name="EURUSD")
        fxcm_names.modules(a, lambda *x: a.now)
        return a, t, fxcm_names.fxcmpy(access_token="x")

    a, t, con = new([flat, low, high, flat])
    one = con.open_trade("EUR/USD", True, 10, is_in_pips=True, stop=-20, limit=50, time_in_force="GTC", order_type="AtMarket")
    two = con.open_trade(symbol="EUR/USD", is_buy=False, amount=20, is_in_pips=False, limit=1.0980, stop=1.2)
    rows = con.get_open_positions()
    check("FXCM: bought and sold at once", rows["amountK"].tolist() == [10, 20] and rows["isBuy"].tolist() == [True, False] and rows["tradeId"].tolist() == [one.get_tradeId(), two.get_tradeId()]
          and rows["stop"].round(5).tolist() == [1.098, 1.2] and [p.quantity for p in con.trades().values()] == [10000.0, -20000.0] and con.get_open_trade_ids() == rows["tradeId"].tolist(), rows.to_string())
    a.advance(t + 120)
    over = con.get_closed_positions()
    check("FXCM: a stop and a target in one minute, each its own trade's", sorted(over["tradeId"]) == rows["tradeId"].tolist() and over["close"].round(5).tolist() == [1.098, 1.098] and over["open"].tolist() == [1.1, 1.1]
          and sorted(over["grossPL"]) == [-20.0, 40.0] and sorted(over["visiblePL"]) == [-20.0, 20.0] and not len(con.get_open_positions()), over.to_string())
    a, t, con = new([flat, low, high, flat])
    one = con.create_market_buy_order("EUR/USD", 30)
    con.close_trade(trade_id=one.get_tradeId(), amount=10)
    con.change_trade_stop_limit(one.get_tradeId(), is_stop=False, rate=50, is_in_pips=True)
    a.advance(t + 60)
    left, total = con.get_open_position(one.get_tradeId()), con.get_summary()
    check("FXCM: a part closed, a target set later", left.get_amountK() == 20 and round(left.get_limit(), 5) == 1.105 and total["avgBuy"].round(5).tolist() == [1.1] and total["amountK"].tolist() == [20], str(left) + total.to_string())
    a.advance(t + 180)
    check("FXCM: the rest at the target", [(round(x), round(p, 5)) for _, _, x, p, _ in a.fills] == [(30000, 1.1), (-10000, 1.1), (-20000, 1.105)] and round(con.get_accounts_summary()["equity"][0] - 100000) == 100, str(a.fills))
    a, t, con = new([flat, low, high, flat])
    con.create_entry_order(symbol="EUR/USD", is_buy=True, amount=5, rate=1.1010, time_in_force="GTC", order_type="Entry", is_in_pips=False, stop=1.0990)
    waits = con.get_orders()
    a.advance(t + 120)
    before = len(a.fills)
    a.advance(t + 240)
    check("FXCM: an entry above the price", waits["isStopOrder"].tolist() == [True] and waits["buy"].tolist() == [1.101] and before == 0 and [round(p, 4) for _, _, _, p, _ in a.fills][0] == 1.101 and len(con.get_orders()) == 0, f"{before} {a.fills}")
    c = con.get_candles("EUR/USD", period="m1", number=3)
    some = con.get_candles("EUR/USD", period="m1", number=2, columns=["bidclose", "tickqty"])
    check("FXCM: candles that are over", c["bidclose"].tolist()[:2] == [1.1, 1.098] and list(some.columns) == ["bidclose", "tickqty"] and len(some) == 2, c.to_string())
    con.subscribe_market_data("EUR/USD")
    try:
        con.open_trade("EUR/USD", True, 0)
        said = ""
    except fxcm_names.ServerError as e:
        said = str(e)
    none = new([flat])[2].get_open_positions_summary()
    check("FXCM: the sum over no positions", none["grossPL"].tolist() == [0] and none["isTotal"].tolist() == [True] and not len(new([flat])[2].get_summary()), none.to_string())
    check("FXCM: prices, and an order over nothing", con.is_subscribed("EUR/USD") and con.get_prices("EUR/USD").Ask.iloc[-1] == con.get_last_price("EUR/USD").Bid and "invalid quantity" in said, said)


def venues():
    """Bitget, BingX, MEXC, Gate, KuCoin's futures and Delta at their own addresses: single orders, then every address of theirs once"""
    flat = (100.0, 100.0, 100.0, 100.0)
    down, up = [flat, flat, (100, 101, 97, 98), flat], [flat, flat, (100, 106, 99, 105), flat]

    def new(rows, **k):
        a, t = account(rows, **k)
        coin_names.modules(a, lambda *x: a.now)
        binance_names.Core.account, binance_names.Core.ask = a, staticmethod(lambda *x: a.now)
        return a, t

    def ask(method, url, params=None, data=None):
        got = venue_names.rest(method, url, params, data)
        return got[0], json.loads(json.dumps(got[1]))

    def done(a):
        return [(round(q, 9), px) for _, _, q, px, _ in a.fills]
    bitget, old, bingx = "https://api.bitget.com/api/v2/", "https://api.bitget.com/api/mix/v1/", "https://open-api.bingx.com/openApi/swap/v2/"
    mexc, gate = "https://contract.mexc.com/api/v1/", "https://api.gateio.ws/api/v4/"
    kucoin, delta = "https://api-futures.kucoin.com/api/v1/", "https://api.india.delta.exchange/v2/"
    a, t = new(down)
    ask("POST", bitget + "mix/order/place-order", None, json.dumps({"symbol": "BTCUSDT", "size": "2", "side": "buy", "tradeSide": "open", "orderType": "market", "presetStopLossPrice": "98.5", "presetStopSurplusPrice": "110"}))
    p = ask("GET", bitget + "mix/position/all-position?productType=USDT-FUTURES")[1]["data"][0]
    a.advance(t + 240)
    check("Bitget's entry with its levels", (p["holdSide"], p["total"], p["stopLoss"], p["takeProfit"]) == ("long", "2", "98.5", "110") and done(a) == [(2.0, 100.0), (-2.0, 98.5)] and not a.waiting, f"{p} {a.fills}")
    a, t = new(up)
    short = {"symbol": "BTCUSDT", "size": "1", "side": "sell", "orderType": "market"}
    ask("POST", bitget + "mix/order/place-order", None, {**short, "tradeSide": "open"})
    ask("POST", bitget + "mix/order/place-order", None, {**short, "tradeSide": "close"})
    no = ask("POST", bitget + "mix/order/place-order", None, {**short, "tradeSide": "close"})
    check("Bitget closes a short with sell and close", done(a) == [(-1.0, 100.0), (1.0, 100.0)] and (no[0], no[1]["code"]) == (400, "22002"), f"{a.fills} {no}")
    ask("POST", old + "order/placeOrder", None, {"symbol": "BTCUSDT_UMCBL", "size": "3", "side": "open_long", "orderType": "market"})
    ask("POST", old + "plan/placePositionsTPSL", None, {"symbol": "BTCUSDT_UMCBL", "planType": "pos_profit", "triggerPrice": "104", "holdSide": "long"})
    p = ask("GET", old + "position/singlePosition", {"symbol": "BTCUSDT_UMCBL"})[1]["data"][0]
    a.advance(t + 240)
    check("Bitget's version 1", (p["averageOpenPrice"], p["symbol"]) == ("100", "BTCUSDT_UMCBL") and done(a)[2:] == [(3.0, 100.0), (-3.0, 104.0)], f"{p} {a.fills}")
    a, t = new(up)
    first = ask("POST", bingx + "trade/order?symbol=BTC-USDT&side=BUY&positionSide=LONG&type=MARKET&quantity=2&signature=x", None, {})[1]["data"]["order"]
    aim = ask("POST", bingx + "trade/order", {"symbol": "BTC-USDT", "side": "SELL", "positionSide": "LONG", "type": "TAKE_PROFIT_MARKET", "stopPrice": "104", "quantity": 2})[1]["data"]["order"]
    p = ask("GET", bingx + "user/positions", {"symbol": "BTC-USDT"})[1]["data"][0]
    a.advance(t + 240)
    check("BingX", (first["status"], aim["status"], p["positionSide"], p["positionAmt"]) == ("FILLED", "NEW", "LONG", "2") and done(a) == [(2.0, 100.0), (-2.0, 104.0)], f"{first} {aim} {p} {a.fills}")
    newest, oldest = ([x["time"] for x in ask("GET", f"https://open-api.bingx.com/openApi/swap/{v}/quote/klines?symbol=BTC-USDT&interval=1m&limit=3")[1]["data"]] for v in ("v3", "v2"))
    check("BingX's two orders of the candles", newest == oldest[::-1] and oldest == sorted(oldest) and len(oldest) == 3, f"{newest} {oldest}")
    a, t = new(down)
    ask("POST", mexc + "private/order/submit", None, {"symbol": "BTC_USDT", "vol": 20000, "side": 1, "type": 5, "openType": 1, "stopLossPrice": 98.5})
    p = ask("GET", mexc + "private/position/open_positions")[1]["data"][0]
    a.advance(t + 240)
    check("MEXC in contracts", (p["holdVol"], p["positionType"], p["holdAvgPrice"]) == (20000, 1, 100.0) and done(a) == [(2.0, 100.0), (-2.0, 98.5)], f"{p} {a.fills}")
    a, t = new(down, spot=True, cash=1000.0)
    ask("POST", "https://api.mexc.com/api/v3/order?symbol=BTCUSDT&side=BUY&type=MARKET&quoteOrderQty=250&signature=x")
    held = {x["asset"]: float(x["free"]) for x in ask("GET", "https://api.mexc.com/api/v3/account")[1]["balances"]}
    check("MEXC's spot in Binance's words", done(a) == [(2.5, 100.0)] and held.get("BTC") == 2.5, f"{a.fills} {held}")
    a, t = new(down)
    ask("POST", gate + "futures/usdt/orders", None, {"contract": "BTC_USDT", "size": 20000, "price": "0", "tif": "ioc"})
    ask("POST", gate + "futures/usdt/price_orders", None, {"initial": {"contract": "BTC_USDT", "size": 0, "price": "0", "close": True}, "trigger": {"price": "98.5", "rule": 2}})
    p, w = ask("GET", gate + "futures/usdt/positions/BTC_USDT")[1], ask("GET", gate + "futures/usdt/price_orders?status=open")[1][0]["trigger"]
    a.advance(t + 240)
    check("Gate in contracts", (p["size"], w["price"], w["rule"]) == (20000, "98.5", 2) and done(a) == [(2.0, 100.0), (-2.0, 98.5)], f"{p} {w} {a.fills}")
    a, t = new(down, spot=True, cash=1000.0)
    ask("POST", gate + "spot/orders", None, {"currency_pair": "BTC_USDT", "type": "market", "side": "buy", "amount": "250"})
    ask("POST", gate + "spot/orders", None, {"currency_pair": "BTC_USDT", "side": "buy", "amount": "1", "price": "98"})
    many = len(ask("GET", gate + "spot/orders?currency_pair=BTC_USDT&status=open")[1])
    a.advance(t + 240)
    check("Gate's spot: money at the market, coins at a price", many == 1 and done(a) == [(2.5, 100.0), (1.0, 98.0)], f"{many} {a.fills}")
    a, t = new(down)
    ask("POST", kucoin + "orders", None, json.dumps({"clientOid": "a1", "symbol": "XBTUSDTM", "side": "buy", "type": "market", "size": 2000, "leverage": "10"}))
    ask("POST", kucoin + "orders", None, {"clientOid": "a2", "symbol": "XBTUSDTM", "side": "sell", "type": "market", "stop": "down", "stopPrice": "98.5", "closeOrder": True})
    p = ask("GET", kucoin + "position?symbol=XBTUSDTM")[1]["data"]
    a.advance(t + 240)
    check("the address of KuCoin's futures", p["currentQty"] == 2000 and done(a) == [(2.0, 100.0), (-2.0, 98.5)], f"{p} {a.fills}")
    a, t = new(up)
    ask("POST", delta + "orders", None, '{"product_id": 27, "size": 2000, "side": "buy", "order_type": "market_order"}')
    ask("POST", delta + "orders/bracket", None, {"product_id": 27, "stop_loss_order": {"order_type": "market_order", "stop_price": "97"}, "take_profit_order": {"order_type": "market_order", "stop_price": "104"}})
    p = ask("GET", delta + "positions/margined")[1]["result"][0]
    a.advance(t + 240)
    no = ask("POST", delta + "orders", None, {"product_symbol": "BTCUSD", "size": 1, "side": "sell", "order_type": "market_order", "reduce_only": "true"})
    check("Delta", (p["product_symbol"], p["size"]) == ("BTCUSD", 2000) and done(a) == [(2.0, 100.0), (-2.0, 104.0)] and not a.waiting and (no[0], no[1]["error"]["code"]) == (400, "no_position_for_reduce_only"), f"{p} {a.fills} {no}")
    a, t = new([*up, flat, flat])
    for k, way in enumerate(("buy", "sell", "buy")):
        ask("POST", bitget + "mix/order/place-order", None, {"symbol": "BTCUSDT", "size": "1", "side": way, "orderType": "market"})
    ask("POST", bitget + "mix/order/place-order", None, {"symbol": "BTCUSDT", "size": "1", "side": "buy", "orderType": "limit", "price": "90"})
    ask("POST", bitget + "mix/order/place-plan-order", None, {"symbol": "BTCUSDT", "size": "1", "side": "sell", "orderType": "market", "triggerPrice": "80"})
    a.advance(t + 240)
    wrong = []
    for base, names, more in VENUE_PATHS:
        for path in names.split():
            try:
                got = ask("GET", base + path, more)
            except Exception as e:      # noqa: BLE001 - told below
                got = 0, repr(e)
            told = got[1].get("data", got[1].get("result", 1)) if isinstance(got[1], dict) else got[1]
            if got[0] != 200 or told is None or told == {} or isinstance(got[1], dict) and got[1].get("code", 0) not in (0, "00000", "200000"):
                wrong.append((base + path, got))
    check("every address of the six", not wrong, str(wrong)[:900])


def run(job):
    folder, bars, name, text = job
    d = folder / name.replace(" ", "_")
    d.mkdir()
    (d / "program.py").write_text(text, encoding="utf-8")
    for file, body in MODULES.get(name, {}).items():
        (d / "modules/program").mkdir(parents=True, exist_ok=True)
        (d / "modules/program" / file).write_text(body, encoding="utf-8")
    if name in FILES:
        blobs, (path, files) = {}, FILES[name]
        for file, body in files.items():
            blobs[file] = hashlib.sha1(b"blob %d\0" % len(body) + body.encode()).hexdigest()
            (d / "data/blobs" / blobs[file][:2]).mkdir(parents=True, exist_ok=True)
            (d / "data/blobs" / blobs[file][:2] / blobs[file]).write_bytes(body.encode())
        (d / "data/bots").mkdir()
        (d / "data/bots" / (hashlib.sha256((d / "program.py").read_bytes()).hexdigest() + ".json")).write_text(json.dumps({"path": path, "files": blobs}), encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(WORKER), "--file", str(d / "program.py"), "--run-dir", str(d), "--bars", str(bars), "--start", START, "--end", END, "--trades", "--equity", "--time-limit", "1200",       # on a busy computer a short limit makes the clock coarser, [COARSE], and moves the trades
                        *(["--modules", str(d / "modules")] if name in MODULES else []), *(["--data", str(d / "data")] if name in FILES else [])],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
    try:
        return name, json.loads((d / "result.json").read_text(encoding="utf-8"))
    except OSError:
        return name, {"status": "none", "stderr": p.stderr[-1500:]}


def main():
    orders()
    fxcm()
    iq()
    gate()
    bars_of_ib()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        bars = folder / "bars"
        bars.mkdir()
        m = markets()
        for name, x in m.items():
            np.savez(bars / f"{name}_1m.npz", **x)
        with ThreadPoolExecutor(6) as pool:
            got = dict(pool.map(run, [(folder, bars, n, t) for n, t in PROGRAMS.items()]))
    coin, share, bought, pair = crossing(m["BTCUSD"], 10), crossing(m["AAPL"], 15), crossing(m["BTCUSD"], 10, short=False), crossing(m["EURUSD"], 10)
    moved = in_india(m["AAPL"])
    world = dict(zip(moved["time"].tolist(), moved["world"].tolist()))
    indian = [(world[a], world[b], *x) for a, b, *x in crossing(moved, 3 + 46 / 60, anchor=2700)]
    moved = in_hong_kong(m["AAPL"])
    world = dict(zip(moved["time"].tolist(), moved["world"].tolist()))
    far = [(world[a], world[b], *x) for a, b, *x in crossing(moved, 1.5 + 1 / 60, anchor=1800)]
    moved = in_shanghai(m["AAPL"])
    world = dict(zip(moved["time"].tolist(), moved["world"].tolist()))
    near_by = [(world[a], world[b], *x) for a, b, *x in crossing(moved, 1.5 + 1 / 60, short=False, anchor=5400, shanghai=True)]
    for name in PROGRAMS:
        r = (got[name].get("results") or [{}])[0]
        if name == "by day":        # it fails at midnight and is there when the exchange opens [BY-DAY]
            check("a program that fails until the exchange opens", bool(r.get("open_at_end")) and r.get("orders") == 1, str(got[name])[:900])
            continue
        if name == "nothing":
            check("a file that starts nothing", got[name]["status"] in ("no_strategy", "no_market"), str(got[name])[:300])
            continue
        if name == "the last seconds of a day":         # nine o'clock in Seoul is midnight UTC
            x, days = r.get("trade_list", []), pd.date_range(START, END, freq="D")[:-1]
            check(f"{name}: {len(days)} trades", len(x) == len(days) and all(a[0] % 86400 < (60 if k else 36060) and a[1] % 86400 == 86390 and a[0] // 86400 == a[1] // 86400 for k, a in enumerate(x)) and not r["open_at_end"],
                  f"{len(x)} {[(a[0] % 86400, a[1] % 86400) for a in x[:3]]} {r.get('open_at_end')} {str(got[name])[:500]}")
            continue
        won = name in ("pyupbit", "pybithumb", "api.upbit.com")          # a spot account in won: all its money on each trade
        want, many = (indian, 10) if name in INDIA else (far, 10) if name == "futu" else (near_by, 100) if name == "xtquant" else (crossing(m["AAPL"], 15, anchor=1800), 10) if name == "moomoo" else (crossing(m["AAPL"], 15, short=False), 10) if name == "robin_stocks" else (bought, 1) if won or name in ("kucoin-python", "cbpro") else (pair, 1000) if name in ("oandapyV20", "v20", "OANDA's address", "fxcmpy", "metaapi_cloud_sdk") else (share, 10) if name in ("alpaca_trade_api", "alpaca-py", "alpaca's older stream", "ib_insync", "ibapi") else (coin, 1)
        if name == "alpaca's older stream":    # its first minute bar comes a minute after the start
            t = m["AAPL"]
            i = int(np.searchsorted(t["time"], want[0][0] + 60))
            want = [(int(t["time"][i]), want[0][1], want[0][2], t["o"][i], want[0][4]), *want[1:]]
        if name == "seconds of an hour":       # it acts from second 20 to 30: the clock stops in the middle
            want = [(a + 25, b + 25, *x) for a, b, *x in want]
        have = [(int(t[0]), int(t[1]), 1 if t[7] == "long" else -1, t[3], t[4]) for t in r.get("trade_list", [])]
        near = 300 if name == "locks held in sleep" else 120 if name in ("ibapi", "cbpro", "moomoo") or name in VISITED else 0        # its answers and its fills come a minute later each; a visitor comes some seconds after the start, a lock is held for minutes, a stream speaks from the next minute on
        same = len(have) == len(want) and all(abs(a[0] - b[0]) <= near and abs(a[1] - b[1]) <= near and a[2] == b[2] and (near or abs(a[3] - b[3]) + abs(a[4] - b[4]) < 1e-6) for a, b in zip(have, want))
        gross = 10000 * float(np.prod([b[4] / b[3] for b in want])) - 10000 if won else sum((b[4] - b[3]) * b[2] * many for b in want)
        fine = sum(abs(b[4] - b[3]) for b in want) * 0.01 if "bitmex" in name else 1e-3       # whole dollars, not whole coins
        check(f"{name}: {len(want)} trades", same and (near or abs(r["net"] - gross) < fine), f"{len(have)} {have[:3]} {want[:3]} net {r.get('net')} {gross} {str({k: v for k, v in got[name].items() if k != 'results'})[:700]}")
    for name, way in {"locks held in sleep": None, "a chat": "/start_trading", "telebot": "/start", "aiogram": "/start", "a question for news": "/start", "a page": "/api/start_bot"}.items():
        if name in VISITED:
            check(f"{name}: only the start is asked for", got[name].get("requests") == (way and [["POST" if name == "a page" else "CHAT", way, 200]]), str(got[name].get("requests")))
    check("ib_insync: a listener that fails is noted", sum(got["ib_insync"].get("loop_errors", {}).values()) >= 10 and "main_error" not in got["ib_insync"], str(got["ib_insync"].get("loop_errors")))
    r = got["ccxt"]["results"][0]
    t = m["BTCUSD"]
    pos, cash = np.zeros(len(t["time"])), np.zeros(len(t["time"]))
    entry = coin[-1][1]
    for a, b, side, p, q in coin + [(entry, None, -coin[-1][2], coin[-1][4], None)]:
        pos[np.searchsorted(t["time"], a)] += side
        cash[np.searchsorted(t["time"], a)] -= side * p
        if b:
            pos[np.searchsorted(t["time"], b)] -= side
            cash[np.searchsorted(t["time"], b)] += side * q
    pos, cash = np.cumsum(pos), np.cumsum(cash)
    n = int(np.searchsorted(t["time"], pd.Timestamp(END).timestamp(), side="right"))
    close, up, down = (cash + np.where(pos > 0, pos * t[x], pos * t[y]) for x, y in (("c", "c"), ("h", "l"), ("l", "h")))
    fall = np.max(np.maximum.accumulate(np.maximum(np.maximum(close, up), 0))[:n] - np.minimum(close, down)[:n])
    check("equity drawdown", abs(fall - r["equity_dd"]) < 1.0, f"{fall} {r['equity_dd']}")
    core, noon = alpaca_names.Core(), pd.Timestamp("2025-01-15 12:00", tz="America/New_York")
    core.account, core.machine, here = types.SimpleNamespace(now=noon.timestamp()), ex.NEW_YORK, noon.tz_localize(None).to_pydatetime()
    ago = lambda a, b: tuple(None if x is None else round((core.account.now - x) / 60) for x in core.meant(a, b))  # noqa: E731
    hour, there = pd.Timedelta(hours=1).to_pytimedelta(), noon.tz_convert("UTC")
    got = [ago(here - hour, here), ago((here - hour).isoformat() + "Z", here.isoformat() + "Z"), ago(here - hour, None), ago(there - hour, there), ago(there.tz_localize(None).to_pydatetime() - hour, None),
           ago("2025-01-14", here), ago("2025-01-14", "2025-01-14")]
    check("prices up to a machine's own now", got == [(60, 0), (60, 0), (360, None), (60, 0), (60, None), (2460, 0), (2460, 1020)], str(got))        # [MEANT-NOW]
    core.machine = None
    check("a machine in UTC", ago(here - hour, here) == (360, 300), str(ago(here - hour, here)))
    money = ex.ByNumber([{"asset": "USDT"}])
    check("the money asset by its number", money[6] is money[0] is money[-1] and len(money) == 1 and list(money) == [{"asset": "USDT"}], str(money))
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
