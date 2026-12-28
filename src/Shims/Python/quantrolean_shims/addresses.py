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
"""addresses.py: [OWN-ADDRESSES] an exchange asked at its own address answers from the account of exchange.py, whichever package asks: requests, urllib,
http.client, httpx or aiohttp (with its sockets). Messengers take every message (chats.py); any other address has no net behind it.

Yahoo's chart, the package yfinance and CoinGecko's prices are answered here, the exchanges' addresses by the `rest` of their own modules: (status, answer) or None."""
from __future__ import annotations

import asyncio
import datetime
import http.client
import importlib.util
import io
import json
import re
import ssl
import sys
import time
import types
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo

import numpy as np
import pandas as pd

from . import binance_names, exchange as ex, standins

FINE = b'{"ok": true, "result": [], "status": 200}'
OWN_NET = re.compile(r"^https?://(?:\w+\.)?(ipify\.org|ipinfo\.io|ifconfig\.me|icanhazip\.com|checkip\.amazonaws\.com|ipecho\.net|ident\.me|ip-api\.com|httpbin\.org/ip)", re.I)      # what its own address is
COINS = {"bitcoin": "BTC", "ethereum": "ETH", "solana": "SOL", "ripple": "XRP", "litecoin": "LTC", "dogecoin": "DOGE", "polkadot": "DOT", "avalanche-2": "AVAX", "bitcoin-cash": "BCH", "binancecoin": "BNB", "cardano": "ADA", "chainlink": "LINK"}
SPANS = {"d": 86400, "wk": 604800, "mo": 2592000, "y": 31536000, "h": 3600, "m": 60}


class Fast(dict):
    """Ticker.info and Ticker.fast_info: by key and by name, in both spellings"""

    def __missing__(self, key):
        return self.get(re.sub("_(.)", lambda m: m[1].upper(), str(key)))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self[name]


