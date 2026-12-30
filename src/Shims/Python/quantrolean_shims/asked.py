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
"""What a live program asks for besides prices, and the small packages it keeps its machine with:
[ASKED-ANSWER] input(): where a question wants a yes, the word the program compares the answer with; a number, a market or a date where it wants one
[ROMANCE]      the same in Portuguese, Spanish and French: a market, a stake, a length, no doubling after a loss, a stop far away, the practice account
[INI-FILES]    configparser: a file that is not in the repository holds a value for every option that is asked
[KEY-MODULES]  import config: a module of settings that is not in the repository has a value for the names that say what they are; any other name stays unknown;
               from config import * brings those of them the program uses and has nowhere else
[SMALL-PACKAGES] fcntl (locks between processes), pythonjsonlogger, google.oauth2 (the way into a spreadsheet), pendulum (times with a zone),
uvloop (asyncio's own loop under that name)"""
from __future__ import annotations

import asyncio
import builtins
import configparser
import datetime as dt
import importlib.util
import json
import linecache
import logging
import os
import re
import symtable
import sys
import time
import types
import zoneinfo

try:
    from . import quiet
except ImportError:
    import quiet

KEYS = re.compile(r"key|secret|token|pass|phrase|cred|auth", re.I)
YES = re.compile(r"\by(?:es)?\s*/\s*n|\bs[i\u00ed]?\s*/\s*n|\bj(?:a)?\s*/\s*n|\bo(?:ui)?\s*/\s*n|\byes\b|confirm|are you sure|\bsure\b|proceed|continu|weiter|seguro", re.I)
NO = re.compile(r"^(?:no?|nein|non|q|quit|exit|cancel|0|)$", re.I)
MENU = re.compile(r"(?:^|[^\w.])1\s*[-)=\]]\s*[^\W\d].*(?:^|[^\w.])2\s*[-)=\]]", re.S)
ROMANCE = ((r"aperte|pression[ea]|presion[ea]|appuye", ""), (r"martingal|\bgales?\b|\bsoros\b", "0"), (r"\bstop\b.*\b(?:gain|win|loss)|\bmeta\b|\bganho\b|objetivo", "100000"),
           (r"call (?:ou|o|or) put", "call"), (r"digital (?:ou|o) ", "digital"), (r"\bcuenta\b|\bconta\b|\bcompte\b|(?:demo|practice|real) (?:ou|o) (?:demo|practice|real)", "PRACTICE"),
           (r"\b(?:valor|monto|montante|montant|mise|entrada|quantia)\b", "amount"), (r"\b(?:ativos?|paridades?|activos?|moedas?|divisas?|paire|par)\b", "market"),
           (r"\btempo\b|expira[c\xe7]|\bdura[c\xe7]|\bdur\xe9e|\bminutos\b|temporalidad|\bvelas?\b", "frame"))
WORD = re.compile(r"""(?:==|!=|\bin\b|startswith[(]|\bnot in\b)\s*[(\[{]?\s*["']([^"'\n]{0,30})["']""")


