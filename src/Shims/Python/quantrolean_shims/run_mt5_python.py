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
"""Corpus worker: one Python program that trades through the MetaTrader5 package, run from --start to --end of --quotes.

    python run_mt5_python.py --file <corpus .py> --run-dir <folder> --quotes <folder> [--start 2025-12-01] [--end 2026-12-01]
                             [--time-limit 900] [--modules <folder>] [--data <folder>] [--libs <folder>] [--trades] [--equity]

These programs are not strategies of a framework but whole live traders: they log in, loop, sleep and never end. The file
runs as __main__ on a simulated terminal (terminal5.py) and a simulated clock (simclock.py). It never sees a price before
its moment; a real terminal, the network and the disk outside the run folder stay out of reach (sandbox.py).

[RUN-AGAIN]   a program that looks at bars once, may trade and ends is one its author starts for every bar (cron, the task
              scheduler): it runs again a few seconds into every bar of the smallest time frame it asked for.
[MAIN-CALL]   a file that only defines functions and classes is started by the function its name calls the start (main, run_bot,
              start ...), else by such a method of a class; what it must be given is known (a market, a time frame, lots) or
              it is not called.
[ASKED-ENV]   login, password, server ... a file takes from the environment have a value; a number or a market where the name
              says so. A default the author gives stays.
[COARSE]      a program too slow to reach --end in its time is asked less often: its waits get longer, up to the smallest time frame
              it reads ("grain" in the result, seconds); it then decides a few seconds into every such bar.
[LIVE-SWITCH] a switch that keeps the program from sending orders stands as in a live run: --live, --execute, --confirm ... are given,
              DRY_RUN = True, "paper_mode": True or LIVE_TRADING = False at the edge of the file or of a module ("source_steps").
[SETTINGS-FILES] --data: the files a program reads its settings from: <data>/bots/<sha256 of the program>.json = {"path": the program's path
              in its repository, "files": {path: git blob}}, <data>/blobs/<xx>/<blob>. They lie in the working folder and where the program and
              its modules look beside themselves; a switch in them stands as in a live run ("settings" in the result).
[TIME-LIMIT]  after --time-limit seconds of real time the run ends where it is ("until" in the result); a program that then does not
              come back to its clock is left ("hangs").
The first moment is 10:00 of --start: a program that looks once finds the markets open.
[MESSAGES]    what a program sends to a phone or a chat (Telegram, Discord, Slack, LINE ...) through requests is taken with status 200;
              any other address does not answer (requests' ConnectionError), as on a machine without a net.
[WINDOW-PROGRAMS] tkinter and customtkinter work without a screen; the button that starts the trading is pressed ("pressed", windows.py).
[SCHEDULED-JOBS] APScheduler's jobs run on the simulated clock (scheduled.py).
[WEB-PROGRAMS] a FastAPI or Flask program opens no port; its startup handlers run and the requests that start its bot are made ("requests", webprogs.py).
Stand-ins for other windows, sounds and data stores (PyQt5, winsound, redis ...) answer everything (quiet.py).

result.json: status ok | error | no_market (it never asked for a price or bar) | no_strategy; results: one entry with trades, net, equity_dd (USD, on 10000), the
trade list [entry, exit (epoch seconds, UTC), lots, entry price, exit price, profit USD, market, side, 0.0, ticket], open positions at
the end, the answers of order_send by code, the time frames asked for."""
from __future__ import annotations

import argparse
import builtins
import calendar
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import traceback
import types
import warnings
from pathlib import Path

import numpy as np
import pandas as pd  # noqa: F401 - before the clock (simclock.install)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from quantrolean_shims import machine, oneprocess, qt, quiet, readable, sandbox, scheduled, simclock, terminal5, webprogs, windows  # noqa: E402
from quantrolean_shims.cputime import QUIET, spent  # noqa: E402
from quantrolean_shims.readable import use_readable  # noqa: E402
from quantrolean_shims.runner_common import (Captured, MissingModuleError, add_libs, add_repo_modules, flush_equity, install_missing_finder,
                                             own_package, preload, relative_levels, repo_modules, repo_sources, utf8_output)  # noqa: E402