def yahoo_package(prices) -> dict:
    """yfinance on the prices of the account: candles up to the moment, the one under way included. An index or a rate nobody has here (^VIX,
    ^TNX) has no candles, as a ticker Yahoo does not know"""
    m = standins.yfinance_module(None)

    def moment(value):
        t = pd.Timestamp(value, unit="s") if isinstance(value, (int, float)) else pd.Timestamp(value)
        return (t.tz_localize(prices.account.zone) if t.tzinfo is None else t).timestamp()

    def frame(ticker, start=None, end=None, interval="1d", period=None):
        n = re.fullmatch(r"(\d+)(\w+)", str(interval or "1d"))
        seconds, now = int(n[1]) * SPANS.get(n[2], 60) if n else 86400, prices.account.now
        reach = re.fullmatch(r"(\d+)(\w+)", str(period or "1mo"))
        since = moment(start) if start is not None else now - (int(reach[1]) * SPANS.get(reach[2], 86400) if reach else {"ytd": 31536000 / 2}.get(str(period), 315360000)) - (0 if seconds >= 86400 else 3 * 86400 if reach and reach[2] == "d" else 0)
        name, known = str(ticker).upper(), prices.account.market(str(ticker))
        rows = np.zeros((0, 6))
        if known is not None and not (str(ticker) in prices.account.substituted and re.match(r"\^|DX-Y", name)):
            _, rows = prices.candles(str(ticker), seconds, None, since, min(moment(end), now) if end is not None else None)
        if start is None and reach and reach[2] == "d" and seconds < 86400 and len(rows):       # so many days with trading
            day = (rows[:, 0] + (-18000 if prices.account.zone == "America/New_York" else 19800)) // 86400
            rows = rows[day >= np.unique(day)[-min(int(reach[1]), len(np.unique(day)))]]
        index = pd.to_datetime(rows[:, 0].astype(np.int64), unit="s", utc=True)
        index = pd.DatetimeIndex(index.tz_localize(None).normalize() if seconds >= 86400 else index, name="Date" if seconds >= 86400 else "Datetime")
        return pd.DataFrame({"Open": rows[:, 1], "High": rows[:, 2], "Low": rows[:, 3], "Close": rows[:, 4], "Adj Close": rows[:, 4], "Volume": rows[:, 5].astype(np.int64)}, index=index)

    def download(tickers=None, start=None, end=None, interval="1d", period=None, group_by="column", multi_level_index=False, **k):
        names = standins.ticker_list(tickers or "SPY")
        got = {t: frame(t, start, end, interval, period) for t in names}
        if k.get("auto_adjust"):
            got = {t: d.drop(columns="Adj Close") for t, d in got.items()}
        if len(names) == 1 and isinstance(tickers, str) and not multi_level_index and group_by != "ticker":
            return got[names[0]]
        out = pd.concat(got, axis=1, names=["Ticker", "Price"])
        return out if str(group_by) == "ticker" else out.swaplevel(0, 1, axis=1).sort_index(axis=1, level=0, sort_remaining=False)

    class Ticker:
        options, news, calendar, actions = (), [], {}, pd.DataFrame()

        def __init__(self, ticker, *a, **k):
            self.ticker = ticker

        def history(self, period=None, interval="1d", start=None, end=None, *a, **k):
            d = frame(self.ticker, start, end, interval, period).drop(columns="Adj Close")
            d.index = d.index.tz_localize(prices.account.zone) if d.index.tz is None else d.index.tz_convert(prices.account.zone)
            return d.assign(**{"Dividends": 0.0, "Stock Splits": 0.0})

        @property
        def info(self):
            d = frame(self.ticker, period="1y")
            if not len(d):
                return Fast(symbol=self.ticker)
            last, before = float(d["Close"].iloc[-1]), float(d["Close"].iloc[-2 if len(d) > 1 else -1])
            one = {k: float(d[c].iloc[-1]) for k, c in (("open", "Open"), ("dayHigh", "High"), ("dayLow", "Low"))}
            volume = int(d["Volume"].iloc[-1])
            return Fast(one, symbol=self.ticker, shortName=self.ticker, longName=self.ticker, currency="USD", lastPrice=last, currentPrice=last, regularMarketPrice=last, last_price=last, bid=last, ask=last, previousClose=before, regularMarketPreviousClose=before,
                        regularMarketOpen=one["open"], regularMarketDayHigh=one["dayHigh"], regularMarketDayLow=one["dayLow"], volume=volume, lastVolume=volume, regularMarketVolume=volume, averageVolume=int(d["Volume"].mean()),
                        tenDayAverageVolume=int(d["Volume"].tail(10).mean()), fiftyTwoWeekHigh=float(d["High"].max()), fiftyTwoWeekLow=float(d["Low"].min()), yearHigh=float(d["High"].max()), yearLow=float(d["Low"].min()),
                        fiftyDayAverage=float(d["Close"].tail(50).mean()), twoHundredDayAverage=float(d["Close"].tail(200).mean()))

        fast_info = basic_info = info

        def get_info(self):
            return self.info

        def option_chain(self, date=None):
            raise ValueError(f"{self.ticker}: no options here")

    m.download, m.Ticker, m.set_tz_cache_location = download, Ticker, lambda *a: None
    m.Tickers = lambda names, *a, **k: types.SimpleNamespace(tickers={t: Ticker(t) for t in standins.ticker_list(names)}, symbols=standins.ticker_list(names), history=lambda period=None, interval="1d", start=None, end=None, **k: download(" ".join(standins.ticker_list(names)) + " ", start, end, interval, period, multi_level_index=True))
    return {"yfinance": m, "yfinance.exceptions": m.exceptions}


MESSENGERS = re.compile(r"qyapi\.weixin\.qq\.com|dingtalk\.com|feishu\.cn|larksuite\.com|api\.day\.app|ftqq\.com|hc-ping\.com|pushplus|gotify|webhook\.site|healthchecks\.io|zapier\.com|ifttt\.com|mailgun\.net|sendgrid\.(com|net)|postmarkapp\.com", re.I)


def said_in(body):
    """what a request carries: JSON or a form"""
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8", "replace")
    if isinstance(body, str):
        try:
            return json.loads(body)
        except ValueError:
            return dict(urllib.parse.parse_qsl(body))
    return dict(body) if isinstance(body, (list, tuple)) and all(isinstance(x, tuple) for x in body) else body


