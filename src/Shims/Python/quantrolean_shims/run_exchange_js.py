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
"""Corpus worker: one JavaScript or TypeScript program that trades through the client of an exchange or a broker (ccxt, node-binance-api, alpaca ...).

    python run_exchange_js.py --file <corpus .js|.ts> --run-dir <folder> --bars <folder>[,<newer folder>] [--start 2025-01-01] [--end 2026-12-01]
                              [--time-limit 900] [--data <folder>] [--trades] [--equity]

As run_exchange_python.py, of whose account, clock, clients and result this is the other front: the program itself runs in Node (js/live.js) with
the rights jsrun.py leaves it, in a context without a process, a disk or a net. What it asks an exchange comes here as a line of JSON and is
answered from exchange.py; its clock stands until it waits.

[REPOSITORY] --data <folder>: <data>/bots/<sha256 of the program>.json = {"path": its path in its repository, "files": {path: git blob}},
<data>/blobs/<xx>/<blob>: its modules and settings. Without that a program is one file.
[LIVE-SWITCH] A switch in its text or its settings that holds orders back is off, one that sends them is on.
A mode named in words ("paper", "simulation") becomes the word it has for the other one.
[SAME-ADDRESSES] An exchange that took over Binance's addresses is asked as Binance.
[UNKNOWN-PACKAGE] js/live.js: the result names every package that is not here (missing_modules).
[ASKED-ENV] What it asks its environment for and gives no value itself is answered as in run_exchange_python.py [USUAL-NAMES]; a time in the
unit its name ends with (POLL_INTERVAL_MS).
[RUN-AGAIN] A program that ends after a look at the market is started again for each new bar, as by cron; what it wrote to its disk is still there.
[MACHINE-ZONE] Its machine stands in the zone of its market: New York for shares, India for the brokers there, else UTC."""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