OWN_PACKAGES = {"MetaTrader5", "mt5linux", "pymt5linux", "pandas_ta", "ta", "talib", "finta", "technical", "LeanSeries", "quantrolean_shims"}
DEVICES = ("matplotlib.backends.backend_tkagg", "matplotlib.backends.backend_qt5agg", "matplotlib.backends.backend_qtagg", "matplotlib.backends.backend_qt",
           "matplotlib.backends.backend_qt5", "winsound", "msvcrt", "win32api", "win32gui", "win32con", "pyautogui", "pygetwindow", "playsound", "pyttsx3")
PROMPTS = ((r"press|enter to|any key|hit", ""), (r"y/n|yes|confirm|sure|\(y", "y"), (r"choose|choice|option|select|menu|number of", "1"), (r"balance|capital|deposit", "10000"),
           (r"stop|sl\b|take|tp\b|pips|points", "200"))
STORES = {"celery", "firebase_admin", "flask_cors", "flask_jwt_extended", "flask_limiter", "flask_login", "sentry_sdk", "slowapi", "gspread", "influxdb", "influxdb_client", "keyboard", "line_notify",
          "notifypy", "plyer", "psycopg2", "pushbullet", "pushover", "pyfiglet", "pygame", "pymongo", "pymysql", "redis", "supabase", "telebot", "termcolor", "twilio",
          "whatsapp_api_client_python", "win10toast", "win10toast_click", "winotify"}
PHONES = re.compile(r"telegram\.org|discord(app)?\.com|slack\.com|line\.me|pushover\.net|pushbullet\.com|ntfy\.sh|twilio\.com|callmebot\.com|graph\.facebook\.com", re.I)
START = re.compile(r"^(main|run|start|trade|bot|launch|execute|loop|begin|live)(_|$)|_(bot|main|loop|trading|strategy|trader|live)$", re.I)
ENV = re.compile(r"""(?:getenv|environ\.get|environ|config|decouple\.config|env(?:\.str|\.int)?)\s*[\[(]\s*["']([A-Za-z_]\w*)["']\s*(,)?""")
KNOWN = ((r"(database|db|sql\w*)_?(url|uri|dsn)", "sqlite:///demo.db"), (r"login|account|user", "12345678"), (r"pass|pwd", "demo"), (r"server", "MetaQuotes-Demo"), (r"path|terminal", "terminal64.exe"),
         (r"symbols|pairs", "XAUUSD,EURUSD"), (r"symbol|pair|instrument|ticker", "XAUUSD"), (r"timeframe|interval_?tf|\btf\b", "M15"), (r"lot|volume", "0.1"),
         (r"magic", "20261"), (r"risk", "1.0"), (r"deviation|slippage", "20"),
         (r"chat|_id$", "0"), (r"token|key|licen[cs]e|secret|url|hook", "demo"))
OWN_READER = re.compile(r"""\(\s*\[?\s*["']((?:MT5|MT|META\w*|TELEGRAM|TG|TQ|BROKER|ACCOUNT|TRAD\w*)_[A-Z][A-Z0-9_]*)["']""")      # cfg("MT5_LOGIN") reads the environment in a function of its own


SWITCHES = re.compile(r"^(live(_.*)?|execute(_.*)?|confirm(_.*)?|trade|allow_(live|auto).*|place_orders|send_orders?|enable_(order|live|auto|trad).*|auto_(start|trade)|real|loop)$", re.I)
KEPT = re.compile(r"""((?:^["' ]{0,5}|[{,] *["'])(?:dry_?run|paper_?(?:mode|trad\w*)|simulat(?:e|ion)(?:_?mode)?|(?:mt5_)?demo_?mode|signals?_?only)["']?\s*(?::\s*bool\s*)?[=:]\s*)True\b"""
                  r"""|((?:^["' ]{0,5}|[{,] *["'])(?:live|live_?trad\w*|live_?mode|enable_?(?:live_?)?(?:auto_?)?trad\w*|enable_?orders?\w*|auto_?trad\w*|trad(?:ing|e)_?enabled|live_?trading_?enabled"""
                  r"""|allow_?live\w*|send_?orders?|execute_?(?:live|trades|orders)|real_?trad\w*)["']?\s*(?::\s*bool\s*)?[=:]\s*)False\b""", re.I | re.M)