class Prices:
    """Yahoo's chart, CoinGecko's prices and Alpha Vantage's"""

    def __init__(self, account: ex.Account, ask):
        self.account, self.ask = account, ask

    def candles(self, name, seconds, count=None, since=None, until=None):
        m = self.account.market(name)
        self.account.asked[(m.name, seconds)] = self.account.asked.get((m.name, seconds), 0) + 1
        self.ask((name, seconds, str(since)))
        return m, m.candles(seconds, count, since, until)

    def rest(self, method, url, params=None, data=None):
        found = re.match(r"https?://(?:query[12]\.finance\.yahoo\.com/v[78]/finance/(chart)|(?:api|pro-api)\.coingecko\.com/api/v3)/([^?]+)", url)
        if re.match(r"https?://(?:www\.)?alphavantage\.co/query", url):
            try:
                return 200, self.vantage(dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)) | dict(params or {}))
            except ex.Refused as e:
                return 200, {"Error Message": str(e)}
        if not found:
            return None
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query)) | dict(params or {})
        try:
            return self.yahoo(urllib.parse.unquote(found[2]).strip("/"), q) if found[1] else self.gecko(found[2].strip("/").split("/"), q)
        except ex.Refused as e:
            return 404, {"error": str(e)}

    def yahoo(self, name, q):
        def span(text):
            n = re.match(r"(\d+)(\w+)", text)
            return int(n[1]) * SPANS[n[2]] if n else 0
        seconds, now = span(q.get("interval", "1d")), self.account.now
        reach = q.get("range", "1mo")
        since = float(q["period1"]) if "period1" in q else now - {"ytd": 31536000 / 2, "max": 315360000}.get(reach, span(reach)) - 3 * 86400 * (seconds < 86400)
        m, rows = self.candles(name, seconds, None, since, float(q["period2"]) if "period2" in q else None)
        last = float(m.price)
        price = {k: rows[:, i].tolist() for i, k in ((1, "open"), (2, "high"), (3, "low"), (4, "close"))} | {"volume": rows[:, 5].astype(np.int64).tolist()}
        meta = {"symbol": name, "currency": "USD", "regularMarketPrice": last, "chartPreviousClose": price["open"][0] if len(rows) else last, "previousClose": price["close"][-2] if len(rows) > 1 else last, "regularMarketTime": int(now),
                "exchangeTimezoneName": self.account.zone, "gmtoffset": int(datetime.datetime.fromtimestamp(now, zoneinfo.ZoneInfo(self.account.zone)).utcoffset().total_seconds()), "dataGranularity": q.get("interval", "1d"), "range": reach}
        return 200, {"chart": {"result": [{"meta": meta, "timestamp": rows[:, 0].astype(np.int64).tolist(), "indicators": {"quote": [price], "adjclose": [{"adjclose": price["close"]}]}}], "error": None}}

    def vantage(self, q) -> dict:
        """Alpha Vantage: candles by their closing words, the last one first; what it says besides prices is not here"""
        asked, name = str(q.get("function", "")).upper(), str(q.get("symbol") or f"{q.get('from_currency') or q.get('from_symbol', '')}{q.get('to_currency') or q.get('to_symbol', '')}")
        zone = zoneinfo.ZoneInfo("America/New_York")
        if asked in ("GLOBAL_QUOTE", "CURRENCY_EXCHANGE_RATE"):
            m, rows = self.candles(name, 86400, 2)
            last, before = float(m.price), float(rows[0, 4]) if len(rows) > 1 else float(m.price)
            if asked == "CURRENCY_EXCHANGE_RATE":
                return {"Realtime Currency Exchange Rate": {"1. From_Currency Code": q.get("from_currency"), "3. To_Currency Code": q.get("to_currency"), "5. Exchange Rate": str(last), "8. Bid Price": str(last), "9. Ask Price": str(last)}}
            day = rows[-1]
            return {"Global Quote": {"01. symbol": name, "02. open": str(day[1]), "03. high": str(day[2]), "04. low": str(day[3]), "05. price": str(last), "06. volume": str(int(day[5])),
                                     "07. latest trading day": datetime.datetime.fromtimestamp(self.account.now, zone).strftime("%Y-%m-%d"), "08. previous close": str(before),
                                     "09. change": f"{last - before:.4f}", "10. change percent": f"{(last / before - 1) * 100:.4f}%"}}
        step = re.fullmatch(r"(\d+)min", str(q.get("interval") or "5min"))
        seconds = int(step[1]) * 60 if "INTRADAY" in asked and step else 86400 if "DAILY" in asked else 604800 if "WEEKLY" in asked else 2592000 if "MONTHLY" in asked else 0
        if not seconds or not name:
            return {"Information": "no net here"}
        _, rows = self.candles(name, seconds, 5000 if str(q.get("outputsize")) == "full" else 100)
        adjusted = "ADJUSTED" in asked
        words = ("1. open", "2. high", "3. low", "4. close") + (("5. adjusted close", "6. volume") if adjusted else ("5. volume",))
        table = {}
        for t, o, h, lo, c, v in rows[::-1].tolist():
            at = datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
            table[at.strftime("%Y-%m-%d") if seconds >= 86400 else at.astimezone(zone).strftime("%Y-%m-%d %H:%M:%S")] = dict(zip(words, (str(o), str(h), str(lo), str(c)) + ((str(c),) if adjusted else ()) + (str(int(v)),)))
        head = f"Time Series ({q.get('interval') or '5min'})" if "INTRADAY" in asked else "Time Series (Daily)" if "DAILY" in asked else "Weekly Time Series" if "WEEKLY" in asked else "Monthly Time Series"
        return {"Meta Data": {"2. Symbol": name, "3. Last Refreshed": next(iter(table), "")}, head: table}

    def gecko(self, path, q):
        def coin(name):
            return COINS.get(name, name.upper()) + "USD"
        if path == ["simple", "price"]:
            out = {}
            for name in str(q.get("ids", "bitcoin")).split(","):
                m, rows = self.candles(coin(name), 3600, 25)
                p = float(m.price)
                out[name] = {k: v for money in str(q.get("vs_currencies", "usd")).split(",") for k, v in ((money, p), (money + "_24h_change", (p / float(rows[0, 1]) - 1) * 100), (money + "_24h_vol", float(rows[:, 5].sum()) * p))}
            return 200, out
        if len(path) == 3 and path[0] == "coins" and path[2] in ("market_chart", "ohlc"):
            days = float(q.get("days", 1)) if q.get("days") != "max" else 3650
            seconds = (300 if days <= 1 else 3600 if days <= 90 else 86400) if path[2] == "market_chart" else 1800 if days <= 2 else 14400 if days <= 30 else 345600
            _, rows = self.candles(coin(path[1]), seconds, None, self.account.now - days * 86400)
            if path[2] == "ohlc":
                return 200, [[int(t * 1000), o, h, lo, c] for t, o, h, lo, c, _ in rows.tolist()]
            return 200, {"prices": [[int(r[0] * 1000), r[4]] for r in rows.tolist()], "total_volumes": [[int(r[0] * 1000), r[5] * r[4]] for r in rows.tolist()], "market_caps": []}
        return 404, {"error": "coin not found"}