SHIM_ROOT = Path(__file__).resolve().parent.parent
sys.path = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]  # no worker modules
sys.path.insert(0, str(SHIM_ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from quantrolean_shims import addresses, alpaca_names, binance_names, bybit_names, ccxt_names, chats, coin_names, coinbase_names, cputime, hyperliquid_names, india_names, jsrun, machine, metaapi_names, oanda_names, okx_names, run_exchange_python as live, run_mt5_python as host, venue_names, webprogs  # noqa: E402
from quantrolean_shims.bars import default_folder  # noqa: E402
from quantrolean_shims.exchange import Refused  # noqa: E402
from quantrolean_shims.runner_common import settings_job  # noqa: E402

CODE = re.compile(r"\.(?:[mc]?[jt]s|[jt]sx)$")


def package(names: str) -> str:
    return rf"""(?:\bfrom|\brequire\s*\(|\bimport\s*\(?)\s*["'](?:{names})["'/]"""


SPOT = live.Usual("BTC/USDT", "BTC/USDT,ETH/USDT", "15m", "0.01", 10_000.0, True)
COIN = live.Usual("BTCUSDT", "BTCUSDT,ETHUSDT", "15m", "0.01", 10_000.0, True)
SHARE = live.Usual("SPY", "SPY,AAPL,MSFT", "5Min", "10", 100_000.0, False, "America/New_York", 1.0, 4.0)
RUPEE = live.Usual("RELIANCE", "RELIANCE,INFY", "5minute", "1", 1_000_000.0, False, "Asia/Kolkata", 1.0, 5.0)
# as run_exchange_python.CLIENTS: the package a program loads or the address it asks
CLIENTS = ((package("ccxt(?:[.]pro|pro)?"), SPOT),
           (package("kiteconnect|dhanhq|smartapi-javascript|fyers-api-v3") + r"|api\.kite\.trade", RUPEE),
           (package(r"@alpacahq/[\w-]+|@master-chief/alpaca") + r"|alpaca\.markets", SHARE),
           (r"fx(?:trade|practice)\.oanda\.com", live.Usual("EUR_USD", "EUR_USD,GBP_USD", "M15", "1000", 10_000.0, False, "UTC", 1.0, 50.0)),
           (package("hyperliquid|@nktkas/hyperliquid") + r"|api\.hyperliquid", live.Usual("BTC", "BTC,ETH", "15m", "0.01", 10_000.0, False)),
           (package("okx-api") + r"|okx\.com/api", live.Usual("BTC-USDT-SWAP", "BTC-USDT-SWAP,ETH-USDT-SWAP", "15m", "1", 10_000.0, True)),
           (r"bitmex\.com|" + package(r"bitmex[\w-]*"), live.Usual("XBTUSD", "XBTUSD,ETHUSD", "1h", "100", 10_000.0, False)),
           (package(r"kucoin[\w-]*") + r"|api\.kucoin\.com", live.Usual("BTC-USDT", "BTC-USDT,ETH-USDT", "15min", "0.01", 10_000.0, True)),
           (package("gdax|coinbase|coinbase-pro[a-z-]*") + "|[.]coinbase[.]com", live.Usual("BTC-USD", "BTC-USD,ETH-USD", "3600", "0.01", 10_000.0, True)),
           (package("kraken-api|node-kraken-api") + r"|api\.kraken\.com", live.Usual("XXBTZUSD", "XXBTZUSD,XETHZUSD", "15", "0.01", 10_000.0, True)),
           (package("bybit-api") + r"|(?:api|stream)[\w-]*\.bybit\.com", live.Usual("BTCUSDT", "BTCUSDT,ETHUSDT", "15", "0.01", 10_000.0, False)),
           (package(r"binance|node-binance-api|binance-api-node|@binance/[\w-]+") + r"|binance\.(?:com|us|vision)", COIN),
           (r"api[.]bitget[.]com", live.Usual("BTCUSDT", "BTCUSDT,ETHUSDT", "15m", "0.01", 10_000.0, True)),
           (r"bingx[.]com", live.Usual("BTC-USDT", "BTC-USDT,ETH-USDT", "15m", "0.01", 10_000.0, True)),
           (r"mexc[.]com", live.Usual("BTC_USDT", "BTC_USDT,ETH_USDT", "Min15", "10", 10_000.0, True)),
           (r"gateio[.]ws|gateapi[.]io", live.Usual("BTC_USDT", "BTC_USDT,ETH_USDT", "15m", "10", 10_000.0, True)),
           (r"api-futures[.]kucoin[.]com", live.Usual("XBTUSDTM", "XBTUSDTM,ETHUSDTM", "15", "10", 10_000.0, False)),
           (r"delta[.]exchange|deltaex[.]org", live.Usual("BTCUSD", "BTCUSD,ETHUSD", "15m", "10", 10_000.0, False)),
           (package("metaapi[.]cloud-sdk") + "|agiliumtrade[.]ai", live.TERMINAL))
ENV = re.compile(r"""(?:process|import[.]meta|Deno)[.]env(?:[.](?:get[(]\s*["'])?|\[\s*["'])([A-Za-z_]\w*)(?:["']\s*[\])])?!?(\s*(?:\|\||\?\?)\s*(?!undefined|null|["']["']|\s))?"""
                 r"""|\b(?:config(?:Service)?|env|nconf)[.](?:get|getOrThrow|require\w*)(?:<\w+>)?[(]\s*["']([A-Z][A-Z0-9_]+)["']\s*(,)?""")
SHAPED = re.compile(r"(?m)^\s*([A-Z][A-Z0-9_]{2,})\s*:\s*(?:z|[jJ]oi|yup|str|num|bool)\s*[.(](?=(.*))")       # a schema of the environment
READER = re.compile(r"""\b(?:\w*[eE]nv\w*|[cC]onfig\w*[.]get(?:OrThrow)?(?:<[^<>()]*>)?)[(]\s*["']([A-Z][A-Z0-9_]{2,})["']\s*(,?)""")       # a function of its own around it
ANY_ENV = re.compile(r"process[.]env\[\s*[a-z_$][\w$.]*\s*\]")
PICKED = re.compile(r"(?:const|let|var)\s*\{([^}]*)\}\s*=\s*process[.]env\b")
TIMES = ((r"REDIS\w*_(?:URL|URI)$", "redis://localhost:6379"), (r"MONGO\w*_(?:URL|URI)$|^MONGO(?:_?URI|_?URL|_?DB_?UR[IL])$", "mongodb://localhost:27017/demo"), (r"(?:DATABASE|POSTGRES\w*|PG|DB|SQL)_\w*(?:URL|URI|DSN)$", "postgresql://demo:demo@localhost:5432/demo"),
         (r"(?:WS|WSS|WEBSOCKET)_?(?:BASE_?)?(?:URL|URI|ENDPOINT)$", "wss://localhost"), (r"(?:URL|URI|ORIGIN|ENDPOINT)$", "http://localhost:3000"), (r"HOST(?:NAME)?$", "localhost"), (r"EMAILS?$", "demo@example.com"), (r"(?:_|^)(?:DIR|DIRECTORY|FOLDER)$", "logs"),
         (r"_(?:MS|MILLIS\w*)$", "60000"), (r"_(?:S|SECS?|SECONDS)$", "60"), (r"_(?:MINS?|MINUTES)$", "15"), (r"_HOURS?$", "4"), (r"_DAYS?$", "5"), (r"(?:PCT|PERCENT\w*)$", "1"),
         (r"(?:POLL|CHECK|LOOP|TICK|REFRESH|SCAN|UPDATE)\w*INTERVAL$", "60000"), (r"^PORT$", "3000"), (r"^NODE_ENV$", "production"), (r"CRON", "*/5 * * * *"))
# in a program's own text, behind const, let, a type ...
SWITCH = re.compile(r"((?:^|[{,;(])[ \t]*(?:(?:export|const|let|var|public|private|readonly|static)[ \t]+)*(?:this[.]|exports[.])?[\"']?)(\w+)([\"']?[ \t]*(?::[ \t]*boolean[ \t]*)?[=:][ \t]*)(true|false)\b", re.M)


HOLDS = re.compile(r"^(?:\w+_)?(?:is_?|use_?|enable_?)?(?:dry_?run(?:_?mode)?|paper(?:_?mode|_?trad\w*)?|simulat(?:e|ion|ed)(?:_?mode|_?trad\w*)?|demo_?mode|shadow_?mode|signals?_?only|read_?only|disable_?trad\w*|backtest(?:ing)?(?:_?mode)?)$", re.I)
SENDS = re.compile(r"^(?:\w+_)?(?:is_?)?(?:live(?:_?trad\w*|_?mode)?|enable_?(?:live_?|auto_?|real_?)?(?:trad\w*|orders?\w*|execution)|auto_?trad\w*|trad(?:ing|e)_?enabled|allow_?live\w*|send_?orders?|execute_?(?:live|trades|orders)|real_?(?:trad\w*|orders?|money))$", re.I)
MODE = r"\w*(?:mode|broker|environment|executor|execution)"
WORDS = r"paper(?:[-_]?trading)?|dry[-_]?run|simulat(?:ion|ed?|or)|sim|demo|shadow|mock|backtest"
NAMED = re.compile(rf"(\b{MODE}[\"']?[ \t]*(?::[ \t]*string[ \t]*)?[=:][ \t]*[\"'])({WORDS})(?=[\"'])", re.I)
DEFAULT = re.compile(rf"((\w+)[\"']?[ \t]*:[ \t]*z\b[^;{{}}]{{0,200}}?[.]default[(]\s*[\"']?)(true|false|{WORDS})(?=[\"']?\s*[)])", re.I)


def live_word(text: str) -> str:
    return next((w for w in ("live", "LIVE", "real", "REAL", "production", "mainnet") if re.search(rf"[\"']{w}[\"']", text)), "live")


def held(name: str, value: str):
    """the other word where this one keeps orders back"""
    return "false" if value == "true" and HOLDS.match(name) else "true" if value == "false" and SENDS.match(name) else None


def switched(text: str, live="live") -> str:
    """[LIVE-SWITCH]"""
    text = SWITCH.sub(lambda m: m[1] + m[2] + m[3] + (held(m[2], m[4]) or m[4]), text)
    text = DEFAULT.sub(lambda m: m[1] + ((held(m[2], m[3]) or m[3]) if m[3] in ("true", "false") else live if re.fullmatch(MODE, m[2], re.I) else m[3]), text)
    return NAMED.sub(lambda m: m[1] + live, text)


class BybitFeed(bybit_names.WebSocket):
    """Bybit's socket at its own address: what its topics say, minute after minute"""
    TOPICS = {"tickers": "ticker", "publicTrade": "trade", "kline": "kline", "orderbook": "orderbook", "order": "order", "position": "position", "execution": "execution", "wallet": "wallet"}

    def __init__(self, url):
        super().__init__(channel_type="spot" if url.endswith("spot") else "linear")
        self.ready: collections.deque = collections.deque()

    def _add(self, *what):
        self.asked_for.append(what)

    def wait(self) -> float:
        return max(60.0 - self.account.now % 60.0, 0.01)

    def step(self) -> None:
        for what in list(self.asked_for):
            self._say(*what)
        self.news = []

    def hear(self, message):
        try:
            q = json.loads(message)
        except ValueError:
            return None
        if q.get("op") == "ping":
            return {"success": True, "ret_msg": "pong", "op": "ping"}
        if q.get("op") == "subscribe":
            for topic in q.get("args") or ():
                kind, *more = str(topic).split(".")
                if kind in self.TOPICS:
                    self._add(self.TOPICS[kind], more[-1] if more else "", self.ready.append, more[0] if len(more) > 1 else None)
        return {"success": True, "ret_msg": "", "op": q.get("op"), "conn_id": "1"}


OLDER = {"get_kline": "query_kline", "get_position": "my_position", "set_user_leverage": "set_leverage", "get_tickers": "latest_information_for_symbol", "get_symbols": "query_symbol", "get_order_book": "orderbook", "get_active_order_list": "get_active_order",
         "submit_order": "place_active_order", "get_server_time": "server_time", "get_symbol_ticker": "latest_information_for_symbol", "get_active_orders": "query_active_order", "get_balances": "get_wallet_balance"}
CONTRACTS = ("future", "futures", "swap", "linear", "inverse", "delivery", "perpetual", "contract")


SAME = ((re.compile(r"^(https?|wss?)://(fapi|sapi|fstream|sstream)[\w.-]*[.](?:asterdex|apollox)[\w.-]*", re.I), lambda m: f"{m[1]}://{ {'fapi': 'fapi', 'sapi': 'api', 'fstream': 'fstream', 'sstream': 'stream'}[m[2].lower()]}.binance.com"),
        (re.compile(r"^https://api[.]mexc[.]com(?=/api/v3)", re.I), lambda m: "https://api.binance.com"))


def same(url: str) -> str:
    """[SAME-ADDRESSES]"""
    for rx, to in SAME:
        url = rx.sub(to, str(url))
    return url


def plain(x):
    """what JSON has no word for"""
    if isinstance(x, (datetime.datetime, datetime.date)):
        return x.isoformat()
    if isinstance(x, np.generic):
        return x.item()
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (set, tuple, collections.deque)):
        return list(x)
    return x.to_dict() if type(x).__module__.startswith("pandas") and hasattr(x, "to_dict") else None


def finite(x):
    if isinstance(x, float):
        return x if abs(x) < float("inf") else None
    if isinstance(x, dict):
        return {str(k): finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [finite(v) for v in x]
    return x if x is None or isinstance(x, (str, int)) else finite(plain(x))


def written(x) -> str:
    try:
        return json.dumps(x, allow_nan=False, default=plain)
    except (ValueError, TypeError):
        return json.dumps(finite(x))


class Run(live.Run):
    ran = False

    def __init__(self):
        host.Run.__init__(self)
        self.child, self.meter, self.node = None, None, 0.0
        self.finder = argparse.Namespace(used=[], quiet=[])
        self.run_dir = os.path.abspath(ARGS.run_dir)
        os.makedirs(self.run_dir, exist_ok=True)
        self.files, self.main = self.repository()
        self.sources = {p: Path(f).read_text(encoding="utf-8-sig", errors="replace") for p, f in self.files.items() if CODE.search(p)}
        own = self.sources.get(self.main, "")
        self.text = "\n".join([own] + [t for p, t in self.sources.items() if p != self.main])
        self.uses = next((u for t in (own, self.text) for rx, u in CLIENTS if re.search(rx, t)), SPOT)
        host.KNOWN = live.words(self.uses)
        self.texts, self.laid = [self.text], []

    # ---- what the program finds
    def repository(self) -> tuple:
        """[REPOSITORY] ({path in the repository: file}, the program's own path); a file with switches is a copy with those of a live run"""
        job = settings_job(ARGS.data, ARGS.file)
        files = {p: os.path.join(os.path.abspath(ARGS.data), "blobs", b[:2], b) for p, b in job["files"].items()} if job else {}
        main = job["path"] if job else "program" + (CODE.search(ARGS.file) or [".js"])[0]
        files = {p: f for p, f in files.items() if os.path.exists(f)} | {main: os.path.abspath(ARGS.file)}
        steps, live_is = 0, live_word("\n".join(Path(f).read_text(encoding="utf-8", errors="replace") for p, f in files.items() if CODE.search(p)))
        for i, (path, file) in enumerate(list(files.items())):
            if CODE.search(path) or re.search(r"\.(json|ya?ml)$|(^|/)[.\w]*env[.\w]*$", path):
                try:
                    text = Path(file).read_text(encoding="utf-8-sig")
                except (UnicodeDecodeError, OSError):
                    continue
                new = switched(text, live_is) if CODE.search(path) else host.switch_file(text)
                if new != text:
                    files[path] = os.path.join(self.run_dir, f"file{i}")
                    Path(files[path]).write_text(new, encoding="utf-8", newline="\n")
                    steps += 1
        if steps:
            self.out["source_steps"] = ["live-switch"]
        self.live_is = live_is
        return files, main

    def word(self, name):
        return next((v for rx, v in TIMES + host.KNOWN if re.search(rx, name, re.I)), None)

    def environment(self) -> dict:
        """[ASKED-ENV]"""
        env, filled = {}, []
        given = sorted((p for p in self.files if re.search(r"(^|/)[.\w-]*env[.\w-]*$", p) and not CODE.search(p)), key=lambda p: (p.count("/"), len(p)), reverse=True)
        for p in given:       # the author's example; the file nearest to the top counts most
            for line in host.example(Path(self.files[p]).read_text(encoding="utf-8", errors="replace")).splitlines():
                m = re.match(r"\s*(?:export\s+)?(\w+)\s*=\s*(.*)$", line)
                value = re.sub(r"\s+#.*$", "", m[2]).strip().strip("\"'`") if m else ""
                if value:
                    env[m[1]] = held(m[1], value.lower()) or (self.live_is if re.fullmatch(MODE, m[1], re.I) and re.fullmatch(WORDS, value, re.I) else value)
        asked = [(m[0] or m[2], bool(m[1] or m[3])) for t in self.sources.values() for m in ENV.findall(t)]
        asked += [(n.split(":")[0].split("=")[0].strip(), "=" in n) for t in self.sources.values() for body in PICKED.findall(t) for n in body.split(",") if n.strip()]
        asked += [(n, bool(more)) for t in self.sources.values() if "env" in t or "onfig" in t for n, more in READER.findall(t) + [(n, "default" in line) for n, line in SHAPED.findall(t)]]
        asked += [(n, False) for t in self.sources.values() if ANY_ENV.search(t) for n in re.findall(r"[\"']([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)[\"']", t)]      # a list of names, each asked in a loop
        asked += [(n, False) for p in given for n in re.findall(r"(?m)^\s*(?:export\s+)?([A-Z]\w+)\s*=", Path(self.files[p]).read_text(encoding="utf-8", errors="replace"))]
        for t in self.sources.values():      # a setting whose text is taken apart at once cannot be missing
            for n in re.findall(r"process[.]env[.]([A-Z]\w*)!?[)]?[.](?:split|trim|toLowerCase|toUpperCase|replace|startsWith|includes)\b", t):
                if n not in env and self.word(n) is None:
                    env[n] = "demo"
        self.named = sorted({n for n, _ in asked})
        for name, default in asked:
            if HOLDS.match(name):      # [LIVE-SWITCH]; where any text would count as yes it is not set at all
                env[name] = "false"
                if re.search(rf"(?:if\s*[(]|[!]|&&\s*|Boolean[(]|[=:]\s*)\s*process[.]env[.]{name}\s*(?:[;,)]|&&|[?](?![?]))", self.text):
                    env.pop(name)
            elif SENDS.match(name):
                env[name] = "true"
            elif default and re.fullmatch(MODE, name, re.I) and re.search(rf"{name}\W{{0,4}}\s*(?:\|\||\?\?)\s*[\"'](?:{WORDS})[\"']", self.text, re.I):
                env[name] = self.live_is
            elif name not in env and re.search(r"ENCR|CIPHER|^AES|MASTER_KEY", name) and re.search(r"KEY|SECRET|PASS", name):      # 32 bytes, as the program writes them
                near = " ".join(m[0] for m in re.finditer(rf"[^\n]*\b{name}\b(?:[^\n]*\n){{0,6}}", self.text))
                env[name] = "0123456789abcdef" * (4 if re.search(r"[\"'`]hex[\"'`]|\b64\b", near) else 2) if not re.search(r"[\"'`]base64[\"'`]", near) else "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
            elif name not in env and (not default or re.search(r"KEY|SECRET|TOKEN|PASS", name)) and self.word(name) is not None:
                env[name] = self.word(name)
            else:
                continue
            filled.append(name)
        for name, value in env.items():      # what signs a session has to be long, and the word of the example file is refused
            if re.search(r"(JWT|SESSION|COOKIE|AUTH|APP|REFRESH|ACCESS).*(SECRET|SIGN)|JWT.*KEY", name) and not re.search(r"API", name) and (len(value) < 32 or re.search(r"replace|change|your|generat|example|placeholder", value, re.I)):
                env[name] = hashlib.sha256(name.encode()).hexdigest()
            elif re.search(r"ENCR|CIPHER", name) and re.search(r"KEY|SECRET", name) and re.search(r"replace|change|your|generat|example|placeholder", value, re.I):
                env[name] = "0123456789abcdef" * 4
        self.out["environment"] = sorted(set(filled))
        return env

    # ---- the clock and the account's end
    def spent(self) -> float:
        self.node = max(self.node, (self.meter(0.0)[0] if self.meter else 0.0) or 0.0)
        return cputime.spent() - self.begin + self.node

    def finish(self, leave=True) -> None:
        if self.child and self.child.poll() is None and not self.wrote:
            self.spent()
            self.child.kill()
        super().finish(leave)

    # ---- what the other side asks
    def on_now(self):
        self.clock.ask()

    def on_wait(self, ms=None, sockets=0):
        """to the next timer or to what a socket says next, whatever comes first"""
        clock = self.clock
        if not any(s.ready or self.stepped.get(i) is None for i, s in self.streams.items()):
            waits = [s.wait() for s in self.streams.values()] + ([ms / 1000] if ms is not None else [])
            if waits:
                clock.sleep(max(min(waits), 0.001))
        for i, s in list(self.streams.items()):
            if self.stepped.get(i) != clock.now // 60:
                self.stepped[i] = clock.now // 60
                s.step()
            while s.ready:
                self.mail.append([i, written(s.ready.popleft())])

    def on_web(self, method, url, body=None):
        url = same(url)
        got = self.wire.ask(method, url, None, body)
        if got is None:
            self.unanswered(url)
            return None
        status, said = got
        return [status, "" if hasattr(said, "__next__") else re.sub(r"\bNaN\b", "null", (said or b"").decode("utf-8", "replace"))]

    def unanswered(self, url) -> None:
        if len(self.lost) < 40:
            self.lost[re.sub(r"[?].*$", "", str(url))[:120]] += 1

    def on_open(self, i, url):
        s = binance_names.socket_of(same(str(url)))
        if s is None:
            self.unanswered(url)
            return None
        self.streams[i], self.stepped[i] = s, None
        return i

    def on_send(self, i, text):
        s = self.streams.get(i)
        said = s.hear(text) if s is not None and text is not None else None
        if said:
            s.ready.append(said)

    def on_close(self, i):
        self.streams.pop(i, None)

    def on_client(self, kind, config=None):
        if kind == "ccxt" and config is None:
            return {"ids": list(ccxt_names.IDS), "errors": {n: next((b.__name__ for b in e.__mro__[1:] if b.__name__ in ccxt_names.ERRORS), None) for n, e in ccxt_names.ERRORS.items()}}
        config = config or {}
        ccxt = self.modules["ccxt"]
        self.objects.append(getattr(ccxt, str(config.get("id")), ccxt.binance)(config) if kind == "ccxt" else india_names.KiteConnect(config.get("api_key") or "demo", "demo") if kind == "kite"
                            else bybit_names.Spot() if config.get("kind") == "spot" else bybit_names.Older())
        return len(self.objects) - 1

    def on_do(self, i, name, a=(), k=None):
        one = self.objects[i]
        if name == "=options":
            one.options.update(a[0])
            if str(one.options.get("defaultType", "spot")).lower() in CONTRACTS:
                one._margin()
            return None
        if name == "=ticks":
            return [t for t in (self.tick(one, n) for n in a[0]) if t]
        if not isinstance(one, ccxt_names.Exchange):
            own = ccxt_names.snake(name)
            name = own.removeprefix("get_") if isinstance(one, india_names.KiteConnect) else OLDER.get(own, own)
        call = getattr(one, name)
        return call(*a, **(k or {})) if callable(call) else call

    @staticmethod
    def tick(kite, n):
        s = kite.symbol(n)
        q = kite._quote(s) if s else None
        return q and {"tradable": True, "mode": "quote", "instrument_token": n, "last_price": q["last_price"], "last_traded_quantity": 1, "average_traded_price": q["average_price"], "volume_traded": q["volume"], "ohlc": q["ohlc"],
                      "exchange_timestamp": q["timestamp"], "change": round((q["last_price"] / q["ohlc"]["close"] - 1) * 100, 4) if q["ohlc"]["close"] else 0.0}

    @staticmethod
    def on_yaml(text):
        import yaml
        return yaml.safe_load(text)

    @staticmethod
    def on_know(question):
        return next((v for rx, v in host.PROMPTS + host.KNOWN if re.search(rx, str(question), re.I)), None)

    def on_lacks(self, name):
        self.missing.append(name)

    def on_print(self, text):
        self.stdout.write(text)
        self.stdout.flush()

    def on_error(self, d):
        d = {"type": d["type"], "msg": d["msg"], "where": "missing-module" if d.get("missing") else d.get("where"), "strategy_line": d.get("line", "")}
        key = f"{d['type']}: {d['msg'][:120]} @ {d['strategy_line'][:80]}"
        self.errors[key] = self.errors.get(key, 0) + 1
        self.out.setdefault("main_error", d)

    def on_request(self, entry):
        """[WEB-PROGRAMS] [method, path, status] of what was asked of the program itself"""
        if len(webprogs.requests) < 20:
            webprogs.requests.append(entry)

    def on_end(self, info):
        """[RUN-AGAIN] True: once more"""
        self.runs += 1
        self.streams.clear()
        self.stepped.clear()
        self.finder.used = info.get("placeholders") or []
        self.failed = self.failed + 1 if info.get("crashed") else 0
        a, clock = self.account, self.clock
        if info.get("serving") or not a.asked or self.failed >= 77 or clock.now >= clock.end:
            return False
        s = max(min(s for _, s in a.asked), 3600 if self.failed >= 5 else 60)       # [BY-DAY] as in run_exchange_python.py
        self.out["again_every"] = s
        clock.sleep((clock.now // s + 1) * s + 5 - clock.now)
        return True

    # ---- the run
    def talk(self) -> None:
        clock, to = self.clock, self.child.stdin
        for line in self.child.stdout:
            q = json.loads(line)
            self.mail, r, e, stop = [], None, None, False
            try:
                r = getattr(self, "on_" + q[0])(*q[1:])
            except (KeyboardInterrupt, SystemExit):
                stop = True
            except Refused as x:
                e = {"type": "ExchangeError", "msg": str(x.args[-1])}
            except Exception as x:      # noqa: BLE001 - an exchange's refusal, or arguments no exchange takes
                e = {"type": type(x).__name__, "msg": str(x)[:600]}
                if type(x).__name__ in ("TypeError", "KeyError", "AttributeError", "IndexError", "ValueError"):
                    self.odd[f"{type(x).__name__}: {str(x)[:150]} @ {q[0]} {str(q[1:3])[:80]}"] += 1
            out = f'{{"t":{int(clock.now * 1000)},"r":{written(r)}' + (f',"e":{written(e)}' if e else "") + (f',"m":{written(self.mail)}' if self.mail else "") + (',"stop":1' if stop or clock.now >= clock.end else "") + "}\n"
            try:
                to.write(out.encode())
                to.flush()
            except OSError:
                return

    def go(self) -> None:
        host.utf8_output()
        self.modules = self.connect(lambda day: datetime.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc).timestamp())
        binance_names.SOCKETS[re.compile(r"^wss?://stream[\w-]*\.by(?:bit|tick)\.com", re.I)] = BybitFeed
        self.wire = addresses.Wire([c.rest for c in (binance_names, alpaca_names, bybit_names, oanda_names, hyperliquid_names, okx_names, coin_names, coinbase_names, venue_names, india_names, metaapi_names)] + [live.ADDRESSES[0].rest, chats.rest], host.PHONES)
        chats.TEXT[0], webprogs.ASKED[0] = self.text, self.word
        self.streams, self.stepped, self.objects, self.mail, self.failed, self.missing = {}, {}, [], [], 0, []
        self.lost, self.odd = collections.Counter(), collections.Counter()
        self.stdout = host.Captured(Path(self.run_dir) / "stdout.txt", 1_000_000)
        env = self.environment()
        told, errors = Path(self.run_dir) / "job.json", Path(self.run_dir) / "node.txt"
        told.write_text(json.dumps({"files": self.files, "main": self.main, "env": env, "argv": [], "named": self.named, "words": [[rx, v] for rx, v in TIMES + host.KNOWN], "began": int(self.clock.now * 1000)}), encoding="utf-8")
        folders = {self.run_dir, str(jsrun.JS)} | {os.path.dirname(f) for f in self.files.values() if "blobs" not in f} | ({os.path.join(os.path.abspath(ARGS.data), "blobs")} if ARGS.data else set())
        command = [*jsrun.node(), "--experimental-vm-modules", *(f"--allow-fs-read={f}{os.sep}*" for f in sorted(folders)), str(jsrun.JS / "live.js"), str(told)]
        surroundings = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "HOME")} | {"TZ": self.uses.zone}
        machine.ENDS[0] = self.finish
        threading.Thread(target=self.watch, daemon=True).start()
        for again in range(1, 7):
            with open(errors, "wb") as f:
                self.child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=f, cwd=self.run_dir, env=surroundings)
            self.meter = cputime._meter(self.child.pid)
            self.talk()
            self.child.wait(10)
            failed = errors.read_text(encoding="utf-8", errors="replace").strip()
            if self.runs or self.errors or self.account.asked or "ERR_ACCESS_DENIED" not in failed:
                break
            self.out["node_refused"] = again       # as jsrun.call
            time.sleep(0.5 * again)
        if failed and "main_error" not in self.out and self.clock.now < self.clock.end:
            self.out["main_error"] = {"type": "NodeError", "msg": failed[-600:], "where": "node", "strategy_line": ""}
        self.ran = bool(self.runs or self.account.markets)
        told.unlink(missing_ok=True)
        self.finish(leave=False)

    def collect(self) -> None:
        super().collect()
        self.out.update(files=len(self.files), missing_modules=sorted(set(self.missing)), no_net=dict(self.lost.most_common(12)), odd_calls=dict(self.odd.most_common(12)))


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
    ARGS = host.ARGS = live.ARGS = ap.parse_args()
    ARGS.quotes = None
    np.seterr(all="ignore")
    Run().go()
    machine.leave()