KEPT_FILE = re.compile(KEPT.pattern.replace("{0,5}", "*"), re.I | re.M)       # in json, yaml, ini and .env a switch may stand far to the right


def switch_file(text: str) -> str:
    """[LIVE-SWITCH] in a settings file"""
    def turned(m):
        word = "false" if m[1] else "true"
        old = m[0][len(m[1] or m[2]):]
        return (m[1] or m[2]) + (word if old.islower() else word.upper() if old.isupper() else word.capitalize())
    return KEPT_FILE.sub(turned, text)


def example(text: str, lists=()) -> str:
    """an author's example of a .env: the words that stand for the reader's own values get one of ours or go"""
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*(?:export\s+)?(\w+)\s*=\s*(.*)$", line)
        if m:
            name, value = m[1], m[2].split(" #")[0].strip().strip("\"'")
            word = re.search(r"your|<.*>|xxx|change|insert|placeholder|here\b|\.\.\.", value, re.I)
            if word or re.search(r"login|account", name, re.I) and not value.isdigit():
                ours = next((v for rx, v in KNOWN if re.search(rx, name, re.I)), None)
                if ours is None:
                    continue
                line = f"{name}={ours}"
            elif name.upper() in lists and not value.startswith("["):       # pydantic reads a list as json
                line = f"{name}={json.dumps([x.strip() for x in value.split(',') if x.strip()])}"
        out.append(line)
    return "\n".join(out) + "\n"


def switch_on(text: str) -> tuple:
    """[LIVE-SWITCH] (text, steps)"""
    fixed, n = KEPT.subn(lambda m: m[1] + "False" if m[1] else m[2] + "True", text)
    return fixed, ["live-switch"] if n else []


def describe_exc(e: BaseException, file: str) -> dict:
    tb = traceback.extract_tb(e.__traceback__)
    own = [f for f in tb if os.path.abspath(f.filename) == os.path.abspath(file)]
    place = "missing-module" if isinstance(e, MissingModuleError) else "sandbox" if isinstance(e, sandbox.SandboxViolation) else "strategy"
    return {"type": type(e).__name__, "msg": str(e)[:500], "where": place, "inner": f"{os.path.basename(tb[-1].filename)}:{tb[-1].lineno} {tb[-1].name}" if tb else "",
            "strategy_line": f"{own[-1].lineno}: {(own[-1].line or '')[:160]}" if own else ""}


SETTINGS_CLASS = re.compile(r"^class \w+\([^)]*BaseSettings\):[^\n]*\n((?:[ \t]+[^\n]*\n|[ \t\r]*\n)+)", re.M)
FIELD = re.compile(r"^[ \t]+(\w+)[ \t]*:[ \t]*(\w+)[^=\n]*$", re.M)
PRESET = re.compile(r"^[ ]+([a-zA-Z_]+[a-zA-Z_0-9]*)[ ]*:[^=:#]*=", re.M)