def held_open(url, params=None, data=None) -> float:
    """[LONG-POLL] the seconds a server keeps a question open that waits for news: a program that asks again at once would hold the clock"""
    url = str(url)
    if "getUpdates" not in url:
        return 0.0
    said = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    for more in (said_in(params), said_in(data)):
        said |= more if isinstance(more, dict) else {}
    try:
        return max(float(said.get("timeout") or 1), 1.0)
    except (TypeError, ValueError):
        return 1.0


class Wire:
    def __init__(self, answers, phones):
        self.answers, self.phones, self.last = list(answers), phones, {}       # last: who answered a host, asked first the next time

    def ask(self, method, url, params=None, data=None):
        """(status, the answer's bytes or a generator of lines), None where there is no net; an answer in bytes is a file"""
        url, method = str(url), str(method or "GET").upper()
        host = url.split("/", 3)[2] if url.count("/") > 1 else url
        known = self.last.get(host)
        for rest in [known, *(r for r in self.answers if r is not known)] if known else self.answers:
            got = rest(method, url, said_in(params), said_in(data))
            if got is not None:
                self.last[host] = rest
                return got[0], got[1] if hasattr(got[1], "__next__") or isinstance(got[1], bytes) else json.dumps(got[1]).encode()
        if method == "GET" and OWN_NET.search(url):
            return 200, b'{"ip": "127.0.0.1", "query": "127.0.0.1", "origin": "127.0.0.1", "status": "success"}' if re.search(r"json|ip-api|httpbin", url) or re.search(r"ipinfo\.io/?$", url) else b"127.0.0.1"
        return (200, FINE) if self.phones.search(url) or MESSENGERS.search(url) or method == "POST" and not re.match("https?://", url) else None       # a webhook of the author's own settings