class Asked:
    """the values a run gives: `known` as host.KNOWN, the market, the markets, the time frame, the amount and the first day"""

    def __init__(self, known, usual, amount, day):
        self.known, self.usual, self.amount, self.day = known, usual, amount, day

    def named(self, name, default=None):
        return next((v for rx, v in self.known if re.search(rx, str(name), re.I)), default)

    # ---- [ASKED-ANSWER]
    def lines(self, count) -> list:
        """the program's lines from its question on"""
        f = sys._getframe(2)
        while f is not None and f.f_code.co_filename.endswith(("asked.py", "run_exchange_python.py", "commands.py", "configparser.py", os.path.join("rich", "prompt.py"))):
            f = f.f_back
        return [linecache.getline(f.f_code.co_filename, n) for n in range(f.f_lineno, f.f_lineno + count)] if f is not None else []

    def yes(self, prompt) -> str | None:
        """the word the lines after the question compare the answer with"""
        for line in self.lines(6):
            for word in WORD.findall(line):
                if not NO.match(word.strip()):
                    return word
        return next((w for rx, w in ((r"\byes\b", "yes"), (r"\bsi\b", "si"), (r"\bja\b", "ja"), (r"\boui\b", "oui"), (r"\bs\s*/\s*n", "s"), (r"\bj\s*/\s*n", "j"), (r"\bo\s*/\s*n", "o")) if re.search(rx, prompt, re.I)), None)

    def has_default(self, prompt) -> bool:
        """input("size (100): ") or "100": the program's own value is the better one"""
        return not YES.search(str(prompt)) and any(re.search(r"\binput\s*\(.*\)[\s)]*(?:\.\w+\(\)\s*)*or\s+[\w\"'.]", x) for x in self.lines(1))

    def value(self, option):
        """what an option of an ini file says: a number where the program's line makes one of it"""
        found = self.named(option)
        if any(re.search(rf"\b(?:int|float)\(\s*[\w.]+(?:\.get\(|\[)[^\n]*{re.escape(str(option))}", x) for x in self.lines(1)):
            return found if found and re.fullmatch(r"-?[\d.]+", str(found)) else "1"
        return "demo" if found is None else found

    def answer(self, prompt) -> str | None:
        """None: the host's own answer"""
        p = str(prompt)
        if YES.search(p) and not re.search(r"press|any key", p, re.I):
            return self.yes(p)
        if MENU.search(p):
            return "1"
        for rx, value in ROMANCE:       # [ROMANCE]
            if re.search(rx, p, re.I) and not KEYS.search(p):
                if value == "PRACTICE":
                    return "demo" if re.search(r"\bdemo\b", p, re.I) else "PRACTICE" if re.search("practice", p, re.I) else "1"
                if value == "amount" and any(re.search(r"\bint\s*[(]\s*input", x) for x in self.lines(1)):
                    return str(max(1, round(float(self.amount)))) if re.fullmatch(r"[\d.]+", str(self.amount)) else "1"
                return {"amount": self.amount, "market": self.usual[0], "frame": self.usual[2]}.get(value, value)
        if re.search(r"choose|choice|option|select|menu|number of|press|any key", p, re.I):
            return None
        for rx, value in ((r"\bdate\b|yyyy", self.day), (r"\b(?:percent|percentage|risk)\b|%", "1"), (r"leverage", "5"), (r"\b(?:symbol|pair|ticker|coin|stock|crypto|instrument|market)\b", self.usual[0]),
                          (r"time_?frame|interval", self.usual[2]), (r"\b(?:usdt?|dollars?|eur|capital|budget|balance|invest\w*|money|cost)\b|\$", "1000"), (r"\b(?:quantity|qty|amount|volume|size|lots?|shares|how m\w+)\b", self.amount)):
            if re.search(rx, p, re.I) and not KEYS.search(p):
                number = re.search(r"\d+", str(value))
                return number[0] if number and not re.fullmatch(r"[\d.]+", str(value)) and any(re.search(r"\bint\s*[(]\s*input", x) for x in self.lines(1)) else value     # HK.00700 is 00700 there
        return None

    # ---- [INI-FILES]
    def ini(self) -> None:
        P, asked = configparser.RawConfigParser, self
        read, get, conv, item, has_section, has_option = P.read, P.get, P._get_conv, P.__getitem__, P.has_section, P.has_option
        none = configparser._UNSET

        def reads(self, names, *a, **k):
            got = read(self, names, *a, **k)
            if not got or read_nothing(self):
                self._asked = True
            return got

        def read_nothing(self):
            if not has_section(self, "__asked__"):
                return False
            self.remove_section("__asked__")
            return True

        def gets(self, section, option, *, raw=False, vars=None, fallback=none):
            if getattr(self, "_asked", False) and not (has_section(self, section) and has_option(self, section, option)) and (fallback is none or fallback in (None, "") and KEYS.search(option)):
                return asked.value(option)
            return get(self, section, option, raw=raw, vars=vars, fallback=fallback)

        def converts(self, section, option, to, *, raw=False, vars=None, fallback=none, **k):
            if getattr(self, "_asked", False) and not (has_section(self, section) and has_option(self, section, option)):
                if fallback is not none:
                    return fallback
                try:
                    return to(asked.named(option, "1"))
                except ValueError:
                    return to("1")
            return conv(self, section, option, to, raw=raw, vars=vars, fallback=fallback, **k)

        def items_of(self, section):
            if getattr(self, "_asked", False) and section != self.default_section and not has_section(self, section):
                self.add_section(section)
            return item(self, section)

        def has(self, section):
            return getattr(self, "_asked", False) or has_section(self, section)

        def has_one(self, section, option):
            return getattr(self, "_asked", False) or has_option(self, section, option)

        P.read, P.get, P._get_conv, P.__getitem__, P.has_section, P.has_option = reads, gets, converts, items_of, has, has_one

    # ---- [KEY-MODULES]
    def setting(self, module, name) -> list | None:
        if not SETTINGS.fullmatch(module.rsplit(".", 1)[-1]):
            return None
        if name == "proxies" or re.search(r"proxy|proxies", name, re.I):
            return [None if name.isupper() else {}]
        for rx, value in ((r"use_?testnet|is_?testnet|^testnet$|paper|simulat|dry_?run|sandbox|demo", False), (r"log_?level", "INFO"), (r"_(?:dir|folder)$|^(?:dir|folder)$", "."), (r"_(?:file|path|log)$", name.lower() + ".txt"), (r"^(?:symbols|pairs|trading_pairs|tickers|coins|coin_list|trade_pairs|watchlist|instruments|stocks)$", self.usual[1].split(",")),
                          (r"^(?:symbol|pair|trading_pair|ticker|coin|instrument|market)$", self.usual[0]), (r"^(?:time_?frame|interval)$", self.usual[2]), (r"^(?:max_)?leverage$", 5), (r"^(?:quantity|qty|amount|trade_amount|order_size|lot_size|buyqty|trade_units)$", float(self.amount)),
                          (r"^(?:capital|initial_capital|balance|budget)$", 1000.0), (r"port$", 7497), (r"duration", 10_000_000), (r"interval|delay|sleep|cooldown", 60), (r"base_url|host|url|endpoint|webhook|key|secret|token|pass|phrase|user|login|account|chat|client|_id$|pin$", None)):
            if re.search(rx, name, re.I):
                return [self.named(name, "demo") if value is None else value]
        return None

    def star(self, holder, finder) -> None:
        """from config import *: the class of the missing modules tells what one of them exports"""
        plain, make = holder.__getattr__, finder.exec_module

        def exec_module(self, module):
            make(self, module)
            if SETTINGS.fullmatch(module.__name__.rsplit(".", 1)[-1]) and not module.__dict__.get("__all__"):
                module.__dict__.pop("__all__", None)

        def get(module, name):
            if name != "__all__" or not SETTINGS.fullmatch(module.__name__.rsplit(".", 1)[-1]):
                return plain(module, name)
            names = [n for n in nowhere(sys._getframe(1).f_code.co_filename) if self.setting(module.__name__, n)]
            if not names:
                raise AttributeError(name)
            return names
        holder.__getattr__, finder.exec_module = get, exec_module


