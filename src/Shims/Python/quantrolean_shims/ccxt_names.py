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
"""The package `ccxt` (with ccxt.async_support and ccxt.pro) on the simulated account of exchange.py, after its public manual: the unified
methods, their dictionaries and errors. modules(account, ask) gives the modules; `ask` tells the clock that something was asked.

[ANY-EXCHANGE] Every exchange of the package is the same account; a program that opens two of them trades one account through both.
[SPOT-OR-MARGIN] The account sells short once a program shows that it trades contracts: defaultType future/swap, an exchange of contracts, a symbol
like BTC/USDT:USDT, a leverage, a reduce-only order.
[OWN-CALLS] Binance's own endpoints (fapiPrivateV2GetPositionRisk ...) answer as binance_names.rest does; of the others those that set a leverage or
a position's stop and target (Bybit's trading stop) do so, the rest is answered with a quiet empty thing."""
from __future__ import annotations

import asyncio
import collections
import datetime as dt
import json
import math
import re
import sys
import types

import numpy as np

from . import binance_names, exchange as ex
from .quiet import Quiet

FRAMES = binance_names.FRAMES
CONTRACTS = {"binanceusdm", "binancecoinm", "bitmex", "krakenfutures", "kucoinfutures", "hyperliquid", "deribit", "dydx", "phemex", "bybit", "delta", "blofin", "paradex", "apex"}       # what they trade unless a program names another defaultType
IDS = ("ace alpaca ascendex bequant bigone binance binancecoinm binanceus binanceusdm bingx bit2c bitbank bitbns bitcoincom bitfinex bitfinex2 bitflyer bitget bithumb bitmart bitmex bitopro bitpanda "
       "bitrue bitso bitstamp bitstamp1 bittrex bitvavo bl3p blockchaincom blofin btcalpha btcbox btcmarkets btcturk bybit cex coinbase coinbaseadvanced coinbaseexchange coinbaseinternational coinbasepro coincheck coinex coincatch apex arkham backpack bitteam cryptomus defx derive ellipx foxbit hashkey modetrade modeapp tradeogre toobit "
       "coinlist coinmate coinmetro coinone coinsph coinspot cryptocom currencycom delta deribit digifinex dydx exmo ftx ftxus gate gateio gemini hitbtc hitbtc3 hollaex htx huobi huobijp huobipro hyperliquid "
       "idex independentreserve indodax kraken krakenfutures kucoin kucoinfutures kuna latoken lbank liquid luno lykke mercado mexc mexc3 ndax novadax oceanex okcoin okex okex5 okx onetrading oxfun p2b "
       "paradex paymium phemex poloniex poloniexfutures probit theocean timex tokocrypto upbit vertex wavesexchange wazirx whitebit woo woofipro xt yobit zaif zonda "
       # those of its earlier versions
       "aax anxpro bcex bibox bitforex bitz bleutrade braziliex btcchina btctradeua buda bytetrade ccex cdax cobinhood coinegg coinexchange coinfalcon coinfloor coingi coinmarketcap cointiger crex24 dsx equos eterbase ethfinex exx fcoin fcoinjp flowbtc gatecoin gdax getbtc gopax hadax hitbtc2 ice3x itbit jubi kkex kucoin2 lakebtc liqui livecoin negociecoins nova okcoincny okcoinusd qryptos quadrigacx quoinex rightbtc ripio rocktrading southxchange stex tidex topliq tidebit vaultoro vbtc virwox wex xbtce xena yunbi zb").split()
KINDS = {"market": "market", "limit": "limit", "stop": "stop", "stop_market": "stop", "stop_loss": "stop", "stoploss": "stop", "stop_loss_limit": "stop_limit", "stop_limit": "stop_limit", "stoplimit": "stop_limit",
         "take_profit": "target", "take_profit_market": "target", "takeprofit": "target", "take_profit_limit": "target_limit", "limit_maker": "limit", "trailing_stop_market": "trail", "trailing_stop": "trail",
         "market_if_touched": "target", "conditional": "stop"}


class BaseError(Exception):
    pass


def _errors() -> dict:
    tree = """ExchangeError BaseError|AuthenticationError ExchangeError|PermissionDenied AuthenticationError|AccountNotEnabled PermissionDenied|AccountSuspended AuthenticationError|ArgumentsRequired ExchangeError
BadRequest ExchangeError|BadSymbol BadRequest|OperationRejected ExchangeError|NoChange OperationRejected|MarginModeAlreadySet NoChange|MarketClosed OperationRejected|ManualInteractionNeeded OperationRejected
BadResponse ExchangeError|NullResponse BadResponse|InsufficientFunds ExchangeError|InvalidAddress ExchangeError|AddressPending InvalidAddress|InvalidOrder ExchangeError|OrderNotFound InvalidOrder
OrderNotCached InvalidOrder|OrderImmediatelyFillable InvalidOrder|OrderNotFillable InvalidOrder|DuplicateOrderId InvalidOrder|ContractUnavailable InvalidOrder|NotSupported ExchangeError|OperationFailed BaseError
NetworkError OperationFailed|DDoSProtection NetworkError|RateLimitExceeded NetworkError|ExchangeNotAvailable NetworkError|OnMaintenance ExchangeNotAvailable|InvalidNonce NetworkError|RequestTimeout NetworkError
ProxyError ExchangeError|InvalidProxySettings ExchangeError|ExchangeClosedByUser ExchangeError|UnsubscribeError BaseError|CancelPending OperationFailed|ChecksumError InvalidNonce|RestrictedLocation PermissionDenied"""
    out = {"BaseError": BaseError}
    rest = [x.split() for line in tree.splitlines() for x in line.split("|")]
    while rest:
        name, base = rest.pop(0)
        if base in out:
            out[name] = type(name, (out[base],), {"__module__": "ccxt.base.errors"})
        else:
            rest.append([name, base])
    return out


ERRORS = _errors()
REASONS = {"balance": "InsufficientFunds", "symbol": "BadSymbol", "trigger": "OrderImmediatelyFillable"}


def snake(name: str) -> str:
    return re.sub(r"OHLCV", "Ohlcv", name) if name.isupper() else re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name.replace("OHLCV", "Ohlcv")).lower()