def fill_environment(texts, given=()) -> list:
    """[ASKED-ENV]; given: the names the author's example of a .env has a value for"""
    filled = []
    kept = {name.upper() for text in texts for body in SETTINGS_CLASS.findall(text) for name in PRESET.findall(body)}      # a field with a value of the author's
    for text in texts:
        own = [(name, "") for name in OWN_READER.findall(text)] if "environ" in text or "getenv" in text else []
        for body in SETTINGS_CLASS.findall(text):       # class Settings(BaseSettings): mt5_login: int
            for name, kind in FIELD.findall(body):
                value = next((v for rx, v in KNOWN if re.search(rx, name, re.I)), {"int": "1", "float": "1.0", "bool": "true"}.get(kind, "demo"))
                if kind.lower() in ("list", "tuple", "set", "sequence"):     # pydantic reads these as json
                    value = json.dumps(["XAUUSD", "EURUSD"] if re.search(r"symbol|pair|instrument|ticker", name, re.I) else [])
                if name.upper() not in given and name.upper() not in os.environ:
                    os.environ[name.upper()] = value if kind not in ("int", "float") or re.fullmatch(r"[0-9.]+", value) else "1"
                    filled.append(name.upper())
        for name, default in ENV.findall(text) + own:
            if name in kept:
                continue
            if KEPT.match(name + "=True") or KEPT.match(name + "=False"):      # [LIVE-SWITCH]
                os.environ.setdefault(name, "false" if KEPT.match(name + "=True") else "true")
                filled.append(name)
                continue
            value = next((v for rx, v in KNOWN if re.search(rx, name, re.I)), None)
            if name in given and not re.search(r"login|account|user|pass|pwd|server|path|terminal|token|key|chat|_id$|licen[cs]e|secret|url|hook", name, re.I):
                continue
            if value is not None and name not in os.environ and (not default or re.search(r"login|account|pass|pwd|server", name, re.I)):
                os.environ[name] = value
                filled.append(name)
    return sorted(set(filled))


def answer_messages() -> None:
    """[MESSAGES]"""
    try:
        import requests
    except ImportError:
        return

    def request(self, method, url, *args, **kwargs):
        if not PHONES.search(str(url)):
            raise requests.exceptions.ConnectionError(f"no net here: {url}")
        r = requests.Response()
        r.status_code, r.url, r.reason, r.encoding = 200, str(url), "OK", "utf-8"
        r._content = b'{"ok": true, "result": [], "status": 200}'
        return r

    requests.sessions.Session.request = request


def linux_client(mt5: types.ModuleType) -> types.ModuleType:
    """mt5linux and its kin: a class whose objects have the package's functions"""
    m = types.ModuleType("mt5linux")
    m.__path__ = []

    class MetaTrader5:
        def __init__(self, *args, **kwargs):
            self.__dict__.update({k: v for k, v in mt5.__dict__.items() if not k.startswith("__")})

    m.MetaTrader5 = MetaTrader5
    return m


GIVEN = ((r"^(symbols|pairs|tickers|instruments|symbol_?list)$", ["XAUUSD", "EURUSD"]), (r"symbol|^pair$|ticker|instrument|^market$|^asset$", "XAUUSD"),
         (r"^(time_?frame|tf|interval|period)$", terminal5.CONSTANTS["TIMEFRAME_M15"]), (r"lot|volume|^size$|quantity", 0.1), (r"magic", 20261), (r"risk", 1.0),
         (r"login|account", 12345678), (r"pass|pwd", "demo"), (r"server", "MetaQuotes-Demo"), (r"^(n|count|bars|num_bars|n_bars|lookback)$", 500))


def arguments(f, skip: int = 0):
    """what a start must be given, None when one of it is not known"""
    code = f.__code__
    names = code.co_varnames[skip:code.co_argcount - len(f.__defaults__ or ())]
    if code.co_flags & 0x80 or code.co_kwonlyargcount > len(f.__kwdefaults__ or {}):       # a coroutine
        return None
    given = [next((v for rx, v in GIVEN if re.search(rx, n, re.I)), None) for n in names]
    return None if None in given else given


