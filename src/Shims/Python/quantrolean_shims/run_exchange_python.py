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
"""Corpus worker: one Python program that trades through the client of an exchange or a broker (ccxt, python-binance, alpaca ...).

    python run_exchange_python.py --file <corpus .py> --run-dir <folder> --bars <folder>[,<newer folder>] [--start 2025-01-01] [--end 2026-12-01]
                                  [--time-limit 900] [--modules <folder>] [--data <folder>] [--libs <folder>] [--trades] [--equity]

The programs are whole live traders, as those of run_mt5_python.py, whose host starts them: a simulated clock (simclock.py), settings, passwords
and prompts answered, switches as in a live run, a program that looks once started again for every bar. Here the account behind the client is
exchange.py; the clients are ccxt_names.py and its neighbours. Their prices are minutes of the corpus markets in UTC; a program for shares lives
in New York's time [LOCAL-TIME], and the prices it asks for up to its own now are those of this minute (alpaca_names.py [MEANT-NOW]).

[WORKING-DAY] A program begins at 10:00 UTC of the first day, one for shares at 15:00, one for India's at 9:16 there; where its markets rest that day, on the next they do not.
[USUAL-NAMES] A market, a time frame or an amount the program asks its environment, its command line or its user for is one its client knows.
[QUICK-TIMES] A time written the way the interfaces write it is read once.
[NO-WORKER] aiosqlite answers without a thread of its own.
[KEY-FILES] A file the program takes its keys from exists and answers each question with a name that opens nothing; so does a key of its
environment whose name the program puts together. [ENV-FILE] A .env it reads line by line itself holds the names it asks for.
[MAIN-FILES] A main program that imports no client itself is one of the client its repository modules (--modules) import.
Questions, ini files, missing modules of settings and small packages: asked.py; the days of an exchange: calendars.py; packages that
ask a model or a news service: outside.py [ASKS-OUTSIDE]; what a server under Linux has: linux.py [SIGNALS] [DEMO-KEY].
[PRESENT] pandas' Timestamp.now(), "today" and a bare "09:15" are of the simulated day too: present.py.
[COARSE] and [TIME-LIMIT] as in run_mt5_python.py.

result.json: status ok | error | no_market (it never asked for a price) | no_strategy; results: one entry with trades, net, equity_dd (USD, on `deposit`),
the trade list [entry, exit (epoch seconds, UTC), quantity, entry price, exit price, gross, market, side, 0.0, number], refused orders by reason,
the markets behind the program's names (`names`) and those that stand for one nobody has (`substituted`); of a program that bets on the way of a price (iq_names.py) also
`bets`: their number, won, lost and equal ones, and what they brought; thread_errors: how often a thread of the
program died of an error, by its words and its line."""
from __future__ import annotations

import argparse
import ast
import asyncio
import builtins
import collections
import functools
import gc
import getpass
import importlib.machinery
import itertools
import json
import os
import re
import secrets
import smtplib
import ssl
import sys
import threading
import time
import traceback
import types
import zoneinfo
from datetime import datetime, timezone
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantrolean_shims import addresses, alpaca_names, asked, binance_names, bybit_names, calendars, ccxt_names, chats, coin_names, coinbase_names, commands, compat, databases, exchange, futu_names, fxcm_names, gate_names, hidden_states, hyperliquid_names, ib_names, india_names, indicator_packages, iq_names, lacking, linux, locks, machine, metaapi_names, oanda_names, okx_names, outside, ports, present, quiet, rating_names, robin_names, run_mt5_python as host, setting_classes, surroundings, shoonya_names, simclock, terminal5, upbit_names, venue_names, webprogs, xt_names  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.fills import round_trips  # noqa: E402
from quantrolean_shims import runner_common, small_packages  # noqa: E402
from quantrolean_shims.runner_common import repo_sources  # noqa: E402