def nowhere(file) -> list:
    """the names a program uses without giving them a value outside its functions"""
    try:
        top = symtable.symtable("".join(linecache.getlines(file)), file, "exec")
    except (SyntaxError, ValueError):
        return []
    used, own, todo = set(), set(dir(builtins)), [top]
    while todo:
        scope = todo.pop()
        todo += scope.get_children()
        for s in scope.get_symbols():
            if scope is top and (s.is_assigned() or s.is_imported() or s.is_namespace()):
                own.add(s.get_name())
            elif s.is_referenced() and (scope is top or s.is_global()):
                used.add(s.get_name())
    return sorted(used - own)


SETTINGS = re.compile(r"_?(?:\w+_)?(?:config|configs|keys?|secrets?|credentials?|creds|settings|constants|cfg|apikeys?|api)(?:_\w+)?", re.I)


# ---- [SMALL-PACKAGES]
class JsonFormatter(logging.Formatter):
    def __init__(self, fmt=None, datefmt=None, style="%", *a, **k):
        super().__init__(None, datefmt)
        self._fields = re.findall(r"%\((\w+)\)", str(fmt or "%(message)s"))

    def add_fields(self, log_record, record, message_dict):
        for name in self._fields:
            log_record[name] = record.__dict__.get(name)
        log_record.update(message_dict)

    def process_log_record(self, log_record):
        return log_record

    def format(self, record):
        said = record.msg if isinstance(record.msg, dict) else {}
        record.message = "" if said else record.getMessage()
        out: dict = {}
        self.add_fields(out, record, dict(said))
        return json.dumps(self.process_log_record(out), default=str)


def zone(tz):
    return dt.timezone.utc if tz in (None, "UTC", "utc") else zoneinfo.ZoneInfo(tz) if isinstance(tz, str) else tz