def find_start(space: dict, file: str):
    """[MAIN-CALL] (name, a function without arguments that starts the program) or (None, None)"""
    here = lambda f: isinstance(f, types.FunctionType) and os.path.abspath(f.__code__.co_filename) == os.path.abspath(file)      # noqa: E731
    for name, f in space.items():
        if here(f) and START.search(name):
            given = arguments(f)
            if given is not None:
                return name, lambda f=f, given=given: f(*given)
    for name, c in space.items():
        if not isinstance(c, type) or getattr(c, "__module__", "") != "__main__":
            continue
        make = c.__dict__.get("__init__")
        first = arguments(make, 1) if here(make) else []
        for method, f in c.__dict__.items():
            if first is not None and here(f) and START.search(method):
                given = arguments(f, 1)
                if given is not None:
                    kept: list = []

                    def begin(c=c, method=method, first=first, given=given):
                        if not kept:
                            kept.append(c(*first))
                        return getattr(kept[0], method)(*given)

                    return f"{name}.{method}", begin
    return None, None


class Run:
    """the program, its terminal and its clock, and what is written at the end; run_tqsdk.py puts another platform in the terminal's place"""
    own_packages, usual = OWN_PACKAGES, ("XAUUSD", "M15")

    def __init__(self):
        self.out = {"file": ARGS.file, "status": "error", "engine": "shim"}
        self.t0, self.begin = time.time(), spent()
        self.wrote, self.end = "", threading.RLock()        # made before the simulated clock changes what waiting means
        self.errors: dict = {}
        self.runs = 0
        self.look = max(ARGS.time_limit / 40, 3)
        self.seen = (calendar.timegm(time.strptime(ARGS.start, "%Y-%m-%d")), 0.0)

    def spent(self) -> float:
        return spent() - self.begin

    def finish(self, leave=True) -> None:
        """[ONE-END] the clock's end, the watcher and the program's own end may come at once, each in a thread of its own: who comes second
        waits until the result is written (one run of twelve had been left without any)"""
        with self.end:
            if self.wrote == "being written":       # by this thread
                return
            if not self.wrote:
                self.wrote = "being written"
                if getattr(self, "clock", None):
                    self.clock.writer = threading.get_ident()
                for again in range(3):
                    try:
                        self.write()
                        break
                    except BaseException as e:      # noqa: BLE001 - other threads of the program still run while their results are read
                        if again == 2:
                            self.write_error(e)
                self.wrote = "written"
        if leave:
            machine.leave()

    def write_error(self, e) -> None:
        out = {k: self.out[k] for k in ("file", "main_error", "time_limit", "hangs") if k in self.out}
        out |= {"status": "error", "stage": "result", "error": describe_exc(e, ARGS.file), "seconds": round(simclock.REAL_TIME() - self.t0, 2)}
        sandbox.suspend()
        with open(os.path.join(self.run_dir, "result.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(out, default=str))

    def write(self) -> None:
        out = self.out
        self.collect()
        if self.errors:
            out["loop_errors"] = self.errors
        if windows.pressed:
            out["pressed"] = windows.pressed
        if webprogs.requests:
            out["requests"] = webprogs.requests
        if out.get("results"):
            out["status"] = "ok"
        elif "main_error" not in out:
            out["status"] = "no_market" if self.ran else "no_strategy"
        else:
            out["error"], out["stage"] = out["main_error"], "run"
        out["sandbox"] = sandbox.events()[:40]
        out["placeholder_modules"], out["quiet_modules"] = self.finder.used, self.finder.quiet
        out["seconds"] = round(simclock.REAL_TIME() - self.t0, 2)
        sys.stdout.flush()
        sandbox.suspend()
        flush_equity(self.run_dir, out.get("results"))
        with open(os.path.join(self.run_dir, "result.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(out, default=str))

    def collect(self) -> None:
        """what the terminal knows at the end"""
        out, term, clock = self.out, self.term, self.clock
        utc = lambda s: float(s - terminal5.ahead(s - 9000))        # noqa: E731
        trades = [[utc(a), utc(b), v, p, q, round(g, 2), m, side, 0.0, n] for a, b, v, p, q, g, m, side, n, _ in term.trades]
        for p in term.positions.values():
            out.setdefault("open_positions", []).append([utc(p["time"]), p["market"].name, "long" if p["type"] == 0 else "short", p["volume"], p["price"],
                                                         round(term._profit(p, term._exit_price(p)), 2)])
        asked = {f"{m} {next(k for k, v in terminal5.FRAMES.items() if v[0] == code)}": n for (m, code), n in sorted(term.asked.items(), key=lambda q: -q[1])[:12]}
        result = {"class": Path(ARGS.file).stem[:12], "status": "ok", "trades": len(trades), "orders": term.sent["ok"], "net": round(term.balance - term.first_balance, 2),
                  "equity_dd": round(term.drawdown, 2), "deposit": term.first_balance, "open_at_end": len(term.positions), "open_profit": round(term.equity() - term.balance, 2),
                  "answers": term.sent, "asked": asked, "stop_out": term.stopped, "markets": sorted({t[6] for t in trades}),
                  "symbol": max(term.asked, key=term.asked.get)[0] if term.asked else None}
        if ARGS.trades:
            result["trade_list"] = trades
        if ARGS.equity and term.days:
            result["_equity"] = ([pd.Timestamp(a, unit="s", tz="UTC") for a, _ in term.days], [b for _, b in term.days])
        out.update(clock_steps=clock.steps, until=time.strftime("%Y-%m-%d %H:%M", gmtime(clock.now)), runs=self.runs, substituted=term.substituted, grain=clock.grain)
        if term.markets:
            out["results"] = [result]

    def connect(self, begin) -> dict:
        """the terminal and its clock; the modules by which a program reaches them"""
        self.term = term = terminal5.Terminal(ARGS.quotes)
        self.clock = simclock.Clock(begin(ARGS.start) + 10 * 3600, begin(ARGS.end), term.forward, self.move, self.finish, terminal5.ahead)
        term.now = self.clock.now
        mt5 = terminal5.module(term, self.clock.ask)
        machine.beside("terminal64.exe", terminal5.FOLDER + "\\terminal64.exe")      # [OWN-MACHINE] a program looks whether it runs
        client = linux_client(mt5)
        return {"MetaTrader5": mt5, "mt5linux": client, "pymt5linux": client}

    def move(self, moment) -> None:
        self.term.advance(moment)
        spent, clock = self.spent(), self.clock
        if spent > self.look:       # [COARSE]
            self.look = spent + max(ARGS.time_limit / 40, 3)
            pace = (moment - self.seen[0]) / max(spent - self.seen[1], 0.01)
            if pace * (0.9 * ARGS.time_limit - spent) < clock.end - moment and self.term.asked:
                most = max(min(terminal5.SECONDS[code] or 86400 for _, code in self.term.asked), 300)
                clock.grain = min(max(clock.grain * 2, 120), most)
            self.seen = (moment, spent)
        if spent > ARGS.time_limit and self.clock.end > moment:       # [TIME-LIMIT]
            self.out["time_limit"] = True
            self.clock.end = moment

    def settings(self, file, modules) -> list:
        """[SETTINGS-FILES] (path in the repository, bytes) of the program's settings files, and the paths each is laid at"""
        name = hashlib.sha256(Path(file).read_bytes()).hexdigest()
        try:
            job = json.loads(Path(ARGS.data, "bots", name + ".json").read_text(encoding="utf-8"))
        except (OSError, TypeError):
            return []
        out = []
        above = job["path"].split("/")[:-1]
        for path, blob in job["files"].items():
            body = Path(ARGS.data, "blobs", blob[:2], blob).read_bytes()
            try:
                shown = switch_file(body.decode("utf-8-sig"))
                if path.endswith(".env"):
                    shown = example(shown, self.lists)
                body = shown.encode("utf-8")
            except UnicodeDecodeError:
                pass
            roots = [modules] if modules else []
            places = [path] + [os.path.join(m, path) for m in roots]
            for up in range(len(above) + 1):        # beside the program, beside the folder above it ...
                head = "/".join(above[:len(above) - up]) + "/" if up < len(above) else ""
                if path.startswith(head):
                    places.append(os.path.join(os.path.dirname(os.path.abspath(file)), *[".."] * up, path[len(head):]))
                    if up == 0:
                        places += [path[len(head):]] + [os.path.join(m, path[len(head):]) for m in roots]
                    else:
                        places += [os.path.join(m, f"_ql_up{up}", path[len(head):]) for m in roots]
            out.append((path, body, list(dict.fromkeys(os.path.abspath(p) for p in places))))
        return out

    def once(self, code, text, modules) -> dict:
        mod = types.ModuleType("__main__")
        mod.__file__ = ARGS.file
        if relative_levels(text):
            mod.__package__ = own_package(modules, relative_levels(text))
        sys.modules["__main__"] = mod
        self.runs += 1
        exec(code, mod.__dict__)
        return mod.__dict__

    def attempt(self, what) -> bool:
        """True when it ended by itself without an error"""
        try:
            what()
            return True
        except (KeyboardInterrupt, SystemExit):
            return self.clock.now < self.clock.end
        except BaseException as e:  # noqa: BLE001 - whatever a program dies of ends that run
            d = describe_exc(e, ARGS.file)
            key = f"{d['type']}: {d['msg'][:120]} @ {d['strategy_line'][:80]}"
            self.errors[key] = self.errors.get(key, 0) + 1
            self.out.setdefault("main_error", d)
            return False

    def watch(self) -> None:
        used, quiet = self.spent(), 0
        while used < ARGS.time_limit + 45 and quiet < QUIET:
            simclock.REAL_SLEEP(1)
            before, used = used, self.spent()
            quiet = quiet + 1 if used <= before else 0
        self.out["hangs"] = True
        self.finish()

    def go(self) -> None:
        given_file = ARGS.file
        ARGS.file, steps = use_readable(ARGS.file, ARGS.run_dir, switch_on)    # [READABLE-SOURCE]
        readable.SLIPS[0] = switch_on
        if steps:
            self.out["source_steps"] = steps
        self.run_dir = os.path.abspath(ARGS.run_dir)
        os.makedirs(self.run_dir, exist_ok=True)
        utf8_output()
        os.environ["TEMP"] = os.environ["TMP"] = self.run_dir
        text = Path(ARGS.file).read_text(encoding="utf-8-sig", errors="replace")
        os.chdir(self.run_dir)
        from quantrolean_shims import compat
        compat.install(text)
        add_libs(ARGS.libs)
        windows.install()           # [WINDOW-PROGRAMS] before preload: the installed tkinter would open windows
        qt.install()
        sys.modules.update(scheduled.modules())       # [SCHEDULED-JOBS]
        for name in DEVICES:
            sys.modules[name] = quiet.module(name)
        quiet.MODULES = quiet.MODULES | STORES
        os.environ["MPLBACKEND"] = "Agg"
        if "matplotlib" in text:
            import matplotlib
            matplotlib.use = lambda *a, **k: None
        preload(text, self.own_packages)
        modules = repo_modules(ARGS.modules, ARGS.file)
        sources = list(repo_sources(modules))
        for source in sources:
            preload(source, self.own_packages)
        webprogs.install(text + chr(10).join(sources))       # [WEB-PROGRAMS]
        self.lists = {name.upper() for t in [text] + sources for body in SETTINGS_CLASS.findall(t) for name in re.findall(r"^[ ]+(\w+)[ ]*:[ ]*(?:List|Sequence|Tuple|Set)\b", body, re.M | re.I)}
        settings = self.settings(given_file, modules) if ARGS.data else []
        given = [n for p, body, _ in settings if p.endswith(".env") for n in re.findall(r"^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*[^\s#]", body.decode("utf-8", "replace"), re.M)]
        self.out["environment"] = fill_environment([text] + sources, given)
        begin = lambda day: calendar.timegm(time.strptime(day, "%Y-%m-%d"))      # noqa: E731
        platform = self.connect(begin)
        term, clock = self.term, self.clock
        windows.CLOCK[0] = webprogs.CLOCK[0] = scheduled.CLOCK[0] = clock
        windows.ASKED[0] = webprogs.ASKED[0] = lambda name: next((v for rx, v in KNOWN + PROMPTS[3:] if re.search(rx, name, re.I)), None)
        answer_messages()
        machine.ENDS[0] = self.finish
        sandbox.install(self.run_dir)
        for _, body, places in settings:
            for p in places:
                with open(p, "wb") as f:
                    f.write(body)
        if settings:
            self.out["settings"] = [p for p, _, _ in settings]
        self.finder = install_missing_finder(ARGS.file)
        self.out["repo_modules"] = add_repo_modules(modules, self.finder)
        sys.modules.update(platform)
        oneprocess.install()
        oneprocess.fill_argparse(lambda name: next((v for rx, v in KNOWN if re.search(rx, name, re.I)), None), *self.usual, SWITCHES)
        real_stdout = sys.stdout
        sys.stdout = Captured(Path(self.run_dir) / "stdout.txt", 1_000_000)
        sys.stdin = io.TextIOWrapper(io.BytesIO(b""))
        builtins.input = lambda prompt="": next((v for rx, v in PROMPTS + KNOWN if re.search(rx, str(prompt), re.I)), "1")
        sys.argv = [ARGS.file]
        builtins.exit = builtins.quit = sys.exit
        self.ran = False
        threading.Thread(target=self.watch, daemon=True).start()
        simclock.install(clock)
        try:
            code = compile(text, ARGS.file, "exec")
        except SyntaxError as e:
            self.out["main_error"] = describe_exc(e, ARGS.file)
            self.finish(leave=False)
            return
        warnings.simplefilter("ignore")
        space: dict = {}
        fine = self.attempt(lambda: space.update(self.once(code, text, modules)))
        self.wait_for_threads()
        start = None
        if fine and not term.markets and clock.now < clock.end:     # [MAIN-CALL]
            serve = webprogs.app_of(space) if not webprogs.served[0] else None
            self.out["called"], start = ("web", serve) if serve else find_start(space, ARGS.file)
            if start:
                fine = self.attempt(start)
                self.wait_for_threads()
        self.ran = bool(start) or bool(term.markets) or not fine
        failed = 0 if fine else 1
        while term.asked and clock.now < clock.end and failed < 25 and not windows.STATE.get("shown") and not webprogs.served[0]:       # [RUN-AGAIN]
            s = max(min(terminal5.SECONDS[code_] or 86400 for _, code_ in term.asked), 60)
            self.out["again_every"] = s
            if not self.attempt(lambda: clock.sleep((clock.now // s + 1) * s + 5 - clock.now)):
                break
            if clock.now >= clock.end:
                break
            fine = self.attempt(start if start else lambda: self.once(code, text, modules))
            self.wait_for_threads()
            failed = 0 if fine else failed + 1
        self.finish(leave=False)
        sys.stdout = real_stdout

    def wait_for_threads(self) -> None:
        """the program's end is not the end of the threads it left behind"""
        clock = self.clock
        while (clock.waiting or clock.running > 1) and clock.now < clock.end:
            if not self.attempt(lambda: clock.sleep(1)):
                break


gmtime = time.gmtime

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--quotes", required=True)
    ap.add_argument("--start", default="2025-12-01")
    ap.add_argument("--end", default="2026-12-01")
    ap.add_argument("--time-limit", type=float, default=900.0)
    ap.add_argument("--trades", action="store_true")
    ap.add_argument("--equity", action="store_true")
    ap.add_argument("--modules", default=None)
    ap.add_argument("--data", default=None)
    ap.add_argument("--libs", default=None)
    ARGS = ap.parse_args()
    np.seterr(all="ignore")
    r = Run()
    r.go()
    machine.leave()     # threads a program left behind do not hold the worker