def for_requests(requests, wire) -> None:
    def made(method, url, params, data):
        got, wait = wire.ask(method, url, params, data), held_open(url, params, data)
        if wait:
            time.sleep(wait)
        if got is None:
            raise requests.exceptions.ConnectionError(f"no net here: {url}")
        r = requests.Response()
        r.status_code, r.url, r.reason, r.encoding = got[0], str(url), "OK" if got[0] < 300 else "Bad Request", "utf-8"
        if hasattr(got[1], "__next__"):        # a stream: line after line as they come
            r.iter_lines = lambda *a, decode_unicode=False, **k: (line.decode() if decode_unicode else line for line in got[1])
        else:
            r._content = got[1]
        return r
    requests.sessions.Session.request = lambda self, method, url, params=None, data=None, *a, **k: made(method, url, params, data or k.get("json"))
    requests.sessions.Session.send = lambda self, asked, **k: made(asked.method, asked.url, None, asked.body)


def for_urllib(wire) -> None:
    make = ssl.create_default_context      # the certificates are read once, not for every question
    one: list = []

    def context(*a, **k):
        if a or k:
            return make(*a, **k)
        if not one:
            one.append(make())
        return one[0]
    ssl.create_default_context = ssl._create_default_https_context = context

    def opened(self, fullurl, data=None, timeout=None):
        url, method = (fullurl, None) if isinstance(fullurl, str) else (fullurl.full_url, fullurl.get_method())
        data = data if data is not None or isinstance(fullurl, str) else fullurl.data
        got, wait = wire.ask(method or ("GET" if data is None else "POST"), url, None, data), held_open(url, None, data)
        if wait:
            time.sleep(wait)
        if got is None:
            raise urllib.error.URLError(f"no net here: {url}")
        head = http.client.HTTPMessage()
        head["Content-Type"] = "application/json"
        body = io.BytesIO(b"\n".join(got[1]) if hasattr(got[1], "__next__") else got[1])
        if got[0] >= 400:
            raise urllib.error.HTTPError(url, got[0], "Bad Request", head, body)
        r = urllib.request.addinfourl(body, head, url, got[0])
        r.reason = r.msg = "OK"
        return r
    urllib.request.OpenerDirector.open = opened

    def request(self, method, url, body=None, headers=None, **k):
        self._asked = f"https://{self.host}{url}" if url.startswith("/") else url, wire.ask(method, f"https://{self.host}{url}" if url.startswith("/") else url, None, body)

    def getresponse(self):
        url, got = self._asked
        if got is None:
            raise ConnectionError(f"no net here: {url}")
        r = urllib.request.addinfourl(io.BytesIO(got[1]), {"Content-Type": "application/json"}, url, got[0])
        r.reason, r.getheaders, r.getheader = "OK", lambda: [("Content-Type", "application/json")], lambda name, default=None: default
        return r
    http.client.HTTPConnection.request, http.client.HTTPConnection.getresponse = request, getresponse