class Duration(dt.timedelta):
    def __new__(cls, days=0, seconds=0, microseconds=0, milliseconds=0, minutes=0, hours=0, weeks=0, years=0, months=0):
        return super().__new__(cls, days + 365 * years + 30 * months, seconds, microseconds, milliseconds, minutes, hours, weeks)

    in_seconds = lambda self: int(self.total_seconds())      # noqa: E731
    in_minutes = lambda self: int(self.total_seconds() // 60)        # noqa: E731
    in_hours = lambda self: int(self.total_seconds() // 3600)        # noqa: E731
    in_days = lambda self: self.days     # noqa: E731


class DateTime(dt.datetime):
    """pendulum's datetime after its public documentation"""
    def in_timezone(self, tz):
        return self.astimezone(zone(tz))

    in_tz = in_timezone
    timezone_name = property(lambda self: str(self.tzinfo))
    int_timestamp = property(lambda self: int(self.timestamp()))
    day_of_week = property(lambda self: self.weekday())

    def to_date_string(self):
        return self.strftime("%Y-%m-%d")

    def to_time_string(self):
        return self.strftime("%H:%M:%S")

    def to_datetime_string(self):
        return self.strftime("%Y-%m-%d %H:%M:%S")

    to_iso8601_string = dt.datetime.isoformat

    def add(self, years=0, months=0, **parts):
        n = self.year * 12 + self.month - 1 + 12 * years + months
        first = dt.date(n // 12, n % 12 + 1, 1)
        last = (dt.date(first.year + first.month // 12, first.month % 12 + 1, 1) - dt.timedelta(1)).day
        return self.replace(year=first.year, month=first.month, day=min(self.day, last)) + dt.timedelta(**parts)

    def subtract(self, **parts):
        return self.add(**{k: -v for k, v in parts.items()})

    def start_of(self, unit):
        t = self.replace(**{k: v for k, v in (("microsecond", 0), ("second", 0), ("minute", 0), ("hour", 0), ("day", 1), ("month", 1))[:{"second": 1, "minute": 2, "hour": 3, "day": 4, "week": 4, "month": 5, "year": 6}[unit]]})
        return t - dt.timedelta(t.weekday()) if unit == "week" else t

    def end_of(self, unit):
        return self.start_of(unit).add(**{unit + "s": 1}) - dt.timedelta(microseconds=1)

    def diff(self, other=None):
        return Duration(seconds=abs(((other or now(self.tzinfo)) - self).total_seconds()))


def now(tz=None) -> DateTime:
    return DateTime.fromtimestamp(time.time(), zone(tz)) if tz is not None else DateTime.fromtimestamp(time.time()).astimezone()


def instance(t, tz=None) -> DateTime:
    return DateTime(t.year, t.month, t.day, t.hour, t.minute, t.second, t.microsecond, t.tzinfo or zone(tz))


def pendulum() -> dict:
    import dateutil.parser
    m = types.ModuleType("pendulum")
    m.now, m.instance, m.DateTime, m.Duration, m.duration, m.timezone, m.UTC = now, instance, DateTime, Duration, Duration, zone, dt.timezone.utc
    m.datetime = lambda year, month, day, hour=0, minute=0, second=0, microsecond=0, tz=None, **k: DateTime(year, month, day, hour, minute, second, microsecond, zone(tz))
    m.today = lambda tz=None: now(tz).start_of("day")
    m.from_timestamp = lambda t, tz=None: DateTime.fromtimestamp(t, zone(tz))
    m.parse = lambda text, tz=None, **k: instance(dateutil.parser.parse(text), tz)
    return {"pendulum": m}


def packages() -> dict:
    out = {}

    def module(name, **names):
        m = out[name] = types.ModuleType(name)
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = name.rpartition(".")
        if above in out:
            setattr(out[above], last, m)
        return m
    module("pythonjsonlogger")
    for part in ("jsonlogger", "json"):
        module("pythonjsonlogger." + part, JsonFormatter=JsonFormatter)
    if not importlib.util.find_spec("dotenv_vault") and importlib.util.find_spec("dotenv"):
        import dotenv
        out["dotenv_vault"] = dotenv
    colab = out["google.colab"] = quiet.QuietModule("google.colab")
    colab.__path__, colab.userdata = [], types.SimpleNamespace(get=lambda name: os.environ.get(name, "demo"))
    if not importlib.util.find_spec("uvloop"):
        module("uvloop", EventLoopPolicy=asyncio.DefaultEventLoopPolicy, Loop=asyncio.SelectorEventLoop, install=lambda: None, new_event_loop=lambda: asyncio.new_event_loop(),
               run=lambda main, *, loop_factory=None, debug=None, **k: asyncio.run(main, debug=debug))
    if sys.platform == "win32":
        module("fcntl", LOCK_SH=1, LOCK_EX=2, LOCK_NB=4, LOCK_UN=8, F_GETFL=3, F_SETFL=4, F_GETFD=1, F_SETFD=2, flock=lambda *a: None, lockf=lambda *a: None, fcntl=lambda *a: 0, ioctl=lambda *a: 0)
    for name in ("google.oauth2", "google.oauth2.service_account", "google.oauth2.credentials") + (() if importlib.util.find_spec("quantstats") else ("quantstats", "quantstats.reports", "quantstats.stats", "quantstats.plots")):
        out[name] = quiet.QuietModule(name)
        out[name].__path__ = []
    return out if importlib.util.find_spec("pendulum") else out | pendulum()