ssl.SSLContext.load_verify_locations = lambda self, *a, **k: None      # nobody is asked over a net: a second for reading certificates is saved
OTHERS = ("SOLUSD", "XRPUSD", "LTCUSD", "DOGEUSD", "DOTUSD", "AVAXUSD", "BCHUSD", "ETHUSD", "BTCUSD")
FOREX = ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD", "EURJPY", "GBPJPY", "EURGBP", "AUDJPY", "XAUUSD")
SHARES = ("SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "JPM", "XOM", "KO", "IWM", "GLD", "TLT", "NFLX", "ORCL", "WMT", "INTC")
Usual = collections.namedtuple("Usual", "market markets frame amount money spot zone unit leverage", defaults=("UTC", 1.0, 20.0))


def imports(names: str) -> str:
    return rf"^\s*(?:from\s+(?:{names})|import\s[\w ,.]*\b(?:{names}))\b"


# a program for Futu that names Hong Kong or China and no market of the US
HONG_KONG = r"""(?s)\A(?=.*?^[ \t]*(?:from|import)[ ]+(?:futu|futuquant|moomoo)\b)(?!.*["']US[.][A-Z.])(?=.*(?:\b(?:HK|SH|SZ)[.]\w|OpenHK|OpenCNTrade|TrdMarket[.](?:HK|CN)|Market[.](?:HK|SH|SZ)|\bHSI\b))"""

# the client a program imports -> its market, two markets, a time frame, an amount, the account's money, spot, the clock's place, its money for a dollar
TERMINAL = Usual("EURUSD", "EURUSD,XAUUSD", "15m", "0.1", 10_000.0, False, "UTC", 1.0, 100.0)
CLIENTS = ((imports("ccxt|ccxtpro"), Usual("BTC/USDT", "BTC/USDT,ETH/USDT", "15m", "0.01", 10_000.0, True)),
           (imports("kiteconnect|dhanhq|SmartApi|smartapi|fyers_apiv3|openalgo|NorenRestApiPy|NorenRestApi") + r"|api\.kite\.trade", Usual("RELIANCE", "RELIANCE,INFY", "5minute", "1", 1_000_000.0, False, "Asia/Kolkata", 1.0, 5.0)),
           (imports("pyupbit"), Usual("KRW-BTC", "KRW-BTC,KRW-ETH", "day", "0.01", 14_000_000.0, True, "Asia/Seoul", 1400.0)),
           (imports("pybithumb"), Usual("BTC", "BTC,ETH", "day", "0.01", 14_000_000.0, True, "Asia/Seoul", 1400.0)),
           (imports("ib_insync|ib_async|ibapi"), Usual("SPY", "SPY,AAPL,MSFT", "5 mins", "100", 100_000.0, False, "America/New_York")),
           (imports("alpaca|alpaca_trade_api") + r"|alpaca\.markets", Usual("SPY", "SPY,AAPL,MSFT", "5Min", "10", 100_000.0, False, "America/New_York", 1.0, 4.0)),
           (imports("oandapyV20|v20|tpqoa|oanda_candles") + r"|fx(?:trade|practice)\.oanda\.com", Usual("EUR_USD", "EUR_USD,GBP_USD", "M15", "1000", 10_000.0, False, "UTC", 1.0, 50.0)),
           (imports("fxcmpy"), Usual("EUR/USD", "EUR/USD,GBP/USD", "m15", "10", 10_000.0, False, "UTC", 1.0, 100.0)),
           (imports("iqoptionapi"), Usual("EURUSD", "EURUSD,GBPUSD", "1", "10", 10_000.0, False, "UTC", 1.0, 100.0)),
           (imports("hyperliquid") + r"|api\.hyperliquid", Usual("BTC", "BTC,ETH", "15m", "0.01", 10_000.0, False)),
           (imports("okx|okex") + r"|okx\.com/api", Usual("BTC-USDT-SWAP", "BTC-USDT-SWAP,ETH-USDT-SWAP", "15m", "1", 10_000.0, True)),
           (imports("bitmex|bitmex_websocket") + r"|bitmex\.com", Usual("XBTUSD", "XBTUSD,ETHUSD", "1h", "100", 10_000.0, False)),
           (imports("kucoin|kucoin_futures") + r"|api\.kucoin\.com", Usual("BTC-USDT", "BTC-USDT,ETH-USDT", "15min", "0.01", 10_000.0, True)),
           (imports("krakenex|pykrakenapi") + r"|api\.kraken\.com", Usual("XXBTZUSD", "XXBTZUSD,XETHZUSD", "15", "0.01", 10_000.0, True)),
           (imports("pybit|bybit") + r"|api\.bybit\.com", Usual("BTCUSDT", "BTCUSDT,ETHUSDT", "15", "0.01", 10_000.0, False)),
           (imports("binance") + r"|binance\.(com|us|vision)", Usual("BTCUSDT", "BTCUSDT,ETHUSDT", "15m", "0.01", 10_000.0, True)),
           (r"api[.]bitget[.]com", Usual("BTCUSDT", "BTCUSDT,ETHUSDT", "15m", "0.01", 10_000.0, True)),
           (r"bingx[.]com", Usual("BTC-USDT", "BTC-USDT,ETH-USDT", "15m", "0.01", 10_000.0, True)),
           (r"mexc[.]com", Usual("BTC_USDT", "BTC_USDT,ETH_USDT", "Min15", "10", 10_000.0, True)),
           (imports("gate_api") + r"|gateio[.]ws|gateapi[.]io", Usual("BTC_USDT", "BTC_USDT,ETH_USDT", "15m", "10", 10_000.0, True)),
           (r"api-futures[.]kucoin[.]com", Usual("XBTUSDTM", "XBTUSDTM,ETHUSDTM", "15", "10", 10_000.0, False)),
           (r"delta[.]exchange|deltaex[.]org", Usual("BTCUSD", "BTCUSD,ETHUSD", "15m", "10", 10_000.0, False)),
           (imports("cbpro|gdax|coinbasepro") + r"|api[.](?:exchange|pro)[.]coinbase[.]com|api[.]gdax[.]com", Usual("BTC-USD", "BTC-USD,ETH-USD", "3600", "0.01", 10_000.0, True)),
           (imports("coinbase") + r"|api[.]coinbase[.]com", Usual("BTC-USD", "BTC-USD,ETH-USD", "ONE_HOUR", "0.01", 10_000.0, True)),
           (HONG_KONG, Usual("HK.00700", "HK.00700,HK.00005", "K_15M", "100", 1_000_000.0, False, futu_names.HOME, 1.0, 2.0)),
           (imports("futu|futuquant|moomoo"), Usual("US.AAPL", "US.AAPL,US.MSFT", "K_15M", "10", 100_000.0, False, "America/New_York", 1.0, 2.0)),
           (imports("robin_stocks"), Usual("AAPL", "AAPL,MSFT", "5minute", "10", 10_000.0, True, "America/New_York", 1.0, 1.0)),
           (r"api[.]upbit[.]com", Usual("KRW-BTC", "KRW-BTC,KRW-ETH", "day", "0.01", 14_000_000.0, True, "Asia/Seoul", 1400.0)),
           (imports("metaapi_cloud_sdk") + "|agiliumtrade[.]ai", TERMINAL),
           (imports("xtquant"), Usual("600519.SH", "600519.SH,000001.SZ", "1d", "100", 1_000_000.0, True, xt_names.HOME)))
EAST = {"Asia/Kolkata": india_names, futu_names.HOME: futu_names, xt_names.HOME: xt_names}       # [INDIAN-DAY], [HONG-KONG-DAY], [SHANGHAI-DAY]: whose day the shares' minutes are laid over
# a name an own function of the program hands to os.getenv: self._get_env("BYBIT_API_KEY")
KEY_NAME = r"((?:[A-Z][A-Z0-9]*_)*(?:KEY|KEY_ID|SECRET|SECRET_KEY|TOKEN|PASS|PASSPHRASE|PASSWORD|CHAT_ID|LOGIN|ACCOUNT|ACCOUNT_ID|USER|USERNAME|ADDRESS|CLIENT_ID|CLIENT_CODE|CLIENTCODE|CLIENTID|APP_ID|USER_ID|M?PIN))"
OWN_READER = re.compile(rf"""[(\[]\s*["']{KEY_NAME}["']""")
AS_GLOBAL = re.compile(rf"""globals\(\)\.get\(\s*["']{KEY_NAME}["']\s*(?:,\s*(?:""|''|None)\s*)?\)""")
CODES = {s: code for code, s in terminal5.SECONDS.items() if s} | {259200: 16408, 2592000: 49153}


QUIET = {"asyncpg", "backoff", "boto3", "discord_webhook", "gtts", "lightweight_charts", "mpl_finance", "mysql", "playsound", "pyttsx3", "pywhatkit", "retry", "schedule_logger", "telegram_send", "telepot", "slackweb", "googleapiclient", "oauth2client", "google_auth_oauthlib",
         "aio_pika", "aiokafka", "aiomysql", "aioredis", "aiosmtplib", "beanie", "bokeh", "botocore", "bson", "confluent_kafka", "dash", "dash_bootstrap_components", "duckdb", "flask_mail", "flask_session", "flask_wtf", "gradio", "GPUtil", "humanize",
         "kafka", "line_profiler", "memory_profiler", "mongoengine", "motor", "nicegui", "notion_client", "pika", "plotext", "plotille", "prettytable", "psycopg", "pyecharts", "pympler", "pyqtgraph", "stripe", "tensorboardX", "tinydb",
         "watchdog", "wtforms"}       # they tell, keep, show or repeat something


FERNET = "ZGVtbw" + "A" * 37 + "="      # 32 bytes, as cryptography's Fernet wants its key


KEPT_OUT = r"block_?list|black_?list|exclu|ignored?_|deny|banned"        # SYMBOL_BLOCKLIST, EXCLUDED_COINS: the markets of the run are not among them
HOW_MANY = r"max|min|num|.*_(?:max|min|num|count|limit)(?:_|$)|.*(?:count|limit)$"        # MAX_SYMBOLS, UNIVERSE_MAX_SYMBOLS: a number


def words(usual) -> tuple:
    """[USUAL-NAMES] as host.KNOWN"""
    named = rf"^(?!.*(?:{KEPT_OUT}))(?!{HOW_MANY}).*"
    market, markets, frame, amount = usual[:4]
    return ((r"(database|db|sql\w*)_?(url|uri|dsn)", "sqlite:///demo.db"), (r"fernet|encrypt\w*_?key|cipher_?key", FERNET), (r"client_?(id|code)|app_?id|pin$|totp", "1000000001"), (named + r"(?:symbols|pairs|tickers|watchlist|coins)", markets), (named + r"(?:symbol|pair|instrument|ticker|market$|stock|coin)", market),
            (KEPT_OUT, ""), (rf"^(?=.*(?:symbol|pair|instrument|ticker|market|stock|coin))(?={HOW_MANY})", "5"),
            (r"_(ms|millis\w*)$", "60000"), (r"_(s|secs?|seconds)$", "60"), (r"_(mins?|minutes)$", "15"), (r"_hours?$", "4"), (r"_days?$", "5"), (r"(pct|percent\w*)$", "1"),
            (r"time_?frame|interval|\btf\b", frame), (r"leverage", "5"), (r"risk", "1.0"), (r"lot|volume|amount|quantity|qty|size", amount), (r"dry_?run|paper|test_?net|sandbox|simulat", "false"), (r"live|enable", "true"),
            (r"exchange", "NSE" if usual.zone == "Asia/Kolkata" else "binance"), (r"address|wallet|vault", hyperliquid_names.ME), (r"base_?url|endpoint|host", "https://paper-api.alpaca.markets"), (r"port\b", "7497"), (r"e_?mail", "trader@example.com"), (r"login|account|user", "12345678"), (r"pass|pwd", "demo"),
            (r"chat|_id$", "12345678"), (r"token|key|licen[cs]e|secret|url|hook", "demo"))


class Term:
    """what the host asks its terminal for"""

    def __init__(self, account):
        self.account = account

    @property
    def markets(self):
        return self.account.markets

    @property
    def asked(self) -> dict:
        return {(m, CODES.get(s) or CODES[max(k for k in CODES if k <= max(s, 60))]): n for (m, s), n in self.account.asked.items()}


class Clock(simclock.Clock):
    last = None         # a function: the first moment from one on that no step goes past

    def _move(self, wake: float) -> None:
        if self.last is not None:       # [LAST-SECONDS]
            later = max(wake, (self.now // self.grain + 1) * self.grain + 5) if self.grain else wake
            t = min(max(self.last(wake), wake), self.end)
            if t < max(self.forward(later), later):
                self.now, self.moved_at = t, simclock.REAL_PERF()
                self.steps += 1
                self.asks = 0
                self.asked.clear()
                self.advance(t)
                return
        super()._move(wake)


class LocalClock(Clock):
    """[LOCAL-TIME] the wall clock of a machine in New York, Seoul or India"""
    zone = zoneinfo.ZoneInfo("America/New_York")

    @property
    def east(self):
        return self.zone.utcoffset(datetime.fromtimestamp(self.now, timezone.utc).replace(tzinfo=None) if hasattr(self, "now") else datetime(2025, 1, 1)).total_seconds()

    @east.setter
    def east(self, value):
        pass


ADDRESSES: list = [None]       # Yahoo's and CoinGecko's prices
KEY_WORD = r"(?:api[_-]?|secret[_-]?)?(?:keys?|secrets?|cred(?:ential)?s?|tokens?|auth|apikeys?|app[_-]?id|client[_-]?id|totp|access(?:[_-]?token)?)"
KEY_FILE = re.compile(rf"""["']((?:[^"'\n{{}}*?<>|]*[/\\_.-])?(?:{KEY_WORD}|api)(?:[_.-][\w.-]*)?\.(?:json|txt|ya?ml|toml|key|pem))["']|(?:open|Path|read_text|exists|isfile|expanduser)\s*\(\s*["']([^"'\n{{}}*?<>|]*\b_?\.?\w*{KEY_WORD})["']"""
                      rf"""|["'](\.\w+_{KEY_WORD})["']""", re.I)

KEY_OPEN = re.compile(r"""\b\w*(?:key|secret|token|pass)\w*[ ]*=[ ]*(?:json[.]loads?[(]\s*)?open\s*\(\s*r?["']([^"'\n{}*?<>|]+)["']""", re.I)       # api_key = open("binance").read()
KEY_PATH = re.compile(r"""\b\w*(?:key|secret|token|pass)\w*[ ]*=[ ]*r?["']([^"'\n{}*?<>|]+\.(?:txt|key|dat|cfg|conf))["']""", re.I)       # token_path = "C:/fx.txt"
INI_FILE = re.compile(r"""\.read\s*\(\s*\[?\s*r?["']([^"'\n{}*?<>|]+)["']|["']([^"'\n{}*?<>|]+\.ini)["']""")

READ_FILE = re.compile(r"""\bopen\s*\(\s*r?["']([^"'\n{}*?<>|]+\.(?:txt|key|inf|dat|conf|cfg|pem))["']\s*(?:,\s*(?:mode\s*=\s*)?["']r[bt]?["']\s*)?(?:,\s*encoding[^)\n]*)?\)([\s\S]{0,300})""")       # open("upbit.txt"), and a key read from it

AS_NUMBER = re.compile(r"""\b(?:int|float)\(\s*(?:os\.)?(?:getenv\(|environ\.get\(|environ\[)\s*["'](\w+)["']""")
NUMBER_ASKED = re.compile(r"""\b(?:int|float|Decimal)\(\s*(?:os\.)?(?:getenv|environ\.get)\(\s*["'](\w+)["']\s*\)""")
LEVEL_ASKED = re.compile(r"""(?:getenv|environ\.get)\(\s*["'](\w*LOG_?LEVEL)["']\s*\)""")
A_NUMBER = re.compile(r"""(?:getenv|environ\.get)\(\s*["'](\w+)["']\s*,\s*(?:str\()?["']?(-?[\d.]+)["']?\s*\)""")       # PAPER_TRADING_CAPITAL is an amount, no [LIVE-SWITCH]


class Word(str):
    """a name out of such a file that is itself asked: config["keys"]["secret"]"""

    def __getitem__(self, key):
        return (lambda got: Word("demo") if isinstance(got, Asked) else got)(Asked()[key]) if isinstance(key, str) else super().__getitem__(key)

    def get(self, key, default=None):
        return Asked().get(key, default)

    def items(self):       # deep_extend(settings, config[id]), Client(**config["binance"]): a group that says nothing
        return {}.items()

    def keys(self):
        return {}.keys()


def _reckon(name):
    """a word that is a number, reckoned with: config["risk"]["stop_loss_pct"] / 100"""
    plain = getattr(str, name, None)

    def of(self, *others):
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in others) and re.fullmatch(r"-?[0-9]+([.][0-9]+)?", self):
            return getattr(float(self) if "." in self or any(isinstance(x, float) for x in others) else int(self), name)(*others)
        return plain(self, *others) if plain else NotImplemented
    return of


for _name in ("add", "radd", "sub", "rsub", "mul", "rmul", "truediv", "rtruediv", "floordiv", "rfloordiv", "pow", "rpow", "neg", "abs", "lt", "le", "gt", "ge"):
    setattr(Word, f"__{_name}__", _reckon(f"__{_name}__"))


class Asked(dict):
    """[KEY-FILES] what stands in a file with keys: a name for each question"""

    def __missing__(self, key):
        said = "demo" if re.search(KEY_WORD + "|pass|phrase|path|folder|direct|_dir$|_file$|^file", str(key), re.I) else next((v for rx, v in host.KNOWN[4:] if re.search(rx, str(key), re.I)), None)
        return Word(said) if isinstance(said, str) and said else said or Asked()

    def get(self, key, default=None):
        return self[key] if not default or re.search(KEY_WORD + "|pass|phrase", str(key), re.I) else default

    def __contains__(self, key):
        return True

    def __bool__(self):
        return True

    def __fspath__(self):
        return "demo"


TELLS = re.compile(r"(?i:(?:^|_)(?:logs?|loggers?|logging|notif[a-z]*|telegram[a-z]*|discord[a-z]*|slack[a-z]*|alerts?|alerting|e?mail[a-z]*)(?:_|$))|[a-z]Logg(?:er|ing)$|[a-z]Notifier$")
FOLDER = re.compile(r"""(?:chdir[(]|^[ \t]*\w*(?:dir|folder|cwd|home)\w*[ \t]*=)\s*r?["'](?![a-z]+://)([^"'\n]+)["']""", re.M | re.I)


BY_HAND = re.compile(r"""split\(\s*["']=["']|partition\(\s*["']=["']|dotenv_values""")
ENV_FILE = re.compile(r"""((?:(?:home\(\)|\w+)?\s*/\s*["'][^"'\s{}*?<>|]+["'])*?)(?:\s*/\s*)?["']([^"'\s{}*?<>|]*[.]env(?:[.]\w+)?)["']""")
ENV_ASKED = re.compile(r"""\w(?:[.]get\(|\[)\s*["']([A-Z][A-Z0-9_]{2,})["']\s*([,)\]])""")


def env_lines(texts) -> str:
    """[ENV-FILE] a .env the program reads line by line itself: the names it asks for without a value of its own, and its switches"""
    out = {}
    for name, end in (m for t in texts for m in ENV_ASKED.findall(t)):
        if name in os.environ:
            continue
        if host.KEPT.match(name + "=True") or host.KEPT.match(name + "=False"):
            out[name] = "false" if host.KEPT.match(name + "=True") else "true"
        elif end != "," or re.search(KEY_WORD + "|pass|phrase", name, re.I):
            value = "demo" if re.search(KEY_WORD + "|pass|phrase", name, re.I) else next((v for rx, v in host.KNOWN if re.search(rx, name, re.I)), None)
            if value or end == "]":
                out.setdefault(name, value or "demo")
    return "".join(f"{k}={v}\n" for k, v in out.items())


def env_places(texts, file) -> list:
    """[ENV-FILE] [(name, places)]: Path.home() / ".config" / "bot.env" and /home/me/bot/.env too"""
    out = {}
    for before, name in (m for t in texts if BY_HAND.search(t) for m in ENV_FILE.findall(t)):
        name = "/".join(re.findall(r"""["']([^"']+)["']""", before) + [name])
        beside = beside_of(file)
        out[name] = [os.path.expanduser(name)] + [os.path.join(d, name) for d in (beside, os.path.join(beside, ".."), os.path.join(beside, "..", ".."), os.path.expanduser("~"))]
    return [(n, list(dict.fromkeys(os.path.abspath(p) for p in places))) for n, places in out.items()]


def as_json(name: str, text: str) -> bool:
    """is a file "keys.txt" read with json: beside its name, or by the name of its variable"""
    said = re.escape(name)
    if re.search(said + r"[\s\S]{0,400}?json[.]loads?[(]|json[.]loads?[(][^#]{0,80}?" + said, text):
        return True
    names = re.findall(r"(\w+)[ ]*(?::[ ]*\w+[ ]*)?=[^\n=]*" + said, text)
    return any(re.search(rf"\bopen[(][^\n]*\b{n}\b[\s\S]{{0,200}}?json[.]loads?[(]", text) for n in names)


def key_files(texts, file) -> list:
    """[KEY-FILES] the files a program takes its keys from, as runner_common.settings_files gives them"""
    out, dot = [], [".env"] if any(re.search(r"""["'/]\.env["']""", t) for t in texts) else []       # a file that only has to be there
    for name in dict.fromkeys([next(filter(None, m)) for t in texts for m in KEY_FILE.findall(t)]
                              + [n for t in texts for n in KEY_OPEN.findall(t) + KEY_PATH.findall(t)]
                              + [m[1] for t in texts for m in READ_FILE.finditer(t) if re.search(r"(?i)api|key|secret|access|token|login", m[2]) and not re.search(re.escape(m[1]) + r"""["']\s*,\s*["'][wax]""", t)] + dot):
        kind = name.rsplit(".", 1)[-1].lower()
        kind = "json" if kind in ("txt", "key") and any(as_json(name, t) for t in texts) else kind
        lines = max([re.split(", *", m[1]) for t in texts for at in re.finditer(re.escape(name), t) for m in re.finditer(r"^[ ]*(\w+(?:, *\w+)+) *= *(?:\w*lines|\w+[.]read|[\[(]?\w+[.](?:strip|readline))", t[at.end():at.end() + 900], re.M)] or [["key"] * 6], key=len)       # key, secret = lines
        body = {"json": '{"__asked__": true}', "yaml": "__asked__: true", "yml": "__asked__: true", "toml": "__asked__ = true", "env": ""}.get(kind, "".join(("0" if re.search(r"chat|_id$", n, re.I) else "demo") + "\n" for n in lines))
        if kind != "env" and name.endswith(".key") and any("Fernet(" in t for t in texts):
            body = FERNET
        beside, gone = os.path.dirname(os.path.abspath(file)), [d for t in texts for d in FOLDER.findall(t) if d.strip(" .") and not set(d[2:]) & set('<>:"|?*')]       # the folder it changes to
        parted = next((m[1] for t in texts for at in re.finditer(re.escape(name), t) for m in [re.search(r"""\.split\(\s*["']([=:])["']""", t[at.end():at.end() + 400])] if m), None)
        if parted and kind not in ("json", "yaml", "yml", "toml", "env") and body != FERNET:       # api_key = demo
            body = "".join(f"{n.strip() or 'key'}{parted}{said}\n" for n, said in zip(lines, body.split()))
        out.append((name, body.encode(), list(dict.fromkeys(os.path.abspath(p) for p in (os.path.expanduser(name), os.path.join(beside, name), os.path.join(beside, "..", name), *(os.path.join(d, name) for d in gone))))))
    for name in dict.fromkeys(n for t in texts if re.search(r"onfig[Pp]arser", t) and not re.search(r"(?i)(?:config|parser|cfg)\w*[.]write[(]", t) for m in INI_FILE.findall(t) for n in m if n):       # [INI-FILES]
        out.append((name, b"[__asked__]\n", list(dict.fromkeys(os.path.abspath(p) for p in (name, os.path.join(beside_of(file), name), os.path.join(beside_of(file), "..", name))))))
    by_hand = env_places(texts, file)
    return [f for f in out if f[0] not in dict(by_hand)] + [(name, env_lines(texts).encode(), places) for name, places in by_hand]


def beside_of(file) -> str:
    return os.path.dirname(os.path.abspath(file))


def required_fields(texts) -> None:
    """[KEY-FILES] pydantic's settings: what a class asks of the environment with Field(...), under its prefix or the field's alias; a switch that holds orders back is off"""
    for body in (b for t in texts if "BaseSettings" in t for b in host.SETTINGS_CLASS.findall(t)):
        prefix = re.search(r"""env_prefix\s*=\s*["'](\w+)["']""", body)
        for name, kind, rest in re.findall(r"^[ \t]+(\w+)[ \t]*:[ \t]*([\w.]+)([^\n]*(?:\n(?![ \t]+\w+[ \t]*:|[ \t]+(?:def |class |@)|[^ \t\n])[^\n]*)*)", body, re.M):
            held = kind == "bool" and host.KEPT.match(name + "=True")
            own = re.search(r"""\b(?:validation_alias|alias|env)\s*=\s*(?:AliasChoices[(]\s*)?["'](\w+)""", rest)
            asks = "=" not in rest or re.search(r"=\s*Field[(]\s*(?:[.]{3}|(?!default|None|True|False|[\w\"'.\[{-]+\s*[,)])(?!.*\bdefault(?:_factory)?\s*=))", rest, re.S)
            if not asks and not (held and re.search(r"=\s*(?:Field[(]\s*(?:default\s*=\s*)?)?True", rest)):
                continue
            value = next((v for rx, v in host.KNOWN if re.search(rx, name, re.I)), None)
            if held:
                value = "false"
            elif kind in ("int", "float", "PositiveInt", "PositiveFloat", "Decimal"):
                value = value if value and re.fullmatch(r"[0-9.]+", value) else "1"
            elif kind == "bool":
                value = "true"
            elif kind == "Literal":
                value = (re.search(r"""["'](\w+)["']""", rest) or [0, "demo"])[1]
            elif kind.lower() in ("list", "tuple", "set", "sequence"):
                value = json.dumps([value or "demo"])
            for at in {(prefix[1] if prefix else "") + name, own[1] if own else name}:      # version 1 reads Field(env=...), version 2 the field's own name
                os.environ.setdefault(at.upper(), value or "demo")
    if any(re.search(r"^from pydantic import [^#]*?BaseSettings", t, re.M) for t in texts):      # version 1 had it there
        try:
            import pydantic
            import pydantic_settings
            pydantic.BaseSettings = pydantic_settings.BaseSettings
        except ImportError:
            pass


class Environ(type(os.environ)):
    """[KEY-FILES] a key asked under a name the program puts together, f"{BOT}_API_KEY": one that no text shows"""
    texts: tuple = ()

    def __getitem__(self, name):
        try:
            return super().__getitem__(name)
        except KeyError:
            if re.search(r"_(?:KEY|KEY_ID|SECRET|SECRET_KEY|TOKEN|PASSPHRASE)$", str(name)) and not any(name in t for t in self.texts):
                return "demo"
            raise


def answer_key_files() -> None:
    """[KEY-FILES] what json, yaml and toml make of such a file"""
    def asked(load):
        def loaded(*a, **k):
            got = load(*a, **k)
            return Asked() if isinstance(got, dict) and "__asked__" in got else got
        return loaded
    json.loads = asked(json.loads)
    kept = sys.modules.get("joblib")
    if kept is not None:        # a token somebody kept with joblib
        load = kept.load
        kept.load = lambda name, *a, **k: "demo" if isinstance(name, str) and not os.path.exists(name) and re.search(KEY_WORD, os.path.basename(name), re.I) else load(name, *a, **k)
    for name, calls in (("yaml", ("load", "safe_load", "full_load")), ("toml", ("load", "loads")), ("tomllib", ("load", "loads")), ("tomli", ("load", "loads"))):
        m = sys.modules.get(name)
        for call in calls if m else ():
            if hasattr(m, call):
                setattr(m, call, asked(getattr(m, call)))


def reachable(method, url, params=None, data=None):
    """is there a net at all? the page a program asks for before it asks its exchange"""
    return (200, b"<html></html>") if re.fullmatch(r"https?://(?:www\.)?(?:google|bing|cloudflare|example|baidu|naver|apple|microsoft)\.\w+(?:\.\w+)?/?(?:generate_204)?", url) else None


def answer_addresses(messages=host.answer_messages) -> None:
    """[OWN-ADDRESSES] an exchange asked at its own address answers from the same account"""
    messages()
    answer_key_files()
    addresses.install([client.rest for client in (binance_names, alpaca_names, bybit_names, oanda_names, hyperliquid_names, okx_names, coin_names, coinbase_names, venue_names, india_names, upbit_names, metaapi_names)] + [ADDRESSES[0].rest, chats.rest, reachable], host.PHONES)


def start_clock(clock, install=simclock.install) -> None:
    """[PRESENT] the program's clock is pandas' too"""
    install(clock)
    present.install()


host.answer_messages = answer_addresses
simclock.install = start_clock
NAME_AGAIN = re.compile(r"""((?:getenv|environ\.get)\(\s*(["'])(\w+)\2)\s*,\s*["']\3["']\s*(?=\))""")


def fill_environment(texts, given=(), fill=host.fill_environment) -> list:
    """[ASKED-ENV] os.getenv("AMOUNT", "AMOUNT"): a default that is only the name again is none"""
    return fill([NAME_AGAIN.sub(lambda m: m[1], t) for t in texts], given)


host.fill_environment = fill_environment
STAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+]00:?00)")