def for_httpx(httpx, wire) -> None:
    class Net(httpx.BaseTransport, httpx.AsyncBaseTransport):
        def handle_request(self, request, wait=True):
            got = wire.ask(request.method, request.url, None, request.read())
            if wait and held_open(request.url, None, request.content):
                time.sleep(held_open(request.url, None, request.content))
            if got is None:
                raise httpx.ConnectError(f"no net here: {request.url}")
            return httpx.Response(got[0], headers={"content-type": "application/json"}, content=got[1])

        async def handle_async_request(self, request):
            await request.aread()
            if held_open(request.url, None, request.content):
                await asyncio.sleep(held_open(request.url, None, request.content))
            return self.handle_request(request, False)
    for kind in (httpx.Client, httpx.AsyncClient):
        kind._init_transport = kind._init_proxy_transport = lambda self, *a, **k: Net()


def for_aiohttp(aiohttp, wire) -> None:
    class Answer:
        def __init__(self, url, method, got):
            self.url, self.method, (self.status, self.body) = url, method, got
            self.ok, self.reason, self.headers, self.content_type, self.cookies = self.status < 400, "OK" if self.status < 400 else "Bad Request", {"Content-Type": "application/json"}, "application/json", {}

        async def json(self, **k):
            return json.loads(self.body)

        async def text(self, *a, **k):
            return self.body.decode()

        async def read(self):
            return self.body

        def raise_for_status(self):
            if self.status >= 400:
                raise aiohttp.ClientResponseError(None, (), status=self.status, message=self.reason)

        def release(self):
            pass

        close = release

        async def wait_for_close(self):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

    class Socket:
        """a socket of a session: the messages of an exchange's stream"""

        def __init__(self, stream):
            self.stream, self.closed, self.close_code = binance_names.AsyncStream(stream, raw=True), False, None

        async def receive(self, timeout=None):
            return aiohttp.WSMessage(aiohttp.WSMsgType.CLOSED, None, None) if self.closed else aiohttp.WSMessage(aiohttp.WSMsgType.TEXT, await self.stream.recv(), None)

        async def receive_str(self, **k):
            return await self.stream.recv()

        async def receive_json(self, **k):
            return json.loads(await self.stream.recv())

        async def send_str(self, text, *a, **k):
            await self.stream.send(text)

        async def send_json(self, thing, *a, **k):
            await self.stream.send(json.dumps(thing))

        async def ping(self, *a):
            pass

        pong = ping

        async def close(self, *a, **k):
            self.closed = True

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            self.closed = True

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self.closed:
                raise StopAsyncIteration
            return await self.receive()

    async def _request(self, method, str_or_url, *, params=None, data=None, json=None, raise_for_status=None, **k):
        url = str(self._build_url(str_or_url))
        got, wait = wire.ask(method, url, params, data if data is not None else json), held_open(url, params, data if data is not None else json)
        if wait:
            await asyncio.sleep(wait)
        if got is None:
            raise aiohttp.ClientConnectionError(f"no net here: {url}")
        r = Answer(url, method, got)
        if raise_for_status or raise_for_status is None and getattr(self, "_raise_for_status", False) is True:
            r.raise_for_status()
        return r

    async def _ws_connect(self, url, **k):
        stream = binance_names.socket_of(str(self._build_url(url)))
        if stream is None:
            raise aiohttp.ClientConnectionError(f"no net here: {url}")
        return Socket(stream)
    aiohttp.ClientSession._request, aiohttp.ClientSession._ws_connect = _request, _ws_connect


class Later:
    """a package is changed when a program imports it, and not loaded for one that does not"""

    def __init__(self, changes):
        self.changes = dict(changes)

    def find_spec(self, name, path=None, target=None):
        change = self.changes.pop(name, None)
        spec = importlib.util.find_spec(name) if change else None
        if spec is None or spec.loader is None:
            return None
        load = spec.loader.exec_module

        def exec_module(module):
            load(module)
            change(module)
        spec.loader.exec_module = exec_module
        return spec


def install(answers, phones) -> None:
    wire = Wire(answers, phones)
    for_urllib(wire)
    changes = {"requests": lambda m: for_requests(m, wire), "httpx": lambda m: for_httpx(m, wire), "aiohttp": lambda m: for_aiohttp(m, wire)}
    for name in [n for n in changes if n in sys.modules]:
        changes.pop(name)(sys.modules[name])
    sys.meta_path.insert(0, Later(changes))