def iso(ms) -> str | None:
    return None if ms is None else dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(ms) % 1000:03d}Z"


class Balance(dict):
    """a currency nobody holds is held with zero"""

    def __missing__(self, key):
        if isinstance(key, str) and re.fullmatch(r"[A-Z0-9]{2,12}", key):
            free = self["free"].get(key, 0.0)
            return {"free": free, "used": self["used"].get(key, 0.0), "total": self["total"].get(key, 0.0)}
        raise KeyError(key)

    def get(self, key, default=None):
        return self[key] if key in self or isinstance(key, str) and re.fullmatch(r"[A-Z0-9]{2,12}", key) else default


class Purse(dict):
    """free, used or total amounts; the account's money under the name of any currency of its kind"""

    def __init__(self, amounts, money):
        super().__init__(amounts)
        self.money = money

    def __missing__(self, key):
        if key in ex.MONEY[:8]:
            return self.money
        if isinstance(key, str) and re.fullmatch(r"[A-Z0-9]{2,12}", key):
            return 0.0
        raise KeyError(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


class Light:
    """a market without its minutes: the price of every sixtieth, for its steps"""
    tick, step = ex.Market.tick, ex.Market.step

    def __init__(self, account, m):
        self.account, self.t, self.o = account, m.t[::60].copy(), m.o[::60].copy()

    @property
    def price(self) -> float:
        return float(self.o[max(int(np.searchsorted(self.t, int(self.account.now), "right")) - 1, 0)])


class Markets(dict):
    def __init__(self, exchange):
        super().__init__()
        self.of = exchange

    def __contains__(self, name):
        return super().__contains__(name) or isinstance(name, str) and bool(re.fullmatch(r"[A-Z0-9]{2,12}/[A-Z]{3,5}(:[A-Z]{3,5}(-\w+)*)?", name))

    def __missing__(self, name):
        if not isinstance(name, str) or not name:
            raise KeyError(name)
        self[name] = self.of._market(name)
        return self[name]

    def get(self, name, default=None):
        return self[name] if name in self else default


class Has(dict):
    """what an exchange can do: everything a program asks about"""

    def __missing__(self, key):
        return True

    def get(self, key, default=None):
        return super().get(key, True)


TAKEN_OFF: list = []        # base_ticker.remove("BTCDOM/USDT"): a market the program takes off the exchange's list, where it has to be first


class Tickers(dict):
    """every ticker of the exchange: a coin that is not here is stood in for when its name is asked for, as everywhere"""

    def __init__(self, exchange, rows):
        super().__init__(rows)
        self._exchange = exchange

    def __missing__(self, symbol):
        if not isinstance(symbol, str) or "/" not in symbol:
            raise KeyError(symbol)
        return Exchange.fetch_ticker(self._exchange, symbol)        # the plain one, for the async class too

    def __reduce__(self):
        return dict, (dict(self),)


class Exchange:
    id, name, version, countries, rateLimit, timeout = "exchange", "Exchange", "1", ["US"], 50, 10000
    account, ask = None, staticmethod(lambda question=None: 0.0)
    precisionMode, TICK_SIZE = 4, 4
    timeframes = {k: k for k in FRAMES}
    fees = {"trading": {"maker": 0.001, "taker": 0.001, "percentage": True, "tierBased": False}}
    asynchronous = False

    def __init__(self, config=None, *more, **words):
        config = {**(config if isinstance(config, dict) else {}), **words}
        self.apiKey = self.secret = self.password = self.uid = self.walletAddress = self.privateKey = ""
        self.enableRateLimit, self.verbose, self.newUpdates, self.sandbox = True, False, True, False
        self.options, self.headers, self.urls, self.proxies = {"defaultType": "spot"}, {}, collections.defaultdict(dict, api={}, test={}), None
        self.markets, self.markets_by_id, self.currencies, self.orders, self.has = Markets(self), Markets(self), {}, {}, Has(CORS=None)
        for k, v in config.items():
            if k == "options" and isinstance(v, dict):
                self.options.update(v)
            elif not (k in ("markets", "has") or callable(getattr(type(self), k, None))):
                setattr(self, k, v)
        self.contracts = self.id in CONTRACTS and str((config.get("options") or {}).get("defaultType", "")).lower() not in ("spot", "margin") or str(self.options.get("defaultType", "spot")).lower() in ("future", "futures", "swap", "linear", "inverse", "delivery", "perpetual", "contract")
        if self.contracts:
            self._margin()

    def _margin(self) -> None:
        self.contracts = True
        self.account.spot = False

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        known = snake(name)
        if known != name and hasattr(type(self), known):
            return getattr(self, known)
        if re.match(r"(?i)(v\d|public|private|fapi|dapi|sapi|eapi|papi|contract|spot|futures|trade|account|mix|uta|unified|linear|v5|sign)", name):       # [OWN-CALLS]
            return lambda params=None, *a, **k: self._own(name, params or {})
        if re.match(r"(?i)(fetch|create|cancel|edit|set|watch|withdraw|transfer|borrow|repay|add|reduce|un)", name):
            return lambda *a, **k: self._not(name)
        raise AttributeError(f"'{self.id}' object has no attribute '{name}'")

    def _not(self, name):
        raise ERRORS["NotSupported"](f"{self.id} {name}() is not supported yet")

    def _own(self, name, params):
        if self.id.startswith("binance"):
            m = re.fullmatch(r"([fdsp]api)?(public|private)(v\d)?(get|post|put|delete)(.*)", name.lower().replace("_", ""))
            path = m and {**{k.replace("/", "").lower(): k for k in binance_names.PATHS}, "order": "order", "orderoco": "order/oco", "account": "account"}.get(m[5])
            if path:
                said = binance_names.rest(m[4].upper(), f"https://fapi.binance.com/{m[1] or 'api'}/v1/{path}", params)
                if said[0] != 200:
                    raise ERRORS["InsufficientFunds" if said[1]["code"] == -2019 else "ExchangeError"](f"{self.id} {json.dumps(said[1])}")
                return said[1]
        if "tradingstop" in name.lower().replace("_", "") and params.get("symbol"):
            self._margin()
            m = self._m(params["symbol"])
            p = next((p for p in self.account.positions.values() if p.market is m and p.quantity), None)
            if p is not None:
                for o in [o for o in self.account.waiting.values() if o.market is m and o.group == "ts" + m.name]:
                    self.account.cancel(o.id)
                for level, kind in ((params.get("stopLoss") or params.get("stop_loss"), "stop"), (params.get("takeProfit") or params.get("take_profit"), "target")):
                    if level not in (None, "", 0, "0"):
                        self.account.order(p.name, -1 if p.quantity > 0 else 1, None, kind, stop=level, whole=True, bucket=p.bucket, group="ts" + m.name, note={"type": kind})
            return {"retCode": 0, "ret_msg": "OK", "retMsg": "OK", "result": {}}
        if "leverage" in name.lower():
            value = params.get("leverage") or params.get("lever") or params.get("buyLeverage")
            if value:
                self.set_leverage(value, params.get("symbol") or params.get("instId"))
            return {"leverage": value}
        return Quiet(name)

    # ---- helpers
    def milliseconds(self):
        return int(self.ask("time") * 1000)

    def seconds(self):
        return int(self.ask("time"))

    def microseconds(self):
        return int(self.ask("time") * 1e6)

    nonce = seconds
    iso8601 = staticmethod(iso)

    @staticmethod
    def parse8601(text=None):
        if not text:
            return None
        try:
            t = dt.datetime.fromisoformat(re.sub(r"\.\d+", "", str(text)).replace("Z", "+00:00").replace(" ", "T"))
        except ValueError:
            return None
        return int((t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)).timestamp() * 1000)

    parse_date = parse8601

    @staticmethod
    def ymdhms(ms, infix=" "):
        return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime(f"%Y-%m-%d{infix}%H:%M:%S")

    @staticmethod
    def round_timeframe(timeframe, timestamp, direction=3):      # 2 up, 3 down
        ms = int(Exchange.parse_timeframe(timeframe) * 1000)
        return timestamp - timestamp % ms + (ms if direction == 2 else 0)

    @staticmethod
    def parse_timeframe(name):
        return FRAMES.get(name) or int(name[:-1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000, "y": 31536000}[name[-1]]

    @staticmethod
    def safe_value(thing, key, default=None):
        try:
            value = thing[key]
        except (KeyError, IndexError, TypeError):
            return default
        return default if value is None else value

    safe_string = safe_dict = safe_list = safe_value

    @staticmethod
    def safe_float(thing, key, default=None):
        try:
            return float(thing[key])
        except (KeyError, IndexError, TypeError, ValueError):
            return default

    safe_number = safe_float

    @staticmethod
    def safe_integer(thing, key, default=None):
        try:
            return int(float(thing[key]))
        except (KeyError, IndexError, TypeError, ValueError):
            return default

    @staticmethod
    def extend(*things):
        return {k: v for t in things if t for k, v in t.items()}

    deep_extend = extend

    @staticmethod
    def index_by(rows, key):
        return {r[key]: r for r in (rows.values() if isinstance(rows, dict) else rows) if r.get(key) is not None}

    @staticmethod
    def sort_by(rows, key, descending=False, *more):
        return sorted(rows, key=lambda r: r[key], reverse=descending)

    @staticmethod
    def filter_by(rows, key, value=None):
        return [r for r in (rows.values() if isinstance(rows, dict) else rows) if r.get(key) == value]

    @staticmethod
    def sum(*numbers):
        return sum(n for n in numbers if n is not None)

    @staticmethod
    def _down(value, step):
        digits = max(-int(math.floor(math.log10(step) + 1e-9)), 0)
        return f"{math.floor(float(value) / step + 1e-9) * step:.{digits}f}"

    def amount_to_precision(self, symbol, amount):
        return self._down(amount, self._m(symbol).step)

    def price_to_precision(self, symbol, price):
        step = self._m(symbol).tick
        return f"{round(float(price) / step) * step:.{max(-int(math.floor(math.log10(step) + 1e-9)), 0)}f}"

    cost_to_precision = price_to_precision

    def decimal_to_precision(self, number, *how, **more):
        return str(number)

    @staticmethod
    def number_to_string(number):
        return f"{number:.12f}".rstrip("0").rstrip(".") if isinstance(number, float) else str(number)

    def currency_to_precision(self, code, amount, *more):
        return f"{math.floor(float(amount) * 1e8) / 1e8:.8f}"

    def set_sandbox_mode(self, enabled=True):
        self.sandbox = enabled

    enable_demo_trading = set_sandbox_mode

    def check_required_credentials(self, error=True):
        return True

    def load_time_difference(self, params=None):
        return 0

    def describe(self):
        return {"id": self.id, "name": self.name, "countries": self.countries, "rateLimit": self.rateLimit, "has": self.has, "timeframes": self.timeframes, "options": self.options}

    def close(self):
        pass

    def sleep(self, ms):
        import time
        time.sleep(ms / 1000)

    throttle = lambda self, cost=None: None     # noqa: E731

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def __str__(self):
        return self.name

    # ---- markets
    def _m(self, symbol) -> ex.Market:
        if not isinstance(symbol, str):
            raise ERRORS["BadSymbol"](f"{self.id} does not have market symbol {symbol}")
        if ":" in symbol and "/" in symbol and self.account.spot:
            self._margin()
        return self.account.market(symbol)

    def _market(self, symbol, m=None) -> dict:
        m = m or self._m(symbol)
        base, _, rest = symbol.partition("/") if "/" in symbol else (re.sub(r"(USDT|USDC|USD|BUSD)$", "", symbol), "", "USDT")
        quote, _, settle = rest.partition(":")
        swap = bool(settle) or self.contracts
        return {"id": base + quote, "lowercaseId": (base + quote).lower(), "symbol": symbol if "/" in symbol else f"{base}/{quote}", "base": base, "quote": quote, "baseId": base, "quoteId": quote, "settle": settle or (quote if swap else None),
                "settleId": settle or None, "type": "swap" if swap else "spot", "spot": not swap, "margin": not swap, "swap": swap, "future": False, "option": False, "contract": swap, "linear": swap, "inverse": False, "active": True,
                "contractSize": 1.0 if swap else None, "taker": 0.001, "maker": 0.001, "percentage": True, "tierBased": False, "expiry": None, "expiryDatetime": None, "strike": None, "optionType": None, "precision": {"amount": m.step, "price": m.tick, "base": 8, "quote": 8, "cost": 0.01},
                "limits": {"amount": {"min": m.step, "max": 1e9}, "price": {"min": m.tick, "max": 1e9}, "cost": {"min": 5.0, "max": 1e9}, "leverage": {"min": 1, "max": 125}, "market": {"min": m.step, "max": 1e9}},
                "info": {"symbol": base + quote, "status": "TRADING", "orderTypes": list(binance_names.KINDS), "baseAsset": base, "quoteAsset": quote, "pricePrecision": max(-round(math.log10(m.tick)), 0), "quantityPrecision": max(-round(math.log10(m.step)), 0),
                         "filters": [{"filterType": "PRICE_FILTER", "minPrice": str(m.tick), "maxPrice": "1000000", "tickSize": f"{m.tick:.8f}"}, {"filterType": "LOT_SIZE", "minQty": f"{m.step:.8f}", "maxQty": "9000000", "stepSize": f"{m.step:.8f}"},
                                     {"filterType": "MIN_NOTIONAL", "minNotional": "5", "notional": "5"}, {"filterType": "NOTIONAL", "minNotional": "5"}]}}

    def load_markets(self, reload=False, params=None):
        if not dict.__len__(self.markets):
            for c in ex.COINS:
                if c + "USD" in self.account.available:
                    for symbol in (f"{c}/USDT", f"{c}/USDT:USDT") if self.contracts and self.id not in ("binance", "binanceusdm") else (f"{c}/USDT",):
                        dict.__setitem__(self.markets, symbol, None)
            for symbol in list(self.markets):
                self.markets[symbol] = self._light(symbol)
            self.currencies = {c: {"id": c, "code": c, "precision": 1e-8, "active": True} for c in ("USDT", *ex.COINS)}
            self.markets_by_id = Markets(self)
        return self.markets

    def _light(self, symbol):
        """a market's record without its prices: a program that loads all markets does not use all of them"""
        found = self.account.markets.get(self.account._find(symbol))
        if found is None:
            kept = self.account.__dict__.setdefault("light", {})       # a program that makes its exchange anew each round reads nothing twice
            if symbol in kept:
                return self._market(symbol, kept[symbol])
            have, self.account.markets = self.account.markets, dict(self.account.markets)
            try:
                record, m = self._market(symbol), self._m(symbol)
                kept[symbol] = Light(self.account, m)
            finally:
                self.account.markets = have
            return record
        return self._market(symbol)

    @property
    def symbols(self):
        return list(self.load_markets())

    ids = symbols

    def fetch_markets(self, params=None):
        return list(self.load_markets().values())

    def fetch_currencies(self, params=None):
        self.load_markets()
        return self.currencies

    def market(self, symbol):
        self._m(symbol)
        return self.markets[symbol]

    def market_id(self, symbol):
        return self.market(symbol)["id"]

    def symbol(self, name):
        return name

    # ---- prices
    def _count(self, m, seconds):
        key = (m.name, seconds)
        self.account.asked[key] = self.account.asked.get(key, 0) + 1

    def fetch_ohlcv(self, symbol, timeframe="1m", since=None, limit=None, params=None):
        if timeframe not in FRAMES:
            raise ERRORS["BadRequest"](f"{self.id} timeframe {timeframe} is not supported")
        m, seconds = self._m(symbol), FRAMES[timeframe]
        self._count(m, seconds)
        self.ask((symbol, timeframe, since, limit))
        if isinstance(since, str):
            since = self.parse8601(since)
        limit = min(int(limit), 1500) if limit else 500
        until = (params or {}).get("until") or (params or {}).get("endTime")
        rows = m.candles(seconds, limit, None if since is None else since / 1000, None if until is None else until / 1000)
        rows[:, 0] *= 1000
        return [[int(r[0]), *r[1:]] for r in rows.tolist()]

    def fetch_ticker(self, symbol, params=None):
        m = self._m(symbol)
        self._count(m, 60)
        now = self.ask(("ticker", symbol)) * 1000
        p, half = m.price, m.tick / 2
        a = int(np.searchsorted(m.t, math.ceil(now / 1000 - 86400)))
        first, high, low = float(m.o[min(a, max(m.i, 0))]), float(m.h[a:m.i].max(initial=p)), float(m.l[a:m.i].min(initial=p))
        volume = float(m.v[a:m.i].sum())
        return {"symbol": symbol, "timestamp": int(now), "datetime": iso(now), "high": high, "low": low, "bid": round(p - half, 10), "bidVolume": 1000.0, "ask": round(p + half, 10), "askVolume": 1000.0, "vwap": p, "open": first,
                "close": p, "last": p, "previousClose": first, "change": p - first, "percentage": (p / first - 1) * 100, "average": (p + first) / 2, "baseVolume": volume, "quoteVolume": volume * p, "markPrice": p, "indexPrice": p,
                "info": {"symbol": symbol.replace("/", ""), "lastPrice": str(p), "price": str(p), "markPrice": str(p), "volume": str(volume), "quoteVolume": str(volume * p), "priceChangePercent": str((p / first - 1) * 100)}}

    def fetch_tickers(self, symbols=None, params=None):
        return Tickers(self, {s: self.fetch_ticker(s) for s in (symbols or [*self.load_markets(), *TAKEN_OFF])})

    fetch_bids_asks = fetch_last_prices = fetch_mark_prices = fetch_tickers
    fetch_mark_price = fetch_ticker

    def fetch_order_book(self, symbol, limit=None, params=None):
        m = self._m(symbol)
        self._count(m, 60)
        now, p, tick = self.ask(("book", symbol)) * 1000, m.price, m.tick
        n = min(int(limit or 20), 100)
        return {"symbol": symbol, "bids": [[round(p - tick * (i + 0.5), 10), 1000.0 / p * (i + 1)] for i in range(n)], "asks": [[round(p + tick * (i + 0.5), 10), 1000.0 / p * (i + 1)] for i in range(n)],
                "timestamp": int(now), "datetime": iso(now), "nonce": int(now)}

    fetch_l2_order_book = fetch_order_book

    def fetch_trades(self, symbol, since=None, limit=None, params=None):
        rows = self._m(symbol).candles(60, min(int(limit or 100), 1000), None if since is None else since / 1000)
        self._count(self._m(symbol), 60)
        self.ask(("trades", symbol))
        return [{"id": str(int(r[0])), "timestamp": int(r[0] * 1000), "datetime": iso(r[0] * 1000), "symbol": symbol, "order": None, "type": None, "side": "buy" if r[4] >= r[1] else "sell", "takerOrMaker": None, "price": r[4], "amount": r[5], "cost": r[4] * r[5], "fee": None, "info": {}}
                for r in rows.tolist()]

    def fetch_time(self, params=None):
        return self.milliseconds()

    def fetch_status(self, params=None):
        return {"status": "ok", "updated": self.milliseconds(), "eta": None, "url": None, "info": {}}

    def fetch_funding_rate(self, symbol, params=None):
        now = self.milliseconds()
        then = (now // 28800000 + 1) * 28800000
        return {"symbol": symbol, "markPrice": self._m(symbol).price, "indexPrice": self._m(symbol).price, "fundingRate": 0.0001, "timestamp": now, "datetime": iso(now), "fundingTimestamp": then, "fundingDatetime": iso(then), "nextFundingRate": None, "info": {}}

    def fetch_funding_rates(self, symbols=None, params=None):
        return {s: self.fetch_funding_rate(s) for s in symbols or list(self.load_markets())}

    def fetch_trading_fee(self, symbol, params=None):
        return {"symbol": symbol, "maker": 0.001, "taker": 0.001, "info": {}}

    def fetch_trading_fees(self, params=None):
        return {s: self.fetch_trading_fee(s) for s in self.load_markets()}

    # ---- money
    def fetch_balance(self, params=None):
        self.ask("balance")
        kind = (params or {}).get("type") or (params or {}).get("accountType")
        if kind and str(kind).lower() in ("future", "futures", "swap", "linear", "contract"):
            self._margin()
        a = self.account
        money = max(a.free(), 0.0)
        whole = a.equity() if not a.spot else a.cash - a.bound()
        free, used, total = {"USDT": money}, {"USDT": max(whole - money, 0.0)}, {"USDT": whole}
        if a.spot:
            for p in a.positions.values():
                coin = re.split(r"[/:_-]", p.name)[0] if re.search(r"[/:_-]", p.name) else re.sub(r"(USDT|USDC|BUSD|USD|EUR)$", "", p.name)
                bound = min(sum(o.quantity for o in a.waiting.values() if o.market is p.market and o.side < 0 and o.group is None and o.status == "new"), p.quantity)
                free[coin], used[coin], total[coin] = p.quantity - bound, bound, p.quantity
        out = Balance({"info": {"totalWalletBalance": str(a.cash), "totalMarginBalance": str(a.equity()), "availableBalance": str(money), "totalUnrealizedProfit": str(a.equity() - a.cash), "balances": [{"asset": k, "free": str(v), "locked": str(used[k])} for k, v in free.items()],
                                "assets": ex.ByNumber([{"asset": "USDT", "walletBalance": str(a.cash), "availableBalance": str(money)}]), "positions": [p["info"] for p in self._positions()],
                                **({"data": {"positions": [p["info"] for p in self._positions()]}} if self.id == "phemex" else {})},
                       "timestamp": self.milliseconds(), "datetime": iso(self.milliseconds()), "free": Purse(free, money), "used": Purse(used, max(whole - money, 0.0)), "total": Purse(total, whole)})
        for k in total:
            out[k] = {"free": free[k], "used": used[k], "total": total[k]}
        return out

    def fetch_free_balance(self, params=None):
        return self.fetch_balance(params)["free"]

    def fetch_used_balance(self, params=None):
        return self.fetch_balance(params)["used"]

    def fetch_total_balance(self, params=None):
        return self.fetch_balance(params)["total"]

    def fetch_accounts(self, params=None):
        return [{"id": "1", "type": "spot", "code": None, "info": {}}]

    def fetch_deposits(self, *a, **k):
        return []

    fetch_withdrawals = fetch_ledger = fetch_transactions = fetch_transfers = fetch_funding_history = fetch_deposits

    def transfer(self, *a, **k):
        return {"id": "1", "status": "ok", "info": {}}

    # ---- positions
    def _positions(self, symbols=None) -> list:
        out, a = [], self.account
        for p in a.positions.values():
            if not p.quantity or symbols and p.name not in symbols and p.market.name not in {self._m(s).name for s in symbols}:
                continue
            price, q, gain = p.market.price, abs(p.quantity), a.profit(p)
            margin = q * p.average * a.rate(p.market) / a.leverage
            side = "long" if p.quantity > 0 else "short"
            now = self.milliseconds()
            name = next((s for s in symbols or () if self._m(s) is p.market), p.name)
            out.append({"id": None, "symbol": name, "timestamp": now, "datetime": iso(now), "side": side, "contracts": q, "contractSize": 1.0, "entryPrice": p.average, "markPrice": price, "lastPrice": price, "notional": q * price, "leverage": a.leverage, "collateral": margin + gain,
                        "initialMargin": margin, "maintenanceMargin": margin / 2, "initialMarginPercentage": 1 / a.leverage, "unrealizedPnl": gain, "realizedPnl": 0.0, "percentage": gain / margin * 100 if margin else 0.0, "marginRatio": 0.1, "marginMode": "cross", "marginType": "cross",
                        "liquidationPrice": p.average * (1 - math.copysign(1, p.quantity) / a.leverage), "hedged": bool(p.bucket), "stopLossPrice": None, "takeProfitPrice": None,
                        "info": {"symbol": re.sub(r"[/:].*", "", p.name) + "USDT", "positionAmt": str(p.quantity), "entryPrice": str(p.average), "avgPrice": str(p.average), "markPrice": str(price), "unRealizedProfit": str(gain), "unrealisedPnl": str(gain), "unrealizedProfit": str(gain),
                                 "positionSide": p.bucket or "BOTH", "leverage": str(a.leverage), "size": str(q), "side": "Buy" if p.quantity > 0 else "Sell", "notional": str(p.quantity * price), "pos": str(p.quantity), "avgPx": str(p.average), "upl": str(gain), "createdTime": str(int(p.since * 1000))}})
        return out

    def fetch_positions(self, symbols=None, params=None):
        self._margin()
        self.ask("positions")
        return self._positions([symbols] if isinstance(symbols, str) else symbols)

    fetch_positions_risk = fetch_account_positions = fetch_positions

    def fetch_position(self, symbol, params=None):
        found = self.fetch_positions([symbol])
        return found[0] if found else {"symbol": symbol, "side": None, "contracts": 0.0, "contractSize": 1.0, "entryPrice": None, "markPrice": self._m(symbol).price, "unrealizedPnl": 0.0, "percentage": 0.0, "notional": 0.0, "leverage": self.account.leverage, "info": {"positionAmt": "0"}}

    def set_leverage(self, leverage, symbol=None, params=None):
        self._margin()
        self.account.leverage = min(max(float(leverage), 1.0), 125.0)
        return {"leverage": leverage, "symbol": symbol, "info": {}}

    def set_margin_mode(self, *a, **k):
        self._margin()
        return {"info": {}}

    def set_position_mode(self, hedged=False, symbol=None, params=None):
        self._margin()
        self.account.hedge = bool(hedged)
        return {"info": {}}

    def fetch_position_mode(self, symbol=None, params=None):
        return {"info": {}, "hedged": bool(self.account.hedge)}

    def fetch_leverage(self, symbol, params=None):
        return {"symbol": symbol, "longLeverage": self.account.leverage, "shortLeverage": self.account.leverage, "info": {}}

    def fetch_leverage_tiers(self, symbols=None, params=None):
        return {s: [{"tier": 1, "maxLeverage": 125, "minNotional": 0, "maxNotional": 1e9, "maintenanceMarginRate": 0.004}] for s in symbols or list(self.load_markets())}

    # ---- orders
    def _order(self, o: ex.Order) -> dict:
        made, done = int(o.created * 1000), {"new": "open", "held": "open", "filled": "closed", "canceled": "canceled", "expired": "expired", "rejected": "rejected"}[o.status]
        price = o.average or o.price
        cost = o.filled * (o.average or 0.0)
        return {"id": o.id, "clientOrderId": o.tag or o.id, "timestamp": made, "datetime": iso(made), "lastTradeTimestamp": int(o.updated * 1000) if o.filled else None, "lastUpdateTimestamp": int(o.updated * 1000), "symbol": o.name, "type": o.note.get("type", o.kind), "timeInForce": o.tif.upper(),
                "postOnly": False, "reduceOnly": o.reduce, "side": "buy" if o.side > 0 else "sell", "price": price, "stopPrice": o.stop, "triggerPrice": o.stop, "amount": o.quantity, "filled": o.filled, "remaining": 0.0 if o.filled else o.quantity, "cost": cost, "average": o.average or None, "status": done,
                "fee": {"cost": 0.0, "currency": "USDT"}, "fees": [{"cost": 0.0, "currency": "USDT"}], "trades": [], "info": {**({} if self.id.startswith("binance") else {"id": o.id}), "orderId": o.id, "ordId": o.id, "orderLinkId": o.tag, "status": o.status.upper(), "avgPrice": str(o.average), "executedQty": str(o.filled), "cummulativeQuoteQty": str(cost), "origQty": str(o.quantity)}}

    def create_order(self, symbol, type=None, side=None, amount=None, price=None, params=None, **more):
        q = {**more, **(params if isinstance(params, dict) else {})}
        m, a = self._m(symbol), self.account
        way = {"buy": 1, "long": 1, "bid": 1, "sell": -1, "short": -1, "ask": -1}.get(str(side).lower())
        kind = KINDS.get(re.sub(r"[- ]", "_", str(type).lower()))
        if way is None or kind is None:
            raise ERRORS["InvalidOrder"](f"{self.id} createOrder() cannot do {type} {side}")
        first = lambda *names: next((q[n] for n in names if q.get(n) not in (None, "")), None)     # noqa: E731
        price = None if price in (None, "", 0) else float(price)
        reduce = str(first("reduceOnly", "reduce_only", "reduceonly")).lower() == "true"
        whole = str(first("closePosition")).lower() == "true"
        bucket = str(first("positionSide", "posSide") or "").upper()
        bucket = "" if bucket in ("BOTH", "NET") else bucket
        if reduce or whole or bucket:
            self._margin()
        if bucket:
            reduce = reduce or (way < 0) == (bucket == "LONG")
        stop, loss, gain = first("stopPrice", "triggerPrice", "stopPx", "trigger_price", "triggerPx"), first("stopLossPrice", "slTriggerPx", "slTriggerPrice"), first("takeProfitPrice", "tpTriggerPx", "tpTriggerPrice")
        have = a.held(m, bucket)
        closes = reduce or whole or a.spot and way < 0 or have * way < 0
        if stop is None and kind in ("stop", "stop_limit", "target", "target_limit"):
            stop, price = (price, None) if price is not None and kind in ("stop", "target") else (loss or gain, price)
        if kind in ("market", "limit") and closes and (loss is None) != (gain is None):      # an exit of its own
            stop, kind, loss, gain = loss or gain, ("stop" if loss is not None else "target") + ("" if kind == "market" or price is None else "_limit"), None, None
        if kind in ("market", "limit") and stop is not None:
            rises = float(stop) > m.price
            kind = ("stop" if rises == (way > 0) else "target") + ("" if kind == "market" or price is None else "_limit")
        if kind == "stop_limit" and price is None or kind == "target_limit" and price is None:
            kind = kind[:-6]
        cost = first("cost", "quoteOrderQty")
        if amount is not None and kind == "market" and way > 0 and self.options.get("createMarketBuyOrderRequiresPrice") is False:
            amount, cost = None, amount
        extra = {}
        if kind == "trail":
            percent = first("callbackRate", "trailingPercent", "priceRate")
            extra = {"trail_percent": percent} if percent is not None else {"trail": first("trailingAmount", "trailingDelta", "trailValue") or 0}
            if first("activationPrice", "trailingTriggerPrice") is not None:
                extra["activation"] = first("activationPrice", "trailingTriggerPrice")
        tif = str(first("timeInForce", "time_in_force") or "gtc").lower()
        post = str(first("postOnly", "post_only")).lower() == "true" or tif in ("po", "gtx") or str(type).lower() == "limit_maker"
        try:
            o = a.order(symbol, way, amount, kind, money=cost if kind == "market" and amount is None or cost and not amount else None, post=post, price=price if kind in ("limit", "stop_limit", "target_limit") else None, stop=stop if kind not in ("market", "limit", "trail") else None,
                        reduce=reduce and not whole, whole=whole, bucket=bucket, tif=tif, tag=str(first("clientOrderId", "newClientOrderId", "orderLinkId", "clOrdId") or ""), note={"type": str(type)}, **extra)
            self._children(o, first("stopLoss", "stop_loss", "sl") or loss, first("takeProfit", "take_profit", "tp") or gain)
        except ex.Refused as e:
            raise ERRORS[REASONS.get(e.args[0], "InvalidOrder")](f"{self.id} {e.args[1]}") from None
        self.ask()
        return self._order(o)

    def _children(self, o, loss, gain) -> None:
        """a stop and a target given with the entry"""
        levels = [x.get("triggerPrice") or x.get("stopPrice") or x.get("price") if isinstance(x, dict) else x for x in (loss, gain)]
        levels = [None if x in (None, "", 0) else float(x) for x in levels]
        if any(levels):
            self._margin()
            self.account.attach(o, *levels)

    def create_market_order(self, symbol, side, amount, price=None, params=None):
        return self.create_order(symbol, "market", side, amount, price, params)

    def create_limit_order(self, symbol, side, amount, price, params=None):
        return self.create_order(symbol, "limit", side, amount, price, params)

    def create_market_buy_order(self, symbol, amount, params=None):
        return self.create_order(symbol, "market", "buy", amount, None, params)

    def create_market_sell_order(self, symbol, amount, params=None):
        return self.create_order(symbol, "market", "sell", amount, None, params)

    def create_limit_buy_order(self, symbol, amount, price, params=None):
        return self.create_order(symbol, "limit", "buy", amount, price, params)

    def create_limit_sell_order(self, symbol, amount, price, params=None):
        return self.create_order(symbol, "limit", "sell", amount, price, params)

    def create_market_order_with_cost(self, symbol, side, cost, params=None):
        return self.create_order(symbol, "market", side, None, None, {**(params or {}), "cost": cost})

    def create_market_buy_order_with_cost(self, symbol, cost, params=None):
        return self.create_market_order_with_cost(symbol, "buy", cost, params)

    def create_stop_order(self, symbol, type, side, amount, price=None, stopPrice=None, params=None):
        return self.create_order(symbol, type, side, amount, price, {**(params or {}), "stopPrice": stopPrice})

    def create_stop_market_order(self, symbol, side, amount, stopPrice, params=None):
        return self.create_order(symbol, "stop_market", side, amount, None, {**(params or {}), "stopPrice": stopPrice})

    def create_stop_limit_order(self, symbol, side, amount, price, stopPrice, params=None):
        return self.create_order(symbol, "stop_limit", side, amount, price, {**(params or {}), "stopPrice": stopPrice})

    def create_stop_loss_order(self, symbol, type, side, amount, price=None, stopLossPrice=None, params=None):
        return self.create_order(symbol, type, side, amount, price, {**(params or {}), "stopLossPrice": stopLossPrice})

    def create_take_profit_order(self, symbol, type, side, amount, price=None, takeProfitPrice=None, params=None):
        return self.create_order(symbol, type, side, amount, price, {**(params or {}), "takeProfitPrice": takeProfitPrice})

    def create_order_with_take_profit_and_stop_loss(self, symbol, type, side, amount, price=None, takeProfit=None, stopLoss=None, params=None):
        return self.create_order(symbol, type, side, amount, price, {**(params or {}), "takeProfit": takeProfit, "stopLoss": stopLoss})

    def create_orders(self, orders, params=None):
        return [self.create_order(o["symbol"], o["type"], o["side"], o["amount"], o.get("price"), o.get("params")) for o in orders]

    def _known(self, number) -> ex.Order:
        o = self.account.orders.get(str(number)) or next((x for x in self.account.orders.values() if x.tag and x.tag == str(number)), None)
        if o is None:
            raise ERRORS["OrderNotFound"](f"{self.id} order {number} not found")
        return o

    def cancel_order(self, id, symbol=None, params=None):       # noqa: A002
        o = self._known(id)
        if not o.open:
            raise ERRORS["OrderNotFound"](f"{self.id} Unknown order sent.")
        self.account.cancel(o.id)
        return self._order(o)

    def cancel_orders(self, ids, symbol=None, params=None):
        return [self.cancel_order(i) for i in ids]

    def cancel_all_orders(self, symbol=None, params=None):
        found = [o for o in self.account.waiting.values() if symbol is None or o.market is self._m(symbol)]
        for o in found:
            self.account.cancel(o.id)
        return [self._order(o) for o in found]

    def edit_order(self, id, symbol, type=None, side=None, amount=None, price=None, params=None):       # noqa: A002
        o = self._known(id)
        self.account.cancel(o.id)
        return self.create_order(symbol, type or o.note.get("type", o.kind), side or ("buy" if o.side > 0 else "sell"), amount or o.quantity, price or o.price, params)

    def fetch_order(self, id, symbol=None, params=None):        # noqa: A002
        self.ask(("order", id))
        return self._order(self._known(id))

    def fetch_order_status(self, id, symbol=None, params=None):     # noqa: A002
        return self.fetch_order(id)["status"]

    def _some(self, symbol, since, limit, test) -> list:
        self.ask(("orders", symbol))
        m = self._m(symbol) if symbol else None
        rows = [self._order(o) for o in self.account.orders.values() if (m is None or o.market is m) and test(o) and (since is None or o.created * 1000 >= since)]
        return rows[-int(limit):] if limit else rows[-500:]

    def fetch_open_orders(self, symbol=None, since=None, limit=None, params=None):
        self.ask(("orders", symbol))
        m = self._m(symbol) if symbol else None
        return [self._order(o) for o in self.account.waiting.values() if m is None or o.market is m]

    def fetch_closed_orders(self, symbol=None, since=None, limit=None, params=None):
        return self._some(symbol, since, limit, lambda o: o.status == "filled")

    def fetch_canceled_orders(self, symbol=None, since=None, limit=None, params=None):
        return self._some(symbol, since, limit, lambda o: o.status == "canceled")

    def fetch_orders(self, symbol=None, since=None, limit=None, params=None):
        return self._some(symbol, since, limit, lambda o: True)

    def fetch_my_trades(self, symbol=None, since=None, limit=None, params=None):
        self.ask(("mine", symbol))
        m = self._m(symbol) if symbol else None
        rows = [{"id": str(i + 1), "order": o.id, "timestamp": int(t * 1000), "datetime": iso(t * 1000), "symbol": o.name, "type": o.kind, "side": "buy" if q > 0 else "sell", "takerOrMaker": "taker", "price": px, "amount": abs(q), "cost": abs(q) * px, "fee": {"cost": 0.0, "currency": "USDT"},
                 "info": {"realizedPnl": str(gain), "orderId": o.id}} for i, (o, t, q, px, gain) in enumerate(self.account.fills) if (m is None or o.market is m) and (since is None or t * 1000 >= since)]
        return rows[-int(limit or 500):]

    def fetch_order_trades(self, id, symbol=None, since=None, limit=None, params=None):     # noqa: A002
        return [t for t in self.fetch_my_trades(symbol) if t["order"] == str(id)]


HELPERS = {"milliseconds", "seconds", "microseconds", "nonce", "iso8601", "parse8601", "parse_date", "ymdhms", "parse_timeframe", "round_timeframe", "extend", "deep_extend", "index_by", "sort_by", "filter_by", "sum", "amount_to_precision", "price_to_precision",
           "cost_to_precision", "currency_to_precision", "decimal_to_precision", "number_to_string", "set_sandbox_mode", "enable_demo_trading", "check_required_credentials", "describe", "market", "market_id", "symbol"}


def later(name):
    """the same method for a program that awaits it"""
    async def method(self, *a, **k):
        await asyncio.sleep(0)
        return getattr(self.plain, name)(*a, **k)
    method.__name__ = name
    return method


def watcher(fetch):
    """watch_...: the answer of fetch_... once there is a new price"""
    async def method(self, *a, **k):
        await asyncio.sleep(max(60 - self.account.now % 60, 0.01) if self.watched.get((fetch, a[:1])) == self.account.now // 60 else 0)
        self.watched[(fetch, a[:1])] = self.account.now // 60
        return getattr(self.plain, fetch)(*a, **k)
    return method


class AsyncExchange(Exchange):
    asynchronous = True
    symbols = ids = property(lambda self: self.plain.symbols)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.watched: dict = {}
        self.plain = Exchange.__new__(Exchange)     # the same exchange for the methods that call each other
        self.__dict__["id"], self.__dict__["name"] = self.id, self.name
        self.plain.__dict__ = self.__dict__

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        pass

    async def _soon(self, value):
        return value

    def _own(self, name, params):
        return self._soon(self.plain._own(name, params))

    def _not(self, name):
        async def refuse():
            Exchange._not(self, name)
        return refuse()

    async def sleep(self, ms):
        await asyncio.sleep(ms / 1000)

    watch_ticker, watch_tickers, watch_ohlcv, watch_order_book = watcher("fetch_ticker"), watcher("fetch_tickers"), watcher("fetch_ohlcv"), watcher("fetch_order_book")
    watch_trades, watch_balance, watch_orders, watch_my_trades = watcher("fetch_trades"), watcher("fetch_balance"), watcher("fetch_orders"), watcher("fetch_my_trades")
    watch_positions = watcher("fetch_positions")


for _name in [n for n in vars(Exchange) if not n.startswith("_") and callable(getattr(Exchange, n)) and n not in HELPERS and not n.startswith("safe_") and n not in ("sleep", "throttle", "ask")]:
    setattr(AsyncExchange, _name, later(_name))


def modules(account: ex.Account, ask) -> dict:
    Exchange.account, Exchange.ask = account, staticmethod(ask)
    out = {}
    for path, base in (("ccxt", Exchange), ("ccxt.async_support", AsyncExchange), ("ccxt.pro", AsyncExchange), ("ccxtpro", AsyncExchange), ("ccxt.base", Exchange), ("ccxt.base.errors", Exchange), ("ccxt.base.exchange", Exchange), ("ccxt.base.decimal_to_precision", Exchange), ("ccxt.base.types", Exchange),
                       ("ccxt.async_support.base", AsyncExchange), ("ccxt.async_support.base.exchange", AsyncExchange)):
        m = out[path] = types.ModuleType(path)
        m.__path__, m.__version__, m.exchanges, m.Exchange, m.__file__ = [], "4.4.0", list(IDS), base, __file__
        m.version = m.__version__
        m.__dict__.update(ERRORS)
        m.errors = list(ERRORS)
        m.TICK_SIZE, m.DECIMAL_PLACES, m.SIGNIFICANT_DIGITS, m.TRUNCATE, m.ROUND, m.NO_PADDING, m.PAD_WITH_ZERO, m.ROUND_UP, m.ROUND_DOWN = 4, 2, 3, 0, 1, 5, 6, 2, 3
        m.decimal_to_precision = lambda n, rounding_mode=0, precision=None, counting_mode=2, padding_mode=5: f"{float(n):.{int(precision or 8)}f}" if counting_mode == 2 else str(n)
        for i in IDS:
            setattr(m, i, type(i, (base,), {"id": i, "name": i.capitalize(), "__module__": path}))
        above, _, last = path.rpartition(".")
        if above:
            setattr(out[above], last, m)
    for kind in ("Balances", "Market", "Num", "Order", "OrderBook", "OrderSide", "OrderType", "Position", "Str", "Strings", "Ticker", "Tickers", "Trade", "Int", "Any"):
        setattr(out["ccxt.base.types"], kind, dict)
    for name in IDS:       # from ccxt.binance import binance
        out["ccxt." + name] = types.ModuleType("ccxt." + name)
        setattr(out["ccxt." + name], name, getattr(out["ccxt"], name))
    out["ccxt"].errors = out["ccxt.base.errors"]
    return out


def install(account, ask) -> dict:
    made = modules(account, ask)
    sys.modules.update(made)
    return made