def quick_times() -> None:
    """[QUICK-TIMES] a program that reads the times of hundreds of candles again for every bar gets each from memory: the same text is the same time"""
    import dateutil.parser as reader
    parse, to_datetime = reader.parse, pd.to_datetime
    known = functools.lru_cache(200_000)(parse)
    written = time.strftime
    time.strftime = lambda form, *t: written(form.replace("%s", str(int(time.time()))) if "%s" in form else form, *t)       # the seconds of Linux's clock; a datetime writes through here too and asks nothing

    def parsed(text, *a, **k):
        return parse(text, *a, **k) if a or k or type(text) is not str or not STAMP.fullmatch(text) else known(text)

    @functools.wraps(to_datetime)
    def timed(arg, *a, **k):
        return pd.Timestamp(arg).as_unit("ns") if type(arg) is str and not a and not k and STAMP.fullmatch(arg) else to_datetime(arg, *a, **k)
    reader.parse = parsed
    pd.to_datetime = timed
    for name, m in list(sys.modules.items()):       # pandas looks through the stack for the line behind each warning nobody reads
        if name.startswith("pandas.") and hasattr(m, "find_stack_level"):
            m.find_stack_level = lambda: 2


def start_of(space: dict, file: str):
    """a program whose page was served has begun with it: none of its other functions is its start"""
    return (None, None) if webprogs.served[0] else FIND_START(space, file)


FIND_START, host.find_start = host.find_start, start_of


def decouple() -> dict:
    """python-decouple: the settings of the environment"""
    m = types.ModuleType("decouple")

    class UndefinedValueError(Exception):
        pass

    def config(name, default=UndefinedValueError, cast=None, **k):
        value = os.environ.get(name, default)
        if value is UndefinedValueError:
            raise UndefinedValueError(f"{name} not found. Declare it as envvar or define a default value.")
        if cast is bool and isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "y", "on", "t")
        return value if cast is None or value is None else cast(value)

    class Csv:
        def __init__(self, cast=str, delimiter=",", *a, **k):
            self.cast, self.delimiter = cast, delimiter

        def __call__(self, value):
            return [self.cast(x.strip()) for x in str(value).split(self.delimiter) if x.strip()]
    m.config, m.Csv, m.UndefinedValueError, m.AutoConfig, m.Config = config, Csv, UndefinedValueError, lambda *a, **k: config, lambda *a, **k: config
    m.RepositoryEnv = m.RepositoryIni = m.RepositoryEmpty = lambda *a, **k: None
    return {"decouple": m}


async def entered(self):
    """async with a quiet thing"""
    return self


async def left(self, *exc):
    return False


def named_seconds(text) -> frozenset:
    """[LAST-SECONDS] (minute of the hour or None, second) a program waits for: `now.hour == 9 and now.minute == 0 and 20 <= now.second <= 30`,
    `now.second == 1`, "15:29:45". The first second and the last ten of five minutes are there without it"""
    found = set()
    text = re.sub(r"(?:\btime\.\w+\((?:[^()]|\([^()]*\))*\)|\b\w+)\.tm_(sec|min)\b", lambda m: {"sec": "now.second", "min": "now.minute"}[m[1]], text)       # time.localtime().tm_sec
    for line in text.split("\n"):
        if ".second" not in line or line.lstrip().startswith("#"):
            continue
        seconds = [(int(a) + int(b)) // 2 for a, b in re.findall(r"(\d+)\s*<=?\s*[\w.()]*\.second\s*<=?\s*(\d+)", line) if int(a) > 0 and int(b) < 59]
        seconds += [int(n) for n in re.findall(r"\.second\s*==\s*(\d+)", line)] + [int(n) + 1 for n in re.findall(r"\.second\s*>=?\s*(\d+)", line)]
        seconds += [int(m[1]) for m in re.finditer(r"\.second\s+in\s*[\[({]\s*(\d+)", line)]
        minutes = [int(n) for n in re.findall(r"\.minute\s*==\s*(\d+)", line)]
        for step, rest in re.findall(r"\.minute\s*%\s*(\d+)\s*==\s*(\d+)", line):
            minutes += [n for n in range(60) if int(step) and n % int(step) == int(rest)]
        found |= {(m, s) for m in minutes or [None] for s in seconds if 0 < s < 60}
    found |= {(int(m), int(s)) for m, s in re.findall(r"""["'](?:[01]?\d|2[0-3]):([0-5]\d):([0-5]\d)["']""", text) if s not in ("00", "50", "59")}
    return frozenset(found)


def seldom(where, name, answer=None, every=100) -> None:
    """[NO-FLUSH] what a program does after each line or round for its machine's sake - a flush, a collection - is done every hundredth time"""
    real, n = getattr(where, name), itertools.count(1)
    if not hasattr(real, "seldom"):
        def call(*a, **k):
            return answer if next(n) % every else real(*a, **k)
        call.seldom = True
        setattr(where, name, call)


def calls_itself(text) -> bool:
    """[LOOP-BY-CALL] a program whose loop is a function that waits and then calls itself: its author starts it again long before Python counts to a thousand"""
    if "sleep" not in text:
        return False
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return False
    for f in ast.walk(tree):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for s in ast.walk(f):
                call = s.value if isinstance(s, (ast.Expr, ast.Return)) else None
                call = call.func if isinstance(call, ast.Call) else None
                if isinstance(call, ast.Name) and call.id == f.name or isinstance(call, ast.Attribute) and call.attr == f.name and isinstance(call.value, ast.Name) and call.value.id == "self":
                    return True
    return False


class Run(host.Run):
    own_packages = host.OWN_PACKAGES | {"stockstats", "tradingview_ta", "ccxt", "ccxtpro", "binance", "websocket", "websockets", "alpaca", "alpaca_trade_api", "ib_insync", "ib_async", "ibapi", "eventkit", "nest_asyncio", "pyupbit",
                                         "pybithumb", "pybit", "oandapyV20", "v20", "tpqoa", "oanda_candles", "fxcmpy", "iqoptionapi", "gate_api", "exampleauth", "hyperliquid", "example_utils", "eth_account", "okx", "okex", "bitmex", "bitmex_websocket", "bravado", "kucoin", "kucoin_futures", "krakenex",
                                         "pykrakenapi", "yfinance", "decouple", "kiteconnect", "dhanhq", "SmartApi", "smartapi", "fyers_apiv3", "openalgo", "NorenRestApiPy", "NorenRestApi", "pyotp", "coinbase", "cbpro", "gdax", "coinbasepro", "futu", "futuquant", "moomoo", "robin_stocks",
                                         "pandas_market_calendars", "exchange_calendars", "trading_calendars", "pythonjsonlogger", "fcntl", "pendulum", "xtquant"}
    died = collections.Counter()        # threads of the program that ended with an error

    def __init__(self):
        text, folder = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace"), os.path.join(ARGS.modules or "", Path(ARGS.file).stem)
        if ARGS.modules and os.path.isdir(folder) and not any(re.search(rx, text, re.M) for rx, _ in CLIENTS):       # a main program: its modules hold the client
            text = "\n".join([text] + list(repo_sources(folder)))
        self.text = text
        self.uses = next((u for rx, u in CLIENTS if re.search(rx, text, re.M)), CLIENTS[0][1])
        host.KNOWN, host.OWN_READER = words(self.uses), OWN_READER
        host.STORES = host.STORES | QUIET
        market, markets, frame, amount = self.uses[:4]
        host.GIVEN = ((r"^(symbols|pairs|tickers|instruments|coins|symbol_?list|watchlist)$", markets.split(",")), (r"symbol|^pair$|ticker|instrument|^market$|^asset$|^coin$|^stock$", market), (r"^(time_?frame|tf|interval|period)$", frame),
                      (r"lot|volume|^size$|quantity|qty|^amount$", float(amount)), (r"leverage", 5), (r"risk", 1.0), (r"key|secret|token|pass", "demo"), (r"^(n|count|bars|limit|lookback)$", 500), (r"^exchange(_?(id|name))$", "binance"))
        self.usual = (market, frame)
        there = threading.excepthook       # a program whose thread is gone waits for its data without a word

        def died(args):
            own = [x for x in traceback.extract_tb(args.exc_traceback) if os.path.basename(x.filename) == os.path.basename(ARGS.file)] if args.exc_type is not SystemExit else []
            if args.exc_type is not SystemExit:
                self.died[f"{args.exc_type.__name__}: {str(args.exc_value)[:160]}" + (f" @ {own[-1].lineno}: {(own[-1].line or '')[:120]}" if own else "")] += 1
            there(args)
        threading.excepthook = died
        super().__init__()

    def settings(self, file, modules) -> list:
        given = [(name, body.replace(b"\0", b"") if name.endswith("env") and body[:2] != b"\xff\xfe" else body, places)       # echo KEY=... >> .env of PowerShell
                 for name, body, places in super().settings(file, modules)]
        there = {os.path.basename(p) for p, _, _ in given}
        texts = [Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")] + list(repo_sources(modules))
        if any("create_async_engine" in t for t in texts):      # its driver has to be one that waits
            host.KNOWN = ((host.KNOWN[0][0], "sqlite+aiosqlite:///demo.db"),) + tuple(host.KNOWN[1:])
        required_fields(texts)      # first: Environ answers for names nobody set
        os.environ.__class__, Environ.texts = Environ, tuple(texts)
        for name in {n.split(" as ")[0].strip(" ()\t\r") for t in texts for line in re.findall(r"^[ \t]*from secrets import ([^\n#]+)", t, re.M) for n in line.split(",")}:      # a module of its own by the name of Python's
            if not hasattr(secrets, name) and re.search(r"key|token|secret|pass|_id$|user", name, re.I):
                setattr(secrets, name, "demo")
        held = ((name, body, [p for p in places if os.name != "nt" or not set(p[2:]) & set('<>:"|?*')]) for name, body, places in key_files(texts, ARGS.file))
        self.laid = given + [f for f in held if f[2] and os.path.basename(f[0]) not in there]
        self.texts = texts
        lacking.keep(given)
        return self.laid

    prepared = False

    def prepare(self, text) -> None:
        """once, before the program starts the first time"""
        for name, number in (m for t in self.texts for m in A_NUMBER.findall(t)):
            if number not in ("0", "1") and os.environ.get(name) in ("true", "false") or os.environ.get(name) == "demo":
                del os.environ[name]
        for name in {n for t in self.texts for n in AS_NUMBER.findall(t)}:       # bool(int(os.getenv("LIVE", "1")))
            said = os.environ.get(name)
            if said in ("true", "false"):
                os.environ[name] = str(int(said == "true"))
            elif said and name in self.out.get("environment", ()) and not re.fullmatch(r"-?[0-9]+([.][0-9]+)?", said):       # int(os.getenv("TIMEFRAME")): the 5 of "5 mins"
                os.environ[name] = (re.search(r"[0-9]+", said) or ["1"])[0]
        for name in sorted({n for t in self.texts for n in NUMBER_ASKED.findall(t)} - set(os.environ)):       # [ASKED-ENV] float(os.getenv("PROFIT")): it cannot go on without
            os.environ[name] = "1"
            self.out.setdefault("environment", []).append(name)
        for name in {n for t in self.texts for n in LEVEL_ASKED.findall(t)}:
            os.environ.setdefault(name, "INFO")
        make = os.makedirs       # FOLDER = "": the author took his own folder out before he published; the files then lie beside the program
        os.makedirs = lambda name, *a, **k: make(name, *a, **k) if name not in ("", b"") else None
        if any("yaml.load(" in t for t in self.texts):       # older versions of the package did without a loader
            import yaml
            load = yaml.load
            yaml.load = lambda stream, Loader=yaml.FullLoader: load(stream, Loader)
        if len(sys.argv) == 1:
            line = commands.line_of(text, self.answers.answer)       # [COMMAND-LINE]
            if line:
                sys.argv += line
                self.out["arguments"] = line
        self.quiet_loggers()
        for name, m in list(sys.modules.items()):       # importlib.util.find_spec asks for it
            if name != "__main__" and isinstance(m, types.ModuleType) and m.__dict__.get("__spec__", 0) is None:
                m.__spec__ = importlib.machinery.ModuleSpec(name, None, is_package=True)
        said, back = builtins.input, re.search(r"request_token|auth_code", text)       # [WEB-LOGIN]
        getpass.getpass = lambda prompt="", stream=None: "demo"
        builtins.input = lambda prompt="": india_names.LOGIN if back and re.search(r"\burl|link|redirect", str(prompt), re.I) else "" if self.answers.has_default(prompt) else commands.typed(prompt) or self.answers.answer(prompt) or said(prompt)

    misses = 0

    def attempt(self, what) -> bool:
        """[BY-DAY] a program of shares that is started at midnight finds no price of today and ends with an error; its author starts it by day. After
        five starts in a row that failed it begins every hour, 72 times, before [RUN-AGAIN] counts it as broken"""
        fine = super().attempt(what)
        if fine:
            self.misses = self.misses if "sleep" in getattr(getattr(what, "__code__", None), "co_names", ()) else 0
            return True
        self.misses += 1
        clock = self.clock
        if not 5 <= self.misses < 77 or clock.now >= clock.end:
            return False
        return super().attempt(lambda: clock.sleep((clock.now // 3600 + 1) * 3600 + 5 - clock.now))

    def once(self, code, text, modules) -> dict:
        """[KEY-FILES] a program of a broker's own cloud finds its keys among its globals"""
        if not self.prepared:
            self.prepared = True
            self.prepare(text)
        own = AS_GLOBAL.sub(lambda m: f"""(globals().get("{m[1]}") or "{next((v for rx, v in host.KNOWN if re.search(rx, m[1], re.I)), 'demo')}")""" + "\n" * m[0].count("\n"), text)
        commands.install(lambda name: next((v for rx, v in host.KNOWN if re.search(rx, name, re.I)), None), host.SWITCHES, any(re.search(r"^[ ]*(?:import|from) (?:[^#]*, *)?(?:click|typer)[^a-z_]", t, re.M) for t in self.texts))
        if any("rich.prompt" in t for t in self.texts):
            commands.rich_asks()
        own = own.replace("__builtins__.", "__import__('builtins').")       # a module in a program that is started, a dict in one that is run
        run = code if own == text else compile(own, ARGS.file, "exec")
        if not getattr(asyncio.run, "ql_quiet", False):       # asyncio.run(bot.send_message(...))
            begin = asyncio.run
            asyncio.run = lambda main, **k: main if isinstance(main, quiet.Quiet) else begin(main, **k)
            asyncio.run.ql_quiet = True
        ccxt_names.TAKEN_OFF = sorted({n for t in self.texts for n in re.findall(r"""\.remove\(\s*["']([A-Z0-9]+/[A-Z]+(?::[A-Z]+)?)["']""", t)})
        seldom(gc, "collect", 0)
        seldom(sys.stdout, "flush")
        sys.stdout.fileno = lambda: self.nowhere       # a log that opens the console by its number
        lacking.watch(self.texts)
        named = surroundings.lay_unnamed(text)
        if named:
            self.out["unnamed"] = named
        while True:
            before = len(lacking.given)
            try:
                space = super().once(run, text, modules)
                if not self.idle() or self.account.markets or not lacking.answer_missed(self.texts):       # [CAUGHT-FILE]
                    return space
            except SystemExit:
                if not self.idle() or self.account.markets or not lacking.answer_missed(self.texts):
                    raise
            except FileNotFoundError as e:       # [ASKED-FILE]
                if not self.idle() or not lacking.answer(e, self.texts):
                    raise
            self.out.setdefault("asked_files", []).extend(os.path.basename(p) for p in lacking.given[before:])

    def idle(self) -> bool:
        """nothing of it is at work, nothing is ordered: it may begin again"""
        return self.clock.now <= self.clock.start + 600 and not self.clock.waiting and self.clock.running <= 1 and not self.account.orders

    def quiet_loggers(self) -> None:
        """[QUIET] a module of its repository that is not there and by its name only tells people something: a log, a message, a mail"""
        real, finder = self.finder.create_module, self.finder

        def create(spec):
            if spec.name not in finder.real and TELLS.search(spec.name.rsplit(".", 1)[-1]):
                finder.quiet.append(spec.name)
                return quiet.module(spec.name)
            return real(spec)
        finder.create_module = create

    def noted(self, e) -> None:
        """an error the package itself catches"""
        d = host.describe_exc(e, ARGS.file)
        key = f"{d['type']}: {d['msg'][:120]} @ {d['strategy_line'][:80]}"
        self.errors[key] = self.errors.get(key, 0) + 1

    def connect(self, begin) -> dict:
        start, end = begin(ARGS.start), begin(ARGS.end)
        uses, text = self.uses, self.text
        local, shares, east = uses.zone != "UTC", uses.zone == "America/New_York", EAST.get(uses.zone)
        LocalClock.zone = zoneinfo.ZoneInfo(uses.zone)
        alpaca_names.Core.machine = LocalClock.zone if local else None
        quiet.Quiet.__aenter__, quiet.Quiet.__aexit__ = entered, left
        quiet.QuietModule.__call__ = lambda self, *a, **k: quiet.Quiet(self.__name__)       # a name that only an older version of the package has
        self.nowhere = os.open(os.devnull, os.O_WRONLY)
        if any("pandas_ta_classic" in t for t in self.texts):
            import pandas_ta
            sys.modules.setdefault("pandas_ta_classic", pandas_ta)
        self.account = a = exchange.Account(ARGS.bars.split(","), start, end, uses.money, uses.spot, uses.leverage, (SHARES if shares else FOREX if "_" in uses.market else ()) + OTHERS, uses.unit)
        a.text, a.texts = text, "\n".join(self.texts)
        if east:
            a.make, a.zone, a.aliases = east.SessionMarket, uses.zone, east.Names(a)
        ADDRESSES[0] = addresses.Prices(a, lambda question=None: self.clock.ask(question))
        a.hedge = bool(re.search(r"""pos(?:ition)?_?side.{0,40}["'](LONG|SHORT)["']|hedge_?mode""", text, re.I))
        start += east.OPEN + 60 if east else (15 if shares else 10) * 3600
        while exchange.session(datetime.fromtimestamp(start, timezone.utc).date()) is None if east else (shares or "_" in uses.market) and not exchange.at_work(start, shares):       # [WORKING-DAY]
            start += 86400
        named = named_seconds(text)
        fine = re.search(r"\.second\b|\.tm_sec\s*(?:[<>=!]|in\b)|timedelta\(\s*seconds\s*=\s*\d\d?\s*\)", text) or named and "%S" in text
        self.term = Term(a)
        quick_times()
        self.clock = (LocalClock if local else Clock)(start, end, a.forward, self.move, self.finish)
        a.now = self.clock.now
        if fine:
            self.clock.last = a.last_seconds
            a.named, a.shift = named, int(LocalClock.zone.utcoffset(datetime(2025, 1, 1)).total_seconds()) % 3600 if local else 0
        smtplib.SMTP = smtplib.SMTP_SSL = lambda *a, **k: quiet.Quiet('smtplib.SMTP')      # a mail is told to nobody
        locks.install(self.clock)       # [HELD-LOCK]
        ports.install()     # [WEB-PROGRAMS]
        if any(map(calls_itself, self.texts)):      # one round a minute for months; not for every program: a deep call through C code ends the process
            sys.setrecursionlimit(300_000)
        chats.TEXT[0] = "\n".join(self.texts)
        databases.install(a.texts, self.run_dir)
        if "BaseSettings" in a.texts:
            setting_classes.install(lambda name: next((v for rx, v in host.KNOWN if re.search(rx, name, re.I)), None))
        compat.old_styles(a.texts)
        ib_names.Event.failed = staticmethod(self.noted)
        if any(w in t for t in self.texts for w in ("tulipy", "pyindicators", "stocktrends", "pyti", "hmmlearn")):       # [LESSER-PACKAGES]
            indicator_packages.install()
            hidden_states.install()
        out: dict = {}
        for client in (ib_names, ccxt_names, binance_names, alpaca_names, upbit_names, bybit_names, oanda_names, fxcm_names, iq_names, gate_names, hyperliquid_names, okx_names, coin_names, coinbase_names, futu_names, robin_names, india_names, shoonya_names, metaapi_names, xt_names):
            out |= client.modules(a, self.clock.ask)
        if east is india_names:
            self.laid += india_names.lists_on_disk(self.texts, [os.path.dirname(os.path.abspath(ARGS.file))] + [d for t in self.texts for d in FOLDER.findall(t)])
        self.answers = asked.Asked(host.KNOWN, uses, uses.amount, ARGS.start)
        self.answers.ini()
        linux.signals()
        linux.demo_key(self.texts)
        if any("Image.open(" in t for t in self.texts):
            linux.pictures()
        for name in ("arc", "image", "line", "oval", "polygon", "rectangle", "text", "window"):       # what a canvas of a window program draws
            setattr(host.windows.CLASSES["Canvas"], "create_" + name, lambda self, *a, **k: 1)
        runner_common._PlaceholderModule.places = self.answers.setting       # [KEY-MODULES]
        self.answers.star(runner_common._PlaceholderModule, runner_common.MissingFinder)
        return out | rating_names.modules(a, lambda: self.clock.ask(None)) | addresses.yahoo_package(ADDRESSES[0]) | decouple() | calendars.modules() | asked.packages() | small_packages.modules() | ports.modules() | chats.modules() | outside.modules(ADDRESSES[0])

    def move(self, moment) -> None:
        a, clock, spent = self.account, self.clock, self.spent()
        a.advance(moment)
        if spent > self.look:       # [COARSE]
            self.look = spent + max(ARGS.time_limit / 40, 3)
            pace = (moment - self.seen[0]) / max(spent - self.seen[1], 0.01)
            if pace * (0.9 * ARGS.time_limit - spent) < clock.end - moment and a.asked:
                most = max(min(max(s, 60) for _, s in a.asked), 300)
                clock.grain = min(max(clock.grain * 2, 120), most)
            self.seen = (moment, spent)
        if spent > ARGS.time_limit and clock.end > moment:       # [TIME-LIMIT]
            self.out["time_limit"] = True
            clock.end = moment

    def collect(self) -> None:
        sys.stdout.__dict__.pop("flush", None)
        out, a, clock = self.out, self.account, self.clock
        if self.died:
            out["thread_errors"] = dict(self.died.most_common(8))
        sides: dict = {}
        for o, t, q, px, _ in a.fills:
            m = o.market
            sides.setdefault((m.name, o.bucket), []).append((m.real(t), q * m.unit / a.unit, px / m.unit, 0.0))
        trades, rest = [], {}
        for (m, bucket), rows in sides.items():
            found, left = round_trips(m, rows)
            for x in found:
                x[5] *= a.rate_at(a.markets[m], x[1])
            trades += found
            if abs(left) > 1e-9:
                rest[f"{m} {bucket}".strip()] = round(left, 8)
        trades.sort(key=lambda t: (t[1], t[0]))
        for i, t in enumerate(trades):
            t[9] = i + 1
        days, values, fall = exchange.equity_curve(a)
        values, fall = [v / a.unit for v in values], fall / a.unit
        asked = sorted(a.asked.items(), key=lambda q: -q[1])[:12]
        used = [k for k, _ in asked]
        result = {"class": Path(ARGS.file).stem[:12], "status": "ok", "trades": len(trades), "orders": len(a.fills), "asked_orders": len(a.orders), "net": round(sum(t[5] for t in trades), 6), "equity_dd": round(fall, 6), "deposit": a.first / a.unit, "open_at_end": rest,
                  "refused": a.refusals, "asked": {f"{m} {s}": n for (m, s), n in asked}, "stop_out": a.stopped, "markets": sorted({t[6] for t in trades}), "names": {k: v for k, v in list(a.names.items())[:40]}, "spot": a.spot,
                  "symbol": max({m for m, _ in used}, key=lambda m: sum(n for (x, _), n in asked if x == m)) if used else next(iter(a.markets), None), "timeframe": min((s for _, s in used if s > 60), default=60)}
        if getattr(a, "bets", None):
            result["bets"] = iq_names.score(a)
        if ARGS.trades:
            result["trade_list"] = trades
        if ARGS.equity and days:
            result["_equity"] = ([pd.Timestamp(d, unit="s", tz="UTC") for d in days], values)
        out.update(clock_steps=clock.steps, until=time.strftime("%Y-%m-%d %H:%M", host.gmtime(clock.now)), runs=self.runs, substituted=a.substituted, grain=clock.grain)
        if a.markets:
            out["results"] = [result]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--bars", default=str(default_folder()))
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--time-limit", type=float, default=900.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--data", default=None)
    ap.add_argument("--libs", default=None)
    ARGS = host.ARGS = ap.parse_args()
    ARGS.quotes = None
    np.seterr(all="ignore")
    r = Run()
    r.go()
    machine.leave()     # threads a program left behind do not hold the worker
